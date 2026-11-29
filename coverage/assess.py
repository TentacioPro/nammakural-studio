"""Blueprint coverage for v6, written as code so every claim sits next to its evidence.

    python coverage/assess.py   ->  coverage/coverage.json  (read by GET /v1/coverage and the studio)

Status codes: V verified with evidence (an automated test, an eval run or a recorded voice probe),
B built but unverified, P partial, S stub, M missing, N not needed yet. Anything not listed is U (not assessed).
Probe runs use a synthetic caller (Sarvam TTS voice through LiveKit), not a human: they verify the runtime path,
not recognition accuracy on real callers.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
P_CIVIC = "evidence/voice/voice-probe-civic-grievance-20261129-170159.json"
P_CIVIC_V4 = "evidence/voice/voice-probe-civic-grievance-20261129-165556.json"
P_CIVIC_MW1 = "evidence/voice/voice-probe-civic-grievance-20261129-150303.json"
P_HELP = "evidence/voice/voice-probe-helpline-guide-20261129-170453.json"
P_HELP_MW1 = "evidence/voice/voice-probe-helpline-guide-20261129-170306.json"
T_API = "tests/test_studio_api.py"
T_AG = "tests/test_agents.py"
UI = "evidence/ui/ui-check.json"
P_SEAL = "evidence/voice/voice-probe-civic-grievance-20261129-182337.json"
E2E = "evals/suites/civic_e2e.jsonl"


def ev(*items):
    return [{"label": x} for x in items]


# Concepts that hold for both agents (shared runtime, studio, post-call, security).
SHARED = {
    "B6": ("P", "Live captions from LiveKit's lk.transcription text stream in the studio test panel and /call; the caller can't correct them.", ev("studio/assets/app.js testPanel", "studio/call.html")),
    "B9": ("B", "Audio is Opus over WebRTC via livekit-client; no base64 PCM in JSON.", ev("studio/assets/vendor/livekit-client-2.15.8.umd.js")),
    "B1": ("B", "Browser capture by livekit-client (AudioWorklet/WebRTC), echo cancellation, noise suppression and AGC requested.", ev("studio/assets/app.js audioCaptureDefaults")),
    "B4": ("M", "No reconnect-and-resume: LiveKit closes the session on participant disconnect (close_on_disconnect=True).", []),
    "C1": ("V", "WebRTC through a self-hosted LiveKit SFU (UDP 50000-50060, TCP 7881 fallback). Every probe call ran over it.", ev(P_CIVIC, P_HELP, "docker-compose.yml", "livekit.yaml")),
    "C2": ("M", "No TURN server configured; node_ip is 127.0.0.1, so only same-machine browsers connect. A deploy needs a public IP or TURN.", ev("livekit.yaml")),
    "C5": ("M", "No SIP trunk. livekit/sip exists upstream but isn't wired.", []),
    "C12": ("P", "WebRTC media is DTLS-SRTP by default; signalling is plain ws:// locally (no TLS in compose).", ev("livekit.yaml")),
    "D1": ("V", "LiveKit resamples per plugin (Sarvam STT 16 kHz, TTS 22.05 kHz); probe audio at 24 kHz was transcribed.", ev(P_CIVIC)),
    "D3": ("V", "Silero VAD (LiveKit plugin) replaces build 5's RMS/zero-crossing detector, which was deleted from civic_core.", ev("runtime/worker.py prewarm", "civic_core/core/orchestrator.py KeytermSink note", P_CIVIC)),
    "D9": ("B", "aec_warmup_duration=1.0 s per agent config (LiveKit default 3.0).", ev("studio_api/seed.py")),
    "E1": ("P", "Sarvam streaming endpointing (turn_detection=stt) with LiveKit endpointing min 0.5 s / max 3.0 s; measured end-of-turn delay ~500 ms in every probe turn. No semantic model for Tamil.", ev(P_CIVIC)),
    "E2": ("M", "No learned turn model for Tamil: LiveKit's multilingual detector v0.4.1-intl and Smart Turn v3 both lack Tamil (checked 29 Nov). Config validation rejects it for ta-IN.", ev("studio_api/app.py validate_config")),
    "E3": ("V", "Server-side barge-in by LiveKit VAD interruption (min_duration 0.5 s, min_words 0). Probe: agent audio stopped 859 ms (civic rev 3) and 828 ms (helpline rev 2) after the caller started talking over it; 1828 / 3390 ms with min_words 1.", ev(P_CIVIC, P_HELP, P_CIVIC_MW1, P_HELP_MW1)),
    "E4": ("B", "resume_false_interruption=True, false_interruption_timeout=2.0 s; false_interruption events are recorded. Not provoked in a probe yet.", ev("runtime/factory.py turn_handling_from", "runtime/recorder.py")),
    "E5": ("B", "backchannel_boundary (1.0, 1.0) set, but LiveKit only applies it with the adaptive (cloud) detector; self-hosted uses vad mode, so backchannels can still interrupt.", ev("runtime/factory.py")),
    "E8": ("V", "LiveKit marks the caller away after 15 s; the worker re-prompts twice, then ends politely. Seen live: the nudge played after Sarvam dropped a lone 'ஆமா'.", ev("runtime/worker.py _away", P_CIVIC_V4)),
    "E9": ("V", "Turn settings are per-revision config; rev 2 changed min_words 1 -> 0 through the studio API and the next calls used it.", ev(P_CIVIC_MW1, P_CIVIC_V4)),
    "E10": ("V", "Full duplex: STT keeps listening while TTS plays (that is how barge-in fired).", ev(P_CIVIC)),
    "E13": ("B", "LiveKit SpeechHandle allow_interruptions per utterance is available; not used per prompt yet.", []),
    "E15": ("M", "No user-mute policy configured.", []),
    "F1": ("V", "Sarvam saaras streaming WebSocket STT (livekit-plugins-sarvam) with interim and final results; build 5's buffered batch POST is gone.", ev("runtime/worker.py", P_CIVIC)),
    "F4": ("P", "Key terms reach Sarvam only on saaras:v4; v4 dropped a lone 'ஆமா' in the probe, so rev 3 is back on v3 without key terms. The flow's per-state key terms are collected (KeytermSink) but not sent.", ev(P_CIVIC_V4, "civic_core/core/orchestrator.py")),
    "F6": ("P", "high_vad_sensitivity=True made Sarvam transcribe a lone 'ஆமா' (rev 1 run missed it). No silence-hallucination test.", ev(P_CIVIC, P_CIVIC_MW1)),
    "F10": ("M", "One STT provider, no FallbackAdapter configured, no accuracy tracking.", []),
    "H2": ("V", "helpline: Sarvam LLM streamed into TTS sentence by sentence (llm_node yields per sentence after the number check). civic: not applicable, replies come from code.", ev("runtime/agents/helpline.py", P_HELP)),
    "H3": ("V", "Agent config (prompts, turn settings, models) is a versioned revision with diffs, frozen per call, gated by eval runs.", ev(T_API + "::test_publish_gate_blocks_without_eval_and_versions_diff", T_API + "::test_call_token_is_server_minted_with_dispatch_and_snapshot")),
    "H6": ("B", "LiveKit plugins keep pooled WebSocket/HTTP sessions per worker process (Sarvam TTS keepalive); build 5 opened a client per request.", ev("livekit-plugins-sarvam tts.py keepalive")),
    "I8": ("V", "Webhook outbox: persisted before send, Idempotency-Key, HMAC signature when a secret is set, retry on 408/425/429/5xx with exponential backoff, dead letter on exhaustion or permanent 4xx, admin retry.", ev(T_API + "::test_webhook_backoff_dead_letter_and_retry")),
    "I9": ("V", "Side effects run in a separate post-call process; nothing in the call path delivers anything.", ev("postcall/worker.py", T_API + "::test_ingest_builds_turns_seals_case_and_postcall_sends_sandbox_only")),
    "I3": ("V", "Outbox rows are unique on an idempotency key (case:revision:channel); a duplicate enqueue is a no-op.", ev(T_API + "::test_webhook_backoff_dead_letter_and_retry")),
    "I10": ("V", "Sandbox delivery writes a file marked TEST, records a receipt with sandbox=1 and no reference, and stops at SENT; live delivery without an adapter is refused, never faked. No VERIFIED state exists.", ev(T_API + "::test_ingest_builds_turns_seals_case_and_postcall_sends_sandbox_only", T_API + "::test_live_delivery_refuses_without_adapter", T_API + "::test_no_code_path_sets_verified_or_invents_a_reference")),
    "K1": ("V", "Sarvam bulbul:v3 streaming TTS via LiveKit; TTS first audio 243-255 ms in the helpline probe (server metric).", ev(P_HELP)),
    "K5": ("P", "LiveKit marks interrupted assistant messages (interrupted=True, recorded per turn), but the civic flow state does not yet trim what wasn't heard.", ev(P_CIVIC)),
    "L1": ("V", "LiveKit AgentSession runs input, reasoning and output concurrently; listening continued during speech (barge-in).", ev(P_CIVIC, P_HELP)),
    "L2": ("V", "Interruption cancels the agent's SpeechHandle (TTS stops, the message is marked interrupted).", ev(P_CIVIC)),
    "L3": ("M", "Session state lives in the job process; a worker crash drops the call.", []),
    "L5": ("V", "The API freezes the revision's config into the call row when it mints the token; the worker reads only that snapshot.", ev(T_API + "::test_call_token_is_server_minted_with_dispatch_and_snapshot")),
    "L7": ("B", "LiveKit worker drain on SIGTERM (drain_timeout) and compose stop_grace_period 40 s; not tested.", ev("docker-compose.yml")),
    "L9": ("P", "Every session event is stored per call (call_events) and replayable as text (prompt replay); no audio.", ev("studio_api/app.py replay")),
    "L10": ("V", "Durable completion: a lease token per call, a checkpoint after each step, expired leases taken over by another worker that resumes only unfinished steps; the old worker can't checkpoint after losing its lease.", ev(T_API + "::test_completion_resumes_after_crash_and_lease_loss")),
    "M1": ("P", "Per-turn stage timings recorded (STT final, end of turn, first token, TTS first audio, total) and shown per turn and as p50/p90.", ev("studio_api/app.py overview", UI)),
    "M2": ("M", "Latency is the server clock (LiveKit ChatMessage.metrics); the probe measures on its own client clock (1.1-1.8 s reply start incl. its 1.2 s silence detector), the browser doesn't report playback.", ev(P_CIVIC)),
    "M3": ("V", "p50/p90 per stage over real calls on the Overview (e.g. reply p50 707 ms, p90 1359 ms over 28 agent turns).", ev(UI)),
    "M4": ("B", "Worker prewarms one idle process (Silero model, civic packs loaded once).", ev("runtime/worker.py prewarm")),
    "M5": ("P", "Preemptive LLM generation on for the helpline agent; off for civic (its turns mutate state; validation refuses it).", ev("studio_api/app.py validate_config")),
    "N3": ("V", "helpline: every sentence is checked before TTS; numbers not in the retrieved entries are dropped (live: the model invented 14422 for water before retrieval was fixed; the guard dropped it).", ev("evals/suites/helpline.jsonl guard-*", T_AG + "::test_number_guard")),
    "N4": ("P", "Public call endpoint rate-limited per IP (5 per 10 min, in memory); no per-phone limits.", ev("studio_api/app.py public_call")),
    "O1": ("V", "Callers get a server-minted LiveKit token (10 min TTL) bound to a server-chosen room with explicit agent dispatch; clients can't pick a session.", ev(T_API + "::test_call_token_is_server_minted_with_dispatch_and_snapshot")),
    "O2": ("V", "Operator roles viewer/operator/admin from hashed bearer tokens; with none configured every operator route answers 503; worker routes need a separate service token.", ev(T_API + "::test_operator_routes_fail_closed_without_tokens", T_API + "::test_roles_enforced", T_API + "::test_internal_routes_need_service_token")),
    "O3": ("V", "No default secrets: scripts/init_env.py generates LiveKit keys, service token and an admin token into git-ignored files; .env holds only token hashes.", ev("scripts/init_env.py", ".gitignore")),
    "O5": ("V", "Transcripts and decisions pass build 5's PII firewall in the worker before they leave it; case slots are redacted for non-admins and in sandbox files.", ev(T_AG + "::test_recorder_accepts_decisions_with_kind_and_scrubs_pii", T_API + "::test_ingest_builds_turns_seals_case_and_postcall_sends_sandbox_only")),
    "O8": ("B", "Audit rows for version create, publish (and blocked publish), rollback, call create, outbox retry.", ev("studio_api/db.py audit")),
    "O11": ("B", "Same-origin studio (no CORS), nosniff, no-referrer, frame DENY, DOM built without innerHTML.", ev("studio_api/app.py _security_headers", "studio/assets/app.js h()")),
    "O12": ("B", "Pinned, hash-locked Python deps (pip --require-hashes), digest-pinned base and LiveKit images, vendored livekit-client 2.15.8, non-root read-only containers.", ev("requirements.lock", "Dockerfile", "docker-compose.yml")),
    "O15": ("B", "Fail-closed checks are written down in studio_api/auth.py and README 'Security baseline'.", ev("studio_api/auth.py")),
    "P1": ("B", "One event schema for calls/turns (call_events -> turns).", ev("studio_api/db.py")),
    "P2": ("P", "SQLite (WAL) with plain SQL; no Postgres and no migrations yet.", ev("studio_api/db.py")),
    "P8": ("V", "Call status (ended/failed) is kept apart from disposition (sealed, info_given, consent_refused, handed_off, no_input, abandoned).", ev(T_API + "::test_ingest_builds_turns_seals_case_and_postcall_sends_sandbox_only", P_HELP)),
    "Q1": ("V", "pytest in CI: API, auth, post-call, agents in a LiveKit AgentSession (text mode).", ev("tests/", ".github/workflows/ci.yml")),
    "Q2": ("V", "Scripted multi-turn suites through the same agent classes as calls, with repeat N.", ev("evals/runner.py", "evals/suites/")),
    "Q4": ("P", "Synthetic voice caller through the full LiveKit path (scripts/voice_probe.py); one TTS voice, no personas.", ev("scripts/voice_probe.py", P_CIVIC)),
    "Q5": ("P", "The voice probe measures barge-in stop time; no full turn-taking suite.", ev(P_CIVIC, P_HELP)),
    "Q6": ("M", "No WER/CER yet. The probe shows what's needed: 'உறுதி' heard as 'உன்னோடி', 'தெருவிளக்கு' as 'தெருவளப்பு' (synthetic voice).", ev(P_CIVIC)),
    "Q11": ("V", "Publish gate: a revision can be published only with a finished eval run per suite at or above its pass-rate bar; a fully skipped run doesn't count.", ev(T_API + "::test_publish_gate_blocks_without_eval_and_versions_diff", T_API + "::test_publish_after_passing_eval")),
    "Q14": ("V", "Gate refuses runs where every case was skipped (e.g. no key).", ev("studio_api/app.py gate_for")),
    "Q16": ("B", "repeat=N on every suite; pass shown as k/N per case.", ev("evals/runner.py")),
    "R3": ("B", "Overview tiles and per-stage bars from recorded calls.", ev(UI)),
    "R5": ("V", "Per-call review: turn cards with transcript, timings, interruption, decision JSON, providers frozen at start, receipts, QA tags, replay.", ev(UI)),
    "R11": ("V", "Post-call QA: fixed tag list, automatic tags (interrupted, slow turn, false interruption, guard drop, safety, consent refused), deterministic sampling.", ev(T_API + "::test_ingest_builds_turns_seals_case_and_postcall_sends_sandbox_only")),
    "S1": ("V", "Config editor with server-side validation (architecture fixed, endpointing ranges, suites exist, Tamil turn-model check, civic preemption refused).", ev(T_API + "::test_publish_gate_blocks_without_eval_and_versions_diff")),
    "S2": ("V", "Revisions with diffs; no environments.", ev(T_API + "::test_publish_gate_blocks_without_eval_and_versions_diff")),
    "S3": ("P", "Gate, publish and rollback (only to a revision that once passed); no canary.", ev(T_API + "::test_publish_after_passing_eval")),
    "S4": ("V", "Test panel: text (same agent class) and voice (browser WebRTC call to the selected revision).", ev("studio/assets/app.js testPanel", UI)),
    "S7": ("B", "Prompt replay: a past call's caller turns re-run on another revision with a per-turn diff.", ev("studio_api/app.py replay")),
    "U1": ("V", "Hash-locked requirements, digest-pinned images, one Dockerfile; `docker compose up --build` brought up LiveKit, API, worker and post-call worker.", ev("requirements.lock", "Dockerfile")),
    "U2": ("B", "GitHub Actions workflow runs tests and eval suites; not yet run on GitHub (repo not pushed).", ev(".github/workflows/ci.yml")),
    "U10": ("V", "LiveKit explicit dispatch to agent_name studio-runtime with a prewarmed process pool; every probe call was dispatched this way.", ev("runtime/worker.py", P_CIVIC)),
    "V4": ("V", "/healthz and /readyz (DB, operator auth, service token, LiveKit keys) used by compose health checks.", ev(T_API + "::test_operator_routes_fail_closed_without_tokens")),
    "W2": ("V", "One command: `python scripts/init_env.py` then `docker compose up --build`.", ev("README.md")),
    "W7": ("V", "Adopted LiveKit Agents, Sarvam plugin, Silero, livekit-client; Dograh patterns credited in NOTICE.", ev("NOTICE")),
}

CIVIC = {
    "A6": ("V", "Opening states it's an AI and asks consent before anything is recorded.", ev("evals/suites/civic_consent.jsonl", P_CIVIC)),
    "G1": ("V", "Build 5's declarative flow graph drives every civic reply (code, not a model).", ev("evals/suites/civic_golden.jsonl (21/21 x2 on rev 3)")),
    "G2": ("V", "Over-answering fills several slots in one turn (golden live-01).", ev("evals/suites/civic_golden.jsonl")),
    "G9": ("V", "questions_max 1 asserted in golden cases.", ev("evals/suites/civic_golden.jsonl")),
    "H10": ("V", "CodeOnlyLLM: the civic agent can't fall back to a model; it raises if called.", ev(T_AG + "::test_code_only_llm_refuses", T_AG + "::test_civic_agent_runs_inside_livekit_session_text_mode")),
    "N1": ("V", "Deterministic P0 safety table (golden live-18).", ev("evals/suites/civic_golden.jsonl")),
    "O6": ("V", "Spoken consent gate in code; a short 'no' wipes and ends; unclear answers re-ask up to 3 times; long complaints with 'இல்ல' are not refusals (found live).", ev("evals/suites/civic_consent.jsonl (6 cases)", P_CIVIC_V4)),
    "Z1": ("P", "Build 5's statewide resolver (Chennai wards, district fallback); verified on the golden set only.", ev("evals/suites/civic_golden.jsonl")),
    "Z5": ("V", "Case states DRAFT -> SEALED -> QUEUED -> SENT(sandbox); ACKNOWLEDGED requires an office reference; no VERIFIED.", ev(T_API + "::test_acknowledged_needs_office_reference")),
    "Z9": ("P", "Vocab pack extended with spellings Sarvam actually produced (தெருவிளக்கு, நாளாய், ஆமாம்).", ev("evals/suites/civic_golden.jsonl v6-live-stt-joined-streetlight", "evals/suites/civic_consent.jsonl v6-formal-aamam-grants")),
    "Z11": ("V", "Double confirmation in code: screen உறுதி counts at most once per draft revision, the other must be spoken (I2). Sealed by voice over LiveKit: screen consent -> spoken complaint -> read-back -> screen confirm -> spoken உறுதி -> SEALED -> SENT (sandbox). Misheard near-misses (உன்னோடி, உனதி) are never counted; 'confirm' (Sarvam: கன்ஃபார்ம்) is an accepted second word; casual yes-words never seal.", ev(P_SEAL, E2E, T_AG + "::test_seal_near_miss_and_duration_and_draft")),
    "Z8": ("V", "Two registers: the citizen's words are kept as transcribed; the petition is a deterministic bilingual template filled only from collected or derived facts (no LLM, nothing invented: no ward unless resolved).", ev("civic_core/draft.py", E2E, T_AG + "::test_seal_near_miss_and_duration_and_draft")),
    "A8": ("B", "Caller page has a type-instead box and consent/confirm buttons (LiveKit RPC nk.control -> same llm_node path); the goal-directed probe types after 2 failed spoken tries. Typed path verified in text only so far.", ev("studio/assets/civic-card.js", "runtime/worker.py _control", "scripts/voice_probe.py adaptive_civic")),
    "B6": ("V", "Live draft card on the caller's page (nk.card data messages): collected facts, what's missing, confirmations, the sealed petition with portal/helpline/copy. 6-9 card updates per probe call; UI test drives it to a sealed petition.", ev(P_SEAL, UI)),
    "G6": ("V", "Place disambiguation live: Sarvam's 'Davar பவர் பார்க்' led the agent to ask for the exact place; the caller's answer resolved Ward 103.", ev("evidence/voice/voice-probe-civic-grievance-20261129-182125.json")),
    "A5": ("V", "Confirmation by risk: read-back before seal, double confirmation for filing, single tap/word for consent.", ev(E2E)),
    "H2": ("N", "Replies come from code, not an LLM.", []),
    "J1": ("N", "No knowledge base in this agent.", []),
}

HELPLINE = {
    "J1": ("V", "Knowledge base with source and checked_on date; retrieval in code before every reply.", ev("runtime/knowledge/helplines.json", "evals/suites/helpline.jsonl ret-*")),
    "H9": ("V", "Grounding: only retrieved numbers may be spoken; live LLM cases pass 13/13 x2 on rev 2.", ev("evals/suites/helpline.jsonl", P_HELP)),
    "A6": ("P", "Greets and states purpose; doesn't say it's an AI.", ev("studio_api/seed.py")),
    "A10": ("B", "Replies in the caller's language by instruction (seen Tamil in the probe); not tested for English callers.", ev(P_HELP)),
    "H10": ("P", "Retrieval and the number check are code; wording is the model's.", ev("runtime/agents/helpline.py")),
    "Z11": ("N", "Doesn't file anything.", []),
    "Z5": ("N", "No cases.", []),
}


def build() -> dict:
    out = {"generated": "2026-11-29", "method": __doc__.strip().splitlines()[0], "shared": {}, "agents": {"civic-grievance": {}, "helpline-guide": {}}}
    for cid, (st, note, evi) in SHARED.items():
        out["shared"][cid] = {"status": st, "note": note, "evidence": evi}
    for aid, table in (("civic-grievance", CIVIC), ("helpline-guide", HELPLINE)):
        for cid, (st, note, evi) in table.items():
            out["agents"][aid][cid] = {"status": st, "note": note, "evidence": evi}
    return out


if __name__ == "__main__":
    data = build()
    bp = json.loads((HERE.parent / "docs" / "blueprint" / "BLUEPRINT.json").read_text(encoding="utf-8"))
    known = {c["id"] for c in bp["concepts"]}
    unknown = [k for k in list(data["shared"]) + [k for a in data["agents"].values() for k in a] if k not in known]
    if unknown:
        raise SystemExit(f"unknown concept ids: {unknown}")
    (HERE / "coverage.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter

    for aid in data["agents"]:
        merged = {**data["shared"], **data["agents"][aid]}
        gen = {k: v for k, v in merged.items() if not k.startswith("Z")}
        print(aid, "assessed", len(merged), dict(Counter(v["status"] for v in merged.values())), "| generic V:", sum(1 for v in gen.values() if v["status"] == "V"))
