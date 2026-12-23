"""Saude do sistema: 14 verificacoes feitas com medicoes, e o estado em poucas palavras.

O painel aberto nao prova nada. Cada verificacao usa algo medido agora (idade do ultimo tick, candles refeitos a
partir do M1, indicadores recalculados por outra conta, o que o grafico do MetaTrader 5 respondeu) e devolve:

    {"n": 5, "id": "candles", "titulo": ..., "estado": "ok" | "aviso" | "falha" | "neutro", "texto": ..., "prova": ...}

ok = medido e dentro do limite; neutro = nao da para medir agora, com o motivo (mercado fechado, indicador ainda nao
aberto...). Verde nunca sai sem medicao recente. Este modulo so confere: nao corrige preco, nao muda analise.
"""
import datetime
import math
import os
import re

import structure
from visual import INFO_KEYS, TF_NAME, num, plural, preco

OK, AVISO, FALHA, NEUTRO = "ok", "aviso", "falha", "neutro"
TICK_OK = 20              # segundos sem tick, com o mercado aberto, antes de avisar
NEWS_MAX = 720            # segundos entre duas verificacoes de noticias (a rotina roda a cada 300)
AGENDA_MAX = 6 * 3600     # a agenda da semana e pedida a cada hora
RETURN_MAX = 20           # segundos: idade maxima da resposta de um grafico do MetaTrader 5
LOOP_MAX = 30             # segundos: a rotina de mercado roda a cada 2
PAGE_MAX = 300            # segundos: validade do teste feito pela pagina aberta
CENT = 0.011              # os precos da analise sao arredondados em centavos
ROBOT_MAX = 20            # segundos: o robo de stop e alvo da sinal de vida a cada 5
ROBOT_TF = {60: "M1", 120: "M2", 180: "M3", 300: "M5", 600: "M10", 900: "M15", 1800: "M30", 3600: "H1", 14400: "H4", 86400: "D1"}
ROBOT_BLOCK = {"algo": "o botão Algo Trading está desligado", "robo": "falta marcar Permitir Algo Trading nas propriedades do robô",
               "conta": "a corretora não aceita robôs nesta conta"}
# como a falha de cada verificacao aparece no alto do painel
MODULE = {"conexao": "conexão com o MetaTrader 5", "ativo": "ativo monitorado", "precos": "preços diferentes dos do terminal",
          "ticks": "ticks parados", "candles": "candles", "indicadores": "indicadores", "marcacoes": "marcações da IA",
          "criterios": "critérios das marcações", "explicacoes": "explicações ao passar o mouse", "historico": "histórico das análises",
          "noticias": "monitor de notícias", "erros": "erros nos registros", "desempenho": "velocidade e carga",
          "comunicacao": "comunicação entre os módulos"}
ROBOT_LEFT = (1, 4, 7)    # motivos de saida do MQL5: tirado do grafico, grafico fechado, outro modelo aplicado


def item(n, key, title, state, text, proof=""):
    return {"n": n, "id": key, "titulo": title, "estado": state, "texto": text, "prova": proof}


def worst(states):
    for s in (FALHA, AVISO, OK):
        if s in states:
            return s
    return NEUTRO


