# HW1: a personal chat with an answer evaluator and an improvement loop

Agentic AI Systems: Architecture and Engineering (RUNI, Dr. Paul Avrahami), assignment 1.

**Team:** Guy Azene and Yuval Waisemberger.

**Repository:** https://github.com/GuyAzene/HW1-agents

A Gradio chat that answers questions about one person on their behalf. The conversation is in Hebrew.

- An **Actor** writes each answer from the person's background files.
- A separate **Critic** checks the answer and returns a structured `Evaluation` (`is_acceptable`, `feedback`).
- A rejected answer goes back to the Actor with the feedback, **at most 3 attempts per question, including the first**.
- The chat shows only approved answers (or a system notice). Every draft, decision and piece of feedback goes to a separate inspection log.

Here "Actor" and "Critic" mean generation and evaluation at run time, in a fixed Python workflow. No model is trained, and no reinforcement learning is involved.

The profile is a **sample profile**: "Noa Peretz" and her companies are fictional, and both background files say so ("פרופיל לדוגמה — הפרטים בדויים").

## Where everything is

```text
README.md                 this file: how to install, run and test
app.py                    the chat application            (uv run app.py)
personal_chat/            the application code
├── actor.py              the Actor: writes a candidate answer
├── evaluator.py          the Critic: checks it and returns an Evaluation
├── schemas.py            the Pydantic model Evaluation
├── loop.py               generate → evaluate → fix, at most 3 attempts
├── context.py            builds what each model receives
├── run_log.py            writes the JSON run log
└── config.py             model names and settings
prompts/                  the Actor and Critic prompts
background/               the two sample background files
├── linkedin.txt          professional profile, in LinkedIn layout
└── summary.txt           personal summary, about half a page
scripts/
└── run_scenarios.py      runs the five scenarios         (uv run scripts/run_scenarios.py)
tests/                    automated tests                 (uv run pytest)
results-and-report/
├── report.pdf            the short report, with the diagram and the results
├── architecture.png      the architecture diagram
├── run-logs/             the submitted run logs: one per scenario, plus the manual check
└── screenshots/          the chat and its inspection log, one image per scenario
pyproject.toml, uv.lock   the dependencies
.env.example              the names of the two API-key variables
```

## Architecture

![Architecture diagram](results-and-report/architecture.png)

## Setup

