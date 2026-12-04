"""Read public program metadata through Bugcrowd's optional Hacker API."""

from datetime import datetime, timezone
from getpass import GetPassWarning, getpass
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import stat
import sys
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID
import warnings


API = 'https://hacker-api.bugcrowd.com/v1'
WEBSITE = 'https://bugcrowd.com'
CREDENTIALS = WEBSITE + '/settings/api_credentials'
ENV = 'BUGCROWD_HACKER_API_TOKEN'
MAX_RESPONSE = 4 * 1024 * 1024
STATES = {'launching', 'launch_paused', 'in_progress', 'in_progress_paused',
          'finalizing', 'completed', 'cancelling'}
KNOWN_ERRORS = {
    'invalid_token': 'Bugcrowd rejected the token. Copy the complete value from API Credentials.',
    'token_expired': 'The Bugcrowd token expired. Run setup with a new token.',
    'token_revoked': 'The Bugcrowd token was revoked. Run setup with a new token.',
    'hacker_api_disabled': 'Bugcrowd has not enabled Hacker API access for this account.',
    'identity_not_verified': 'Verify your identity in Bugcrowd before connecting.',
    'insufficient_scope': 'Create a token with the read:engagement_list scope.',
    'user_banned': 'Bugcrowd denied Hacker API access for this account.',
    'scope_not_published': 'Bugcrowd has not published scope for this engagement.',
    'not_found': 'Bugcrowd could not find this engagement for the account.',
}


