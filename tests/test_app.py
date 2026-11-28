"""Exercise the chat handlers without model calls or results in the repository."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from app import EMPTY_INSPECTION, ChatHandler, ChatState, create_app
from hw1.actor import Actor
from hw1.config import EVALUATOR_MODEL, TECHNICAL_ERROR_NOTICE
from hw1.evaluator import EvaluationError, Evaluator, MockRejectEvaluator
from hw1.schemas import Evaluation

APPROVED = Evaluation(is_acceptable=True, feedback="The sources support the answer.")


def fake_handler(tmp_path: Path) -> tuple[ChatHandler, Mock, Mock]:
    actor = Mock(spec=Actor)
    actor.model = None
    evaluator = Mock(spec=Evaluator)
    evaluator.name = f"llm:{EVALUATOR_MODEL}"
    evaluator.evaluate.return_value = APPROVED
    return ChatHandler(actor=actor, evaluator=evaluator, results_dir=tmp_path), actor, evaluator


def test_follow_up_keeps_only_delivered_turns_in_chat(tmp_path: Path) -> None:
    handler, actor, evaluator = fake_handler(tmp_path)
    actor.generate.side_effect = ["זכינו במקום השני.", "בנינו אפליקציה לחניה."]
    evaluator.evaluate.side_effect = [
        Evaluation(is_acceptable=False, feedback="Change first place to second place."),
        APPROVED,
        APPROVED,
    ]
    original = ChatState()
    first = handler.submit("באיזה מקום זכיתם?", original, "S4", "זכינו במקום הראשון.")
    assert first is not None
    state, inspection = first
    assert original.history == []
    assert [turn["content"] for turn in state.history] == ["באיזה מקום זכיתם?", "זכינו במקום השני."]
    assert "ניסיון 1 · טיוטת בדיקה" in inspection
    assert "זכינו במקום הראשון." in inspection and "Change first place" in inspection
    assert "ניסיון 2" in inspection and "תשובה אושרה" in inspection

    follow_up = handler.submit("ומה בניתם שם?", state, "S4")
    assert follow_up is not None
    updated, inspection = follow_up
    assert updated.history[:2] == state.history
    assert updated.history[-1]["content"] == "בנינו אפליקציה לחניה."
    assert actor.generate.call_args.args[1] == state.history
    assert evaluator.evaluate.call_args.args[3] == state.history
    assert "ניסיון 1" in inspection and "Change first place" not in inspection
    path, = (tmp_path / "llm").glob("*/log.json")
    records = json.loads(path.read_text(encoding="utf-8"))["questions"]
    assert [record["question"] for record in records] == ["באיזה מקום זכיתם?", "ומה בניתם שם?"]


def test_follow_up_sends_full_history_to_both_roles(tmp_path: Path) -> None:
    handler, actor, evaluator = fake_handler(tmp_path)
    actor.generate.side_effect = ["התמחיתי ב-Lumen Data.", "בניתי נקודות קצה.", "השתמשתי ב-FastAPI."]
    first = handler.submit("איפה התמחית?", ChatState(), "S1")
    assert first is not None
    second = handler.submit("ומה עשית שם?", first[0], "S2")
    assert second is not None

    third = handler.submit("ובאיזו טכנולוגיה השתמשת?", second[0], "S2")

    assert third is not None
    history = second[0].history
    assert [turn["content"] for turn in history] == [
        "איפה התמחית?", "התמחיתי ב-Lumen Data.", "ומה עשית שם?", "בניתי נקודות קצה.",
    ]
    assert actor.generate.call_args.args[1] == history
    assert evaluator.evaluate.call_args.args[3] == history
    assert third[0].history[:-2] == history


def test_switching_modes_keeps_llm_and_mock_runs_separate(tmp_path: Path) -> None:
    handler, actor, evaluator = fake_handler(tmp_path)
    actor.generate.return_value = "תשובה מהפרופיל."
    first = handler.submit("שאלה", ChatState(), "S1")
    assert first is not None
    second = handler.submit("שאלת בדיקה", first[0], "S5", use_mock=True)
    assert second is not None
    state, inspection = second

    assert state.history[-1]["content"].startswith("[הודעת מערכת]")
    assert "מעריך מדומה · בדיקת זרימת הבקרה" in inspection
    assert "לא תוצאה של מודל שפה" in inspection
    assert "mock:always-reject" in inspection
    assert "מגבלת הניסיונות מוצתה <code dir=\"ltr\">ATTEMPTS_EXHAUSTED</code>" in inspection
    assert "ניסיון 3" in inspection
    evaluator.evaluate.assert_called_once()
    llm, = (tmp_path / "llm").glob("*/log.json")
    mock, = (tmp_path / "mock").glob("*/log.json")
    llm_record, = json.loads(llm.read_text(encoding="utf-8"))["questions"]
    mock_record, = json.loads(mock.read_text(encoding="utf-8"))["questions"]
    assert llm_record["evaluator"] == evaluator.name and llm_record["scenario_id"] == "S1"
    assert mock_record["evaluator"] == MockRejectEvaluator.name and mock_record["scenario_id"] == "S5"


def test_blank_input_and_independent_browser_sessions(tmp_path: Path) -> None:
    handler, actor, _ = fake_handler(tmp_path)
    assert handler.submit("  ", ChatState()) is None
    actor.generate.assert_not_called()
    assert list(tmp_path.iterdir()) == []
    actor.generate.return_value = "תשובה."
    first = handler.submit("שאלה ראשונה", ChatState())
    second = handler.submit("שאלה אחרת", ChatState())
    assert first is not None and second is not None
    assert first[0].session_id != second[0].session_id
    assert len(first[0].history) == len(second[0].history) == 2
    assert len(list((tmp_path / "llm").glob("*/log.json"))) == 2


def test_inspection_escapes_text_and_redacts_credentials(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler, actor, evaluator = fake_handler(tmp_path)
    secret = "fixture-private-value"
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)
    actor.generate.return_value = f"<strong>{secret}</strong>"
    evaluator.evaluate.return_value = Evaluation(is_acceptable=True, feedback=f"<tag> {secret}")

    result = handler.submit(f"שאלה {secret}", ChatState())

    assert result is not None
    state, inspection = result
    assert secret not in actor.generate.call_args.args[0]
    assert secret not in repr(state.history) and secret not in inspection
    assert "&lt;strong&gt;[redacted]&lt;/strong&gt;" in inspection
    assert "&lt;tag&gt; [redacted]" in inspection


def test_technical_failure_shows_escaped_and_redacted_diagnostics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    handler, actor, evaluator = fake_handler(tmp_path)
    secret = "fixture-private-value"
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)
    actor.generate.return_value = "טיוטה לבדיקה."
    evaluator.evaluate.side_effect = EvaluationError(
        f"<error> {secret}", raw_output=f"<invalid> {secret}",
    )

    result = handler.submit("שאלה", ChatState())

    assert result is not None
    state, inspection = result
    assert state.history[-1]["content"] == TECHNICAL_ERROR_NOTICE
    assert "הבדיקה לא הושלמה" in inspection and "טיוטה לבדיקה." in inspection
    assert 'שגיאה טכנית <code dir="ltr">TECHNICAL_ERROR</code>' in inspection
    assert "סיבת השגיאה" in inspection and "&lt;error&gt; [redacted]" in inspection
    assert "פלט שלא עבר אימות" in inspection and "&lt;invalid&gt; [redacted]" in inspection
    assert secret not in inspection and "<error>" not in inspection and "<invalid>" not in inspection


def test_inspection_identifies_the_scenario_evaluator_and_relative_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.PROJECT_ROOT", tmp_path)
    handler, actor, evaluator = fake_handler(tmp_path / "results")
    actor.generate.return_value = "השתמשתי ב-FastAPI."

    result = handler.submit("באיזו טכנולוגיה השתמשת?", ChatState(), "S2 <follow-up>")

    assert result is not None
    _, inspection = result
    path, = (tmp_path / "results" / "llm").glob("*/log.json")
    assert 'תשובה אושרה <code dir="ltr">APPROVED</code>' in inspection
    assert "מזהה תרחיש" in inspection and "S2 &lt;follow-up&gt;" in inspection
    assert evaluator.name in inspection
    assert path.relative_to(tmp_path).as_posix() in inspection
    assert str(tmp_path) not in inspection


def test_new_chat_button_clears_the_display_and_releases_the_old_runs(tmp_path: Path) -> None:
    handler, actor, _ = fake_handler(tmp_path)
    actor.generate.return_value = "תשובה."
    first = handler.submit("שאלה ראשונה", ChatState())
    assert first is not None
    old_state = first[0]
    old_mock = handler.submit("בדיקה", old_state, use_mock=True)
    assert old_mock is not None
    old_state = old_mock[0]
    old_logs = {path: path.read_bytes() for path in tmp_path.glob("*/*/log.json")}
    assert len(old_logs) == 2

    demo = create_app(handler)
    config = demo.get_config_file()
    button_id = next(item["id"] for item in config["components"] if item["props"].get("elem_id") == "new-chat")
    reset_event = next(event for event in config["dependencies"] if (button_id, "click") in event["targets"])
    reset = demo.fns[reset_event["id"]].fn
    chat, state, inspection, question, draft, scenario, use_mock = reset(old_state)

    assert chat == state.history == [] and state.session_id is None
    assert inspection == EMPTY_INSPECTION
    assert (question, draft, scenario, use_mock) == ("", "", "", False)
    assert old_state.session_id not in handler._runs
    next_turn = handler.submit("שאלה חדשה", state)
    assert next_turn is not None and next_turn[0].session_id != old_state.session_id
    assert actor.generate.call_args.args[1] == []
    assert len(list((tmp_path / "llm").glob("*/log.json"))) == 2
    assert all(path.read_bytes() == content for path, content in old_logs.items())


def test_blocks_wire_rtl_history_and_test_controls(tmp_path: Path) -> None:
    handler, actor, evaluator = fake_handler(tmp_path)
    configuration = create_app(handler).get_config_file()
    components = {item["props"].get("elem_id"): item for item in configuration["components"]}

    assert components["chat-history"]["props"]["rtl"] is True
    assert components["chat-history"]["props"]["buttons"] == []
    assert components["question"]["props"]["rtl"] is True
    assert {"scenario-id", "injected-draft", "use-mock", "inspection-log"} <= components.keys()
    actor.generate.assert_not_called()
    evaluator.evaluate.assert_not_called()
