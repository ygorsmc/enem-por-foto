"""Compatibilidade retroativa para imports antigos de `src.correction.hybrid.jev`.

O cliente plugável vive em `decision_factory.py` + `decision_providers/` (`gemini_decision_2` e `jev`).
Este módulo mantém `build_questions`, `parse_answers` e `ask_jev` para scripts/testes legados.
"""

from src.correction.hybrid.artifacts import questions_template
from src.correction.hybrid.decision_interfaces import fill_tema, parse_answers, to_jev_questions
from src.correction.hybrid.decision_providers.jev import API_URL, TIMEOUT_S, JevDecisionClient


def build_questions(tema: str) -> dict:
    return to_jev_questions(fill_tema(questions_template(), tema))


async def ask_jev(tema: str, redacao: str) -> dict:
    return await JevDecisionClient().evaluate(tema, redacao)


__all__ = ["API_URL", "TIMEOUT_S", "JevDecisionClient", "ask_jev", "build_questions", "parse_answers"]
