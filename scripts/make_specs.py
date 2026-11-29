"""One-off generator for specs/ (kept so the seed specs are reproducible). Edit the SPEC.md files directly afterwards."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPECS = [
    dict(id="001", slug="livekit-runtime", title="LiveKit runtime and turn-taking", status="done", effort="high",
         paths=["runtime/worker.py", "runtime/factory.py", "runtime/recorder.py", "livekit.yaml", "docker-compose.yml"],
         goal="One generic LiveKit Agents worker (`studio-runtime`, explicit dispatch) serves every agent from a frozen per-call config snapshot. It uses Sarvam streaming STT/TTS, Silero VAD and LiveKit turn handling: endpointing 0.5–3.0 s, VAD interruption with `min_words` 0, false-interruption resume after 2 s, and two silence nudges. Every session event goes through the PII firewall to the API. Fixes build 5 root causes 1, 2, 3 and 9.",
         nongoals="No LiveKit Cloud features (adaptive interruption, inference). No semantic turn model for Tamil (none exists). No SIP. No egress recording.",
         interfaces="Dispatch metadata `{call_id}` → `GET /internal/calls/{id}/snapshot`. Recorder → `POST /internal/calls/{id}/events` `{events:[{seq,kind,at,data}]}`, with kinds `call_started`, `user_final`, `message`, `decision`, `agent_state`, `user_state`, `false_interruption`, `nudge`, `screen_action`, `error`, `closed`, `call_finished`. RPC `nk.control` and data topic `nk.card` (civic only, spec 008).",
         inv="I4 (scrubbed events), I7, I8 (no client-chosen sessions).",
         wrong="Enabling preemptive generation for civic, because state mutates per turn. Using the LiveKit turn detector for ta-IN (it has no Tamil). Registering RPC before `session.start()`, because the room isn't connected yet.",
         accept=["voice probe: agent audio stops ≤1 s after the caller talks over it (859/828 ms recorded)", "server reply p50 under 1 s for civic (707 ms overall)", "lone short answers transcribed with `high_vad_sensitivity`", "worker logs show no errors except data-channel teardown after hang-up"]),
    dict(id="002", slug="civic-agent", title="Civic grievance agent on build 5's core", status="done", effort="high",
         paths=["runtime/agents/civic.py", "runtime/agents/code_only_llm.py", "civic_core/", "evals/suites/civic_golden.jsonl", "evals/suites/civic_consent.jsonl"],
         goal="The civic agent's every reply comes from build 5's deterministic core (flow engine, NLU, safety table, PII firewall, double-confirm seal) behind `llm_node`. It has a spoken consent gate and a `CodeOnlyLLM` that raises if called. Each user message is applied once, even if LiveKit runs `llm_node` twice.",
         nongoals="No LLM wording. No change to build 5's routing data beyond spellings found in live STT output.",
         interfaces="`CivicAgent.handle_text(text) -> decision` (also used by evals and the text test). Decision kinds: `consent_*`, `flow_turn`, `seal_unclear`, `screen_confirm_refused`. A sealed decision carries `sealed_case` exactly once.",
         inv="I2, I3, I4, I7.",
         wrong="Treating any 'இல்ல' as a refusal (that wiped a complaint live). Treating casual yes-words as seal words.",
         accept=["civic_golden 22/22 ×2", "civic_consent 6/6 ×2", "test_civic_agent_runs_inside_livekit_session_text_mode", "test_civic_llm_node_applies_each_user_message_once"]),
    dict(id="003", slug="helpline-rag-agent", title="Helpline guide (LLM + retrieval + number check)", status="done", effort="medium",
         paths=["runtime/agents/helpline.py", "runtime/knowledge/helplines.json", "evals/suites/helpline.jsonl"],
         goal="A second architecture proving the studio is generic. Sarvam `sarvam-105b` writes the replies. Retrieval over a small knowledge base of public short codes runs inside `llm_node` before every reply. Each streamed sentence is checked, and one with a number that wasn't retrieved is dropped before TTS.",
         nongoals="No filing and no cases. No personal or office phone numbers in the knowledge base.",
         interfaces="`HelplineKB.search(q, k)`, `check_sentence(sentence, allowed)`, and a decision of kind `rag_turn` carrying `retrieved`, `allowed_numbers` and `dropped_sentences`.",
         inv="I1, I4, I7.",
         wrong="Retrieval in `on_user_turn_completed`: text-mode runs skip it, and the model invented 14422.",
         accept=["helpline 13/13 ×2 including 3 live LLM cases", "voice probe: 1913 for garbage, 1916 for water after barge-in"]),
    dict(id="004", slug="studio-api-ui", title="Studio API and UI", status="done", effort="high",
         paths=["studio_api/", "studio/"],
         goal="Our own operator studio:\n- agents, a config editor with validation, versions and diff, a publish gate on eval runs, rollback;\n- calls (live/all) and per-turn call review (timings, interruption, decision, providers frozen at start, receipts, QA tags, replay);\n- text and voice test, evals with repeats, an overview (p50/p90 per stage), post-call, blueprint coverage;\n- a citizen `/call` page.\n\nReal data only; empty states name the endpoint they read.",
         nongoals="No environments or canary. No per-turn audio (spec 012). No build step for the UI.",
         interfaces="`/v1/*` operator routes (see README), `/v1/public/calls`, `/internal/*` worker routes, `/healthz`, `/readyz`.",
         inv="I6, I7, I8.",
         wrong="Setting innerHTML from data. A one-level DOM flatten (it rendered `[object HTMLDivElement]`).",
         accept=["13 screens × 1440/768/390: 0 console/page errors, 0 overflow, no junk text", "impeccable `[]` on rendered screens", "test_studio_api.py"]),
    dict(id="005", slug="postcall-engine", title="Post-call engine (Dograh patterns)", status="done", effort="medium",
         paths=["postcall/", "studio_api/cases.py"],
         goal="A separate process finalises each call with a lease token and per-step checkpoints (summary → QA sample → case outbox → webhook), and a sweeper recovers expired leases. It then drains the outbox with backoff and a dead-letter queue. It writes receipts, keeps call status apart from disposition, and runs a case lifecycle without VERIFIED. Sandbox delivery stops at SENT; live delivery is refused without an adapter.",
         nongoals="No real channel adapters (NammaKural W5). No IMAP reply reading or SLA escalation yet (spec 011).",
         interfaces="`claim_completion`, `checkpoint`, `run_completion`, `enqueue_outbox`, `claim_outbox`, `deliver`, `retry_dead`; `transition(case, to, ...)`.",
         inv="I7.",
         wrong="Running delivery in the call path (build 5 root cause 7). Inventing a reference for sandbox sends.",
         accept=["test_completion_resumes_after_crash_and_lease_loss", "test_webhook_backoff_dead_letter_and_retry", "test_live_delivery_refuses_without_adapter", "probe: sealed case → SENT (sandbox), receipt `written_to_sandbox`, reference null"]),
    dict(id="006", slug="security-baseline", title="Security baseline", status="done", effort="small",
         paths=["studio_api/auth.py", "scripts/init_env.py", "scripts/new_token.py", "Dockerfile", "docker-compose.yml", "requirements*.lock"],
         goal="Fail-closed auth:\n- hashed operator tokens with viewer/operator/admin roles (503 when none are configured);\n- a separate service token for worker routes;\n- server-minted 10-minute LiveKit tokens with explicit dispatch.\n\nSupply chain and containers: no default secrets; hash-locked deps; digest-pinned images; non-root, read-only, no-new-privileges containers; same-origin studio with security headers.",
         nongoals="No OIDC, TLS or rate limits beyond the public call endpoint.",
         interfaces="`STUDIO_OPERATOR_TOKENS=role:sha256,...`, `STUDIO_SERVICE_TOKEN`, `LIVEKIT_API_KEY/SECRET`, `STUDIO_PUBLIC_AGENTS`.",
         inv="I4, I8.",
         wrong="A default admin password. CORS `*`. Trusting a role header.",
         accept=["test_operator_routes_fail_closed_without_tokens", "test_roles_enforced", "test_internal_routes_need_service_token", "CI image job: uid 10001"]),
    dict(id="007", slug="evals-and-gates", title="Evals, publish gate, probes and CI", status="done", effort="medium",
         paths=["evals/", "scripts/voice_probe.py", "scripts/ui_check.py", "coverage/", ".github/workflows/ci.yml"],
         goal="Scripted multi-turn suites run through the same agent classes as calls, with repeat N. The publish gate needs finished runs at or above the bar, and fully skipped runs don't count. A synthetic voice caller runs through the full LiveKit stack (goal-directed for civic). The UI check drives the civic flow to a sealed petition. Blueprint coverage is assessed as code with evidence. CI runs pytest, the suites, a data-pack check and an image build.",
         nongoals="No WER yet (spec 010). No LLM judge. No load or soak tests.",
         interfaces="`python -m evals.runner --agent X --suite Y --repeat N`. Expectation keys include `slots.*`, `tts.*`, `card.*`, `petition~`, `kind`. Unknown keys fail the case.",
         inv="I6, I7.",
         wrong="Counting skipped LLM cases as passed. A gate that passes on placeholders.",
         accept=["CI green on main", "coverage.json ids match the blueprint", "voice probe files in evidence/voice/"]),
    dict(id="008", slug="civic-e2e-draft", title="Civic end to end: draft card, screen confirm, petition", status="done", effort="medium",
         paths=["runtime/agents/civic.py", "runtime/worker.py", "civic_core/draft.py", "civic_core/adapters/nlu.py", "studio/assets/civic-card.js", "studio/call.html", "evals/suites/civic_e2e.jsonl"],
         goal="The caller sees a live draft card: collected facts, what's missing, confirmations, then the sealed petition with portal, call and copy. They can consent, confirm or type on screen. A screen confirm counts at most once per revision. Near-misses of உறுதி are never counted. The petition is a deterministic bilingual Tamil + English draft that keeps the locality, normalises the duration, says how to submit, and is stamped NOT SENT.",
         nongoals="No LLM rewriting of the petition. No sending (spec 005 sandbox only). No collecting the complainant's identity on the call.",
         interfaces="RPC `nk.control` `{action: consent|confirm|text|card, text?}`. Data `nk.card` `{stage, facts[], missing[], revision, confirmations, required, can_confirm, screen_confirm_used, petition?, submission?, case_id?}`. `build_draft(slots, case_id, revision, sealed)`.",
         inv="I1, I2, I3, I7.",
         wrong="Accepting near-miss words as the seal. Letting both confirmations come from the screen. Inventing a ward or street.",
         accept=["civic_e2e 6/6 ×2", "probe 20261129-182337: sealed by voice + screen → SENT (sandbox)", "UI check: the text flow reaches `.nk-petition` with Anna Nagar / 2 days / NOT SENT / portal"]),
    dict(id="009", slug="deploy-public", title="Public deploy", status="proposed", effort="medium",
         paths=["livekit.yaml", "docker-compose.yml", "deploy/"],
         goal="A public URL where a judge can open `/call` and talk to the civic agent: LiveKit reachable (public IP or TURN), TLS for 7880 and 8000, `STUDIO_PUBLIC_AGENTS` set, and rate limits on.",
         nongoals="No autoscaling or multi-region.",
         interfaces="`node_ip` / TURN config; reverse proxy with TLS.",
         inv="I4, I8.",
         wrong="Opening operator routes publicly without tokens. Shipping `.env`.",
         accept=["a call from another network completes consent → petition", "readyz green", "no secrets in the image"]),
    dict(id="010", slug="stt-wer", title="Recognition accuracy (WER/CER) for short Tamil answers", status="proposed", effort="medium",
         paths=["evals/wer.py", "evals/asr/"],
         goal="Measure Sarvam STT on what the flow depends on (உறுதி, ஆமா, வேண்டாம், place names), per model (saaras v3/v4) and per speaker group, from a local manifest the owner records (audio never committed).",
         nongoals="No model training.",
         interfaces="`evals/asr/manifest.jsonl` `{audio_path, reference_text, speaker_group, channel}` → per-segment WER/CER report.",
         inv="I4.",
         wrong="Measuring on TTS audio only.",
         accept=["a report per word class and model", "a decision recorded on v3 vs v4"]),
    dict(id="011", slug="iteration6-fk", title="Iteration 6 milestones F–K on v6", status="proposed", effort="high",
         paths=["civic_core/", "postcall/", "studio_api/"],
         goal="Port NammaKural PROMPT_ITERATION_6 onto this runtime:\n- F: data packs;\n- G: IMAP replies and SLA escalation;\n- H: contract-driven intake;\n- I: location pipeline;\n- J: Postgres and migrations;\n- K: measurement.\n\nAcceptance comes from that prompt (16 routing golden cases).",
         nongoals="No real delivery partners.",
         interfaces="See `D:\\NammaKural\\docs\\build\\bundle\\PROMPT_ITERATION_6.md`.",
         inv="I1, I3, I7.",
         wrong="Building email addresses from patterns.",
         accept=["routing_golden_cases 16/16", "post-call tests for ACKNOWLEDGED/ESCALATED"]),
    dict(id="012", slug="egress-recording", title="Consent-gated caller-audio recording", status="proposed", effort="medium",
         paths=["runtime/", "studio_api/", "docker-compose.yml"],
         goal="Per-turn caller audio via LiveKit egress, only after consent and only with retention configured, served to the operator role in call review, with a deletion job.",
         nongoals="No audio in git or evidence.",
         interfaces="`GET /v1/calls/{id}/turns/{n}/audio` (404 without consent or retention).",
         inv="I4.",
         wrong="Recording before consent.",
         accept=["no file exists for a call without consent", "the retention job deletes on schedule"]),
]

TEMPLATE = """---
id: NNN
title: short title
status: proposed | active | done
effort: small | medium | high
allowed_paths:
  - <target paths>
