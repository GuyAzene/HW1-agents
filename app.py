"""Local Gradio chat with a separate inspection log (A4, E3).

The chat is Gradio's stock ChatInterface, as in the course (L02 s17-19): Gradio keeps the
displayed history and hands it to the chat function with every question. The page uses
Gradio's default look. Only the conversation itself is in Hebrew (A4).
"""

from html import escape
from pathlib import Path

import gradio as gr
from anthropic import AnthropicError
from openai import OpenAIError

from personal_chat.actor import Actor
from personal_chat.config import CHAT_LOGS_DIR, GRADIO_PORT, PROJECT_ROOT
from personal_chat.context import Message, load_background
from personal_chat.evaluator import Evaluator, MockRejectEvaluator
from personal_chat.loop import (
    FROM_INJECTED_TEST_DRAFT,
    AnswerEvaluator,
    AnswerGenerator,
    Outcome,
    answer_question,
)
from personal_chat.run_log import RunLog, redact_api_keys, start_named_run

EMPTY_INSPECTION = "<p>Waiting for a question.</p>"

# The open run logs of one chat, by evaluator label (D2: LLM and mock logs stay apart).
Runs = dict[str, RunLog]


class ChatHandler:
    """Answers one chat question with the loop and saves it to the chat's run log."""

    def __init__(
        self,
        *,
        actor: AnswerGenerator | None = None,
        evaluator: AnswerEvaluator | None = None,
        results_dir: Path = CHAT_LOGS_DIR,
    ) -> None:
        self._actor = actor
        self._evaluator = evaluator
        self._results_dir = results_dir
        self._background = load_background()

    def submit(
        self,
        question: str,
        history: list[dict],
        runs: Runs,
        scenario_id: str = "",
        injected_draft: str = "",
        use_mock: bool = False,
    ) -> tuple[str, str, Runs]:
        """Handle one question. Return what the user sees, the inspection log and the runs.

        A4: only the first value enters the chat (the approved answer or a system notice).
        The drafts and the feedback go to the inspection log and the JSON file.
        """
        # The model clients are built on the first question, so the page opens without keys.
        if self._actor is None:
            self._actor = Actor()
        if use_mock:
            evaluator = MockRejectEvaluator()
        else:
            if self._evaluator is None:
                self._evaluator = Evaluator()
            evaluator = self._evaluator

        outcome = answer_question(
            redact_api_keys(question),
            plain_turns(history),
            self._background,
            self._actor,
            evaluator,
            scenario_id=redact_api_keys(scenario_id.strip()) or None,
            injected_first_draft=redact_api_keys(injected_draft.strip()) or None,
        )

        # C8, D2: one JSON log per chat and evaluator. An empty history is a new chat,
        # so it starts new log files and the earlier ones are left as they are. The
        # folder is named after the chat's first scenario ID and the kind of evaluator.
        if not history:
            runs = {}
        run = runs.get(evaluator.name)
        if run is None:
            run = start_named_run(
                self._results_dir,
                outcome.scenario_id or "chat",
                actor_model=getattr(self._actor, "model", None),
                evaluator=evaluator.name,
            )
            runs = {**runs, evaluator.name: run}
        run.add(outcome)

        log_root = PROJECT_ROOT if run.path.is_relative_to(PROJECT_ROOT) else self._results_dir
        inspection = format_inspection(outcome, run.path.relative_to(log_root))
        return redact_api_keys(outcome.shown_to_user), inspection, runs


def plain_turns(history: list[dict]) -> list[Message]:
    """Return Gradio's chat history as plain role and content text, with keys redacted.

    Gradio hands each message's content back as a list of text parts; the loop and the
    models expect one string per turn.
    """
    turns = []
    for turn in history:
        content = turn["content"]
        if not isinstance(content, str):
            content = "".join(part["text"] for part in content if part.get("type") == "text")
        turns.append({"role": turn["role"], "content": redact_api_keys(content)})
    return turns


