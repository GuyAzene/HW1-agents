"""Exercise the chat handler and its Gradio wiring without model calls or repository results."""

import asyncio
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from app import EMPTY_INSPECTION, ChatHandler, create_app, plain_turns, require_question
from personal_chat.actor import Actor
from personal_chat.config import ATTEMPTS_EXHAUSTED_NOTICE, EVALUATOR_MODEL, TECHNICAL_ERROR_NOTICE
from personal_chat.evaluator import EvaluationError, Evaluator, MockRejectEvaluator
from personal_chat.schemas import Evaluation

APPROVED = Evaluation(is_acceptable=True, feedback="The sources support the answer.")


def fake_handler(tmp_path: Path) -> tuple[ChatHandler, Mock, Mock]:
    actor = Mock(spec=Actor)
    actor.model = None
    evaluator = Mock(spec=Evaluator)
    evaluator.name = f"llm:{EVALUATOR_MODEL}"
    evaluator.evaluate.return_value = APPROVED
    return ChatHandler(actor=actor, evaluator=evaluator, results_dir=tmp_path), actor, evaluator


def gradio_history(*texts: str) -> list[dict]:
    """The chat history as Gradio hands it over: user and assistant turns with text parts."""
    return [
        {
            "role": "user" if index % 2 == 0 else "assistant",
            "metadata": None,
            "content": [{"type": "text", "text": text}],
            "options": None,
        }
        for index, text in enumerate(texts)
    ]


def plain(*texts: str) -> list[dict]:
    """The same turns as the loop and the models receive them: role and one content string."""
    return [
        {"role": "user" if index % 2 == 0 else "assistant", "content": text}
        for index, text in enumerate(texts)
    ]


def test_only_the_delivered_answer_enters_the_chat(tmp_path: Path) -> None:
    # A4: the chat gets the approved answer; the rejected draft and the feedback go to the log.
    handler, actor, evaluator = fake_handler(tmp_path)
    actor.generate.side_effect = ["זכינו במקום השני.", "בנינו אפליקציה לחניה."]
    evaluator.evaluate.side_effect = [
        Evaluation(is_acceptable=False, feedback="Change first place to second place."),
        APPROVED,
        APPROVED,
    ]

    answer, inspection, runs = handler.submit(
        "באיזה מקום זכיתם?", [], {}, "S4", "זכינו במקום הראשון."
    )

    assert answer == "זכינו במקום השני."
    assert "Attempt 1 (injected test draft): rejected" in inspection
    assert "זכינו במקום הראשון." in inspection and "Change first place" in inspection
    assert "Attempt 2: approved" in inspection and "<code>APPROVED</code>" in inspection

    history = gradio_history("באיזה מקום זכיתם?", answer)
    follow_up, inspection, runs = handler.submit("ומה בניתם שם?", history, runs, "S4")

    assert follow_up == "בנינו אפליקציה לחניה."
    assert actor.generate.call_args.args[1] == plain("באיזה מקום זכיתם?", answer)
    assert evaluator.evaluate.call_args.args[3] == plain("באיזה מקום זכיתם?", answer)
    # The inspection log shows the latest question only; the file keeps both.
    assert "Attempt 1: approved" in inspection and "Change first place" not in inspection
    path, = tmp_path.glob("S4_real-models_*/run-log.json")
    records = json.loads(path.read_text(encoding="utf-8"))["questions"]
    assert [record["question"] for record in records] == ["באיזה מקום זכיתם?", "ומה בניתם שם?"]


def test_follow_up_sends_full_history_to_both_roles(tmp_path: Path) -> None:
    # A3, D7: the Actor and the Critic both get every earlier displayed turn.
    handler, actor, evaluator = fake_handler(tmp_path)
    actor.generate.return_value = "השתמשתי ב-FastAPI."
    earlier = ("איפה התמחית?", "התמחיתי ב-Lumen Data.", "ומה עשית שם?", "בניתי נקודות קצה.")

    handler.submit("ובאיזו טכנולוגיה השתמשת?", gradio_history(*earlier), {}, "S2")

    assert actor.generate.call_args.args[1] == plain(*earlier)
    assert evaluator.evaluate.call_args.args[3] == plain(*earlier)


