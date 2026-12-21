# Programa do GEO5 2024 (cortina atirantada)

## Como o app conversa com o GEO5

**Não é MCP e o GEO5 não tem API.** A integração é um **programa Python externo**, que opera o próprio
GEO5 como uma pessoa faria. Ele usa dois recursos que o GEO5 já tem:

1. **GEO5 XML** (*File > Import > GEO5 XML file into data*). O app escreve o modelo completo num arquivo XML no
   formato do GEO5: solos, perfil, geometria, água, sobrecargas, etapas, tirantes ou grampos e análises. Os números
   vão com vírgula e unidade (`"2,50[Length_m]"`), e as opções vão pelos GUIDs do GEO5.
2. **Relatório em texto** (*File > Print document > Save*, tipo *Simple text Unicode UTF-8*). O app lê dessa
   exportação os resultados: deslocamentos, momentos, forças, FS de cada análise e ficha necessária.

Entre os dois, a biblioteca **pywinauto** (automação de janelas do Windows) abre o executável do módulo, aciona
os menus pelo teclado, clica nas etapas ou no botão *Analyze*, preenche os diálogos de arquivo e fecha o GEO5
respondendo "No" ao "salvar?". Assim não ficam cópias de recuperação, e o aviso *Restoring files* não aparece na
próxima vez.

Fluxo de cada alternativa:

```
app (Python) ──gera──> modelo.xml ──File > Import──> GEO5 (módulo)
                                                  │ calcula (etapas / Analyze)
app (Python) <──lê──── relatorio.txt <──Print document > Save──┘
                       + arquivo nativo do GEO5 salvo para conferir
```

## Módulos usados

- **Sheeting Check (.gp2)**: método da viga sobre apoio elástico com a escavação em etapas: escava, instala e protende cada linha de tirantes, até H. Dá deslocamento, momento, força em cada tirante e a estabilidade interna dos tirantes (Kranz).
- **Slope Stability (.gst)**: estabilidade global na escavação final (Spencer, superfície circular e poligonal, com otimização), com a estaca como anti-slide pile e os tirantes como anchors.

A ficha pelo **Sheeting Design** não entra neste app. O Sheeting Design só recebe os dados do Sheeting Check por *Copy data / Paste data*, e os tirantes não vão junto (ele calcularia a cortina como em balanço). Aqui a ficha fica com o cálculo manual, o Sheeting Check e o Slope Stability.

Todos usam o conjunto de configurações **"Brasil"** do GEO5 (*Settings* nº 32: concreto pela NBR 6118-2014). Por
isso cada solo leva também os dados de *Settlement analysis* (módulo oedométrico, Eoed); sem eles, o GEO5 recusa
o XML (erro E514).

## Onde está o código

| Arquivo | O que faz |
|---|---|
| `programa_geo5.py`, `PROGRAMA_GEO5.bat` | abre a interface no navegador (porta 8767) ou roda um projeto salvo (`--projeto x.json`) |
| `cortina/geo5/driver.py` | o "driver": abre o módulo, importa o XML, calcula, exporta o relatório, salva e fecha (pywinauto) |
| `cortina/geo5/sheeting.py` | gera o XML do Sheeting Check e lê o relatório dele |
| `cortina/geo5/talude.py` | gera o XML do Slope Stability (inclusive anti-slide piles, anchors e nails) e lê o relatório |
| `cortina/geo5/motor.py` | o motor do app: monta o caso de cada alternativa, chama os módulos e devolve FS, deslocamentos, forças e as linhas da memória |
| `cortina/geo5/nomes.py` | com o programa GEO5, troca nos textos da tela e da memória os nomes dos outros programas pelos nomes reais do GEO5 |
| `cortina/geo5/modelos/` | modelo exportado do GEO5 com a configuração Brasil, usado como base dos XML |

Cada alternativa calculada fica em `resultados/<projeto>_geo5/casos/<alternativa>/`, com o XML enviado, o relatório
em texto lido, o arquivo nativo do GEO5 (abra no GEO5 2024 com *File > Open*) e `resultados.json`. Uma
alternativa já calculada não volta ao GEO5.

## Como usar

1. GEO5 2024 instalado (o padrão é `C:\Users\User\Desktop\GEO5 2024 EN`; outra pasta: `PROGRAMA_GEO5.bat --geo5 "D:\GEO5 2024 EN"`).
2. `pip install -r requirements.txt` (inclui o `pywinauto`; só Windows).
3. Dois cliques em `PROGRAMA_GEO5.bat`.
4. **Enquanto roda, não mexa nas janelas do GEO5.** O programa usa teclado e mouse virtuais nelas; o resto do
   computador pode ser usado normalmente.

## Validação

Exemplo genérico (cortina de 8 m, 3 camadas). Sheeting Check × método da viga sobre apoio elástico do app: momento de 80 × 83 kN·m/m; força nos tirantes de 71 × 69 kN e 96 × 96 kN. Rodada com 3 alternativas: 466 s no total, cerca de 2,5 min por alternativa.
