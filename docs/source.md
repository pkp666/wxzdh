# Source Material

This file records the standardized source material used to generate the v1 GitHub snapshot.

## Title

wxzdh WeChat Auto Customer Service MVP

## Summary

A local Windows FastAPI and WeChat GUI automation MVP for supervising one customer-service chat with LLM and optional image-editing support.

## Source Markdown

The project starts a local FastAPI control service, keeps a configured WeChat chat open, detects active chat changes from a handle-bound screenshot, saves WeChat original images through GUI Save As, sends task context and images to an OpenAI-compatible LLM provider, calls a local GPT2 reverse image API when image editing is required, saves processed images locally, and sends reply text and processed images back through the WeChat desktop UI.

The MVP boundary is intentionally narrow:

- one configured target chat
- one logged-in Windows desktop session
- WeChat visible or restorable
- image acquisition through GUI Save As
- hash-based change detection
- LLM-driven task classification
- local GPT2 image API integration

Runtime data, screenshots, local databases, generated images, logs, and captured chat content are excluded from the open-source snapshot.
