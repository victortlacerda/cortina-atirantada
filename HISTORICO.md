# Histórico

Tudo o que foi feito e testado, do mais antigo ao mais recente. "Testado" quer dizer rodado de verdade;
"falso" quer dizer com PLAXIS/Slide simulados (só confere o fluxo, os números não valem).

## Antes deste repositório

### plaxis2d-automacao e slide2-automacao
- Repositórios-base de automação. No PLAXIS 2D 2024.2 (plxscripting, servidor de scripts na porta 10000)
  ficaram **validados**: solo, malha, fases e cálculo de Safety. No Slide 6.0, o cálculo em lote pelo
  `aslidew.exe` (módulo 04) foi **testado no Slide real**.

### cortina-plaxis2d (preliminar de 14/12/2026)
- Cortina de estacões atirantada no PLAXIS 2D 2024.2: casos `cortina_matheus` (2 linhas, MC e HS) e
  `cortina_validacao` (cópia do modelo original do Slide, FS 1,51), extração, interpretação, relatório HTML
  e memória de cálculo (PDF LaTeX, HTML, Word).
- Parâmetros provisórios em PREMISSAS.md.
- **[não testado] no PLAXIS real**: estruturas (placa, interfaces, tirantes, bulbos, carga distribuída), HS e
  protensão. O código tenta várias grafias da API e registra qual funcionou (`modelo_info.json`).
- Teste com plxscripting falso: fluxo completo OK.

### cortina-plaxis2d: otimização (15/12/2026)
- Triagem manual de todas as combinações de tirantes, escolha de 15 por rodada, 2 rodadas, só MC, 1 a 5
  linhas; extração, verificação, correção das reprovadas; ranking mais econômica / equilibrada /
  mais conservadora; custo item por item (preços provisórios); memória da otimização.
- Pode interromper e continuar. `RODAR_TUDO.bat`. Teste com PLAXIS falso OK.

### cortina-slide2 (14/12/2026)
- Mesmo conjunto de casos no Slide 6.0, busca circular e não circular (Path Search + Optimize Surfaces),
  estaca como Micro Pile ou região de concreto ("espelho"), tirantes com bulbo.
- Formato dos suportes mapeado com amostras salvas pelo próprio Slide 6.0 (`docs/amostras_slide/`).
- **Testado no Slide real**: modelo `cortina_validacao_espelho` (não circular) abriu e calculou sem erro.
  FS: Spencer 1,713, GLE 1,722, Bishop 1,482, Janbu 1,501.
- Corrigido: a linha de foco da busca circular (as superfícies não passavam pela cortina).
- Conferido na interface: o Slide 6.0 **não tem Sarma nem Cuckoo Search**; rodam os 9 métodos que ele tem.
- Classificação de superfícies globais (passam abaixo da ficha) e locais; Spencer/GLE governam.
- Sensibilidade (passiva última, sem tirantes). Leitor do `.s01` testado contra um `.s01` real.
- PDF pelo Edge sem cabeça quando o PC não tem LaTeX (este PC não tem).

## Este repositório: generalização (15/12/2026)

Pedido: esquecer os casos específicos e transformar os dois procedimentos em dois programas abertos por .bat,
com todas as entradas informadas pelo usuário e explicadas, tudo o que for adotado/calculado mostrado passo a
passo, várias alternativas de layout, FS e deslocamento sempre, memória sempre.

Feito:
- `cortina/entrada.py`: 15 grupos de entrada com explicação de cada campo; N camadas horizontais genéricas
  (tipo, espessura, γ, c', φ', NSPT, E, ν); E por Teixeira & Godoy quando em branco; k_h por Schmitt;
  NBR 6118 (Ecs), NBR 5629 (T_adm do aço); q_s por Ortigão, Falconi, Costa Nunes (com pressão de injeção),
  "mínimo" ou valor numérico.
- Empuxo de Rankine com coesão e água, diagrama aparente, áreas de influência, ficha por apoio livre com
  FS do passivo, trecho livre pela cunha ativa + folga, bulbo por π·D·L·q_s/FS.
- **Viga de coroamento** (pedido do Victor): "sem viga", "com viga" ou "comparar com e sem". Com viga, a
  1ª linha pode ficar na própria viga (z = h/2, sem longarina) e a viga entra no custo; sem viga, a 1ª linha
  precisa estar a pelo menos `z1_min_sem_viga` do topo. "Comparar" gera as duas famílias e a memória traz a
  tabela comparativa.
