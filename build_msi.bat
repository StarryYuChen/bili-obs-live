@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "ROOT=%CD%"
set "VERSION=0.5.1"
set "PYTHON=%ROOT%\.venv\Scripts\python.exe"
set "WIX="
set "DIST_STAGE=%ROOT%\dist_stage"
set "MSI=%ROOT%\release\BiliOBSLive-%VERSION%-x64.msi"

echo ============================================================
echo  BiliOBSLive MSI build
echo  Version: %VERSION%
echo  Root:    %ROOT%
echo ============================================================

if not exist "%PYTHON%" (
    echo [ERROR] Python venv not found: %PYTHON%
    echo Create it with: python -m venv .venv
    goto :fail
)

if exist "%ROOT%\.tools\wix5\PFiles64\WiX Toolset v5.0\bin\wix.exe" (
    set "WIX=%ROOT%\.tools\wix5\PFiles64\WiX Toolset v5.0\bin\wix.exe"
)
if not defined WIX (
    where wix >nul 2>nul
    if not errorlevel 1 set "WIX=wix"
)
if not defined WIX (
    echo [ERROR] WiX Toolset was not found.
    echo Install WiX v5 with: dotnet tool install --global wix
    echo or install WixToolset v5 from https://github.com/wixtoolset/wix/releases
    goto :fail
)

echo [1/5] Cleaning build artifacts...
if exist "%ROOT%\build" rmdir /s /q "%ROOT%\build"
if exist "%ROOT%\dist" rmdir /s /q "%ROOT%\dist"
if exist "%DIST_STAGE%" rmdir /s /q "%DIST_STAGE%"
if exist "%ROOT%\release" rmdir /s /q "%ROOT%\release"
mkdir "%ROOT%\release"

echo [2/5] Generating assets\app.ico...
"%PYTHON%" "%ROOT%\tools\make_icon.py" || goto :fail

echo [3/5] Building PyInstaller onedir...
"%PYTHON%" -m PyInstaller "%ROOT%\BiliOBSLive.spec" --noconfirm --clean --distpath "%DIST_STAGE%" || goto :fail
if not exist "%DIST_STAGE%\BiliOBSLive\BiliOBSLive.exe" (
    echo [ERROR] PyInstaller staging output missing.
    goto :fail
)
rem MSVC runtime DLLs are intentionally not bundled. OBS/Windows normally
rem provides VC++ 2015-2022 runtime, and the local installer scanner blocks
rem these duplicate DLLs during MSI extraction. Keeping one system runtime
rem avoids shipping multiple copies of the same Microsoft DLL.
mkdir "%ROOT%\dist"
move /y "%DIST_STAGE%\BiliOBSLive" "%ROOT%\dist\BiliOBSLive" >nul || goto :fail
if exist "%DIST_STAGE%" rmdir /s /q "%DIST_STAGE%"

echo [4/5] Privacy scan of dist...
"%PYTHON%" "%ROOT%\tools\check_dist.py" "%ROOT%\dist\BiliOBSLive" || goto :fail

echo [5/5] Building MSI...
if not exist "%ROOT%\packaging\THIRD_PARTY_LICENSES.txt" (
    echo [ERROR] Missing packaging\THIRD_PARTY_LICENSES.txt
    goto :fail
)
"%WIX%" build -arch x64 -d "ProjectRoot=%ROOT%" -d "DistDir=%ROOT%\dist\BiliOBSLive" -d "Version=%VERSION%" -o "%MSI%" "%ROOT%\packaging\wix\BiliOBSLive.wxs" || goto :fail

if not exist "%MSI%" (
    echo [ERROR] MSI was not produced.
    goto :fail
)
for %%F in ("%MSI%") do set "MSI_SIZE=%%~zF"
echo.
echo ============================================================
echo  BUILD OK
echo  MSI: %MSI%
echo  Size: %MSI_SIZE% bytes
echo ============================================================
exit /b 0

:fail
echo.
echo ============================================================
echo  BUILD FAILED
echo ============================================================
exit /b 1
