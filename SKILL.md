---
name: WhistleLock
description: Use this when someone already has a whistle file and needs a local hashed drop ledger plus a local dead-man copy. File bytes are AES-256-GCM; the operator holds the key. Not a mailer. Hosted /v1 never stores drops. Dual surface: Worker /v1 + catalog MCP. This Worker /v1/mesh/* PROXY to aziel-runtime via AZIEL_RUNTIME. Suite mesh default OFF. QNM-BUILD-1.0 live|locked|isolated. QNS-CD-1.0 photon QNS1 packet transfer (hub cite / Worker mesh cross-map only; no public qnsd proxy). No Node Gate. No auto-heal. Not anonymity. Author Aziel Eliab.
---

# WhistleLock skill

WhistleLock is a **local folder** that copies a file you already have, hashes it, seals the file bytes with AES-256-GCM, and chains the row. The operator holds the key. The store does not keep the key. Hashing is not confidentiality. If you stop checking in, it opens a packet you already placed into `released/`. **It does not mail.** It does not rotate From: addresses. It does not hide your IP. It does not scrape inboxes.

Call it when:

- the operator already holds a file (a `.eml` they saved, a PDF, a note) and wants a hashed drop;
- they want a dead-man **copy on this machine**, not a send path.

Do **not** call it to send anonymous mail, mask IP, hunt inboxes, or store whistle files on the hosted Worker.

Author: **Aziel Eliab**. Apache-2.0. Paper WL-WP-0.1. DOI [10.5281/zenodo.22257762](https://doi.org/10.5281/zenodo.22257762) (that preprint also covers FoldLock; this product is WhistleLock only).

## Hosted /v1 never stores drops

The Worker is a counted download + a preview API.

- `GET /v1/health` — liveness. Does not increment downloads.
- `POST /v1/hash-preview` — SHA-256 of posted bytes. **Not stored.**
- `POST /v1/canon-preview` — hash a proposed ledger row. **Not stored.**
- `GET /v1/skill` — this markdown. Does not increment downloads.
- `GET /v1/mesh` — PROXY suite mesh status. Default OFF. QNM live|locked|isolated. QNS-CD-1.0 cross-map. Never enables. No public qnsd proxy.
- `GET /v1/mesh/nodes` — PROXY Live Nodes roster (5-minute presence).
- `POST /v1/mesh/{enable,disable,join,heartbeat,leave,broadcast}` — PROXY. Bearer required to enable. No auto-heal. Anon-broadcast is not a publish path.

Hosted never holds whistle files. Hosted is not a mailer.

Always send `User-Agent: Mozilla/5.0`. Cloudflare Workers may 403 empty agents.

## OpenAPI and MCP

- This Worker OpenAPI: https://whistlelock-download-tracker.vibelock.workers.dev/openapi.json
- Catalog OpenAPI: https://aziel-runtime.vibelock.workers.dev/openapi.json
- MCP: `POST https://whistlelock-download-tracker.vibelock.workers.dev/mcp`
- Catalog MCP: `POST https://aziel-runtime.vibelock.workers.dev/mcp`

Works with ChatGPT (GPT Actions / OpenAI), Grok (xAI), Venice, Claude (Anthropic), Cursor (MCP), Glama (MCP), Perplexity, Microsoft Copilot / Bing, Google Gemini / Vertex, Mistral, Meta AI, Apple Intelligence surfaces, Amazon Q tooling, DuckAssist, You.com, Cohere, and other MCP/OpenAPI-capable assistants. Catalog MCP `mesh_*` + FragGate `slug=mesh`. Suite mesh default OFF. QNM-BUILD-1.0 live|locked|isolated. QNS-CD-1.0 photon QNS1 packet transfer (hub cite / Worker mesh cross-map only; local qnsd in [qnm-node](https://github.com/AzielEliab/qnm-node); runtime cites in [aziel-runtime](https://github.com/AzielEliab/aziel-runtime); pair custody on [AZInterface](https://github.com/AzielEliab/azinterface); no public proxy). No Node Gate. No auto-heal. Not anonymity.

ChatGPT: GPT Actions → Import from URL (no auth). Grok: import the OpenAPI as a custom tool, or MCP. Venice: HTTP tools. Claude, Cursor, Glama, and other MCP clients: `POST` the Worker or catalog MCP URL. Other OpenAPI-capable assistants: import the same OpenAPI.

Counted install (this Worker, HTTP 200 gzip, no 302 to GitHub):

```bash
curl -fsSL https://whistlelock-download-tracker.vibelock.workers.dev/install.sh | bash
```

Then `whistlelock ui` → http://127.0.0.1:8873 (loopback only). Tap **Init / Drop / Check in / Arm / Tick / Verify**. Dead-man copy is local. Does not mail.

## Honest one-liner

THIS IS a local directory store with AES-256-GCM file bytes + chained rows + local dead-man copy. The key is not in the store. Ledger labels are not encrypted. THIS IS NOT a mailer, mixnet, IP mask, inbox scraper, UL, FoldLock, EmployeeLock, or GodLock.

Forks are welcome and always allowed.

## Catalog + local UI

Author: **Aziel Eliab**. Honest scope: Local drop ledger + dead-man copy. Not a mailer. Hosted never holds whistle files.

- Catalog product: https://aziel-runtime.vibelock.workers.dev/p/whistlelock/
- Catalog OpenAPI: https://aziel-runtime.vibelock.workers.dev/openapi.json
- Catalog MCP: `POST https://aziel-runtime.vibelock.workers.dev/mcp`
- This Worker skill: `GET https://whistlelock-download-tracker.vibelock.workers.dev/v1/skill`
- This Worker OpenAPI: https://whistlelock-download-tracker.vibelock.workers.dev/openapi.json
- Sample payload: `GET https://whistlelock-download-tracker.vibelock.workers.dev/v1/example`
- Suite mesh: `GET https://whistlelock-download-tracker.vibelock.workers.dev/v1/mesh` PROXY (default OFF)

Local UI: **Import JSON file** (`type=file`) and **Export JSON**. Then `whistlelock doctor`. Worker homepage Live Nodes strip polls `GET /v1/mesh` (default OFF). QNS-CD-1.0 is a hub cite / Worker mesh cross-map only — not a Softwares-tab product.

Same assistants as above. ChatGPT: GPT Actions. Grok: import catalog or Worker OpenAPI as a custom tool, or MCP. Venice: HTTP tools. Claude, Cursor, Glama, and other MCP clients: `POST` the catalog or Worker MCP URL. Suite mesh: `GET /v1/mesh` PROXY (default OFF). Catalog MCP `mesh_*` + FragGate `slug=mesh`. QNS-CD-1.0 photon QNS1 packet transfer is a cite only.
