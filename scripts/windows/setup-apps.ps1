[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$ProjectRoot,
    [switch]$IncludeDev
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath $ProjectRoot).Path
$venv = Join-Path $root ".venv"
$python = Join-Path $venv "Scripts\python.exe"

if (-not (Test-Path -LiteralPath $python)) {
    Write-Host "Creating a private Python environment at $venv"
    & py -3 -m venv $venv
    if ($LASTEXITCODE -ne 0) {
        throw "Python environment creation failed. Install Python 3.12 or newer and retry."
    }
}

$versionOk = & $python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)"
if ($LASTEXITCODE -ne 0) {
    throw "The application environment must use Python 3.12 or newer."
}

& $python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }

$portfolioSpec = Join-Path $root "portfolio-analytics"
if ($IncludeDev) { $portfolioSpec = "$portfolioSpec[dev]" }

Write-Host "Installing Structure and Portfolio into the private environment"
& $python -m pip install -e "$root[mcp]" -e $portfolioSpec
if ($LASTEXITCODE -ne 0) { throw "Application dependency installation failed." }

Write-Host ""
Write-Host "Setup complete. No administrator permissions were requested."
Write-Host "Run start-both.bat, start-structure.bat, or start-portfolio.bat."
