"""Entradas do projeto: lista única de campos (rótulo, unidade, padrão, explicação) usada pela interface HTML,
pelo modo terminal e pela memória de cálculo. Também calcula os valores ADOTADOS pelo programa (os que o
usuário não digita), sempre com a fórmula e o passo a passo, para aparecerem na tela e na memória.

Convenções: unidades kN, m, kPa (exceto onde indicado); profundidades z positivas para baixo a partir do
terreno atrás da cortina; x = 0 na face da cortina, x < 0 no lado escavado.

Um projeto é um dicionário {chave: valor} com as chaves de CAMPOS, mais duas tabelas:
    "camadas":  [{nome, tipo, espessura, gamma, gamma_sat, c, phi, E, nu, NSPT, Rinter}, ...] de cima para baixo
    "sondagem": [{prof, N}, ...]  (opcional: perfil de N_SPT da sondagem)
"""
from __future__ import annotations

from . import terreno as T
import copy
import json
import math
from pathlib import Path

# ----------------------------------------------------------------------------- grupos (ordem da tela)
GRUPOS = [
    ("projeto", "1. Identificação", "Nome do projeto e do responsável. Vão para a capa da memória de cálculo."),
    ("geometria", "2. Escavação e sobrecarga",
     "Altura escavada, terreno atrás da cortina (escolhido pela figura) e sobrecarga. O fundo da escavação é horizontal."),
    ("solo", "3. Camadas de solo",
     "Uma linha por camada, de cima para baixo, com os parâmetros efetivos. A última camada vai até o fundo do "
     "modelo. Se o módulo E ficar em branco, o programa estima E pelo N_SPT (Teixeira e Godoy, 1996) e mostra a conta. "
     "(Dilatancy angle ψ do PLAXIS: não é entrada; o programa calcula por camada ψ = máx de φ' − 30° e 0, segundo Bolton, 1986, e "
     "mostra o valor de cada camada em 'Valores calculados'.)"),
    ("sondagem", "4. Sondagem (N_SPT)",
     "Opcional. Perfil de N_SPT da sondagem (golpes dos 30 cm finais). Se ficar vazio, vale o N_SPT de cada "
     "camada. Usado nas correlações de atrito lateral do bulbo (Ortigão, Falconi)."),
    ("agua", "5. Nível d'água", "Profundidade do NA atrás da cortina. No lado escavado o NA fica rebaixado no fundo da escavação."),
    ("estaca", "6. Estacas (parede)", "Estacões espaçados que formam a cortina. Rigidez e peso vêm do concreto."),
    ("empuxo", "7. Empuxo e ficha", "Hipóteses do cálculo manual de pré-dimensionamento (empuxo de Rankine com diagrama aparente)."),
    ("tirante", "8. Tirantes (aço)", "Cordoalhas e fatores de segurança do aço (NBR 5629)."),
    ("bulbo", "9. Bulbo e injeção", "Perfuração, injeção e atrito lateral do bulbo (q_s)."),
    ("regras", "10. Regras de geometria dos tirantes", "Limites que toda alternativa precisa respeitar."),
    ("variar", "11. Alternativas a estudar",
     "Cada combinação destas listas vira uma alternativa de cortina, dimensionada à mão em segundos. As melhores "
     "(custo x robustez) vão para o programa de cálculo. Escreva os valores separados por vírgula."),
    ("criterios", "12. Critérios de aceitação", "O que uma alternativa precisa atender no programa de cálculo."),
    ("modo", "Cálculo e memória", "Otimizador: estuda várias alternativas e escolhe. Solução própria: você monta uma "
     "cortina e o programa calcula e verifica só ela. A memória pode ser completa, simplificada ou as duas."),
    ("otimizador", "Otimizador: rodadas no programa", "Quantas alternativas vão para o programa e quantas rodadas de correção."),
    ("propria", "Solução própria",
     "Monte uma cortina do seu jeito. Os dados do projeto (solo, estaca, aço, critérios, preços, programa) são os da "
     "aba Dados do projeto. O aço de cada linha é dimensionado pelo programa (o menor que atende a carga, na família "
     "escolhida em 'Aço do tirante'); trecho livre, bulbo e ficha são os seus, e o programa avisa quando ficam "
     "abaixo do mínimo calculado."),
    ("precos", "13. Preços unitários (R$)", "Usados só para comparar alternativas. Troque pelos do seu orçamento."),
    ("plaxis", "14. PLAXIS 2D", "Conexão com o PLAXIS 2D Input (servidor de scripts) e opções do modelo de elementos finitos."),
    ("slide", "14. Slide", "Motor de cálculo do Slide (aslidew.exe) e opções do equilíbrio limite."),
    ("contorno", "15. Contorno do modelo", "Tamanho do modelo no programa: até onde vai à frente, atrás e abaixo da cortina."),
]

TIPOS_SOLO = {   # Teixeira e Godoy (1996): E = α · K · N_SPT ; K em MPa
    "areia com pedregulho": (3, 1.10), "areia": (3, 0.90), "areia siltosa": (3, 0.70), "areia argilosa": (3, 0.55),
    "silte arenoso": (5, 0.45), "silte": (5, 0.35), "silte argiloso": (5, 0.25),
    "argila arenosa": (7, 0.30), "argila siltosa": (7, 0.20), "argila": (7, 0.20),
    "solo residual (silte arenoso)": (5, 0.45), "rocha alterada / saprolito": (3, 0.90),
}

def cordoalha_catalogo(uso="permanente"):
    """Uma cordoalha do catálogo (linha 'Cordoalha' de catalogo_tirantes) para o uso do tirante."""
    u = "permanente" if uso == "permanente" else "provisorio"
    return next(t for t in _catalogo().TIRANTES if t["tipo"] == "Cordoalha" and t["tipo_tirante"] == u)
MODELOS_SOLO = {"MC": ["MC"], "HS": ["HS"], "MC e HS": ["MC", "HS"]}
MALHAS = {"very coarse (0,1)": 0.1, "coarse (0,067)": 0.067, "medium (0,05)": 0.05, "fine (0,035)": 0.035,
          "very fine (0,025)": 0.025}
ESTACA_SLIDE = ["microestaca", "volume de concreto (c e φ)", "volume de concreto (infinite strength)"]
FS_ACO_USO = {"permanente": 1.75, "provisório": 1.50}     # NBR 5629


def _catalogo():
    from . import catalogo_tirantes as K
    return K


def familias_barra():
    vistos = []
    for t in _catalogo().TIRANTES:
        if t["tipo"] == "Barra" and t["fornecedor"] not in vistos:
            vistos.append(t["fornecedor"])
    return vistos


def nome_barra(t):
    return f"{t['fornecedor']} · {t['bitola']}"


def barras_catalogo():
    vistos = []
    for t in _catalogo().TIRANTES:
        if t["tipo"] == "Barra" and nome_barra(t) not in vistos:
            vistos.append(nome_barra(t))
    return vistos


AUTO_TODAS = "automática, em todo o catálogo"
AUTO_FAM = "automática, só "          # + fabricante / aço
FIXA = "fixa: "                       # + fabricante · bitola


def opcoes_barra():
    return [AUTO_TODAS] + [AUTO_FAM + f for f in familias_barra()] + [FIXA + b for b in barras_catalogo()]


def C(k, g, rot, un, padrao, ajuda, tipo="num", prog="ambos", opcoes=None, minimo=None, maximo=None, livre=False,
      se=None, rotulos=None):
    """tipo 'lista' com opcoes: caixas de marcar na interface; livre=True aceita também valores digitados.
    se={campo: [valores]}: o campo só aparece (e só vai para a memória) quando o outro campo tem um desses valores."""
    return {"k": k, "g": g, "rot": rot, "un": un, "padrao": padrao, "ajuda": ajuda, "tipo": tipo, "prog": prog,
            "opcoes": opcoes, "min": minimo, "max": maximo, "livre": livre, "se": se,
            "rotulos": rotulos}


def visivel(c, p, _prof=0):
    """Visível quando cada campo de que depende tem um dos valores pedidos E também está visível (cadeia: o vão da
    viga de coroamento como mola some quando a viga some, mesmo que 'mola' continue escolhido)."""
    for k, vs in (c.get("se") or {}).items():
        if p.get(k) not in vs:
            return False
        dono = _POR_CHAVE.get(k)
        if dono and _prof < 5 and not visivel(dono, p, _prof + 1):
            return False
    return True


