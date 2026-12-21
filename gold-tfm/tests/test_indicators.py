"""Testes dos indicadores (EMA, RSI, ATR e divergencias) - sem rede.

    python tests/test_indicators.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import indicators as ind  # noqa: E402
import structure as st  # noqa: E402
from test_structure import path  # noqa: E402


def test_rsi_de_wilder():
    assert ind.rsi_list([1, 2, 3], 14) == [None, None, None]
    up = ind.rsi_list(list(range(100, 140)), 14)
    assert up[13] is None and up[14] == 100.0 and up[-1] == 100.0          # so altas
    down = ind.rsi_list(list(range(140, 100, -1)), 14)
    assert down[-1] == 0.0                                                   # so quedas
    assert ind.rsi_list([50.0] * 40, 14)[-1] == 50.0                         # preco parado
    rng = np.random.default_rng(7)
    closes = list(4000 + np.cumsum(rng.normal(0, 3, 400)))
    got = ind.rsi_list(closes, 14)
    # conferencia independente: medias de Wilder calculadas com numpy
    d = np.diff(closes)
    g, l = np.maximum(d, 0), np.maximum(-d, 0)
    ag, al = g[:14].mean(), l[:14].mean()
    ref = [100 - 100 / (1 + ag / al)]
    for i in range(14, len(d)):
        ag, al = (ag * 13 + g[i]) / 14, (al * 13 + l[i]) / 14
        ref.append(100 - 100 / (1 + ag / al))
    assert np.allclose([x for x in got if x is not None], ref) and all(0 <= x <= 100 for x in got[14:])


def test_atr_igual_ao_do_metatrader_5():
    """A conta do ATR.mq5 do terminal: 1o valor = media das 14 amplitudes verdadeiras, depois media movel simples."""
    rng = np.random.default_rng(11)
    closes = list(4000 + np.cumsum(rng.normal(0, 3, 300)))
    bars = path(closes, wick=1.5)
    got = st.atr_list(bars, 14)
    h = np.array([b[2] for b in bars]); l = np.array([b[3] for b in bars]); c = np.array([b[4] for b in bars])
    tr = np.zeros(len(bars))
    tr[1:] = np.maximum(h[1:], c[:-1]) - np.minimum(l[1:], c[:-1])
    ref = [None] * 14 + [tr[i - 13:i + 1].mean() for i in range(14, len(bars))]
    assert got[:14] == [None] * 14
    assert all(abs(a - b) < 1e-9 for a, b in zip(got[14:], ref[14:]))
    # e NAO e a media de Wilder (que demora mais para reagir)
    w = tr[1:15].mean()
    for i in range(15, len(bars)):
        w = (w * 13 + tr[i]) / 14
    assert abs(w - got[-1]) > 1e-6


def test_medias_e_resumo():
    closes = [100 + 0.5 * i for i in range(260)]
    bars = path(closes, wick=0.2)
    out = ind.compute(bars)
    assert out["ema_order"] == "alta" and out["ema20"] > out["ema50"] > out["ema200"]
    assert out["above"] == {"ema20": True, "ema50": True, "ema200": True}
    assert out["rsi"] == 100.0 and out["rsi_state"] == "sobrecomprado" and out["divergences"] == []
    assert abs(out["atr"] - st.atr_list(bars)[-1]) < 0.01 and out["atr_pct"] > 0
    s = out["series"]
    assert len(s["ema20"]) == len(s["ema200"]) == len(s["rsi"]) == 260 and s["rsi"][13] is None
    assert abs(s["ema20"][-1] - st.ema_list(closes, 20)[-1]) < 0.01
    down = ind.compute(path([300 - 0.5 * i for i in range(260)], wick=0.2))
    assert down["ema_order"] == "baixa" and down["rsi_state"] == "sobrevendido"
    short = ind.compute(path(closes[:120], wick=0.2), series=False)
    assert short["ema200"] is None and short["ema_order"] == "misturadas" and "series" not in short
    assert ind.compute(path(closes[:20])) is None
    # o resumo usa a ultima barra FECHADA: a barra em formacao nao muda o RSI informado
    live = bars + [[bars[-1][0] + 3600, closes[-1], closes[-1] + 0.1, closes[-1] - 40, closes[-1] - 39, 10.0]]
    assert ind.compute(live, closed=len(bars))["rsi"] == out["rsi"]
    assert ind.compute(live)["rsi"] < 60


def divergence_series():
    flat = [100 + 0.2 * (i % 2) for i in range(24)]
    rally = [100 + 1.0 * i for i in range(1, 16)]              # sobe forte ate 115 (RSI muito alto)
    dip = [115 - 0.8 * i for i in range(1, 9)]                 # recua ate 108,6
    grind = [108.6 + 0.35 * i for i in range(1, 22)]           # sobe devagar ate 115,95: topo mais alto, RSI mais baixo
    fall = [115.95 - 0.9 * i for i in range(1, 8)]
    return flat + rally + dip + grind + fall


def test_divergencia_de_baixa_e_de_alta():
    closes = divergence_series()
    bars = path(closes, wick=0.05)
    rsi = ind.rsi_list(closes)
    divs = ind.divergences(bars, rsi)
    assert len(divs) == 1
    d = divs[0]
    assert d["type"] == "bear" and d["dir"] == "down" and d["p2"] > d["p1"] and d["r2"] < d["r1"] - 2
    assert d["t2"] > d["t1"] and d["known"] == bars.index(next(b for b in bars if b[0] == d["t2"])) + 3
    out = ind.compute(bars)
    assert out["divergences"] and out["divergences"][-1]["type"] == "bear"
    # espelho: fundo mais baixo no preco, mais alto no RSI
    mirror = path([220 - c for c in closes], wick=0.05)
    dm = ind.divergences(mirror, ind.rsi_list([220 - c for c in closes]))
    assert len(dm) == 1 and dm[0]["type"] == "bull" and dm[0]["p2"] < dm[0]["p1"] and dm[0]["r2"] > dm[0]["r1"] + 2
    # tendencia limpa (topos mais altos com RSI tambem mais alto) nao e divergencia
    trend = path([100 + i + 3 * ((i // 6) % 2) for i in range(90)], wick=0.05)
    assert ind.divergences(trend, ind.rsi_list([b[4] for b in trend])) == []


def test_divergencia_nao_usa_o_futuro():
    closes = divergence_series()
    bars = path(closes, wick=0.05)
    full = ind.divergences(bars, ind.rsi_list(closes))[0]
    k = full["known"]
    # com as barras so ate a vespera da confirmacao do segundo topo, a divergencia ainda nao existe
    before = bars[:k]
    assert ind.divergences(before, ind.rsi_list([b[4] for b in before])) == []
    at = bars[:k + 1]
    assert len(ind.divergences(at, ind.rsi_list([b[4] for b in at]))) == 1
    # barra em formacao nao conta: o corte 'upto' ignora o que so se confirma nela
    assert ind.divergences(at, ind.rsi_list([b[4] for b in at]), upto=k) == []
    assert ind.compute(at, closed=k)["divergences"] == [] and len(ind.compute(at)["divergences"]) == 1


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
