"""Cliente do Gemini Decision 2 (Google Decisions API, `POST /v1beta/decisions`).

Avalia todas as perguntas do artefato `questions.json` (33 no conjunto enxuto de produção) sobre
`json.dumps({"tema": tema, "redacao": redacao})` numa única passagem, com 0 tokens de saída.
Preço (Paid Tier, 2026-12): US$ 0,10 / 1M tokens de entrada (~5,5 mil tokens com 33 perguntas ≈ US$ 0,00055).
"""

import json

import httpx
import structlog
from tenacity import retry, retry_if_not_exception_type, stop_after_attempt, wait_exponential

from src import observability
from src.config import settings
from src.correction import pricing
from src.correction.hybrid.artifacts import questions_template
from src.correction.hybrid.decision_interfaces import (
    DecisionBlockedError,
    IDecisionClient,
    fill_tema,
    parse_answers,
    to_gemini_questions,
)

logger = structlog.get_logger(__name__)

API_URL = "https://generativelanguage.googleapis.com/v1beta/decisions"
TIMEOUT_S = 60.0


class GeminiDecisionClient(IDecisionClient):
    provider_name = "gemini_decision_2"

    def __init__(self, model: str | None = None, api_key: str | None = None):
        self.model_name = model or settings.DECISION_MODEL
        self._api_key = api_key

    def _key(self) -> str:
        key = self._api_key if self._api_key is not None else settings.GOOGLE_API_KEY
        if not key:
            raise ValueError("GOOGLE_API_KEY não configurada (necessária para DECISION_PROVIDER=gemini_decision_2).")
        return key

    @retry(
        retry=retry_if_not_exception_type((DecisionBlockedError, ValueError)),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        stop=stop_after_attempt(3),
        reraise=True,
    )
    async def evaluate(self, tema: str, redacao: str) -> dict:
        key = self._key()
        questions = to_gemini_questions(fill_tema(questions_template(), tema))
        payload = {
            "model": self.model_name,
            "input": json.dumps({"tema": tema, "redacao": redacao}, ensure_ascii=False),
            "questions": questions,
        }
        with observability.generation("decision", self.model_name, provider=self.provider_name, questions=len(questions)) as gen:
            async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
                r = await client.post(
                    API_URL,
                    json=payload,
                    headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                )
                if r.status_code == 400 and "prohibited_content" in r.text:
                    logger.warning("decision_input_blocked", provider=self.provider_name, model=self.model_name)
                    raise DecisionBlockedError("Entrada bloqueada por política de conteúdo na Decisions API.")
                r.raise_for_status()
                resp = r.json()
            usage = resp.get("usage") or {}
            input_tokens = int(usage.get("total_input_tokens") or usage.get("input_tokens") or 0)
            output_tokens = int(usage.get("total_output_tokens") or 0)
            cost = pricing.decision_cost(self.provider_name, input_tokens)
            gen.update(
                usage_details={"input": input_tokens, "output": output_tokens, "total": input_tokens + output_tokens},
                cost_details=cost,
            )
        logger.info(
            "decision_answered",
            provider=self.provider_name,
            model=self.model_name,
            questions=len(questions),
            input_tokens=input_tokens,
            cost_usd=round(cost["total"], 6),
        )
        return parse_answers(resp, set(questions))
