# Review

## Status

Prepared as a v1 local open-source snapshot.

## Verification Scope

- WeChat window selection.
- Window-handle screenshot capture.
- Original-image acquisition.
- LLM JSON decision.
- System-send suppression.
- Python compile check.

## Known External Risk

Successful image editing depends on the local GPT2 image API. The project handles timeout/failure as task state, but it cannot make that external local service reliable by itself.

## Open-Source Hygiene

The repository snapshot excludes runtime state and captured user data:

- `data/runtime/`
- `data/*.db`
- `data/image/`
- `__pycache__/`
- logs
- screenshots
- generated task state
- captured chat content
