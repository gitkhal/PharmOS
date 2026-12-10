@echo off
cd /d "%~dp0"
start "PharmOS server" powershell -NoExit -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start.ps1"
