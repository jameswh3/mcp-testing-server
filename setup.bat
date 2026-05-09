@echo off
REM Local development setup script for MCP Diagnostic Server (Windows)

setlocal enabledelayedexpansion

echo =========================================
echo MCP Diagnostic Server - Local Setup
echo =========================================

REM Check Python version
python --version
if errorlevel 1 (
    echo Error: Python is not installed or not in PATH
    exit /b 1
)

REM Create virtual environment
if not exist "venv" (
    echo Creating virtual environment...
    python -m venv venv
)

REM Activate virtual environment
call venv\Scripts\activate.bat

REM Upgrade pip
echo Upgrading pip...
python -m pip install --upgrade pip

REM Install dependencies
echo Installing dependencies...
pip install -r requirements.txt

REM Create .env file if it doesn't exist
if not exist ".env" (
    echo Creating .env file...
    copy .env.example .env
    echo Generated .env file. Update API_KEY if needed.
)

echo.
echo =========================================
echo Setup complete!
echo =========================================
echo.
echo Next steps:
echo 1. Activate environment: venv\Scripts\activate.bat
echo 2. Update API_KEY in .env file
echo 3. Run server: python src/server.py
echo.
