"""plxscripting falso: aceita a API usada em cortina/ e extrair_resultados.py e devolve dados plausíveis.
Serve só para testar o fluxo (montar -> calcular -> extrair -> interpretar) sem o PLAXIS."""
import math

LOG = []


class Obj:
    def __init__(self, nome, **kw):
        self.__dict__["Name"] = nome
        self.__dict__.update(kw)

    def setproperties(self, *a):
        for k, v in zip(a[::2], a[1::2]):
            self.__dict__[k] = v
        LOG.append(("set", self.Name, a))

    def echo(self):
        return repr(self.__dict__)

    def __repr__(self):
        return self.Name


class Phase(Obj):
    def __init__(self, nome):
        super().__init__(nome, Identification=nome, Deform=Obj("Deform"), Reached=Obj("Reached", SumMsf=0.0))


class Input:
    def __init__(self):
        self.reset()

    def reset(self):
        self.cont = {}
        self.Project = Obj("Project")
        self.SoilContour = Obj("SoilContour", initializerectangular=lambda *a: LOG.append(("contorno", a)))
        self.InitialPhase = Phase("InitialPhase")
        self.InitialPhase.Identification = "Initial phase"
        self.Phases = [self.InitialPhase]
        self.Soils, self.Plates, self.Interfaces, self.NodeToNodeAnchors = [], [], [], []
        self.FixedEndAnchors = []
        self.EmbeddedBeams, self.LineLoads, self.mats = [], [], []
        self.Water = Obj("Water", GlobalWaterLevel={})
        self.ativos = {}

    def _novo(self, tipo):
        self.cont[tipo] = self.cont.get(tipo, 0) + 1
        return f"{tipo}_{self.cont[tipo]}"

    def setproperties(self, *a):
        LOG.append(("global", a))

    def _mat(self, tipo):
        m = Obj(self._novo(tipo))
        self.mats.append(m)
        return m

    def soilmat(self): return self._mat("SoilMat")
    def platemat(self): return self._mat("PlateMat")
    def anchormat(self): return self._mat("AnchorMat")
    def embeddedbeammat(self): return self._mat("EmbeddedBeamMat")

    def gotostructures(self): pass
    def gotoflow(self): pass
    def gotomesh(self): pass
    def gotostages(self): pass

    def polygon(self, *pts):
        assert len(pts) >= 3
        s = Obj(self._novo("Soil"), pts=pts)
        self.Soils.append(s)
        return [Obj(self._novo("Polygon")), s]

    def _linha(self, col, tipo, a, b, **kw):
        o = Obj(self._novo(tipo), a=a, b=b, **kw)
        col.append(o)
        return [Obj(self._novo("Point")), Obj(self._novo("Point")), Obj(self._novo("Line")), o]

    def plate(self, a, b): return self._linha(self.Plates, "Plate", a, b)
    def posinterface(self, a, b): return self._linha(self.Interfaces, "PositiveInterface", a, b)
    def neginterface(self, a, b): return self._linha(self.Interfaces, "NegativeInterface", a, b)
    def n2nanchor(self, a, b): return self._linha(self.NodeToNodeAnchors, "NodeToNodeAnchor", a, b,
                                                  AdjustPrestress={}, PrestressForce={})
    def fixedendanchor(self, a):
        o = Obj(self._novo("FixedEndAnchor"), a=a)
        self.FixedEndAnchors.append(o)
        return [Obj(self._novo("Point")), o]
    def embeddedbeam(self, a, b): return self._linha(self.EmbeddedBeams, "EmbeddedBeam", a, b)
    def lineload(self, a, b): return self._linha(self.LineLoads, "LineLoad", a, b)

    def waterlevel(self, *pts):
        return Obj("UserWaterLevel_1", pts=pts)

    def mesh(self, f=None):
        return "ok"

    def phase(self, prev):
        ph = Phase(f"Phase_{len(self.Phases)}")
        self.Phases.append(ph)
        return ph

    def activate(self, obj, fase):
        self.ativos.setdefault(fase.Name, []).append(obj.Name)

    def deactivate(self, obj, fase):
        self.ativos.setdefault(fase.Name, []).append("-" + obj.Name)

    def calculate(self):
        for ph in self.Phases[1:]:
            ph.CalculationResult = "1"
            ph.LogInfo = "0"
        fs = self.Phases[-1]
        assert fs.DeformCalcType == "Safety"
        hs = any("HS" in str(m.__dict__.get("Identification", "")) for m in self.mats)
        fs.Reached.SumMsf = 1.62 if hs else 1.55

    def save(self, caminho):
        open(caminho, "w").write("falso")

    def view(self, ph):
        return 10001


