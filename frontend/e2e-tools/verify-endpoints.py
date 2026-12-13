"""Verify /api/state and /api/report endpoints work with real fixture DBs."""

from __future__ import annotations

import http.client
import http.cookiejar
import json
import time
from http.cookies import SimpleCookie
from pathlib import Path
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.server import server

DB_NAME = 'kasir-shift_c80827de.sqlite'
DB_PATH = str(Path(f'C:/capstone/cihuy-web/.local/test/{DB_NAME}'))

cj = http.cookiejar.CookieJar()


def request(method: str, path: str, body: dict | None = None,
            extra_headers: dict | None = None, origin: str = 'http://localhost:5173'):
    """Send an HTTP request with automatic cookie handling."""
    conn = http.client.HTTPConnection('127.0.0.1', 8799, timeout=10)
    headers = {
        'Origin': origin,
        'Accept': 'application/json',
    }
    if extra_headers:
        headers.update(extra_headers)
    cookie_str = '; '.join(f'{c.name}={c.value}' for c in cj)
    if cookie_str:
        headers['Cookie'] = cookie_str

    data = json.dumps(body).encode() if body is not None else None
    if data:
        headers['Content-Type'] = 'application/json'
        headers['Content-Length'] = str(len(data))

    conn.request(method, path, body=data, headers=headers)
    resp = conn.getresponse()
    body_text = resp.read().decode()

    set_cookie = resp.headers.get_all('Set-Cookie') or []
    for cookie_header in set_cookie:
        sc = SimpleCookie()
        sc.load(cookie_header)
        for key, morsel in sc.items():
            cj.set_cookie(http.cookiejar.Cookie(
                version=0, name=key, value=morsel.value,
                port=None, port_specified=False,
                domain='127.0.0.1', domain_specified=False, domain_initial_dot=False,
                path='/', path_specified=True,
                secure=False, expires=None, discard=True,
                comment=None, comment_url=None, rest={},
                rfc2109=False,
            ))

    try:
        parsed = json.loads(body_text) if body_text else {}
    except Exception:
        parsed = {'raw': body_text}
    conn.close()
    return resp.status, parsed


# Start backend on port 8799
backend_http = server(8799, DB_PATH)
thread = threading.Thread(target=backend_http.serve_forever, daemon=True)
thread.start()
time.sleep(0.5)

# 1. Get CSRF token (anonymous)
status, body = request('GET', '/api/csrf-token')
print(f'1. GET /api/csrf-token (anonymous): {status} {body}')
assert status == 200, f'Expected 200, got {status}'
csrf_preauth = body.get('csrf_token')
assert csrf_preauth, 'Expected csrf_token'
print(f'   csrf_token: {csrf_preauth[:20]}...')

# 2. Login as kasir
status, body = request('POST', '/api/login', {
    'user': 'e2e.kasir',
    'password': 'kasir_pass_test_fixture_2026',
}, extra_headers={'X-CSRF-Token': csrf_preauth})
print(f'2. POST /api/login (kasir): {status} {body}')
assert status == 200, f'Expected 200, got {status}'
assert body.get('ok') is True
assert body.get('user') == 'e2e.kasir'
assert body.get('role') == 'kasir'

# 3. Get session
status, body = request('GET', '/api/session')
print(f'3. GET /api/session: {status} {body}')
assert status == 200
assert body.get('ok') is True

# 4. Get CSRF token (authenticated)
status, body = request('GET', '/api/csrf-token')
print(f'4. GET /api/csrf-token (authenticated): {status} {body}')
assert status == 200
csrf_token = body.get('csrf_token')
assert csrf_token

# 5. POST /api/state
status, body = request('POST', '/api/state', {}, extra_headers={'X-CSRF-Token': csrf_token})
print(f'5. POST /api/state: {status}')
print(f'   {json.dumps(body, indent=2)[:600]}')
assert status == 200
assert body.get('ok') is True
assert body.get('branch') == 'PLAJU'
assert body.get('role') == 'kasir'
assert body.get('active') is not None
assert body.get('active', {}).get('user') == 'e2e.kasir'
assert body.get('stock') is not None
print(f'   stock: {body.get("stock")}, active user: {body.get("active", {}).get("user")}')

# 6. POST /api/report as kasir (should be 403)
status, body = request('POST', '/api/report', {'period': 'today'}, extra_headers={'X-CSRF-Token': csrf_token})
print(f'6. POST /api/report (kasir, should be 403): {status} {body}')
assert status == 403, f'Expected 403, got {status}'

# Now test as owner — need fresh preauth CSRF token and clean cookie jar
cj.clear()
status, body = request('GET', '/api/csrf-token')
print(f'   Fresh preauth: {status} {body.get("csrf_token", "")[:20]}...')
csrf_preauth = body.get('csrf_token')

status, body = request('POST', '/api/login', {
    'user': 'e2e.owner',
    'password': 'owner_pass_test_fixture_2026',
}, extra_headers={'X-CSRF-Token': csrf_preauth})
print(f'7. POST /api/login (owner): {status} {body}')
assert status == 200

# Get CSRF as owner
status, body = request('GET', '/api/csrf-token')
csrf_token = body.get('csrf_token')

# POST /api/report as owner
status, body = request('POST', '/api/report', {'date': '2026-12-12'}, extra_headers={'X-CSRF-Token': csrf_token})
print(f'8. POST /api/report (owner): {status}')
print(f'   {json.dumps(body, indent=2)[:600]}')
assert status == 200
assert body.get('ok') is True
report = body.get('report')
assert report is not None
assert 'tunai' in report
assert 'qr' in report
assert 'total' in report
assert report.get('count') >= 0
print(f'   report: tunai={report.get("tunai")}, qr={report.get("qr")}, total={report.get("total")}, count={report.get("count")}')

# 9. Logout
status, body = request('POST', '/api/logout', {}, extra_headers={'X-CSRF-Token': csrf_token})
print(f'9. POST /api/logout: {status} {body}')
assert status == 200

# 10. Session should be 401 after logout
status, body = request('GET', '/api/session')
print(f'10. GET /api/session (after logout, should be 401): {status} {body}')
assert status == 401

print()
print('ALL ENDPOINT VERIFICATIONS PASSED')

backend_http.shutdown()
backend_http.server_close()
thread.join(timeout=5)