- Deslocamento de **toda** alternativa por viga sobre apoio elástico-plástico (Winkler, elementos finitos):
  usado na triagem e no Slide (que não dá deslocamento); no PLAXIS vem do próprio PLAXIS.
- Triagem → Pareto custo × robustez → rodadas no programa → verificação → correção → ranking.
- PLAXIS: modelo genérico com N camadas, fases de escavação camada a camada, tirantes, Safety; extração.
- Slide: `.slim` genérico (camadas, NA, estaca, tirantes ativos/passivos, foco), cálculo pelo `aslidew.exe`,
  leitura do `.s01`, variante pessimista primeiro, bulbo cortado pela superfície identificado.
- Memória de cálculo nova (dados informados, adotados, tensões, triagem, alternativas com FS e δ, passo a
  passo das 3 escolhidas, limitações) em HTML, PDF (LaTeX ou Edge) e Word.
- Interface HTML local (sem dependências): formulário com explicações, tabelas de camadas e sondagem,
  croqui de corte e vista frontal ao vivo, painel de valores calculados, rodar e acompanhar, tabela de
  resultados. Modo terminal e linha de comando.

Testado (15/12/2026, Python 3.12.10 do Windows):
- Triagem do exemplo genérico: 4992 combinações, 1754 fecham à mão em ~0,5 s; deslocamentos ~10–40 s;
  memória HTML/PDF (Edge)/DOCX em ~42 s. **OK** (exemplo em `docs/exemplo_memoria/`).
- `testes/teste_plaxis_falso.py`: fluxo completo com plxscripting falso, 2 rodadas, a 1ª reprovada pelo
  bulbo e corrigida na 2ª, memória gerada. **OK (falso)**.
- `testes/teste_slide_falso.py`: fluxo completo com aslidew falso, com e sem viga; todas reprovadas porque
  o falso devolve uma superfície fixa (esperado); memória gerada. **OK (falso)**.
- Interface HTML: página, croquis e painel de derivados sem erro no console; "Só triagem" roda e mostra a
  tabela com FS, δ, fonte do δ e custo. Servidores do PLAXIS (8765) e do Slide (8766) sobem. **OK**.
- Python do usuário importa `plxscripting` acrescentando o site-packages da distribuição do PLAXIS. **OK**.

Ainda **não** rodado: o programa novo no PLAXIS real e no Slide real (ver ROADMAP).

## Viga de coroamento: 1.ª linha na viga ou abaixo dela (15/12/2026)

Victor notou que a maioria dos aprovados saía sem viga, mas quase toda contenção tem viga de coroamento, e
pediu o caso "com viga no topo e 1.ª linha abaixo dela, em longarina própria".

Feito:
- Padrão passou a ser **com viga**; "sem viga" virou caso especial (o cálculo não dá ganho estrutural à viga,
  então sem viga sempre sai mais barato pelo custo da viga, ~R$ 1.600/m no exemplo com 0,8 × 0,8 m).
- Nova entrada "Com viga: onde fica a 1.ª linha": na viga, abaixo da viga (longarina própria) ou comparar as
  duas (padrão). Nova entrada "distância livre do fundo da viga à 1.ª linha" (0,5 m).
- Com a linha na viga, as demais linhas começam em z1 (antes todas subiam junto, o que penalizava essa
  família); n_linhas conta a linha da viga.
- Descrição das alternativas, memória (tabela por família: sem viga / com viga e linha na viga / com viga e
  linha abaixo) e croqui da interface mostram a família.

Testado: triagem do exemplo genérico com "comparar com e sem": 5088 combinações; sem viga 792 fecham
(mín. R$ 10.226/m), com viga e linha abaixo 792 (R$ 11.826/m), com viga e linha na viga 680 (R$ 15.972/m).
Testes com PLAXIS e Slide falsos OK; interface mostra a nova opção e o croqui.

## Viga de coroamento como apoio no topo (15/12/2026)

Victor achava que a viga entrava no cálculo como travamento do topo e pediu a opção de considerar ou não a
viga como apoio fixo. Nova entrada "Considerar a viga como apoio no topo?":
- **não considerar** (padrão, a favor da segurança: no modelo por metro, no meio de uma cortina longa e reta a
  viga anda junto com as estacas);
