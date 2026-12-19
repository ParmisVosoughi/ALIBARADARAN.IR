$ErrorActionPreference = "Stop"
docker compose down
Write-Host "Project stopped. Database data was preserved." -ForegroundColor Green
