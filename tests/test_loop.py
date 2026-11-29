"""Control-flow tests for the loop, with a fake Actor and a fake evaluator.

No API is called. The fake evaluator returns scripted raw JSON and validates it with
the real parse_evaluation, so invalid output takes the same path as in the app.
"""

import json
from types import SimpleNamespace

import pytest

from personal_chat.actor import ActorError
from personal_chat.config import ATTEMPTS_EXHAUSTED_NOTICE, MAX_ATTEMPTS, TECHNICAL_ERROR_NOTICE
from personal_chat.evaluator import MockRejectEvaluator, parse_evaluation
from personal_chat.loop import FROM_ACTOR, FROM_INJECTED_TEST_DRAFT, EndState, answer_question

BACKGROUND = "<source file=\"background/linkedin.txt\">fake background</source>"
QUESTION = "במה זכית בהאקתון?"
HISTORY = [
    {"role": "user", "content": "איזה פרויקט עשית בהאקתון?"},
    {"role": "assistant", "content": "בניתי את ParkSmart עם עוד שני חברים."},
]
APPROVE = '{"is_acceptable": true, "feedback": "Supported by linkedin.txt."}'


def reject(feedback: str) -> str:
    return json.dumps({"is_acceptable": False, "feedback": feedback})


class FakeActor:
    """Returns scripted drafts in order, or raises a scripted error, and records each call."""

    def __init__(self, drafts: list[str | Exception]) -> None:
        self.drafts = list(drafts)
        self.calls: list[dict] = []

    def generate(self, question, history, background, rejected=None, feedback=None) -> str:
        self.calls.append(
            {"question": question, "history": list(history), "background": background,
             "rejected": rejected, "feedback": feedback}
        )
        draft = self.drafts.pop(0)
        if isinstance(draft, Exception):
            raise draft
        return draft


class FakeEvaluator:
    """Validates scripted raw outputs with the real parse_evaluation and records each call."""

    def __init__(self, raw_outputs: list[str]) -> None:
        self.raw_outputs = list(raw_outputs)
        self.calls: list[dict] = []

    def evaluate(self, question, answer, background, history):
        self.calls.append(
            {"question": question, "answer": answer, "background": background,
             "history": list(history)}
        )
        return parse_evaluation(self.raw_outputs.pop(0))


def run(actor, evaluator, question=QUESTION, history=HISTORY, **options):
    return answer_question(question, history, BACKGROUND, actor, evaluator, **options)


def test_the_limit_is_three_attempts_including_the_first():
    assert MAX_ATTEMPTS == 3  # C0


def test_approved_on_the_first_attempt():
    actor = FakeActor(["זכינו במקום השני."])
    outcome = run(actor, FakeEvaluator([APPROVE]), scenario_id="S1")

    assert outcome.end_state == EndState.APPROVED
    assert outcome.shown_to_user == "זכינו במקום השני."
    assert outcome.scenario_id == "S1"
    assert len(outcome.attempts) == 1
    attempt = outcome.attempts[0]
    assert (attempt.number, attempt.source, attempt.evaluation_completed) == (1, FROM_ACTOR, True)
    assert (attempt.is_acceptable, attempt.feedback) == (True, "Supported by linkedin.txt.")
    # C3: the history grows by exactly the question and the approved answer.
    assert outcome.history == [
        *HISTORY,
        {"role": "user", "content": QUESTION},
        {"role": "assistant", "content": "זכינו במקום השני."},
    ]
    # C1: the first call has the question, the history and the background, and no retry data.
    assert actor.calls[0] == {
        "question": QUESTION, "history": HISTORY, "background": BACKGROUND,
        "rejected": None, "feedback": None,
    }


def test_reject_fix_approve_passes_the_rejected_answer_and_the_feedback():
    actor = FakeActor(["טיוטה 1", "טיוטה 2", "טיוטה 3"])
    evaluator = FakeEvaluator([reject("Fix A."), reject("Fix B."), APPROVE])

    outcome = run(actor, evaluator)

    assert outcome.end_state == EndState.APPROVED
    assert [a.number for a in outcome.attempts] == [1, 2, 3]
    assert [a.is_acceptable for a in outcome.attempts] == [False, False, True]
    # C4, C7: attempts 2 and 3 get the previous rejected answer AND its feedback.
    assert [(c["rejected"], c["feedback"]) for c in actor.calls] == [
        (None, None), ("טיוטה 1", "Fix A."), ("טיוטה 2", "Fix B."),
    ]
    # C4: next to the question, the background and the same history.
    assert all(c["question"] == QUESTION and c["history"] == HISTORY for c in actor.calls)
    # C0: every new answer is evaluated again.
    assert [c["answer"] for c in evaluator.calls] == ["טיוטה 1", "טיוטה 2", "טיוטה 3"]
    # A4: only the approved answer enters the history; the rejected drafts do not.
    assert outcome.history[-1] == {"role": "assistant", "content": "טיוטה 3"}
    assert "טיוטה 1" not in str(outcome.history) and "טיוטה 2" not in str(outcome.history)


