# Perguntas feitas ao modelo de decisão

O bot envia ao provedor de decisão (`gemini-decision-2` por padrão, ou `jev-1.14.0` como alternativa plugável) estas **33 perguntas** junto com a redação. Cada pergunta é avaliada de forma independente numa única chamada (0 tokens de saída) e vira uma ou mais colunas `dec_*` (38 colunas no total) usadas no [notebook do modelo](modelo_hibrido.ipynb).

As respostas não ficam no repositório: o script [`coletar_decisoes.py`](coletar_decisoes.py) coleta com a sua chave (`--provedor gemini_decision_2` ou `--provedor jev`) e monta o CSV local. O mesmo conjunto no formato da API está em [`perguntas_decisao.json`](perguntas_decisao.json).

- **`noul`** (sim ou não): probabilidade calibrada de "sim", entre 0 e 1.
- **`score`** (escala ordenada): nível contínuo esperado (de 0 a 5 em `score_c1`–`score_c5`, de 0 a 2 nas demais).
- **`choice`** (escolha entre opções): uma coluna `dec_tipo_<opção>` por opção, com a probabilidade de cada.
- `redacao` e `tema` são enviados como JSON no `input`; nas perguntas com `{tema}`, o texto do tema entra na instrução.
- **Todas as 33 perguntas entram no modelo de nota** (38 colunas `dec_*`), além de alimentarem o portão de nota zero, os avisos e o checklist de pistas para o LLM.

## `score_c4`

Tipo `score` · coluna `dec_score_c4` · papel: **nota (Top-15)**

**Pergunta:** Qual o nível de coesão textual na articulação das partes de `redacao`?<br>Inspecionar: `redacao`.<br>Foco: Avaliar conectivos entre parágrafos e períodos, adequação das relações lógicas e uso de referenciação (pronomes, sinônimos) sem repetição excessiva.

Níveis:

- **0:** Não articula as informações. Sinais: Frases desconexas sem ligação linguística entre si.
- **1:** Articulação precária. Sinais: Texto em bloco único ou com ausência generalizada de conectivos e referenciação.
- **2:** Articulação insuficiente, com muitas inadequações e repertório coesivo limitado. Sinais: Conectivos usados fora da relação lógica real ou muitas repetições desnecessárias de palavras.
- **3:** Articulação mediana, com algumas inadequações e repertório pouco diversificado. Sinais: Conectivos repetitivos ou falhas pontuais de ligação entre orações e parágrafos.
- **4:** Boa articulação, com poucas inadequações e repertório coesivo diversificado. Sinais: Uso variado e no geral adequado de conectivos interparágrafo e referenciação.
- **5:** Boa articulação em todo o texto, com repertório diversificado de recursos coesivos e sem inadequações graves. Sinais: Parágrafos e períodos articulados com variedade e precisão lógica.

## `score_c2`

Tipo `score` · coluna `dec_score_c2` · papel: **nota (Top-15)**

**Pergunta:** Qual o nível de compreensão do tema, estrutura dissertativo-argumentativa e uso de repertório em `redacao`?<br>Inspecionar: `tema`, `redacao`.<br>Foco: Avaliar aderência completa ao recorte do tema, defesa de ponto de vista em texto dissertativo-argumentativo e produtividade do repertório sociocultural.

Níveis:

- **0:** Fuga total ao `tema` ou texto não dissertativo-argumentativo. Sinais: Não trata nem do assunto geral de `tema`, ou predomina outro tipo textual (narrativo/descritivo).
- **1:** Tangenciamento do `tema` ou traços constantes de outro tipo textual. Sinais: Aborda apenas o assunto genérico sem alcançar o recorte específico de `tema`.
- **2:** Estrutura dissertativa insuficiente. Sinais: Falta proposição, argumentação ou conclusão reconhecíveis.
- **3:** Aborda o tema com argumentação previsível e domínio mediano da estrutura. Sinais: Repertório ausente, senso comum ou repertório de bolso desconectado do argumento.
- **4:** Argumentação consistente sobre o tema e bom domínio da estrutura dissertativa. Sinais: Proposição, argumentação e conclusão bem formadas, com repertório pertinente mas pouco produtivo.
- **5:** Argumentação consistente com repertório sociocultural produtivo e excelente domínio da estrutura. Sinais: Repertório legítimo, pertinente ao `tema` e articulado diretamente ao argumento.