CAMPOS = [
    # 1. identificação
    C("nome", "projeto", "Nome do projeto", "", "Cortina atirantada", "Aparece no título da memória e no nome da pasta de resultados.", "txt"),
    C("obra", "projeto", "Obra / local", "", "", "Opcional.", "txt"),
    C("responsavel", "projeto", "Responsável técnico", "", "", "Opcional. Vai para a capa da memória.", "txt"),
    C("empresa", "projeto", "Empresa / escritório", "", "", "Opcional. Topo da capa da memória (padrão ABNT).", "txt"),
    C("cidade", "projeto", "Cidade", "", "", "Opcional. Rodapé da capa, com o mês e o ano.", "txt"),
    C("obs", "projeto", "Observações", "", "", "Opcional. Texto livre copiado na memória.", "txt"),
    C("memoria_tipo", "modo", "Memória de cálculo a gerar", "", "completa",
      "completa: todas as contas passo a passo (triagem, empuxos, aço, bulbo, ficha, método da viga sobre apoio elástico, custo). "
      "simplificada: só os dados de entrada, o quadro de decisão, a geometria e as verificações de cada solução, os "
      "gráficos de esforços e os prints principais do programa (pasta memoria_simplificada). As duas: gera as duas.",
      "opcao", opcoes=["completa", "simplificada", "completa e simplificada"]),
    # 2. geometria
    C("H", "geometria", "Altura de escavação H (última fase do Staged construction no PLAXIS) (geometria do External Boundary no Slide)", "m", 8.0,
      "Desnível entre o terreno atrás da cortina e o fundo da escavação.", minimo=1.0, maximo=30.0),
    C("terreno_tipo", "geometria", "Terreno atrás da cortina", "", T.HORIZONTAL,
      "Escolha pela figura (passe o mouse para ver o nome). O terreno começa no topo da cortina; os campos do tipo "
      "escolhido aparecem logo abaixo e, depois do último trecho, o terreno segue até o contorno do modelo. Entra no "
      "cálculo manual (empuxo pelo ω equivalente na cunha ativa e conferência pela cunha de tentativa com o terreno real; tirante dentro do solo) e nos "
      "modelos (geometria do Slide, do PLAXIS e do GEO5).", "opcao", opcoes=list(T.TIPOS)),
    C("terreno_a", "geometria", "Distância horizontal do topo da cortina até o pé do talude a", "m", 2.0,
      "Trecho horizontal entre a cortina e o início do talude.", minimo=0.0, se={"terreno_tipo": T.usa("terreno_a")}),
    C("omega", "geometria", "Inclinação do talude atrás da cortina ω (com a horizontal)", "°", 20.0,
      "Ângulo do talude com a horizontal. No tipo descendo e horizontal, é a inclinação da descida.",
      minimo=0.5, maximo=60.0, se={"terreno_tipo": T.usa("omega")}),
    C("h_omega", "geometria", "Altura do talude h", "m", 2.0,
      "Desnível do talude (no tipo descendo e horizontal, quanto o terreno desce); depois dele o terreno fica "
      "horizontal (ou vem a berma).", minimo=0.1, se={"terreno_tipo": T.usa("h_omega")}),
    C("berma_b", "geometria", "Largura da berma b", "m", 2.0, "Largura horizontal da berma entre os dois taludes.",
      minimo=0.1, se={"terreno_tipo": T.usa("berma_b")}),
    C("omega2", "geometria", "Inclinação do segundo talude ω2", "°", 30.0, "Talude acima da berma.", minimo=0.5,
      maximo=60.0, se={"terreno_tipo": T.usa("omega2")}),
    C("h_omega2", "geometria", "Altura do segundo talude h2", "m", 2.0, "Desnível do talude acima da berma.",
      minimo=0.1, se={"terreno_tipo": T.usa("h_omega2")}),
    C("terreno_pts", "geometria", "Pontos do terreno (distância da cortina e cota, em m)", "", "3 0; 7 2; 12 2.5",
      "Um ponto por par, separados por ponto e vírgula: distância horizontal a partir da cortina e cota em relação "
      "ao topo da cortina (positiva acima). Ex.: 3 0; 7 2; 12 2,5. Depois do último ponto o terreno fica horizontal.",
      "txt", se={"terreno_tipo": T.usa("terreno_pts")}),
    C("q", "geometria", "Sobrecarga no terreno q (Line load no PLAXIS) (Distributed Load no Slide)", "kPa", 10.0,
      "Carga vertical distribuída atrás da cortina (tráfego, edificação leve, canteiro). Use 0 se não houver.", minimo=0),
    C("q_x1", "geometria", "Início da sobrecarga (distância da face)", "m", 0.0,
      "Distância horizontal da face da cortina até o início da sobrecarga. No cálculo manual a sobrecarga é tratada "
      "como uniforme e infinita (a favor da segurança); nos modelos numéricos ela vai de x1 a x2, sobre o terreno.",
      minimo=0),
    C("q_x2", "geometria", "Fim da sobrecarga (distância da face)", "m", 30.0,
      "Distância horizontal da face até o fim da sobrecarga. Se passar do contorno do modelo, é cortada no contorno.", minimo=0),
    # 5. água
    C("zw", "agua", "Profundidade do NA atrás da cortina (Water level no PLAXIS) (Water Table no Slide)", "m", 20.0,
      "Profundidade do nível d'água medida a partir do terreno atrás da cortina. Use um valor grande (ex.: 99) "
      "se não houver NA. No lado escavado o NA é considerado rebaixado até o fundo da escavação quando estiver acima "
      "dele; a diferença gera empuxo hidrostático, somado ao empuxo de terra.", minimo=0),
    # 6. estaca
    C("D_estaca", "estaca", "Diâmetro do estacão D (Plate no PLAXIS) (Micro Pile ou volume de concreto no Slide)", "m", 0.60, "Diâmetro das estacas que formam a cortina.", minimo=0.2, maximo=2.0),
    C("s_estaca", "estaca", "Espaçamento entre eixos das estacas (rigidez por metro da Plate no PLAXIS) (Out-of-Plane Spacing do Micro Pile no Slide)", "m", 1.00,
      "Distância entre os eixos de duas estacas vizinhas. O espaçamento dos tirantes é um múltiplo deste valor.", minimo=0.2),
    C("slide_estaca", "estaca", "Estaca no Slide: Micro Pile ou volume de concreto (Material)", "", "microestaca",
      "microestaca: suporte Micro Pile com a resistência ao cisalhamento da estaca. 'volume de concreto (c e φ)': "
      "região de concreto com a largura da estaca, Mohr-Coulomb com o c e o φ abaixo (padrão c = 5000 kPa, "
      "φ = 45°). 'volume de concreto (infinite strength)': mesma região, com o material Infinite Strength do Slide "
      "(nenhuma superfície atravessa a estaca).", "opcao", prog="slide", opcoes=ESTACA_SLIDE, rotulos={"microestaca": "Micro Pile (suporte com Pile Shear Strength = V_Rd)", "volume de concreto (c e φ)": "volume de concreto, material Mohr-Coulomb (c e φ abaixo)", "volume de concreto (infinite strength)": "volume de concreto, material Infinite Strength"}),
    C("slide_concreto_c", "estaca", "Volume de concreto: Cohesion (Mohr-Coulomb no Slide)", "kPa", 5000.0,
      "Só com o volume de concreto Mohr-Coulomb.", prog="slide", minimo=0, se={"slide_estaca": ["volume de concreto (c e φ)"]}),
    C("slide_concreto_phi", "estaca", "Volume de concreto: Phi (Mohr-Coulomb no Slide)", "°", 45.0,
      "Só com o volume de concreto Mohr-Coulomb.", prog="slide", minimo=0, maximo=89, se={"slide_estaca": ["volume de concreto (c e φ)"]}),
    C("fck", "estaca", "fck do concreto (EA e EI da Plate no PLAXIS)", "MPa", 30.0, "Resistência característica do concreto da estaca.", minimo=15, maximo=90),
    C("alfa_E", "estaca", "αE (tipo de agregado, NBR 6118) (E da Plate no PLAXIS)", "", 1.0,
      "1,2 basalto e diabásio; 1,0 granito e gnaisse; 0,9 calcário; 0,7 arenito. Entra no módulo de elasticidade do concreto."),
    C("gamma_concreto", "estaca", "Peso específico do concreto (w da Plate no PLAXIS) (Unit Weight do concreto no Slide)", "kN/m³", 25.0, "Peso da estaca (PLAXIS desconta o solo deslocado)."),
    C("viga_topo", "estaca", "Viga de coroamento no topo (Fixed-end anchor como mola no topo da Plate no PLAXIS)", "", "sem viga",
      "Viga de concreto que une as cabeças das estacas. 'sem viga de coroamento' (padrão): nada no topo; cada linha "
      "tem a sua longarina e a 1.ª linha fica a pelo menos a profundidade mínima abaixo do topo. 'com viga de "
      "coroamento': a viga de coroamento entra no custo e a 1.ª linha de tirantes fica nela ou abaixo dela, em "
      "longarina própria (veja a opção seguinte); a viga de coroamento só trava o topo no cálculo se for escolhida "
      "como mola ou apoio fixo em 'Considerar a viga de coroamento como apoio no topo'. 'comparar com e sem': gera as "
      "duas famílias e mostra lado a lado. Não confundir com o método da viga sobre apoio elástico, que é o cálculo "
      "do deslocamento e do momento da estaca.", "opcao",
      opcoes=["sem viga", "com viga", "comparar com e sem"],
      rotulos={"sem viga": "sem viga de coroamento", "com viga": "com viga de coroamento",
               "comparar com e sem": "comparar com e sem viga de coroamento"}),
    C("linha1_viga", "estaca", "Com viga de coroamento: onde fica a 1.ª linha de tirantes", "", "comparar as duas",
      "'na viga de coroamento': a 1.ª linha é ancorada na própria viga de coroamento (z = h/2), sem longarina para "
      "ela. 'abaixo da viga de coroamento': a 1.ª linha fica abaixo dela, na sua própria longarina, nas "
      "profundidades da lista 'Profundidade da 1.ª linha' (só valem as que ficam pelo menos a folga abaixo do fundo "
      "da viga de coroamento). 'comparar as duas': gera as duas famílias.", "opcao",
      opcoes=["comparar as duas", "na viga", "abaixo da viga (longarina própria)"],
      rotulos={"na viga": "na viga de coroamento",
               "abaixo da viga (longarina própria)": "abaixo da viga de coroamento (longarina própria)"}),
    C("b_viga", "estaca", "Largura da viga de coroamento", "m", 0.80, "Só com viga de coroamento."),
    C("h_viga", "estaca", "Altura da viga de coroamento", "m", 0.80, "Só com viga de coroamento. A linha de tirantes na viga de coroamento fica em z = h/2."),
    C("folga_viga_linha1", "estaca", "Distância livre do fundo da viga de coroamento à 1.ª linha (abaixo dela)", "m", 0.50,
      "Só com a 1.ª linha abaixo da viga de coroamento: espaço mínimo entre o fundo da viga de coroamento e o eixo da 1.ª linha, para a "
      "longarina e a cabeça do tirante. A 1.ª linha fica em z ≥ h_viga + esta distância.", minimo=0.0),
    C("viga_apoio", "estaca", "Considerar a viga de coroamento como apoio no topo?", "", "não considerar",
      "O cálculo é por metro de cortina (deformação plana): no meio de uma cortina longa e reta a viga de coroamento anda junto com "
      "as estacas e não trava nada. Ela só trava o topo quando tem onde se apoiar: cantos da escavação, "
      "contrafortes, estroncas ou a laje/estrutura. 'não considerar': a favor da segurança. 'mola': a viga de coroamento vira uma "
      "mola horizontal no topo, com a rigidez dela vencendo o vão entre esses pontos (entradas abaixo). "
      "'apoio fixo': o topo não se desloca na horizontal (trechos curtos ou travados por estroncas/laje). "
      "Vale só nas alternativas com viga de coroamento.", "opcao",
      opcoes=["não considerar", "mola (vão entre pontos travados)", "apoio fixo (topo travado)"]),
    C("L_viga_vao", "estaca", "Viga de coroamento como mola: vão entre pontos travados", "m", 10.0,
      "Só com 'mola'. Distância entre os pontos que não se deslocam (cantos, contrafortes, estroncas). "
      "k = c · E·I / L⁴ por metro: cai com L⁴, então em vãos longos (> 20 m) a mola fica pequena.", minimo=0.5),
    C("vinculo_viga", "estaca", "Viga de coroamento como apoio: vinculação nos pontos travados", "", "biapoiada",
      "biapoiada: k = 384·E·I / (5·L⁴) (flecha 5qL⁴/384EI, a favor da segurança). biengastada: k = 384·E·I / L⁴ "
      "(viga contínua nos cantos, mais rígida).", "opcao", opcoes=["biapoiada", "biengastada"]),
    C("fator_I_viga", "estaca", "Viga de coroamento como apoio: fator de redução da inércia (fissuração)", "", 0.5,
      "Multiplica a inércia bruta da viga de coroamento (I = h · b³ / 12, flexão no plano horizontal). 0,5 é usual para concreto "
      "fissurado; 1,0 = seção bruta.", minimo=0.05, maximo=1.0),
    C("k_viga_informado", "estaca", "Viga de coroamento como apoio: rigidez informada (EA/L do Fixed-end anchor no PLAXIS) (opcional)", "kN/m/m", 0.0,
      "Só com 'mola'. Se você já tem a rigidez da mola do topo (de um modelo 3D, por exemplo), informe aqui; ela substitui o "
      "cálculo pelo vão. 0 = calcular pelo vão.", minimo=0.0),
    C("z1_min_sem_viga", "estaca", "Profundidade mínima da 1.ª linha sem viga de coroamento", "m", 1.0,
      "Sem viga de coroamento, a 1.ª linha precisa de cobertura de solo e de longarina própria."),
    C("M_Rd", "estaca", "Momento resistente de cálculo da estaca M_Rd (comparado ao M da Plate no PLAXIS)", "kN·m", 300.0,
      "Momento que a armadura da estaca resiste. Alternativas com momento maior são reprovadas. Use 0 para não verificar."),
    C("V_Rd", "estaca", "Cortante resistente da estaca V_Rd (Pile Shear Strength do Micro Pile no Slide)", "kN", 0.0,
      "Resistência ao cisalhamento de uma estaca. Com 0, o programa calcula só a parcela do concreto pela NBR 6118 "
      "(modelo I, sem estribos) e mostra a conta. No Slide é a resistência do suporte Micro Pile."),
    # 7. empuxo
    C("sigma_a_min", "empuxo", "Empuxo ativo mínimo σ'a,min / σ'v (Minimum dimensioning pressure no GEO5)", "", 0.20,
      "Onde a coesão zera ou reduz muito o empuxo ativo (perto do topo), o diagrama usa no mínimo esta fração da "
      "tensão vertical efetiva: σ'a ≥ σ'a,min/σ'v · σ'v. 0,20 é o valor da configuração do GEO5 (Brasil) e o usual de "
      "projeto; use 0 para o Rankine/Coulomb puro.", minimo=0.0, maximo=1.0),
    C("fator_aparente", "empuxo", "Fator do diagrama aparente", "", 1.3,
      "Empuxo total de projeto = fator · empuxo ativo de Rankine, distribuído como retângulo (diagrama aparente de "
      "Terzaghi e Peck para cortinas com várias linhas de apoio)."),
    C("fator_carga_inicial", "empuxo", "Fator de carga inicial da triagem", "", 1.0,
      "Multiplica a carga de projeto de cada linha (já com o fator do diagrama aparente) em todas as alternativas da "
      "triagem. 1,00 = sem majoração extra; 1,25 a 1,30 cobre forças do PLAXIS maiores que as do cálculo manual nas "
      "linhas de baixo.", minimo=1.0, maximo=2.0),
    C("FS_passivo", "empuxo", "FS do empuxo passivo na ficha (só no cálculo manual)", "", 1.5,
      "O empuxo passivo na frente da ficha é dividido por este fator no cálculo da ficha (apoio livre)."),
    C("ficha_min", "empuxo", "Ficha mínima", "m", 3.0, "Ficha (trecho da estaca abaixo do fundo) mínima, mesmo que o cálculo peça menos."),
    C("ficha_max", "empuxo", "Ficha máxima", "m", 12.0, "Alternativas que pedem ficha maior são descartadas."),
    C("passo_ficha", "empuxo", "Arredondamento da ficha", "m", 0.5, "A ficha calculada é arredondada para cima neste passo."),
    # 8. tirante
    C("tirante_uso", "tirante", "Tirante provisório ou permanente (FS do aço: Tensile Capacity no Slide)", "", "permanente",
      "NBR 5629: o fator de segurança do aço é 1,75 no permanente e 1,50 no provisório, sobre a tensão de escoamento: "
      "T_adm = 0,9 · f_yk · A / FS. Na cordoalha CP-190 RB, f_yk = 0,9 · f_ptk = 1.710 MPa. O catálogo de barras "
      "(Solotrat) tem uma carga de trabalho para cada uso.", "opcao", opcoes=list(FS_ACO_USO)),
    C("tirante_aco", "tirante", "Aço do tirante (EA do Node-to-node anchor no PLAXIS) (Tensile Capacity do Grouted Tieback no Slide)", "", "barra",
      "'cordoalha': n cordoalhas por tirante (n calculado). 'barra': uma barra do catálogo por tirante. "
      "'comparar cordoalha e barra': gera as duas famílias e mostra lado a lado na memória.", "opcao",
      opcoes=["cordoalha", "barra", "comparar cordoalha e barra"]),
    C("E_aco", "tirante", "Módulo do aço da cordoalha (EA do Node-to-node anchor no PLAXIS)", "GPa", 195.0, "Só com cordoalha. Entra na rigidez do trecho livre (EA = n · E · A). Cordoalha CP-190 RB: 195 GPa "
      "(NBR 7483); a barra usa o módulo próprio, abaixo.", se={"tirante_aco": ["cordoalha", "comparar cordoalha e barra"]}),
    C("barra_escolha", "tirante", "Barra: como escolher", "", AUTO_TODAS,
      "Automática: para cada tirante o programa escolhe a barra de MENOR carga de trabalho que atende a carga de "
      "projeto (a mais próxima da necessária; no empate, a mais leve), procurando em todo o catálogo ou só no "
      "fabricante/aço escolhido. Barra fixa: todos os tirantes usam a barra escolhida, e as alternativas cuja carga "
      "passa da carga de trabalho dela são descartadas. Veja o catálogo no botão 'Tabela de tirantes'.", "opcao",
      opcoes=opcoes_barra(), se={"tirante_aco": ["barra", "comparar cordoalha e barra"]}),
    C("E_barra", "tirante", "Módulo do aço da barra (EA do Node-to-node anchor no PLAXIS)", "GPa", 206.0,
      "Catálogo: 21.000 kgf/mm² = 206 GPa. Rigidez do trecho livre (EA) com barra.", se={"tirante_aco": ["barra", "comparar cordoalha e barra"]}),
    C("cord_min", "tirante", "Cordoalhas por tirante: mínimo", "", 2, "Menor número de cordoalhas por tirante.", "int", se={"tirante_aco": ["cordoalha", "comparar cordoalha e barra"]}),
    C("cord_max", "tirante", "Cordoalhas por tirante: máximo", "", 8, "Alternativas que pedem mais são descartadas.", "int", se={"tirante_aco": ["cordoalha", "comparar cordoalha e barra"]}),
    C("sobra_cordoalha", "tirante", "Sobra do aço além do furo (cordoalha ou barra)", "m", 1.5, "Comprimento de aço além do furo, para a cabeça e a protensão (entra no custo)."),
    # 9. bulbo
    C("D_bulbo", "bulbo", "Diâmetro do bulbo (Embedded beam row no PLAXIS) (Bond Strength = π·D·q_s/FS no Slide)", "m", 0.15, "Diâmetro do furo injetado no trecho ancorado.", minimo=0.05, maximo=0.5),
    C("FS_bulbo", "bulbo", "Fator de segurança do bulbo FS_b (divide a Bond Strength no Slide)", "", 2.0, "T_adm do bulbo = π · D · L_b · q_s / FS (NBR 5629)."),
    C("p_inj", "bulbo", "Pressão de injeção (q_s de Costa Nunes; Skin resistance da Embedded beam row no PLAXIS) (Bond Strength no Slide)", "kPa", 400.0,
      "Pressão de injeção da calda no bulbo (bainha / reinjeção). Entra no método de Costa Nunes pela pressão residual."),
    C("f_r", "bulbo", "Fração residual da pressão de injeção", "", 0.5,
      "σ'_r (pressão residual efetiva no contato do bulbo) = f_r · p_inj. Na falta de ensaio, 0,4 a 0,6."),
    C("qs_max", "bulbo", "Teto do atrito q_s (Skin resistance da Embedded beam row no PLAXIS) (Bond Strength no Slide)", "kPa", 400.0, "Limite superior aplicado às correlações (N alto)."),
    C("N_max", "bulbo", "Teto do N_SPT", "golpes", 50, "N acima disso (ex.: impenetrável) é limitado a este valor.", "int"),
    C("E_bulbo", "bulbo", "Módulo da calda / bulbo (E da Embedded beam row no PLAXIS)", "GPa", 20.0, "Rigidez do bulbo no PLAXIS (embedded beam).", prog="plaxis"),
    # 10. regras
    C("livre_min", "regras", "Comprimento livre mínimo (Node-to-node anchor no PLAXIS) (trecho sem bulbo do Grouted Tieback no Slide)", "m", 5.0, "Trecho livre mínimo de qualquer tirante (NBR 5629 recomenda ≥ 3 m)."),
    C("folga_cunha_abs", "regras", "Folga mínima além da cunha ativa", "m", 1.5,
      "O bulbo começa depois da cunha ativa mais a maior das folgas (absoluta ou fração de H)."),
    C("folga_cunha_H", "regras", "Folga além da cunha (fração de H)", "", 0.20, "Folga = fração · H. Vale a maior entre esta e a absoluta."),
    C("bulbo_min", "regras", "Bulbo mínimo (Embedded beam row no PLAXIS) (Bond Length no Slide)", "m", 4.0, "Comprimento mínimo do bulbo."),
    C("bulbo_max", "regras", "Bulbo máximo (Embedded beam row no PLAXIS) (Bond Length no Slide)", "m", 12.0, "Alternativas que pedem bulbo maior são descartadas."),
    C("passo_comprimento", "regras", "Arredondamento dos comprimentos", "m", 0.5, "Livre e bulbo são arredondados para cima neste passo."),
    C("vao_min", "regras", "Vão vertical mínimo entre linhas", "m", 1.2, "Bulbos muito próximos interagem."),
    C("vao_min_fundo", "regras", "Distância mínima da última linha ao fundo", "m", 1.5,
      "A escavação desce 0,5 m abaixo de cada linha antes de instalá-la; a última linha precisa ficar acima do fundo."),
    C("vao_max_fundo", "regras", "Distância máxima da última linha ao fundo (2+ linhas)", "m", 4.0, "Balanço máximo abaixo da última linha."),
    C("vao_max_fundo_1linha", "regras", "Distância máxima da linha ao fundo (1 linha)", "m", 6.5, "Para cortinas com uma linha só."),
    C("escavar_abaixo", "regras", "Escavação abaixo de cada linha antes de instalá-la (fases do Staged construction no PLAXIS)", "m", 0.5,
      "Define as etapas construtivas do PLAXIS: escava até 0,5 m abaixo da linha, instala e protende, escava a próxima."),
    # 11. variar
    C("v_n_linhas", "variar", "Número de linhas de tirantes", "", "1, 2, 3, 4", "Quantas linhas de tirantes. Com a 1.ª linha na viga de coroamento, conta também essa linha.", "lista", opcoes=['1', '2', '3', '4', '5', '6'], livre=False),
    C("v_z1", "variar", "Profundidade da 1.ª linha", "m", "1.5, 2.0, 2.5",
      "Abaixo do topo da cortina. Com viga de coroamento e uma linha nela, é a profundidade da 1.ª linha abaixo da viga "
      "de coroamento (a da viga de coroamento fica em z = h/2). Com viga de coroamento, só valem as profundidades ≥ h_viga + distância livre.", "lista"),
    C("v_vao", "variar", "Vão vertical entre linhas", "m", "2.0, 2.5, 3.0, 3.5", "Distância vertical entre linhas consecutivas.", "lista"),
    C("v_s", "variar", "Espaçamento horizontal dos tirantes (Lspacing no PLAXIS) (Out-of-Plane Spacing do Grouted Tieback no Slide)", "m", "1.0, 2.0, 3.0",
      "Distância entre tirantes da mesma linha. Use múltiplos do espaçamento das estacas.", "lista", opcoes=['1.0', '2.0', '3.0', '4.0'], livre=True),
    C("v_alfa", "variar", "Inclinação dos tirantes (orientação do Node-to-node anchor no PLAXIS) (Orientation do Grouted Tieback no Slide)", "°", "15, 20", "Ângulo abaixo da horizontal.", "lista", opcoes=['10', '15', '20', '25', '30'], livre=True),
    C("v_qs", "variar", "Atrito do bulbo q_s (Skin resistance no PLAXIS) (Bond Strength no Slide)", "kPa ou método", "minimo, 100",
      "Métodos: ortigao (50 + 7,5 N), falconi (10 N), costa_nunes (c' + σ'_r tan φ'), minimo (o menor dos três) "
      "ou um número em kPa (ex.: valor do ensaio de qualificação).", "lista", opcoes=['minimo', 'ortigao', 'falconi', 'costa_nunes'], livre=True),
    C("v_folga_livre", "variar", "Comprimento livre além do mínimo", "m", "0, 1", "Folga extra no trecho livre (robustez).", "lista", opcoes=['0', '0.5', '1', '2'], livre=True),
    C("v_folga_bulbo", "variar", "Folga do bulbo: bulbo além do necessário (Embedded beam row no PLAXIS) (Bond Length no Slide)", "m", "0", "Metros somados ao bulbo calculado (L_b = T · FS_b / (π · D · q_s) + folga), antes de arredondar. Ex.: o cálculo pede 5,2 m; com folga 1 m, o bulbo fica 6,5 m (passo de 0,5 m). Compra margem contra um q_s real menor que o estimado. Padrão 0.", "lista", opcoes=['0', '0.5', '1', '2'], livre=True),
    C("v_cord_extra", "variar", "Cordoalhas extras / bitolas acima: aço além do necessário (EA do Node-to-node anchor no PLAXIS) (Tensile Capacity no Slide)", "", "0",
      "Cordoalha: cordoalhas somadas às necessárias (n = ⌈T / T_adm de uma cordoalha⌉ + extras). Ex.: T = 250 kN e T_adm = 86,8 kN pedem 3; com 1 extra, 4 cordoalhas. Barra: quantas bitolas acima da necessária no catálogo. Dá margem no aço e mais rigidez (EA) no trecho livre. Padrão 0.", "lista", opcoes=['0', '1', '2'], livre=False),
    C("v_f_protensao", "variar", "Fator de protensão: protensão / carga de projeto (Prestress force do Node-to-node anchor no PLAXIS)", "", "1.0", "Força com que cada tirante é protendido (incorporado), dividida pela carga de projeto T da linha. Ex.: T = 150 kN e fator 0,8 → protensão de 120 kN. Só entra no PLAXIS (Prestress force na fase de instalação); o aço, o bulbo e os comprimentos são dimensionados para T com qualquer fator, e o Slide não usa. Fator menor deixa a cortina deslocar mais e aliviar o empuxo; maior segura mais o deslocamento e carrega mais o tirante. Com 0,8 e 1,0 na lista, o programa estuda os dois.", "lista", prog="plaxis"),
    C("v_folga_ficha", "variar", "Ficha além do mínimo", "m", "0, 1", "Folga extra na ficha.", "lista", opcoes=['0', '0.5', '1', '2'], livre=True),
    # 12. critérios
    C("FS_min", "criterios", "Fator de segurança global mínimo (ΣMsf da fase Safety no PLAXIS) (Factor of Safety no Slide)", "", 1.5,
      "PLAXIS: redução de c-φ (ΣMsf). Slide: menor FS entre Spencer e GLE/Morgenstern-Price nas superfícies globais."),
    C("delta_H_max_pct", "criterios", "Deslocamento horizontal máximo / H (|u_x| da Plate no PLAXIS)", "%", 0.30,
      "Deslocamento horizontal máximo da cortina dividido pela altura escavada (0,2 a 0,5 % é usual)."),
    C("recalque_max_mm", "criterios", "Recalque máximo atrás da cortina (u_y para baixo no PLAXIS)", "mm", 25.0,
      "Recalque do terreno atrás da cortina calculado pelo PLAXIS: só o deslocamento vertical para baixo. O "
      "levantamento (u_y para cima) aparece à parte na memória e não reprova.", prog="plaxis"),
    C("pareto_max", "otimizador", "Máximo de alternativas na rodada 1 (pontos de Pareto)", "", 20,
      "Na rodada 1 vão para o programa todos os pontos da fronteira de Pareto custo × robustez (mais as escolhas "
      "obrigatórias: extremos, casos comparados e um por número de linhas), até este limite. Se a fronteira for "
      "menor, vale 'Alternativas por rodada'.", "int"),
    C("n_software", "otimizador", "Alternativas por rodada no programa", "", 10,
      "Quantas alternativas da triagem vão para o PLAXIS/Slide em cada rodada.", "int"),
    C("rodadas", "otimizador", "Rodadas", "", 2,
      "Rodada 1: vai para o programa a seleção da triagem (pontos de Pareto, extremos e casos comparados). Rodada 2 em diante: cada reprovada volta corrigida conforme o motivo. Todo acréscimo é calculado. FS, deslocamento ou recalque: r = FS_mín/FS (ou δ/δ_máx, recalque/máx), e cada versão multiplica uma coisa por r: ficha, trecho livre, bulbo ou fator de carga (arredondados para cima), e outra com uma linha a mais (vãos redistribuídos igualmente até o fundo). Aço ou bulbo: cada linha redimensionada com a sua força no PLAXIS. Bulbo cortado pela superfície no Slide: trecho livre até o corte + máx(1,5 m; 0,2·H) (FHWA GEC-4). Momento ou deslocamento: mais uma linha. Correção com geometria igual a uma já calculada é pulada; vagas que sobram são completadas com as próximas da triagem. Com 1, só a seleção inicial.", "int"),
    # modo e solução própria
    C("modo", "modo", "Modo de cálculo", "", "otimizador",
      "otimizador: estuda as combinações da aba Otimizador e leva as melhores ao programa. solução própria: só a "
      "cortina da aba Solução própria, sem otimizador. Abrir uma das abas 2 também troca o modo.", "opcao",
      opcoes=["otimizador", "solução própria"]),
    C("p_zs", "propria", "Profundidade de cada linha de tirantes (z, do topo)", "m", "2.0, 5.0",
      "Uma profundidade por linha, de cima para baixo, separadas por vírgula. Com a 1.ª linha na própria viga de coroamento, a "
      "primeira é z = h_viga/2.", "lista"),
    C("p_s", "propria", "Espaçamento horizontal dos tirantes (Lspacing no PLAXIS) (Out-of-Plane Spacing do Grouted Tieback no Slide)", "m", 2.0, ""),
    C("p_alfa", "propria", "Inclinação dos tirantes (orientação do Node-to-node anchor no PLAXIS) (Orientation do Grouted Tieback no Slide)", "°", 15.0, "Abaixo da horizontal."),
    C("p_qs", "propria", "Atrito do bulbo q_s (Skin resistance no PLAXIS) (Bond Strength no Slide)", "kPa ou método", "minimo",
      "Um só: ortigao, falconi, costa_nunes, minimo ou um número em kPa.", "txt"),
    C("p_L_livre", "propria", "Trecho livre de cada linha (Node-to-node anchor no PLAXIS) (trecho sem bulbo do Grouted Tieback no Slide)", "m", "6.0, 5.0",
      "Um valor por linha, na ordem das profundidades.", "lista"),
    C("p_L_bulbo", "propria", "Bulbo de cada linha (Embedded beam row no PLAXIS) (Bond Length no Slide)", "m", "6.0, 6.0",
      "Um valor por linha, na ordem das profundidades.", "lista"),
    C("p_ficha", "propria", "Ficha (estaca abaixo do fundo da escavação)", "m", 3.0, ""),
    C("p_f_protensao", "propria", "Fator de protensão: protensão / carga de projeto (Prestress force do Node-to-node anchor no PLAXIS)", "", 1.0,
      "Protensão de cada linha = fator · T de projeto da linha.", prog="plaxis"),
    # 13. preços
    C("pr_perfuracao_injecao_m", "precos", "Perfuração, bainha e injeção", "R$/m de tirante", 300.0, ""),
    C("pr_cordoalha_m", "precos", "Cordoalha (com graxa e bainha)", "R$/m de cordoalha", 15.0, "", se={"tirante_aco": ["cordoalha", "comparar cordoalha e barra"]}),
    C("pr_barra_kg", "precos", "Barra de tirante (com luva, porca e proteção)", "R$/kg", 15.0,
      "Preço por kg de barra; o peso por metro vem do catálogo.", se={"tirante_aco": ["barra", "comparar cordoalha e barra"]}),
    C("pr_cabeca_protensao_un", "precos", "Cabeça, placa, cunhas e protensão", "R$/tirante", 1500.0, ""),
    C("pr_ensaio_un", "precos", "Ensaio de recebimento", "R$/tirante", 500.0, ""),
    C("pr_longarina_m", "precos", "Longarina (perfil horizontal que apoia a cabeça dos tirantes)", "R$/m por linha", 900.0, ""),
    C("pr_estaca_m", "precos", "Estacão com armadura mínima", "R$/m de estaca", 600.0, ""),
    C("pr_M_coberto_armadura_min", "precos", "Momento coberto pela armadura mínima", "kN·m por estaca", 150.0,
      "Acima disso, a armadura adicional entra no custo."),
    C("pr_viga_topo_m", "precos", "Viga de coroamento (concreto, forma e aço)", "R$/m³", 2500.0,
      "Custo por m³ de viga de coroamento; por metro de cortina = b · h · preço."),
    C("pr_aco_kg", "precos", "Armadura adicional (CA-50)", "R$/kg", 9.0, ""),
    # 14. PLAXIS
    C("plaxis_porta", "plaxis", "Porta do servidor do PLAXIS Input", "", 10000, "Porta definida ao abrir o PLAXIS (padrão 10000).", "int", prog="plaxis"),
    C("plaxis_exe", "plaxis", "Executável do PLAXIS 2D Input", "", r"C:\Program Files\Bentley\Plaxis2D\Plaxis2DXInput.exe",
      "Usado pelo botão que abre o PLAXIS com o servidor de scripts.", "txt", prog="plaxis"),
    C("plaxis_python", "plaxis", "Pasta site-packages do Python do PLAXIS", "",
      r"C:\ProgramData\Seequent\PLAXIS Python Distribution V3\python\Lib\site-packages",
      "Onde está o pacote plxscripting. O programa acrescenta esta pasta ao Python.", "txt", prog="plaxis"),
    C("modelos_solo", "plaxis", "Modelos constitutivos (Material model do solo no PLAXIS)", "", "MC",
      "MC (Mohr-Coulomb), HS (Hardening Soil) ou os dois (cada alternativa roda nos dois; HS dobra o tempo).",
      "opcao", prog="plaxis", opcoes=list(MODELOS_SOLO), rotulos={"MC": "MC (Mohr-Coulomb)", "HS": "HS (Hardening Soil)", "MC e HS": "MC e HS (roda os dois)"}),
    C("contorno_modo", "contorno", "Contorno do modelo (Model contour no PLAXIS) (External Boundary no Slide)", "",
      "regra do app (com mínimos em metros)",
      "regra do app: no PLAXIS, frente a máx(k·H; 15 m), atrás a máx(L_h + H; k·H; 30 m) e fundo a "
      "máx(k·H; H + ficha + máx(H; 6 m)), com o k abaixo. (No Slide: frente a máx(2H; 15 m), atrás a "
      "máx(L_h + H; 3H; 30 m) e fundo a H + ficha + máx(H; 6 m).) L_h = alcance horizontal do tirante mais longo. "
      "múltiplos de H: frente a k_l·H da face, atrás a k_l·H além do fim do tirante mais longo e fundo a k_f·H abaixo "
      "da ponta da estaca, sem mínimos em metros.", "opcao",
      opcoes=["regra do app (com mínimos em metros)", "múltiplos de H"]),
    C("plaxis_contorno_H", "contorno", "Regra do app: k (múltiplo de H) no PLAXIS", "× H", 3.5,
      "Contorno curto prende o mecanismo de ruptura e superestima o FS (ΣMsf).", prog="plaxis", minimo=2.0, maximo=6.0,
      se={"contorno_modo": ["regra do app (com mínimos em metros)"]}),
    C("contorno_lateral_H", "contorno", "Múltiplos de H: frente e trás (k_l)", "× H", 3.5,
      "Frente: contorno a k_l·H da face. Trás: a k_l·H além do fim do tirante mais longo.", minimo=0.5,
      se={"contorno_modo": ["múltiplos de H"]}),
    C("contorno_fundo_H", "contorno", "Múltiplos de H: fundo abaixo da ponta da estaca (k_f)", "× H", 1.0,
      "Fundo do modelo a k_f·H abaixo da ponta da estaca.", minimo=0.1, se={"contorno_modo": ["múltiplos de H"]}),
    C("malha", "plaxis", "Malha (Element distribution do Mesh no PLAXIS)", "", "fine (0,035)",
      "Distribuição dos elementos do PLAXIS. Mais fina = mais precisa e mais lenta.", "opcao", prog="plaxis",
      opcoes=list(MALHAS)),
    C("hs_fator_Eoed", "plaxis", "HS: Eoed,ref / E50,ref (Hardening Soil no PLAXIS)", "", 1.0, "Hardening Soil: E50,ref = E da camada.", prog="plaxis"),
    C("hs_fator_Eur", "plaxis", "HS: Eur,ref / E50,ref (Hardening Soil no PLAXIS)", "", 3.0, "", prog="plaxis"),
    C("hs_m", "plaxis", "HS: expoente m (power no Hardening Soil do PLAXIS)", "", 0.5, "", prog="plaxis"),
    C("hs_pref", "plaxis", "HS: p_ref (pref no Hardening Soil do PLAXIS)", "kPa", 100.0, "", prog="plaxis"),
    C("hs_nu_ur", "plaxis", "HS: ν_ur (nu_ur no Hardening Soil do PLAXIS)", "", 0.2, "", prog="plaxis"),
    # 14. Slide
    C("slide_aslide", "slide", "Motor do Slide (aslidew.exe)", "", r"C:\Users\User\Desktop\Slide\aslidew.exe",
      "Executável que calcula o .slim pela linha de comando (não precisa abrir o Slide).", "txt", prog="slide"),
    C("slide_exe", "slide", "Slide.exe que o programa deve usar", "", r"C:\Users\User\Desktop\Slide\Slide.exe",
      "O Slide é SEMPRE aberto por este executável (e o SlideInterpret da mesma pasta), para os prints da memória e "
      "para abrir modelos. As DLLs que faltarem nessa pasta são procuradas na instalação do Slide 6.0 em Program Files.",
      "txt", prog="slide"),
    C("slide_forca_tirante", "slide", "Force Application do Grouted Tieback no Slide", "", "ativa",
      "ativa (Method A): tirante protendido, capacidades admissíveis; passiva (Method B): capacidades últimas.",
      "opcao", prog="slide", opcoes=["ativa", "passiva"], rotulos={"ativa": "Active (Method A): capacidades admissíveis", "passiva": "Passive (Method B): capacidades últimas"}),
    C("slide_aderencia", "slide", "Bond Strength do Grouted Tieback no Slide: Material Dependent?", "", "constante (q_s médio do bulbo)",
      "constante: um valor por tirante, π · D · q_s / FS_b, com o q_s médio do bulbo inteiro. por material "
      "(Material Dependent): um valor para cada solo que o bulbo atravessa, π · D · q_s(solo) / FS_b, com o q_s "
      "da correlação escolhida calculado só no trecho do bulbo dentro daquele solo (N_SPT e tensão do trecho). "
      "Na força passiva (Method B) o FS_b não divide.", "opcao", prog="slide",
      opcoes=["constante (q_s médio do bulbo)", "por material (material dependent)"], rotulos={"constante (q_s médio do bulbo)": "No: Constant (um valor por tirante, q_s médio do bulbo)", "por material (material dependent)": "Yes: Material Dependent (um valor por solo atravessado)"}),
    C("slide_grelha_modo", "slide", "Grelha de centros da busca circular (Grid no Slide)", "", "regra do app",
      "regra do app: x de −1,5·H a 1,0·H a partir da face, y de 0 a 2,0·H acima do topo, 20 × 20 intervalos. "
      "personalizada: os campos abaixo.", "opcao", prog="slide", opcoes=["regra do app", "personalizada"]),
    C("slide_grelha_x1_H", "slide", "Grelha: x inicial (múltiplo de H a partir da face; negativo = à frente)", "× H", -1.5, "",
      prog="slide", se={"slide_grelha_modo": ["personalizada"]}),
    C("slide_grelha_x2_H", "slide", "Grelha: x final (múltiplo de H a partir da face)", "× H", 1.0, "", prog="slide",
      se={"slide_grelha_modo": ["personalizada"]}),
    C("slide_grelha_y1_H", "slide", "Grelha: y inicial (múltiplo de H acima do topo)", "× H", 0.0, "", prog="slide",
      se={"slide_grelha_modo": ["personalizada"]}),
    C("slide_grelha_y2_H", "slide", "Grelha: y final (múltiplo de H acima do topo)", "× H", 2.0, "", prog="slide",
      se={"slide_grelha_modo": ["personalizada"]}),
    C("slide_grelha_n", "slide", "Grelha: número de intervalos em cada direção (Grid Interval no Slide)", "", 20, "",
      "int", prog="slide", minimo=2, maximo=60, se={"slide_grelha_modo": ["personalizada"]}),
    C("slide_prof_min", "slide", "Profundidade mínima da superfície (Minimum Depth do Surface Options no Slide)", "m", 1.5,
      "Descarta lentes rasas na face da escavação.", prog="slide"),
    C("slide_exigir_bulbo_fora", "slide", "Reprovar se a superfície crítica (Global Minimum no Slide) cortar um bulbo", "", "sim",
      "GEC-4: o bulbo deve ficar inteiro além da superfície que governa.", "opcao", prog="slide", opcoes=["sim", "não"]),
    C("slide_qs_pessimista", "slide", "Rodar também com o q_s pessimista (Bond Strength menor no Slide)", "", "sim",
      "Roda cada alternativa de novo com o menor q_s da lista (robustez).", "opcao", prog="slide", opcoes=["sim", "não"]),
    C("slide_timeout", "slide", "Tempo máximo por cálculo (Compute do aslidew)", "s", 600, "", "int", prog="slide"),
    C("slide_capturar_tela", "slide", "Print da tela do Slide e do SlideInterpret (Info Viewer) na memória", "", "sim",
      "Para as alternativas escolhidas, o programa abre o SlideInterpret (mesma pasta do aslidew.exe) com o modelo "
      "calculado, copia a janela e fecha. A janela aparece na tela por uns 15 s por busca: não mexa no mouse nesse "
      "tempo. 'não': a memória fica só com os desenhos feitos pelo programa a partir dos arquivos do Slide.",
      "opcao", prog="slide", opcoes=["sim", "não"]),
]

