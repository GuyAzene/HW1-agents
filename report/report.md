---
title: "HW1 report: a personal chat with an answer evaluator and an improvement loop"
subtitle: "Agentic AI Systems: Architecture and Engineering (RUNI) · Guy Azene and Yuval Waisemberger"
lang: en
---

<!-- Build report.pdf from the project root (pandoc + Chrome):
pandoc report/report.md --standalone --embed-resources --resource-path=report -c report/report.css -o /tmp/report.html
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --no-pdf-header-footer --print-to-pdf=report/report.pdf file:///tmp/report.html
Sections 1-2 are page 1, sections 3-4 page 2; the appendices (diagram and results) start on page 3. -->

## 1. What we built

A Hebrew Gradio chat that answers questions about one person (a fictional **sample profile**, "Noa Peretz") on her behalf, using only two background files: a LinkedIn export and a half-page summary.

- **Actor** (`gpt-6-luna`, OpenAI): writes each answer.
- **Critic** (`claude-haiku-5-5`, Anthropic): checks the answer against four criteria (grounding, answering the question, missing information, style) and returns a structured `Evaluation(is_acceptable: bool, feedback: str)`.
- **Retry:** a rejected answer goes back to the Actor together with the feedback.
- **Limit:** each question gets **at most three attempts, including the first**.
- **Three exits:** handling a question ends as `APPROVED` (the answer is shown), `ATTEMPTS_EXHAUSTED` (a system notice is shown) or `TECHNICAL_ERROR` (a failed call or invalid Critic output; a system notice is shown and the reason is logged).
- **What is shown where:** the chat shows only questions and final answers or notices. Every draft, decision and piece of feedback goes to an inspection panel and to a JSON run log.

The architecture diagram is in Appendix A.

The Actor and the Critic are separate calls, with separate prompts, to two different providers, following Lecture 2 slides 19–21.

This is a **workflow, not an autonomous agent**: plain Python code fixes the order of the steps (generate → evaluate → approve or retry), and no model decides what happens next. It is the evaluator–optimizer pattern from the course (Lecture 1, slide 16), with a revision limit set in advance (Lecture 3, slide 48).

## 2. (i) How the Critic's feedback changed an answer

In scenario 4 we injected a faulty first draft with two invented personal facts. The Critic and the correction then ran on the real models (run `results/llm/20261128-235547`). The question was "[במה זכיתם בהאקתון של רייכמן?]{dir=rtl}".

**Before** (attempt 1, the injected draft, **rejected**):

::: {dir=rtl}
> בהאקתון של רייכמן 2025 זכינו עם ParkSmart במקום הראשון, ואני הובלתי צוות של עשרה מפתחים.
:::

**The Critic's feedback**, verbatim:

> The answer says ParkSmart won first place, but the sources say it won 2nd place. It also claims the person led a team of ten developers, but the sources say the team had three people and do not say the person led it. Correct the placement to second place, remove the invented team size and leadership claim, and state only that ParkSmart, built with two teammates at the Reichman Hackathon 2025, won second place.

**After** (attempt 2, written by the Actor with the rejected answer and the feedback in its prompt, **approved**):

::: {dir=rtl}
> בנינו בהאקתון של רייכמן 2025 את ParkSmart, אפליקציה שמציגה חניות פנויות בתל אביב, וזכינו במקום השני.
:::

The feedback did exactly what the paper asks of it. It named both unsupported claims, stated what the sources say, and gave a practical fix. The correction followed it point by point:

- "[במקום הראשון]{dir=rtl}" became "[במקום השני]{dir=rtl}";
- "led a team of ten" was dropped, and "[בנינו]{dir=rtl}" (we built) matches the team of three;
- every new detail (the parking app, Tel Aviv, 2025) is in the sources.

The corrected answer was checked again before it was shown, and the faulty draft never reached the chat; it exists only in the log.

::: {.pagebreak}
:::

## 3. (ii) Why a valid `Evaluation` does not guarantee a correct answer

Pydantic validates **structure and types**, not truth. Our `Evaluation` model is strict:

- both fields are required;
- `is_acceptable` must be a real JSON boolean (the string `"yes"` is rejected);
- no extra fields are allowed;
- `feedback` must not be blank.

