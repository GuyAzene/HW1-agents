"""The Evaluation model: the contract between the evaluator and the loop (B2, B3).

Lecture 2 slide 20 defines the same model. Validation checks only structure and
types; it cannot tell whether the evaluator's decision is right (B5).
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class Evaluation(BaseModel):
    """The evaluator's verdict on one candidate answer."""

    # strict=True: Pydantic's default "lax" mode would turn the string "yes" or the
    # number 1 into True. That would be close to deciding from free text (B3), so only
    # a real JSON true/false is accepted. extra="forbid": exactly these two fields.
    model_config = ConfigDict(strict=True, extra="forbid")

    is_acceptable: bool = Field(description="Whether the answer meets all the criteria.")
    # Blank feedback (empty or only spaces) is invalid: the Actor needs a real reason to
    # correct a rejected answer (B4, C4).
    feedback: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(
        description=(
            "A short justification. On rejection: the specific problem and a practical "
            "instruction for fixing it."
        ),
    )
