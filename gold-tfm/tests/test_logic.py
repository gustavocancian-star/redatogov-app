"""Testes da logica do Gold TFM (sem rede e sem carregar o modelo).

    python tests/test_logic.py
"""
import os
import sys
import threading
import time
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app  # noqa: E402


def quantis(med, largura=10.0):
    """Monta (H, 9) quantis simetricos em torno da mediana."""
    med = np.asarray(med, dtype=float)
    offs = np.linspace(-largura, largura, 9)
    return med[:, None] + offs[None, :]


def bar(t, o, h, l, c):
    return [t, o, h, l, c]


# ------------------------------------------------------------------- plano

def test_plano_segue_a_mediana_no_fim_do_horizonte():
    # a mediana cai no meio do caminho mas termina acima: a direcao e de compra
    q = quantis([99, 97, 100, 102, 103])
    p = app.make_plan(100.0, 2.0, q, k=0.25, sm=1.0, rr=1.5)
    assert p["dir"] == "long" and p["model_dir"] == "long" and not p["manual"]
    assert p["entry"] == 100.0 and p["entry_idx"] == 0 and p["exit_idx"] == 5   # entra agora, sai no fim
    assert p["stop"] == 98.0 and p["target"] == 103.0                            # 1 ATR e 1,5 x o risco
    assert p["risk"] == 2.0 and p["reward"] == 3.0 and p["rr"] == 1.5
    assert p["drift"] == 3.0 and p["drift_atr"] == 1.5 and p["tradable"]


def test_plano_de_venda_e_filtro():
    q = quantis([99.9, 99.8, 99.7])
    p = app.make_plan(100.0, 4.0, q, k=0.25, sm=1.5, rr=2.0)
    assert p["dir"] == "short" and p["stop"] == 106.0 and p["target"] == 88.0
    assert p["drift"] == -0.3 and not p["tradable"]          # 0,075 ATR: abaixo do filtro de 0,25
    assert app.make_plan(100.0, 4.0, q, k=0.05, sm=1.5, rr=2.0)["tradable"]


def test_plano_com_direcao_escolhida_pelo_usuario():
    q = quantis([101, 102, 103])                               # modelo aponta para cima
    p = app.make_plan(100.0, 2.0, q, k=5.0, sm=1.0, rr=1.0, side="short")
    assert p["dir"] == "short" and p["manual"] and p["tradable"] and p["agrees"] is False
    assert p["stop"] == 102.0 and p["target"] == 98.0
    assert app.make_plan(100.0, 2.0, q, 0.25, 1.0, 1.0, "long")["agrees"] is True
    flat = quantis([100, 100, 100])
    assert app.make_plan(100.0, 2.0, flat, 0.25, 1.0) is None                    # sem direcao do modelo
    assert app.make_plan(100.0, 2.0, flat, 0.25, 1.0, 1.5, "long")["dir"] == "long"


def test_plano_sem_atr():
    q = quantis([101, 102])
    assert app.make_plan(100.0, float("nan"), q, 0.25, 1.0) is None
    assert app.make_plan(100.0, 0.0, q, 0.25, 1.0) is None
    assert app.make_plan(100.0, 2.0, q[:0], 0.25, 1.0) is None


def test_zona_do_alvo_e_do_stop_na_previsao():
    q = quantis([100, 100, 101], largura=8.0)                  # no fim: 10% = 93, 30% = 97, 70% = 105, 90% = 109
    assert app.band_zone(104.0, q[-1], True) == "nucleo"       # dentro da faixa de 40%
    assert app.band_zone(107.0, q[-1], True) == "faixa"        # entre 70% e 90%
    assert app.band_zone(112.0, q[-1], True) == "fora"
    assert app.band_zone(96.0, q[-1], False) == "faixa" and app.band_zone(90.0, q[-1], False) == "fora"
    p = app.make_plan(100.0, 2.0, q, 0.0, sm=1.0, rr=6.0)      # alvo em 112: fora da faixa de 80%
    assert p["target_zone"] == "fora" and p["stop_zone"] == "nucleo"


# -------------------------------------------------------------- simulacao