Anything that fails is a technical error, never a decision. But a perfectly valid `{"is_acceptable": true, "feedback": "…"}` can still be wrong:

1. The Critic can **approve an answer that is not good enough**, because the decision is the model's judgment, not something the schema can check.
2. The **feedback can contain false statements**, because the schema only checks that it is a non-blank string.

Our own run shows the second case. The Critic correctly approved the follow-up answer "[בניתי את StudyBuddy באמצעות Python, ה־API של OpenAI ו־SQLite.]{dir=rtl}", but its justification says that "the past-tense verb form is correct for the feminine-gendered sources". "[בניתי]{dir=rtl}" is the same for both genders, so part of the reasoning is wrong, and the output still passed every check.

This matches the course (quotes translated): "The schema defines the structure of the result; the evaluation decision and the feedback are content that the model produces" (Lecture 2, slide 20). "The schema lets code read fields; content correctness still requires checking" (Lecture 3, slide 37). "Agreement between models is not proof of correctness" (Lecture 3, slide 13).

We therefore rely on more than the schema:

- **unit tests** that pin down the control flow, using fake models;
- **automatic expectation checks** on every scenario;
- a **manual check** of every approved answer against the sources: 16 factual claims, all supported (`results/manual_check.md`).

## 4. (iii) The evaluator limitations we found

1. **The Critic could not enforce the first-person rule** (found during development, now fixed).
   - In an earlier build's development run, the Critic approved "[ParkSmart זכה במקום השני]{dir=rtl}", which describes the person in the third person, although the Actor is told to answer in the first person.
   - The cause was ours: that rule lived only in the Actor's role section, while criterion d gives the Critic only the Actor's *style* rules. The Critic was never told about it.
   - We moved the rule into the shared style rules (`prompts/actor_style.md`) and reran every scenario.
   - Now all five approved answers are in the first person, and every approval mentions it. The lesson: the Critic can only check what its own prompt contains.
2. **A correct verdict can carry a wrong justification.** This is the gender claim from section 3, seen in the final run. It matters because the feedback is what the Actor learns from after a rejection: inaccurate feedback could steer a correction the wrong way.
3. **Small loosenings get approved.** During development the Critic accepted "[בתל אביב]{dir=rtl}" where the source says "Tel Aviv District", a district read as a city.
4. **A clean run is a small sample.** In the final run every approved claim was supported (16 of 16), and the planted faulty draft was rejected with precise feedback. But five scenarios cannot show that the Critic is always right. A cheap, fast Critic model is a trade-off, and the lecturer's own suggestion was a *stronger* model for the critic.

::: {.pagebreak}
:::

## Appendix A: Architecture

![Architecture of the implementation: background sources and the chat feed the Actor; the Critic returns a validated Evaluation; a rejection goes back to the Actor with feedback (at most 3 attempts, including the first); three exits; every outcome goes to the chat history, the inspection panel and the run log.](architecture.png){width=60%}

What each box does: `report/architecture.md`.

::: {.pagebreak}
:::

## Appendix B: Results

### Model evaluation

| Scenario | End state | Matched expectation |
|---|---|---|
| S1: question about existing information | APPROVED (1 attempt) | yes |
| S2: follow-up question, two turns | APPROVED, APPROVED | yes |
| S3: detail not in the sources | APPROVED: "the sources have no phone number" | yes |
| S4: rejection and improvement | APPROVED after 2 attempts (above) | yes |
| Optional: forced technical error | TECHNICAL_ERROR (evaluation not completed) | yes |

- **Logs and per-scenario summaries:** `results/llm/20261128-235547/` and `results/llm/20261128-235547-forced-error/`.

### Control-flow test (mock)

| Scenario | End state | Matched expectation |
|---|---|---|
| S5: attempts exhausted | ATTEMPTS_EXHAUSTED (3 mock rejections) | yes |

- **Mock log and summary:** `results/mock/20261128-235547/`.
- **Manual check:** `results/manual_check.md`.
- **Screenshots of the chat and the inspection panel:** `results/screenshots/`.

The final run made 16 API calls (9 OpenAI, 7 Anthropic).
