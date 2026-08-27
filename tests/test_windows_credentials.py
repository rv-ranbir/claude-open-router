import os
import unittest
from unittest.mock import patch
import uuid

import windows_credentials as credentials


class CredentialValidationTests(unittest.TestCase):
    def test_invalid_secret_is_rejected_before_storage_access(self):
        for value in ('', 'has space', 'line\nsecret', 'x' * 2561):
            with self.subTest(length=len(value)), patch.object(credentials, 'api') as api:
                with self.assertRaises(ValueError):
                    credentials.save_key(value)
                api.assert_not_called()

    def test_storage_failure_does_not_expose_secret(self):
        with patch.object(credentials, 'api') as api:
            api.return_value.CredWriteW.return_value = 0
            with self.assertRaises(ValueError) as exc:
                credentials.save_key('fake-key-not-for-output')
        self.assertNotIn('fake-key-not-for-output', str(exc.exception))


@unittest.skipUnless(os.name == 'nt' and os.environ.get('CLAUDE_ROUTER_TEST_CREDENTIALS') == '1',
                     'Opt-in Windows fake-credential integration check')
class NativeCredentialTests(unittest.TestCase):
    def test_fake_key_roundtrip_and_deletion_in_isolated_entry(self):
        target = 'ClaudeOpenRouter/Test/' + str(uuid.uuid4())
        try:
            self.assertIsNone(credentials.load_key(target=target))
            credentials.save_key('offline-fake-key', target=target)
            # Avoid printing either value in failure output.
            self.assertTrue(credentials.load_key(target=target) == 'offline-fake-key')
            credentials.delete_key(target=target)
            self.assertIsNone(credentials.load_key(target=target))
        finally:
            credentials.delete_key(target=target)
