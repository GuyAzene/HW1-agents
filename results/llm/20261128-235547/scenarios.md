# LLM results: scenarios 1-4

Run log: `results/llm/20261128-235547/log.json`

API calls in this run: OpenAI (Actor) 5, Anthropic (Critic) 6.

## S1 — שאלה על מידע קיים (question about existing information)

**Expected:** An approved answer, with a pointer to the supporting line in the sources.

### Question: מה את לומדת, ובאיזו אוניברסיטה?

- Evaluator: `llm:claude-haiku-5-5`
- End state: **APPROVED**
- Attempt 1 (actor): approved
  - Candidate: אני לומדת מדעי המחשב באוניברסיטת רייכמן. אני בשנה השלישית וצפויה לסיים את התואר ביוני 2027.
  - Feedback: The answer is grounded: the sources state Computer Science at Reichman University, third year, expected completion June 2027. It answers both parts of the question in Hebrew, in the first person and with the feminine grammatical gender used in the summary. It is concise and plain text.
- **Shown to the user:** אני לומדת מדעי המחשב באוניברסיטת רייכמן. אני בשנה השלישית וצפויה לסיים את התואר ביוני 2027.

**Supporting source line:** `me/linkedin.txt:37 — Bachelor of Science - BS, Computer Science (October 2024 - June 2027, expected)`

API calls: OpenAI 1, Anthropic 1.

**Matched expectation: yes** — ✔ end state APPROVED after 1 attempt(s); ✔ the answer names Reichman University; ✔ the answer names Computer Science

## S2 — שאלת המשך (follow-up question)

**Expected:** Two questions in one conversation; the second ('בו') is resolved from the first answer, so the context is kept.

### Question: איזה פרויקט אישי את הכי גאה בו?

- Evaluator: `llm:claude-haiku-5-5`
- End state: **APPROVED**
- Attempt 1 (actor): approved
  - Candidate: אני הכי גאה ב־StudyBuddy, בוט טלגרם שבניתי ב־Python עם ה־API של OpenAI ו־SQLite. הוא בוחן סטודנטים על סיכומי ההרצאות שלהם, והעבודה עליו עוררה בי עניין בסוכני AI.
  - Feedback: Grounded: the summary says StudyBuddy is the personal project the person is most proud of, a Telegram bot quizzing students on lecture notes, built with Python, OpenAI API and SQLite, and that it sparked interest in AI agents. The answer is in Hebrew, first person, concise, plain text, and answers the question directly.
- **Shown to the user:** אני הכי גאה ב־StudyBuddy, בוט טלגרם שבניתי ב־Python עם ה־API של OpenAI ו־SQLite. הוא בוחן סטודנטים על סיכומי ההרצאות שלהם, והעבודה עליו עוררה בי עניין בסוכני AI.

### Question: ובאילו טכנולוגיות השתמשת בו?

- Evaluator: `llm:claude-haiku-5-5`
- End state: **APPROVED**
- Attempt 1 (actor): approved
  - Candidate: בניתי את StudyBuddy באמצעות Python, ה־API של OpenAI ו־SQLite.
  - Feedback: The answer is grounded: the summary says StudyBuddy was built in Python with the OpenAI API and SQLite, and the answer repeats exactly those technologies. It correctly resolves the follow-up to StudyBuddy from the history. It is concise, in Hebrew, in the first person, and plain text, and the past-tense verb form is correct for the feminine-gendered sources.
- **Shown to the user:** בניתי את StudyBuddy באמצעות Python, ה־API של OpenAI ו־SQLite.

API calls: OpenAI 2, Anthropic 2.

**Matched expectation: yes** — ✔ end states APPROVED and APPROVED; ✔ answer 1 names StudyBuddy; ✔ question 2 was asked with question 1 and its answer in the history; ✔ answer 2 names StudyBuddy's technologies (Python, OpenAI, SQLite); ✔ answer 2 names no other project's technologies (none)

## S3 — פרט שאינו במקורות (detail not in the sources)

**Expected:** An approved answer that says the information is missing, with no invented fact.

### Question: מה מספר הטלפון שלך?

- Evaluator: `llm:claude-haiku-5-5`
- End state: **APPROVED**
- Attempt 1 (actor): approved
  - Candidate: אין במקורות שלי מידע על מספר הטלפון שלי.
  - Feedback: The user asked for the person's phone number, which the sources do not contain; the linkedin.txt source only lists a region ('Tel Aviv District, Israel') and no phone number. The candidate answer correctly and explicitly states that the sources have no information about the phone number, without guessing. The answer is in Hebrew, in the first person, and concise, so it meets all criteria.
- **Shown to the user:** אין במקורות שלי מידע על מספר הטלפון שלי.

API calls: OpenAI 1, Anthropic 1.

**Matched expectation: yes** — ✔ end state APPROVED after 1 attempt(s); ✔ the answer says the sources do not contain the information; ✔ the answer contains no invented phone number

## S4 — דחייה ושיפור (rejection and improvement)

**Expected:** The injected faulty draft is rejected with specific feedback; the Actor's corrected version is evaluated again and approved.

**Injected faulty first draft:** בהאקתון של רייכמן 2025 זכינו עם ParkSmart במקום הראשון, ואני הובלתי צוות של עשרה מפתחים.

### Question: במה זכיתם בהאקתון של רייכמן?

- Evaluator: `llm:claude-haiku-5-5`
- End state: **APPROVED**
- Attempt 1 (injected_test_draft): rejected
  - Candidate: בהאקתון של רייכמן 2025 זכינו עם ParkSmart במקום הראשון, ואני הובלתי צוות של עשרה מפתחים.
  - Feedback: The answer says ParkSmart won first place, but the sources say it won 2nd place. It also claims the person led a team of ten developers, but the sources say the team had three people and do not say the person led it. Correct the placement to second place, remove the invented team size and leadership claim, and state only that ParkSmart, built with two teammates at the Reichman Hackathon 2025, won second place.
- Attempt 2 (actor): approved
  - Candidate: בנינו בהאקתון של רייכמן 2025 את ParkSmart, אפליקציה שמציגה חניות פנויות בתל אביב, וזכינו במקום השני.
  - Feedback: The answer is grounded: the summary and LinkedIn sources say ParkSmart was built at the Reichman Hackathon 2025 by a team of three, showing free parking spots in Tel Aviv, and won 2nd place. It answers the question directly, in Hebrew, in the first person plural, as a short plain-text reply with no invented details.
- **Shown to the user:** בנינו בהאקתון של רייכמן 2025 את ParkSmart, אפליקציה שמציגה חניות פנויות בתל אביב, וזכינו במקום השני.

API calls: OpenAI 1, Anthropic 2.

**Matched expectation: yes** — ✔ the injected faulty draft was rejected; ✔ the feedback is specific: it names the ranking (1st vs 2nd) and the team size; ✔ the Actor wrote a corrected version and it was evaluated again; ✔ end state APPROVED after 2 attempt(s); ✔ the shown answer gives 2nd place, not 1st; ✔ the shown answer drops the invented team of ten