class BugcrowdError(ValueError):
    """A message safe to show without request headers or raw response content."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# Use direct, certificate-verified HTTPS. A redirect never receives the token.
OPENER = build_opener(ProxyHandler({}), NoRedirect())


def validated_token(token):
    if not re.fullmatch(r'Token [!-~]{1,512}:[!-~]{1,512}', token or ''):
        raise BugcrowdError('invalid_token', 'Copy the complete Bugcrowd value, including the Token prefix.')
    return token


def credential_path():
    return Path.home() / '.config' / 'scopefold' / 'bugcrowd.token'


def check_private_directory(path):
    directory = path.lstat()
    if not stat.S_ISDIR(directory.st_mode) or directory.st_uid != os.getuid() or directory.st_mode & 0o077:
        raise BugcrowdError('unsafe_storage', 'The Scopefold credential directory must be private to your local user.')


def read_token():
    if ENV in os.environ:
        return validated_token(os.environ[ENV])
    if os.name == 'nt':
        token = saved_windows_token()
        return validated_token(token) if token is not None else None
    path = credential_path()
    try:
        check_private_directory(path.parent)
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as incoming:
            info = os.fstat(incoming.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise BugcrowdError('unsafe_storage', 'Run Bugcrowd setup to restore private token storage.')
            return validated_token(incoming.read(2048).decode('ascii'))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError):
        raise BugcrowdError('storage_error', 'Scopefold could not read the saved Bugcrowd token.') from None


def windows_keyring():
    try:
        from keyring.backends.Windows import WinVaultKeyring
        vault = WinVaultKeyring()
        vault.persist = 'local machine'
        return vault
    except ImportError:
        raise BugcrowdError('storage_error', 'Install requirements-mcp.txt to use Windows Credential Manager.') from None


def saved_windows_token():
    try:
        return windows_keyring().get_password('Scopefold Bugcrowd', 'hacker-api')
    except Exception:
        raise BugcrowdError('storage_error', 'Scopefold could not open the Windows Bugcrowd credential.') from None


def save_token(token):
    if os.name == 'nt':
        try:
            windows_keyring().set_password('Scopefold Bugcrowd', 'hacker-api', token)
        except Exception:
            raise BugcrowdError('storage_error', 'Scopefold could not save to Windows Credential Manager.') from None
        return
    path = credential_path()
    temporary = None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        check_private_directory(path.parent)
        with NamedTemporaryFile(dir=path.parent, delete=False) as outgoing:
            temporary = Path(outgoing.name)
            outgoing.write(token.encode('ascii'))
        temporary.replace(path)
    except OSError:
        raise BugcrowdError('storage_error', 'Scopefold could not save the Bugcrowd token.') from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def forget_token():
    if os.name == 'nt':
        try:
            vault = windows_keyring()
            if vault.get_password('Scopefold Bugcrowd', 'hacker-api') is not None:
                vault.delete_password('Scopefold Bugcrowd', 'hacker-api')
        except Exception:
            raise BugcrowdError('storage_error', 'Scopefold could not remove the Windows Bugcrowd credential.') from None
        return
    path = credential_path()
    try:
        check_private_directory(path.parent)
        path.unlink(missing_ok=True)
    except FileNotFoundError:
        pass
    except OSError:
        raise BugcrowdError('storage_error', 'Scopefold could not remove the saved Bugcrowd token.') from None


def api_error(error):
    if error.code == 429:
        delay = error.headers.get('Retry-After', '')
        message = f'Bugcrowd rate limit reached. Retry in {delay} seconds.' if re.fullmatch(r'[0-9]{1,6}', delay) else (
            'Bugcrowd rate limit reached. Retry later.')
        return BugcrowdError('rate_limited', message)
    try:
        code = json.loads(error.read(8192))['errors'][0]['code']
    except (ValueError, KeyError, TypeError, IndexError, OSError, TimeoutError):
        code = None
    if isinstance(code, str) and code in KNOWN_ERRORS:
        return BugcrowdError(code, KNOWN_ERRORS[code])
    return BugcrowdError('api_error', f'Bugcrowd returned HTTP {error.code}.')


def read_url(url, headers):
    request = Request(url, headers=headers, method='GET')
    with OPENER.open(request, timeout=8) as response:
        content = response.read(MAX_RESPONSE + 1)
    if len(content) > MAX_RESPONSE:
        raise BugcrowdError('unexpected_response', 'Bugcrowd returned a response larger than expected.')
    return content


def api_get(path, token):
    try:
        response = json.loads(read_url(API + path, {'Accept': 'application/json',
                                                     'Authorization': validated_token(token)}))
        if isinstance(response, dict):
            return response
    except HTTPError as error:
        with error:
            raise api_error(error) from None
    except (URLError, OSError, TimeoutError):
        raise BugcrowdError('network_error', 'Could not reach the Bugcrowd Hacker API over HTTPS.') from None
    except (ValueError, UnicodeError):
        pass
    raise BugcrowdError('unexpected_response', 'Bugcrowd returned an unexpected response.')


def verify_connection(token=None):
    token = read_token() if token is None else token
    if token is None:
        raise BugcrowdError('not_configured', 'Run catalog.py bugcrowd setup in a local terminal.')
    response = api_get('/engagements?limit=1', token)
    if not isinstance(response.get('data'), list):
        raise BugcrowdError('unexpected_response', 'Bugcrowd did not return an engagement list.')
    return {'status': 'connected'}


def setup():
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise BugcrowdError('terminal_required', 'Run setup yourself in a local terminal with hidden input.')
    if ENV in os.environ:
        raise BugcrowdError('env_override', f'This terminal already sets {ENV}. Clear it before saving a local token.')
    print(f'Open {CREDENTIALS}')
    print('Create a token with an expiry date and only the read:engagement_list scope.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', GetPassWarning)
            token = validated_token(getpass('Paste the full Bugcrowd token (hidden): ').strip())
    except (EOFError, KeyboardInterrupt):
        raise BugcrowdError('cancelled', 'Bugcrowd token setup was cancelled.') from None
    except GetPassWarning:
        raise BugcrowdError('terminal_required', 'Hidden input is unavailable in this terminal.') from None
    verify_connection(token)
    save_token(token)
    print('Bugcrowd connected and saved for this local user.')


class EngagementPage(HTMLParser):
    def __init__(self, url, code):
        super().__init__()
        self.url = url
        self.code = code
        self.canonical = False
        self.engagement = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.canonical |= tag == 'link' and attrs.get('rel') == 'canonical' and attrs.get('href') == self.url
        if tag != 'div' or not attrs.get('data-props'):
            return
        try:
            props = json.loads(attrs['data-props'])
            self.engagement |= (props['engagementBriefUrl'] == self.url
                                and props['earlyFetchProps']['code'] == self.code)
        except (ValueError, KeyError, TypeError):
            pass


def public_code(url):
    parsed = urlsplit(url)
    match = re.fullmatch(r'/engagements/([a-zA-Z0-9_-]{1,180})/?', parsed.path)
    if parsed.scheme == 'https' and parsed.netloc == 'bugcrowd.com' and match:
        return match[1]
    return None


def verify_public_page(code):
    url = f'{WEBSITE}/engagements/{code}'
    page = EngagementPage(url, code)
    try:
        # This anonymous request verifies public visibility before any authenticated lookup.
        page.feed(read_url(url, {'Accept': 'text/html'}).decode('utf-8', errors='replace'))
    except (HTTPError, URLError, OSError, TimeoutError, BugcrowdError):
        raise BugcrowdError('public_page_unverified', 'Could not verify the anonymous public Bugcrowd brief.') from None
    if not (page.canonical and page.engagement):
        raise BugcrowdError('public_page_unverified', 'Could not verify the anonymous public Bugcrowd brief.')


def timestamp(value):
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
            if parsed.tzinfo is not None:
                return parsed.isoformat()
        except ValueError:
            pass
    return None


def review_engagement(record, engagement_id):
    code = public_code(record['policy']['url'])
    if not code:
        raise BugcrowdError('public_page_unverified', 'This catalog record has no canonical Bugcrowd engagement link.')
    try:
        ident = str(UUID(engagement_id))
    except (ValueError, AttributeError):
        raise BugcrowdError('invalid_engagement_id', 'Provide the exact Bugcrowd engagement UUID.') from None
    token = read_token()
    if token is None:
        raise BugcrowdError('not_configured', 'Run catalog.py bugcrowd setup in a local terminal.')
    verify_public_page(code)
    path = f'/engagements/{ident}'
    engagement = api_get(path, token).get('data')
    attributes = engagement.get('attributes') if isinstance(engagement, dict) else None
    if not (isinstance(attributes, dict) and engagement.get('id') == ident
            and engagement.get('type') == 'engagement' and attributes.get('code') == code):
        raise BugcrowdError('engagement_mismatch', 'Bugcrowd could not match that UUID to the named public catalog record.')
    state = attributes.get('state')
    harbor = attributes.get('safe_harbor_status')
    live = {
        'checked_at': datetime.now(timezone.utc).isoformat(),
        'state': state if isinstance(state, str) and state in STATES else None,
        'safe_harbor': harbor if harbor in ('none', 'partial', 'full') else None,
        'scope': None,
    }
    try:
        scope = api_get(path + '/scope', token)
    except BugcrowdError as error:
        if error.code != 'scope_not_published':
            raise
        live['scope_status'] = error.code
    else:
        if scope.get('engagement_id') != ident or not all(
            isinstance(scope.get(key), list) for key in ('in_scope', 'out_of_scope')
        ):
            raise BugcrowdError('unexpected_response', 'Bugcrowd did not return the expected scope summary.')
        live['scope'] = {'published_at': timestamp(scope.get('last_updated_at')),
                         'in_scope_count': len(scope['in_scope']), 'out_of_scope_count': len(scope['out_of_scope'])}
        live['scope_status'] = 'published'
    return {'status': 'found', 'program_id': record['id'], 'policy_url': record['policy']['url'],
            'live': live, 'catalog': {
                'policy_checked_at': record['policy'].get('review', {}).get('checked_at'),
                'safe_harbor': record['policy'].get('safe_harbor'),
                'scope_checked_at': record['scope'].get('source_checked_at'),
                'in_scope_count': record['scope'].get('in_scope_count'),
                'out_of_scope_count': record['scope'].get('out_of_scope_count'),
            }}
