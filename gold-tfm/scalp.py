"""
Scalp de US$ 8 no ouro: velocidade do mercado agora, laboratorio das regras do robo e relatorio do robo.

SO LEITURA E SO COM OS PRECOS DA CORRETORA. Usa os candles de 1 minuto do MetaTrader 5, com o spread
que o proprio MT5 informa em cada candle. Nao usa Yahoo nem outra fonte no lugar desses precos: sem o
MT5 conectado, esta parte do painel nao calcula nada. Nao envia ordem nenhuma.

As regras sao as mesmas do robo mt5/OURO_Scalper8.mq5. O teste tests/test_scalp.py compila a funcao
Sinal() do robo e confere, candle a candle, que ela decide igual a `sinais` daqui.

A simulacao segue o estudo ESTUDO_SCALP_8.md:
- sinal no fechamento do candle e entrada na abertura do seguinte;
- compra no ask, venda no bid, com o spread de cada candle;
- alvo e stop fixos em US$ de preco; se os dois cabem no mesmo candle, conta stop (pior caso);
- saida a mercado depois de 60 minutos ou 5 minutos antes da pausa;
- sem entrada nos 15 minutos depois da abertura, nos 30 antes da pausa e com spread acima de US$ 0,60;
- uma posicao por vez.
Os resultados sao em US$ de preco por onca: com 0,01 lote (1 onca), US$ 1 de preco = US$ 1.
"""
import csv
import glob
import math
import os

import numpy as np

ALVO = 8.0
STOPS = (5.0, 8.0, 12.0)
TEMPO_MAX = 60                 # minutos
SPREAD_MAX = 0.60              # o robo nao entra com spread maior
DESLIZ = 0.05                  # deslizamento nas saidas por stop e a mercado
ESTRESSE = 0.20                # spread a mais no cenario de estresse
GAP_S = 30 * 60                # lacuna que separa duas sessoes
APOS_ABERTURA_S = 15 * 60
ANTES_DO_FIM_S = 30 * 60
FECHAR_ANTES_S = 5 * 60
AQUECIMENTO = 1000             # candles iniciais so para as medias se firmarem
T_MIN = 3.0                    # 18 variantes testadas: com t >= 2, uma passaria por sorte cerca de 1 vez em 3
N_MIN = 100
DEMO_N_MIN = 200
CANDLES_LAB = 100000           # ~70 dias de M1 (o limite padrao de barras do MT5)

REGRAS = (
    (0, "Rompimento contrariado",
     "O candle fecha além da máxima (ou mínima) dos 60 anteriores e o robô entra CONTRA o rompimento, "
     "só a favor da EMA 200."),
    (1, "Rompimento seguido",
     "O candle fecha além da máxima (ou mínima) dos 60 anteriores e o robô entra A FAVOR do rompimento, "
     "só a favor da EMA 200."),
    (2, "Recuo na EMA",
     "Com a tendência da EMA 200, o preço toca a EMA 20 e fecha de volta a favor, além do candle anterior."),
    (3, "Exagero na Bollinger",
     "Com a tendência da EMA 200, o preço fecha fora da Bollinger (20, 3 desvios) contra ela: entra a favor da tendência."),
    (4, "Candle explosivo (seguir)",
     "Candle de amplitude 3 vezes o ATR(60) que fecha no extremo: entra na mesma direção."),
    (5, "Candle explosivo (contrariar)",
     "Candle de amplitude 3 vezes o ATR(60) que fecha no extremo: entra na direção contrária."),
)
# parametros padrao do robo (os mesmos inputs do OURO_Scalper8.mq5)
ROBO = {"regra": 0, "stop": 12.0, "candles": 60, "filtro": True, "ema": 20, "desvios": 3.0, "multiplo": 3.0}


# ------------------------------------------------------------------ indicadores (iguais aos do MT5)

def _ema(x, n):
    """EMA do MT5 (iMA, MODE_EMA): comeca no primeiro preco e segue a recursao."""
    a = 2.0 / (n + 1.0)
    out = np.empty(len(x))
    acc = None
    for i, v in enumerate(x.tolist()):
        acc = v if acc is None else v * a + acc * (1.0 - a)
        out[i] = acc
    return out


def _janela(x, n, fn):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = fn(np.lib.stride_tricks.sliding_window_view(x, n), axis=1)
    return out


def _antes(x, k=1):
    """x deslocado k candles para a direita (o valor de k candles antes)."""
    out = np.full(len(x), np.nan)
    if len(x) > k:
        out[k:] = x[:-k]
    return out


