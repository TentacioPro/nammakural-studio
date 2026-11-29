# CONTEXT: nammakural-studio (NammaKural v6)

Updated: `2026-11-29` · Repo: [TentacioPro/nammakural-studio](https://github.com/TentacioPro/nammakural-studio) (public, `main`) · Stack: LiveKit Agents 1.9 + livekit-server 1.9.4 (self-hosted, Docker) · Sarvam `saaras:v3` STT, `bulbul:v3` TTS, `sarvam-105b` LLM · Silero VAD · FastAPI + SQLite (WAL) · vanilla-JS studio (Theru look) · GitHub Actions CI

## Now
- **Runs locally end to end:** `python scripts/init_env.py`, then `docker compose up --build`.
  - Studio at http://localhost:8000 (token in `data/admin-token.txt`); citizen page at `/call?agent=civic-grievance`.
  - Run and state details: [docs/STATE.md](docs/STATE.md).
- **Agents (published):**
  - `civic-grievance` rev 4: code-only flow, live draft card, screen consent/confirm, bilingual petition.
  - `helpline-guide` rev 2: LLM + retrieval + a number check.
- **Verified** (synthetic voice probe + evals + CI):
  - civic call sealed by voice + screen over LiveKit, then SENT (sandbox);
  - barge-in stops the agent in ~0.85 s; server reply p50 707 ms / p90 1359 ms;
  - golden 22/22, consent 6/6, e2e 6/6, helpline 13/13 (×2);
  - 24 pytest; UI 40 checks; impeccable `[]`.
- **Coverage** ([coverage/assess.py](coverage/assess.py)): civic 52 V and helpline 42 V of 253 blueprint concepts (build 5: 0). About 160 are not assessed.
- **First human call (29 Nov, rev 4):** STT and barge-in were fine; the code-only flow failed on non-complaint turns (help, hello, "can you hear me", "connect me"): it falsely said "couldn't hear", repeated one line 4 times and offered a human that doesn't exist. **Fixed in code** (`runtime/agents/civic_repair.py`, suite `civic_repair` 13/13 ×2); the merged interrupted reply in call review is fixed too. **Voice probe after top-up (29 Nov 22:36):** help at consent and "ஹலோ, கேட்குதா?" answered and bridged, repeat guard fired, sealed → SENT (sandbox); e2e ~0.7 s. A human call is still the real test.
- **Civic rev 5 (29 Nov, published via gate):** an LLM *reads* free speech into checked slot hints (category from a closed list + problem cue, place grounded in the caller's words); code still writes every reply and owns consent/read-back/seal. 10-phrase probe: problem+place right in 9/10 (keyword-only lost one of them in 7/10). Voice probe call_470db21d68344c82: garbled greeting and natural phrasing understood, sealed. Cost: +0.5-0.7 s on the turns that call it.
- **UI restored from the 26-screen mockup (29 Nov):** citizen `/call` (welcome/consent, live slip, hazard alert, read-back ticks, receipt + status, My requests) and operator Overview (funnel, alerts, providers), live-refreshing Calls + 5-tab call review, agent Configure panels (13), Cases + case view. Gate: 94 checks ×3 widths clean, impeccable `[]`. Live citizen stages are verified from real agent cards via the text-test API, not by a human in a browser yet.
- **Weak:** Sarvam misreads short Tamil words on the synthetic caller (உறுதி → உன்னோடி/உனதி, a lone ஆமா dropped). The seal leans on screen + one spoken word, with "confirm" as the fallback. 
- **Missing:** deploy (TURN/TLS/public IP), caller-audio egress, browser playback clock, Postgres, WER, iteration 6 F–K.
- **Next:** see [TODO.md](TODO.md): owner voice call → deploy → demo video → WER → F–K.
- **Round 2 (NammaKural) closes 30 Nov 23:59 IST.** The owner fills the deck placeholders, records a ≤3 min demo from Studio → civic → Test, and submits the form.

## Standing decisions
- **Runtime:** LiveKit Agents (owner's choice over Pipecat).
  - Self-hosted, so interruption runs in `vad` mode: adaptive interruption needs LiveKit Cloud.
  - No Tamil turn model exists (LiveKit v0.4.1-intl, Smart Turn v3), so end of turn is Sarvam endpointing plus 0.5 s.
- **Studio:** our own UI and API, not Dograh. Dograh's post-call patterns are adapted (BSD-2, credited in [NOTICE](NOTICE)).
- **Agents:**
  - Civic replies come from build 5's deterministic core.
  - The helpline agent is the LLM architecture, proving the studio is generic.
  - Preemptive generation is off for civic (state mutates per turn).
- **Delivery:** sandbox only. No live channel adapter until delivery partners exist (NammaKural W5).

## Entry points
[AGENTS.md](AGENTS.md) · [TODO.md](TODO.md) · [LOG.md](LOG.md) · [specs/INDEX.md](specs/INDEX.md) · [docs/STATE.md](docs/STATE.md) · [README.md](README.md) · [NOTICE](NOTICE) · blueprint copy [docs/blueprint/BLUEPRINT.json](docs/blueprint/BLUEPRINT.json) · NammaKural handoff `D:\NammaKural\docs\handoff\2026-11-29-v6-livekit-studio-session.md`
