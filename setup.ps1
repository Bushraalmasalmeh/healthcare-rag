# One-click setup for Healthcare RAG (Windows PowerShell).
# Usage: double-click setup.bat, or run:  powershell -ExecutionPolicy Bypass -File setup.ps1
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

$BaseModel   = "hf.co/Qwen/Qwen2.5-3B-Instruct-GGUF:Q4_K_M"
$CustomModel = "healthcare-rag-llm"
$VenvPython  = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

function Write-Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

function Invoke-Native {
    param([string]$Exe, [string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $Exe $($Arguments -join ' ')" }
}

Write-Step "Checking prerequisites"
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3.10+ not found. Install it from https://www.python.org/downloads/ and re-run."
}
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    throw "Ollama not found. Install it from https://ollama.com/download and re-run."
}
Invoke-Native python @("-c", "import sys; assert sys.version_info >= (3, 10), 'Python 3.10+ required'")

Write-Step "Creating virtual environment (.venv)"
if (-not (Test-Path $VenvPython)) { Invoke-Native python @("-m", "venv", ".venv") }
Invoke-Native $VenvPython @("-m", "pip", "install", "--upgrade", "pip", "-q")

Write-Step "Installing PyTorch"
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    Write-Host "NVIDIA GPU detected -> CUDA build"
    Invoke-Native $VenvPython @("-m", "pip", "install", "torch", "--index-url", "https://download.pytorch.org/whl/cu126", "-q")
} else {
    Write-Host "No NVIDIA GPU -> CPU build"
    Invoke-Native $VenvPython @("-m", "pip", "install", "torch", "-q")
}

Write-Step "Installing project dependencies"
Invoke-Native $VenvPython @("-m", "pip", "install", "-r", "requirements.txt", "-q")

Write-Step "Building the website (frontend)"
if (Get-Command npm -ErrorAction SilentlyContinue) {
    Push-Location (Join-Path $PSScriptRoot "frontend")
    try {
        Invoke-Native "npm.cmd" @("ci", "--no-audit", "--no-fund")
        Invoke-Native "npm.cmd" @("run", "build")
    } finally { Pop-Location }
} else {
    Write-Host "Node.js not found, so the website was not built. The chat (run.bat) and the API still work." -ForegroundColor Yellow
    Write-Host "For the website: install Node.js 20+ from https://nodejs.org and run setup again."
}

Write-Step "Preparing .env"
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env"; Write-Host "Created .env from .env.example" }

Write-Step "Pulling LLM from Hugging Face into Ollama ($BaseModel)"
Invoke-Native ollama @("pull", $BaseModel)
Invoke-Native ollama @("create", $CustomModel, "-f", "ollama/Modelfile")

Write-Step "Running environment check (downloads the embedding model on first run)"
Invoke-Native $VenvPython @("scripts/check_env.py")

Write-Step "Switching Hugging Face to offline mode (models are cached now)"
if (-not (Select-String -Path ".env" -Pattern "^HF_HUB_OFFLINE=" -Quiet)) {
    Add-Content -Path ".env" -Value "HF_HUB_OFFLINE=1" -Encoding utf8
    Write-Host "Added HF_HUB_OFFLINE=1 to .env (no calls to huggingface.co at runtime)"
}

Write-Host "`nSetup complete. Activate the environment with:  .\.venv\Scripts\Activate.ps1" -ForegroundColor Green
