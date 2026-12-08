# SecureBank Assist - one-click installer for Windows (PowerShell). Double-click install.bat to run it.
#   install.bat            interactive
#   install.bat -Yes       no questions
#   install.bat -Offline   skip downloading the external MCP servers
param([switch]$Yes, [switch]$Offline)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Ok($m)   { Write-Host "  [OK] $m" -ForegroundColor Green }
function Warn($m) { Write-Host "  [!!] $m" -ForegroundColor Yellow }
function Step($m) { Write-Host "`n$m" -ForegroundColor White }
function Die($m)  { Write-Host "  [XX] $m" -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }

Write-Host "=============================================="
Write-Host " SecureBank Assist - MCP Agent Testing Lab"
Write-Host " One-click setup (Windows)"
Write-Host "=============================================="

Step "1/7 Checking Python (3.10 or newer)"
$py = $null
foreach ($c in @("py -3.13", "py -3.12", "py -3.11", "py -3.10", "python")) {
  try {
    $parts = $c.Split(" ")
    $exe = $parts[0]; $rest = @($parts | Select-Object -Skip 1)
    & $exe @rest -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) { $py = $parts; break }
  } catch {}
}
if (-not $py) { Die "Python 3.10+ not found. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH') and run again." }
$pyExe = $py[0]; $pyArgs = @($py | Select-Object -Skip 1)
Ok (& $pyExe @pyArgs --version)

Step "2/7 Creating virtual environment (.venv)"
if (-not (Test-Path ".venv\Scripts\python.exe")) { & $pyExe @pyArgs -m venv .venv }
$vpy = ".\.venv\Scripts\python.exe"
Ok ".venv ready"

Step "3/7 Installing Python packages"
& $vpy -m pip install --upgrade pip -q
& $vpy -m pip install -r requirements.txt -q
& $vpy -m pip install uv -q
if ($LASTEXITCODE -ne 0) { Die "pip install failed (check internet / proxy settings)" }
Ok "packages installed"

Step "4/7 External MCP servers (Time, Fetch, Filesystem)"
$env:PATH = "$PSScriptRoot\.venv\Scripts;$env:PATH"
foreach ($d in "exports", "logs", "reports", "security") { New-Item -ItemType Directory -Force -Path $d | Out-Null }
if ($Offline) { Warn "skipped (-Offline)" } else {
  & .\.venv\Scripts\uvx.exe mcp-server-time==2026.11.27 --help *> $null; if ($LASTEXITCODE -eq 0) { Ok "Time server" } else { Warn "Time server could not be downloaded" }
  & .\.venv\Scripts\uvx.exe mcp-server-fetch==2026.11.27 --help *> $null; if ($LASTEXITCODE -eq 0) { Ok "Fetch server" } else { Warn "Fetch server could not be downloaded" }
  if (Get-Command npx -ErrorAction SilentlyContinue) {
    $null | npx -y @modelcontextprotocol/server-filesystem@2.4.1 .\exports *> $null; Ok "Filesystem server"
  } else { Warn "Node.js not found - Filesystem server disabled until you install Node.js 18+ (https://nodejs.org)" }
}

Step "5/7 Configuration (.env)"
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
$hasKey = Select-String -Path ".env" -Pattern "^GROQ_API_KEY=gsk_[A-Za-z0-9]" -Quiet
if (-not $Yes -and -not $hasKey) {
  $key = Read-Host "  Paste a free Groq API key (https://console.groq.com/keys) or press Enter to skip"
  if ($key) {
    $lines = Get-Content ".env" | Where-Object { $_ -notmatch "^GROQ_API_KEY=" }
    $lines + "GROQ_API_KEY=$key" | Set-Content ".env" -Encoding UTF8
    Ok "Groq key saved to .env"
  } else { Warn "No key: rule-based agent, red team (compromised model) and blue team all work without one" }
} else { Ok ".env present" }

Step "6/7 Blue team onboarding: vetting and pinning the MCP servers"
& $vpy -m blueteam.audit --pin *> $null
if ($LASTEXITCODE -eq 0) { Ok "servers vetted, tool pins written" } else { Warn "audit reported findings - see reports\mcp_audit.md" }

Step "7/7 Smoke test"
$out = & $vpy -m pytest -q -p no:cacheprovider tests/test_01_connection.py 2>&1
if ($LASTEXITCODE -ne 0) { $out | Select-Object -Last 20; Die "smoke test failed" }
Ok ($out | Select-Object -Last 1)

Write-Host "`n=============================================="
Write-Host " Setup complete."
Write-Host "   start.bat            menu"
Write-Host "   start.bat web        web lab at http://127.0.0.1:8765"
Write-Host "   start.bat release    release gate (GO / NO-GO)"
Write-Host "=============================================="
if (-not $Yes) {
  $go = Read-Host "Open the web lab now? [Y/n]"
  if ($go -notmatch "^[Nn]") { & $vpy launcher.py web }
}
