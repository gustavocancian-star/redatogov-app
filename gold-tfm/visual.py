"""Camada de representacao grafica: transforma a analise pronta em marcacoes para desenhar.

    motor de analise          structure.py, indicators.py, scenario.py, news.py   (nao sabem que existe tela)
    representacao grafica     visual.py  ->  static/marcas.js (navegador) e mt5/OURO_Leitura_IA.mq5 (MetaTrader 5)
    painel de informacoes     painel.py
    alertas                   scenario.AlertEngine
    conexao com o MT5         mt5feed.py (leitura de precos) e mt5bridge.py (arquivo que o indicador le)

Este modulo NAO calcula sinal nenhum: recebe o que o motor calculou e decide como mostrar (cor, simbolo,
estilo de linha, prioridade, em que modo aparece) e escreve a explicacao de cada marcacao. Esconder uma
marcacao na tela nunca muda a analise: os modos e as categorias sao filtros de exibicao, aplicados no fim.

Estados (o estado vem do motor; uma possibilidade nunca vira confirmacao aqui):
    possible     padrao em formacao                      linha tracejada, simbolo vazado, "?" no texto
    confirmed    criterios tecnicos atendidos            linha continua, simbolo preenchido
    invalidated  as condicoes deixaram de existir        cinza, apagada
    neutral      sem confirmacao suficiente / so aviso   cinza, pontilhada
"""

import structure
from scenario import clock_local

# ------------------------------------------------------------------ identidade visual

# candles e fundo: padrao obrigatorio definido pelo usuario (o mesmo no painel e no MetaTrader 5)
CANDLES = {"alta": "#005AE6", "baixa": "#000000", "fundo": "#FFFFFF"}

# cada cor tem uma finalidade so. Os tons foram escolhidos por calculo: distinguiveis entre si, inclusive nas
# formas comuns de daltonismo, com contraste minimo de 3:1 no branco e diferentes do azul e do preto dos candles.
# "text" e o mesmo matiz mais escuro, para escrever (contraste acima de 5,5:1).
PALETTE = {
    "compra": {"hex": "#159EAA", "text": "#0B6B73", "nome": "Verde-azulado", "uso": "possível oportunidade de compra"},
    "venda": {"hex": "#CF8430", "text": "#9A5200", "nome": "Laranja", "uso": "possível oportunidade de venda"},
    "liquidez": {"hex": "#8956A3", "text": "#6D4494", "nome": "Roxo", "uso": "região de liquidez"},
    "suporte": {"hex": "#347E2F", "text": "#2F6429", "nome": "Verde", "uso": "suporte e interesse comprador"},
    "resistencia": {"hex": "#853628", "text": "#86331B", "nome": "Terracota", "uso": "resistência e interesse vendedor"},
    "neutro": {"hex": "#7B838F", "text": "#5A626D", "nome": "Cinza", "uso": "neutro, pendente ou invalidado"},
    "tendencia": {"hex": "#5B6B82", "text": "#46536A", "nome": "Ardósia", "uso": "tendência e estrutura"},
}
ZONE_ALPHA = 0.13            # preenchimento das faixas: transparente o bastante para os candles ficarem nitidos

STATES = {
    "possible": {"label": "Possível", "line": "dash", "fill": False, "text": "padrão em formação"},
    "confirmed": {"label": "Confirmada", "line": "solid", "fill": True, "text": "critérios técnicos atendidos"},
    "invalidated": {"label": "Invalidada", "line": "dot", "fill": False, "text": "as condições deixaram de existir"},
    "neutral": {"label": "Neutra", "line": "dot", "fill": False, "text": "sem confirmação suficiente"},
}

MODES = (
    {"id": "limpo", "level": 1, "label": "Limpo",
     "text": "Preço, tendência principal, suportes, resistências e o sinal mais relevante."},
    {"id": "analise", "level": 2, "label": "Análise",
     "text": "Acrescenta liquidez, armadilhas, BOS, CHOCH, FVG e Order Blocks."},
    {"id": "completo", "level": 3, "label": "Completo",
     "text": "Tudo o que a IA calculou, inclusive análises antigas e invalidadas."},
)
DEFAULT_MODE = "limpo"

CATEGORIES = (                # level: primeiro modo em que a categoria aparece
    {"id": "sr", "label": "Suportes e resistências", "short": "S/R", "level": 1},
    {"id": "sinal", "label": "Sinais de compra e venda", "short": "Sinal", "level": 1},
    {"id": "trap", "label": "Armadilhas", "short": "Trap", "level": 1},
    {"id": "liq", "label": "Liquidez", "short": "Liq", "level": 2},
    {"id": "estr", "label": "BOS e CHOCH", "short": "BOS", "level": 2},
    {"id": "zona", "label": "FVG e Order Blocks", "short": "OB/FVG", "level": 2},
    {"id": "evento", "label": "Notícias e eventos", "short": "Evento", "level": 2},
    {"id": "media", "label": "Tendência (médias)", "short": "Média", "level": 1},
    {"id": "outros", "label": "Divergências e rejeições", "short": "Div", "level": 3},
)

TF_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
TF_NAME = {"1m": "M1", "5m": "M5", "15m": "M15", "1h": "H1", "4h": "H4", "1d": "D1"}

