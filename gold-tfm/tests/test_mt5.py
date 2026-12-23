"""Testes da integracao com o MetaTrader 5, usando o modulo falso em tests/fake_mt5.

    python tests/test_mt5.py
"""
import os
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "fake_mt5"))

import MetaTrader5 as fake  # noqa: E402  (o falso, nao o pacote real)
import app  # noqa: E402
from mt5feed import Mt5Feed, Mt5Error  # noqa: E402

try:
    from zoneinfo import ZoneInfo
    ET = ZoneInfo("America/New_York")
except Exception:  # noqa: BLE001
    ET = None


def feed(cfg=None, fast=True, **state):
    fake.reset(**state)
    f = Mt5Feed(cfg or {}, module=fake, offset_file=os.path.join(tempfile.mkdtemp(), "off.json"))
    if fast:
        f.sleep = lambda s: None
    return f


def test_escolhe_o_ouro_em_dolar():
    f = feed()
    assert f.connect() and f.symbol == "GOLD" and "GOLD" in fake.STATE["selected"]
    st = f.state()
    assert st["connected"] and st["demo"] is True and st["company"] == "ActivTrades Corp"


def test_prefere_xauusd_e_respeita_config():
    syms = fake.DEFAULT_SYMBOLS + [fake._sym("XAUUSD", "Gold"), fake._sym("XAUUSD.m", "Gold mini")]
    f = feed(symbols=syms)
    assert f.connect() and f.symbol == "XAUUSD"
    f = feed({"mt5_symbol": "XAUUSD.m"}, symbols=syms)
    assert f.connect() and f.symbol == "XAUUSD.m"
    f = feed({"mt5_symbol": "OURO"}, symbols=syms)
    assert not f.connect() and "OURO" in f.status


def test_sem_ouro_na_lista():
    f = feed(symbols=[fake._sym("EURUSD", "Euro"), fake._sym("XAUEUR", "Gold EUR", cur="EUR")])
    assert not f.connect() and "não encontrei o ouro" in f.status


def test_terminal_ausente_ou_sem_login():
    f = feed(installed=False)
    assert not f.connect() and "não encontrado" in f.status and "x64 not found" in f.status
    f = feed(logged=False)
    assert not f.connect() and "sem conta logada" in f.status


def test_nao_abre_o_mt5_fechado():
    f = feed()
    f.is_running = lambda: False
    assert not f.connect() and "fechado" in f.status
    assert not any(c[0] == "initialize" for c in fake.STATE["calls"])  # nao tentou abrir o terminal
    g = feed({"mt5_autostart": True})
    g.is_running = lambda: False
    assert g.connect()  # com mt5_autostart o proprio MetaTrader 5 abre o terminal


def test_pacote_ausente():
    f = Mt5Feed({})
    f._module = None
    real_import = __builtins__.__import__ if hasattr(__builtins__, "__import__") else __import__

    def no_mt5(name, *a, **k):
        if name == "MetaTrader5":
            raise ImportError(name)
        return real_import(name, *a, **k)

    import builtins
    old, builtins.__import__ = builtins.__import__, no_mt5
    try:
        assert not f.connect()
    finally:
        builtins.__import__ = old
    assert f.available is False and "não instalado" in f.status


def test_fuso_pelos_ticks_ao_vivo():
    f = feed(fast=False, offset_h=2)  # sleep real: o tick precisa avancar
    t0 = time.time()
    assert f.connect()
    assert f.offset_s == 7200 and f.offset_src == "ticks ao vivo", (f.offset_s, f.offset_src)
    assert time.time() - t0 < 8


def test_fuso_pela_pausa_diaria_com_mercado_parado():
    for off in (2, 3, 0, -5):
        f = feed(frozen=True, offset_h=off)
        assert f.connect()
        assert f.offset_s == off * 3600 and f.offset_src == "pausa diária do ouro", (off, f.offset_s, f.offset_src)


def test_fuso_salvo_e_config():
    f = feed(fast=False, offset_h=3)
    f.connect()
    saved = f.offset_file
    g = feed(frozen=True, offset_h=3)
    g.offset_file = saved
    g._offset_from_gap = lambda: None  # sem pausa detectavel: usa o valor salvo
    g.connect()
    assert g.offset_s == 3 * 3600 and g.offset_src == "valor salvo"
    h = feed({"mt5_utc_offset_hours": 2.5}, frozen=True)
    h.connect()
    assert h.offset_s == 9000 and h.offset_src == "config.json"


