import json
import logging
from typing import Optional, Type, TypeVar

from pydantic import BaseModel

from app.core.config import get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


def is_llm_available() -> bool:
    return get_settings().llm_configured


def call_llm_structured(
    system_prompt: str,
    user_prompt: str,
    response_model: Type[T],
    max_retries: int = 2,
) -> Optional[T]:
    """
    Invoke LiteLLM with the configured provider/model and validate response against a Pydantic model.
    Returns None when no LLM API key is configured or if provider calls fail, so callers can
    explicitly switch to transparent deterministic analysis mode.
    """
    settings = get_settings()
    if not settings.llm_configured:
        return None

    try:
        import litellm
    except Exception as exc:
        logger.warning("LiteLLM not available: %s", exc)
        return None

    schema_json = json.dumps(response_model.model_json_schema(), indent=2)
    full_system = (
        f"{system_prompt}\n\n"
        "IMPORTANT RULES:\n"
        "- Never invent or recalculate financial metrics. Cite only the verified numbers provided.\n"
        "- Respond strictly with valid JSON matching the schema below.\n"
        f"Schema:\n{schema_json}"
    )

    for attempt in range(max_retries + 1):
        try:
            resp = litellm.completion(
                model=settings.LLM_MODEL,
                messages=[
                    {"role": "system", "content": full_system},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=settings.LLM_TEMPERATURE,
                max_tokens=settings.LLM_MAX_TOKENS,
                response_format={"type": "json_object"},
            )
            content = resp.choices[0].message.content or ""
            # Strip markdown code fences if present
            cleaned = content.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[-1]
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]
            return response_model.model_validate_json(cleaned.strip())
        except Exception as exc:
            logger.warning("LLM structured call attempt %d failed: %s", attempt + 1, exc)
    return None


def call_llm_text(system_prompt: str, user_prompt: str) -> Optional[str]:
    settings = get_settings()
    if not settings.llm_configured:
        return None
    try:
        import litellm
        resp = litellm.completion(
            model=settings.LLM_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=settings.LLM_TEMPERATURE,
            max_tokens=settings.LLM_MAX_TOKENS,
        )
        return resp.choices[0].message.content
    except Exception as exc:
        logger.warning("LLM text call failed: %s", exc)
        return None
