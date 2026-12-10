$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONDONTWRITEBYTECODE = '1'
$python = Get-Command python -ErrorAction Stop
& $python.Source -c "import sys; assert sys.version_info >= (3,10), 'Python 3.10 or later is required.'"
if ($LASTEXITCODE -ne 0) { throw 'Python 3.10 or later is required.' }
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    & $python.Source -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
}
$localPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $localPython -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
foreach ($command in @('migrate --noinput','check','makemigrations --check --dry-run','seed_data','test')) {
    $argsList = $command.Split(' ')
    & $localPython manage.py @argsList
    if ($LASTEXITCODE -ne 0) { throw "Command failed: $command" }
}
Write-Host 'PharmOS is ready. Run Start.ps1.' -ForegroundColor Green
