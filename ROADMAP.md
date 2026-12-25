# Roadmap

Legenda: [x] feito · [ ] a fazer · **prioridade** em negrito.

## Feito (versão 1.0, 15/12/2026)
- [x] Programa do PLAXIS e programa do Slide separados, abertos por .bat, interface HTML e terminal.
- [x] Todas as entradas informadas e explicadas; adotados e calculados mostrados com fórmula.
- [x] Camadas genéricas, NA, sobrecarga, correlações de E, k_h e q_s, pressão de injeção, FS do passivo.
- [x] Viga de coroamento: sem / com / comparar com e sem.
- [x] Triagem de todas as combinações, Pareto, rodadas, correção, ranking.
- [x] FS e deslocamento de toda alternativa; memória HTML/PDF/Word com croquis.
- [x] Testes com PLAXIS e Slide falsos; teste da interface.
- [x] Viga de coroamento como apoio no topo (mola ou fixo) e 1.ª linha abaixo da viga em longarina.
- [x] Memória no padrão ABNT, técnico, preto e branco (capa, sumário, listas, Tabela/Figura N, fonte, referências).
- [x] Prints na memória: desenhos do modelo, das fases e dos resultados; telas reais do Slide (modelo no
      Slide.exe da área de trabalho, resultado Spencer no SlideInterpret), testadas no Slide 6.0 em 15/12/2026.

## Feito (17/12/2026)
- [x] Tirante provisório/permanente, barra ou cordoalha (catálogo Solotrat), T_adm com f_yk (E1).
- [x] Quadro de decisão (3 escolhas distintas + 3 de cada tipo + melhor de cada caso), equações em LaTeX.
- [x] Prints das tabelas Material/Support Properties do Slide; estaca como volume de concreto.

## Próximo
- [ ] **Slide: Infinite Strength e aderência Material Dependent** (precisa de um .slim de exemplo salvo pelo Slide).
- [ ] Achados da análise crítica de 15/12 que o Victor escolher (fator de carga, correção pela força do
      PLAXIS, cortante/γf/axial da estaca, recalque × levantamento, contorno 3,5H, demanda nos tirantes no Slide,
      mais pontos de Pareto, referências).
- [ ] **Primeira rodada real no PLAXIS 2D** com o exemplo genérico: conferir os itens [não testado]
      (placa, interfaces, tirantes, bulbos, carga, protensão, HS, mola da viga no topo, export de imagens
      do Output) e ajustar grafias da API.
- [ ] Conferir as edições das referências bibliográficas antes de emitir uma memória.
- [ ] **Primeira rodada real no Slide 6.0** com o exemplo genérico: conferir camadas genéricas, NA,
      estaca e tirantes gerados, e a leitura do `.s01`.
- [ ] Comparar com um caso conhecido (modelo de validação antigo, FS 1,51 no Slide) entrando os dados
      pela interface nova.
- [ ] Trocar preços unitários e M_Rd provisórios pelos do orçamento real.

## Cálculo
- [ ] Viga sobre apoio elástico por etapas (escavação + protensão por fase) para o deslocamento da
      triagem/Slide ficar mais realista (hoje é uma etapa só a partir de K0, tende a subestimar).
- [ ] Terreno inclinado atrás da cortina e camadas inclinadas.
- [ ] NA diferente por fase e rebaixamento; percolação.
- [ ] Sobrecarga em faixa (Boussinesq) no cálculo manual.
- [ ] Verificação da estaca à flexão com armadura dimensionada (hoje compara com M_Rd informado).
- [ ] Punção/flexão da longarina e da viga de coroamento.
- [ ] Estabilidade global de Kranz como verificação manual adicional, com as duas opções de força
      (só os tirantes ancorados além do bloco, Ranke-Ostermayer; ou todas as linhas, simplificação conservadora).

## Programas
- [ ] PLAXIS: deslocamento por fase e envoltória de momentos na memória; opção de malha refinada.
- [ ] Slide: análise probabilística/sensibilidade opcional pela interface.
- [ ] Rodar PLAXIS e Slide para o mesmo projeto e comparar LEM × FEM numa memória única.

## Interface e relatórios
- [x] Importar sondagem de planilha (.xlsx), com planilha padrão para baixar no app.
- [ ] Gráficos de FS × custo e δ × custo na página de resultados.
- [ ] Desenho DXF da alternativa escolhida.