# limites de exibicao (em barras e em ATR): so afetam o desenho
SPAN = 150                   # uma linha horizontal nao comeca mais de 150 barras para tras
OLD = 60                     # evento com mais de 60 barras perde o texto e fica apagado
LIQ_DEPTH = 0.20             # x ATR: altura da faixa de liquidez desenhada alem do nivel
TALL = 1.5                   # x ATR: zona mais alta que isso fica so com a borda, sem preenchimento
SR_GAP = 0.8                 # x ATR: distancia minima entre os dois suportes (ou resistencias) do modo Limpo
SR_REACH = 8.0               # x ATR: alcance da busca pelo mais testado
GROUP_SR = 0.25              # x ATR: niveis a menos disso de um suporte/resistencia dividem a mesma etiqueta
GROUP_LIQ = 0.15             # x ATR: idem, entre niveis de liquidez
TRAP_FRESH = 12              # barras: armadilha ainda acionavel (o mesmo limite usado nos cenarios)
CONFIDENCE_MIN_N = 30        # minimo de analises avaliadas para mostrar um percentual de acerto

INFO_KEYS = (("nome", "Padrão"), ("significado", "Significado"), ("motivo", "Por que a IA marcou"),
             ("criterios", "Critérios"), ("interpretacao", "Interpretação"), ("confirmacao", "Confirma se"),
             ("invalidacao", "Invalida se"), ("confianca", "Confiança"))


# ------------------------------------------------------------------ textos

def preco(x, digits=2):
    """4031.8 -> '4.031,80'"""
    if x is None:
        return "–"
    s = "{:,.{d}f}".format(float(x), d=digits)
    return s.replace(",", "\0").replace(".", ",").replace("\0", ".")


def num(x, digits=1):
    return ("%.*f" % (digits, x)).replace(".", ",")


def plural(n, one, many):
    return "%d %s" % (n, one if n == 1 else many)


def rgb(hex_color):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def blend(hex_color, alpha=ZONE_ALPHA, back="#FFFFFF"):
    """A cor que o olho ve quando hex_color e aplicada com transparencia sobre o fundo.

    O retangulo do MetaTrader 5 nao tem transparencia: la a faixa usa esta cor clara e fica atras dos candles.
    """
    a, b = rgb(hex_color), rgb(back)
    return "#%02X%02X%02X" % tuple(int(round(x * alpha + y * (1 - alpha))) for x, y in zip(a, b))


# ------------------------------------------------------------------ grau de confianca (so com estatistica)

def confidence_table(stats):
    """Resultados medidos por tipo e por (tipo, periodo), a partir das contagens do historico (historico.tally).

    stats: {tipo: tally} e {(tipo, tf): tally}. Sem historico, devolve {} e toda marcacao diz que nao ha base.
    """
    out = {}
    for key, t in (stats or {}).items():
        n = t.get("avaliadas") or 0
        out[key] = {"n": n, "hit": t.get("acertos") or 0, "pct": t.get("taxa_acerto"), "ci": t.get("ic_acerto")}
    return out


def confidence(kind, tf, table, evidence=None):
    """Texto do grau de confianca. So mostra percentual com pelo menos CONFIDENCE_MIN_N analises ja avaliadas."""
    tail = ""
    if evidence is not None:
        tail = " A nota de evidência %d/100 mede a qualidade do padrão, não a chance de acerto." % evidence
    if not kind:
        return {"ok": False, "n": 0, "text": "Não medido: o histórico não avalia este tipo de marcação." + tail}
    table = table or {}
    for key, where in (((kind, tf), "no %s" % TF_NAME.get(tf, tf)), (kind, "somando todos os tempos gráficos")):
        r = table.get(key)
        if r and r["n"] >= CONFIDENCE_MIN_N and r.get("ci"):
            return {"ok": True, "n": r["n"], "pct": r["pct"], "ci": r["ci"],
                    "text": "%s%% de acerto em %d análises avaliadas %s (intervalo de 95%%: %s%% a %s%%).%s" % (
                        num(r["pct"], 0), r["n"], where, num(r["ci"][0], 0), num(r["ci"][1], 0), tail)}
    n = (table.get(kind) or {}).get("n", 0)
    return {"ok": False, "n": n, "text": "Sem base estatística: %d de %d análises deste tipo já avaliadas no seu histórico.%s"
                                         % (n, CONFIDENCE_MIN_N, tail)}


def info(nome, significado, motivo, criterios, interpretacao, confirmacao, invalidacao, conf):
    return {"nome": nome, "significado": significado, "motivo": motivo, "criterios": criterios,
            "interpretacao": interpretacao, "confirmacao": confirmacao, "invalidacao": invalidacao,
            "confianca": conf["text"], "confianca_ok": conf["ok"]}


# ------------------------------------------------------------------ uma marcacao

def mark(mid, cat, code, state, color, level, prio, strokes, label, inf, direction=None, summary=None, old=False,
         t=None, price=None):
    """Uma marcacao: o que desenhar (strokes), o texto curto (label) e a explicacao completa (info).

    strokes: level (linha ate a margem), zone (faixa ate a ultima barra ou ate t2), segment (reta entre dois pontos),
    arrow (seta fora do candle), margin e margin_zone (so na margem direita), vertical e ema. Um traco com "level"
    so aparece a partir daquele modo.
    """
    return {"id": mid, "cat": cat, "code": code, "dir": direction, "state": state,
            "color": "neutro" if state in ("invalidated", "neutral") and cat not in ("media", "evento") else color,
            "level": level, "prio": prio, "old": bool(old), "group": None, "t": t, "price": price,
            "strokes": strokes, "label": label, "summary": summary or inf["nome"], "info": inf}


