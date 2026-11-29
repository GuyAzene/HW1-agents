"""One place for the project's constants: file paths, model names and call settings."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

# A1: the two background sources, a LinkedIn export and a half-page personal summary.
BACKGROUND_FILES = (
    PROJECT_ROOT / "background" / "linkedin.txt",
    PROJECT_ROOT / "background" / "summary.txt",
)

# A2, B1, C4: the prompts live in prompts/ so they can be read and submitted (E1).
PROMPTS_DIR = PROJECT_ROOT / "prompts"
ACTOR_SYSTEM_PROMPT_FILE = PROMPTS_DIR / "actor_system.md"
ACTOR_RETRY_PROMPT_FILE = PROMPTS_DIR / "actor_retry.md"
# B1d: the Actor's style rules, in one file that both the Actor's and the evaluator's
# system prompts include, so the evaluator checks exactly the rules the Actor was given.
ACTOR_STYLE_PROMPT_FILE = PROMPTS_DIR / "actor_style.md"
EVALUATOR_SYSTEM_PROMPT_FILE = PROMPTS_DIR / "evaluator_system.md"
EVALUATOR_USER_PROMPT_FILE = PROMPTS_DIR / "evaluator_user.md"

# D2: the Actor is OpenAI's gpt-6-luna. It is a reasoning model that only accepts the
# default temperature (1), so no temperature is sent.
ACTOR_MODEL = "gpt-6-luna"

# D2: the evaluator (Critic) is Anthropic's claude-haiku-5-5. The installed anthropic SDK
# has no temperature setting, so the model default is used here too.
EVALUATOR_MODEL = "claude-haiku-5-5"
# The Anthropic API requires an output cap. The JSON verdict is short, so 1024 tokens is
# plenty; a verdict cut off at the cap is a technical error, not a decision.
EVALUATOR_MAX_TOKENS = 1024

# C6: one failed call must end in one error state. The SDK would otherwise retry on its
# own (twice by default) and wait up to 10 minutes for an answer.
API_MAX_RETRIES = 0
API_TIMEOUT_SECONDS = 60

# C0: at most three generation attempts per question, including the first answer.
MAX_ATTEMPTS = 3

# D6: when a question ends without an approved answer, this notice is shown and stays in
# the displayed history, marked as a system notice (C5, B6, C6).
SYSTEM_NOTICE_PREFIX = "[הודעת מערכת]"
ATTEMPTS_EXHAUSTED_NOTICE = (
    f"{SYSTEM_NOTICE_PREFIX} לא התקבלה תשובה מאושרת במסגרת מגבלת הניסיונות."
)
TECHNICAL_ERROR_NOTICE = (
    f"{SYSTEM_NOTICE_PREFIX} אירעה שגיאה טכנית ולא ניתן היה להשלים את הטיפול בשאלה."
)

# C9: each run has its own folder and a single JSON log.
RUN_LOG_FILENAME = "run-log.json"

# Output of new runs, both git-ignored. The logs we submitted are a separate copy in
# results-and-report/run-logs/, so running the code never changes them.
RESULTS_DIR = PROJECT_ROOT / "results"  # scripts/run_scenarios.py: one log per scenario
CHAT_LOGS_DIR = PROJECT_ROOT / "chat-logs"  # app.py: one folder per chat
GRADIO_PORT = 7861
