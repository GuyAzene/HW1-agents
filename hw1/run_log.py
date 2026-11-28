"""Save question outcomes in the order they occurred (C8, C9)."""

import json
import os
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from uuid import uuid4

from hw1.config import (
    API_MAX_RETRIES,
    API_TIMEOUT_SECONDS,
    EVALUATOR_MAX_TOKENS,
    MAX_ATTEMPTS,
    RUN_LOG_FILENAME,
)
from hw1.loop import Attempt, Outcome


class RunLog:
    """Keep one evaluator's run on disk after each completed question."""

    def __init__(self, directory: Path, actor_model: str | None, evaluator: str) -> None:
        self.path = directory / RUN_LOG_FILENAME
        self._actor_model = actor_model
        self._evaluator = evaluator
        self._started_at = datetime.now(UTC).isoformat(timespec="seconds")
        self._outcomes: list[Outcome] = []
        self._lock = Lock()

    @classmethod
    def start(
        cls,
        results_dir: Path,
        run_id: str | None = None,
        *,
        actor_model: str | None,
        evaluator: str,
    ) -> "RunLog":
        """Reserve a new run directory and write its header."""
        if run_id is None:
            run_id = uuid4().hex
        if not run_id or run_id in {".", ".."} or Path(run_id).name != run_id:
            raise ValueError("Run ID must be one directory name.")
        directory = results_dir / run_id
        directory.mkdir(parents=True, exist_ok=False)
        log = cls(directory, actor_model, evaluator)
        try:
            log._save([])
        except (OSError, ValueError):
            directory.rmdir()
            raise
        return log

    def add(self, outcome: Outcome) -> None:
        """Save one outcome and commit it to the in-memory run after the save succeeds."""
        with self._lock:
            outcomes = [*self._outcomes, outcome]
            self._save(outcomes)
            self._outcomes = outcomes

    def _save(self, outcomes: Sequence[Outcome]) -> None:
        write_run_log(
            self.path.parent,
            outcomes,
            actor_model=self._actor_model,
            evaluator=self._evaluator,
            started_at=self._started_at,
        )


def write_run_log(
    run_directory: Path,
    outcomes: Sequence[Outcome],
    *,
    actor_model: str | None,
    evaluator: str,
    started_at: str | None = None,
) -> Path:
    """Write the complete sequence of outcomes and return the path to the JSON file.

    Pass the evaluator's name (llm:<model> or mock:<name>) to label each question.
    A fake Actor can be recorded with actor_model=None.
    """
    kind, _, name = evaluator.partition(":")
    if kind not in {"llm", "mock"} or not name:
        raise ValueError("Evaluator must be labelled llm:<model> or mock:<name>.")
    for outcome in outcomes:
        if outcome.evaluator_name != evaluator:
            raise ValueError("Outcome evaluator does not match the run's evaluator.")

    evaluator_model = name if kind == "llm" else None
    document = {
        "run_id": run_directory.name,
        "started_at": started_at or datetime.now(UTC).isoformat(timespec="seconds"),
        "models": {"actor": actor_model, "evaluator": evaluator_model},
        "settings": {
            "temperature": {
                "actor": "model default" if actor_model is not None else None,
                "evaluator": "model default" if evaluator_model is not None else None,
            },
            "max_attempts": MAX_ATTEMPTS,
            "api_max_retries": API_MAX_RETRIES,
            "api_timeout_seconds": API_TIMEOUT_SECONDS,
            "evaluator_max_tokens": EVALUATOR_MAX_TOKENS if evaluator_model is not None else None,
        },
        "questions": [
            {
                "scenario_id": outcome.scenario_id,
                "question": outcome.question,
                "end_state": outcome.end_state.value,
                "error_reason": outcome.error_reason,
                "evaluator": evaluator,
                "actor_model": actor_model,
                "attempts": [_attempt_record(attempt) for attempt in outcome.attempts],
                "shown_to_user": outcome.shown_to_user,
            }
            for outcome in outcomes
        ],
    }
    keys = (os.environ.get("OPENAI_API_KEY"), os.environ.get("ANTHROPIC_API_KEY"))
    text = json.dumps(_without_api_keys(document, keys), ensure_ascii=False, indent=2) + "\n"

    run_directory.mkdir(parents=True, exist_ok=True)
    destination = run_directory / RUN_LOG_FILENAME
    temporary_path = None
    try:
        # A reader should see either the previous log or the complete new one.
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=run_directory, delete=False) as file:
            temporary_path = Path(file.name)
            file.write(text)
        temporary_path.replace(destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return destination


def _attempt_record(attempt: Attempt) -> dict[str, object]:
    if not attempt.evaluation_completed and attempt.is_acceptable is not None:
        raise ValueError(f"Attempt {attempt.number} has a decision but no completed evaluation.")
    record = {
        "n": attempt.number,
        "source": attempt.source,
        "candidate": attempt.candidate,
        "evaluation_completed": attempt.evaluation_completed,
        "is_acceptable": attempt.is_acceptable,
        "feedback": attempt.feedback if attempt.evaluation_completed else None,
    }
    if attempt.evaluator_raw_output is not None:
        record["evaluator_raw_output"] = attempt.evaluator_raw_output
    return record


def _without_api_keys(value: object, keys: tuple[str | None, ...]) -> object:
    # Redact values before encoding so the log's keys and JSON structure stay intact.
    if isinstance(value, str):
        return _redact_text(value, keys)
    if isinstance(value, dict):
        return {name: _without_api_keys(entry, keys) for name, entry in value.items()}
    if isinstance(value, list):
        return [_without_api_keys(entry, keys) for entry in value]
    return value


def redact_api_keys(text: str) -> str:
    """Apply the log's credential redaction to text displayed on screen (E3)."""
    keys = (os.environ.get("OPENAI_API_KEY"), os.environ.get("ANTHROPIC_API_KEY"))
    return _redact_text(text, keys)


def _redact_text(text: str, keys: tuple[str | None, ...]) -> str:
    for key in keys:
        if key:
            text = text.replace(key, "[redacted]")
    return re.sub(r"sk-[A-Za-z0-9_-]{16,}", "[redacted]", text)
