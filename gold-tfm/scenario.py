"""Cruza tres dimensoes - tecnica/estrutura, liquidez/armadilhas e noticias/macro -
e devolve SEMPRE tres cenarios: comprador (alta), vendedor (baixa) e neutro (aguardar).

Regras de prudencia (preservar capital vem antes de achar entradas):
  - noticia nunca gera sinal sozinha: so soma (ou tira) uma confirmacao de um gatilho
    que o PRECO ja deu (armadilha confirmada, reacao em zona);
  - sem gatilho confirmado, ou com poucas confirmacoes, o cenario que prevalece e o neutro;
  - evento de alto impacto chegando, mercado fechado ou dado atrasado bloqueiam os dois lados;
  - "confianca" e a contagem de confirmacoes a favor. NAO e probabilidade de acerto:
    no historico testado, nem armadilhas confirmadas nem mais confirmacoes tecnicas
    deram vantagem mensuravel depois do custo (ver LEIA-ME). Noticias nao puderam ser
    testadas: nao ha historico delas.

Tambem contem o motor de alertas (AlertEngine), que avisa uma unica vez cada evento novo.
"""

import json
import os
import threading
import time
from collections import deque

TF_NEXT = {"1m": "5m", "5m": "15m", "15m": "1h", "1h": "4h", "4h": "1d", "1d": None}
TF_LABEL = {"1m": "1 min", "5m": "5 min", "15m": "15 min", "1h": "1 h", "4h": "4 h", "1d": "diário"}
TF_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
MAX_POINTS = 10
MAX_RR = 3.0                                       # alvo mais distante que isso vira parcial em 3R
EVENT_BEFORE, EVENT_AFTER = 30 * 60, 10 * 60       # janela de bloqueio em torno de evento de alto impacto
NEWS_SETTLE = 15 * 60                              # espera depois de noticia de alto impacto


def sgn(d):
    return 1 if d in ("up", "bull") else (-1 if d in ("down", "bear") else 0)


def word(d):
    return "alta" if d > 0 else ("baixa" if d < 0 else "indefinida")


def money(x):
    return ("%.2f" % x).replace(".", ",")


def clock_local(ts, now=None):
    """Horario no relogio deste computador (o programa roda na maquina do usuario)."""
    lt = time.localtime(ts)
    if now is not None and time.localtime(now)[:3] != lt[:3]:
        return time.strftime("%d/%m %H:%M", lt)
    return time.strftime("%H:%M", lt)


# ------------------------------------------------------------------ as tres dimensoes

def dim_structure(an, mtf):
    tf = an["tf"]
    tr = an["trend"]
    d = sgn(tr["dir"])
    items = []
    last = tr.get("last")
    if d:
        det = " (último: %s há %d barras)" % (last["type"], last["age"]) if last else ""
        items.append({"sign": d, "text": "Estrutura do %s em %s%s" % (TF_LABEL[tf], word(d), det)})
    else:
        items.append({"sign": 0, "text": "Estrutura do %s ainda sem direção definida" % TF_LABEL[tf]})
    higher = TF_NEXT.get(tf)
    hd = 0
    for m in mtf:
        if m["tf"] == tf:
            continue
        s = sgn(m["dir"])
        if m["tf"] == higher:
            hd = s
        items.append({"sign": s, "text": "%s: %s" % (TF_LABEL[m["tf"]], word(s) if s else "sem direção definida"),
                      "tf": m["tf"]})
    ind = an.get("indicators")
    if ind:
        if ind["ema_order"] != "misturadas":
            s = 1 if ind["ema_order"] == "alta" else -1
            items.append({"sign": s, "text": "Médias EMA 20, 50 e 200 alinhadas para %s" % word(s)})
        else:
            items.append({"sign": 0, "text": "Médias EMA 20, 50 e 200 sem alinhamento (mercado sem tendência limpa)"})
        if ind.get("rsi") is not None:
            note = {"sobrecomprado": " (sobrecomprado)", "sobrevendido": " (sobrevendido)"}.get(ind["rsi_state"], "")
            items.append({"sign": 0, "text": "RSI 14 em %s%s" % (("%.0f" % ind["rsi"]), note)})
        for dv in ind.get("divergences", []):
            if dv["age"] <= 15:
                up = dv["type"] == "bull"
                items.append({"sign": 1 if up else -1, "text": "Divergência de %s no RSI: preço fez %s e o RSI não "
                              "acompanhou (perda de força, não reversão garantida)" % (
                                  "alta" if up else "baixa", "fundo mais baixo" if up else "topo mais alto")})
    elif tr.get("above_ema200") is not None:
        s = 1 if tr["above_ema200"] else -1
        items.append({"sign": s, "text": "Preço %s da média de 200 barras" % ("acima" if s > 0 else "abaixo")})
    rng = an.get("range")
    if rng and 0.0 <= rng["pos"] <= 1.0:
        items.append({"sign": 0, "text": "Preço em zona de %s (%d%% da faixa %s–%s)" % (
            rng["zone"], round(rng["pos"] * 100), money(rng["lo"]), money(rng["hi"]))})
    elif rng:
        items.append({"sign": 0, "text": "Preço %s da última faixa (%s–%s): %s rompido" % (
            "acima" if rng["pos"] > 1 else "abaixo", money(rng["lo"]), money(rng["hi"]),
            "topo" if rng["pos"] > 1 else "fundo")})
    if d and hd and d != hd:
        direction, label = 0, "em conflito: %s em %s, %s em %s" % (TF_LABEL[tf], word(d), TF_LABEL[higher], word(hd))
    elif d and (hd == d or not higher):
        direction, label = d, "%s, com o tempo maior de acordo" % word(d) if higher else word(d)
    elif d:
        direction, label = 0, "%s no %s, sem confirmação do tempo maior" % (word(d), TF_LABEL[tf])
    else:
        direction, label = 0, "sem direção definida"
    return {"id": "structure", "title": "Técnica e estrutura", "dir": direction, "label": label, "items": items,
            "trend": d, "higher": hd}