def tag(p, text, sym=False):
    """Etiqueta na margem direita, na altura do preco p (depois do ultimo candle: nunca cobre o preco)."""
    return {"at": "margin", "t": None, "p": p, "side": "above", "text": text, "sym": sym}


def note(t, p, side, text, sym=False):
    """Etiqueta curta junto de um candle, do lado de fora dele (quem desenha procura lugar livre)."""
    return {"at": "point", "t": t, "p": p, "side": side, "text": text, "sym": sym}


def _start(t, last, step):
    """Onde uma linha comeca: no proprio ponto de origem, mas nunca mais de SPAN barras para tras."""
    return int(max(t or 0, last - SPAN * step))


# ------------------------------------------------------------------ categorias

def pick_levels(bars, an):
    """Suportes e resistencias para mostrar: o mais proximo e o mais testado de cada lado.

    Usa as mesmas funcoes do motor (find_swings e support_resistance), so pedindo mais regioes: as tres mais
    proximas que a analise guarda costumam ficar coladas umas nas outras. A analise em si nao muda.
    """
    px, atr = an["price"], an["atr"] or 0.0
    near = {k: [dict(z, near=True) for z in an["sr"][k]] for k in ("res", "sup")}
    if not bars or not atr:
        return near
    wide = structure.support_resistance(bars, structure.find_swings(bars, structure.PARAMS["swing_k"]), px, atr, top=10)
    out = {}
    for key in ("res", "sup"):
        zones = [{"price": round(z["price"], 2), "touches": z["touches"], "t_last": z["t_last"]} for z in wide[key]]
        main = zones[:1]
        far = [z for z in zones[1:] if SR_GAP * atr <= abs(z["price"] - main[0]["price"]) and abs(z["price"] - px) <= SR_REACH * atr]
        if far:                                      # o mais testado; empate: o mais perto
            main.append(max(far, key=lambda z: (z["touches"], -abs(z["price"] - px))))
        shown = {z["price"] for z in main}
        out[key] = main + [z for z in near[key] if z["price"] not in shown]
    return out


def marks_sr(an, step, table, bars=None):
    out, last = [], an["last_time"]
    picked = pick_levels(bars, an)
    for key, code, color, word, side in (("res", "R", "resistencia", "Resistência", "acima"),
                                         ("sup", "S", "suporte", "Suporte", "abaixo")):
        for i, z in enumerate(picked[key]):
            n = z["touches"]
            state = "confirmed" if n >= 2 else "possible"
            res = key == "res"
            inf = info(
                "%s %s" % (word, preco(z["price"])),
                "Faixa de preço em que o movimento já parou ou inverteu antes, %s do preço atual." % side,
                "%s %s nesta região nas últimas 400 barras do %s." % (
                    plural(n, "topo ou fundo relevante", "topos ou fundos relevantes"),
                    "se formou" if n == 1 else "se formaram", TF_NAME[an["tf"]]),
                "Topos e fundos com 5 barras de cada lado, a menos de 0,25 ATR um do outro (região de até 0,6 ATR). "
                "Confirmada com 2 toques ou mais; com 1 toque fica tracejada.",
                "Se o preço chegar e recuar, a região continua valendo. Se fechar além dela, costuma virar %s." % (
                    "suporte" if res else "resistência"),
                "Novo toque com recuo, visto no fechamento da barra." if n >= 2 else "Um segundo toque na mesma região.",
                "Fechamento %s de %s: deixa de ser %s." % ("acima" if res else "abaixo", preco(z["price"]), word.lower()),
                confidence(None, an["tf"], table))
            first = i < 2 and not (z.get("near") and i > 0)
            out.append(mark("SR_%s%d" % (code, i + 1), "sr", code, state, color, 1 if first else 3, 92 - 6 * i,
                            [{"kind": "level", "t1": _start(z["t_last"], last, step), "p": z["price"]}],
                            tag(z["price"], "%s %s%s" % (code, preco(z["price"]), " \u00d7%d" % n if n > 1 else "")), inf,
                            summary="%s %s (%s)" % (word, preco(z["price"]), plural(n, "toque", "toques")),
                            t=z["t_last"], price=z["price"]))
    return out


REF_NAME = {"PDH": "máxima do dia anterior", "PDL": "mínima do dia anterior", "PWH": "máxima da semana anterior",
            "PWL": "mínima da semana anterior", "Ásia máx": "máxima da sessão asiática", "Ásia mín": "mínima da sessão asiática"}


def _liq_words(lv):
    up = lv["side"] == "above"
    if lv["kind"] == "ref":
        parts = [REF_NAME.get(p.strip(), p.strip()) for p in lv["label"].split("/")]
        return lv["label"].replace(" / ", "/"), " e ".join(parts), "É a %s, um período já encerrado." % " e a ".join(parts)
    if lv["kind"] == "eq":
        return lv["label"], "topos iguais" if up else "fundos iguais", "%d %s na mesma altura (diferença de até 0,10 ATR)." % (
            lv["touches"], "topos" if up else "fundos")
    return "LIQ", "topo relevante" if up else "fundo relevante", "%s relevante ainda não ultrapassado, formado há %s." % (
        "Topo" if up else "Fundo", plural(lv["age"], "barra", "barras"))


