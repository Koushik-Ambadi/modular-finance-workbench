[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("structure", "portfolio")]
    [string]$Product,
    [Parameter(Mandatory = $true)]
    [string]$ProjectRoot
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath $ProjectRoot).Path
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "Application environment not found. Run setup-apps.bat first."
}

$delaySeconds = 2
$maximumDelaySeconds = 30

while ($true) {
    if ($Product -eq "structure") {
        if (-not $env:MSEE_TRANSPORT) { $env:MSEE_TRANSPORT = "streamable-http" }
        if (-not $env:MSEE_HOST) { $env:MSEE_HOST = "127.0.0.1" }
        if (-not $env:MSEE_PORT) { $env:MSEE_PORT = "8765" }
        Write-Host "Starting Structure MCP at http://$($env:MSEE_HOST):$($env:MSEE_PORT)/mcp"
        $startedAt = Get-Date
        & $python -m market_structure_evidence_engine.mcp_server
    }
    else {
        if (-not $env:QPA_HOST) { $env:QPA_HOST = "127.0.0.1" }
        if (-not $env:QPA_PORT) { $env:QPA_PORT = "8785" }
        if (-not $env:QPA_DB_PATH) {
            $env:QPA_DB_PATH = Join-Path $root "portfolio-analytics\data\portfolio-analytics.sqlite3"
        }
        Write-Host "Starting Portfolio dashboard at http://$($env:QPA_HOST):$($env:QPA_PORT)"
        $startedAt = Get-Date
        & $python -m quant_portfolio_analytics.cli
    }

    $exitCode = $LASTEXITCODE
    $runSeconds = ((Get-Date) - $startedAt).TotalSeconds
    if ($exitCode -eq 0) {
        Write-Host "$Product stopped normally."
        break
    }
    if ($runSeconds -ge 60) { $delaySeconds = 2 }
    Write-Warning "$Product exited with code $exitCode. Restarting in $delaySeconds seconds. Press Ctrl+C to stop."
    Start-Sleep -Seconds $delaySeconds
    $delaySeconds = [Math]::Min($delaySeconds * 2, $maximumDelaySeconds)
}
