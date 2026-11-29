"""Exercise the log writer with real loop outcomes and fake model calls."""

import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from personal_chat.actor import Actor, ActorError
from personal_chat.config import (
    ACTOR_MODEL,
    API_MAX_RETRIES,
    API_TIMEOUT_SECONDS,
    EVALUATOR_MAX_TOKENS,
    EVALUATOR_MODEL,
    MAX_ATTEMPTS,
)
from personal_chat.context import load_background
from personal_chat.evaluator import Evaluator, MockRejectEvaluator, parse_evaluation
from personal_chat.loop import Outcome, answer_question
from personal_chat.run_log import RunLog, run_folder_name, start_named_run, write_run_log


def example_outcomes(evaluator_name: str = "mock:scripted") -> list[Outcome]:
    """Make a correction, three rejections and one invalid evaluation in order."""
    actor = Mock(spec=Actor)
    actor.generate.side_effect = [
        "זכינו במקום הראשון.", "זכינו במקום השני.",
        "טיוטה א", "טיוטה ב", "טיוטה ג", "טיוטה לפני שגיאה",
    ]
    rejection = json.dumps({"is_acceptable": False, "feedback": "Use the source ranking."})
    approval = json.dumps({"is_acceptable": True, "feedback": "Second place is supported."})
    replies = iter([rejection, approval, rejection, rejection, rejection, '{"is_acceptable":'])
    evaluator = Mock(spec=Evaluator)
    evaluator.name = evaluator_name
    evaluator.evaluate.side_effect = lambda *_: parse_evaluation(next(replies))
    background = load_background()
    return [
        answer_question("באיזה מקום זכיתם?", [], background, actor, evaluator, scenario_id="audit-approval"),
        answer_question("מה היה הפרויקט?", [], background, actor, evaluator, scenario_id="audit-exhaustion"),
        answer_question("איפה התמחית?", [], background, actor, evaluator, scenario_id="audit-error"),
    ]


def test_log_records_all_three_end_states_and_the_order_of_attempts(tmp_path: Path) -> None:
    outcomes = example_outcomes()
    directory = tmp_path / "results" / "mock" / "audit"
    path = write_run_log(directory, outcomes, actor_model=None, evaluator="mock:scripted")

    assert path == directory / "run-log.json"
    text = path.read_text(encoding="utf-8")
    assert "באיזה מקום זכיתם?" in text
    document = json.loads(text)
    assert document["models"] == {"actor": None, "evaluator": None}
    assert document["settings"]["max_attempts"] == MAX_ATTEMPTS == 3
    approval, exhausted, error = document["questions"]
    assert [question["end_state"] for question in document["questions"]] == [
        "APPROVED", "ATTEMPTS_EXHAUSTED", "TECHNICAL_ERROR",
    ]
    for question, outcome in zip(document["questions"], outcomes, strict=True):
        assert question["scenario_id"] == outcome.scenario_id
        assert question["question"] == outcome.question
        assert question["evaluator"] == "mock:scripted"
        assert question["actor_model"] is None
        assert question["shown_to_user"] == outcome.shown_to_user
    assert approval["attempts"][0] == {
        "n": 1, "source": "actor", "candidate": "זכינו במקום הראשון.",
        "evaluation_completed": True, "is_acceptable": False, "feedback": "Use the source ranking.",
    }
    assert approval["attempts"][1]["candidate"] == "זכינו במקום השני."
    assert approval["attempts"][1]["is_acceptable"] is True
    assert [attempt["n"] for attempt in exhausted["attempts"]] == [1, 2, 3]
    assert all(attempt["is_acceptable"] is False for attempt in exhausted["attempts"])
    assert error["error_reason"].startswith("Attempt 1: Evaluator failed")
    attempt, = error["attempts"]
    assert attempt["candidate"] == "טיוטה לפני שגיאה"
    assert attempt["evaluation_completed"] is False
    assert attempt["is_acceptable"] is None and attempt["feedback"] is None
    assert attempt["evaluator_raw_output"] == '{"is_acceptable":'


def test_log_uses_the_provider_metadata_and_test_draft_label(tmp_path: Path) -> None:
    outcome = example_outcomes(f"llm:{EVALUATOR_MODEL}")[0]
    injected = replace(outcome.attempts[0], source="injected_test_draft")
    outcome = replace(outcome, attempts=[injected, outcome.attempts[1]])
    path = write_run_log(tmp_path, [outcome], actor_model=ACTOR_MODEL, evaluator=f"llm:{EVALUATOR_MODEL}")

    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["models"] == {"actor": ACTOR_MODEL, "evaluator": EVALUATOR_MODEL}
    assert document["settings"]["temperature"] == {"actor": "model default", "evaluator": "model default"}
    assert document["settings"]["evaluator_max_tokens"] == EVALUATOR_MAX_TOKENS
    assert document["questions"][0]["attempts"][0]["source"] == "injected_test_draft"