def test_candles_em_utc_real():
    f = feed(frozen=True, offset_h=2)
    f.connect()
    now = time.time()
    for tf, step in (("15m", 900), ("1h", 3600)):
        bars = f.rates(tf)
        assert len(bars) >= 300
        ts = [b[0] for b in bars]
        assert all(b > a for a, b in zip(ts, ts[1:]))
        assert ts[-1] <= now and all(t % step == 0 for t in ts)
        if ET is not None:  # nenhuma barra comeca na pausa de 17:00 de Nova York
            assert not any(datetime.fromtimestamp(t, ET).hour == 17 for t in ts), tf
        assert all(b[2] >= max(b[1], b[4]) and b[3] <= min(b[1], b[4]) for b in bars)
    d1 = f.rates("1d")
    assert all(b[0] % 86400 == 0 for b in d1)
    assert all(datetime.fromtimestamp(b[0], timezone.utc).weekday() < 5 for b in d1)


def test_erros_de_dados():
    f = feed(frozen=True)
    try:
        f.rates("1h")
        raise AssertionError("deveria falhar sem conexao")
    except Mt5Error as e:
        assert "não conectado" in str(e)
    f.connect()
    fake.STATE["fail_rates"] = True
    try:
        f.rates("1h")
        raise AssertionError("deveria falhar")
    except Mt5Error as e:
        assert "não devolveu candles" in str(e)


def test_tick_ao_vivo_informa_idade_e_spread():
    f = feed(fast=False, offset_h=3)
    f.connect()
    st = f.state()
    assert abs(st["last_tick_utc"] - time.time()) < 5 and abs(st["spread"] - 0.30) < 0.011
    g = feed(frozen=True, offset_h=3)          # mercado parado: o ultimo tick e antigo
    g.connect()
    g.rates("1h")
    assert time.time() - g.state()["last_tick_utc"] > 3600


def test_spread_nas_casas_do_simbolo():
    """Corretora que cota o ouro com 3 casas: o spread de 0,125 nao pode virar 0,12 ou 0,13."""
    f = feed(fast=False, offset_h=2)
    f.connect()
    original = fake.symbol_info_tick
    fake.symbol_info_tick = lambda sym: fake.Tick(int(time.time() + 7200), 3540.123, 3540.248, 0.0,
                                                  int((time.time() + 7200) * 1000))
    try:
        f.spec["digits"] = 3
        q = f.quote()
        assert q["spread"] == 0.125 and q["bid"] == 3540.123 and q["ask"] == 3540.248 and f.spread == 0.125
        f.spec["digits"] = 2                                    # com 2 casas segue igual a antes
        assert f.quote()["spread"] == 0.13 or f.quote()["spread"] == 0.12
    finally:
        fake.symbol_info_tick = original


def test_periodos_curtos_e_h4_nativo():
    f = feed(frozen=True, offset_h=2)
    f.connect()
    for tf, step in (("1m", 60), ("5m", 300)):
        bars = f.rates(tf)
        ts = [b[0] for b in bars]
        assert len(bars) >= 300 and all(t % step == 0 for t in ts) and all(b > a for a, b in zip(ts, ts[1:])), tf
        assert len(bars[0]) == 6
    h4 = f.rates("4h")
    assert len(h4) >= 300 and all(b[0] > a[0] for a, b in zip(h4, h4[1:]))
    assert all(b[0] - a[0] >= 14400 for a, b in zip(h4, h4[1:]))
    # H4 e nativo da corretora: alinhado ao relogio do servidor (GMT+2), nao ao UTC
    assert all((b[0] + 2 * 3600) % 14400 == 0 for b in h4)
    assert ("copy_rates_from_pos", "GOLD", fake.TIMEFRAME_H4, 3000) in fake.STATE["calls"]
    # pedir poucas barras (candle em formacao) nao fica esperando o historico
    calls = len(fake.STATE["calls"])
    two = f.rates("1m", count=2)
    assert len(two) == 2 and len(fake.STATE["calls"]) == calls + 1
    try:
        f.rates("2h")
        raise AssertionError("periodo sem suporte")
    except ValueError:
        pass


