@echo off
setlocal

rem Start OpenHarmony HDC TCP mode on a USB-connected device.
set "PORT=8710"
set "HDC="

if defined HDC_BIN if exist "%HDC_BIN%" set "HDC=%HDC_BIN%"
if not defined HDC if exist "%~dp0hdc.exe" set "HDC=%~dp0hdc.exe"
if not defined HDC for /f "delims=" %%I in ('where hdc.exe 2^>nul') do if not defined HDC set "HDC=%%I"

if not defined HDC (
    echo [ERROR] hdc.exe was not found.
    echo Put hdc.exe beside this script or add it to PATH.
    pause
    exit /b 1
)

echo Using HDC: %HDC%
echo Checking USB device...
"%HDC%" list targets
if errorlevel 1 (
    echo [ERROR] HDC failed. Check the USB connection and driver.
    pause
    exit /b 1
)

echo Setting HDC TCP port to %PORT%...
"%HDC%" tmode port %PORT%
if errorlevel 1 (
    echo [ERROR] Failed to set HDC TCP port.
    pause
    exit /b 1
)

echo HDC TCP mode is configured on port %PORT%.
echo Use: hdc tconn DEVICE_IP:%PORT%
pause
endlocal
