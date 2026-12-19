$ErrorActionPreference = "Stop"
Write-Host "Psych Assessment Platform - Clean Reset and Start" -ForegroundColor Cyan

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker command was not found. Install/start Docker Desktop first."
}

docker info | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Docker Desktop is not running. Wait for Engine running."
}

# Remove containers from earlier ZIP folder names that can keep port 8000 busy.
$legacyContainers = @(docker ps -a --filter "name=psych_assessment_platform" --format "{{.ID}}")
if ($legacyContainers.Count -gt 0) {
    Write-Host "Removing containers left by earlier ZIP versions..." -ForegroundColor Yellow
    docker rm -f $legacyContainers | Out-Null
}

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
}

Write-Host "Removing containers and the failed local database from earlier attempts..." -ForegroundColor Yellow
docker compose down -v --remove-orphans

Write-Host "Building the corrected image..." -ForegroundColor Yellow
docker compose build --no-cache web
if ($LASTEXITCODE -ne 0) { throw "Docker build failed" }

Write-Host "Starting PostgreSQL and Django..." -ForegroundColor Yellow
docker compose up -d
if ($LASTEXITCODE -ne 0) { throw "docker compose up failed" }

Write-Host "Waiting for health check..." -ForegroundColor Yellow
$healthy = $false
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 3
    try {
        $result = Invoke-RestMethod -Uri "http://localhost:8000/health" -TimeoutSec 3
        if ($result.status -eq "ok") {
            $healthy = $true
            break
        }
    } catch { }
}

if (-not $healthy) {
    Write-Host "Startup failed. Web logs:" -ForegroundColor Red
    docker compose logs --tail=200 web
    throw "Startup failed."
}

Write-Host "Creating synthetic demo accounts..." -ForegroundColor Yellow
docker compose exec -T web python manage.py seed_demo --with-completed
if ($LASTEXITCODE -ne 0) { throw "Demo seed failed" }

Write-Host "" 
Write-Host "READY: http://localhost:8000/login" -ForegroundColor Green
Write-Host "Student: sarina@example.com" -ForegroundColor Green
Write-Host "Counselor: afshari@example.com" -ForegroundColor Green
Write-Host "Technical admin: admin@example.com" -ForegroundColor Green
Write-Host "Psychometric approver: approver@example.com" -ForegroundColor Green
Write-Host "Assessment builder: http://localhost:8000/assessment-library/new" -ForegroundColor Green
Write-Host "Password: Demo123!" -ForegroundColor Green
Start-Process "http://localhost:8000/login"