def test_historico_curto_espera_uma_vez_so():
    """Corretora com menos de 300 candles de um periodo: espera o download uma vez e nao trava as leituras seguintes."""
    f, naps, real = feed(), [], fake.copy_rates_from_pos
    f.sleep = naps.append
    f.connect()
    naps.clear()
    try:
        fake.copy_rates_from_pos = lambda s, tf, pos, n: (lambda r: r if r is None or tf != fake.TIMEFRAME_D1 else r[-120:])(real(s, tf, pos, n))
        assert len(f.rates("1d")) <= 120 and len(naps) == 3
        assert f.rates("1d") and f.rates("1d") and len(naps) == 3           # nas proximas, nenhuma espera
        assert len(f.rates("5m")) == 3000 and len(naps) == 3                # os outros periodos nao sao afetados
        f._waited.clear()                                                   # dez minutos depois, tenta de novo com calma
        assert f.rates("1d") and len(naps) == 6
    finally:
        fake.copy_rates_from_pos = real


def test_cotacao_spread_e_ticks():
    f = feed(fast=False, offset_h=3, aberto_agora=True)
    f.connect()
    q = f.quote()
    assert q["ask"] > q["bid"] > 0 and abs(q["spread"] - 0.30) < 0.011 and abs(q["mid"] - (q["bid"] + q["ask"]) / 2) < 0.01
    assert abs(q["time_utc"] - time.time()) < 5 and q["time_server"] - q["time_utc"] == 3 * 3600
    st = f.tick_stats(300)
    assert st["ticks"] >= 200 and st["seconds"] == 300 and 0.29 <= st["spread_min"] <= st["spread_avg"] <= st["spread_max"]
    assert abs(st["spread_max"] - 0.80) < 0.011            # o simulador alarga o spread de vez em quando
    call = [c for c in fake.STATE["calls"] if c[0] == "copy_ticks_range"][-1]
    assert call[3] - call[2] == 300 and call[4] == fake.COPY_TICKS_INFO
    spec, term = f.state()["spec"], f.state()["terminal"]
    assert spec["digits"] == 2 and spec["contract_size"] == 100.0 and spec["volume_min"] == 0.01
    assert term["build"] == 5000 and term["trade_allowed"] is False and "MetaQuotes" in term["data_path"]
    assert f.state()["account_mode"] == "demo"
    g = feed(demo=False)
    g.connect()
    assert g.state()["account_mode"] == "real" and g.state()["demo"] is False
    h = feed()
    try:
        h.quote()
        raise AssertionError("sem conexao nao ha cotacao")
    except Mt5Error:
        pass
    assert h.tick_stats() is None


def test_saude_da_conexao():
    f = feed(fast=False)
    assert f.health()["phase"] == "desconectado" and not f.health()["usable"]
    f.connect()
    h = f.health()
    assert h["phase"] == "ao_vivo" and h["live"] and h["usable"] and h["tick_age_s"] < 5 and h["since"]
    # mercado aberto e o ultimo tick parou ha 5 minutos: os dados nao servem para analise em tempo real
    fake.STATE["frozen"] = time.time() - 300
    f.health_check()
    h = f.health()
    assert h["phase"] == "sem_ticks" and not h["live"] and not h["usable"] and 290 < h["tick_age_s"] < 320
    assert "não recebe preços novos" in h["text"]
    assert f.health(market_open=False)["phase"] == "mercado_fechado" and f.health(market_open=False)["usable"]
    # terminal aberto, mas sem conexao com o servidor da corretora
    fake.STATE["frozen"] = False
    fake.STATE["server_connected"] = False
    f.health_check()
    assert f.health()["phase"] == "sem_servidor" and not f.health()["usable"]
    # terminal fechado
    fake.STATE["server_connected"] = True
    fake.STATE["crashed"] = True
    f.health_check()
    h = f.health()
    assert h["phase"] == "desconectado" and h["lost_at"] and "perdida" in h["text"]
    fake.STATE["crashed"] = False
    assert f.connect() and f.health()["phase"] == "ao_vivo"
    g = Mt5Feed({}, module=None)
    g._import = lambda: False
    g.available = False
    assert g.health()["phase"] == "sem_pacote"


