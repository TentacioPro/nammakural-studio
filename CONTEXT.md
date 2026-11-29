# CONTEXT: nammakural-studio (NammaKural v6)

Updated: `2026-11-29 23:20 IST` · Repo: [TentacioPro/nammakural-studio](https://github.com/TentacioPro/nammakural-studio) (public, `main`) · Stack: LiveKit Agents 1.9 + livekit-server 1.9.4 (self-hosted, Docker) · Sarvam `saaras:v3` STT, `bulbul:v3` TTS, `sarvam-105b` LLM · Silero VAD · FastAPI + SQLite (WAL) · vanilla-JS studio (Theru look) · GitHub Actions CI

## Now
- **Resume here (29 Nov 23:20 IST).** Stack runs locally: `docker compose up -d --build`; studio http://localhost:8000 (token `data/admin-token.txt`, never paste it), citizen `/call?agent=civic-grievance`. Details: [docs/STATE.md](docs/STATE.md).
- **Deadline:** Round 2 closes **30 Nov 23:59 IST** (Scaler page says 30 Nov). Same problem statement for every team; top 1,000 go to a 24 h finale in Bengaluru on 13 Dec.
- **Published:** `civic-grievance` **rev 5** and `helpline-guide` rev 2. Sarvam credits were topped up (₹500) on 29 Nov.
- **Civic rev 5 does:**
  - meta turns (help, hello, "கேக்குதா?", "connect me") answered at every state;
  - repair by cause; no reply twice in a row; no human offered;
  - an LLM *reads* free speech into checked slot hints, while code writes every reply and owns consent, read-back and seal (I2, [spec 013](specs/013-civic-repair-understanding/SPEC.md)).
- **UI ([spec 014](specs/014-ui-restore/SPEC.md)):**
  - citizen `/call` app: consent, live slip, hazard, ticks, receipt, history;
  - studio: Overview with funnel and alerts, live Calls + 5 review tabs, 13 Configure panels, Cases.
- **Verified:** evals ×2 (golden 22/22, consent 6/6, e2e 6/6, repair 13/13, understanding 10/10 with live LLM, helpline 13/13); 30 pytest; UI gate 94 checks ×3 widths, impeccable `[]`; CI green.
- **Voice probes (synthetic caller):** civic `call_470db21d68344c82` (rev 5) sealed and understood a garbled greeting and a natural phrasing; helpline `call_1aafbc0f5ddb431a` gave 1913 then 1916 after barge-in. Reply ~0.7 s, ~1.2–1.4 s on turns that call the LLM.
- **Not verified:** no human call since the fixes (the only one, on rev 4, failed). Citizen live stages were checked from real agent cards, not in a browser call.
- **Weak:** STT mishears "உறுதி" (seal leans on screen + "confirm"). Six categories only. The help reply is ~12 s long. The helpline answers "சரி நன்றி" badly.
- **Next, in order** (details in [TODO.md](TODO.md)):
  1. Owner: human calls with 4–6 real people (consent; no transcripts in git).
  2. Public link: LiveKit Cloud (the owner creates the account) + a tunnel for :8000 (spec 009).
  3. ≤3 min demo video, using Wispr Flow as the brief asks.
  4. Submit: repo, video, link.
- **I4 trap:** `scripts/ui_check.py` copies the live DB. Delete real human calls from the copy first (e.g. `call_d446ed6c82664047`).

## Standing decisions
- **Runtime:** LiveKit Agents (owner's choice over Pipecat).
  - Self-hosted, so interruption runs in `vad` mode: adaptive interruption needs LiveKit Cloud.
  - No Tamil turn model exists (LiveKit v0.4.1-intl, Smart Turn v3), so end of turn is Sarvam endpointing plus 0.5 s.
- **Studio:** our own UI and API, not Dograh. Dograh's post-call patterns are adapted (BSD-2, credited in [NOTICE](NOTICE)).
- **Agents:**
  - Civic replies come from build 5's deterministic core; since rev 5 an LLM only reads turns into slot hints that code validates (AGENTS.md I2).
  - The helpline agent is the LLM architecture, proving the studio is generic.
  - Preemptive generation is off for civic (state mutates per turn).
- **Delivery:** sandbox only. No live channel adapter until delivery partners exist (NammaKural W5).

## Entry points
[AGENTS.md](AGENTS.md) · [TODO.md](TODO.md) · [LOG.md](LOG.md) · [specs/INDEX.md](specs/INDEX.md) · [docs/STATE.md](docs/STATE.md) · [README.md](README.md) · [NOTICE](NOTICE) · blueprint copy [docs/blueprint/BLUEPRINT.json](docs/blueprint/BLUEPRINT.json) · NammaKural handoff `D:\NammaKural\docs\handoff\2026-11-29-v6-livekit-studio-session.md`
