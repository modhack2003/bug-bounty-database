"""Regression tests for credential handling and the Bugcrowd API boundary."""

from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bugcrowd_api as api

TOKEN = 'Token fixture-key:fixture-secret'
IDENT = '01010101-0101-4101-a101-010101010101'
PUBLIC_URL = 'https://bugcrowd.com/engagements/example'
RECORD = {'id': 'bugcrowd:example', 'policy': {'url': PUBLIC_URL}, 'scope': {}}
PAGE = f"""
<link rel="canonical" href="{PUBLIC_URL}">
<div data-props='{{"engagementBriefUrl":"{PUBLIC_URL}","earlyFetchProps":{{"code":"example"}}}}'></div>
""".encode()


class BugcrowdTests(unittest.TestCase):
    def test_wizard_uses_hidden_input_and_validates_before_saving(self):
        output = StringIO()
        with (patch.dict(api.os.environ, {}, clear=True),
              patch('sys.stdin.isatty', return_value=True),
              patch('sys.stderr.isatty', return_value=True),
              patch.object(api, 'getpass', return_value=TOKEN),
              patch.object(api, 'read_url', return_value=b'{"data":[]}'),
              patch.object(api, 'save_token') as save,
              redirect_stdout(output)):
            api.setup()
            save.assert_called_once_with(TOKEN)
        self.assertNotIn(TOKEN, output.getvalue())

    def test_invalid_connection_does_not_replace_existing_token(self):
        with (patch.dict(api.os.environ, {}, clear=True),
              patch('sys.stdin.isatty', return_value=True),
              patch('sys.stderr.isatty', return_value=True),
              patch.object(api, 'getpass', return_value=TOKEN),
              patch.object(api, 'read_url', return_value=b'{"data":{}}'),
              patch.object(api, 'save_token') as save,
              redirect_stdout(StringIO()),
              self.assertRaises(api.BugcrowdError)):
            api.setup()
        save.assert_not_called()

    @unittest.skipIf(api.os.name == 'nt', 'POSIX file storage')
    def test_saved_token_can_be_rotated_and_forgotten(self):
        with TemporaryDirectory() as temp:
            secret = Path(temp) / 'scopefold' / 'bugcrowd.token'
            with patch.dict(api.os.environ, {}, clear=True), patch.object(api, 'credential_path', return_value=secret):
                self.assertIsNone(api.read_token())
                api.save_token(TOKEN)
                self.assertEqual(secret.stat().st_mode & 0o777, 0o600)
                self.assertEqual(api.read_token(), TOKEN)
                api.save_token('Token new-key:new-secret')
                self.assertEqual(api.read_token(), 'Token new-key:new-secret')
                secret.chmod(0o644)
                with self.assertRaisesRegex(api.BugcrowdError, 'private token storage'):
                    api.read_token()
                api.forget_token()
                self.assertIsNone(api.read_token())

    def test_unauthenticated_page_failure_stops_live_review(self):
        with (patch.object(api, 'read_token', return_value=TOKEN),
              patch.object(api, 'read_url', return_value=b'<html>Sign in</html>') as fetch,
              self.assertRaisesRegex(api.BugcrowdError, 'anonymous public')):
            api.review_engagement(RECORD, IDENT)
        fetch.assert_called_once_with(PUBLIC_URL, {'Accept': 'text/html'})

    def test_wrong_uuid_code_stops_before_reading_scope(self):
        engagement = {'data': {'id': IDENT, 'type': 'engagement', 'attributes': {'code': 'other'}}}
        with (patch.object(api, 'read_token', return_value=TOKEN),
              patch.object(api, 'read_url', side_effect=[PAGE, json.dumps(engagement)]) as fetch,
              self.assertRaisesRegex(api.BugcrowdError, 'could not match')):
            api.review_engagement(RECORD, IDENT)
        self.assertEqual(fetch.call_count, 2)

    def test_review_compares_only_metadata_and_counts(self):
        engagement = {'data': {'id': IDENT, 'type': 'engagement',
                               'attributes': {'code': 'example', 'state': 'in_progress'}}}
        scope = {'engagement_id': IDENT, 'last_updated_at': '2026-12-04T09:00:00Z',
                 'in_scope': [{'value': 'REDACTED_FIXTURE'}], 'out_of_scope': []}
        with (patch.object(api, 'read_token', return_value=TOKEN),
              patch.object(api, 'read_url', side_effect=[PAGE, json.dumps(engagement), json.dumps(scope)]) as fetch):
            result = api.review_engagement(RECORD, IDENT)
        self.assertEqual(result['live']['scope']['in_scope_count'], 1)
        self.assertIsNone(result['catalog']['in_scope_count'])
        self.assertNotIn('REDACTED_FIXTURE', json.dumps(result))
        self.assertNotIn(TOKEN, json.dumps(result))
        self.assertEqual(fetch.call_args_list[0].args, (PUBLIC_URL, {'Accept': 'text/html'}))
        for call in fetch.call_args_list[1:]:
            self.assertTrue(call.args[0].startswith(api.API + '/engagements/'))
            self.assertEqual(call.args[1]['Authorization'], TOKEN)

    def test_errors_redact_raw_detail(self):
        body = json.dumps({'errors': [{'code': 'insufficient_scope', 'detail': TOKEN}]}).encode()
        response = HTTPError(api.API, 403, TOKEN, {}, BytesIO(body))
        with (patch.object(api, 'read_url', side_effect=response),
              self.assertRaises(api.BugcrowdError) as raised):
            api.verify_connection(TOKEN)
        self.assertEqual(raised.exception.code, 'insufficient_scope')
        self.assertNotIn(TOKEN, str(raised.exception))

    def test_redirect_cannot_forward_authorization(self):
        self.assertIsNone(api.NoRedirect().redirect_request(
            None, None, 302, None, {}, 'https://example.com'))


if __name__ == '__main__':
    unittest.main()