- **mola**: k = 384·E·I/(5·L⁴) (biapoiada) ou 384·E·I/L⁴ (biengastada), I = fator · h · b³/12 (fator 0,5 de
  fissuração), L = vão entre pontos travados (cantos, contrafortes, estroncas), ou k informado;
- **apoio fixo**: topo travado na horizontal.
Onde entra: viga sobre apoio elástico (mola no nó do topo, reação na memória); PLAXIS (fixed-end anchor
horizontal no topo, ativada na 1.ª fase; **[não testado]** no PLAXIS real); cálculo manual só com apoio fixo
(o topo recebe p_a·z1/2 e o trecho acima da 1.ª linha vira vão); Slide: o equilíbrio limite não usa rigidez,
então só o deslocamento estimado muda. Croqui mostra o símbolo do apoio.

Testado no exemplo (2 linhas, z1 = 2 m, viga 0,8 × 0,8): mola com L = 30/20/10 m dá k = 43/220/3518 kN/m/m e
quase não muda o deslocamento (a protensão já empurra o topo contra o solo); apoio fixo reduz T1 de 183 para
131 kN (R no topo 25 kN/m). Testes com PLAXIS e Slide falsos OK.

## Prints dos programas e memória no padrão ABNT (15/12/2026)

Victor sentiu falta de prints do PLAXIS e do Slide (modelo, fases, resultados) e pediu a memória num padrão
técnico tipo ABNT, preto e branco.

Feito:
- `documento.py` reescrito: capa, sumário, lista de figuras e de tabelas, A4 com margens 3/3/2/2 cm,
  Times New Roman 12, espaço 1,5, recuo 1,25 cm, justificado, página no canto superior direito, seções
  numeradas automaticamente (primárias em maiúsculas), "Tabela N –" e "Figura N –" acima e "Fonte:" abaixo,
  tabelas só com traços horizontais, equações numeradas, referências no fim; figuras em tons de cinza.
  Vale para HTML, PDF (Edge) e Word (o sumário do Word é um campo: botão direito > Atualizar campo).
- Croquis e gráficos em preto e branco (hachuras e tipos de linha, fonte serifada): `estilo_fig.py`.
- `figuras_programa.py`: para cada caso calculado, desenho do modelo, das fases (PLAXIS) e dos resultados
  (deslocamento e momento por fase, forças nos tirantes, recalque; no Slide, superfícies críticas e FS por
  método). PLAXIS: o Output exporta imagens de fases e do mecanismo da Safety **[não testado]**. Slide:
  captura de tela do Slide (modelo) e do SlideInterpret (resultado) das alternativas escolhidas.
- Teste real no Slide 6.0 (exemplo genérico, 2 linhas, 120 combinações, 2 no Slide, 1 aprovada com
  FS 1,639): as telas do Slide (modelo) e do SlideInterpret (Spencer, buscas circular e não circular)
  entraram na memória. A captura usa PrintWindow, então funciona mesmo com outra janela na frente, e escolhe
  Spencer na caixa de métodos. Exemplo em `docs/exemplo_memoria_slide/`.
- Slide sempre aberto por `C:\Users\User\Desktop\Slide\Slide.exe` (campo `slide_exe`, configurável). Essa
  cópia não tem `htmlayout.dll`: o programa põe a instalação de Program Files no PATH só do processo, sem
  copiar nada.
- Sem alternativa aprovada, a memória mostra o passo a passo da reprovada com maior margem; alternativa
  repetida entre as escolhas aponta para a seção onde já está.
- Retomada: entradas mudaram → casos antigos vão para `anterior_<data>`; alternativas corrigidas de uma
  execução anterior são recalculadas à mão ao retomar (antes ficavam de fora da memória).
- Referências (NBR 5629, NBR 6118, Hachich et al., Ortigão, Rankine, Schmitt, manuais do PLAXIS e do Slide):
  conferir as edições antes de emitir.

## Fellenius e Bishop só na busca circular (15/12/2026)
Victor perguntou se o app usava métodos só de círculo em superfície não circular. O FS que governa já era só
Spencer/GLE (válidos nos dois tipos), mas a tabela e o gráfico de FS por método mostravam Fellenius e Bishop
simplificado também na busca não circular (no teste real: Fellenius 0,85 e Bishop 0,03, sem sentido). Agora
esses dois só aparecem na busca circular (`SO_CIRCULAR` em `slide/motor.py`).

