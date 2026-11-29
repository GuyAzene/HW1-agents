# HW1: a personal chat with an answer evaluator and an improvement loop

Agentic AI Systems: Architecture and Engineering (RUNI, Dr. Paul Avrahami), assignment 1.

A Gradio chat that answers questions about one person on their behalf. The conversation is in Hebrew.

- An **Actor** writes each answer from the person's background files.
- A separate **Critic** checks the answer and returns a structured `Evaluation` (`is_acceptable`, `feedback`).
- A rejected answer goes back to the Actor with the feedback, **at most 3 attempts per question, including the first**.
- The chat shows only approved answers (or a system notice). Every draft, decision and piece of feedback goes to a separate inspection log.

Here "Actor" and "Critic" mean generation and evaluation at run time, in a fixed Python workflow. No model is trained, and no reinforcement learning is involved.

The profile is a **sample profile**: "Noa Peretz" and her companies are fictional, and both background files say so ("פרופיל לדוגמה — הפרטים בדויים").

**Team:** Guy Azene and Yuval Waisemberger.

**Repository:** TODO: public GitHub link, to be added once the repository is published.

## Architecture

![Architecture diagram](report/architecture.png)

[`report/architecture.md`](report/architecture.md) explains what each box does. The source is [`report/architecture.mmd`](report/architecture.mmd).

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

From the project root, run:

```bash
uv run app.py
```

Then open <http://127.0.0.1:7861> (`GRADIO_PORT` in `hw1/config.py`).

The page is Gradio's stock `ChatInterface` with its default look: no custom theme and no CSS. The labels are in English, and the conversation itself is in Hebrew.

- **Left:** the chat. Type a question in Hebrew and press Enter.
- **Right:** the **Inspection log**, showing every attempt of the last question with the Critic's decision and feedback, the end state, the evaluator, the scenario ID and the path of the JSON log.
- **Test controls** (under the chat): a scenario ID, an optional faulty first draft to inject, and a **mock evaluator** checkbox for the control-flow test.
- **The Clear button** (the trash icon on the chat) starts a new conversation. Use a new chat for each independent scenario, and keep both S2 questions in the same chat, since the second one relies on the first.

The app keeps one JSON run log per chat and evaluator. It stores real Critic logs under `results/llm/` and mock logs under `results/mock/`. Starting a new chat gives subsequent questions new run logs.

To see the page in the light theme whatever your system setting is, open <http://127.0.0.1:7861/?__theme=light>.

## Running the tests

From the project root, run:

```bash
uv run pytest
```

The tests use fake Actor and Critic objects in place of the real models, so they need no API keys, call no model API and cost nothing; they run in a few seconds. A guard in `tests/conftest.py` makes any test that opens an outbound connection to another machine fail at once (DNS lookups are not intercepted). The suite covers the whole answer loop:

- approval on the first attempt;
- a rejection followed by a corrected, approved answer, where the Actor receives the rejected answer **and** the Critic's feedback;
- three rejections ending in `ATTEMPTS_EXHAUSTED`;
- invalid Critic output (broken JSON, a missing field, a non-boolean decision) and failed model calls ending in `TECHNICAL_ERROR`;
- the attempt counter restarting for each new question while the conversation history is kept;
- rejected drafts never entering the conversation history;
- the JSON run log, the chat interface and the scenario script's checks.

## Running the scenarios

From the project root, run:

```bash
uv run scripts/run_scenarios.py
```

This runs the five scenarios of the assignment once, with the real models, so it needs the keys in `.env` (about 15 API calls). Scenario 5 uses a mock evaluator that rejects every answer, as a control-flow test.

Each run writes three files to `results/llm/<run>/` and `results/mock/<run>/`:

- `log.json`, the run log;
- `scenarios.md`, a readable summary with a "Matched expectation" verdict per scenario;
- `result.json`, the same results with the API call counts.

Add `--forced-error` to also log one real technical error, and use `--only S4` (for example) to rerun a single scenario.

## Models and settings