# campos que só fazem sentido com outra escolha (somem da tela e da memória quando não se aplicam)
_COM_VIGA = {"viga_topo": ["com viga", "comparar com e sem"]}
_MOLA = {"viga_apoio": ["mola (vão entre pontos travados)"]}
_HS = {"modelos_solo": ["HS", "MC e HS"]}
SE_EXTRA = {
    "linha1_viga": _COM_VIGA, "b_viga": _COM_VIGA, "h_viga": _COM_VIGA, "viga_apoio": _COM_VIGA,
    "pr_viga_topo_m": _COM_VIGA,
    "folga_viga_linha1": dict(_COM_VIGA, linha1_viga=["abaixo da viga (longarina própria)", "comparar as duas"]),
    "L_viga_vao": dict(_COM_VIGA, **_MOLA), "vinculo_viga": dict(_COM_VIGA, **_MOLA),
    "fator_I_viga": dict(_COM_VIGA, **_MOLA), "k_viga_informado": dict(_COM_VIGA, **_MOLA),
    "z1_min_sem_viga": {"viga_topo": ["sem viga", "comparar com e sem"]},
    "hs_fator_Eoed": _HS, "hs_fator_Eur": _HS, "hs_m": _HS, "hs_pref": _HS, "hs_nu_ur": _HS,
}
for _c in CAMPOS:
    if _c["g"] in ("variar", "otimizador"):
        SE_EXTRA[_c["k"]] = dict(SE_EXTRA.get(_c["k"], {}), modo=["otimizador"])
    elif _c["g"] == "propria":
        SE_EXTRA[_c["k"]] = dict(SE_EXTRA.get(_c["k"], {}), modo=["solução própria"])
