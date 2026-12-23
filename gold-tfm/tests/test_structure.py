"""Testes do motor de estrutura de mercado e liquidez (sem rede).

    python tests/test_structure.py
"""
import os
import random
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app  # noqa: E402
import structure as st  # noqa: E402

T0 = int(datetime(2026, 11, 9, 0, 0, tzinfo=timezone.utc).timestamp())   # segunda-feira


def path(closes, wick=0.5, vol=None, t0=T0, step=3600):
    """Barras a partir de fechamentos: abre no fechamento anterior, pavios de `wick` para cada lado."""
    bars, prev = [], closes[0]
    for i, c in enumerate(closes):
        o = prev
        bars.append([t0 + i * step, o, max(o, c) + wick, min(o, c) - wick, c, 100.0 if vol is None else vol[i]])
        prev = c
    return bars


def add(bars, o, h, l, c, v=100.0):
    bars.append([bars[-1][0] + 3600, o, h, l, c, v])


BASE = [100, 100.4, 100, 100.4, 100, 99, 98, 99, 100, 100.4, 100, 100.4, 100, 100.4, 100, 100.4, 100, 100.4, 100, 100.4,
        101, 102, 103, 104, 105, 104, 103, 102, 101, 100.6, 100.9]
# fundo relevante em 97,5 (barra 6) e topo relevante em 105,5 (barra 24)


def run(bars, **params):
    return st.Engine(bars, "1h", params or None, extra_levels=[]).run()


def test_topos_e_fundos_so_sao_conhecidos_depois():
    bars = path(BASE)
    sw = st.find_swings(bars, 5)
    highs = [s for s in sw if s["kind"] == "H"]
    lows = [s for s in sw if s["kind"] == "L"]
    assert [(s["i"], s["price"]) for s in highs] == [(24, 105.5)]
    assert (6, 97.5) in [(s["i"], s["price"]) for s in lows]
    assert all(s["known"] == s["i"] + 5 for s in sw)
    # com menos barras a direita o topo ainda nao existe
    assert not [s for s in st.find_swings(bars[:28], 5) if s["kind"] == "H"]


def test_varredura_de_liquidez_vira_bull_trap_confirmada():
    bars = path(BASE + [102, 103.5, 104.5])
    add(bars, 104.5, 106.2, 104.0, 104.2)             # pavio passa do topo (105,5) e a barra fecha de volta
    eng = run(bars)
    tr = eng.all_traps[-1]
    assert tr["side"] == "bull_trap" and tr["kind"] == "sweep" and tr["state"] == "forming"
    assert tr["level"] == 105.5 and tr["extreme"] == 106.2 and tr["dir"] == "down"
    assert tr["confirm"] == 104.0 and tr["invalid"] == 106.2 and tr["i_reclaim"] == tr["i_start"]
    assert tr["stop"] > 106.2 and tr["score"] >= 45 and len(tr["evidence"]) >= 4
    add(bars, 104.2, 104.4, 103.0, 103.3)             # fecha abaixo da minima da barra da varredura
    eng = run(bars)
    tr = eng.all_traps[-1]
    assert tr["state"] == "confirmed" and tr["i_confirm"] == len(bars) - 1
    assert tr["target"] == 100.1                       # primeiro objetivo: a liquidez oposta mais proxima (fundo recente)
    assert st.trap_title(tr) == "Bull trap · varredura de liquidez (stop hunt)"


def test_falso_rompimento_e_invalidacao():
    bars = path(BASE + [102, 103.5, 104.5])
    add(bars, 104.5, 106.4, 104.4, 106.0)             # FECHA acima do topo: rompimento
    eng = run(bars)
    assert eng.all_traps[-1]["state"] == "excursion" and eng.events[-1]["dir"] == "up"
    add(bars, 106.0, 106.6, 104.6, 104.9)             # fecha de volta abaixo de 105,5
    tr = run(bars).all_traps[-1]
    assert tr["kind"] == "fakeout" and tr["state"] == "forming" and tr["closes_beyond"] == 1
    assert st.trap_title(tr) == "Bull trap · falso rompimento (fakeout)"
    ok = [b[:] for b in bars]
    add(ok, 104.9, 105.0, 103.8, 104.0)               # abaixo da minima da excursao (104,4): confirma
    assert run(ok).all_traps[-1]["state"] == "confirmed"
    bad = [b[:] for b in bars]
    add(bad, 104.9, 107.2, 104.8, 107.0)              # fecha acima do extremo (106,6): o rompimento era real
    assert run(bad).all_traps[-1]["state"] == "invalidated"