def format_inspection(outcome: Outcome, log_path: Path) -> str:
    """Render one question's attempts as plain HTML for the inspection log (A4, E3).

    Every text is redacted and escaped first, so no key reaches the screen and a draft
    cannot add markup. dir="auto" lets the Hebrew drafts read right to left.
    """

    def text(value: str) -> str:
        return escape(redact_api_keys(value))

    evaluator_name = outcome.evaluator_name or "unknown"
    parts = [
        f"<p><b>End state:</b> <code>{outcome.end_state.value}</code></p>",
        f"<p><b>Evaluator:</b> <code>{text(evaluator_name)}</code></p>",
    ]
    if evaluator_name.startswith("mock:"):
        # D2: a mock result must be marked as a control-flow test.
        parts.append("<p><b>Control-flow test (mock). Not an LLM evaluation result.</b></p>")
    parts.append(f"<p><b>Scenario ID:</b> <code>{text(outcome.scenario_id or 'none')}</code></p>")
    if outcome.error_reason is not None:
        parts.append(f"<p><b>Error reason:</b></p><pre>{text(outcome.error_reason)}</pre>")

    for attempt in outcome.attempts:
        if not attempt.evaluation_completed:
            # C8: no decision was received, so none is shown.
            decision = "evaluation not completed"
        elif attempt.is_acceptable:
            decision = "approved"
        else:
            decision = "rejected"
        source = " (injected test draft)" if attempt.source == FROM_INJECTED_TEST_DRAFT else ""
        parts.append(f"<hr><p><b>Attempt {attempt.number}{source}: {decision}</b></p>")
        parts.append(f'<p dir="auto">{text(attempt.candidate or "No answer was generated.")}</p>')
        if attempt.feedback is not None:
            parts.append(f'<p><b>Feedback:</b></p><p dir="auto">{text(attempt.feedback)}</p>')
        if attempt.evaluator_raw_output is not None:
            raw_output = text(attempt.evaluator_raw_output)
            parts.append(f"<p><b>Output that failed validation:</b></p><pre>{raw_output}</pre>")

    # <wbr> lets the long path wrap at its slashes instead of running off the panel.
    path = text(log_path.as_posix()).replace("/", "/<wbr>")
    parts.append(f"<hr><p><b>JSON log:</b> <code>{path}</code></p>")
    return "".join(parts)


def require_question(question: str) -> dict:
    """Refuse a blank message: it is not a question, so it runs no loop and logs nothing."""
    return gr.validate(bool(question.strip()), "Type a question first.")


def create_app(handler: ChatHandler | None = None) -> gr.Blocks:
    """Build the page: the chat with its test controls, and the inspection log beside it."""
    if handler is None:
        handler = ChatHandler()

    def respond(
        question: str,
        history: list[dict],
        scenario_id: str,
        injected_draft: str,
        use_mock: bool,
        runs: Runs,
    ) -> tuple[str, str, str, Runs]:
        try:
            answer, inspection, runs = handler.submit(
                question, history, runs, scenario_id, injected_draft, use_mock
            )
        except (AnthropicError, OpenAIError):
            raise gr.Error("Could not reach the model. Check the API keys in .env.") from None
        except OSError:
            raise gr.Error("Could not save the run log. Try again.") from None
        # The injected draft is used once: its box is emptied for the next question.
        return answer, inspection, "", runs

    with gr.Blocks(title="Chat with Noa Peretz", analytics_enabled=False) as demo:
        gr.Markdown("# Chat with Noa Peretz\n\nSample profile: the details are fictional.")
        runs = gr.State({})
        # Created here and placed by Gradio: the three test controls go in an accordion
        # under the chat, and the inspection log is rendered in the second column.
        scenario_id = gr.Textbox(label="Scenario ID", render=False)
        injected_draft = gr.Textbox(label="Faulty first draft to inject (optional)", render=False)
        use_mock = gr.Checkbox(label="Mock evaluator (control-flow test)", render=False)
        inspection = gr.HTML(EMPTY_INSPECTION, label="Inspection log", render=False)
        with gr.Row():
            with gr.Column(scale=2):
                chat = gr.ChatInterface(
                    respond,
                    # rtl: the conversation is in Hebrew (A4).
                    chatbot=gr.Chatbot(rtl=True),
                    additional_inputs=[scenario_id, injected_draft, use_mock, runs],
                    additional_inputs_accordion="Test controls",
                    additional_outputs=[inspection, injected_draft, runs],
                    validator=require_question,
                )
            with gr.Column(scale=1):
                gr.Markdown("## Inspection log")
                inspection.render()
        # Clearing the chat starts a new conversation, so the old attempts are cleared too.
        chat.chatbot.clear(lambda: EMPTY_INSPECTION, outputs=inspection)
    return demo


if __name__ == "__main__":
    create_app().launch(server_name="127.0.0.1", server_port=GRADIO_PORT)
