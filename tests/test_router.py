import contextlib
from email.parser import Parser
import http.client
import json
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from router import RouterConfig, create_server, filtered_headers


class Upstream(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *_):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        self.server.requests.append({'path': self.path, 'body': body,
                                     'headers': dict((k.lower(), v) for k, v in self.headers.items())})
        if self.server.stream:
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            if self.server.chunked:
                self.send_header('Transfer-Encoding', 'chunked')
            self.send_header('Connection', 'close')
            self.end_headers()
            def send(data):
                if self.server.chunked:
                    self.wfile.write(f'{len(data):X}\r\n'.encode() + data + b'\r\n')
                else:
                    self.wfile.write(data)
            send(b'event: ping\ndata: {"type":"ping"}\n\n')
            self.wfile.flush()
            self.server.release.wait(3)
            send(b'event: message_stop\ndata: {"type":"message_stop"}\n\n')
            if self.server.chunked:
                self.wfile.write(b'0\r\n\r\n')
            self.wfile.flush()
            self.close_connection = True
            return
        self.send_response(self.server.status)
        for k, v in self.server.reply_headers.items():
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(self.server.reply)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(self.server.reply)
        self.close_connection = True


@contextlib.contextmanager
def running(server):
    thread = threading.Thread(target=server.serve_forever,
                              kwargs={'poll_interval': 0.02}, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(2)


def upstream():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Upstream)
    server.daemon_threads = True
    server.requests = []
    server.status = 200
    server.reply = b'{"type":"message","content":[{"type":"text","text":"ok"}]}'
    server.reply_headers = {'Content-Type': 'application/json'}
    server.stream = False
    server.chunked = False
    server.release = threading.Event()
    return server


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.native = self.stack.enter_context(running(upstream()))
        self.openrouter = self.stack.enter_context(running(upstream()))
        self.config = RouterConfig(
            openrouter_key='router-key', local_token='local-secret',
            models=('vendor/coder', 'anthropic/claude-example'),
            native_base=f'http://127.0.0.1:{self.native.server_port}',
            openrouter_base=f'http://127.0.0.1:{self.openrouter.server_port}/api',
            timeout=2, max_body=4096)
        self.server = self.stack.enter_context(running(create_server(self.config)))

    def call(self, model='claude-test', *, body=None, path='/v1/messages?beta=true',
             method='POST', headers=None, authorize=True):
        if body is None:
            body = json.dumps({'model': model, 'max_tokens': 64,
                               'messages': [{'role': 'user', 'content': 'hello'}]}).encode()
        hs = {'Content-Type': 'application/json', 'Authorization': 'Bearer native-secret',
              'anthropic-beta': 'oauth-2025-04-20,interleaved-thinking-2025-05-14',
              'anthropic-version': '2023-06-01'}
        if authorize:
            hs['x-local-router-token'] = 'local-secret'
        hs.update(headers or {})
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=2)
        self.addCleanup(conn.close)
        conn.request(method, path, body=body if method == 'POST' else None, headers=hs)
        response = conn.getresponse()
        return response.status, dict(response.getheaders()), response.read()

    def test_native_body_and_oauth_headers_are_unchanged(self):
        body = b'{ "model": "claude-test", "system": [{"type":"text","text":"attribution"}], "future_feature": true, "messages": [] }'
        self.assertEqual(self.call(body=body)[0], 200)
        recorded = self.native.requests[0]
        self.assertEqual(recorded['body'], body)
        self.assertEqual(recorded['path'], '/v1/messages?beta=true')
        self.assertEqual(recorded['headers']['authorization'], 'Bearer native-secret')
        self.assertEqual(recorded['headers']['anthropic-beta'],
                         'oauth-2025-04-20,interleaved-thinking-2025-05-14')
        self.assertNotIn('x-local-router-token', recorded['headers'])
        self.assertEqual(self.openrouter.requests, [])

    def test_openrouter_replaces_all_credentials_and_strips_prefix(self):
        self.assertEqual(self.call('or/vendor/coder', headers={
            'X-Api-Key': 'native-api-secret', 'Cookie': 'session=private',
            'X-Custom-Secret': 'private', 'X-Claude-Code-Session-Id': 'private-id'})[0], 200)
        recorded = self.openrouter.requests[0]
        self.assertEqual(recorded['path'], '/api/v1/messages?beta=true')
        self.assertEqual(json.loads(recorded['body'])['model'], 'vendor/coder')
        self.assertEqual(recorded['headers']['authorization'], 'Bearer router-key')
        for name in ('x-api-key', 'cookie', 'x-custom-secret', 'x-local-router-token',
                     'x-claude-code-session-id', 'anthropic-beta'):
            self.assertNotIn(name, recorded['headers'])
        self.assertEqual(self.native.requests, [])

    def test_account_metadata_not_forwarded_to_openrouter(self):
        payload = {'model': 'or/vendor/coder', 'metadata': {'user_id': 'account-private'},
                   'messages': [{'role': 'user', 'content': 'hello'}]}
        self.call(body=json.dumps(payload).encode())
        self.assertNotIn('metadata', json.loads(self.openrouter.requests[0]['body']))

    def test_same_conversation_is_forwarded_on_each_switch(self):
        messages = [{'role': 'user', 'content': 'Remember task ABC'}]
        for model in ('claude-test', 'or/vendor/coder', 'claude-test'):
            self.call(body=json.dumps({'model': model, 'messages': messages}).encode())
            target = self.openrouter if model.startswith('or/') else self.native
            self.assertEqual(json.loads(target.requests[-1]['body'])['messages'], messages)
            messages.extend([{'role': 'assistant', 'content': 'Acknowledged'},
                             {'role': 'user', 'content': 'Continue'}])

    def test_non_claude_adapter_preserves_tool_roundtrip(self):
        payload = {'model': 'or/vendor/coder', 'thinking': {'type': 'adaptive'},
                   'context_management': {'edits': []}, 'output_config': {'effort': 'high'},
                   'tools': [{'name': 'Read', 'input_schema': {'type': 'object'},
                              'defer_loading': True, 'cache_control': {'type': 'ephemeral'}}],
                   'messages': [
                       {'role': 'assistant', 'content': [
                           {'type': 'thinking', 'thinking': 'private', 'signature': 'sig'},
                           {'type': 'redacted_thinking', 'data': 'opaque'},
                           {'type': 'tool_use', 'id': 'tool_1', 'name': 'Read', 'input': {'path': 'a'}}]},
                       {'role': 'user', 'content': [
                           {'type': 'tool_result', 'tool_use_id': 'tool_1', 'content': 'file text'}]}]}
        self.assertEqual(self.call(body=json.dumps(payload).encode())[0], 200)
        sent = json.loads(self.openrouter.requests[0]['body'])
        for key in ('thinking', 'context_management', 'output_config'):
            self.assertNotIn(key, sent)
        self.assertEqual(sent['messages'][0]['content'], [
            {'type': 'tool_use', 'id': 'tool_1', 'name': 'Read', 'input': {'path': 'a'}}])
        self.assertEqual(sent['messages'][1], payload['messages'][1])
        self.assertEqual(sent['tools'], [{'name': 'Read', 'input_schema': {'type': 'object'}}])

    def test_openrouter_claude_preserves_thinking_fields(self):
        payload = {'model': 'or/anthropic/claude-example',
                   'thinking': {'type': 'adaptive'}, 'messages': []}
        self.call(body=json.dumps(payload).encode())
        self.assertEqual(json.loads(self.openrouter.requests[0]['body'])['thinking'],
                         {'type': 'adaptive'})
        beta = self.openrouter.requests[0]['headers'].get('anthropic-beta', '')
        self.assertNotIn('oauth-', beta)
        self.assertIn('interleaved-thinking-', beta)

    def test_unsupported_tool_references_fail_without_dropping_context(self):
        payload = {'model': 'or/vendor/coder', 'messages': [{'role': 'user', 'content': [
            {'type': 'tool_result', 'tool_use_id': 'a', 'content': [
                {'type': 'tool_reference', 'tool_name': 'Read'}]}]}]}
        self.assertEqual(self.call(body=json.dumps(payload).encode())[0], 400)
        self.assertEqual(self.openrouter.requests, [])

    def test_non_claude_server_tools_fail_explicitly(self):
        payload = {'model': 'or/vendor/coder', 'messages': [],
                   'tools': [{'name': 'web_search', 'type': 'web_search_20250305'}]}
        self.assertEqual(self.call(body=json.dumps(payload).encode())[0], 400)

    def test_malformed_media_sources_return_structured_errors(self):
        for kind in ('image', 'document'):
            for source in (None, [], 'bad'):
                with self.subTest(kind=kind, source=source):
                    payload = {'model': 'or/vendor/coder', 'messages': [{'role': 'user',
                               'content': [{'type': kind, 'source': source}]}]}
                    status, _, body = self.call(body=json.dumps(payload).encode())
                    self.assertEqual(status, 400)
                    self.assertEqual(json.loads(body)['type'], 'error')
        self.assertEqual(self.openrouter.requests, [])

    def test_repeated_beta_and_connection_headers_are_handled(self):
        incoming = Parser().parsestr('anthropic-beta: oauth-first\nanthropic-beta: feature-next\n'
                                    'Connection: keep-alive\nConnection: X-Hop-Secret\n'
                                    'X-Hop-Secret: private\n\n')
        headers = {k.lower(): v for k, v in filtered_headers(incoming).items()}
        self.assertEqual(headers['anthropic-beta'], 'oauth-first,feature-next')
        self.assertNotIn('x-hop-secret', headers)

    def test_native_limit_is_forwarded_without_paid_fallback(self):
        self.native.status = 429
        self.native.reply = b'{"type":"error","error":{"type":"rate_limit_error","message":"limit"}}'
        self.native.reply_headers['Retry-After'] = '60'
        status, headers, body = self.call()
        self.assertEqual((status, body), (429, self.native.reply))
        self.assertEqual(headers.get('Retry-After'), '60')
        self.assertEqual(self.openrouter.requests, [])

    def test_upstream_redirect_is_not_followed_or_exposed_to_client(self):
        self.native.status = 307
        self.native.reply_headers['Location'] = f'http://127.0.0.1:{self.openrouter.server_port}/steal'
        status, headers, _ = self.call()
        self.assertEqual(status, 502)
        self.assertNotIn('Location', headers)
        self.assertEqual(self.openrouter.requests, [])

    def test_count_tokens_follows_native_route(self):
        self.assertEqual(self.call(path='/v1/messages/count_tokens')[0], 200)
        self.assertEqual(self.native.requests[0]['path'], '/v1/messages/count_tokens')

    def test_openrouter_count_tokens_is_explicitly_unsupported(self):
        self.assertEqual(self.call('or/vendor/coder', path='/v1/messages/count_tokens')[0], 404)
        self.assertEqual(self.native.requests, [])
        self.assertEqual(self.openrouter.requests, [])

    def test_models_are_local_prefixed_and_need_no_subscription_secret(self):
        status, _, body = self.call(method='GET', path='/v1/models?limit=1000',
                                    headers={'Authorization': ''})
        self.assertEqual(status, 200)
        self.assertEqual([m['id'] for m in json.loads(body)['data']],
                         ['or/vendor/coder', 'or/anthropic/claude-example'])
        self.assertEqual(self.native.requests + self.openrouter.requests, [])

    def test_unauthorized_local_request_is_rejected(self):
        self.assertEqual(self.call(authorize=False)[0], 401)
        self.assertEqual(self.native.requests + self.openrouter.requests, [])

    def test_browser_origin_and_foreign_host_are_rejected(self):
        for headers in ({'Origin': 'https://evil.example'}, {'Host': 'evil.example'},
                        {'x-local-router-token': 'wrong'}):
            with self.subTest(headers=headers):
                self.assertIn(self.call(headers=headers)[0], (401, 403))
        self.assertEqual(self.native.requests + self.openrouter.requests, [])

    def test_unknown_and_absolute_paths_are_not_forwarded(self):
        for path in ('/api/oauth/profile', 'https://evil.example/v1/messages', '//evil.example/v1/messages'):
            with self.subTest(path=path):
                self.assertIn(self.call(path=path, headers={
                    'Host': f'127.0.0.1:{self.server.server_port}'})[0], (400, 404))
        self.assertEqual(self.native.requests + self.openrouter.requests, [])

    def test_invalid_json_models_and_large_body_are_rejected(self):
        for body in (b'not json', b'[]', b'{}', b'{"model":null}',
                     b'{"model":"or/"}', b'{"model":"or/noslash"}'):
            with self.subTest(body=body):
                self.assertEqual(self.call(body=body)[0], 400)
        self.assertEqual(self.call(body=b'x' * 4097)[0], 413)
        self.assertEqual(self.native.requests + self.openrouter.requests, [])

    def test_hop_by_hop_headers_are_removed(self):
        self.call(headers={'Connection': 'x-private-hop', 'X-Private-Hop': 'secret'})
        self.assertNotIn('x-private-hop', self.native.requests[0]['headers'])

    def test_native_without_authentication_fails_closed(self):
        self.assertEqual(self.call(headers={'Authorization': ''})[0], 401)
        self.assertEqual(self.native.requests, [])

    def test_duplicate_native_authentication_is_rejected(self):
        body = b'{"model":"claude-test","messages":[]}'
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=2)
        self.addCleanup(conn.close)
        conn.putrequest('POST', '/v1/messages')
        conn.putheader('x-local-router-token', 'local-secret')
        conn.putheader('Authorization', 'Bearer one')
        conn.putheader('Authorization', 'Bearer two')
        conn.putheader('Content-Length', str(len(body)))
        conn.endheaders(body)
        response = conn.getresponse()
        self.assertEqual(response.status, 400)
        response.read()
        self.assertEqual(self.native.requests, [])

    def test_duplicate_lengths_and_chunked_requests_are_rejected(self):
        for extra in ([('Content-Length', '2'), ('Content-Length', '2')],
                      [('Content-Length', '2'), ('Transfer-Encoding', 'chunked')]):
            with self.subTest(extra=extra):
                conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=2)
                self.addCleanup(conn.close)
                conn.putrequest('POST', '/v1/messages')
                conn.putheader('x-local-router-token', 'local-secret')
                for name, value in extra:
                    conn.putheader(name, value)
                conn.endheaders(b'{}')
                response = conn.getresponse()
                self.assertIn(response.status, (400, 411))
                response.read()
        self.assertEqual(self.native.requests + self.openrouter.requests, [])

    def test_incomplete_body_returns_error_without_upstream_request(self):
        with socket.create_connection(('127.0.0.1', self.server.server_port), timeout=2) as conn:
            request = (f'POST /v1/messages HTTP/1.1\r\nHost: 127.0.0.1:{self.server.server_port}\r\n'
                       'x-local-router-token: local-secret\r\nContent-Length: 10\r\n\r\n{}')
            conn.sendall(request.encode())
            conn.shutdown(socket.SHUT_WR)
            response = http.client.HTTPResponse(conn)
            response.begin()
            self.assertEqual(response.status, 400)
            response.read()
        self.assertEqual(self.native.requests + self.openrouter.requests, [])

    def test_chunked_sse_delivers_decoded_events_before_end(self):
        self.openrouter.chunked = True
        self.openrouter.stream = True
        self.addCleanup(self.openrouter.release.set)
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=1)
        self.addCleanup(conn.close)
        conn.request('POST', '/v1/messages', body='{"model":"or/vendor/coder","messages":[]}',
                     headers={'x-local-router-token': 'local-secret'})
        response = conn.getresponse()
        self.assertEqual(response.readline(), b'event: ping\n')
        self.assertIsNone(response.getheader('Transfer-Encoding'))
        self.openrouter.release.set()
        self.assertEqual(response.read(), b'data: {"type":"ping"}\n\nevent: message_stop\n'
                                         b'data: {"type":"message_stop"}\n\n')

    def test_sse_first_event_arrives_before_upstream_finishes(self):
        self.openrouter.stream = True
        self.addCleanup(self.openrouter.release.set)
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=1)
        self.addCleanup(conn.close)
        body = json.dumps({'model': 'or/vendor/coder', 'stream': True, 'messages': []})
        conn.request('POST', '/v1/messages', body=body, headers={
            'x-local-router-token': 'local-secret', 'Content-Type': 'application/json'})
        response = conn.getresponse()
        self.assertEqual(response.status, 200)
        self.assertEqual(response.readline(), b'event: ping\n')
        self.assertFalse(self.openrouter.release.is_set())
        self.openrouter.release.set()
        self.assertIn(b'message_stop', response.read())


if __name__ == '__main__':
    unittest.main()