def test_abrir_o_programa_nao_e_queda_de_conexao():
    """Ate a primeira tentativa terminar, o estado e 'conectando': sem alarme, sem verde e sem aviso falso de queda ou de volta."""
    def uma_volta(s):                                        # a rotina para depois da primeira volta (as esperas curtas seguem)
        time.sleep(0.01) if s < 3 else threading.Event().wait()
    f = feed(fast=False)
    segura, f.sleep = threading.Event(), uma_volta
    achou, f.is_running = f.is_running, lambda: segura.wait(20) and achou()     # a procura pelo terminal demora um pouco
    with Sandbox(f, open_market=True):
        st = {"next_tech": time.time() + 999, "next_events": time.time() + 999}
        f.start()
        h = f.health()
        assert h["phase"] == "conectando" and not h["usable"] and not h["live"]
        app.market_tick(st)
        assert app.ALERTS.since(0)[0] == []
        try:
            app.resolve_source("mt5")
            raise AssertionError("ainda nao ha precos da corretora")
        except app.SourceDown as e:
            assert e.extra["suspended"] and "Procurando o MetaTrader 5" in str(e) and "não conectado" not in str(e)
        segura.set()
        fim = time.time() + 10
        while not f.connected and time.time() < fim:
            time.sleep(0.02)
        assert f.health()["phase"] == "ao_vivo"
        app.market_tick(st)
        assert [(a["title"], a["severity"]) for a in app.ALERTS.since(0)[0]] == [("MetaTrader 5 conectado", "info")]
    # terminal fechado: a primeira tentativa termina e o motivo aparece, com as instrucoes
    g = feed(fast=False)
    g.is_running, g.sleep = (lambda: False), uma_volta
    g.start()
    fim = time.time() + 10
    while g.first_try and time.time() < fim:
        time.sleep(0.02)
    assert g.health()["phase"] == "desconectado" and "fechado" in g.health()["text"]


def test_nunca_chama_funcao_de_negociacao():
    f = feed(fast=False)
    f.connect()
    f.rates("5m")
    f.quote()
    f.tick_stats()
    f.health_check()
    f.state()
    names = {c[0] for c in fake.STATE["calls"]}
    assert names <= {"initialize", "copy_rates_from_pos", "copy_ticks_range"}, names
    init = [c for c in fake.STATE["calls"] if c[0] == "initialize"]
    assert init and all(c[1] is None for c in init)            # nem caminho nem login/senha passados
    for name in ("order_send", "order_check", "positions_get", "orders_get", "login"):
        try:
            getattr(fake, name)()
            raise AssertionError("o simulador deveria recusar " + name)
        except AssertionError as e:
            assert "somente leitura" in str(e)


def test_reconexao():
    f = feed(frozen=True)
    f.connect()
    fake.STATE["initialized"] = False  # terminal fechado
    f.health_check()
    assert not f.connected and "perdida" in f.status
    assert f.connect() and f.connected


class Sandbox:
    """Troca pecas do app por versoes de teste (sem rede) e desfaz no final."""

    def __init__(self, f, open_market=True, ref=None):
        self.f, self.open_market, self.ref, self.old = f, open_market, ref, {}

    def __enter__(self):
        from spotfeed import SpotFeed
        spot = SpotFeed(fetch=lambda: (time.time(), self.ref if self.ref is not None else 4000.0))
        spot.touch = lambda: None                      # nada de thread nem de rede nos testes
        if self.ref is not None:
            spot.poll()
        new = {"MT5": self.f, "SPOT": spot, "calendar_events": lambda: [], "ALERTS": app.nucleo.Nucleo(),
               "yahoo_bars": self._no_yahoo, "RADAR": dict(app.RADAR, choice=None),
               "AGENDA": {"dados": {"events": [], "error": None}, "vence": time.time() + 86400, "recebida": time.time()}}
        if self.open_market is not None:
            new["market_open"] = lambda t: self.open_market
        for k, v in new.items():
            self.old[k] = getattr(app, k)
            setattr(app, k, v)
        with app._cache_lock:
            app._cache.clear()
        fake.STATE["aberto_agora"] = self.open_market is True
        return self

    @staticmethod
    def _no_yahoo(tf):
        raise AssertionError("o Yahoo nao pode ser consultado quando a fonte e o MetaTrader 5")

    def __exit__(self, *exc):
        fake.STATE["aberto_agora"] = False
        for k, v in self.old.items():
            setattr(app, k, v)
        with app._cache_lock:
            app._cache.clear()