## Figuras coloridas (15/12/2026)
Victor esclareceu: preto e branco é só o texto, os títulos e a formatação. Gráficos, croquis, prints e
legendas voltaram a ser coloridos (croquis com as cores originais; camadas em tons de terra, estaca rosa,
tirantes azuis, cunha ativa vermelha e passiva verde nos desenhos do PLAXIS/Slide; curvas em cores; telas do
Slide e do SlideInterpret em cores). A memória não converte mais as imagens para cinza.

## PLAXIS fechou perto do fim; painel de progresso (15/12/2026)
O exemplo Cortina_matheus parou às 15:53 ao começar o caso alt_2L_f458cf_HS (18 alternativas MC e HS
já calculadas). Não houve erro do PLAXIS nem do Python registrado no Windows; no mesmo minuto o app do
Claude se atualizou e reiniciou. A interface que calculava era uma cópia do programa aberta pelo Claude
em segundo plano na mesma porta 8765 (o Windows deixava duas na mesma porta), e o PLAXIS tinha sido aberto
por ela pelo botão "Abrir o PLAXIS": quando o app reiniciou, os dois fecharam juntos, sem deixar registro.

Corrigido:
- A porta da interface agora é exclusiva: se já houver um programa nela, o novo usa a próxima.
- O botão "Abrir o PLAXIS" abre o PLAXIS fora da árvore do programa: se a janela do programa fechar, o
  PLAXIS continua aberto.
- Todo o registro vai também para `resultados/<projeto>/execucao.log`, com hora.
- Painel de progresso na interface: etapa, rodada, alternativa N de M, o que está fazendo agora (montando
  e calculando as fases, lendo o Output, buscas do Slide), tempo decorrido, média por alternativa,
  estimativa do que falta e hora prevista do fim. Na etapa 2 mostra quantas alternativas faltam.
- Se a janela do programa fechar, a página avisa e diz para rodar de novo (retoma do caso onde parou).

## Retomada refazia a rodada 2 com outras alternativas (15/12/2026)
Ao rodar de novo o Cortina_matheus, a rodada 1 foi lida do disco, mas a rodada 2 começou do zero com
alternativas diferentes: as 8 já calculadas antes (alt_1L_704ae8 … alt_1L_6a8459) eram tratadas como
"já vistas" e trocadas por outras. Agora só conta como vista a alternativa que passou nesta execução;
as do histórico voltam à fila e são lidas do disco.

## Abrir projeto de qualquer pasta (15/12/2026)
A lista "Abrir projeto salvo" mostra os .json da pasta `projetos/` (e os exemplos); nada fica guardado no
navegador. Novo botão "Abrir arquivo..." abre o explorador de arquivos para escolher um .json em qualquer
pasta; "Salvar projeto" grava em `projetos/` e ele passa a aparecer na lista.

## Lista de 17/12/2026: tirantes, Slide, memória e interface
- **Correção (E1):** a carga admissível da cordoalha usava f_ptk. Agora é T_adm = 0,9 · f_yk · A / FS com
  f_yk = 0,9 · f_ptk = 1.710 MPa (CP-190 RB): 12,7 mm dá 86,8 kN (permanente, FS 1,75) e 101,3 kN
  (provisório, FS 1,50). Antes dava 96,4 kN. Projetos já calculados são arquivados na próxima execução.
- Tirante **provisório ou permanente** (FS do aço 1,50 / 1,75). O campo FS_aco saiu; projetos antigos com
  FS 1,5 abrem como provisório.
- **Barra ou cordoalha** (ou comparar as duas). Catálogo Solotrat em `cortina/catalogo_tirantes.py`
  (barras, fios e cordoalhas, provisório e permanente). Barra automática: a de menor carga de trabalho que
  atende T (empate: a mais leve), só numa família se escolhida; ou uma barra fixa. EA = A · 206 GPa, custo
  por kg (`pr_barra_kg`). Botão "Tabela de tirantes" abre a tabela formatada com filtros (`/static/tirantes.html`).
- Slide: coluna "T_adm aço (tensile capacity no Slide)"; prints das tabelas **Material Properties** e
  **Support Properties** do Info Viewer do SlideInterpret (copiadas do próprio Slide e transformadas em
  imagem; testado no Slide 6.0). Estaca como "volume de concreto (c e φ)" (padrão c = 5000 kPa, φ = 45°,
  troca o antigo "espelho") ou "volume de concreto (infinite strength)".
  **[não testado / pendente]** Infinite Strength e aderência Material Dependent: o formato do .slim não é
  documentado e as tentativas foram recusadas pelo aslidew; falta um .slim de exemplo salvo pelo Slide.
