"""Local Gradio chat and inspection panel (A4, E3)."""

from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from uuid import uuid4

import gradio as gr
from anthropic import AnthropicError
from openai import OpenAIError

from hw1.actor import Actor
from hw1.config import APP_CSS_FILE, GRADIO_PORT, PROJECT_ROOT, RESULTS_DIR
from hw1.context import Message, load_background
from hw1.evaluator import Evaluator, MockRejectEvaluator
from hw1.loop import (
    FROM_INJECTED_TEST_DRAFT,
    AnswerEvaluator,
    AnswerGenerator,
    EndState,
    Outcome,
    answer_question,
)
from hw1.run_log import RunLog, redact_api_keys

END_STATE_LABELS = {
    EndState.APPROVED: "תשובה אושרה",
    EndState.ATTEMPTS_EXHAUSTED: "מגבלת הניסיונות מוצתה",
    EndState.TECHNICAL_ERROR: "שגיאה טכנית",
}
EMPTY_INSPECTION = '<p dir="rtl" class="inspection-empty">ממתין לשאלה.</p>'


@dataclass
class ChatState:
    """Gradio copies this per session. Open log handles stay on the server."""

    history: list[Message] = field(default_factory=list)
    session_id: str | None = None


class ChatHandler:
    def __init__(
        self,
        *,
        actor: AnswerGenerator | None = None,
        evaluator: AnswerEvaluator | None = None,
        results_dir: Path = RESULTS_DIR,
    ) -> None:
        self._actor = actor
        self._evaluator = evaluator
        self._results_dir = results_dir
        self._background = load_background()
        self._runs: dict[str, dict[str, RunLog]] = {}

    def submit(
        self,
        question: str | None,
        state: ChatState,
        scenario_id: str | None = None,
        injected_draft: str | None = None,
        use_mock: bool = False,
    ) -> tuple[ChatState, str] | None:
        question = (question or "").strip()
        if not question:
            return None

        # Initialize clients on demand so a user can open the local UI before sending.
        if self._actor is None:
            self._actor = Actor()
        if use_mock:
            evaluator = MockRejectEvaluator()
        else:
            if self._evaluator is None:
                self._evaluator = Evaluator()
            evaluator = self._evaluator

        evaluator_name = getattr(evaluator, "name")
        outcome = answer_question(
            redact_api_keys(question), state.history, self._background, self._actor, evaluator,
            scenario_id=redact_api_keys((scenario_id or "").strip()) or None,
            injected_first_draft=redact_api_keys((injected_draft or "").strip()) or None,
        )
        session_id = state.session_id or uuid4().hex
        runs = self._runs.get(session_id, {})
        run = runs.get(evaluator_name)
        if run is None:
            # D2: one chat can switch modes while its LLM and mock results stay separate.
            mode = "mock" if use_mock else "llm"
            run = RunLog.start(
                self._results_dir / mode,
                actor_model=getattr(self._actor, "model", None),
                evaluator=evaluator_name,
            )
        run.add(outcome)
        runs[evaluator_name] = run
        self._runs[session_id] = runs

        history = [
            {"role": turn["role"], "content": redact_api_keys(turn["content"])}
            for turn in outcome.history
        ]
        log_root = PROJECT_ROOT if run.path.is_relative_to(PROJECT_ROOT) else self._results_dir
        log_path = run.path.relative_to(log_root)
        return ChatState(history=history, session_id=session_id), format_inspection(outcome, log_path)

    def release_session(self, state: ChatState) -> None:
        if state.session_id is not None:
            self._runs.pop(state.session_id, None)


def format_inspection(outcome: Outcome, log_path: Path) -> str:
    """Render the latest attempt sequence as escaped text in its own panel."""
    def text(value: str) -> str:
        return escape(redact_api_keys(value))

    mode = "מעריך שפה"
    if (outcome.evaluator_name or "").startswith("mock:"):
        mode = "מעריך מדומה · בדיקת זרימת הבקרה. לא תוצאה של מודל שפה."
    sections = [
        '<div class="inspection" dir="rtl">',
        f'<p class="inspection-state" data-state="{outcome.end_state.value}">'
        f'{END_STATE_LABELS[outcome.end_state]} '
        f'<code dir="ltr">{outcome.end_state.value}</code></p>',
        f'<p class="inspection-mode">{mode}</p>',
        f'<p class="inspection-detail">מזהה תרחיש: <code dir="auto">{text(outcome.scenario_id or "—")}</code></p>',
        f'<p class="inspection-detail">מעריך: <code dir="ltr">{text(outcome.evaluator_name or "—")}</code></p>',
    ]
    if outcome.error_reason is not None:
        sections.append(f'<p class="feedback-label">סיבת השגיאה</p><pre dir="auto">{text(outcome.error_reason)}</pre>')
    for attempt in outcome.attempts:
        if not attempt.evaluation_completed:
            decision = "הבדיקה לא הושלמה"
        elif attempt.is_acceptable:
            decision = "אושרה"
        else:
            decision = "נדחתה"
        source = " · טיוטת בדיקה" if attempt.source == FROM_INJECTED_TEST_DRAFT else ""
        candidate = text(attempt.candidate or "לא נוצרה תשובה.")
        sections.append(
            f'<section class="attempt"><h3>ניסיון {attempt.number}{source}</h3>'
            f'<p class="attempt-decision">{decision}</p><p dir="auto">{candidate}</p>'
        )
        if attempt.feedback is not None:
            feedback = text(attempt.feedback)
            sections.append(f'<p class="feedback-label">משוב</p><p dir="auto">{feedback}</p>')
        if attempt.evaluator_raw_output is not None:
            raw_output = text(attempt.evaluator_raw_output)
            sections.append(f'<p class="feedback-label">פלט שלא עבר אימות</p><pre dir="auto">{raw_output}</pre>')
        sections.append("</section>")
    sections.append(f'<p class="inspection-detail">יומן JSON: <code dir="ltr">{text(log_path.as_posix())}</code></p>')
    sections.append("</div>")
    return "".join(sections)


