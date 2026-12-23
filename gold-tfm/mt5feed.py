"""
Fonte de dados da corretora via MetaTrader 5 (pacote oficial `MetaTrader5`, so Windows).

Uso tipico: a ActivTrades oferece MT5 (conta demo gratuita ja serve). Com o terminal
MT5 aberto e logado, o Gold TFM le daqui os candles de ouro da propria corretora.

SOMENTE LEITURA: este modulo nao envia, altera nem cancela ordens, nao le saldo nem
posicoes e nao pede senha (quem fica logado e o proprio terminal). Funcoes usadas do
pacote: initialize, shutdown, last_error, terminal_info, account_info (servidor e tipo
de conta), symbols_get, symbol_info, symbol_select, symbol_info_tick,
copy_rates_from_pos e copy_ticks_range.

Detalhe importante do MT5: os horarios das barras vem no fuso do servidor da
corretora (ex.: GMT+2), escritos como se fossem UTC. A diferenca e detectada
sozinha (ticks ao vivo, pausa diaria do ouro ou valor salvo) e pode ser fixada
em config.json com "mt5_utc_offset_hours".
"""

import json
import os
import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    _ET = ZoneInfo("America/New_York")
except Exception:  # sem tzdata
    _ET = timezone(timedelta(hours=-5))

TF_NAMES = {"1m": "TIMEFRAME_M1", "5m": "TIMEFRAME_M5", "15m": "TIMEFRAME_M15", "1h": "TIMEFRAME_H1",
            "4h": "TIMEFRAME_H4", "1d": "TIMEFRAME_D1"}
TF_COUNT = {"1m": 3000, "5m": 3000, "15m": 3000, "1h": 6000, "4h": 3000, "1d": 1300}
TF_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
# nomes de outros ativos que tambem contem XAU/GOLD e devem ser ignorados
_NOT_USD_GOLD = ("EUR", "AUD", "GBP", "CHF", "JPY", "CNH", "SGD", "TRY", "XAG", "SILVER", "MINER", "ETF")


class Mt5Error(RuntimeError):
    pass


def terminal_running():
    """True se ha um terminal MetaTrader 5 aberto (so verifica no Windows).

    Importante porque initialize() abre o terminal sozinho: sem esta checagem o
    Gold TFM reabriria o MT5 a cada tentativa depois que o usuario o fechasse.
    """
    if sys.platform != "win32":
        return True
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq terminal64.exe", "/NH"], capture_output=True,
                             text=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return "terminal64.exe" in out.lower()
    except Exception:  # noqa: BLE001 - na duvida, tenta conectar
        return True


def _join(first, second, t):
    """Une duas barras consecutivas numa so, datada em t (soma o volume, se houver)."""
    out = [t, first[1], max(first[2], second[2]), min(first[3], second[3]), second[4]]
    if len(first) > 5 and len(second) > 5:
        out.append(first[5] + second[5])
    return out


def merge_weekend(bars):
    """Em servidores com relogio em UTC o diario traz uma barra curta de domingo.

    Ela e juntada a barra de segunda-feira, para o diario ter sempre 5 barras por
    semana (igual ao calendario usado na previsao).
    """
    out, carry = [], None
    for b in bars:
        wd = datetime.fromtimestamp(b[0], timezone.utc).weekday()
        if wd >= 5:
            carry = b[:] if carry is None else _join(carry, b, carry[0])
            continue
        if carry is not None:
            b = _join(carry, b, b[0])
            carry = None
        out.append(b)
    if carry is not None:  # domingo ainda sem a barra de segunda: ja conta como segunda
        wd = datetime.fromtimestamp(carry[0], timezone.utc).weekday()
        out.append([carry[0] + (7 - wd) * 86400] + carry[1:])
    return out