def ago(seconds):
    s = int(max(0, seconds))
    return "%d s" % s if s < 120 else ("%d min" % (s // 60) if s < 7200 else "%d h" % (s // 3600))


# ------------------------------------------------------------------ contas independentes das do programa

def ema(values, n):
    """Media exponencial pela soma dos pesos (e nao pela recorrencia usada no painel e no indicador)."""
    a = 2.0 / (n + 1.0)
    m = len(values) - 1
    total = math.fsum(a * (1.0 - a) ** (m - i) * values[i] for i in range(1, m + 1))
    return total + (1.0 - a) ** m * values[0]


def rsi(closes, n=14):
    """RSI de Wilder com os ganhos e as perdas em listas separadas."""
    if len(closes) <= n:
        return None
    moves = [b - a for a, b in zip(closes, closes[1:])]
    up, down = [max(m, 0.0) for m in moves], [max(-m, 0.0) for m in moves]
    g, p = math.fsum(up[:n]) / n, math.fsum(down[:n]) / n
    for u, d in zip(up[n:], down[n:]):
        g, p = g + (u - g) / n, p + (d - p) / n
    return 50.0 if g == p == 0 else 100.0 * g / (g + p)


def atr(bars, n=14):
    """Media simples das ultimas n amplitudes verdadeiras."""
    if len(bars) <= n:
        return None
    last = range(len(bars) - n, len(bars))
    return math.fsum(max(bars[i][2] - bars[i][3], abs(bars[i][2] - bars[i - 1][4]), abs(bars[i][3] - bars[i - 1][4]))
                     for i in last) / n


def rebuild(m1, start, step):
    """Refaz um candle maior com os de 1 minuto. -> (abertura, maxima, minima, fechamento) ou None."""
    part = [b for b in m1 if start <= b[0] < start + step]
    if not part:
        return None
    return part[0][1], max(b[2] for b in part), min(b[3] for b in part), part[-1][4]


# ------------------------------------------------------------------ as marcacoes seguem os criterios?

def _pivot(bars, i, kind, k):
    """O candle i e um topo (H) ou fundo (L) com k barras de cada lado?"""
    a, b = max(0, i - k), min(len(bars), i + k + 1)
    if kind == "H":
        return bars[i][2] >= max(x[2] for x in bars[a:b]) - CENT
    return bars[i][3] <= min(x[3] for x in bars[a:b]) + CENT


def check_marks(an, bars):
    """Refaz, direto dos candles, o criterio de cada marcacao. -> (quantas conferidas, [problemas])."""
    p, k = structure.PARAMS, structure.PARAMS["swing_k"]
    pos = {b[0]: i for i, b in enumerate(bars)}
    vol = structure.atr_list(bars)
    seen, bad = 0, []

    def fail(name, why):
        bad.append("%s %s: %s" % (TF_NAME.get(an["tf"], an["tf"]), name, why))

    def unit(i):
        return vol[i] or max(bars[i][2] - bars[i][3], 1e-9)

    for e in an["events"]:
        i, s = pos.get(e["t"]), pos.get(e["swing_t"])
        if i is None or s is None:
            continue
        seen += 1
        up, name = e["dir"] == "up", "%s em %s" % (e["type"], preco(e["level"]))
        side = 1 if up else -1
        if abs(bars[s][2 if up else 3] - e["level"]) > CENT or not _pivot(bars, s, "H" if up else "L", k):
            fail(name, "o nível não é um topo ou fundo relevante")
        elif side * (bars[i][4] - e["level"]) < -CENT:
            fail(name, "a barra não fechou além do nível")
        elif any(side * (b[4] - e["level"]) > CENT for b in bars[s + 1:i]):
            fail(name, "o rompimento aconteceu numa barra anterior")

    for t in an["traps"]:
        i0, ir = pos.get(t["t_start"]), pos.get(t["t_reclaim"])
        if i0 is None or ir is None:
            continue
        seen += 1
        bull = t["side"] == "bull_trap"
        side, name = (1 if bull else -1), "%s em %s" % ("Bull trap" if bull else "Bear trap", preco(t["level"]))
        walk = bars[i0:ir + 1]
        top = max(b[2] for b in walk) if bull else min(b[3] for b in walk)
        inner = min(b[3] for b in walk) if bull else max(b[2] for b in walk)
        depth = side * (t["extreme"] - t["level"])
        if abs(top - t["extreme"]) > CENT or depth <= 0:
            fail(name, "o extremo não confere com os candles")
        elif depth > p["max_pen"] * unit(ir) + CENT or depth < p["pierce_eps"] * unit(i0) - CENT:
            fail(name, "passou do nível fora dos limites")
        elif ir - i0 > p["max_exc"] or side * (bars[ir][4] - t["level"]) > CENT:
            fail(name, "o preço não voltou dentro do prazo")
        elif abs(inner - t["confirm"]) > CENT or (t["score"] or 0) < p["min_score"]:
            fail(name, "o ponto de confirmação ou a evidência não conferem")
        elif t["state"] == "confirmed":
            ic = pos.get(t["t_confirm"])
            if ic is None or ic - ir > p["max_wait"] or side * (bars[ic][4] - t["confirm"]) > CENT:
                fail(name, "foi dada como confirmada sem o fechamento exigido")

    for z in an["order_blocks"]:
        i = pos.get(z["t"])
        if i is None:
            continue
        seen += 1
        bull, name = z["dir"] == "bull", "Order Block em %s" % preco(z["lo"])
        against = [b for b in bars[max(0, i - 6):i + 1] if (b[4] < b[1] if bull else b[4] > b[1])]
        after = bars[i + 1:i + 80]
        away = max((unit(i + 1 + j) and (b[4] - z["lo"] if bull else z["hi"] - b[4]) / unit(i + 1 + j) for j, b in enumerate(after)),
                   default=0.0)
        if abs(bars[i][3] - z["lo"]) > CENT or abs(bars[i][2] - z["hi"]) > CENT:
            fail(name, "a zona não é o candle marcado")
        elif against and bars[i] not in against:
            fail(name, "o candle marcado não é contrário ao impulso")
        elif away < p["ob_disp"] - 0.02:
            fail(name, "o impulso depois dele foi menor que 1 ATR")

    for z in an["fvgs"]:
        i = pos.get(z["t"])
        if i is None or i < 1 or i + 1 >= len(bars):
            continue
        seen += 1
        bull, name = z["dir"] == "bull", "FVG em %s" % preco(z["lo"])
        lo, hi = (bars[i - 1][2], bars[i + 1][3]) if bull else (bars[i + 1][2], bars[i - 1][3])
        if abs(lo - z["lo"]) > CENT or abs(hi - z["hi"]) > CENT:
            fail(name, "o vazio não fica entre o primeiro e o terceiro candle")
        elif hi - lo < p["fvg_min"] * unit(i + 1) - CENT:
            fail(name, "o vazio é menor que o mínimo")
        elif z["fill"] >= 1.0:
            fail(name, "já foi preenchida")

    for side in ("above", "below"):
        for lv in an["levels"][side]:
            i = pos.get(lv["t0"])
            if i is None:
                continue
            seen += 1
            up, name = side == "above", "Liquidez em %s" % preco(lv["price"])
            later = bars[i + 1:]
            # referencia (dia, semana, Asia): o proprio periodo pode ainda estar no meio da janela
            if lv["kind"] != "ref" and abs(bars[i][2 if up else 3] - lv["price"]) > p["eq_tol"] * max(unit(j) for j in range(i, len(bars))) + CENT:
                fail(name, "o nível não é o extremo do candle marcado")
            elif later and lv["kind"] != "ref":
                most = max(b[2] for b in later) if up else min(b[3] for b in later)
                room = p["pierce_eps"] * max(unit(j) for j in range(i, len(bars))) + CENT
                if (most - lv["price"] if up else lv["price"] - most) > room:
                    fail(name, "o preço já passou do nível")

    swings = [s for s in structure.find_swings(bars, k) if s["i"] >= len(bars) - 400]
    for key in ("res", "sup"):
        for z in an["sr"][key]:
            seen += 1
            near = [s for s in swings if abs(s["price"] - z["price"]) <= 0.6 * (an["atr"] or 0.0) + CENT]
            if len(near) < z["touches"]:
                fail("%s em %s" % ("Resistência" if key == "res" else "Suporte", preco(z["price"])),
                     "tem %d toques nos candles, e não %d" % (len(near), z["touches"]))
    return seen, bad


def check_scenarios(sc):
    """Stop e alvo do lado certo e retorno coerente. -> (conferidos, [problemas])."""
    seen, bad = 0, []
    for s in (sc or {}).get("scenarios", []):
        if s["id"] not in ("buy", "sell") or not s.get("entry") or s.get("stop") is None or s.get("target") is None:
            continue
        seen += 1
        side = 1 if s["id"] == "buy" else -1
        if side * (s["entry_ref"] - s["stop"]) <= 0 or side * (s["target"] - s["entry_ref"]) <= 0:
            bad.append("cenário %s: stop ou alvo do lado errado" % ("comprador" if side > 0 else "vendedor"))
    return seen, bad


def check_info(marks):
    """Toda marcacao precisa dos oito campos da explicacao. -> (completas, [ids incompletos])."""
    bad = [m["id"] for m in marks if any(not str(m["info"].get(key) or "").strip() for key, _ in INFO_KEYS)]
    return len(marks) - len(bad), bad


# ------------------------------------------------------------------ registros do MetaTrader 5 (so leitura)

LOG_BAD = re.compile(r"array out of range|zero divide|critical|cannot|not found|failed|\berror|abnormal|invalid|incorrect|"
                     r"n[ãa]o foi poss|falha|\berro\b", re.I)


def _tail(path, size=200000):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            end = f.tell()
            start = max(0, end - size)
            start -= start % 2                          # os registros do terminal sao UTF-16: nao corta uma letra ao meio
            f.seek(start)
            raw = f.read()
            f.seek(0)
            head = f.read(2)
    except OSError:
        return None
    wide = head in (b"\xff\xfe", b"\xfe\xff") or raw[1:40:2].count(0) > 10
    return raw.decode("utf-16-le" if wide else "utf-8", "replace")


def terminal_log_errors(data_path, now, limit=5):
    """Erros de hoje dos programas do Gold TFM nos registros do terminal. -> (arquivos lidos, [linhas curtas]).

    So interessam linhas que citam os nossos programas; numeros longos (conta, ordem) saem mascarados.
    """
    if not data_path:
        return 0, []
    day = datetime.datetime.fromtimestamp(now).strftime("%Y%m%d")
    read, out = 0, []
    for parts in (("MQL5", "Logs"), ("Logs",), ("logs",)):
        text = _tail(os.path.join(data_path, *parts, day + ".log"))
        if text is None:
            continue
        read += 1
        for line in text.splitlines():
            if ("OURO_" in line or "GoldTFM" in line) and LOG_BAD.search(line) and "0 error" not in line:
                f = line.split("\t")
                short = "%s %s" % (f[2][:8], " ".join(f[3:])) if len(f) > 4 else line
                short = re.sub(r"\d{5,}", "•••", short).strip()[:160]
                if short not in out:
                    out.append(short)
        if parts == ("Logs",):
            break                                       # no Windows "Logs" e "logs" sao a mesma pasta
    return read, out[-limit:]


# ------------------------------------------------------------------ as 14 verificacoes

def _fresh_returns(c):
    sym = c["mt5"].get("symbol")                    # um grafico de outro ativo nao responde pelo do ouro
    return {tf: r for tf, r in (c.get("returns") or {}).items()
            if 0 <= c["now"] - r["utc"] + 5 <= RETURN_MAX + 5 and (not sym or r["symbol"] == sym)}


def c_connection(c):
    n, key, title = 1, "conexao", "MetaTrader 5 conectado"
    if c["src"] != "mt5":
        return item(n, key, title, NEUTRO, "O painel está usando a referência externa, sem o MetaTrader 5.")
    h, st = c["health"], c["mt5"]
    if h["phase"] == "conectando":
        return item(n, key, title, NEUTRO, h["text"])
    if h["phase"] in ("sem_pacote", "desconectado", "sem_servidor"):
        return item(n, key, title, FALHA, h["text"], st.get("status") or "")
    term = st.get("terminal") or {}
    kind = {True: "conta de demonstração", False: "conta real (só leitura)"}.get(st.get("demo"), "tipo de conta não informado")
    return item(n, key, title, OK, "Terminal respondendo e ligado ao servidor da corretora.",
                "%s, build %s, %s" % (st.get("company") or "corretora", term.get("build") or "?", kind))


def c_symbol(c):
    n, key, title = 2, "ativo", "Ativo monitorado é o ouro (XAU/USD)"
    st = c["mt5"]
    if not st.get("connected") or not st.get("symbol"):
        return item(n, key, title, NEUTRO, "Sem conexão, não há símbolo para conferir.")
    spec, sym = st.get("spec") or {}, st["symbol"]
    text = "%s (%s), cotado em %s, contrato de %s onças" % (
        sym, st.get("description") or "sem descrição", spec.get("currency_profit") or "?", num(spec.get("contract_size") or 0, 0))
    if spec.get("currency_profit") not in (None, "USD") or not re.search(r"XAU|GOLD|OURO", sym, re.I):
        return item(n, key, title, FALHA, "O símbolo %s não parece ser o ouro em dólar." % sym, text)
    v = c.get("validation")
    if v and v.get("state") == "atencao":
        return item(n, key, title, AVISO, v["text"], text)
    if v and v.get("state") == "ok":
        return item(n, key, title, OK, "O símbolo é o ouro em dólar e o preço confere com a referência externa.",
                    "%s; referência %s, diferença de %s" % (text, preco(v["ref"]), num(v["diff"], 2)))
    return item(n, key, title, OK, "O símbolo é o ouro em dólar.", text + "; referência externa sem cotação agora")


def c_prices(c):
    n, key, title = 3, "precos", "Preços iguais aos do terminal"
    q, m1 = c.get("quote"), (c.get("bars") or {}).get("1m")
    if not q or not m1:
        return item(n, key, title, NEUTRO, "Sem cotação do terminal para comparar.")
    proof, states = [], []
    wide = max(2.0 * (q["ask"] - q["bid"]), 0.6 * (atr(m1) or 0.0), 0.05)
    gap = abs(m1[-1][4] - q["bid"])
    states.append(OK if gap <= wide else FALHA)
    proof.append("Bid %s, último candle M1 em %s" % (preco(q["bid"]), preco(m1[-1][4])))
    for tf, r in sorted(_fresh_returns(c).items()):
        dt = abs(r["tick_msc"] - (q.get("time_msc") or 0)) / 1000.0
        limit = CENT if dt == 0 else wide * (1.0 + dt / 5.0)
        states.append(OK if abs(r["bid"] - q["bid"]) <= limit else FALHA)
        proof.append("gráfico %s leu %s" % (TF_NAME[tf], preco(r["bid"])))
    state = worst(states)
    return item(n, key, title, state, "Os preços do painel conferem com os do terminal." if state == OK else
                "O preço do painel não bate com o do terminal.", "; ".join(proof))


def c_ticks(c):
    n, key, title = 4, "ticks", "Ticks atualizando"
    h, tk = c["health"], c.get("ticks")
    age = h.get("tick_age_s")
    if h["phase"] == "conectando":
        return item(n, key, title, NEUTRO, "Os ticks começam depois da conexão com o MetaTrader 5.")
    if h["phase"] in ("sem_pacote", "desconectado", "sem_servidor"):
        return item(n, key, title, FALHA, "Sem conexão: nenhum tick chega.")
    if not c["market_open"]:
        return item(n, key, title, NEUTRO, "Mercado fechado: os ticks voltam na abertura.",
                    "último tick há %s" % ago(age) if age is not None else "")
    proof = "último tick há %s" % ago(age) if age is not None else "nenhum tick recebido"
    if tk:
        proof += "; %d ticks em %d min, spread médio %s" % (tk["ticks"], tk["seconds"] // 60, preco(tk["spread_avg"]))
    if age is None or age > 90:
        return item(n, key, title, FALHA, "Mercado aberto e nenhum preço novo.", proof)
    if age > TICK_OK:
        return item(n, key, title, AVISO, "Os ticks pararam há alguns segundos.", proof)
    return item(n, key, title, OK, "Ticks chegando agora.", proof)


def c_candles(c):
    n, key, title = 5, "candles", "Candles formados corretamente"
    bars = c.get("bars") or {}
    m1 = bars.get("1m")
    if not m1:
        return item(n, key, title, NEUTRO, "Sem candles de 1 minuto para conferir.")
    bad, seen = [], 0
    for tf, step, many in (("5m", 300, 60), ("15m", 900, 20), ("1h", 3600, 6)):
        rows = bars.get(tf) or []
        for b in [x for x in rows[:-1] if x[0] >= m1[1][0]][-many:]:
            ref = rebuild(m1, b[0], step)
            if ref is None:
                continue
            seen += 1
            if b[0] % step or max(abs(x - y) for x, y in zip(ref, b[1:5])) > CENT:
                bad.append("%s de %s" % (TF_NAME[tf], datetime.datetime.fromtimestamp(b[0]).strftime("%d/%m %H:%M")))
    for tf, rows in bars.items():
        last = rows[-300:]
        seen += len(last)
        if any(b[2] < max(b[1], b[4]) - 1e-9 or b[3] > min(b[1], b[4]) + 1e-9 for b in last):
            bad.append("%s com máxima ou mínima impossível" % TF_NAME.get(tf, tf))
        if any(a[0] >= b[0] for a, b in zip(last, last[1:])):
            bad.append("%s com candles repetidos ou fora de ordem" % TF_NAME.get(tf, tf))
    if not seen:
        return item(n, key, title, NEUTRO, "Ainda não há candles suficientes para conferir.")
    if bad:
        return item(n, key, title, FALHA, "%s não conferem com os de 1 minuto." % plural(len(bad), "candle", "candles"), "; ".join(bad[:4]))
    proof = "%d candles conferidos (abertura, máxima, mínima, fechamento e horário)" % seen
    charts = _fresh_returns(c)
    if charts:
        odd = [TF_NAME[tf] for tf, r in charts.items() if not r["standard"]]
        proof += ("; cores fora do padrão no MetaTrader em %s (o INSTALAR_NO_MT5 repõe)" % ", ".join(odd) if odd else
                  "; cores do padrão em %s no MetaTrader" % plural(len(charts), "gráfico", "gráficos"))
    return item(n, key, title, OK, "Os candles maiores são iguais aos refeitos a partir do M1.", proof)


def c_indicators(c):
    n, key, title = 6, "indicadores", "Indicadores calculados"
    bad, seen, native, waiting = [], 0, 0, 0
    fresh = _fresh_returns(c)
    for tf, r in (c.get("readings") or {}).items():
        an, view, closed = r.get("an"), r.get("view"), r.get("closed")
        ind = (an or {}).get("indicators")
        if not ind or not closed or closed < 210:
            continue
        done = view[:closed]
        closes = [b[4] for b in done]
        mine = {"ema20": ema(closes, 20), "ema50": ema(closes, 50), "ema200": ema(closes, 200), "rsi": rsi(closes), "atr": atr(done)}
        for name, value in mine.items():
            if ind.get(name) is None:
                bad.append("%s %s vazio" % (TF_NAME[tf], name))
                continue
            seen += 1
            if abs(value - ind[name]) > (0.06 if name == "rsi" else CENT):
                bad.append("%s %s: %s e %s" % (TF_NAME[tf], name.upper(), num(ind[name], 2), num(value, 2)))
        x = fresh.get(tf)
        at = next((i for i in range(closed - 1, max(closed - 4, 209), -1) if done[i][0] == x["bar"] - c["offset"]), None) if x else None
        if at is not None:                                          # o candle que o terminal mediu (com o mercado parado, o anterior)
            if at != closed - 1:
                done, closes = done[:at + 1], closes[:at + 1]
                mine = {"ema20": ema(closes, 20), "ema50": ema(closes, 50), "ema200": ema(closes, 200), "rsi": rsi(closes), "atr": atr(done)}
            pairs = [("EMA 20", x["ema20"], mine["ema20"], 0.05), ("EMA 50", x["ema50"], mine["ema50"], 0.05),
                     ("EMA 200", x["ema200"], mine["ema200"], 0.10), ("RSI", x["rsi"], mine["rsi"], 0.6), ("ATR", x["atr"], mine["atr"], 0.05)]
            for name, theirs, ours, tol in pairs:
                if not theirs:
                    waiting += 1                                    # o MetaTrader 5 ainda esta calculando
                    continue
                native += 1
                if abs(theirs - ours) > tol * (1.0 if name == "RSI" else max(1.0, (mine["atr"] or 0) * 0.2)):
                    bad.append("%s %s: painel %s, MetaTrader %s" % (TF_NAME[tf], name, num(ours, 2), num(theirs, 2)))
    if not seen:
        return item(n, key, title, NEUTRO, "Ainda não há análise para conferir.")
    proof = "%d valores refeitos por outra conta" % seen
    if native:
        proof += "; %d comparados com os indicadores nativos do MetaTrader 5" % native
    if bad:
        return item(n, key, title, FALHA, "Há indicador com valor diferente do esperado.", "; ".join(bad[:4]))
    return item(n, key, title, OK, "Médias, RSI e ATR conferem.", proof)


def c_marks(c):
    n, key, title = 7, "marcacoes", "Marcações da IA sendo geradas"
    rd = c.get("readings") or {}
    if c["health"]["phase"] == "conectando":
        return item(n, key, title, NEUTRO, "A primeira leitura começa depois da conexão com o MetaTrader 5.")
    if not c["health"].get("usable"):
        return item(n, key, title, AVISO, "Análise suspensa: os preços do terminal não estão em dia.")
    if not rd:
        return item(n, key, title, FALHA if c["uptime"] > 90 and c["src"] == "mt5" else NEUTRO, "Nenhuma leitura feita ainda.")
    late = ["%s há %s" % (TF_NAME[tf], ago(c["now"] - r["time"])) for tf, r in rd.items() if c["now"] - r["time"] > r["every"] * 3 + 30]
    empty = [TF_NAME[tf] for tf, r in rd.items() if not r["marks"]]
    proof = ", ".join("%s: %d" % (TF_NAME[tf], len(r["marks"])) for tf, r in rd.items())
    if late:
        return item(n, key, title, FALHA, "Leitura atrasada: %s." % ", ".join(late), proof)
    if empty:
        return item(n, key, title, AVISO, "Sem nenhuma marcação em %s." % ", ".join(empty), proof)
    return item(n, key, title, OK, "Leitura em dia nos %d períodos." % len(rd), "marcações por período: " + proof)


def c_criteria(c):
    n, key, title = 8, "criterios", "Marcações seguem os critérios técnicos"
    seen, bad = 0, []
    for r in (c.get("readings") or {}).values():
        if r.get("an"):
            a, x = check_marks(r["an"], r["view"])
            b, y = check_scenarios(r.get("sc"))
            seen, bad = seen + a + b, bad + x + y
    if not seen:
        return item(n, key, title, NEUTRO, "Ainda não há marcações para conferir.")
    if bad:
        return item(n, key, title, FALHA, "%s fora do critério." % plural(len(bad), "marcação", "marcações"), "; ".join(bad[:3]))
    return item(n, key, title, OK, "Todas conferidas de novo, direto nos candles.", "%d marcações conferidas" % seen)


def c_tooltips(c):
    n, key, title = 9, "explicacoes", "Explicações ao passar o mouse"
    rd = c.get("readings") or {}
    total, bad = 0, []
    for r in rd.values():
        good, x = check_info(r["marks"])
        total, bad = total + good, bad + x
    if bad:
        return item(n, key, title, FALHA, "Há marcação sem explicação completa.", ", ".join(bad[:4]))
    proof, states = ["%d explicações com os 8 campos" % total], []
    page = c.get("page")
    if page and c["now"] - page["time"] <= PAGE_MAX:
        states.append(OK if page["hover"] else FALHA)
        proof.append("página: teste do mouse %s" % ("passou" if page["hover"] else "FALHOU"))
    for tf, r in sorted(_fresh_returns(c).items()):
        if r["selftest"] >= 0:
            states.append(OK if r["selftest"] == 1 else FALHA)
            proof.append("MetaTrader %s: teste %s" % (TF_NAME[tf], "passou" if r["selftest"] == 1 else "FALHOU"))
    if not states:
        return item(n, key, title, NEUTRO, "Textos completos; falta abrir a página ou o gráfico para testar o mouse.", "; ".join(proof))
    state = worst(states)
    return item(n, key, title, state, "A janela de explicação abre sobre as marcações." if state == OK else
                "A janela de explicação não abriu no teste.", "; ".join(proof))


def c_history(c):
    n, key, title = 10, "historico", "Histórico registrando as análises"
    h = c["history"]
    if not h.get("enabled"):
        return item(n, key, title, NEUTRO, "O histórico está desligado nas configurações.")
    if h.get("integrity") and not h["integrity"]["ok"]:
        return item(n, key, title, FALHA, "O arquivo do histórico foi alterado fora do programa.", "; ".join(h["integrity"]["problems"][:2]))
    if h.get("error"):
        return item(n, key, title, FALHA, "A última gravação falhou.", str(h["error"]))
    proof = "%d análises guardadas" % h["count"]
    if h.get("last_record"):
        proof += ", a última há %s" % ago(c["now"] - h["last_record"])
    if not c["market_open"]:
        return item(n, key, title, NEUTRO, "Mercado fechado: nada novo para registrar.", proof)
    if h.get("last_scan") is None:
        return item(n, key, title, FALHA if c["uptime"] > 120 and c["src"] == "mt5" else NEUTRO, "Ainda não procurou marcações novas.", proof)
    age = c["now"] - h["last_scan"]
    return item(n, key, title, OK if age <= 60 else FALHA, "Procura marcações novas a cada 10 segundos." if age <= 60 else
                "Sem procurar marcações novas há %s." % ago(age), proof + "; última busca há %s" % ago(age))


def c_news(c):
    n, key, title = 11, "noticias", "Monitor de notícias"
    w = c["news"]
    if w.get("last_run") is None:
        return item(n, key, title, FALHA if c["uptime"] > 180 and c["radar"] else NEUTRO, "A primeira verificação ainda não terminou.", w.get("error") or "")
    age = c["now"] - w["last_run"]
    proof = "%d de %d fontes responderam há %s" % (w["sources_ok"], w["sources_total"], ago(age))
    if age > NEWS_MAX:
        return item(n, key, title, FALHA, "Sem verificar notícias há %s." % ago(age), proof)
    if not w["sources_ok"]:
        return item(n, key, title, FALHA, "Nenhuma fonte de notícias respondeu.", proof)
    if w["sources_ok"] < w["sources_total"] / 2.0:
        return item(n, key, title, AVISO, "Menos da metade das fontes respondeu.", proof)
    agenda = w.get("agenda")
    if agenda is None:
        return item(n, key, title, AVISO, "A agenda econômica não respondeu: sem avisos antes dos indicadores importantes.",
                    "%s; agenda: %s" % (proof, w.get("agenda_erro") or "sem resposta"))
    proof += "; agenda econômica recebida há %s" % ago(c["now"] - agenda)
    if c["now"] - agenda > AGENDA_MAX:
        return item(n, key, title, AVISO, "A agenda econômica está sem atualização há %s." % ago(c["now"] - agenda), proof)
    return item(n, key, title, OK, "Fontes verificadas a cada 5 minutos.", proof)


def c_errors(c):
    n, key, title = 12, "erros", "Erros nos registros"
    mine = [e for e in c.get("errors") or [] if c["now"] - e["time"] <= 3600]
    files, theirs = c.get("logs") or (0, [])
    proof = "programa: %s na última hora; registros do MetaTrader 5: %s" % (
        plural(sum(e["count"] for e in mine), "erro", "erros"), ("%d linhas de erro hoje" % len(theirs)) if files else "não disponíveis")
    if mine:
        last = mine[-1]
        return item(n, key, title, FALHA if c["now"] - last["time"] <= 300 else AVISO, "%s: %s" % (last["where"], last["text"]), proof)
    if theirs:
        return item(n, key, title, AVISO, "O MetaTrader 5 registrou: %s" % theirs[-1], proof)
    return item(n, key, title, OK, "Nenhum erro recente.", proof)


def c_load(c):
    n, key, title = 13, "desempenho", "Velocidade e carga"
    p = c["perf"]
    states, proof = [], []
    if p.get("loop_age") is not None and c["radar"]:
        states.append(OK if p["loop_age"] <= LOOP_MAX else FALHA)
        proof.append("rotina de mercado há %s" % ago(p["loop_age"]))
    if p.get("read_ms") is not None:
        states.append(OK if p["read_ms"] <= 1500 else AVISO)
        proof.append("leitura dos períodos em %d ms" % p["read_ms"])
    if p.get("cpu") is not None:
        states.append(OK if p["cpu"] <= 60 else AVISO)
        proof.append("processador: %d%% de um núcleo" % p["cpu"])
    for tf, r in sorted(_fresh_returns(c).items()):
        states.append(OK if r["draw_ms"] <= 250 else AVISO)
        proof.append("desenho no MetaTrader %s em %s ms" % (TF_NAME[tf], num(r["draw_ms"], 0)))
    if not states:
        return item(n, key, title, NEUTRO, "Ainda sem medições.")
    state = worst(states)
    text = {OK: "Sem lentidão.", AVISO: "Mais lento que o normal.", FALHA: "A rotina de mercado parou."}[state]
    return item(n, key, title, state, text, "; ".join(proof))


def _behind(log, r, slack=15):
    """O grafico respondeu com uma leitura trocada ha mais de `slack` segundos? log: [(hora, numero)] ja gravados."""
    if not log:
        return False
    for i in range(len(log) - 1, -1, -1):
        if log[i][1] == r["seq"]:                       # valeu ate a gravacao seguinte (a ultima ainda vale)
            return i + 1 < len(log) and r["utc"] - log[i + 1][0] > slack
    return r["utc"] - log[0][0] > slack                 # numero desconhecido: ja houve tempo de ler um dos nossos?


def c_modules(c):
    n, key, title = 14, "comunicacao", "Módulos se comunicando"
    if c["src"] != "mt5" or not c["mt5"].get("connected"):
        return item(n, key, title, NEUTRO, "Sem o MetaTrader 5 conectado não há o que conferir.")
    if not c["bridge"]["enabled"]:
        return item(n, key, title, NEUTRO, "A leitura no MetaTrader 5 está desligada nas configurações.")
    if c["bridge"].get("error"):
        return item(n, key, title, FALHA, "Não consegui gravar a leitura para o MetaTrader 5.", c["bridge"]["error"])
    fresh = _fresh_returns(c)
    if not fresh:
        if not c["bridge"].get("installed"):
            return item(n, key, title, NEUTRO, "O indicador OURO Leitura IA ainda não está no MetaTrader 5: rode INSTALAR_NO_MT5.")
        return item(n, key, title, AVISO, "O indicador está instalado, mas nenhum gráfico respondeu.",
                    "abra um gráfico do ouro em M1, M5, M15, H1 ou H4 com o OURO Leitura IA")
    late = [TF_NAME[tf] for tf, r in fresh.items() if _behind(c["bridge"]["log"].get(tf), r)]
    robot = robot_state(c)
    proof = "gráficos que responderam: %s; robô de stop e alvo: %s" % (
        ", ".join(TF_NAME[tf] for tf in sorted(fresh, key=lambda t: list(TF_NAME).index(t))), robot["short"])
    if late:
        return item(n, key, title, FALHA, "O gráfico %s não recebeu a última leitura." % ", ".join(late), proof)
    if robot["code"] in (FALHA, AVISO):
        return item(n, key, title, robot["code"], robot["text"] + ".", proof)
    return item(n, key, title, OK, "O MetaTrader 5 recebeu a última leitura e respondeu.", proof)


CHECKS = (c_connection, c_symbol, c_prices, c_ticks, c_candles, c_indicators, c_marks, c_criteria, c_tooltips, c_history, c_news,
          c_errors, c_load, c_modules)


def run(c):
    """As 14 verificacoes. Uma que quebre vira falha dela mesma e nao impede as outras."""
    out = []
    for i, fn in enumerate(CHECKS, 1):
        try:
            out.append(fn(c))
        except Exception as e:  # noqa: BLE001
            out.append(item(i, fn.__name__[2:], "Verificação %d" % i, FALHA, "A própria verificação falhou.", "%s: %s" % (e.__class__.__name__, e)))
    return out


# ------------------------------------------------------------------ o estado em poucas palavras

def state(code, text, short):
    """text: a frase do indicador de saude; short: a mesma coisa para a linha do painel, que ja tem o rotulo."""
    return {"code": code, "text": text, "short": short}


def data_state(c):
    """Conexao e precos, com os nomes combinados para o indicador de saude."""
    h, age = c["health"], c["health"].get("tick_age_s")
    if c["src"] != "mt5":
        return state(NEUTRO, "Usando a referência externa", "não usado")
    if h["phase"] == "conectando":
        return state(NEUTRO, "Conectando ao MetaTrader 5", "conectando")
    if h["phase"] in ("sem_pacote", "desconectado"):
        return state(FALHA, "MetaTrader 5 desconectado", "desconectado")
    if h["phase"] == "sem_servidor":
        return state(FALHA, "MetaTrader 5 sem conexão com a corretora", "sem conexão com a corretora")
    if not c["market_open"]:
        return state(NEUTRO, "Mercado fechado", "conectado, mercado fechado")
    if age is None or age > 90:
        return state(FALHA, "Dados desatualizados", "sem preço novo há %s" % ago(age) if age is not None else "nenhum preço recebido")
    if age > TICK_OK:
        return state(AVISO, "Conectado, mas sem novos ticks", "sem novos ticks há %s" % ago(age))
    return state(OK, "Conectado e recebendo dados", "conectado, recebendo dados")


def ai_state(c):
    if c["src"] == "mt5" and c["health"]["phase"] == "conectando":
        return state(NEUTRO, "IA iniciando", "iniciando")
    if c["src"] == "mt5" and not c["health"].get("usable"):
        return state(AVISO, "IA sem novas análises", "sem novas análises (preço parado)")
    if not c["market_open"]:
        return state(NEUTRO, "IA em espera", "em espera, mercado fechado")
    last = max((r["time"] for r in (c.get("readings") or {}).values()), default=None)
    if last is None and c["uptime"] <= 90:
        return state(NEUTRO, "IA iniciando", "iniciando")
    if last is None or c["now"] - last > 90:
        return state(FALHA, "IA sem novas análises", "sem novas análises")
    return state(OK, "IA funcionando", "funcionando")


def news_state(c):
    code = c_news(c)["estado"]
    return state(code, *{OK: ("Monitoramento de notícias funcionando", "funcionando"),
                         AVISO: ("Notícias: poucas fontes responderam", "poucas fontes responderam"),
                         FALHA: ("Monitoramento de notícias parado", "parado"),
                         NEUTRO: ("Notícias: primeira verificação", "primeira verificação")}[code])


def robot_state(c):
    """Robo de stop e alvo (OURO_StopAlvo). Ligado = sinal de vida recente E o MetaTrader 5 deixando ele agir."""
    bot, name = c.get("robot") or {}, "Robô de stop e alvo"
    r = bot.get("life")
    if not c["mt5"].get("connected"):
        return state(NEUTRO, name + " sem conexão para conferir", "sem conexão")
    if r is None:
        return state(NEUTRO, name + " fora dos gráficos", "instalado, fora dos gráficos" if bot.get("installed") else "não instalado")
    age, where = c["now"] - r["utc"], "%s %s" % (r["symbol"], ROBOT_TF.get(r["period"], ""))
    if r["on"] and age <= ROBOT_MAX:
        if r["blocked"] in ROBOT_BLOCK:
            return state(FALHA, "%s ligado, mas sem poder agir: %s" % (name, ROBOT_BLOCK[r["blocked"]]), "ligado, sem permissão")
        if r["blocked"]:
            return state(NEUTRO, name + " esperando a conexão com a corretora", "conectando")
        if r["failure"]:
            return state(AVISO, "%s: a corretora recusou a última alteração (código %d); confira o stop das posições abertas" % (name, r["failure"]),
                         "ligado, última alteração recusada")
        return state(OK, "%s ligado no gráfico %s" % (name, where), "ligado no " + where)
    if not r["on"] and r["exit"] in ROBOT_LEFT:
        return state(NEUTRO, name + " desligado: foi retirado do gráfico", "desligado por você")
    return state(FALHA, "%s parado há %s: posições novas ficam sem stop automático" % (name, ago(age)), "parado há %s" % ago(age))


def summary(c, items=None):
    """O estado para o topo do painel. Qualquer falha medida aparece; verde so quando nada falhou.

    items: resultado de run() mais recente. Sem ele, o resumo so fala do que acabou de medir.
    """
    data, ai, news = data_state(c), ai_state(c), news_state(c)
    failed = [x for x in items or [] if x["estado"] == FALHA]
    warned = [x for x in items or [] if x["estado"] == AVISO]
    head = data
    if data["code"] != FALHA:
        if failed:
            head = {"code": FALHA, "text": "Falha em algum módulo: %s" % MODULE[failed[0]["id"]]}
        elif ai["code"] == FALHA:
            head = ai
        elif news["code"] == FALHA:
            head = {"code": AVISO, "text": news["text"]}
    return {"code": head["code"], "text": head["text"], "data": data, "ai": ai, "news": news, "robot": robot_state(c),
            "failed": [x["id"] for x in failed], "warned": [x["id"] for x in warned],
            "ok": sum(1 for x in items or [] if x["estado"] == OK), "total": len(items or [])}