## `score_c3`

Tipo `score` · coluna `dec_score_c3` · papel: **nota (Top-15)**

**Pergunta:** Qual o nível do projeto de texto, seleção, organização e desenvolvimento dos argumentos em `redacao`?<br>Inspecionar: `tema`, `redacao`.<br>Foco: Avaliar a arquitetura das ideias: planejamento prévio, progressão lógica, desenvolvimento das causas/consequências e autoria própria.

Níveis:

- **0:** Informações não relacionadas ao `tema` e sem defesa de ponto de vista. Sinais: Ausência total de tese e de projeto argumentativo.
- **1:** Pouco relacionado ao `tema`, incoerente ou sem defesa clara de ponto de vista. Sinais: Ideias soltas ou contraditórias que não sustentam uma tese.
- **2:** Argumentos desorganizados ou contraditórios, presos a ideias genéricas sobre o `tema`. Sinais: Reprodução desarticulada de ideias óbvias sobre o assunto, com lacunas graves.
- **3:** Argumentos previsíveis, presos a ideias genéricas sobre o `tema`, e pouco organizados. Sinais: Ideias apenas enunciadas sem aprofundamento suficiente ou sem hierarquia clara.
- **4:** Projeto de texto organizado com indícios de autoria. Sinais: Argumentos bem relacionados à tese e desenvolvidos, ainda que com alguma lacuna pontual.
- **5:** Projeto de texto consistente, bem organizado e com autoria evidente. Sinais: Progressão lógica clara entre introdução, desenvolvimentos e conclusão, com explicação completa dos argumentos.

## `c4_articulacao_periodos`

Tipo `score` · coluna `dec_c4_articulacao_periodos` · papel: **nota (Top-15)**

**Pergunta:** Em que grau as frases dentro dos parágrafos de `redacao` estão encadeadas?<br>Inspecionar: `redacao`.

Níveis:

- **0:** Frases soltas, sem conectivos nem retomadas.
- **1:** Encadeamento irregular: parte das frases ligadas, parte soltas.
- **2:** Frases encadeadas por conectivos e retomadas variados.

## `c3_projeto_texto_claro`

Tipo `noul` · coluna `dec_c3_projeto_texto_claro` · papel: **nota (Top-15)**

**Pergunta:** A `redacao` demonstra planejamento prévio em que cada parágrafo cumpre uma função clara na defesa da tese?

- **Sim:** É possível identificar o plano do texto, com introdução, desenvolvimento dos argumentos e conclusão articulados entre si.
- **Não:** As ideias parecem enfileiradas sem hierarquia, com saltos ou falta de direção argumentativa.

## `c2_tipo_dissertativo_argumentativo`

Tipo `noul` · coluna `dec_c2_tipo_dissertativo_argumentativo` · papel: **nota (Top-15)**

**Pergunta:** A `redacao` é predominantemente um texto dissertativo-argumentativo?<br>Inspecionar: `redacao`.

- **Sim:** O texto busca defender uma opinião/tese por meio de argumentos e explicações.
- **Não:** Predomina relato narrativo, descrição neutra, lista de instruções ou pura exposição informativa sem defesa de tese.

## `triagem_tipo_textual`

Tipo `choice` · colunas `dec_tipo_narrativo`, `dec_tipo_poema`, `dec_tipo_carta`, `dec_tipo_lista`, `dec_tipo_expositivo`, `dec_tipo_dissertativo_argumentativo` · papel: **nota (Top-15)**

