# cortina-atirantada

**GEO5 2024:** também há o programa do GEO5 (`PROGRAMA_GEO5.bat`). Como ele se conecta ao GEO5 (sem API: GEO5 XML + automação da janela em Python) está em [GEO5.md](GEO5.md).

Dois programas para projetar **cortina de estacas atirantada**, um para o **PLAXIS 2D** e outro para o
**Slide2 (6.0)**. Você preenche os dados do caso numa página HTML (ou no terminal), o programa dimensiona à
mão todas as combinações de layout (número de linhas, cota da 1ª linha, espaçamento, inclinação, comprimentos,
q_s, com ou sem viga no topo…), escolhe as melhores, monta o modelo no programa, roda, lê os resultados,
corrige as reprovadas e entrega:

- **fator de segurança e deslocamento de toda alternativa** (FS do programa; deslocamento do PLAXIS ou, no
  Slide e na triagem, de uma viga sobre apoio elástico);
- ranking: mais econômica, equilibrada e mais conservadora;
- **memória de cálculo** passo a passo em HTML, PDF e Word, com croquis.

Generaliza os pacotes `cortina-plaxis2d` e `cortina-slide2` (casos matheus/validação/espelho ficaram de fora).
Histórico completo em [HISTORICO.md](HISTORICO.md), próximos passos em [ROADMAP.md](ROADMAP.md).

## Como usar

1. Uma vez: `windows\INSTALAR_DEPENDENCIAS.bat` (numpy, matplotlib, shapely, python-docx, openpyxl).
2. Dê dois cliques em **`PROGRAMA_PLAXIS.bat`** ou **`PROGRAMA_SLIDE.bat`**. Abre o navegador em
   `http://127.0.0.1:8765` (PLAXIS) ou `:8766` (Slide).
3. Preencha de cima para baixo. Cada campo tem explicação; à direita, o croqui em escala acompanha o que você
   digita e o painel "Calculado pelo programa" mostra cada valor adotado com a fórmula.
4. **Só triagem** (sem o programa, ~1 min): dimensiona, estima deslocamentos e gera a memória.
   **Rodar no PLAXIS 2D / Slide**: faz tudo e roda o software.
   - PLAXIS: clique em "Abrir o PLAXIS com o servidor de scripts" (ou deixe aberto com o servidor ativo).
     A senha do servidor pode ir no campo da página, na variável `PLAXIS_PASSWORD` ou em
     `windows\senha_plaxis.txt` (nunca é gravada no projeto nem no GitHub).
   - Slide: indique o caminho do `aslidew.exe` do Slide 6.0 no grupo "14. Slide".
5. Resultados em `resultados\<projeto>_<programa>\`: `triagem.csv`, `analisadas.json`, `resumo.json`,
   croquis e `memoria\memoria_de_calculo.{html,pdf,docx}`. Pode interromper: ao rodar de novo continua.

Sem navegador: `windows\PLAXIS_TERMINAL.bat` / `windows\SLIDE_TERMINAL.bat` perguntam tudo no terminal.
Linha de comando: `python programa_plaxis.py --projeto exemplos\exemplo_generico.json [--so-triagem]`.

## Entradas (todas informadas pelo usuário)

Identificação; escavação H e sobrecarga; nível d'água; **camadas de solo** (tipo, espessura, γ, c', φ', NSPT,
E opcional, ν); sondagem (digitada ou importada da planilha padrão .xlsx, que se baixa na própria seção); estaca (diâmetro, espaçamento, fck, M_Rd); **viga de coroamento (com viga é o padrão;
1.ª linha na viga ou abaixo dela em longarina própria; sem viga como caso especial)**; tirantes (linhas, cotas, vão, inclinação, cordoalhas, protensão); bulbo (diâmetro,
**pressão de injeção**, correlação de q_s, FS do bulbo); trecho livre (cunha ativa 45°+φ/2 e folgas);
ficha (**FS do passivo**, folga); critérios de aceitação (FS mínimo, δ/H); preços unitários; opções do PLAXIS
ou do Slide. Quando um campo fica em branco (ex.: E), o programa adota uma correlação e mostra o cálculo.

## Estrutura

| Pasta/arquivo | Conteúdo |
|---|---|
| `programa_plaxis.py`, `programa_slide.py` | entrada dos dois programas |
| `cortina/entrada.py` | todos os campos, ajudas, valores padrão e derivados |
| `cortina/perfil.py`, `manual.py`, `qs.py`, `viga.py` | empuxos, dimensionamento manual, q_s, viga sobre apoio elástico |
| `cortina/alternativas.py`, `fluxo.py` | triagem, Pareto, rodadas, correção e ranking |
| `cortina/plaxis/` | modelo, cálculo e extração no PLAXIS 2D (plxscripting) |
| `cortina/slide/` | geração do `.slim`, cálculo pelo `aslidew.exe` e leitura do `.s01` |
| `cortina/memoria.py`, `documento.py`, `croquis.py` | memória de cálculo e desenhos |
| `cortina/servidor.py`, `interface/` | servidor local e página HTML |
| `testes/` | testes com PLAXIS e Slide falsos (`windows\TESTES_SEM_PROGRAMAS.bat`) |
| `docs/` | amostras de `.slim` do Slide 6.0 e exemplo de memória |

## Limitações (resumo)

Terreno e camadas horizontais, NA único; deslocamento da triagem/Slide por viga elástica (estimativa);
o equilíbrio limite do Slide não usa rigidez nem etapas. Itens do PLAXIS marcados **[não testado]** e a
primeira rodada real dos dois programas estão no [ROADMAP.md](ROADMAP.md).
