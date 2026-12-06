$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONDONTWRITEBYTECODE = '1'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { & (Join-Path $PSScriptRoot 'Setup.ps1') }
& $python -c "import django; print('PharmOS ready | Django', django.get_version())"
if ($LASTEXITCODE -ne 0) { throw 'Run Setup.ps1 to install dependencies.' }
. (Join-Path $PSScriptRoot 'Gemini.ps1')
& $python manage.py migrate --noinput
if ($LASTEXITCODE -ne 0) { throw 'Database initialization failed.' }
& $python manage.py seed_data
if ($LASTEXITCODE -ne 0) { throw 'Initial data check failed.' }
& $python manage.py runserver 127.0.0.1:8001 --noreload