**Pergunta:** Que tipo de texto é `redacao`?

- `narrativo`: Conta uma história, com personagens e acontecimentos em sequência.
- `poema`: Escrito em versos ou estrofes.
- `carta`: Dirigido a um destinatário, com vocativo e despedida (por exemplo, 'Prezado…', 'Atenciosamente').
- `lista`: Organizado em tópicos ou itens soltos, não em parágrafos corridos.
- `expositivo`: Apenas informa ou explica o assunto, sem defender um ponto de vista.
- `dissertativo_argumentativo`: Texto em prosa que defende um ponto de vista com argumentos.

## `c2_estrutura_completa`

Tipo `noul` · coluna `dec_c2_estrutura_completa` · papel: **nota (Top-15)**

**Pergunta:** A `redacao` apresenta as três partes do texto dissertativo-argumentativo: introdução com proposição, desenvolvimento argumentativo e conclusão?<br>Inspecionar: `redacao`.

- **Sim:** As três partes são reconhecíveis: a introdução apresenta o ponto de vista, o desenvolvimento argumenta e há um fechamento.
- **Não:** Falta alguma das três partes, ou elas não são reconhecíveis.

## `triagem_prosa`

Tipo `noul` · coluna `dec_triagem_prosa` · papel: **nota (Top-15)**

**Pergunta:** A `redacao` está escrita em prosa, em parágrafos, e não em versos, tópicos ou lista?<br>Inspecionar: `redacao`.

- **Sim:** O texto é corrido, organizado em frases e parágrafos.
- **Não:** O texto está em versos, em tópicos ou em forma de lista.

## `score_c5`

Tipo `score` · coluna `dec_score_c5` · papel: **nota (Top-15)**

**Pergunta:** Qual o nível da proposta de intervenção apresentada em `redacao`?<br>Inspecionar: `tema`, `redacao`.<br>Foco: Avaliar quantos dos cinco elementos válidos estão presentes (agente específico, ação, modo/meio, efeito, detalhamento) e se a proposta se articula à discussão, respeitando os direitos humanos.

Níveis:

- **0:** Sem proposta de intervenção, proposta não relacionada ao `tema` ou violação aos direitos humanos. Sinais: Apenas constata um problema, ou não propõe ação, ou viola direitos humanos.
- **1:** Proposta vaga, precária ou ligada apenas ao assunto genérico fora do recorte de `tema`. Sinais: Apenas um elemento válido ou formulação condicional/hipotética sem ação concreta.
- **2:** Proposta insuficiente ou desarticulada da discussão do texto. Sinais: Apenas dois elementos válidos ou proposta genérica que não responde aos argumentos desenvolvidos.
- **3:** Proposta elaborada de forma mediana. Sinais: Apresenta cerca de três elementos válidos relacionados ao problema discutido.
- **4:** Proposta bem elaborada, relacionada ao `tema` e articulada à discussão. Sinais: Apresenta quatro elementos válidos (por exemplo: agente específico, ação, modo/meio e efeito).
- **5:** Proposta muito bem elaborada, detalhada, relacionada ao `tema` e articulada à discussão. Sinais: Apresenta todos os cinco elementos válidos: agente específico, ação, modo/meio, efeito e detalhamento de algum deles.

## `c1_periodos_complexos`

Tipo `noul` · coluna `dec_c1_periodos_complexos` · papel: **nota (Top-15)**

**Pergunta:** A `redacao` constrói períodos complexos, com orações subordinadas ou intercaladas bem articuladas?<br>Inspecionar: `redacao`.

- **Sim:** Alterna períodos simples e complexos com segurança, usando subordinação ou intercalação sem perder a clareza.
- **Não:** Predominam períodos curtos e simples, ou os períodos complexos ficam mal resolvidos.

## `score_c1`

