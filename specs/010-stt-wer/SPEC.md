---
id: 010
title: Recognition accuracy (WER/CER) for short Tamil answers
status: proposed
effort: medium
allowed_paths:
  - evals/wer.py
  - evals/asr/
---
# 010 Recognition accuracy (WER/CER) for short Tamil answers

## Goal
Measure Sarvam STT on what the flow depends on (உறுதி, ஆமா, வேண்டாம், place names), per model (saaras v3/v4) and per speaker group, from a local manifest the owner records (audio never committed).

## Non-goals
No model training.

## Interfaces
`evals/asr/manifest.jsonl` `{audio_path, reference_text, speaker_group, channel}` → per-segment WER/CER report.

## Invariants touched
I4.

## Tempting but wrong
Measuring on TTS audio only.

## Acceptance tests
- a report per word class and model
- a decision recorded on v3 vs v4
