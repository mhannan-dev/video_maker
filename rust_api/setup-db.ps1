$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$settingsFile = Join-Path $PSScriptRoot '.env'

if (-not (Test-Path -LiteralPath $settingsFile)) {
    $bytes = New-Object byte[] 32
    $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
    $password = [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
    $settings = "DATABASE_URL=postgresql://rust_api:${password}@127.0.0.1:55432/rust_api?sslmode=disable`nPOSTGRES_PASSWORD=$password`nPOSTGRES_PORT=55432`n"
    [IO.File]::WriteAllText($settingsFile, $settings, [Text.UTF8Encoding]::new($false))
    Write-Host 'Created rust_api/.env with random local database credentials (gitignored).'
}

& docker compose --file (Join-Path $PSScriptRoot 'compose.yaml') --env-file $settingsFile up -d --wait
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL did not start. Ensure Docker Desktop is running, then retry setup-db.ps1.' }
Write-Host 'Local PostgreSQL is ready. Run cargo run, then open http://127.0.0.1:8080/health.'
