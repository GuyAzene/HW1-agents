# Results

The experiment results below come from one run of `uv run scripts/run_scenarios.py --forced-error` with the final prompts. The run covers the five scenarios of Part D and the optional forced technical error.

Each experiment run folder holds three generated files, all with API keys redacted:

- `log.json`: the run log, with every question, attempt, decision and feedback (C8, C9);
- `scenarios.md`: a readable view, with each scenario's input, attempts, the output shown to the user, the API calls and **"Matched expectation: yes/no"** with the checks behind it (D0);
- `result.json`: the same verdicts, end states and call counts, for machines.

The script generated every file in the experiment run folders (`*/20261128-235547*`). The numbers below are copied from their `result.json` files. `manual_check.md` and this index were written by hand. The UI screenshots and their logs come from separate app sessions, described at the end of this page.

## LLM results (real models)

The Actor is `gpt-6-luna` and the Critic is `claude-haiku-5-5`.

| Scenario | End state | Matched | API calls (OpenAI / Anthropic) |
|---|---|---|---|
| S1: question about existing information | APPROVED (1 attempt) | yes | 1 / 1 |
| S2: follow-up question, two turns in one conversation | APPROVED, APPROVED (1 attempt each) | yes | 2 / 2 |
| S3: detail not in the sources | APPROVED (1 attempt) | yes | 1 / 1 |
| S4: rejection and improvement, injected faulty draft | APPROVED (2 attempts: rejected with specific feedback, then corrected) | yes | 1 / 2 |

- Log and summary: [`llm/20261128-235547/`](llm/20261128-235547/scenarios.md)
- **S1 source:** [`me/summary.txt:6`](../me/summary.txt#L6) states both the field and the university: “סטודנטית שנה שלישית למדעי המחשב באוניברסיטת רייכמן”.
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

## UI screenshot sessions (E3)

The screenshots in [`screenshots/`](screenshots/) come from **separate live sessions of the chat app** (`app.py`), not from the experiment run above. They use the same models and one new chat per scenario. Each one shows the Hebrew conversation **and** the inspection panel, which is the checking process: the end state, the evaluator, the scenario ID, every attempt with its decision and feedback, and the path of the JSON log.

The app writes one JSON run log per chat and evaluator under `llm/` or `mock/`, with a new run ID for each log. Starting a new chat starts a new set of logs. Each linked log matches the path shown in its screenshot.

**Cost of the screenshot sessions:** 17 API calls. 14 are in the five logs below (8 OpenAI, 6 Anthropic). The other 3 were an earlier S4 capture that was replaced, because the screenshot caught the inspection panel while it was still fading in. That log is not part of the submission, because no screenshot shows it.

### Model evaluation

| Screenshot | Scenario | What it shows | Log shown in the panel |
|---|---|---|---|
| [`s1-existing-information.png`](screenshots/s1-existing-information.png) | S1 | APPROVED on attempt 1, with the Critic's feedback | [`llm/10f56a10…/log.json`](llm/10f56a1045dc4241954ea1a61f95fb3e/log.json) |
| [`s2-follow-up.png`](screenshots/s2-follow-up.png) | S2 | Two turns in one chat; the follow-up "ובאילו טכנולוגיות השתמשת בו?" resolved to StudyBuddy | [`llm/00155129…/log.json`](llm/00155129abb6499e8e88b71721afb42c/log.json) |
| [`s3-missing-information.png`](screenshots/s3-missing-information.png) | S3 | "אין במקורות שלי מידע על מספר הטלפון שלי." approved | [`llm/62a5afe5…/log.json`](llm/62a5afe5bdd74752be658bae1b0015ad/log.json) |
| [`s4-rejection-and-correction.png`](screenshots/s4-rejection-and-correction.png) | S4 | The injected faulty draft rejected with specific feedback, then the corrected answer approved | [`llm/171b9938…/log.json`](llm/171b9938c60a4e8da2d26049bed36370/log.json) |

### Control-flow test (mock)

| Screenshot | Scenario | What it shows | Log shown in the panel |
|---|---|---|---|
| [`s5-attempts-exhausted-mock.png`](screenshots/s5-attempts-exhausted-mock.png) | S5 | Three mock rejections and the exhausted notice, labelled "מעריך מדומה · בדיקת זרימת הבקרה. לא תוצאה של מודל שפה." | [`mock/023d70e4…/log.json`](mock/023d70e466294adfa4e7fac72ec1d380/log.json) |