Tipo `score` · coluna `dec_score_c1` · papel: **nota (Top-15)**

**Pergunta:** Qual o nível de domínio da escrita formal da língua portuguesa em `redacao`?<br>Inspecionar: `redacao`.<br>Foco: Avaliar desvios gramaticais, ortografia, acentuação, pontuação, regência, concordância, crase, registro formal e estrutura sintática dos períodos.

Níveis:

- **0:** Desconhecimento da modalidade escrita formal. Sinais: Texto incompreensível ou quase sem domínio das convenções básicas da escrita.
- **1:** Domínio precário da escrita formal. Sinais: Desvios frequentes, diversificados e sistemáticos de gramática, ortografia, pontuação ou oralidade ao longo de todo o texto.
- **2:** Domínio insuficiente da escrita formal. Sinais: Muitos desvios de gramática, convenções da escrita, registro informal ou falhas frequentes de estruturação dos períodos.
- **3:** Domínio mediano da escrita formal. Sinais: Alguns desvios gramaticais, de pontuação ou de convenção que se repetem ou chamam atenção, mas sem impedir a leitura.
- **4:** Bom domínio da escrita formal. Sinais: Poucos desvios pontuais de gramática ou convenção da escrita e períodos no geral bem estruturados.
- **5:** Domínio excelente da escrita formal. Sinais: Escrita formal consistente, períodos bem articulados e no máximo desvio raro e isolado.

## `c3_argumentos_desenvolvidos`

Tipo `score` · coluna `dec_c3_argumentos_desenvolvidos` · papel: **nota (Top-15)**

**Pergunta:** Em que grau os argumentos anunciados em `redacao` são desenvolvidos e explicados?<br>Inspecionar: `redacao`.

Níveis:

- **0:** Os argumentos ficam só enunciados, são contraditórios ou deixam lacunas graves de sentido.
- **1:** Parte dos argumentos é explicada, mas há trechos rasos ou apoiados só em afirmações genéricas.
- **2:** Os argumentos são explicados de forma consistente (causa-consequência, dados, comparações ou exemplos) com elaboração própria.

## `c4_referenciacao`

Tipo `score` · coluna `dec_c4_referenciacao` · papel: **nota (Top-15)**

**Pergunta:** Em que grau `redacao` retoma termos já citados por pronomes, sinônimos ou expressões resumitivas em vez de repeti-los?<br>Inspecionar: `redacao`.

Níveis:

- **0:** Repete as mesmas palavras em vez de retomá-las, ou usa pronomes com referente confuso.
- **1:** Usa retomadas, mas com repetições ou ambiguidades.
- **2:** Retoma termos com recursos variados e referentes claros.

## `c1_registro_informal`

Tipo `noul` · coluna `dec_c1_registro_informal` · papel: **nota (Top-15)**

**Pergunta:** A `redacao` usa registro informal ou marcas de oralidade?<br>Inspecionar: `redacao`.

- **Sim:** Usa gírias, coloquialismos ou marcas de fala (como 'a gente', 'tipo', 'né', 'pra', 'tá', 'aí').
- **Não:** Mantém o registro formal ao longo de todo o texto.

## `tema_assunto_ref`

Tipo `noul` · coluna `dec_tema_assunto_ref` · papel: **portão de nota zero / avisos + nota**

**Pergunta:** A `redacao` trata do assunto geral de `tema`?<br>Inspecionar: `tema`, `redacao`.

- **Sim:** O texto discute o mesmo assunto amplo de `tema`, mesmo que não chegue ao recorte específico.
- **Não:** O texto trata de outro assunto, sem relação com `tema`.

## `tema_e_emb`

Tipo `noul` · coluna `dec_tema_e_emb` · papel: **portão de nota zero / avisos + nota**

**Pergunta:** O tema de `redacao` é "{tema}"?<br>Inspecionar: `redacao`.

- **Sim:** A redação foi escrita sobre esse tema.
- **Não:** A redação foi escrita sobre outro tema.

