# Corretor ENEM 📝

<p><a href="https://github.com/ygorsmc/enem-por-foto/actions/workflows/ci.yml"><img src="https://github.com/ygorsmc/enem-por-foto/actions/workflows/ci.yml/badge.svg" alt="CI"></a> <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a></p>

Bot multicanal (**WhatsApp + Telegram**) que corrige redações do ENEM a partir de uma **foto do manuscrito**: o aluno informa o tema, cola os textos motivadores (se tiver) e manda a foto (ou digita o texto) — e recebe de volta a nota estimada (0 a 1000) por competência, dada por um modelo de machine learning ou pela IA generativa (útil para comparação), com feedback pedagógico citando trechos exatos do próprio texto.

## Teste o bot

Ele está no ar no Telegram: **[@asn_corretor_bot](https://t.me/asn_corretor_bot)**. Mande `/start`, aceite o termo e siga os passos: tema, textos motivadores (opcional) e a foto da redação. Sem uma foto boa, dá para digitar ou colar o texto.

- **Limites por conta:** 10 correções e 30 fotos por dia (3 fotos para cada correção). O contador zera à meia-noite UTC (21h em Brasília).
- **A primeira mensagem pode levar ~45 s:** o bot desliga depois de 10 minutos sem uso e precisa acordar. Depois responde na hora, e cada correção leva cerca de 1 minuto.
- **A letra é o principal limite:** em caligrafia pouco legível, a leitura da foto erra muitas palavras, e você precisa corrigir o texto à mão antes da nota (ver [O limite prático: a caligrafia](#o-limite-prático-a-caligrafia)). Nesse caso, digitar ou colar o texto pode dar menos trabalho.
- **Você escolhe quem dá a nota:** o **modelo treinado** (machine learning, aprendeu com milhares de redações corrigidas — [modo híbrido](#modo-híbrido-experimental)), que é o recomendado por chegar mais perto da nota real ([comparação](#híbrido--só-llm)), ou a **IA generativa** sozinha. Nos dois, o comentário é escrito por IA. Dá para mandar a mesma redação duas vezes e comparar: o modelo treinado repete exatamente a mesma nota, enquanto a IA varia mais.
- **Para onde vai a redação:** o Mistral (França) lê a foto, o Google Gemini Decision 2 (EUA — ou o Jev / TypeSafe AI, EUA, se configurado como alternativa) analisa o texto quando a nota é pelo modelo treinado e o DeepSeek (China) escreve o comentário. A foto é descartada logo após a leitura e nada fica guardado depois da correção; esses serviços podem manter cópias conforme as regras de cada um.
- A nota é uma **estimativa**: no ENEM oficial, a redação é avaliada por dois corretores humanos.


## Como funciona

O projeto é um **workflow**, não um agente: o código define a ordem das etapas, e cada modelo (OCR, modelo de decisão, modelo de ML e LLM) faz uma tarefa fixa num ponto fixo. Nenhum modelo decide qual é o próximo passo.

```
              WhatsApp / Telegram
                       │  mensagem do aluno (texto, botão ou foto)
                       ▼
 ┌───────────────────────────────────────────┐
 │ 1. Webhook (FastAPI)                      │  valida a assinatura e responde 200 na hora
 └─────────────────────┬─────────────────────┘
                       │  despacha o trabalho (task em memória ou fila do Azure)
                       ▼
 ┌───────────────────────────────────────────┐     ┌────────────────────────────┐
 │ 2. Máquina de estados da conversa         │◀───▶│ Redis: estado da conversa, │
 │    termo → tema → motivadores →           │     │ aceite e limites diários   │
 │    foto ou texto → confirmação            │     └────────────────────────────┘
 └─────────────────────┬─────────────────────┘
                       │  foto (o texto digitado pula o OCR)
                       ▼
 ┌───────────────────────────────────────────┐
 │ 3. OCR (Mistral)                          │  a foto é descartada; só o texto segue
 └─────────────────────┬─────────────────────┘
                       │  o aluno confere o texto e escolhe quem dá a nota
           ┌───────────┴────────────┐
     IA generativa           modelo treinado
           │                        ▼
           │    ┌───────────────────────────────────────┐
           │    │ 4. Decisão (Gemini Decision 2 / Jev): │
           │    │    33 perguntas → ML (94 features)    │
           │    │    → nota C1–C5 + portão e pistas     │
           │    └───────────────────┬───────────────────┘
           │                        │
           ▼                        ▼
 ┌───────────────────────────────────────────┐
 │ 5. LLM (DeepSeek): feedback citando       │  IA generativa: o LLM também dá a nota
 │    trechos da própria redação             │  modelo treinado: recebe a nota pronta
 └─────────────────────┬─────────────────────┘
                       ▼
          nota + feedback para o aluno
```

### A conversa

Toda a correção acontece dentro de uma conversa de WhatsApp ou Telegram, a partir de uma **foto do manuscrito** — o aluno não sai do mensageiro:

```
Aluno                    Bot
  │  /corrigir            │
  │◀── "digite o tema" ───┤   tema e motivadores: SÓ texto digitado
  │  tema (texto)         │   (OCR é reservado para a redação)
  │◀── "textos motivad.?"─┤
  │  textos / Pular       │
  │◀── "manda a foto" ────┤
  │  📷 foto ou texto     │──▶ foto: download (background) → Mistral OCR
  │◀── preview do OCR ────┤   foto descartada; texto digitado pula o OCR
  │  [Editar texto]       │   opcional: aluno cola o texto ajustado
  │◀── eco p/ confirmar ──┤   (letra difícil → OCR imperfeito)
  │  [Modelo] ou [IA]     │──▶ nota pelo modelo de ML ou pelo LLM
  │◀── nota + feedback ───┤   5 competências, trechos citados
```

### O fluxo, etapa por etapa

1. **Tema e textos motivadores** entram como texto digitado (o OCR fica reservado para a redação); os motivadores são opcionais.
2. **A foto da redação** (até 2 imagens, frente e verso) chega ao webhook, que apenas valida, responde `200` em <200 ms (SLA da Meta) e despacha o trabalho pesado — download da mídia, OCR e LLM — para uma task asyncio. Nunca no handler HTTP.
3. **O OCR** (Mistral `mistral-ocr-latest`) transcreve só a foto da redação. Em seguida a **foto é descartada**: apenas o texto segue adiante. Sem uma foto boa, o aluno pode **digitar ou colar o texto** no lugar dela: não passa pelo OCR nem gasta leitura de foto, e o bot avisa para manter os erros da folha, porque o corretor automático do celular deixaria a nota de C1 mais alta do que seria.
4. **Preview e edição manual**: o aluno vê a transcrição com as palavras de baixa confiança destacadas e pode ajustar o que a letra difícil fez o OCR errar; o bot ecoa a versão final para confirmação antes de corrigir.
5. **A correção** segue o modo que o aluno escolheu num botão: **IA generativa** ou **modelo treinado**. Na IA generativa, ela vai para um LLM com prompt de corretor especialista baseado na Matriz de Referência do INEP (5 competências, triagem de nota zero, checklist da proposta de intervenção). Volta a nota estimada por competência (0–200 cada; 0–1000 no total) e o feedback citando trechos, formatado para o mensageiro (sem tabelas/`#`). No modelo treinado ([modo híbrido](#modo-híbrido-experimental)), a nota vem de um modelo de ML e o LLM só escreve o feedback. Como o WhatsApp aceita no máximo 3 botões por mensagem, a tela da leitura mostra os dois modos e "Editar texto", e refazer a foto virou o comando `/refazer`.

### Arquitetura

- **Mono-container**: FastAPI + Redis no MESMO contêiner. O `entrypoint.sh` sobe o `redis-server` (só em `127.0.0.1`, nunca exposto fora do contêiner), espera o PING responder e só então executa o `uvicorn`. Um único deploy, sem Redis gerenciado à parte.
- **Estado 100% em Redis** (sem banco relacional): máquina de estados da conversa (TTL 45 min), consentimento LGPD, rate-limit diário e idempotência de webhook. O AOF em `/data` (volume) sobrevive a restart do contêiner.
- **Réplica única no modo padrão**: como o Redis embutido não é compartilhado entre réplicas, `replicas > 1` fragmentaria rate-limit, consentimento e estado de fluxo (cada réplica veria um Redis diferente). Mantenha 1 réplica (folgado para o tráfego de uma escola). Um backend de despacho plugável (`QUEUE_BACKEND`: `memory` default, ou `azure`) também habilita um deploy alternativo em **scale-to-zero** com Redis externo — ver [Deploy](#deploy-azure-container-apps) abaixo.
- **Correção plugável**: o provedor do LLM troca por env var (`CORRECTION_PROVIDER`: `gemini` | `claude` | `openai` | `deepseek` | `maritaca`; `CORRECTION_MODEL` define o modelo dentro dele — default `deepseek` / `deepseek-flash` (V4.1-Flash); ver [Por que o DeepSeek](#por-que-o-deepseek)), o que permite comparar modelos rápido. O prompt é dividido em bloco estático (matriz, ~6.000 tokens) + bloco dinâmico (tema/motivadores/redação) para aproveitar cache de contexto — explícito no Gemini e no Claude, automático no OpenAI/DeepSeek (a Maritaca não documenta cache; o bloco estático é reenviado sem desconto confirmado).

### Por que mensageria, e não um app de IA

A correção chega pelo canal de **menor atrito**: sem instalar aplicativo, sem criar conta, dentro do mensageiro que o aluno já usa todo dia — inclusive no ambiente escolar, onde ferramentas de IA de uso geral raramente estão disponíveis. E como a entrada é uma *foto do manuscrito* (não texto digitado), o treino continua fiel ao formato real da prova: o aluno escreve à mão, no papel, como no dia do ENEM.

### O limite prático: a caligrafia

O que mais limita o uso real é a letra do aluno. A leitura da foto (Mistral OCR) acerta bem a letra caprichada, mas erra muito em caligrafia pouco legível: letras emendadas ou mal formadas, traçado irregular. Em 6 redações reais fotografadas, as de letra caprichada tiveram de 0 a 2 palavras marcadas para conferência; as de letra mais difícil, cerca de 50 cada.

O bot não conserta a leitura sozinho. A Competência I avalia os desvios reais do aluno, e uma correção automática pode apagar um erro que conta na nota: testamos um segundo modelo relendo a foto, e ele ora consertava a leitura, ora "corrigia" o erro do próprio aluno. Por isso, quem tem letra difícil precisa revisar e editar o texto no celular antes da nota, e essa edição manual quebra a fluidez de tirar a foto e receber a correção. Para essa pessoa, digitar ou colar o texto pode dar menos trabalho do que consertar a leitura.

### Por que o DeepSeek

O LLM escreve o comentário nos dois modos e, no modo IA generativa, também dá a nota. O DeepSeek (`deepseek-flash`) ficou como padrão porque, entre os modelos testados, escreveu o comentário mais detalhado, empatou na nota e custa pouco:

| | DeepSeek | Gemini 3.5 Flash Lite | Nemotron 3 Ultra (NVIDIA) |
|---|---|---|---|
| Erro médio da nota dada pelo próprio LLM ¹ | 148 | 189 (144 com um prompt ajustado para ele) | não medido |
| Trechos da redação citados no comentário da Competência I ² | **140** | 29 a 46 | 83 |
| Tempo médio do comentário ² | 46 s | **10 a 17 s** | 101 s |
| Cache do prompt fixo (~6 mil tokens da matriz) | **automático**: 93% da entrada vem do cache | indisponível no plano gratuito | não medido |
| Custo do LLM por correção, fora do pico | US$ 0,005 a 0,007 ³ | gratuito dentro da cota; fora dela, não medido | não medido |

¹ Mesmas 30 redações do Essay-BR, separadas do desenvolvimento do prompt; versão anterior do DeepSeek (V4 Flash), raciocínio `max`. A diferença entre 148 e 144 não é significativa (teste de sinais, p = 0,85).
² Mesmas 9 redações, no modo híbrido: a nota vem do modelo treinado, e o LLM só escreve o comentário.
³ Medido nas 100 redações de [Híbrido × só LLM](#híbrido--só-llm): US$ 0,005 quando só escreve o comentário, US$ 0,007 quando também dá a nota.

- **O comentário é o que pesa hoje.** A nota recomendada vem do modelo treinado (ver [Híbrido × só LLM](#híbrido--só-llm)), e o que se pede ao LLM é um comentário que cite o texto do aluno e aponte os desvios reais. Nisso, o DeepSeek foi o mais detalhado dos testados.
- **O Gemini 3.5 Flash Lite é a opção de custo zero:** tem cota gratuita generosa e o comentário mais rápido, mas cita cerca de um terço dos trechos.
- **O Gemini 4 Hydrogen** achou desvios que o DeepSeek perdeu, com texto mais enxuto, mas tratou como erro do aluno uma marca de leitura incerta do OCR. No plano gratuito (5 pedidos por minuto, 20 por dia), 4 de 10 tentativas falharam, e o teste ficou incompleto.
- **Contra o DeepSeek:** o texto da redação é processado na China (ver [LGPD](#lgpd-o-público-é-menor-de-idade)), e no horário de pico de lá o preço dobra.
- **Não medidos:** Claude (Anthropic), ChatGPT (OpenAI) e Sabiá (Maritaca) estão no código (`CORRECTION_PROVIDER`), mas não foram comparados. O DeepSeek é o melhor entre os testados, não entre todos.

## Modo híbrido (experimental)

No modo padrão (`CORRECTION_MODE=llm`), o LLM dá a nota **e** escreve o feedback. No modo híbrido (`CORRECTION_MODE=hibrido`), a nota vem de um **modelo de ML treinado em 6.473 redações corrigidas**, e o LLM só escreve o feedback, com as notas já fixadas. Foto, OCR, preview e confirmação não mudam. Com `CORRECTION_MODE=ambos` (a configuração do bot no ar), o aluno escolhe a cada correção, com um botão para cada modo, e o termo de consentimento cobre os dois caminhos.

O provedor de decisão é **plugável por interface** (`IDecisionClient` em `src/correction/hybrid/decision_interfaces.py`, escolhido por `DECISION_PROVIDER`): o padrão é o **Google Gemini Decision 2** (`gemini_decision_2`, 33 perguntas) e o **Jev** (`jev`, TypeSafe AI) segue suportado como alternativa sem alterar o restante do pipeline.

```
texto confirmado pelo aluno
   ├─► Modelo de decisão (Gemini Decision 2, 33 perguntas — ou Jev): 1 chamada com {tema, redação} → probabilidades de 0 a 1 (0 tokens de saída)
   ├─► Python: medidas do texto (contagens, estrutura, relação com o tema) e 6 notas de um TF-IDF
   ▼
ExtraTrees (C1..C5 e total, 94 features) → calibração → ajuste para C1+…+C5 = total
   ├─► portão de nota zero (regras da Cartilha do INEP, limiares calibrados por provedor)
   ├─► checklist (17 itens): até 2 pistas por competência, só onde a nota prevista é menor que 160
   ▼
LLM (DeepSeek, raciocínio high): recebe a redação, as notas FIXAS e as pistas → escreve o feedback
```

### O modelo de ML

O notebook [`notebooks/modelo_hibrido.ipynb`](https://github.com/ygorsmc/enem-por-foto/blob/main/notebooks/modelo_hibrido.ipynb) refaz este modelo do zero, para quem quiser conferir cada passo: os dados com as respostas do modelo de decisão, a divisão em treino e teste, as 94 features, a escolha do algoritmo, a calibração, a avaliação no teste, a validação externa e a checagem de paridade **100%** com o bot. As **33 perguntas** feitas ao modelo de decisão, com a coluna de cada uma, estão em [`notebooks/perguntas_decisao.md`](https://github.com/ygorsmc/enem-por-foto/blob/main/notebooks/perguntas_decisao.md). As respostas em massa não ficam no repositório: para rodar o notebook, colete as suas com a sua chave da API usando [`notebooks/coletar_decisoes.py`](https://github.com/ygorsmc/enem-por-foto/blob/main/notebooks/coletar_decisoes.py) (~US$ 3,55 no corpus inteiro com Gemini Decision 2, ou `--provedor jev` para o Jev).

- **O modelo de decisão como sensor, não como corretor.** O **Gemini Decision 2** (`gemini-decision-2`, Google Decisions API — padrão) ou o **Jev** (`jev-1.14.0`, TypeSafe AI — alternativa) responde perguntas atômicas sobre a redação, como "a proposta tem um agente definido?" ou "o repertório é legitimado?", numa única passagem com 0 tokens de saída. Usado direto para dar a nota, o GD2 fica em QWK total 0,50 (e o Jev em 0,45). Como entrada de um modelo calibrado, alcança **0,723** no teste oficial e **0,665** contra corretores especialistas.
- **Dados.** Corpus [Essay-BR](https://github.com/lplnufpi/essay-br) (MIT; redações do Brasil Escola com nota por competência) na divisão oficial: treino 4.529 · validação 969 · teste 975 (**6.473** redações após 2 bloqueios de filtro de conteúdo do GD2 em 6.475 = 0,03%; no bot, esses casos raros caem automaticamente para o modo só-LLM). Os modelos foram escolhidos na validação e medidos **uma única vez** no teste. O modelo de produção é retreinado com todas as 6.473.
- **Entradas (94 colunas):**

  | Grupo | Colunas | O que mede |
  |---|---:|---|
  | Respostas de decisão (`dec_*`) | 38 | as 33 perguntas (a de tipo textual vira 6 colunas `dec_tipo_*`, uma por opção) |
  | Combinações das decisões (`eng_dec_*`) | 6 | média, mínimo e desvio das 5 notas diretas, incerteza média, cadeia de proposta (C5) e cadeia de repertório (C2) |
  | Medidas determinísticas do texto (`det_*`) | 28 | palavras, parágrafos, períodos, tamanhos, pontuação |
  | Estrutura e relação com o tema (`eng_*`) | 16 | tema na introdução e na conclusão, conectivos no início dos parágrafos, períodos longos, 1ª pessoa, riqueza lexical |
  | Notas previstas por TF-IDF (`tfidf_*`) | 6 | um Ridge sobre palavras prevê C1..C5 e o total (por validação cruzada por tema, sem vazamento) |

- **Modelo.** `ExtraTreesRegressor` (300 árvores, profundidade 10, no mínimo 7 redações por folha), um para cada competência e um para o total.
- **Calibração.** Modelos de regressão comprimem as notas para o meio. Um ajuste linear, feito sobre previsões fora da amostra, devolve às notas previstas a média e o desvio-padrão das notas reais.
- **Soma exata.** O total é previsto direto, e as 5 competências são projetadas nos níveis inteiros mais próximos (0, 40, …, 200) cuja soma é exatamente o total. Isso corta o erro médio em ~10 pontos.
- **Nota zero e pistas.** Um portão aplica as regras da Cartilha do INEP (fuga ao tema, texto não dissertativo, carta, identificação, impropério, texto insuficiente etc.) com limiares calibrados por provedor (`meta.json`: `fuga=0,3`, `diss=0,1` para GD2): pega **20/92 (21,7%)** das redações zeradas (vs 18/92 no Jev) com apenas **4/975 (0,41%)** de falsos positivos no teste. Um checklist de **17 itens** (calibrado no p95 das redações com nota ≥ 160) gera pistas para o LLM — preservando todos os 5 elementos da proposta (C5) e os 3 critérios de repertório (C2) — e nunca critica competências com nota prevista ≥ 160.
- **Por que 33 perguntas (em vez de 59).** Testamos o Gemini Decision 2 com todas as 59 perguntas do experimento anterior (US$ 0,84 / 1.000 redações) e também combinações mistas Jev + GD2 (que não barateiam abaixo do Jev porque o texto da redação representa só ~7% dos tokens e as perguntas ~93%). Podar o conjunto do GD2 para **33 perguntas** (as 15 mais preditivas + 10 do portão e avisos + 5 elementos da C5 + 3 de repertório da C2) cortou **35% do custo** (para **US$ 0,55 / 1.000 redações**), manteve 100% do portão e das pistas de C2/C5 para o DeepSeek, e melhorou os resultados em especialistas humanos e nas redações nota mil.

**Resultado no teste oficial** (975 redações que o modelo nunca viu):

| | C1 | C2 | C3 | C4 | C5 | QWK total | RMSE | MAE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Este modelo — Gemini Decision 2 (33 perg., 94 cols)** | **0,55** | **0,60** | **0,56** | **0,65** | **0,60** | **0,723** | **126** | **97** |
| Alternativa plugável — Jev `jev-1.14.0` (59 perg., 120 cols) | 0,52 | 0,59 | 0,56 | 0,67 | 0,60 | 0,727 | 125 | 97 |
| Amorim & Veloso (2017), mesmo corpus | 0,39 | 0,46 | 0,40 | 0,38 | 0,34 | 0,49 | 161 | — |
| Fonseca et al. (2018), mesmo corpus | 0,44 | 0,48 | 0,42 | 0,47 | 0,38 | 0,53 | 157 | — |

Os baselines são do artigo do corpus (Marinho, Anchiêta & Moura, *JIDM* 2022, Tabelas XI e XII). Como referência, dois corretores humanos concordam entre si com QWK total de 0,69 (Barbosa & Mauá, PROPOR 2026, em outro conjunto de dados). Em temas que o modelo nunca viu, a queda é pequena: QWK total de 0,698 (validação) para **0,684** em validação cruzada de 5 dobras por tema (ver seção 8 do notebook).

**Validação externa** (corpus [AES-ENEM](https://huggingface.co/datasets/kamel-usp/aes_enem_dataset), Silveira, Barbosa & Mauá, PROPOR 2024; detalhes nas seções 11 e 12 do notebook):

- **Contra corretores especialistas.** 322 redações do Essay-BR foram recorrigidas por dois especialistas. A nota do site, que é o rótulo do treino, concorda pouco com eles; o modelo com **Gemini Decision 2** (previsões fora da amostra em temas inéditos) **supera a própria concordância entre os dois especialistas** tanto em QWK quanto em MAE, com a régua praticamente alinhada (média prevista 629 × 626 dos especialistas):

  | Quem concorda com quem (n = 322) | QWK total | MAE |
  |---|---:|---:|
  | Nota do site (rótulo do treino) × média dos especialistas | 0,442 | 151 |
  | Especialista A × especialista B | 0,629 | 94 |
  | Alternativa Jev (59 perg.) × média dos especialistas | 0,625 | 104 |
  | **Este modelo — Gemini Decision 2 (33 perg.) × média dos especialistas** | **0,665** | **88** |

- **Redações nota mil do ENEM oficial.** Em 152 redações que tiraram 1000 no ENEM (publicadas por G1, O Globo e um site de professor), nenhuma delas no Essay-BR, o modelo com Gemini Decision 2 dá em média **913** (mediana **920**): **99%** ficam com 800 ou mais, **55%** com 900 ou mais e **0%** abaixo de 700 (vs média 908 e 97% ≥ 800 no Jev de 59 perguntas).

**Comparativo dos provedores de decisão (Gemini Decision 2 × Jev):**

| Critério | Gemini Decision 2 (33 perg. — padrão) | Jev `jev-1.14.0` (59 perg. — alternativa) |
|---|---|---|
| Perguntas / colunas do modelo | **33** / **94** | 59 / 120 |
| Custo por 1.000 redações ¹ | US$ 0,55 (GD2 59p: US$ 0,84) | **US$ 0,39** (Jev 25p: US$ 0,22) |
| Teste Essay-BR (QWK total / MAE) | 0,723 / 97 (IC 95%: 0,690–0,752) | 0,727 / 97 (empate técnico) |
| Especialistas AES-ENEM (temas inéditos, QWK / MAE) | **0,665 / 88** | 0,625 / 104 |
| 152 nota mil oficiais (média / ≥ 800) | **913 / 99%** | 908 / 97% |
| Portão de nota zero (`zero92` / FP no teste) | **20/92 (21,7%) · 0,41% FP** | 18/92 (19,6%) · 0,6% FP |
| Determinismo no reteste (texto digitado) | **100%** (50 redações, Δ = 0,0) | 79% (100 redações) · 93% (30 redações) |
| Latência mediana por chamada | ~0,6 s | **~0,2 s** |
| Bloqueio de filtro de conteúdo | 0,03% (2/6.475; fallback automático p/ LLM) | **0%** |
| Como escolher | `DECISION_PROVIDER=gemini_decision_2` | `DECISION_PROVIDER=jev` |

¹ Tabela pública: `gemini-decision-2` a US$ 0,10 / 1M tokens de entrada (0 tokens de saída) na Google AI Studio Paid Tier; `jev-1.14.0` no plano da TypeSafe AI. Ambos representam menos de 10% do custo total de uma correção (dominado pelo DeepSeek e pelo OCR).

**Limitações:**
- **Viés nas pontas:** contra a nota do site no teste oficial, redações de até 440 pontos são superestimadas em +82 em média, e as de 720 ou mais, subestimadas em −39. É regressão à média (correlação 0,72 com a nota real); calibrar as pontas ou balancear o treino por faixa de nota só troca um erro por outro. Contra os especialistas, o viés das boas quase some (de −128 para −15): era ruído do rótulo. O das fracas fica (cerca de +115 em 33 redações) e é o ponto fraco real do modelo.
- **Filtro de conteúdo:** em 0,03% das redações do corpus (2 de 6.475), o Gemini Decision 2 recusou a chamada por `prohibited_content`; no bot, `DecisionBlockedError` cai automaticamente para a correção só-LLM sem falhar para o aluno.
- **O LLM justifica bem qualquer nota que recebe**, inclusive os erros do modelo: o feedback nunca é melhor que a nota que o alimenta.
- **O Essay-BR é texto digitado.** O efeito dos erros de OCR sobre a nota do modelo ainda não foi medido.

### Híbrido × só LLM

**Veredito: para dar a nota, o modelo treinado (machine learning) é mais indicado que a IA generativa.** Em 100 redações pareadas, ele chegou mais perto da nota real, repetiu a nota quando a mesma redação foi corrigida de novo e saiu mais barato. A IA generativa fica com o que faz bem: escrever o comentário, citando trechos do texto, a partir da nota que o modelo deu. O modo só LLM continua no bot para comparação.

Por que o modelo ganha:
- **Aprendeu a escala com quem corrige.** O modelo foi treinado em milhares de redações com nota por competência e reproduz como essas notas se distribuem. O LLM só tem a matriz do INEP no prompt e espreme as notas no meio: põe 66% delas entre 480 e 680 (na nota real, 47%) e tira em média 140 pontos das redações de 720 ou mais. A cada 100 pontos a mais na nota real, a nota do LLM sobe 49; a do modelo, 74.
- **É determinístico.** Com o Gemini Decision 2, tanto as respostas de decisão (100% idênticas no reteste de 50 redações) quanto o ExtraTrees são determinísticos: o mesmo texto produz sempre exatamente a mesma nota. O LLM refaz o raciocínio a cada chamada, e a nota muda junto.
- **O LLM pensa menos.** Com a nota pronta, ele só escreve o comentário e gera 22% menos tokens de saída, que são quase todo o custo.

Medido nas **mesmas 100 redações**, sorteadas do teste oficial, com o código e o prompt do bot, DeepSeek `deepseek-flash` (V4.1-Flash) com raciocínio `high` nos dois modos, em 23/11/2026 (rodada pareada conduzida com o provedor Jev 59 perguntas; na coluna da direita, os valores de determinismo e custo com o Gemini Decision 2 de 33 perguntas aparecem entre parênteses, medidos à parte):

| | Só LLM (IA generativa) | Híbrido (modelo treinado + LLM) |
|---|---|---|
| Concordância com a nota real (QWK total) | 0,51 | **0,76** |
| QWK por competência (C1 a C5) | 0,10 · 0,37 · 0,41 · 0,38 · 0,54 | **0,51 · 0,57 · 0,55 · 0,71 · 0,71** |
| Erro médio na nota total (MAE) | 128 pontos | **89** pontos |
| Viés médio | −72 | **+14** |
| Viés nas redações de 720 ou mais (38) | −140 | **−17** |
| Viés nas redações de 480 a 680 (47) | −60 | **+11** |
| Viés nas redações de até 440 (15) | **+59** | +101 |
| Notas entre 480 e 680 (na nota real: 47%) | 66% | **51%** |
| Mesma redação corrigida de novo ¹ | nota idêntica em 22%; diferença média de 55 pontos; 1 em cada 3 mudou 80 ou mais | **100%** idêntica no GD2 (Δ = 0,0 em 50 redações); no Jev: 79% idêntica, Δ médio 11 pts |
| Tokens de saída do LLM | 10,9 mil | **8,4 mil** |
| Tempo médio do LLM | 54 s | **42 s** |
| Custo por correção, fora do pico ² | US$ 0,0066 | **US$ 0,0058** com GD2 33p (**US$ 0,0056** com Jev 59p) |
| Custo por correção, no pico ² | US$ 0,0132 | **US$ 0,0109** com GD2 33p (**US$ 0,0107** com Jev 59p) |
| O que precisa | 1 API (LLM) | 2 APIs (Decisão e LLM) e o modelo treinado (27 MB) |
| Para onde vai o texto da redação | provedor do LLM | provedor do LLM **e** provedor de decisão (Google ou TypeSafe) |

¹ Texto digitado, sem OCR. Só LLM: as 50 redações que também estavam no teste de 17/11/2026, corrigidas de novo em 23/11 com o mesmo prompt, modelo e raciocínio. Híbrido: no GD2, reteste de 50 redações (2.950 respostas idênticas, diferença 0,0); no Jev, as 100 redações ao vivo comparadas às respostas de 15/11.
² Tabela oficial do `deepseek-flash` e tokens medidos, com ~93% da entrada vindo do cache, somados ao custo do provedor de decisão (US$ 0,00055 no GD2 33p ou US$ 0,00040 no Jev 59p); sem o OCR, igual nos dois modos (US$ 0,004 por foto acima da cota gratuita). O pico é o horário comercial da China, que no Brasil cai no fim da noite e de madrugada; fora dele, o DeepSeek cobra metade.

Como ler a tabela:
- **A diferença é real nas duas medidas:** +0,24 no QWK total (intervalo de confiança de 95% entre +0,15 e +0,34) e 39 pontos a menos de erro médio (entre 19 e 59). Redação a redação, o híbrido errou menos em 53, mais em 32 e empatou em 15. Num teste anterior, com 50 redações, a diferença no erro ainda não era conclusiva; com 100, é.
- **O 0,76 tem sorte da amostra:** no teste oficial inteiro, o modelo fica em **0,723** (GD2 33p) / **0,727** (Jev 59p), e essa é a referência. A nota do site também é ruidosa; contra corretores especialistas, o modelo com GD2 concorda mais com eles (0,665) do que um especialista com o outro (0,629) — ver "Validação externa", acima.
- **Onde o híbrido ganha:** nas redações médias e boas, 85 das 100. O LLM puxa as boas para baixo (−140 nas de 720 ou mais), e o modelo quase não (−17).
- **Onde o LLM foi melhor:** nas redações fracas, os dois superestimam, e nesta amostra o modelo superestimou mais (+101 contra +59, em só 15 redações). No teste de 50 redações tinha sido o contrário (+89 contra +102). É o ponto fraco conhecido do modelo (ver "Limitações", acima).
- **Estabilidade:** no Jev, a única mudança grande (280 pontos) veio da regra de nota zero; no Gemini Decision 2, as probabilidades são 100% determinísticas no reteste (Δ = 0,0), eliminando até essa oscilação residual. No só LLM, 1 em cada 3 redações mudou 80 pontos ou mais só por ser corrigida de novo.
- **Custo:** com o mesmo raciocínio, o híbrido sai ~13%–18% mais barato e 12 s mais rápido, já contando o provedor de decisão (US$ 0,00055 e ~0,6 s no GD2 33p, ou US$ 0,00040 e ~0,2 s no Jev 59p). Com raciocínio `max` (o padrão do código até 17/11/2026; hoje é `high`), o modo só LLM gera ~19 mil tokens de saída (≈ US$ 0,012 por correção fora do pico) sem ganho de acurácia medido.
- **O que o híbrido exige a mais:** um segundo serviço (Google Gemini Decision 2 ou Jev), que também recebe o texto da redação, e um modelo treinado que precisa ser refeito se o provedor ou as perguntas mudarem.
- **Feedback:** o LLM respeitou as notas fixas nas 100 redações e nunca mencionou as pistas ao aluno.

### Como ativar

```bash
CORRECTION_MODE=ambos                  # o aluno escolhe; ou hibrido (só o modelo treinado)
DECISION_PROVIDER=gemini_decision_2    # padrão (33 perguntas); ou jev (alternativa plugável)
GOOGLE_API_KEY=...                     # chave Google AI Studio (Paid Tier) para o Gemini Decision 2
# JEV_API_KEY=...                      # use esta chave se trocar para DECISION_PROVIDER=jev
CORRECTION_PROVIDER=deepseek
CORRECTION_MODEL=deepseek-flash
CORRECTION_EFFORT=high
```

Os **artefatos do modelo** (`src/correction/hybrid/artifacts/`: `model.joblib`, `questions.json`, `checklist.json` e `meta.json` com provedor e limiares calibrados do portão) **não estão neste repositório nem na imagem Docker**; são gerados pelo script de treino do laboratório, que também fica fora. O modelo pode ser refeito com o [notebook](https://github.com/ygorsmc/enem-por-foto/blob/main/notebooks/modelo_hibrido.ipynb), e as 33 perguntas estão publicadas em [`notebooks/perguntas_decisao.json`](https://github.com/ygorsmc/enem-por-foto/blob/main/notebooks/perguntas_decisao.json). Sem os artefatos, use o modo padrão (`llm`). Localmente, o `docker-compose` monta a pasta no contêiner, só para leitura. No deploy, o `deploy.sh` envia os arquivos para um contêiner privado do Blob Storage, e o app os baixa por um link SAS só de leitura (ver [deploy/README.md](deploy/README.md)). As versões de `numpy`, `scipy`, `scikit-learn` e `joblib` em `requirements.txt` são fixas porque precisam ser as mesmas do treino.

## Custo e observabilidade

- **Custo em US$ de cada chamada paga** no log estruturado: `cost_usd` em `essay_corrected_openai_compatible_usage` (LLM) e em `decision_answered` (Gemini Decision 2 ou Jev), com os tokens por tipo (em cache, fora do cache, saída, raciocínio). A tabela de preços fica em `src/correction/pricing.py`. O DeepSeek cobra o dobro no horário de pico (dias úteis, 01h–04h e 06h–10h UTC, ou seja, 22h–1h e 3h–7h em Brasília), e o log registra a faixa de cada chamada (`price_window`). Modelos sem tabela registram só os tokens.
- **Langfuse (opcional):** com `LANGFUSE_PUBLIC_KEY` e `LANGFUSE_SECRET_KEY` (o plano Hobby do Langfuse Cloud é gratuito), cada correção vira um trace com uma observação por chamada paga, e o painel soma tokens e custo por dia, modelo e modo. Sem as chaves, o SDK nem é carregado.
- **Travas de custo para o bot aberto ao público:**
  - **Fotos por dia:** `PHOTOS_PER_ESSAY` (3) por correção permitida. Cada foto é uma leitura paga do OCR, e o contador de correção só sobe na confirmação.
  - **Teto de saída do LLM:** `LLM_MAX_OUTPUT_TOKENS` (32 mil, raciocínio incluído; o dobro do máximo medido em 100 correções). Sem ele, uma imagem com instruções para "escrever sem parar" levaria a chamada ao limite da API.
  - **Alerta de uso:** com `ADMIN_TELEGRAM_CHAT_ID`, o bot avisa o dono no Telegram a cada `USAGE_ALERT_EVERY_TOKENS` (1 milhão, ~60 correções) tokens do LLM, com o custo acumulado (`src/usage_alerts.py`). Só contadores agregados, nada do aluno.
  - **Entrada só do Telegram:** no deploy, o app só aceita requisições das faixas de IP de onde o Telegram chama webhooks; ninguém mais consegue acordar a réplica.
- **O Langfuse recebe só números:** modelo, tokens, custo, tempo e o modo de correção; nunca o texto da redação, o tema, o feedback nem identificador do aluno. Ele também usa um provedor de OpenTelemetry próprio, e não o global: com o global, o SDK do Mistral passaria a gerar spans das chamadas de OCR, que levam a foto, e o Langfuse os exportaria. Ver `src/observability.py`.

## LGPD (o público é menor de idade)

- **Consentimento explícito** no primeiro contato, antes de qualquer processamento. O aceite fica guardado junto com a versão do termo (um hash do texto): o termo só volta a aparecer quando o texto muda, por exemplo ao trocar o provedor de decisão ou do LLM, e quem recusa a versão nova perde o aceite antigo. O termo nomeia os serviços externos por onde a redação passa e o país de cada um (Mistral, França; Google Gemini Decision 2, EUA — ou Jev / TypeSafe AI, EUA — no modo híbrido; o provedor do LLM), avisa que eles podem manter cópias conforme as regras próprias e pede que menores de 18 leiam com um responsável.
- A **foto é descartada** logo após o OCR; o texto transcrito vive apenas no estado Redis, que **expira em 45 min**. Nada persiste após a correção (não há histórico).
- Na nota pelo **modelo treinado** (modos `hibrido` e `ambos`), o texto da redação (nunca a foto) também é enviado ao provedor de decisão configurado (**Google Gemini Decision 2** por padrão, ou **Jev / TypeSafe AI**). Confira os termos de tratamento de dados do provedor antes de usar esse modo com alunos.
- O **Langfuse**, se ligado, recebe só números de uso e custo (ver [Custo e observabilidade](#custo-e-observabilidade)).
- O feedback deixa claro que a correção é feita por IA e que a nota é uma **estimativa** (no ENEM oficial são dois corretores humanos).
- Rate-limit diário (`ESSAY_DAILY_LIMIT`, default 10, e `PHOTOS_PER_ESSAY` fotos por correção) — controle de custo do fluxo OCR + LLM.

## Rodando local

Requisitos: Python 3.12, Docker, a chave do OCR (`MISTRAL_API_KEY`) e a do provedor de correção (no padrão, `DEEPSEEK_API_KEY`). O [modo híbrido](#modo-híbrido-experimental) pede também `GOOGLE_API_KEY` (ou `JEV_API_KEY`, se usar `DECISION_PROVIDER=jev`) e os artefatos do modelo.

O `Makefile` embrulha os comandos multi-passo (`make help` lista tudo). O único passo manual é preencher as chaves:

```bash
cp .env.example .env       # preencha as chaves
make up                    # 1 único contêiner: app + redis embutido, porta 8000
```

Sem provedor de mensageria configurado, teste o fluxo completo pelo **simulador de terminal** (OCR e correção reais). Como o Redis normalmente vive dentro da imagem, para rodar o simulador FORA do Docker suba um Redis solto só para o dev:

```bash
make setup                 # cria o venv e instala deps de dev (só na 1ª vez)
make redis-dev             # redis avulso, só para dev sem Docker Compose
make simulate
# 👤 > /corrigir
# 👤 > Desafios para a valorização de comunidades tradicionais no Brasil
# 👤 > btn skip_motivators
# 👤 > foto /caminho/para/redacao.jpg
# 👤 > btn confirm_correct
```

### Testes e lint

```bash
make test                  # puros, sem I/O (Redis fake, LLM/OCR mockados)
make lint                  # ruff check; `make fmt` para auto-corrigir e formatar
```

## Conectando os canais

> **Telegram é o canal recomendado.** A partir de **01/10/2026**, o WhatsApp Business Platform passa a cobrar por mensagem de serviço (a categoria de conversa que este bot usa), mas ainda mantém uma cota mensal gratuita de 1000 mensagens — o Telegram Bot API continua gratuito sem limitações. Para manter o custo operacional no menor patamar possível, prefira o Telegram como canal principal; o WhatsApp fica como opção para quem já opera nesse canal e absorve o custo por mensagem ou não ultrapassa a cota mensal de 1000 mensagens de serviço.

O teste real mais barato é o **Telegram** (token grátis no @BotFather) com um túnel local:

```bash
make dev             # túnel + app + setWebhook do Telegram, tudo num comando
```

O `make dev` faz, nessa ordem: garante o túnel ngrok (reaproveita se já houver um ativo) → grava a URL em `NGROK_URL` no `.env` → sobe o app → registra o túnel como webhook do Telegram. A ordem importa: o `env_file` do compose é lido na *criação* do contêiner, então o túnel precisa existir antes do `up`.

**No plano free do ngrok a URL muda a cada túnel novo**, o que invalida o webhook registrado (o Telegram passa a receber `404` e o bot fica mudo). Por isso o `setWebhook` é refeito automaticamente a cada `make dev` — e `make webhook-local` reaplica sozinho, se precisar. Para o WhatsApp o passo é manual (painel da Meta): a URL fica em `NGROK_URL` no `.env`, pronta para copiar.

> **Atenção:** o bot tem um webhook só. Rodar `make dev` aponta o bot para a sua máquina, então a instância de produção para de receber mensagens até você rodar `make deploy` (que refaz o `setWebhook` para o host da nuvem no passo 4/4).

O túnel fica de pé mesmo depois de Ctrl+C (só o app cai). Para encerrar de vez: `make tunnel-stop`.

**WhatsApp** (Meta Cloud API): crie um app no Meta for Developers, aponte o webhook para `https://SEU-HOST/v1/webhook/whatsapp` usando o `META_VERIFY_TOKEN` do `.env`, e preencha `PHONE_NUMBER_ID`, `WHATSAPP_TOKEN` e `META_APP_SECRET`.

> Em produção, `ENVIRONMENT` ≠ `local` liga a verificação de assinatura: HMAC SHA-256 (`X-Hub-Signature-256`) no WhatsApp e secret token no Telegram.

## Deploy (Azure Container Apps)

O docker-compose é a forma canônica de rodar localmente; para produção o alvo é o Azure Container Apps, em dois modos:

### Simples (`minReplicas=1`) — sempre no ar

- **1 único Container App** (imagem deste Dockerfile — Redis já embutido, sem Azure Cache for Redis nem serviço separado).
- `minReplicas=1` **e** `maxReplicas=1` (fixo, não escala) — o Redis embutido não é compartilhável entre réplicas; ver nota acima. Para o volume de uma escola isso é folgado.
- Monte um **Azure Files** em `/data` (mesmo mount point da `VOLUME` do Dockerfile) para o AOF do Redis sobreviver a um redeploy/restart do contêiner.
- Segredos (tokens, chaves) via Key Vault/secret refs — nunca env var em texto plano no manifesto.

### Scale-to-zero (`minReplicas=0`) — só paga enquanto corrige

Para volume pessoal/baixo, `QUEUE_BACKEND=azure` desacopla receber a mensagem (webhook) de processá-la (OCR + LLM) via uma **Azure Storage Queue**, drenada por um worker no mesmo contêiner. Uma regra de escala KEDA **azure-queue** mantém uma réplica viva só enquanto a fila tem mensagem — tempo ocioso é cobrado **zero**, e o tempo ativo para volume pessoal cabe na cota mensal gratuita do Container Apps (que é **por assinatura**, não por app). Trade-offs: exige **Redis externo** (o embutido morre ao escalar pra zero — o free tier do Upstash cobre), um atraso de cold-start na primeira mensagem após ociosidade (ok no Telegram, arriscado pro SLA de 200ms do WhatsApp) e reprocessamento raro se o contêiner cair no meio de um job.

O deploy é um comando só, com um template Bicep (Infraestrutura como Código — `deploy/main.bicep`):

```bash
cp deploy/.env.deploy.example deploy/.env.deploy   # preencha a config de Azure (resource group e região)
az login
make deploy                                        # build da imagem (Docker local) → push pro ghcr.io → bicep → setWebhook do Telegram
```

Guia completo (setup do Upstash, o que o Bicep provisiona, alternativa passo a passo): [deploy/README.md](deploy/README.md).

## Estrutura

Só o que é essencial para rodar, testar e fazer deploy do bot, mais o notebook do
modelo. O portal de documentação renderizado fica em `docs/index.html`; a fonte que o
gera e os scripts de laboratório não fazem parte deste repositório.

```
.
├── Dockerfile              # imagem única: app + redis embutido (ver entrypoint.sh)
├── docker-compose.yml      # `make up` — forma canônica de rodar (app + redis)
├── entrypoint.sh           # sobe redis-server (127.0.0.1, pulado se REDIS_URL externo) → uvicorn
├── .dockerignore            # imagem enxuta e sem segredos (publicada como pacote público no ghcr.io)
├── Makefile                 # `make help` lista todos os atalhos de dev
├── pyproject.toml            # config de ruff (lint/format) e pytest
├── requirements.txt           # dependências de runtime
├── requirements-dev.txt        # + pytest/ruff (dependências de dev)
├── .env.example                 # todas as env vars documentadas — copiar para .env
│
├── deploy/                        # deploy scale-to-zero (IaC) — ver deploy/README.md
│   ├── main.bicep                    # Storage+fila, Container Apps env, KEDA azure-queue scaler
│   ├── deploy.sh                      # orquestra: build local → push ghcr.io → bicep → setWebhook do Telegram
│   └── .env.deploy.example              # config de Azure (segredos herdados do ../.env)
│
├── src/
│   ├── main.py                    # FastAPI: webhooks (valida → submit_job → 200)
│   ├── tasks.py                     # despacho de job: memory (asyncio.Task) ou azure (Storage Queue + worker)
│   ├── config.py                   # pydantic-settings — todas as env vars
│   ├── observability.py             # Langfuse opcional: tokens e custo por chamada, só números
│   ├── messages.py                  # toda a copy de UX (nenhuma string solta no flow/)
│   ├── prompts.py                    # prompt do corretor ENEM (Matriz do INEP; str.format, nunca f-string)
│   ├── rate_limit.py                  # limites diários por aluno (correções e fotos)
│   ├── usage_alerts.py                # alerta de uso ao dono no Telegram a cada N tokens do LLM
│   ├── redis_client.py                 # conexão + idempotência de webhook
│   │
│   ├── channels/                        # IMessagingChannel — canais plugáveis
│   │   ├── interfaces.py                   # contrato agnóstico (InboundMessage, IMessagingChannel)
│   │   ├── factory.py                       # get_channel(name) — troca via CHANNEL_BACKEND
│   │   ├── whatsapp.py                       # WhatsApp Cloud API (Meta)
│   │   ├── telegram.py                        # Telegram Bot API
│   │   ├── markdown.py                         # *negrito*/_itálico_ → formato de cada canal
│   │   └── text_utils.py                        # chunking de mensagem longa
│   │
│   ├── flow/                             # máquina de estados da conversa (Redis)
│   │   ├── states.py                        # FlowState, FlowData, load/save/clear
│   │   └── handlers.py                       # um handler por estado do fluxo
│   │
│   └── correction/                       # OCR + correção por LLM
│       ├── ocr.py                           # Mistral OCR + palavras de baixa confiança
│       ├── pricing.py                        # custo em US$ por chamada (DeepSeek com pico/fora do pico; GD2 e Jev)
│       ├── corrector.py                      # lógica comum de chamada ao provedor
│       ├── interfaces.py                      # contrato ICorrector
│       ├── factory.py                          # get_corrector(provider) — troca via CORRECTION_PROVIDER
│       ├── providers/                           # gemini.py, claude.py, openai_compatible.py (openai/deepseek/maritaca)
│       └── hybrid/                              # CORRECTION_MODE=hibrido ou ambos — ver "Modo híbrido"
│           ├── decision_interfaces.py              # contrato agnóstico IDecisionClient + conversores de perguntas
│           ├── decision_factory.py                 # get_decision_client(provider) — troca via DECISION_PROVIDER
│           ├── decision_providers/                 # gemini_decision.py (padrão) e jev.py (alternativa plugável)
│           ├── features.py, deterministic.py        # medidas do texto (94 colunas), iguais às do treino
│           ├── model.py                              # previsão + calibração (artefatos fora do repo)
│           ├── scoring.py                             # soma exata, portão de nota zero, checklist (17 itens)
│           └── pipeline.py                             # nota do modelo → notas fixas → feedback do LLM
│
├── notebooks/
│   ├── modelo_hibrido.ipynb     # o modelo do modo híbrido refeito do zero (dados → teste → paridade com o bot)
│   ├── perguntas_decisao.md      # as 33 perguntas do modelo de decisão e a coluna de cada uma
│   ├── perguntas_decisao.json     # as mesmas perguntas no formato da API, com a ordem das 38 colunas
│   ├── coletar_decisoes.py         # coleta as respostas (--provedor gemini_decision_2|jev) e monta o CSV do notebook
│   ├── requirements.txt           # dependências do notebook (mesmas versões de numpy/scikit-learn do bot)
│   └── data/                       # Essay-BR (CSV), decisões nas nota mil do AES-ENEM (sem texto) e a licença MIT do corpus
│
├── scripts/
│   └── simulate.py            # REPL de conversa com canal fake — E2E local sem provedor real
│
└── tests/
    └── unit/                     # 181 testes puros — FakeRedis + FakeChannel, sem I/O
```