def marks_liquidity(an, step, table):
    out, last, atr = [], an["last_time"], an["atr"] or 0.0
    for side in ("above", "below"):
        levels = an["levels"][side]                  # ja vem do mais perto para o mais longe
        strong = [lv for lv in levels if lv["kind"] in ("ref", "eq")]
        keep = {id(lv) for lv in (levels[:1] + strong[:1])}
        up = side == "above"
        for i, lv in enumerate(levels):
            code, what, why = _liq_words(lv)
            state = "confirmed" if lv["kind"] in ("ref", "eq") else "possible"
            deep = LIQ_DEPTH * atr
            lo, hi = (lv["price"], lv["price"] + deep) if up else (lv["price"] - deep, lv["price"])
            inf = info(
                "Liquidez em %s (%s)" % (preco(lv["price"]), what),
                "Região logo %s de um %s onde costumam ficar stops e ordens de rompimento. Ninguém vê essas ordens: é "
                "uma dedução a partir do gráfico." % ("acima" if up else "abaixo", "topo" if up else "fundo"),
                why,
                "O preço ainda não passou do nível. Continua se for %s ou nível de referência (dia, semana, Ásia); "
                "tracejada se for um %s só." % ("topos iguais" if up else "fundos iguais", "topo" if up else "fundo"),
                "O preço costuma ser atraído por essas regiões. Passar do nível e voltar é varredura (possível armadilha); "
                "passar e sustentar é rompimento.",
                "Varredura: a barra passa do nível e fecha de volta.",
                "O preço passa do nível: a liquidez foi consumida e a marcação sai do gráfico.",
                confidence(None, an["tf"], table))
            out.append(mark("LQ_%s_%d" % ("A" if up else "B", round(lv["price"] * 100)), "liq", code, state, "liquidez",
                            2 if id(lv) in keep else 3, 62 - 4 * i + (6 if lv["kind"] != "swing" else 0),
                            [{"kind": "zone", "t1": _start(lv["t0"], last, step), "lo": round(lo, 2), "hi": round(hi, 2),
                              "edge": lv["price"]}],
                            tag(lv["price"], code), inf,
                            summary="%s %s" % (code, preco(lv["price"])), t=lv["t0"], price=lv["price"]))
    return out


def _inside(label):
    """Nome do nivel no meio de uma frase: "Fundo" vira "fundo"; siglas (PDH, EQL) ficam como estao."""
    return label if label[:2].isupper() else label[:1].lower() + label[1:]


TRAP_STATE = {"forming": "possible", "confirmed": "confirmed", "invalidated": "invalidated", "failed": "invalidated"}


def best_trap(traps):
    """A armadilha que interessa agora: ainda acionavel; confirmada antes de possivel, depois a de maior evidencia."""
    live = [t for t in traps if t["state"] in ("forming", "confirmed") and t["age"] <= TRAP_FRESH and not t["hit_target"]]
    return max(live, key=lambda t: (t["state"] == "confirmed" and not t.get("provisional"), t["score"] or 0,
                                    t["t_start"]), default=None)


def marks_traps(an, step, table):
    out, last, tf = [], an["last_time"], an["tf"]
    best = best_trap(an["traps"])
    alive = sorted((t for t in an["traps"] if t["state"] in ("forming", "confirmed")),
                   key=lambda t: (t is best, -t["age"]), reverse=True)
    second = {id(t) for t in alive[:3]}
    for t in an["traps"]:
        bull = t["side"] == "bull_trap"
        state = TRAP_STATE[t["state"]]
        prov = bool(t.get("provisional"))
        if prov and state != "possible":             # decidida numa barra que ainda nao fechou: nao e confirmacao
            state = "possible"
        dead = state == "invalidated"
        side, back = ("acima", "abaixo") if bull else ("abaixo", "acima")
        how = "falso rompimento" if t["kind"] == "fakeout" else "varredura de liquidez"
        name = "Bull trap" if bull else "Bear trap"
        level = 1 if t is best else (2 if id(t) in second else 3)
        evid = "; ".join(t["evidence"])
        hist = "O alvo de %s já foi atingido." % preco(t["target"]) if t["hit_target"] else (
            "Alvo de referência: %s." % preco(t["target"]) if t.get("target") else "")
        if t["state"] == "forming":
            confirm = "Fechamento %s de %s em até %d barras." % (back, preco(t["confirm"]), structure.PARAMS["max_wait"])
        elif prov and not dead:
            confirm = "O preço passou de %s, mas a barra ainda está aberta: vale só no fechamento." % preco(t["confirm"])
        else:
            confirm = "%s com fechamento %s de %s." % ("Tinha confirmado" if dead and t.get("t_confirm") else
                                                       ("Não chegou a confirmar" if dead else "Confirmada"), back, preco(t["confirm"]))
        inf = info(
            "%s (%s)" % (name, how),
            "O preço passou %s de um %s, atraiu %s e voltou. Quem entrou no rompimento fica preso do lado errado." % (
                side, "topo" if bull else "fundo", "compradores" if bull else "vendedores"),
            "Passou de %s (%s) até %s e fechou de volta. %s" % (preco(t["level"]), _inside(t["level_label"]), preco(t["extreme"]),
                                                               evid[:1].upper() + evid[1:] + "." if evid else ""),
            "Passar do nível mais de 0,03 ATR e no máximo 1,5 ATR; voltar em até 4 barras; evidência de 45 ou mais (de 100).",
            ("As condições deixaram de existir: o movimento seguiu a favor do rompimento." if dead else
             "Aponta para possível %s, enquanto o extremo não for ultrapassado. %s" % ("queda" if bull else "alta", hist)).strip(),
            confirm,
            "Fechamento %s de %s." % (side, preco(t["invalid"])),
            confidence("armadilha", tf, table, t["score"]))
        tid = "TR_%d_%d" % (t["t_start"], round(t["level"] * 100))
        strokes = [{"kind": "arrow", "t": t["t_extreme"], "p": t["extreme"], "side": "above" if bull else "below"},
                   {"kind": "zone", "t1": t["t_start"], "t2": t["t_reclaim"] + step, "level": 2,
                    "lo": min(t["level"], t["extreme"]), "hi": max(t["level"], t["extreme"]), "edge": t["level"]}]
        if not dead:
            # linha da confirmacao: tracejada (falta confirmar) ate a ultima barra, ou cheia ate onde confirmou
            strokes.append({"kind": "segment", "t1": t["t_reclaim"], "p1": t["confirm"], "p2": t["confirm"], "level": 2,
                            "t2": max(t["t_reclaim"] + step, t["t_confirm"] or last)})
            if t.get("target") and not t["hit_target"]:
                strokes.append({"kind": "margin", "p": t["target"], "level": 3, "text": "alvo"})
        out.append(mark(tid, "trap", "TRAP", state, "venda" if bull else "compra", level, 85 if t is best else 58, strokes,
                        note(t["t_extreme"], t["extreme"], "above" if bull else "below",
                             "TRAP" + ("?" if state == "possible" else "")),
                        inf, direction=t["dir"], old=t["age"] > OLD,
                        summary="%s%s em %s" % (name, "?" if state == "possible" else (" invalidada" if dead else ""),
                                                preco(t["level"])), t=t["t_start"], price=t["level"]))
        out[-1]["score"] = t["score"]
    return out


