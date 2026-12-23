#!/usr/bin/env python3
"""
Gold TFM - grafico do ouro com previsoes do TimesFM (Google Research) no navegador.

    python app.py            ->  abra http://127.0.0.1:8765

O servidor (biblioteca padrao) busca candles do ouro na corretora via MetaTrader 5
(quando o terminal estiver aberto, ex.: ActivTrades) ou no Yahoo Finance (GC=F),
roda o TimesFM 2.5 localmente e devolve previsao + plano de entrada/saida para
a pagina em static/index.html. Tambem analisa estrutura e liquidez (structure.py),
monta os tres cenarios (scenario.py) e mantem, em segundo plano, o monitor de
noticias a cada 5 minutos e os alertas (news.py) - enquanto este programa estiver aberto.
Nada e enviado a terceiros alem das consultas de preco (Yahoo, gold-api.com), das
leituras dos feeds publicos de noticias e do download unico do modelo (Hugging Face).
A integracao com o MetaTrader 5 e somente leitura: nenhuma ordem e enviada.

Configuracao opcional em config.json (veja config.exemplo.json).
Variaveis de ambiente: PORT (8765), HOST (127.0.0.1), OPEN_BROWSER (1),
TFM_MODEL (google/timesfm-2.5-200m-pytorch), TFM_CONTEXT (1024).
"""

import collections
import csv
import io
import json
import math
import os
import queue
import socket
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

import assistente
import diagnostico
import falas
import historico
import indicators
import instalar_voz
import leitura
import mt5bridge
import news as newsmod
import nucleo
import scalp
import scenario
import structure
import visual
import voz
from marketcal import ET, day_start, market_open, trading_day
from mt5feed import Mt5Feed
from spotfeed import BasisEstimator, SpotFeed

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(ROOT, "static")
try:
    with open(os.path.join(ROOT, "VERSION"), encoding="ascii") as _f:
        VERSION = _f.read().strip() or "?"
except OSError:
    VERSION = "?"
MODEL_ID = os.environ.get("TFM_MODEL", "google/timesfm-2.5-200m-pytorch")
MAX_CONTEXT = int(os.environ.get("TFM_CONTEXT", "1024"))
MAX_HORIZON = 128
UA = {"User-Agent": "Mozilla/5.0 (gold-tfm)"}
QLEVELS = np.arange(0.1, 1.0, 0.1)  # quantis 10%..90% devolvidos pelo TimesFM

# timeframe -> (intervalo Yahoo, range Yahoo, segundos por barra)
TIMEFRAMES = {
    "1m": ("1m", "7d", 60),
    "5m": ("5m", "60d", 300),
    "15m": ("15m", "30d", 900),
    "1h": ("1h", "6mo", 3600),
    "4h": ("1h", "1y", 14400),
    "1d": ("1d", "5y", 86400),
}


# "mt5": so os precos da corretora, sem substituicao. "yahoo": referencia externa, escolhida de proposito.
# "auto" (antigo): MT5 quando conectado, senao Yahoo - mantido so por compatibilidade, o painel nao o oferece mais.
SOURCES = ("mt5", "yahoo", "auto")
INTRADAY_STEP = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 3600}


class SourceDown(RuntimeError):
    """A fonte pedida nao esta disponivel; `extra` leva o estado para o painel explicar o motivo."""

    def __init__(self, message, extra=None):
        super().__init__(message)
        self.extra = extra or {}


