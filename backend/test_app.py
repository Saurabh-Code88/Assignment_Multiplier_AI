import os
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

os.environ['JWT_SECRET'] = 'test-secret-only-not-for-production-123456789'
os.environ['DATABASE_PATH'] = str(Path(tempfile.mkdtemp()) / 'test.db')
import main
from fastapi.testclient import TestClient
from security import validate_url, public_addresses
import pytest
import asyncio
import sys
from playwright.async_api import Error as BrowserError


def auth(client, email):
    response = client.post('/api/auth/signup', json={'email': email, 'password': 'a-secure-password'})
    assert response.status_code == 201
    return {'Authorization': 'Bearer ' + response.json()['access_token']}


def test_auth_ownership_and_persistence():
    with TestClient(main.app) as client:
        first = auth(client, 'first@example.com')
        second = auth(client, 'second@example.com')
        assert client.post('/api/auth/signup', json={'email': 'FIRST@example.com', 'password': 'a-secure-password'}).status_code == 409
        assert client.post('/api/auth/login', json={'email': 'first@example.com', 'password': 'wrong-password'}).status_code == 401
        assert client.post('/api/auth/signup', json={'email': 'invalid', 'password': 'short'}).status_code == 422
        assert client.get('/api/previews').status_code in (401, 403)
        assert client.get('/api/previews', headers={'Authorization': 'Bearer invalid'}).status_code == 401
        with patch('main.validate_url', return_value='https://example.com'), patch('main.capture', new=AsyncMock(return_value=b'test-image-bytes')):
            response = client.post('/api/previews', headers=first, json={'url': 'https://example.com'})
        assert response.status_code == 201
        preview_id = response.json()['id']
        assert len(client.get('/api/previews', headers=first).json()) == 1
        assert client.get('/api/previews', headers=second).json() == []
        assert client.get(f'/api/previews/{preview_id}/image', headers=second).status_code == 404
        assert client.get(f'/api/previews/{preview_id}/image', headers=first).content == b'test-image-bytes'
        login = client.post('/api/auth/login', json={'email': 'first@example.com', 'password': 'a-secure-password'})
        fresh = {'Authorization': 'Bearer ' + login.json()['access_token']}
        assert client.get('/api/previews', headers=fresh).json()[0]['id'] == preview_id
        with main.database() as db:
            assert db.execute('SELECT password_hash FROM users LIMIT 1').fetchone()[0].startswith('$argon2id$')
        with patch('main.validate_url', return_value='https://example.com'), patch('main.capture', new=AsyncMock(side_effect=RuntimeError('blocked'))):
            assert client.post('/api/previews', headers=first, json={'url': 'https://example.com'}).status_code == 502
        assert len(client.get('/api/previews', headers=first).json()) == 1
    with TestClient(main.app) as client:
        assert len(client.get('/api/previews', headers=first).json()) == 1


@pytest.mark.parametrize('url', ['http://127.0.0.1', 'http://[::1]', 'http://169.254.169.254', 'http://10.0.0.1', 'file:///etc/passwd', 'http://user:pass@example.com', 'http://example.com:8080', 'http://127.1', 'http://2130706433'])
def test_unsafe_urls(url):
    with pytest.raises((ValueError, OSError)):
        validate_url(url)


def test_mixed_public_private_dns_rejected():
    with patch('security.socket.getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443)), (2, 1, 6, '', ('127.0.0.1', 443))]):
        with pytest.raises(ValueError):
            public_addresses('mixed.example', 443)


def test_browser_transport_failure_uses_firefox():
    attempt = AsyncMock(side_effect=[BrowserError('ERR_HTTP2_PROTOCOL_ERROR'), b'png'])
    with patch('main.capture_with_browser', attempt):
        assert asyncio.run(main.capture('https://example.com')) == b'png'
    assert [call.args[1] for call in attempt.call_args_list] == ['chromium', 'firefox']


def test_access_restrictions_do_not_trigger_fallback():
    attempt = AsyncMock(side_effect=main.HTTPException(422, 'Website requires verification'))
    with patch('main.capture_with_browser', attempt), pytest.raises(main.HTTPException):
        asyncio.run(main.capture('https://example.com'))
    assert attempt.await_count == 1


def test_both_browser_failures_propagate():
    attempt = AsyncMock(side_effect=BrowserError('Transport failed'))
    with patch('main.capture_with_browser', attempt), pytest.raises(BrowserError):
        asyncio.run(main.capture('https://example.com'))
    assert attempt.await_count == 2


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows Selector/Proactor regression')
def test_selector_server_uses_subprocess_compatible_worker():
    async def spawn_probe(url):
        assert isinstance(asyncio.get_running_loop(), asyncio.ProactorEventLoop)
        process = await asyncio.create_subprocess_exec(sys.executable, '-c', 'pass')
        assert await process.wait() == 0
        return b'worker-ok'

    # Reproduce Uvicorn reload's loop rather than the usual asyncio.run default.
    with patch('main.capture_async', side_effect=spawn_probe):
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            assert runner.run(main.capture('https://example.com')) == b'worker-ok'
