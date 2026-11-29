# TODO: nammakural-studio

Legend: `[ ]` open, `[x]` done (`- [x] ~~task~~ (YYYY-MM-DD, agent)`), `[~]` waiting on the owner. Context: [CONTEXT.md](CONTEXT.md). Specs: [specs/INDEX.md](specs/INDEX.md).

## Objective: v6 runtime and studio (done 29 Nov)
- [x] ~~Read the blueprint, five OSS surveys, Dograh/TEN reuse note, iteration 6 prompt and build 5 source; pick LiveKit Agents 1.9 + Sarvam plugin~~ (2026-11-29, claude)
- [x] ~~001 LiveKit runtime: self-hosted server, generic worker `studio-runtime`, Sarvam streaming STT/TTS, Silero VAD, VAD barge-in, false-interruption resume, silence nudges~~ (2026-11-29, claude)
- [x] ~~002 Civic agent: build 5 core behind `llm_node` (home-made VAD/EOT/ASR/TTS deleted), spoken consent gate, CodeOnlyLLM~~ (2026-11-29, claude)
- [x] ~~003 Helpline agent: Sarvam LLM, retrieval in `llm_node`, number check before speech~~ (2026-11-29, claude)
- [x] ~~004 Studio API + UI: versions, diff, publish gate, per-call snapshot, calls/turns, call review, text + voice test, evals, overview, post-call, blueprint coverage, `/call`~~ (2026-11-29, claude)
- [x] ~~005 Post-call engine: lease + checkpoints + sweeper, outbox + backoff + DLQ, receipts, status vs disposition, sampled QA, prompt replay~~ (2026-11-29, claude)
- [x] ~~006 Security baseline: fail-closed hashed operator tokens, service token, server-minted call tokens, no default secrets, hash-locked deps, digest-pinned images, non-root read-only containers~~ (2026-11-29, claude)
- [x] ~~007 Evals and gates: suites with repeat N, publish gate, voice probe, UI check, coverage/assess.py, GitHub Actions CI~~ (2026-11-29, claude)
- [x] ~~Publish the public repo; fix the CI-only failures (double `llm_node`, data packs hidden by `data/` ignore)~~ (2026-11-29, claude)
- [x] ~~008 Civic end to end: live draft card, screen consent/confirm via RPC, seal near-miss repair, bilingual petition generator, Tamil sound-alike fold; sealed by voice over LiveKit~~ (2026-11-29, claude)
- [x] ~~Initiate the MD filesystem (AGENTS, CONTEXT, TODO, LOG, specs)~~ (2026-11-29, claude)

## Objective: Round 2 submission (closes 30 Nov 23:59 IST)
- [x] ~~Civic flow repairs from the owner's first call: meta intents at every state, cause-aware repair ladder, no repeats, no human offer, merged interrupted reply~~ (2026-11-29, claude)
- [x] ~~Bring back the mockup UI on real data: citizen /call screens, overview, live calls + call review tabs, agent config panels, cases~~ (2026-11-29, claude)
- [ ] Endpoints the new panels name as missing: pronunciation lexicon, retention policy, integrations/approvals; per-revision hazard rules
- [ ] Mockup screens not ported yet: pipeline, conversation flow graph, knowledge, quality & cost, releases, ops; citizen phone sign-in
- [x] ~~Sarvam top-up (₹500) and voice probes rerun: civic sealed by voice+screen, helpline 1913/1916 with barge-in~~ (2026-11-29, claude)
- [x] ~~LLM understanding layer for the civic flow (rev 5): checked slot hints, meta intent on garbled STT, Latin place names kept in read-backs, Tanglish no longer flips to English~~ (2026-11-29, claude)
- [ ] உறுதி still misheard by STT on the synthetic voice (உரிழி/ஒரு தி); seal leans on screen + 'confirm'
- [ ] Silence nudge after consent still mentions consent ("ஆமா அல்லது வேண்டாம்")
- [ ] Helpline: a closing "சரி நன்றி" gets "no verified number… call 1100" instead of a goodbye
- [ ] Civic help reply is long (~12 s of speech); a caller tapping consent interrupts it
- [~] Owner: human calls on civic rev 5 with 4–6 real people (their own problems, with consent); report counts and quotes only, never transcripts (I4)
- [ ] 009 Public link for judges: LiveKit Cloud project (owner creates the account and puts its URL/key/secret in `.env`) + a tunnel for :8000, `STUDIO_PUBLIC_AGENTS`, rate limits; test a full call over the public URL
- [~] Owner: ≤3 min demo video on a phone (real voice, a barge-in, "கேக்குதா?" answered, natural complaint understood, sealed petition, 15 s of the studio); use Wispr Flow as the Round 2 brief asks
- [~] Owner: fill the deck placeholders (https://claude.ai/artifact/EA2gjg48xV4twpCKXYmV96) with v6 numbers; submit the form (repo, video, live link) before 30 Nov 23:59 IST

## Objective: Recognition quality (the weak link)
- [ ] 010 WER/CER per segment on short Tamil answers (உறுதி, ஆமா, வேண்டாம்) and place names, with real voices (owner records locally; no audio in git)
- [ ] Try `saaras:v4` with key terms again (dropped a lone "ஆமா" once); compare it with v3 on the WER set
- [ ] Narrowband/phone audio and more speakers (a woman, an older person, a rural accent)

## Objective: Platform
- [ ] 011 Iteration 6 F–K on v6: data packs (channels/contracts/local bodies/gazetteer), IMAP replies + SLA escalation, contract-driven intake, location pipeline, Postgres + migrations, measurement
- [ ] 012 Caller-audio recording via LiveKit egress, consent-gated, retention job; per-turn audio in call review
- [ ] Browser playback clock (client-reported playback start) for true reply latency
- [ ] Version the civic packs per revision (today they ship with the image)
- [ ] Fix: helpline interrupted reply stored one turn late in call review
- [ ] SIP/phone line via livekit/sip; TURN; Postgres; a second worker
- [ ] Optional: SARVAM_API_KEY as a GitHub secret so CI runs the 3 live helpline LLM cases
- [ ] Assess the remaining ~160 blueprint concepts in `coverage/assess.py`
