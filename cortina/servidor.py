"""Servidor local da interface HTML (só no seu computador, 127.0.0.1). Sem dependências além do Python.

    python programa_plaxis.py      ->  abre http://127.0.0.1:8765 no navegador
    python programa_slide.py       ->  abre http://127.0.0.1:8766

A página (interface/index.html) monta o formulário a partir de entrada.CAMPOS, mostra os croquis ao vivo e os
valores calculados pelo programa, e roda o fluxo (fluxo.executar) numa thread, com o log na tela.
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import subprocess
import threading
import time
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import entrada as E
from . import fluxo as F

RAIZ = Path(__file__).resolve().parents[1]
INTERFACE = RAIZ / "interface"
PROJETOS = RAIZ / "projetos"


class Trabalho:
    def __init__(self):
        self.lock = threading.Lock()
        self.rodando = False
        self.log, self.etapa, self.resumo, self.erro, self.inicio = [], "", None, None, None

    def iniciar(self, projeto, programa, so_triagem):
        with self.lock:
            if self.rodando:
                return False
            self.rodando, self.log, self.etapa, self.resumo, self.erro = True, [], "iniciando", None, None
            self.inicio = time.time()
        threading.Thread(target=self._rodar, args=(projeto, programa, so_triagem), daemon=True).start()
        return True

    def _log(self, *a):
        txt = " ".join(str(x) for x in a)
        with self.lock:
            self.log.extend(txt.split("\n"))

    def _rodar(self, projeto, programa, so_triagem):
        try:
            motor = None
            if not so_triagem:
                if programa == "plaxis":
                    from .plaxis.motor import MotorPlaxis
                    motor = MotorPlaxis()
                else:
                    from .slide.motor import MotorSlide
                    motor = MotorSlide()
            projeto["programa"] = programa
            self.resumo = F.executar(projeto, motor, log=self._log, so_triagem=so_triagem,
                                     progresso=lambda t: setattr(self, "etapa", t))
            self.etapa = "concluído"
        except Exception as e:  # noqa: BLE001
            self.erro = f"{type(e).__name__}: {e}"
            self._log("ERRO: " + self.erro)
            self._log(traceback.format_exc()[-1500:])
            self.etapa = "erro"
        finally:
            self.rodando = False

    def estado(self, desde=0):
        with self.lock:
            return {"rodando": self.rodando, "etapa": self.etapa, "log": self.log[desde:], "n": len(self.log),
                    "resumo": self.resumo, "erro": self.erro,
                    "segundos": round(time.time() - self.inicio) if self.inicio else 0}


def criar_handler(programa, trabalho):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, dados, codigo=200):
            corpo = json.dumps(dados, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(corpo)

        def _arquivo(self, caminho):
            caminho = Path(caminho)
            if not caminho.is_file():
                self.send_error(404)
                return
            tipo = mimetypes.guess_type(str(caminho))[0] or "application/octet-stream"
            if tipo.startswith("text/") or tipo in ("application/javascript", "application/json"):
                tipo += "; charset=utf-8"
            dados = caminho.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(dados)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(dados)

        def _corpo(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n).decode("utf-8") or "{}")

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            if u.path in ("/", "/index.html"):
                return self._arquivo(INTERFACE / "index.html")
            if u.path.startswith("/static/"):
                alvo = (INTERFACE / u.path[len("/static/"):]).resolve()
                if INTERFACE.resolve() in alvo.parents:
                    return self._arquivo(alvo)
                return self.send_error(403)
            if u.path.startswith("/resultados/"):
                alvo = (RAIZ / urllib.parse.unquote(u.path[1:])).resolve()
                if (RAIZ / "resultados").resolve() in alvo.parents:
                    return self._arquivo(alvo)
                return self.send_error(403)
            if u.path == "/api/esquema":
                return self._json(E.esquema(programa))
            if u.path == "/api/status":
                return self._json(trabalho.estado(int(q.get("desde", ["0"])[0])))
            if u.path == "/api/projetos":
                PROJETOS.mkdir(exist_ok=True)
                return self._json(sorted(p.stem for p in PROJETOS.glob("*.json")) +
                                  sorted("exemplos/" + p.stem for p in (RAIZ / "exemplos").glob("*.json")))
            if u.path == "/api/carregar":
                nome = q.get("nome", [""])[0]
                arq = (RAIZ / (nome + ".json")) if nome.startswith("exemplos/") else PROJETOS / f"{nome}.json"
                if not arq.exists():
                    return self._json({"erro": "projeto não encontrado"}, 404)
                return self._json(E.ler(arq))
            return self.send_error(404)

        def do_POST(self):
            u = urllib.parse.urlparse(self.path)
            try:
                d = self._corpo()
            except ValueError:
                return self._json({"erro": "JSON inválido"}, 400)
            if u.path == "/api/derivados":
                p, erros = E.normalizar(dict(d, programa=programa))
                if erros:
                    return self._json({"erros": erros, "adotados": []})
                try:
                    adot, _ = E.derivados(p)
                except Exception as e:  # noqa: BLE001
                    return self._json({"erros": [str(e)], "adotados": []})
                return self._json({"erros": [], "adotados": adot})
            if u.path == "/api/salvar":
                nome = re.sub(r"[^\w\-]+", "_", d.get("nome") or "projeto").strip("_") or "projeto"
                E.gravar(dict(d, programa=programa), PROJETOS / f"{nome}.json")
                return self._json({"ok": True, "arquivo": f"projetos/{nome}.json"})
            if u.path == "/api/rodar":
                proj = d.get("projeto") or {}
                p, erros = E.normalizar(dict(proj, programa=programa))
                if erros:
                    return self._json({"ok": False, "erros": erros})
                ok = trabalho.iniciar(proj, programa, bool(d.get("so_triagem")))
                return self._json({"ok": ok, "erros": [] if ok else ["já existe um cálculo rodando"]})
            if u.path == "/api/abrir_plaxis":
                exe, porta, senha = d.get("exe"), d.get("porta", 10000), d.get("senha")
                if not exe or not Path(exe).exists():
                    return self._json({"ok": False, "erro": f"não achei {exe}"})
                if not senha:
                    return self._json({"ok": False, "erro": "digite a senha do servidor de scripts"})
                subprocess.Popen([exe, f"--AppServerPort={int(porta)}", f"--AppServerPassword={senha}"])
                return self._json({"ok": True})
            if u.path == "/api/abrir_pasta":
                alvo = (RAIZ / (d.get("pasta") or "resultados")).resolve()
                if RAIZ.resolve() in alvo.parents or alvo == RAIZ.resolve():
                    if hasattr(os, "startfile"):
                        os.startfile(str(alvo))  # noqa: S606
                    return self._json({"ok": True})
                return self._json({"ok": False}, 403)
            return self.send_error(404)
    return H


def servir(programa, porta, abrir=True):
    trabalho = Trabalho()
    srv = None
    for p in range(porta, porta + 20):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), criar_handler(programa, trabalho))
            porta = p
            break
        except OSError:
            continue
    if srv is None:
        raise SystemExit("Nenhuma porta livre para a interface.")
    url = f"http://127.0.0.1:{porta}/"
    print(f"Programa {programa.upper()} rodando em {url}\nDeixe esta janela aberta. Para sair, feche a janela ou Ctrl+C.")
    if abrir:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
