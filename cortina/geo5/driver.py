"""Automação do GEO5 2024 (Fine) pelo Windows: abre o programa, importa um arquivo GEO5 XML, calcula, exporta o
relatório em texto e salva o .gp?/.xml. Não há API oficial do GEO5; o caminho estável é:

    File > Import > "GEO5 XML file into data ..."   (entrada de dados)
    Analysis > Analysis (e o botão de cada etapa de construção)        (cálculo)
    File > Print document > Save > "Simple text Unicode UTF-8 (*.txt)" (resultados em texto)

Tudo por mensagens do Windows e teclado (pywinauto, backend win32). O GEO5 precisa ficar em primeiro plano só
nos atalhos de teclado (Alt+F, Alt+A); os cliques vão por mensagem e funcionam mesmo com a janela coberta.
"""
from __future__ import annotations

import os
import subprocess
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", message="32-bit application")

PASTA_PADRAO = r"C:\Users\User\Desktop\GEO5 2024 EN"
MODULOS = {   # nome no app -> executável e extensão nativa do GEO5
    "sheeting_check": ("SheetingCheck_5_EN.exe", ".gp2"),
    "sheeting_design": ("SheetingDesign_5_EN.exe", ".gp1"),
    "slope_stability": ("SlopeStability_5_EN.exe", ".gst"),
    "nailed_slope": ("NailedSlope_5_EN.exe", ".ghr"),
}


IMPORTAR_XML = {"sheeting_check": ["{ENTER}"], "slope_stability": ["{UP}", "{ENTER}"]}


class ErroGeo5(RuntimeError):
    pass


def _app():
    from pywinauto import Application
    return Application(backend="win32")


