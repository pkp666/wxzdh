$ErrorActionPreference = "Continue"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Runtime = Join-Path $Root "data\runtime"
$Gpt2Out = Join-Path $Runtime "gpt2.stdout.log"
$WxzdhErr = Join-Path $Runtime "wxzdh.stderr.log"

function Try-GetJson {
    param(
        [string]$Url,
        [int]$TimeoutSec = 3
    )
    try {
        return Invoke-RestMethod -Uri $Url -TimeoutSec $TimeoutSec
    } catch {
        return $null
    }
}

function Try-Post {
    param([string]$Url)
    try {
        return Invoke-RestMethod -Method Post -Uri $Url -TimeoutSec 10
    } catch {
        Write-Host "[error] $($_.Exception.Message)" -ForegroundColor Yellow
        return $null
    }
}

function Show-Tail {
    param(
        [string]$Title,
        [string]$Path,
        [int]$Lines = 10
    )
    Write-Host ""
    Write-Host "---- $Title ----"
    if (Test-Path $Path) {
        Get-Content $Path -Tail $Lines -ErrorAction SilentlyContinue
    } else {
        Write-Host "(no log file)"
    }
}

function Show-Status {
    Clear-Host
    Write-Host "wxzdh monitor console" -ForegroundColor Cyan
    Write-Host "S=start worker  P=pause worker  R=refresh  Q=quit monitor"
    Write-Host "GPT2 live logs are in the separate GPT2 cmd window from startgpt.bat."
    Write-Host ""

    $gpt2 = Try-GetJson "http://127.0.0.1:7865/pool/status" 5
    if (-not $gpt2) {
        $gpt2 = Try-GetJson "http://127.0.0.1:7865/health" 15
    }
    $wx = Try-GetJson "http://127.0.0.1:8787/health"
    $state = Try-GetJson "http://127.0.0.1:8787/runtime/state"
    $task = Try-GetJson "http://127.0.0.1:8787/tasks/latest"
    $conversation = Try-GetJson "http://127.0.0.1:8787/conversation"

    if ($gpt2) {
        $accounts = $gpt2.accounts.accounts | ForEach-Object {
            "$($_.id):busy=$($_.busy),connected=$($_.connected),err=$($_.last_error)"
        }
        Write-Host "[gpt2] ok  $($accounts -join ' | ')" -ForegroundColor Green
    } else {
        Write-Host "[gpt2] not running" -ForegroundColor Red
    }

    if ($wx) {
        Write-Host "[wxzdh] ok  model=$($wx.yunwu_model) target=$($wx.target_chat)" -ForegroundColor Green
    } else {
        Write-Host "[wxzdh] not running" -ForegroundColor Red
    }

    if ($state) {
        Write-Host "[worker] status=$($state.status) alive=$($state.worker_alive) hwnd=$($state.hwnd) rect=$($state.rect -join ',')"
        if ($state.latest_screenshot) {
            Write-Host "[screenshot] $($state.latest_screenshot)"
        }
        if ($state.last_error) {
            Write-Host "[worker-error] $($state.last_error.Split([Environment]::NewLine)[0])" -ForegroundColor Yellow
        }
    }

    if ($task -and $task.task) {
        Write-Host "[latest-task] $($task.task.status) id=$($task.task.task_id)"
        if ($task.task.original_image) {
            Write-Host "[old] $($task.task.original_image.original_path)"
        }
        if ($task.task.output_images -and $task.task.output_images.Count -gt 0) {
            Write-Host "[new] $($task.task.output_images -join ', ')"
        }
        if ($task.task.error) {
            Write-Host "[task-error] $($task.task.error.Split([Environment]::NewLine)[0])" -ForegroundColor Yellow
        }
    }

    if ($conversation -and $conversation.events) {
        Write-Host ""
        Write-Host "[recent-events]"
        $conversation.events | Select-Object -First 5 | ForEach-Object {
            $summary = ""
            if ($_.payload.status) { $summary = " status=$($_.payload.status)" }
            if ($_.payload.has_image_candidate -ne $null) { $summary = " image=$($_.payload.has_image_candidate) center=$($_.payload.image_center -join ',')" }
            if ($_.payload.intent) { $summary = " intent=$($_.payload.intent)" }
            if ($_.payload.paths) { $summary = " paths=$($_.payload.paths -join ',')" }
            if ($_.payload.error) { $summary = " error=$($_.payload.error)" }
            Write-Host "  $($_.created_at) $($_.kind)$summary"
        }
    }

    Show-Tail "gpt2 stdout mirror, if available" $Gpt2Out 8
    Show-Tail "wxzdh stderr" $WxzdhErr 8
}

while ($true) {
    Show-Status
    $deadline = (Get-Date).AddSeconds(5)
    while ((Get-Date) -lt $deadline) {
        if ([Console]::KeyAvailable) {
            $key = [Console]::ReadKey($true).Key
            switch ($key) {
                "S" {
                    Write-Host "[worker] start..."
                    Try-Post "http://127.0.0.1:8787/runtime/start" | Out-Null
                    Start-Sleep -Seconds 2
                    break
                }
                "P" {
                    Write-Host "[worker] stop..."
                    Try-Post "http://127.0.0.1:8787/runtime/stop" | Out-Null
                    Start-Sleep -Seconds 2
                    break
                }
                "R" {
                    break
                }
                "Q" {
                    Write-Host "Quit monitor. Services keep running."
                    exit 0
                }
            }
        }
        Start-Sleep -Milliseconds 200
    }
}
