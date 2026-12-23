"""
Estrutura de mercado e liquidez (conceitos de SMC) sobre barras [t, o, h, l, c, v].

Tudo aqui e DESCRITIVO: registra o que o preco fez (rompeu, varreu um nivel, voltou).
Nao afirma intencao de ninguem e nao preve nada por si so.

Nada olha para o futuro: a analise percorre as barras uma vez, da mais antiga para
a mais nova, e cada evento guarda o indice da barra em que passou a ser conhecido.
Isso permite testar os mesmos criterios no historico sem trapaca.

Vocabulario usado nos resultados
  nivel de liquidez  regiao logo alem de um topo/fundo relevante, onde costumam
                     ficar stops e ordens de rompimento ('above' = acima de topos,
                     'below' = abaixo de fundos)
  varredura (sweep)  o preco passa do nivel so com o pavio e fecha de volta
  falso rompimento   o preco chega a FECHAR alem do nivel e depois fecha de volta
  bull trap          armadilha acima de um topo (induz compra; expectativa de queda)
  bear trap          armadilha abaixo de um fundo (induz venda; expectativa de alta)
  BOS                rompimento de estrutura a favor da tendencia (fechamento)
  CHOCH              rompimento contra a tendencia vigente (mudanca de carater)
  order block        ultimo candle contrario antes do impulso que rompeu a estrutura
  FVG                lacuna entre a maxima de um candle e a minima do segundo seguinte
"""

import collections
import math

from marketcal import session_of, trading_day, trading_week

PARAMS = {
    "swing_k": 5,          # barras de cada lado para um topo/fundo contar como relevante
    "eq_tol": 0.10,        # x ATR: topos/fundos "iguais" (mesma regiao de liquidez)
    "pierce_eps": 0.03,    # x ATR: perfuracao minima para contar como varredura
    "max_pen": 1.5,        # x ATR: alem disso e rompimento de verdade, nao armadilha
    "max_exc": 4,          # barras alem do nivel antes de considerar rompimento sustentado
    "max_wait": 8,         # barras, depois do retorno, para a confirmacao aparecer
    "min_score": 45,       # evidencia minima (0-100) para chamar de possivel armadilha
    "fvg_min": 0.15,       # x ATR: tamanho minimo de uma FVG
    "ob_disp": 1.0,        # x ATR: deslocamento minimo do impulso para marcar order block
    "level_max_age": 500,  # barras: niveis mais antigos saem da lista ativa
    "trap_keep": 40,       # barras que uma armadilha confirmada continua em destaque
    "stop_buffer": 0.10,   # x ATR: folga do stop alem do extremo da armadilha
}


# ------------------------------------------------------------------ utilitarios

def atr_list(bars, n=14):
    """ATR igual ao do MetaTrader 5: media SIMPLES da amplitude verdadeira das ultimas n barras.

    E a conta do indicador ATR padrao do terminal (ATR.mq5), que nao usa a suavizacao de Wilder.
    None nas primeiras n barras.
    """
    out = [None] * len(bars)
    if len(bars) <= n:
        return out
    trs = [0.0]
    for i in range(1, len(bars)):
        h, l, pc = bars[i][2], bars[i][3], bars[i - 1][4]
        trs.append(max(h, pc) - min(l, pc))
    s = sum(trs[1:n + 1])
    out[n] = s / n
    for i in range(n + 1, len(bars)):
        s += trs[i] - trs[i - n]
        out[i] = s / n
    return out


def ema_list(values, n):
    k = 2.0 / (n + 1)
    out, e = [], None
    for x in values:
        e = x if e is None else x * k + e * (1 - k)
        out.append(e)
    return out


def find_swings(bars, k=5):
    """Topos e fundos fractais.

    Topo: maxima maior que as k anteriores e nao superada nas k seguintes.
    Cada pivo so e conhecido k barras depois (campo 'known').
    """
    out, n = [], len(bars)
    for i in range(k, n - k):
        hi, lo = bars[i][2], bars[i][3]
        if all(hi > bars[j][2] for j in range(i - k, i)) and all(hi >= bars[j][2] for j in range(i + 1, i + k + 1)):
            out.append({"i": i, "t": bars[i][0], "price": hi, "kind": "H", "known": i + k})
        if all(lo < bars[j][3] for j in range(i - k, i)) and all(lo <= bars[j][3] for j in range(i + 1, i + k + 1)):
            out.append({"i": i, "t": bars[i][0], "price": lo, "kind": "L", "known": i + k})
    out.sort(key=lambda s: (s["known"], s["i"]))
    return out


