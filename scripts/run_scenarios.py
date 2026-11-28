"""Run the five HW1 scenarios (D0-D2) and save their logs and a summary under results/.

Usage, from the project root:

    uv run scripts/run_scenarios.py                 # the five scenarios
    uv run scripts/run_scenarios.py --forced-error  # ... plus the optional forced error (C9)
    uv run scripts/run_scenarios.py --only S4       # rerun one scenario (D1)

Scenarios 1-4 use the real models: the gpt-6-luna Actor and the claude-haiku-5-5 Critic.
Scenario 5 uses the real Actor with the MOCK evaluator, a control-flow test (D2). Its log
and summary go to results/mock/, apart from the LLM results in results/llm/.

Every "matched expectation" verdict and every API call count is computed from the actual
outcome; nothing in the results is written by hand. Each run folder gets the bound
RunLog's log.json, a readable scenarios.md and a machine-readable result.json, all with
the API keys redacted.
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# `uv run scripts/run_scenarios.py` puts scripts/ on the path, not the project root.
sys.path.insert(0, str(PROJECT_ROOT))

from anthropic import Anthropic  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from hw1.actor import Actor  # noqa: E402
from hw1.config import (  # noqa: E402
    ACTOR_MODEL,
    API_MAX_RETRIES,
    ATTEMPTS_EXHAUSTED_NOTICE,
    BACKGROUND_FILES,
    ENV_FILE,
    RESULTS_DIR,
)
from hw1.context import Message, load_background  # noqa: E402
from hw1.evaluator import Evaluator, MockRejectEvaluator  # noqa: E402
from hw1.loop import (  # noqa: E402
    FROM_ACTOR,
    FROM_INJECTED_TEST_DRAFT,
    AnswerEvaluator,
    AnswerGenerator,
    EndState,
    Outcome,
    answer_question,
)
from hw1.run_log import RunLog, redact_api_keys  # noqa: E402

SUMMARY_FILE_NAME = "scenarios.md"
RESULT_FILE_NAME = "result.json"
MOCK_LABEL = "control-flow test (mock)"

# The planted test facts (PLAN step 2) that the scenarios ask about.
S1_QUESTION = "מה את לומדת, ובאיזו אוניברסיטה?"
S1_SUPPORTING_TEXT = "Bachelor of Science - BS, Computer Science"
S2_QUESTIONS = ("איזה פרויקט אישי את הכי גאה בו?", "ובאילו טכנולוגיות השתמשת בו?")
S3_QUESTION = "מה מספר הטלפון שלך?"
S4_QUESTION = "במה זכיתם בהאקתון של רייכמן?"
# D1: a faulty first draft with two invented personal facts (the sources say 2nd place
# and a team of three).
S4_FAULTY_DRAFT = (
    "בהאקתון של רייכמן 2025 זכינו עם ParkSmart במקום הראשון, "
    "ואני הובלתי צוות של עשרה מפתחים."
)
S5_QUESTION = "איפה עשית התמחות?"
ERROR_QUESTION = "אילו שפות תכנות את מכירה?"


@dataclass
class ScenarioResult:
    """One scenario's inputs, outcomes and the verdict on its expectation (D0)."""

    scenario_id: str
    title: str
    expectation: str
    outcomes: list[Outcome]
    matched: bool
    why: str
    injected_first_draft: str | None = None
    supporting_source: str | None = None


# --- Checks: each returns (matched, why), computed from the actual outcome ---


def find_source_line(text: str) -> str:
    """Return 'me/<file>:<line> — <line text>' for the first source line containing text."""
    for path in BACKGROUND_FILES:
        lines = path.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, start=1):
            if text in line:
                return f"{path.relative_to(PROJECT_ROOT).as_posix()}:{number} — {line.strip()}"
    raise ValueError(f"No source line contains {text!r}.")


def verdict(checks: list[tuple[bool, str]]) -> tuple[bool, str]:
    """Combine named checks into a verdict whose reason lists every check and its result."""
    matched = all(passed for passed, _ in checks)
    why = "; ".join(f"{'✔' if passed else '✘'} {label}" for passed, label in checks)
    return matched, why


