@echo off
<<<<<<< HEAD
setlocal
cd /d "%~dp0DEMOOOO"
call run_app.bat
=======
setlocal enabledelayedexpansion

title ParkinSense 2.0 — Multimodal Clinical Suite

echo ======================================================================
echo PARKINSENSE 2.0 - LAUNCHING MULTIMODAL CLINICAL SUITE
echo ======================================================================

cd /d "%~dp0"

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
>>>>>>> ca5faa3 (spiral and handwriting updated.)
