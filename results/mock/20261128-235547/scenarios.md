# Scenario 5 — control-flow test (mock). NOT an LLM evaluation result.

Run log: `results/mock/20261128-235547/log.json`

API calls in this run: OpenAI (Actor) 3, Anthropic (Critic) 0.

## S5 — מיצוי הניסיונות (attempts exhausted) — control-flow test (mock)

**Expected:** Three rejected attempts, a stop after the third, and the exhausted notice.

### Question: איפה עשית התמחות?

- Evaluator: `mock:always-reject`
- End state: **ATTEMPTS_EXHAUSTED**
- Attempt 1 (actor): rejected
  - Candidate: עשיתי התמחות בת שלושה חודשים כמפתחת Backend בחברת Lumen Data, בתל אביב, בקיץ 2025.
  - Feedback: MOCK: rejection for control-flow test
- Attempt 2 (actor): rejected
  - Candidate: עשיתי התמחות בחברת Lumen Data, במחוז תל אביב, בקיץ 2025.
  - Feedback: MOCK: rejection for control-flow test
- Attempt 3 (actor): rejected
  - Candidate: עשיתי התמחות בחברת Lumen Data, במחוז תל אביב.
  - Feedback: MOCK: rejection for control-flow test
- **Shown to the user:** [הודעת מערכת] לא התקבלה תשובה מאושרת במסגרת מגבלת הניסיונות.

API calls: OpenAI 3, Anthropic 0.

**Matched expectation: yes** — ✔ end state ATTEMPTS_EXHAUSTED; ✔ 3 attempts, all rejected; ✔ the Actor wrote every attempt; ✔ the exhausted notice was shown; ✔ evaluator labelled mock:always-reject
