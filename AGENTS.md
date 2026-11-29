# AGENTS.md: `nammakural-studio` (NammaKural v6)

Mission: our own voice-agent studio on **LiveKit Agents**, so we never depend on Dograh or a hosted console. It runs:
- the **NammaKural civic grievance agent**: Tamil/Tanglish complaint intake for Tamil Nadu that ends in a bilingual petition;
- a **helpline guide**: an LLM grounded by retrieval.

Both share one runtime, call log, eval runner, publish gate and post-call engine. Product research and history live in the sibling repo `D:\NammaKural` (branch `voice/grievance-e2e-flow-v1`); this repo is the code.

## Session start (spec-driven MD filesystem)
1. Read [`CONTEXT.md`](CONTEXT.md) `## Now`, [`TODO.md`](TODO.md) and only the **tail** of [`LOG.md`](LOG.md).
2. Use [`docs/STATE.md`](docs/STATE.md) for the run commands and the current state table.
3. Find a subsystem's scope, invariants and acceptance tests through [`specs/INDEX.md`](specs/INDEX.md).
4. For history: `D:\NammaKural\docs\handoff\2026-11-29-v6-livekit-studio-session.md`, and `D:\NammaKural\docs\research\voice-blueprint\` (the 253-concept map; its copy is in `docs/blueprint/`).

**Keeping the files:**
- `CONTEXT.md` `## Now` stays at 25 lines or fewer.
- Archive only when `CONTEXT.md` passes 120 lines or `TODO.md` passes 150.
- Tick format: `- [x] ~~task~~ (YYYY-MM-DD, agent)`.
- `LOG.md` is append-only: one row per finished unit of work, never rewrite past rows.
- New subsystem work gets a spec from [`specs/_TEMPLATE.md`](specs/_TEMPLATE.md), with `allowed_paths`, non-goals, invariants and red-first acceptance tests.
- Update `docs/STATE.md` and `coverage/assess.py` when a claim changes.

## Invariants (from NammaKural AGENTS.md, plus v6 rules)
- **I1 Public channels only.**
  - Never automate government logins, OTPs or CAPTCHAs.
  - Submission guidance points to official portals, helplines (1913, 1916, 1912, 1100, 1967) and official emails.
- **I2 Seal in code.**
  - A case is sealed only by two confirmations of the same draft revision, counted by the flow engine. The screen உறுதி counts at most once per revision; the other must be spoken.
  - Casual yes-words never seal, and near-misses of உறுதி are never counted.
  - No LLM decides civic state: the civic agent's `CodeOnlyLLM` raises if called, and every reply is written by code.
  - Since rev 5 an LLM may *read* a collecting-stage turn into slot hints (`runtime/agents/civic_understand.py`). Code keeps a category only from the closed list and only when the caller's words carry a problem cue. It keeps a place only if it is grounded in the caller's words, and the resolver still derives ward and office. Hints never apply at consent, read-back or seal.
- **I3 Ask only what's needed:** no form walls. Ask for a missing field or a disambiguation only.
- **I4 No secrets or personal data in git.**
  - Never commit `.env`, `data/`, keys, tokens, caller audio, real transcripts or personal phone numbers or emails.
  - Evidence comes from the synthetic caller only.
  - Official public channel numbers and emails in `civic_core/assets/data/` are allowed.
- **I5 Workspace isolation:** don't touch `D:\ContentStudio`, `D:\learning\learning-tracker` or another hackathon entry (TailorLoop). Clones and builds stay on D: (C: is nearly full).
- **I6 Verified quality bar.** Never report UI or code as done without:
  - `python -m pytest`;
  - the eval suites;
  - `python scripts/ui_check.py --db <copy>` (0 console/page errors, 0 overflow at 1440/768/390, the civic flow reaches a sealed petition);
  - `impeccable detect --json` = `[]` on the rendered screens.

  Voice claims need a voice probe or a real call on the running stack.
- **I7 Honesty.**
  - No fake receipts and no VERIFIED state.
  - Sandbox delivery stops at `SENT` with `sandbox=1` and no office reference, and live delivery without an adapter is refused.
  - "Verified" in `coverage/assess.py` needs a test id, eval run or probe file.
  - Skipped eval cases never count as passed.
- **I8 Fail closed.**
  - Operator routes need hashed tokens; with none configured they return 503.
  - Worker routes need the service token.
  - Callers never choose a session: the API mints the token and freezes the config snapshot.

## Commands
```powershell
python scripts/init_env.py              # once: .env + data/admin-token.txt (never print or commit them)
docker compose up --build               # LiveKit + API/studio :8000 + worker + post-call worker
python -m pytest
python -m evals.runner --agent civic --suite civic_e2e --repeat 2      # also civic_golden, civic_consent, helpline
python -m scripts.voice_probe --agent civic-grievance                  # synthetic caller through the full stack
python coverage/assess.py
```
Use `.venv` (Python 3.11, uv cache on `D:\.cache\uv`). Playwright lives in the system Python 3.11.

## Layout
- `runtime/`: LiveKit worker (`studio-runtime`), agents (`civic.py`, `helpline.py`), recorder.
- `civic_core/`: build 5's civic core, the petition generator `draft.py`, and the assets (packs, locales, data).
- `studio_api/`: FastAPI (auth, versions, gate, calls, evals, overview, coverage, internal ingest).
- `postcall/`: completion + outbox worker.
- `evals/`: runner and suites.
- `studio/`: UI (`index.html`, `call.html`, `assets/`).
- `coverage/`: blueprint assessment.
- `scripts/`: env, tokens, voice probe, UI check.
- `evidence/`: probe JSON and UI screenshots (synthetic only).
- `specs/`: subsystem specs.
- `docs/STATE.md`.