def test_three_rejections_end_in_attempts_exhausted():
    actor = FakeActor(["טיוטה 1", "טיוטה 2", "טיוטה 3", "never used"])
    evaluator = FakeEvaluator([reject("Fix A."), reject("Fix B."), reject("Fix C.")])

    outcome = run(actor, evaluator)

    assert outcome.end_state == EndState.ATTEMPTS_EXHAUSTED
    assert len(outcome.attempts) == 3 and len(actor.calls) == 3  # exactly three, then stop
    # C5: the drafts are kept in the attempts (the log) ...
    assert [a.candidate for a in outcome.attempts] == ["טיוטה 1", "טיוטה 2", "טיוטה 3"]
    # ... but none is shown or added to the history; the notice is (D6).
    assert outcome.shown_to_user == ATTEMPTS_EXHAUSTED_NOTICE
    assert outcome.history == [
        *HISTORY,
        {"role": "user", "content": QUESTION},
        {"role": "assistant", "content": ATTEMPTS_EXHAUSTED_NOTICE},
    ]
    assert "טיוטה" not in str(outcome.history)


def test_mock_evaluator_runs_the_loop_to_attempts_exhausted():
    # Scenario 5 (D2): the mock rejects everything, so the loop must stop at three.
    outcome = run(FakeActor(["א", "ב", "ג"]), MockRejectEvaluator())

    assert outcome.end_state == EndState.ATTEMPTS_EXHAUSTED
    assert [a.feedback for a in outcome.attempts] == ["MOCK: rejection for control-flow test"] * 3


@pytest.mark.parametrize(
    "raw_output",
    [
        '{"is_acceptable": true, "feedback": "ok"',  # malformed JSON
        '{"feedback": "Looks grounded."}',  # missing field
        '{"is_acceptable": "yes", "feedback": "ok"}',  # not a boolean
    ],
)
def test_invalid_evaluator_output_is_a_technical_error(raw_output):
    actor = FakeActor(["טיוטה 1", "never used"])

    outcome = run(actor, FakeEvaluator([raw_output]))

    # B6, C6: a technical error, not a rejection, and no further attempt.
    assert outcome.end_state == EndState.TECHNICAL_ERROR
    assert len(outcome.attempts) == 1 and len(actor.calls) == 1
    attempt = outcome.attempts[0]
    # C8: the evaluation is marked as not completed, with no made-up decision.
    assert attempt.evaluation_completed is False
    assert attempt.is_acceptable is None and attempt.feedback is None
    assert attempt.candidate == "טיוטה 1"
    assert attempt.evaluator_raw_output == raw_output
    assert outcome.error_reason.startswith(
        "Attempt 1: Evaluator failed (EvaluationError): Evaluator output is not a valid Evaluation"
    )
    # B6: a clear message to the user, and the draft is not shown.
    assert outcome.shown_to_user == TECHNICAL_ERROR_NOTICE
    assert outcome.history[-1] == {"role": "assistant", "content": TECHNICAL_ERROR_NOTICE}


def test_evaluator_error_after_a_rejection_stops_at_once():
    actor = FakeActor(["טיוטה 1", "טיוטה 2", "never used"])
    evaluator = FakeEvaluator([reject("Fix A."), "not json"])

    outcome = run(actor, evaluator)

    assert outcome.end_state == EndState.TECHNICAL_ERROR
    assert [a.evaluation_completed for a in outcome.attempts] == [True, False]
    assert len(actor.calls) == 2
    assert outcome.error_reason.startswith("Attempt 2:")


def test_actor_failure_is_a_technical_error():
    evaluator = FakeEvaluator([APPROVE])
    actor = FakeActor([ActorError("Actor call failed: APIConnectionError: Connection error.")])

    outcome = run(actor, evaluator)

    # C6: the failed call ends the question; the evaluator is never called.
    assert outcome.end_state == EndState.TECHNICAL_ERROR
    assert evaluator.calls == []
    attempt = outcome.attempts[0]
    assert attempt.candidate is None and attempt.evaluation_completed is False
    assert outcome.error_reason == (
        "Attempt 1: Actor failed (ActorError): Actor call failed: APIConnectionError: Connection error."
    )
    assert outcome.shown_to_user == TECHNICAL_ERROR_NOTICE


def test_actor_failure_on_a_retry_keeps_the_earlier_attempt():
    actor = FakeActor(["טיוטה 1", ActorError("Actor returned an empty answer.")])

    outcome = run(actor, FakeEvaluator([reject("Fix A.")]))

    assert outcome.end_state == EndState.TECHNICAL_ERROR
    assert [a.candidate for a in outcome.attempts] == ["טיוטה 1", None]
    assert outcome.error_reason == "Attempt 2: Actor failed (ActorError): Actor returned an empty answer."


