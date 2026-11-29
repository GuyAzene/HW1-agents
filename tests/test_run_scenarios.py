"""Tests for the scenario script, with fake roles (no API calls)."""

import importlib.util
import json
from pathlib import Path

from personal_chat.evaluator import MockRejectEvaluator, parse_evaluation

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "run_scenarios.py"
spec = importlib.util.spec_from_file_location("run_scenarios", SCRIPT)
run_scenarios = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_scenarios)


class FakeActor:
    model = "fake-actor"

    def __init__(self) -> None:
        self.histories = []

    def generate(self, question, history, background, rejected=None, feedback=None) -> str:
        self.histories.append(history)
        return "זכינו במקום השני." if rejected else f"תשובה לשאלה: {question}"


class FakeCritic:
    """Rejects an answer that claims first place; approves everything else."""

    name = "llm:fake-critic"

    def evaluate(self, question, answer, background, history):
        if "הראשון" in answer:
            return parse_evaluation(
                '{"is_acceptable": false, "feedback": "The sources say 2nd place. Change it."}'
            )
        return parse_evaluation('{"is_acceptable": true, "feedback": "Supported."}')


def questions_in(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["questions"]


def test_each_scenario_gets_its_own_run_log(tmp_path):
    path = run_scenarios.run_scenario(1, FakeActor(), FakeCritic(), "background", tmp_path)

    assert path == tmp_path / "run-log-scenario-1.json"
    record, = questions_in(path)
    assert record["scenario_id"] == "S1"
    assert record["question"] == run_scenarios.QUESTIONS[1][0]
    assert record["end_state"] == "APPROVED"


def test_the_follow_up_question_is_asked_in_the_same_conversation(tmp_path):
    # Scenario 2: the second question must reach the Actor with the first turn in the history.
    actor = FakeActor()
    path = run_scenarios.run_scenario(2, actor, FakeCritic(), "background", tmp_path)

    first, second = questions_in(path)
    assert [first["question"], second["question"]] == run_scenarios.QUESTIONS[2]
    assert actor.histories[0] == []
    assert [turn["content"] for turn in actor.histories[1]] == [
        first["question"], first["shown_to_user"],
    ]


def test_scenario_4_starts_from_the_faulty_draft(tmp_path):
    # D1: the injected draft is attempt 1; the Critic rejects it and the Actor corrects it.
    path = run_scenarios.run_scenario(4, FakeActor(), FakeCritic(), "background", tmp_path)

    record, = questions_in(path)
    first, second = record["attempts"]
    assert first["source"] == "injected_test_draft"
    assert first["candidate"] == run_scenarios.S4_FAULTY_DRAFT
    assert first["is_acceptable"] is False
    assert second["source"] == "actor" and second["is_acceptable"] is True
    assert record["shown_to_user"] == "זכינו במקום השני."


def test_the_mock_scenario_is_marked_and_kept_apart(tmp_path):
    # D2: the mock result has its own file, marked as a mock in the name and in the log.
    path = run_scenarios.run_scenario(5, FakeActor(), MockRejectEvaluator(), "background", tmp_path)

    assert path == tmp_path / "run-log-scenario-5-mock.json"
    record, = questions_in(path)
    assert record["evaluator"] == "mock:always-reject"
    assert record["end_state"] == "ATTEMPTS_EXHAUSTED"
    assert len(record["attempts"]) == 3
