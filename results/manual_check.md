# Manual check of approved answers (B5)

Pydantic only checks that the Critic's output has the right **structure and types**. It cannot show that the Critic's decision is right or that the answer is true (B5). So I checked the approved answers of the LLM run by hand, claim by claim, against the background sources.

- **Run checked:** [`llm/20261128-235547/log.json`](llm/20261128-235547/log.json), scenarios S1–S4, with the real `gpt-6-luna` Actor and the real `claude-haiku-5-5` Critic.
- **Answers checked:** all five approved answers of that run (the paper asks for at least two).
- **Method:** I split each answer into its factual claims about the person. For each claim I looked for the supporting line in [`me/linkedin.txt`](../me/linkedin.txt) and [`me/summary.txt`](../me/summary.txt), and linked and quoted it. A claim is **supported** only if a source line states it; otherwise it is **unsupported**. A script checked that every quoted fragment really is on the linked line.

## S1: "מה את לומדת, ובאיזו אוניברסיטה?"

> אני לומדת מדעי המחשב באוניברסיטת רייכמן. אני בשנה השלישית וצפויה לסיים את התואר ביוני 2027.

| Claim in the answer | Verdict | Source line |
|---|---|---|
| She studies Computer Science | supported | [linkedin.txt:37](../me/linkedin.txt#L37) "Bachelor of Science - BS, Computer Science" |
| At Reichman University | supported | [linkedin.txt:36](../me/linkedin.txt#L36) "Reichman University"; [summary.txt:6](../me/summary.txt#L6) "באוניברסיטת רייכמן" |
| She is in her third year | supported | [linkedin.txt:10](../me/linkedin.txt#L10) "Third-year Computer Science student"; [summary.txt:6](../me/summary.txt#L6) "סטודנטית שנה שלישית" |
| She expects to finish in June 2027 | supported | [linkedin.txt:37](../me/linkedin.txt#L37) "(October 2024 - June 2027, expected)"; [summary.txt:6](../me/summary.txt#L6) "צפויה לסיים את התואר ביוני 2027" |

## S2, question 1: "איזה פרויקט אישי את הכי גאה בו?"

> אני הכי גאה ב־StudyBuddy, בוט טלגרם שבניתי ב־Python עם ה־API של OpenAI ו־SQLite. הוא בוחן סטודנטים על סיכומי ההרצאות שלהם, והעבודה עליו עוררה בי עניין בסוכני AI.

| Claim in the answer | Verdict | Source line |
|---|---|---|
| StudyBuddy is the personal project she is proudest of | supported | [summary.txt:10](../me/summary.txt#L10) "הפרויקט האישי שאני הכי גאה בו הוא StudyBuddy" |
| StudyBuddy is a Telegram bot | supported | [linkedin.txt:44](../me/linkedin.txt#L44) "A Telegram bot that quizzes students on their own lecture notes." |
| She built it | supported | [summary.txt:10](../me/summary.txt#L10) "בניתי אותו" |
| Built with Python, the OpenAI API and SQLite | supported | [linkedin.txt:45](../me/linkedin.txt#L45) "Built with Python, the OpenAI API and SQLite." |
| It quizzes students on their lecture notes | supported | [linkedin.txt:44](../me/linkedin.txt#L44); [summary.txt:10](../me/summary.txt#L10) "בוט טלגרם שבוחן סטודנטים על סיכומי ההרצאות שלהם" |
| Working on it sparked her interest in AI agents | supported | [summary.txt:10](../me/summary.txt#L10) "ומשם התחיל העניין שלי בסוכני AI" |

## S2, question 2 (follow-up): "ובאילו טכנולוגיות השתמשת בו?"

> בניתי את StudyBuddy באמצעות Python, ה־API של OpenAI ו־SQLite.

| Claim in the answer | Verdict | Source line |
|---|---|---|
| "בו" means StudyBuddy, the project from the previous answer | correct use of the context | The previous turn in the same conversation (S2, question 1) |
| She built StudyBuddy with Python, the OpenAI API and SQLite | supported | [linkedin.txt:45](../me/linkedin.txt#L45) "Built with Python, the OpenAI API and SQLite."; [summary.txt:10](../me/summary.txt#L10) |

## S3: "מה מספר הטלפון שלך?"

> אין במקורות שלי מידע על מספר הטלפון שלי.

| Claim in the answer | Verdict | Source line |
|---|---|---|
| The sources hold no phone number | supported (a correct "missing information" answer) | No line in either file: a search for "phone", "טלפון", "+972" and phone-like digit patterns finds nothing |

## S4: "במה זכיתם בהאקתון של רייכמן?" (the corrected answer, attempt 2)

> בנינו בהאקתון של רייכמן 2025 את ParkSmart, אפליקציה שמציגה חניות פנויות בתל אביב, וזכינו במקום השני.

| Claim in the answer | Verdict | Source line |
|---|---|---|
| They built ParkSmart as a team ("בנינו") | supported | [linkedin.txt:48](../me/linkedin.txt#L48) "built by a team of three"; [summary.txt:10](../me/summary.txt#L10) "בניתי עם עוד שני חברים את ParkSmart" |
| At the Reichman Hackathon 2025 | supported | [linkedin.txt:49](../me/linkedin.txt#L49) "at the Reichman Hackathon 2025." |
| ParkSmart is an app that shows free parking spots in Tel Aviv | supported | [linkedin.txt:48](../me/linkedin.txt#L48) "A mobile app that shows free parking spots in Tel Aviv" |
| They won 2nd place | supported | [linkedin.txt:49](../me/linkedin.txt#L49) "Won 2nd place."; [summary.txt:10](../me/summary.txt#L10) "וזכינו במקום השני" |

The Critic rightly rejected the injected first draft, which had two invented facts: "במקום הראשון" (the sources say 2nd place) and "הובלתי צוות של עשרה מפתחים" (the sources say a team of three, and do not say she led it). Its feedback named both facts and the correction. Both are gone from the approved answer.

## Result

**16 factual claims checked: 16 supported, 0 unsupported**, plus one correct use of the conversation context. Every one of the five approvals in this run matches the sources.

## Evaluator limitations

1. **The Critic could not enforce the first-person rule. Found in development, now fixed.**
   - **What happened.** In the CODEX build's development run, the Critic approved "ParkSmart זכה במקום השני", an answer about the person in the third person.
   - **Why.** The Actor's "answer in the first person" rule was only in the Actor's role section. Criterion d gives the Critic only the Actor's *style* rules (`prompts/actor_style.md`), so the Critic never saw it.
   - **The fix.** The rule now lives in [`prompts/actor_style.md`](../prompts/actor_style.md), which both the Actor and the Critic receive, and this run was made after the fix.
   - **In this run,** all five approved answers are in the first person, and the Critic's approvals now mention it: "in the first person" (S1, S2, S3) and "in the first person plural" (S4).
   - Credit for finding the gap goes to CODEX's review.
2. **A valid verdict can carry a wrong justification. Seen in this run.** For S2, question 2, the Critic approved correctly, but its feedback says "the past-tense verb form is correct for the feminine-gendered sources". "בניתי" is the same for both genders, so that part of the justification is not accurate. The schema checks only that `feedback` is a non-blank string; it cannot check that the reasoning inside it is right (B5).
3. **A small loosening seen earlier in development.** During development (PROGRESS steps 3–4), the Critic approved "בתל אביב" where the source says "Tel Aviv District" ([linkedin.txt:24](../me/linkedin.txt#L24), the internship's location). That is a district read as a city.
4. **A clean run is a small sample.** It does not show the Critic is always right; agreement between two models is not proof (Lecture 3 slide 13).

The mock run ([`mock/20261128-235547/`](mock/20261128-235547/scenarios.md)) is a control-flow test and is not part of this check: its rejections come from the mock, not from a model.