def rel_volume(bars, tf):
    """Volume de cada barra dividido pelo volume tipico do mesmo horario (ultimos 20 pregoes).

    -> lista com None onde nao ha base suficiente; None (no lugar da lista) se a
    fonte nao traz volume utilizavel.
    """
    vols = [(b[5] if len(b) > 5 and b[5] else 0.0) for b in bars]
    if sum(1 for v in vols[-300:] if v > 0) < 60:
        return None
    out = [None] * len(bars)
    hist = collections.defaultdict(lambda: collections.deque(maxlen=20))
    last20 = collections.deque(maxlen=20)
    for i, b in enumerate(bars):
        v = vols[i]
        slot = 0 if tf == "1d" else (b[0] % 86400) // 900
        ref = hist[slot]
        base = None
        if len(ref) >= 5:
            base = sum(ref) / len(ref)
        elif len(last20) >= 10:
            base = sum(last20) / len(last20)
        if base and base > 0 and v > 0:
            out[i] = v / base
        if v > 0:
            ref.append(v)
            last20.append(v)
    return out


def reference_levels(bars, tf, ref_bars=None):
    """Maxima/minima do dia e da semana anteriores e da sessao asiatica do dia.

    -> lista de {price, side, label, known, expire}: indices da barra em que o
    nivel passa a valer e em que deixa de valer.

    ref_bars: barras de um periodo maior (1 hora) com dias e semanas completos. Sem elas
    os extremos sao medidos nas proprias `bars` - errado quando a janela e curta (em 1 ou
    5 minutos ela nao contem o dia ou a semana anterior inteiros).
    """
    if tf == "1d" or not bars:
        return []
    src = ref_bars if ref_bars else bars
    day_hl, week_hl, asia = collections.OrderedDict(), collections.OrderedDict(), {}
    open_asia = {}
    for b in src:                         # extremos por dia e por semana, na fonte de referencia
        day = trading_day(b[0])
        for store, key in ((day_hl, day), (week_hl, trading_week(b[0]))):
            d = store.get(key)
            if d is None:
                store[key] = [b[2], b[3]]
            else:
                d[0], d[1] = max(d[0], b[2]), min(d[1], b[3])
        if day in asia:
            continue                      # sessao asiatica desse dia ja terminou
        if session_of(b[0]) == "asia":
            cur = open_asia.get(day)
            open_asia[day] = [b[2], b[3]] if cur is None else [max(cur[0], b[2]), min(cur[1], b[3])]
        elif day in open_asia:
            asia[day] = (open_asia[day][0], open_asia[day][1], b[0])      # (max, min, fim da sessao)
        else:
            asia[day] = None              # o dia comecou depois da sessao asiatica: sem faixa
    days, weeks = collections.OrderedDict(), collections.OrderedDict()
    for i, b in enumerate(bars):          # onde cada dia e cada semana comecam e terminam nas barras analisadas
        for store, key in ((days, trading_day(b[0])), (weeks, trading_week(b[0]))):
            d = store.get(key)
            if d is None:
                store[key] = [i, i]
            else:
                d[1] = i
    out = []
    if tf in ("1m", "5m", "15m", "1h"):
        order = list(day_hl)
        for day, (first, last) in days.items():
            k = order.index(day) if day in day_hl else -1
            if k > 0:
                hi, lo = day_hl[order[k - 1]]
                out.append({"price": hi, "side": "above", "label": "PDH", "known": first, "expire": last + 1})
                out.append({"price": lo, "side": "below", "label": "PDL", "known": first, "expire": last + 1})
            rng = asia.get(day)
            if rng:                       # faixa da sessao asiatica, valida do fim dela ate o fim do pregao
                known = next((i for i in range(first, last + 1) if bars[i][0] >= rng[2]), None)
                if known is not None:
                    out.append({"price": rng[0], "side": "above", "label": "Ásia máx", "known": known, "expire": last + 1})
                    out.append({"price": rng[1], "side": "below", "label": "Ásia mín", "known": known, "expire": last + 1})
    order = list(week_hl)
    for week, (first, last) in weeks.items():
        k = order.index(week) if week in week_hl else -1
        if k > 0:
            hi, lo = week_hl[order[k - 1]]
            out.append({"price": hi, "side": "above", "label": "PWH", "known": first, "expire": last + 1})
            out.append({"price": lo, "side": "below", "label": "PWL", "known": first, "expire": last + 1})
    out.sort(key=lambda x: x["known"])
    return out