def campos(c, h, l, p=None):
    """Os numeros que o robo le do MT5 em cada candle fechado (struct Velas do .mq5)."""
    p = dict(ROBO, **(p or {}))
    c, h, l = (np.asarray(a, float) for a in (c, h, l))
    e200 = _ema(c, 200)
    media = _janela(c, 20, np.mean)
    dp = _janela(c, 20, np.std)                        # desvio populacional, como o iBands
    pc = np.r_[c[:1], c[:-1]]
    tr = np.maximum(h, pc) - np.minimum(l, pc)        # o primeiro vira maxima - minima, como no MT5
    atr = _janela(tr, 60, np.mean)                    # ATR do MT5: media simples do true range
    n = int(p["candles"])
    return {"c": c, "h": h, "l": l, "hAnt": _antes(h), "lAnt": _antes(l),
            "maxN": _antes(_janela(h, n, np.max)), "minN": _antes(_janela(l, n, np.min)),
            "ema200": e200, "ema200Ant": _antes(e200, 15), "emaRecuo": _ema(c, int(p["ema"])),
            "bandaSup": media + p["desvios"] * dp, "bandaInf": media - p["desvios"] * dp, "atrAnt": _antes(atr)}


def sinais(f, regra, filtro=True, multiplo=3.0):
    """+1 compra, -1 venda, 0 nada, candle a candle: a mesma conta da funcao Sinal() do robo."""
    with np.errstate(invalid="ignore"):
        alta = (f["c"] > f["ema200"]) & (f["ema200"] > f["ema200Ant"])
        baixa = (f["c"] < f["ema200"]) & (f["ema200"] < f["ema200Ant"])
        zero = np.zeros(len(f["c"]), bool)
        compra = venda = zero
        if regra in (0, 1):
            sobe, cai = f["c"] > f["maxN"], f["c"] < f["minN"]
            compra, venda = (sobe, cai) if regra == 1 else (cai, sobe)
            if filtro:
                compra, venda = compra & alta, venda & baixa
        elif regra == 2:
            e = f["emaRecuo"]
            compra = alta & (f["l"] <= e) & (f["c"] > e) & (f["c"] > f["hAnt"])
            venda = baixa & (f["h"] >= e) & (f["c"] < e) & (f["c"] < f["lAnt"])
        elif regra == 3:
            compra, venda = alta & (f["c"] < f["bandaInf"]), baixa & (f["c"] > f["bandaSup"])
        elif regra in (4, 5):
            amp = f["h"] - f["l"]
            grande = (f["atrAnt"] > 0) & (amp >= multiplo * f["atrAnt"])
            sobe = grande & ((f["c"] - f["l"]) >= 0.75 * amp)
            cai = grande & ((f["h"] - f["c"]) >= 0.75 * amp)
            compra, venda = (sobe, cai) if regra == 4 else (cai, sobe)
    s = np.zeros(len(f["c"]), np.int8)
    s[compra & ~venda] = 1
    s[venda & ~compra] = -1
    return s


# ------------------------------------------------------------------ simulacao

def preparar(bars, spreads=None):
    """bars: [t, o, h, l, c, ...] de M1 em ordem; spreads: US$ de spread por candle (o que o MT5 informa)."""
    a = np.asarray([b[:5] for b in bars], float)
    t = a[:, 0].astype(np.int64)
    B = {"t": t, "o": a[:, 1], "h": a[:, 2], "l": a[:, 3], "c": a[:, 4], "n": len(t)}
    sp = np.zeros(len(t)) if spreads is None else np.asarray(spreads, float)
    B["sp"] = np.where(np.isfinite(sp) & (sp >= 0), sp, 0.0)
    nova = np.r_[True, np.diff(t) > GAP_S] if len(t) else np.zeros(0, bool)
    sid = np.cumsum(nova) - 1
    primeiros = np.flatnonzero(nova)
    ultimos = np.r_[primeiros[1:] - 1, len(t) - 1] if len(t) else primeiros
    B["sessao"] = sid
    B["inicio"] = t[primeiros][sid] if len(t) else t
    B["fim"] = t[ultimos][sid] + 60 if len(t) else t
    # ultimo candle em que a posicao pode ficar aberta: fecha 5 minutos antes da pausa
    B["ultimo"] = np.searchsorted(t, B["fim"] - FECHAR_ANTES_S - 60, side="right") - 1 if len(t) else t
    return B


