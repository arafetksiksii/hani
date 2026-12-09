"""Which model does which job. Change a route here, measure it with the evals, keep it if the score holds."""

import enum
from dataclasses import dataclass


class Purpose(enum.StrEnum):
    CHAT = "chat"
    EXTRACT_MEMORY = "extract_memory"
    GRADE_ANSWER = "grade_answer"
    GENERATE_QUIZ = "generate_quiz"


class ProviderName(enum.StrEnum):
    GROQ = "groq"
    GEMINI = "gemini"


@dataclass(frozen=True)
class Route:
    provider: ProviderName
    model: str
    temperature: float
    max_tokens: int
    # Reasoning models bill hidden thinking tokens; cheap, narrow jobs do not need much thinking.
    reasoning_effort: str | None = None


# Each purpose lists its candidates in order; the gateway falls over to the next one on failure.
ROUTES: dict[Purpose, tuple[Route, ...]] = {
    # The learner reads this, so it gets the strongest model and a little warmth.
    Purpose.CHAT: (
        Route(
            ProviderName.GROQ, "openai/gpt-oss-120b", 0.5, 1500, reasoning_effort="low"
        ),
        Route(ProviderName.GEMINI, "gemini-2.5-flash", 0.5, 1500),
    ),
    # Runs after every conversation, so it must be cheap; precision comes from the schema and evals.
    Purpose.EXTRACT_MEMORY: (
        Route(
            ProviderName.GROQ,
            "openai/gpt-oss-20b",
            0.0,
            # Medium reasoning spent all of 1500 on a rich first message and cut the JSON off.
            3000,
            reasoning_effort="medium",
        ),
        Route(ProviderName.GEMINI, "gemini-2.5-flash", 0.0, 1200),
    ),
    # A grade must not change between two runs on the same answer: temperature 0, strongest model.
    Purpose.GRADE_ANSWER: (
        Route(ProviderName.GROQ, "openai/gpt-oss-120b", 0.0, 600),
        Route(ProviderName.GEMINI, "gemini-2.5-flash", 0.0, 600),
    ),
    Purpose.GENERATE_QUIZ: (
        Route(ProviderName.GROQ, "openai/gpt-oss-120b", 0.7, 2500),
        Route(ProviderName.GEMINI, "gemini-2.5-flash", 0.7, 2500),
    ),
}