for _c in CAMPOS:
    if _c["k"] in SE_EXTRA:
        _c["se"] = dict(_c.get("se") or {}, **SE_EXTRA[_c["k"]])
_POR_CHAVE = {c["k"]: c for c in CAMPOS}

CAMADA_COLUNAS = [
    ("nome", "Nome", "", "txt"), ("tipo", "Tipo (para E pelo N)", "", "opcao"), ("espessura", "Espessura", "m", "num"),
    ("gamma", "γ natural (γunsat no PLAXIS) (Unit Weight no Slide)", "kN/m³", "num"),
    ("gamma_sat", "γ saturado (γsat no PLAXIS) (Saturated Unit Weight no Slide)", "kN/m³", "num"),
    ("c", "c' (c'ref no PLAXIS) (Cohesion no Slide)", "kPa", "num"),
    ("phi", "φ' (φ' no PLAXIS) (Phi no Slide)", "°", "num"), ("E", "E (E' ou E50,ref no PLAXIS) (vazio = estimado pelo N_SPT)", "MPa", "num"),
    ("nu", "ν (ν' no PLAXIS)", "", "num"),
    ("NSPT", "N_SPT médio", "golpes", "num"), ("Rinter", "R_inter (Rinter no PLAXIS)", "", "num"),
]