def test_redaction_preserves_log_structure_and_omits_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    configured_key = 'test-only "quoted" credential'
    unknown_key = "sk-" + "x" * 24
    monkeypatch.setenv("OPENAI_API_KEY", configured_key)
    outcome = example_outcomes()[-1]
    attempt = replace(outcome.attempts[0], evaluator_raw_output=unknown_key)
    outcome = replace(outcome, attempts=[attempt], error_reason=f"Received {configured_key}")

    path = write_run_log(tmp_path, [outcome], actor_model=None, evaluator="mock:scripted")

    document = json.loads(path.read_text(encoding="utf-8"))
    record = document["questions"][0]
    assert record["error_reason"] == "Received [redacted]"
    assert record["attempts"][0]["evaluator_raw_output"] == "[redacted]"
    assert record["attempts"][0]["is_acceptable"] is None


def test_failed_write_keeps_the_previous_complete_run(tmp_path: Path) -> None:
    outcomes = example_outcomes()
    path = write_run_log(tmp_path, outcomes[:1], actor_model=None, evaluator="mock:scripted")
    previous_text = path.read_text(encoding="utf-8")

    with patch.object(Path, "replace", side_effect=OSError("simulated write failure")):
        with pytest.raises(OSError, match="simulated write failure"):
            write_run_log(tmp_path, outcomes, actor_model=None, evaluator="mock:scripted")

    assert path.read_text(encoding="utf-8") == previous_text
    assert list(tmp_path.iterdir()) == [path]
    write_run_log(tmp_path, outcomes, actor_model=None, evaluator="mock:scripted")
    write_run_log(tmp_path, outcomes, actor_model=None, evaluator="mock:scripted")
    records = json.loads(path.read_text(encoding="utf-8"))["questions"]
    assert [record["scenario_id"] for record in records] == [o.scenario_id for o in outcomes]


def test_new_run_reserves_a_directory_and_keeps_its_header(tmp_path: Path) -> None:
    evaluator = f"llm:{EVALUATOR_MODEL}"
    run = RunLog.start(tmp_path, "fixture", actor_model=ACTOR_MODEL, evaluator=evaluator)
    assert run.path == tmp_path / "fixture" / "run-log.json"
    header = json.loads(run.path.read_text(encoding="utf-8"))
    assert header["run_id"] == "fixture"
    assert datetime.fromisoformat(header["started_at"]).utcoffset() is not None
    assert header["models"] == {"actor": ACTOR_MODEL, "evaluator": EVALUATOR_MODEL}
    assert header["settings"] == {
        "temperature": {"actor": "model default", "evaluator": "model default"},
        "max_attempts": MAX_ATTEMPTS,
        "api_max_retries": API_MAX_RETRIES,
        "api_timeout_seconds": API_TIMEOUT_SECONDS,
        "evaluator_max_tokens": EVALUATOR_MAX_TOKENS,
    }
    assert header["questions"] == []
    run.add(example_outcomes(evaluator)[0])
    current = run.path.read_text(encoding="utf-8")
    assert "זכינו במקום השני." in current
    assert json.loads(current)["started_at"] == header["started_at"]

    with pytest.raises(FileExistsError):
        RunLog.start(tmp_path, "fixture", actor_model=ACTOR_MODEL, evaluator=evaluator)

    assert run.path.read_text(encoding="utf-8") == current
    first = RunLog.start(tmp_path, actor_model=ACTOR_MODEL, evaluator=evaluator)
    second = RunLog.start(tmp_path, actor_model=ACTOR_MODEL, evaluator=evaluator)
    assert first.path != second.path


def test_failed_add_can_be_retried_without_a_duplicate(tmp_path: Path) -> None:
    run = RunLog.start(tmp_path, actor_model=None, evaluator="mock:scripted")
    first, second, _ = example_outcomes()
    run.add(first)
    before = run.path.read_text(encoding="utf-8")

    with patch.object(Path, "replace", side_effect=OSError("simulated write failure")):
        with pytest.raises(OSError, match="simulated write failure"):
            run.add(second)

    assert run.path.read_text(encoding="utf-8") == before
    run.add(second)
    records = json.loads(run.path.read_text(encoding="utf-8"))["questions"]
    assert [record["scenario_id"] for record in records] == [first.scenario_id, second.scenario_id]