def _clip(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


# ----------------------------------------------------------------------- motor

class Engine:
    """Percorre as barras uma vez e registra estrutura, liquidez, zonas e armadilhas."""

    def __init__(self, bars, tf="1h", params=None, extra_levels=None, ref_bars=None):
        self.bars = bars
        self.tf = tf
        self.p = dict(PARAMS)
        if params:
            self.p.update(params)
        self.atr = atr_list(bars)
        self.rvol = rel_volume(bars, tf)
        self.swings = find_swings(bars, self.p["swing_k"])
        self.extra = (reference_levels(bars, tf, ref_bars) if extra_levels is None
                      else sorted(extra_levels, key=lambda x: x["known"]))
        self.levels = []        # niveis de liquidez ainda nao varridos
        self.all_levels = []
        self.traps = []         # armadilhas em andamento
        self.all_traps = []
        self.events = []        # BOS / CHOCH
        self.obs = []           # order blocks
        self.fvgs = []
        self.trend = None
        self.last_h = None
        self.last_l = None
        self._next_id = 1

    # -------------------------------------------------------------- niveis

    def _add_level(self, price, side, kind, label, i0, known, expire=None, a=None):
        """Cria o nivel, ou junta a um ja existente no mesmo preco e lado.

        Um nivel de referencia (PDH, PWH, faixa da Asia) vale por um periodo; quando
        coincide com um topo/fundo, o rotulo de referencia e guardado com a propria
        validade e o nivel continua existindo como topo/fundo depois dela.
        """
        if a:
            for lv in self.levels:
                if lv["side"] == side and abs(lv["price"] - price) <= 0.05 * a:
                    if kind == "ref":
                        lv["refs"].append((label, expire))
                    elif lv["kind"] == "ref":       # surgiu um topo/fundo onde so havia referencia
                        lv["kind"], lv["label"], lv["expire"] = kind, label, None
                        lv["i0"], lv["t0"] = i0, self.bars[i0][0]
                    return lv
        lv = {"id": self._next_id, "price": price, "side": side, "kind": kind, "label": label, "touches": 1,
              "i0": i0, "t0": self.bars[i0][0], "known": known, "expire": expire, "swept": False, "i_swept": None,
              "refs": [(label, expire)] if kind == "ref" else []}
        self._next_id += 1
        self.levels.append(lv)
        self.all_levels.append(lv)
        return lv

    @staticmethod
    def level_view(lv, n):
        """(tipo, rotulo) do nivel na barra n, considerando so as referencias ainda validas."""
        refs = []
        for label, expire in lv["refs"]:
            if (expire is None or n < expire) and label not in refs:
                refs.append(label)
        if refs:
            return "ref", " / ".join(refs)
        if lv["kind"] == "ref":
            return "ref", lv["label"]
        return lv["kind"], lv["label"]

    def _on_swing(self, s, a):
        side = "above" if s["kind"] == "H" else "below"
        tol = self.p["eq_tol"] * a
        for lv in self.levels:
            if lv["side"] == side and lv["kind"] != "ref" and abs(lv["price"] - s["price"]) <= tol:
                lv["touches"] += 1
                lv["kind"] = "eq"
                lv["label"] = "EQH" if side == "above" else "EQL"
                lv["price"] = max(lv["price"], s["price"]) if side == "above" else min(lv["price"], s["price"])
                return
        self._add_level(s["price"], side, "swing", "Topo" if side == "above" else "Fundo", s["i"], s["known"], a=a)

    # ---------------------------------------------------------- armadilhas

    def _open_trap(self, lv, n):
        b = self.bars[n]
        up = lv["side"] == "above"
        kind, label = self.level_view(lv, n)
        tr = {
            "id": self._next_id, "side": "bull_trap" if up else "bear_trap", "dir": "down" if up else "up",
            "level": lv["price"], "level_label": label, "level_kind": kind, "touches": lv["touches"],
            "i_level": lv["i0"], "t_level": lv["t0"], "level_age": n - lv["i0"],
            "i_start": n, "t_start": b[0], "extreme": b[2] if up else b[3], "i_extreme": n,
            "inner": b[3] if up else b[2],      # extremo do lado de dentro durante a excursao
            "closes_beyond": 0, "state": "excursion", "kind": None,
            "i_reclaim": None, "confirm": None, "invalid": None, "i_confirm": None, "i_end": None,
            "target": None, "stop": None, "score": None, "evidence": [], "hit_target": False, "swept_count": 1,
        }
        self._next_id += 1
        self.traps.append(tr)
        self.all_traps.append(tr)
        return tr

    def _score_trap(self, tr, n, a):
        """Pontua as evidencias objetivas (0-100) e descreve cada uma."""
        up = tr["side"] == "bull_trap"
        ev = []
        # 1) qualidade do nivel
        q_level = 0.4
        if tr["level_kind"] == "eq":
            q_level += 0.3
            ev.append("nível com %d %s iguais" % (tr["touches"], "topos" if up else "fundos"))
        elif tr["level_kind"] == "ref":
            q_level += 0.3
            ev.append("nível de referência (%s)" % tr["level_label"])
        else:
            ev.append("%s relevante anterior" % ("topo" if up else "fundo"))
        if tr["level_age"] >= 20:
            q_level += 0.2
        if tr.get("swept_count", 1) > 1:
            q_level += 0.1
            ev.append("varreu %d níveis de uma vez" % tr["swept_count"])
        q_level = min(q_level, 1.0)
        # 2) rejeicao: onde o preco fechou em relacao ao percurso da excursao
        span = abs(tr["extreme"] - tr["inner"])
        close = self.bars[n][4]
        q_rej = _clip(abs(tr["extreme"] - close) / span) if span > 0 else 0.0
        ev.append("fechou devolvendo %d%% do movimento" % round(q_rej * 100))
        # 3) profundidade da perfuracao
        pen = abs(tr["extreme"] - tr["level"]) / a
        if pen < 0.1:
            q_depth = _clip((pen - self.p["pierce_eps"]) / (0.1 - self.p["pierce_eps"]))
        elif pen <= 0.8:
            q_depth = 1.0
        else:
            q_depth = _clip((self.p["max_pen"] - pen) / (self.p["max_pen"] - 0.8))
        ev.append("passou %s ATR do nível" % ("%.2f" % pen).replace(".", ","))
        # 4) rapidez do retorno
        dur = n - tr["i_start"]
        q_speed = {0: 1.0, 1: 0.8, 2: 0.6, 3: 0.4}.get(dur, 0.2)
        ev.append("voltou na mesma barra" if dur == 0 else "voltou em %d barra%s" % (dur, "" if dur == 1 else "s"))
        parts = [(q_level, 0.30), (q_rej, 0.25), (q_depth, 0.20), (q_speed, 0.10)]
        # 5) volume (so quando a fonte traz volume)
        rv = self.rvol[tr["i_extreme"]] if self.rvol else None
        if rv is not None:
            q_vol = _clip((rv - 0.8) / 1.2)
            parts.append((q_vol, 0.15))
            ev.append("volume %s× o normal do horário" % ("%.1f" % rv).replace(".", ","))
        wsum = sum(w for _, w in parts)
        tr["score"] = int(round(100 * sum(q * w for q, w in parts) / wsum))
        tr["evidence"] = ev
        tr["rvol"] = None if rv is None else round(rv, 2)
        tr["pen_atr"] = round(pen, 2)

    def _step_trap(self, tr, n, a):
        b = self.bars[n]
        up = tr["side"] == "bull_trap"
        hi, lo, close = b[2], b[3], b[4]
        st = tr["state"]
        if st == "excursion":
            if up:
                if hi > tr["extreme"]:
                    tr["extreme"], tr["i_extreme"] = hi, n
                tr["inner"] = min(tr["inner"], lo)
                beyond = close > tr["level"]
            else:
                if lo < tr["extreme"]:
                    tr["extreme"], tr["i_extreme"] = lo, n
                tr["inner"] = max(tr["inner"], hi)
                beyond = close < tr["level"]
            if beyond:
                tr["closes_beyond"] += 1
            pen = abs(tr["extreme"] - tr["level"])
            if pen > self.p["max_pen"] * a:
                tr["state"], tr["i_end"] = "breakout", n          # foi longe demais: rompimento de verdade
            elif not beyond:
                tr["i_reclaim"] = n
                tr["kind"] = "sweep" if tr["closes_beyond"] == 0 else "fakeout"
                tr["confirm"], tr["invalid"] = tr["inner"], tr["extreme"]
                buf = self.p["stop_buffer"] * a
                tr["stop"] = tr["extreme"] + buf if up else tr["extreme"] - buf
                self._score_trap(tr, n, a)
                tr["trend_at_reclaim"] = self.trend       # tendencia da estrutura quando o preco voltou
                tr["state"] = "forming" if tr["score"] >= self.p["min_score"] else "weak"
                if tr["state"] == "weak":
                    tr["i_end"] = n                                # evidencia insuficiente: movimento comum
            elif n - tr["i_start"] >= self.p["max_exc"]:
                tr["state"], tr["i_end"] = "breakout", n          # sustentou alem do nivel
        elif st == "forming":
            if (close < tr["confirm"]) if up else (close > tr["confirm"]):
                tr["state"], tr["i_confirm"] = "confirmed", n
                tr["trend_at_confirm"] = self.trend
                tr["target"] = self._nearest_level("below" if up else "above", close, tr)
            elif (close > tr["invalid"]) if up else (close < tr["invalid"]):
                tr["state"], tr["i_end"] = "invalidated", n       # passou do extremo: o rompimento era real
            elif n - tr["i_reclaim"] >= self.p["max_wait"]:
                tr["state"], tr["i_end"] = "expired", n           # sem continuacao
        elif st == "confirmed":
            if (close > tr["invalid"]) if up else (close < tr["invalid"]):
                tr["state"], tr["i_end"] = "failed", n
            else:
                if tr["target"] is not None and ((lo <= tr["target"]) if up else (hi >= tr["target"])):
                    tr["hit_target"] = True
                if n - tr["i_confirm"] >= self.p["trap_keep"]:
                    tr["state"], tr["i_end"] = "done", n

    def _nearest_level(self, side, price, tr):
        """Primeiro objetivo: liquidez oposta mais proxima; sem ela, projecao do percurso da armadilha."""
        cands = [lv["price"] for lv in self.levels if lv["side"] == side and
                 ((lv["price"] < price) if side == "below" else (lv["price"] > price))]
        if cands:
            return max(cands) if side == "below" else min(cands)
        span = abs(tr["extreme"] - tr["confirm"])
        return tr["confirm"] - span if side == "below" else tr["confirm"] + span

    # ------------------------------------------------------------- zonas

    def _order_block(self, ev, n, a):
        bars = self.bars
        up = ev["dir"] == "up"
        s = ev["swing_i"]
        if n - s < 2:
            return
        rng = range(s + 1, n + 1)
        m = min(rng, key=lambda j: bars[j][3]) if up else max(rng, key=lambda j: bars[j][2])
        disp = (bars[n][4] - bars[m][3]) if up else (bars[m][2] - bars[n][4])
        if disp < self.p["ob_disp"] * a:
            return
        j = m
        for q in range(m, max(m - 6, 0), -1):   # ultimo candle contrario antes do impulso
            if (bars[q][4] < bars[q][1]) if up else (bars[q][4] > bars[q][1]):
                j = q
                break
        self.obs.append({"dir": "bull" if up else "bear", "lo": bars[j][3], "hi": bars[j][2], "i": j, "t": bars[j][0],
                         "known": n, "state": "ativo", "event": ev["type"], "i_end": None})

    def _update_zones(self, n):
        b = self.bars[n]
        hi, lo, close = b[2], b[3], b[4]
        for ob in self.obs:
            if ob["state"] == "invalido" or ob["known"] >= n:
                continue
            if ob["dir"] == "bull":
                if close < ob["lo"]:
                    ob["state"], ob["i_end"] = "invalido", n
                elif lo <= ob["hi"]:
                    ob["state"] = "testado"
            else:
                if close > ob["hi"]:
                    ob["state"], ob["i_end"] = "invalido", n
                elif hi >= ob["lo"]:
                    ob["state"] = "testado"
        for g in self.fvgs:
            if g["fill"] >= 1.0 or g["known"] >= n:
                continue
            size = g["hi"] - g["lo"]
            if g["dir"] == "bull":
                g["fill"] = max(g["fill"], _clip((g["hi"] - lo) / size))
            else:
                g["fill"] = max(g["fill"], _clip((hi - g["lo"]) / size))
            if g["fill"] >= 1.0:
                g["i_end"] = n

    # --------------------------------------------------------------- laco

    def run(self, upto=None):
        bars, p = self.bars, self.p
        n_bars = len(bars) if upto is None else min(len(bars), upto)
        sp = ep = 0
        for n in range(n_bars):
            b = bars[n]
            a = self.atr[n] or max(b[2] - b[3], 1e-9)
            eps = max(p["pierce_eps"] * a, 1e-9)
            # 1) topos/fundos que passam a ser conhecidos nesta barra
            while sp < len(self.swings) and self.swings[sp]["known"] <= n:
                s = self.swings[sp]
                sp += 1
                if s["kind"] == "H":
                    self.last_h = s
                else:
                    self.last_l = s
                self._on_swing(s, a)
            # 2) niveis de referencia (dia/semana anteriores, sessao asiatica)
            while ep < len(self.extra) and self.extra[ep]["known"] <= n:
                x = self.extra[ep]
                ep += 1
                self._add_level(x["price"], x["side"], "ref", x["label"], x["known"], x["known"], x.get("expire"), a=a)
            # 3) FVG formada pelos tres ultimos candles
            if n >= 2:
                gap_up, gap_dn = b[3] - bars[n - 2][2], bars[n - 2][3] - b[2]
                if gap_up >= p["fvg_min"] * a:
                    self.fvgs.append({"dir": "bull", "lo": bars[n - 2][2], "hi": b[3], "i": n - 1, "t": bars[n - 1][0],
                                      "known": n, "fill": 0.0, "i_end": None})
                elif gap_dn >= p["fvg_min"] * a:
                    self.fvgs.append({"dir": "bear", "lo": b[2], "hi": bars[n - 2][3], "i": n - 1, "t": bars[n - 1][0],
                                      "known": n, "fill": 0.0, "i_end": None})
            # 4) niveis perfurados por esta barra abrem uma possivel armadilha
            keep, hit = [], {"above": [], "below": []}
            for lv in self.levels:
                if lv["expire"] is not None and n >= lv["expire"]:
                    continue
                if n - lv["i0"] > p["level_max_age"]:
                    continue
                pierced = (b[2] > lv["price"] + eps) if lv["side"] == "above" else (b[3] < lv["price"] - eps)
                if pierced and n >= lv["known"]:
                    lv["swept"], lv["i_swept"] = True, n
                    hit[lv["side"]].append(lv)
                else:
                    keep.append(lv)
            self.levels = keep
            for side, group in hit.items():
                if group:   # varrer varios niveis de uma vez e um evento so, medido pelo nivel mais externo
                    outer = max(group, key=lambda x: x["price"]) if side == "above" else min(group, key=lambda x: x["price"])
                    tr = self._open_trap(outer, n)
                    tr["swept_count"] = len(group)
                    if tr["level_kind"] != "ref":      # se algum dos niveis varridos era de referencia, registra
                        views = [self.level_view(g, n) for g in group]
                        ref = next((lab for kd, lab in views if kd == "ref"), None)
                        if ref:
                            tr["level_kind"], tr["level_label"] = "ref", ref
            # 5) acompanha as armadilhas em andamento (inclusive as abertas agora)
            for tr in self.traps:
                self._step_trap(tr, n, a)
            self.traps = [tr for tr in self.traps if tr["state"] in ("excursion", "forming", "confirmed")]
            # 6) estrutura pelo fechamento
            ev = None
            if self.last_h is not None and b[4] > self.last_h["price"]:
                ev = {"type": "BOS" if self.trend in ("up", None) else "CHOCH", "dir": "up", "i": n, "t": b[0],
                      "level": self.last_h["price"], "swing_i": self.last_h["i"], "swing_t": self.last_h["t"]}
                self.trend, self.last_h = "up", None
            elif self.last_l is not None and b[4] < self.last_l["price"]:
                ev = {"type": "BOS" if self.trend in ("down", None) else "CHOCH", "dir": "down", "i": n, "t": b[0],
                      "level": self.last_l["price"], "swing_i": self.last_l["i"], "swing_t": self.last_l["t"]}
                self.trend, self.last_l = "down", None
            if ev:
                self.events.append(ev)
                self._order_block(ev, n, a)
            # 7) zonas testadas / preenchidas
            self._update_zones(n)
        self.n = n_bars
        return self


# --------------------------------------------------------------- resultado

TRAP_KIND = {"sweep": "varredura de liquidez", "fakeout": "falso rompimento"}


def trap_title(tr):
    """Nome legivel: lado da armadilha + como o preco passou do nivel.

    varredura (so o pavio passou e a barra fechou de volta) = liquidity sweep / stop hunt
    falso rompimento (fechou alem e depois voltou)          = fakeout / false breakout
    """
    side = "Bull trap" if tr["side"] == "bull_trap" else "Bear trap"
    how = "falso rompimento (fakeout)" if tr["kind"] == "fakeout" else "varredura de liquidez (stop hunt)"
    return "%s · %s" % (side, how)


def support_resistance(bars, swings, last_close, a, lookback=400, tol=0.25, top=3, max_width=0.6):
    """Agrupa topos e fundos proximos em regioes; devolve as mais proximas acima e abaixo do preco.

    Uma regiao tem no maximo max_width x ATR de largura: sem esse limite, pontos encadeados a menos
    de tol x ATR um do outro formavam uma "regiao" de varios ATR, com um preco medio enganoso.
    """
    n = len(bars)
    pts = sorted((s["price"], s["i"]) for s in swings if s["i"] >= n - lookback)
    clusters, cur = [], []
    for price, i in pts:
        if cur and (price - cur[-1][0] > tol * a or price - cur[0][0] > max_width * a):
            clusters.append(cur)
            cur = []
        cur.append((price, i))
    if cur:
        clusters.append(cur)
    zones = [{"price": sum(x for x, _ in c) / len(c), "touches": len(c), "i_last": max(i for _, i in c),
              "t_last": bars[max(i for _, i in c)][0], "lo": min(x for x, _ in c), "hi": max(x for x, _ in c)}
             for c in clusters]
    res = sorted((z for z in zones if z["price"] > last_close), key=lambda z: z["price"])[:top]
    sup = sorted((z for z in zones if z["price"] <= last_close), key=lambda z: -z["price"])[:top]
    return {"res": res, "sup": sup}


def analyze(bars, tf="1h", params=None, closed_upto=None, ref_bars=None):
    """Analise completa para o painel.

    closed_upto: indice (exclusivo) ate onde as barras estao fechadas; eventos
    conhecidos em barras depois disso saem marcados como provisorios.
    """
    n = len(bars)
    if n < 60:
        return None
    eng = Engine(bars, tf, params, ref_bars=ref_bars).run()
    closed = n if closed_upto is None else closed_upto
    last = bars[-1]
    a = eng.atr[-1] or 0.0
    px = last[4]

    def r2(x):
        return None if x is None else round(float(x), 2)

    def lvl(lv):
        kind, label = Engine.level_view(lv, n - 1)
        return {"price": r2(lv["price"]), "side": lv["side"], "kind": kind, "label": label,
                "touches": lv["touches"], "t0": lv["t0"], "age": n - 1 - lv["i0"],
                "dist_atr": round((lv["price"] - px) / a, 2) if a else None}

    above = sorted((lv for lv in eng.levels if lv["side"] == "above" and lv["price"] > px), key=lambda x: x["price"])
    below = sorted((lv for lv in eng.levels if lv["side"] == "below" and lv["price"] < px), key=lambda x: -x["price"])

    traps = []
    for tr in eng.all_traps:
        st = tr["state"]
        recent_end = tr["i_end"] is not None and n - 1 - tr["i_end"] <= 12
        if st in ("forming", "confirmed") or (st in ("invalidated", "failed") and recent_end and tr["score"] is not None):
            known = tr["i_confirm"] if st == "confirmed" else (tr["i_end"] if st in ("invalidated", "failed") else tr["i_reclaim"])
            traps.append({
                "id": tr["id"], "side": tr["side"], "dir": tr["dir"], "kind": tr["kind"], "state": st,
                "title": trap_title(tr), "level": r2(tr["level"]), "level_label": tr["level_label"],
                "touches": tr["touches"], "t_level": tr["t_level"],
                "t_start": tr["t_start"], "t_extreme": bars[tr["i_extreme"]][0], "extreme": r2(tr["extreme"]),
                "t_reclaim": bars[tr["i_reclaim"]][0], "confirm": r2(tr["confirm"]), "invalid": r2(tr["invalid"]),
                "t_confirm": bars[tr["i_confirm"]][0] if tr["i_confirm"] is not None else None,
                "t_end": bars[tr["i_end"]][0] if tr["i_end"] is not None else None,
                "target": r2(tr["target"]), "stop": r2(tr["stop"]), "hit_target": tr["hit_target"],
                "score": tr["score"], "evidence": tr["evidence"], "rvol": tr.get("rvol"), "pen_atr": tr.get("pen_atr"),
                "age": n - 1 - (known if known is not None else tr["i_start"]),
                "provisional": known is not None and known >= closed,
            })
    traps.sort(key=lambda x: x["t_start"])

    span = 4.0 * a if a else float("inf")
    obs = [{"dir": o["dir"], "lo": r2(o["lo"]), "hi": r2(o["hi"]), "t": o["t"], "state": o["state"], "event": o["event"]}
           for o in eng.obs if o["state"] != "invalido" and min(abs(o["lo"] - px), abs(o["hi"] - px)) <= span][-6:]
    fvgs = [{"dir": g["dir"], "lo": r2(g["lo"]), "hi": r2(g["hi"]), "t": g["t"], "fill": min(round(g["fill"], 2), 0.99)}      # aberta nunca e 100%
            for g in eng.fvgs if g["fill"] < 1.0 and min(abs(g["lo"] - px), abs(g["hi"] - px)) <= span][-6:]

    events = [{"type": e["type"], "dir": e["dir"], "t": e["t"], "level": r2(e["level"]), "swing_t": e["swing_t"],
               "age": n - 1 - e["i"], "provisional": e["i"] >= closed} for e in eng.events[-8:]]
    last_ev = events[-1] if events else None
    run = 0
    for e in reversed(eng.events):
        if e["dir"] != eng.trend:
            break
        run += 1

    sh = next((s for s in reversed(eng.swings) if s["kind"] == "H"), None)
    sl = next((s for s in reversed(eng.swings) if s["kind"] == "L"), None)
    rng = None
    if sh and sl and sh["price"] > sl["price"]:
        pos = (px - sl["price"]) / (sh["price"] - sl["price"])
        rng = {"hi": r2(sh["price"]), "lo": r2(sl["price"]), "pos": round(pos, 2),
               "zone": "premium" if pos > 0.55 else ("desconto" if pos < 0.45 else "equilíbrio")}

    closes = [b[4] for b in bars]
    e50, e200 = ema_list(closes, 50)[-1], (ema_list(closes, 200)[-1] if n >= 200 else None)

    vol = {"available": eng.rvol is not None}
    if eng.rvol is not None:
        li = closed - 1 if 0 < closed <= n else n - 1
        vol.update({"rvol_last_closed": None if eng.rvol[li] is None else round(eng.rvol[li], 2),
                    "volume_last_closed": bars[li][5], "t": bars[li][0]})

    rej = []
    for i in range(max(n - 6, 1), n):
        b = bars[i]
        rgn = b[2] - b[3]
        ai = eng.atr[i] or 0
        if rgn <= 0 or not ai or rgn < 0.8 * ai:
            continue
        up_w, dn_w = (b[2] - max(b[1], b[4])) / rgn, (min(b[1], b[4]) - b[3]) / rgn
        if up_w >= 0.55:
            rej.append({"t": b[0], "dir": "down", "price": r2(b[2]), "wick": round(up_w, 2)})
        elif dn_w >= 0.55:
            rej.append({"t": b[0], "dir": "up", "price": r2(b[3]), "wick": round(dn_w, 2)})

    return {
        "tf": tf, "atr": r2(a), "price": r2(px), "last_time": last[0],
        "trend": {"dir": eng.trend, "run": run, "last": last_ev, "ema50": r2(e50), "ema200": r2(e200),
                  "above_ema50": px > e50, "above_ema200": None if e200 is None else px > e200},
        "events": events,
        "levels": {"above": [lvl(x) for x in above[:4]], "below": [lvl(x) for x in below[:4]]},
        "traps": traps,
        "order_blocks": obs, "fvgs": fvgs,
        "sr": {k: [{"price": r2(z["price"]), "touches": z["touches"], "t_last": z["t_last"]} for z in v]
               for k, v in support_resistance(bars, eng.swings, px, a or 1.0).items()},
        "range": rng, "volume": vol, "rejections": rej,
    }


def trend_of(bars, tf):
    """Resumo de tendencia de um periodo, para a confirmacao por multiplos timeframes."""
    if len(bars) < 60:
        return None
    eng = Engine(bars, tf).run()
    closes = [b[4] for b in bars]
    px = closes[-1]
    e50 = ema_list(closes, 50)[-1]
    last = eng.events[-1] if eng.events else None
    run = 0
    for e in reversed(eng.events):
        if e["dir"] != eng.trend:
            break
        run += 1
    return {"tf": tf, "dir": eng.trend, "run": run, "above_ema50": px > e50,
            "last_type": last["type"] if last else None, "last_t": last["t"] if last else None,
            "last_age": (len(bars) - 1 - last["i"]) if last else None}