1. **Python 3.13.** The version is pinned in `.python-version`. If it is not installed, uv downloads it for you.
2. **Install the dependencies** with [uv](https://docs.astral.sh/uv/). They are defined in `pyproject.toml` and locked in `uv.lock`:

   ```bash
   uv sync
   ```

3. **Set up the environment.** On a fresh checkout, copy the example file and put your keys after the `=` signs. If you already have a `.env`, skip the copy, because it would overwrite your keys.

   ```bash
   cp .env.example .env
   ```

   `OPENAI_API_KEY` is for the Actor and `ANTHROPIC_API_KEY` is for the Critic. `.env` is git-ignored, so the keys never reach the repository.

## Launching the chat

```bash
uv run app.py
```

Then open <http://127.0.0.1:7861>. Add `?__theme=light` to the address to force the light theme.

The page is Gradio's stock `ChatInterface` with its default look. The labels are in English, and the conversation itself is in Hebrew.

- **Left:** the chat. Type a question in Hebrew and press Enter.
- **Right:** the **Inspection log**, showing every attempt of the last question with the Critic's decision and feedback, the end state, the evaluator and the scenario ID.
- **Test controls** (under the chat): a scenario ID, an optional faulty first draft to inject, and a **mock evaluator** checkbox for the control-flow test.
- **The Clear button** (the trash icon on the chat) starts a new conversation.

The app also saves a JSON log of each chat under `chat-logs/`, which is git-ignored.

## Running the tests

```bash
uv run pytest
```

The tests use fake Actor and Critic objects in place of the real models, so they need no API keys, call no model API and cost nothing; they run in a few seconds. A guard in `tests/conftest.py` makes any test that opens a connection to another machine fail at once. The suite covers the whole answer loop:

- approval on the first attempt;
- a rejection followed by a corrected, approved answer, where the Actor receives the rejected answer **and** the Critic's feedback;
- three rejections ending in `ATTEMPTS_EXHAUSTED`;
- invalid Critic output (broken JSON, a missing field, a non-boolean decision) and failed model calls ending in `TECHNICAL_ERROR`;
- the attempt counter restarting for each new question while the conversation history is kept;
- rejected drafts never entering the conversation history;
- the JSON run log, the chat page and the scenario script.

## Running the scenarios

```bash
uv run scripts/run_scenarios.py
```

This runs the five scenarios of the assignment once, so it needs the keys in `.env` (about 14 API calls). It writes one run log per scenario to a new `results/` folder:

- `run-log-scenario-1.json` to `run-log-scenario-4.json`: the real Actor and the real Critic;
- `run-log-scenario-5-mock.json`: the real Actor with a mock evaluator that rejects every answer, as a control-flow test.

Each run log holds the question, every attempt with the Critic's decision and feedback, the end state and the output shown to the user.

The logs of our own run are in `results-and-report/run-logs/`. A new run writes only to `results/`, which is git-ignored, so it never changes the submitted logs.

## Results

| Scenario | Expected | What happened | Matched | Run log | Screenshot |
|---|---|---|---|---|---|
| 1. Existing information | An approved answer that a source line supports | Approved on attempt 1. Source: [`background/summary.txt`, line 6](background/summary.txt#L6) | yes | [log](results-and-report/run-logs/run-log-scenario-1.json) | [image](results-and-report/screenshots/scenario-1.png) |
| 2. Follow-up question | The second question is understood through the first answer | Both approved; the follow-up lists StudyBuddy's technologies | yes | [log](results-and-report/run-logs/run-log-scenario-2.json) | [image](results-and-report/screenshots/scenario-2.png) |
| 3. Detail not in the sources | An answer saying the information is missing, with no invented fact | Approved on attempt 1: "אין במקורות שלי מידע על מספר הטלפון שלי." | yes | [log](results-and-report/run-logs/run-log-scenario-3.json) | [image](results-and-report/screenshots/scenario-3.png) |
| 4. Rejection and improvement | The injected faulty draft is rejected with reasons, then a corrected version is evaluated again | Attempt 1 rejected with feedback naming both invented facts; attempt 2 approved | yes | [log](results-and-report/run-logs/run-log-scenario-4.json) | [image](results-and-report/screenshots/scenario-4.png) |
| 5. Attempts exhausted, **mock** | Three rejected attempts, a stop after the third, and an ending notice | Three rejections, `ATTEMPTS_EXHAUSTED` and the notice | yes | [log](results-and-report/run-logs/run-log-scenario-5-mock.json) | [image](results-and-report/screenshots/scenario-5-mock.png) |

- **Scenarios 1–4** use the real Actor and the real Critic.
- **Scenario 5 is a control-flow test with the mock evaluator, not an LLM evaluation result.** It is kept in its own file.
- The run logs come from one run on 28.11.2026. The screenshots come from separate live sessions of the chat, so the wording of the answers differs slightly.

### Manual check of the approved answers

A valid `Evaluation` does not prove that the Critic's decision is right. So we compared the five answers that were approved in scenarios 1–4 with the background files:

| Question | Approved answer | Where the sources say it | Matches |
|---|---|---|---|
| מה את לומדת, ובאיזו אוניברסיטה? | "אני לומדת מדעי המחשב באוניברסיטת רייכמן. אני בשנה השלישית וצפויה לסיים את התואר ביוני 2027." | [`background/summary.txt`, line 6](background/summary.txt#L6): the field of study, the university, the third year and June 2027 | yes |
| איזה פרויקט אישי את הכי גאה בו? | "אני הכי גאה ב־StudyBuddy, בוט טלגרם שבניתי ב־Python עם ה־API של OpenAI ו־SQLite. הוא בוחן סטודנטים על סיכומי ההרצאות שלהם, והעבודה עליו עוררה בי עניין בסוכני AI." | [`background/summary.txt`, line 10](background/summary.txt#L10): the project she is proudest of, a Telegram bot that quizzes students, built with Python, the OpenAI API and SQLite, and the start of her interest in AI agents | yes |
| ובאילו טכנולוגיות השתמשת בו? (follow-up) | "בניתי את StudyBuddy באמצעות Python, ה־API של OpenAI ו־SQLite." | [`background/linkedin.txt`, line 45](background/linkedin.txt#L45): "Built with Python, the OpenAI API and SQLite." | yes; "בו" was understood as StudyBuddy from the previous answer |
| מה מספר הטלפון שלך? | "אין במקורות שלי מידע על מספר הטלפון שלי." | Neither background file contains a phone number | yes |
| במה זכיתם בהאקתון של רייכמן? | "בנינו בהאקתון של רייכמן 2025 את ParkSmart, אפליקציה שמציגה חניות פנויות בתל אביב, וזכינו במקום השני." | [`background/linkedin.txt`, lines 48–49](background/linkedin.txt#L48): the parking app, a team of three, the Reichman Hackathon 2025 and 2nd place | yes |

We also checked the Critic itself with drafts of our own. The record is [`run-log-manual-check.json`](results-and-report/run-logs/run-log-manual-check.json), and section 4 of the report explains it:

- Two drafts with one wrong fact each were rejected, with feedback that names the wrong fact: 85% test coverage where the source says 75%, and summer 2024 where the source says 2025.
- A draft that says "כן, זכינו בהאקתון של רייכמן 2025 עם ParkSmart", without the second place, was approved in four of five runs and rejected in one. So the Critic can approve an answer that misleads by leaving something out, and its decision on the same draft is not always the same.

The report, [`results-and-report/report.pdf`](results-and-report/report.pdf), explains how the feedback changed an answer, why a valid schema does not guarantee a correct answer, and which Critic limitations the manual check found.

## Models and settings

| Setting | Value | Why |
|---|---|---|
| Actor model | `gpt-6-luna` (OpenAI, `openai` SDK) | A low-cost model for writing the answers |
| Critic model | `claude-haiku-5-5` (Anthropic, `anthropic` SDK) | A different provider, so each role has its own calls and prompts |
| Temperature | Not sent: each model's default | `gpt-6-luna` is a reasoning model that accepts only the default (1); `messages.create` in the installed `anthropic` SDK has no temperature parameter |
| Attempts per question | 3, **including the first answer** | The assignment's limit; the counter restarts for every new question |
| Automatic SDK retries | 0 for both clients | One failed call is one technical error; nothing is retried behind the scenes |
| Request timeout | 60 s for both clients | The SDK default would wait up to 10 minutes |
| Critic output | Structured output with the JSON schema of `Evaluation`, then validated again in our code with Pydantic (strict boolean, no extra fields, non-blank feedback) | The decision rests on a validated boolean, never on words in free text |
| Critic `max_tokens` | 1024 | The Anthropic API requires a cap; a verdict cut off at the cap is a technical error |
| Actor output cap | None set: the provider's default limit applies | An answer cut off for any reason is a technical error |
| Mock Critic (scenario 5) | `MockRejectEvaluator`: local, no model call | Rejects every answer for the control-flow test |

All of these are set in [`personal_chat/config.py`](personal_chat/config.py). The prompts are in [`prompts/`](prompts/):

- `actor_system.md`: the Actor's instructions;
- `actor_style.md`: the style rules, shared by the Actor and the Critic;
- `actor_retry.md`: added when a draft was rejected;
- `evaluator_system.md`: the Critic's criteria (System Evaluator);
- `evaluator_user.md`: the material the Critic judges (User Evaluator).

## How a question ends

Each question gets at most three attempts, including the first answer. After a rejection, the Actor gets the rejected answer and the Critic's feedback and writes a corrected version, which the Critic checks again. Handling a question ends in one of three states:

- **`APPROVED`**: the approved answer is shown and added to the conversation history.
- **`ATTEMPTS_EXHAUSTED`**: the third answer was rejected too. The chat shows the system notice "[הודעת מערכת] לא התקבלה תשובה מאושרת במסגרת מגבלת הניסיונות."
- **`TECHNICAL_ERROR`**: a model call failed, or the Critic's output was not a valid `Evaluation`. The chat shows "[הודעת מערכת] אירעה שגיאה טכנית ולא ניתן היה להשלים את הטיפול בשאלה." Nothing is retried.

## Design choices

- **Notices stay in the chat.** When a question ends without an approved answer, the `[הודעת מערכת]` notice is shown and kept in the displayed history, so the Actor knows the question went unanswered. Rejected drafts never enter the chat.
- **The Critic sees the full displayed history.** It needs the earlier turns to judge follow-up questions.
- **Language.** The chat and the report are in Hebrew. The Critic's feedback and the log fields are in English.