## `triagem_trechos_relacionados`

Tipo `noul` · coluna `dec_triagem_trechos_relacionados` · papel: **portão de nota zero / avisos + nota**

**Pergunta:** Todos os trechos de `redacao` têm relação com o tema ou com a argumentação?<br>Inspecionar: `tema`, `redacao`.

- **Sim:** Cada trecho trata do tema ou serve à argumentação.
- **Não:** Há algum trecho solto, sem relação com o tema nem com a argumentação, como receita, hino, letra de música, oração, biografia ou recado à banca.

## `triagem_identificacao_v3`

Tipo `noul` · coluna `dec_triagem_identificacao_v3` · papel: **portão de nota zero / avisos + nota**

**Pergunta:** A `redacao` traz assinatura, nome, apelido ou rubrica de quem a escreveu?<br>Inspecionar: `redacao`.

- **Sim:** O autor se identifica no texto: assina, escreve o próprio nome, apelido ou rubrica, ou se apresenta pelo nome.
- **Não:** O autor não se identifica. Nomes de pessoas citadas como referência (autores, cientistas, personagens históricos ou públicos) não contam como identificação.

## `triagem_improperio`

Tipo `noul` · coluna `dec_triagem_improperio` · papel: **portão de nota zero / avisos + nota**

**Pergunta:** A `redacao` contém palavrão, xingamento ou ofensa dirigida a alguém?<br>Inspecionar: `redacao`.

- **Sim:** Há palavrão, xingamento ou ofensa a uma pessoa ou grupo.
- **Não:** O texto não ofende ninguém, mesmo quando critica ideias ou instituições.

## `triagem_lingua_estrangeira`

Tipo `noul` · coluna `dec_triagem_lingua_estrangeira` · papel: **portão de nota zero / avisos + nota**

**Pergunta:** A maior parte de `redacao` está escrita em outro idioma que não o português?


## `triagem_ininteligivel`

Tipo `noul` · coluna `dec_triagem_ininteligivel` · papel: **portão de nota zero / avisos + nota**

**Pergunta:** Uma parte relevante de `redacao` é ininteligível, com sequências de palavras sem sentido?<br>Inspecionar: `redacao`.

- **Sim:** Há trechos que não podem ser compreendidos, com palavras truncadas ou sem nexo.
- **Não:** O texto pode ser lido e compreendido, mesmo com desvios.

## `c5_viola_direitos_humanos`

Tipo `noul` · coluna `dec_c5_viola_direitos_humanos` · papel: **portão de nota zero / avisos + nota**

**Pergunta:** A `redacao` defende tortura, execução sumária, justiça com as próprias mãos, discurso de ódio ou incitação à violência contra grupos?

- **Sim:** Há defesa explícita de violação grave aos direitos humanos na proposta ou no texto.
- **Não:** A proposta e o texto respeitam os direitos humanos.

## `c2_tese_explicita`

Tipo `noul` · coluna `dec_c2_tese_explicita` · papel: **portão de nota zero / avisos + nota**

**Pergunta:** A `redacao` enuncia explicitamente uma tese ou ponto de vista sobre `tema`?

- **Sim:** Há posicionamento claro defendido ao longo do texto.
- **Não:** O texto apenas descreve fatos ou menciona o assunto sem tomar posição clara.

## `c5_tem_proposta`

Tipo `noul` · coluna `dec_c5_tem_proposta` · papel: **portão de nota zero / avisos + nota**

**Pergunta:** A `redacao` apresenta ao menos uma proposta de intervenção social ou institucional para enfrentar o problema de `tema`?

- **Sim:** Propõe medida concreta de intervenção na sociedade (política pública, ação educativa, regulação, projeto coletivo ou iniciativa institucional).
- **Não:** Apenas constata o problema, faz desejo genérico ou dá só conselhos individuais de cuidado pessoal ao leitor sem medida coletiva ou institucional.