def test_rompimento_sustentado_nao_e_armadilha():
    bars = path(BASE + [102, 103.5, 104.5, 106.0, 106.4, 106.8, 107.0, 107.3, 107.6])
    eng = run(bars)
    tr = [t for t in eng.all_traps if t["level"] == 105.5][-1]
    assert tr["state"] == "breakout"                   # ficou alem do nivel: nada de armadilha
    assert tr["score"] is None and eng.events[-1]["dir"] == "up"   # e o rompimento aparece como estrutura de alta


def test_perfuracao_minima_e_movimento_longe_demais():
    bars = path(BASE + [102, 103.5, 104.5])
    tiny = [b[:] for b in bars]
    add(tiny, 104.5, 105.51, 104.0, 104.2)            # 1 centavo alem: nao conta como varredura
    assert not [t for t in run(tiny).all_traps if t["level"] == 105.5]
    far = [b[:] for b in bars]
    add(far, 104.5, 112.0, 104.0, 104.2)              # muitos ATR alem: tratado como rompimento, nao armadilha
    assert [t for t in run(far).all_traps if t["level"] == 105.5][-1]["state"] == "breakout"


def test_bear_trap_espelha_a_bull_trap():
    inv = [200 - c for c in BASE + [102, 103.5, 104.5]]
    bars = path(inv)
    add(bars, 95.5, 96.0, 93.8, 95.8)                 # pavio abaixo do fundo (94,5), fecha de volta
    tr = run(bars).all_traps[-1]
    assert tr["side"] == "bear_trap" and tr["dir"] == "up" and tr["level"] == 94.5 and tr["state"] == "forming"
    add(bars, 95.8, 97.2, 95.7, 97.0)                 # fecha acima da maxima da barra da varredura
    tr = run(bars).all_traps[-1]
    assert tr["state"] == "confirmed" and tr["target"] == 99.9 and tr["stop"] < 93.8


def test_estrutura_bos_e_choch():
    up = [100, 100.4] * 18 + [
          101, 102, 103, 104, 105, 104, 103, 102, 101.5, 101.8, 101.6,          # topo em 105,5
          103, 104, 105, 106, 107, 108, 107, 106, 105, 104.5, 104.8, 104.6,     # fecha acima de 105,5: BOS de alta
          103, 102, 101, 100.5, 99.5, 98.5]                                     # fecha abaixo do ultimo fundo: CHOCH
    eng = run(path(up))
    kinds = [(e["type"], e["dir"]) for e in eng.events]
    assert ("BOS", "up") in kinds and kinds[-1] == ("CHOCH", "down") and eng.trend == "down"
    assert eng.events[0]["level"] == 105.5
    a = st.analyze(path(up), "1h")
    assert a["trend"]["dir"] == "down" and a["events"][-1]["type"] == "CHOCH"


def test_topos_iguais_formam_um_nivel_so():
    seq = BASE[:25] + [104, 103, 102, 101, 100.5, 101, 102, 103, 104, 104.95, 104, 103, 102, 101, 100.6, 100.9]
    eng = run(path(seq))
    eq = [lv for lv in eng.levels if lv["side"] == "above" and lv["kind"] == "eq"]
    assert len(eq) == 1 and eq[0]["touches"] == 2 and eq[0]["label"] == "EQH" and eq[0]["price"] == 105.5