def marks_structure(an, step, table):
    out, tf = [], an["tf"]
    events = an["events"]
    for i, e in enumerate(reversed(events)):         # do mais recente para o mais antigo
        up = e["dir"] == "up"
        choch = e["type"] == "CHOCH"
        prov = bool(e.get("provisional"))
        state = "possible" if prov else "confirmed"
        old = e["age"] > OLD
        code = "CHOCH" if choch else "BOS"
        inf = info(
            "%s de %s" % ("CHOCH (mudança de caráter)" if choch else "BOS (rompimento de estrutura)", "alta" if up else "baixa"),
            "Primeiro rompimento contra a tendência que vinha valendo: sinal de possível virada." if choch else
            "Rompimento a favor da tendência: a sequência de topos e fundos continua.",
            "Uma barra do %s fechou %s do último %s relevante, em %s." % (
                TF_NAME[tf], "acima" if up else "abaixo", "topo" if up else "fundo", preco(e["level"])),
            "Fechamento além do último topo ou fundo com 5 barras de cada lado. Só o pavio não conta.",
            "A estrutura do %s passou a ser de %s." % (TF_NAME[tf], "alta" if up else "baixa") if choch else
            "A estrutura do %s segue de %s." % (TF_NAME[tf], "alta" if up else "baixa"),
            "A barra ainda está aberta: vale só se fechar além de %s." % preco(e["level"]) if prov else "Já confirmado no fechamento.",
            "Rompimento com fechamento do lado oposto (um CHOCH de %s)." % ("baixa" if up else "alta"),
            confidence("choch" if choch else "bos", tf, table))
        out.append(mark("ST_%d" % e["t"], "estr", code, state, "tendencia", 2 if i < 3 else 3, 50 - 5 * i,
                        [{"kind": "segment", "t1": e["swing_t"], "p1": e["level"], "t2": e["t"], "p2": e["level"]}],
                        note(e["t"], e["level"], "above" if up else "below", code + ("?" if prov else ""), sym=True), inf,
                        direction=e["dir"], old=old,
                        summary="%s de %s em %s" % (code, "alta" if up else "baixa", preco(e["level"])),
                        t=e["t"], price=e["level"]))
    return out


