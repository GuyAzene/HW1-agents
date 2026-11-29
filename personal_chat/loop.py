"""The loop controller: generate, evaluate, fix, with at most three attempts (C0-C7).

This is the course's evaluator-optimizer pattern (L01 s16), called Actor-Critic on
Lecture 2 slide 21. The code fixes the order of the steps: no model decides what
happens next, and the loop always ends in one of three end states.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from personal_chat.actor import ActorError
from personal_chat.config import ATTEMPTS_EXHAUSTED_NOTICE, MAX_ATTEMPTS, TECHNICAL_ERROR_NOTICE
from personal_chat.context import Message
from personal_chat.evaluator import EvaluationError
from personal_chat.schemas import Evaluation

# Where a candidate answer came from, as the log records it (C8).
FROM_ACTOR = "actor"
FROM_INJECTED_TEST_DRAFT = "injected_test_draft"  # scenario 4: a planted faulty first draft


class EndState(StrEnum):
    """The three ways handling a question can end (C3, C5, C6)."""

    APPROVED = "APPROVED"
    ATTEMPTS_EXHAUSTED = "ATTEMPTS_EXHAUSTED"
    TECHNICAL_ERROR = "TECHNICAL_ERROR"


class AnswerGenerator(Protocol):
    """Anything with the Actor's generate method: the real Actor or a test fake."""

    def generate(
        self,
        question: str,
        history: list[Message],
        background: str,
        rejected: str | None = None,
        feedback: str | None = None,
    ) -> str: ...


class AnswerEvaluator(Protocol):
    """Anything with the evaluator's evaluate method: the LLM, the mock or a test fake."""

    def evaluate(
        self,
        question: str,
        answer: str,
        background: str,
        history: list[Message],
    ) -> Evaluation: ...


@dataclass
class Attempt:
    """One generation attempt and its evaluation, as the log records it (C8)."""

    number: int
    source: str
    # None only if the Actor failed before producing a candidate.
    candidate: str | None
    # False on a technical error: no decision was received, so none is recorded (C8).
    evaluation_completed: bool
    is_acceptable: bool | None = None
    feedback: str | None = None
    # The evaluator's raw text when it failed validation, kept for the log.
    evaluator_raw_output: str | None = None


@dataclass
class Outcome:
    """How one question was handled: what the user saw, and every attempt behind it."""

    scenario_id: str | None
    question: str
    end_state: EndState
    shown_to_user: str
    # The displayed history after this question: user messages and what was shown (A4).
    history: list[Message]
    attempts: list[Attempt]
    error_reason: str | None = None
    evaluator_name: str | None = None


def answer_question(
    question: str,
    history: list[Message],
    background: str,
    actor: AnswerGenerator,
    evaluator: AnswerEvaluator,
    *,
    scenario_id: str | None = None,
    injected_first_draft: str | None = None,
) -> Outcome:
    """Handle one user question from the first draft to one of the three end states.

    The given history is not changed; the outcome carries the updated one.
    Pass injected_first_draft to use it as attempt 1 instead of an Actor call (scenario 4).
    """
    # Work on copies of the turns, so neither the caller's entries nor the ones given
    # to the Actor and the evaluator can change the history this loop returns.
    history = copy_turns(history)
    evaluator_name = getattr(evaluator, "name", None)
    attempts: list[Attempt] = []
    rejected: str | None = None
    feedback: str | None = None

    # C7: the counter is local, so it starts again at 1 for every new question.
    for number in range(1, MAX_ATTEMPTS + 1):
        # C1, C4: the first draft, or a corrected draft that sees the rejected answer
        # and the feedback, next to the question, the background and the history.
        if number == 1 and injected_first_draft is not None:
            source, candidate = FROM_INJECTED_TEST_DRAFT, injected_first_draft
        else:
            source = FROM_ACTOR
            try:
                candidate = actor.generate(
                    question, copy_turns(history), background, rejected, feedback
                )
            except ActorError as error:
                # C6: a failed model call ends the question; nothing is retried.
                attempts.append(Attempt(number, source, candidate=None, evaluation_completed=False))
                return _finish(
                    question, history, scenario_id, attempts,
                    EndState.TECHNICAL_ERROR, TECHNICAL_ERROR_NOTICE,
                    error_reason=failure_reason(number, "Actor", error),
                    evaluator_name=evaluator_name,
                )

        # C0, C2: every new answer is evaluated, and the output is validated as an Evaluation.
        try:
            evaluation = evaluator.evaluate(question, candidate, background, copy_turns(history))
            if not isinstance(evaluation, Evaluation):
                # B3: only a validated Evaluation can carry a decision. Anything else
                # (a dict, or a "yes" string) is a technical error, never an approval.
                raise EvaluationError(
                    f"Expected a validated Evaluation, got {type(evaluation).__name__}."
                )
        except EvaluationError as error:
            # B6, C6: invalid output or a failed call is a technical error, never a
            # rejection or an approval, and it does not use up an attempt as a "no".
            attempts.append(
                Attempt(
                    number, source, candidate,
                    evaluation_completed=False,
                    evaluator_raw_output=error.raw_output,
                )
            )
            return _finish(
                question, history, scenario_id, attempts,
                EndState.TECHNICAL_ERROR, TECHNICAL_ERROR_NOTICE,
                error_reason=failure_reason(number, "Evaluator", error),
                evaluator_name=evaluator_name,
            )

        attempts.append(
            Attempt(
                number, source, candidate,
                evaluation_completed=True,
                is_acceptable=evaluation.is_acceptable,
                feedback=evaluation.feedback,
            )
        )
        # B3: the decision is the validated boolean, never a search in the feedback text.
        if evaluation.is_acceptable:
            # C3: show the answer, add it to the history, and finish this question.
            return _finish(
                question, history, scenario_id, attempts, EndState.APPROVED, candidate,
                evaluator_name=evaluator_name,
            )
        rejected, feedback = candidate, evaluation.feedback

    # C5: the third answer was rejected too. The rejected drafts stay in the attempts
    # (the inspection log) only; none of them is shown as an approved answer.
    return _finish(
        question, history, scenario_id, attempts,
        EndState.ATTEMPTS_EXHAUSTED, ATTEMPTS_EXHAUSTED_NOTICE,
        evaluator_name=evaluator_name,
    )


def copy_turns(history: list[Message]) -> list[Message]:
    """Return a new list with a copy of every turn, so no entry is shared."""
    return [dict(turn) for turn in history]


def failure_reason(number: int, stage: str, error: Exception) -> str:
    """Say which attempt failed, where, and why, e.g. for the log's error_reason (C6)."""
    return f"Attempt {number}: {stage} failed ({type(error).__name__}): {error}"


def _finish(
    question: str,
    history: list[Message],
    scenario_id: str | None,
    attempts: list[Attempt],
    end_state: EndState,
    shown_to_user: str,
    error_reason: str | None = None,
    *,
    evaluator_name: str | None,
) -> Outcome:
    """Close the question: the user's message and what was shown join the history.

    A4, D6: on approval that is the approved answer; otherwise it is the system notice,
    so the chat never hides that a question went unanswered. Drafts never join.
    """
    new_history = [
        *history,
        {"role": "user", "content": question},
        {"role": "assistant", "content": shown_to_user},
    ]
    return Outcome(
        scenario_id=scenario_id,
        question=question,
        end_state=end_state,
        shown_to_user=shown_to_user,
        history=new_history,
        attempts=attempts,
        error_reason=error_reason,
        evaluator_name=evaluator_name,
    )
