# Troubleshooting

## WeChat Window Is Not Ready

Confirm WeChat is installed, logged in, and visible or restorable. Then call:

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8787/runtime/start
```

## Wrong Window In Screenshot

The MVP should capture from the WeChat window handle. If the screenshot shows another window, stop the worker, bring WeChat back to a normal visible state, and restart the worker.

## Original Image Acquisition Fails

The MVP saves original images through WeChat's GUI Save As flow. If the image viewer or Save As dialog layout changes, image acquisition may fail and the task can enter a failed or retryable state.

## Local Image API Timeout

Check the local GPT2 image API:

```powershell
Invoke-RestMethod http://127.0.0.1:7865/health
```

If the image API is stalled, restart that service before retrying the latest task.

## LLM API Key Missing

Set the required key before starting the service:

```powershell
$env:WXZDH_LLM_API_KEY = "your-api-key"
```

## Old Message Retrigger

Use `/runtime/stop`, inspect `/tasks/latest`, then restart the worker after the UI settles. The MVP suppresses self-sent messages, but it is still a supervised local automation loop.
