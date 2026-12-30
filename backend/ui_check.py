"""Browser acceptance test; run with the backend and Vite dev server running."""
import secrets
import os
from playwright.sync_api import sync_playwright, expect


if __name__ == '__main__':
    target = os.getenv('UI_CAPTURE_URL', 'https://example.com')
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 1280, 'height': 900})
        errors = []
        page.on('pageerror', lambda err: errors.append(str(err)))
        page.goto('http://localhost:5173')
        page.get_by_role('button', name='Create an account', exact=True).click()
        email = f'ui-{secrets.token_hex(4)}@example.com'
        page.get_by_label('Email address').fill(email)
        page.get_by_label('Password', exact=True).fill('ui-test-password-123')
        page.get_by_role('button', name='Create account →').click()
        expect(page.get_by_label('Website URL')).to_be_visible()
        page.get_by_label('Website URL').fill('http://127.0.0.1')
        page.get_by_role('button', name='Generate preview').click()
        expect(page.get_by_role('alert')).to_contain_text('Private addresses')
        page.get_by_label('Website URL').fill(target)
        page.get_by_role('button', name='Generate preview').click()
        expect(page.get_by_role('img', name=f'Website screenshot of {target}')).to_be_visible(timeout=70000)
        assert page.get_by_role('img').evaluate('(img) => img.complete && img.naturalWidth > 0')
        page.reload()
        expect(page.get_by_role('img')).to_be_visible()
        page.set_viewport_size({'width': 390, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        page.get_by_role('button', name='Log out').click()
        expect(page.get_by_role('button', name='Log in →')).to_be_visible()
        page.get_by_label('Email address').fill(email)
        page.get_by_label('Password', exact=True).fill('ui-test-password-123')
        page.get_by_role('button', name='Log in →').click()
        expect(page.get_by_role('img')).to_be_visible()
        assert not errors, errors
        print('PASS: signup, private URL rejection, real capture, reload, mobile overflow, logout/login persistence; no browser errors.')
        browser.close()