def dim_liquidity(an):
    items = []
    recent = [t for t in an["traps"] if t["state"] == "confirmed" and t["age"] <= 12 and not t["hit_target"]]
    forming = [t for t in an["traps"] if t["state"] == "forming"]
    for t in recent:
        items.append({"sign": sgn(t["dir"]), "trap": t["id"], "text": "%s CONFIRMADA em %s %s (evidência %d/100)" % (
            t["title"], t["level_label"], money(t["level"]), t["score"])})
    for t in forming:
        items.append({"sign": 0, "trap": t["id"], "text": "%s em formação em %s %s: falta confirmar" % (
            t["title"], t["level_label"], money(t["level"]))})
    for side, name in (("above", "acima"), ("below", "abaixo")):
        lv = (an["levels"][side] or [None])[0]
        if lv:
            items.append({"sign": 0, "text": "Liquidez %s mais próxima: %s %s (%s ATR)" % (
                name, lv["label"], money(lv["price"]), ("%.1f" % abs(lv["dist_atr"])).replace(".", ","))})
    vol = an.get("volume") or {}
    if vol.get("available") and vol.get("rvol_last_closed") is not None:
        rv = vol["rvol_last_closed"]
        items.append({"sign": 0, "text": "Volume da última barra fechada: %s× o normal para o horário" % (
            ("%.1f" % rv).replace(".", ","))})
    elif not vol.get("available"):
        items.append({"sign": 0, "text": "Sem volume confiável nesta fonte: armadilhas avaliadas só pelo preço"})
    direction = sgn(max(recent, key=lambda t: t["t_confirm"] or 0)["dir"]) if recent else 0
    if recent:
        label = "armadilha confirmada aponta para %s" % word(direction)
    elif forming:
        label = "armadilha em formação, sem confirmação"
    else:
        label = "nenhuma armadilha ativa"
    return {"id": "liquidity", "title": "Liquidez e armadilhas", "dir": direction, "label": label, "items": items}


