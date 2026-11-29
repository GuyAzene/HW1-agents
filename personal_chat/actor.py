"""The Actor: drafts the answer to the user's question with the OpenAI model (A3, C1, C4)."""

import openai
from dotenv import load_dotenv
from openai import OpenAI

from personal_chat.config import ACTOR_MODEL, API_MAX_RETRIES, API_TIMEOUT_SECONDS, ENV_FILE
from personal_chat.context import Message, build_actor_messages


class ActorError(Exception):
    """The Actor produced no answer. The loop turns this into TECHNICAL_ERROR (C6)."""


class Actor:
    """Generates candidate answers.

    F5: the Actor has its own client, model and prompt, separate from the Critic's.
    """

    def __init__(self, client: OpenAI | None = None, model: str = ACTOR_MODEL) -> None:
        # E1: the key comes from .env into the environment, and the client reads
        # OPENAI_API_KEY from there, so the key never passes through our code.
        # max_retries=0: no hidden retries (C6).
        if client is None:
            load_dotenv(ENV_FILE)
            client = OpenAI(max_retries=API_MAX_RETRIES, timeout=API_TIMEOUT_SECONDS)
        self.client = client
        self.model = model

    def generate(
        self,
        question: str,
        history: list[Message],
        background: str,
        rejected: str | None = None,
        feedback: str | None = None,
    ) -> str:
        """Return one candidate answer, or raise ActorError.

        On a retry, pass the rejected answer and the critic's feedback (C4).
        """
        messages = build_actor_messages(question, history, background, rejected, feedback)
        try:
            response = self.client.chat.completions.create(model=self.model, messages=messages)
        except openai.OpenAIError as error:
            reason = f"Actor call failed: {describe_api_error(error)}"
            if is_key_error(error):
                # Drop the chained error too, so no traceback can print its text.
                raise ActorError(reason) from None
            raise ActorError(reason) from error

        if not response.choices:
            raise ActorError("Actor call returned no choices.")
        choice = response.choices[0]
        if choice.finish_reason != "stop":
            # A cut-off or filtered draft is not a real answer, so it never reaches the Critic.
            raise ActorError(f"Actor answer did not finish (finish_reason={choice.finish_reason}).")
        answer = (choice.message.content or "").strip()
        if not answer:
            raise ActorError("Actor returned an empty answer.")
        return answer


def describe_api_error(error: openai.OpenAIError) -> str:
    """Name a failed call for the log, without risking any part of the API key."""
    name = type(error).__name__
    status = getattr(error, "status_code", None)
    label = f"{name} (HTTP {status})" if status else name
    if is_key_error(error):
        return label
    return f"{label}: {error}"


def is_key_error(error: openai.OpenAIError) -> bool:
    """True for errors about the key itself: their text can quote its start and end."""
    return isinstance(error, (openai.AuthenticationError, openai.PermissionDeniedError))