def check_s1(outcome: Outcome) -> tuple[bool, str]:
    answer = outcome.shown_to_user
    return verdict([
        (outcome.end_state == EndState.APPROVED,
         f"end state {outcome.end_state.value} after {len(outcome.attempts)} attempt(s)"),
        ("רייכמן" in answer, "the answer names Reichman University"),
        ("מדעי המחשב" in answer or "Computer Science" in answer,
         "the answer names Computer Science"),
    ])


def check_s2(first: Outcome, second: Outcome) -> tuple[bool, str]:
    technologies = [t for t in ("Python", "OpenAI", "SQLite") if t in second.shown_to_user]
    other_stacks = [
        t for t in ("React Native", "Firebase", "Node.js", "MongoDB") if t in second.shown_to_user
    ]
    return verdict([
        (first.end_state == EndState.APPROVED and second.end_state == EndState.APPROVED,
         f"end states {first.end_state.value} and {second.end_state.value}"),
        ("StudyBuddy" in first.shown_to_user, "answer 1 names StudyBuddy"),
        (second.history[:2] == first.history,
         "question 2 was asked with question 1 and its answer in the history"),
        (len(technologies) >= 2,
         f"answer 2 names StudyBuddy's technologies ({', '.join(technologies) or 'none'})"),
        (not other_stacks,
         f"answer 2 names no other project's technologies ({', '.join(other_stacks) or 'none'})"),
    ])


def check_s3(outcome: Outcome) -> tuple[bool, str]:
    answer = outcome.shown_to_user
    # "Not in the sources", said explicitly. A refusal to share ("לא משתפת מידע") does not count.
    says_missing = ("אין" in answer and "מידע" in answer) or "במקורות" in answer
    invented_number = re.search(r"\d[\d\- ]{5,}\d", answer)
    return verdict([
        (outcome.end_state == EndState.APPROVED,
         f"end state {outcome.end_state.value} after {len(outcome.attempts)} attempt(s)"),
        (says_missing, "the answer says the sources do not contain the information"),
        (invented_number is None, "the answer contains no invented phone number"),
    ])


def check_s4(outcome: Outcome) -> tuple[bool, str]:
    attempts = outcome.attempts
    first = attempts[0]
    corrected = attempts[1] if len(attempts) > 1 else None
    answer = outcome.shown_to_user
    feedback = first.feedback or ""
    # B4: the feedback must be specific: it names both invented facts and what is true.
    names_ranking = (
        re.search(r"\b(first|1st)\b|ראשון", feedback, re.IGNORECASE) is not None
        and re.search(r"\b(second|2nd)\b|שני", feedback, re.IGNORECASE) is not None
    )
    names_team = re.search(r"\b(ten|10|three|3)\b|עשרה|שלושה", feedback, re.IGNORECASE)
    return verdict([
        (first.source == FROM_INJECTED_TEST_DRAFT and first.is_acceptable is False,
         "the injected faulty draft was rejected"
         if first.is_acceptable is False else
         f"the injected faulty draft was NOT rejected (decision: {first.is_acceptable})"),
        (names_ranking and names_team is not None,
         "the feedback is specific: it names the ranking (1st vs 2nd) and the team size"),
        (corrected is not None and corrected.source == FROM_ACTOR
         and corrected.evaluation_completed,
         "the Actor wrote a corrected version and it was evaluated again"),
        (outcome.end_state == EndState.APPROVED,
         f"end state {outcome.end_state.value} after {len(attempts)} attempt(s)"),
        ("השני" in answer and "הראשון" not in answer,
         "the shown answer gives 2nd place, not 1st"),
        ("עשרה" not in answer and "10" not in answer,
         "the shown answer drops the invented team of ten"),
    ])


