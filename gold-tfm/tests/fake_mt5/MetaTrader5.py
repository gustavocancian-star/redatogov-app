"""Imitacao minima do pacote MetaTrader5, SO PARA TESTES (nao e o pacote real).

Simula o terminal de uma corretora com servidor em GMT+2: ouro no simbolo "GOLD",
pausa diaria 17:00-18:00 de Nova York, fim de semana fechado e candles em passeio
deterministico. Para usar no app: PYTHONPATH=tests/fake_mt5 python app.py
"""
import functools
import math
import time
from collections import namedtuple
from datetime import datetime, timedelta, timezone

import numpy as np

try:
    from zoneinfo import ZoneInfo
    _ET = ZoneInfo("America/New_York")
except Exception:  # sem tzdata
    _ET = timezone(timedelta(hours=-5))

TIMEFRAME_M1 = 1
TIMEFRAME_M5 = 5
TIMEFRAME_M15 = 15
TIMEFRAME_H1 = 16385
TIMEFRAME_H4 = 16388
TIMEFRAME_D1 = 16408
ACCOUNT_TRADE_MODE_DEMO = 0
ACCOUNT_TRADE_MODE_CONTEST = 1
ACCOUNT_TRADE_MODE_REAL = 2
COPY_TICKS_ALL = -1
COPY_TICKS_INFO = 1
COPY_TICKS_TRADE = 2
SYMBOL_TRADE_MODE_DISABLED = 0
SYMBOL_TRADE_MODE_FULL = 4

AccountInfo = namedtuple("AccountInfo", "login trade_mode server company currency balance")
TerminalInfo = namedtuple("TerminalInfo", "name connected path company build data_path commondata_path trade_allowed")
SymbolInfo = namedtuple("SymbolInfo", "name visible currency_profit trade_mode description path digits point "
                                      "trade_contract_size volume_min volume_step spread")
Tick = namedtuple("Tick", "time bid ask last time_msc")

_STEP = {TIMEFRAME_M1: 60, TIMEFRAME_M5: 300, TIMEFRAME_M15: 900, TIMEFRAME_H1: 3600, TIMEFRAME_H4: 14400,
         TIMEFRAME_D1: 86400}
SPREAD = 0.30
_TICK_DTYPE = [("time", "<i8"), ("bid", "<f8"), ("ask", "<f8"), ("last", "<f8"), ("volume", "<u8"),
               ("time_msc", "<i8"), ("flags", "<u4"), ("volume_real", "<f8")]
_DTYPE = [("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"),
          ("tick_volume", "<u8"), ("spread", "<i4"), ("real_volume", "<u8")]


def _sym(name, desc, visible=True, cur="USD", mode=SYMBOL_TRADE_MODE_FULL):
    return SymbolInfo(name, visible, cur, mode, desc, "CFD\\" + name, 2, 0.01, 100.0, 0.01, 0.01, 30)


DEFAULT_SYMBOLS = [_sym("EURUSD", "Euro vs US Dollar"), _sym("XAGUSD", "Silver"),
                   _sym("XAUEUR", "Gold vs Euro", cur="EUR"), _sym("GOLD", "Gold Spot"),
                   _sym("GOLDMINERS_ETF", "Gold miners ETF"), _sym("USDJPY", "US Dollar vs Yen", cur="JPY")]

STATE = {}


def reset(**kw):
    """Volta ao padrao; kw sobrescreve: installed, logged, offset_h, symbols, frozen, fail_rates, demo, path."""
    STATE.clear()
    STATE.update(installed=True, logged=True, offset_h=2, symbols=list(DEFAULT_SYMBOLS), frozen=False,
                 fail_rates=False, demo=True, server_connected=True, initialized=False, selected=set(),
                 error=(1, "Success"), calls=[], data_path="C:\\Users\\teste\\AppData\\Roaming\\MetaQuotes\\Terminal\\ABC",
                 trade_allowed=False, crashed=False, path="C:\\Program Files\\MT5")
    STATE.update(kw)


reset()


def _set_err(code, msg):
    STATE["error"] = (code, msg)


def last_error():
    return STATE["error"]


def initialize(path=None, login=None, password=None, server=None, timeout=60000, portable=False):
    STATE["calls"].append(("initialize", path))
    if not STATE["installed"]:
        _set_err(-10005, "IPC initialize failed, MetaTrader 5 x64 not found")
        return False
    STATE["initialized"] = True
    _set_err(1, "Success")
    return True


def shutdown():
    STATE["initialized"] = False
    return True


def version():
    return (500, 5000, "01 Nov 2026") if STATE["initialized"] else None


def account_info():
    if not STATE["initialized"] or not STATE["logged"] or STATE["crashed"]:
        return None
    mode = ACCOUNT_TRADE_MODE_DEMO if STATE["demo"] else ACCOUNT_TRADE_MODE_REAL
    return AccountInfo(12345678, mode, "ActivTrades-Demo", "ActivTrades Corp", "USD", 10000.0)


def terminal_info():
    if not STATE["initialized"] or STATE["crashed"]:
        return None
    return TerminalInfo("ActivTrades MetaTrader 5", STATE["server_connected"], STATE["path"],
                        "ActivTrades Corp", 5000, STATE["data_path"], STATE["data_path"] + "\\..\\Common",
                        STATE["trade_allowed"])


def _forbidden(name):
    def call(*args, **kw):
        STATE["calls"].append((name,))
        raise AssertionError("o Gold TFM e somente leitura: %s nunca pode ser chamada" % name)
    return call


