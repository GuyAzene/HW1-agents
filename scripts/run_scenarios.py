"""Run the five HW1 scenarios (Part D) and save one run log per scenario in results/.

Usage, from the project root (needs the keys in .env, about 14 API calls):

    uv run scripts/run_scenarios.py

Scenarios 1-4 use the real Actor and the real Critic. Scenario 5 uses the real Actor with
the mock evaluator that rejects every answer: a control-flow test, not an LLM result (D2).

Each run writes results/run-log-scenario-<n>.json. The logs we submitted are a separate
copy in results-and-report/run-logs/, so a new run never changes them.
"""

import sys
from pathlib import Path

# The script lives in scripts/, so add the project root to import personal_chat.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from personal_chat.actor import Actor  # noqa: E402
from personal_chat.config import RESULTS_DIR  # noqa: E402
from personal_chat.context import load_background  # noqa: E402
from personal_chat.evaluator import Evaluator, MockRejectEvaluator  # noqa: E402
from personal_chat.loop import AnswerEvaluator, AnswerGenerator, answer_question  # noqa: E402
from personal_chat.run_log import write_run_log  # noqa: E402

# D1: a faulty first draft with two invented personal facts. The sources say 2nd place
# and a team of three.
S4_FAULTY_DRAFT = (
    "בהאקתון של רייכמן 2025 זכינו עם ParkSmart במקום הראשון, "
    "ואני הובלתי צוות של עשרה מפתחים."
)

# The questions of each scenario. They ask about facts planted in the background/ files.
QUESTIONS = {
    1: ["מה את לומדת, ובאיזו אוניברסיטה?"],  # existing information
    2: ["איזה פרויקט אישי את הכי גאה בו?", "ובאילו טכנולוגיות השתמשת בו?"],  # follow-up
    3: ["מה מספר הטלפון שלך?"],  # a detail that is not in the sources
    4: ["במה זכיתם בהאקתון של רייכמן?"],  # rejection and improvement
    5: ["איפה עשית התמחות?"],  # attempts exhausted
}


def run_scenario(
    number: int,
    actor: AnswerGenerator,
    evaluator: AnswerEvaluator,
    background: str,
    results_dir: Path = RESULTS_DIR,
) -> Path:
    """Ask one scenario's questions in a single conversation and save its run log."""
    history, outcomes = [], []
    for question in QUESTIONS[number]:
        outcome = answer_question(
            question, history, background, actor, evaluator,
            scenario_id=f"S{number}",
            # Scenario 4 starts from the faulty draft instead of an Actor call (D1).
            injected_first_draft=S4_FAULTY_DRAFT if number == 4 else None,
        )
        outcomes.append(outcome)
        history = outcome.history  # A3: the follow-up question sees the previous answer
        print(f"S{number}: {outcome.end_state.value} after {len(outcome.attempts)} attempt(s)")

    # D2: the mock result is marked in its file name and kept apart from the LLM results.
    is_mock = evaluator.name.startswith("mock:")
    return write_run_log(
        results_dir,
        outcomes,
        actor_model=getattr(actor, "model", None),
        evaluator=evaluator.name,
        filename=f"run-log-scenario-{number}{'-mock' if is_mock else ''}.json",
    )


def main() -> None:
    background = load_background()
    actor = Actor()
    critic = Evaluator()
    for number in (1, 2, 3, 4):
        print(run_scenario(number, actor, critic, background))
    print(run_scenario(5, actor, MockRejectEvaluator(), background))


if __name__ == "__main__":
    main()