def test_app_usa_o_mt5():
    f = feed(offset_h=2, fast=False)
    f.connect()
    with Sandbox(f, ref=4010.0):
        assert app.resolve_source("mt5") == "mt5" and app.resolve_source("yahoo") == "yahoo"
        p = app.params({"tf": ["1h"], "src": ["mt5"], "spot": ["1"]})
        d = app.api_data(p)
        assert d["source"]["id"] == "mt5" and d["basis"] is None and d["refresh_s"] == 5
        assert "GOLD" in d["instrument"] and "ActivTrades" in d["instrument"]
        assert len(d["candles"]) >= 300 and d["levels"]["PDH"] >= d["levels"]["PDL"]
        assert d["day"]["high"] >= d["day"]["open"] >= d["day"]["low"] or d["day"]["high"] >= d["day"]["low"]
        assert d["mt5"]["connected"] and d["mt5"]["utc_offset_h"] == 2
        assert abs(d["mt5"]["spread"] - 0.30) < 0.011          # ask - bid do ultimo tick
        assert d["feed"]["basis_source"] is None and d["feed"]["delay_s"] is not None
        assert d["feed"]["phase"] == "ao_vivo" and d["feed"]["live"] and not d["feed"]["stale"]
        q = d["quote"]
        assert q["ask"] > q["bid"] and abs(q["spread"] - 0.30) < 0.011
        # o ultimo candle e o preco de compra (bid) da corretora, sem ajuste nenhum
        assert abs(d["candles"][-1]["close"] - q["bid"]) < 2.0 and d["last"] == d["candles"][-1]["close"]
        assert d["ticks"]["ticks"] > 100 and d["ticks"]["spread_max"] >= d["ticks"]["spread_avg"]
        assert [m["tf"] for m in d["mtf"]] == ["1m", "5m", "15m", "1h", "4h", "1d"] and d["mtf"][1]["role"]
        assert d["roles"]["5m"] == "movimentos rápidos e armadilhas"
        assert d["scenario"]["scenarios"][2]["id"] == "wait" and not any(b["kind"] == "dados" for b in d["scenario"]["blockers"])
        for tf in ("1m", "5m", "15m", "4h", "1d"):
            dd = app.api_data(app.params({"tf": [tf], "src": ["mt5"]}))
            assert dd["tf"] == tf and len(dd["candles"]) >= 300 and dd["analysis"]["tf"] == tf, tf
        hist = app.history_bars("1h", "mt5")                   # historico longo do backtest
        assert len(hist) > len(app.load_bars("1h", "mt5")) and len(app.backtest_origins(hist, "1h", 24)) > 100
        h4 = app.load_bars("4h", "mt5")
        assert len(h4) > 100 and all(b > a for a, b in zip([b[0] for b in h4], [b[0] for b in h4][1:]))
        assert all((b[0] + 2 * 3600) % 14400 == 0 for b in h4)  # H4 nativo, no relogio da corretora


class _ModeloFalso:
    """Faz as vezes do TimesFM: quantis crescentes a partir do ultimo preco recebido, e conta as chamadas."""

    def __init__(self):
        import threading
        self.ready = threading.Event()
        self.ready.set()
        self.error = None
        self.chamadas = []

    def forecast(self, series_list, horizon, ao_vivo=False):
        import numpy as np
        base = float(series_list[0][-1])
        self.chamadas.append((len(series_list[0]), base, horizon))
        return np.array([[[base + i + j - 4 for j in range(9)] for i in range(horizon)]])


def test_previsao_so_com_candles_fechados():
    """O modelo roda so com candles fechados: o candle em formacao (que muda a cada tick) nao refaz a previsao."""
    f = feed(offset_h=2, fast=False)
    f.connect()
    modelo, antigo = _ModeloFalso(), app.MODEL
    app.MODEL = modelo
    try:
        with Sandbox(f, ref=4010.0):
            p = app.params({"tf": ["1h"], "src": ["mt5"], "h": ["24"]})
            d1 = app.api_data(p)
            d2 = app.api_data(p)
            raw = app.load_bars("1h", "mt5")
            fechados = app.closed_count(raw, "1h", time.time(), "mt5")
            pula = len(raw) - fechados
            assert len(modelo.chamadas) == 1                        # a 2a atualizacao reaproveitou a previsao
            _n, ultimo, passos = modelo.chamadas[0]
            assert passos == 24 + pula                              # um passo a mais para o candle em formacao
            assert abs(ultimo - raw[fechados - 1][4]) < 1e-9        # o ultimo preco dado ao modelo e o do candle fechado
            fc = d1["forecast"]
            assert len(fc["q"]) == 24 == len(fc["times"]) and fc["times"][0] > d1["candles"][-1]["time"]
            assert abs(fc["q"][0][4] - (ultimo + pula)) < 0.01      # o passo do candle em formacao foi descartado
            assert d1["forecast"] == d2["forecast"]
    finally:
        app.MODEL = antigo


