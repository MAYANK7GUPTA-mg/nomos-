# Local demo login setup

Demo users are inserted by `database/seeds/001_demo_data.sql`, but that seed contains a placeholder Argon2 hash. It does not define a usable shared demo password. Do not assume a password from an old test script is valid.

After PostgreSQL is running and the schema and demo seed have been applied, set a local password interactively from `backend/`:

```powershell
.\.venv\Scripts\python.exe scripts\set_local_user_password.py manager@primary.org
```

The utility prompts for a password without echoing it, checks the existing password-strength policy, stores only an Argon2 hash, updates exactly one active user, and refuses to run in production or staging. Use the same command with another seeded email if needed. The user must already exist in the database.

The FastAPI service must also be running at `http://127.0.0.1:8000`. Check `GET /api/v1/health`; login cannot work until it reports `database: connected`.