def test_history_text_parts_become_plain_strings() -> None:
    assert plain_turns(gradio_history("שאלה", "תשובה")) == plain("שאלה", "תשובה")
    assert plain_turns(plain("שאלה", "תשובה")) == plain("שאלה", "תשובה")


def test_switching_modes_keeps_llm_and_mock_runs_separate(tmp_path: Path) -> None:
    # D2: mock results are labelled and stored apart from the LLM results.
    handler, actor, evaluator = fake_handler(tmp_path)
    actor.generate.return_value = "תשובה מהפרופיל."
    answer, _, runs = handler.submit("שאלה", [], {}, "S1")

    notice, inspection, runs = handler.submit(
        "שאלת בדיקה", gradio_history("שאלה", answer), runs, "S5", use_mock=True
    )

    assert notice == ATTEMPTS_EXHAUSTED_NOTICE
    assert "Control-flow test (mock). Not an LLM evaluation result." in inspection
    assert "mock:always-reject" in inspection
    assert "<code>ATTEMPTS_EXHAUSTED</code>" in inspection
    assert "Attempt 3: rejected" in inspection
    evaluator.evaluate.assert_called_once()
    # The folder names say what each run holds: the first scenario ID and the evaluator kind.
    llm, = tmp_path.glob("S1_real-models_*/run-log.json")
    mock, = tmp_path.glob("S5_mock-control-flow-test_*/run-log.json")
    llm_record, = json.loads(llm.read_text(encoding="utf-8"))["questions"]
    mock_record, = json.loads(mock.read_text(encoding="utf-8"))["questions"]
    assert llm_record["evaluator"] == evaluator.name and llm_record["scenario_id"] == "S1"
    assert mock_record["evaluator"] == MockRejectEvaluator.name
    assert mock_record["scenario_id"] == "S5"


def test_a_new_chat_starts_new_logs_and_keeps_the_old_ones(tmp_path: Path) -> None:
    handler, actor, _ = fake_handler(tmp_path)
    actor.generate.return_value = "תשובה."
    _, _, runs = handler.submit("שאלה ראשונה", [], {})
    old_logs = {path: path.read_bytes() for path in tmp_path.glob("*/run-log.json")}
    assert len(old_logs) == 1

    # An empty history means the chat was cleared (or another browser session started).
    handler.submit("שאלה חדשה", [], runs)

    assert actor.generate.call_args.args[1] == []
    # No scenario ID was given, so the folders are named "chat"; the second one gets -2.
    assert len(list(tmp_path.glob("chat_real-models_*/run-log.json"))) == 2
    assert all(path.read_bytes() == content for path, content in old_logs.items())


def test_a_blank_message_is_refused() -> None:
    assert require_question("  ")["is_valid"] is False
    assert require_question("מה את לומדת?")["is_valid"] is True


def test_inspection_escapes_text_and_redacts_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # E3: no key reaches the screen, the models or the log, and a draft cannot add markup.
    handler, actor, evaluator = fake_handler(tmp_path)
    secret = "fixture-private-value"
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)
    actor.generate.return_value = f"<strong>{secret}</strong>"
    evaluator.evaluate.return_value = Evaluation(is_acceptable=True, feedback=f"<tag> {secret}")

    answer, inspection, _ = handler.submit(
        f"שאלה {secret}", gradio_history(f"קודם {secret}", "תשובה"), {}
    )

    assert secret not in actor.generate.call_args.args[0]
    assert secret not in repr(actor.generate.call_args.args[1])
    assert secret not in answer and secret not in inspection
    assert "&lt;strong&gt;[redacted]&lt;/strong&gt;" in inspection
    assert "&lt;tag&gt; [redacted]" in inspection


