"""Log por caso no padrão do plaxis2d-automacao: tentar, opcional e definir.

Aqui a "API" é o próprio arquivo do Slide (.sli dentro do .slim): cada valor gravado é lido de volta e
comparado com o pretendido; o log registra qual grafia (formato de linha) foi usada e o que foi lido.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path


class ErroModelo(RuntimeError):
    pass


class Registro:
    def __init__(self, caso_id):
        self.info = {"caso": caso_id, "inicio": datetime.now().isoformat(timespec="seconds"),
                     "status": "iniciado", "grafias": [], "aplicado": {}, "avisos": [], "erros": [],
                     "nao_testado": []}

    # ------------------------------------------------------------------ padrão plaxis2d-automacao
    def tentar(self, rotulo, *opcoes):
        erros = []
        for i, fn in enumerate(opcoes):
            try:
                r = fn()
                self.info["grafias"].append(f"{rotulo}: opção {i + 1}")
                return r
            except Exception as e:  # noqa: BLE001
                erros.append(f"{type(e).__name__}: {e}")
        raise ErroModelo(f"{rotulo}: nenhuma opção funcionou -> " + " | ".join(erros))

    def opcional(self, rotulo, *opcoes):
        try:
            return self.tentar(rotulo, *opcoes)
        except ErroModelo as e:
            self.aviso(f"[ignorado] {e}"[:400])
            return None

    def definir(self, sli, rotulo, padrao, valor, ler=None, tol=1e-6):
        """Troca o campo que casa com `padrao` (regex com 2 grupos: antes e depois do valor) e lê de volta."""
        novo, n = re.subn(padrao, lambda m: f"{m.group(1)}{valor}{m.group(2)}", sli, count=1)
        if n != 1:
            raise ErroModelo(f"{rotulo}: campo não encontrado no .sli")
        lido = (ler or (lambda t: re.search(padrao, t).group(0)))(novo)
        self.conferir(rotulo, valor, lido, tol)
        return novo

    def conferir(self, rotulo, esperado, lido, tol=1e-6):
        ok = _igual(esperado, lido, tol)
        self.info["aplicado"][rotulo] = {"esperado": esperado, "lido": lido, "ok": ok}
        if not ok:
            self.erro(f"{rotulo}: gravado {esperado!r}, lido {lido!r}")
        return ok

    def aviso(self, msg):
        self.info["avisos"].append(msg)

    def erro(self, msg):
        self.info["erros"].append(msg)

    def gravar(self, pasta):
        self.info["fim"] = datetime.now().isoformat(timespec="seconds")
        Path(pasta).mkdir(parents=True, exist_ok=True)
        caminho = Path(pasta) / "modelo_info.json"
        caminho.write_text(json.dumps(self.info, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        return caminho


def _igual(a, b, tol):
    if isinstance(a, (int, float)) and not isinstance(a, bool):
        try:
            return abs(float(a) - float(b)) <= tol * max(1.0, abs(float(a)))
        except (TypeError, ValueError):
            return False
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_igual(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(_igual(a[k], b[k], tol) for k in a)
    return a == b