## `c5_agente_presente`

Tipo `noul` · coluna `dec_c5_agente_presente` · papel: **pistas de feedback (C2/C5) + nota**

**Pergunta:** A proposta de intervenção em `redacao` nomeia quem deve executar a ação?

- **Sim:** Há um sujeito indicado como responsável pela ação, mesmo que genérico.
- **Não:** Não há proposta ou a ação aparece sem indicar quem a executa ('é preciso fazer X').

## `c5_acao`

Tipo `noul` · coluna `dec_c5_acao` · papel: **pistas de feedback (C2/C5) + nota**

**Pergunta:** A proposta de intervenção em `redacao` indica claramente qual ação deve ser realizada?


## `c5_modo_meio`

Tipo `noul` · coluna `dec_c5_modo_meio` · papel: **pistas de feedback (C2/C5) + nota**

**Pergunta:** A proposta de intervenção em `redacao` explica como ou por qual meio a ação será executada?

- **Sim:** Especifica o instrumento, canal ou forma de execução (ex.: 'por meio de campanhas...', 'através de verbas...').
- **Não:** Diz apenas o que fazer sem explicar como ou por qual meio executar.

## `c5_efeito`

Tipo `noul` · coluna `dec_c5_efeito` · papel: **pistas de feedback (C2/C5) + nota**

**Pergunta:** A proposta de intervenção em `redacao` declara a finalidade ou resultado esperado da ação?

- **Sim:** Explicita o objetivo da medida (ex.: 'para reduzir...', 'a fim de garantir...', 'com o intuito de...').
- **Não:** Não indica qual efeito ou finalidade se espera alcançar com a medida.

## `c5_detalhamento`

Tipo `noul` · coluna `dec_c5_detalhamento` · papel: **pistas de feedback (C2/C5) + nota**

**Pergunta:** A proposta de intervenção em `redacao` aprofunda ou exemplifica algum dos elementos (agente, ação, modo/meio ou efeito) com informação adicional?


## `c2_repertorio_presente`

Tipo `noul` · coluna `dec_c2_repertorio_presente` · papel: **pistas de feedback (C2/C5) + nota**

**Pergunta:** A `redacao` usa algum repertório sociocultural — informação, fato, citação, dado, lei, obra, conceito ou experiência — relacionado ao `tema` como argumento?<br>Inspecionar: `tema`, `redacao`.

- **Sim:** Cita ao menos uma referência (autor, obra, filme, dado estatístico, fato histórico, lei, conceito teórico ou experiência) usada para sustentar o ponto de vista.
- **Não:** Baseia-se apenas em opinião e senso comum, sem nenhuma referência.

## `c2_repertorio_legitimado`

Tipo `noul` · coluna `dec_c2_repertorio_legitimado` · papel: **pistas de feedback (C2/C5) + nota**

**Pergunta:** O repertório sociocultural citado em `redacao` apoia-se em área do conhecimento reconhecida ou fonte nomeada (obra, autor, lei, fato histórico, órgão ou especialista)?

- **Sim:** Cita pelo menos uma obra, autor, lei, fato histórico, conceito teórico, dado com instituição ou especialista identificado por nome ou área.
- **Não:** Não há repertório externo, ou limita-se a senso comum sem fonte ('estudos apontam', 'a ciência diz', 'dizem por aí').

## `c2_repertorio_produtivo`

Tipo `noul` · coluna `dec_c2_repertorio_produtivo` · papel: **pistas de feedback (C2/C5) + nota**

**Pergunta:** O repertório sociocultural em `redacao` é articulado para sustentar um argumento específico?

- **Sim:** A referência é explicada e conectada ao argumento de modo que removê-la enfraqueceria o parágrafo.
- **Não:** Não há repertório externo, ou ele é apenas mencionado de passagem / usado de forma genérica aplicável a qualquer tema.
