# Reproduce

## Install

```powershell
cd C:\path\to\wxzdh
python -m pip install -r requirements.txt
```

Set required runtime configuration:

```powershell
$env:WXZDH_TARGET_CHAT = "your-target-chat"
$env:WXZDH_LLM_API_KEY = "your-api-key"
```

## Start API

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8787
```

Or:

```powershell
.\run.ps1
```

## Check Health

```powershell
Invoke-RestMethod http://127.0.0.1:8787/health
```

## Start Worker

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8787/runtime/start
```

## Inspect Runtime

```powershell
Invoke-RestMethod http://127.0.0.1:8787/runtime/state
Invoke-RestMethod http://127.0.0.1:8787/tasks/latest
```

## Stop Worker

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8787/runtime/stop
```

## Compile Check

```powershell
python -m compileall app
```
