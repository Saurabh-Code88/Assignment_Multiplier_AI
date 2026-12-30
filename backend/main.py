import asyncio
import logging
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from playwright.async_api import async_playwright, Error as BrowserError, TimeoutError as BrowserTimeout
from pydantic import BaseModel, Field
from pwdlib import PasswordHash
from security import PublicProxy, validate_url

load_dotenv(Path(__file__).with_name('.env'))
SECRET = os.getenv('JWT_SECRET', '')
if len(SECRET) < 32 or SECRET.startswith('replace-with'):
    raise RuntimeError('Set JWT_SECRET to a random value of at least 32 characters in backend/.env.')
DB = Path(os.getenv('DATABASE_PATH', 'data/previews.db'))
DB.parent.mkdir(parents=True, exist_ok=True)
password_hash = PasswordHash.recommended()
DUMMY_HASH = password_hash.hash(secrets.token_urlsafe(32))
bearer = HTTPBearer()
capture_lock = asyncio.Semaphore(2)
auth_lock = threading.Lock()
attempts = {}


def database():
    connection = sqlite3.connect(DB, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys=ON')
    return connection


@asynccontextmanager
async def lifespan(app):
    logging.getLogger('uvicorn.error').info('FastAPI event loop: %s', type(asyncio.get_running_loop()).__name__)
    with database() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS previews(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), url TEXT NOT NULL, created_at TEXT NOT NULL, image BLOB NOT NULL);
        CREATE INDEX IF NOT EXISTS previews_owner ON previews(user_id, id);
        ''')
    proxy = PublicProxy(('127.0.0.1', 0), PublicProxy.RequestHandlerClass)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    app.state.proxy = f'http://127.0.0.1:{proxy.server_address[1]}'
    yield
    proxy.shutdown()
    proxy.server_close()


app = FastAPI(title='URL Preview API', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[os.getenv('FRONTEND_ORIGIN', 'http://localhost:5173')], allow_methods=['GET', 'POST'], allow_headers=['Authorization', 'Content-Type'])


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=128)


class PreviewInput(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


def normalize_email(value):
    value = value.strip().lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
        raise HTTPException(422, 'Enter a valid email address.')
    return value


def current_user(auth: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        payload = jwt.decode(auth.credentials, SECRET, algorithms=['HS256'], options={'require': ['exp', 'sub']})
        uid = int(payload['sub'])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(401, 'Your session has expired. Please log in again.')
    with database() as db:
        user = db.execute('SELECT id, email FROM users WHERE id=?', (uid,)).fetchone()
    if not user:
        raise HTTPException(401, 'Invalid session.')
    return dict(user)


def token(user):
    return {'access_token': jwt.encode({'sub': str(user['id']), 'exp': datetime.now(timezone.utc) + timedelta(hours=2)}, SECRET, algorithm='HS256'), 'token_type': 'bearer', 'user': dict(user)}


@app.post('/api/auth/signup', status_code=201)
def signup(body: Credentials):
    email = normalize_email(body.email)
    hashed = password_hash.hash(body.password)
    try:
        with database() as db:
            cursor = db.execute('INSERT INTO users(email,password_hash) VALUES (?,?)', (email, hashed))
            uid = cursor.lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(409, 'An account with this email already exists.')
    return token({'id': uid, 'email': email})


@app.post('/api/auth/login')
def login(body: Credentials):
    email = normalize_email(body.email)
    with auth_lock:
        now = time.monotonic()
        for key in list(attempts):
            attempts[key] = [t for t in attempts[key] if now - t < 60]
            if not attempts[key]:
                del attempts[key]
        if len(attempts.get(email, [])) >= 10:
            raise HTTPException(429, 'Too many login attempts. Try again in a minute.')
        attempts.setdefault(email, []).append(now)
    with database() as db:
        user = db.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
    valid = password_hash.verify(body.password, user['password_hash'] if user else DUMMY_HASH)
    if not user or not valid:
        raise HTTPException(401, 'Email or password is incorrect.')
    return token({'id': user['id'], 'email': user['email']})


@app.get('/api/auth/me')
def me(user=Depends(current_user)):
    return user


@app.get('/api/previews')
def previews(user=Depends(current_user)):
    with database() as db:
        rows = db.execute('SELECT id,url,created_at FROM previews WHERE user_id=? ORDER BY id DESC', (user['id'],)).fetchall()
    return [dict(row) for row in rows]


@app.get('/api/previews/{preview_id}/image')
def preview_image(preview_id: int, user=Depends(current_user)):
    with database() as db:
        row = db.execute('SELECT image FROM previews WHERE id=? AND user_id=?', (preview_id, user['id'])).fetchone()
    if not row:
        raise HTTPException(404, 'Preview not found.')
    return Response(bytes(row['image']), media_type='image/png', headers={'Cache-Control': 'private, no-store'})


async def capture(url):
    # Uvicorn reload uses SelectorEventLoop on Windows, which cannot spawn
    # Playwright's driver. Keep all driver/browser objects on a worker-owned loop.
    return await asyncio.to_thread(capture_in_worker, url)


def capture_in_worker(url):
    factory = asyncio.ProactorEventLoop if os.name == 'nt' else asyncio.new_event_loop
    with asyncio.Runner(loop_factory=factory) as runner:
        logging.getLogger('uvicorn.error').info('Playwright worker event loop: %s', type(runner.get_loop()).__name__)
        return runner.run(capture_async(url))


async def capture_async(url):
    async with async_playwright() as p:
        for engine in ('chromium', 'firefox'):
            try:
                # Bound each attempt so the fallback fits the overall API deadline.
                async with asyncio.timeout(30):
                    return await capture_with_browser(p, engine, url)
            except (BrowserError, TimeoutError):
                if engine == 'firefox':
                    raise
                logging.getLogger(__name__).info('Chromium transport/capture failed; trying Firefox')


async def capture_with_browser(p, engine, url):
    options = {'proxy': {'server': app.state.proxy}}
    if engine == 'chromium':
        options['proxy']['bypass'] = '<-loopback>'
        options['args'] = ['--disable-quic', '--force-webrtc-ip-handling-policy=disable_non_proxied_udp']
    else:
        options['firefox_user_prefs'] = {
            'media.peerconnection.enabled': False,
            'network.proxy.no_proxies_on': '',
            'network.proxy.allow_hijacking_localhost': True,
            'network.http.http3.enable': False,
            'network.dns.disablePrefetch': True,
            'network.prefetch-next': False,
        }
    browser = await getattr(p, engine).launch(**options)
    try:
        context = await browser.new_context(viewport={'width': 1440, 'height': 1000}, service_workers='block', accept_downloads=False)
        async def guard(route):
            if route.request.url.split(':', 1)[0] not in ('http', 'https'):
                await route.abort()
            else:
                await route.continue_()
        await context.route('**/*', guard)
        await context.route_web_socket('**/*', lambda ws: ws.close())
        page = await context.new_page()
        response = await page.goto(url, wait_until='domcontentloaded', timeout=25000)
        if not response or response.status >= 400:
            raise HTTPException(422, 'The website refused access or returned an error. No preview was saved.')
        if 'text/html' not in response.headers.get('content-type', ''):
            raise HTTPException(422, 'This URL is not an HTML web page.')
        await page.wait_for_timeout(1500)
        title = (await page.title()).lower()
        body = (await page.locator('body').inner_text(timeout=5000))[:3000].lower()
        if any(term in title + ' ' + body for term in ('verify you are human', 'access denied', 'just a moment...', 'unusual traffic', 'captcha', 'request blocked')):
            raise HTTPException(422, 'The website blocked automated access or requires verification. No preview was saved.')
        return await page.screenshot(type='png', full_page=False, timeout=10000)
    finally:
        await browser.close()


@app.post('/api/previews', status_code=201)
async def create_preview(body: PreviewInput, user=Depends(current_user)):
    try:
        url = await asyncio.to_thread(validate_url, body.url.strip())
    except (ValueError, OSError):
        raise HTTPException(422, 'Enter a reachable public HTTP(S) URL. Private addresses and nonstandard ports are not allowed.')
    try:
        async with asyncio.timeout(65):
            async with capture_lock:
                image = await capture(url)
    except HTTPException:
        raise
    except (BrowserTimeout, TimeoutError):
        raise HTTPException(504, 'The website took too long to load. Please try again later. No preview was saved.')
    except Exception:
        logging.getLogger(__name__).exception('Website capture failed')
        raise HTTPException(502, 'Could not capture this website. It may block automated browsers or be unavailable. No preview was saved.')
    created = datetime.now(timezone.utc).isoformat()
    with database() as db:
        cursor = db.execute('INSERT INTO previews(user_id,url,created_at,image) VALUES (?,?,?,?)', (user['id'], url, created, image))
        return {'id': cursor.lastrowid, 'url': url, 'created_at': created}
