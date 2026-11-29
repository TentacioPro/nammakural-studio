---
id: 007
title: Evals, publish gate, probes and CI
status: done
effort: medium
allowed_paths:
  - evals/
  - scripts/voice_probe.py
  - scripts/ui_check.py
  - coverage/
  - .github/workflows/ci.yml
---
# 007 Evals, publish gate, probes and CI

## Goal
Scripted multi-turn suites run through the same agent classes as calls, with repeat N. The publish gate needs finished runs at or above the bar, and fully skipped runs don't count. A synthetic voice caller runs through the full LiveKit stack (goal-directed for civic). The UI check drives the civic flow to a sealed petition. Blueprint coverage is assessed as code with evidence. CI runs pytest, the suites, a data-pack check and an image build.

## Non-goals
No WER yet (spec 010). No LLM judge. No load or soak tests.

## Interfaces
`python -m evals.runner --agent X --suite Y --repeat N`. Expectation keys include `slots.*`, `tts.*`, `card.*`, `petition~`, `kind`. Unknown keys fail the case.

## Invariants touched
I6, I7.

## Tempting but wrong
Counting skipped LLM cases as passed. A gate that passes on placeholders.

## Acceptance tests
- CI green on main
- coverage.json ids match the blueprint
- voice probe files in evidence/voice/
