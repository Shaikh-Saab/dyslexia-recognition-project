@echo off
setlocal enabledelayedexpansion

REM One-click launcher for the Dyslexia Recognition Project.
REM Safe to double-click every time: sets up backend/frontend dependencies
REM only on first run, then starts both servers and opens the browser.

set "ROOT=%~dp0"
cd /d "%ROOT%"

echo ============================================
echo  Dyslexia Recognition Project - Launcher
echo ============================================
echo.

REM --- Backend setup -------------------------------------------------
if not exist "backend\.venv\Scripts\python.exe" (
    echo [backend] No virtual environment found - creating one ^(first run only^)...
    python -m venv backend\.venv
    if errorlevel 1 (
        echo [backend] ERROR: failed to create virtual environment. Is Python installed and on PATH?
        pause
        exit /b 1
    )

    echo [backend] Installing Python dependencies ^(first run only, this can take a while^)...
    backend\.venv\Scripts\python.exe -m pip install --upgrade pip
    backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
    if errorlevel 1 (
        echo [backend] ERROR: pip install failed. See output above.
        pause
        exit /b 1
    )
) else (
    echo [backend] Virtual environment already set up.
)

if not exist "backend\.env" (
    if exist "backend\.env.example" (
        echo [backend] Creating backend\.env from .env.example...
        copy /y "backend\.env.example" "backend\.env" >nul
    )
)

REM --- Frontend setup --------------------------------------------------
if not exist "frontend\node_modules" (
    echo [frontend] No node_modules found - running npm install ^(first run only, this can take a while^)...
    pushd frontend
    call npm install
    if errorlevel 1 (
        echo [frontend] ERROR: npm install failed. Is Node.js/npm installed and on PATH?
        popd
        pause
        exit /b 1
    )
    popd
) else (
    echo [frontend] Dependencies already installed.
)

if not exist "frontend\.env" (
    if exist "frontend\.env.example" (
        echo [frontend] Creating frontend\.env from .env.example...
        copy /y "frontend\.env.example" "frontend\.env" >nul
    )
)

REM --- Pre-warm ML models ------------------------------------------------
REM The NLP (DistilBERT) and OCR (EasyOCR) models download their weights
REM into a per-machine cache the first time they're ever loaded on this
REM computer. That download doesn't transfer via git pull, so it happens
REM here -- visibly, with a clear pass/fail -- instead of silently inside
REM the backend's startup, where a slow/failed download would otherwise
REM leave the server permanently unready with no visible explanation.
echo [backend] Preparing ML models ^(downloads on first run, this can take a while^)...
pushd backend
.venv\Scripts\python.exe -c "from ml.nlp.model import get_nlp_model_and_tokenizer; from ml.ocr.detection import get_ocr_reader; get_nlp_model_and_tokenizer(); get_ocr_reader(); print('[backend] Models ready.')"
if errorlevel 1 (
    echo [backend] ERROR: failed to download/load the ML models. Check your internet connection and try again.
    popd
    pause
    exit /b 1
)
popd

REM --- Start servers -----------------------------------------------------
echo.
echo [backend] Starting FastAPI server on http://localhost:8000 ...
start "Dyslexia Backend" cmd /k "cd /d "%ROOT%backend" && .venv\Scripts\uvicorn.exe app.main:app --reload"

echo [frontend] Starting Vite dev server on https://localhost:5173 ...
start "Dyslexia Frontend" cmd /k "cd /d "%ROOT%frontend" && npm run dev"

echo.
echo Waiting for the frontend to boot before opening your browser...
timeout /t 5 /nobreak >nul
start "" "https://localhost:5173"

echo.
echo Both servers are starting in their own windows.
echo   Frontend: https://localhost:5173
echo     (your browser will warn the certificate isn't trusted -- click
echo      "Advanced" / "Proceed anyway". This is expected for the local
echo      dev cert and is required for camera access to work.)
echo   Backend docs: http://localhost:8000/docs
echo Close those windows (or press Ctrl+C in each) to stop the servers.
echo.
pause