_G = Input()


class Server:
    def new(self):
        _G.reset()

    def open(self, caminho):
        LOG.append(("open", caminho))

    def save(self, caminho):
        open(caminho, "w").write("falso")


class RT:
    def __init__(self, nome=""):
        self.nome = nome

    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return RT(f"{self.nome}.{k}" if self.nome else k)


class Output:
    def __init__(self, g):
        self.g = g
        self.ResultTypes = RT()
        self.Phases = [Obj(p.Name, Identification=p.Identification) for p in g.Phases]
        self.Plates = [Obj(p.Name + "_1") for p in g.Plates]
        self.NodeToNodeAnchors = [Obj(a.Name + "_1") for a in g.NodeToNodeAnchors]
        self.EmbeddedBeams = [Obj(e.Name + "_1") for e in g.EmbeddedBeams]

    def _k(self, fase):
        n = len(self.Phases)
        i = [p.Name for p in self.Phases].index(fase.Name)
        return i / max(n - 2, 1)

    def getresults(self, *a):
        tipo = a[-2].nome
        fase = a[-3]
        k = self._k(fase)
        if tipo.startswith("Plate"):
            ys = [-(i * 20.0 / 40) for i in range(41)]
            camp = {"Plate.Y": ys, "Plate.Ux": [-0.02 * k * math.sin(math.pi * (-y) / 20) for y in ys],
                    "Plate.Uy": [-0.003 * k for _ in ys],
                    "Plate.M2D": [120 * k * math.sin(2 * math.pi * (-y) / 14) for y in ys],
                    "Plate.Q2D": [60 * k * math.cos(2 * math.pi * (-y) / 14) for y in ys],
                    "Plate.Nx2D": [-50 * k - 5 * (-y) for y in ys]}
            return camp.get(tipo, [0.0 for _ in ys])
        if tipo.startswith("NodeToNodeAnchor"):
            return [100 + 80 * k, 100 + 80 * k]
        if tipo.startswith("EmbeddedBeam"):
            return [90 + 70 * k, 10.0]
        # solo: grade com coluna em x = 0 e linha em y = 0
        xs = [-20 + 2.5 * i for i in range(21)]
        ys = [-(28 * j / 28) for j in range(29)]
        X = [x for x in xs for _ in ys]
        Y = [y for _ in xs for y in ys]
        if tipo == "Soil.X":
            return X
        if tipo == "Soil.Y":
            return Y
        if tipo == "Soil.Ux":
            return [-0.02 * k * math.exp(-abs(x) / 8) * math.sin(math.pi * min(-y, 20) / 20) for x, y in zip(X, Y)]
        if tipo == "Soil.Uy":
            return [-0.01 * k * math.exp(-abs(x - 3) / 6) for x, y in zip(X, Y)]
        if tipo == "Soil.Utot":
            return [0.025 * k * math.exp(-abs(x) / 8) for x in X]
        return [0.0 for _ in X]


def new_server(host="localhost", port=10000, password=None):
    assert password, "senha obrigatória"
    if port == 10000:
        return Server(), _G
    return Server(), Output(_G)
