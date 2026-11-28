# HW1: a personal chat with an answer evaluator and an improvement loop

Agentic AI Systems: Architecture and Engineering (RUNI), assignment 1.

> **Work in progress.** This README grows with the project. The chat, test and scenario commands, the model names and settings, and the design decisions are added in a later step.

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
