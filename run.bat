@echo off
setlocal
cd /d "%~dp0"
set "APP=gxw-ladder"

rem Keep this file ASCII-only with CRLF line endings. Korean text or LF endings make cmd misread the lines.
rem Only uv is needed: it downloads Python and the packages into .venv here.
rem If uv is missing, install it first (official script, per-user, no admin rights needed).
where uv >nul 2>nul
if errorlevel 1 call :install_uv
if errorlevel 1 exit /b 1

uv sync --quiet
if errorlevel 1 goto fail

call :ensure_webview2
if errorlevel 1 exit /b 1

start "" ".venv\Scripts\pythonw.exe" app.py
exit /b 0

:fail
echo [%APP%] uv sync failed. See the messages above.
pause
exit /b 1

:install_uv
echo [%APP%] uv is not installed on this PC. Installing it first (needs internet)...
powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex"
rem The installer updates PATH for new windows only, so add its folders to this window
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
where uv >nul 2>nul
if errorlevel 1 (
  echo [%APP%] Could not install uv. Check the internet connection, or run this in PowerShell and try again:
  echo   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  pause
  exit /b 1
)
echo [%APP%] uv installed.
exit /b 0

:ensure_webview2
rem The window is drawn by Microsoft Edge WebView2. Windows 11 has it; some Windows 10 PCs do not.
rem If missing, download Microsoft's official installer (about 2 MB) and install it silently.
rem Without admin rights it installs for this user only, so no UAC prompt is needed.
call :has_webview2
if not errorlevel 1 exit /b 0
echo [%APP%] Microsoft Edge WebView2 Runtime is missing. Installing it (needs internet, 1-2 minutes)...
set "WV2_SETUP=%TEMP%\MicrosoftEdgeWebview2Setup.exe"
powershell -NoProfile -ExecutionPolicy ByPass -Command "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri 'https://go.microsoft.com/fwlink/p/?LinkId=2124703' -OutFile $env:WV2_SETUP"
if errorlevel 1 goto webview2_fail
"%WV2_SETUP%" /silent /install
del "%WV2_SETUP%" >nul 2>nul
call :has_webview2
if errorlevel 1 goto webview2_fail
echo [%APP%] WebView2 installed.
exit /b 0

:webview2_fail
del "%WV2_SETUP%" >nul 2>nul
echo [%APP%] Could not install WebView2. Check the internet connection and run this again,
echo   or install the "Evergreen Bootstrapper" from https://developer.microsoft.com/microsoft-edge/webview2/
pause
exit /b 1

:has_webview2
rem Same registry keys pywebview checks (per-machine 64/32-bit, per-user). "pv" is the installed version.
for %%K in ("HKLM\SOFTWARE\WOW6432Node" "HKLM\SOFTWARE" "HKCU\Software") do (
  for /f "tokens=1,3" %%A in ('reg query "%%~K\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" /v pv 2^>nul') do (
    if /i "%%A"=="pv" if not "%%B"=="" if not "%%B"=="0.0.0.0" exit /b 0
  )
)
exit /b 1