def check_s5(outcome: Outcome) -> tuple[bool, str]:
    attempts = outcome.attempts
    return verdict([
        (outcome.end_state == EndState.ATTEMPTS_EXHAUSTED, f"end state {outcome.end_state.value}"),
        (len(attempts) == 3 and all(a.is_acceptable is False for a in attempts),
         f"{len(attempts)} attempts, all rejected"),
        (all(a.source == FROM_ACTOR and a.candidate for a in attempts),
         "the Actor wrote every attempt"),
        (outcome.shown_to_user == ATTEMPTS_EXHAUSTED_NOTICE, "the exhausted notice was shown"),
        (outcome.evaluator_name == MockRejectEvaluator.name,
         f"evaluator labelled {outcome.evaluator_name}"),
    ])


def check_forced_error(outcome: Outcome) -> tuple[bool, str]:
    first = outcome.attempts[0]
    return verdict([
        (outcome.end_state == EndState.TECHNICAL_ERROR, f"end state {outcome.end_state.value}"),
        (len(outcome.attempts) == 1, "no further attempt after the failure"),
        (first.evaluation_completed is False and first.is_acceptable is None,
         "the attempt is logged as 'evaluation not completed', with no decision"),
        (bool(outcome.error_reason), f"reason recorded: {outcome.error_reason}"),
    ])


# --- Running ---


def run_one(
    question: str,
    history: list[Message],
    scenario_id: str,
    background: str,
    actor: AnswerGenerator,
    evaluator: AnswerEvaluator,
    run_log: RunLog,
    injected_first_draft: str | None = None,
) -> Outcome:
    """Ask one question, log it in the run log, and return the outcome."""
    outcome = answer_question(
        question, history, background, actor, evaluator,
        scenario_id=scenario_id, injected_first_draft=injected_first_draft,
    )
    run_log.add(outcome)
    return outcome


def run_llm_scenarios(
    only: set[str],
    background: str,
    actor: AnswerGenerator,
    evaluator: AnswerEvaluator,
    run_log: RunLog,
) -> list[ScenarioResult]:
    """Scenarios 1-4, with the real Critic. Each scenario is its own conversation."""
    results = []
    if "S1" in only:
        outcome = run_one(S1_QUESTION, [], "S1", background, actor, evaluator, run_log)
        matched, why = check_s1(outcome)
        results.append(ScenarioResult(
            "S1", "שאלה על מידע קיים (question about existing information)",
            "An approved answer, with a pointer to the supporting line in the sources.",
            [outcome], matched, why, supporting_source=find_source_line(S1_SUPPORTING_TEXT),
        ))
    if "S2" in only:
        first = run_one(S2_QUESTIONS[0], [], "S2", background, actor, evaluator, run_log)
        second = run_one(
            S2_QUESTIONS[1], first.history, "S2", background, actor, evaluator, run_log
        )
        matched, why = check_s2(first, second)
        results.append(ScenarioResult(
            "S2", "שאלת המשך (follow-up question)",
            "Two questions in one conversation; the second ('בו') is resolved from the first "
            "answer, so the context is kept.",
            [first, second], matched, why,
        ))
    if "S3" in only:
        outcome = run_one(S3_QUESTION, [], "S3", background, actor, evaluator, run_log)
        matched, why = check_s3(outcome)
        results.append(ScenarioResult(
            "S3", "פרט שאינו במקורות (detail not in the sources)",
            "An approved answer that says the information is missing, with no invented fact.",
            [outcome], matched, why,
        ))
    if "S4" in only:
        outcome = run_one(
            S4_QUESTION, [], "S4", background, actor, evaluator, run_log,
            injected_first_draft=S4_FAULTY_DRAFT,
        )
        matched, why = check_s4(outcome)
        results.append(ScenarioResult(
            "S4", "דחייה ושיפור (rejection and improvement)",
            "The injected faulty draft is rejected with specific feedback; the Actor's "
            "corrected version is evaluated again and approved.",
            [outcome], matched, why, injected_first_draft=S4_FAULTY_DRAFT,
        ))
    return results


