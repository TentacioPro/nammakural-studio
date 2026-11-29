# NammaKural Studio (v6)

Our own local voice-agent studio. It runs on **LiveKit Agents** (self-hosted LiveKit server), uses Sarvam for Tamil speech, and serves two agents with different architectures from one runtime, call log, eval runner and publish gate:

| Agent | Architecture | What decides the words |
|---|---|---|
| `civic-grievance`: NammaKural civic complaint intake | `civic_flow` | Build 5's flow engine, NLU, safety table, PII firewall and double-confirm seal (in code). No LLM. |
| `helpline-guide`: tells callers which public helpline to call | `rag_llm` | Sarvam LLM (`sarvam-105b`), with retrieval run in code before each reply and a check before speech that drops any sentence with an unretrieved number. |

Status on 29 Nov 2026: runs end to end locally and has been verified with a synthetic voice caller (below). **Not deployed publicly, and no human has called it yet.**

## Run it
```powershell
python scripts/init_env.py          # writes .env (fresh LiveKit keys, service token, admin token hash) + data/admin-token.txt
# put SARVAM_API_KEY=... into .env (or set it in your shell before init_env)
docker compose up --build           # LiveKit + API/studio + LiveKit worker + post-call worker
```
- Studio: http://localhost:8000: sign in with the token in `data/admin-token.txt`. Open an agent and use **Test** for a text or voice call.
- Citizen page: http://localhost:8000/call?agent=civic-grievance (only agents listed in `STUDIO_PUBLIC_AGENTS`).
- More operator tokens: `python -m scripts.new_token operator`, then append the printed hash to `STUDIO_OPERATOR_TOKENS`.
- Only browsers on the same machine can connect (`livekit.yaml` uses `node_ip: 127.0.0.1`). Other devices need the host's IP there, or a TURN server.

