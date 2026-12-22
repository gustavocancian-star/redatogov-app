"""Painel lateral de informacoes: o que saiu de cima do grafico, em quatro secoes curtas.

As mesmas linhas aparecem na pagina (aba Resumo) e no painel do indicador OURO_Leitura_IA, no MetaTrader 5.
Este modulo so organiza o que ja foi calculado; nao busca preco, nao calcula sinal e nao inventa valor:
o que nao esta disponivel sai como "sem dados".

Cada linha: {"k": rotulo, "v": valor, "tone": tom, "hint": explicacao longa (opcional), "mark": id da marcacao}.
Tons: compra, venda, ok, aviso, falha, neutro (cinza) ou None (texto normal).
"""

import time

import structure
import visual
from scenario import TF_LABEL, clock_local, word
from visual import TF_NAME, num, preco

SECTIONS = (("mercado", "Mercado"), ("ia", "Análise da IA"), ("noticias", "Notícias"), ("status", "Status do robô"))
SEM = "sem dados"


def row(k, v, tone=None, hint=None, mark=None):
    out = {"k": k, "v": v}
    if tone:
        out["tone"] = tone
    if hint:
        out["hint"] = hint
    if mark:
        out["mark"] = mark
    return out


def side_tone(d):
    return "compra" if d in (1, "up") else ("venda" if d in (-1, "down") else "neutro")