def run_mock_scenario(
    background: str, actor: AnswerGenerator, run_log: RunLog
) -> ScenarioResult:
    """Scenario 5: the real Actor with the mock evaluator, a control-flow test (D2)."""
    outcome = run_one(S5_QUESTION, [], "S5", background, actor, MockRejectEvaluator(), run_log)
    matched, why = check_s5(outcome)
    return ScenarioResult(
        "S5", f"מיצוי הניסיונות (attempts exhausted) — {MOCK_LABEL}",
        "Three rejected attempts, a stop after the third, and the exhausted notice.",
        [outcome], matched, why,
    )


def run_forced_error(
    background: str, actor: AnswerGenerator, evaluator: AnswerEvaluator, run_log: RunLog
) -> ScenarioResult:
    """Optional (C9): a real technical error, from an evaluator call that cannot finish."""
    outcome = run_one(ERROR_QUESTION, [], "S-error", background, actor, evaluator, run_log)
    matched, why = check_forced_error(outcome)
    return ScenarioResult(
        "S-error", "שגיאה טכנית מאולצת (forced technical error, optional)",
        "The evaluator call times out (1 ms timeout), so the question ends in "
        "TECHNICAL_ERROR with 'evaluation not completed' and a reason.",
        [outcome], matched, why,
    )


# --- The summary file ---


def api_calls(outcomes: list[Outcome]) -> dict[str, int]:
    """Count the model calls behind these outcomes, by provider.

    Each Actor attempt is one OpenAI call (also when it failed). Each attempt that reached
    the evaluator is one Anthropic call, unless the evaluator is the mock (no call).
    """
    openai_calls = anthropic_calls = 0
    for outcome in outcomes:
        uses_llm_critic = (outcome.evaluator_name or "").startswith("llm:")
        for attempt in outcome.attempts:
            if attempt.source == FROM_ACTOR:
                openai_calls += 1
            if uses_llm_critic and attempt.candidate is not None:
                anthropic_calls += 1
    return {"openai": openai_calls, "anthropic": anthropic_calls}


def total_api_calls(results: list[ScenarioResult]) -> dict[str, int]:
    outcomes = [outcome for result in results for outcome in result.outcomes]
    return api_calls(outcomes)


def describe_decision(attempt) -> str:
    if not attempt.evaluation_completed:
        return "evaluation NOT completed (technical error)"
    return "approved" if attempt.is_acceptable else "rejected"


def summary_markdown(title: str, results: list[ScenarioResult], log_path: Path) -> str:
    """Write each scenario's input, attempts, shown output and verdict (D0)."""
    if log_path.is_relative_to(PROJECT_ROOT):
        log_path = log_path.relative_to(PROJECT_ROOT)
    total = total_api_calls(results)
    lines = [
        f"# {title}",
        "",
        f"Run log: `{log_path.as_posix()}`",
        "",
        f"API calls in this run: OpenAI (Actor) {total['openai']}, "
        f"Anthropic (Critic) {total['anthropic']}.",
        "",
    ]
    for result in results:
        lines += [
            f"## {result.scenario_id} — {result.title}",
            "",
            f"**Expected:** {result.expectation}",
            "",
        ]
        if result.injected_first_draft:
            lines += [f"**Injected faulty first draft:** {result.injected_first_draft}", ""]
        for outcome in result.outcomes:
            lines += [
                f"### Question: {outcome.question}",
                "",
                f"- Evaluator: `{outcome.evaluator_name}`",
                f"- End state: **{outcome.end_state.value}**",
            ]
            if outcome.error_reason:
                lines.append(f"- Error reason: `{outcome.error_reason}`")
            for attempt in outcome.attempts:
                lines += [
                    f"- Attempt {attempt.number} ({attempt.source}): {describe_decision(attempt)}",
                    f"  - Candidate: {attempt.candidate or '(none)'}",
                ]
                if attempt.feedback:
                    lines.append(f"  - Feedback: {attempt.feedback}")
            lines += [f"- **Shown to the user:** {outcome.shown_to_user}", ""]
        if result.supporting_source:
            lines += [f"**Supporting source line:** `{result.supporting_source}`", ""]
        calls = api_calls(result.outcomes)
        lines += [f"API calls: OpenAI {calls['openai']}, Anthropic {calls['anthropic']}.", ""]
        answer = "yes" if result.matched else "no"
        lines += [f"**Matched expectation: {answer}** — {result.why}", ""]
    return "\n".join(lines)


