mod db;

use axum::{Json, Router, extract::State, http::StatusCode, routing::get};
use serde::Serialize;
use sqlx::PgPool;

#[derive(Serialize)]
struct Health {
    status: &'static str,
    database: &'static str,
}

async fn health(State(pool): State<PgPool>) -> (StatusCode, Json<Health>) {
    let connected = sqlx::query_scalar::<_, i32>("SELECT 1")
        .fetch_one(&pool)
        .await
        .is_ok();

    if connected {
        (StatusCode::OK, Json(Health { status: "ok", database: "connected" }))
    } else {
        (StatusCode::SERVICE_UNAVAILABLE, Json(Health { status: "unavailable", database: "unavailable" }))
    }
}

#[tokio::main]
async fn main() -> std::io::Result<()> {
    let pool = db::connect().await?;
    let app = Router::new().route("/health", get(health)).with_state(pool);
    let listener = tokio::net::TcpListener::bind("127.0.0.1:8080").await?;

    println!("Rust API listening on http://127.0.0.1:8080");
    axum::serve(listener, app).await
}
