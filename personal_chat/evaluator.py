"""The evaluator (Critic): checks one candidate answer and returns an Evaluation (B0-B6).

The model is asked for JSON in the Evaluation schema. Its raw text is then validated
here, in our code, with Evaluation.model_validate_json (C2). Anything that is not a
valid Evaluation raises EvaluationError, which the loop turns into TECHNICAL_ERROR.
A failure is never turned into a rejection or an approval (B6).
"""

import anthropic
from anthropic import Anthropic
from dotenv import load_dotenv
from pydantic import ValidationError

from personal_chat.config import (
    API_MAX_RETRIES,
    API_TIMEOUT_SECONDS,
    ENV_FILE,
    EVALUATOR_MAX_TOKENS,
    EVALUATOR_MODEL,
)
from personal_chat.context import Message, build_evaluator_system_prompt, build_evaluator_user_message
from personal_chat.schemas import Evaluation


class EvaluationError(Exception):
    """The evaluation was not completed, so there is no decision (B6, C6, C8).

    raw_output keeps the model's text, if there was any, so the log can show it.
    """

    def __init__(self, reason: str, raw_output: str | None = None) -> None:
        super().__init__(reason)
        self.raw_output = raw_output


class Evaluator:
    """The LLM evaluator.

    F5: it has its own client (Anthropic), model and prompts, separate from the Actor's.
    """

    def __init__(self, client: Anthropic | None = None, model: str = EVALUATOR_MODEL) -> None:
        # E1: the key comes from .env; the client reads ANTHROPIC_API_KEY from the
        # environment. max_retries=0: no hidden retries (C6).
        if client is None:
            load_dotenv(ENV_FILE)
            client = Anthropic(max_retries=API_MAX_RETRIES, timeout=API_TIMEOUT_SECONDS)
        self.client = client
        self.model = model
        self.name = f"llm:{model}"

    def evaluate(
        self,
        question: str,
        answer: str,
        background: str,
        history: list[Message],
    ) -> Evaluation:
        """Return the validated Evaluation of one candidate answer, or raise EvaluationError."""
        system_prompt = build_evaluator_system_prompt()
        user_message = build_evaluator_user_message(question, answer, background, history)
        # Structured output: the API gets the same schema that Pydantic validates below.
        output_format = {"type": "json_schema", "schema": Evaluation.model_json_schema()}
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=EVALUATOR_MAX_TOKENS,
                system=system_prompt,
                messages=[{"role": "user", "content": user_message}],
                output_config={"format": output_format},
            )
        except anthropic.AnthropicError as error:
            reason = f"Evaluator call failed: {describe_api_error(error)}"
            if is_key_error(error):
                # Drop the chained error too, so no traceback can print its text.
                raise EvaluationError(reason) from None
            raise EvaluationError(reason) from error

        raw_output = "".join(block.text for block in response.content if block.type == "text")
        if response.stop_reason != "end_turn":
            # For example "max_tokens": a cut-off verdict is not a decision.
            raise EvaluationError(
                f"Evaluator output did not finish (stop_reason={response.stop_reason}).",
                raw_output,
            )
        return parse_evaluation(raw_output)


def parse_evaluation(raw_output: str) -> Evaluation:
    """Validate the evaluator's raw text against Evaluation (B3, C2), or raise EvaluationError.

    This catches invalid JSON, a missing field, an extra field, an empty feedback, and a
    non-boolean is_acceptable such as "yes" (B6).
    """
    try:
        return Evaluation.model_validate_json(raw_output)
    except ValidationError as error:
        problems = []
        for problem in error.errors():
            field = ".".join(str(part) for part in problem["loc"]) or "output"
            problems.append(f"{field}: {problem['msg']}")
        reason = "Evaluator output is not a valid Evaluation: " + "; ".join(problems)
        # from None: Pydantic's own error repeats the raw text. It is kept once, in
        # raw_output, for the log (C8), and not again in any printed traceback.
        raise EvaluationError(reason, raw_output) from None


class MockRejectEvaluator:
    """MOCK evaluator for the control-flow test (scenario 5, D2). It always rejects.

    It makes no model call. Its results must always be labelled as a mock and kept
    apart from the LLM results.
    """

    name = "mock:always-reject"

    def evaluate(
        self,
        question: str,
        answer: str,
        background: str,
        history: list[Message],
    ) -> Evaluation:
        return Evaluation(is_acceptable=False, feedback="MOCK: rejection for control-flow test")


def describe_api_error(error: anthropic.AnthropicError) -> str:
    """Name a failed call for the log, without risking any part of the API key."""
    name = type(error).__name__
    status = getattr(error, "status_code", None)
    label = f"{name} (HTTP {status})" if status else name
    if is_key_error(error):
        return label
    return f"{label}: {error}"


def is_key_error(error: anthropic.AnthropicError) -> bool:
    """True for errors about the key itself, whose text could point at the key."""
    return isinstance(error, (anthropic.AuthenticationError, anthropic.PermissionDeniedError))
