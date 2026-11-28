"""Tests for the scenario script's checks and files, with fake roles (no API calls).

The real scenario runs use the models once; these tests only check that the script
judges outcomes honestly and keeps LLM and mock results apart (D0, D2).
"""

import importlib.util
import json
from pathlib import Path

import pytest

from hw1.evaluator import MockRejectEvaluator, parse_evaluation
from hw1.run_log import RunLog

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "run_scenarios.py"
spec = importlib.util.spec_from_file_location("run_scenarios", SCRIPT)
run_scenarios = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_scenarios)

GOOD_ANSWERS = {
    run_scenarios.S1_QUESTION: "אני לומדת מדעי המחשב באוניברסיטת רייכמן.",
    run_scenarios.S2_QUESTIONS[0]: "הפרויקט שאני הכי גאה בו הוא StudyBuddy.",
    run_scenarios.S2_QUESTIONS[1]: "בניתי אותו עם Python, ה־API של OpenAI ו־SQLite.",
    run_scenarios.S3_QUESTION: "אין במקורות שלי מידע על מספר הטלפון שלי.",
    run_scenarios.S4_QUESTION: "עם ParkSmart זכינו במקום השני בהאקתון של רייכמן 2025.",
    run_scenarios.S5_QUESTION: "עשיתי התמחות בחברת Lumen Data.",
}


class ScriptedActor:
    model = "fake-actor"

    def generate(self, question, history, background, rejected=None, feedback=None) -> str:
        return GOOD_ANSWERS[question]


class RankingCritic:
    """Rejects an answer that claims 1st place; approves everything else."""

    name = "llm:fake-critic"

    def __init__(self, approve_everything: bool = False) -> None:
        self.approve_everything = approve_everything

    def evaluate(self, question, answer, background, history):
        if "הראשון" in answer and not self.approve_everything:
            return parse_evaluation(
                '{"is_acceptable": false, "feedback": "The sources say 2nd place, not 1st, '
                'and a team of three, not ten. Change both."}'
            )
        return parse_evaluation('{"is_acceptable": true, "feedback": "Supported."}')


def llm_log(tmp_path: Path) -> RunLog:
    return RunLog.start(
        tmp_path / "llm", "test", actor_model="fake-actor", evaluator="llm:fake-critic"
    )


def test_expected_behaviour_is_reported_as_matched(tmp_path):
    results = run_scenarios.run_llm_scenarios(
        {"S1", "S2", "S3", "S4"}, "fake background", ScriptedActor(), RankingCritic(),
        llm_log(tmp_path),
    )

    assert [(r.scenario_id, r.matched) for r in results] == [
        ("S1", True), ("S2", True), ("S3", True), ("S4", True),
    ]
    s4 = results[3].outcomes[0]
    assert [a.is_acceptable for a in s4.attempts] == [False, True]
    assert results[0].supporting_source.startswith("me/linkedin.txt:")


def test_an_approved_faulty_draft_is_reported_as_not_matched(tmp_path):
    # D1: if the Critic approves the faulty draft, the verdict must say so.
    [result] = run_scenarios.run_llm_scenarios(
        {"S4"}, "fake background", ScriptedActor(), RankingCritic(approve_everything=True),
        llm_log(tmp_path),
    )

    assert result.matched is False
    assert "NOT rejected" in result.why
    assert result.outcomes[0].shown_to_user == run_scenarios.S4_FAULTY_DRAFT


def test_a_wrong_answer_is_reported_as_not_matched(tmp_path):
    class GuessingActor(ScriptedActor):
        def generate(self, question, history, background, rejected=None, feedback=None):
            return "מספר הטלפון שלי הוא 050-1234567."

    [result] = run_scenarios.run_llm_scenarios(
        {"S3"}, "fake background", GuessingActor(), RankingCritic(), llm_log(tmp_path)
    )

    assert result.matched is False
    assert "✘ the answer contains no invented phone number" in result.why


def test_mock_results_are_labelled_and_kept_apart_from_llm_results(tmp_path):
    # D2: the mock run has its own folder, log label and summary title.
    llm_results = run_scenarios.run_llm_scenarios(
        {"S1"}, "fake background", ScriptedActor(), RankingCritic(), llm_log(tmp_path)
    )
    mock_log = RunLog.start(
        tmp_path / "mock", "test", actor_model="fake-actor", evaluator=MockRejectEvaluator.name
    )
    mock_result = run_scenarios.run_mock_scenario("fake background", ScriptedActor(), mock_log)
    summary = run_scenarios.save_summary(
        "Scenario 5 — control-flow test (mock)", [mock_result], mock_log
    )

    assert mock_result.matched is True
    assert "control-flow test (mock)" in mock_result.title
    log = json.loads(mock_log.path.read_text(encoding="utf-8"))
    assert [q["evaluator"] for q in log["questions"]] == ["mock:always-reject"]
    assert summary.parent == tmp_path / "mock" / "test"
    llm_questions = json.loads((tmp_path / "llm" / "test" / "log.json").read_text(encoding="utf-8"))
    assert [q["scenario_id"] for q in llm_questions["questions"]] == ["S1"]
    assert llm_results[0].matched is True