CAMADAS_PADRAO = [
    {"nome": "Argila siltosa (aterro)", "tipo": "argila siltosa", "espessura": 3.0, "gamma": 17.0, "gamma_sat": 18.0,
     "c": 5.0, "phi": 25.0, "E": None, "nu": 0.33, "NSPT": 6, "Rinter": 0.67},
    {"nome": "Silte arenoso (solo residual)", "tipo": "solo residual (silte arenoso)", "espessura": 7.0, "gamma": 18.0,
     "gamma_sat": 19.0, "c": 10.0, "phi": 28.0, "E": None, "nu": 0.30, "NSPT": 15, "Rinter": 0.67},
    {"nome": "Solo residual jovem", "tipo": "solo residual (silte arenoso)", "espessura": 20.0, "gamma": 19.0,
     "gamma_sat": 20.0, "c": 15.0, "phi": 32.0, "E": None, "nu": 0.30, "NSPT": 30, "Rinter": 0.67},
]

POR_CHAVE = {c["k"]: c for c in CAMPOS}
CHAVES_VARIAR = ["n_linhas", "z1", "vao", "s", "alfa", "qs", "folga_livre", "folga_bulbo", "cord_extra",
                 "f_protensao", "folga_ficha", "viga_topo", "aco"]
GAMMA_W = 10.0


