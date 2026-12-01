param(
    [string]$DockerExe = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe",
    [string]$BackupDir = "reports\backup"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$DumpFile = Join-Path $BackupDir "taskflowx_$Timestamp.sql"
$TestDb = "taskflowx_restore_test"

Write-Host "1. Dumping active database to $DumpFile..."
& $DockerExe compose exec -T postgres pg_dump -U taskflowx -d taskflowx --no-owner --no-privileges > $DumpFile
if ($LASTEXITCODE -ne 0) { throw "pg_dump failed" }

Write-Host "2. Creating disposable database $TestDb..."
& $DockerExe compose exec -T postgres psql -U taskflowx -d postgres -c "DROP DATABASE IF EXISTS $TestDb;"
& $DockerExe compose exec -T postgres psql -U taskflowx -d postgres -c "CREATE DATABASE $TestDb;"

Write-Host "3. Restoring dump into $TestDb..."
Get-Content $DumpFile -Raw | & $DockerExe compose exec -T postgres psql -U taskflowx -d $TestDb -v ON_ERROR_STOP=1 | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Restore failed" }

Write-Host "4. Verifying restored tables and alembic_version..."
& $DockerExe compose exec -T postgres psql -U taskflowx -d $TestDb -c "SELECT version_num FROM alembic_version;" -c "SELECT count(*) AS table_count FROM information_schema.tables WHERE table_schema = 'public';"

Write-Host "5. Dropping disposable database $TestDb..."
& $DockerExe compose exec -T postgres psql -U taskflowx -d postgres -c "DROP DATABASE IF EXISTS $TestDb;"

Write-Host "Backup and restore verification PASSED."
