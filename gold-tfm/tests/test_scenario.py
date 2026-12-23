"""Testes dos cenarios (comprador, vendedor, neutro) e dos alertas (sem rede).

    python tests/test_scenario.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import scenario as sc  # noqa: E402
import structure as st  # noqa: E402
from test_structure import BASE, add, path  # noqa: E402

NOW = 1_794_400_000.0            # um instante qualquer com o mercado aberto


class Clock:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t


def level(price, label, px=4000.0, atr=10.0):
    return {"price": price, "side": "above" if price > px else "below", "kind": "swing", "label": label,
            "touches": 1, "t0": int(NOW - 40 * 3600), "age": 40, "dist_atr": round((price - px) / atr, 2)}


def trap(direction="up", state="confirmed", level_=3990.0, extreme=3985.0, confirm=3995.0, target=4030.0, score=82,
         rvol=2.0, age=1, kind="sweep", provisional=False, hit=False, t_confirm=None, label="PDL"):
    up = direction == "up"
    return {"id": 7, "side": "bear_trap" if up else "bull_trap", "dir": direction, "kind": kind, "state": state,
            "title": "%s · %s" % ("Bear trap" if up else "Bull trap", "falso rompimento (fakeout)" if kind == "fakeout"
                                  else "varredura de liquidez (stop hunt)"),
            "level": level_, "level_label": label, "touches": 2, "t_level": int(NOW - 30 * 3600),
            "t_start": int(NOW - 4 * 3600), "t_extreme": int(NOW - 4 * 3600), "extreme": extreme,
            "t_reclaim": int(NOW - 4 * 3600), "confirm": confirm, "invalid": extreme,
            "t_confirm": (int(NOW - 3600) if t_confirm is None else t_confirm) if state == "confirmed" else None,
            "t_end": int(NOW - 1800) if state in ("invalidated", "failed") else None,
            "target": target if state == "confirmed" else None, "stop": extreme - 1.0 if up else extreme + 1.0,
            "hit_target": hit, "score": score, "evidence": ["nível com 2 toques"], "rvol": rvol, "pen_atr": 0.5,
            "age": age, "provisional": provisional}


def analysis(price=3996.0, atr=10.0, trend="up", traps=(), obs=(), fvgs=(), above=None, below=None, pos=0.3,
             tf="1h", rej=(), events=()):
    zone = "premium" if pos > 0.55 else ("desconto" if pos < 0.45 else "equilíbrio")
    up = trend == "up"
    return {
        "tf": tf, "atr": atr, "price": price,
        "trend": {"dir": trend, "run": 2, "last": {"type": "BOS", "dir": trend, "age": 3, "level": 3980.0,
                                                    "t": int(NOW - 3 * 3600)} if trend else None,
                  "ema50": price - 5 if up else price + 5, "ema200": price - 20 if up else price + 20,
                  "above_ema50": up if trend else None, "above_ema200": up if trend else None},
        "events": list(events),
        "levels": {"above": [level(4030.0, "EQH", price, atr), level(4060.0, "PWH", price, atr)] if above is None else above,
                   "below": [level(3970.0, "Fundo", price, atr), level(3940.0, "PWL", price, atr)] if below is None else below},
        "traps": list(traps), "order_blocks": list(obs), "fvgs": list(fvgs), "sr": {"res": [], "sup": []},
        "range": {"hi": 4050.0, "lo": 3970.0, "pos": pos, "zone": zone},
        "volume": {"available": True, "rvol_last_closed": 1.2, "volume_last_closed": 900.0, "t": int(NOW - 3600)},
        "rejections": list(rej),
    }


def news_snap(direction=0, items=(), ready=True):
    label = {1: "favorável ao ouro", -1: "desfavorável ao ouro", 0: "sem direção clara"}[direction]
    themes = [{"label": "Juros dos EUA: tom mais brando" if direction > 0 else "Juros dos EUA: tom mais duro",
               "sign": direction, "weight": 3.0, "id": "a", "count": 2}] if direction else []
    return {"ready": ready, "items": list(items),
            "balance": {"score": 3.0 * direction, "dir": direction, "label": label, "themes": themes, "window_h": 6,
                        "positive": int(direction > 0), "negative": int(direction < 0)}}


def news_item(sign=1, relevance="alto", stance="dado", age_min=5, not_priced=False, title="US CPI +0.1% vs +0.3% expected"):
    confirmed = stance in ("oficial", "dado", "fato", "declaracao", "relato")
    return {"id": "n%s%s%s" % (sign, relevance, age_min), "title": title, "source": "investingLive",
            "link": "https://exemplo.test/n", "published": int(NOW - age_min * 60), "sign": sign,
            "impact": {1: "positivo", -1: "negativo", 0: "incerto"}[sign], "relevance": relevance, "stance": stance,
            "confirmed": confirmed, "label": "Inflação dos EUA mais fraca" if sign > 0 else "Inflação dos EUA acima do esperado",
            "effect": "Apoio de alta para o XAU/USD." if sign > 0 else "Pressão de baixa no curto prazo.",
            "fresh": age_min <= 20, "not_priced": not_priced, "age_min": age_min}


def build(an, **kw):
    kw.setdefault("now", NOW)
    kw.setdefault("events", [])
    return sc.build(an, **kw)


def sides(out):
    return {s["id"]: s for s in out["scenarios"]}


MTF_UP = [{"tf": "4h", "dir": "up", "run": 2, "above_ema50": True}]
MTF_DOWN = [{"tf": "4h", "dir": "down", "run": 2, "above_ema50": False}]
OB_BULL = {"dir": "bull", "lo": 3988.0, "hi": 3994.0, "t": int(NOW - 9 * 3600), "state": "ativo", "event": "BOS"}


def test_sempre_devolve_os_tres_cenarios():
    for an in (analysis(), analysis(trend=None, above=[], below=[]), analysis(trend="down", traps=[trap("down", level_=4010.0, extreme=4016.0, confirm=4004.0, target=3970.0)])):
        out = build(an)
        assert [s["id"] for s in out["scenarios"]] == ["buy", "sell", "wait"]
        assert [s["title"] for s in out["scenarios"]] == ["Comprador (alta)", "Vendedor (baixa)", "Neutro (aguardar confirmação)"]
        assert sum(1 for s in out["scenarios"] if s["prevails"]) == 1
        assert [d["id"] for d in out["dimensions"]] == ["structure", "liquidity", "news"]
        assert "não probabilidade" in out["summary"]["confidence"]["text"]
    assert sc.build(None) is None


def test_no_diario_a_contagem_vai_ate_nove():
    out = build(analysis(tf="1d", traps=[trap()]))
    assert sides(out)["buy"]["max"] == 9 and out["summary"]["confidence"]["max"] == 9
    assert not any("Tempo maior" in t for t in sides(out)["buy"]["missing"] + sides(out)["buy"]["confirm"])
    assert sides(build(analysis()))["buy"]["max"] == 10


def test_sem_gatilho_prevalece_o_neutro():
    out = build(analysis(), mtf=MTF_UP, news=news_snap(1))
    s = sides(out)
    assert out["summary"]["stance"] == "wait" and s["wait"]["prevails"]
    assert s["buy"]["state"] == "sem_gatilho" and s["buy"]["confidence"] == "nenhuma" and s["buy"]["entry"] is None
    assert s["buy"]["watch"] == 3970.0 and "bear trap" in s["buy"]["trigger"]
    assert s["sell"]["watch"] == 4030.0 and "bull trap" in s["sell"]["trigger"]
    assert any("Nenhum gatilho" in r for r in s["wait"]["reasons"])
    assert any("3970,00" in w for w in s["wait"]["watch"]) and any("4030,00" in w for w in s["wait"]["watch"])


def test_noticia_sozinha_nunca_vira_sinal():
    items = [news_item(1, "alto", "dado", age_min=40)]
    macro = {"ready": True, "items": [{"id": "dxy", "name": "Dólar (índice DXY)", "kind": "pct", "last": 101.0,
                                       "stale": False, "chg30": -0.4, "z30": -4.5, "abrupt": True, "gold_effect": 1}]}
    out = build(analysis(), mtf=MTF_UP, news=news_snap(1, items), macro=macro)
    s = sides(out)
    assert out["dimensions"][2]["dir"] == 1 and "favorável" in out["dimensions"][2]["label"]
    assert out["summary"]["stance"] == "wait" and not s["buy"]["prevails"] and s["buy"]["state"] == "sem_gatilho"
    assert any("Notícias e macro a favor" in c for c in s["buy"]["confirm"])        # conta como confirmacao...
    assert s["buy"]["entry"] is None and s["buy"]["stop"] is None                   # ...mas nao cria entrada


def test_armadilha_confirmada_com_confluencia_prevalece():
    an = analysis(traps=[trap()], obs=[OB_BULL], rej=[{"t": int(NOW - 3600), "dir": "up", "price": 3985.0, "wick": 0.6}])
    out = build(an, mtf=MTF_UP, news=news_snap(1))
    s = sides(out)
    b = s["buy"]
    assert out["summary"]["stance"] == "buy" and b["prevails"] and not s["wait"]["prevails"]
    assert b["state"] == "ativo" and b["entry"] == {"lo": 3990.0, "hi": 3995.0} and b["entry_ref"] == 3996.0
    assert b["stop"] == 3984.0 and b["target"] == 4030.0 and b["risk"] == 12.0 and b["rr"] == round(34.0 / 12.0, 2)
    assert "EQH" in b["target_label"] and "3985,00" in b["invalid"]
    assert b["points"] == 10 and b["confidence"] == "alta" and not b["against"] and not b["critical"]
    assert out["summary"]["confidence"]["points"] == 10 and out["summary"]["direction"]["dir"] == 1
    assert out["summary"]["direction"]["strength"] == "forte"
    assert s["sell"]["state"] == "sem_gatilho" and len(s["sell"]["against"]) >= 2
    # a mesma armadilha sem nenhum apoio (estrutura e tempo maior contra, noticias contra): prevalece o neutro
    lone = build(analysis(trend="down", traps=[trap(score=55, rvol=0.7)], pos=0.5), mtf=MTF_DOWN, news=news_snap(-1))
    b = sides(lone)["buy"]
    assert lone["summary"]["stance"] == "wait" and b["state"] == "ativo" and not b["prevails"] and b["critical"]
    assert b["points"] <= 3 and b["confidence"] == "baixa"
    assert any("volume abaixo do normal" in a for a in b["against"])
    assert any("gatilho, mas" in r for r in sides(lone)["wait"]["reasons"])


def test_venda_espelha_a_compra():
    t = trap("down", level_=4010.0, extreme=4016.0, confirm=4004.0, target=3970.0, label="PDH")
    ob = {"dir": "bear", "lo": 4006.0, "hi": 4012.0, "t": int(NOW - 9 * 3600), "state": "ativo", "event": "BOS"}
    out = build(analysis(price=4003.0, trend="down", traps=[t], obs=[ob], pos=0.7), mtf=MTF_DOWN, news=news_snap(-1))
    v = sides(out)["sell"]
    assert out["summary"]["stance"] == "sell" and v["prevails"] and v["state"] == "ativo"
    assert v["entry"] == {"lo": 4004.0, "hi": 4010.0} and v["stop"] == 4017.0 and v["target"] == 3970.0
    assert v["rr"] == round(33.0 / 14.0, 2) and "4016,00" in v["invalid"] and "acima" in v["invalid"]


def test_evento_de_alto_impacto_bloqueia_os_dois_lados():
    an = analysis(traps=[trap()], obs=[OB_BULL])
    ev = [{"time": int(NOW + 20 * 60), "title": "CPI m/m", "impact": "alto"},
          {"time": int(NOW + 10 * 60), "title": "Discurso", "impact": "medio"}]
    out = build(an, mtf=MTF_UP, news=news_snap(1), events=ev)
    s = sides(out)
    assert out["summary"]["stance"] == "wait" and s["buy"]["blocked"] and not s["buy"]["prevails"]
    assert [b["kind"] for b in out["blockers"]] == ["evento"] and "CPI m/m em 20 min" in out["blockers"][0]["text"]
    assert out["uncertainty"] == [{"from": int(NOW + 20 * 60 - 1800), "to": int(NOW + 20 * 60 + 600),
                                   "label": "CPI m/m", "time": int(NOW + 20 * 60)}]
    assert "bloqueado" in s["buy"]["state_label"] and s["wait"]["reasons"][0].startswith("CPI m/m")
    # 20 minutos depois da divulgacao o bloqueio acabou; 2 horas antes ainda nao comecou
    for dt in (-20 * 60, 2 * 3600):
        free = build(an, mtf=MTF_UP, news=news_snap(1), events=[{"time": int(NOW + dt), "title": "CPI m/m", "impact": "alto"}])
        assert not free["blockers"] and free["summary"]["stance"] == "buy"
    assert any("Próximo evento" in w for w in sides(free)["wait"]["watch"])


def test_noticia_de_alto_impacto_recente_mercado_fechado_e_atraso_bloqueiam():
    an = analysis(traps=[trap()], obs=[OB_BULL])
    hot = build(an, mtf=MTF_UP, news=news_snap(-1, [news_item(-1, "alto", "dado", age_min=4)]))
    assert hot["summary"]["stance"] == "wait" and hot["blockers"][0]["kind"] == "noticia"
    assert hot["uncertainty"][0]["from"] == int(NOW - 240) and sides(hot)["buy"]["critical"]
    # rumor ou previa de alto impacto nao bloqueia (nao e fato)
    rumor = build(an, mtf=MTF_UP, news=news_snap(1, [news_item(-1, "alto", "nao_confirmado", age_min=4)]))
    assert not rumor["blockers"] and rumor["summary"]["stance"] == "buy"
    closed = build(an, mtf=MTF_UP, news=news_snap(1), market_open=False)
    assert closed["summary"]["stance"] == "wait" and closed["blockers"][0]["kind"] == "fechado"
    late = build(an, mtf=MTF_UP, news=news_snap(1), feed_delay=11 * 60)
    assert late["summary"]["stance"] == "wait" and "11 min de atraso" in late["blockers"][0]["text"]
    assert build(an, mtf=MTF_UP, news=news_snap(1), feed_delay=40)["summary"]["stance"] == "buy"


def test_preco_longe_pede_reteste_e_alvo_perto_nao_prevalece():
    far = build(analysis(price=4004.0, traps=[trap()], obs=[OB_BULL]), mtf=MTF_UP, news=news_snap(1))
    b = sides(far)["buy"]
    assert b["state"] == "reteste" and "Não persiga" in b["trigger"] and b["entry_ref"] == 3995.0
    assert far["summary"]["stance"] == "wait" and b["confidence"] == "média"
    near = build(analysis(traps=[trap(target=4002.0)], obs=[OB_BULL], above=[level(4002.0, "EQH")]),
                 mtf=MTF_UP, news=news_snap(1))
    b = sides(near)["buy"]
    assert b["rr"] == 0.5 and b["critical"] and near["summary"]["stance"] == "wait"
    assert any("Alvo perto demais" in a for a in b["against"])
    # stop curto demais para o spread: custo come mais de 15% do risco
    tight = trap(level_=3995.0, extreme=3994.5, confirm=3995.8, target=4030.0)
    cost = build(analysis(traps=[tight]), mtf=MTF_UP, news=news_snap(1), spread=0.5)
    b = sides(cost)["buy"]
    assert b["cost_r"] > 0.15 and b["critical"] and cost["summary"]["stance"] == "wait"
    assert any("Custo alto" in a for a in b["against"])
    # alvo ja atingido ou armadilha antiga nao viram cenario
    for old in (trap(hit=True), trap(age=20)):
        assert sides(build(analysis(traps=[old]), mtf=MTF_UP))["buy"]["state"] == "sem_gatilho"


def test_armadilha_em_formacao_e_confirmacao_provisoria_aguardam():
    out = build(analysis(price=3992.0, traps=[trap(state="forming")]), mtf=MTF_UP, news=news_snap(1))
    b = sides(out)["buy"]
    assert b["state"] == "aguardando" and "3995,00" in b["trigger"] and "Falta a confirmação" in b["trigger"]
    assert b["stop"] == 3984.0 and b["entry_ref"] == 3995.0 and out["summary"]["stance"] == "wait"
    assert out["dimensions"][1]["dir"] == 0 and "em formação" in out["dimensions"][1]["label"]
    prov = build(analysis(traps=[trap(provisional=True)], obs=[OB_BULL]), mtf=MTF_UP, news=news_snap(1))
    b = sides(prov)["buy"]
    assert b["state"] == "aguardando" and prov["summary"]["stance"] == "wait"
    assert any("barra ainda aberta" in n for n in b["notes"])


def test_recuo_ate_zona_a_favor_da_estrutura():
    fvg = {"dir": "bull", "lo": 3980.0, "hi": 3986.0, "t": int(NOW - 5 * 3600), "fill": 0.0}
    out = build(analysis(price=3996.0, fvgs=[fvg]), mtf=MTF_UP)
    b = sides(out)["buy"]
    assert b["state"] == "aguardando" and b["entry"] == {"lo": 3980.0, "hi": 3986.0} and "FVG" in b["setup"]
    assert b["entry_ref"] == 3986.0 and b["stop"] == 3977.5 and "Quando o preço chegar" in b["trigger"]
    # a liquidez (4030) fica a 5,2R: longe demais para alvo; o painel propoe parcial em 3R e diz onde ela esta
    assert b["target"] == 4011.5 and b["rr"] == 3.0 and "parcial em 3R" in b["target_label"] and "5,2R" in b["target_label"]
    inside = sides(build(analysis(price=3984.0, fvgs=[fvg]), mtf=MTF_UP))["buy"]
    assert inside["entry_ref"] == 3984.0 and "já está na zona" in inside["trigger"]
    # contra a estrutura a mesma zona nao vira cenario
    against = sides(build(analysis(price=3996.0, trend="down", fvgs=[fvg]), mtf=MTF_DOWN))["buy"]
    assert against["state"] == "sem_gatilho" and against["entry"] is None


def test_estrutura_em_conflito_e_direcao_provavel():
    out = build(analysis(), mtf=MTF_DOWN)
    d = out["dimensions"][0]
    assert d["dir"] == 0 and "conflito" in d["label"]
    assert out["summary"]["direction"]["dir"] == 0 and out["summary"]["trend"]["dir"] == 1
    assert any("em conflito" in r for r in sides(out)["wait"]["reasons"])
    weak = build(analysis(), mtf=MTF_UP)["summary"]["direction"]
    assert (weak["dir"], weak["strength"]) == (1, "fraca") and "só a estrutura" in weak["why"]
    clash = build(analysis(traps=[trap("down", level_=4010.0, extreme=4016.0, confirm=4004.0, target=3970.0)]),
                  mtf=MTF_UP)["summary"]["direction"]
    assert clash["dir"] == 0 and "contradizem" in clash["why"]
    broke = build(analysis(pos=-0.2))
    assert any("fundo rompido" in i["text"] for i in broke["dimensions"][0]["items"])
    assert not any("zona de" in c for c in sides(broke)["buy"]["confirm"])


def test_com_o_motor_de_estrutura_de_verdade():
    bars = path(BASE + [100.2, 99.4, 98.6, 98.0])
    add(bars, 98.0, 98.3, 96.9, 98.2)                  # varre o fundo (97,5) e fecha de volta acima
    add(bars, 98.2, 99.4, 98.1, 99.2)                  # confirma acima da maxima da barra da varredura
    pad = path([100.0 + 0.2 * (i % 2) for i in range(40)], t0=bars[0][0] - 40 * 3600)
    an = st.analyze(pad + bars, "1h")
    tr = [t for t in an["traps"] if t["state"] == "confirmed"][-1]
    assert tr["side"] == "bear_trap" and tr["level"] == 97.5
    out = sc.build(an, now=bars[-1][0] + 3600, events=[])
    b = sides(out)["buy"]
    assert b["state"] == "ativo" and b["trap_id"] == tr["id"] and b["stop"] < 96.9 < b["entry"]["lo"] == 97.5
    assert b["target"] > an["price"] and b["rr"] > 0 and b["points"] >= 2
    eng = sc.AlertEngine(clock=Clock(bars[-1][0] + 3600 + 30))
    assert eng.check_technical("1h", an) >= 1
    rows, seq = eng.since(0)
    first = [a for a in rows if a["kind"] == "sweep_reversal"][0]
    assert first["severity"] == "alta" and "97,50" in first["text"] and first["dir"] == 1 and first["tf"] == "1h"


def test_alerta_de_armadilha_dispara_uma_vez_e_so_para_o_que_e_novo():
    eng = sc.AlertEngine(clock=Clock(NOW))
    an = analysis(traps=[trap()])
    assert eng.check_technical("1h", an) == 1 and eng.check_technical("1h", an) == 0
    rows, seq = eng.since(0)
    a = rows[0]
    assert seq == 1 and a["kind"] == "sweep_reversal" and "captura de liquidez com reversão" in a["title"]
    assert "Invalida com fechamento abaixo de 3985,00" in a["text"] and "até 4030,00" in a["text"]
    assert eng.since(1) == ([], 1)
    # falso rompimento tem tipo proprio
    eng = sc.AlertEngine(clock=Clock(NOW))
    eng.check_technical("1h", analysis(traps=[trap(kind="fakeout")]))
    assert eng.since(0)[0][0]["kind"] == "fakeout" and "falso rompimento" in eng.since(0)[0][0]["title"]
    # ao ligar o programa, armadilha confirmada ha muito tempo nao vira alerta; confirmacao provisoria tambem nao
    eng = sc.AlertEngine(clock=Clock(NOW))
    assert eng.check_technical("1h", analysis(traps=[trap(t_confirm=int(NOW - 9 * 3600))])) == 0
    assert eng.check_technical("1h", analysis(traps=[trap(provisional=True)])) == 0
    assert eng.check_technical("1h", None) == 0
    # em formacao -> confirmada -> invalidada: tres avisos, cada um uma vez
    eng = sc.AlertEngine(clock=Clock(NOW))
    assert eng.check_technical("15m", analysis(tf="15m", traps=[trap(state="forming")])) == 0   # 4 h atras: velha para 15 min
    form = trap(state="forming")
    form["t_reclaim"] = int(NOW - 1200)
    assert eng.check_technical("15m", analysis(tf="15m", traps=[form])) == 1
    assert eng.since(0)[0][-1]["kind"] == "trap_forming" and "NÃO confirmada" in eng.since(0)[0][-1]["text"]
    dead = trap(state="invalidated")
    assert eng.check_technical("15m", analysis(tf="15m", traps=[dead])) == 1
    assert eng.since(0)[0][-1]["kind"] == "trap_invalid"
    other = sc.AlertEngine(clock=Clock(NOW))            # invalidacao de algo que nunca foi avisado: silencio
    assert other.check_technical("15m", analysis(tf="15m", traps=[dead])) == 0


def test_alerta_de_estrutura_e_de_volatilidade():
    eng = sc.AlertEngine(clock=Clock(NOW))
    evs = [{"type": "CHOCH", "dir": "down", "t": int(NOW - 3600), "level": 3980.0, "age": 1, "provisional": False},
           {"type": "BOS", "dir": "up", "t": int(NOW - 2 * 3600), "level": 4010.0, "age": 2, "provisional": False},
           {"type": "CHOCH", "dir": "up", "t": int(NOW - 30 * 3600), "level": 3950.0, "age": 30, "provisional": False},
           {"type": "CHOCH", "dir": "up", "t": int(NOW - 600), "level": 4020.0, "age": 0, "provisional": True}]
    assert eng.check_technical("1h", analysis(events=evs)) == 2
    rows = eng.since(0)[0]
    assert {(a["severity"], a["dir"]) for a in rows} == {("alta", -1), ("info", 1)}
    assert any("CHOCH" in a["title"] and "baixa" in a["title"] for a in rows)
    # barra fechada com amplitude 3x a media
    t0 = int(NOW) - int(NOW) % 900 - 30 * 900
    bars = [[t0 + i * 900, 4000.0, 4002.0, 3998.0, 4000.0, 100.0] for i in range(29)]
    bars.append([t0 + 29 * 900, 4000.0, 4001.0, 3988.0, 3989.0, 400.0])
    bars.append([t0 + 30 * 900, 3989.0, 3990.0, 3988.5, 3989.5, 50.0])           # barra em formacao
    atr = st.atr_list(bars)
    eng = sc.AlertEngine(clock=Clock(t0 + 30 * 900 + 60))
    an = analysis(tf="15m")
    assert eng.check_technical("15m", an, bars, closed=30, atr=atr) == 1
    a = eng.since(0)[0][0]
    assert a["kind"] == "volatility" and "13,00" in a["text"] and a["dir"] == -1
    assert eng.check_technical("15m", an, bars, closed=30, atr=atr) == 0
    calm = sc.AlertEngine(clock=Clock(t0 + 29 * 900 + 60))
    assert calm.check_technical("15m", an, bars[:30], closed=29, atr=atr[:30]) == 0


def test_alerta_de_noticia_macro_e_agenda():
    eng = sc.AlertEngine(clock=Clock(NOW))
    items = [news_item(-1, "alto", "dado", age_min=3, not_priced=True),
             news_item(1, "alto", "dado", age_min=50),                    # ja nao e nova
             news_item(1, "alto", "nao_confirmado", age_min=2),           # rumor nao alerta
             news_item(1, "médio", "fato", age_min=2)]                    # so alto impacto alerta
    assert eng.check_news(news_snap(-1, items)) == 1 and eng.check_news(news_snap(-1, items)) == 0
    a = eng.since(0)[0][0]
    assert a["kind"] == "news" and a["link"] == "https://exemplo.test/n" and "ainda não reagiu" in a["text"]
    assert "investingLive" in a["text"] and "negativo" in a["text"]
    assert eng.check_news(news_snap(0, items, ready=False)) == 0 and eng.check_news(None) == 0
    macro = {"ready": True, "items": [
        {"id": "dxy", "name": "Dólar (índice DXY)", "kind": "pct", "last": 102.9, "stale": False, "chg30": 0.31,
         "z30": 3.8, "abrupt": True, "gold_effect": -1},
        {"id": "us10y", "name": "Juro de 10 anos dos EUA", "kind": "bp", "last": 4.5, "stale": False, "chg30": 1.0,
         "z30": 0.9, "abrupt": False, "gold_effect": 0},
        {"id": "gold", "name": "Ouro (futuro GC)", "kind": "pct", "last": 4000.0, "stale": False, "chg30": -0.6,
         "z30": -4.0, "abrupt": True, "gold_effect": 0}]}
    assert eng.check_macro(macro) == 2 and eng.check_macro(macro) == 0
    rows = eng.since(1)[0]
    assert rows[0]["kind"] == "macro" and "subiu 0,31%" in rows[0]["text"] and "desfavorável" in rows[0]["text"]
    assert rows[1]["kind"] == "volatility" and "caiu 0,60%" in rows[1]["text"]
    ev = [{"time": int(NOW + 9 * 60), "title": "Non-Farm Employment Change", "impact": "alto"},
          {"time": int(NOW + 2 * 3600), "title": "FOMC", "impact": "alto"},
          {"time": int(NOW + 5 * 60), "title": "Leilão", "impact": "medio"}]
    assert eng.check_events(ev) == 1 and eng.check_events(ev) == 0
    assert eng.since(3)[0][0]["title"] == "Em 9 min: Non-Farm Employment Change"


def test_historico_de_alertas_sobrevive_ao_reinicio():
    import tempfile
    path = os.path.join(tempfile.mkdtemp(), "historico_alertas.json")
    eng = sc.AlertEngine(clock=Clock(NOW), path=path)
    an = analysis(traps=[trap()])
    assert eng.check_technical("1h", an) == 1 and os.path.exists(path)
    # programa fechado e reaberto 10 minutos depois: o alerta continua no historico e nao dispara de novo
    again = sc.AlertEngine(clock=Clock(NOW + 600), path=path)
    rows, seq = again.since(0)
    assert seq == 1 and len(rows) == 1 and rows[0]["kind"] == "sweep_reversal" and rows[0]["time"] == int(NOW)
    assert again.check_technical("1h", an) == 0
    assert again.push(("novo", 1), "news", "alta", "t", "x") and again.since(0)[1] == 2
    assert [a["seq"] for a in sc.AlertEngine(path=path).since(0)[0]] == [1, 2]
    with open(path, "w", encoding="utf-8") as f:                 # arquivo danificado: comeca do zero, sem travar
        f.write("{isto nao e json")
    assert sc.AlertEngine(path=path).since(0) == ([], 0)
    assert sc.AlertEngine(path=os.path.join(tempfile.mkdtemp(), "nao_existe.json")).since(0) == ([], 0)


def test_alertas_de_conexao_com_o_mt5():
    def h(phase, text="estado"):
        return {"phase": phase, "text": text, "usable": phase in ("ao_vivo", "mercado_fechado")}
    st = {"company": "ActivTrades Corp", "symbol": "GOLD"}
    eng = sc.AlertEngine(clock=Clock(NOW))
    assert eng.check_connection(h("ao_vivo"), st) == 1 and eng.check_connection(h("ao_vivo"), st) == 0
    first = eng.since(0)[0][0]
    assert first["title"] == "MetaTrader 5 conectado" and first["severity"] == "info" and "ActivTrades Corp · GOLD" in first["text"]
    assert eng.check_connection(h("mercado_fechado"), st) == 0           # fechar o mercado nao e problema
    assert eng.check_connection(h("ao_vivo"), st) == 0
    eng.clock.t += 60
    assert eng.check_connection(h("desconectado", "MetaTrader 5 desconectado: terminal fechado."), st) == 1
    lost = eng.since(0)[0][-1]
    assert lost["kind"] == "connection" and lost["severity"] == "alta" and "Perda de conexão" in lost["title"]
    assert "terminal fechado" in lost["text"] and "suspensas" in lost["text"]
    assert eng.check_connection(h("desconectado"), st) == 0               # continua caido: sem repetir
    assert eng.check_connection(h("sem_servidor"), st) == 0               # reabriu sem servidor: ainda nao voltou
    eng.clock.t += 60
    assert eng.check_connection(h("ao_vivo"), st) == 1
    assert eng.since(0)[0][-1]["title"] == "Conexão com o MetaTrader 5 restabelecida"
    eng.clock.t += 60
    assert eng.check_connection(h("sem_ticks"), st) == 1 and "parou de receber preços" in eng.since(0)[0][-1]["title"]
    eng.clock.t += 60
    assert eng.check_connection(h("ao_vivo"), st) == 1
    eng.clock.t += 60
    assert eng.check_connection(h("sem_servidor"), st) == 1 and "sem conexão com a corretora" in eng.since(0)[0][-1]["title"]
    # o programa abriu com o MT5 fechado: avisa uma vez, sem chamar de "perda"
    cold = sc.AlertEngine(clock=Clock(NOW))
    assert cold.check_connection(h("desconectado"), {}) == 1
    assert cold.since(0)[0][0]["title"] == "MetaTrader 5 não conectado" and cold.since(0)[0][0]["severity"] == "media"
    # o programa acabou de abrir e ainda procura o terminal: nao e queda, e a chegada dos precos nao e "volta"
    novo = sc.AlertEngine(clock=Clock(NOW))
    assert novo.check_connection(h("conectando"), {}) == 0 and novo.check_connection(h("ao_vivo"), st) == 1
    assert [a["title"] for a in novo.since(0)[0]] == ["MetaTrader 5 conectado"]
    # computador sem a integracao instalada: nenhum alerta (o painel explica na tela)
    assert sc.AlertEngine(clock=Clock(NOW)).check_connection(h("sem_pacote"), {}) == 0


def test_dados_parados_bloqueiam_e_periodos_curtos():
    an = analysis(tf="5m", traps=[trap()], obs=[OB_BULL])
    mtf = [{"tf": "15m", "dir": "up", "run": 2, "above_ema50": True}]
    ok = build(an, mtf=mtf, news=news_snap(1))
    assert ok["summary"]["stance"] == "buy" and sides(ok)["buy"]["max"] == 10
    assert any("15 min" in c for c in sides(ok)["buy"]["confirm"])          # o tempo maior do M5 e o M15
    stale = build(an, mtf=mtf, news=news_snap(1), data_issue="Mercado aberto, mas o MetaTrader 5 não recebe preços novos.",
                  feed_delay=400)
    assert stale["summary"]["stance"] == "wait" and [b["kind"] for b in stale["blockers"]] == ["dados"]
    assert "suspensa" in stale["blockers"][0]["text"] and sides(stale)["buy"]["blocked"]
    assert sc.TF_NEXT == {"1m": "5m", "5m": "15m", "15m": "1h", "1h": "4h", "4h": "1d", "1d": None}
    eng = sc.AlertEngine(clock=Clock(NOW))
    t = trap()
    t["t_confirm"] = int(NOW - 400)
    assert eng.check_technical("5m", analysis(tf="5m", traps=[t])) == 1 and "5 min" in eng.since(0)[0][0]["title"]


BULL_TRAP = dict(direction="down", level_=4010.0, extreme=4016.0, confirm=4004.0, target=3970.0, label="PDH")


def test_noticia_x_grafico_coerencia_e_divergencia():
    # o exemplo do pedido: noticia favoravel ao ouro, mas o grafico capturou liquidez acima da resistencia e rejeitou
    an = analysis(price=4003.0, trend="up", traps=[trap(**BULL_TRAP)], pos=0.7)
    read = sc.chart_read(an)
    assert read["dir"] == -1 and read["strong"] and "bull trap confirmada" in read["text"]
    assert "captura de liquidez acima de PDH 4010,00" in read["text"] and "baixa" in read["text"]
    good = news_item(1, "alto", "dado", age_min=30)
    rel = sc.news_relation(good, read)
    assert rel["state"] == "diverge" and "positiva para o ouro, mas" in rel["text"] and "Não siga a manchete" in rel["text"]
    bad = news_item(-1, "alto", "dado", age_min=30)
    bad["reaction"] = {"state": "a_favor"}
    rel = sc.news_relation(bad, read)
    assert rel["state"] == "a_favor" and "Coerente com o gráfico" in rel["text"] and "já andou nesse sentido" in rel["text"]
    assert sc.news_relation(news_item(0, "médio", "fato"), read)["state"] == "neutra"
    flat = sc.chart_read(analysis(trend=None))
    assert flat["dir"] == 0 and sc.news_relation(good, flat)["state"] == "sem_confirmacao"
    weak = sc.chart_read(analysis(trend="down"))
    assert weak["dir"] == -1 and not weak["strong"] and "estrutura" in weak["text"]
    choch = analysis(trend="up")
    choch["trend"]["last"] = {"type": "CHOCH", "dir": "up", "age": 2, "level": 3990.0, "t": int(NOW - 7200)}
    assert sc.chart_read(choch)["strong"] and "CHOCH" in sc.chart_read(choch)["text"]
    assert sc.chart_read(None)["dir"] == 0

    # divergencia macro x tecnica: aparece no cenario, nas razoes para aguardar e vira alerta (uma vez)
    out = build(an, mtf=MTF_UP, news=news_snap(1, [good]))
    dv = out["divergence"]
    assert dv and dv["news_dir"] == 1 and dv["chart_dir"] == -1 and "favoráveis ao ouro" in dv["text"]
    assert "Não entre só pela notícia" in dv["text"] and out["chart_read"]["dir"] == -1
    assert any("Divergência entre o macro e o gráfico" in r for r in sides(out)["wait"]["reasons"])
    assert out["summary"]["stance"] == "wait"
    eng = sc.AlertEngine(clock=Clock(NOW))
    snap = news_snap(1, [good])
    assert eng.check_divergence("1h", an, snap) == 1 and eng.check_divergence("1h", an, snap) == 0
    a = eng.since(0)[0][0]
    assert a["kind"] == "divergence" and a["severity"] == "media" and "sentidos opostos" in a["title"] and a["dir"] == -1
    # sem direcao no saldo, vale a noticia de alto impacto recente
    solo = news_snap(0, [good])
    assert sc.macro_divergence(an, solo, NOW)["news_dir"] == 1
    assert sc.macro_divergence(an, news_snap(0, [news_item(1, "alto", "dado", age_min=300)]), NOW) is None
    # noticia e grafico do mesmo lado, grafico sem sinal forte ou noticias ainda nao carregadas: nada a apontar
    assert sc.macro_divergence(an, news_snap(-1, [bad]), NOW) is None
    assert sc.macro_divergence(analysis(trend="down"), news_snap(1, [good]), NOW) is None
    assert sc.macro_divergence(an, news_snap(1, [good], ready=False), NOW) is None
    assert build(an, mtf=MTF_UP, news=news_snap(-1))["divergence"] is None


def test_indicadores_entram_na_leitura_tecnica():
    an = analysis(traps=[trap()], obs=[OB_BULL])
    an["indicators"] = {"ema_order": "alta", "rsi": 28.4, "rsi_state": "sobrevendido", "ema20": 1, "ema50": 1,
                        "ema200": 1, "atr": 10.0,
                        "divergences": [{"type": "bear", "dir": "down", "age": 4, "p1": 1, "p2": 2, "r1": 70, "r2": 60},
                                        {"type": "bull", "dir": "up", "age": 30, "p1": 1, "p2": 2, "r1": 30, "r2": 40}]}
    out = build(an, mtf=MTF_UP, news=news_snap(1))
    texts = [i["text"] for i in out["dimensions"][0]["items"]]
    assert any("EMA 20, 50 e 200 alinhadas para alta" in t for t in texts)
    assert any("RSI 14 em 28 (sobrevendido)" in t for t in texts)
    div = [i for i in out["dimensions"][0]["items"] if "Divergência" in i["text"]]
    assert len(div) == 1 and div[0]["sign"] == -1 and "topo mais alto" in div[0]["text"]     # a antiga (30 barras) nao entra
    b = sides(out)["buy"]
    assert any("Divergência de baixa no RSI" in n for n in b["notes"]) and b["points"] == 9   # a contagem nao muda
    an["indicators"]["ema_order"] = "misturadas"
    mixed = [i["text"] for i in build(an)["dimensions"][0]["items"]]
    assert any("sem alinhamento" in t for t in mixed)


def test_alerta_de_confluencia_entre_noticia_e_tecnica():
    an = analysis(traps=[trap()])
    eng = sc.AlertEngine(clock=Clock(NOW))
    same = news_snap(1, [news_item(1, "médio", "fato", age_min=30, title="Dollar slides to three-month low")])
    assert eng.check_confluence("1h", an, same) == 1 and eng.check_confluence("1h", an, same) == 0
    a = eng.since(0)[0][0]
    assert a["kind"] == "confluence" and "mesma direção (alta)" in a["title"] and "Dollar slides" in a["text"]
    assert "3984,00" in a["text"] and a["link"] == "https://exemplo.test/n"
    for snap in (news_snap(-1, [news_item(-1, "alto", "dado", age_min=30)]),          # noticia contra
                 news_snap(1, [news_item(1, "alto", "analise", age_min=30)]),         # opiniao nao conta
                 news_snap(1, [news_item(1, "alto", "dado", age_min=200)]),           # noticia velha
                 news_snap(1, [news_item(1, "baixo", "fato", age_min=10)])):          # relevancia baixa
        assert sc.AlertEngine(clock=Clock(NOW)).check_confluence("1h", an, snap) == 0
    macro = {"ready": True, "items": [{"id": "dxy", "name": "Dólar (índice DXY)", "abrupt": True, "gold_effect": 1}]}
    eng = sc.AlertEngine(clock=Clock(NOW))
    assert eng.check_confluence("1h", an, news_snap(0), macro) == 1
    assert "movimento brusco" in eng.since(0)[0][0]["text"]


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