def test_mock_and_llm_outcomes_cannot_enter_the_same_run(tmp_path: Path) -> None:
    llm = f"llm:{EVALUATOR_MODEL}"
    run = RunLog.start(tmp_path / "llm", actor_model=ACTOR_MODEL, evaluator=llm)
    llm_outcome = example_outcomes(llm)[0]
    run.add(llm_outcome)
    original = run.path.read_bytes()
    mock = MockRejectEvaluator()
    actor = Mock(spec=Actor)
    actor.generate.return_value = "טיוטה"
    mock_outcome = answer_question("שאלה", [], "fixture", actor, mock)

    with pytest.raises(ValueError, match="Outcome evaluator does not match"):
        run.add(mock_outcome)

    with pytest.raises(ValueError, match="Outcome evaluator does not match"):
        write_run_log(run.path.parent, [llm_outcome, mock_outcome], actor_model=ACTOR_MODEL, evaluator=llm)

    assert run.path.read_bytes() == original
    mock_run = RunLog.start(tmp_path / "mock", actor_model=ACTOR_MODEL, evaluator=mock.name)
    mock_run.add(mock_outcome)
    mock_document = json.loads(mock_run.path.read_text(encoding="utf-8"))
    assert mock_document["models"] == {"actor": ACTOR_MODEL, "evaluator": None}
    assert mock_document["questions"][0]["evaluator"] == "mock:always-reject"
    assert json.loads(original)["questions"][0]["evaluator"] == llm


def test_incomplete_attempt_with_a_decision_is_refused(tmp_path: Path) -> None:
    run = RunLog.start(tmp_path, actor_model=None, evaluator="mock:scripted")
    original = run.path.read_bytes()
    outcome = example_outcomes()[-1]
    attempt = replace(outcome.attempts[0], is_acceptable=True)

    with pytest.raises(ValueError, match="decision but no completed evaluation"):
        run.add(replace(outcome, attempts=[attempt]))

    assert run.path.read_bytes() == original
    run.add(outcome)
    record, = json.loads(run.path.read_text(encoding="utf-8"))["questions"]
    assert record["attempts"][0]["is_acceptable"] is None


def test_actor_failure_has_a_null_candidate(tmp_path: Path) -> None:
    actor = Mock(spec=Actor)
    actor.generate.side_effect = ActorError("Timed out.")
    evaluator = Mock(spec=Evaluator)
    evaluator.name = "mock:scripted"
    run = RunLog.start(tmp_path, actor_model=None, evaluator=evaluator.name)

    outcome = answer_question("שאלה", [], "fixture", actor, evaluator)
    run.add(outcome)

    evaluator.evaluate.assert_not_called()
    attempt, = json.loads(run.path.read_text(encoding="utf-8"))["questions"][0]["attempts"]
    assert attempt == {
        "n": 1, "source": "actor", "candidate": None, "evaluation_completed": False,
        "is_acceptable": None, "feedback": None,
    }


def test_run_folders_are_named_by_content_evaluator_kind_and_time(tmp_path: Path) -> None:
    started = datetime(2026, 11, 29, 12, 40, 11)
    llm = f"llm:{EVALUATOR_MODEL}"
    assert run_folder_name("S1-S4", llm, started) == "S1-S4_real-models_2026-11-29_12-40-11"
    # D2: a mock run says so in its folder name.
    assert (
        run_folder_name("S5", "mock:always-reject", started)
        == "S5_mock-control-flow-test_2026-11-29_12-40-11"
    )
    # A label typed by the user is made safe for a folder name; a blank one becomes "chat".
    assert run_folder_name("../S2 <x>", llm, started).startswith("S2-x_real-models_")
    assert run_folder_name("  ", llm, started).startswith("chat_real-models_")


def test_a_second_run_in_the_same_second_gets_its_own_folder(tmp_path: Path) -> None:
    started = datetime(2026, 11, 29, 12, 40, 11)
    llm = f"llm:{EVALUATOR_MODEL}"
    first = start_named_run(tmp_path, "S1", actor_model=ACTOR_MODEL, evaluator=llm, started=started)
    first.add(example_outcomes(llm)[0])
    original = first.path.read_bytes()

    second = start_named_run(tmp_path, "S1", actor_model=ACTOR_MODEL, evaluator=llm, started=started)

    assert first.path.parent.name == "S1_real-models_2026-11-29_12-40-11"
    assert second.path.parent.name == "S1_real-models_2026-11-29_12-40-11-2"
    assert first.path.read_bytes() == original
