"""Tests for the Actor's context and call handling.

A fake client stands in for OpenAI, so no API is called and nothing is spent.
"""

import traceback
from types import SimpleNamespace

import httpx
import openai
import pytest

import personal_chat.actor
from personal_chat.actor import Actor, ActorError
from personal_chat.config import ACTOR_MODEL
from personal_chat.context import build_actor_messages, load_background

BACKGROUND = load_background()
HISTORY = [
    {"role": "user", "content": "איפה עשית התמחות?"},
    {"role": "assistant", "content": "עשיתי התמחות בחברת Lumen Data."},
]


class FakeCompletions:
    """Records each request and replies with a fixed answer, or raises a fixed error."""

    def __init__(
        self, answer: str | None, error: Exception | None, finish_reason: str
    ) -> None:
        self.answer = answer
        self.error = error
        self.finish_reason = finish_reason
        self.requests: list[dict] = []

    def create(self, **request):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        message = SimpleNamespace(content=self.answer)
        choice = SimpleNamespace(message=message, finish_reason=self.finish_reason)
        return SimpleNamespace(choices=[choice])


def fake_actor(
    answer: str | None = None, error: Exception | None = None, finish_reason: str = "stop"
) -> tuple[Actor, FakeCompletions]:
    completions = FakeCompletions(answer, error, finish_reason)
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return Actor(client=client), completions


def test_background_holds_both_source_files():
    assert '<source file="background/linkedin.txt">' in BACKGROUND
    assert '<source file="background/summary.txt">' in BACKGROUND
    assert "Lumen Data" in BACKGROUND


def test_every_call_has_background_history_and_question():
    # A3: the background, the current history and the question go into every call.
    messages = build_actor_messages("ומה עשית שם?", HISTORY, BACKGROUND)

    assert messages[0]["role"] == "system"
    assert "Always answer in Hebrew." in messages[0]["content"]
    assert BACKGROUND in messages[0]["content"]
    assert messages[1:3] == HISTORY
    assert messages[-1] == {"role": "user", "content": "ומה עשית שם?"}
    assert "<rejected_answer>" not in messages[0]["content"]


def test_retry_adds_the_rejected_answer_and_the_feedback():
    # C4: on a retry the Actor sees the rejected answer and the feedback, plus everything else.
    rejected = "זכינו במקום הראשון בהאקתון."
    feedback = "The sources say ParkSmart won 2nd place, not 1st. Change the ranking to 2nd."
    messages = build_actor_messages("במה זכית בהאקתון?", HISTORY, BACKGROUND, rejected, feedback)

    system_prompt = messages[0]["content"]
    assert BACKGROUND in system_prompt
    assert f"<rejected_answer>\n{rejected}\n</rejected_answer>" in system_prompt
    assert f"<feedback>\n{feedback}\n</feedback>" in system_prompt
    assert messages[-1] == {"role": "user", "content": "במה זכית בהאקתון?"}


@pytest.mark.parametrize("rejected, feedback", [("טיוטה", None), (None, "Fix the ranking.")])
def test_retry_needs_both_the_answer_and_the_feedback(rejected, feedback):
    with pytest.raises(ValueError):
        build_actor_messages("שאלה", [], BACKGROUND, rejected, feedback)


def test_generate_sends_the_built_messages_and_returns_the_answer():
    actor, completions = fake_actor(answer="  בניתי נקודות קצה ב־FastAPI.  ")

    answer = actor.generate("ומה עשית שם?", HISTORY, BACKGROUND)

    assert answer == "בניתי נקודות קצה ב־FastAPI."
    request = completions.requests[0]
    assert request["model"] == ACTOR_MODEL
    assert request["messages"] == build_actor_messages("ומה עשית שם?", HISTORY, BACKGROUND)


@pytest.mark.parametrize("finish_reason", ["length", "content_filter"])
def test_unfinished_answer_is_an_error(finish_reason):
    # A cut-off or filtered draft must not be sent to the Critic as a candidate.
    actor, _ = fake_actor(answer="תשובה שנקטעה באמצ", finish_reason=finish_reason)
    with pytest.raises(ActorError, match=f"finish_reason={finish_reason}"):
        actor.generate("שאלה", [], BACKGROUND)


@pytest.mark.parametrize("empty_answer", [None, "", "   "])
def test_empty_answer_is_an_error(empty_answer):
    actor, _ = fake_actor(answer=empty_answer)
    with pytest.raises(ActorError, match="empty answer"):
        actor.generate("שאלה", [], BACKGROUND)


def test_api_failure_is_an_error_without_the_error_text():
    # C6: a failed call becomes ActorError. An auth error's text can quote part of the key,
    # so only its type and status code are kept.
    response = httpx.Response(401, request=httpx.Request("POST", "https://api.openai.com/v1"))
    auth_error = openai.AuthenticationError(
        "Incorrect API key provided: sk-abc***xyz", response=response, body=None
    )
    actor, _ = fake_actor(error=auth_error)

    with pytest.raises(ActorError) as raised:
        actor.generate("שאלה", [], BACKGROUND)

    assert str(raised.value) == "Actor call failed: AuthenticationError (HTTP 401)"
    # Not even the printed traceback may carry the original error's text.
    assert raised.value.__cause__ is None
    assert "sk-" not in "".join(traceback.format_exception(raised.value))


def test_other_api_failures_keep_their_reason():
    # C6: the log needs the reason, for example a dropped connection.
    request = httpx.Request("POST", "https://api.openai.com/v1")
    connection_error = openai.APIConnectionError(request=request)
    actor, _ = fake_actor(error=connection_error)

    with pytest.raises(ActorError, match="APIConnectionError: Connection error") as raised:
        actor.generate("שאלה", [], BACKGROUND)
    assert raised.value.__cause__ is connection_error


def test_default_client_reads_the_key_from_the_env_file(tmp_path, monkeypatch):
    # E1: after `cp .env.example .env` and filling in the key, Actor() must work as is.
    env_file = tmp_path / ".env"
    env_file.write_text("OPENAI_API_KEY=test-key-from-env-file\n", encoding="utf-8")
    monkeypatch.setattr(personal_chat.actor, "ENV_FILE", env_file)
    monkeypatch.setenv("OPENAI_API_KEY", "placeholder")  # so the teardown restores it
    monkeypatch.delenv("OPENAI_API_KEY")

    actor = Actor()

    assert actor.client.api_key == "test-key-from-env-file"


def test_default_client_has_no_hidden_retries(tmp_path, monkeypatch):
    # C6: one failed call is one error, so the SDK must not retry on its own.
    monkeypatch.setattr(personal_chat.actor, "ENV_FILE", tmp_path / "no.env")  # keep the real .env out
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    actor = Actor()
    assert actor.client.max_retries == 0
    assert actor.client.timeout == 60
