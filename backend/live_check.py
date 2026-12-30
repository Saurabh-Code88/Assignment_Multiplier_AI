"""Explicit real-browser smoke check. Run separately from the offline tests."""
import json
import secrets
from fastapi.testclient import TestClient
from main import app

JUSTDIAL = 'https://www.justdial.com/Hyderabad/Dr-Sarita-Rao-Tx-Hospitals-Near-Masjid-Uppal-Bus-Stand-Bharath-Nagar-Colony-Uppal/040PXX40-XX40-231215200040-Y2E1_BZDET'

if __name__ == '__main__':
    with TestClient(app) as client:
        credentials = {'email': f'smoke-{secrets.token_hex(4)}@example.com', 'password': secrets.token_urlsafe(24)}
        response = client.post('/api/auth/signup', json=credentials)
        response.raise_for_status()
        headers = {'Authorization': 'Bearer ' + response.json()['access_token']}
        for url in ['https://example.com', JUSTDIAL]:
            before = client.get('/api/previews', headers=headers).json()
            response = client.post('/api/previews', headers=headers, json={'url': url})
            result = {'url': url, 'status': response.status_code, 'result': response.json()}
            if response.status_code == 201:
                image = client.get(f"/api/previews/{response.json()['id']}/image", headers=headers)
                assert image.content.startswith(b'\x89PNG\r\n\x1a\n')
                result['png_bytes'] = len(image.content)
                # Discard the old session and check the same bytes with a fresh login.
                login = client.post('/api/auth/login', json=credentials)
                login.raise_for_status()
                headers = {'Authorization': 'Bearer ' + login.json()['access_token']}
                saved = client.get('/api/previews', headers=headers).json()
                assert any(row['id'] == response.json()['id'] for row in saved)
                assert client.get(f"/api/previews/{response.json()['id']}/image", headers=headers).content == image.content
                result['persisted_after_login'] = True
            else:
                assert response.status_code in (422, 502, 504)
                assert client.get('/api/previews', headers=headers).json() == before
            print(json.dumps(result), flush=True)
            if url == 'https://example.com':
                assert response.status_code == 201, 'Baseline screenshot failed; inspect backend logs.'