# ----------------------------------------------------------------------------- projeto
def padrao(programa="ambos"):
    p = {c["k"]: c["padrao"] for c in CAMPOS if c["prog"] in ("ambos", programa) or programa == "ambos"}
    p["camadas"] = copy.deepcopy(CAMADAS_PADRAO)
    p["sondagem"] = []
    p["programa"] = programa
    return p


def so_programa(texto, programa):
    """Tira do texto o que é só do outro programa: o programa do PLAXIS não fala do Slide e vice-versa.
    Remove parênteses e frases que citam o outro; 'PLAXIS/Slide' vira o nome do programa atual."""
    import re
    if programa == "geo5":                      # nomes reais do GEO5 no lugar dos do PLAXIS e do Slide
        from .geo5.nomes import traduzir
        return traduzir(texto)
    if not texto or programa not in ("plaxis", "slide"):
        return texto
    atual, outro = ("PLAXIS", "Slide") if programa == "plaxis" else ("Slide", "PLAXIS")
    t = re.sub(r"PLAXIS ?/ ?Slide|PLAXIS ou (o )?Slide|PLAXIS e (o )?Slide", atual, texto)
    t = re.sub(r"\s*\([^()]*\b" + outro + r"\b[^()]*\)", "", t)
    frases = re.split(r"(?<=[.;])\s+", t)
    t = " ".join(f for f in frases if not re.search(r"\b" + outro + r"\b", f))
    return t.strip()


def esquema(programa):
    """O que a interface precisa para montar o formulário."""
    grupos = [g for g in GRUPOS if g[0] not in ("plaxis", "slide") or g[0] == programa]
    campos = []
    for c in CAMPOS:
        if c["prog"] in ("ambos", programa):
            campos.append(dict(c, rot=so_programa(c["rot"], programa), ajuda=so_programa(c["ajuda"], programa)))
    cols = [x for x in CAMADA_COLUNAS if not (programa == "slide" and x[0] == "Rinter")]
    return {"programa": programa,
            "grupos": [{"id": g, "titulo": t, "texto": so_programa(x, programa)} for g, t, x in grupos],
            "campos": campos,
            "camada_colunas": [{"k": k, "rot": so_programa(r, programa), "un": u, "tipo": t} for k, r, u, t in cols],
            "tipos_solo": list(TIPOS_SOLO), "padrao": padrao(programa)}


def _num(v):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return float(str(v).replace(",", ".").strip())


def _num_ou_none(v):
    try:
        return _num(v)
    except (TypeError, ValueError):
        return None


def erros_propria(b):
    """Coerência da solução própria: uma linha por profundidade, e cada escolha de comparação definida."""
    e = []
    zs, ll, lb = b.get("p_zs") or [], b.get("p_L_livre") or [], b.get("p_L_bulbo") or []
    if any(not isinstance(x, (int, float)) for x in zs + ll + lb):
        e.append("solução própria: profundidades, trechos livres e bulbos têm de ser números")
        return e
    if not (len(zs) == len(ll) == len(lb)):
        e.append(f"solução própria: {len(zs)} profundidade(s), {len(ll)} trecho(s) livre(s) e {len(lb)} bulbo(s); "
                 "informe um valor de cada por linha")
    if zs != sorted(zs) or len(set(zs)) != len(zs):
        e.append("solução própria: as profundidades das linhas têm de crescer de cima para baixo")
    if zs and isinstance(b.get("H"), (int, float)) and zs[-1] >= b["H"]:
        e.append("solução própria: a última linha tem de ficar acima do fundo da escavação")
    if any(x <= 0 for x in ll + lb):
        e.append("solução própria: trecho livre e bulbo têm de ser maiores que zero")
    q = str(b.get("p_qs") or "").strip()
    if not q:
        e.append("solução própria: informe o q_s (método ou kPa)")
    elif _num_ou_none(q) is None and q not in ("minimo", "ortigao", "falconi", "costa_nunes"):
        e.append(f"solução própria: q_s '{q}' inválido (ortigao, falconi, costa_nunes, minimo ou kPa)")
    for k, rot in (("viga_topo", "Viga de coroamento"), ("linha1_viga", "Posição da 1.ª linha com viga de coroamento"),
                   ("tirante_aco", "Aço do tirante")):
        c = _POR_CHAVE.get(k)
        if c and visivel(c, b) and str(b.get(k, "")).startswith("comparar"):
            e.append(f"solução própria: em '{rot}' (aba Dados do projeto) escolha uma opção; comparar é só do otimizador")
    return e


def solucao_propria(p):
    """Alternativa única montada pelo usuário (entra no cálculo manual com geometria imposta)."""
    zs = [float(z) for z in p["p_zs"]]
    op, modo = p.get("viga_topo", "sem viga"), p.get("linha1_viga", "")
    vt = 0 if op == "sem viga" else (2 if modo == "na viga" else 1)
    q = _num_ou_none(p["p_qs"])
    alt = {"n_linhas": len(zs), "z1": zs[0] if vt != 2 or len(zs) == 1 else zs[1],
           "vao": max([b - a for a, b in zip(zs, zs[1:])] or [0.0]), "s": p["p_s"], "alfa": p["p_alfa"],
           "qs": q if q is not None else str(p["p_qs"]).strip(), "folga_livre": 0.0, "folga_bulbo": 0.0,
           "cord_extra": 0, "f_protensao": p.get("p_f_protensao", 1.0) if p.get("programa") == "plaxis" else 1.0,
           "folga_ficha": 0.0, "viga_topo": vt, "aco": p.get("tirante_aco", "cordoalha"),
           "zs": zs, "Ll_user": [float(x) for x in p["p_L_livre"]], "Lb_user": [float(x) for x in p["p_L_bulbo"]],
           "D_user": p["p_ficha"], "forcar": True}
    return alt


def lista(v):
    """'1, 2, 3' ou '1.5; 2' -> [1.0, 2.0]; textos ficam texto (métodos de q_s, modelos)."""
    if isinstance(v, (list, tuple)):
        itens = list(v)
    else:
        txt = str(v)
        if ";" in txt:          # "1,5; 2,0": separador ; e vírgula decimal
            itens = [x.strip() for x in txt.split(";")]
        else:                   # "1.5, 2.0" ou "1.5 2.0": separador vírgula/espaço e ponto decimal
            itens = txt.replace(",", " ").split()
    saida = []
    for x in itens:
        x = str(x).strip().strip(",")
        if not x:
            continue
        try:
            saida.append(float(x.replace(",", ".")))
        except ValueError:
            saida.append(x.lower())
    return saida


def normalizar(p):
    """Completa com os padrões, converte números e confere o que é obrigatório. Devolve (projeto, erros)."""
    prog = p.get("programa", "ambos")
    base = padrao(prog)
    base.update({k: v for k, v in p.items() if v is not None})
    base.pop("cordoalha", None)    # campo antigo: a cordoalha agora vem do catálogo (1 ø 1/2")
    # projetos gravados antes das listas suspensas novas
    if "tirante_uso" not in p and _num(p.get("FS_aco")) is not None:
        base["tirante_uso"] = "provisório" if _num(p["FS_aco"]) <= 1.5 + 1e-9 else "permanente"
    ms = base.get("modelos_solo")
    if isinstance(ms, list) or (isinstance(ms, str) and ms not in MODELOS_SOLO):
        itens = [str(x).upper() for x in (ms if isinstance(ms, list) else lista(ms))]
        base["modelos_solo"] = "MC e HS" if {"MC", "HS"} <= set(itens) else ("HS" if itens == ["HS"] else "MC")
    if not isinstance(base.get("malha"), str) or base["malha"] not in MALHAS:
        x = _num(base.get("malha")) or 0.05
        base["malha"] = min(MALHAS, key=lambda k: abs(MALHAS[k] - x))
    if "barra_escolha" not in p and (p.get("barra_familia") or p.get("barra_bitola")):
        b, f = p.get("barra_bitola") or "", p.get("barra_familia") or ""
        base["barra_escolha"] = (FIXA + b if b and not b.startswith("automática") else
                                 AUTO_FAM + f if f and f != "todas as do catálogo" else AUTO_TODAS)
    if base.get("slide_estaca") == "espelho":
        base["slide_estaca"] = "volume de concreto (c e φ)"
    erros = []
    for c in CAMPOS:
        if c["k"] not in base:
            continue
        v = base[c["k"]]
        try:
            if c["tipo"] in ("num", "int"):
                x = _num(v)
                if x is None:
                    if visivel(c, base) and c["prog"] in ("ambos", base.get("programa")):
                        erros.append(f"{c['rot']}: campo vazio (informe um valor)")
                    x = float(c["padrao"])
                if c["tipo"] == "int":
                    x = int(round(x))
                if c["min"] is not None and x < c["min"]:
                    erros.append(f"{c['rot']}: mínimo {c['min']}")
                if c["max"] is not None and x > c["max"]:
                    erros.append(f"{c['rot']}: máximo {c['max']}")
                base[c["k"]] = x
            elif c["tipo"] == "lista":
                base[c["k"]] = lista(v)
                if not base[c["k"]] and visivel(c, base):
                    erros.append(f"{c['rot']}: lista vazia")
            else:
                base[c["k"]] = "" if v is None else str(v)
        except (TypeError, ValueError):
            erros.append(f"{c['rot']}: valor inválido ({v!r})")
    if base.get("modo") == "solução própria":
        erros += erros_propria(base)
    if "terreno_tipo" not in p:      # projetos de antes dos tipos de terreno: terreno horizontal
        base["terreno_tipo"] = T.HORIZONTAL
    erros += T.erros(base)
    cams = []
    for i, cm in enumerate(base.get("camadas") or [], 1):
        d = dict(cm)
        for k in ("espessura", "gamma", "gamma_sat", "c", "phi", "E", "nu", "NSPT", "Rinter"):
            try:
                d[k] = _num(d.get(k))
            except ValueError:
                erros.append(f"camada {i}: {k} inválido")
                d[k] = None
        rot_k = {"gamma": "γ", "gamma_sat": "γ_sat (se for igual a γ, repita o valor)", "c": "c'", "phi": "φ'",
                 "nu": "ν (Poisson)"}
        obrig = ["gamma", "gamma_sat", "c", "phi", "nu"] + (["Rinter"] if base.get("programa") == "plaxis" else [])
        for k in obrig:
            if d.get(k) is None:
                erros.append(f"camada {i} ({d.get('nome') or 'sem nome'}): falta {rot_k.get(k, k)}")
        if d.get("espessura") is None or d["espessura"] <= 0:
            erros.append(f"camada {i}: espessura deve ser > 0")
        d["nome"] = d.get("nome") or f"Camada {i}"
        if d.get("tipo") not in TIPOS_SOLO:
            erros.append(f"camada {i} ({d['nome']}): escolha o tipo de solo (entra no E por Teixeira e Godoy)")
        cams.append(d)
    if not cams:
        erros.append("informe pelo menos uma camada de solo")
    base["camadas"] = cams
    if cams and not erros and base.get("H") and T.tipo_de(base) != T.HORIZONTAL:
        from .perfil import Perfil
        cu = Perfil(base).culmann_res
        if cu and cu["sem_equilibrio"]:
            erros.append("terreno: a cunha de tentativa não fecha (o terreno atrás da cortina é mais inclinado que o "
                         "φ' médio até o contorno, o talude não para em pé sozinho). Reduza a inclinação do terreno")
    son = []
    for s in base.get("sondagem") or []:
        try:
            z, n = _num(s.get("prof")), _num(s.get("N"))
        except (ValueError, AttributeError):
            continue
        if z is not None and n is not None:
            son.append({"prof": z, "N": n})
    base["sondagem"] = sorted(son, key=lambda s: s["prof"])
    # N_SPT vazio: o N entra no E (Teixeira e Godoy) e no q_s (Ortigão, Falconi). Sem N na camada vale o da
    # sondagem; sem nenhum dos dois, é erro (o programa não supõe valor).
    usa_N = [m for m in ([base.get("p_qs")] if base.get("modo") == "solução própria" else base.get("v_qs") or [])
             if m in ("ortigao", "falconi", "minimo")]
    z = 0.0
    for i, d in enumerate(cams, 1):
        z_topo, z = z, z + (d.get("espessura") or 0.0)
        if d.get("NSPT"):
            continue
        nome = d.get("nome") or f"camada {i}"
        N_son = N_sondagem(d, z_topo, z, son) if son else None
        if not d.get("E") and N_son is None:
            erros.append(f"camada {i} ({nome}): sem N_SPT e sem E" + (" (e a sondagem não tem ponto dentro dela)"
                         if son else "") + ". Informe o E (MPa) ou o N_SPT, ou preencha a sondagem (seção 4)")
        if usa_N and not son:
            erros.append(f"camada {i} ({nome}): sem N_SPT, as correlações de q_s pelo N (Ortigão, Falconi e "
                         "'menor dos três') não têm valor. Informe o N_SPT ou a sondagem, ou use na seção 11 "
                         "Costa Nunes ou um q_s adotado (kPa)")
    if not erros and base["q_x2"] <= base["q_x1"] and base["q"] > 0:
        erros.append("o fim da sobrecarga deve ficar depois do início")
    return base, erros


