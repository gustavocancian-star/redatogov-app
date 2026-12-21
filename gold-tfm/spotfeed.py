"""
Preco spot do ouro ao vivo (gold-api.com) e calculo do basis futuro - spot.

Por que existe: as cotacoes do futuro GC=F no Yahoo chegam com cerca de 10 minutos
de atraso. Comparar esse futuro atrasado com o spot de agora da um "basis" que
muda a cada minuto (ele carrega junto o movimento dos ultimos 10 minutos) e
desloca o grafico inteiro. Aqui o spot e amostrado em segundo plano para:

  1. calcular o basis com futuro e spot DO MESMO INSTANTE (e suavizar pela mediana);
  2. manter o ultimo candle atualizado ate agora, em vez de 10 minutos atras.

Com o MetaTrader 5 como fonte os precos sao so os da corretora: aqui o spot serve apenas
de referencia externa para CONFERIR o preco dela (nunca para substitui-lo ou corrigi-lo).
"""

import collections
import json
import statistics
import threading
import time
import urllib.request
from datetime import datetime, timezone

SPOT_URL = "https://api.gold-api.com/price/XAU"
UA = {"User-Agent": "Mozilla/5.0 (gold-tfm)"}


def _http_spot():
    with urllib.request.urlopen(urllib.request.Request(SPOT_URL, headers=UA), timeout=5) as r:
        d = json.loads(r.read())
    price = float(d["price"])
    t = time.time()
    try:  # usa o horario informado pela API quando ele e plausivel
        ts = datetime.strptime(d["updatedAt"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        if 0 <= t - ts < 120:
            t = ts
    except Exception:  # noqa: BLE001
        pass
    return t, price


class SpotFeed:
    PERIOD = 20        # segundos entre consultas
    KEEP = 45 * 60     # segundos de historico guardado
    IDLE = 180         # para de consultar se o painel ficar esse tempo sem pedir dados

    def __init__(self, fetch=None, is_open=None, clock=time.time):
        self.samples = collections.deque()   # (t, preco) com t crescente
        self.lock = threading.Lock()
        self.poll_lock = threading.Lock()    # uma consulta por vez; quem chega depois espera o resultado
        self.fetch = fetch or _http_spot
        self.is_open = is_open or (lambda t: True)
        self.clock = clock
        self.last_use = 0.0
        self.last_try = 0.0
        self.error = None
        self._thread = None

    # ------------------------------------------------------------ coleta

    def touch(self):
        """Avisa que o painel esta em uso; liga a coleta em segundo plano."""
        self.last_use = self.clock()
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="spot-feed", daemon=True)
            self._thread.start()

    def _loop(self):
        while True:
            now = self.clock()
            if now - self.last_use < self.IDLE and self.is_open(now):
                self.poll()
            time.sleep(self.PERIOD)

    def poll(self):
        with self.poll_lock:
            return self._poll()

    def _poll(self):
        self.last_try = self.clock()
        try:
            t, price = self.fetch()
        except Exception as e:  # noqa: BLE001
            self.error = e.__class__.__name__
            return False
        if not 200 < price < 100000:
            self.error = "preço fora do esperado"
            return False
        with self.lock:
            if not self.samples or t > self.samples[-1][0]:
                self.samples.append((t, price))
            while self.samples and self.samples[0][0] < t - self.KEEP:
                self.samples.popleft()
        self.error = None
        return True

    def ensure(self):
        """Garante uma amostra recente sem consultar mais de uma vez por PERIOD.

        Espera uma consulta que ja esteja em andamento (a coleta em segundo plano
        comeca junto com o primeiro pedido do painel) em vez de responder sem preco.
        """
        with self.poll_lock:
            now = self.clock()
            if self.samples and now - self.samples[-1][0] <= self.PERIOD:
                return
            # nunca mais de uma tentativa por PERIOD, mesmo sem amostra: com a rede fora,
            # cada tentativa custaria o tempo limite inteiro a todos os pedidos do painel
            if now - self.last_try >= self.PERIOD:
                self._poll()

    # ----------------------------------------------------------- consulta

    def latest(self, max_age=None):
        with self.lock:
            s = self.samples[-1] if self.samples else None
        if s is None or (max_age is not None and self.clock() - s[0] > max_age):
            return None
        return s

    def at(self, t, tol=40):
        """Preco spot no instante t (amostra mais proxima, a no maximo tol segundos)."""
        with self.lock:
            best = min(self.samples, key=lambda s: abs(s[0] - t), default=None)
        return best[1] if best is not None and abs(best[0] - t) <= tol else None

    def since(self, t):
        with self.lock:
            return [s for s in self.samples if s[0] > t]


class BasisEstimator:
    """Basis = futuro - spot, medido com os dois precos do mesmo instante."""
    MAX_SAVED_AGE = 5 * 86400   # um valor salvo vale por alguns dias (o basis muda devagar)
    MAX_JUMP = 10.0             # diferenca toleravel entre o valor salvo e a estimativa grosseira

    def __init__(self, spot, path=None, clock=time.time):
        self.spot = spot
        self.path = path
        self.clock = clock
        self.lock = threading.Lock()
        self.aligned = collections.deque(maxlen=30)   # (t do tick do futuro, basis)
        self.saved = self._load()
        self.rough = None                             # estimativa provisoria em uso

    @staticmethod
    def sane(basis, fut_price):
        return -0.005 * fut_price < basis < 0.03 * fut_price

    def observe(self, fut_price, fut_time):
        """Registra uma medida alinhada, se houver spot amostrado no instante do tick do futuro."""
        s = self.spot.at(fut_time)
        if s is None or not self.sane(fut_price - s, fut_price):
            return False
        with self.lock:
            if self.aligned and fut_time <= self.aligned[-1][0]:
                return False
            self.aligned.append((fut_time, fut_price - s))
            n = len(self.aligned)
        if n >= 5 and n % 5 == 0:
            self._save()
        return True

    def value(self, fut_price):
        """-> (basis, origem). origem: 'alinhado', 'salvo' ou 'provisório'; (None, None) sem spot."""
        with self.lock:
            vals = [b for _, b in self.aligned][-20:]
        if len(vals) >= 3:
            return statistics.median(vals), "alinhado"
        latest = self.spot.latest()
        rough = fut_price - latest[1] if latest is not None else None
        if rough is not None and not self.sane(rough, fut_price):
            rough = None
        if self.saved is not None and self.clock() - self.saved[1] < self.MAX_SAVED_AGE:
            if rough is None or abs(self.saved[0] - rough) <= self.MAX_JUMP:
                return self.saved[0], "salvo"
        if rough is not None:
            # a estimativa grosseira muda a cada consulta (carrega o movimento dos ultimos 10 min);
            # segura a primeira para o grafico nao tremer, e so troca se ela ficar claramente errada
            if self.rough is None or abs(rough - self.rough) > self.MAX_JUMP:
                self.rough = rough
            return self.rough, "provisório"
        return None, None

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            return float(d["basis"]), float(d["t"])
        except Exception:  # noqa: BLE001
            return None

    def _save(self):
        if not self.path:
            return
        with self.lock:
            vals = [b for _, b in self.aligned][-20:]
        if len(vals) < 5:
            return
        self.saved = (statistics.median(vals), self.clock())
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"basis": round(self.saved[0], 3), "t": self.saved[1]}, f)
        except OSError:
            pass
