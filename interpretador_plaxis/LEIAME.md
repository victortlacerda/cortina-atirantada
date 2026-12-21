# Interpretador rápido do PLAXIS 2D

`INTERPRETAR_PLAXIS.bat` lê uma análise **já calculada** no PLAXIS 2D e entrega só o que o dimensionamento usa:

- **Esforços na estaca/parede** (placa vertical): momento fletor, cortante (= força horizontal na estaca) e normal, por fase;
- **Empuxos**: pressão normal efetiva e total nas interfaces da parede, atrás e na frente, com a resultante E;
- **Tirantes** (se houver): força em cada um, por fase, com a profundidade da cabeça e a inclinação;
- **Deslocamentos**: horizontal da parede, recalque da superfície atrás e |u| máximo do modelo;
- **FS (ΣMsf)** das fases de segurança, se houver.

Os gráficos têm a legenda fora das curvas e o máximo marcado com ponto, valor e profundidade z
(z a partir do topo da parede).

## Como usar

1. Não precisa preparar o PLAXIS. Se o PLAXIS 2D Input já estiver aberto com o servidor de scripts ligado
   (porta 10000), ele usa o projeto aberto. Se estiver fechado ou sem o servidor, o interpretador pede o `.p2dx`
   (ou use o arrastado sobre o `.bat`) e abre o PLAXIS Input sozinho, já com o servidor ligado.
2. Dê dois cliques em `INTERPRETAR_PLAXIS.bat`. Ele pergunta o espaçamento entre estacas (Enter = só por metro).
3. O resumo abre no navegador. A pasta de resultados fica ao lado do projeto (`<projeto>_resultados_<data>`) ou em
   `interpretador_plaxis\resultados`: `resumo.html`, os PNG dos gráficos e os CSV (`resumo_por_fase`, `perfis_parede`,
   `empuxos`, `tirantes`) que abrem no Excel.

Senha do servidor de scripts: só é pedida quando o servidor já está ligado (a do menu Expert > Configure remote
scripting server). Pode ficar em `senha_plaxis.txt` nesta pasta, em `..\windows\senha_plaxis.txt` ou na variável
`PLAXIS_PASSWORD`. Quando o interpretador abre o PLAXIS, ele mesmo define a senha. Sem Input, usa o Output aberto
na porta 10001.

Opções: `--espacamento 1.5`, `--plaxis-exe` (padrão `C:\Program Files\Bentley\Plaxis2D\Plaxis2DXInput.exe`), `--espera`, `--porta-input`, `--porta-output`, `--pasta-saida`, `--plaxis-python` (pasta
site-packages do Python do PLAXIS), `--nao-abrir`.

## Como ele acha cada coisa

- Parede: a placa vertical mais longa do modelo (trechos agrupados pelo x).
- Lado do solo contido: para onde vão os tirantes; sem tirante, o lado com maior recalque na superfície.
  O lado das interfaces que tem pressão mais perto do topo é tratado como "atrás".
- Tirantes: node-to-node e fixed-end anchors; se o modelo não tiver âncora, os embedded beams.
- Força no tirante sai como o PLAXIS dá (por tirante quando há L_spacing). Esforços de placa são por metro;
  com espaçamento informado saem também por estaca.

Teste sem o PLAXIS: `python interpretar_plaxis.py --plaxis-python "" --senha x --nao-abrir` com
`PYTHONPATH=teste` (usa o `plxscripting` falso de `teste\plxscripting`).

**Ainda não rodado no PLAXIS real**: os nomes dos tipos de resultado (ex.: `InterfaceEffectiveNormalStress`,
`AnchorForce2D`) têm alternativas; o que não for lido aparece em `log_api.txt` e no fim do resumo.
