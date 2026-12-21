"""Testes do spot ao vivo, do basis alinhado no tempo e do candle em formacao (sem rede).

    python tests/test_feed.py
"""
import os
import sys
import tempfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app  # noqa: E402
from mt5feed import merge_weekend  # noqa: E402
from spotfeed import BasisEstimator, SpotFeed  # noqa: E402


def ts(y, m, d, hh, mm=0, ss=0):
    return int(datetime(y, m, d, hh, mm, ss, tzinfo=timezone.utc).timestamp())


class Clock:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t


def market(clock, basis=4.0, slope=0.01, delay=600):
    """Mercado simulado: spot sobe `slope` dolares por segundo; o futuro chega com `delay` de atraso."""
    t0 = clock.t
    spot_at = lambda t: 4000.0 + slope * (t - t0)  # noqa: E731
    feed = SpotFeed(fetch=lambda: (clock.t, spot_at(clock.t)), clock=clock)
    fut = lambda: (spot_at(clock.t - delay) + basis, clock.t - delay)  # noqa: E731  (preco, horario do tick)
    return feed, fut, spot_at


def test_spot_guarda_e_consulta():
    c = Clock(1_000_000)
    feed, _, spot_at = market(c)
    for _ in range(10):
        assert feed.poll()
        c.t += 20
    assert len(feed.samples) == 10
    assert feed.at(1_000_000 + 60) == spot_at(1_000_000 + 60)
    assert feed.at(1_000_000 - 500) is None                       # longe demais de qualquer amostra
    assert [round(s[0]) for s in feed.since(1_000_000 + 150)] == [1_000_160, 1_000_180]
    assert feed.latest(max_age=30) is not None
    c.t += 600
    assert feed.latest(max_age=90) is None and feed.latest() is not None


def test_spot_ignora_erro_e_preco_absurdo():
    c = Clock(2_000_000)
    feed = SpotFeed(fetch=lambda: (_ for _ in ()).throw(OSError("sem rede")), clock=c)
    assert not feed.poll() and feed.error == "OSError" and feed.latest() is None
    feed.fetch = lambda: (c.t, 3.5)
    assert not feed.poll() and feed.latest() is None


def test_spot_nao_consulta_demais():
    c = Clock(3_000_000)
    calls = []
    feed = SpotFeed(fetch=lambda: (calls.append(1), (c.t, 4000.0))[1], clock=c)
    for _ in range(5):
        feed.ensure()           # 5 pedidos do painel no mesmo instante: 1 consulta
    assert len(calls) == 1
    c.t += 25
    feed.ensure()
    assert len(calls) == 2


def test_basis_alinhado_ignora_o_movimento_dos_10_minutos():
    c = Clock(4_000_000)
    feed, fut, _ = market(c, basis=4.0, slope=0.01, delay=600)   # +6 dolares a cada 10 min
    est = BasisEstimator(feed, path=None, clock=c)
    feed.poll()
    price, t = fut()
    b, src = est.value(price)
    assert src == "provisório" and abs(b - (4.0 - 6.0)) < 1e-6   # estimativa grosseira: contaminada em -6
    c.t += 20
    feed.poll()
    assert est.value(fut()[0] + 3.0) == (b, "provisório")         # fica fixa enquanto for provisoria
    for _ in range(45):                                            # 15 minutos de painel aberto
        c.t += 20
        feed.poll()
        price, t = fut()
        est.observe(price, t)
    b, src = est.value(price)
    assert src == "alinhado" and abs(b - 4.0) < 0.25, (b, src)    # recupera o basis verdadeiro


def test_basis_salvo_e_troca_de_contrato():
    c = Clock(5_000_000)
    path = os.path.join(tempfile.mkdtemp(), "basis.json")
    feed, fut, _ = market(c, basis=4.0, slope=0.0)
    est = BasisEstimator(feed, path=path, clock=c)
    for _ in range(45):
        c.t += 20
        feed.poll()
        est.observe(*fut())
    assert os.path.exists(path)
    # nova sessao: usa o valor salvo enquanto nao ha medidas alinhadas
    c.t += 3600
    feed2, fut2, _ = market(c, basis=4.0, slope=0.01)   # mercado andando 6 dolares a cada 10 min
    est2 = BasisEstimator(feed2, path=path, clock=c)
    feed2.poll()
    b, src = est2.value(fut2()[0])
    assert src == "salvo" and abs(b - 4.0) < 0.3
    # contrato rolou (basis saltou para 19): o valor salvo e descartado
    feed3, fut3, _ = market(c, basis=19.0, slope=0.0)
    est3 = BasisEstimator(feed3, path=path, clock=c)
    feed3.poll()
    b, src = est3.value(fut3()[0])
    assert src == "provisório" and abs(b - 19.0) < 1e-6
    # valor salvo velho demais tambem e descartado
    c.t += 6 * 86400
    feed4, fut4, _ = market(c, basis=4.0, slope=0.0)
    est4 = BasisEstimator(feed4, path=path, clock=c)
    feed4.poll()
    assert est4.value(fut4()[0])[1] == "provisório"
    # sem spot nenhum
    est5 = BasisEstimator(SpotFeed(fetch=lambda: (c.t, 4000.0), clock=c), path=None, clock=c)
    assert est5.value(4000.0) == (None, None)