def create_app(handler: ChatHandler | None = None) -> gr.Blocks:
    if handler is None:
        handler = ChatHandler()

    def on_submit(
        question: str | None,
        state: ChatState,
        scenario_id: str | None,
        injected_draft: str | None,
        use_mock: bool,
    ) -> tuple:
        try:
            result = handler.submit(question, state, scenario_id, injected_draft, use_mock)
        except (AnthropicError, OpenAIError):
            raise gr.Error("לא ניתן להתחבר למודל. בדקו את הגדרות הגישה המקומיות.") from None
        except OSError:
            raise gr.Error("לא ניתן לשמור את יומן הבדיקה. נסו שוב.") from None
        if result is None:
            return (gr.skip(),) * 5
        updated, inspection = result
        return updated.history, updated, inspection, "", ""

    def on_new_chat(state: ChatState) -> tuple:
        handler.release_session(state)
        return [], ChatState(), EMPTY_INSPECTION, "", "", "", False

    with gr.Blocks(title="שיחה עם נועה פרץ", analytics_enabled=False) as demo:
        state = gr.State(ChatState(), delete_callback=handler.release_session)
        gr.HTML(
            '<header id="profile-header" dir="rtl">'
            '<p>פרופיל לדוגמה</p><h1>שיחה עם נועה פרץ</h1></header>'
        )
        with gr.Row(elem_id="chat-layout"):
            with gr.Column(scale=7, min_width=300):
                chat = gr.Chatbot(
                    label="שיחה", elem_id="chat-history", rtl=True, height=450,
                    layout="bubble", render_markdown=False, allow_tags=False,
                    allow_file_downloads=False, feedback_options=None, buttons=[],
                    placeholder="<p dir=\"rtl\">שאלו על הלימודים, הניסיון או הפרויקטים של נועה.</p>",
                )
                with gr.Row(elem_id="composer"):
                    question = gr.Textbox(
                        label="השאלה שלך", elem_id="question", rtl=True, submit_btn="שליחה", scale=5,
                        placeholder="לדוגמה: איזה פרויקט את הכי גאה בו?",
                    )
                    new_chat = gr.Button("שיחה חדשה", elem_id="new-chat", scale=1, min_width=100)
            with gr.Column(scale=4, min_width=285):
                with gr.Accordion("יומן בדיקה", open=True):
                    inspection = gr.HTML(EMPTY_INSPECTION, elem_id="inspection-log")
                with gr.Accordion("הגדרות בדיקה", open=False):
                    scenario_id = gr.Textbox(label="מזהה תרחיש", elem_id="scenario-id", rtl=True)
                    injected_draft = gr.Textbox(
                        label="טיוטה ראשונה לבדיקה (רשות)", elem_id="injected-draft", lines=2, rtl=True,
                    )
                    use_mock = gr.Checkbox(label="מעריך מדומה · בדיקת זרימת הבקרה", elem_id="use-mock")
        question.submit(
            on_submit,
            [question, state, scenario_id, injected_draft, use_mock],
            [chat, state, inspection, question, injected_draft],
            api_visibility="private", concurrency_id="chat", concurrency_limit=1, show_progress="minimal",
        )
        new_chat.click(
            on_new_chat, [state],
            [chat, state, inspection, question, injected_draft, scenario_id, use_mock],
            api_visibility="private", concurrency_id="chat", concurrency_limit=1, show_progress="hidden",
        )
    return demo


def launch_app(demo: gr.Blocks) -> None:
    theme = gr.themes.Soft(
        primary_hue="teal", font=("Arial", "system-ui", "sans-serif"),
        font_mono=("ui-monospace", "monospace"),
    )
    demo.launch(
        server_name="127.0.0.1", server_port=GRADIO_PORT, share=False,
        css_paths=APP_CSS_FILE, theme=theme, footer_links=[],
    )


if __name__ == "__main__":
    launch_app(create_app())
