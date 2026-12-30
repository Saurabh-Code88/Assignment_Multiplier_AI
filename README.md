# URL Preview Application

A full-stack application for capturing website screenshots and saving them in a private, persistent preview library.

## Screenshots

![Dashboard showing the URL capture form and saved website previews](docs/screenshots/dashboard.webp)

*Dashboard: generate website screenshots and browse saved previews. Personal email redacted.*

![Login screen with email and password fields](docs/screenshots/login.webp)

*Login: sign in to access your private preview library.*

## Features

- Signup and login with JWT authentication and Argon2id password hashing.
- Real website screenshots captured with Playwright Chromium and a Firefox fallback.
- User-owned previews stored with their URL and creation date in SQLite.
- Responsive dashboard with loading indicators and meaningful error messages.
- Public HTTP(S) URL validation and private-network access protection.

## Technology Stack

| Layer | Technologies |
| --- | --- |
| Frontend | React, Vite, CSS |
| Backend | Python, FastAPI |
| Database | SQLite |
| Screenshots | Playwright, Chromium, Firefox |
| Authentication | PyJWT, pwdlib with Argon2id |
| Testing | pytest, FastAPI TestClient, Playwright |

## Project Structure

```text
backend/
  main.py                 # Authentication, database, and API routes
  security.py             # URL validation and browser network proxy
  test_app.py             # Offline API and security tests
  live_check.py           # Live website capture checks
  ui_check.py             # Browser acceptance checks
  requirements.txt
  requirements-lock.txt
  .env.example
  data/previews.db         # Created automatically; ignored by Git
frontend/
  src/
    main.jsx              # Authentication views and dashboard
    style.css
  index.html
  package.json
  package-lock.json
  .env.example
.gitignore
README.md
```

## Prerequisites

- Python 3.11 or later.
- Node.js 22.12 or later, with npm.
- Internet access to install dependencies and capture public websites.

## Installation

Run these commands from the project root using Windows PowerShell:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -r backend/requirements.txt
backend/.venv/Scripts/python -m playwright install chromium firefox
cd frontend
npm ci
cd ..
```

On macOS/Linux, use `python3` and replace `.venv/Scripts/python` with `.venv/bin/python`. On Linux, install browser system dependencies if needed using `backend/.venv/bin/python -m playwright install --with-deps chromium firefox`.

Chromium is the primary capture engine. Firefox is used as a fallback for browser transport or capture errors; both use the same public-network-only proxy. Existing installations should rerun the browser installation command above to add Firefox. Explicit access errors and recognized verification pages are not retried in another engine.

## Environment Configuration

Copy the environment templates from the project root. If local environment files already exist, edit them instead of overwriting them.

```powershell
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Set `JWT_SECRET` in `backend/.env` to the generated value:

```dotenv
JWT_SECRET=your-generated-secret
FRONTEND_ORIGIN=http://localhost:5173
DATABASE_PATH=data/previews.db
```

The backend requires a secret of at least 32 characters and rejects the template placeholder. The database is created automatically; relative database paths resolve from the backend working directory.

Configure `frontend/.env`:

```dotenv
VITE_API_URL=http://localhost:8000
```

Keep secrets out of version control and frontend environment variables. If you change the frontend address, update `FRONTEND_ORIGIN` to match. Restart the relevant server after changing environment variables.

## Local Execution

Start the backend in one terminal, from the project root:

```powershell
cd backend
.venv/Scripts/python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

On Windows, including Python 3.12, Playwright uses a worker-owned Proactor loop to support subprocesses with or without `--reload`. Logs identify the server and capture-worker loops.

For normal local execution without automatic reload:

```powershell
cd backend
.venv/Scripts/python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Start the frontend in another terminal, from the project root:

```powershell
cd frontend
npm run dev -- --host localhost
```

- Application: [http://localhost:5173](http://localhost:5173)
- Interactive API documentation: [http://localhost:8000/docs](http://localhost:8000/docs)

Use `localhost:5173` to match the configured CORS origin. Create an account, enter a public website URL, and generate a preview. Saved previews remain available after logout and login.

To build the frontend for production, run `npm run build` from `frontend`.

## API Endpoints

| Method | Endpoint | Description | Authentication |
| --- | --- | --- | --- |
| POST | `/api/auth/signup` | Create an account and return a JWT | No |
| POST | `/api/auth/login` | Authenticate and return a JWT | No |
| GET | `/api/auth/me` | Get the current user | Required |
| GET | `/api/previews` | List the current user's saved previews | Required |
| POST | `/api/previews` | Capture and save a website preview | Required |
| GET | `/api/previews/{preview_id}/image` | Retrieve an owned preview as a PNG | Required |

Protected endpoints require `Authorization: Bearer <access_token>`.

Signup and login accept:

```json
{"email": "you@example.com", "password": "a-long-password"}
```

Passwords must contain 10–128 characters. Preview creation accepts:

```json
{"url": "https://example.com"}
```

## Testing

Run offline API and security tests from the project root:

```powershell
cd backend
.venv/Scripts/python -m pytest -q
```

These tests use a temporary database and mock screenshot capture. They cover authentication, validation, user isolation, persistence, and failure handling.

Run real screenshot checks from the backend directory:

```powershell
.venv/Scripts/python live_check.py
```

This checks example.com and a Justdial page, validating successful PNG captures or graceful website errors. No running API server is needed.

With both local servers running, run browser acceptance checks from the backend directory:

```powershell
.venv/Scripts/python ui_check.py
```

This verifies signup, private URL rejection, real capture, reload, mobile layout, and logout/login persistence. Live and browser checks require internet access and create test accounts in the configured database.

## Screenshot Limitations

Some websites restrict automated browsers, require verification, or fail to load. Recognized blocks and capture failures return an error without saving a preview; no fake screenshots are generated. Block detection is heuristic and cannot identify every custom verification page. Only public HTTP(S) websites on ports 80 and 443 are supported.