class _ContaLenta:
    """No lugar do TimesFM dentro do Model de verdade: cada conta leva `dur` segundos (ou dur(series)), ou falha."""

    def __init__(self, dur, erro=None):
        self.dur, self.erro, self.contas = dur, erro, []

    def forecast(self, horizon, inputs):
        import numpy as np
        self.contas.append(len(inputs))
        time.sleep(self.dur(len(inputs)) if callable(self.dur) else self.dur)
        if self.erro:
            raise self.erro
        return None, np.array([[[float(s[-1]) + j - 5 for j in range(10)] for _ in range(horizon)] for s in inputs])


def modelo_com(conta):
    m = app.Model()
    m.model = conta
    m.ready.set()
    return m


def test_a_tela_nao_espera_pelo_modelo():
    """Precos e analise saem na hora, mesmo com o modelo ocupado; a previsao entra sozinha, calculada uma vez so."""
    f = feed(offset_h=2, fast=False)
    f.connect()
    conta, antigo, espera = _ContaLenta(1.5), app.MODEL, app.ESPERA_MODELO
    app.MODEL, app.ESPERA_MODELO = modelo_com(conta), 0.2
    try:
        with Sandbox(f, ref=4010.0):
            p = app.params({"tf": ["1h"], "src": ["mt5"]})
            app.analyze_bars(app.load_bars("1h", "mt5"), "1h", time.time(), "mt5")
            t0 = time.time()
            for _ in range(2):
                d = app.api_data(p)
                assert d["forecast"] is None and d["plan"] is None and d["model"]["ready"] and d["model"]["error"] is None
                assert len(d["candles"]) >= 300 and d["analysis"] and d["marks"] is not None and d["scenario"]["scenarios"]
            assert time.time() - t0 < 1.5, "a tela esperou o modelo: %.2f s" % (time.time() - t0)
            limite = time.time() + 5
            while d["forecast"] is None and time.time() < limite:
                time.sleep(0.2)
                d = app.api_data(p)
            assert d["forecast"] and len(d["forecast"]["q"]) == p["h"] and d["plan"]
            assert conta.contas == [1], conta.contas
    finally:
        app.MODEL, app.ESPERA_MODELO = antigo, espera


def test_previsao_do_grafico_passa_na_frente_do_backtest():
    """O backtest usa o modelo em blocos. Quem espera pelo grafico entra no fim do bloco, nao no fim do backtest."""
    import threading
    conta = _ContaLenta(0.25)
    m, fim = modelo_com(conta), []

    def backtest():
        for _ in range(12):
            m.forecast([[1.0, 2.0]] * 16, 4)
        fim.append(time.time())

    t = threading.Thread(target=backtest)
    t.start()
    time.sleep(0.3)
    for _ in range(3):
        t0 = time.time()
        q = m.forecast([[1.0, 2.0]], 4, ao_vivo=True)
        assert q.shape == (1, 4, 9) and time.time() - t0 < 0.95 and not fim, (time.time() - t0, conta.contas)
        time.sleep(0.05)
    t.join(10)
    assert fim and conta.contas.count(16) == 12 and conta.contas.count(1) == 3 and conta.contas[-1] == 16


def test_previsao_que_falha_nao_derruba_a_tela():
    """Um erro do modelo opcional fica nos registros e na aba Risco; a tela continua, e ele so tenta de novo em um minuto."""
    f = feed(offset_h=2, fast=False)
    f.connect()
    conta, antigo, erros = _ContaLenta(0.0, RuntimeError("sem memoria")), app.MODEL, list(app._errors)
    app.MODEL = modelo_com(conta)
    app._errors.clear()
    try:
        with Sandbox(f, ref=4010.0):
            for tf in ("1h", "15m", "1h"):
                d = app.api_data(app.params({"tf": [tf], "src": ["mt5"]}))
                assert d["forecast"] is None and d["model"]["error"] == "a previsão falhou (RuntimeError)" and len(d["candles"]) >= 300
            assert conta.contas == [1] and [e["where"] for e in app.errors()] == ["previsão do modelo"]
            conta.erro = None
            t, v, marca, ttl = app._cache[("fc-falha",)]
            app._cache[("fc-falha",)] = (t - 61, v, marca, ttl)                     # passou um minuto
            d = app.api_data(app.params({"tf": ["1h"], "src": ["mt5"]}))
            assert d["forecast"] and d["model"]["error"] is None and len(conta.contas) == 2
    finally:
        app.MODEL = antigo
        app._errors.clear()
        app._errors.extend(erros)