class Geo5:
    """Uma instância do GEO5 aberta pelo programa (um módulo)."""

    def __init__(self, modulo, pasta=PASTA_PADRAO, log=print):
        self.modulo = modulo
        self.exe = Path(pasta) / MODULOS[modulo][0]
        if not self.exe.exists():
            raise ErroGeo5(f"Não achei o GEO5: {self.exe}")
        self.log = log
        self.proc = None
        self.app = None
        self.main = None

    # ------------------------------------------------------------------ abrir / fechar
    def abrir(self, timeout=120):
        self.proc = subprocess.Popen([str(self.exe)], cwd=str(self.exe.parent))
        self.app = _app().connect(process=self.proc.pid, timeout=timeout)
        t0 = time.time()
        while time.time() - t0 < timeout:
            self._fechar_avisos(msgbox=False)      # 'Restoring files' aparece antes da janela principal ter título
            w = self.app.window(title_re=r"^GEO5 20\d\d - .*", visible_only=False)
            if w.exists():
                self.classe = w.class_name()
                break
            time.sleep(1)
        else:
            raise ErroGeo5("O GEO5 não abriu a janela principal a tempo.")
        self._fechar_avisos()
        a = self.app.window(class_name="TApplication")
        if a.exists():                       # o GEO5 abre minimizado quando chamado de fora
            try:
                a.restore()
            except Exception:  # noqa: BLE001
                pass
        self.main = self.app.window(class_name=self.classe)
        self.main.wait("visible", timeout=60)
        try:
            self.main.maximize()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1)
        self.log(f"GEO5 aberto: {self.exe.name} (processo {self.proc.pid})")
        return self

    def fechar(self, timeout=30):
        """Fecha o GEO5 pelo botão de fechar e responde 'No' a 'salvar?'. Fechar à força deixa cópias de
        recuperação, e o GEO5 mostra 'Restoring files' na próxima vez que o usuário abrir."""
        if self.proc and self.proc.poll() is None:
            try:
                for w in self.app.windows():           # fecha visualizadores e diálogos abertos
                    if w.is_visible() and w.class_name() not in (self.classe, "TApplication"):
                        try:
                            w.close()
                        except Exception:  # noqa: BLE001
                            pass
                self.main.close()
                t0 = time.time()
                while self.proc.poll() is None and time.time() - t0 < timeout:
                    mb = self._visivel("TMsgBox")
                    if mb is not None:
                        self._responder(mb, ("No", "&No"))
                    time.sleep(0.5)
            except Exception:  # noqa: BLE001
                pass
            if self.proc.poll() is None:
                self.proc.kill()
        self.proc = None

    def _fechar_avisos(self, msgbox=True):
        """Fecha mensagens que aparecem ao abrir. 'Restoring files' (cópias de recuperação): 'Postpone', que não
        apaga nada (podem ser arquivos do usuário). Outras mensagens: 'No'."""
        for w in self.app.windows():
            try:
                if w.is_visible() and "Restoring files" in w.window_text():
                    self._responder(w, ("Postpone", "&Postpone"))
            except Exception:  # noqa: BLE001
                pass
        for _ in range(5 if msgbox else 0):
            mb = self.app.window(class_name="TMsgBox")
            if not mb.exists(timeout=0.5):
                return
            self._responder(mb, ("No", "&No", "OK", "&OK"))

    def _responder(self, janela, botoes):
        for c in janela.descendants():
            if c.window_text().replace("&", "") in [b.replace("&", "") for b in botoes]:
                c.click()
                time.sleep(1)
                return True
        janela.type_keys("{ESC}")
        return False

    # ------------------------------------------------------------------ teclado e diálogos
    def _teclas(self, seq, pausa=0.6):
        self.main.set_focus()
        time.sleep(0.3)
        for s in seq:
            self.main.type_keys(s, set_foreground=True)
            time.sleep(pausa)

    def _visivel(self, classe):
        try:
            janelas = self.app.windows()
        except Exception:  # noqa: BLE001   (janela fechou durante a listagem)
            time.sleep(0.3)
            janelas = self.app.windows()
        for w in janelas:
            try:
                if w.class_name() == classe and w.is_visible():
                    return w
            except Exception:  # noqa: BLE001
                pass
        return None

    def _dialogo_arquivo(self, caminho, timeout=30, tipo=None):
        """Preenche o diálogo de abrir/salvar e confirma. O diálogo próprio do GEO5 é desenhado à mão; o programa
        passa para o diálogo do Windows (botão 'Use Windows dialog'), que tem controles padrão."""
        t0 = time.time()
        while time.time() - t0 < timeout:
            win = self._visivel("#32770")
            if win is not None:
                return self._dialogo_windows(win, caminho, tipo)
            fine = self._visivel("TEnvOpenDialogForm")
            if fine is not None:
                b = [c for c in fine.descendants() if c.class_name() == "TEnvButton" and "Windows" in c.window_text()]
                if b:
                    b[0].click()
                    time.sleep(2)
                    continue
            time.sleep(0.5)
        raise ErroGeo5("O diálogo de arquivo não apareceu.")

    def _dialogo_windows(self, dlg, caminho, tipo):
        time.sleep(1.5)                      # deixa o diálogo terminar de montar
        if tipo is not None:
            cbs = [c for c in dlg.descendants() if c.class_name() == "ComboBox" and c.is_visible()]
            for cb in cbs:
                try:
                    itens = cb.item_texts()
                except Exception:  # noqa: BLE001
                    continue
                k = next((i for i, t in enumerate(itens) if tipo.lower() in t.lower()), None)
                if k is not None:
                    for _ in range(3):
                        cb.select(k)
                        time.sleep(1)
                        if cb.selected_index() == k:
                            break
                    else:
                        raise ErroGeo5(f"Não consegui escolher o tipo '{itens[k]}' no diálogo.")
                    break
        campo, t0, vistos = None, time.time(), []
        while campo is None and time.time() - t0 < 15:
            time.sleep(0.5)
            edits = [c for c in dlg.descendants() if c.class_name() == "Edit" and c.is_visible()]
            vistos = [(c.control_id(), c.parent().control_id(), c.window_text()[:30]) for c in edits]
            campo = next((c for c in edits if c.control_id() == 1001), None)       # Salvar como
            if campo is None:                                                         # Abrir: Edit dentro do combo 1148
                campo = next((c for c in edits if c.parent().control_id() == 1148
                              or c.parent().parent().control_id() == 1148), None)
        if campo is None:
            raise ErroGeo5(f"Não achei o campo do nome do arquivo no diálogo do Windows: {vistos}")
        campo.set_edit_text(str(caminho))
        time.sleep(0.3)
        ok = [c for c in dlg.descendants() if c.class_name() == "Button" and c.control_id() == 1]
        ok[0].click()
        time.sleep(1)
        conf = self.app.window(title_re="Confirmar.*|Confirm.*", class_name="#32770", visible_only=True)
        if conf.exists(timeout=1):   # arquivo já existe: substituir
            self._responder(conf, ("Sim", "&Sim", "Yes", "&Yes"))
        t0 = time.time()
        while time.time() - t0 < 30:
            try:
                if not dlg.is_visible():
                    break
            except Exception:  # noqa: BLE001
                break
            time.sleep(0.5)

    # ------------------------------------------------------------------ operações
    def importar_xml(self, xml):
        xml = Path(xml).resolve()
        self.log(f"Importando {xml.name} (File > Import > GEO5 XML file into data)")
        # File > Import > "GEO5 XML file into data": único item no Sheeting Check, último no Slope Stability
        self._teclas(["%f", "i"] + IMPORTAR_XML.get(self.modulo, ["{ENTER}"]))
        self._dialogo_arquivo(xml)
        time.sleep(2)
        q = self.app.window(class_name="TMsgBox", visible_only=True)
        if q.exists(timeout=3):                  # "arquivo mudou, salvar?" -> No
            txt = " ".join(c.window_text() for c in q.descendants())
            if "rror" in q.window_text() or "rror" in txt:
                raise ErroGeo5(f"O GEO5 recusou o XML: {txt.strip()[:300]}")
            self._responder(q, ("No", "&No"))
        self._esperar_pronto()
        erro = self.app.window(class_name="TMsgBox", visible_only=True)
        if erro.exists(timeout=2):
            txt = " ".join(c.window_text() for c in erro.descendants())
            self._responder(erro, ("OK", "&OK"))
            raise ErroGeo5(f"Erro ao importar o XML: {txt.strip()[:300]}")

    def _esperar_pronto(self, timeout=600):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc and self.proc.poll() is not None:
                raise ErroGeo5("O GEO5 fechou durante a operação.")
            try:
                self.main.wait("ready", timeout=5)
                return
            except Exception:  # noqa: BLE001
                pass
            time.sleep(1)
        raise ErroGeo5("O GEO5 ficou ocupado por tempo demais.")

    def abrir_analise(self):
        """Analysis > Analysis: abre a tela de cálculo (o GEO5 calcula a etapa atual ao abrir)."""
        self._teclas(["%a", "{DOWN}", "{ENTER}"], pausa=1.0)
        self._esperar_pronto()

    def _listas(self):
        """Barras de botões [1] [2] ...: a de etapas (no alto) e, no Slope Stability, a de análises."""
        ls = [c for c in self.main.descendants() if c.class_name() == "TGeoCalculationList" and c.is_visible()]
        return sorted(ls, key=lambda c: c.rectangle().top)

    def etapa(self, k):
        """Clica no botão da etapa de construção k (1, 2, ...). Calcula as anteriores que faltarem."""
        lista = self._listas()[0]
        r = lista.rectangle()
        # botões [1], [2], ... com 43 px de passo, o primeiro centrado a 27 px da borda
        x = 27 + 43 * (k - 1)
        if x > r.width() - 10:
            raise ErroGeo5(f"Etapa {k} fora da barra de etapas visível (janela estreita?)")
        lista.click(coords=(x, r.height() // 2))
        time.sleep(1.5)
        self._esperar_pronto()

    # ------------------------------------------------------------------ Sheeting Design
    def copiar_dados(self):
        """Edit > Copy data: o GEO5 guarda os dados do projeto para colar em outro módulo (o Sheeting Design não
        importa XML; o caminho é importar no Sheeting Check, copiar e colar no Sheeting Design)."""
        self._teclas(["%e", "{DOWN}", "{DOWN}", "{DOWN}", "{ENTER}"])
        time.sleep(2)
        self._esperar_pronto()

    def colar_dados_novo(self, timeout=30):
        """Edit > Paste data into new project, com todos os itens marcados (OK no quadro "Data to paste")."""
        self._teclas(["%e", "{DOWN}", "{DOWN}", "{DOWN}", "{DOWN}", "{ENTER}"])
        dlg = self.app.window(class_name="TGeoDlgClipboardPaste")
        dlg.wait("visible", timeout=timeout)
        for c in dlg.descendants():
            if c.window_text().replace("&", "") == "OK":
                c.click()
                break
        else:
            raise ErroGeo5("Não achei o OK do quadro Data to paste")
        time.sleep(2)
        self._esperar_pronto()

    def reducao_passivo(self, coef):
        """Quadro Analysis do Sheeting Design: Coeff. of reduction of passive pressure = coef (recalcula)."""
        radio = campo = None
        for c in self.main.descendants():
            if not c.is_visible():
                continue
            if c.class_name() == "TEnvRadioButton" and c.window_text().startswith("Coeff. of reduction"):
                radio = c
            elif c.class_name() == "TEnvTextInputControl":
                campo = campo or c
        if radio is None or campo is None:
            raise ErroGeo5("Não achei o campo Coeff. of reduction of passive pressure (o quadro Analysis está aberto?)")
        radio.click()
        time.sleep(0.5)
        campo.click()
        campo.type_keys("^a{BACKSPACE}" + f"{coef:.2f}".replace(".", ",") + "{TAB}", set_foreground=True)
        time.sleep(2)
        self._esperar_pronto()

    # ------------------------------------------------------------------ Slope Stability
    def abrir_analise_talude(self):
        """Input > Analysis pela tecla de atalho do item (Anal_y_sis): a posição no menu muda com o modelo."""
        # confere que o quadro abriu (barra de análises visível) e repete: se outra janela tomar a frente na hora,
        # as teclas se perdem (visto em 22/12/2026 com outras sessões usando a tela)
        for tentativa in range(4):
            self._esperar_pronto()
            self._teclas(["{ESC}", "%i", "y"], pausa=0.8)
            t0 = time.time()
            while time.time() - t0 < 10:
                if len(self._listas()) >= 2:
                    time.sleep(1)
                    self._esperar_pronto()
                    return
                time.sleep(0.5)
            self.log(f"quadro Analysis não abriu (tentativa {tentativa + 1}); repetindo")
        raise ErroGeo5("Não consegui abrir o quadro Analysis do Slope Stability (Input > Analysis)")

    def _botao(self, texto):
        for c in self.main.descendants():
            if c.class_name() == "TEnvButton" and c.window_text().replace("&", "") == texto and c.is_visible():
                return c
        return None

    def analisar_talude(self, k, timeout=1800):
        """Escolhe a análise k (botões [1] [2] ... do quadro Analysis), clica em Analyze e espera terminar."""
        ls = self._listas()
        if len(ls) < 2:
            raise ErroGeo5("Não achei a barra de análises do Slope Stability (o quadro Analysis está aberto?)")
        lista = ls[-1]
        r = lista.rectangle()
        x = 16 + 33 * (k - 1)
        if x > r.width() - 10:
            raise ErroGeo5(f"Análise {k} fora da barra visível")
        lista.click(coords=(x, r.height() // 2))
        time.sleep(1)
        b = self._botao("Analyze")
        if b is None:
            raise ErroGeo5("Não achei o botão Analyze")
        b.click()
        time.sleep(2)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc and self.proc.poll() is not None:
                raise ErroGeo5("O GEO5 fechou durante a análise.")
            if self._botao("Analyze") is not None and self._botao("Terminate") is None:
                break
            time.sleep(1)
        else:
            raise ErroGeo5("A análise do Slope Stability passou do tempo limite.")
        time.sleep(1)
        self._esperar_pronto()

    def exportar_relatorio(self, txt, timeout=600):
        """File > Print document > Save como texto UTF-8."""
        txt = Path(txt).resolve()
        if txt.exists():
            txt.unlink()
        self.log("Montando o relatório (File > Print document)...")
        self._teclas(["%f", "{UP}", "{UP}", "{UP}", "{ENTER}"])   # Print document: 3º de baixo para cima
        dv = self.app.window(class_name="TFrmDocViewer")
        dv.wait("visible", timeout=timeout)
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                dv.wait("ready", timeout=5)
                break
            except Exception:  # noqa: BLE001
                time.sleep(1)
        time.sleep(1)
        painel = dv.child_window(class_name="TEnvPanel")
        painel.click(coords=(21, 30))            # botão "Save" (primeiro da barra)
        self._dialogo_arquivo(txt, tipo="UTF-8")
        t0 = time.time()
        while not txt.exists() and time.time() - t0 < 60:
            time.sleep(0.5)
        try:
            dv.close()
        except Exception:  # noqa: BLE001
            pass
        if not txt.exists():
            raise ErroGeo5("O GEO5 não gravou o relatório em texto.")
        self.log(f"Relatório: {txt}")
        return txt

    def exportar_xml(self, xml):
        xml = Path(xml).resolve()
        self._teclas(["%f", "e", "{DOWN}", "{DOWN}", "{ENTER}"])
        self._dialogo_arquivo(xml)
        return xml

    def salvar_como(self, arquivo):
        """Salva no formato nativo do GEO5 (File > Save as), para o usuário abrir depois com dois cliques."""
        arquivo = Path(arquivo).resolve()
        self._teclas(["%f", "{DOWN}", "{DOWN}", "{DOWN}", "{DOWN}", "{ENTER}"])   # Save as: 4º item do File
        self._dialogo_arquivo(arquivo)
        return arquivo


def _escapar(s):
    """type_keys trata + ^ % ~ ( ) { } como comandos."""
    out = []
    for ch in s:
        out.append("{" + ch + "}" if ch in "+^%~(){}[]" else ch)
    return "".join(out)


def ler_relatorio(txt):
    return Path(txt).read_text(encoding="utf-8-sig")