def marks_zones(an, step, table):
    """Order blocks e FVG. No modo Analise so a mais proxima de cada lado; o resto fica no Completo."""
    out, last, px, atr = [], an["last_time"], an["price"], an["atr"] or 0.0
    prov_ev = next((e for e in an["events"] if e.get("provisional")), None)
    open_bar = bool(an.get("forming", True))

    def near(z):
        return 0.0 if z["lo"] <= px <= z["hi"] else min(abs(z["lo"] - px), abs(z["hi"] - px))

    for kind, zones in (("OB", an["order_blocks"]), ("FVG", an["fvgs"])):
        first = {}
        for z in sorted(zones, key=near):
            first.setdefault(z["dir"], id(z))
        for z in zones:
            bull = z["dir"] == "bull"
            size = z["hi"] - z["lo"]
            who = "comprador" if bull else "vendedor"
            if kind == "OB":
                # o rompimento que criou a zona aconteceu numa barra que ainda nao fechou
                prov = bool(prov_ev and z["event"] == prov_ev["type"] and (prov_ev["dir"] == "up") == bull
                            and z["t"] >= prov_ev["swing_t"])
                tested = z["state"] == "testado"
                inf = info(
                    "Order Block %s (%s a %s)" % (who, preco(z["lo"]), preco(z["hi"])),
                    "Último candle contrário antes do impulso que rompeu a estrutura. Marca de onde partiu a %s." % (
                        "força compradora" if bull else "força vendedora"),
                    "Dele saiu o impulso que fez o %s de %s." % ("CHOCH" if z["event"] == "CHOCH" else "BOS", "alta" if bull else "baixa"),
                    "Último candle de %s antes de um impulso de pelo menos 1 ATR que rompeu um %s com fechamento." % (
                        "baixa" if bull else "alta", "topo" if bull else "fundo"),
                    "Se o preço voltar à zona, pode haver nova %s.%s" % ("compra" if bull else "venda",
                                                                       " Já foi visitada uma vez: perde força." if tested else ""),
                    "Reação na zona: pavio de rejeição e fechamento de volta %s." % ("acima" if bull else "abaixo"),
                    "Fechamento %s de %s." % ("abaixo" if bull else "acima", preco(z["lo"] if bull else z["hi"])),
                    confidence(None, an["tf"], table))
                state, extra = "possible" if prov else "confirmed", "testado" if tested else "não testado"
            else:
                prov = open_bar and z["t"] >= last - step          # o terceiro candle ainda nao fechou
                pct = int(round(z["fill"] * 100))
                inf = info(
                    "FVG de %s (%s a %s)" % ("alta" if bull else "baixa", preco(z["lo"]), preco(z["hi"])),
                    "Espaço que o preço atravessou tão rápido que quase não houve negócio nos dois sentidos.",
                    "Entre a %s de um candle e a %s do segundo seguinte sobrou um vazio de %s ATR." % (
                        "máxima" if bull else "mínima", "mínima" if bull else "máxima", num(size / atr, 2) if atr else "?"),
                    "Três candles seguidos com vazio de pelo menos 0,15 ATR entre o primeiro e o terceiro.",
                    "O preço costuma voltar para preencher a lacuna. %s" % (
                        "%d%% já foi preenchido." % pct if pct else "Ainda não foi tocada."),
                    "Volta à lacuna com reação %s." % ("de alta" if bull else "de baixa"),
                    "Preenchimento completo: a marcação sai do gráfico.",
                    confidence(None, an["tf"], table))
                state, extra = "possible" if prov else "confirmed", "%d%% preenchida" % pct
            level = 2 if first[z["dir"]] == id(z) else 3
            edge, hollow = z["hi"] if bull else z["lo"], bool(atr and size > TALL * atr)
            out.append(mark("%s_%s_%d_%d" % (kind, "C" if bull else "V", z["t"], round(z["lo"] * 100)), "zona", kind, state,
                            "suporte" if bull else "resistencia", level, (48 if kind == "OB" else 44) - (0 if level == 2 else 20),
                            [{"kind": "zone", "t1": _start(z["t"], last, step), "lo": z["lo"], "hi": z["hi"],
                              "edge": edge, "hollow": hollow}],
                            tag(edge if hollow else round((z["lo"] + z["hi"]) / 2.0, 2), kind), inf,
                            direction="up" if bull else "down",
                            summary="%s %s %s a %s (%s)" % (kind, who, preco(z["lo"]), preco(z["hi"]), extra),
                            t=z["t"], price=z["hi"] if bull else z["lo"]))
    return out


def marks_signals(an, sc, table):
    """Cenarios comprador e vendedor. Ficam so na margem direita: nunca passam por cima dos candles."""
    out = []
    if not sc:
        return out
    sides = [s for s in sc["scenarios"] if s["id"] in ("buy", "sell")]
    active = [s for s in sides if s.get("entry") and s.get("stop") is not None and s["state"] != "sem_gatilho"]
    lead = max(active, key=lambda s: (s["prevails"], not s["blocked"], s["state"] == "ativo", s["points"]), default=None)
    for s in active:
        buy = s["id"] == "buy"
        word = "Compra" if buy else "Venda"
        state = "neutral" if s["blocked"] else ("confirmed" if s["prevails"] else "possible")
        ref = s["entry_ref"]
        why = s["setup"] or ""
        blocked = ("Bloqueado agora: %s" % sc["blockers"][0]["text"]) if s["blocked"] and sc["blockers"] else ""
        inf = info(
            "Possível %s: %s a %s" % (word.lower(), preco(s["entry"]["lo"]), preco(s["entry"]["hi"])),
            "Cenário %s montado pela IA: região de entrada, stop e alvo técnicos. É uma hipótese, não uma ordem nem uma "
            "previsão garantida." % ("comprador" if buy else "vendedor"),
            why[:1].upper() + why[1:] + "." if why else "",
            "%d de %d confirmações a favor%s." % (s["points"], s["max"], "; contra: " + "; ".join(s["against"][:2]).lower()
                                                if s["against"] else ""),
            "Stop em %s, alvo em %s (retorno de %s para cada 1 de risco). %s" % (
                preco(s["stop"]), preco(s["target"]), num(s["rr"] or 0), blocked or "Situação: %s." % s["state_label"]),
            s["trigger"] or "", s["invalid"] or "",
            confidence("cenario", an["tf"], table))
        inf["interpretacao"] = inf["interpretacao"].strip()
        color = "compra" if buy else "venda"
        out.append(mark("SG_%s" % ("C" if buy else "V"), "sinal", "C" if buy else "V", state, color, 1 if s is lead and not s["blocked"] else 2,
                        100 if s is lead else 80,
                        [{"kind": "margin_zone", "lo": s["entry"]["lo"], "hi": s["entry"]["hi"]},
                         {"kind": "margin", "p": s["stop"], "level": 2, "text": "SL"},
                         {"kind": "margin", "p": s["target"], "level": 2, "text": "TP"}],
                        tag(ref, "%s%s %s" % (word, "" if state == "confirmed" else "?", preco(ref)), sym=True),
                        inf, direction="up" if buy else "down",
                        summary="%s%s em %s (%s)" % (word, "" if state == "confirmed" else "?", preco(ref), s["state_label"]),
                        t=an["last_time"], price=ref))
    return out


