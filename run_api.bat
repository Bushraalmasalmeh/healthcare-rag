@echo off
REM Double-click to start Marjaa: the website at http://127.0.0.1:8000 (API docs at /docs).
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Virtual environment not found. Run setup.bat first.
    pause
    exit /b 1
)

ollama list >nul 2>&1
if errorlevel 1 (
    echo Ollama is not running. Start the Ollama app, then run this again.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" scripts\update_index.py || goto :error
echo Starting Marjaa at http://127.0.0.1:8000 ^(the page opens once the models have loaded, about a minute^) ...
start "" http://127.0.0.1:8000/
".venv\Scripts\python.exe" scripts\serve_api.py
goto :eof

:error
echo Building the knowledge base failed. See the messages above.
pause
exit /b 1
