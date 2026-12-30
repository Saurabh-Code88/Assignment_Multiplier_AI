"""Explicit real-browser smoke check. Run separately from the offline tests."""
import json
import secrets
from fastapi.testclient import TestClient
from main import app

JUSTDIAL = 'https://www.justdial.com/Hyderabad/Dr-Sarita-Rao-Tx-Hospitals-Near-Masjid-Uppal-Bus-Stand-Bharath-Nagar-Colony-Uppal/040PXX40-XX40-231215200040-Y2E1_BZDET'

if __name__ == '__main__':
    with TestClient(app) as client:
        response = client.post('/api/auth/signup', json={'email': f'smoke-{secrets.token_hex(4)}@example.com', 'password': secrets.token_urlsafe(24)})
        response.raise_for_status()
        headers = {'Authorization': 'Bearer ' + response.json()['access_token']}
        for url in ['https://example.com', JUSTDIAL]:
            response = client.post('/api/previews', headers=headers, json={'url': url})
            result = {'url': url, 'status': response.status_code, 'result': response.json()}
            if response.status_code == 201:
                image = client.get(f"/api/previews/{response.json()['id']}/image", headers=headers)
                assert image.content.startswith(b'\x89PNG\r\n\x1a\n')
                result['png_bytes'] = len(image.content)
            else:
                assert response.status_code in (422, 502, 504)
            print(json.dumps(result), flush=True)
            if url == 'https://example.com':
                assert response.status_code == 201, 'Baseline screenshot failed; inspect backend logs.'
