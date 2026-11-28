# HW1: a personal chat with an answer evaluator and an improvement loop

Agentic AI Systems: Architecture and Engineering (RUNI), assignment 1.

> **Work in progress.** This README grows with the project. The chat command, the model names and settings, and the design decisions are added in a later step.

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
- the JSON run log and the chat interface.

## Running the scenarios

From the project root, run:

```bash
uv run scripts/run_scenarios.py
```

This runs the five scenarios of the assignment once, with the real models, so it needs the keys in `.env` (about 15 API calls). Scenario 5 uses a mock evaluator that rejects every answer, as a control-flow test. Each run writes `log.json`, a readable `scenarios.md` and a machine-readable `result.json` (with the API call counts) to `results/llm/<run>/` and `results/mock/<run>/`; see [`results/README.md`](results/README.md). Add `--forced-error` to also log one real technical error, and use `--only S4` (for example) to rerun a single scenario.

## Answer attempts

Each question gets **at most three attempts, including the first answer** (`MAX_ATTEMPTS = 3` in `hw1/config.py`). After a rejection, the Actor gets the rejected answer and the Critic's feedback and writes a corrected version, which the Critic checks again. Handling a question ends in one of three states:

- **`APPROVED`**: the approved answer is shown and added to the conversation history.
- **`ATTEMPTS_EXHAUSTED`**: the third answer was rejected too. The chat shows the system notice "[הודעת מערכת] לא התקבלה תשובה מאושרת במסגרת מגבלת הניסיונות."
- **`TECHNICAL_ERROR`**: a model call failed, or the Critic's output was not a valid `Evaluation`. The chat shows "[הודעת מערכת] אירעה שגיאה טכנית ולא ניתן היה להשלים את הטיפול בשאלה." Nothing is retried.

Rejected drafts are never shown in the chat; they are kept only in the attempt records, for the inspection log. The system notices do stay in the conversation history, so the next answer knows the question went unanswered.
