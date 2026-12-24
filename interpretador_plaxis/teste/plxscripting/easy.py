"""plxscripting falso para testar o interpretador sem o PLAXIS: parede em x = 0 (topo y = 0, 12 m),
escavação do lado -x em 3 etapas até 8 m, dois tirantes (node-to-node + bulbo em embedded beam), fase Safety."""
import math


class O:
    def __init__(self, nome, **kw):
        self.Name = nome
        self.__dict__.update(kw)


class _G:
    def __init__(self, grupo):
        self._g = grupo

    def __getattr__(self, n):
        if n.startswith("_"):
            raise AttributeError(n)
        return f"{self._g}.{n}"


FASES = [("Initial phase", 0, 0), ("F1_esc_3m", 3, 0), ("F2_tirante1", 3, 1), ("F3_esc_6m", 6, 1),
         ("F4_tirante2", 6, 2), ("F5_esc_8m", 8, 2), ("F6_safety", 8, 2)]
TIR = [(-2.0, 6.0, -5.5, 220.0), (-5.0, 6.0, -8.5, 260.0)]  # y cabeça, x fim, y fim, protensão


def ph(i):
    n, h, nt = FASES[i]
    return O(n, Identification=f"{n} [Phase_{i}]", Reached=O("R", SumMsf=1.62), CalculationResult=1, h=h, nt=nt,
             DeformCalcType="Safety" if "safety" in n else "Plastic")


class Output:
    def __init__(self):
        self.ResultTypes = O("RT", **{g: _G(g) for g in ("Plate", "Interface", "NodeToNodeAnchor",
                                                         "EmbeddedBeamRow", "Soil")})
        self.Phases = [ph(i) for i in range(len(FASES))]
        self.Plates = [O("Plate_1_1", y=(0, -6)), O("Plate_1_2", y=(-6, -12)), O("Plate_2_1", hor=True)]
        self.Interfaces = [O("PositiveInterface_1_1", y=(0, -12), s=1), O("NegativeInterface_1_1", y=(0, -12), s=-1)]
        self.NodeToNodeAnchors = [O(f"NodeToNodeAnchor_{k + 1}_1", k=k) for k in range(2)]
        self.EmbeddedBeamRows = [O(f"EmbeddedBeamRow_{k + 1}_1", k=k) for k in range(2)]
        self.Project = O("P", Title="cortina_teste")

    def getresults(self, *a):
        if len(a) == 3:
            return self._solo(*a)
        obj, f, t, _ = a
        g, c = t.split(".")
        h, nt = f.h, f.nt
        if g == "Plate":
            if getattr(obj, "hor", False):
                return {"X": [1.0, 3.0], "Y": [-12.0, -12.0]}.get(c, [0.0, 0.0])
            ys = [obj.y[0] + (obj.y[1] - obj.y[0]) * i / 12 for i in range(13)]
            z = [-y for y in ys]
            fn = {"X": lambda z: 0.0, "Y": lambda z: -z,
                  "Ux": lambda z: -h * h * 0.00012 * math.exp(-((z - h * 0.8) / 4) ** 2),
                  "M2D": lambda z: -8 * h * h / 9 * math.sin(math.pi * z / 12) * (1 - 0.3 * nt),
                  "Q2D": lambda z: -5 * h * math.cos(math.pi * z / 12) * (1 - 0.2 * nt),
                  "Nx2D": lambda z: -(15 * z + 80 * nt)}[c]
            return [fn(zz) for zz in z]
        if g == "Interface":
            ys = [obj.y[0] + (obj.y[1] - obj.y[0]) * i / 24 for i in range(25)]
            if c == "X":
                return [0.0] * len(ys)
            if c == "Y":
                return ys
            out = []
            for y in ys:
                z = -y
                if obj.s > 0:
                    p = 18 * z * 0.35 * (1 + 0.15 * nt) if z < h else 18 * z * 0.5
                else:
                    p = 0.0 if z < h else 18 * (z - h) * 2.5
                w = 10 * max(z - 4, 0) if obj.s > 0 else 10 * max(z - max(h, 4), 0)
                out.append(-(p + (w if "Total" in c else 0)))
            return out
        if g in ("NodeToNodeAnchor", "EmbeddedBeamRow"):
            k = obj.k
            if nt <= k:
                return "Not active"
            y0, x1, y1, P = TIR[k]
            if g == "EmbeddedBeamRow":
                y0, x1 = y1 + 0.5, x1 + 6
            if c == "X":
                return [0.0 if g == "NodeToNodeAnchor" else 6.0, x1]
            if c == "Y":
                return [y0, y1]
            return [P * (1 + 0.04 * (h - 3)) * (1 + 0.03 * (nt - k - 1))] * 2
        raise ValueError(t)

    def _solo(self, f, t, _):
        c = t.split(".")[1]
        xs = [x * 0.5 for x in range(-40, 61)]
        X = xs + xs
        Y = [0.0] * len(xs) + [-12.0] * len(xs)
        if c == "X":
            return X
        if c == "Y":
            return Y
        h = f.h
        uy = [(-h * h * 0.0004 * math.exp(-((x - 0.5 * h) / (1.2 * h + 1)) ** 2) if (x >= 0 and y == 0) else 0.0)
              for x, y in zip(X, Y)]
        if c == "Uy":
            return uy
        if c == "Utot":
            return [abs(u) * 1.3 for u in uy]
        raise ValueError(t)


class Input:
    def __init__(self):
        self.Phases = [ph(i) for i in range(len(FASES))]
        self.Project = O("P", Title="cortina_teste")

    def gotostages(self):
        pass

    def view(self, f):
        return 10001


def new_server(host, port, password=None):
    if port == 10000:
        return O("s_i", open=lambda p: None), Input()
    return O("s_o"), Output()
