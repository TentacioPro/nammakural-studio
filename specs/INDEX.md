# Specs index: nammakural-studio

New work starts from [_TEMPLATE.md](_TEMPLATE.md). Status: `proposed` → `active` → `done`.

| ID | Spec | Status | Scope |
|---|---|---|---|
| `001` | [LiveKit runtime and turn-taking](001-livekit-runtime/SPEC.md) | `done` | `runtime/worker.py`, `runtime/factory.py`, `runtime/recorder.py` |
| `002` | [Civic grievance agent on build 5's core](002-civic-agent/SPEC.md) | `done` | `runtime/agents/civic.py`, `runtime/agents/code_only_llm.py`, `civic_core/` |
| `003` | [Helpline guide (LLM + retrieval + number check)](003-helpline-rag-agent/SPEC.md) | `done` | `runtime/agents/helpline.py`, `runtime/knowledge/helplines.json`, `evals/suites/helpline.jsonl` |
| `004` | [Studio API and UI](004-studio-api-ui/SPEC.md) | `done` | `studio_api/`, `studio/` |
| `005` | [Post-call engine (Dograh patterns)](005-postcall-engine/SPEC.md) | `done` | `postcall/`, `studio_api/cases.py` |
| `006` | [Security baseline](006-security-baseline/SPEC.md) | `done` | `studio_api/auth.py`, `scripts/init_env.py`, `scripts/new_token.py` |
| `007` | [Evals, publish gate, probes and CI](007-evals-and-gates/SPEC.md) | `done` | `evals/`, `scripts/voice_probe.py`, `scripts/ui_check.py` |
| `008` | [Civic end to end: draft card, screen confirm, petition](008-civic-e2e-draft/SPEC.md) | `done` | `runtime/agents/civic.py`, `runtime/worker.py`, `civic_core/draft.py` |
| `009` | [Public deploy](009-deploy-public/SPEC.md) | `proposed` | `livekit.yaml`, `docker-compose.yml`, `deploy/` |
| `010` | [Recognition accuracy (WER/CER) for short Tamil answers](010-stt-wer/SPEC.md) | `proposed` | `evals/wer.py`, `evals/asr/` |
| `011` | [Iteration 6 milestones F–K on v6](011-iteration6-fk/SPEC.md) | `proposed` | `civic_core/`, `postcall/`, `studio_api/` |
| `012` | [Consent-gated caller-audio recording](012-egress-recording/SPEC.md) | `proposed` | `runtime/`, `studio_api/`, `docker-compose.yml` |
| `013` | [Civic conversation repair and LLM understanding](013-civic-repair-understanding/SPEC.md) | `done` | `runtime/agents/civic*.py`, `civic_core/`, `evals/suites/civic_repair.jsonl`, `civic_understanding.jsonl` |
| `014` | [Mockup UI on real data (citizen + operator)](014-ui-restore/SPEC.md) | `done` | `studio/`, `studio_api/app.py`, `scripts/ui_check.py` |
