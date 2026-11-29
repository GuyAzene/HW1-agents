"""Builds everything the two models receive: prompts, background, history and question.

This mirrors the course twin's context.py (L02 s17), which loads the static
background and builds the system prompt. Lecture 2 slide 19 splits the Actor's
context the same way: the system prompt holds the instructions and the background,
the user prompt holds the question, and the conversation history is sent with them.
Lecture 2 slide 20 splits the evaluator's into a System Evaluator and a User Evaluator.
"""

import json

from personal_chat.config import (
    ACTOR_RETRY_PROMPT_FILE,
    ACTOR_STYLE_PROMPT_FILE,
    ACTOR_SYSTEM_PROMPT_FILE,
    BACKGROUND_FILES,
    EVALUATOR_SYSTEM_PROMPT_FILE,
    EVALUATOR_USER_PROMPT_FILE,
    PROJECT_ROOT,
)

# One chat message as the OpenAI API expects it: {"role": ..., "content": ...}.
Message = dict[str, str]


def load_background() -> str:
    """Read the background sources into one text block, one tagged section per file.

    Each section carries its file name, so a checker can point to where a fact
    comes from (scenario 1). The same block can be given to the evaluator (B0).
    """
    sections = []
    for path in BACKGROUND_FILES:
        name = path.relative_to(PROJECT_ROOT).as_posix()
        text = path.read_text(encoding="utf-8").strip()
        sections.append(f'<source file="{name}">\n{text}\n</source>')
    return "\n\n".join(sections)


def build_actor_system_prompt(
    background: str,
    rejected: str | None = None,
    feedback: str | None = None,
) -> str:
    """Return the Actor's instructions followed by the background sources (A2, A3).

    On a retry, a block with the rejected answer and the critic's feedback is added
    at the end (C4). It goes in the system prompt rather than in a user message,
    because the feedback comes from the system, not from the user.
    """
    if (rejected is None) != (feedback is None):
        # C7: a correction only counts if the Actor gets both the answer and the feedback.
        raise ValueError("A retry needs both the rejected answer and the feedback.")

    template = ACTOR_SYSTEM_PROMPT_FILE.read_text(encoding="utf-8").strip()
    instructions = template.format(answer_style=load_answer_style())
    prompt = f"{instructions}\n\n# Background sources\n\n{background}"

    if rejected is not None:
        retry_template = ACTOR_RETRY_PROMPT_FILE.read_text(encoding="utf-8").strip()
        retry_block = retry_template.format(rejected_answer=rejected, feedback=feedback)
        prompt = f"{prompt}\n\n{retry_block}"
    return prompt


def build_actor_messages(
    question: str,
    history: list[Message],
    background: str,
    rejected: str | None = None,
    feedback: str | None = None,
) -> list[Message]:
    """Return the full message list for one Actor call.

    A3: every call carries the background (in the system prompt), the current
    conversation history, and the user's question as the last message. The history
    is what lets a follow-up such as "ומה עשית שם?" refer to the previous answer.
    """
    system_prompt = build_actor_system_prompt(background, rejected, feedback)
    messages = [{"role": "system", "content": system_prompt}]
    # Copy only role and content, so nothing else from the UI's history reaches the API.
    messages += [{"role": turn["role"], "content": turn["content"]} for turn in history]
    messages.append({"role": "user", "content": question})
    return messages


def load_answer_style() -> str:
    """Return the Actor's style rules (prompts/actor_style.md).

    B1d: the evaluator checks the answer against "the style instructions set for the
    Actor". Both system prompts include this one file, so the rules cannot drift apart.
    """
    return ACTOR_STYLE_PROMPT_FILE.read_text(encoding="utf-8").strip()


def build_evaluator_system_prompt() -> str:
    """Return the System Evaluator: the role, criteria a-d, feedback and output rules (B1)."""
    template = EVALUATOR_SYSTEM_PROMPT_FILE.read_text(encoding="utf-8").strip()
    return template.format(answer_style=load_answer_style())


def build_evaluator_user_message(
    question: str,
    answer: str,
    background: str,
    history: list[Message],
) -> str:
    """Return the User Evaluator: everything needed to judge one candidate answer (B0, B1).

    B0: the question, the candidate answer, the background and the history. The
    background is needed to check whether the answer's claims are supported.
    D7: the history is the full displayed history, not the last few turns.

    The background is our own static text, so it stays as readable tagged lines. The
    parts that come from the user or the Actor go in as one JSON object instead: a text
    that contains something like "</candidate_answer>" then stays inside its JSON string
    and cannot fake the end of a block. JSON also keeps every text exactly as it was.
    """
    dialogue = {
        "conversation_history": [
            {"role": turn["role"], "content": turn["content"]} for turn in history
        ],
        "user_question": question,
        "candidate_answer": answer,
    }
    template = EVALUATOR_USER_PROMPT_FILE.read_text(encoding="utf-8").strip()
    return template.format(
        background=background,
        dialogue_json=json.dumps(dialogue, ensure_ascii=False, indent=2),
    )
