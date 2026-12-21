"""Indicadores classicos sobre as barras recebidas: EMA 20/50/200, RSI 14, ATR 14 e divergencias de RSI.

As formulas sao as mesmas dos indicadores padrao do MetaTrader 5 (media exponencial
iniciada no primeiro preco; RSI com a suavizacao de Wilder; ATR como media simples da
amplitude verdadeira), para os valores baterem com os do terminal quando as barras vem
da corretora.

Divergencia: o preco faz um topo mais alto e o RSI um topo mais baixo (de baixa), ou o
preco faz um fundo mais baixo e o RSI um fundo mais alto (de alta). So conta depois que
o segundo topo/fundo esta confirmado por barras fechadas - nada usa o futuro. E um sinal
de perda de forca, nao de reversao garantida.
"""

from structure import atr_list, ema_list, find_swings

RSI_HIGH, RSI_LOW = 70.0, 30.0


def rsi_list(closes, n=14):
    """RSI de Wilder; None enquanto nao ha n variacoes."""
    out = [None] * len(closes)
    if len(closes) <= n:
        return out
    gain = loss = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gain += max(d, 0.0)
        loss += max(-d, 0.0)
    gain, loss = gain / n, loss / n

    def value(g, l):
        if l > 0:
            return 100.0 - 100.0 / (1.0 + g / l)
        return 100.0 if g > 0 else 50.0

    out[n] = value(gain, loss)
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        gain = (gain * (n - 1) + max(d, 0.0)) / n
        loss = (loss * (n - 1) + max(-d, 0.0)) / n
        out[i] = value(gain, loss)
    return out


def divergences(bars, rsi, k=3, min_gap=5, max_gap=60, min_delta=2.0, upto=None):
    """Divergencias regulares entre preco e RSI em topos e fundos consecutivos.

    upto: so considera topos/fundos conhecidos ate esse indice (exclusivo) - barras fechadas.
    """
    n = len(bars) if upto is None else upto
    out = []
    for kind in ("H", "L"):
        pts = [s for s in find_swings(bars, k) if s["kind"] == kind and s["known"] < n and rsi[s["i"]] is not None]
        for a, b in zip(pts, pts[1:]):
            gap = b["i"] - a["i"]
            if not min_gap <= gap <= max_gap:
                continue
            ra, rb = rsi[a["i"]], rsi[b["i"]]
            if kind == "H" and b["price"] > a["price"] and rb < ra - min_delta and ra >= 55.0:
                side = "bear"
            elif kind == "L" and b["price"] < a["price"] and rb > ra + min_delta and ra <= 45.0:
                side = "bull"
            else:
                continue
            out.append({"type": side, "dir": "down" if side == "bear" else "up",
                        "t1": a["t"], "p1": round(a["price"], 2), "r1": round(ra, 1),
                        "t2": b["t"], "p2": round(b["price"], 2), "r2": round(rb, 1),
                        "known": b["known"], "t_known": bars[b["known"]][0], "age": len(bars) - 1 - b["known"]})
    out.sort(key=lambda d: d["known"])
    return out


def compute(bars, closed=None, series=True):
    """Resumo dos indicadores na ultima barra FECHADA, mais as series para o grafico."""
    n = len(bars)
    if n < 30:
        return None
    closed = n if closed is None else max(1, min(n, closed))
    last = closed - 1
    closes = [b[4] for b in bars]
    e20, e50 = ema_list(closes, 20), ema_list(closes, 50)
    e200 = ema_list(closes, 200) if n >= 200 else None
    rsi = rsi_list(closes, 14)
    atr = atr_list(bars, 14)
    px = closes[last]
    order = "misturadas"
    if e200 is not None:
        if e20[last] > e50[last] > e200[last]:
            order = "alta"
        elif e20[last] < e50[last] < e200[last]:
            order = "baixa"
    r = rsi[last]
    state = "neutro" if r is None else ("sobrecomprado" if r >= RSI_HIGH else ("sobrevendido" if r <= RSI_LOW else "neutro"))
    divs = [d for d in divergences(bars, rsi, upto=closed) if d["age"] <= 40][-3:]
    a = atr[last]
    out = {
        "t": bars[last][0], "price": round(px, 2),
        "ema20": round(e20[last], 2), "ema50": round(e50[last], 2),
        "ema200": None if e200 is None else round(e200[last], 2), "ema_order": order,
        "above": {"ema20": px > e20[last], "ema50": px > e50[last], "ema200": None if e200 is None else px > e200[last]},
        "rsi": None if r is None else round(r, 1), "rsi_state": state,
        "atr": None if not a else round(a, 2), "atr_pct": None if not a or not px else round(100.0 * a / px, 3),
        "divergences": divs,
    }
    if series:
        def rounded(xs, d=2):
            return [None if x is None else round(x, d) for x in xs]
        out["series"] = {"ema20": rounded(e20), "ema50": rounded(e50),
                         "ema200": None if e200 is None else rounded(e200), "rsi": rounded(rsi, 1)}
    return out