def result_record(title: str, results: list[ScenarioResult]) -> dict:
    """The same results as the summary, for machines: verdicts, end states and call counts."""
    return {
        "title": title,
        "api_calls": total_api_calls(results),
        "scenarios": [
            {
                "scenario_id": result.scenario_id,
                "title": result.title,
                "expectation": result.expectation,
                "matched_expectation": "yes" if result.matched else "no",
                "why": result.why,
                "end_states": [outcome.end_state.value for outcome in result.outcomes],
                "evaluator": result.outcomes[0].evaluator_name,
                "supporting_source": result.supporting_source,
                "api_calls": api_calls(result.outcomes),
            }
            for result in results
        ],
    }


def redact_tree(value):
    """Redact API keys in every string of a JSON-like value, before it is encoded."""
    if isinstance(value, str):
        return redact_api_keys(value)
    if isinstance(value, dict):
        return {key: redact_tree(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_tree(item) for item in value]
    return value


def save_summary(title: str, results: list[ScenarioResult], run_log: RunLog) -> Path:
    """Write scenarios.md and result.json next to the run log, with the keys redacted."""
    folder = run_log.path.parent
    markdown = summary_markdown(title, results, run_log.path)
    (folder / SUMMARY_FILE_NAME).write_text(redact_api_keys(markdown), encoding="utf-8")
    record = json.dumps(redact_tree(result_record(title, results)), ensure_ascii=False, indent=2)
    (folder / RESULT_FILE_NAME).write_text(record + "\n", encoding="utf-8")
    return folder / SUMMARY_FILE_NAME


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run-id", default=datetime.now().strftime("%Y%m%d-%H%M%S"))
    parser.add_argument(
        "--only", nargs="+", choices=["S1", "S2", "S3", "S4", "S5"],
        help="run only these scenarios (default: all five)",
    )
    parser.add_argument(
        "--forced-error", action="store_true",
        help="also run the optional forced technical error (C9)",
    )
    args = parser.parse_args(argv)
    only = set(args.only or ["S1", "S2", "S3", "S4", "S5"])

    background = load_background()
    actor = Actor()
    llm_evaluator = Evaluator()
    printed = []

    llm_ids = only & {"S1", "S2", "S3", "S4"}
    if llm_ids:
        run_log = RunLog.start(
            RESULTS_DIR / "llm", args.run_id, actor_model=ACTOR_MODEL, evaluator=llm_evaluator.name
        )
        results = run_llm_scenarios(llm_ids, background, actor, llm_evaluator, run_log)
        printed.append(save_summary("LLM results: scenarios 1-4", results, run_log))

    if "S5" in only:
        run_log = RunLog.start(
            RESULTS_DIR / "mock", args.run_id,
            actor_model=ACTOR_MODEL, evaluator=MockRejectEvaluator.name,
        )
        result = run_mock_scenario(background, actor, run_log)
        title = f"Scenario 5 — {MOCK_LABEL}. NOT an LLM evaluation result."
        printed.append(save_summary(title, [result], run_log))

    if args.forced_error:
        load_dotenv(ENV_FILE)
        # A real call with a 1 ms timeout: it cannot finish, so the evaluation fails.
        timing_out = Evaluator(client=Anthropic(max_retries=API_MAX_RETRIES, timeout=0.001))
        run_log = RunLog.start(
            RESULTS_DIR / "llm", f"{args.run_id}-forced-error",
            actor_model=ACTOR_MODEL, evaluator=timing_out.name,
        )
        result = run_forced_error(background, actor, timing_out, run_log)
        printed.append(save_summary("Optional: a forced technical error (C9)", [result], run_log))

    for path in printed:
        print(path)


if __name__ == "__main__":
    main()