def test_fvg_e_order_block():
    bars = path(BASE + [100.6, 100.2])
    add(bars, 100.2, 100.4, 99.6, 99.8)               # ultimo candle de baixa antes do impulso
    add(bars, 99.8, 103.2, 99.7, 103.0)               # impulso
    add(bars, 103.0, 106.5, 102.9, 106.3)             # rompe o topo de 105,5 e deixa lacuna (maxima 100,4 x minima 102,9)
    eng = run(bars)
    g = eng.fvgs[-1]
    assert g["dir"] == "bull" and g["lo"] == 100.4 and g["hi"] == 102.9 and g["fill"] == 0.0
    ob = eng.obs[-1]
    assert ob["dir"] == "bull" and (ob["lo"], ob["hi"]) == (99.6, 100.4) and ob["state"] == "ativo"
    bull = lambda items: [x for x in items if x["dir"] == "bull"][-1]   # noqa: E731  (a queda cria zonas de baixa)
    add(bars, 106.3, 106.4, 101.6, 101.9)             # volta e preenche parte da lacuna
    eng = run(bars)
    assert 0.5 < bull(eng.fvgs)["fill"] < 0.6
    add(bars, 101.9, 102.0, 100.0, 100.2)             # entra no order block: testado
    eng = run(bars)
    assert bull(eng.obs)["state"] == "testado" and bull(eng.fvgs)["fill"] == 1.0
    add(bars, 100.2, 100.3, 98.8, 99.0)               # fecha abaixo dele: invalido
    assert bull(run(bars).obs)["state"] == "invalido"


def test_fvg_quase_preenchida_continua_aberta():
    """99,8% preenchida ainda e uma lacuna: arredondada para 100%, a verificacao de saude a acusava como erro."""
    import saude
    bars = path(BASE + BASE + [100.6, 100.2])
    add(bars, 100.2, 100.4, 99.6, 99.8)
    add(bars, 99.8, 103.2, 99.7, 103.0)
    add(bars, 103.0, 106.5, 102.9, 106.3)             # lacuna de 100,4 a 102,9
    add(bars, 106.3, 106.4, 100.405, 101.9)           # desce quase ate o fim dela
    an = st.analyze(bars, "1h", closed_upto=len(bars))
    g = [x for x in an["fvgs"] if x["dir"] == "bull"][-1]
    assert (g["lo"], g["hi"], g["fill"]) == (100.4, 102.9, 0.99), g
    assert not [x for x in saude.check_marks(an, bars)[1] if "FVG" in x], saude.check_marks(an, bars)


def test_volume_relativo():
    closes = [100 + (i % 2) * 0.3 for i in range(400)]
    vols = [100.0] * 400
    vols[-1] = 350.0
    rv = st.rel_volume(path(closes, vol=vols), "1h")
    assert abs(rv[-2] - 1.0) < 1e-9 and abs(rv[-1] - 3.5) < 1e-9
    assert st.rel_volume(path(closes, vol=[0.0] * 400), "1h") is None       # fonte sem volume
    assert st.rel_volume([b[:5] for b in path(closes)], "1h") is None       # barras sem a coluna


def test_niveis_de_referencia_do_dia_e_da_semana():
    bars = []
    t = int(datetime(2026, 11, 8, 23, 0, tzinfo=timezone.utc).timestamp())   # domingo 18:00 em Nova York
    px = 100.0
    rnd = random.Random(3)
    while len(bars) < 23 * 7:
        if app.market_open(t):
            c = px + rnd.uniform(-1, 1)
            bars.append([t, px, max(px, c) + 0.3, min(px, c) - 0.3, c, 100.0])
            px = c
        t += 3600
    refs = st.reference_levels(bars, "1h")
    days = {}
    for i, b in enumerate(bars):
        days.setdefault(app.trading_day(b[0]), []).append(i)
    keys = sorted(days)
    pdh = [r for r in refs if r["label"] == "PDH"]
    assert len(pdh) == len(keys) - 1
    first = pdh[0]
    assert first["known"] == days[keys[1]][0] and first["expire"] == days[keys[1]][-1] + 1
    assert first["price"] == max(bars[i][2] for i in days[keys[0]])
    asia = [r for r in refs if r["label"] == "Ásia máx"]
    assert asia and all(st.session_of(bars[r["known"]][0]) != "asia" for r in asia)
    assert [r for r in refs if r["label"] == "PWH"]            # ha duas semanas de pregao na serie
    assert st.reference_levels(bars, "1d") == []