def test_nada_substitui_o_mt5():
    f = feed(fast=False)
    with Sandbox(f):
        # terminal fechado: nenhuma outra fonte entra no lugar
        for call in (lambda: app.resolve_source("mt5"), lambda: app.api_data(app.params({"src": ["mt5"]})),
                     lambda: app.api_quote(app.params({"src": ["mt5"]}))):
            try:
                call()
                raise AssertionError("deveria exigir o MetaTrader 5")
            except app.SourceDown as e:
                assert "não conectado" in str(e) and "Nenhuma outra fonte" in str(e)
                assert e.extra["suspended"] and e.extra["health"]["phase"] == "desconectado"
                assert e.extra["mt5"]["connected"] is False
        assert app.resolve_source("auto") == "yahoo" and app.resolve_source("yahoo") == "yahoo"   # so a pedido
        # terminal aberto, mas sem entregar candles: tambem nao troca de fonte
        f.connect()
        fake.STATE["fail_rates"] = True
        try:
            app.api_data(app.params({"tf": ["5m"], "src": ["mt5"]}))
            raise AssertionError("deveria falhar sem trocar de fonte")
        except app.SourceDown as e:
            assert "não entregou os candles" in str(e) and e.extra["suspended"]
        fake.STATE["fail_rates"] = False
        # pacote ausente (computador sem a integracao)
        g = Mt5Feed({}, module=None)
        g.available, g.status = False, "pacote MetaTrader5 não instalado"
        app.MT5 = g
        try:
            app.resolve_source("mt5")
            raise AssertionError("deveria avisar que a integracao nao esta instalada")
        except app.SourceDown as e:
            assert "indisponível" in str(e) and e.extra["health"]["phase"] == "sem_pacote"
        assert app.radar_source() == "yahoo"                    # sem MT5 neste computador: so a referencia externa


def test_cotacao_acompanha_o_tick():
    f = feed(fast=False, offset_h=3)
    f.connect()
    with Sandbox(f):
        for tf, step in (("1m", 60), ("5m", 300), ("15m", 900), ("1h", 3600)):
            q = app.api_quote(app.params({"tf": [tf], "src": ["mt5"]}))
            assert q["source"] == "mt5" and q["symbol"] == "GOLD" and q["live"] and q["health"]["phase"] == "ao_vivo"
            assert q["ask"] > q["bid"] and abs(q["spread"] - 0.30) < 0.011 and q["age_s"] < 5
            bar = q["bar"]
            assert bar["time"] % step == 0 and 0 <= time.time() - bar["time"] < step + 5, tf
            assert bar["high"] >= bar["close"] >= bar["low"] and abs(bar["close"] - q["bid"]) < 1.0
        q = app.api_quote(app.params({"src": ["yahoo"]}))
        assert q["source"] == "yahoo" and q["live"] is False and q["saude"]["code"] != "ok"


def test_dados_parados_suspendem_a_analise():
    f = feed(fast=False)
    f.connect()
    with Sandbox(f, open_market=True):
        fake.STATE["frozen"] = time.time() - 240           # mercado aberto e 4 minutos sem tick
        f.health_check()
        d = app.api_data(app.params({"tf": ["5m"], "src": ["mt5"]}))
        assert d["feed"]["stale"] and d["feed"]["phase"] == "sem_ticks" and not d["feed"]["live"]
        assert any("suspensa" in w for w in d["warnings"])
        sc = d["scenario"]
        assert sc["summary"]["stance"] == "wait" and sc["blockers"][0]["kind"] == "dados"
        assert "não recebe preços novos" in sc["blockers"][0]["text"] and len(d["candles"]) >= 300
        q = app.api_quote(app.params({"tf": ["5m"], "src": ["mt5"]}))
        assert not q["live"] and q["age_s"] > 200 and q["health"]["phase"] == "sem_ticks"
        # sem conexao com o servidor da corretora: mesmo tratamento
        fake.STATE["frozen"] = False
        fake.STATE["server_connected"] = False
        f.health_check()
        d = app.api_data(app.params({"tf": ["15m"], "src": ["mt5"]}))
        assert d["feed"]["phase"] == "sem_servidor" and d["scenario"]["blockers"][0]["kind"] == "dados"
    with Sandbox(f, open_market=False):                     # fim de semana: preco parado e normal
        fake.STATE["server_connected"] = True
        fake.STATE["frozen"] = True
        f.health_check()
        d = app.api_data(app.params({"tf": ["1h"], "src": ["mt5"]}))
        assert d["feed"]["phase"] == "mercado_fechado" and not d["feed"]["stale"]
        assert [b["kind"] for b in d["scenario"]["blockers"]] == ["fechado"]


