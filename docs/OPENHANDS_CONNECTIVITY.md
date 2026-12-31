# OpenHands connectivity gate: preserved failure evidence

Executed before live agent integration. The user later explicitly approved switching
live inference to native Google Gemini. No OpenHands runtime adapter or LiteLLM dependency
is active in OpsLedger. The diagnostic script remains available for reproducibility.

The secure gate read `LLM_API_KEY` locally or through hidden input; it never displayed
or persisted the key. This is the inference key, not the Cloud management API key.
The official OpenHands SDK source at commit
`de083aaac0ffa744f25bca5ff09adcd10b892a57` established
`https://llm-proxy.app.all-hands.dev`, model discovery and completion conventions.
The SDK was studied, not installed. Its required identity prefix was tested; applicable
MIT attribution is retained in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

`GET /v1/models` returned HTTP 200 and listed exact account model identifiers, including
`gpt-5-mini-2025-08-07` and `claude-haiku-4-5-20251001`. Seven bounded completion requests
returned HTTP 403 / proxy-policy rejection. They did not return text, tool calls or usage.

| Probe | Route | Outcome | Measured latency |
| --- | --- | --- | --- |
| GPT-5-mini text, no SDK identity | `/v1/chat/completions` | 403 | 2447.503 ms |
| GPT-5-mini forced function, no SDK identity | `/v1/chat/completions` | 403 | 1725.847 ms |
| GPT-5-mini route diagnostic | `/chat/completions` | 403 | Not retained as a timed result |
| GPT-5-mini text, SDK identity | `/v1/chat/completions` | 403 | 2214.143 ms |
| GPT-5-mini forced function, SDK identity | `/v1/chat/completions` | 403 | 1093.141 ms |
| Haiku text, SDK identity | `/chat/completions` | 403 | 1539.999 ms |
| Haiku forced function, SDK identity | `/chat/completions` | 403 | 4792.353 ms |

The Haiku catalog request took 2140.4 ms. No successful OpenHands inference, ADK connector
compatibility, token usage or billed cost was verified. Rejected-request billing is
unknown; these failures are not reported as zero-cost inference. Raw provider errors,
headers, credential values and private reasoning are excluded from engineering evidence.

```powershell
.venv/Scripts/python.exe backend/scripts/check_openhands.py --no-prompt --output tmp/openhands-gate.json
```

Do not rerun paid connectivity probes merely to reproduce a documented blocker. Model
discovery succeeding did not establish inference permission; switching provider required
the user's explicit approval, which was obtained before the Gemini integration.
