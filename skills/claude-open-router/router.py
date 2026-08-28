"""Loopback-only prefix router. Never reads or stores Claude credentials."""

import copy
import hmac
import http.client
import json
import re
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

PREFIX = 'or/'
LOCAL_HEADER = 'x-local-router-token'
HOP_HEADERS = frozenset({
    'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
    'te', 'trailer', 'transfer-encoding', 'upgrade', 'host', 'content-length',
})


class RequestError(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


def validate_model(model):
    """Accept a provider/model ID, not a URL or a prefixed router ID."""
    if not isinstance(model, str) or not re.fullmatch(r'~?[A-Za-z0-9_.-]+/[A-Za-z0-9_.:/-]+', model):
        raise ValueError('OpenRouter models must be provider/model IDs')
    if model.startswith(PREFIX) or '..' in model or '//' in model:
        raise ValueError('Invalid OpenRouter model ID')
    return model


@dataclass(frozen=True)
class RouterConfig:
    openrouter_key: str = field(repr=False)
    local_token: str = field(repr=False)
    models: tuple = ()
    native_base: str = 'https://api.anthropic.com'
    openrouter_base: str = 'https://openrouter.ai/api'
    timeout: float = 180
    max_body: int = 32 * 1024 * 1024

    def __post_init__(self):
        for secret in (self.openrouter_key, self.local_token):
            if not secret or any(ord(c) < 33 or ord(c) > 126 for c in secret):
                raise ValueError('Router credentials must be nonempty printable ASCII without spaces')
        for model in self.models:
            validate_model(model)
        for base in (self.native_base, self.openrouter_base):
            parsed = urlsplit(base)
            # HTTP is permitted only for loopback integration tests. CLI upstreams
            # are fixed HTTPS endpoints and never read from request input.
            if (parsed.scheme != 'https' and not
                    (parsed.scheme == 'http' and parsed.hostname == '127.0.0.1')):
                raise ValueError('Upstreams must use HTTPS (or loopback HTTP for tests)')
            if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
                raise ValueError('Invalid upstream base URL')
        if self.timeout <= 0 or self.max_body <= 0:
            raise ValueError('Timeout and body limit must be positive')


def portable_content(content):
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        raise RequestError(400, 'Unsupported message content for a non-Claude model')
    result = []
    for original in content:
        if not isinstance(original, dict):
            raise RequestError(400, 'Content blocks must be objects')
        block = copy.deepcopy(original)
        kind = block.get('type')
        if kind in ('thinking', 'redacted_thinking'):
            continue
        if kind not in ('text', 'image', 'document', 'tool_use', 'tool_result'):
            raise RequestError(400, 'Unsupported content for a non-Claude model; '
                               'use native Claude or start with ENABLE_TOOL_SEARCH=false')
        block.pop('cache_control', None)
        if kind == 'tool_use':
            block.pop('caller', None)
        if kind == 'tool_result' and 'content' in block:
            block['content'] = portable_content(block['content'])
        # file_id refers to Anthropic-hosted data that another provider cannot read.
        if kind in ('image', 'document'):
            source = block.get('source')
            if not isinstance(source, dict):
                raise RequestError(400, 'Media source must be an object')
            if source.get('type') == 'file':
                raise RequestError(400, 'Anthropic file references cannot be transferred to another provider')
        result.append(block)
    return result


def openrouter_body(payload):
    result = copy.deepcopy(payload)
    model = result['model'][len(PREFIX):]
    try:
        validate_model(model)
    except ValueError as exc:
        raise RequestError(400, str(exc)) from None
    result['model'] = model
    result.pop('metadata', None)
    if model.lstrip('~').startswith('anthropic/'):
        return result, True

    # Avoid sending Claude-specific controls and opaque reasoning to other models.
    # Do not flatten messages, invent tool results, or silently discard tool data.
    for key in ('thinking', 'context_management', 'cache_control'):
        result.pop(key, None)
    if isinstance(result.get('output_config'), dict):
        result['output_config'].pop('effort', None)
        if not result['output_config']:
            result.pop('output_config')
    messages = result.get('messages', [])
    if not isinstance(messages, list):
        raise RequestError(400, 'messages must be an array')
    for message in messages:
        if not isinstance(message, dict) or 'content' not in message:
            raise RequestError(400, 'Each message must contain content')
        message['content'] = portable_content(message['content'])
        if not message['content']:
            raise RequestError(400, 'A message has no portable content after removing thinking; '
                               'switch after a completed assistant turn')
    if 'system' in result:
        result['system'] = portable_content(result['system'])
    tools = result.get('tools', [])
    if not isinstance(tools, list):
        raise RequestError(400, 'tools must be an array')
    for tool in tools:
        if (not isinstance(tool, dict) or tool.get('type', 'custom') != 'custom'
                or 'name' not in tool or 'input_schema' not in tool):
            raise RequestError(400, 'Server-side tools require native Claude; '
                               'only standard function tools are portable')
        for key in ('defer_loading', 'cache_control', 'strict', 'eager_input_streaming'):
            tool.pop(key, None)
    return result, False


def filtered_headers(headers):
    connection_tokens = {value.strip().lower()
                         for line in headers.get_all('Connection', []) for value in line.split(',')}
    excluded = HOP_HEADERS | connection_tokens | {LOCAL_HEADER, 'accept-encoding'}
    result = {}
    for name, value in headers.items():
        lower = name.lower()
        if lower not in excluded:
            result[lower] = result[lower] + ',' + value if lower in result else value
    result['Accept-Encoding'] = 'identity'
    return result


class RouterHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'LocalModelRouter/0.1'
    sys_version = ''

    def log_message(self, *_):
        # BaseHTTPRequestHandler logs request URLs by default. Do not log them,
        # headers, bodies, upstream errors, or credentials.
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def json_response(self, status, payload):
        body = json.dumps(payload, separators=(',', ':')).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)
        self.close_connection = True

    def error_response(self, status, message):
        self.json_response(status, {'type': 'error', 'error': {
            'type': 'invalid_request_error' if status < 500 else 'api_error', 'message': message}})

    def authorize(self):
        if self.headers.get('Origin') is not None or self.headers.get('Referer') is not None:
            raise RequestError(403, 'Browser-origin requests are not accepted')
        hosts = self.headers.get_all('Host', [])
        if hosts != [f'127.0.0.1:{self.server.server_port}']:
            raise RequestError(403, 'Invalid local Host header')
        tokens = self.headers.get_all(LOCAL_HEADER, [])
        if len(tokens) != 1 or not hmac.compare_digest(tokens[0], self.server.config.local_token):
            raise RequestError(401, 'Local router authentication required')
        if any(len(self.headers.get_all(name, [])) > 1 for name in ('Authorization', 'x-api-key')):
            raise RequestError(400, 'Duplicate authentication headers are not accepted')

    def handle_request(self):
        self._response_started = False
        try:
            self.authorize()
            target = urlsplit(self.path)
            if target.scheme or target.netloc or target.fragment:
                raise RequestError(400, 'Only local relative request paths are accepted')
            path = target.path
            if self.command == 'HEAD' and path == '/api/hello':
                self.json_response(200, {})
            elif self.command == 'GET' and path == '/health':
                self.json_response(200, {'status': 'ok', 'automatic_fallback': False})
            elif self.command == 'GET' and path == '/v1/models':
                ids = [PREFIX + model for model in self.server.config.models]
                self.json_response(200, {'data': [
                    {'id': model, 'type': 'model', 'display_name': 'OpenRouter: ' + model[len(PREFIX):]}
                    for model in ids], 'has_more': False,
                    'first_id': ids[0] if ids else None, 'last_id': ids[-1] if ids else None})
            elif self.command == 'POST' and path in ('/v1/messages', '/v1/messages/count_tokens'):
                self.forward_message(path)
            else:
                raise RequestError(404, 'This local router exposes only model inference and discovery')
        except RequestError as exc:
            if not self._response_started:
                self.error_response(exc.status, exc.message)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True
        except (OSError, http.client.HTTPException):
            if not self._response_started:
                self.error_response(502, 'Upstream connection failed; no provider fallback was attempted')
            self.close_connection = True
        except (ValueError, TypeError, RecursionError):
            if not self._response_started:
                self.error_response(400, 'Invalid request data')
            self.close_connection = True

    do_POST = handle_request
    do_GET = handle_request
    do_HEAD = handle_request
    do_OPTIONS = handle_request

    def read_body(self):
        lengths = self.headers.get_all('Content-Length', [])
        if self.headers.get('Transfer-Encoding') is not None:
            raise RequestError(400, 'Chunked request bodies are not supported')
        if len(lengths) != 1 or not re.fullmatch(r'[0-9]+', lengths[0]):
            raise RequestError(411, 'Exactly one valid Content-Length is required')
        length = int(lengths[0])
        if length > self.server.config.max_body:
            raise RequestError(413, 'Request exceeds the router body limit')
        if self.headers.get('Content-Encoding', 'identity').lower() != 'identity':
            raise RequestError(415, 'Compressed request bodies are not supported')
        body = self.rfile.read(length)
        if len(body) != length:
            raise RequestError(400, 'Incomplete request body')
        return body

    def forward_message(self, path):
        body = self.read_body()
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeDecodeError):
            raise RequestError(400, 'Request body must be valid JSON') from None
        if not isinstance(payload, dict) or not isinstance(payload.get('model'), str) or not payload['model'].strip():
            raise RequestError(400, 'A nonempty model string is required')
        config = self.server.config
        if payload['model'].startswith(PREFIX):
            transformed, is_claude = openrouter_body(payload)
            if path == '/v1/messages/count_tokens':
                raise RequestError(404, 'OpenRouter token counting is not implemented; use client fallback')
            base = config.openrouter_base
            body = json.dumps(transformed, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
            # Deliberate allowlist: no inbound credential, cookie, account header,
            # or arbitrary custom header may cross to OpenRouter.
            headers = {'Authorization': 'Bearer ' + config.openrouter_key,
                       'Content-Type': 'application/json', 'Accept-Encoding': 'identity',
                       'anthropic-version': self.headers.get('anthropic-version', '2023-06-01')}
            if is_claude:
                beta = ','.join(value.strip() for value in self.headers.get('anthropic-beta', '').split(',')
                                if value.strip() and not value.strip().lower().startswith('oauth-'))
                if beta:
                    headers['anthropic-beta'] = beta
        else:
            if not self.headers.get('Authorization') and not self.headers.get('x-api-key'):
                raise RequestError(401, 'No native credential received; log in with Claude Code directly')
            base = config.native_base
            headers = filtered_headers(self.headers)
        headers['Content-Length'] = str(len(body))
        self.proxy(base, headers, body)

    def proxy(self, base, headers, body):
        parsed = urlsplit(base)
        connection_type = http.client.HTTPSConnection if parsed.scheme == 'https' else http.client.HTTPConnection
        conn = connection_type(parsed.hostname, parsed.port, timeout=self.server.config.timeout)
        # http.client does not follow redirects and verifies HTTPS certificates by default.
        try:
            conn.request('POST', parsed.path.rstrip('/') + self.path, body=body, headers=headers)
            response = conn.getresponse()
            if 300 <= response.status < 400:
                raise RequestError(502, 'Upstream redirects are blocked to protect credentials')
            self.send_response(response.status)
            excluded = HOP_HEADERS | {'set-cookie'}
            excluded |= {v.strip().lower() for v in response.getheader('Connection', '').split(',')}
            for name, value in response.getheaders():
                if name.lower() not in excluded:
                    self.send_header(name, value)
            # Close-delimited response lets us relay decoded HTTP chunks without
            # buffering SSE or relying on the upstream's original framing.
            self.send_header('Connection', 'close')
            self.end_headers()
            self._response_started = True
            self.close_connection = True
            while True:
                chunk = response.read1(65536)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        finally:
            conn.close()


class RouterServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # Suppress tracebacks that might contain request-controlled information.
        pass


def create_server(config):
    server = RouterServer(('127.0.0.1', 0), RouterHandler)
    server.config = config
    return server
