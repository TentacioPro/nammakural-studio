# State (updated 29 Nov 2026)

The session-start files are [AGENTS.md](../AGENTS.md) → [CONTEXT.md](../CONTEXT.md) → [TODO.md](../TODO.md) → [LOG.md](../LOG.md) tail → [specs/INDEX.md](../specs/INDEX.md). This page is the run guide and state table.

Context for a new session in this repo. Product background lives in the NammaKural repo (`D:\NammaKural`, branch `voice/grievance-e2e-flow-v1`):
- `CONTEXT.md`;
- `docs/handoff/2026-11-29-v6-livekit-studio-session.md`: full decisions, the bugs found and fixed, open items;
- `docs/research/voice-blueprint/`: the 253-concept map;
- `docs/build/bundle/PROMPT_ITERATION_6.md`: milestones F–K and the API contract.

## Run and look
```powershell
python scripts/init_env.py        # once; copies SARVAM_API_KEY from your shell if set (or edit .env)
docker compose up --build
```
Studio: http://localhost:8000. Sign in with the token in `data/admin-token.txt` (git-ignored; never paste it into chat or commits).
- **Voice test:** Agents → *NammaKural civic grievance* → Test → Start voice call. Use real Chrome; the mic is needed. The live draft card under the call has the consent and உறுதி buttons and a type box.
- **Citizen page:** http://localhost:8000/call?agent=civic-grievance.
- **Synthetic caller through the whole stack:** `python -m scripts.voice_probe --agent civic-grievance` (or `helpline-guide`). Results land in `evidence/voice/`.

## Where things stand
| Area | State |
|---|---|
| Runtime | LiveKit Agents 1.9 worker `studio-runtime`. Sarvam `saaras:v3` streaming STT (high VAD sensitivity), `bulbul:v3` TTS, Silero VAD. VAD barge-in with `min_words: 0`, false-interruption resume, 2 silence nudges. |
| Agents | `civic-grievance`, published rev 4: code-only flow, live draft card, screen consent/confirm, bilingual petition. `helpline-guide`, published rev 2: LLM with retrieval and a number check. |
| Verified | Civic sealed by voice + screen over LiveKit and SENT (sandbox). Barge-in 859 / 828 ms; reply p50 707 ms (server clock). Golden 22/22, consent 6/6, e2e 6/6, helpline 13/13, all ×2. 24 pytest; UI gates incl. the civic flow; CI green. |
| UI | Citizen `/call`: welcome/consent, live call with slip, hazard alert, read-back ticks, receipt + status timeline, My requests. Studio: Overview (tiles, funnel, latency, alerts, providers), Calls (live refresh) + call review tabs, Agents (Configure panels, JSON & versions, Test), Cases + case view, Evals, Post-call, Coverage. |
| Understanding | Civic rev 5: LLM reads free speech into checked slot hints; code writes replies and owns consent/seal (AGENTS.md I2). Sarvam credits topped up 29 Nov. |
| Coverage | `coverage/assess.py`: civic 52 V, helpline 42 V of 253; the other ~160 not assessed. |
| Weak | Sarvam misreads short Tamil words on the synthetic caller (உறுதி → உன்னோடி/உனதி), so the seal leans on screen + one spoken word, with 'confirm' as fallback. No human call yet. |
| Missing | Audio recording (egress), browser playback clock, TURN/TLS, Postgres, public deploy, iteration 6 F–K, WER. |

## Next, in order
1. Owner voice call on each agent, then review it in Calls (turn timings, interruptions, decisions).
2. Measure STT on short Tamil answers (WER, Q6). Key terms need `saaras:v4`, which dropped a lone "ஆமா" in our probe.
3. Deploy: a public IP in `livekit.yaml` (`node_ip`) or TURN, plus TLS in front of 7880 and 8000.
4. Round 2 demo video from the studio voice test.
5. Iteration 6 F–K on this runtime; WER (Q6); egress recording with consent; Postgres.

## Rules that bite
- **Keys and data:**
  - never commit `.env`, `data/`, keys, caller audio or real transcripts (I4);
  - evidence here is from the synthetic caller only.
- **Honesty:**
  - "verified" in `coverage/assess.py` needs a test id, eval run or probe file;
  - nothing may claim delivery to an office: sandbox stops at `SENT`, with no reference.
- **Disk and repo:** clones and builds stay on D: (C: is nearly full); the OSS clones for reading are in `D:\NammaKural\scratch\oss\`.
- **Ignore rules:** `.gitignore` anchors `/data/`. A bare `data/` once hid `civic_core/assets/data/` from git.