def plano(dir_, entry, risk, rr, j):
    s = 1 if dir_ == "long" else -1
    return {"dir": dir_, "entry": entry, "stop": entry - s * risk, "target": entry + s * rr * risk,
            "risk": risk, "exit_idx": j}


def test_simula_alvo_stop_e_tempo():
    fut = [bar(1, 100, 101, 99.5, 100.5), bar(2, 100.5, 103.2, 100, 103)]
    assert app.simulate(plano("long", 100, 2, 1.5, 2), fut) == (1.5, "alvo", 2, 103.0)
    fut = [bar(1, 100, 100.5, 97.5, 98)]
    assert app.simulate(plano("long", 100, 2, 1.5, 1), fut) == (-1.0, "stop", 1, 98.0)
    fut = [bar(1, 100, 101, 99, 100.8), bar(2, 100.8, 101.5, 100, 101)]
    r, why, xi, px = app.simulate(plano("long", 100, 2, 1.5, 2), fut)
    assert (why, xi, px) == ("tempo", 2, 101) and abs(r - 0.5) < 1e-9
    # venda: espelho
    fut = [bar(1, 100, 100.4, 96.9, 97.2)]
    assert app.simulate(plano("short", 100, 2, 1.5, 1), fut) == (1.5, "alvo", 1, 97.0)
    # o horizonte do plano pode ser maior que as barras disponiveis
    assert app.simulate(plano("long", 100, 2, 1.5, 10), [bar(1, 100, 101, 99, 100.5)])[1] == "tempo"


def test_simula_desconta_o_spread():
    fut = [bar(1, 100, 103.5, 99.5, 103)]
    r = app.simulate(plano("long", 100, 2, 1.5, 1), fut, spread=0.4)[0]
    assert abs(r - (1.5 - 0.2)) < 1e-9                         # 0,40 de spread = 0,2R com risco de 2
    r = app.simulate(plano("long", 100, 2, 1.5, 1), [bar(1, 100, 100.5, 97, 98)], spread=0.4)[0]
    assert abs(r - (-1.2)) < 1e-9


def test_simula_abertura_com_salto():
    # abre abaixo do stop: sai na abertura, pior que -1R
    r, why, xi, px = app.simulate(plano("long", 100, 2, 1.5, 3), [bar(1, 96, 97, 95, 96.5)])
    assert why == "stop" and px == 96 and abs(r - (-2.0)) < 1e-9
    # abre acima do alvo: sai na abertura, melhor que o alvo
    r, why, xi, px = app.simulate(plano("long", 100, 2, 1.5, 3), [bar(1, 104, 105, 103.5, 104.5)])
    assert why == "alvo" and px == 104 and abs(r - 2.0) < 1e-9


def test_simula_barra_que_toca_stop_e_alvo():
    # abertura em 100, stop 98 (distancia 2), alvo 103 (distancia 3): chance do alvo = 2/5
    r, why, xi, px = app.simulate(plano("long", 100, 2, 1.5, 1), [bar(1, 100, 104, 97, 101)])
    assert why == "ambos" and px is None and abs(r - (0.4 * 1.5 - 0.6)) < 1e-9
    # abertura ja perto do alvo (102,5): o alvo fica muito mais provavel
    r = app.simulate(plano("long", 100, 2, 1.5, 1), [bar(1, 102.5, 104, 97, 101)])[0]
    assert abs(r - (0.9 * 1.5 - 0.1)) < 1e-9