- Listas suspensas: modelos do PLAXIS (MC, HS, MC e HS), malha (very coarse a very fine); caixas de marcar
  nas listas de alternativas (linhas, s, α, q_s, folgas, aço extra), com "outros valores" onde vale número livre.
- Memória para decisão: as três escolhas são sempre alternativas diferentes (antes equilibrada e
  conservadora podiam repetir); geometrias iguais contam uma vez; "Quadro de decisão" com as três, mais 3
  de cada tipo e a melhor de cada caso comparado (viga e aço), com passo a passo da melhor de cada caso.
  A seleção para o programa leva pelo menos uma alternativa de cada caso comparado.
- Equações principais em LaTeX numeradas (empuxo, diagrama aparente, T, T_adm, n, cunha, q_s, L_b, ficha).
- Programas separados: o do PLAXIS não fala do Slide e vice-versa (ajudas, memória, limitações, rodapé);
  recalque e R_inter só no PLAXIS. Seção 2 da memória numerada 2.1, 2.2… (a referência à "seção 11" sumiu).
- Testes falsos do PLAXIS, do Slide e novo `teste_barra_falso.py` (barra × cordoalha, provisório,
  volume de concreto): OK.

## Campos do tirante só quando valem (17/12/2026)
- Os campos de cordoalha (tipo, módulo, mínimo/máximo, preço) só aparecem com cordoalha ou comparar; os de
  barra só com barra ou comparar. A memória lista só os que valem.
- "Barra: fabricante / aço" e "Barra: escolher uma barra específica" viraram um campo só, "Barra: como
  escolher": automática em todo o catálogo, automática só num fabricante/aço, ou uma barra fixa.

## Terreno atrás da cortina, vista 3D e cotas no desenho (22/12/2026)
- Tipos de terreno escolhidos por figura (horizontal, inclinado sem fim, inclinado e horizontal, horizontal +
  inclinado + horizontal, dois taludes com berma, descendo e horizontal, poligonal), os mesmos do solo grampeado
  (`cortina/terreno.py` + `interface/terrenos.js`).
- Cálculo manual: Rankine com talude pelo ω equivalente na cunha ativa (Ka,h = Ka · cos ω), terreno descendo com
  ω = 0, e conferência pela cunha de tentativa (Coulomb/Culmann) com o terreno real: se a cunha empurra mais,
  o diagrama de σ'a é multiplicado por f = P'a,C / P'a (degrau e terreno quebrado não ficam contra a segurança).
  O tirante que sairia acima do terreno é descartado. Repouso no método da viga sobre apoio elástico:
  máx(K0, Ka,h).
- Modelos: Slide (contorno, regiões, cargas e grelha seguem o terreno), PLAXIS (regiões recortadas pelo terreno,
  carga em cada trecho, Gravity loading quando o terreno não é horizontal), GEO5 Slope Stability (terreno e
  superfície inicial) e GEO5 Sheeting Check (terreno de forma geral, como na cortina em balanço; não testado no GEO5 real).
- Memória: terreno, ω equivalente e a conferência da cunha na seção 4; corte com o terreno; vista 3D de cada
  solução (estacas, trecho livre e bulbo, viga de coroamento).
- Tela: figuras do terreno, corte com o terreno, cotas editáveis em verde (H, ficha, q, ω, h, a, b, α) e vista 3D
  que gira com o mouse.
- Testes falsos: novo `teste_terreno_falso.py` (empuxo, Slide e PLAXIS com terreno) e os anteriores.

- 23/12/2026: empuxo ativo mínimo σ'a,min = 0,20·(q + σ'v) no cálculo manual (campo "sigma_a_min", padrão 0,20, como o Minimum dimensioning pressure do GEO5; 0 desliga), aprovado pelo Victor. Comparado ao Ta,z do Sheeting Check nas mesmas profundidades: horizontal 1,00; inclinado 0,99; sobe e desce 1,00; degrau 0,98; berma 1,05. PLAXIS real com terreno: inclinado 25°/2 m com q = 10 OK (FS 1,69); degrau de 2 m colapsa na fase inicial (LogInfo 111), agora conferida.

- 25/12/2026: sondagem SPT importada de planilha .xlsx, com botão para baixar a planilha padrão (planilha_ensaios.py, o mesmo arquivo dos apps de CPT). Teste: testes/teste_planilha_ensaios.py.