| Setting | Value | Why |
|---|---|---|
| Actor model | `gpt-6-luna` (OpenAI, `openai` SDK) | D2: a low-cost model for writing the answers |
| Critic model | `claude-haiku-5-5` (Anthropic, `anthropic` SDK) | D2: a different provider, with separate calls and prompts per role (F5) |
| Temperature | Not sent: each model's default | `gpt-6-luna` is a reasoning model that accepts only the default (1); `messages.create` in the installed `anthropic` SDK has no temperature parameter |
| Attempts per question | `MAX_ATTEMPTS = 3`, **including the first answer** | C0; the counter restarts for every new question (C7) |
| Automatic SDK retries | `max_retries = 0` for both clients | C6: one failed call is one technical error; nothing is retried behind the scenes |
| Request timeout | 60 s for both clients (`API_TIMEOUT_SECONDS`) | The SDK default would wait up to 10 minutes |
| Critic output | Structured output with the JSON schema of `Evaluation`, then validated again in our code with Pydantic (strict boolean, no extra fields, non-blank feedback) | B2, B3, C2 |
| Critic `max_tokens` | 1024 | The Anthropic API requires a cap; a verdict cut off at the cap is a technical error |
| Actor output cap | None set: the provider's default limit applies | An answer cut off for any reason is a technical error (`finish_reason` must be `stop`) |
| Mock Critic (S5) | `MockRejectEvaluator`: local, no model call | Rejects every answer for the control-flow test; its results are labelled and stored under `results/mock/` (D2) |
| Forced-error experiment | `--forced-error` gives the Critic a **1 ms** timeout for that one run | Produces a real technical error (C9); every normal run uses the 60 s timeout |

All constants live in [`hw1/config.py`](hw1/config.py). The prompts live in [`prompts/`](prompts/):

- `actor_system.md`: the Actor's instructions;
- `actor_style.md`: the style rules, shared by both prompts;
- `actor_retry.md`: added on a retry;
- `evaluator_system.md`: the System Evaluator;
- `evaluator_user.md`: the User Evaluator.

## Answer attempts

Each question gets **at most three attempts, including the first answer** (`MAX_ATTEMPTS = 3` in `hw1/config.py`). After a rejection, the Actor gets the rejected answer and the Critic's feedback and writes a corrected version, which the Critic checks again. Handling a question ends in one of three states:

- **`APPROVED`**: the approved answer is shown and added to the conversation history.
- **`ATTEMPTS_EXHAUSTED`**: the third answer was rejected too. The chat shows the system notice "[הודעת מערכת] לא התקבלה תשובה מאושרת במסגרת מגבלת הניסיונות."
- **`TECHNICAL_ERROR`**: a model call failed, or the Critic's output was not a valid `Evaluation`. The chat shows "[הודעת מערכת] אירעה שגיאה טכנית ולא ניתן היה להשלים את הטיפול בשאלה." Nothing is retried.

Rejected drafts are never shown in the chat; they are kept only in the attempt records, for the inspection log. The system notices do stay in the conversation history, so the next answer knows the question went unanswered.

## Design decisions

| # | Decision |
|---|---|
| D1 | **Fictional sample profile.** "Noa Peretz", with fictional companies, in `me/linkedin.txt` (English, LinkedIn layout) and `me/summary.txt` (Hebrew, about half a page). Both are labelled "פרופיל לדוגמה". |
| D2 | **Models.** Actor `gpt-6-luna` (OpenAI); Critic `claude-haiku-5-5` (Anthropic). Different providers make the separate calls and prompts per role explicit. |
| D3 | **Submission.** A zip on Moodle plus a public GitHub repository. The link goes in this README (TODO above) and in a `repo-link.txt` uploaded next to the zip, once the repository is published. |
| D4 | **Team.** A group of two: Guy Azene and Yuval Waisemberger. |
| D5 | **Language.** The chat is in Hebrew; the Critic's feedback and the log fields are in English. |
| D6 | **Notices stay in the chat.** When a question ends without an approved answer, the `[הודעת מערכת]` notice is shown and kept in the displayed history, so the Actor knows the question went unanswered. Drafts never enter the chat. |
| D7 | **The Critic sees the full displayed history.** It is needed for follow-up questions (criterion b), and it includes any notices. |

## Results and report

- [`results/README.md`](results/README.md): the five scenarios (S1–S4 with the real models, S5 with the mock, kept apart), with logs, verdicts and API call counts.
- [`results/manual_check.md`](results/manual_check.md): the manual check of the approved answers against the sources (B5), and the Critic's limitations.
- [`results/screenshots/`](results/screenshots/): the chat and the inspection panel for each scenario.
- [`report/report.pdf`](report/report.pdf): the short report, with its source in [`report/report.md`](report/report.md).

## Project layout

```text
app.py                 Gradio chat and inspection log
hw1/                   config, context builder, Actor, evaluator, Evaluation schema, loop, run log
prompts/               the Actor and evaluator prompts
me/                    the two background files (sample profile)
scripts/               run_scenarios.py
tests/                 pytest suite (fake models, no network)
results/               scenario runs, UI screenshot-session logs, manual check, screenshots
report/                architecture diagram and the report
```
