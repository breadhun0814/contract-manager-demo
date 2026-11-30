param(
    [string] $PythonPath,
    [switch] $BuildFrontend,
    [switch] $SetupOnly
)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$ContractPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $ContractPython)) {
    if ($PythonPath) {
        $Launcher = (Resolve-Path -LiteralPath $PythonPath -ErrorAction Stop).Path
        $PythonArgs = @()
    } elseif (Get-Command py.exe -ErrorAction SilentlyContinue) {
        $Launcher = 'py.exe'
        $PythonArgs = @('-3.12')
    } elseif (Get-Command python.exe -ErrorAction SilentlyContinue) {
        $Launcher = 'python.exe'
        $PythonArgs = @()
    } else {
        throw 'Python 3.12를 설치하거나 -PythonPath로 실행 파일을 지정하세요.'
    }
    & $Launcher @PythonArgs -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))'
    if ($LASTEXITCODE) { throw 'Python 3.12 실행 경로를 확인하세요.' }
    & $Launcher @PythonArgs -m venv .venv
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
& $ContractPython -m pip install -r requirements.lock
if ($LASTEXITCODE) { exit $LASTEXITCODE }
if ($BuildFrontend -or -not (Test-Path -LiteralPath 'dist/index.html')) {
    if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
        throw '프런트엔드를 빌드하려면 Node.js 22.12 이상과 npm을 설치하세요.'
    }
    npm.cmd ci
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    npm.cmd run build
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
if (-not $SetupOnly) {
    & "$PSScriptRoot/start-demo.ps1"
    exit $LASTEXITCODE
}

