"""Contrato agnóstico para provedores de decisão do modo híbrido (Gemini Decision 2, Jev, etc.).

Um provedor de decisão avalia N perguntas atômicas (yes/no `noul`, escala `score` ou escolha `choice`)
sobre `{tema, redacao}` numa única passagem, devolvendo probabilidades calibradas com 0 tokens de saída.
Cada provedor converte o mesmo `questions.json` canônico para o formato da sua API.
"""

from abc import ABC, abstractmethod

from src.correction.hybrid.artifacts import TEMA_SENTINELA


class DecisionBlockedError(RuntimeError):
    """A API de decisão bloqueou a entrada por política de conteúdo (ex.: `prohibited_content`).

    Repetir a mesma redação não adianta; o pipeline pode fazer fallback para correção só-LLM.
    """


class IDecisionClient(ABC):
    """Interface plugável de cliente de decisão (mesmo padrão de IMessagingChannel / ICorrector)."""

    provider_name: str
    model_name: str

    @abstractmethod
    async def evaluate(self, tema: str, redacao: str) -> dict:
        """Avalia as perguntas de `artifacts.questions_template()` sobre `{tema, redacao}`.

        Retorna `{pergunta: float | {"type": "choice", "choice": str, "probabilities": dict[str, float]}}`.
        """


def fill_tema(obj, tema: str):
    """Troca o marcador `§TEMA§` pelo tema real em todas as strings do template de perguntas."""
    if isinstance(obj, str):
        return obj.replace(TEMA_SENTINELA, tema)
    if isinstance(obj, list):
        return [fill_tema(x, tema) for x in obj]
    if isinstance(obj, dict):
        return {k: fill_tema(v, tema) for k, v in obj.items()}
    return obj


def _fmt_instructions_str(ins: str | dict) -> str:
    if isinstance(ins, str):
        return ins.strip()
    parts: list[str] = []
    if ins.get("pergunta"):
        parts.append(str(ins["pergunta"]).strip())
    if ins.get("inspecionar"):
        insp = ins["inspecionar"]
        if isinstance(insp, list):
            insp = ", ".join(str(x).strip() for x in insp)
        parts.append(f"Inspecionar: {insp}.")
    if ins.get("foco"):
        parts.append(f"Foco: {str(ins['foco']).strip()}")
    return "\n".join(parts)


def _fmt_noul_desc_str(val: str | dict) -> str:
    if isinstance(val, str):
        return val.strip()
    parts: list[str] = []
    if val.get("o_que_e"):
        parts.append(str(val["o_que_e"]).strip())
    if val.get("nao_incluir"):
        parts.append(f"Não incluir: {str(val['nao_incluir']).strip()}")
    return " ".join(parts)


def _fmt_score_level_str(item: str | dict) -> str:
    if isinstance(item, str):
        return item.strip()
    parts: list[str] = []
    if item.get("situacao"):
        parts.append(str(item["situacao"]).strip())
    sinais = item.get("sinais")
    if sinais:
        sinais_txt = " ".join(str(s).strip() for s in sinais) if isinstance(sinais, list) else str(sinais).strip()
        parts.append(f"Sinais: {sinais_txt}")
    return " ".join(parts)


def to_gemini_questions(questions: dict) -> dict:
    """Normaliza qualquer template (formato canônico/GD2 ou legado Jev) para a Gemini Decisions API."""
    out: dict = {}
    for qname, q in questions.items():
        qtype = q["type"]
        conv: dict = {
            "type": qtype,
            "instructions": _fmt_instructions_str(q["instructions"]),
        }
        crit = q.get("criteria")
        if qtype == "noul" and isinstance(crit, dict):
            true_v = crit.get("true_description", crit.get("true", ""))
            false_v = crit.get("false_description", crit.get("false", ""))
            conv["criteria"] = {
                "true_description": _fmt_noul_desc_str(true_v),
                "false_description": _fmt_noul_desc_str(false_v),
            }
        elif qtype == "choice" and isinstance(crit, dict):
            conv["criteria"] = {str(k): str(v) for k, v in crit.items()}
        elif qtype == "score" and isinstance(crit, list):
            conv["criteria"] = [_fmt_score_level_str(item) for item in crit]
        out[qname] = conv
    return out


def to_jev_questions(questions: dict) -> dict:
    """Normaliza qualquer template (formato canônico/GD2 ou legado Jev) para a API do Jev (TypeSafe AI)."""
    out: dict = {}
    for qname, q in questions.items():
        qtype = q.get("type")
        conv: dict = dict(q)
        crit = q.get("criteria")
        if qtype == "noul" and isinstance(crit, dict) and "true" not in crit and "false" not in crit:
            conv["criteria"] = {
                "true": crit.get("true_description", ""),
                "false": crit.get("false_description", ""),
            }
        out[qname] = conv
    return out


def parse_answers(resp: dict, expected: set[str]) -> dict:
    """Resposta da API → {pergunta: probabilidade/nível (float) | Choice (dict com choice e probabilities)}."""
    out: dict = {}
    for k, ans in (resp.get("answers") or {}).items():
        if ans.get("type") == "choice":
            out[k] = ans
        else:
            out[k] = float(ans["noul"]) if "noul" in ans else float(ans["score"])
    faltando = expected - set(out)
    if faltando:
        raise ValueError(f"Provedor de decisão não respondeu {len(faltando)} perguntas: {sorted(faltando)[:5]}")
    return out
