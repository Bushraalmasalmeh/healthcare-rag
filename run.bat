@echo off
REM Double-click to start the Healthcare RAG chat in your browser (run setup.bat first).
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

REM Rebuilds the index only when files in data\raw were added, removed or changed.
echo Checking documents in data\raw ...
".venv\Scripts\python.exe" scripts\update_index.py || goto :error

echo Starting the chat at http://localhost:8501 ...
start "" http://localhost:8501
".venv\Scripts\python.exe" -m streamlit run ui\app.py
goto :eof

:error
echo Building the knowledge base failed. See the messages above.
echo (No documents yet? Put PDF/DOCX files in data\raw, or start anyway and use the upload button.)
pause
exit /b 1