def marks_events(news, events, now, table):
    """Indicadores dos EUA de alto impacto (Analise) e noticias relevantes (Completo): linha vertical fina."""
    out = []
    for e in events or []:
        if e.get("impact") != "alto" or not -4 * 3600 <= e["time"] - now <= 24 * 3600:
            continue
        ahead = e["time"] >= now
        inf = info(
            e["title"], "Divulgação econômica dos EUA de alto impacto, que costuma mexer com dólar, juros e ouro.",
            "Está na agenda da semana como alto impacto, às %s." % clock_local(e["time"], now),
            "Indicadores em dólar classificados como alto impacto pelo calendário econômico.",
            ("Perto do horário o spread abre e o preço pode varrer os dois lados." if ahead else
             "Já saiu: o movimento desta região pode ter sido causado pela notícia.") +
            (" Previsão %s, anterior %s." % (e.get("forecast") or "–", e.get("previous") or "–")),
            "O resultado aparece no horário marcado.", "Não se aplica: é um horário, não um padrão de preço.",
            confidence(None, "", table))
        out.append(mark("EV_%d" % e["time"], "evento", "EVENTO", "neutral", "neutro", 2, 40, [{"kind": "vertical", "t": int(e["time"])}],
                        {"at": "bottom", "t": int(e["time"]), "p": None, "side": "above", "text": "EVENTO", "sym": False}, inf,
                        t=int(e["time"]),
                        summary="%s às %s" % (e["title"], clock_local(e["time"], now))))
    for it in (news or {}).get("items", []):
        if it.get("relevance") != "alto" or not it.get("confirmed") or it.get("stance") == "relato" or now - it["published"] > 12 * 3600:
            continue
        good = it["impact"]
        inf = info(
            it.get("label") or "Notícia de alto impacto", str(it.get("title") or "")[:180],
            "Publicada às %s por %s." % (clock_local(it["published"], now), ", ".join((it.get("sources") or [])[:2]) or "fonte monitorada"),
            "Notícia confirmada, de relevância alta para o ouro.",
            "Efeito provável no ouro: %s." % good,
            "Reação do preço depois da publicação.", "Desmentido ou preço sem reação.",
            confidence("noticia", "news", table))
        out.append(mark("NW_%d" % it["published"], "evento", "NOTÍCIA", "neutral", "neutro", 3, 30,
                        [{"kind": "vertical", "t": int(it["published"])}],
                        {"at": "bottom", "t": int(it["published"]), "p": None, "side": "above", "text": "NOTÍCIA", "sym": False},
                        inf, t=int(it["published"]),
                        summary=str(it.get("label") or it.get("title") or "")[:80]))
    return sorted(out, key=lambda m: abs((m["t"] or 0) - now))[:12]


def marks_others(an, table):
    out, tf = [], an["tf"]
    for d in (an.get("indicators") or {}).get("divergences", []):
        bear = d["type"] == "bear"
        inf = info(
            "Divergência de %s no RSI" % ("baixa" if bear else "alta"),
            "O preço fez %s, mas o RSI não acompanhou: o movimento perde força." % ("um topo mais alto" if bear else "um fundo mais baixo"),
            "Preço de %s para %s; RSI de %s para %s." % (preco(d["p1"]), preco(d["p2"]), num(d["r1"]), num(d["r2"])),
            "Dois %s seguidos, com 5 a 60 barras entre eles, e diferença de pelo menos 2 pontos no RSI." % ("topos" if bear else "fundos"),
            "É sinal de perda de força, não de reversão garantida.",
            "Reversão com fechamento além do último %s." % ("fundo" if bear else "topo"),
            "Novo %s com o RSI acompanhando." % ("topo" if bear else "fundo"),
            confidence("divergencia", tf, table))
        out.append(mark("DV_%d" % d["t2"], "outros", "DIV", "possible", "venda" if bear else "compra", 3, 24,
                        [{"kind": "segment", "t1": d["t1"], "p1": d["p1"], "t2": d["t2"], "p2": d["p2"]}],
                        note(d["t2"], d["p2"], "above" if bear else "below", "DIV?"),
                        inf, direction=d["dir"], old=d["age"] > OLD, t=d["t2"], price=d["p2"],
                        summary="Divergência de %s" % ("baixa" if bear else "alta")))
    for r in an.get("rejections", []):
        up = r["dir"] == "up"
        inf = info(
            "Rejeição em %s" % preco(r["price"]), "Pavio longo: o preço foi até ali e voltou dentro da mesma barra.",
            "O pavio %s ocupou %d%% da barra." % ("de baixo" if up else "de cima", round(100 * r["wick"])),
            "Barra de pelo menos 0,8 ATR com um pavio de 55% ou mais do tamanho dela.",
            "Mostra defesa %s naquele preço. Sozinha não define direção." % ("compradora" if up else "vendedora"),
            "Continuação na barra seguinte.", "Fechamento além do pavio.", confidence(None, tf, table))
        out.append(mark("RJ_%d" % r["t"], "outros", "REJ", "neutral", "neutro", 3, 14,
                        [{"kind": "arrow", "t": r["t"], "p": r["price"], "side": "below" if up else "above", "small": True}],
                        None, inf, direction=r["dir"], t=r["t"], price=r["price"], summary="Rejeição em %s" % preco(r["price"])))
    return out