_TIPOS = np.dtype([("i", "i8"), ("k", "i8"), ("saida", "i8"), ("lado", "i1"), ("res", "f8"), ("tipo", "i1"),
                   ("t", "i8")])


def simular(B, sinal=None, alvo=ALVO, stop=8.0, extra=0.0, desliz=DESLIZ, tmax=TEMPO_MAX, a_partir=0,
            indices=None, lados=None, sobrepor=False):
    """Operacoes: res em US$ de preco por onca; tipo 1 = alvo, 2 = stop, 3 = a mercado (tempo ou pausa)."""
    t, o, h, l, c, n = B["t"], B["o"], B["h"], B["l"], B["c"], B["n"]
    sp0 = B["sp"]
    sp = sp0 + extra
    if indices is None:
        indices = np.flatnonzero(sinal != 0)
        indices = indices[indices >= a_partir]
        lados = sinal[indices]
    out = []
    prox = 0
    for i, lado in zip(np.asarray(indices).tolist(), np.asarray(lados).tolist()):
        if not sobrepor and i < prox:
            continue
        k = i + 1
        if k >= n or B["sessao"][k] != B["sessao"][i] or t[k] - t[i] > 300:
            continue
        if t[k] - B["inicio"][k] < APOS_ABERTURA_S or B["fim"][k] - t[k] < ANTES_DO_FIM_S or sp0[k] > SPREAD_MAX:
            continue
        ult = min(k + tmax - 1, int(B["ultimo"][k]))
        if ult < k:
            continue
        hh, ll, ss = h[k:ult + 1], l[k:ult + 1], sp[k:ult + 1]
        if lado > 0:
            e = o[k] + sp[k]
            bate_alvo, bate_stop = hh >= e + alvo, ll <= e - stop
        else:
            e = o[k]
            bate_alvo, bate_stop = ll + ss <= e - alvo, hh + ss >= e + stop
        qualquer = bate_alvo | bate_stop
        if qualquer.any():
            j = int(np.argmax(qualquer))
            saida = k + j
            if bate_stop[j]:
                tipo = 2
                ab = o[saida]
                if j > 0 and lado > 0 and ab <= e - stop:              # abriu alem do stop
                    res = ab - e - desliz
                elif j > 0 and lado < 0 and ab + sp[saida] >= e + stop:
                    res = e - (ab + sp[saida]) - desliz
                else:
                    res = -stop - desliz
            else:
                tipo, res = 1, alvo
        else:
            saida, tipo = ult, 3
            res = (c[ult] - e if lado > 0 else e - (c[ult] + sp[ult])) - desliz
        out.append((i, k, saida, lado, res, tipo, t[k]))
        prox = saida
    return np.array(out, dtype=_TIPOS)


