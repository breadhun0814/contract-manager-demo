$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$ContractPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $ContractPython) -or -not (Test-Path -LiteralPath 'dist/index.html')) {
    throw 'setup-demo.ps1을 먼저 실행하세요.'
}
$env:DATABASE_URL = 'sqlite:///demo.sqlite'
$env:ENABLE_DEMO = '1'
$env:AI_ALLOW_OPENAI = '0'
$env:AI_LOCAL_MODEL = ''
$env:AI_LOCAL_ADAPTER = ''
$env:AI_CHECKPOINT_PATH = 'runs/demo-analysis.sqlite'
$env:AI_INDEX_PATH = 'runs/demo-qdrant'
& $ContractPython manage.py upgrade
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& $ContractPython manage.py seed-demo
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Write-Host 'http://127.0.0.1:8000 | demo / Demo-Contract-2026!'
& $ContractPython -m uvicorn api:app --host 127.0.0.1 --port 8000
exit $LASTEXITCODE