def test_simulador_nao_tem_vies_em_mercado_sem_tendencia():
    """Num passeio aleatorio o resultado medio correto e zero; o simulador por barras tem de
    concordar com a simulacao feita no caminho fino (passo a passo)."""
    rng = np.random.default_rng(5)
    per, nf, diffs, exact_all = 60, 24, [], []
    for _ in range(1500):
        hist = 4000 + np.cumsum(rng.normal(size=40 * per))
        bars = []
        for b in range(40):
            seg = hist[b * per:(b + 1) * per]
            op = hist[b * per - 1] if b else 4000.0
            bars.append(bar(b, op, max(op, seg.max()), min(op, seg.min()), seg[-1]))
        atr = float(app.atr_series(bars)[-1])
        last = bars[-1][4]
        path = last + np.cumsum(rng.normal(size=nf * per))
        fut = []
        for b in range(nf):
            seg = path[b * per:(b + 1) * per]
            op = path[b * per - 1] if b else last
            fut.append(bar(b, op, max(op, seg.max()), min(op, seg.min()), seg[-1]))
        d = "long" if rng.random() < 0.5 else "short"
        pl = plano(d, last, rng.uniform(0.4, 1.5) * atr, rng.uniform(1.0, 2.5), int(rng.integers(4, 25)))
        s = 1 if d == "long" else -1
        seg = path[:pl["exit_idx"] * per]
        hs = np.nonzero(s * (seg - pl["stop"]) <= 0)[0]
        ht = np.nonzero(s * (seg - pl["target"]) >= 0)[0]
        ks, kt = (hs[0] if len(hs) else 10 ** 9), (ht[0] if len(ht) else 10 ** 9)
        if ks == kt == 10 ** 9:
            exact = s * (seg[-1] - last) / pl["risk"]
        else:
            exact = -1.0 if ks < kt else abs(pl["target"] - last) / pl["risk"]
        exact_all.append(exact)
        diffs.append(app.simulate(pl, fut)[0] - exact)
    diffs, exact_all = np.array(diffs), np.array(exact_all)
    assert abs(diffs.mean()) < 0.02, diffs.mean()                              # sem vies sistematico
    assert abs(exact_all.mean()) < 4 * exact_all.std() / np.sqrt(len(exact_all))  # e o correto e ~0


# ------------------------------------------------------- calendario e janelas

def ts(y, m, d, hh, mm=0):
    return int(datetime(y, m, d, hh, mm, tzinfo=timezone.utc).timestamp())


def test_horarios_futuros_pulam_pausa_e_fim_de_semana():
    # sexta 13/11/2026, barra das 21:00 UTC (16:00 ET): a proxima abre domingo 18:00 ET = 23:00 UTC
    nxt = app.future_times(ts(2026, 11, 13, 21), 3, "1h")
    assert nxt == [ts(2026, 11, 15, 23), ts(2026, 11, 16, 0), ts(2026, 11, 16, 1)]
    # terca 21:45 UTC (16:45 ET): pula a pausa 17:00-18:00 ET
    assert app.future_times(ts(2026, 11, 10, 21, 45), 2, "15m") == [ts(2026, 11, 10, 23), ts(2026, 11, 10, 23, 15)]
    # 4h: blocos alinhados as 18:00 ET
    assert app.future_times(ts(2026, 11, 10, 19), 2, "4h") == [ts(2026, 11, 10, 23), ts(2026, 11, 11, 3)]
    # diario: pula sabado e domingo
    assert app.future_times(ts(2026, 11, 13, 0), 2, "1d") == [ts(2026, 11, 16, 0), ts(2026, 11, 17, 0)]
    for tf in ("15m", "1h", "4h", "1d"):
        t = app.future_times(ts(2026, 11, 10, 21), 96, tf)
        assert len(t) == 96 and all(b > a for a, b in zip(t, t[1:]))


def serie_1h(inicio, n):
    """n barras de 1h em horario de mercado, a partir de `inicio`."""
    out, t = [], inicio
    while len(out) < n:
        if app.market_open(t):
            out.append(bar(t, 100, 101, 99, 100))
        t += 3600
    return out


def test_janelas_do_backtest_sao_estaveis_e_nao_se_sobrepoem():
    bars = serie_1h(ts(2026, 6, 1, 0), 1500)
    o24 = app.backtest_origins(bars, "1h", 24)
    assert len(o24) >= 30 and o24[0] >= app.BT_MIN_CONTEXT and o24[-1] + 24 < len(bars)
    gaps = np.diff(o24)
    assert gaps.min() >= 20 and gaps.max() <= 26, (gaps.min(), gaps.max())   # ~1 janela por dia de mercado
    # o historico "anda" (some o comeco, entram barras novas): as janelas continuam as mesmas datas
    moved = bars[37:] + serie_1h(bars[-1][0] + 3600, 10)
    t_a = {bars[i][0] for i in o24}
    t_b = {moved[i][0] for i in app.backtest_origins(moved, "1h", 24)}
    comuns = t_a & t_b
    assert len(comuns) >= len(t_a) - 3 and len(comuns) >= len(t_b) - 3
    # limite de janelas e historico curto
    assert len(app.backtest_origins(serie_1h(ts(2024, 6, 3, 0), 12000), "1h", 24)) == app.BT_MAX_WINDOWS
    assert app.backtest_origins(bars[:400], "1h", 24) == []


