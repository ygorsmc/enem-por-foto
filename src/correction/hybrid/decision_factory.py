"""Factory de provedores de decisão do modo híbrido (troca via DECISION_PROVIDER).

Mesmo padrão de `src/channels/factory.py` e `src/correction/factory.py`: nenhum código de negócio
precisa saber se quem responde as perguntas é o Gemini Decision 2, o Jev ou outro provedor futuro.
"""

from src.config import settings
from src.correction.hybrid.decision_interfaces import IDecisionClient
from src.correction.hybrid.decision_providers.gemini_decision import GeminiDecisionClient
from src.correction.hybrid.decision_providers.jev import JevDecisionClient

_PROVIDERS: dict[str, type[IDecisionClient]] = {
    "gemini_decision_2": GeminiDecisionClient,
    "gd2": GeminiDecisionClient,
    "jev": JevDecisionClient,
}


def get_decision_client(provider: str | None = None) -> IDecisionClient:
    name = (provider or settings.DECISION_PROVIDER).strip().lower()
    cls = _PROVIDERS.get(name)
    if cls is None:
        raise ValueError(
            f"DECISION_PROVIDER inválido: {name!r}. Use um de: gemini_decision_2, jev."
        )
    return cls()