def serie_aleatoria(n, seed):
    rnd = random.Random(seed)
    bars, px, t = [], 4000.0, T0
    while len(bars) < n:
        if app.market_open(t):
            c = px + rnd.gauss(0, 6) + (4 if rnd.random() < 0.03 else 0) * rnd.choice((-6, 6))
            hi, lo = max(px, c) + abs(rnd.gauss(0, 3)), min(px, c) - abs(rnd.gauss(0, 3))
            bars.append([t, px, hi, lo, c, 500 + rnd.random() * 1500])
            px = c
        t += 3600
    return bars


def test_nada_olha_para_o_futuro():
    """A analise feita so com as barras ate m coincide com a analise completa vista em m."""
    bars = serie_aleatoria(900, 11)
    full = st.Engine(bars, "1h").run()
    assert len(full.all_traps) > 40 and len(full.events) > 15
    for m in (300, 517, 760):
        part = st.Engine(bars[:m], "1h").run()
        assert [(e["type"], e["dir"], e["i"], e["level"]) for e in part.events] == \
               [(e["type"], e["dir"], e["i"], e["level"]) for e in full.events if e["i"] < m]
        a = [(t["i_start"], t["side"], t["level"]) for t in part.all_traps]
        b = [(t["i_start"], t["side"], t["level"]) for t in full.all_traps if t["i_start"] < m]
        assert a == b
        # o que ja estava decidido em m (confirmacao, invalidacao) nao muda depois
        fin = {(t["i_start"], t["side"]): t for t in full.all_traps}
        for t in part.all_traps:
            f = fin[(t["i_start"], t["side"])]
            if t["i_confirm"] is not None:
                assert f["i_confirm"] == t["i_confirm"] and f["target"] == t["target"]
            if t["i_reclaim"] is not None:
                assert f["i_reclaim"] == t["i_reclaim"] and f["score"] == t["score"] and f["kind"] == t["kind"]
        assert [(g["i"], g["dir"]) for g in part.fvgs] == [(g["i"], g["dir"]) for g in full.fvgs if g["known"] < m]
        assert [(o["i"], o["dir"]) for o in part.obs] == [(o["i"], o["dir"]) for o in full.obs if o["known"] < m]


def test_analise_para_o_painel():
    bars = serie_aleatoria(700, 5)
    a = st.analyze(bars, "1h", closed_upto=len(bars) - 1)
    assert a["trend"]["dir"] in ("up", "down") and a["atr"] > 0
    px = bars[-1][4]
    assert all(x["price"] > px for x in a["levels"]["above"]) and all(x["price"] < px for x in a["levels"]["below"])
    assert a["levels"]["above"] == sorted(a["levels"]["above"], key=lambda x: x["price"])
    assert all(t["state"] in ("forming", "confirmed", "invalidated", "failed") for t in a["traps"])
    assert all(z["price"] > px for z in a["sr"]["res"]) and all(z["price"] <= px for z in a["sr"]["sup"])
    assert a["volume"]["available"] and a["range"]["zone"] in ("premium", "desconto", "equilíbrio")
    assert st.analyze(bars[:30], "1h") is None                              # barras de menos
    tr = st.trend_of(bars, "1h")
    assert tr["dir"] == a["trend"]["dir"] and tr["run"] == a["trend"]["run"]


def test_regioes_de_suporte_e_resistencia_tem_largura_maxima():
    """Topos encadeados a 0,2 ATR um do outro nao viram uma regiao gigante: cada regiao tem no maximo 0,6 ATR."""
    bars = [[i * 60, 100.0, 101.0, 99.0, 100.0] for i in range(50)]
    swings = [{"price": 100.0 + 0.2 * k, "i": k} for k in range(11)]          # de 100,0 a 102,0
    z = st.support_resistance(bars, swings, last_close=99.0, a=1.0, top=10)
    assert z["sup"] == [] and len(z["res"]) >= 3
    assert all(r["hi"] - r["lo"] <= 0.6 + 1e-9 and r["lo"] <= r["price"] <= r["hi"] for r in z["res"])
    assert sum(r["touches"] for r in z["res"]) == 11                          # nenhum toque se perdeu


def test_atr_igual_ao_do_painel():
    bars = serie_aleatoria(120, 2)
    a, b = st.atr_list(bars), app.atr_series(bars)
    assert a[13] is None and all(abs(x - float(y)) < 1e-9 for x, y in zip(a[14:], b[14:]))


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