def ler(caminho):
    p = json.loads(Path(caminho).read_text(encoding="utf-8"))
    return p


def gravar(p, caminho):
    q = {k: v for k, v in p.items() if not k.startswith("_") and k not in ("plaxis_senha",)}
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    Path(caminho).write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
    return caminho


# ----------------------------------------------------------------------------- valores adotados / calculados
def br(x, n=2):
    if x is None:
        return "—"
    if isinstance(x, str):
        return x
    return f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def N_sondagem(cm, z_topo, z_base, sondagem):
    """N_SPT médio da sondagem dentro da camada (None se não há ponto da sondagem nela)."""
    ns = [s["N"] for s in sondagem or [] if z_topo - 1e-9 <= s["prof"] <= z_base + 1e-9]
    return sum(ns) / len(ns) if ns else None


def E_camada(cm, N_son=None):
    """E (kPa) da camada e a explicação: informado ou Teixeira e Godoy (E = α · K · N). Sem E e sem N (nem da camada
    nem da sondagem) é erro: nenhum valor é suposto."""
    if cm.get("E"):
        return cm["E"] * 1000.0, f"informado pelo usuário: E = {br(cm['E'], 1)} MPa"
    a, K = TIPOS_SOLO[cm["tipo"]]
    if cm.get("NSPT"):
        N, orig = cm["NSPT"], "N_SPT da camada"
    elif N_son is not None:
        N, orig = N_son, "N_SPT médio da sondagem dentro da camada"
    else:
        raise ValueError(f"camada {cm.get('nome')}: sem E e sem N_SPT (nem na camada nem na sondagem)")
    E = a * K * N
    return E * 1000.0, (f"Teixeira e Godoy (1996), {cm['tipo']}: E = α · K · N = {a} · {br(K)} · {br(N, 0)} = "
                        f"{br(E, 1)} MPa ({orig})")


def derivados(p):
    """Valores calculados pelo programa a partir das entradas: [{rot, valor, un, conta}] e um dicionário."""
    out, d = [], {}

    def add(chave, rot, valor, un, conta):
        d[chave] = valor
        out.append({"k": chave, "rot": rot, "valor": valor, "un": un, "conta": conta})

    fck, De, se = p["fck"], p["D_estaca"], p["s_estaca"]
    Eci = p["alfa_E"] * 5600 * math.sqrt(fck)
    ai = min(0.8 + 0.2 * fck / 80, 1.0)
    Ecs = ai * Eci
    add("Ecs", "Módulo secante do concreto Ecs", Ecs, "MPa",
        f"NBR 6118: Eci = αE · 5600 · √fck = {br(p['alfa_E'])} · 5600 · √{br(fck, 0)} = {br(Eci, 0)} MPa; "
        f"αi = 0,8 + 0,2 · fck/80 = {br(ai, 3)} (≤ 1); Ecs = αi · Eci = {br(Ecs, 0)} MPa")
    A = math.pi * De ** 2 / 4
    I = math.pi * De ** 4 / 64
    add("A_est", "Área da estaca", A, "m²", f"A = π · D² / 4 = π · {br(De)}² / 4 = {br(A, 4)} m²")
    add("I_est", "Inércia da estaca", I, "m⁴", f"I = π · D⁴ / 64 = {br(I, 5)} m⁴")
    EA = Ecs * 1000 * A / se
    EI = Ecs * 1000 * I / se
    add("EA_parede", "Rigidez axial por metro de cortina", EA, "kN/m",
        f"EA = Ecs · A / s = {br(Ecs * 1000, 0)} · {br(A, 4)} / {br(se)} = {br(EA, 0)} kN/m")
    add("EI_parede", "Rigidez à flexão por metro de cortina", EI, "kN·m²/m",
        f"EI = Ecs · I / s = {br(Ecs * 1000, 0)} · {br(I, 5)} / {br(se)} = {br(EI, 0)} kN·m²/m")
    # viga de coroamento como mola horizontal no topo
    Lv, kinf = p.get("L_viga_vao") or 0.0, p.get("k_viga_informado") or 0.0
    modo_v = p.get("viga_apoio", "não considerar")
    if modo_v.startswith("apoio fixo"):
        add("k_viga", "Mola horizontal da viga de coroamento no topo", 1e9, "kN/m/m",
            "apoio fixo: topo travado na horizontal (rigidez muito grande, 10⁹ kN/m/m), só nas alternativas com viga de coroamento")
    elif not modo_v.startswith("mola"):
        add("k_viga", "Mola horizontal da viga de coroamento no topo", 0.0, "kN/m/m",
            "não considerada: a viga de coroamento não trava o topo no cálculo (a favor da segurança)")
    elif kinf > 0:
        add("k_viga", "Mola horizontal da viga de coroamento no topo", kinf, "kN/m/m", "informada pelo usuário")
    elif Lv > 0:
        Iv = p["h_viga"] * p["b_viga"] ** 3 / 12 * p.get("fator_I_viga", 0.5)
        EIv = Ecs * 1000 * Iv
        c_, txt = (384 / 5, "384/5") if p.get("vinculo_viga", "biapoiada") == "biapoiada" else (384.0, "384")
        kv = c_ * EIv / Lv ** 4
        add("k_viga", "Mola horizontal da viga de coroamento no topo", kv, "kN/m/m",
            f"I = fator · h · b³ / 12 = {br(p.get('fator_I_viga', 0.5))} · {br(p['h_viga'])} · {br(p['b_viga'])}³ / 12 = "
            f"{br(Iv, 5)} m⁴; E·I = {br(EIv, 0)} kN·m²; viga de coroamento {p.get('vinculo_viga', 'biapoiada')} de vão L = {br(Lv)} m sob carga "
            f"uniforme: k = {txt} · E·I / L⁴ = {br(kv, 0)} kN/m por metro de cortina (só nas alternativas com viga de coroamento)")
    else:
        add("k_viga", "Mola horizontal da viga de coroamento no topo", 0.0, "kN/m/m", "vão não informado: mola não considerada")
    g1 = p["camadas"][0]["gamma"]
    w = (p["gamma_concreto"] - g1) * A / se
    add("w_parede", "Peso da placa no PLAXIS (além do solo deslocado)", w, "kN/m/m",
        f"w = (γc − γsolo) · A / s = ({br(p['gamma_concreto'], 0)} − {br(g1, 1)}) · {br(A, 4)} / {br(se)} = {br(w, 3)}")
    # cisalhamento da estaca (NBR 6118 modelo I, só concreto)
    fctd = 0.21 * fck ** (2 / 3) / 1.4
    bw = De * math.sqrt(math.pi) / 2
    dd = 0.9 * bw
    Vc = 0.6 * fctd * 1000 * bw * dd
    if p.get("V_Rd"):
        add("V_estaca", "Cortante resistente da estaca", p["V_Rd"], "kN", "informado pelo usuário")
    else:
        add("V_estaca", "Cortante resistente da estaca (só concreto)", Vc, "kN",
            f"NBR 6118 modelo I: fctd = 0,21 · fck^(2/3) / 1,4 = {br(fctd, 3)} MPa; círculo trocado por quadrado de mesma "
            f"área: bw = D · √π / 2 = {br(bw, 3)} m, d = 0,9 · bw = {br(dd, 3)} m; Vc0 = 0,6 · fctd · bw · d = {br(Vc, 1)} kN")
    # aço
    uso = p.get("tirante_uso", "permanente")
    FSa = FS_ACO_USO.get(uso, 1.75)
    add("FS_aco", "Fator de segurança do aço", FSa, "", f"NBR 5629, tirante {uso}: FS = {br(FSa, 2)}")
    cd = cordoalha_catalogo(uso)
    Ap = cd["secao_mm2"]
    fpyk = cd["escoamento_carga_kN"] * 1000 / Ap
    Tadm = cd["carga_trabalho_kN"]
    add("A_cord", "Área de uma cordoalha", Ap, "mm²",
        f"catálogo Solotrat, cordoalha CP-190 RB {cd['bitola']} (feixe dividido pelo nº de cordoalhas): "
        f"A = {br(Ap, 1)} mm², escoamento {br(cd['escoamento_carga_kN'], 1)} kN, ruptura {br(cd['rutura_carga_kN'], 1)} kN")
    add("T_adm_cordoalha", "Carga admissível por cordoalha", Tadm, "kN",
        f"T_adm = 0,9 · escoamento / FS = 0,9 · {br(cd['escoamento_carga_kN'], 1)} / {br(FSa, 2)} = {br(Tadm, 1)} kN")
    EAc = p["E_aco"] * 1e6 * Ap * 1e-6
    add("EA_cordoalha", "Rigidez axial de uma cordoalha", EAc, "kN",
        f"EA = E · A = {br(p['E_aco'], 0)}·10⁶ · {br(Ap, 1)}·10⁻⁶ = {br(EAc, 0)} kN")
    sr = p["f_r"] * p["p_inj"]
    add("sigma_r", "Pressão residual efetiva da injeção σ'_r", sr, "kPa",
        f"σ'_r = f_r · p_inj = {br(p['f_r'])} · {br(p['p_inj'], 0)} = {br(sr, 1)} kPa (no bulbo vale max(σ'_v; σ'_r))")
    # NA no lado escavado
    zwe = max(p["zw"], p["H"])
    add("zw_escavacao", "NA no lado escavado (profundidade)", zwe, "m",
        f"z_w,esc = max(z_w; H) = max({br(p['zw'])}; {br(p['H'])}) = {br(zwe)} m: rebaixado no fundo quando estiver acima dele")
    # camadas: E e K
    z = 0.0
    cam = []
    for i, cm in enumerate(p["camadas"]):
        E, txt = E_camada(cm, N_sondagem(cm, z, z + cm["espessura"], p.get("sondagem")))
        nu = cm["nu"]
        Eoed = E * (1 - nu) / ((1 + nu) * (1 - 2 * nu))
        ka = math.tan(math.radians(45 - cm["phi"] / 2)) ** 2
        cam.append({"i": i, "nome": cm["nome"], "z_topo": z, "z_base": z + cm["espessura"], "E": E, "E_txt": txt,
                    "Eoed": Eoed, "Ka": ka, "Kp": 1 / ka, "K0": 1 - math.sin(math.radians(cm["phi"])),
                    "phi": cm["phi"], "psi": max(cm["phi"] - 30.0, 0.0),
                    "kh": 2.1 * Eoed ** (4 / 3) / EI ** (1 / 3)})
        z += cm["espessura"]
    d["camadas"] = cam
    for c in cam:
        add(f"E_{c['i']}", f"E da camada {c['nome']}", c["E"] / 1000, "MPa", c["E_txt"])
    from .perfil import omega_cunha, Perfil
    oc = omega_cunha(p)
    d["terreno"] = oc
    if oc["tipo"] != T.HORIZONTAL:
        add("omega_eq", "Inclinação equivalente do terreno na cunha ativa ω", oc["omega"], "°",
            f"{oc['descricao']}. Cunha ativa de Rankine na superfície: b = H · tan(45° − φ'm/2) = {br(p['H'])} · "
            f"tan(45° − {br(oc['phi_m'], 1)}°/2) = {br(oc['b'])} m (φ'm = média de φ' de 0 a H pela espessura). "
            f"Cota do terreno em x = b: {br(oc['y_b'])} m; ω = atan({br(oc['y_b'])} / {br(oc['b'])}) = "
            f"{br(oc['omega_bruto'], 1)}°" + (" → terreno descendo: ω = 0 no empuxo (a favor da segurança)"
                                                if oc["omega_bruto"] < 0 else "")
            + (f" → ω ≥ φ' mínimo ({br(oc['phi_min'], 1)}°): Coulomb com talude não existe, usa Ka do terreno "
               "horizontal e o empuxo vem da cunha de tentativa (linha abaixo)" if oc.get("rankine_invalido") else ""))
    pf = Perfil(p)
    ing = pf.terreno.get("ingremes") or []
    if ing:
        add("terreno_ingreme", "AVISO: trecho do terreno mais íngreme que φ'", max(t["angulo"] for t in ing), "°",
            "; ".join(t["texto"] for t in ing) + ". Sem coesão esse talude não para em pé sozinho; o cálculo manual "
            "não verifica essa ruptura local (acima dos tirantes), ela aparece na estabilidade global do programa")
    cu = pf.culmann_res
    if cu:
        add("f_terreno", "Conferência do empuxo pela cunha de tentativa (terreno real)", cu["f"], "",
            f"Coulomb/Culmann, parede lisa, φ'm = {br(cu['phi_m'], 1)}°, c'm = {br(cu['c_m'], 1)} kPa só abaixo da "
            f"trinca de tração z_c = {br(cu['z_trinca'])} m: maior empuxo no plano a θ = {br(cu['theta'], 1)}° "
            f"(b = {br(cu['b'])} m na superfície): P'a,C = {br(cu['P'], 1)} kN/m contra P'a = "
            f"{br(cu['Pa_rankine'], 1)} kN/m pelo diagrama com o ω equivalente. f = máx(1; P'a,C / P'a) = "
            f"{br(cu['f'], 3)}" + (" → o diagrama de σ'a é multiplicado por f" if cu["f"] > 1 else
                                   " → o diagrama já cobre (f = 1)"))
    for c in cam:
        if oc["omega"] > 0:
            c["Ka"] = pf.ka_atras(c["phi"])
            add(f"K_{c['i']}", f"Coeficientes de empuxo: {c['nome']}", c["Ka"], "",
                f"Coulomb com talude (ω = {br(oc['omega'], 1)}°), parede vertical lisa (δ = 0, como no GEO5): "
                f"Ka = cos²φ / [1 + √(sen φ · sen(φ − ω) / cos ω)]² = {br(c['Ka'], 3)} (empuxo horizontal); "
                f"na frente (fundo horizontal): Kp = tan²(45 + φ/2) = {br(c['Kp'], 3)}; Jaky: K0 = 1 − sen φ = "
                f"{br(c['K0'], 3)}")
        else:
            add(f"K_{c['i']}", f"Coeficientes de empuxo: {c['nome']}", c["Ka"], "",
                f"Rankine: Ka = tan²(45 − φ/2) = {br(c['Ka'], 3)}; Kp = 1/Ka = {br(c['Kp'], 3)}; "
                f"Jaky: K0 = 1 − sen φ = {br(c['K0'], 3)}")
    if p.get("programa") == "plaxis":
        for c in cam:
            add(f"psi_{c['i']}", f"Dilatancy angle ψ (PLAXIS): {c['nome']}", c["psi"], "°",
                f"Bolton (1986): ψ = máx(φ' − 30°; 0) = máx({br(c['phi'], 1)} − 30; 0) = {br(c['psi'], 1)}°")
    for c in cam:
        add(f"kh_{c['i']}", f"Coeficiente de reação horizontal: {c['nome']}", c["kh"], "kN/m³",
            f"Schmitt (1995): Eoed = E(1−ν)/((1+ν)(1−2ν)) = {br(c['Eoed'], 0)} kPa; "
            f"k_h = 2,1 · Eoed^(4/3) / EI^(1/3) = {br(c['kh'], 0)} kN/m³ (método da viga sobre apoio elástico, estimativa do deslocamento)")
    return out, d


