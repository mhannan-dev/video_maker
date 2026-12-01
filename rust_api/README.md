# Rust API

Axum + Tokio API with a PostgreSQL connection pool through SQLx.

```powershell
cd rust_api
.\setup-db.ps1
cargo run
```

Start Docker Desktop before running `setup-db.ps1`. It creates a private,
gitignored `.env` with a random password and starts a project-specific PostgreSQL
17 container on `127.0.0.1:55432`. Existing settings are not overwritten.

Server: `http://127.0.0.1:8080`. `GET /health` performs `SELECT 1` against PostgreSQL:

```json
{"status":"ok","database":"connected"}
```

The API checks the database before listening. Failed health checks return 503
without database credentials or connection error details.

For an existing local/hosted PostgreSQL server, copy `.env.example` to `.env` and
set `DATABASE_URL`, then run `cargo run` without the Docker setup script.
Environment variables take precedence over this crate's `.env`; the Python
project's root `.env` is not loaded. Use your server's required TLS settings
in the connection URL (the generated local Docker URL disables TLS on loopback).

Stop the local database with `docker compose stop`; start it again with
`docker compose up -d --wait`. Its named volume preserves data between restarts.

Verify with `cargo fmt --check` and `cargo check`.