def test_rotina_de_mercado_avisa_perda_e_retorno_da_conexao():
    f = feed(fast=False)
    f.connect()
    with Sandbox(f, open_market=True):
        runs = []
        old = app.radar_technical
        app.radar_technical = lambda src, now: runs.append(src)
        try:
            st = {"next_tech": 0.0, "next_events": 0.0}
            app.market_tick(st)
            rows = app.ALERTS.since(0)[0]
            assert [a["title"] for a in rows] == ["MetaTrader 5 conectado"] and rows[0]["severity"] == "info"
            assert runs == ["mt5"] and app.RADAR["phase"] == "ao_vivo" and app.RADAR["src"] == "mt5"
            app.market_tick(st)
            assert len(app.ALERTS.since(0)[0]) == 1 and runs == ["mt5"]         # nada mudou: nenhum aviso novo
            fake.STATE["crashed"] = True                                         # o terminal foi fechado
            f.health_check()
            st["next_tech"] = 0.0
            app.market_tick(st)
            last = app.ALERTS.since(0)[0][-1]
            assert last["title"] == "Perda de conexão com o MetaTrader 5" and last["severity"] == "alta"
            assert "suspensas" in last["text"] and "Nenhuma outra fonte" in last["text"]
            assert runs == ["mt5"] and app.RADAR["phase"] == "desconectado"      # analise tecnica suspensa
            fake.STATE["crashed"] = False
            assert f.connect()
            app.market_tick(st)
            last = app.ALERTS.since(0)[0][-1]
            assert last["title"] == "Conexão com o MetaTrader 5 restabelecida" and runs == ["mt5", "mt5"]
            # precos parados com o mercado aberto
            fake.STATE["frozen"] = time.time() - 200
            f.health_check()
            st["next_tech"] = 0.0
            app.market_tick(st)
            last = app.ALERTS.since(0)[0][-1]
            assert last["title"] == "MetaTrader 5 parou de receber preços" and runs == ["mt5", "mt5"]
            # escolher a referencia externa no painel muda a fonte vigiada (e so assim)
            app.RADAR["choice"] = "yahoo"
            assert app.radar_source() == "yahoo"
            app.RADAR["choice"] = "mt5"
            assert app.radar_source() == "mt5"
        finally:
            app.radar_technical = old


def test_referencia_externa_so_valida():
    f = feed(fast=False)
    f.connect()
    mid = f.quote()["mid"]
    with Sandbox(f, ref=mid - 0.6):
        d = app.api_data(app.params({"tf": ["15m"], "src": ["mt5"]}))
        v = d["validation"]
        assert v["state"] == "ok" and abs(v["diff"] - 0.6) < 0.2 and "confere" in v["text"]
        ok_close = d["candles"][-1]["close"]
    with Sandbox(f, ref=mid - 40.0):                         # referencia muito diferente: avisa, mas nao mexe no preco
        d = app.api_data(app.params({"tf": ["15m"], "src": ["mt5"]}))
        v = d["validation"]
        assert v["state"] == "atencao" and v["diff"] > 30 and "difere" in v["text"]
        assert abs(d["candles"][-1]["close"] - ok_close) < 3.0 and abs(d["last"] - f.quote()["bid"]) < 2.0
    with Sandbox(f):                                         # sem referencia ainda
        assert app.external_check(mid, time.time())["state"] == "aguardando"
    with Sandbox(f, open_market=False, ref=mid):
        assert app.external_check(mid, time.time()) is None


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