class UnvalidatedEvaluator:
    """Returns a verdict that never went through Evaluation, e.g. a buggy evaluator."""

    def __init__(self, verdict) -> None:
        self.verdict = verdict

    def evaluate(self, question, answer, background, history):
        return self.verdict


@pytest.mark.parametrize(
    "verdict",
    [
        SimpleNamespace(is_acceptable="yes", feedback="Looks fine."),  # truthy text, not a bool
        {"is_acceptable": True, "feedback": "Unchecked."},
    ],
)
def test_an_unvalidated_verdict_is_a_technical_error_not_an_approval(verdict):
    # B3: only a validated Evaluation can carry a decision.
    actor = FakeActor(["טיוטה 1", "never used"])

    outcome = run(actor, UnvalidatedEvaluator(verdict))

    assert outcome.end_state == EndState.TECHNICAL_ERROR
    assert "Expected a validated Evaluation" in outcome.error_reason
    assert outcome.attempts[0].evaluation_completed is False
    assert outcome.attempts[0].is_acceptable is None
    assert outcome.shown_to_user == TECHNICAL_ERROR_NOTICE
    assert len(actor.calls) == 1


def test_unexpected_errors_are_not_swallowed():
    # Only ActorError and EvaluationError are expected failures. A bug must surface.
    actor = FakeActor([ValueError("a bug")])
    with pytest.raises(ValueError, match="a bug"):
        run(actor, FakeEvaluator([APPROVE]))


def test_the_counter_restarts_and_the_history_is_kept_for_a_new_question():
    actor = FakeActor(["טיוטה 1", "טיוטה 2", "טיוטה 3", "תשובה 2"])
    evaluator = FakeEvaluator([reject("Fix A."), reject("Fix B."), reject("Fix C."), APPROVE])

    first = run(actor, evaluator, question="שאלה 1", history=[])
    second = run(actor, evaluator, question="שאלה 2", history=first.history)

    # C7: the second question starts again at attempt 1, with no retry data.
    assert first.end_state == EndState.ATTEMPTS_EXHAUSTED
    assert second.end_state == EndState.APPROVED
    assert [a.number for a in second.attempts] == [1]
    assert (actor.calls[3]["rejected"], actor.calls[3]["feedback"]) == (None, None)
    # C7: the history already displayed is kept and passed on (A3, D7).
    assert actor.calls[3]["history"] == first.history
    assert evaluator.calls[3]["history"] == first.history
    assert second.history == [
        {"role": "user", "content": "שאלה 1"},
        {"role": "assistant", "content": ATTEMPTS_EXHAUSTED_NOTICE},
        {"role": "user", "content": "שאלה 2"},
        {"role": "assistant", "content": "תשובה 2"},
    ]


def test_injected_first_draft_replaces_the_first_actor_call():
    # Scenario 4: a planted faulty draft is attempt 1, and the Actor must correct it.
    faulty = "זכינו במקום הראשון."
    actor = FakeActor(["זכינו במקום השני."])
    evaluator = FakeEvaluator([reject("The sources say 2nd place. Change it."), APPROVE])

    outcome = run(actor, evaluator, injected_first_draft=faulty, scenario_id="S4")

    assert outcome.end_state == EndState.APPROVED
    assert [a.source for a in outcome.attempts] == [FROM_INJECTED_TEST_DRAFT, FROM_ACTOR]
    assert evaluator.calls[0]["answer"] == faulty  # the planted draft is evaluated too
    assert len(actor.calls) == 1
    assert (actor.calls[0]["rejected"], actor.calls[0]["feedback"]) == (
        faulty, "The sources say 2nd place. Change it.",
    )
    assert outcome.shown_to_user == "זכינו במקום השני."


def test_the_given_history_is_not_changed():
    history = list(HISTORY)
    run(FakeActor(["תשובה"]), FakeEvaluator([APPROVE]), history=history)
    assert history == HISTORY


class MutatingActor(FakeActor):
    """An Actor that edits the history it is given, to check that nothing is shared."""

    def generate(self, question, history, background, rejected=None, feedback=None) -> str:
        history[0]["content"] = "changed by the Actor"
        history.append({"role": "user", "content": "added by the Actor"})
        return super().generate(question, history, background, rejected, feedback)


def test_no_history_entry_is_shared_with_the_caller_or_the_roles():
    history = [dict(turn) for turn in HISTORY]

    outcome = run(MutatingActor(["תשובה"]), FakeEvaluator([APPROVE]), history=history)

    # What the Actor did to its copy reaches neither the caller nor the returned history.
    assert history == HISTORY
    assert outcome.history[: len(HISTORY)] == HISTORY
    assert len(outcome.history) == len(HISTORY) + 2
    # Editing the returned history leaves the caller's entries alone.
    outcome.history[0]["content"] = "edited later"
    assert history == HISTORY
