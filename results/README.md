# Results

These are the outputs of `uv run scripts/run_scenarios.py --forced-error`: the five scenarios of Part D, plus the optional forced technical error. Everything was run once, with the final prompts.

Each run folder holds three generated files, all with API keys redacted:

- `log.json`: the run log, with every question, attempt, decision and feedback (C8, C9);
- `scenarios.md`: a readable view, with each scenario's input, attempts, the output shown to the user, the API calls and **"Matched expectation: yes/no"** with the checks behind it (D0);
- `result.json`: the same verdicts, end states and call counts, for machines.

The script generated every file except this one and `manual_check.md`. The numbers below are copied from the `result.json` files.

## LLM results (real models)

The Actor is `gpt-6-luna` and the Critic is `claude-haiku-5-5`.

| Scenario | End state | Matched | API calls (OpenAI / Anthropic) |
|---|---|---|---|
| S1: question about existing information | APPROVED (1 attempt) | yes | 1 / 1 |
| S2: follow-up question, two turns in one conversation | APPROVED, APPROVED (1 attempt each) | yes | 2 / 2 |
| S3: detail not in the sources | APPROVED (1 attempt) | yes | 1 / 1 |
| S4: rejection and improvement, injected faulty draft | APPROVED (2 attempts: rejected with specific feedback, then corrected) | yes | 1 / 2 |

- Log and summary: [`llm/20261128-235547/`](llm/20261128-235547/scenarios.md)
- **Optional forced technical error:** [`llm/20261128-235547-forced-error/`](llm/20261128-235547-forced-error/scenarios.md) ends in TECHNICAL_ERROR, matched yes, 1 / 1 calls.
  - The Critic was given a 1 ms timeout, so its call could not finish.
  - The SDK reported this as `APIConnectionError: Connection error.`
  - The attempt is logged as "evaluation not completed", with no decision (C8, C9).
- **Manual check of the approved answers (B5):** [`manual_check.md`](manual_check.md) checks 16 factual claims, and all are supported by a source line. It also lists the Critic's limitations.

## Control-flow test (mock), NOT an LLM evaluation result

Scenario 5 uses the real Actor with `MockRejectEvaluator`, which rejects every answer. It is a **control-flow test (mock)** (D2), kept apart from the LLM results.

| Scenario | End state | Matched | API calls (OpenAI / Anthropic) |
|---|---|---|---|
| S5: attempts exhausted | ATTEMPTS_EXHAUSTED (3 attempts, all rejected by the mock) | yes | 3 / 0 |

- Log and summary: [`mock/20261128-235547/`](mock/20261128-235547/scenarios.md)

## Cost of this run

**16 API calls**: 9 OpenAI (Actor) and 7 Anthropic (Critic), one of which, the forced error, failed on purpose. These are the sums of the three `result.json` files: 5 + 6 for scenarios 1–4, 3 + 0 for the mock, and 1 + 1 for the forced error.
