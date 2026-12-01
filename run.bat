@echo off
setlocal
cd /d "%~dp0"
set "APP=gxw-ladder"

rem Keep this file ASCII-only with CRLF line endings. Korean text or LF endings make cmd misread the lines.
rem Double-clicked (not typed into an open console)? Then this window is closed at the end, never left open.
set "DBL="
echo %cmdcmdline% | findstr /i /c:"%~nx0" >nul && set "DBL=1"

rem --hidden : started by start.vbs with no window (everything is installed): sync packages and run.
rem --console: always use this window (for troubleshooting).
if /i "%~1"=="--hidden" goto hidden_run
if /i "%~1"=="--console" goto setup

rem Fast path: uv, .venv and WebView2 are already here -> hand off to start.vbs (no console) and close.
where uv >nul 2>nul || goto setup
if not exist ".venv\Scripts\pythonw.exe" goto setup
if not exist "start.vbs" goto setup
call :has_webview2 || goto setup
start "" wscript.exe //nologo "%~dp0start.vbs"
goto done

:setup
rem First run (or something is missing): install with progress shown in this window.
rem Only uv is needed: it downloads Python and the packages into .venv here.
rem If uv is missing, install it first (official script, per-user, no admin rights needed).
where uv >nul 2>nul
if errorlevel 1 call :install_uv
if errorlevel 1 exit /b 1

uv sync --quiet
if errorlevel 1 goto fail

call :ensure_webview2
if errorlevel 1 exit /b 1

call :make_shortcut
rem Start the app the same hidden way as every later run, so its console (if any) is never visible.
if exist "start.vbs" (
  start "" wscript.exe //nologo "%~dp0start.vbs"
) else (
  start "" /b ".venv\Scripts\pythonw.exe" app.py
)
goto done

:hidden_run
rem No window here, so problems go to data\run.log and a message box.
rem start /b: no new console window for pythonw (uv's pythonw.exe can open one); the app also detaches itself.
if not exist "data" mkdir "data"
where uv >nul 2>nul || goto hidden_setup
uv sync --quiet > "data\run.log" 2>&1
if errorlevel 1 goto hidden_fail
if not exist ".venv\Scripts\pythonw.exe" goto hidden_setup
start "" /b ".venv\Scripts\pythonw.exe" app.py
exit /b 0

:hidden_setup
rem Something is not installed: fall back to the visible setup window.
start "GXW Projector setup" cmd /c ""%~f0" --console"
exit /b 0

:hidden_fail
mshta "javascript:alert('GXW Projector: updating packages (uv sync) failed.\nDetails: data\\run.log\nTo see it live: run.bat --console');close()"
exit /b 1

:done
if defined DBL exit 0
exit /b 0

:fail
echo [%APP%] uv sync failed. See the messages above.
pause
exit /b 1

:make_shortcut
rem "GXW Projector" shortcut in this folder that starts the app with no console window (pin it to taskbar/desktop).
if exist "%~dp0GXW Projector.lnk" exit /b 0
powershell -NoProfile -ExecutionPolicy ByPass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%~dp0GXW Projector.lnk'); $s.TargetPath='wscript.exe'; $s.Arguments='//nologo \"%~dp0start.vbs\"'; $s.WorkingDirectory='%~dp0'; $s.Description='GXW Projector'; $s.Save()" >nul 2>nul
exit /b 0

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