def test_candle_em_formacao_recebe_o_spot():
    t0 = ts(2026, 11, 10, 15, 0)                       # terca, 10:00 em Nova York
    fut_time = t0 + 5 * 60
    for tf, start2 in (("15m", t0 + 900), ("1h", t0 + 3600)):
        bars = [[t0 - 3600, 4000, 4005, 3995, 4001], [t0, 4001, 4003, 4000, 4002]]
        samples = [(t0 + 4 * 60, 3990.0),              # anterior ao ultimo tick do futuro: ignorada
                   (t0 + 6 * 60, 4004.0), (t0 + 8 * 60, 3996.0), (t0 + 10 * 60, 3999.0)]
        used = app.overlay_spot(bars, tf, fut_time, 2.0, samples)
        assert used == t0 + 10 * 60 and len(bars) == 2
        assert bars[-1] == [t0, 4001, 4006.0, 3998.0, 4001.0], bars[-1]      # spot + basis de 2
        # amostra ja no periodo seguinte abre uma barra nova
        used = app.overlay_spot(bars, tf, fut_time, 2.0, [(start2 + 30, 4010.0), (start2 + 50, 4008.0)])
        assert used == start2 + 50 and bars[-1] == [start2, 4012.0, 4012.0, 4010.0, 4010.0, 0.0]


def test_candle_4h_diario_e_mercado_fechado():
    t0 = ts(2026, 11, 10, 15, 0)                       # bloco de 4h das 10:00-14:00 de NY
    bars = [[t0, 4000, 4002, 3999, 4001]]
    assert app.overlay_spot(bars, "4h", t0 + 60, 0.0, [(t0 + 3 * 3600, 4020.0)]) and len(bars) == 1
    assert bars[-1][2] == 4020.0 and bars[-1][4] == 4020.0
    assert app.overlay_spot(bars, "4h", t0 + 60, 0.0, [(t0 + 4 * 3600 + 10, 4015.0)])   # 14:00 NY: novo bloco
    assert len(bars) == 2 and bars[-1][0] == t0 + 4 * 3600
    d0 = ts(2026, 11, 10, 0, 0)
    daily = [[d0, 4000, 4010, 3990, 4005]]
    assert app.overlay_spot(daily, "1d", t0, 0.0, [(t0 + 60, 4012.0)]) and daily[-1][2:] == [4012.0, 3990, 4012.0]
    after_open = ts(2026, 11, 10, 23, 5)                # 18:05 NY: ja e o pregao de quarta
    assert app.overlay_spot(daily, "1d", t0, 0.0, [(after_open, 4011.0)])
    assert len(daily) == 2 and daily[-1][0] == ts(2026, 11, 11, 0, 0)
    # pausa diaria (17:30 NY) e fim de semana nao criam nem alteram barras
    bars = [[t0, 4000, 4002, 3999, 4001]]
    closed = [(ts(2026, 11, 10, 22, 30), 4100.0), (ts(2026, 11, 14, 12, 0), 4100.0)]
    assert app.overlay_spot(bars, "1h", t0, 0.0, closed) is None and bars == [[t0, 4000, 4002, 3999, 4001]]


def test_barra_de_domingo_do_mt5_vai_para_a_segunda():
    fri, sun, mon, tue = ts(2026, 11, 6, 0), ts(2026, 11, 8, 0), ts(2026, 11, 9, 0), ts(2026, 11, 10, 0)
    out = merge_weekend([[fri, 1, 2, 0, 1], [sun, 10, 12, 9, 11], [mon, 11, 15, 8, 14], [tue, 14, 16, 13, 15]])
    assert [b[0] for b in out] == [fri, mon, tue]
    assert out[1] == [mon, 10, 15, 8, 14]
    out = merge_weekend([[fri, 1, 2, 0, 1], [sun, 10, 12, 9, 11]])      # segunda ainda nao comecou
    assert out[-1] == [mon, 10, 12, 9, 11]
    same = [[fri, 1, 2, 0, 1], [mon, 2, 3, 1, 2]]
    assert merge_weekend(same) == same


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