def dim_news(news, macro, events, now):
    items, direction, label = [], 0, "sem dados de notícias ainda"
    bal = (news or {}).get("balance")
    high_fresh = []
    if news and news.get("ready"):
        direction = bal["dir"]
        label = "notícias: %s" % bal["label"]
        for th in bal["themes"][:3]:
            items.append({"sign": th["sign"], "text": "%s%s" % (th["label"], " (%d manchetes)" % th["count"]
                                                                if th["count"] > 1 else "")})
        if not bal["themes"]:
            items.append({"sign": 0, "text": "Nenhuma notícia confirmada com direção nas últimas %d horas" % bal["window_h"]})
        for it in news["items"]:
            if it["relevance"] == "alto" and it["confirmed"] and it["stance"] != "relato" and \
                    now - it["published"] <= NEWS_SETTLE:
                high_fresh.append(it)
            if it.get("not_priced"):
                items.append({"sign": it["sign"], "text": "Alto impacto ainda sem reação do preço: %s" % it["label"]})
    macro_dir = 0
    for row in (macro or {}).get("items", []):
        if row["id"] == "gold" or row.get("last") is None:
            continue
        chg = row.get("chg30")
        if row.get("stale") or chg is None:
            items.append({"sign": 0, "text": "%s: sem cotação recente" % row["name"]})
            continue
        unit = "%" if row["kind"] == "pct" else " pb"
        txt = "%s %s%s%s em 30 min" % (row["name"], "+" if chg > 0 else "", ("%.2f" % chg if row["kind"] == "pct"
                                                                              else "%.1f" % chg).replace(".", ","), unit)
        if row.get("abrupt"):
            txt += " (movimento brusco)"
        items.append({"sign": row.get("gold_effect", 0), "text": txt})
        macro_dir += row.get("gold_effect", 0)
    if direction == 0 and macro_dir:
        direction = 1 if macro_dir > 0 else -1
        label = "dólar e juros %s ao ouro" % ("favoráveis" if direction > 0 else "desfavoráveis")
    elif direction and macro_dir and (macro_dir > 0) != (direction > 0):
        direction, label = 0, "notícias e dólar/juros em sentidos opostos"
    soon = [e for e in (events or []) if e.get("impact") == "alto" and -EVENT_AFTER <= e["time"] - now <= 6 * 3600]
    for e in soon[:2]:
        mins = int((e["time"] - now) // 60)
        when = "em %d min" % mins if mins >= 0 else "há %d min" % -mins
        items.append({"sign": 0, "text": "Evento de alto impacto %s: %s" % (when, e["title"])})
    return {"id": "news", "title": "Notícias e macro", "dir": direction, "label": label, "items": items,
            "high_fresh": high_fresh}


# ------------------------------------------------- noticias x comportamento do grafico

def chart_read(an):
    """O que o grafico mostra agora, em uma frase, para comparar com as noticias.

    -> {"dir": +1/-1/0, "strong": ha sinal tecnico forte e recente?, "text": ...}
    """
    if not an:
        return {"dir": 0, "strong": False, "text": "sem análise do gráfico no momento"}
    tf = TF_LABEL[an["tf"]]
    traps = [t for t in an["traps"] if t["state"] == "confirmed" and t["age"] <= 12 and not t["hit_target"]
             and not t.get("provisional")]
    if traps:
        t = max(traps, key=lambda x: x["t_confirm"] or 0)
        d = sgn(t["dir"])
        where = "acima" if d < 0 else "abaixo"
        return {"dir": d, "strong": True, "trap": t["id"],
                "text": "o gráfico de %s mostra %s confirmada: captura de liquidez %s de %s %s, rejeição e fechamento "
                        "de volta (aponta para %s)" % (tf, t["title"].split(" · ")[0].lower(), where, t["level_label"],
                                                       money(t["level"]), word(d))}
    last = an["trend"].get("last")
    d = sgn(an["trend"]["dir"])
    if last and last["age"] <= 12 and last["type"] == "CHOCH" and not last.get("provisional"):
        return {"dir": d, "strong": True, "text": "o gráfico de %s acaba de mudar de estrutura (CHOCH) para %s" % (
            tf, word(d))}
    if d:
        return {"dir": d, "strong": False, "text": "a estrutura do gráfico de %s está em %s" % (tf, word(d))}
    return {"dir": 0, "strong": False, "text": "o gráfico de %s está sem direção definida" % tf}


def news_relation(item, read):
    """Como uma noticia se relaciona com o comportamento atual do grafico."""
    s, d = item.get("sign", 0), read["dir"]
    moved = (item.get("reaction") or {}).get("state")
    if s == 0:
        return {"state": "neutra", "text": "Manchete sem direção definida; %s." % read["text"]}
    kind = "positiva" if s > 0 else "negativa"
    if d == 0:
        return {"state": "sem_confirmacao", "text": "Notícia %s para o ouro, mas %s: sem confirmação do preço." % (
            kind, read["text"])}
    if s == d:
        extra = " O preço já andou nesse sentido desde a publicação." if moved == "a_favor" else ""
        return {"state": "a_favor", "text": "Coerente com o gráfico: notícia %s e %s.%s" % (kind, read["text"], extra)}
    extra = " O preço também andou contra a notícia desde a publicação." if moved == "contra" else ""
    return {"state": "diverge", "text": "Diverge do gráfico: a notícia é %s para o ouro, mas %s.%s Não siga a "
                                        "manchete contra o preço." % (kind, read["text"], extra)}


def macro_divergence(an, news, now):
    """Noticias apontam para um lado e o grafico, com sinal tecnico forte, para o outro."""
    if not an or not news or not news.get("ready"):
        return None
    read = chart_read(an)
    if not read["strong"] or not read["dir"]:
        return None
    nd, why = news["balance"]["dir"], None
    if nd:
        themes = [t["label"] for t in news["balance"]["themes"] if t["sign"] == nd][:2]
        why = "; ".join(themes)
    else:
        recent = [it for it in news["items"] if it["relevance"] == "alto" and it["confirmed"] and it["sign"]
                  and it["stance"] != "relato" and now - it["published"] <= 2 * 3600]
        if recent:
            nd, why = recent[0]["sign"], recent[0]["label"]
    if not nd or nd == read["dir"]:
        return None
    return {"news_dir": nd, "chart_dir": read["dir"], "trap": read.get("trap"),
            "text": "Divergência entre o macro e o gráfico: as notícias estão %s ao ouro (%s), mas %s. Não entre só "
                    "pela notícia: espere o gráfico confirmar ou invalidar esse movimento." % (
                        "favoráveis" if nd > 0 else "desfavoráveis", why, read["text"])}


# ----------------------------------------------------------------------- bloqueios

def blockers(news_dim, events, now, market_open, feed_delay, data_issue=None):
    out, regions = [], []
    if data_issue:
        out.append({"kind": "dados", "text": "%s Análise em tempo real suspensa até os preços voltarem."
                                             % data_issue})
    if not market_open:
        out.append({"kind": "fechado", "text": "Mercado fechado: os cenários valem para a reabertura."})
    if feed_delay is not None and feed_delay > 180 and market_open and not data_issue:
        out.append({"kind": "atraso", "text": "Preço com %d min de atraso: confirme na sua plataforma antes de agir." % (
            feed_delay // 60)})
    for e in events or []:
        if e.get("impact") != "alto":
            continue
        dt = e["time"] - now
        if -3600 <= dt <= 24 * 3600:
            regions.append({"from": int(e["time"] - EVENT_BEFORE), "to": int(e["time"] + EVENT_AFTER),
                            "label": e["title"], "time": int(e["time"])})
        if -EVENT_AFTER <= dt <= EVENT_BEFORE:
            when = "em %d min" % (dt // 60) if dt >= 0 else "há %d min" % (-dt // 60)
            out.append({"kind": "evento", "until": int(e["time"] + EVENT_AFTER),
                        "text": "%s %s (alto impacto): espere a divulgação e o preço assentar." % (e["title"], when)})
    for it in news_dim.get("high_fresh", []):
        mins = int((now - it["published"]) // 60)
        out.append({"kind": "noticia", "until": int(it["published"] + NEWS_SETTLE),
                    "text": "Notícia de alto impacto há %d min (%s): espere o preço assentar." % (mins, it["label"])})
        regions.append({"from": int(it["published"]), "to": int(it["published"] + NEWS_SETTLE), "label": it["label"],
                        "time": int(it["published"])})
    return out, regions


# ----------------------------------------------------------- cenarios comprador/vendedor

def pick_target(ref, stop, d, levels, atr):
    """Alvo = liquidez na direcao do trade; prefere a primeira que pague pelo menos 1,5R."""
    risk = abs(ref - stop)
    ahead = [lv for lv in levels if d * (lv["price"] - ref) > 0.2 * atr]
    for lv in ahead:
        if risk > 0 and abs(lv["price"] - ref) / risk >= 1.5:
            return lv["price"], "liquidez %s: %s %s" % ("acima" if d > 0 else "abaixo", lv["label"], money(lv["price"]))
    if ahead:
        lv = ahead[-1]
        return lv["price"], "liquidez %s: %s %s" % ("acima" if d > 0 else "abaixo", lv["label"], money(lv["price"]))
    return ref + d * 2.0 * risk, "projeção de 2R (sem liquidez mapeada à frente)"


def side_scenario(an, d, dims, spread, forecast=None):
    px, atr, tf = an["price"], an["atr"] or 0.0, an["tf"]
    want = "up" if d > 0 else "down"
    zdir = "bull" if d > 0 else "bear"
    beyond, back = ("acima", "abaixo") if d > 0 else ("abaixo", "acima")
    sc = {"id": "buy" if d > 0 else "sell", "title": "Comprador (alta)" if d > 0 else "Vendedor (baixa)", "dir": want,
          "state": "sem_gatilho", "setup": None, "trigger": None, "entry": None, "entry_ref": None, "stop": None,
          "target": None, "target_label": None, "rr": None, "risk": None, "invalid": None, "trap_id": None,
          "watch": None, "confirm": [], "against": [], "missing": [], "notes": [], "points": 0, "zone": None,
          "max": MAX_POINTS if TF_NEXT.get(tf) else MAX_POINTS - 1}      # no diario nao ha tempo maior a conferir
    traps = [t for t in an["traps"] if t["dir"] == want]
    conf = [t for t in traps if t["state"] == "confirmed" and not t["hit_target"] and t["age"] <= 12]
    forming = [t for t in traps if t["state"] == "forming"]
    zones = [dict(z, kind="order block") for z in an["order_blocks"] if z["dir"] == zdir] + \
            [dict(z, kind="FVG") for z in an["fvgs"] if z["dir"] == zdir]
    zones = [z for z in zones if (z["lo"] <= px + 0.1 * atr if d > 0 else z["hi"] >= px - 0.1 * atr)]
    zones.sort(key=lambda z: abs(px - (z["hi"] if d > 0 else z["lo"])))
    liq_to = an["levels"]["above" if d > 0 else "below"]
    liq_from = an["levels"]["below" if d > 0 else "above"]
    trap = None
    ref = stop = None
    if conf:
        trap = max(conf, key=lambda t: t["t_confirm"] or 0)
        lo, hi = sorted((trap["level"], trap["confirm"]))
        ahead = d * (px - trap["confirm"])
        sc["setup"] = "%s confirmada em %s %s" % (trap["title"], trap["level_label"], money(trap["level"]))
        sc["entry"] = {"lo": lo, "hi": hi}
        stop = trap["stop"]
        if ahead > 0.6 * atr:
            sc["state"], ref = "reteste", trap["confirm"]
            sc["trigger"] = ("O gatilho já ocorreu, mas o preço se afastou %s ATR da confirmação. Não persiga: "
                             "espere o reteste da zona %s–%s." % (("%.1f" % (ahead / atr)).replace(".", ","),
                                                                    money(lo), money(hi)))
        else:
            sc["state"], ref = "ativo", px
            sc["trigger"] = ("Gatilho já ocorreu: o preço varreu %s, voltou e confirmou com fechamento %s de %s."
                             % (trap["level_label"], beyond, money(trap["confirm"])))
        sc["invalid"] = "Fechamento %s de %s invalida a armadilha." % (back, money(trap["invalid"]))
        if trap.get("provisional"):
            sc["notes"].append("A confirmação veio na barra ainda aberta: só vale depois do fechamento.")
            sc["state"] = "aguardando"
        sc["trap_id"] = trap["id"]
    elif forming:
        trap = max(forming, key=lambda t: t["t_reclaim"] or 0)
        lo, hi = sorted((trap["level"], trap["confirm"]))
        sc["state"], ref, stop = "aguardando", trap["confirm"], trap["stop"]
        sc["setup"] = "%s em formação em %s %s" % (trap["title"], trap["level_label"], money(trap["level"]))
        sc["entry"] = {"lo": lo, "hi": hi}
        sc["trigger"] = "Falta a confirmação: fechamento %s de %s." % (beyond, money(trap["confirm"]))
        sc["invalid"] = "Fechamento %s de %s invalida a armadilha." % (back, money(trap["invalid"]))
        sc["trap_id"] = trap["id"]
    elif zones and dims["structure"]["trend"] == d:
        z = zones[0]
        inside = z["lo"] <= px <= z["hi"]
        sc["state"] = "aguardando"
        ref = px if inside else (z["hi"] if d > 0 else z["lo"])
        stop = (z["lo"] - 0.25 * atr) if d > 0 else (z["hi"] + 0.25 * atr)
        sc["setup"] = "Recuo até %s de %s (%s–%s) a favor da estrutura" % (
            z["kind"], "demanda" if d > 0 else "oferta", money(z["lo"]), money(z["hi"]))
        sc["entry"] = {"lo": z["lo"], "hi": z["hi"]}
        sc["zone"] = {"kind": z["kind"], "lo": z["lo"], "hi": z["hi"], "t": z["t"], "inside": inside}
        sc["trigger"] = ("%s: espere a reação - pavio de rejeição e fechamento de volta %s, ou varredura do "
                         "extremo da zona seguida de retorno." % ("Preço já está na zona" if inside
                                                                  else "Quando o preço chegar à zona", beyond))
        sc["invalid"] = "Fechamento %s de %s invalida a zona." % (back, money(z["lo"] if d > 0 else z["hi"]))
    else:
        lv = (liq_from or [None])[0]
        if lv:
            sc["watch"] = lv["price"]
            sc["trigger"] = ("Sem gatilho. Observe %s %s: se o preço romper esse nível e fechar de volta %s, forma-se "
                             "uma armadilha de %s e nasce o gatilho de %s." % (
                                 lv["label"], money(lv["price"]), beyond, "baixa (bear trap)" if d > 0
                                 else "alta (bull trap)", "compra" if d > 0 else "venda"))
        else:
            sc["trigger"] = "Sem gatilho e sem nível de liquidez próximo para observar."
    if ref is not None and stop is not None and d * (ref - stop) > 0:
        target, tlabel = (trap["target"], None) if trap and trap.get("target") and \
            d * (trap["target"] - ref) > 0.2 * atr else (None, None)
        if target is None:
            target, tlabel = pick_target(ref, stop, d, liq_to, atr)
        else:
            near = min(liq_to, key=lambda lv: abs(lv["price"] - target)) if liq_to else None
            tlabel = ("liquidez %s: %s %s" % ("acima" if d > 0 else "abaixo", near["label"], money(near["price"]))
                      if near and abs(near["price"] - target) <= 0.1 * atr
                      else "liquidez oposta no momento da confirmação: %s" % money(target))
        risk = abs(ref - stop)
        if risk > 0 and abs(target - ref) / risk > MAX_RR:
            # liquidez longe demais para ser um alvo realista: propoe parcial em 3R e informa onde ela esta
            tlabel = "parcial em %dR; %s fica a %sR" % (MAX_RR, tlabel, ("%.1f" % (abs(target - ref) / risk)).replace(".", ","))
            target = ref + d * MAX_RR * risk
        sc.update({"entry_ref": round(ref, 2), "stop": round(stop, 2), "target": round(target, 2),
                   "target_label": tlabel, "risk": round(risk, 2), "rr": round(abs(target - ref) / risk, 2),
                   "cost_r": round(spread / risk, 3) if risk > 0 else None})
        if forecast and forecast.get("lo") is not None:
            lo80, hi80 = forecast["lo"], forecast["hi"]
            if (d > 0 and target > hi80) or (d < 0 and target < lo80):
                sc["notes"].append("O alvo fica fora da faixa de 80%% do modelo TimesFM para as próximas %d barras "
                                   "(alvo ambicioso para o prazo)." % forecast.get("bars", 0))
    elif ref is not None:
        sc["state"], sc["entry"] = "sem_gatilho", None
        sc["notes"].append("O stop técnico ficaria do lado errado do preço: sem entrada válida agora.")
    score(sc, an, d, dims, trap, zones)
    for dv in (an.get("indicators") or {}).get("divergences", []):
        if dv["age"] <= 15 and sgn(dv["dir"]) == -d and sc["state"] != "sem_gatilho":
            sc["notes"].append("Divergência de %s no RSI nas últimas barras: o movimento a favor deste lado perde força."
                               % ("baixa" if d > 0 else "alta"))
    return sc


def score(sc, an, d, dims, trap, zones):
    """Conta as confirmacoes a favor (0 a 10) e registra o que esta contra e o que falta.

    sc["codes"] leva os mesmos criterios em codigo, na mesma ordem dos textos (o assistente de voz fala por eles).
    """
    atr, tf = an["atr"] or 0.0, an["tf"]
    ok, bad, miss = sc["confirm"], sc["against"], sc["missing"]
    codes = sc["codes"] = {"ok": [], "bad": [], "miss": []}

    def add(code, state, good, wrong=None, lacking=None):
        if state is True:
            ok.append(good)
            codes["ok"].append(code)
        elif state is False and wrong:
            bad.append(wrong)
            codes["bad"].append(code)
        elif lacking:
            miss.append(lacking)
            codes["miss"].append(code)

    st = dims["structure"]
    add("estrutura", True if st["trend"] == d else (False if st["trend"] == -d else None),
        "Estrutura do %s em %s" % (TF_LABEL[tf], word(d)),
        "Estrutura do %s em %s (contra)" % (TF_LABEL[tf], word(-d)), "Estrutura do %s a favor" % TF_LABEL[tf])
    higher = TF_NEXT.get(tf)
    if higher:
        add("tempo_maior", True if st["higher"] == d else (False if st["higher"] == -d else None),
            "Tempo maior (%s) em %s" % (TF_LABEL[higher], word(d)),
            "Tempo maior (%s) em %s (contra)" % (TF_LABEL[higher], word(-d)), "Tempo maior (%s) a favor" % TF_LABEL[higher])
    rng = an.get("range")
    if rng and 0.0 <= rng["pos"] <= 1.0:      # fora da faixa (topo ou fundo rompido) o criterio nao se aplica
        cheap = rng["zone"] == ("desconto" if d > 0 else "premium")
        dear = rng["zone"] == ("premium" if d > 0 else "desconto")
        add("faixa", True if cheap else (False if dear else None),
            "Preço em zona de %s (bom lugar para %s)" % (rng["zone"], "comprar" if d > 0 else "vender"),
            "Preço em zona de %s (%s)" % (rng["zone"], "comprando caro" if d > 0 else "vendendo barato"),
            "Preço em zona de %s" % ("desconto" if d > 0 else "premium"))
    else:
        add("faixa", None, "", None, "Preço em zona de %s" % ("desconto" if d > 0 else "premium"))
    confirmed = bool(trap and trap["state"] == "confirmed")
    add("armadilha", True if confirmed else None,
        "Armadilha confirmada: liquidez capturada e reversão com fechamento" if confirmed else "",
        None, "Captura de liquidez com reversão confirmada")
    if confirmed:
        rv = trap.get("rvol")
        strong = trap["score"] >= 75 or (rv is not None and rv >= 1.5)
        weak = rv is not None and rv < 1.0 and trap["score"] < 75
        add("evidencia", True if strong else (False if weak else None),
            "Evidência forte na varredura (%d/100%s)" % (trap["score"], ", volume %s× o normal" % (
                ("%.1f" % rv).replace(".", ",")) if rv is not None else ""),
            "Varredura com volume abaixo do normal (evidência fraca)", "Evidência forte na varredura (volume ou rejeição)")
    else:
        add("evidencia", None, "", None, "Evidência forte na varredura (volume ou rejeição)")
    near_zone = False
    if sc["entry"]:
        for z in zones:
            if z["lo"] <= sc["entry"]["hi"] + 0.5 * atr and z["hi"] >= sc["entry"]["lo"] - 0.5 * atr:
                near_zone = z
                break
    add("zona", True if near_zone else None,
        "Zona de %s (%s %s–%s) junto da entrada" % ("demanda" if d > 0 else "oferta", near_zone["kind"],
                                                     money(near_zone["lo"]), money(near_zone["hi"])) if near_zone else "",
        None, "Order block ou FVG a favor junto da entrada")
    rr = sc["rr"]
    add("espaco", None if rr is None else (True if rr >= 1.5 else (False if rr < 1.0 else None)),
        "Espaço até o alvo: R:R de %s" % ("%.1f" % rr).replace(".", ",") if rr else "",
        "Alvo perto demais: R:R de %s" % ("%.1f" % rr).replace(".", ",") if rr else "",
        "R:R de pelo menos 1,5 até a próxima liquidez")
    nd = dims["news"]
    add("noticias", True if nd["dir"] == d else (False if nd["dir"] == -d else None),
        "Notícias e macro a favor (%s)" % nd["label"], "Notícias e macro contra (%s)" % nd["label"],
        "Notícias e macro a favor")
    rej = [r for r in an.get("rejections", [])[-3:] if sgn(r["dir"]) == d]
    add("rejeicao", True if rej else None, "Pavio de rejeição recente a favor (%s)" % money(rej[-1]["price"]) if rej else "",
        None, "Pavio de rejeição a favor")
    ema = an["trend"].get("above_ema50")
    add("media", True if (ema is True and d > 0) or (ema is False and d < 0) else None,
        "Preço %s da média de 50 barras" % ("acima" if d > 0 else "abaixo"), None,
        "Preço do lado certo da média de 50 barras")
    sc["points"] = len(ok)
    cost = sc.get("cost_r")
    if cost is not None and cost > 0.15:
        codes["bad"].append("custo")
        bad.append("Custo alto: o spread come %d%% do risco (stop curto demais)" % round(cost * 100))
    sc["critical"] = bool(
        (st["trend"] == -d and st["higher"] == -d) or (rr is not None and rr < 1.0) or
        (cost is not None and cost > 0.15) or (nd["dir"] == -d and nd.get("high_fresh")))
    if sc["state"] == "sem_gatilho":
        level = "nenhuma"
    elif sc["points"] >= 7 and sc["state"] == "ativo":
        level = "alta"
    elif sc["points"] >= 4:
        level = "média"
    else:
        level = "baixa"
    sc["confidence"] = level


# ------------------------------------------------------------------------ montagem

def build(an, mtf=None, news=None, macro=None, events=None, now=None, market_open=True, spread=0.35,
          feed_delay=None, forecast=None, data_issue=None):
    """Monta o painel de cenarios a partir da analise de estrutura (structure.analyze)."""
    if not an:
        return None
    now = time.time() if now is None else now
    mtf = [m for m in (mtf or []) if m]
    dims = {"structure": dim_structure(an, mtf), "liquidity": dim_liquidity(an),
            "news": dim_news(news, macro, events, now)}
    blocks, regions = blockers(dims["news"], events, now, market_open, feed_delay, data_issue)
    buy = side_scenario(an, 1, dims, spread, forecast)
    sell = side_scenario(an, -1, dims, spread, forecast)

    chosen = None
    if not blocks:
        for s, other in ((buy, sell), (sell, buy)):
            if s["state"] == "ativo" and s["points"] >= 5 and s["points"] - other["points"] >= 2 and \
                    (s["rr"] or 0) >= 1.5 and not s["critical"]:
                chosen = s
    for s in (buy, sell):
        s["prevails"] = s is chosen
        s["blocked"] = bool(blocks) and s["state"] != "sem_gatilho"
        s["state_label"] = {"ativo": "gatilho confirmado", "reteste": "esperar reteste",
                            "aguardando": "aguardando gatilho", "sem_gatilho": "sem gatilho"}[s["state"]]
        if s["blocked"]:
            s["state_label"] += " · bloqueado agora"

    named = (("structure", "a estrutura"), ("liquidity", "a liquidez"), ("news", "as notícias"))
    ups = [name for key, name in named if dims[key]["dir"] > 0]
    downs = [name for key, name in named if dims[key]["dir"] < 0]
    if ups and downs:
        direction, strength = 0, "nenhuma"
        why = "as dimensões se contradizem: %s para alta, %s para baixa" % (" e ".join(ups), " e ".join(downs))
    elif ups or downs:
        direction, who = (1, ups) if ups else (-1, downs)
        strength = "forte" if len(who) >= 2 else "fraca"
        why = ("%d das 3 dimensões apontam para %s e nenhuma contra" % (len(who), word(direction)) if len(who) >= 2
               else "só %s aponta para %s; as outras duas estão neutras" % (who[0], word(direction)))
    else:
        direction, strength, why = 0, "nenhuma", "nenhuma das três dimensões tem direção"

    diverg = macro_divergence(an, news, now)
    reasons, watch = [b["text"] for b in blocks], []
    if diverg:
        reasons.append(diverg["text"])
    lead, lag = (buy, sell) if buy["points"] >= sell["points"] else (sell, buy)
    if not chosen:
        if all(s["state"] == "sem_gatilho" for s in (buy, sell)):
            reasons.append("Nenhum gatilho de preço: não há captura de liquidez com reversão nem reação em zona.")
        for s in (buy, sell):
            if s["state"] in ("aguardando", "reteste"):
                reasons.append("Lado %s: %s." % ("comprador" if s is buy else "vendedor", s["state_label"]))
            elif s["state"] == "ativo" and not blocks:
                why_not = []
                if s["points"] < 5:
                    why_not.append("só %d de %d confirmações" % (s["points"], s["max"]))
                if s["points"] - (sell if s is buy else buy)["points"] < 2:
                    why_not.append("o lado oposto tem quase as mesmas confirmações")
                if (s["rr"] or 0) < 1.5:
                    why_not.append("R:R abaixo de 1,5")
                if s["critical"]:
                    why_not.append(s["against"][0] if s["against"] else "há fator crítico contra")
                reasons.append("Lado %s com gatilho, mas %s." % ("comprador" if s is buy else "vendedor",
                                                                 "; ".join(why_not)))
        if dims["structure"]["dir"] == 0:
            reasons.append("Estrutura %s." % dims["structure"]["label"])
        rng = an.get("range")
        if rng and rng["zone"] == "equilíbrio":
            reasons.append("Preço no meio da faixa (equilíbrio): pior lugar para entrar.")
    for s in (buy, sell):
        name = "Compra" if s is buy else "Venda"
        if s["state"] == "sem_gatilho" and s["watch"] is not None:
            watch.append("%s: varredura de %s com fechamento de volta." % (name, money(s["watch"])))
        elif s["state"] in ("aguardando", "reteste") and s["entry"]:
            watch.append("%s: %s" % (name, s["trigger"]))
    nxt = sorted((e for e in (events or []) if e.get("impact") == "alto" and e["time"] > now), key=lambda e: e["time"])
    if nxt:
        watch.append("Próximo evento de alto impacto: %s às %s." % (nxt[0]["title"], clock_local(nxt[0]["time"], now)))
    wait = {"id": "wait", "title": "Neutro (aguardar confirmação)", "prevails": chosen is None,
            "reasons": reasons or ["Há um cenário com confirmações suficientes; aguardar continua sendo válido."],
            "watch": watch}

    if chosen:
        stance = chosen["id"]
        headline = "Cenário %s prevalece: %s. %d de %d confirmações." % (
            "comprador" if chosen is buy else "vendedor", chosen["setup"], chosen["points"], chosen["max"])
        conf = {"level": chosen["confidence"], "points": chosen["points"], "max": chosen["max"]}
    else:
        stance = "wait"
        headline = "Aguardar confirmação. " + (reasons[0] if reasons else "")
        conf = {"level": "nenhuma" if lead["state"] == "sem_gatilho" else lead["confidence"], "points": lead["points"],
                "max": lead["max"], "side": lead["id"]}
    conf["text"] = ("Contagem de confirmações a favor, não probabilidade de acerto. No histórico testado (até 2,4 "
                    "anos), nem as armadilhas confirmadas nem um número maior de confirmações técnicas deram "
                    "vantagem mensurável depois do custo. Use a contagem como disciplina, não como previsão.")
    trend = dims["structure"]
    return {
        "tf": an["tf"], "price": an["price"], "atr": an["atr"], "time": int(now),
        "summary": {
            "stance": stance, "headline": headline, "confidence": conf,
            "trend": {"dir": trend["trend"], "label": word(trend["trend"]) if trend["trend"] else "indefinida",
                      "detail": trend["label"]},
            "direction": {"dir": direction, "strength": strength, "why": why,
                          "label": word(direction) + (" (sinal fraco)" if strength == "fraca" else "")},
            "lead": {"side": lead["id"], "points": lead["points"], "other": lag["points"]},
        },
        "dimensions": [{k: v for k, v in dims[key].items() if k not in ("high_fresh", "trend", "higher")}
                       for key in ("structure", "liquidity", "news")],
        "scenarios": [buy, sell, wait],
        "blockers": blocks, "uncertainty": regions, "divergence": diverg, "chart_read": chart_read(an),
    }


# --------------------------------------------------------------------------- alertas

SEVERITY = {"alta": 3, "media": 2, "info": 1}


def trap_story(t):
    """O que o preco fez no nivel, em uma frase: igual nos alertas e no nucleo."""
    return "Varreu %s %s (extremo %s) e fechou de volta %s do nível." % (
        t["level_label"], money(t["level"]), money(t["extreme"]), "acima" if sgn(t["dir"]) > 0 else "abaixo")


class AlertEngine:
    """Gera cada alerta uma unica vez. Na partida, so avisa do que acabou de acontecer."""

    def __init__(self, clock=time.time, keep=300, path=None):
        self.clock = clock
        self.lock = threading.Lock()
        self.alerts = deque(maxlen=keep)
        self.seen = {}                    # repr(chave) -> horario: cada evento avisa uma vez so
        self.seq = 0
        self.started = clock()
        self.conn_phase = None            # ultima fase conhecida da conexao com o MetaTrader 5
        self.path = None
        if path:
            self.attach(path)

    # -- historico em disco (sobrevive ao fechar e reabrir o programa)
    def attach(self, path):
        self.path = path
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            rows = [a for a in data.get("alerts", []) if isinstance(a, dict) and "seq" in a and "title" in a]
            with self.lock:
                self.alerts.clear()
                self.alerts.extend(rows[-self.alerts.maxlen:])
                self.seq = max([int(data.get("seq", 0))] + [int(a["seq"]) for a in rows])
                self.seen = {str(k): float(v) for k, v in dict(data.get("seen", {})).items()}
                self._load_extra(data)
        except (OSError, ValueError, TypeError, KeyError):
            pass                          # sem historico (ou arquivo danificado): comeca do zero

    def _load_extra(self, data):
        """O que as extensoes deste motor guardam no mesmo arquivo (ver nucleo.py)."""

    def _extra(self):
        return {}

    def _save(self):
        if not self.path:
            return
        try:
            tmp = self.path + ".tmp"
            # dumps (e nao dump): monta o texto de uma vez, sem outra rotina mexer na memoria dos cenarios no meio
            texto = json.dumps(dict(self._extra(), seq=self.seq, alerts=list(self.alerts), seen=self.seen), ensure_ascii=False)
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(texto)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def has(self, key):
        return repr(key) in self.seen

    def _remember(self, name, now):
        """Anota que este evento ja foi tratado (chamado com a trava em maos)."""
        self.seen[name] = now
        if len(self.seen) > 4000:
            for k in sorted(self.seen, key=self.seen.get)[:1000]:
                del self.seen[k]

    def push(self, key, kind, severity, title, text, tf=None, price=None, link=None, direction=0, fact=None):
        """Guarda um alerta novo. -> False se esse evento ja foi avisado.

        fact: o dado que originou o alerta (armadilha, rompimento, barra, noticia...). Aqui ele nao e usado; o nucleo
        (nucleo.py) se apoia nele para reunir os fatos do mesmo cenario e compor o que sera dito.
        """
        now = self.clock()
        name = repr(key)
        with self.lock:
            if name in self.seen:
                return False
            self._remember(name, now)
            self.seq += 1
            self.alerts.append({"seq": self.seq, "time": int(now), "kind": kind, "severity": severity, "title": title,
                                "text": text, "tf": tf, "price": price, "link": link, "dir": direction})
            self._save()
        return True

    # -- conexao com o MetaTrader 5
    def check_connection(self, health, state=None):
        """Avisa quando a conexao com a corretora cai, para de trazer precos ou volta."""
        phase = health["phase"]
        if phase == "conectando":
            return 0                      # o programa acabou de abrir e ainda procura o terminal: nada caiu nem voltou
        prev, self.conn_phase = self.conn_phase, phase
        if phase == prev:
            return 0
        n0, now = self.seq, self.clock()
        good = ("ao_vivo", "mercado_fechado")
        st = state or {}
        who = " · ".join(str(x) for x in (st.get("company") or st.get("server"), st.get("symbol")) if x)
        if phase in good:
            if prev is None:
                self.push(("conn", "inicio", int(now)), "connection", "info", "MetaTrader 5 conectado",
                          "Preços vindos da corretora%s, somente leitura. %s" % (" (%s)" % who if who else "",
                                                                                 health["text"]))
            elif prev not in good:
                self.push(("conn", "volta", int(now)), "connection", "media",
                          "Conexão com o MetaTrader 5 restabelecida",
                          "Os preços da corretora voltaram%s. As análises em tempo real foram retomadas; confira "
                          "se os cenários de antes ainda valem." % (" (%s)" % who if who else ""))
        elif phase != "sem_pacote":
            title = {"desconectado": "Perda de conexão com o MetaTrader 5",
                     "sem_servidor": "MetaTrader 5 sem conexão com a corretora",
                     "sem_ticks": "MetaTrader 5 parou de receber preços"}.get(phase, "Problema no MetaTrader 5")
            if prev in good:
                self.push(("conn", phase, int(now)), "connection", "alta", title,
                          "%s As análises que dependem de preço em tempo real estão suspensas até a conexão "
                          "voltar. Nenhuma outra fonte substitui os preços da corretora." % health["text"])
            elif prev is None:
                self.push(("conn", "ausente", int(now)), "connection", "media", "MetaTrader 5 não conectado",
                          "%s Abra o MetaTrader 5 e faça login: o painel conecta sozinho. Até lá não há análise "
                          "em tempo real." % health["text"])
        return self.seq - n0

    def since(self, seq=0, limit=60):
        with self.lock:
            rows = [a for a in self.alerts if a["seq"] > seq]
            return rows[-limit:], self.seq

    # -- tecnica: armadilhas, estrutura e volatilidade (barras fechadas)
    def check_technical(self, tf, an, bars=None, closed=None, atr=None):
        if not an:
            return 0
        now, n0 = self.clock(), self.seq
        span = TF_SECONDS[tf]
        fresh = 2 * span + 120                        # so o que aconteceu nas ultimas 2 barras
        name = TF_LABEL[tf]
        for t in an["traps"]:
            if t.get("provisional"):
                continue
            d = sgn(t["dir"])
            beyond, back = ("acima", "abaixo") if d > 0 else ("abaixo", "acima")
            base = trap_story(t)
            fake = t["kind"] == "fakeout"
            if t["state"] == "confirmed" and t["t_confirm"] and now - t["t_confirm"] <= fresh + span:
                text = ("%s Confirmou com fechamento %s de %s. Direção provável: %s%s. Invalida com fechamento %s "
                        "de %s. Evidência %d/100." % (
                            base, beyond, money(t["confirm"]), word(d),
                            " até %s" % money(t["target"]) if t.get("target") else "", back, money(t["invalid"]),
                            t["score"]))
                self.push(("trap_c", tf, t["t_start"], t["level"]), "fakeout" if fake else "sweep_reversal", "alta",
                          "%s: %s confirmada" % (name, "falso rompimento" if fake else "captura de liquidez com reversão"),
                          "%s. %s" % (t["title"], text), tf, t["confirm"], None, d, fact=t)
            elif t["state"] == "forming" and now - t["t_reclaim"] <= fresh + span:
                self.push(("trap_f", tf, t["t_start"], t["level"]), "trap_forming", "media",
                          "%s: possível %s em formação" % (name, "falso rompimento" if fake else "captura de liquidez"),
                          "%s. %s Ainda NÃO confirmada: falta fechamento %s de %s. Evidência %d/100." % (
                              t["title"], base, beyond, money(t["confirm"]), t["score"]), tf, t["level"], None, d, fact=t)
            elif t["state"] in ("invalidated", "failed") and t.get("t_end") and now - t["t_end"] <= fresh + span:
                if self.has(("trap_f", tf, t["t_start"], t["level"])) or \
                        self.has(("trap_c", tf, t["t_start"], t["level"])):
                    self.push(("trap_x", tf, t["t_start"], t["level"]), "trap_invalid", "media",
                              "%s: armadilha invalidada" % name,
                              "%s em %s %s foi invalidada: o preço fechou %s de %s. O cenário ligado a ela deixa de valer."
                              % (t["title"], t["level_label"], money(t["level"]), back, money(t["invalid"])),
                              tf, t["invalid"], None, -d, fact=t)
        for e in an["events"]:
            if e.get("provisional") or now - e["t"] > fresh + span:
                continue
            d = sgn(e["dir"])
            if e["type"] == "CHOCH":
                self.push(("ev", tf, e["type"], e["t"]), "structure", "alta",
                          "%s: mudança de estrutura (CHOCH) para %s" % (name, word(d)),
                          "O preço fechou %s de %s, o último %s relevante. A estrutura do %s virou para %s; "
                          "espere o reteste antes de agir." % ("acima" if d > 0 else "abaixo", money(e["level"]),
                                                               "topo" if d > 0 else "fundo", name, word(d)),
                          tf, e["level"], None, d, fact=e)
            else:
                self.push(("ev", tf, e["type"], e["t"]), "structure", "info",
                          "%s: rompimento de estrutura (BOS) de %s" % (name, word(d)),
                          "Fechamento %s de %s: a tendência de %s do %s continua." % (
                              "acima" if d > 0 else "abaixo", money(e["level"]), word(d), name), tf, e["level"], None, d, fact=e)
        if bars and atr and closed and closed >= 3:
            b, prev = bars[closed - 1], bars[closed - 2]
            ref = atr[closed - 2]
            tr = max(b[2] - b[3], abs(b[2] - prev[4]), abs(b[3] - prev[4]))
            if ref and tr >= 2.5 * ref and now - (b[0] + span) <= fresh:
                d = 1 if b[4] > b[1] else -1
                self.push(("vol", tf, b[0]), "volatility", "media", "%s: volatilidade atípica no ouro" % name,
                          "A última barra de %s andou $%s, %s× a média recente, fechando em %s. Não entre no impulso: "
                          "espere o preço assentar e um reteste." % (name, money(tr), ("%.1f" % (tr / ref)).replace(".", ","),
                                                                    "alta" if d > 0 else "baixa"), tf, b[4], None, d,
                          fact={"t": b[0], "span": span, "move": tr, "ratio": tr / ref, "dir": d})
        return self.seq - n0

    # -- noticias, macro e agenda
    def check_news(self, snap):
        if not snap or not snap.get("ready"):
            return 0
        n0 = self.seq
        for it in snap["items"]:
            if it["relevance"] != "alto" or not it["confirmed"] or it["stance"] == "relato" or not it["fresh"]:
                continue
            extra = " O preço ainda não reagiu." if it.get("not_priced") else ""
            self.push(("news", it["id"]), "news", "alta", "Notícia de alto impacto: %s" % it["label"],
                      "%s - %s, %s. Impacto para o ouro: %s. %s%s" % (
                          it["title"], it["source"], clock_local(it["published"]), it["impact"], it["effect"], extra),
                      None, None, it.get("link"), it["sign"], fact=it)
        return self.seq - n0

    def check_macro(self, snap):
        if not snap or not snap.get("ready"):
            return 0
        n0, now = self.seq, self.clock()
        for row in snap["items"]:
            if not row.get("abrupt"):
                continue
            chg = row["chg30"]
            up = chg > 0
            if row["id"] == "gold":
                self.push(("macro", "gold", int(now // 1800)), "volatility", "media", "Volatilidade atípica no ouro",
                          "O ouro (futuro GC) %s %s%% em 30 minutos, %s× o normal dos últimos dias. Espere o preço "
                          "assentar antes de agir." % ("subiu" if up else "caiu", ("%.2f" % abs(chg)).replace(".", ","),
                                                       ("%.1f" % abs(row["z30"])).replace(".", ",")), None, row["last"],
                          None, 1 if up else -1, fact=row)
                continue
            unit = "%" if row["kind"] == "pct" else " pontos-base"
            eff = row.get("gold_effect", 0)
            self.push(("macro", row["id"], int(now // 1800), up), "macro", "alta",
                      "Mudança brusca: %s" % row["name"],
                      "%s %s %s%s em 30 minutos (%s× o normal). Isso é %s ao ouro; veja se o preço confirma." % (
                          row["name"], "subiu" if up else "caiu",
                          ("%.2f" % abs(chg) if row["kind"] == "pct" else "%.1f" % abs(chg)).replace(".", ","), unit,
                          ("%.1f" % abs(row["z30"])).replace(".", ","),
                          "favorável" if eff > 0 else ("desfavorável" if eff < 0 else "neutro")), None, row["last"],
                      None, eff, fact=row)
        return self.seq - n0

    def check_events(self, events):
        n0, now = self.seq, self.clock()
        for e in events or []:
            dt = e["time"] - now
            if e.get("impact") == "alto" and 0 < dt <= 15 * 60:
                self.push(("event", e["title"], e["time"]), "event", "alta",
                          "Em %d min: %s" % (max(1, int(dt // 60)), e["title"]),
                          "Indicador de alto impacto dos EUA às %s. Evite abrir posição agora e confira os stops: "
                          "o spread costuma abrir e o preço pode varrer os dois lados." % clock_local(e["time"]), fact=e)
        return self.seq - n0

    def check_divergence(self, tf, an, news_snap):
        """Macro e tecnica em sentidos opostos: noticia favoravel com armadilha contra, por exemplo."""
        dv = macro_divergence(an, news_snap, self.clock())
        if not dv:
            return 0
        n0 = self.seq
        ref = dv.get("trap") or (an["trend"].get("last") or {}).get("t")
        self.push(("macrodiv", tf, ref, dv["news_dir"]), "divergence", "media",
                  "%s: notícias e gráfico em sentidos opostos" % TF_LABEL[tf], dv["text"], tf, an["price"], None,
                  dv["chart_dir"], fact=dv)
        return self.seq - n0

    def check_confluence(self, tf, an, news_snap, macro_snap=None):
        """Noticia relevante e sinal tecnico na mesma direcao, com poucos minutos de diferenca."""
        if not an or not news_snap or not news_snap.get("ready"):
            return 0
        n0, now = self.seq, self.clock()
        span = TF_SECONDS[tf]
        for t in an["traps"]:
            if t["state"] != "confirmed" or t.get("provisional") or not t["t_confirm"] or \
                    now - t["t_confirm"] > 3 * span + 120:
                continue
            d = sgn(t["dir"])
            match = [it for it in news_snap["items"] if it["sign"] == d and it["confirmed"] and
                     it["stance"] != "relato" and it["relevance"] in ("alto", "médio") and
                     now - it["published"] <= 90 * 60]
            macro_ok = [r for r in (macro_snap or {}).get("items", []) if r.get("abrupt") and r.get("gold_effect") == d]
            if not match and not macro_ok:
                continue
            best = max(match, key=lambda it: (it["relevance"] == "alto", it["published"])) if match else None
            why = ('notícia "%s" (%s, %s)' % (best["title"][:90], best["source"], clock_local(best["published"]))
                   if best else "movimento brusco em %s" % macro_ok[0]["name"])
            self.push(("conf", tf, t["t_start"], t["level"]), "confluence", "alta",
                      "%s: notícia e técnica na mesma direção (%s)" % (TF_LABEL[tf], word(d)),
                      "%s confirmada em %s %s, junto com %s. Confluência não é garantia: use o stop técnico em %s." % (
                          t["title"], t["level_label"], money(t["level"]), why, money(t["stop"])),
                      tf, t["confirm"], best.get("link") if best else None, d,
                      fact={"trap": t, "news": best, "macro": None if best else macro_ok[0]})
        return self.seq - n0
