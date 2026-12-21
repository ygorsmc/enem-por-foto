"""Cliente do Jev (TypeSafe AI, `POST /v1/systemone`) — alternativa plugável ao Gemini Decision 2.

Avalia as perguntas de `artifacts.questions_template()` sobre `{tema, redacao}` numa única chamada.
Preço (2026-11): US$ 0,042 / 1M tokens de entrada, saída gratuita.
"""

import httpx
import structlog
from tenacity import retry, retry_if_not_exception_type, stop_after_attempt, wait_exponential

from src import observability
from src.config import settings
from src.correction import pricing
from src.correction.hybrid.artifacts import questions_template
from src.correction.hybrid.decision_interfaces import (
    IDecisionClient,
    fill_tema,
    parse_answers,
    to_jev_questions,
)

logger = structlog.get_logger(__name__)

API_URL = "https://api.typesafe.ai/v1/systemone"
TIMEOUT_S = 60.0


class JevDecisionClient(IDecisionClient):
    provider_name = "jev"

    def __init__(self, model: str | None = None, api_key: str | None = None):
        self.model_name = model or settings.JEV_MODEL
        self._api_key = api_key

    def _key(self) -> str:
        key = self._api_key if self._api_key is not None else settings.JEV_API_KEY
        if not key:
            raise ValueError("JEV_API_KEY não configurada (necessária para DECISION_PROVIDER=jev).")
        return key

    @retry(
        retry=retry_if_not_exception_type(ValueError),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        stop=stop_after_attempt(3),
        reraise=True,
    )
    async def evaluate(self, tema: str, redacao: str) -> dict:
        key = self._key()
        questions = to_jev_questions(fill_tema(questions_template(), tema))
        payload = {
            "model": self.model_name,
            "state": {"tema": tema, "redacao": redacao},
            "questions": questions,
        }
        with observability.generation("decision", self.model_name, provider=self.provider_name, questions=len(questions)) as gen:
            async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
                r = await client.post(
                    API_URL,
                    json=payload,
                    headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
                )
                r.raise_for_status()
                resp = r.json()
            usage = resp.get("usage") or {}
            input_tokens = int(usage.get("input_tokens") or 0)
            output_tokens = int(usage.get("output_tokens") or 0)  # gratuitos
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
