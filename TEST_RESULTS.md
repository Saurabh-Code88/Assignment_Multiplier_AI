# Verification results

## Windows Uvicorn event-loop verification (2026-12-30)

Tested with Windows Python 3.12.6 and Uvicorn 0.58.0 using real HTTP clients against two running servers, not FastAPI TestClient:

| Mode | FastAPI loop observed in startup logs | Playwright loop | example.com | Exact Justdial URL |
| --- | --- | --- | --- | --- |
| Before fix, `--reload`, port 8001 | `_WindowsSelectorEventLoop` | Server loop | HTTP 502, reproduced `NotImplementedError` at `_make_subprocess_transport` | Not needed to reproduce |
| After fix, `--reload`, port 8001 | `_WindowsSelectorEventLoop` | Worker `ProactorEventLoop` | HTTP 201, 38,864-byte PNG | HTTP 201, 199,091-byte PNG |
| After fix, no reload, port 8002 | `ProactorEventLoop` | Worker `ProactorEventLoop` | HTTP 201, 38,864-byte PNG | HTTP 201, 196,181-byte PNG |

All four successful images had valid PNG signatures and were downloaded byte-for-byte after a fresh login; their records were present in the saved-preview list. Both servers rejected private-address capture with 422 and unauthenticated preview listing with 401. Screenshot sizes can vary with live page content.

Root cause: Windows Selector loops do not implement asyncio subprocess transports. Uvicorn's reload configuration selected that loop, preventing Playwright's driver from starting before any website connection. The fix runs the existing async capture workflow in a worker thread with an explicit Proactor loop on Windows, using `asyncio.Runner` for loop cleanup. Chromium/Firefox fallback and the safe proxy are unchanged. This is separate from the previously diagnosed Chromium/Justdial transport error.

Backend regression suite: **15 passed**, including a Windows Selector-loop caller invoking a real subprocess on the worker's Proactor loop. The existing non-failing Starlette/httpx deprecation warning remains. No frontend or database schema changes were made. README startup instructions cover both server modes.

## Justdial fallback verification (2026-12-30)

The exact Justdial URL in `backend/live_check.py` was tested through the existing public-network-only proxy:

| Configuration | Observed result |
| --- | --- |
| Original Chromium | `ERR_HTTP2_PROTOCOL_ERROR` during navigation |
| Chromium with `--disable-http2` | `ERR_EMPTY_RESPONSE`; disabling HTTP/2 alone did not fix capture |
| Firefox, same proxy | HTTP 200 with the expected Dr. Sarita Rao listing |
| Updated API: Chromium then Firefox on browser errors | HTTP 201; valid 190,905-byte PNG stored in SQLite and retrieved byte-for-byte after a fresh login |
| example.com regression | HTTP 201; valid 38,864-byte PNG, persistent after login |
| Backend tests | 14 passed; includes fallback ordering, no fallback for explicit access/verification errors, and failure propagation |
| UI acceptance with `UI_CAPTURE_URL` set to the exact Justdial URL | Passed: real image displayed, reload, 390px mobile layout, logout/login persistence; no JavaScript errors |

The stored Justdial PNG was also visually inspected and shows the actual doctor listing, not a challenge or error page.

Diagnosis: a Chromium-specific transport failure when communicating with the Justdial serving endpoint in this environment, before a usable document response. HTTP/2 is the initial failure mode, but HTTP/1.1 also failed. Firefox succeeds through the unchanged CONNECT tunnel, which relays encrypted bytes without interpreting HTTP/2. These observations do not establish the remote server's internal reason or prove whether the behavior is intentional browser filtering. Increasing page-load waits cannot repair a pre-document transport failure.

The minimal fix retains Chromium as primary and tries Firefox only for browser/transport errors, with 30 seconds per attempt inside the existing 65-second API deadline. Navigation still waits for `domcontentloaded` rather than indefinite network idleness. Both engines use the existing safety proxy, request guards, verification checks, viewport, and screenshot settings. No CAPTCHA solving, stealth configuration, or access-error retry was introduced. Authentication, database schema, proxy implementation, and frontend design are unchanged.

Setup now requires `python -m playwright install chromium firefox` using the project virtual environment. To reproduce the UI test, set `UI_CAPTURE_URL` to the exact URL before running `ui_check.py` with both servers running.

## Original verification run

Run date: 2026-12-30. Windows, Python 3.12.6, Node 24.11.1.

| Check | Observed result |
| --- | --- |
| Backend `python -m pytest -q` | 11 passed |
| Frontend `npm run build` | Passed; Vite production bundle generated |
| npm dependency audit during install | 0 vulnerabilities reported |
| Real Playwright capture: https://example.com | HTTP 201; authenticated download returned a valid 38,864-byte PNG |
| Required Justdial URL | Browser navigation failed with `net::ERR_HTTP2_PROTOCOL_ERROR`; API returned HTTP 502 with a meaningful message and did not save a preview |
| Browser acceptance `python ui_check.py` | Passed: signup, private URL rejection, real screenshot display, page reload, mobile layout at 390px, logout, login, persistent screenshot |
| Browser JavaScript errors during acceptance | None |

The Justdial outcome demonstrates graceful handling of an actual navigation failure, not successful capture of that website. No fake preview was generated. A fresh run may behave differently depending on the target website and network.

Offline tests mock screenshot bytes and DNS where appropriate. Live checks use real Chromium and the application's public-network proxy. The first live attempt occurred before Chromium's headless installation finished; it was rerun after installation, producing the results above.

One non-failing dependency warning appeared: Starlette's test client reports that its httpx integration is deprecated. It does not affect the running API or the passing tests. The exact installed Python dependency versions are recorded in `backend/requirements-lock.txt`.

## Reproduce

Follow the README setup. From `backend`, run `.venv/Scripts/python -m pytest -q`, then `.venv/Scripts/python live_check.py`. For the UI acceptance check, start both local servers first, then run `.venv/Scripts/python ui_check.py`. The live and UI checks create randomly named test accounts in the local ignored database. No credentials are printed.