def load_config():
    path = os.path.join(ROOT, "config.json")
    try:
        with open(path, encoding="utf-8-sig") as f:
            cfg = json.load(f)
        return cfg if isinstance(cfg, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        print("Aviso: config.json ignorado (%s)" % e, flush=True)
        return {}


CONFIG = load_config()
MT5 = Mt5Feed(CONFIG, offset_file=os.path.join(ROOT, "mt5_offset.json"))

# erros inesperados do programa: aparecem na verificacao "Erros nos registros" do indicador de saude
_errors, _errors_lock = collections.deque(maxlen=30), threading.Lock()


def note_error(where, e):
    """Registra um erro inesperado (o mesmo erro repetido soma no mesmo registro e so e impresso uma vez)."""
    text, now = "%s: %s" % (e.__class__.__name__, str(e)[:160]), time.time()
    with _errors_lock:
        last = next((x for x in _errors if x["where"] == where and x["text"] == text and now - x["time"] < 3600), None)
        if last:
            last.update(count=last["count"] + 1, time=now)
            return
        _errors.append({"where": where, "text": text, "time": now, "first": now, "count": 1})
    print("[erro] %s" % where, flush=True)
    traceback.print_exception(type(e), e, e.__traceback__)


def errors():
    with _errors_lock:
        return sorted((dict(x) for x in _errors), key=lambda x: x["time"])


# ------------------------------------------------------------------ modelo

class Model:
    def __init__(self):
        self.ready = threading.Event()
        self.error = None
        self.vez, self.ocupado, self.na_fila = threading.Condition(), False, 0
        self.model = None
        self.loaded_in = None

    def load(self):
        try:
            t0 = time.time()
            import torch
            import timesfm
            torch.set_float32_matmul_precision("high")
            m = timesfm.TimesFM_2p5_200M_torch.from_pretrained(MODEL_ID)
            m.compile(timesfm.ForecastConfig(
                max_context=MAX_CONTEXT, max_horizon=MAX_HORIZON, normalize_inputs=True,
                use_continuous_quantile_head=True, force_flip_invariance=True,
                infer_is_positive=True, fix_quantile_crossing=True, per_core_batch_size=16))
            self.model = m
            self.loaded_in = round(time.time() - t0, 1)
            self.ready.set()
            print("[modelo] %s pronto em %.1fs" % (MODEL_ID, self.loaded_in), flush=True)
        except Exception as e:  # noqa: BLE001
            self.error = "%s: %s" % (e.__class__.__name__, e)
            traceback.print_exc()

    def forecast(self, series_list, horizon, ao_vivo=False):
        """-> quantis (n_series, horizon, 9) para os niveis 10%..90%.

        Uma conta por vez. A do grafico (ao_vivo) passa na frente da do backtest, que e longa e feita em blocos: com uma
        trava simples o backtest a pegava de volta antes de quem esperava, e o grafico so era atendido no fim dele.
        """
        with self.vez:
            self.na_fila += bool(ao_vivo)
            self.vez.wait_for(lambda: not self.ocupado and (ao_vivo or not self.na_fila))
            self.na_fila -= bool(ao_vivo)
            self.ocupado = True
        try:
            _, q = self.model.forecast(horizon=horizon, inputs=[np.asarray(s, dtype=np.float32) for s in series_list])
        finally:
            with self.vez:
                self.ocupado = False
                self.vez.notify_all()
        q = np.sort(np.asarray(q, dtype=np.float64)[:, :, 1:], axis=2)  # indice 0 e a media
        return q


MODEL = Model()


# ------------------------------------------------------------------- dados

_cache = {}                # chave -> (feito em, valor, marca, validade em segundos)
_cache_lock = threading.Lock()


def em_cache(key, ttl, marca=None):
    """-> (achou, valor)"""
    with _cache_lock:
        hit = _cache.get(key)
    achou = hit is not None and hit[2] == marca and time.time() - hit[0] < ttl
    return achou, hit[1] if achou else None


def guarda(key, ttl, val, marca=None):
    with _cache_lock:
        now = time.time()
        _cache[key] = (now, val, marca, ttl)
        if len(_cache) > 64:  # sai primeiro o que ja venceu; so depois, o mais antigo
            for k in [k for k, v in _cache.items() if now - v[0] >= v[3]]:
                del _cache[k]
            for k in sorted(_cache, key=lambda k: _cache[k][0])[:max(0, len(_cache) - 48)]:
                del _cache[k]


def cached(key, ttl, fn, marca=None):
    """O resultado de fn, guardado por ttl segundos.

    marca: de que dados ele saiu (o ultimo candle, o preco). Mudou a marca, ele e refeito no mesmo lugar. Posta na chave,
    ela criaria um item a cada mudanca de preco e expulsaria o que ainda vale.
    """
    achou, val = em_cache(key, ttl, marca)
    if not achou:
        val = fn()
        guarda(key, ttl, val, marca)
    return val


class Contas:
    """Contas demoradas (a previsao do modelo, a agenda da internet) fora do pedido da tela.

    Cada uma roda uma vez so, em segundo plano. Quem pede espera ate `espera` segundos contados do comeco da conta; se nao
    deu tempo, segue sem o resultado e o encontra pronto num dos proximos pedidos.
    """

    def __init__(self):
        self.lock, self.andando = threading.Lock(), {}

    def faz(self, nome, chave, fn, espera):
        """-> (terminou, valor); uma conta que falhou termina com valor None."""
        with self.lock:
            conta = self.andando.get(chave)
            if conta is None:
                conta = self.andando[chave] = {"fim": threading.Event(), "valor": None, "inicio": time.monotonic()}
                threading.Thread(target=self._roda, args=(nome, chave, conta, fn), name="conta", daemon=True).start()
        return conta["fim"].wait(max(0.0, conta["inicio"] + espera - time.monotonic())), conta["valor"]

    def _roda(self, nome, chave, conta, fn):
        try:
            conta["valor"] = fn()
        except Exception as e:  # noqa: BLE001 - fica nos registros; a tela segue sem este resultado
            note_error(nome, e)
        finally:
            with self.lock:
                self.andando.pop(chave, None)
            conta["fim"].set()


CONTAS = Contas()


def http_json(url, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return json.loads(r.read())


def fetch_yahoo(interval, rng, step):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/GC%%3DF?interval=%s&range=%s&includePrePost=false" % (
        interval, rng)
    res = http_json(url)["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    m = res.get("meta") or {}
    meta = {"price": m.get("regularMarketPrice"), "time": m.get("regularMarketTime")}
    bars = []  # [t, o, h, l, c, v]  (v = contratos negociados no futuro da frente)
    vols = q.get("volume") or []
    for i, ts in enumerate(res.get("timestamp") or []):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        v = float(vols[i] or 0) if i < len(vols) else 0.0
        if step < 86400 and bars and ts % step != 0 and ts - bars[-1][0] < step:
            p = bars[-1]  # tick ao vivo fora do alinhamento: funde na barra atual
            p[2], p[3], p[4] = max(p[2], h), min(p[3], l), c
            p[5] = max(p[5], v)   # o volume do tick e o acumulado da barra em formacao
            continue
        if step < 86400:
            ts -= ts % step  # um tick que abre barra nova ainda nao vem alinhado
        bars.append([int(ts), float(o), float(h), float(l), float(c), v])
    if bars and not (isinstance(meta["price"], (int, float)) and isinstance(meta["time"], (int, float))):
        meta = {"price": bars[-1][4], "time": bars[-1][0]}
    return bars, meta


def to_4h(bars):
    """Junta barras de 1h em blocos de 4h alinhados a abertura do pregao (18:00 ET)."""
    out, last_key = [], None
    for b in bars:
        et = datetime.fromtimestamp(b[0], ET)
        key = (trading_day(b[0]), ((et.hour + 6) % 24) // 4)
        if key != last_key:
            out.append(b[:])
            last_key = key
        else:
            p = out[-1]
            p[2], p[3], p[4] = max(p[2], b[2]), min(p[3], b[3]), b[4]
            if len(p) > 5 and len(b) > 5:
                p[5] += b[5]
    return out


def shift_bars(bars, off):
    """Desloca os precos (nao o volume) por `off`; devolve as proprias barras se off for zero."""
    if not off:
        return bars
    return [[b[0], b[1] - off, b[2] - off, b[3] - off, b[4] - off] + b[5:] for b in bars]


def to_daily(bars):
    """Uma barra por dia de pregao, datada na meia-noite UTC desse dia."""
    out = {}
    for b in bars:
        t = day_start(b[0])
        if t in out:
            p = out[t]
            p[2], p[3], p[4] = max(p[2], b[2]), min(p[3], b[3]), b[4]
            if len(p) > 5 and len(b) > 5:
                p[5] += b[5]
        else:
            out[t] = [t] + b[1:]
    return [out[k] for k in sorted(out)]


def yahoo_bars(tf):
    """-> (barras do timeframe, {'price', 'time'} do ultimo negocio do futuro)."""
    interval, rng, step = TIMEFRAMES[tf]
    base_step = 3600 if tf == "4h" else step
    bars, meta = cached(("yahoo", interval, rng), 30, lambda: fetch_yahoo(interval, rng, base_step))
    bars = [b[:] for b in bars]
    if tf == "4h":
        bars = to_4h(bars)
    elif tf == "1d":
        bars = to_daily(bars)
    return bars, dict(meta)


def load_bars(tf, src="yahoo"):
    if src == "mt5":   # todos os periodos vem prontos da corretora (inclusive o H4, alinhado ao relogio dela)
        bars = cached(("mt5", MT5.symbol, tf), 2, lambda: MT5.rates(tf))
        return [b[:] for b in bars]
    return yahoo_bars(tf)[0]


def same_bar(t_bar, t, tf):
    """O instante t cai na barra que comeca em t_bar?"""
    if tf in ("1m", "5m", "15m", "1h"):
        step = INTRADAY_STEP[tf]
        return t - t % step == t_bar
    if tf == "1d":
        return day_start(t) == t_bar
    a, b = datetime.fromtimestamp(t_bar, ET), datetime.fromtimestamp(t, ET)
    return (trading_day(t_bar), ((a.hour + 6) % 24) // 4) == (trading_day(t), ((b.hour + 6) % 24) // 4)


def overlay_spot(bars, tf, fut_time, basis, samples):
    """Atualiza as barras (em precos de futuro) com o spot amostrado depois do ultimo tick do futuro.

    O feed do Yahoo para ~10 min atras; as amostras de spot (convertidas para o
    preco de futuro somando o basis) completam o candle em formacao ate agora.
    -> horario da ultima amostra usada, ou None se nenhuma serviu.
    """
    used = None
    for t, spot in samples:
        if t <= fut_time or t <= bars[-1][0] or not market_open(t):
            continue
        px = spot + basis
        last = bars[-1]
        if same_bar(last[0], t, tf):
            last[2], last[3], last[4] = max(last[2], px), min(last[3], px), px
        else:
            start = day_start(t) if tf == "1d" else t - t % INTRADAY_STEP[tf]
            if start <= last[0]:
                continue
            bars.append([int(start), px, px, px, px, 0.0])
        used = t
    return used


SPOT = SpotFeed(is_open=market_open)
BASIS = BasisEstimator(SPOT, path=os.path.join(ROOT, "basis.json"))


# ------------------------------------------------- estrutura, noticias e alertas

NEWS = newsmod.NewsMonitor()
MACRO = newsmod.MacroMonitor()
ALERTS = nucleo.Nucleo()                   # CANCIAN Intelligence Core: eventos unicos, com memoria de cada cenario
ALERTS.erros = note_error
MT5_ENABLED = CONFIG.get("mt5_enabled", True) is not False
# periodos vigiados em segundo plano, qualquer que seja o grafico aberto
ALERT_TFS = {"mt5": ("5m", "15m", "1h"), "yahoo": ("15m", "1h")}
TECH_EVERY = 5             # segundos: o aviso sai poucos segundos depois de a barra fechar na corretora
# periodos usados na confirmacao por multiplos tempos graficos
MTF = {"mt5": ("1m", "5m", "15m", "1h", "4h", "1d"), "yahoo": ("15m", "1h", "4h", "1d")}
TF_ROLES = {"1m": "curtíssimo prazo", "5m": "movimentos rápidos e armadilhas", "15m": "confirmação",
            "1h": "tendência predominante", "4h": "contexto geral", "1d": "pano de fundo"}
RADAR = {"enabled": False, "started": None, "news_error": None, "tech_error": None, "last_tech": None,
         "tech_runs": 0, "src": None, "phase": None, "last_market": None, "last_news": None, "choice": None}
# historico das marcacoes da IA: registro em barras recem-fechadas do MT5 e avaliacao com os precos do MT5
HISTORY = historico.Journal()
HIST_TFS = ("1m", "5m", "15m", "1h", "4h")
HIST_MAX_LAG_BARS = 2      # so entram marcacoes das 2 ultimas barras fechadas: depois de uma queda de conexao, o que
                           # surgiu no intervalo nao e registrado como se tivesse sido visto agora (com o preco de agora)
HIST = {"enabled": False, "last": {}, "seen_scen": {}, "news_seen": None, "ctx15": None, "next_scan": 0.0,
        "next_eval": 0.0, "last_scan": None, "last_eval": None, "error": None, "new": 0}


def radar_source():
    """Fonte vigiada em segundo plano: a corretora sempre que a integracao existir neste computador.

    A referencia externa so entra quando nao ha MetaTrader 5 instalado ou quando o
    usuario a escolheu de proposito no painel - nunca como substituta automatica.
    """
    if not MT5_ENABLED or MT5.available is False or RADAR.get("choice") == "yahoo":
        return "yahoo"
    return "mt5"


def closed_count(bars, tf, now, src="yahoo"):
    """Quantas barras ja fecharam (a ultima pode estar em formacao)."""
    if not bars:
        return 0
    if src == "mt5" and tf != "1d":       # barras da corretora: cada uma dura o periodo, no relogio dela
        forming = now < bars[-1][0] + TIMEFRAMES[tf][2]
    else:
        forming = same_bar(bars[-1][0], now, tf)
    return len(bars) - 1 if forming else len(bars)


_analises, _analises_trava = collections.OrderedDict(), {tf: threading.Lock() for tf in TIMEFRAMES}


def analyze_bars(bars, tf, now, src="yahoo", ref=None):
    """-> (analise de estrutura, barras usadas, n. de barras fechadas nelas).

    ref: barras de 1 hora com dias e semanas completos, de onde saem a maxima e a minima do
    dia e da semana anteriores (a janela de 1 ou 5 minutos nao contem esses periodos inteiros).

    As mesmas barras dao a mesma analise, feita uma vez so: a pagina, os alertas, o historico e o MetaTrader 5
    recebem o mesmo objeto (ninguem o altera depois de pronto).
    """
    view = bars[-1500:]
    closed = closed_count(bars, tf, now, src) - (len(bars) - len(view))
    key = (src, tf, closed, len(view), hash(tuple(map(tuple, view))), hash(tuple(map(tuple, ref))) if ref else None)
    with _analises_trava[tf]:
        if key in _analises:
            return _analises[key], view, closed
        an = structure.analyze(view, tf, closed_upto=closed, ref_bars=ref)
        if an:
            an["indicators"] = indicators.compute(view, closed)   # EMA 20/50/200, RSI 14, ATR 14 e divergencias
        _analises[key] = an
        while len(_analises) > 24:
            try:
                _analises.popitem(last=False)
            except KeyError:
                break
    return an, view, closed


def reference_bars(tf, src, basis=None):
    """Barras de 1 hora (na mesma escala de precos do grafico) para os niveis de referencia."""
    if tf not in ("1m", "5m", "15m"):
        return None
    try:
        return shift_bars(load_bars("1h", src), basis or 0.0)
    except Exception:  # noqa: BLE001 - sem elas a analise segue, so com os niveis da propria janela
        return None


def mtf_trends(src, main=None):
    """Tendencia da estrutura em cada periodo (confirmacao por multiplos timeframes)."""
    out = []
    wanted = set(MTF[src]) | ({main} if main in TIMEFRAMES else set())      # o periodo do grafico sempre entra
    for tf in [t for t in TIMEFRAMES if t in wanted]:
        try:
            bars = load_bars(tf, src)
            if len(bars) < 60:
                continue
            tr = cached(("trend", src, tf), 120, lambda b=bars, t=tf: structure.trend_of(b[-800:], t),
                        (bars[-1][0], round(bars[-1][4], 1)))
            if tr:
                out.append(dict(tr, role=TF_ROLES[tf]))
        except Exception:  # noqa: BLE001 - um periodo sem dados nao derruba os outros
            continue
    return out


def news_snapshot():
    return cached(("news_snap",), 3, lambda: NEWS.snapshot(gold_series=MACRO.series("gold")))


def calendar_events():
    try:
        return api_calendar().get("events", [])
    except Exception:  # noqa: BLE001
        return []


def radar_news():
    """Uma verificacao de noticias e macro (a cada 5 minutos, independente do grafico)."""
    NEWS.cycle()
    MACRO.cycle()
    with _cache_lock:
        _cache.pop(("news_snap",), None)
    ALERTS.check_news(news_snapshot())
    ALERTS.check_macro(MACRO.snapshot())


def radar_technical(src, now):
    """Entrega ao nucleo a leitura de cada periodo vigiado: a mesma que desenha o grafico e vai para o MetaTrader 5."""
    snap, macro = news_snapshot(), MACRO.snapshot()
    quote = dict(MT5.last_quote or {}) if src == "mt5" else None
    for tf in ALERT_TFS[src]:
        r = LEITURA.read(src, tf, now)
        if r["issue"] or (r["delay"] is not None and r["delay"] > 900):
            continue                      # preco parado: melhor calar do que alertar com dado velho
        ALERTS.processa(r, snap, macro, quote, MT5.symbol if src == "mt5" else "XAUUSD")
    RADAR["last_tech"], RADAR["tech_runs"] = int(now), RADAR["tech_runs"] + 1


def market_tick(st, now=None):
    """Um passo da rotina de mercado: conexao com a corretora, agenda e alertas tecnicos."""
    now = time.time() if now is None else now
    src = radar_source()
    RADAR["src"], RADAR["last_market"] = src, int(now)
    usable = True
    if src == "mt5":
        if MT5.connected:
            try:
                MT5.quote()               # amostra o tick: mantem em dia a idade do ultimo preco
            except RuntimeError:
                pass
        health = mt5_health(now)
        RADAR["phase"] = health["phase"]
        ALERTS.check_connection(health, MT5.state())
        usable = health["usable"]         # sem precos confiaveis, toda analise em tempo real fica suspensa
    else:
        RADAR["phase"] = None
    if now >= st["next_events"]:
        st["next_events"] = now + 30
        ALERTS.check_events(calendar_events())
    if usable and market_open(now) and now >= st["next_tech"]:
        st["next_tech"] = now + (TECH_EVERY if src == "mt5" else 60)
        radar_technical(src, now)
    if src == "mt5" and usable and MT5.connected and HIST["enabled"]:
        history_tick(now)


def history_scan(now):
    """Procura marcacoes novas nas barras que acabaram de fechar (M1 a H4) e grava no historico.

    Na primeira passada de cada periodo so anota o que ja existia: o historico guarda o que a IA identifica
    a partir de agora, nunca reconstroi o passado.
    """
    q = MT5.last_quote or {}
    if not q.get("bid"):
        return
    quote = {"bid": q["bid"], "ask": q.get("ask"), "symbol": MT5.symbol}
    snap, macro, events = news_snapshot(), MACRO.snapshot(), calendar_events()
    mtf = None
    for tf in HIST_TFS:
        used, raw, bars, basis, warnings, feed = prepare({"src": "mt5", "tf": tf, "spot": True})
        if used != "mt5" or feed.get("stale"):
            continue
        closed = closed_count(bars, tf, now, "mt5")
        if closed < 60:
            continue
        last_t = bars[closed - 1][0]
        prev = HIST["last"].get(tf)
        if prev is not None and last_t <= prev:
            continue                                   # nenhuma barra nova fechou neste periodo
        an, view, cl = analyze_bars(bars, tf, now, used, reference_bars(tf, used, basis))
        if not an:
            continue
        if mtf is None:
            mtf = mtf_trends("mt5")
        sc = scenario.build(an, mtf, snap, macro, events, now=now, market_open=True, feed_delay=feed.get("delay_s"))
        if tf == "15m":
            HIST["ctx15"] = (an, view[:cl], sc)
        if prev is None:
            HIST["last"][tf] = last_t
            HIST["seen_scen"][tf] = historico.scenario_keys(an, tf, sc)
            continue
        since = max(prev, last_t - HIST_MAX_LAG_BARS * TIMEFRAMES[tf][2])
        busy = historico.busy_sides(HISTORY.undecided_records())
        for rec in historico.collect(an, view, cl, tf, now, quote, since, last_t, sc, mtf, snap, events,
                                     HIST["seen_scen"].get(tf), busy):
            if HISTORY.add(rec):
                HIST["new"] += 1
        HIST["last"][tf] = last_t
    if not snap.get("ready"):
        return
    cands = historico.news_candidates(snap, now, max_age=newsmod.FRESH)
    if HIST["news_seen"] is None:
        HIST["news_seen"] = {it["id"] for it in cands}
        return
    fresh = [it for it in cands if it["id"] not in HIST["news_seen"]]
    if not fresh:
        return
    b15, b5 = load_bars("15m", "mt5"), load_bars("5m", "mt5")
    atrs = [a for a in structure.atr_list(b15) if a]
    if not atrs:
        return
    an15, view15, sc15 = HIST["ctx15"] or (None, b15, None)
    for it in fresh:
        HIST["news_seen"].add(it["id"])
        d = "alta" if it["impact"] == "positivo" else "baixa"
        ctx = historico.market_context(now, "15m", d, an15, view15, None, snap, events)
        if HISTORY.add(historico.news_record(it, now, quote, atrs[-1], b5[-60:], sc15, ctx)):
            HIST["new"] += 1


def history_evaluate(now):
    """Avalia as marcacoes em aberto com as barras reais do MT5 (nunca com a propria previsao)."""
    pending = HISTORY.open_records()
    avisos = getattr(ALERTS, "arquivo", None)
    if not pending and not (avisos and avisos.open_records()):
        return
    m1, m5 = load_bars("1m", "mt5"), load_bars("5m", "mt5")
    events = calendar_events()
    cache = {}

    def tf_bars(tf):
        if tf not in cache:
            cache[tf] = load_bars(tf, "mt5")
        return cache[tf]

    for rec in pending:
        bars, step = historico.evaluation_bars(rec, m1, m5)
        tfb = tf_bars(rec["tf"]) if rec["kind"] == "armadilha" else None
        out = historico.evaluate(rec, bars, tfb, now, events, step)
        if out["final"]:
            out["path"] = historico.path_bars(rec, tf_bars(rec["snapshot"]["tf"]), now)
        HISTORY.set_outcome(out)
    if avisos:
        ALERTS.avalia(now, m1, m5, tf_bars, events)


def history_tick(now=None):
    """Um passo do historico: marcacoes novas a cada 10 s (so com o mercado aberto) e avaliacao a cada minuto."""
    now = time.time() if now is None else now
    try:
        if market_open(now) and now >= HIST["next_scan"]:
            HIST["next_scan"] = now + 10
            history_scan(now)
            HIST["last_scan"] = int(now)
        if now >= HIST["next_eval"]:
            HIST["next_eval"] = now + 60
            history_evaluate(now)
            HIST["last_eval"] = int(now)
        HIST["error"] = None
    except RuntimeError as e:          # MT5 caiu no meio: tenta de novo no proximo passo
        HIST["error"] = str(e)[:160]
    except Exception as e:  # noqa: BLE001 - o historico nunca derruba a rotina de mercado
        note_error("histórico", e)
        HIST["error"] = e.__class__.__name__


def history_filters(qs):
    """Filtros da pagina do historico (datas no relogio deste computador)."""
    def g(k):
        return (qs.get(k) or [""])[0].strip()
    f = {}
    for k in ("tipo", "tf", "direcao", "resultado", "sessao", "volatilidade", "noticias", "alinhamento", "texto"):
        if g(k):
            f[k] = g(k)
    for k, end in (("de", False), ("ate", True)):
        if g(k):
            try:
                day = datetime.strptime(g(k), "%Y-%m-%d")
            except ValueError:
                raise RuntimeError("data inválida: %s (use AAAA-MM-DD)" % g(k))
            f[k] = day.timestamp() + (86399.999 if end else 0)
    if g("conf_min"):
        try:
            f["conf_min"] = int(g("conf_min"))
        except ValueError:
            raise RuntimeError("grau de confiança inválido: %s" % g("conf_min"))
    return f


def history_rows(qs):
    f = history_filters(qs)
    rows = [(r, o) for r, o in HISTORY.rows() if historico.matches(r, o, f)]
    rows.sort(key=lambda x: -x[0]["identified_at"])
    return rows


def api_history(qs):
    rows = history_rows(qs)
    try:
        offset = max(0, int((qs.get("offset") or ["0"])[0]))
        limit = min(500, max(1, int((qs.get("limit") or ["100"])[0])))
    except ValueError:
        offset, limit = 0, 100
    return {
        "integrity": HISTORY.integrity(),
        "status": {"enabled": HIST["enabled"], "connected": MT5.connected, "symbol": MT5.symbol, "tfs": list(HIST_TFS),
                   "last_scan": HIST["last_scan"], "last_eval": HIST["last_eval"], "error": HIST["error"],
                   "new_this_session": HIST["new"], "phase": mt5_health()["phase"]},
        "criteria": {"version": historico.CRITERIA_VERSION, "log": historico.CRITERIA_LOG, "params": historico.CRITERIA},
        "stats": historico.stats(rows), "suggestions": historico.suggestions(rows),
        "total": len(rows), "offset": offset,
        "rows": [historico.row_summary(r, o) for r, o in rows[offset:offset + limit]],
    }


def api_history_item(qs):
    rid = (qs.get("id") or [""])[0]
    item = HISTORY.get(rid)
    if not item:
        raise RuntimeError("registro não encontrado: %s" % rid)
    rec, out = item["record"], item["outcome"] or {}
    item["after"], item["after_source"] = None, None
    if out.get("final") and out.get("path"):
        item["after"], item["after_source"] = out["path"], "gravado com o desfecho"
    elif MT5.connected:
        try:
            tfb = load_bars(rec["snapshot"]["tf"], "mt5")
            item["after"] = historico.path_bars(rec, tfb, time.time())
            item["after_source"] = "MetaTrader 5, agora"
        except RuntimeError:
            pass
    item["kind_label"] = historico.KIND_LABEL.get(rec["kind"], rec["kind"])
    return item


def mark_stats():
    """Resultados do historico por tipo e por (tipo, periodo): a base do grau de confianca das marcacoes."""
    def calc():
        groups = {}
        for rec, out in HISTORY.rows():
            for key in (rec["kind"], (rec["kind"], rec["tf"])):
                groups.setdefault(key, []).append((rec, out))
        return {key: historico.tally(rows) for key, rows in groups.items()}
    return cached(("mark_stats",), 60, calc) if HIST["enabled"] else {}


LEITURA = leitura.Leitura(sys.modules[__name__], enabled=CONFIG.get("mt5_leitura", True) is not False)


# ------------------------------------------------------------------ CANCIAN Voice Assistant

def pasta_mt5():
    """Pasta de dados do terminal conectado (None: sem MetaTrader 5, ou com a entrega ao grafico desligada)."""
    return (MT5.terminal or {}).get("data_path") if MT5.connected and LEITURA.enabled else None


def precos_usaveis():
    """Ha precos atuais para falar de um cenario?"""
    now = time.time()
    return market_open(now) and (radar_source() != "mt5" or mt5_health(now)["usable"])


def vigia_analise():
    """O que a analise esta fazendo agora, medido pela ultima leitura entregue ao nucleo (nao por o programa estar aberto)."""
    now, src = time.time(), radar_source()
    ultima = RADAR.get("last_tech")
    ha = None if ultima is None else max(0, int(now - ultima))
    if not RADAR["enabled"]:
        return {"estado": "parada", "texto": "A análise em segundo plano está desligada", "ha_s": ha}
    if not market_open(now):
        return {"estado": "fechado", "texto": "Mercado fechado: a análise volta na abertura", "ha_s": ha}
    if src == "mt5":
        h = mt5_health(now)
        if not h["usable"]:
            return {"estado": "sem_precos", "texto": h["text"], "ha_s": ha}
    nomes = ", ".join(historico.TF_LABEL[tf] for tf in ALERT_TFS[src])
    if ha is None:
        return {"estado": "iniciando", "texto": "Fazendo a primeira leitura (%s)" % nomes, "ha_s": None}
    if ha > (60 if src == "mt5" else 240):
        return {"estado": "parada", "texto": "A última leitura foi há %d s" % ha, "ha_s": ha}
    return {"estado": "analisando", "texto": "Analisando %s" % nomes, "ha_s": ha}


ALERTS.cotacao = lambda: MT5.last_quote if radar_source() == "mt5" and MT5.connected else None
VOZ = voz.Voz(ROOT, erro=note_error)
AVISOS_MT5 = mt5bridge.Avisos(pasta_mt5)
ASSISTENTE = assistente.Assistente(ALERTS, VOZ, voz.AltoFalante(VOZ.pasta), AVISOS_MT5, usavel=precos_usaveis, vigia=vigia_analise,
                                   erro=note_error)


def publica_avisos(now):
    """Leva ao MetaTrader 5 o estado do assistente e os ultimos avisos (texto; o som so quando e ele que fala)."""
    if not (pasta_mt5() and LEITURA.installed):
        return
    e = ASSISTENTE.estado()
    an, mudo = e["analise"], e["estado"] != "ativo"
    textos = {"pausado": "Som e voz desligados no painel", "silenciado": "Modo Silencioso: a análise continua"}
    tom = "aviso" if mudo else {"analisando": "ok", "fechado": "aviso", "iniciando": "aviso"}.get(an["estado"], "falha")
    quem = "" if mudo else next((s["nome"] for s in e["saidas"] if s["id"] == e["fala_por"]), "Ninguém: sem saída de som")
    importantes = [a for a in ALERTS.since(0, 60)[0] if a.get("prioridade") in ("media", "alta", "critica")]
    AVISOS_MT5.grava(now, (e["estado"], textos.get(e["estado"], an["texto"]), tom, quem), importantes, MT5.offset_s or 0,
                     e["config"]["interfaces"]["mt5"]["avisos"])


def avisos_loop():
    """Escreve os avisos para o MetaTrader 5 a cada 2 segundos e leva a imagem da marca uma vez para cada terminal."""
    levada = None
    while True:
        try:
            pasta = pasta_mt5()
            if pasta and pasta != levada and LEITURA.installed:
                levada = pasta                              # uma tentativa por terminal: sem a imagem, o indicador escreve o nome
                mt5bridge.leva_marca(pasta, os.path.join(STATIC, "marca", "mt5"))
        except Exception as e:  # noqa: BLE001 - a imagem nunca pode calar os avisos
            note_error("imagem da marca no MetaTrader 5", e)
        try:
            publica_avisos(time.time())
        except Exception as e:  # noqa: BLE001 - a rotina nunca pode morrer
            note_error("avisos no MetaTrader 5", e)
        time.sleep(2)


def api_assistente(qs):
    return {"estado": ASSISTENTE.estado(), "opcoes": ASSISTENTE.opcoes()}


def api_assistente_situacao(body):
    """Botao "Ouvir a situacao agora": le o cenario do periodo pedido na leitura mais recente."""
    tf = body.get("tf") if body.get("tf") in ("5m", "15m", "1h") else "15m"
    r, sc = LEITURA.rows.get(tf), None
    if precos_usaveis() or not market_open(time.time()):
        sc = r["sc"] if r else None
    return {"ok": True, "msg": ASSISTENTE.situacao(sc, tf, sc is not None, body.get("aparelho"))}


def api_assistente_voz(body):
    """Baixa outra voz neural (63 MB) quando o usuario pede. O ambiente da voz precisa ja estar instalado."""
    nome = body.get("voz")
    if nome not in voz.VOZES:
        raise RuntimeError("voz desconhecida")
    if not VOZ.neural.python():
        raise RuntimeError("A voz neural ainda não está instalada: feche o Gold TFM e dê dois cliques em INSTALAR_VOZ.bat.")
    instalar_voz.modelo(nome, ROOT)
    return {"ok": True, "vozes": VOZ.lista()}


def alertas_guardados(qs):
    """Avisos do historico permanente que passam nos filtros, do mais novo para o mais antigo. -> [linha com o resultado]."""
    def g(k):
        return (qs.get(k) or [""])[0].strip()
    linhas = ALERTS.arquivo.rows() if getattr(ALERTS, "arquivo", None) else []
    desde = 0
    if g("dias"):
        try:
            desde = time.time() - 86400 * max(1, int(g("dias")))
        except ValueError:
            pass
    out = []
    for rec, res in reversed(linhas):
        a = rec["alerta"]
        if a["time"] < desde or (g("tipo") and a["tipo"] != g("tipo")) or (g("tf") and a["tf"] != g("tf")) or \
                (g("prioridade") and a["prioridade"] != g("prioridade")):
            continue
        out.append(dict(a, preco=rec.get("price"), resultado=None if not res else {
            "status": res.get("status"), "decidido": historico.is_decided(res), "final": bool(res.get("final")), "motivo": res.get("reason"),
            "janelas": res.get("windows"), "a_favor": res.get("mfe"), "contra": res.get("mae")}))
    return out


def api_alertas_historico(qs):
    """Historico permanente dos avisos: fundamentacao, condicoes e o que o preco fez depois."""
    out = alertas_guardados(qs)
    try:
        pulo, limite = max(0, int((qs.get("offset") or ["0"])[0])), min(300, max(1, int((qs.get("limit") or ["60"])[0])))
    except ValueError:
        pulo, limite = 0, 60
    return {"total": len(out), "linhas": out[pulo:pulo + limite], "resultados": ALERTS.resultados(), "minimo": nucleo.MIN_AMOSTRA,
            "integridade": ALERTS.arquivo.integrity() if getattr(ALERTS, "arquivo", None) else None}


def alertas_csv(qs):
    """O mesmo historico em planilha (separador ; e virgula decimal, como o Excel em portugues espera)."""
    def n(v):
        return "" if v is None else ("%.2f" % v).replace(".", ",")
    cab = ["Número", "Data e hora", "Ativo", "Período", "Tipo", "Prioridade", "Direção", "Título", "Fundamentação", "Critérios a favor",
           "Condição de confirmação", "Condição de invalidação", "Alvo", "Preço (bid)", "Resultado", "Resultado final",
           "O que aconteceu depois", "Variação em 60 min"]
    linhas = [cab]
    for a in alertas_guardados(qs):
        r, c = a["resultado"] or {}, a.get("criterios") or {}
        linhas.append([a["id"], datetime.fromtimestamp(a["time"]).strftime("%d/%m/%Y %H:%M:%S"), a["ativo"],
                       historico.TF_LABEL.get(a["tf"], a["tf"] or ""), nucleo.TIPOS.get(a["tipo"], a["tipo"]), a["prioridade"],
                       "comprador" if a["dir"] > 0 else "vendedor" if a["dir"] < 0 else "neutro", a["title"],
                       " | ".join(a.get("fundamentos") or []), "%d de %d" % (c["pontos"], c["max"]) if c else "",
                       (a.get("confirma") or {}).get("texto") or "", (a.get("invalida") or {}).get("texto") or "",
                       n((a.get("alvo") or {}).get("preco")), n((a.get("preco") or {}).get("bid")), r.get("status") or "",
                       "sim" if r.get("final") else "não", r.get("motivo") or "",
                       n(((r.get("janelas") or {}).get("60") or {}).get("move"))])
    fora = io.StringIO()
    csv.writer(fora, delimiter=";", lineterminator="\r\n").writerows([[historico.csv_seguro(x) for x in linha] for linha in linhas])
    return "\ufeff" + fora.getvalue()


def api_saude(qs):
    """As 14 verificacoes e o estado geral. ?agora=1 mede de novo neste instante."""
    now = time.time()
    if qs.get("agora", ["0"])[0] == "1" or LEITURA.items is None:
        LEITURA.check(now)
    return {"resumo": LEITURA.summary(now), "itens": LEITURA.items, "erros": errors()[-10:], "agora": int(now),
            "leituras": {tf: {"hora": int(r["time"]), "ms": round(r["ms"] or 0), "marcacoes": len(r["marks"])} for tf, r in LEITURA.rows.items()},
            "graficos": LEITURA.returns, "mt5_leitura": LEITURA.enabled, "indicador_instalado": LEITURA.installed}


def api_saude_pagina(body):
    """Resultado do teste que a pagina aberta faz em si mesma (a explicacao aparece ao passar o mouse?)."""
    LEITURA.page = {"time": time.time(), "hover": body.get("hover") is True, "marks": int(body.get("marks") or 0),
                    "draw_ms": float(body.get("draw_ms") or 0.0)}
    return {"ok": True}


def api_mt5_install():
    """Copia o script e os indicadores para a pasta do MetaTrader 5 (so quando o usuario pede)."""
    if not MT5.connected:
        raise RuntimeError("Abra o MetaTrader 5 e espere o painel conectar: é o terminal que informa a pasta dele.")
    term = MT5.terminal or {}
    rep = mt5bridge.install(term.get("data_path"), os.path.join(ROOT, "mt5"), term.get("path"))
    return {"text": mt5bridge.report_text(rep), "report": rep}


def api_diagnostic():
    """Diagnostico da integracao, usando a mesma conexao do painel (somente leitura)."""
    ref = SPOT.latest(max_age=120)
    text, good = diagnostico.run(feed=MT5, spot_price=ref[1] if ref else None, connect=False)
    return {"text": text, "ok": good}


def market_loop():
    """Rotina de mercado: roda a cada 2 segundos, independente da rotina de noticias."""
    st = {"next_tech": 0.0, "next_events": 0.0}
    while True:
        try:
            market_tick(st)
            RADAR["tech_error"] = None
        except RuntimeError as e:
            RADAR["tech_error"] = str(e)[:160]
        except Exception as e:  # noqa: BLE001 - a rotina nunca pode morrer
            note_error("rotina de mercado", e)
            RADAR["tech_error"] = e.__class__.__name__
        time.sleep(2)


def news_loop():
    """Rotina de noticias: a cada 5 minutos, com o grafico aberto ou nao."""
    nxt = 0.0
    while True:
        now = time.time()
        if now >= nxt:
            nxt = now + newsmod.PERIOD if now - nxt > newsmod.PERIOD else nxt + newsmod.PERIOD
            try:
                radar_news()
                RADAR["news_error"], RADAR["last_news"] = None, int(time.time())
            except Exception as e:  # noqa: BLE001 - o monitor nunca pode morrer
                note_error("monitor de notícias", e)
                RADAR["news_error"] = e.__class__.__name__
        time.sleep(1)


def start_history():
    """Abre o historico das marcacoes (pasta historico_ia) e liga o registro na rotina de mercado."""
    if CONFIG.get("history_enabled") is False or os.environ.get("GOLD_TFM_HISTORY") == "0":
        return
    HISTORY.attach(os.path.join(ROOT, "historico_ia"))
    ALERTS.abre_arquivo(os.path.join(ROOT, "historico_ia", "alertas"))
    HIST["enabled"] = True
    info = HISTORY.integrity()
    if not info["ok"]:
        print("ATENÇÃO: o histórico das marcações foi alterado fora do programa: %s" % "; ".join(info["problems"][:3]))


JANELA = []                # programa.py: funcao que traz a janela do programa para a frente


def start_radar():
    RADAR["enabled"], RADAR["started"] = True, int(time.time())
    ALERTS.attach(os.path.join(ROOT, "historico_alertas.json"))      # historicos sobrevivem ao reinicio
    NEWS.attach(os.path.join(ROOT, "historico_noticias.json"))
    start_history()
    ASSISTENTE.abre(os.path.join(ROOT, "assistente.json"), os.path.join(ROOT, "historico_ia", "alertas", "comunicacoes.jsonl"))
    ASSISTENTE.liga()
    threading.Thread(target=avisos_loop, name="avisos-mt5", daemon=True).start()
    threading.Thread(target=market_loop, name="rotina-mercado", daemon=True).start()
    threading.Thread(target=news_loop, name="rotina-noticias", daemon=True).start()
    LEITURA.start()


def radar_state():
    src = RADAR.get("src") or radar_source()
    return dict(RADAR, period_s=newsmod.PERIOD, alert_tfs=list(ALERT_TFS[src]), now=int(time.time()))


def external_check(mid, now):
    """Compara o preco da corretora com uma referencia externa (gold-api.com).

    Serve so para validar: a referencia nunca substitui nem corrige o preco do MetaTrader 5.
    """
    if mid is None or not market_open(now):
        return None
    SPOT.touch()                          # liga a coleta em segundo plano; nao bloqueia
    ref = SPOT.latest(max_age=120)
    if ref is None:
        return {"state": "aguardando", "text": "Referência externa ainda sem cotação."}
    diff = mid - ref[1]
    limit = max(3.0, 0.0012 * mid)        # ~US$ 5 com o ouro a 4.000: spreads e atrasos normais ficam abaixo
    ok = abs(diff) <= limit
    return {"state": "ok" if ok else "atencao", "ref": round(ref[1], 2), "ref_time": int(ref[0]),
            "diff": round(diff, 2), "limit": round(limit, 2),
            "text": ("Preço da corretora confere com a referência externa (diferença de %s)."
                     if ok else "Preço da corretora difere %s da referência externa: confira se o símbolo é o ouro "
                                "à vista em dólar e se o terminal está conectado.") % ("%+.2f" % diff).replace(".", ",")}


def future_times(last_t, n, tf, src="yahoo"):
    """Horarios das proximas n barras, pulando pausa diaria e fim de semana."""
    out = []
    if src == "mt5" and tf == "4h":       # blocos de 4 h no relogio da corretora
        t, guard = last_t, 0
        while len(out) < n and guard < 100000:
            guard += 1
            t += 14400
            if any(market_open(t + k * 3600) for k in range(4)):
                out.append(t)
        return out
    if tf == "1d":
        d = datetime.fromtimestamp(last_t, timezone.utc)
        while len(out) < n:
            d += timedelta(days=1)
            if d.weekday() < 5:
                out.append(int(d.timestamp()))
        return out
    base = INTRADAY_STEP[tf]
    t = last_t - last_t % base
    last_block = None
    if tf == "4h":
        et = datetime.fromtimestamp(last_t, ET)
        last_block = (trading_day(last_t), ((et.hour + 6) % 24) // 4)
    guard = 0
    while len(out) < n and guard < 100000:
        guard += 1
        t += base
        if not market_open(t):
            continue
        if tf == "4h":
            et = datetime.fromtimestamp(t, ET)
            block = (trading_day(t), ((et.hour + 6) % 24) // 4)
            if block == last_block:
                continue
            last_block = block
        out.append(t)
    return out


# ------------------------------------------------------- indicadores e plano

def atr_series(bars, n=14):
    """O mesmo ATR do motor de estrutura (igual ao do MetaTrader 5), como vetor numpy com nan no inicio."""
    return np.array([np.nan if a is None else a for a in structure.atr_list(bars, n)], dtype=float)


def band_zone(price, q_end, toward_long):
    """Onde um preco cai na distribuicao prevista para o fim do horizonte.

    -> 'nucleo' (dentro da faixa de 40%), 'faixa' (dentro da de 80%) ou 'fora'.
    """
    below = float(np.interp(price, q_end, QLEVELS, left=0.0, right=1.0))
    tail = 1.0 - below if toward_long else below      # fracao da previsao alem desse preco
    if tail >= 0.3:
        return "nucleo"
    return "faixa" if tail >= 0.1 else "fora"


def make_plan(last, atr, q, k, sm, rr=1.5, side="auto"):
    """Plano simples e testavel, sem escolher pontos a dedo na previsao.

    Direcao: para onde a mediana aponta no fim do horizonte (ou a escolhida em `side`).
    Entrada: agora, a mercado. Stop: sm x ATR. Alvo: rr x o risco.
    Saida por tempo: fim do horizonte, se nem stop nem alvo forem tocados.
    k = movimento previsto minimo (em multiplos de ATR) para a direcao do modelo
        ser tratada como sinal; abaixo disso o plano sai marcado como nao operavel.
    """
    if atr is None or not atr > 0 or len(q) == 0:      # NaN tambem cai aqui
        return None
    drift = float(q[-1, 4]) - last
    model_dir = "long" if drift > 0 else ("short" if drift < 0 else None)
    manual = side in ("long", "short")
    d = side if manual else model_dir
    if d is None:
        return None
    long = d == "long"
    sgn = 1.0 if long else -1.0
    risk = sm * atr
    target, stop = last + sgn * rr * risk, last - sgn * risk
    g = abs(drift) / atr
    return {
        "dir": d, "model_dir": model_dir, "manual": manual,
        "agrees": None if not manual or model_dir is None else model_dir == d,
        "entry_idx": 0, "exit_idx": int(len(q)),
        "entry": round(float(last), 2), "target": round(float(target), 2), "stop": round(float(stop), 2),
        "risk": round(float(risk), 2), "reward": round(float(rr * risk), 2), "rr": round(float(rr), 2),
        "drift": round(drift, 2), "drift_atr": round(float(g), 3),
        "tradable": bool(manual or g >= k),
        "target_zone": band_zone(target, q[-1], long),
        "stop_zone": band_zone(stop, q[-1], not long),
    }


def simulate(plan, fut, spread=0.0):
    """Resultado do plano nas barras reais seguintes. fut[m-1] = barra m depois da entrada.

    Entrada a mercado no fechamento da barra de origem. O custo do spread e descontado.
    Se uma barra abre alem do stop ou do alvo, a saida e no preco de abertura.
    Se a mesma barra toca stop E alvo, a ordem real e desconhecida: usa-se o valor
    esperado (probabilidade de cada um proporcional a distancia a partir da abertura),
    que nao favorece nem prejudica o resultado.
    -> (R liquido, motivo, indice da barra de saida, preco de saida ou None)
       motivos: 'alvo', 'stop', 'tempo', 'ambos'
    """
    long = plan["dir"] == "long"
    sgn = 1.0 if long else -1.0
    entry, stop, target, risk = plan["entry"], plan["stop"], plan["target"], plan["risk"]
    cost = spread / risk
    rt = abs(target - entry) / risk
    j = min(plan["exit_idx"], len(fut))
    for m in range(1, j + 1):
        o, h, l = fut[m - 1][1], fut[m - 1][2], fut[m - 1][3]
        if (o <= stop) if long else (o >= stop):
            return sgn * (o - entry) / risk - cost, "stop", m, o
        if (o >= target) if long else (o <= target):
            return sgn * (o - entry) / risk - cost, "alvo", m, o
        hit_s = (l <= stop) if long else (h >= stop)
        hit_t = (h >= target) if long else (l <= target)
        if hit_s and hit_t:
            p = abs(o - stop) / abs(target - stop)
            return p * rt - (1.0 - p) - cost, "ambos", m, None
        if hit_s:
            return -1.0 - cost, "stop", m, stop
        if hit_t:
            return rt - cost, "alvo", m, target
    c = fut[j - 1][4]
    return sgn * (c - entry) / risk - cost, "tempo", j, c


# ---------------------------------------------------------------- endpoints

def params(qs):
    def num(name, default, lo, hi, cast=float):
        try:
            return max(lo, min(hi, cast(qs.get(name, [default])[0])))
        except (TypeError, ValueError):
            return default
    tf = qs.get("tf", ["15m"])[0]
    src = qs.get("src", ["mt5"])[0]
    side = qs.get("side", ["auto"])[0]
    return {
        "src": src if src in SOURCES else "mt5",
        "tf": tf if tf in TIMEFRAMES else "15m",
        "h": num("h", 24, 4, MAX_HORIZON - 1, int),          # 1 passo fica para o candle em formacao
        "k": num("k", 0.25, 0.0, 5.0),          # movimento previsto minimo, em ATR
        "sm": num("sm", 1.0, 0.3, 10.0),        # stop, em ATR
        "rr": num("rr", 1.5, 0.5, 5.0),         # alvo, em multiplos do risco
        "sp": num("sp", 0.35, 0.0, 5.0),        # spread, em dolares
        "side": side if side in ("auto", "long", "short") else "auto",
        "spot": qs.get("spot", ["1"])[0] != "0",
    }


def mt5_health(now=None):
    now = time.time() if now is None else now
    return MT5.health(now, market_open(now))


def resolve_source(want):
    """'mt5' e a corretora e nada a substitui; 'yahoo' so quando escolhido de proposito."""
    if want == "yahoo":
        return "yahoo"
    if MT5.connected:
        return "mt5"
    if want == "auto":
        return "yahoo"
    extra = {"suspended": True, "mt5": MT5.state(), "health": mt5_health()}
    if MT5.available is False:
        raise SourceDown("Integração com o MetaTrader 5 indisponível: %s. No Windows, rode o INSTALAR.bat "
                         "de novo para instalá-la." % MT5.status, extra)
    if extra["health"]["phase"] == "conectando":
        raise SourceDown("Procurando o MetaTrader 5 neste computador. Leva poucos segundos.", extra)
    raise SourceDown("MetaTrader 5 não conectado: %s. Com o MetaTrader 5 aberto e logado, o painel conecta "
                     "sozinho em até %d segundos. Nenhuma outra fonte substitui os preços da corretora."
                     % (MT5.status, MT5.RETRY_S), extra)


def source_info(src, basis):
    if src == "mt5":
        st = MT5.state()
        broker = st["company"] or st["server"] or "corretora"
        return {"id": "mt5", "symbol": st["symbol"], "broker": broker, "demo": st["demo"],
                "label": "%s · %s (MetaTrader 5%s)" % (st["symbol"], broker, ", conta demo" if st["demo"] else "")}
    label = "XAUUSD (spot aprox. = GC - basis)" if basis is not None else "GC=F (futuro COMEX)"
    return {"id": "yahoo", "symbol": "GC=F", "broker": "Yahoo Finance", "demo": None, "label": label}


def prepare(p, live=True):
    """-> (fonte, barras cruas, barras exibidas, basis, avisos, feed).

    Com o Yahoo, o modelo sempre roda nos precos crus do futuro (cache estavel) e o
    basis so desloca o que e exibido; a previsao e invariante a esse deslocamento.
    O feed do Yahoo tem ~10 min de atraso: com live=True o candle em formacao e
    completado com o spot ao vivo (ver spotfeed.py).
    Com o MetaTrader 5 os precos ja sao os spot da corretora (basis = 0).
    feed = {"delay_s": idade do ultimo preco, "live": ..., "basis_source": ...}
    """
    src = resolve_source(p["src"])
    now = time.time()
    warnings, basis = [], None
    feed = {"delay_s": None, "live": False, "basis_source": None}
    raw = None
    if src == "mt5":
        try:
            raw = load_bars(p["tf"], src)
            if len(raw) < 300:
                raise RuntimeError("só %d barras disponíveis" % len(raw))
        except RuntimeError as e:
            if p["src"] != "auto":        # a corretora e a fonte: nada a substitui
                raise SourceDown("O MetaTrader 5 não entregou os candles de %s (%s)." % (p["tf"], e),
                                 {"suspended": True, "mt5": MT5.state(), "health": mt5_health(now)})
            warnings.append("O MetaTrader 5 não entregou os candles (%s): usando o Yahoo por enquanto." % e)
            src, raw = "yahoo", None
    if src == "mt5":
        st = MT5.state()
        if st.get("server_connected") is False:
            warnings.append("O MetaTrader 5 está sem conexão com o servidor da corretora: "
                            "os preços podem estar parados.")
        if str(st.get("offset_source") or "").startswith("desconhecido"):
            warnings.append("Não consegui detectar o fuso do servidor do MetaTrader 5; os horários podem "
                            "estar deslocados. Defina mt5_utc_offset_hours em config.json.")
        health = mt5_health(now)
        feed.update({"phase": health["phase"], "text": health["text"], "stale": not health["usable"]})
        if st.get("last_tick_utc"):
            feed["delay_s"] = max(0, int(now - st["last_tick_utc"]))
            feed["live"] = health["live"]
        if not health["usable"]:
            warnings.append(health["text"] + " A análise em tempo real está suspensa: os candles mostrados "
                            "são os últimos recebidos.")
    else:
        raw, meta = yahoo_bars(p["tf"])
        fut_price, fut_time = float(meta["price"]), float(meta["time"])
        feed["delay_s"] = max(0, int(now - fut_time))
        SPOT.touch()
        SPOT.ensure()
        BASIS.observe(fut_price, fut_time)
        est, feed["basis_source"] = BASIS.value(fut_price)
        if est is not None and live and market_open(now):
            used = overlay_spot(raw, p["tf"], fut_time, est, SPOT.since(fut_time))
            if used is not None:
                feed["delay_s"], feed["live"] = max(0, int(now - used)), now - used <= 120
        if p["spot"]:
            basis = est
            if basis is None:
                warnings.append("Preço spot indisponível agora: mostrando o futuro GC sem ajuste.")
    if len(raw) < 300:
        raise RuntimeError("poucos dados (%s) para %s: %d barras" % (
            "MetaTrader 5" if src == "mt5" else "Yahoo", p["tf"], len(raw)))
    bars = shift_bars(raw, basis or 0.0)
    return src, raw, bars, basis, warnings, feed


ESPERA_MODELO = 0.7        # segundos que a tela espera pela previsao; passou disso, os precos e a analise saem sem ela
ESPERA_TROCA = 2.0         # na troca de candle ja havia uma previsao na tela: espera um pouco mais, para ela nao piscar


def previsao(src, symbol, tf, closes, steps, marca):
    """-> (quantis, erro). Sem os dois, o modelo ainda esta calculando e a previsao sai num dos proximos pedidos."""
    key, falha = ("fc", src, symbol, tf, steps), ("fc-falha",)
    achou, q = em_cache(key, 3600, marca)
    if achou:
        return q, None

    def conta():
        try:
            return cached(key, 3600, lambda: MODEL.forecast([closes], steps, ao_vivo=True)[0], marca)
        except Exception as e:
            guarda(falha, 60, "a previsão falhou (%s)" % e.__class__.__name__)       # um minuto sem tentar de novo
            raise

    if not em_cache(falha, 60)[0]:
        with _cache_lock:
            havia = key in _cache
        terminou, q = CONTAS.faz("previsão do modelo", key + (marca,), conta, ESPERA_TROCA if havia else ESPERA_MODELO)
        if terminou and q is not None:
            return q, None
    return None, em_cache(falha, 60)[1]


def api_data(p):
    src, raw, bars, basis, warnings, feed = prepare(p)
    atr = atr_series(bars)
    last, last_atr = bars[-1][4], float(atr[-1])
    info = source_info(src, basis)
    out = {
        "tf": p["tf"], "horizon": p["h"],
        "params": {"k": p["k"], "sm": p["sm"], "rr": p["rr"], "sp": p["sp"], "side": p["side"]},
        "source": info, "mt5": MT5.state(), "feed": feed, "refresh_s": 5 if src == "mt5" else 20,
        "instrument": info["label"],
        "basis": None if basis is None else round(basis, 2),
        "last": round(last, 2), "atr": round(last_atr, 2),
        "prev_close": round(bars[-2][4], 2),
        "market_open": market_open(time.time()),
        "candles": [{"time": b[0], "open": round(b[1], 2), "high": round(b[2], 2), "low": round(b[3], 2),
                     "close": round(b[4], 2), "volume": round(b[5]) if len(b) > 5 else 0} for b in bars[-1500:]],
        "model": {"id": MODEL_ID, "ready": MODEL.ready.is_set(), "error": MODEL.error,
                  "context": min(MAX_CONTEXT, len(bars))},
        "forecast": None, "plan": None, "warnings": warnings,
    }
    # niveis do dia anterior (a partir do H1)
    try:
        h1 = shift_bars(load_bars("1h", src), basis or 0.0)
        days = {}
        for b in h1:
            days.setdefault(trading_day(b[0]), []).append(b)
        keys = sorted(days)
        if len(keys) >= 2:
            pd = days[keys[-2]]
            out["levels"] = {"PDH": round(max(b[2] for b in pd), 2), "PDL": round(min(b[3] for b in pd), 2),
                             "PDC": round(pd[-1][4], 2)}
    except Exception:  # noqa: BLE001
        pass
    now = time.time()
    RADAR["choice"] = "yahoo" if p["src"] == "yahoo" else "mt5"      # a rotina de mercado segue a fonte do painel
    out["roles"] = TF_ROLES
    try:
        today = days[keys[-1]]
        out["day"] = {"open": round(today[0][1], 2), "high": round(max(b[2] for b in today), 2),
                      "low": round(min(b[3] for b in today), 2)}
    except Exception:  # noqa: BLE001
        pass
    if src == "mt5":
        try:
            q = MT5.quote()
            out["quote"] = {"bid": q["bid"], "ask": q["ask"], "spread": q["spread"], "mid": q["mid"],
                            "time": q["time_utc"]}
            out["validation"] = external_check(q["mid"], now)
        except RuntimeError:
            out["quote"] = None
        out["ticks"] = cached(("tick_stats", MT5.symbol), 20, lambda: MT5.tick_stats(300))
    an, view, closed = analyze_bars(bars, p["tf"], now, src, reference_bars(p["tf"], src, basis))
    out["analysis"] = an
    out["mtf"] = mtf_trends(src, p["tf"])
    issue = feed.get("text") if feed.get("stale") else None

    def layer(sc):
        """Camada visual e painel lateral, prontos para desenhar (a pagina e o MetaTrader 5 usam os mesmos)."""
        marks = LEITURA.draw(an, sc, view, closed, now)
        out["marks"], out["panel"] = marks, LEITURA.panel(
            {"src": src, "tf": p["tf"], "an": an, "sc": sc, "marks": marks, "view": view, "mtf": out["mtf"]}, out.get("quote"), now)

    def scenarios(fc=None):
        return scenario.build(an, out["mtf"], news_snapshot(), MACRO.snapshot(), calendar_events(), now=now,
                              market_open=out["market_open"], spread=p["sp"], feed_delay=feed["delay_s"], forecast=fc,
                              data_issue=issue)

    out["scenario"] = scenarios()
    out["visual"], out["saude"] = visual.spec(), LEITURA.summary(now)
    layer(out["scenario"])
    if not MODEL.ready.is_set():
        return out
    # So candles fechados: o modelo leva segundos para rodar e o candle em formacao muda a cada tick. Com ele
    # aberto, o modelo preve um passo a mais (o fechamento dele) e esse passo e descartado, para o horizonte
    # continuar comecando depois do candle atual.
    hist = raw[:max(2, closed_count(raw, p["tf"], now, src))]
    skip = len(raw) - len(hist)
    closes = [b[4] for b in hist][-MAX_CONTEXT:]
    steps = p["h"] + skip
    q, erro = previsao(src, info["symbol"], p["tf"], closes, steps, hist[-1][0])
    if q is None:                         # a pagina mostra o resto agora e pergunta de novo em seguida
        out["model"]["error"] = erro
        return out
    q = q[skip:] - (basis or 0.0)
    times = future_times(bars[-1][0], p["h"], p["tf"], src)
    out["forecast"] = {"times": times, "q": np.round(q, 2).tolist(), "levels": [10, 20, 30, 40, 50, 60, 70, 80, 90]}
    plan = make_plan(last, last_atr, q, p["k"], p["sm"], p["rr"], p["side"])
    if plan:
        plan["entry_time"], plan["exit_time"] = bars[-1][0], times[-1]
        cost_r = p["sp"] / plan["risk"]
        plan["spread_r"] = round(cost_r, 3)
        # taxa de acerto que zera o resultado: p * rr - (1 - p) - custo = 0
        plan["breakeven"] = round(min(1.0, (1.0 + cost_r) / (1.0 + plan["rr"])), 3)
    out["plan"] = plan
    out["scenario"] = scenarios({"lo": float(q[-1, 0]), "hi": float(q[-1, 8]), "bars": p["h"]})
    layer(out["scenario"])
    return out


def api_quote(p):
    """Cotacao leve, para o grafico acompanhar cada tick sem refazer a analise inteira."""
    src = resolve_source(p["src"])
    now = time.time()
    if src != "mt5":
        return {"source": src, "live": False, "saude": LEITURA.summary(now)}
    q = MT5.quote()
    bar = MT5.rates(p["tf"], count=2)[-1]             # candle em formacao (ou o ultimo, com o mercado fechado)
    health = mt5_health(now)
    return {"source": "mt5", "symbol": MT5.symbol, "bid": q["bid"], "ask": q["ask"], "spread": q["spread"],
            "mid": q["mid"], "time": q["time_utc"], "age_s": round(max(0.0, now - q["time_utc_ms"] / 1000.0), 1),
            "live": health["live"], "health": health, "saude": LEITURA.summary(now), "tf": p["tf"],
            "bar": {"time": bar[0], "open": round(bar[1], 2), "high": round(bar[2], 2), "low": round(bar[3], 2),
                    "close": round(bar[4], 2), "volume": round(bar[5])}}


def api_news(qs=None):
    """Painel de noticias: itens classificados, saldo, dolar/juros e estado do monitor."""
    now = time.time()
    events = [e for e in calendar_events() if e["time"] >= now - 3600]
    history = bool(qs) and qs.get("history", ["0"])[0] == "1"
    snap = NEWS.snapshot(gold_series=MACRO.series("gold"), history=True, limit=300) if history else news_snapshot()
    snap = dict(snap, items=[dict(it) for it in snap["items"]])
    read = None
    if qs and qs.get("tf"):               # relacao de cada noticia com o grafico que o painel esta mostrando
        p = params(qs)
        try:
            key = ("chart_read", p["src"], p["tf"])
            read = cached(key, 5, lambda: scenario.chart_read(_analysis_for(p, now)))
        except RuntimeError:
            read = None                   # sem precos da corretora nao ha grafico para comparar
    if read:
        for it in snap["items"]:
            if now - it["published"] <= 12 * 3600:
                it["chart"] = scenario.news_relation(it, read)
    return {"news": snap, "macro": MACRO.snapshot(), "calendar": events[:12], "radar": radar_state(),
            "chart_read": read}


def _analysis_for(p, now):
    src, raw, bars, basis, warnings, feed = prepare(p)
    return analyze_bars(bars, p["tf"], now, src, reference_bars(p["tf"], src, basis))[0]


def api_alerts(qs):
    try:
        since = max(0, int(qs.get("since", ["0"])[0]))
    except (TypeError, ValueError):
        since = 0
    rows, seq = ALERTS.since(since)
    return {"alerts": rows, "seq": seq, "rev": getattr(ALERTS, "revisao", 0), "radar": radar_state()}


BT_RANGES = {"1m": ("1m", "7d"), "5m": ("5m", "60d"), "15m": ("15m", "60d"), "1h": ("1h", "730d"),
             "4h": ("1h", "730d"), "1d": ("1d", "10y")}
BT_MT5_COUNT = {"1m": 9000, "5m": 9000, "15m": 9000, "1h": 9000, "4h": 4000, "1d": 2600}
BT_MAX_WINDOWS = 400
BT_MIN_CONTEXT = 512


def history_bars(tf, src):
    """Historico longo para o backtest, so com barras ja fechadas (cache longo)."""
    if src == "mt5":
        bars = cached(("mt5-long", MT5.symbol, tf), 900, lambda: MT5.rates(tf, BT_MT5_COUNT[tf]))
        bars = [b[:] for b in bars]
    else:
        interval, rng = BT_RANGES[tf]
        step = 3600 if tf == "4h" else TIMEFRAMES[tf][2]
        bars, _meta = cached(("yahoo-long", interval, rng), 3600, lambda: fetch_yahoo(interval, rng, step))
        bars = [b[:] for b in bars]
        if tf == "4h":
            bars = to_4h(bars)
        elif tf == "1d":
            bars = to_daily(bars)
    return bars[:-1]  # a ultima barra pode estar em formacao


def backtest_origins(bars, tf, h):
    """Indices das barras de decisao: a primeira barra de cada intervalo de h barras de relogio.

    Ancorar no relogio (e nao na contagem de barras) mantem as mesmas janelas de um
    pedido para o outro, e uma janela nao se sobrepoe a seguinte.
    """
    span = h * TIMEFRAMES[tf][2] * (7.0 / 5.0 if tf == "1d" else 1.0)
    out, last_bucket = [], None
    for i, b in enumerate(bars):
        bucket = int(b[0] // span)
        if bucket != last_bucket:
            last_bucket = bucket
            # intervalos quase vazios (ex.: domingo a noite) dariam janelas coladas: exige distancia minima
            if i >= BT_MIN_CONTEXT and i + h < len(bars) and (not out or i - out[-1] >= 0.8 * h):
                out.append(i)
    return out[-BT_MAX_WINDOWS:]


_bt_fc = {}                      # (fonte, simbolo, periodo, h, horario da origem) -> quantis crus (h, 9)
_bt_lock = threading.Lock()
_bt_run = threading.Lock()       # um backtest por vez (os demais esperam e aproveitam o cache)


def backtest_forecasts(src, symbol, tf, h, raw, origins):
    """Previsoes do modelo para cada janela, guardadas por origem.

    Calcula so as janelas que ainda nao estao no cache, em blocos pequenos para
    nao segurar o modelo: a previsao ao vivo do grafico continua respondendo.
    """
    closes = np.array([b[4] for b in raw])
    keys = [(src, symbol, tf, h, raw[o][0]) for o in origins]
    with _bt_run:
        with _bt_lock:
            missing = [i for i, k in enumerate(keys) if k not in _bt_fc]
        for a in range(0, len(missing), 16):
            chunk = missing[a:a + 16]
            qs = MODEL.forecast([closes[max(0, origins[i] + 1 - MAX_CONTEXT):origins[i] + 1] for i in chunk], h)
            with _bt_lock:
                for i, q in zip(chunk, qs):
                    _bt_fc[keys[i]] = q
        with _bt_lock:
            out = np.array([_bt_fc[k] for k in keys])
            while len(_bt_fc) > 5000:            # dicionario preserva a ordem: sai o mais antigo
                del _bt_fc[next(iter(_bt_fc))]
    return out


def mean_ci(values, clusters=None):
    """-> (media, limite inferior, limite superior) com intervalo de confianca de 95%.

    Operacoes proximas no tempo costumam ganhar ou perder juntas (mesma tendencia).
    Com `clusters` (um rotulo por valor, ex.: a semana), o erro-padrao leva isso em
    conta e o intervalo nunca sai mais estreito do que no caso independente.
    """
    v = np.asarray(values, dtype=float)
    n = len(v)
    if n == 0:
        return None, None, None
    m = float(v.mean())
    if n < 2:
        return m, None, None
    se = float(v.std(ddof=1)) / math.sqrt(n)
    if clusters is not None:
        sums = {}
        for x, g in zip(v - m, clusters):
            sums[g] = sums.get(g, 0.0) + float(x)
        groups = len(sums)
        if groups >= 8:
            se = max(se, math.sqrt(sum(x * x for x in sums.values()) * groups / (groups - 1.0)) / n)
    return m, m - 1.96 * se, m + 1.96 * se


def cluster_key(ts, tf):
    """Rotulo de agrupamento de uma operacao: dia (15 min), semana (1 h e 4 h) ou mes (diario)."""
    d = datetime.fromtimestamp(ts, timezone.utc)
    if tf in ("1m", "5m", "15m"):
        return d.strftime("%Y-%m-%d")
    if tf == "1d":
        return d.strftime("%Y-%m")
    iso = d.isocalendar()
    return "%d-%02d" % (iso[0], iso[1])


def wilson(hits, n):
    """Intervalo de 95% (Wilson) para uma proporcao."""
    if n == 0:
        return None, None
    z, ph = 1.96, hits / n
    den = 1 + z * z / n
    mid = (ph + z * z / (2 * n)) / den
    half = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return mid - half, mid + half


def r3(x):
    return None if x is None else round(float(x), 3)


def api_backtest(p):
    if not MODEL.ready.is_set():
        raise RuntimeError("modelo ainda carregando")
    src, _raw, _bars, basis, warnings, _feed = prepare(p, live=False)
    tf, h = p["tf"], p["h"]
    raw = history_bars(tf, src)
    origins = backtest_origins(raw, tf, h)
    if len(origins) < 10:
        raise RuntimeError("histórico insuficiente para o backtest neste período e horizonte "
                           "(%d barras, %d janelas)" % (len(raw), len(origins)))
    off = basis or 0.0
    qs = backtest_forecasts(src, source_info(src, basis)["symbol"], tf, h, raw, origins) - off
    bars = shift_bars(raw, off)
    closes = np.array([b[4] for b in bars])
    atr = atr_series(bars)

    trades, dir_hits, cover, err_m, err_n = [], 0, [], [], []
    dir_n = 0
    ref = {"long": [], "short": []}
    for idx, o in enumerate(origins):
        q, last, a = qs[idx], float(closes[o]), float(atr[o])
        fut = bars[o + 1:o + 1 + h]
        actual = closes[o + 1:o + 1 + h]
        move_pred, move_real = q[-1, 4] - last, actual[-1] - last
        if move_pred != 0 and move_real != 0:
            dir_n += 1
            dir_hits += int((move_pred > 0) == (move_real > 0))
        cover.append(float(np.mean((actual >= q[:, 0]) & (actual <= q[:, 8]))))
        err_m.append(abs(q[-1, 4] - actual[-1]))
        err_n.append(abs(last - actual[-1]))
        for sd in ("long", "short"):  # mesma geometria nas duas direcoes: referencia sem o modelo
            pl = make_plan(last, a, q, 0.0, p["sm"], p["rr"], sd)
            if pl:
                ref[sd].append(simulate(pl, fut, p["sp"])[0])
        plan = make_plan(last, a, q, p["k"], p["sm"], p["rr"], p["side"])
        if not plan or not plan["tradable"]:
            continue
        r, why, xi, xprice = simulate(plan, fut, p["sp"])
        trades.append({"entry_time": bars[o][0], "exit_time": fut[xi - 1][0], "dir": plan["dir"],
                       "entry": plan["entry"], "stop": plan["stop"], "target": plan["target"],
                       "exit": None if xprice is None else round(float(xprice), 2),
                       "r": round(float(r), 3), "why": why, "bars": xi})
    rs = [t["r"] for t in trades]
    m, lo, hi = mean_ci(rs, [cluster_key(t["entry_time"], tf) for t in trades])
    verdict = None
    if rs:
        if len(rs) < 20 or lo is None:
            verdict = "few"          # amostra pequena demais para qualquer conclusao
        else:
            verdict = "pos" if lo > 0 else ("neg" if hi < 0 else "zero")
    coin = [(a + b) / 2.0 for a, b in zip(ref["long"], ref["short"])]
    d_lo, d_hi = wilson(dir_hits, dir_n)
    risk_avg = float(np.mean([abs(t["entry"] - t["stop"]) for t in trades])) if trades else None
    return {
        "tf": tf, "source": src, "horizon": h, "windows": len(origins),
        "from": bars[origins[0]][0], "to": bars[origins[-1]][0],
        "params": {"k": p["k"], "sm": p["sm"], "rr": p["rr"], "sp": p["sp"], "side": p["side"]},
        "trades": trades,
        "summary": {
            "n": len(rs), "win_rate": r3(np.mean([r > 0 for r in rs])) if rs else None,
            "avg_r": r3(m), "ci_lo": r3(lo), "ci_hi": r3(hi), "verdict": verdict,
            "total_r": round(float(np.sum(rs)), 2) if rs else 0.0,
            "targets": sum(1 for t in trades if t["why"] == "alvo"),
            "stops": sum(1 for t in trades if t["why"] == "stop"),
            "timeouts": sum(1 for t in trades if t["why"] == "tempo"),
            "ambiguous": sum(1 for t in trades if t["why"] == "ambos"),
            "avg_bars": r3(np.mean([t["bars"] for t in trades])) if trades else None,
            "spread_r": r3(p["sp"] / risk_avg) if risk_avg else None,
        },
        "reference": {   # mesma entrada, stop e alvo, sem usar a direcao do modelo
            "coin": r3(np.mean(coin)) if coin else None,
            "long": r3(np.mean(ref["long"])) if ref["long"] else None,
            "short": r3(np.mean(ref["short"])) if ref["short"] else None,
        },
        "direction": {"hits": dir_hits, "n": dir_n, "acc": r3(dir_hits / dir_n) if dir_n else None,
                      "ci_lo": r3(d_lo), "ci_hi": r3(d_hi)},
        "calibration": {
            "coverage80": r3(np.mean(cover)),
            "mae_model": round(float(np.mean(err_m)), 2), "mae_naive": round(float(np.mean(err_n)), 2),
        },
        "warnings": warnings,
    }


CALENDAR_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
AGENDA = {"dados": None, "vence": 0.0, "recebida": None}       # fora do _cache, de onde outros valores a expulsariam
AGENDA_ESPERA = 3.0


def api_calendar():
    """Indicadores dos EUA de impacto alto e medio desta semana (movem o ouro).

    Vai a internet no maximo uma vez por hora (dois minutos depois de uma falha), em segundo plano. Ninguem fica preso a
    um site lento: so a primeira busca e esperada, por 3 segundos no maximo.
    """
    if time.time() >= AGENDA["vence"]:
        CONTAS.faz("agenda econômica", "agenda", _busca_agenda, 0.0 if AGENDA["dados"] else AGENDA_ESPERA)
    return AGENDA["dados"] or {"events": [], "error": "aguardando"}


def _busca_agenda():
    now = time.time()
    if now < AGENDA["vence"]:
        return                            # a busca anterior acabou de terminar
    AGENDA["vence"] = now + 120           # mesmo que a resposta venha estragada, a proxima tentativa espera dois minutos
    out = _fetch_calendar(AGENDA["dados"]["events"] if AGENDA["dados"] else [])
    now = time.time()
    AGENDA.update(dados=out, vence=now + (120 if out["error"] else 3600), recebida=AGENDA["recebida"] if out["error"] else now)


def _fetch_calendar(last_known):
    try:
        data = http_json(CALENDAR_URL, timeout=12)
    except Exception as e:  # noqa: BLE001 - sem agenda o painel segue funcionando
        return {"events": last_known, "error": e.__class__.__name__}
    if not isinstance(data, list):
        return {"events": last_known, "error": "resposta inesperada"}
    events = []
    for e in data:
        if not isinstance(e, dict) or e.get("country") != "USD" or e.get("impact") not in ("High", "Medium"):
            continue
        try:
            t = int(datetime.fromisoformat(e["date"]).timestamp())
        except (KeyError, TypeError, ValueError):
            continue
        events.append({"time": t, "title": str(e.get("title") or "")[:80],
                       "impact": "alto" if e["impact"] == "High" else "medio",
                       "forecast": e.get("forecast") or None, "previous": e.get("previous") or None})
    events.sort(key=lambda x: x["time"])
    return {"events": events, "error": None}


MIME = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8",
        ".png": "image/png", ".webmanifest": "application/manifest+json; charset=utf-8", ".ico": "image/x-icon",
        ".wav": "audio/wav"}


# ------------------------------------------------------------------ scalp de US$ 8 (so MT5, so leitura)

SCALP_CANDLES_AGORA = 45000          # ~30 dias de M1


def pasta_relatorios_robo():
    """Common\\Files do MetaTrader 5, onde o robo OURO_Scalper8 grava o relatorio (o painel so le o arquivo)."""
    if CONFIG.get("mt5_common_files"):
        return CONFIG["mt5_common_files"]
    base = MT5.terminal.get("commondata_path") if MT5.connected and MT5.terminal else None
    if base:
        return os.path.join(base, "Files")
    appdata = os.environ.get("APPDATA")
    return os.path.join(appdata, "MetaQuotes", "Terminal", "Common", "Files") if appdata else None


def _m1_com_spread(count):
    rows = MT5.rates("1m", count=count, spread=True)
    return rows, [r[6] for r in rows]


def api_scalp():
    """Velocidade do ouro agora, spread e o que entradas sorteadas dariam, com os candles da corretora."""
    pasta = pasta_relatorios_robo()
    base = {"robo": scalp.relatorios_do_robo(pasta), "pasta_robo": pasta, "padrao": scalp.ROBO,
            "regras": [{"id": i, "nome": n, "descricao": d} for i, n, d in scalp.REGRAS]}
    try:
        resolve_source("mt5")                   # sem o MT5 nao ha conta nenhuma: nada substitui a corretora
        q = MT5.quote()
    except RuntimeError as e:                   # o relatorio do robo continua visivel
        return dict(base, symbol=None, agora={"ok": False, "motivo": str(e)})

    def calc():
        rows, sp = _m1_com_spread(SCALP_CANDLES_AGORA)
        return scalp.agora(rows, sp, spread_atual=q.get("spread"))

    ag = cached(("scalp_agora", MT5.symbol), 120, calc, int(time.time() // 60))
    if q.get("spread"):
        ag = dict(ag, spread=q["spread"], custo_pct=round(100.0 * q["spread"] / scalp.ALVO, 1))
    return dict(base, symbol=MT5.symbol, agora=ag, contrato=MT5.spec.get("contract_size") or 100.0)


def candles_do_laboratorio():
    """Quantos candles M1 o laboratorio usa (config "scalp_candles_lab"; padrao 100 mil, cerca de 70 dias)."""
    try:
        n = int(CONFIG.get("scalp_candles_lab") or scalp.CANDLES_LAB)
    except (TypeError, ValueError):
        n = scalp.CANDLES_LAB
    return max(scalp.AQUECIMENTO + 2000, min(n, 200000))


def api_scalp_lab():
    """As regras do robo nos ultimos ~70 dias de M1 da corretora (demora alguns segundos; guardado por 15 min)."""
    resolve_source("mt5")
    count = candles_do_laboratorio()

    def calc():
        rows, sp = _m1_com_spread(count)
        return scalp.laboratorio(rows, sp)

    out = cached(("scalp_lab", MT5.symbol, count), 900, calc, int(time.time() // 900))
    return dict(out, symbol=MT5.symbol, contrato=MT5.spec.get("contract_size") or 100.0)


def endereco_celular():
    """Endereco do painel no celular, gravado pelo CELULAR_LIGAR.bat (None se o acesso nao foi ligado)."""
    try:
        with open(os.path.join(ROOT, "endereco_celular.txt"), encoding="ascii") as f:
            url = f.read().strip()
    except (OSError, UnicodeDecodeError):
        return None
    return url if url.startswith("https://") and url.endswith(".ts.net") and " " not in url else None


def host_permitido(host_header):
    """O painel so responde a pedidos enderecados a este computador ou ao endereco do Tailscale (*.ts.net).

    Protege contra "DNS rebinding": um site malicioso aberto neste computador nao consegue ler o painel
    fazendo o proprio nome apontar para 127.0.0.1, porque o navegador continua mandando o nome do site no
    cabecalho Host. O acesso pelo celular passa pelo Tailscale ("tailscale serve"), que chega aqui com o nome
    do computador na rede do Tailscale (algo como meu-pc.tail1234.ts.net). Outros nomes: "hosts_permitidos"
    no config.json.
    """
    if not host_header:
        return True                                   # sem cabecalho Host (HTTP/1.0): nao e um navegador
    host = host_header.strip().lower()
    if host.startswith("["):                          # [::1]:8765
        host = host[1:host.index("]")] if "]" in host else host[1:]
    elif host.count(":") == 1:                        # 127.0.0.1:8765
        host = host.split(":")[0]
    host = host.rstrip(".")
    if host in ("127.0.0.1", "localhost", "::1") or host.endswith(".ts.net"):
        return True
    extra = CONFIG.get("hosts_permitidos") or []
    return isinstance(extra, list) and host in [str(h).strip().lower().rstrip(".") for h in extra]


class Handler(BaseHTTPRequestHandler):
    server_version = "GoldTFM/1.0"

    def log_message(self, fmt, *args):
        # so registra o que nao for 2xx/3xx (args varia entre log_request e log_error)
        if len(args) >= 2 and str(args[1])[:1] in ("2", "3"):
            return
        super().log_message(fmt, *args)

    def reply(self, code, ctype, body, cache="no-store"):
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionError):
            pass  # o navegador fechou a conexao

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False, allow_nan=False, default=float).encode()
        self.reply(code, "application/json; charset=utf-8", body)

    def recusar_host(self):
        """-> True (e responde 403) se o pedido veio enderecado a um nome que o painel nao aceita."""
        if host_permitido(self.headers.get("Host")):
            return False
        self.reply(403, "text/plain; charset=utf-8",
                   "Endereço não permitido. Abra o Gold TFM pelo endereço deste computador (127.0.0.1) ou pelo "
                   "endereço do Tailscale (.ts.net). Outros nomes: hosts_permitidos no config.json.".encode("utf-8"))
        return True

    def do_GET(self):  # noqa: N802
        if self.recusar_host():
            return
        url = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(url.query)
        try:
            if url.path == "/api/data":
                return self.send_json(api_data(params(qs)))
            if url.path == "/api/backtest":
                return self.send_json(api_backtest(params(qs)))
            if url.path == "/api/calendar":
                return self.send_json(api_calendar())
            if url.path == "/api/quote":
                return self.send_json(api_quote(params(qs)))
            if url.path == "/api/diagnostic":
                return self.send_json(api_diagnostic())
            if url.path == "/api/scalp":
                return self.send_json(api_scalp())
            if url.path == "/api/scalp/lab":
                return self.send_json(api_scalp_lab())
            if url.path == "/api/news":
                return self.send_json(api_news(qs))
            if url.path == "/api/alerts":
                return self.send_json(api_alerts(qs))
            if url.path == "/api/assistente":
                return self.send_json(api_assistente(qs))
            if url.path == "/api/assistente/comunicacoes":
                return self.send_json({"linhas": ASSISTENTE.comunicacoes(100)})
            if url.path == "/api/assistente/audio":
                audio = ASSISTENTE.audios.get((qs.get("msg") or [""])[0])
                return self.reply(200, "audio/wav", audio["wav"]) if audio else self.reply(404, "text/plain; charset=utf-8", b"nao encontrado")
            if url.path == "/api/fluxo":
                return self.fluxo((qs.get("aparelho") or [""])[0][:60])
            if url.path == "/api/alertas/historico":
                return self.send_json(api_alertas_historico(qs))
            if url.path == "/api/history":
                return self.send_json(api_history(qs))
            if url.path == "/api/history/item":
                return self.send_json(api_history_item(qs))
            if url.path in ("/api/history/export.csv", "/api/alertas/export.csv"):
                alertas = url.path == "/api/alertas/export.csv"
                body = (alertas_csv(qs) if alertas else historico.export_csv(history_rows(qs), HISTORY.altered)).encode("utf-8")
                name = "%s_%s.csv" % ("alertas_cancian" if alertas else "historico_ia", datetime.now().strftime("%Y%m%d_%H%M"))
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/csv; charset=utf-8")
                    self.send_header("Content-Disposition", 'attachment; filename="%s"' % name)
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionError):
                    pass
                return None
            if url.path == "/api/saude":
                return self.send_json(api_saude(qs))
            if url.path == "/api/status":
                return self.send_json({"ready": MODEL.ready.is_set(), "error": MODEL.error, "model": MODEL_ID,
                                       "mt5": MT5.state(), "health": mt5_health(), "radar": radar_state(),
                                       "saude": LEITURA.summary(), "celular": endereco_celular(), "version": VERSION})
        except SourceDown as e:    # a corretora nao esta disponivel: o painel explica e suspende a analise
            return self.send_json(dict(e.extra, error=str(e), radar=radar_state(), saude=LEITURA.summary()), 503)
        except RuntimeError as e:  # erros esperados (dados insuficientes, modelo carregando)
            return self.send_json({"error": str(e)}, 503)
        except (OSError, ValueError, KeyError) as e:  # rede fora do ar, resposta inesperada do Yahoo
            note_error("pedido %s" % url.path, e)
            return self.send_json({"error": "falha ao buscar dados de mercado (%s)" % e.__class__.__name__}, 502)
        except Exception as e:  # noqa: BLE001
            note_error("pedido %s" % url.path, e)
            return self.send_json({"error": "%s: %s" % (e.__class__.__name__, e)}, 500)
        rel = {"/": "index.html", "": "index.html", "/historico": "historico.html", "/historico/": "historico.html",
               "/favicon.ico": "GoldTFM.ico"}.get(url.path) or url.path.lstrip("/")
        if os.path.splitext(rel)[1] in (".webmanifest", ".png", ".ico", ".wav"):
            cache = "max-age=86400"                    # icones e manifesto do "adicionar a tela inicial"
        else:
            cache = "no-cache"
        path = os.path.normpath(os.path.join(STATIC, rel))
        if not path.startswith(STATIC + os.sep) or not os.path.isfile(path):
            return self.reply(404, "text/plain; charset=utf-8", b"nao encontrado")
        with open(path, "rb") as f:
            body = f.read()
        self.reply(200, MIME.get(os.path.splitext(path)[1], "application/octet-stream"), body, cache=cache)

    def fluxo(self, ident):
        """Canal aberto com a pagina (Server-Sent Events): o aviso chega na hora, sem ela precisar perguntar."""
        if not ident:
            return self.reply(400, "text/plain; charset=utf-8", b"aparelho?")
        q = ASSISTENTE.assina(ident)
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            while True:
                try:
                    evento, dados = q.get(timeout=15)
                    texto = "event: %s\ndata: %s\n\n" % (evento, json.dumps(dados, ensure_ascii=False, allow_nan=False, default=float))
                except queue.Empty:
                    texto = ": vivo\n\n"
                self.wfile.write(texto.encode("utf-8"))
                self.wfile.flush()
                ASSISTENTE.vivo(ident)
        except OSError:
            pass                                          # a pagina fechou
        finally:
            ASSISTENTE.cancela(ident, q)
        return None

    def local(self):
        """O pedido veio deste computador? (o acesso pelo celular chega pelo Tailscale, que se identifica no cabecalho)"""
        return self.client_address[0] in ("127.0.0.1", "::1") and not self.headers.get("X-Forwarded-For") and \
            not (self.headers.get("Host") or "").split(":")[0].endswith(".ts.net")

    def corpo(self, limite=8000):
        """Corpo JSON de um pedido da pagina."""
        size = int(self.headers.get("Content-Length") or 0)
        if size > limite:
            raise RuntimeError("pedido grande demais")
        try:
            dados = json.loads(self.rfile.read(size) or b"{}")
        except ValueError:
            raise RuntimeError("pedido inválido")
        return dados if isinstance(dados, dict) else {}

    def do_POST(self):  # noqa: N802
        """Acoes pedidas pelo usuario na pagina. So aceita chamadas da propria pagina."""
        if self.recusar_host():
            return
        url = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(url.query)
        if self.headers.get("X-Requested-With") != "goldtfm":
            return self.send_json({"error": "pedido recusado"}, 403)
        try:
            if url.path == "/api/mt5/install":
                return self.send_json(api_mt5_install())
            if url.path == "/api/saude/pagina":
                size = min(int(self.headers.get("Content-Length") or 0), 2000)
                return self.send_json(api_saude_pagina(json.loads(self.rfile.read(size) or b"{}")))
            if url.path == "/api/assistente":
                ASSISTENTE.configura(self.corpo())
                return self.send_json({"ok": True, "estado": ASSISTENTE.estado()})
            if url.path == "/api/assistente/silencio":
                minutos = self.corpo().get("minutos")
                ASSISTENTE.silencia(min(1440, max(0, float(minutos))) if isinstance(minutos, (int, float)) else None)
                return self.send_json({"ok": True, "estado": ASSISTENTE.estado()})
            if url.path == "/api/assistente/teste":
                b = self.corpo()
                so = b.get("saida") if b.get("saida") in assistente.INTERFACES else None
                return self.send_json({"ok": True, "msg": ASSISTENTE.testa(b.get("tipo"), b.get("voz") is not False, so, b.get("aparelho"))})
            if url.path == "/api/assistente/situacao":
                return self.send_json(api_assistente_situacao(self.corpo()))
            if url.path == "/api/assistente/repetir":
                return self.send_json({"ok": True, "msg": ASSISTENTE.repete()})
            if url.path == "/api/assistente/aparelho":
                return self.send_json(ASSISTENTE.aparelho(self.corpo(), self.local()))
            if url.path == "/api/assistente/voz":
                return self.send_json(api_assistente_voz(self.corpo()))
            if url.path == "/api/programa/mostrar":        # o atalho foi aberto de novo: a janela que ja existe vem para a frente
                return self.send_json({"janela": bool(self.local() and JANELA and JANELA[0]())})
        except RuntimeError as e:
            return self.send_json({"error": str(e)}, 503)
        except Exception as e:  # noqa: BLE001
            note_error("pedido %s" % url.path, e)
            return self.send_json({"error": "%s: %s" % (e.__class__.__name__, e)}, 500)
        return self.send_json({"error": "nao encontrado"}, 404)


class Servidor(ThreadingHTTPServer):
    """Um programa por porta. No Windows a opcao padrao do Python (SO_REUSEADDR) deixaria duas copias do programa na mesma
    porta, e cada aviso sairia duas vezes."""
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def endereco():
    """-> (host, porta, endereco do painel neste computador)."""
    host, port = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8765"))
    return host, port, "http://%s:%d" % ("127.0.0.1" if host in ("0.0.0.0", "") else host, port)


def carrega_modelo(limite=20.0):
    """O modelo e opcional e pesado para abrir: espera a primeira analise ficar pronta, para os precos nao disputarem com ele."""
    fim = time.monotonic() + limite
    while time.monotonic() < fim and RADAR["enabled"] and not LEITURA.pronta():
        time.sleep(0.2)
    MODEL.load()


def liga():
    """Comeca o trabalho em segundo plano: MetaTrader 5, analise, noticias, assistente e, por ultimo, o modelo."""
    if MT5_ENABLED:
        MT5.start()  # procura o MetaTrader 5 em segundo plano (so leitura de cotacoes)
    if CONFIG.get("radar_enabled", True) is not False and os.environ.get("GOLD_TFM_RADAR", "1") != "0":
        start_radar()   # rotina de mercado (2 s) e rotina de noticias (5 min), independentes
    threading.Thread(target=carrega_modelo, daemon=True).start()


def encerra(codigo=0):
    """Fecha o programa sem cortar no meio a gravacao de um historico."""
    for trava in (ASSISTENTE.trava, ALERTS.lock, HISTORY.lock):
        trava.acquire(timeout=3)
    os._exit(codigo)


def main():
    host, port, url = endereco()
    want_browser = os.environ.get("OPEN_BROWSER", "1") != "0"

    def open_browser(delay=1.0):
        if want_browser:
            try:
                import webbrowser
                threading.Timer(delay, lambda: webbrowser.open(url)).start()
            except Exception:  # noqa: BLE001
                pass

    try:
        srv = Servidor((host, port), Handler)
    except OSError as e:
        # porta ocupada: se for o proprio Gold TFM ja aberto, so abre o navegador nele; se for uma versao anterior
        # (que continuaria rodando com o codigo antigo), pede para fechar a janela dela
        try:
            st = http_json(url + "/api/status", timeout=3)
        except Exception:  # noqa: BLE001
            st = None
        if isinstance(st, dict) and "model" in st:
            if st.get("version") == VERSION:
                print("O Gold TFM ja esta aberto em %s - abrindo o navegador." % url, flush=True)
                open_browser(0)
                time.sleep(2)
                return
            raise SystemExit("Uma versao anterior do Gold TFM (%s) ainda esta aberta em %s. Feche a janela dela "
                             "e abra o atalho Gold TFM de novo para usar a versao %s." % (st.get("version") or "antes da 1.10",
                                                                                         url, VERSION))
        raise SystemExit("Nao foi possivel abrir a porta %d (%s). Feche o programa que a usa "
                         "ou defina outra porta na variavel de ambiente PORT (ex.: 8766)." % (port, e))
    liga()
    print("Gold TFM em %s" % url, flush=True)
    print("Carregando o modelo TimesFM em segundo plano (na 1a vez ele e baixado, ~900 MB).", flush=True)
    print("Leitura da IA, monitor de noticias (a cada 5 min) e alertas rodando enquanto esta janela estiver aberta.",
          flush=True)
    print("Deixe esta janela aberta enquanto usa a plataforma. Para encerrar, feche-a.", flush=True)
    open_browser()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrado.")


if __name__ == "__main__":
    main()