def parametros(p):
    """Dicionário usado pelo cálculo manual e pela otimização (mesmos nomes dos pacotes anteriores)."""
    _, d = derivados(p)
    par = {k: p[k] for k in ("fator_aparente", "fator_carga_inicial", "FS_passivo", "FS_bulbo", "D_bulbo", "cord_min", "cord_max",
                             "bulbo_min", "bulbo_max", "livre_min", "folga_cunha_abs", "folga_cunha_H", "vao_min_fundo",
                             "vao_max_fundo", "vao_max_fundo_1linha", "vao_min", "ficha_min", "ficha_max",
                             "passo_ficha", "passo_comprimento", "escavar_abaixo", "D_estaca", "s_estaca",
                             "b_viga", "h_viga", "z1_min_sem_viga", "folga_viga_linha1")}
    par["linha1_viga"] = p.get("linha1_viga", "comparar as duas")
    par["k_viga"] = d.get("k_viga", 0.0)
    par["L_viga_vao"] = p.get("L_viga_vao") or 0.0
    par["viga_apoio"] = ("fixo" if p.get("viga_apoio", "").startswith("apoio fixo")
                         else "mola" if p.get("viga_apoio", "").startswith("mola") else "nao")
    par["vinculo_viga"] = p.get("vinculo_viga", "biapoiada")
    par["M_Rd_estaca"] = p["M_Rd"] or None
    par["T_adm_cordoalha"] = d["T_adm_cordoalha"]
    par["EA_cordoalha"] = d["EA_cordoalha"]
    par["cordoalha"] = "CP-190 RB " + cordoalha_catalogo(p.get("tirante_uso", "permanente"))["bitola"]
    par["A_cord"] = d["A_cord"]
    par["FS_aco"] = d["FS_aco"]
    par["tirante_uso"] = p.get("tirante_uso", "permanente")
    par["barras"] = barras_para(p)
    par["E_barra"] = p.get("E_barra", 206.0)
    par["EI_parede"] = d["EI_parede"]
    par["precos"] = {k[3:]: p[k] for k in p if k.startswith("pr_")}
    par["precos"]["sobra_cordoalha"] = p["sobra_cordoalha"]
    par["atrito"] = {"NSPT_perfil": [(s["prof"], s["N"]) for s in p.get("sondagem") or []],
                     "N_max": p["N_max"], "abaixo_impenetravel": False,
                     "sigma_r": d["sigma_r"], "qs_max": p["qs_max"]}
    if p.get("modo") == "solução própria":
        q = _num_ou_none(p["p_qs"])
        par["qs_opcoes"] = [q if q is not None else str(p["p_qs"]).strip()]
    else:
        par["qs_opcoes"] = list(p["v_qs"])
    par["derivados"] = d
    return par


def barras_para(p):
    """Barras do catálogo que o programa pode usar (uso, família ou barra escolhida), da menor carga para a maior."""
    uso = "permanente" if p.get("tirante_uso", "permanente") == "permanente" else "provisorio"
    esc = p.get("barra_escolha") or AUTO_TODAS
    out = []
    for t in _catalogo().TIRANTES:
        if t["tipo"] != "Barra" or t["tipo_tirante"] != uso:
            continue
        if esc.startswith(FIXA):
            if nome_barra(t) != esc[len(FIXA):]:
                continue
        elif esc.startswith(AUTO_FAM) and t["fornecedor"] != esc[len(AUTO_FAM):]:
            continue
        out.append(t)
    return sorted(out, key=lambda t: (t["carga_trabalho_kN"], t["peso_kg_m"]))


def grade(p):
    """Listas a combinar. viga_topo: 0 = sem viga; 1 = com viga e a 1.ª linha abaixo dela, em longarina própria,
    na profundidade z1; 2 = com viga e uma linha ancorada na própria viga de coroamento (z = h/2), mais as demais a partir de z1
    (n_linhas conta a linha da viga). Com viga, z1 precisa ficar a pelo menos h + folga do topo."""
    g = {k: list(p.get("v_" + k) or [1.0]) for k in CHAVES_VARIAR if k not in ("viga_topo", "aco")}
    if p.get("programa") == "slide":     # a protensão não entra no Slide: não multiplica alternativas iguais para ele
        g["f_protensao"] = [1.0]
    op = p.get("viga_topo", "com viga")
    modo = p.get("linha1_viga", "comparar as duas")
    com = [2] if modo == "na viga" else ([1] if modo.startswith("abaixo") else [1, 2])
    g["viga_topo"] = [0] if op == "sem viga" else (com if op == "com viga" else [0] + com)
    ta = p.get("tirante_aco", "cordoalha")
    g["aco"] = ["cordoalha", "barra"] if ta.startswith("comparar") else [ta]
    if op != "sem viga":
        zmin = p["h_viga"] + p.get("folga_viga_linha1", 0.5)
        if not any(z >= zmin - 1e-9 for z in g["z1"]):
            g["z1"] = sorted(set(g["z1"]) | {round(math.ceil(zmin * 10 - 1e-9) / 10, 2)})
    return g
