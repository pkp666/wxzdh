$ErrorActionPreference = "Continue"

$WxzdhRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Runtime = Join-Path $WxzdhRoot "data\runtime"
$StartGptBat = $env:WXZDH_GPT2_START_BAT
$Weixin64 = "C:\Program Files\Tencent\Weixin\Weixin.exe"
$Weixin86 = "C:\Program Files (x86)\Tencent\Weixin\Weixin.exe"
New-Item -ItemType Directory -Force -Path $Runtime | Out-Null

function Test-HttpOk {
    param(
        [string]$Url,
        [int]$TimeoutSec = 3
    )
    try {
        Invoke-RestMethod -Uri $Url -TimeoutSec $TimeoutSec | Out-Null
        return $true
    } catch {
        return $false
    }
}

function Test-Gpt2Ready {
    if (Test-HttpOk "http://127.0.0.1:7865/pool/status" 5) {
        return $true
    }
    if (Test-HttpOk "http://127.0.0.1:7865/health" 15) {
        return $true
    }
    return $false
}

function Start-Weixin {
    $existing = Get-Process -Name "Weixin" -ErrorAction SilentlyContinue
    if ($existing) {
        Write-Host "[weixin] process exists. Reusing the Weixin window you already opened."
        return
    }

    Write-Host "[weixin] process not found. Please open and log in to Weixin manually, then press S in monitor."
}

function Start-Gpt2 {
    if (Test-Gpt2Ready) {
        Write-Host "[gpt2] already running: http://127.0.0.1:7865"
        return
    }

    if (-not $StartGptBat) {
        Write-Host "[gpt2] not running. Set WXZDH_GPT2_START_BAT to auto-start it, or start it manually."
        return
    }

    if (-not (Test-Path $StartGptBat)) {
        Write-Host "[gpt2] start bat not found: $StartGptBat"
        return
    }

    Write-Host "[gpt2] starting by: $StartGptBat"
    Start-Process `
        -FilePath "cmd.exe" `
        -ArgumentList "/c", "call `"$StartGptBat`"" `
        -WorkingDirectory (Split-Path $StartGptBat)

    for ($i = 0; $i -lt 36; $i++) {
        if (Test-Gpt2Ready) {
            Write-Host "[gpt2] started"
            return
        }
        Start-Sleep -Seconds 5
    }
    Write-Host "[gpt2] start failed. Check WXZDH_GPT2_START_BAT or start the local image API manually."
}

function Start-Wxzdh {
    if (Test-HttpOk "http://127.0.0.1:8787/health") {
        Write-Host "[wxzdh] already running: http://127.0.0.1:8787"
        return
    }

    Write-Host "[wxzdh] starting..."
    $pidPath = Join-Path $Runtime "fastapi.pid"

    Get-NetTCPConnection -LocalPort 8787 -ErrorAction SilentlyContinue | ForEach-Object {
        $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($_.OwningProcess)" -ErrorAction SilentlyContinue
        if ($p -and ($p.CommandLine -like "*app.main*" -or $p.CommandLine -like "*wxzdh*" -or $p.CommandLine -like "*uvicorn*")) {
            try { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue } catch {}
        }
    }

    $python = (Get-Command python).Source
    $proc = Start-Process `
        -FilePath $python `
        -ArgumentList "-m app.main" `
        -WorkingDirectory $WxzdhRoot `
        -WindowStyle Hidden `
        -PassThru `
        -RedirectStandardOutput (Join-Path $Runtime "wxzdh.stdout.log") `
        -RedirectStandardError (Join-Path $Runtime "wxzdh.stderr.log")
    Set-Content -Path $pidPath -Value $proc.Id

    for ($i = 0; $i -lt 20; $i++) {
        if (Test-HttpOk "http://127.0.0.1:8787/health" 3) {
            Write-Host "[wxzdh] started"
            return
        }
        Start-Sleep -Seconds 1
    }
    Write-Host "[wxzdh] start failed. Check data\runtime\wxzdh.stderr.log"
}

function Start-Worker {
    if (-not (Test-HttpOk "http://127.0.0.1:8787/health" 3)) {
        Write-Host "[worker] wxzdh not ready, skip auto start"
        return
    }

    Write-Host "[worker] starting..."
    try {
        Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8787/runtime/start" -TimeoutSec 10 | Out-Null
        Start-Sleep -Seconds 6
        $state = Invoke-RestMethod -Uri "http://127.0.0.1:8787/runtime/state" -TimeoutSec 10
        Write-Host "[worker] status=$($state.status) alive=$($state.worker_alive) hwnd=$($state.hwnd)"
        if ($state.last_error) {
            Write-Host "[worker] last_error=$($state.last_error.Split([Environment]::NewLine)[0])"
        }
    } catch {
        Write-Host "[worker] start failed: $($_.Exception.Message)"
    }
}

Start-Weixin
Start-Gpt2
Start-Wxzdh
Start-Worker