# qualquer chamada de negociacao derruba o teste
order_send = _forbidden("order_send")
order_check = _forbidden("order_check")
positions_get = _forbidden("positions_get")
orders_get = _forbidden("orders_get")
login = _forbidden("login")


def symbols_get(group=None):
    return tuple(STATE["symbols"]) if STATE["initialized"] else None


def symbol_info(name):
    if not STATE["initialized"]:
        return None
    return next((s for s in STATE["symbols"] if s.name == name), None)


def symbol_select(name, enable=True):
    if symbol_info(name) is None:
        _set_err(-1, "Terminal: Call failed")
        return False
    STATE["selected"].add(name)
    return True


# ------------------------------------------------------------ precos simulados

def _open(t):
    """Mesmo calendario do ouro na CME, em UTC real.

    STATE["aberto_agora"]: finge que o mercado esteve aberto nas ultimas 3 horas, para o teste passar a qualquer hora
    do dia (inclusive na pausa diaria e no fim de semana)."""
    if STATE.get("aberto_agora") and 0 <= time.time() - t < 3 * 3600:
        return True
    return _aberto_na_hora(int(t) // 3600)


@functools.lru_cache(maxsize=None)
def _aberto_na_hora(hora):
    et = datetime.fromtimestamp(hora * 3600, _ET)
    wd, h = et.weekday(), et.hour
    if wd == 5 or (wd == 4 and h >= 17) or (wd == 6 and h < 18):
        return False
    return h != 17


def _price(t):
    return 4000 + 80 * math.sin(t / 400000.0) + 20 * math.sin(t / 30000.0) + 6 * math.sin(t / 2100.0)


def _points(t, end, step):
    """Precos dentro de um candle. Os periodos maiores usam os mesmos instantes dos candles de 1 minuto: assim a maxima e
    a minima deles sao as dos candles menores, como num terminal de verdade."""
    if step == 60:
        x = np.linspace(t, end, 6)
    else:
        last = t + (int(end - t) - 1) // 60 * 60 if end > t else t
        x = np.concatenate([np.arange(t, last, 12), np.linspace(last, end, 6)])
    return 4000 + 80 * np.sin(x / 400000.0) + 20 * np.sin(x / 30000.0) + 6 * np.sin(x / 2100.0)


@functools.lru_cache(maxsize=None)
def _candle(t, end, step):
    """Um candle ja fechado nunca muda: a conta e feita uma vez so (o terminal de verdade tambem guarda os dele)."""
    pts = _points(t, end, step).tolist()
    return t, pts[0], max(pts), min(pts), pts[-1]


def _bars_utc(step, count, now, fine=True):
    """Barras intraday em UTC real, da mais nova para a mais velha. fine=False: so seis precos por candle."""
    t = int(now) - int(now) % step
    out = []
    guard = 0
    while len(out) < count and guard < count * 4 + 10000:
        guard += 1
        if _open(t):
            em_formacao = t + step > now
            out.append((_candle.__wrapped__ if em_formacao else _candle)(t, now if em_formacao else t + step, step if fine else 60))
        t -= step
    return out


def copy_rates_from_pos(symbol, timeframe, start_pos, count):
    STATE["calls"].append(("copy_rates_from_pos", symbol, timeframe, count))
    if not STATE["initialized"] or symbol_info(symbol) is None or STATE["fail_rates"]:
        _set_err(-2, "Terminal: Invalid params")
        return None
    now = time.time()
    off = STATE["offset_h"] * 3600
    if timeframe in (TIMEFRAME_D1, TIMEFRAME_H4):
        span = _STEP[timeframe]
        h1 = _bars_utc(3600, count * (span // 3600) + 48, now, fine=timeframe == TIMEFRAME_H4 and count < 2000)
        days = {}
        for t, o, h, l, c in reversed(h1):  # agrupa pelo dia (ou bloco de 4 h) no relogio do servidor
            d = (t + off) - (t + off) % span
            if d in days:
                p = days[d]
                days[d] = (d, p[1], max(p[2], h), min(p[3], l), c)
            else:
                days[d] = (d, o, h, l, c)
        rows = [days[k] for k in sorted(days)][-count:]
    else:
        step = _STEP[timeframe]
        rows = [(t + off, o, h, l, c) for t, o, h, l, c in reversed(_bars_utc(step, count, now))]
    return np.array([row + (100, 25, 0) for row in rows], dtype=_DTYPE)


def symbol_info_tick(symbol):
    if not STATE["initialized"] or symbol_info(symbol) is None:
        return None
    now = time.time()
    off = STATE["offset_h"] * 3600
    if STATE["frozen"]:  # mercado parado: o ultimo tick e antigo
        last = STATE["frozen"] if STATE["frozen"] is not True else _bars_utc(60, 1, now - 3 * 86400)[0][0] + 59
        return Tick(int(last + off), _price(last), _price(last) + SPREAD, 0.0, int((last + off) * 1000))
    return Tick(int(now + off), _price(now), _price(now) + SPREAD, 0.0, int((now + off) * 1000))


def copy_ticks_range(symbol, date_from, date_to, flags):
    """Um tick por segundo entre date_from e date_to (horario do servidor, em segundos)."""
    STATE["calls"].append(("copy_ticks_range", symbol, int(date_from), int(date_to), flags))
    if not STATE["initialized"] or symbol_info(symbol) is None:
        return None
    off = STATE["offset_h"] * 3600
    rows = [(t, _price(t - off), _price(t - off) + SPREAD + (0.5 if t % 97 == 0 else 0.0), 0.0, 0, t * 1000, 6, 0.0)
            for t in range(int(date_from), int(date_to)) if _open(t - off)]
    return np.array(rows, dtype=_TICK_DTYPE)