def test_technical_failure_shows_escaped_and_redacted_diagnostics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # B6, C6, C8: the user gets the notice, and the log says the evaluation did not complete.
    handler, actor, evaluator = fake_handler(tmp_path)
    secret = "fixture-private-value"
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)
    actor.generate.return_value = "טיוטה לבדיקה."
    evaluator.evaluate.side_effect = EvaluationError(
        f"<error> {secret}", raw_output=f"<invalid> {secret}",
    )

    answer, inspection, _ = handler.submit("שאלה", [], {})

    assert answer == TECHNICAL_ERROR_NOTICE
    assert "Attempt 1: evaluation not completed" in inspection and "טיוטה לבדיקה." in inspection
    assert "<code>TECHNICAL_ERROR</code>" in inspection
    assert "Error reason:" in inspection and "&lt;error&gt; [redacted]" in inspection
    assert "Output that failed validation:" in inspection
    assert "&lt;invalid&gt; [redacted]" in inspection
    assert secret not in inspection and "<error>" not in inspection
    assert "<invalid>" not in inspection


def test_inspection_identifies_the_scenario_evaluator_and_relative_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.PROJECT_ROOT", tmp_path)
    handler, actor, evaluator = fake_handler(tmp_path / "results")
    actor.generate.return_value = "השתמשתי ב-FastAPI."

    _, inspection, _ = handler.submit("באיזו טכנולוגיה השתמשת?", [], {}, "S2 <follow-up>")

    path, = (tmp_path / "results").glob("S2-follow-up_real-models_*/run-log.json")
    assert "<code>APPROVED</code>" in inspection
    assert "Scenario ID:" in inspection and "S2 &lt;follow-up&gt;" in inspection
    assert evaluator.name in inspection
    assert path.relative_to(tmp_path).as_posix() in inspection.replace("<wbr>", "")
    assert str(tmp_path) not in inspection


def test_the_page_wires_the_chat_the_controls_and_the_inspection_log(tmp_path: Path) -> None:
    handler, actor, evaluator = fake_handler(tmp_path)
    demo = create_app(handler)
    config = demo.get_config_file()
    components = {item["id"]: item for item in config["components"]}
    labels = {item["props"].get("label") for item in config["components"]}

    chatbot, = (item for item in components.values() if item["type"] == "chatbot")
    assert chatbot["props"]["rtl"] is True
    assert {"Scenario ID", "Faulty first draft to inject (optional)"} <= labels
    assert {"Mock evaluator (control-flow test)", "Inspection log", "Test controls"} <= labels
    # Building the page calls no model.
    actor.generate.assert_not_called()
    evaluator.evaluate.assert_not_called()

    # One chat message through the function Gradio calls: (question, history, controls, runs).
    actor.generate.return_value = "זכינו במקום השני."
    evaluator.evaluate.side_effect = [
        Evaluation(is_acceptable=False, feedback="Change first place to second place."),
        APPROVED,
    ]
    chat_event = next(event for event in config["dependencies"] if event["api_name"] == "respond")
    outputs = [components[output]["type"] for output in chat_event["outputs"]]
    assert outputs[2:] == ["html", "textbox", "state"]
    respond = demo.fns[chat_event["id"]].fn
    answer, history, inspection, draft_box, runs = asyncio.run(
        respond("באיזה מקום זכיתם?", [], "S4", "זכינו במקום הראשון.", False, {})
    )

    assert answer == "זכינו במקום השני."
    assert [turn["content"] for turn in history] == ["באיזה מקום זכיתם?", "זכינו במקום השני."]
    assert "Attempt 1 (injected test draft): rejected" in inspection
    # The injected draft is used once: its box comes back empty.
    assert draft_box == ""
    assert list(runs) == [evaluator.name]

    # Gradio's Clear button also resets the inspection log.
    clear_events = [
        event for event in config["dependencies"]
        if (chatbot["id"], "clear") in [tuple(target) for target in event["targets"]]
    ]
    reset = next(
        demo.fns[event["id"]].fn for event in clear_events
        if [components[output]["type"] for output in event["outputs"]] == ["html"]
    )
    assert reset() == EMPTY_INSPECTION

