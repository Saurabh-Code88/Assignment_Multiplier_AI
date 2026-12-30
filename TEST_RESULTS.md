# Verification results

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