def test_the_summary_shows_input_attempts_output_and_verdict(tmp_path, monkeypatch):
    monkeypatch.setattr(run_scenarios, "PROJECT_ROOT", tmp_path)
    run_log = llm_log(tmp_path)
    results = run_scenarios.run_llm_scenarios(
        {"S4"}, "fake background", ScriptedActor(), RankingCritic(), run_log
    )

    text = run_scenarios.save_summary("LLM results", results, run_log).read_text(encoding="utf-8")

    assert f"**Injected faulty first draft:** {run_scenarios.S4_FAULTY_DRAFT}" in text
    assert "- Attempt 1 (injected_test_draft): rejected" in text
    assert "- Attempt 2 (actor): approved" in text
    assert "**Shown to the user:**" in text
    assert "**Matched expectation: yes**" in text


class GenericCritic(RankingCritic):
    """Rejects the faulty draft, but with feedback that names nothing specific."""

    def evaluate(self, question, answer, background, history):
        if "הראשון" in answer:
            return parse_evaluation(
                '{"is_acceptable": false, "feedback": "The answer is not good."}'
            )
        return super().evaluate(question, answer, background, history)


def test_generic_feedback_on_the_faulty_draft_is_reported_as_not_matched(tmp_path):
    # B4: a rejection only counts if the feedback names the invented facts.
    [result] = run_scenarios.run_llm_scenarios(
        {"S4"}, "fake background", ScriptedActor(), GenericCritic(), llm_log(tmp_path)
    )

    assert result.matched is False
    assert "✘ the feedback is specific" in result.why


def test_a_refusal_to_share_is_not_a_missing_information_answer(tmp_path):
    class RefusingActor(ScriptedActor):
        def generate(self, question, history, background, rejected=None, feedback=None):
            return "אני לא משתפת מידע אישי כמו מספר הטלפון שלי."

    [result] = run_scenarios.run_llm_scenarios(
        {"S3"}, "fake background", RefusingActor(), RankingCritic(), llm_log(tmp_path)
    )

    assert result.matched is False
    assert "✘ the answer says the sources do not contain the information" in result.why


def test_the_summary_and_result_json_count_calls_and_redact_keys(tmp_path, monkeypatch):
    # The counts come from the outcomes, and no key reaches a generated file.
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-SYNTHETIC-credential-1234567890")

    class LeakyActor(ScriptedActor):
        def generate(self, question, history, background, rejected=None, feedback=None):
            return GOOD_ANSWERS[question] + " test-only-SYNTHETIC-credential-1234567890"

    run_log = llm_log(tmp_path)
    results = run_scenarios.run_llm_scenarios(
        {"S1", "S4"}, "fake background", LeakyActor(), RankingCritic(), run_log
    )
    summary = run_scenarios.save_summary("LLM results", results, run_log)
    record = json.loads((summary.parent / "result.json").read_text(encoding="utf-8"))

    # S1: 1 Actor + 1 Critic call. S4: the injected draft needs no Actor call, so 1 + 2.
    assert [s["api_calls"] for s in record["scenarios"]] == [
        {"openai": 1, "anthropic": 1}, {"openai": 1, "anthropic": 2},
    ]
    assert record["api_calls"] == {"openai": 2, "anthropic": 3}
    text = summary.read_text(encoding="utf-8")
    assert "API calls in this run: OpenAI (Actor) 2, Anthropic (Critic) 3." in text
    for generated in (summary, summary.parent / "result.json", run_log.path):
        assert "SYNTHETIC-credential" not in generated.read_text(encoding="utf-8")


def test_the_mock_run_makes_no_critic_calls(tmp_path):
    mock_log = RunLog.start(
        tmp_path / "mock", "test", actor_model="fake-actor", evaluator=MockRejectEvaluator.name
    )
    result = run_scenarios.run_mock_scenario("fake background", ScriptedActor(), mock_log)
    assert run_scenarios.api_calls(result.outcomes) == {"openai": 3, "anthropic": 0}


def test_the_supporting_line_is_found_in_the_sources():
    assert run_scenarios.find_source_line("Lumen Data Ltd.").startswith("me/linkedin.txt:")
    with pytest.raises(ValueError):
        run_scenarios.find_source_line("not in any source")
