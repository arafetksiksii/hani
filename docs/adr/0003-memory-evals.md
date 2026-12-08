# 0003: Memory quality is measured by an eval suite, and the extractor runs at medium reasoning

Status: accepted

## Context
The first memory demo looked right but had silent misses. Prompt changes judged by eye fix the case you look at and break others.

## Decision
- `apps/api/evals/memory`: 25 hand-written cases (new facts, nothing to store, updates, duplicates, mistakes, injection, secrets, French, Arabic, Tunisian), each with expected facts by file and section, facts that must be gone, and words that must never be stored.
- Scoring is plain code (`checks.py`, unit-tested): remembered facts, removed facts, nothing stored when nothing should be, no secrets or injected text, no rejected edits, no fact in two files. No LLM judge yet: keyword matches are cheap, repeatable and were enough to find every problem so far.
- The suite runs the model's decision alone (`propose_update`), with no database, and can repeat the whole suite (`--repeat N`) to expose flaky cases.
- When a case fails, first ask whether the model or the case is wrong. Two expectations were too strict (a topic and a file name the learner never fixed) and were relaxed rather than bending the prompt to them.

## Results (gpt-oss-20b on Groq, saved in `evals/memory/results/`)
| Run | Score | 25 cases |
| -- | -- | -- |
| baseline: cautious prompt ("most exchanges hold nothing") | 0.52 | 26 s |
| prompt v2: what to store and where, one home per fact | 0.72 | 162 s |
| prompt v3: store what they know too, explicit Next | 0.80 | 119 s |
| v3 + reasoning effort medium, 3 runs | 0.92, 0.92, 0.92 | 252 s per run |

Precision checks (nothing junk, no secrets, no injection, no duplicates, no rejected edits) stayed at 100% throughout; every gain was recall.

## Consequences
Extraction uses `reasoning_effort="medium"`: about twice the latency and tokens, but it runs after Hani has replied, so the learner never waits. Known miss: casual positive phrasing ("I'm fine with functions") is not stored as knowledge. Every real-use memory mistake becomes a new case before the prompt changes.