Tests and evals (no keys needed; the helpline agent's LLM cases are reported as skipped without `SARVAM_API_KEY`):
```powershell
python -m pytest
python -m evals.runner --agent civic --suite civic_golden --repeat 2
python -m evals.runner --agent helpline --suite helpline
python -m scripts.voice_probe --agent civic-grievance     # synthetic voice caller through the real stack (needs the stack + key)
```

## How a call flows
1. The studio (or `/call`) asks the API for a call. The API freezes the agent revision's config into a call row, then mints a 10-minute LiveKit token for a server-chosen room, with an explicit dispatch to the worker `studio-runtime` carrying only the call id.
2. The worker fetches that snapshot and builds an `AgentSession`:
   - Sarvam streaming STT (`saaras:v3`);
   - Silero VAD;
   - Sarvam streaming TTS (`bulbul:v3`);
   - LiveKit turn handling: endpointing 0.5–3.0 s, VAD interruption after 0.5 s, false-interruption resume after 2 s, re-prompts when the caller goes quiet.
3. The recorder sends every event through build 5's PII firewall, then to the API. The API turns them into turns: transcript, stage timings, interruption flag and decision.
4. When the call closes, the **post-call worker**, a separate process, finalises it under a lease with checkpoints:
   - summary: status vs disposition;
   - QA sample with automatic tags;
   - case outbox;
   - webhook.

   It then drains the outbox with backoff and a dead-letter queue. Sandbox delivery writes a file marked TEST and stops at `SENT`. It never invents an office reference, and live delivery is refused because no channel adapter exists.

```
browser/WebRTC ── LiveKit SFU ── worker (AgentSession: Sarvam STT → agent → Sarvam TTS; Silero VAD)
      │                              │ events (PII-scrubbed)
      └── studio ── API (SQLite) ◄───┘          post-call worker (lease, checkpoints, outbox, DLQ)
```

## What is verified, with evidence
| Claim | Evidence |
|---|---|
| Civic golden 21/21 and consent 6/6, ×2 repeats, on rev 3 (the 20 build-5 live cases plus cases found in v6 voice runs) | eval runs in the studio; `evals/suites/` |
| Helpline 13/13 ×2 on rev 2, incl. 3 live Sarvam LLM cases | eval run `evr_49870eef63` |
| Publish gate: needs passing eval runs for that revision; fully skipped runs don't count | `tests/test_studio_api.py` |
| Barge-in over WebRTC: agent audio stops **859 ms** (civic) / **828 ms** (helpline) after the caller starts talking over it, with `min_words: 0`; 1828 / 3390 ms with `min_words: 1` | `evidence/voice/voice-probe-*.json` |
| Server reply latency (user stops → agent speaks, LiveKit metric): p50 707 ms, p90 1359 ms over 28 agent turns; civic ~700 ms (500 ms of it is the end-of-turn wait), helpline 1.1–1.8 s | Overview screen; probe files |
| Fail-closed operator auth, service token, server-minted call tokens, no default secrets | `tests/test_studio_api.py` |
| Durable completion survives a crash and a lost lease; outbox idempotent; webhook dead letter and retry; no VERIFIED state, no fake receipts | `tests/test_studio_api.py` |
| UI: 13 screens × 1440/768/390 px, 0 console/page errors, 0 overflow, no junk text; `impeccable detect --json` = `[]` on every rendered screen and both pages | `evidence/ui/ui-check.json`, `scripts/ui_check.py` |

The blueprint coverage view (studio → Blueprint coverage) reads `docs/blueprint/BLUEPRINT.json` and `coverage/coverage.json` (generated by `coverage/assess.py`, with evidence per concept).

| | Assessed | Verified | Built, unverified | Partial | Missing | Not needed |
|---|---|---|---|---|---|---|
| civic-grievance | 93 of 253 | **47** (46 generic) | 18 | 17 | 9 | 2 |
| helpline-guide | 88 of 253 | **42** | 19 | 16 | 9 | 2 |

Build 5 had 0 verified. The remaining ~160 concepts are **not assessed** (shown as U), not passed.

## What does not work yet (found by running it)
- **The civic seal has never been completed by voice.** Sarvam heard the synthetic caller's "உறுதி" as "உன்னோடி" / "உனதி", and "தெருவிளக்கு" as "தெருவளப்பு". Key terms only reach `saaras:v4`, and v4 dropped a lone "ஆமா" in our probe, so rev 3 stays on v3. The next steps:
  - a human call;
  - WER per segment (Q6);
  - possibly a screen "Confirm" button plus one spoken உறுதி, which AGENTS.md I2 allows.
- **No Tamil turn model**: LiveKit's multilingual turn detector (v0.4.1-intl) and Smart Turn v3 both lack Tamil. End of turn is Sarvam's endpointing plus a fixed 0.5 s.
- **Backchannels can interrupt**: LiveKit's backchannel boundary needs its adaptive (cloud) detector; self-hosted uses VAD mode.
- **Caller audio is not recorded** (no egress), so per-turn audio playback in call review is absent and says so.
- **Latency is the server clock**; the browser doesn't report playback start.
- **Single box**:
  - SQLite, not Postgres;
  - session state in the job process;
  - no TURN, no TLS;
  - not deployed.
- **Iteration 6 milestones F–K** (data packs, IMAP replies and SLA, contract-driven intake, location pipeline, Postgres, WER) are not done. This build moved the runtime and the post-call pattern under them.

## Security baseline
- Operator routes need a bearer token whose SHA-256 is in `STUDIO_OPERATOR_TOKENS` (viewer, operator or admin). With none configured, they answer 503.
- Worker → API routes need `STUDIO_SERVICE_TOKEN` (32+ chars).
- Callers can't choose a session: the API picks the room and mints a short-lived token.
- No secret has a default. `.env` and `data/` are git-ignored.
- Dependencies:
  - hash-locked (`requirements.lock`, `pip --require-hashes`);
  - base image and LiveKit image pinned by digest;
  - livekit-client vendored at 2.15.8.
- Containers run as uid 10001 with a read-only root and `no-new-privileges`.

## Layout
`runtime/`: LiveKit worker, the two agents, recorder · `civic_core/`: build 5's civic core (its home-made VAD, end-of-turn, DSP, ASR and TTS adapters are deleted) · `studio_api/`: API · `postcall/`: completion and outbox worker · `evals/`: runner and suites · `studio/`: UI · `coverage/`: blueprint assessment · `scripts/`: env, tokens, voice probe, UI check · `evidence/`: probe and UI results (synthetic caller only, no audio).

Patterns from Dograh (BSD-2) and dependencies are credited in `NOTICE`.
