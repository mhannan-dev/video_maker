use sqlx::{PgPool, postgres::PgPoolOptions};
use std::{env, io, path::Path, time::Duration};

pub async fn connect() -> io::Result<PgPool> {
    // This crate's local settings must not load the Python project's .env.
    let env_path = Path::new(env!("CARGO_MANIFEST_DIR")).join(".env");
    if env_path.is_file() {
        dotenvy::from_path(env_path)
            .map_err(|_| io::Error::other("Could not read rust_api/.env"))?;
    }
    let url = env::var("DATABASE_URL")
        .ok()
        .filter(|value| !value.trim().is_empty())
        .ok_or_else(|| io::Error::other("DATABASE_URL is required. Run setup-db.ps1 or configure rust_api/.env."))?;

    let pool = PgPoolOptions::new()
        .max_connections(5)
        .acquire_timeout(Duration::from_secs(5))
        .connect(&url)
        .await
        // Never include the connection URL or credentials in startup errors.
        .map_err(|_| io::Error::other("PostgreSQL connection failed. Check DATABASE_URL and database availability."))?;

    sqlx::query_scalar::<_, i32>("SELECT 1")
        .fetch_one(&pool)
        .await
        .map_err(|_| io::Error::other("PostgreSQL connection check failed."))?;

    println!("PostgreSQL connection established");
    Ok(pool)
}
