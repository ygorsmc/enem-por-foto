"""Coleta as respostas do provedor de decisão para o notebook e monta `data/essaybr_decisao.csv.gz`.

Suporta os dois provedores plugáveis do bot (`--provedor`):
  - `gemini_decision_2` (padrão): Google Decisions API (`GOOGLE_API_KEY` ou `GEMINI_API_KEY`),
    33 perguntas (~5,5 mil tokens/redação → ~US$ 3,55 no corpus inteiro; 100% determinístico).
  - `jev`: TypeSafe AI (`JEV_API_KEY`), mesmas 33 perguntas (~5,5 mil tokens/redação → ~US$ 1,50 no corpus).

As respostas brutas ficam em `data/decisao_respostas/<provedor>/<id>.json`, uma por redação: se a coleta
parar, rode de novo e ela continua de onde parou. Com todas coletadas, o script junta as 38 colunas `dec_*`
ao CSV público `data/essaybr.csv.gz` na ordem que o notebook e o modelo do bot usam.

Uso (na raiz do repositório, com as dependências de `notebooks/requirements.txt`):
    export GOOGLE_API_KEY=...
    python notebooks/coletar_decisoes.py --limite 5                      # teste com 5 redações (~US$ 0,003)
    python notebooks/coletar_decisoes.py                                 # corpus inteiro no Gemini Decision 2
    python notebooks/coletar_decisoes.py --provedor jev                  # alternativa: Jev (usa JEV_API_KEY)
"""

import argparse
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx
import pandas as pd

NB = Path(__file__).resolve().parent
sys.path.insert(0, str(NB.parent))

from src.correction.hybrid.decision_interfaces import (  # noqa: E402
    fill_tema,
    parse_answers,
    to_gemini_questions,
    to_jev_questions,
)
from src.correction.hybrid.features import decision_features  # noqa: E402
from src.correction.pricing import GEMINI_DECISION_2_USD_PER_M_INPUT, JEV_USD_PER_M_INPUT  # noqa: E402

PERGUNTAS = NB / "perguntas_decisao.json"
CORPUS = NB / "data" / "essaybr.csv.gz"
RESPOSTAS_BASE = NB / "data" / "decisao_respostas"
SAIDA = NB / "data" / "essaybr_decisao.csv.gz"

PROVIDERS = {
    "gemini_decision_2": {
        "url": "https://generativelanguage.googleapis.com/v1beta/decisions",
        "model": "gemini-decision-2",
        "env_vars": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        "usd_per_m": GEMINI_DECISION_2_USD_PER_M_INPUT,
    },
    "jev": {
        "url": "https://api.typesafe.ai/v1/systemone",
        "model": "jev-1.14.0",
        "env_vars": ("JEV_API_KEY",),
        "usd_per_m": JEV_USD_PER_M_INPUT,
    },
}


class ChaveRecusada(Exception):
    pass


class EntradaBloqueada(Exception):
    pass


def rel(p: Path) -> str:
    return str(p.relative_to(NB.parent)) if p.is_relative_to(NB.parent) else str(p)


def build_request(provider: str, model: str, cfg: dict, tema: str, redacao: str, chave: str) -> tuple[str, dict, dict]:
    filled = fill_tema(cfg["perguntas"], tema)
    if provider == "jev":
        payload = {
            "model": model,
            "state": {"tema": tema, "redacao": redacao},
            "questions": to_jev_questions(filled),
        }
        headers = {"Authorization": f"Bearer {chave}", "Accept": "application/json"}
    else:
        payload = {
            "model": model,
            "input": json.dumps({"tema": tema, "redacao": redacao}, ensure_ascii=False),
            "questions": to_gemini_questions(filled),
        }
        headers = {"x-goog-api-key": chave, "Content-Type": "application/json"}
    return PROVIDERS[provider]["url"], payload, headers


def coletar_uma(
    client: httpx.Client,
    provider: str,
    model: str,
    chave: str,
    cfg: dict,
    resp_dir: Path,
    eid: str,
    tema: str,
    redacao: str,
) -> int:
    url, payload, headers = build_request(provider, model, cfg, tema, redacao, chave)
    esperadas = set(cfg["perguntas"])
    resp = None
    for tentativa in range(4):
        try:
            r = client.post(url, json=payload, headers=headers)
            if r.status_code in (401, 403):
                raise ChaveRecusada(f"a API recusou a chave (HTTP {r.status_code})")
            if r.status_code == 400 and "prohibited_content" in r.text:
                raise EntradaBloqueada("prohibited_content")
            if r.status_code == 429 or r.status_code >= 500:
                if tentativa == 3:
                    r.raise_for_status()
                time.sleep(min(30.0, 2.0 * (2**tentativa)))
                continue
            r.raise_for_status()
            resp = r.json()
            parse_answers(resp, esperadas)
            break
        except (ChaveRecusada, EntradaBloqueada):
            raise
        except Exception:
            if tentativa == 3:
                raise
            time.sleep(2 * (tentativa + 1))
    usage = resp.get("usage") or {}
    tokens = int(usage.get("total_input_tokens") or usage.get("input_tokens") or 0)
    tmp = resp_dir / f"{eid}.json.tmp"
    tmp.write_text(
        json.dumps({"id": eid, "provider": provider, "model": model, "input_tokens": tokens, "response": resp}, ensure_ascii=False),
        encoding="utf-8",
    )
    tmp.replace(resp_dir / f"{eid}.json")
    return tokens


