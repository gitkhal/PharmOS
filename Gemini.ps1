$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
$keyFile = Join-Path $PSScriptRoot 'gemini.bin'
if (-not $env:GEMINI_API_KEY -and (Test-Path $keyFile)) {
    try {
        $keyBytes = [Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($keyFile), $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
        $env:GEMINI_API_KEY = [Text.Encoding]::UTF8.GetString($keyBytes)
    } catch { Write-Warning 'Gemini credential could not be unlocked. Local commands remain available.' }
}
if (-not $env:GEMINI_MODEL) { $env:GEMINI_MODEL = 'gemini-3.1-flash-lite' }