EMAS = (("ema200", 200, 1, "solid", 2, "tendência principal"), ("ema50", 50, 2, "solid", 1, "tendência intermediária"),
        ("ema20", 20, 3, "dot", 1, "ritmo de curto prazo"))


def marks_trend(an, table):
    """Medias moveis, em ardosia (cor neutra): indicam a tendencia sem competir com os candles."""
    out, ind = [], an.get("indicators") or {}
    for key, n, level, line, width, role in EMAS:
        v = ind.get(key)
        if v is None:
            continue
        above = an["price"] > v
        inf = info(
            "Média de %d barras (%s)" % (n, preco(v)), "Média móvel exponencial dos fechamentos: %s." % role,
            "O preço está %s da média, em %s." % ("acima" if above else "abaixo", preco(v)),
            "Média exponencial de %d períodos, igual à do MetaTrader 5." % n,
            "Preço %s da média favorece %s." % ("acima" if above else "abaixo", "compras" if above else "vendas"),
            "Preço se mantém deste lado nos fechamentos.", "Fechamento do outro lado da média.", confidence(None, an["tf"], table))
        out.append(mark("MM_%d" % n, "media", "MM%d" % n, "confirmed", "tendencia", level, 20,
                        [{"kind": "ema", "id": key, "n": n, "line": line, "width": width}], None, inf,
                        direction="up" if above else "down", price=v, summary="MM%d em %s" % (n, preco(v))))
    return out


# ------------------------------------------------------------------ montagem

def group(marks, atr):
    """Marcacoes no mesmo lugar dividem uma etiqueta so. A de menor prioridade aponta para a lider (campo group).

    Quem desenha mostra a lider e acrescenta o codigo da outra ("R1 · EQH"). Se a lider estiver desligada, a outra
    aparece sozinha: por isso o agrupamento e so um apontador, e nenhuma marcacao e descartada.
    """
    if not atr:
        return marks
    levels = sorted((m for m in marks if m["cat"] in ("sr", "liq")), key=lambda m: -m["prio"])
    for i, m in enumerate(levels):
        if m["cat"] != "liq":
            continue
        for lead in levels[:i]:
            if lead["group"]:
                continue
            tol = GROUP_SR if lead["cat"] == "sr" else GROUP_LIQ
            if abs(lead["price"] - m["price"]) <= tol * atr:
                m["group"] = lead["id"]
                break
    zones = [m for m in marks if m["cat"] == "zona"]
    for m in zones:                                  # FVG dentro (ou quase) de um order block do mesmo lado
        if m["code"] != "FVG":
            continue
        a = m["strokes"][0]
        for ob in zones:
            b = ob["strokes"][0]
            if ob["code"] == "OB" and ob["color"] == m["color"] and min(a["hi"], b["hi"]) - max(a["lo"], b["lo"]) >= 0.5 * (a["hi"] - a["lo"]):
                m["group"] = ob["id"]
                break
    return marks


def build(an, sc=None, news=None, events=None, now=0.0, stats=None, forming=True, bars=None):
    """-> lista de marcacoes, da mais importante para a menos importante. Nao altera nenhum dado de entrada.

    bars: as barras que o motor analisou (so para escolher quais suportes e resistencias mostrar).
    """
    if not an or an["tf"] not in TF_SECONDS:
        return []
    an = dict(an, forming=forming)                   # copia rasa: a analise original fica intacta
    step, table = TF_SECONDS[an["tf"]], confidence_table(stats)
    marks = (marks_signals(an, sc, table) + marks_sr(an, step, table, bars) + marks_traps(an, step, table) +
             marks_liquidity(an, step, table) + marks_structure(an, step, table) + marks_zones(an, step, table) +
             marks_events(news, events, now, table) + marks_others(an, table) + marks_trend(an, table))
    seen, out = set(), []
    for m in marks:                                  # nomes repetidos derrubariam uma marcacao no MetaTrader 5
        if m["id"] in seen:
            continue
        seen.add(m["id"])
        out.append(m)
    group(out, an["atr"])
    out.sort(key=lambda m: -m["prio"])
    return out


def visible(marks, mode=DEFAULT_MODE, off=()):
    """Filtro de exibicao: o que aparece num modo, com as categorias desligadas em `off`. So a tela muda."""
    level = next((m["level"] for m in MODES if m["id"] == mode), 1)
    return [m for m in marks if m["level"] <= level and m["cat"] not in off]


def spec():
    """Identidade visual para quem desenha (a pagina usa isto em vez de ter cores proprias)."""
    return {"palette": PALETTE, "candles": CANDLES, "zone_alpha": ZONE_ALPHA, "states": STATES, "modes": list(MODES),
            "default_mode": DEFAULT_MODE, "categories": list(CATEGORIES), "info_keys": [list(k) for k in INFO_KEYS],
            "old_bars": OLD}
