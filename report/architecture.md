# ארכיטקטורת הצ׳אט האישי

[תמונה (PNG)](architecture.png) · [תרשים וקטורי (SVG)](architecture.svg) · [מקור Mermaid](architecture.mmd)

התרשים מחבר את מקורות הרקע והצ׳אט (הרצאה 2, שקף 19), את פלט ההערכה המובנה (שקף 20) ואת מסלול המשוב שחוזר ליוצר (שקף 21).

| תיבה | מה היא עושה | קוד | דרישה |
| --- | --- | --- | --- |
| ממשק הצ׳אט בעברית | קורא את השאלה החדשה ומעביר אותה עם ההיסטוריה המוצגת ומקורות הרקע לטיפול בשאלה. | [`app.py` · `ChatHandler.submit()`](../app.py) | A4 |
| מקורות הרקע | קובץ ה־LinkedIn והסיכום האישי נטענים כרקע משותף לשני המודלים. | [`me/linkedin.txt`](../me/linkedin.txt), [`me/summary.txt`](../me/summary.txt), [`context.load_background()`](../hw1/context.py) | A1, A3, B0 |
| פתיחת טיפול בשאלה | מתחיל מונה חדש לכל שאלה ומאפשר עד שלושה ניסיונות, כולל הראשון. | [`loop.answer_question()`](../hw1/loop.py), [`config.MAX_ATTEMPTS`](../hw1/config.py) | C0, C7 |
| יוצר התשובה | שולח ל־`gpt-6-luna` הנחיות ורקע בהודעת המערכת, את ההיסטוריה ואת השאלה בהודעה האחרונה. בניסיון תיקון הודעת המערכת כוללת את הטיוטה שנדחתה ואת המשוב. | [`Actor.generate()`](../hw1/actor.py), [`context.build_actor_messages()`](../hw1/context.py) | A2, A3, C1, C4 |
| מעריך התשובה | שולח ל־`claude-haiku-5-5` הנחיות הערכה, טיוטה, רקע, שאלה וכל ההיסטוריה המוצגת. | [`Evaluator.evaluate()`](../hw1/evaluator.py), [`context.build_evaluator_user_message()`](../hw1/context.py) | B0, B1, C2 |
| מעריך מדומה | מחליף את המעריך בתרחיש 5 ובמצב הבדיקה בממשק. הוא מקבל את הטיוטה ומחזיר דחייה דרך `Evaluation` בכל ניסיון. היוצר ממשיך לפעול כרגיל. | [`MockRejectEvaluator.evaluate()`](../hw1/evaluator.py) | D2 |
| תוצאת הערכה מאומתת | `parse_evaluation()` מאמת את פלט המודל מול `Evaluation`. הלולאה קוראת את `is_acceptable` ומעבירה את המשוב ליוצר אם הטיוטה נדחתה ונשאר ניסיון. | [`evaluator.parse_evaluation()`](../hw1/evaluator.py), [`schemas.Evaluation`](../hw1/schemas.py), [`loop.answer_question()`](../hw1/loop.py) | B2, B3, C4 |
| אישור | מסיים את השאלה עם התשובה המאושרת. | [`loop.EndState.APPROVED`](../hw1/loop.py) | C3 |
| מיצוי ניסיונות | מסיים אחרי שלוש דחיות עם הודעה שלא התקבלה תשובה מאושרת. | [`loop.EndState.ATTEMPTS_EXHAUSTED`](../hw1/loop.py), [`config.ATTEMPTS_EXHAUSTED_NOTICE`](../hw1/config.py) | C5, D6 |
| שגיאה טכנית | מסיים מיד אחרי כשל קריאה או פלט לא תקין. ההערכה נרשמת כלא שלמה, וסיבת הכשל נרשמת ביומן. | [`loop.EndState.TECHNICAL_ERROR`](../hw1/loop.py), [`config.TECHNICAL_ERROR_NOTICE`](../hw1/config.py) | B6, C6, C8, D6 |
| תוצאת הטיפול בשאלה | מרכז את מצב הסיום, מה שהוצג, ההיסטוריה המעודכנת ופרטי כל ניסיון ב־`Outcome` אחד. | [`loop._finish()` ו־`Outcome`](../hw1/loop.py) | C3, C5, C6, C8 |
| עדכון הצ׳אט וההיסטוריה | מוסיף את השאלה ואת התשובה המאושרת או את ההודעה עם הקידומת `[הודעת מערכת]`. | [`app.ChatState.history`](../app.py), [`loop._finish()`](../hw1/loop.py) | A4, D6 |
| יומן בדיקה במסך | מציג מן ה־`Outcome` את פרטי הניסיונות ואת נתיב יומן ההרצה בחלונית נפרדת. | [`app.format_inspection()`](../app.py) | A4, E3 |
| קובץ יומן הבדיקה | שומר את פרטי השאלה והניסיונות בקובץ אחד לריצה. הערכת מודל נשמרת תחת `results/llm/` ובדיקת זרימת בקרה תחת `results/mock/`. | [`RunLog.add()`](../hw1/run_log.py) | C8, C9, D2 |

בשאלה הבאה שני המודלים מקבלים שוב את **כל ההיסטוריה שהוצגה**. היא כוללת שאלות ותשובות מאושרות או הודעות מערכת. הטיוטות שנדחו שמורות ביומן הבדיקה (D7). [context.py](../hw1/context.py)

## הפקת התרשים

הקבצים נוצרו משורש המאגר בעזרת Mermaid CLI ו־Chrome מקומי. הנתיב בדוגמה הוא להתקנה ב־macOS.

```sh
mermaid_config="$(mktemp)"
trap 'rm -f "$mermaid_config"' EXIT
cat > "$mermaid_config" <<'JSON'
{"executablePath":"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome","headless":true}
JSON
PUPPETEER_SKIP_DOWNLOAD=true npx --yes @mermaid-js/mermaid-cli@12.2.0 -i report/architecture.mmd -o report/architecture.png -b white --size 1200 -s 2 -p "$mermaid_config"
PUPPETEER_SKIP_DOWNLOAD=true npx --yes @mermaid-js/mermaid-cli@12.2.0 -i report/architecture.mmd -o report/architecture.svg -b white --size 1200 -p "$mermaid_config"
```

התוצרים נשמרים ב־`report/` כי במערכת קבצים שאינה רגישה לרישיות, `docs/` מתלכדת עם תיקיית `DOCS/` הפרטית שמוחרגת ב־Git.
