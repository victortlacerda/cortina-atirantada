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
from . import planilha_ensaios as PE

RAIZ = Path(__file__).resolve().parents[1]
INTERFACE = RAIZ / "interface"
PROJETOS = RAIZ / "projetos"


class Trabalho:
    def __init__(self):
        self.lock = threading.Lock()
        self.rodando = False
        self.log, self.etapa, self.resumo, self.erro, self.inicio = [], "", None, None, None
        self.prog = {}

    def iniciar(self, projeto, programa, so_triagem, alternativas=None, separadas=False):
        with self.lock:
            if self.rodando:
                return False
            self.rodando, self.log, self.etapa, self.resumo, self.erro = True, [], "iniciando", None, None
            self.prog = {}
            self.inicio = time.time()
        threading.Thread(target=self._rodar, args=(projeto, programa, so_triagem, alternativas, separadas), daemon=True).start()
        return True

    def _log(self, *a):
        txt = " ".join(str(x) for x in a)
        with self.lock:
            self.log.extend(txt.split("\n"))

    def _rodar(self, projeto, programa, so_triagem, alternativas=None, separadas=False):
        try:
            motor = None
            if not so_triagem:
                if programa == "plaxis":
                    from .plaxis.motor import MotorPlaxis
                    motor = MotorPlaxis()
                elif programa == "geo5":
                    from .geo5.motor import MotorGeo5
                    motor = MotorGeo5()
                else:
                    from .slide.motor import MotorSlide
                    motor = MotorSlide()
            projeto["programa"] = programa
            self.resumo = F.executar(projeto, motor, log=self._log, so_triagem=so_triagem,
                                     progresso=self._progresso, alternativas=alternativas,
                                     separadas=separadas)
            self.etapa = "concluído"
        except Exception as e:  # noqa: BLE001
            self.erro = f"{type(e).__name__}: {e}"
            self._log("ERRO: " + self.erro)
            self._log(traceback.format_exc()[-1500:])
            self.etapa = "erro"
        finally:
            self.rodando = False

    def _progresso(self, d):
        with self.lock:
            if isinstance(d, dict):
                self.prog = d
                self.etapa = d.get("etapa", self.etapa)
            else:
                self.etapa = str(d)

    def estado(self, desde=0):
        with self.lock:
            return {"rodando": self.rodando, "etapa": self.etapa, "log": self.log[desde:], "n": len(self.log),
                    "progresso": self.prog, "pid": os.getpid(),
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
            if u.path.startswith("/exemplos/"):
                alvo = (RAIZ / urllib.parse.unquote(u.path[1:])).resolve()
                if (RAIZ / "exemplos").resolve() in alvo.parents and alvo.is_file():
                    self.send_response(200)
                    dados = alvo.read_bytes()
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Disposition", f'attachment; filename="{alvo.name}"')
                    self.send_header("Content-Length", str(len(dados)))
                    self.end_headers()
                    self.wfile.write(dados)
                    return None
                return self.send_error(404)
            if u.path == "/api/tirantes":
                from . import catalogo_tirantes as K
                return self._json({"tirantes": K.TIRANTES, "notas": (K.__doc__ or "").strip()})
            if u.path == "/api/planilha_padrao_SPT.xlsx":
                try:
                    dados = PE.modelo("spt")
                except PE.ErroPlanilha as e:
                    return self._json({"erro": str(e)}, 500)
                self.send_response(200)
                self.send_header("Content-Type", PE.TIPO_XLSX)
                self.send_header("Content-Disposition", f'attachment; filename="{PE.NOME_MODELO["spt"]}"')
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)
                return None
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
            if u.path == "/api/calculadas":
                p, _ = E.normalizar(dict(d, programa=programa))
                return self._json(F.alternativas_calculadas(p, programa))
            if u.path == "/api/derivados":
                p, erros = E.normalizar(dict(d, programa=programa))
                if erros:
                    return self._json({"erros": erros, "adotados": []})
                try:
                    adot, _ = E.derivados(p)
                except Exception as e:  # noqa: BLE001
                    return self._json({"erros": [str(e)], "adotados": []})
                if programa == "geo5":           # nomes do GEO5; item só de outro programa sai
                    adot = [dict(a, rot=E.so_programa(a["rot"], programa), conta=E.so_programa(a["conta"], programa))
                            for a in adot if E.so_programa(a["rot"], programa)]
                return self._json({"erros": [], "adotados": adot})
            if u.path == "/api/ler_spt":
                try:
                    return self._json({"ensaios": PE.ler_base64(d.get("arquivo"), "spt")})
                except PE.ErroPlanilha as e:
                    return self._json({"erro": str(e)}, 400)
            if u.path == "/api/salvar":
                nome = re.sub(r"[^\w\-]+", "_", d.get("nome") or "projeto").strip("_") or "projeto"
                E.gravar(dict(d, programa=programa), PROJETOS / f"{nome}.json")
                return self._json({"ok": True, "arquivo": f"projetos/{nome}.json"})
            if u.path == "/api/rodar":
                proj = d.get("projeto") or {}
                p, erros = E.normalizar(dict(proj, programa=programa))
                if erros:
                    return self._json({"ok": False, "erros": erros})
                alts = [a for a in re.split(r"[,;\s]+", str(d.get("alternativas") or "")) if a] or None
                ok = trabalho.iniciar(proj, programa, bool(d.get("so_triagem")), alts, bool(d.get("separadas")))
                return self._json({"ok": ok, "erros": [] if ok else ["já existe um cálculo rodando"]})
            if u.path == "/api/abrir_plaxis":
                exe, porta, senha = d.get("exe"), d.get("porta", 10000), d.get("senha")
                if not exe or not Path(exe).exists():
                    return self._json({"ok": False, "erro": f"não achei {exe}"})
                if not senha:
                    return self._json({"ok": False, "erro": "digite a senha do servidor de scripts"})
                abrir_independente([exe, f"--AppServerPort={int(porta)}", f"--AppServerPassword={senha}"])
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


def abrir_independente(cmd):
    """Abre um programa (PLAXIS) fora da árvore deste processo: se a janela do programa fechar, o PLAXIS continua."""
    if os.name != "nt":
        return subprocess.Popen(cmd, start_new_session=True)
    base = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        return subprocess.Popen(cmd, creationflags=base | subprocess.CREATE_BREAKAWAY_FROM_JOB, close_fds=True)
    except OSError:
        return subprocess.Popen(cmd, creationflags=base, close_fds=True)


class ServidorExclusivo(ThreadingHTTPServer):
    """No Windows, SO_REUSEADDR deixa dois programas na mesma porta e o navegador fala com o errado.
    Aqui a porta é exclusiva: se já estiver em uso, o programa passa para a próxima."""
    allow_reuse_address = False

    def server_bind(self):
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def servir(programa, porta, abrir=True):
    trabalho = Trabalho()
    srv = None
    for p in range(porta, porta + 20):
        try:
            srv = ServidorExclusivo(("127.0.0.1", p), criar_handler(programa, trabalho))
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