class Mt5Feed:
    RETRY_S = 10       # intervalo entre tentativas de conexao
    HEALTH_S = 3       # intervalo da checagem de conexao
    STALE_S = 90       # mercado aberto e nenhum tick novo ha mais que isso = dados parados

    def __init__(self, config=None, module=None, offset_file=None):
        self.cfg = config or {}
        self._module = module            # permite injetar um modulo falso nos testes
        self.offset_file = offset_file
        self.lock = threading.RLock()
        self.mt5 = None
        self.available = None            # pacote instalado? None = ainda nao verificado
        self.connected = False
        self.first_try = False           # True do start() ate a primeira tentativa de conexao terminar: ainda nao ha o que acusar
        self.status = "ainda não verificado"
        self.symbol = None
        self.symbol_desc = None
        self.account = {}
        self.server_connected = None     # terminal conectado ao servidor da corretora?
        self.offset_s = None             # horario do servidor - UTC, em segundos
        self.offset_src = None
        self._prev_tick = None           # (tick.time, time.time()) da ultima amostra
        self.last_tick_server = None     # horario (relogio do servidor) do ultimo tick visto
        self.spread = None               # ask - bid do ultimo tick, em dolares
        self._waited = {}                # (simbolo, periodo) -> quando esperou o historico chegar e ele veio curto
        self.last_quote = None           # ultimo tick lido: {"bid", "ask", "last", "time_server", "time_msc"}
        self.terminal = {}               # nome, versao e pastas do terminal (para o diagnostico)
        self.spec = {}                   # especificacao do simbolo (digitos, contrato, lote minimo)
        self.since = None                # desde quando esta conectado (relogio local)
        self.lost_at = None              # quando a conexao caiu pela ultima vez
        self._thread = None
        self.sleep = time.sleep          # substituivel nos testes
        self.is_running = terminal_running

    # ----------------------------------------------------------- conexao

    def start(self):
        if self._thread is None:
            self.first_try = True
            self._thread = threading.Thread(target=self._loop, name="mt5-feed", daemon=True)
            self._thread.start()

    def _loop(self):
        while True:
            try:
                if not self.connected:
                    self.connect()
                else:
                    self.health_check()
            except Exception as e:  # noqa: BLE001 - a thread nunca pode morrer
                self.status = "erro inesperado: %s" % e
            if self.available is False:
                return  # sem o pacote nao adianta tentar de novo
            self.sleep(self.HEALTH_S if self.connected else self.RETRY_S)

    def _err(self):
        try:
            code, msg = self.mt5.last_error()
            return "%s (código %s)" % (msg, code)
        except Exception:  # noqa: BLE001
            return "erro desconhecido"

    def _import(self):
        if self.mt5 is not None:
            return True
        try:
            self.mt5 = self._module or __import__("MetaTrader5")
            self.available = True
            return True
        except ImportError:
            self.available = False
            self.status = "pacote MetaTrader5 não instalado (ele só existe para Windows)"
            return False

    def connect(self):
        try:
            return self._connect()
        finally:
            self.first_try = False

    def _connect(self):
        with self.lock:
            if not self._import():
                return False
            if not self.cfg.get("mt5_autostart") and not self.is_running():
                self.status = "o MetaTrader 5 está fechado (abra-o e faça login)"
                return False
            kw = {"timeout": 15000}
            if self.cfg.get("mt5_path"):
                kw["path"] = self.cfg["mt5_path"]
            try:
                ok = self.mt5.initialize(**kw)
            except Exception as e:  # noqa: BLE001
                ok, why = False, str(e)
            else:
                why = None if ok else self._err()
            if not ok:
                self.status = "MetaTrader 5 não encontrado ou fechado: %s" % why
                return False
            acc = self.mt5.account_info()
            if acc is None:
                self.status = "MetaTrader 5 aberto, mas sem conta logada"
                self.mt5.shutdown()
                return False
            sym, why = self._pick_symbol()
            if not sym:
                self.status = why
                self.mt5.shutdown()
                return False
            self.symbol = sym
            demo_mode = getattr(self.mt5, "ACCOUNT_TRADE_MODE_DEMO", 0)
            self.account = {"server": getattr(acc, "server", None), "company": getattr(acc, "company", None),
                            "demo": getattr(acc, "trade_mode", None) == demo_mode}
            term = self.mt5.terminal_info()
            self.server_connected = bool(getattr(term, "connected", True)) if term is not None else None
            self.terminal = {k: getattr(term, k, None) for k in ("name", "company", "build", "path", "data_path",
                                                                   "commondata_path", "trade_allowed")}
            self.account["mode"] = self._mode_name(getattr(acc, "trade_mode", None))
            self.spec = self._read_spec()
            self.connected = True
            self.status = "conectado"
            self.since = time.time()
            self._prev_tick = None
            self.offset_s = None
        self._initial_offset()
        return True

    def _mode_name(self, mode):
        for name, label in (("ACCOUNT_TRADE_MODE_DEMO", "demo"), ("ACCOUNT_TRADE_MODE_CONTEST", "torneio"),
                            ("ACCOUNT_TRADE_MODE_REAL", "real")):
            if mode is not None and mode == getattr(self.mt5, name, object()):
                return label
        return "desconhecido"

    def _read_spec(self):
        info = self.mt5.symbol_info(self.symbol)
        if info is None:
            return {}
        out = {}
        for key, name in (("digits", "digits"), ("point", "point"), ("contract_size", "trade_contract_size"),
                          ("volume_min", "volume_min"), ("volume_step", "volume_step"), ("spread_points", "spread"),
                          ("currency_profit", "currency_profit"), ("path", "path")):
            val = getattr(info, name, None)
            if val is not None:
                out[key] = val
        return out

    def health_check(self):
        with self.lock:
            try:
                term = self.mt5.terminal_info()
                ok = term is not None and self.mt5.account_info() is not None
                if term is not None:
                    self.server_connected = bool(getattr(term, "connected", True))
            except Exception:  # noqa: BLE001
                ok = False
            if not ok:
                self._disconnect("conexão com o MetaTrader 5 perdida (o terminal foi fechado?)")
            else:
                self._sample_tick()

    def _disconnect(self, why):
        if self.connected:
            self.lost_at = time.time()
        self.connected = False
        self.status = why
        try:
            self.mt5.shutdown()
        except Exception:  # noqa: BLE001
            pass

    def close(self, why="conexão encerrada pelo programa"):
        """Solta a ligacao com o terminal. O MetaTrader 5 continua aberto e intocado."""
        with self.lock:
            if self.mt5 is not None:
                self._disconnect(why)

    def _pick_symbol(self):
        mt5 = self.mt5
        want = str(self.cfg.get("mt5_symbol") or "").strip()
        if want:
            if mt5.symbol_info(want) is None:
                return None, "o símbolo '%s' definido em config.json não existe neste MetaTrader 5" % want
            name = want
        else:
            ranked = []
            disabled = getattr(mt5, "SYMBOL_TRADE_MODE_DISABLED", 0)
            for s in mt5.symbols_get() or ():
                n = s.name
                u = n.upper()
                if not ("XAU" in u or "GOLD" in u) or any(x in u for x in _NOT_USD_GOLD):
                    continue
                if getattr(s, "currency_profit", "USD") not in ("USD", "", None):
                    continue
                if u in ("XAUUSD", "XAU/USD"):
                    score = 0
                elif u == "GOLD":
                    score = 1
                elif u.startswith("XAUUSD"):
                    score = 2
                elif u.startswith("GOLD") and not any(ch.isdigit() for ch in u):
                    score = 3
                else:
                    score = 6
                if getattr(s, "trade_mode", 4) == disabled:
                    score += 10
                if not getattr(s, "visible", True):
                    score += 0.5
                ranked.append((score, len(n), n))
            if not ranked:
                return None, "não encontrei o ouro (XAUUSD ou GOLD) na lista de símbolos do MetaTrader 5"
            name = sorted(ranked)[0][2]
        if not mt5.symbol_select(name, True):
            return None, "não consegui ativar o símbolo %s na Observação do Mercado: %s" % (name, self._err())
        info = mt5.symbol_info(name)
        self.symbol_desc = getattr(info, "description", None) if info else None
        return name, None

    # ------------------------------------------------- fuso do servidor

    def _sample_tick(self):
        """Duas amostras de tick com o horario avancando = tick fresco -> fuso exato."""
        tick = self.mt5.symbol_info_tick(self.symbol)
        now = time.time()
        if tick is None or not getattr(tick, "time", 0):
            return False
        prev, self._prev_tick = self._prev_tick, (int(tick.time), now)
        self.last_tick_server = int(tick.time)
        bid, ask = getattr(tick, "bid", 0) or 0, getattr(tick, "ask", 0) or 0
        self.last_quote = {"bid": float(bid) or None, "ask": float(ask) or None,
                           "last": float(getattr(tick, "last", 0) or 0) or None, "time_server": int(tick.time),
                           "time_msc": int(getattr(tick, "time_msc", 0) or 0) or int(tick.time) * 1000}
        if ask > bid > 0:
            self.spread = round(ask - bid, self._digits())
        if prev and tick.time > prev[0] and now - prev[1] < 120:
            off = int(round((tick.time - now) / 1800.0) * 1800)
            if abs(off) <= 14 * 3600:
                self.offset_s, self.offset_src = off, "ticks ao vivo"
                self._save_offset(off)
                return True
        return False

    def _initial_offset(self):
        cfg = self.cfg.get("mt5_utc_offset_hours")
        if cfg not in (None, ""):
            self.offset_s, self.offset_src = int(round(float(cfg) * 3600)), "config.json"
            return
        with self.lock:
            for _ in range(3):  # mercado aberto: o tick avanca em poucos segundos
                if self._sample_tick():
                    return
                self.sleep(2)
            off = self._offset_from_gap()
            if off is not None:
                self.offset_s, self.offset_src = off, "pausa diária do ouro"
                return
            saved = self._load_offset()
            if saved is not None:
                self.offset_s, self.offset_src = saved, "valor salvo"
                return
            self.offset_s, self.offset_src = 0, "desconhecido (assumindo UTC)"

    def _offset_from_gap(self):
        """O ouro reabre as 18:00 de Nova York; acha essa hora no relogio do servidor."""
        r = self.mt5.copy_rates_from_pos(self.symbol, self.mt5.TIMEFRAME_H1, 0, 24 * 10)
        if r is None or len(r) < 48:
            return None
        days = {}
        for x in r:
            d = datetime.fromtimestamp(int(x["time"]), timezone.utc)
            if d.weekday() < 5:
                days.setdefault(d.date(), set()).add(d.hour)
        full = [h for h in days.values() if len(h) >= 18][-5:]  # dias completos mais recentes
        if len(full) < 2:
            return None
        count = Counter(h for hs in full for h in hs)
        gap = [h for h in range(24) if count[h] <= len(full) * 0.2]
        if not gap or len(gap) > 6:
            return None
        resume = next(((h + 1) % 24 for h in gap if (h + 1) % 24 not in gap), None)
        if resume is None:
            return None
        ny18 = datetime.now(_ET).replace(hour=18, minute=0, second=0, microsecond=0)
        resume_utc = ny18.astimezone(timezone.utc).hour
        off_h = (resume - resume_utc) % 24
        if off_h > 14:
            off_h -= 24
        return off_h * 3600

    def _load_offset(self):
        try:
            with open(self.offset_file, encoding="utf-8") as f:
                d = json.load(f)
            if d.get("server") == self.account.get("server"):
                return int(d["offset_s"])
        except Exception:  # noqa: BLE001
            pass
        return None

    def _save_offset(self, off):
        if not self.offset_file:
            return
        try:
            with open(self.offset_file, "w", encoding="utf-8") as f:
                json.dump({"server": self.account.get("server"), "offset_s": off,
                           "salvo_em": datetime.now(timezone.utc).isoformat()}, f)
        except OSError:
            pass

    # --------------------------------------------------------------- dados

    def rates(self, tf, count=None, spread=False):
        """Barras [t, o, h, l, c, volume]. Intraday: t em UTC real. Diario: meia-noite UTC do dia do servidor.

        spread=True acrescenta o spread do candle em US$ (o campo `spread` do MT5, em pontos, vezes o ponto)."""
        if tf not in TF_NAMES:
            raise ValueError("timeframe sem suporte no MT5: %s" % tf)
        with self.lock:
            if not self.connected:
                raise Mt5Error("MetaTrader 5 não conectado: %s" % self.status)
            code = getattr(self.mt5, TF_NAMES[tf])
            want = count or TF_COUNT[tf]
            r = None
            # o terminal baixa o historico sob demanda na 1a vez: espera um pouco por ele. Se mesmo assim vier pouco,
            # e o que a corretora tem; esperar de novo a cada leitura so travaria as cotacoes.
            patient = time.time() - self._waited.get((self.symbol, tf), 0.0) > 600
            for i in range(4 if patient else 1):
                if i:
                    self.sleep(0.75)
                r = self.mt5.copy_rates_from_pos(self.symbol, code, 0, want)
                if r is not None and len(r) >= min(300, want):
                    break
            else:
                if patient:
                    self._waited[(self.symbol, tf)] = time.time()
            if r is None or len(r) == 0:
                why = self._err()
                if self.mt5.terminal_info() is None:
                    self._disconnect("conexão com o MetaTrader 5 perdida")
                raise Mt5Error("o MetaTrader 5 não devolveu candles de %s: %s" % (self.symbol, why))
            self._sample_tick()
            off = self.offset_s or 0
            point = self.spec.get("point") or 0.0
        out = []
        for x in r:
            t = int(x["time"])
            t = t - t % 86400 if tf == "1d" else t - off
            row = [t, float(x["open"]), float(x["high"]), float(x["low"]), float(x["close"]),
                   float(x["tick_volume"])]   # volume de ticks: o MT5 nao traz volume financeiro em CFD
            if spread:
                row.append(round(float(x["spread"]) * point, 6) if point else None)
            out.append(row)
        return merge_weekend(out) if tf == "1d" else out

    def _digits(self):
        """Casas decimais do simbolo (2 se ainda nao lidas): o spread e arredondado nelas, nao em 2 fixas."""
        d = self.spec.get("digits")
        return d if isinstance(d, int) and 0 <= d <= 8 else 2

    def quote(self):
        """Ultimo tick da corretora -> {bid, ask, last, spread, time_utc, time_server}. So leitura."""
        with self.lock:
            if not self.connected:
                raise Mt5Error("MetaTrader 5 não conectado: %s" % self.status)
            if not self._sample_tick() and self.last_quote is None:
                if self.mt5.terminal_info() is None:
                    self._disconnect("conexão com o MetaTrader 5 perdida")
                raise Mt5Error("o MetaTrader 5 não devolveu o tick de %s: %s" % (self.symbol, self._err()))
            q = dict(self.last_quote)
            off = self.offset_s or 0
            digits = self.spec.get("digits")
        if isinstance(digits, int) and 0 <= digits <= 8:      # os precos ja vem nessa precisao; so tira ruido de ponto flutuante
            for key in ("bid", "ask", "last"):
                if q[key] is not None:
                    q[key] = round(q[key], digits)
        bid, ask = q["bid"], q["ask"]
        nd = self._digits()
        q["spread"] = round(ask - bid, nd) if bid and ask and ask > bid else None
        q["mid"] = round((bid + ask) / 2.0, nd + 1) if bid and ask else (bid or ask or q["last"])
        q["time_utc"] = q["time_server"] - off
        q["time_utc_ms"] = q["time_msc"] - off * 1000
        return q

    def tick_stats(self, seconds=300):
        """Ticks dos ultimos `seconds` (copy_ticks_range): quantos foram e como andou o spread."""
        with self.lock:
            fn = getattr(self.mt5, "copy_ticks_range", None) if self.connected else None
            if fn is None or not self.last_tick_server:
                return None
            end = self.last_tick_server + 1      # horario do servidor, como o terminal guarda
            try:
                ticks = fn(self.symbol, end - seconds, end, getattr(self.mt5, "COPY_TICKS_INFO", 1))
            except Exception:  # noqa: BLE001
                return None
        if ticks is None or len(ticks) == 0:
            return None
        spreads = [float(t["ask"]) - float(t["bid"]) for t in ticks if float(t["ask"]) > float(t["bid"]) > 0]
        if not spreads:
            return None
        nd = self._digits()
        return {"ticks": int(len(ticks)), "seconds": seconds, "spread_avg": round(sum(spreads) / len(spreads), nd + 1),
                "spread_max": round(max(spreads), nd), "spread_min": round(min(spreads), nd)}

    def health(self, now=None, market_open=True):
        """Em que pe esta a conexao e se os precos servem para analise em tempo real."""
        now = time.time() if now is None else now
        last = self.last_tick_server - (self.offset_s or 0) if self.connected and self.last_tick_server else None
        age = None if last is None else max(0.0, now - last)
        if self.available is False:
            phase, text = "sem_pacote", "A integração com o MetaTrader 5 não está instalada neste computador."
        elif not self.connected and self.first_try:
            phase, text = "conectando", "Procurando o MetaTrader 5 neste computador."
        elif not self.connected:
            phase, text = "desconectado", "MetaTrader 5 desconectado: %s." % self.status
        elif self.server_connected is False:
            phase, text = "sem_servidor", "O MetaTrader 5 está aberto, mas sem conexão com o servidor da corretora."
        elif not market_open:
            phase, text = "mercado_fechado", "Mercado fechado: os preços são os do último negócio."
        elif age is None or age > self.STALE_S:
            wait = "ainda sem tick" if age is None else "último tick há %d s" % age
            phase, text = "sem_ticks", "Mercado aberto, mas o MetaTrader 5 não recebe preços novos (%s)." % wait
        else:
            phase, text = "ao_vivo", "Preços ao vivo da corretora."
        return {"phase": phase, "live": phase == "ao_vivo", "usable": phase in ("ao_vivo", "mercado_fechado"),
                "text": text, "tick_age_s": None if age is None else round(age, 1),
                "since": self.since, "lost_at": self.lost_at}

    def state(self):
        return {
            "terminal": dict(self.terminal) if self.connected else {}, "spec": dict(self.spec) if self.connected else {},
            "account_mode": self.account.get("mode") if self.connected else None,
            "available": self.available, "connected": self.connected, "status": self.status,
            "symbol": self.symbol if self.connected else None, "description": self.symbol_desc,
            "server": self.account.get("server"), "company": self.account.get("company"),
            "demo": self.account.get("demo"), "server_connected": self.server_connected,
            "utc_offset_h": None if self.offset_s is None else round(self.offset_s / 3600, 2),
            "offset_source": self.offset_src,
            "spread": self.spread if self.connected else None,
            "last_tick_utc": (self.last_tick_server - (self.offset_s or 0)
                              if self.connected and self.last_tick_server else None),
        }