def resumo(op):
    r = op["res"]
    n = len(r)
    if n == 0:
        return {"n": 0}
    m = float(r.mean())
    dp = float(r.std(ddof=1)) if n > 1 else 0.0
    eq = np.cumsum(r)
    pico = np.maximum.accumulate(np.r_[0.0, eq])[1:]
    ganhos, perdas = float(r[r > 0].sum()), float(-r[r < 0].sum())
    dias = len(np.unique(op["t"] // 86400))
    return {"n": n, "acerto": float((op["tipo"] == 1).mean()), "media": m,
            "t": m / dp * math.sqrt(n) if dp > 0 else 0.0,
            "fl": ganhos / perdas if perdas > 0 else None, "total": float(eq[-1]), "dd": float((pico - eq).max()),
            "por_dia": n / max(dias, 1), "minutos": float((op["saida"] - op["k"] + 1).mean()),
            "stops": float((op["tipo"] == 2).mean()), "tempo": float((op["tipo"] == 3).mean())}


def base_aleatoria(B, stop, rng, quantos=3000, extra=0.0, a_partir=0):
    """Entradas sorteadas (lado e momento), com o mesmo alvo, stop, tempo e horarios: media e desvio por operacao."""
    if B["n"] - a_partir < 10:
        return None
    idx = np.sort(rng.choice(np.arange(a_partir, B["n"] - 1), size=min(quantos, B["n"] - 1 - a_partir), replace=False))
    lados = rng.choice(np.array([1, -1]), size=len(idx))
    r = simular(B, alvo=ALVO, stop=stop, extra=extra, indices=idx, lados=lados, sobrepor=True)["res"]
    if len(r) < 30:
        return None
    return {"media": float(r.mean()), "dp": float(r.std(ddof=1)), "n": int(len(r))}


def _r(x, d=3):
    return None if x is None or not math.isfinite(x) else round(x, d)


def _virg(x, d=1):
    return ("%.*f" % (d, x)).replace(".", ",")


def veredito(r, estresse, base):
    """Candidata so com evidencia forte: media > 0 com t >= 3, fator de lucro >= 1,10, positiva com spread maior
    e acima do que entradas sorteadas dariam (percentil 95). -> (codigo, texto, motivo curto)."""
    if r["n"] < N_MIN:
        return "poucos", "Poucas operações (%d) para concluir." % r["n"], "%d operações" % r["n"]
    falhas = []      # (texto, curto)
    if r["media"] <= 0:
        falhas.append(("resultado médio negativo depois do spread", "média negativa"))
    elif r["t"] < T_MIN:
        falhas.append(("resultado positivo, mas sem folga estatística (t = %s; precisa de 3)" % _virg(r["t"]),
                       "t = %s, precisa de 3" % _virg(r["t"])))
    if not (r["fl"] is not None and r["fl"] >= 1.10):
        falhas.append(("fator de lucro abaixo de 1,10", "fator de lucro %s" % (_virg(r["fl"], 2) if r["fl"] else "0")))
    if not (estresse.get("n") and estresse["media"] > 0):
        falhas.append(("perde com spread US$ 0,20 maior", "perde com spread maior"))
    if base:
        p95 = base["media"] + 1.645 * base["dp"] / math.sqrt(r["n"])
        if not r["media"] > p95:
            falhas.append(("não supera entradas sorteadas", "não supera o acaso"))
    if falhas:
        return "sem_vantagem", "; ".join(f[0] for f in falhas).capitalize() + ".", falhas[0][1]
    return ("candidata", "Passou nos critérios neste período: teste na conta demo antes de qualquer conclusão.",
            "testar na demo")


def laboratorio(bars, spreads, seed=20261221):
    """As 6 regras do robo x stops de 5, 8 e 12 nos candles de M1 da corretora."""
    B = preparar(bars, spreads)
    if B["n"] < AQUECIMENTO + 2000:
        return {"ok": False, "motivo": "O MetaTrader 5 devolveu poucos candles de 1 minuto (%d)." % B["n"]}
    f = campos(B["c"], B["h"], B["l"])
    rng = np.random.default_rng(seed)
    bases = {s: base_aleatoria(B, s, rng, a_partir=AQUECIMENTO) for s in STOPS}
    linhas = []
    for regra, nome, desc in REGRAS:
        s = sinais(f, regra, ROBO["filtro"], ROBO["multiplo"])
        for stop in STOPS:
            r = resumo(simular(B, s, stop=stop, a_partir=AQUECIMENTO))
            e = resumo(simular(B, s, stop=stop, extra=ESTRESSE, a_partir=AQUECIMENTO))
            cod, txt, curto = veredito(r, e, bases[stop]) if r["n"] else ("poucos", "Nenhuma operação no período.",
                                                                            "nenhuma operação")
            linhas.append({"regra": regra, "nome": nome, "stop": stop, "robo": regra == ROBO["regra"] and stop == ROBO["stop"],
                           "n": r["n"], "acerto": _r(r.get("acerto")), "media": _r(r.get("media")), "t": _r(r.get("t"), 2),
                           "fl": _r(r.get("fl"), 2), "total": _r(r.get("total"), 2), "por_dia": _r(r.get("por_dia"), 1),
                           "media_estresse": _r(e.get("media")), "veredito": cod, "texto": txt, "curto": curto})
    sp_med = float(np.median(B["sp"][B["sp"] > 0])) if (B["sp"] > 0).any() else None
    return {"ok": True, "candles": int(B["n"]), "de": int(B["t"][AQUECIMENTO]), "ate": int(B["t"][-1]),
            "dias": int(len(np.unique(B["t"][AQUECIMENTO:] // 86400))), "spread_mediano": _r(sp_med),
            "aleatorio": {str(int(s)): {"media": _r(b["media"])} if b else None for s, b in bases.items()},
            "regras": [{"id": i, "nome": n, "descricao": d} for i, n, d in REGRAS], "linhas": linhas,
            "padrao_regra": ROBO["regra"], "padrao_stop": ROBO["stop"],
            "candidatas": sum(1 for x in linhas if x["veredito"] == "candidata"), "alvo": ALVO}


# ------------------------------------------------------------------ o mercado agora

def _tempo_ate_mover(B, idx, distancia=ALVO, limite=240):
    """Minutos ate o preco andar `distancia` para qualquer lado a partir da abertura do candle (inf se nao andou)."""
    out = np.full(len(idx), np.inf)
    t, o, h, l = B["t"], B["o"], B["h"], B["l"]
    for n, i in enumerate(np.asarray(idx).tolist()):
        ult = min(i + limite - 1, B["n"] - 1)
        fim = np.searchsorted(B["sessao"][i:ult + 1], B["sessao"][i], side="right")   # nao atravessa a pausa
        hh, ll = h[i:i + fim], l[i:i + fim]
        hit = (hh >= o[i] + distancia) | (ll <= o[i] - distancia)
        if hit.any():
            out[n] = (t[i + int(np.argmax(hit))] - t[i]) / 60.0 + 1
    return out


def agora(bars, spreads, spread_atual=None, dias=30, seed=7):
    """Velocidade do ouro por hora do dia (UTC), spread e o que entradas sorteadas dariam, nos ultimos `dias`."""
    B = preparar(bars, spreads)
    if B["n"] < 500:
        return {"ok": False, "motivo": "O MetaTrader 5 devolveu poucos candles de 1 minuto."}
    t = B["t"]
    ini = np.searchsorted(t, t[-1] - dias * 86400)
    idx = np.arange(ini, B["n"] - 1, 3)
    minutos = _tempo_ate_mover(B, idx)
    horas = (t[idx] // 3600) % 24
    por_hora = []
    for hr in range(24):
        m = minutos[horas == hr]
        if len(m) < 20:
            por_hora.append({"hora_utc": hr, "mediana": None, "em_60": None, "n": int(len(m))})
            continue
        med = float(np.median(m))
        por_hora.append({"hora_utc": hr, "mediana": None if not math.isfinite(med) else round(med),
                         "em_60": round(float((m <= 60).mean()), 3), "n": int(len(m))})
    hora_agora = int((t[-1] // 3600) % 24)
    amp = B["h"] - B["l"]
    ult30 = amp[-30:]
    mesma_hora = amp[ini:][((t[ini:] // 3600) % 24) == hora_agora]
    rng = np.random.default_rng(seed)
    sorteio = []
    escolha = np.sort(rng.choice(np.arange(ini, B["n"] - 1), size=min(3000, B["n"] - 1 - ini), replace=False))
    lados = rng.choice(np.array([1, -1]), size=len(escolha))
    for stop in (5.0, 8.0, 15.0):         # como numa operacao manual: sem saida por tempo (so na pausa), ate 4 h
        r = resumo(simular(B, alvo=ALVO, stop=stop, indices=escolha, lados=lados, sobrepor=True, tmax=240))
        sorteio.append({"stop": stop, "n": r["n"], "acerto": _r(r.get("acerto")), "media": _r(r.get("media")),
                        "minutos": _r(r.get("minutos"), 0)})
    sp_recente = B["sp"][-60:]
    sp_med = float(np.median(sp_recente[sp_recente > 0])) if (sp_recente > 0).any() else None
    sp = spread_atual if spread_atual else sp_med
    return {"ok": True, "dias": dias, "ate": int(t[-1]), "alvo": ALVO, "por_hora": por_hora, "hora_utc": hora_agora,
            "amplitude_30": _r(float(ult30.mean()), 2), "amplitude_tipica": _r(float(np.median(mesma_hora)), 2)
            if len(mesma_hora) else None,
            "spread": _r(sp), "spread_mediano_1h": _r(sp_med), "custo_pct": _r(100.0 * sp / ALVO, 1) if sp else None,
            "sorteio": sorteio}


# ------------------------------------------------------------------ relatorio que o robo grava

def _num(x):
    try:
        return float(str(x).replace(",", "."))
    except ValueError:
        return None


def ler_relatorio(path):
    """Linhas do CSV que o OURO_Scalper8 grava em Common\\Files (uma por operacao encerrada)."""
    linhas = []
    with open(path, encoding="cp1252", errors="replace", newline="") as f:
        for row in csv.DictReader(f, delimiter=";"):
            # arquivo comecado pelo robo da 2.0.0: o cabecalho nao tem estas colunas, as linhas novas tem
            row.update(zip(("alvo", "stop", "ajustes"), row.pop(None, None) or ()))
            res = _num(row.get("resultado"))
            ent, sai = _num(row.get("preco_entrada")), _num(row.get("preco_saida"))
            if res is None:
                continue
            lado = (row.get("lado") or "").strip()
            linhas.append({"saida": (row.get("saida") or "").strip(), "modo": (row.get("modo") or "").strip(),
                           "regra": (row.get("regra") or "").strip(), "lado": lado, "resultado": res,
                           "pontos": None if ent is None or sai is None or not ent else
                           (sai - ent if lado == "compra" else ent - sai),
                           "motivo": (row.get("motivo") or "").strip(), "minutos": _num(row.get("minutos")),
                           "conta": (row.get("conta") or "").strip(), "posicao": (row.get("posicao") or "").strip(),
                           "alvo": _num(row.get("alvo")),
                           "stop": _num(row.get("stop")), "ajustes": (row.get("ajustes") or "").strip()})
    return linhas


def avaliar_robo(linhas, modo):
    n = len(linhas)
    if not n:
        return {"n": 0}
    r = np.array([x["resultado"] for x in linhas], float)
    m = float(r.mean())
    dp = float(r.std(ddof=1)) if n > 1 else 0.0
    t = m / dp * math.sqrt(n) if dp > 0 else 0.0
    ganhos, perdas = float(r[r > 0].sum()), float(-r[r < 0].sum())
    out = {"n": n, "acerto": round(float((r > 0).mean()), 3), "media": round(m, 2), "total": round(float(r.sum()), 2),
           "t": round(t, 2), "fl": round(ganhos / perdas, 2) if perdas > 0 else None,
           "de": linhas[0]["saida"], "ate": linhas[-1]["saida"],
           "regras": sorted({x["regra"] for x in linhas if x["regra"]}),
           "motivos": {k: sum(1 for x in linhas if x["motivo"] == k) for k in ("alvo", "stop", "a mercado", "a mao")}}
    if modo == "demo":
        if n < DEMO_N_MIN:
            out["veredito"], out["texto"] = "poucos", "Ainda poucas operações: %d de %d." % (n, DEMO_N_MIN)
        elif m > 0 and t >= 2.0:
            out["veredito"], out["texto"] = "passou", ("Resultado positivo com folga na demo. O robô continua travado "
                                                       "fora da demo; usar dinheiro real é outra decisão.")
        else:
            out["veredito"], out["texto"] = "nao_aprovado", "Sem lucro comprovado na demo: não use com dinheiro real."
    return out


def relatorios_do_robo(pasta):
    """Procura os relatorios do robo (testador e demo) na pasta Common\\Files do MetaTrader 5.

    A conta demo vence (na ActivTrades, em 30 dias) e em um mes nao da as operacoes do veredito. Por isso as contas
    demo entram somadas, mas so as operacoes feitas com os mesmos ajustes: outra regra ou outro stop e outro teste."""
    if not pasta or not os.path.isdir(pasta):
        return []
    grupos, vistas = {}, set()
    for path in sorted(glob.glob(os.path.join(pasta, "OURO_Scalper8_*.csv"))):
        nome = os.path.basename(path)
        modo = "testador" if "_testador" in nome else "demo"
        try:
            linhas, atualizado = ler_relatorio(path), int(os.path.getmtime(path))
        except OSError:
            continue
        for x in linhas:
            chave = (path, x["conta"], x["posicao"], x["saida"])
            if chave in vistas:                                      # robo em dois graficos: a mesma operacao duas vezes
                continue
            vistas.add(chave)
            g = grupos.setdefault((modo, x["regra"], x["alvo"], x["stop"], x["ajustes"]), {"linhas": [], "atualizado": 0})
            g["linhas"].append(x)
            g["atualizado"] = max(g["atualizado"], atualizado)
    out = []
    for (modo, regra, alvo, stop, ajustes), g in grupos.items():
        linhas = sorted(g["linhas"], key=lambda x: x["saida"])       # AAAA.MM.DD HH:MM:SS: a ordem do texto e a do tempo
        aval = avaliar_robo(linhas, modo)
        aval.update({"modo": modo, "regra": regra, "alvo": alvo, "stop": stop, "ajustes": ajustes,
                     "contas": len({x["conta"] for x in linhas}), "atualizado": g["atualizado"],
                     "ultimas": linhas[-8:][::-1]})
        out.append(aval)
    out.sort(key=lambda r: r["ate"], reverse=True)                   # primeiro o teste que esta em andamento
    out.sort(key=lambda r: r["modo"] == "testador")                  # e a demo antes do testador
    return out