def test_intervalos_de_confianca():
    m, lo, hi = app.mean_ci([1.0, -1.0] * 50)
    assert m == 0.0 and -0.21 < lo < -0.19 and 0.19 < hi < 0.21
    assert app.mean_ci([]) == (None, None, None) and app.mean_ci([0.5]) == (0.5, None, None)
    # operacoes que ganham e perdem em blocos (mesma semana) alargam o intervalo
    vals = ([1.0] * 5 + [-1.0] * 5) * 10
    weeks = [i // 5 for i in range(100)]
    _, lo_c, hi_c = app.mean_ci(vals, weeks)
    _, lo_i, hi_i = app.mean_ci(vals)
    assert hi_c - lo_c > 2 * (hi_i - lo_i)
    _, lo_a, hi_a = app.mean_ci([1.0, -1.0] * 50, list(range(100)))      # cada uma na sua semana: quase igual
    assert abs((hi_a - lo_a) - (hi - lo)) < 0.01
    assert app.cluster_key(ts(2026, 11, 10, 15), "1h") == "2026-46" and app.cluster_key(ts(2026, 11, 10, 15), "15m") == "2026-11-10"
    assert app.cluster_key(ts(2026, 11, 10, 0), "1d") == "2026-11"
    lo, hi = app.wilson(50, 100)
    assert 0.40 < lo < 0.41 and 0.59 < hi < 0.60
    assert app.wilson(0, 0) == (None, None)


def test_atr_do_painel_amplitude_constante():
    bars = [bar(i, 10, 11, 9, 10) for i in range(40)]
    a = app.atr_series(bars)
    assert np.isnan(a[13]) and abs(a[-1] - 2.0) < 1e-9


def test_periodos_de_1_e_5_minutos():
    t0 = 1_794_400_000 - 1_794_400_000 % 3600          # hora cheia
    assert app.same_bar(t0, t0 + 59, "1m") and not app.same_bar(t0, t0 + 60, "1m")
    assert app.same_bar(t0, t0 + 299, "5m") and not app.same_bar(t0, t0 + 300, "5m")
    for tf, step in (("1m", 60), ("5m", 300)):
        ft = app.future_times(t0, 30, tf)
        assert len(ft) == 30 and all(t % step == 0 for t in ft) and all(b > a for a, b in zip(ft, ft[1:]))
        assert all(app.market_open(t) for t in ft)
    # barras da corretora: a ultima esta em formacao enquanto o periodo dela nao termina
    bars = [[t0 - 300, 1, 2, 0, 1, 5], [t0, 1, 2, 0, 1, 5]]
    assert app.closed_count(bars, "5m", t0 + 120, "mt5") == 1 and app.closed_count(bars, "5m", t0 + 300, "mt5") == 2
    assert app.closed_count([], "5m", t0, "mt5") == 0
    # H4 da corretora: blocos de 4 h a partir do ultimo, pulando o fim de semana
    h4 = app.future_times(t0 - t0 % 14400, 12, "4h", "mt5")
    assert len(h4) == 12 and all(b - a >= 14400 for a, b in zip(h4, h4[1:]))
    assert app.cluster_key(t0, "5m") == app.cluster_key(t0, "15m") != app.cluster_key(t0, "1h")
    assert set(app.BT_MT5_COUNT) == set(app.TIMEFRAMES) == set(app.BT_RANGES)


def test_agenda_uma_vez_por_hora_e_ninguem_espera_por_ela():
    """Uma busca por hora (dois minutos depois de uma falha), em segundo plano: um site lento ou fora do ar nao segura a analise."""
    chamadas, solta, dentro = [], threading.Event(), threading.Event()
    boa = [{"country": "USD", "impact": "High", "title": "CPI", "date": "2026-12-23T08:30:00-05:00"},
           {"country": "USD", "impact": "Low", "title": "pouco impacto", "date": "2026-12-23T08:30:00-05:00"},
           {"country": "EUR", "impact": "High", "title": "outro pais", "date": "2026-12-23T08:30:00-05:00"},
           {"country": "USD", "impact": "High", "title": "sem data"}]

    def responde(url, timeout):
        chamadas.append(url)
        if resposta is None:
            raise OSError("sem rede")
        if resposta == "lenta":
            dentro.set()
            solta.wait(10)
            return boa
        return resposta

    def titulos():
        return [e["title"] for e in app.calendar_events()]

    def termina():
        """Espera a busca em segundo plano acabar."""
        limite = time.time() + 5
        while "agenda" in app.CONTAS.andando and time.time() < limite:
            time.sleep(0.01)
        assert "agenda" not in app.CONTAS.andando

    antes, guardada, espera = app.http_json, app.AGENDA, app.AGENDA_ESPERA
    app.http_json, app.AGENDA, app.AGENDA_ESPERA = responde, {"dados": None, "vence": 0.0, "recebida": None}, 0.4
    try:
        # o site nao responde logo na primeira vez: a espera e curta, contada uma vez so, e a lista chega depois
        resposta, t0 = "lenta", time.time()
        assert app.api_calendar() == {"events": [], "error": "aguardando"} and titulos() == [] and titulos() == []
        assert 0.3 < time.time() - t0 < 0.8 and dentro.is_set() and len(chamadas) == 1
        solta.set()
        termina()
        assert titulos() == ["CPI"] and app.api_calendar()["error"] is None and len(chamadas) == 1
        assert abs(app.AGENDA["recebida"] - time.time()) < 5 and 3500 < app.AGENDA["vence"] - time.time() <= 3600
        # nenhum outro valor guardado pelo programa a expulsa: ela era pedida de novo a cada 40 segundos
        for n in range(300):
            app.guarda(("teste", n), 60, n)
        assert titulos() == ["CPI"] and len(chamadas) == 1
        # fora do ar: guarda os eventos conhecidos, informa o erro e so tenta de novo depois de dois minutos
        resposta, app.AGENDA["vence"], recebida = None, 0.0, app.AGENDA["recebida"]
        assert titulos() == ["CPI"]
        termina()
        assert titulos() == ["CPI"] and app.api_calendar()["error"] == "OSError" and app.AGENDA["recebida"] == recebida
        assert 100 < app.AGENDA["vence"] - time.time() <= 120
        for _ in range(20):
            app.calendar_events()
        assert len(chamadas) == 2, chamadas
        # site lento com eventos ja conhecidos: todos seguem na hora, com uma busca so
        solta.clear()
        resposta, app.AGENDA["vence"], t0 = "lenta", 0.0, time.time()
        for _ in range(20):
            assert titulos() == ["CPI"]
        assert time.time() - t0 < 0.3
        solta.set()
        termina()
        assert len(chamadas) == 3 and app.api_calendar()["error"] is None and app.AGENDA["recebida"] > recebida
        # resposta estragada: os eventos conhecidos ficam e o site nao e chamado sem parar
        for resposta, erro in (({"aviso": "pedidos demais"}, "resposta inesperada"), (["lixo", None, 7] + boa, None)):
            app.AGENDA["vence"], n = 0.0, len(chamadas)
            for _ in range(20):
                app.calendar_events()
                termina()
            assert titulos() == ["CPI"] and app.api_calendar()["error"] == erro and len(chamadas) == n + 1, (erro, len(chamadas) - n)
        busca, app._fetch_calendar = app._fetch_calendar, lambda conhecidos: 1 // 0
        app.AGENDA["vence"], erros = 0.0, list(app._errors)
        try:
            for _ in range(20):
                assert titulos() == ["CPI"]
                termina()
            assert app.AGENDA["vence"] > time.time() + 100 and sum(e["count"] for e in app.errors() if e["where"] == "agenda econômica") == 1
        finally:
            app._fetch_calendar = busca
            app._errors.clear()
            app._errors.extend(erros)
    finally:
        solta.set()
        termina()
        app.http_json, app.AGENDA, app.AGENDA_ESPERA = antes, guardada, espera
        with app._cache_lock:
            app._cache.clear()


def test_memoria_temporaria_nao_expulsa_o_que_ainda_vale():
    """A marca (candle, preco) troca o valor no mesmo lugar; com a memoria cheia sai primeiro o que ja venceu."""
    contas = []

    def pede(marca):
        return app.cached(("teste", "previsao"), 3600, lambda: contas.append(marca) or len(contas), marca)

    with app._cache_lock:
        app._cache.clear()
    try:
        assert pede("candle 1") == 1 and pede("candle 1") == 1 and pede("candle 2") == 2 and pede("candle 2") == 2
        assert contas == ["candle 1", "candle 2"] and len(app._cache) == 1
        t, v, marca, ttl = app._cache[("teste", "previsao")]
        app._cache[("teste", "previsao")] = (t - 3601, v, marca, ttl)
        assert pede("candle 2") == 3 and pede("candle 2") == 3                  # venceu: refeita uma vez
        for n in range(300):                                                    # 300 precos novos, cada um vencido em seguida
            app.guarda(("preco", n), 0.0, n)
        assert pede("candle 2") == 3 and len(app._cache) <= 64
        for n in range(300):                                                    # sem nada vencido, sai o mais antigo
            app.guarda(("valido", n), 600, n)
        assert 48 <= len(app._cache) <= 64 and app.em_cache(("valido", 299), 600) == (True, 299)
        assert app.em_cache(("valido", 0), 600) == (False, None)
    finally:
        with app._cache_lock:
            app._cache.clear()


def test_conta_em_segundo_plano():
    """Uma conta por vez para cada chave; quem pede espera so o combinado; um erro fica nos registros."""
    solta, feitas, erros = threading.Event(), [], list(app._errors)
    app._errors.clear()

    def lenta():
        feitas.append(1)
        solta.wait(5)
        return "pronta"

    contas = app.Contas()
    try:
        t0 = time.time()
        assert contas.faz("teste", "a", lenta, 0.2) == (False, None) and contas.faz("teste", "a", lenta, 0.2)[0] is False
        assert 0.15 < time.time() - t0 < 0.6 and feitas == [1]                  # a segunda espera ja tinha passado
        espera = threading.Thread(target=lambda: feitas.append(contas.faz("teste", "a", lenta, 5)))
        espera.start()
        time.sleep(0.05)
        solta.set()
        espera.join(5)
        assert feitas == [1, (True, "pronta")] and not contas.andando
        assert contas.faz("teste", "b", lambda: 1 // 0, 2) == (True, None) and not contas.andando
        assert [(e["where"], e["text"].split(":")[0]) for e in app.errors()] == [("teste", "ZeroDivisionError")]
    finally:
        solta.set()
        app._errors.clear()
        app._errors.extend(erros)


def test_parametros_invalidos_caem_no_padrao():
    p = app.params({"tf": ["xx"], "h": ["abc"], "k": ["-3"], "sm": ["999"], "spot": ["0"], "side": ["lado"],
                    "rr": ["0"], "sp": ["x"], "src": ["zz"]})
    assert p["tf"] == "15m" and p["h"] == 24 and p["k"] == 0.0 and p["sm"] == 10.0 and p["spot"] is False
    # fonte padrao: a corretora (MetaTrader 5); nada a substitui sem o usuario pedir
    assert p["side"] == "auto" and p["rr"] == 0.5 and p["sp"] == 0.35 and p["src"] == "mt5"
    assert [app.params({"tf": [t]})["tf"] for t in ("1m", "5m", "15m", "1h", "4h", "1d")] == ["1m", "5m", "15m", "1h", "4h", "1d"]
    assert app.params({})["src"] == "mt5" and app.params({"src": ["yahoo"]})["src"] == "yahoo"
    assert app.params({"h": ["9999"]})["h"] == app.MAX_HORIZON - 1     # 1 passo e do candle em formacao
    assert app.params({"side": ["short"], "rr": ["2"], "sp": ["0.2"]})["side"] == "short"


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
