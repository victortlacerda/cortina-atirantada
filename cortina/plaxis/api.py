"""Ajudantes da API do PLAXIS 2D (plxscripting), no mesmo padrão do victortlacerda/plaxis2d-automacao.

- tentar(): tenta grafias alternativas de um comando e registra qual funcionou.
- definir(): setproperties primeiro (recusa nome errado); setattr só se o proxy confirmar (.value).
- ativar()/desativar(): acham o objeto pelo nome também nas coleções do modo Staged construction,
  onde o PLAXIS costuma renomear (ex.: Plate_1 -> Plate_1_1).

Tudo que lida com estruturas (placa, interface, tirante, embedded beam, carga, protensão) está
marcado [não testado] até rodar no PLAXIS 2D 2024.2 real: cada passo grava no log a grafia usada.
"""
from __future__ import annotations

import getpass
import os
from pathlib import Path


class ErroPlaxis(RuntimeError):
    pass


def tentar(log, rotulo, *opcoes):
    erros = []
    for i, fn in enumerate(opcoes):
        try:
            r = fn()
            if i:
                log.append(f"{rotulo}: opção {i + 1}")
            return r
        except Exception as e:  # noqa: BLE001 - a API levanta tipos variados
            erros.append(f"{type(e).__name__}: {e}")
    raise ErroPlaxis(f"{rotulo}: nenhuma opção funcionou -> " + " | ".join(erros))


def opcional(log, rotulo, *opcoes):
    try:
        return tentar(log, rotulo, *opcoes)
    except ErroPlaxis as e:
        log.append(f"[ignorado] {e}"[:500])
        return None


def definir(log, obj, nome, valor, alternativas=()):
    nomes = (nome,) + tuple(alternativas)
    ops = [lambda n=n: obj.setproperties(n, valor) for n in nomes]
    for n in nomes:
        def via_attr(n=n):
            setattr(obj, n, valor)
            if not hasattr(getattr(obj, n), "value"):
                raise ErroPlaxis(f"{n}: atributo local, não chegou ao PLAXIS")
        ops.append(via_attr)
    return tentar(log, f"{nome}={valor!r}", *ops)


def valor(x):
    return getattr(x, "value", x)


def nome_de(obj):
    try:
        return str(valor(obj.Name))
    except Exception:  # noqa: BLE001
        return str(obj)


def achar(res, chave):
    """Dos objetos devolvidos por um comando (lista ou objeto), o primeiro cujo nome contém `chave`."""
    itens = res if isinstance(res, (list, tuple)) else [res]
    for it in itens:
        if chave.lower() in nome_de(it).lower():
            return it
    raise ErroPlaxis(f"nenhum objeto com '{chave}' em {[nome_de(i) for i in itens]}")


COLECOES = ("Soils", "Plates", "Interfaces", "NodeToNodeAnchors", "FixedEndAnchors", "EmbeddedBeams", "EmbeddedBeamRows",
            "LineLoads", "Lineloads")


def _parentes(g, nome):
    """Objetos do modo Staged construction cujo nome é `nome` ou começa com `nome_`."""
    achados = []
    for col in COLECOES:
        try:
            for it in getattr(g, col):
                n = nome_de(it)
                if n == nome or n.startswith(nome + "_"):
                    achados.append(it)
        except Exception:  # noqa: BLE001
            continue
    return achados


def _aplicar(log, g, acao, obj, fase, rotulo):
    nome = nome_de(obj)
    def por_colecao():
        filhos = _parentes(g, nome)
        if not filhos:
            raise ErroPlaxis(f"{nome}: nada nas coleções")
        for f in filhos:
            getattr(g, acao)(f, fase)
        return filhos
    return tentar(log, f"{acao} {rotulo or nome}",
                  lambda: getattr(g, acao)(obj, fase),
                  lambda: getattr(obj, acao)(fase),
                  lambda: getattr(g, acao)(getattr(g, nome), fase),
                  por_colecao)


def ativar(log, g, obj, fase, rotulo=None):
    return _aplicar(log, g, "activate", obj, fase, rotulo)


def desativar(log, g, obj, fase, rotulo=None):
    return _aplicar(log, g, "deactivate", obj, fase, rotulo)


def objeto_em_fases(g, obj):
    """No modo Staged construction, o objeto 'filho' (ex.: NodeToNodeAnchor_1_1) se existir."""
    filhos = _parentes(g, nome_de(obj))
    return filhos[0] if filhos else obj


# ---------------------------------------------------------------------- conexão
PASTA = Path(__file__).resolve().parents[1]


def ler_senha(arg=None):
    if arg:
        p = Path(arg)
        if p.exists():
            return p.read_text(encoding="utf-8").strip()
        if not arg.lower().endswith(".txt"):
            return arg                      # a própria senha
        print(f"Arquivo de senha não encontrado: {arg}")
    if os.environ.get("PLAXIS_PASSWORD"):
        return os.environ["PLAXIS_PASSWORD"]
    for p in (PASTA / "windows" / "senha_plaxis.txt", PASTA / "senha_plaxis.txt"):
        if p.exists():
            return p.read_text(encoding="utf-8").strip()
    return getpass.getpass("Senha do servidor de scripts do PLAXIS 2D: ")


def conectar(porta=10000, senha=None, host="localhost"):
    from plxscripting.easy import new_server
    return new_server(host, porta, password=senha)
