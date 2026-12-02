@echo off
setlocal enabledelayedexpansion

title ParkinSense 2.0 — Multimodal Clinical Suite

echo ======================================================================
echo PARKINSENSE 2.0 - LAUNCHING MULTIMODAL CLINICAL SUITE
echo ======================================================================

:: Determine correct application directory
set "APP_DIR="
if exist "%~dp0FINALL_PARKINSENSE\run.py" (
    set "APP_DIR=%~dp0FINALL_PARKINSENSE"
) else if exist "%~dp0FINALL_PARKINSENSE (3) zip\FINALL_PARKINSENSE\run.py" (
    set "APP_DIR=%~dp0FINALL_PARKINSENSE (3) zip\FINALL_PARKINSENSE"
)

if "%APP_DIR%"=="" (
    echo [ERROR] Could not find FINALL_PARKINSENSE directory with run.py!
    echo Please make sure the FINALL_PARKINSENSE folder exists.
    pause
    exit /b 1
)

cd /d "%APP_DIR%"
echo [*] Working Directory: %APP_DIR%

:: Activate Conda environment if available
set "CONDA_ENV=dysarthric"

if exist "C:\Users\Heli P Shah\ANACONDA\Scripts\activate.bat" (
    call "C:\Users\Heli P Shah\ANACONDA\Scripts\activate.bat" %CONDA_ENV%
) else if exist "%USERPROFILE%\ANACONDA\Scripts\activate.bat" (
    call "%USERPROFILE%\ANACONDA\Scripts\activate.bat" %CONDA_ENV%
) else if exist "%USERPROFILE%\anaconda3\Scripts\activate.bat" (
    call "%USERPROFILE%\anaconda3\Scripts\activate.bat" %CONDA_ENV%
) else if exist "%USERPROFILE%\miniconda3\Scripts\activate.bat" (
    call "%USERPROFILE%\miniconda3\Scripts\activate.bat" %CONDA_ENV%
) else (
    where conda >nul 2>&1
    if not errorlevel 1 (
        call conda activate %CONDA_ENV% 2>nul
    )
)

:: Check for python
python --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo [ERROR] Python is not found!
    echo Please ensure Python 3.10+ or Anaconda is installed and in your PATH.
    echo If using Conda: conda activate dysarthric
    echo.
    pause
    exit /b 1
)

echo [*] Python interpreter:
python --version
echo.
echo ======================================================================
echo Services starting:
echo   - Full-Stack Web Platform: http://localhost:8000
echo   - Streamlit Companion App: http://localhost:8501
echo ======================================================================
echo.

python run.py --all

if errorlevel 1 (
    echo.
    echo [!] Application exited with an error.
    echo Tip: If packages are missing, run:
    echo     pip install -r requirements.txt
    echo.
)

pause