def ago(seconds):
    s = int(max(0, seconds))
    if s < 90:
        return "há %d s" % s
    if s < 5400:
        return "há %d min" % (s // 60)
    if s < 48 * 3600:
        return "há %d h" % (s // 3600)
    return "há %d dias" % (s // 86400)


def listed(names):
    """['H1', 'H4', 'D1'] -> 'H1, H4 e D1'"""
    return names[0] if len(names) == 1 else "%s e %s" % (", ".join(names[:-1]), names[-1])


def volatility(bars):
    """ATR atual comparado com a mediana das ultimas 120 barras (o mesmo criterio do historico)."""
    atrs = [a for a in structure.atr_list(bars)[-120:] if a] if bars else []
    if not atrs:
        return None
    med = sorted(atrs)[len(atrs) // 2]
    ratio = atrs[-1] / med if med else 1.0
    return {"atr": atrs[-1], "ratio": ratio, "label": "baixa" if ratio < 0.8 else ("alta" if ratio > 1.25 else "normal")}


def trend_text(mtf):
    """Tendencia predominante: H1 (a referencia do painel), com H4 e D1 ao lado."""
    by = {m["tf"]: m["dir"] for m in mtf or []}
    main = next((tf for tf in ("1h", "4h", "15m") if by.get(tf)), None)
    if not main:
        return "indefinida", 0, "Sem estrutura definida nos tempos maiores."
    d = by[main]
    sign = 1 if d == "up" else -1
    bigger = [tf for tf in ("4h", "1d") if by.get(tf) and tf != main]
    same = [TF_NAME[tf] for tf in [main] + bigger if by[tf] == d]
    other = [TF_NAME[tf] for tf in bigger if by[tf] != d]
    text = "%s no %s" % (word(sign), listed(same))
    if other:
        text += "; %s em %s" % (listed(other), word(-sign))
    return text, d, "Estrutura de topos e fundos: a referência é o %s e os tempos maiores mostram o contexto." % TF_NAME[main]


def market(quote, bars, tf, mtf, usable=True, note=None):
    out = []
    q = quote or {}
    bid, ask = q.get("bid"), q.get("ask")
    last = bars[-1][4] if bars else None
    out.append(row("Preço", preco(bid if bid else last) if (bid or last) else SEM, None if usable else "aviso",
                   note or "Preço Bid da corretora: por ele você vende. É o mesmo que desenha os candles."))
    out.append(row("Bid / Ask", "%s / %s" % (preco(bid), preco(ask)) if bid and ask else SEM, None,
                   "Bid: por quanto você vende agora. Ask: por quanto você compra agora."))
    spread = q.get("spread")
    out.append(row("Spread", "%s" % preco(spread) if spread is not None else SEM, None,
                   "Diferença entre comprar e vender agora, em dólares por onça."))
    v = volatility(bars)
    out.append(row("Volatilidade", "%s (ATR %s)" % (v["label"], num(v["atr"], 2)) if v else SEM,
                   "aviso" if v and v["label"] == "alta" else None,
                   "ATR de 14 barras do %s, comparado com a mediana das últimas 120 barras." % TF_NAME.get(tf, tf)))
    text, d, hint = trend_text(mtf)
    out.append(row("Tendência", text, side_tone(d), hint))
    return out


def last_signal(an, marks, now):
    """A marcacao mais recente entre estrutura e armadilhas (a que apareceu por ultimo)."""
    best = None
    for m in marks or []:
        if m["cat"] not in ("estr", "trap") or m["state"] == "invalidated":
            continue
        t = m["t"]
        if m["cat"] == "trap":                   # vale o momento em que o preco voltou ou confirmou
            tr = next((x for x in an["traps"] if m["id"] == "TR_%d_%d" % (x["t_start"], round(x["level"] * 100))), None)
            t = (tr or {}).get("t_confirm") or (tr or {}).get("t_reclaim") or t
        if best is None or t > best[0]:
            best = (t, m)
    return best


def analysis(an, sc, marks, now):
    out = []
    if not an:
        return [row("Análise", SEM, "neutro", "Sem candles suficientes para analisar.")]
    sig = last_signal(an, marks, now)
    if sig:
        t, m = sig
        out.append(row("Último sinal", "%s, %s" % (m["summary"], clock_local(t, now)), side_tone(m["dir"]), None, m["id"]))
    else:
        out.append(row("Último sinal", "nenhum", "neutro"))
    tr = visual.best_trap(an["traps"])
    if tr:
        m = next((x for x in marks or [] if x["cat"] == "trap" and x["id"] == "TR_%d_%d" % (tr["t_start"], round(tr["level"] * 100))), None)
        state = m["state"] if m else "possible"
        out.append(row("Armadilha", "%s %s em %s" % ("Bull trap" if tr["side"] == "bull_trap" else "Bear trap",
                                                     "possível" if state == "possible" else "confirmada", preco(tr["level"])),
                       side_tone(tr["dir"]), None, m["id"] if m else None))
    else:
        out.append(row("Armadilha", "nenhuma ativa", "neutro"))
    parts, first = [], None
    for side, name in (("above", "acima"), ("below", "abaixo")):
        lv = (an["levels"][side] or [None])[0]
        if lv:
            parts.append("%s %s" % (name, preco(lv["price"])))
            first = first or "LQ_%s_%d" % ("A" if side == "above" else "B", round(lv["price"] * 100))
    out.append(row("Liquidez", ", ".join(parts) or "nenhuma mapeada", None if parts else "neutro", None, first))
    tr_ = an["trend"]
    d = tr_["dir"]
    text = "%s" % (word(1 if d == "up" else -1) if d else "indefinida")
    if d and tr_["run"] > 1:
        text += ", %d rompimentos seguidos" % tr_["run"]
    out.append(row("Estrutura %s" % TF_NAME[an["tf"]], text, side_tone(d)))
    for s in (sc or {}).get("scenarios", []):
        if s["id"] == "wait":
            reason = (s.get("reasons") or [""])[0]
            out.append(row("Neutro", "prevalece: aguardar" if s["prevails"] else "não prevalece", "neutro", reason))
            continue
        name = "Comprador" if s["id"] == "buy" else "Vendedor"
        value = "%d de %d, %s" % (s["points"], s["max"], s["state_label"])
        out.append(row(name, value, side_tone(1 if s["id"] == "buy" else -1) if s["prevails"] else None,
                       s.get("setup") or s.get("trigger"),
                       ("SG_C" if s["id"] == "buy" else "SG_V") if s.get("entry") else None))
    return out


IMPACT_WORD = {"positivo": "a favor do ouro", "negativo": "contra o ouro", "incerto": "efeito incerto"}
IMPACT_TONE = {"positivo": "compra", "negativo": "venda", "incerto": "neutro"}


def news_rows(snap, events, now, limit=3):
    out = []
    items = [it for it in (snap or {}).get("items", []) if it.get("relevance") in ("alto", "médio", "medio")
             and it.get("stance") != "relato"]
    rank = {"alto": 0}
    items.sort(key=lambda it: (rank.get(it["relevance"], 1) if now - it["published"] <= 6 * 3600 else 2, -it["published"]))
    for it in items[:limit]:
        out.append(row(clock_local(it["published"], now), str(it.get("label") or it.get("title") or "")[:90],
                       IMPACT_TONE.get(it.get("impact")),
                       "%s Efeito provável: %s." % (str(it.get("title") or "")[:180], IMPACT_WORD.get(it.get("impact"), "incerto"))))
        out[-1]["impact"] = IMPACT_WORD.get(it.get("impact"), "efeito incerto")
    if not out:
        ready = (snap or {}).get("ready")
        out.append(row("Notícias", "nenhuma relevante agora" if ready else "ainda carregando", "neutro"))
    nxt = [e for e in events or [] if e["time"] >= now and e.get("impact") == "alto"][:2] or \
          [e for e in events or [] if e["time"] >= now][:1]
    for e in nxt:
        mins = int((e["time"] - now) // 60)
        when = "em %d min" % mins if mins < 120 else ("em %d h" % (mins // 60) if mins < 48 * 60 else "em %d dias" % (mins // 1440))
        out.append(row("Agenda", "%s, %s (%s)" % (e["title"], clock_local(e["time"], now), when),
                       "aviso" if mins <= 30 and e.get("impact") == "alto" else None,
                       "Indicador dos EUA de impacto %s." % ("alto" if e.get("impact") == "alto" else "médio")))
    if not nxt:
        out.append(row("Agenda", "sem indicador forte à frente", "neutro"))
    return out


def _clock(ts):
    return time.strftime("%H:%M:%S", time.localtime(ts))


def status(summary, items, now, last_tick=None, last_read=None):
    """Status do robo. summary e items vem das verificacoes de saude.py, nunca do fato de o programa estar aberto."""
    out = [row("Módulo de IA", summary["ai"]["short"], summary["ai"]["code"], summary["ai"]["text"] + "."),
           row("MetaTrader 5", summary["data"]["short"], summary["data"]["code"], summary["data"]["text"] + "."),
           row("Notícias", summary["news"]["short"], summary["news"]["code"], summary["news"]["text"] + "."),
           row("Stop e alvo", summary["robot"]["short"], summary["robot"]["code"], summary["robot"]["text"] + "."),
           row("Último preço", _clock(last_tick) if last_tick else SEM, None, "Hora do último tick recebido da corretora, no relógio deste computador."),
           row("Última análise", _clock(last_read) if last_read else SEM)]
    bad = [x for x in items or [] if x["estado"] == "falha"] or [x for x in items or [] if x["estado"] == "aviso"]
    if not items:
        out.append(row("Erros", "ainda verificando", "neutro"))
    elif bad:
        out.append(row("Erros", "%s: %s" % (bad[0]["titulo"], bad[0]["texto"]), bad[0]["estado"], bad[0]["prova"]))
    else:
        out.append(row("Erros", "nenhum", "ok"))
    if items:
        good, idle = sum(1 for x in items if x["estado"] == "ok"), sum(1 for x in items if x["estado"] == "neutro")
        out.append(row("Verificações", "%d de %d certas%s" % (good, len(items), ", %d em espera" % idle if idle else ""),
                       "falha" if summary["failed"] else ("aviso" if summary["warned"] else "ok" if good else "neutro")))
    return out


def build(an, sc, marks, quote, bars, tf, mtf, snap, events, status_rows, now, usable=True, note=None):
    """As quatro secoes do painel lateral."""
    return {
        "titles": [list(s) for s in SECTIONS], "tf": tf, "tf_label": TF_LABEL.get(tf, tf), "time": int(now),
        "mercado": market(quote, bars, tf, mtf, usable, note),
        "ia": analysis(an, sc, marks, now),
        "noticias": news_rows(snap, events, now),
        "status": status_rows or [],
    }
