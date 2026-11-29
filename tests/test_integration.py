"""The loop with the REAL Actor and evaluator classes; only the two SDK clients are faked.

The other loop tests use fake roles. These check the wiring end to end: the prompts the
real classes build, and the validation the real evaluator does, inside one loop run.
"""

import json
import socket
from types import SimpleNamespace

import pytest

from personal_chat.actor import Actor
from personal_chat.context import load_background
from personal_chat.evaluator import Evaluator
from personal_chat.loop import EndState, answer_question

BACKGROUND = load_background()
HISTORY = [
    {"role": "user", "content": "איזה פרויקט עשית בהאקתון?"},
    {"role": "assistant", "content": "בניתי את ParkSmart עם עוד שני חברים."},
]
QUESTION = "במה זכיתם?"
FIRST_DRAFT = "עם ParkSmart זכינו במקום הראשון."
CORRECTED = "עם ParkSmart זכינו במקום השני."
FEEDBACK = "The answer says 1st place, but the sources say 2nd place. Change it to 2nd place."


class FakeOpenAI:
    """Stands in for the OpenAI client: records each request, returns scripted answers."""

    def __init__(self, answers: list[str]) -> None:
        self.answers = list(answers)
        self.requests: list[dict] = []
        self.chat = SimpleNamespace(completions=self)

    def create(self, **request):
        self.requests.append(request)
        message = SimpleNamespace(content=self.answers.pop(0))
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")])


class FakeAnthropic:
    """Stands in for the Anthropic client: records each request, returns scripted raw text."""

    def __init__(self, raw_outputs: list[str]) -> None:
        self.raw_outputs = list(raw_outputs)
        self.requests: list[dict] = []
        self.messages = self

    def create(self, **request):
        self.requests.append(request)
        block = SimpleNamespace(type="text", text=self.raw_outputs.pop(0))
        return SimpleNamespace(content=[block], stop_reason="end_turn")


def dialogue_part(user_message: str) -> dict:
    """Return the JSON object that follows the tagged background in a User Evaluator."""
    background_end = user_message.index("</background_sources>")
    return json.loads(user_message[user_message.index("\n{", background_end):])


def test_a_rejection_reaches_the_real_actor_prompt_and_the_correction_is_rechecked():
    # C4, C7: the corrected call really carries the rejected answer and the feedback.
    openai_client = FakeOpenAI([FIRST_DRAFT, CORRECTED])
    anthropic_client = FakeAnthropic([
        json.dumps({"is_acceptable": False, "feedback": FEEDBACK}),
        json.dumps({"is_acceptable": True, "feedback": "Supported by linkedin.txt."}),
    ])

    outcome = answer_question(
        QUESTION, HISTORY, BACKGROUND,
        Actor(client=openai_client), Evaluator(client=anthropic_client),
        scenario_id="S4",
    )

    assert outcome.end_state == EndState.APPROVED
    assert [a.candidate for a in outcome.attempts] == [FIRST_DRAFT, CORRECTED]

    first_call, second_call = openai_client.requests
    assert "<rejected_answer>" not in first_call["messages"][0]["content"]
    retry_prompt = second_call["messages"][0]["content"]
    assert f"<rejected_answer>\n{FIRST_DRAFT}\n</rejected_answer>" in retry_prompt
    assert f"<feedback>\n{FEEDBACK}\n</feedback>" in retry_prompt
    # A3: both calls carry the background, the history and the question.
    for call in (first_call, second_call):
        assert BACKGROUND in call["messages"][0]["content"]
        assert call["messages"][1:] == [*HISTORY, {"role": "user", "content": QUESTION}]

    # C0, D7: each new answer is checked again, with the full displayed history.
    checked = [dialogue_part(r["messages"][0]["content"]) for r in anthropic_client.requests]
    assert [d["candidate_answer"] for d in checked] == [FIRST_DRAFT, CORRECTED]
    assert all(d["conversation_history"] == HISTORY for d in checked)

    # A4: only the approved answer joins the history.
    assert outcome.history == [
        *HISTORY,
        {"role": "user", "content": QUESTION},
        {"role": "assistant", "content": CORRECTED},
    ]


def test_invalid_output_from_the_real_evaluator_ends_in_a_technical_error():
    # B6, C6: the real parse path turns a non-boolean decision into a technical error.
    openai_client = FakeOpenAI([FIRST_DRAFT, "never used"])
    raw_output = '{"is_acceptable": "yes", "feedback": "Looks fine."}'
    anthropic_client = FakeAnthropic([raw_output])

    outcome = answer_question(
        QUESTION, HISTORY, BACKGROUND,
        Actor(client=openai_client), Evaluator(client=anthropic_client),
    )

    assert outcome.end_state == EndState.TECHNICAL_ERROR
    assert len(openai_client.requests) == 1 and len(anthropic_client.requests) == 1
    attempt = outcome.attempts[0]
    assert attempt.evaluation_completed is False and attempt.is_acceptable is None
    assert attempt.evaluator_raw_output == raw_output
    assert "is_acceptable: Input should be a valid boolean" in outcome.error_reason


def test_the_suite_cannot_open_an_outbound_connection():
    # The conftest guard: a real API call from a test would fail here, not cost money.
    # 203.0.113.10 is a reserved documentation address, so no DNS lookup is involved.
    with pytest.raises(RuntimeError, match="must not use the network"):
        socket.create_connection(("203.0.113.10", 443), timeout=1)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1)  # so a missing guard fails fast instead of hanging
        with pytest.raises(RuntimeError, match="must not use the network"):
            sock.connect_ex(("203.0.113.10", 443))
