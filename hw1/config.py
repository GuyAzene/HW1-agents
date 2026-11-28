"""One place for the project's constants: file paths, model names and call settings."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

# A1: the two background sources, a LinkedIn export and a half-page personal summary.
BACKGROUND_FILES = (
    PROJECT_ROOT / "me" / "linkedin.txt",
    PROJECT_ROOT / "me" / "summary.txt",
)

# A2, C4: the Actor's prompts live in prompts/ so they can be read and submitted (E1).
PROMPTS_DIR = PROJECT_ROOT / "prompts"
ACTOR_SYSTEM_PROMPT_FILE = PROMPTS_DIR / "actor_system.md"
ACTOR_RETRY_PROMPT_FILE = PROMPTS_DIR / "actor_retry.md"

# D2: the Actor is OpenAI's gpt-6-luna. It is a reasoning model that only accepts the
# default temperature (1), so no temperature is sent.
ACTOR_MODEL = "gpt-6-luna"

# C6: one failed call must end in one error state. The SDK would otherwise retry on its
# own (twice by default) and wait up to 10 minutes for an answer.
API_MAX_RETRIES = 0
API_TIMEOUT_SECONDS = 60