def coletar(df: pd.DataFrame, provider: str, model: str, cfg: dict, chave: str, resp_dir: Path, paralelo: int) -> None:
    feitas, tokens, bloqueadas, erros = 0, 0, 0, []
    rate = PROVIDERS[provider]["usd_per_m"]
    with httpx.Client(timeout=90.0) as client, ThreadPoolExecutor(paralelo) as ex:
        futuros = {
            ex.submit(coletar_uma, client, provider, model, chave, cfg, resp_dir, r.id, r.tema, r.redacao): r.id
            for r in df.itertuples()
        }
        for f in as_completed(futuros):
            try:
                tokens += f.result()
                feitas += 1
            except ChaveRecusada as e:
                for g in futuros:
                    g.cancel()
                raise SystemExit(f"Parei: {e}. Confira a chave da API.") from None
            except EntradaBloqueada:
                bloqueadas += 1
            except Exception as e:
                erros.append(futuros[f])
                print(f"  erro em {futuros[f]}: {type(e).__name__}: {e}", flush=True)
            if feitas and (feitas % 100 == 0 or feitas == len(futuros) - bloqueadas):
                print(f"  {feitas}/{len(futuros)} · US$ {tokens * rate / 1e6:.3f}", flush=True)
    print(
        f"Coleta ({provider}): {feitas} respostas, {tokens:,} tokens, US$ {tokens * rate / 1e6:.3f}"
        + (f" ({bloqueadas} bloqueadas por política de conteúdo)" if bloqueadas else "")
        + (f". {len(erros)} com erro: rode de novo para tentar só essas." if erros else "."),
        flush=True,
    )


def montar(df: pd.DataFrame, cfg: dict, resp_dir: Path) -> None:
    esperadas = set(cfg["perguntas"])
    colunas = cfg["colunas"]
    linhas, ids_ok = [], []
    for eid in df["id"]:
        p = resp_dir / f"{eid}.json"
        if not p.exists():
            continue
        resp = json.loads(p.read_text(encoding="utf-8"))["response"]
        dv = decision_features(parse_answers(resp, esperadas), prefix="dec")
        linhas.append([dv.get(c, math.nan) for c in colunas])
        ids_ok.append(eid)
    base = df[df["id"].isin(ids_ok)].set_index("id").loc[ids_ok].reset_index()
    dec = pd.DataFrame(linhas, columns=colunas)
    vazias = int(dec.isna().sum().sum())
    pd.concat([base, dec], axis=1).to_csv(SAIDA, index=False, compression={"method": "gzip", "mtime": 0})
    print(
        f"Pronto: {rel(SAIDA)} ({len(base)} redações, {len(colunas)} colunas de decisão"
        + (f", {vazias} valores faltando" if vazias else "")
        + "). Agora rode o notebook."
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Coleta respostas do provedor de decisão para o notebook.")
    ap.add_argument("--provedor", choices=list(PROVIDERS), default="gemini_decision_2")
    ap.add_argument("--modelo", help="sobrescreve o modelo padrão do provedor")
    ap.add_argument("--limite", type=int, help="coleta só as N primeiras redações (teste); não monta o CSV")
    ap.add_argument("--paralelo", type=int, default=6, help="chamadas simultâneas (padrão: 6)")
    ap.add_argument("--sim", action="store_true", help="não pede confirmação do custo")
    args = ap.parse_args()

    cfg = json.loads(PERGUNTAS.read_text(encoding="utf-8"))
    model = args.modelo or PROVIDERS[args.provedor]["model"]
    resp_dir = RESPOSTAS_BASE / args.provedor
    resp_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(CORPUS)
    if args.limite:
        df = df.head(args.limite)
    falta = df[[not (resp_dir / f"{i}.json").exists() for i in df["id"]]]

    if len(falta):
        chave = next((os.environ.get(v, "").strip() for v in PROVIDERS[args.provedor]["env_vars"] if os.environ.get(v, "").strip()), "")
        if not chave:
            nomes = " ou ".join(PROVIDERS[args.provedor]["env_vars"])
            raise SystemExit(f"Defina {nomes} com a chave da API para --provedor {args.provedor}.")
        chars = sum(
            len(json.dumps(build_request(args.provedor, model, cfg, t, r, "x")[1], ensure_ascii=False))
            for t, r in zip(falta["tema"], falta["redacao"])
        )
        est = chars / 3.5 * PROVIDERS[args.provedor]["usd_per_m"] / 1e6
        print(f"{len(falta)} de {len(df)} redações sem resposta · {args.provedor} ({model}) · custo estimado US$ {est:.3f}")
        if not args.sim and input("Continuar? [s/N] ").strip().lower() not in ("s", "sim"):
            return
        coletar(falta, args.provedor, model, cfg, chave, resp_dir, args.paralelo)

    if args.limite:
        print(f"Teste ok: respostas em {rel(resp_dir)}. Rode sem --limite para o corpus inteiro.")
        return
    montar(df, cfg, resp_dir)


if __name__ == "__main__":
    main()