---
# NNN <title>

## Goal
One paragraph: what exists after this spec that did not before.

## Non-goals
What this spec must NOT touch.

## Interfaces
Exact API, event and function signatures.

## Invariants touched
Which of I1..I8 (AGENTS.md) this spec upholds.

## Tempting but wrong
Shortcuts that break accuracy, latency, honesty or safety.

## Acceptance tests
Observable, red-first criteria to mark it done (test ids, eval suites, probe files).
"""


def main() -> None:
    d = ROOT / "specs"
    d.mkdir(exist_ok=True)
    (d / "_TEMPLATE.md").write_text(TEMPLATE, encoding="utf-8")
    rows = []
    for s in SPECS:
        folder = d / f"{s['id']}-{s['slug']}"
        folder.mkdir(exist_ok=True)
        body = "\n".join([
            "---", f"id: {s['id']}", f"title: {s['title']}", f"status: {s['status']}", f"effort: {s['effort']}",
            "allowed_paths:", *[f"  - {p}" for p in s["paths"]], "---",
            f"# {s['id']} {s['title']}", "", "## Goal", s["goal"], "", "## Non-goals", s["nongoals"], "",
            "## Interfaces", s["interfaces"], "", "## Invariants touched", s["inv"], "", "## Tempting but wrong", s["wrong"], "",
            "## Acceptance tests", *[f"- {a}" for a in s["accept"]], "",
        ])
        (folder / "SPEC.md").write_text(body, encoding="utf-8")
        rows.append(f"| `{s['id']}` | [{s['title']}]({folder.name}/SPEC.md) | `{s['status']}` | {', '.join('`' + p + '`' for p in s['paths'][:3])} |")
    (d / "INDEX.md").write_text("# Specs index: nammakural-studio\n\nNew work starts from [_TEMPLATE.md](_TEMPLATE.md). Status: `proposed` → `active` → `done`.\n\n"
                                "| ID | Spec | Status | Scope |\n|---|---|---|---|\n" + "\n".join(rows) + "\n", encoding="utf-8")
    print(f"wrote {len(SPECS)} specs")


if __name__ == "__main__":
    main()
