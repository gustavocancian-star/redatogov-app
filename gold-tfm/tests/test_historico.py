"""Testes do historico das marcacoes da IA (historico.py): registro imutavel, avaliacao, estatisticas e planilha.

    python tests/test_historico.py

As barras sao montadas a mao para cada desfecho; a avaliacao so recebe barras (como as do MetaTrader 5).
"""
import csv
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import historico as h  # noqa: E402
from test_scenario import NOW, analysis, build, news_item, news_snap, trap  # noqa: E402

BASE = int(NOW) - int(NOW) % 3600          # inicio de hora (mercado aberto)
T0 = BASE + 20                            # identificacao no meio de um minuto


def path_bars(steps, start, p0=100.0, step=60, pre=5):
    """Barras de 1 min: 'pre' barras paradas antes e, depois, uma por item (fechamento ou (o, h, l, c))."""
    out = [[start - (pre - i) * step, p0, p0 + 0.05, p0 - 0.05, p0] for i in range(pre)]
    prev, t = p0, start
    for x in steps:
        if isinstance(x, (int, float)):
            o, c = prev, float(x)
            hi, lo = max(o, c) + 0.05, min(o, c) - 0.05
        else:
            o, hi, lo, c = x
        out.append([t, o, hi, lo, c])
        prev, t = c, t + step
    return out


def generic(direction="alta", p0=100.0, atr=2.0, inv=99.0, tf="1m", kind="bos"):
    d = 1 if direction == "alta" else -1
    return {"id": "g%s" % kind, "key": "k|%s" % kind, "kind": kind, "tf": tf, "identified_at": T0, "bar_time": BASE,
            "price": {"bid": p0, "ask": p0 + 0.3}, "direction": direction, "atr": atr,
            "horizon_min": h.CRITERIA["horizon_min"][tf], "confirm": {"rule": "target"},
            "invalidation": {"rule": "close_m1", "level": inv}, "target": {"rule": "close_m1", "price": p0 + d * atr}}


def ev(rec, steps, now=None, events=(), p0=100.0):
    bars = path_bars(steps, BASE + 60, p0)
    return h.evaluate(rec, bars, now=now or BASE + 60 * (len(steps) + 2), events=events)


# ------------------------------------------------------------------ avaliacao: marcacoes direcionais

def test_alvo_por_fechamento_e_nao_por_pavio():
    out = ev(generic(), [100.2, 100.6, 101.0, 101.5, 102.05])
    assert out["status"] == h.ACERTO and out["decided"] and out["target_hit"] and not out["invalidated"]
    assert not out["final"] and out["tracking"].startswith("acompanhando")    # o prazo de 60 min continua medido
    assert out["resolved_at"] == BASE + 60 + 5 * 60 and out["resolve_min"] == round((BASE + 360 - T0) / 60.0, 1)
    assert out["decided_at"] == out["resolved_at"] and out["mae"] == -0.05         # o pavio da 1a barra foi 0,05 contra
    # preco que nunca foi contra: "maior contra" = zero (e nao um numero positivo, que confundiria)
    up = [(100.1, 100.6, 100.05, 100.5), (100.5, 101.0, 100.4, 100.9), (100.9, 102.2, 100.8, 102.1)]
    out = ev(generic(), up)
    assert out["status"] == h.ACERTO and out["mae"] == 0.0 and out["mae_atr"] == 0.0 and out["mfe"] == 2.2
    # um pavio passou do alvo, mas nenhum fechamento: depois o preco fechou alem da invalidacao -> ERRO
    out = ev(generic(), [(100.0, 102.6, 99.9, 100.4), 100.1, 99.6, 98.9])
    assert out["status"] == h.ERRO and out["invalidated"] and not out["target_hit"] and "Invalidada" in out["reason"]
    assert out["mfe"] >= 2.5                                       # o pavio aparece no maior movimento a favor...
    # ...e um movimento momentaneo a favor que nao chega ao alvo nem a metade dele nao vira acerto
    out = ev(generic(inv=97.0), [100.4, 100.8, 100.3] + [100.1] * 57)
    assert out["status"] == h.NAO and out["final"] and "insuficiente" in out["reason"]


def test_parcial_contrario_e_em_andamento():
    out = ev(generic(inv=97.0), [100.5, 101.2] + [100.8] * 58)
    assert out["status"] == h.PARCIAL and out["final"] and "60%" in out["reason"]
    assert set(out["windows"]) == {"5", "15", "30", "60"} and out["windows"]["5"]["move"] == 0.8
    assert out["windows"]["5"]["move_atr"] == 0.4 and out["behavior"] == "continuidade"
    out = ev(generic(inv=97.0), [99.8, 99.4] + [98.8] * 58)
    assert out["status"] == h.ERRO and "contra o esperado" in out["reason"] and out["behavior"] == "contrário"
    out = ev(generic(inv=97.0), [100.5, 101.5, 100.9] + [99.9] * 57)
    assert out["status"] == h.PARCIAL and out["behavior"] == "reversão"
    out = ev(generic(), [100.1] * 10)
    assert out["status"] == h.NAO and not out["final"] and "Em andamento" in out["reason"]
    assert "5" in out["windows"] and "15" not in out["windows"]
    # venda: tudo espelhado
    out = ev(generic("baixa", inv=101.0), [99.7, 99.2, 98.6, 97.95])
    assert out["status"] == h.ACERTO and out["target_hit"] and out["mfe"] > 2.0 and out["windows"] == {}


def test_noticia_e_tecnica_perto_de_indicador_de_alto_impacto():
    cpi = [{"time": BASE + 60 + 2 * 60, "title": "CPI m/m", "impact": "alto"}]
    out = ev(generic(), [100.2, 100.6, 101.0, 101.5, 102.05], events=cpi)
    assert out["status"] == h.INC and out["decided"] and "CPI m/m" in out["reason"] and out["event"]["title"] == "CPI m/m"
    assert "Alvo atingido" in out["reason"]                       # o que teria sido fica explicado
    news = generic(kind="noticia", tf="news")
    out = ev(news, [100.2, 100.6, 101.0, 101.5, 102.05], events=cpi)
    assert out["status"] == h.ACERTO                               # para a noticia, a divulgacao e o proprio assunto
    medio = [{"time": BASE + 180, "title": "Pedidos de seguro-desemprego", "impact": "medio"}]
    assert ev(generic(), [100.2, 100.6, 101.0, 101.5, 102.05], events=medio)["status"] == h.ACERTO


def test_dados_insuficientes():
    rec = generic()
    late = path_bars([100.0] * 70, BASE + 600)[5:]               # barras so a partir de 10 min depois
    out = h.evaluate(rec, late, now=BASE + 9000)
    assert out["status"] == h.INC and "não cobrem" in out["reason"]
    before = path_bars([], BASE - 600, pre=8)                     # nenhuma barra depois da identificacao
    assert h.evaluate(rec, before, now=T0 + 300)["status"] == h.NAO
    old = h.evaluate(rec, before, now=T0 + 3600 + 8 * 86400)
    assert old["status"] == h.INC and old["final"]
    m1 = path_bars([100.0] * 10, BASE + 60)
    m5 = path_bars([100.0] * 10, BASE + 300, step=300)
    assert h.evaluation_bars(dict(rec, horizon_min=4320), m1, m5) == (m5, 300)       # prazo de H4: barras de 5 min
    assert h.evaluation_bars(rec, m1, m5) == (m1, 60)
    assert h.evaluation_bars(rec, m1[7:], m5) == (m5, 300)                          # 1 min ja nao cobre o inicio


def test_acompanhamento_continua_depois_do_resultado():
    """O alvo veio em 5 min: o resultado fica decidido, mas o preco continua medido ate o fim do prazo (60 min)."""
    rec = generic()
    early = [100.2, 100.6, 101.0, 101.5, 102.05]
    later = early + [102.3, 101.6, 100.9, 100.2] + [99.6] * 51                   # depois do alvo, o preco devolve tudo
    first = ev(rec, early)
    final = ev(rec, later)
    assert first["decided"] and not first["final"] and final["final"] and final["tracking"].startswith("completo")
    # o resultado e o mesmo nas duas avaliacoes: o fechamento abaixo da invalidacao veio DEPOIS do alvo
    assert final["status"] == h.ACERTO and final["resolved_at"] == first["resolved_at"] and not final["invalidated"]
    assert set(final["windows"]) == {"5", "15", "30", "60"} and final["windows"]["60"]["move"] == -0.4
    assert final["behavior"] == "reversão"                                          # andou a favor e voltou
    assert (final["mfe"], final["mae"]) == (first["mfe"], first["mae"]) == (2.1, -0.05)   # ate o resultado, nao depois
    # no registro: grava a decisao e o encerramento; o que vier depois da decisao nao muda o resultado
    j = h.Journal(tempfile.mkdtemp())
    rid = j.add(dict(minimal("k-acomp"), **{k: rec[k] for k in ("kind", "tf", "atr", "horizon_min")}))["id"]
    first, final = dict(first, id=rid), dict(final, id=rid)
    assert j.set_outcome(first)
    mid = ev(rec, later[:20])
    assert not j.set_outcome(dict(mid, id=rid)) and set(j.outcomes[rid]["windows"]) == {"5", "15"}   # em memoria
    coarse = dict(final, id=rid, status=h.INC, reason="outra conta", resolved_at=1, final=False)      # ex.: barras de 5 min
    j.set_outcome(coarse)
    assert j.outcomes[rid]["status"] == h.ACERTO and j.outcomes[rid]["resolved_at"] == first["resolved_at"]
    assert j.set_outcome(final) and [r["id"] for r in j.open_records()] == [] and not j.set_outcome(dict(final, status=h.ERRO))
    k = h.Journal(j.folder)
    assert k.integrity()["ok"] and k.outcomes[rid]["status"] == h.ACERTO and set(k.outcomes[rid]["windows"]) == {"5", "15", "30", "60"}
    assert [(x["status"], x["decided"], x["final"]) for x in k.get(rid)["timeline"]] == [(h.ACERTO, True, False), (h.ACERTO, True, True)]
    # a regra de um cenario por lado e tempo grafico olha so o que ainda nao tem resultado
    assert [r["id"] for r in k.undecided_records()] == []


# ------------------------------------------------------------------ avaliacao: cenarios (como ordens)

def trade(state="aguardando", p0=100.2):
    return {"id": "c1", "key": "k|c", "kind": "cenario", "tf": "5m", "identified_at": T0, "bar_time": BASE,
            "price": {"bid": p0, "ask": p0 + 0.3}, "direction": "alta", "atr": 2.0, "horizon_min": 240,
            "confirm": {"rule": "touch_zone", "lo": 99.0, "hi": 99.5, "state": state}, "entry_ref": 99.5,
            "invalidation": {"rule": "touch", "level": 98.5}, "target": {"rule": "touch", "price": 101.5}}


def test_cenario_entrada_stop_e_alvo():
    entry = (99.8, 99.9, 99.3, 99.6)
    out = ev(trade(), [100.0, entry, 100.0, 100.8, (100.8, 101.6, 100.7, 101.4)], p0=100.2)
    assert out["status"] == h.ACERTO and out["entered_at"] == BASE + 60 + 60 and out["confirmed_at"] == out["entered_at"]
    assert out["target_at"] == BASE + 60 + 5 * 60 and out["confirm_min"] == round((BASE + 120 - T0) / 60.0, 1)
    out = ev(trade(), [100.0, entry, 99.0, (99.0, 99.1, 98.4, 98.6)], p0=100.2)
    assert out["status"] == h.ERRO and "Stop atingido" in out["reason"]
    out = ev(trade(), [(100.0, 100.1, 98.4, 98.7)], p0=100.2)
    assert out["status"] == h.ERRO and "na barra da entrada" in out["reason"]
    out = ev(trade(), [entry, (99.5, 101.6, 98.4, 100.0)], p0=100.2)
    assert out["status"] == h.INC and "mesma barra" in out["reason"]
    out = ev(trade(), [(100.0, 101.6, 99.3, 100.2)] + [100.3] * 239, p0=100.2)
    assert out["status"] != h.ACERTO and not out["target_hit"]          # alvo so na barra da entrada nao conta
    out = ev(trade(), [100.6] * 240, p0=100.2)
    assert out["status"] == h.NAO and out["final"] and "não tocou a região de entrada" in out["reason"]
    out = ev(trade("ativo", p0=99.4), [99.8, 100.6, (100.6, 101.55, 100.5, 101.2)], p0=99.4)
    assert out["status"] == h.ACERTO and out["entered_at"] == int(T0)


# ------------------------------------------------------------------ avaliacao: armadilhas

def trap_rec(state="forming"):
    return {"id": "a1", "key": "k|a", "kind": "armadilha", "tf": "5m", "identified_at": BASE + 300, "bar_time": BASE,
            "price": {"bid": 100.0, "ask": 100.3}, "direction": "alta", "atr": 2.0, "horizon_min": 240,
            "confirm": {"rule": "close_tf", "level": 101.0, "state": state},
            "invalidation": {"rule": "close_tf", "level": 99.0}, "target": {"rule": "touch", "price": 103.0}}


def to_m5(m1, start):
    out = []
    for b in m1:
        if b[0] < start:
            continue
        k = (b[0] - start) // 300
        t = start + k * 300
        if out and out[-1][0] == t:
            x = out[-1]
            x[2], x[3], x[4] = max(x[2], b[2]), min(x[3], b[3]), b[4]
        else:
            out.append([t, b[1], b[2], b[3], b[4]])
    return out


def trap_eval(steps, state="forming", events=()):
    rec = trap_rec(state)
    m1 = path_bars(steps, BASE + 300)
    return h.evaluate(rec, m1, tfbars=to_m5(m1, BASE + 300), now=BASE + 300 + 60 * (len(steps) + 6), events=events)


def test_armadilha_confirmacao_alvo_e_falha():
    rise = [100.3, 100.6, 100.9, 101.1, 101.3]                       # 1a barra de 5 min fecha em 101,3: confirma
    out = trap_eval(rise + [101.6, 102.2, 102.6, (102.6, 103.1, 102.5, 102.9)])
    assert out["status"] == h.ACERTO and out["confirmed_at"] == BASE + 600 and out["target_at"] == BASE + 600 + 4 * 60
    assert out["confirm_min"] == 5.0 and out["resolve_min"] == 9.0
    out = trap_eval([99.8, 99.5, 99.2, 99.0, 98.8])
    assert out["status"] == h.ERRO and "antes de confirmar" in out["reason"]
    out = trap_eval([100.2, 99.8] * 20)
    assert out["status"] == h.NAO and out["decided"] and "8 barras" in out["reason"] and out["decided_at"] == BASE + 9 * 300   # fechamento da 8a barra de M5
    out = trap_eval(rise + [100.8, 100.0, 99.4, 99.0, 98.7])
    assert out["status"] == h.ERRO and "falhou" in out["reason"] and out["confirmed_at"] == BASE + 600
    out = trap_eval(rise + [101.8, 102.4] + [102.2] * 233)
    assert out["status"] == h.PARCIAL and out["confirmed_at"] == BASE + 600
    out = trap_eval([100.4, 100.9, 102.0, 102.5, 103.0], state="confirmed")
    assert out["status"] == h.ACERTO and out["confirmed_at"] == BASE + 300     # ja confirmada na identificacao


# ------------------------------------------------------------------ registro imutavel

def minimal(key, direction="alta"):
    return {"key": key, "kind": "bos", "tf": "5m", "identified_at": T0, "price": {"bid": 100.0, "ask": 100.3},
            "direction": direction, "description": "x", "justification": ["a"], "horizon_min": 240}


def test_registro_so_acrescenta_e_detecta_alteracao():
    folder = tempfile.mkdtemp()
    j = h.Journal(folder)
    a = j.add(minimal("k1"))
    b = j.add(minimal("k2", "baixa"))
    assert a["id"] == h.record_id("k1") and b and j.add(minimal("k1")) is None        # a mesma marcacao entra uma vez
    assert [r["id"] for r in j.open_records()] == [a["id"], b["id"]]
    # avaliacao: so grava quando a situacao muda; o desfecho definitivo nao e reescrito
    o1 = {"id": a["id"], "status": h.NAO, "final": False, "evaluated_at": 1}
    assert j.set_outcome(o1) and not j.set_outcome(dict(o1, evaluated_at=2, mfe=1.0))
    assert j.outcomes[a["id"]]["mfe"] == 1.0                                           # em memoria: numeros mais novos
    assert j.set_outcome({"id": a["id"], "status": h.ACERTO, "final": True, "evaluated_at": 3, "reason": "alvo"})
    assert not j.set_outcome({"id": a["id"], "status": h.ERRO, "final": True, "evaluated_at": 4})
    assert j.outcomes[a["id"]]["status"] == h.ACERTO and [r["id"] for r in j.open_records()] == [b["id"]]
    # recarregar: tudo volta igual e a cadeia confere
    k = h.Journal(folder)
    assert k.integrity()["ok"] and k.integrity()["records"] == 2 and k.outcomes[a["id"]]["status"] == h.ACERTO
    assert [x["status"] for x in k.get(a["id"])["timeline"]] == [h.NAO, h.ACERTO] and not k.get(a["id"])["altered"]
    # alterar a previsao gravada: a cadeia quebra e o painel aponta a linha e o registro
    path = os.path.join(folder, h.Journal.REC_FILE)
    lines = open(path, encoding="utf-8").read().splitlines()
    row = json.loads(lines[0])
    row["rec"]["direction"] = "baixa"
    lines[0] = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    bad = h.Journal(folder)
    assert not bad.integrity()["ok"] and any("linha 1 foi alterada" in p for p in bad.integrity()["problems"])
    assert bad.get(a["id"])["altered"] and not bad.get(b["id"])["altered"]
    # apagar uma linha tambem aparece
    open(path, "w", encoding="utf-8").write(lines[1] + "\n")
    gone = h.Journal(folder)
    assert any("apagado ou alterado" in p for p in gone.integrity()["problems"])
    # linha cortada no fim (gravacao interrompida) nao derruba a leitura
    with open(path, "a", encoding="utf-8") as f:
        f.write('{"seq": 9, "rec": {"key": "x"')
    assert any("ilegível" in p for p in h.Journal(folder).integrity()["problems"])


# ------------------------------------------------------------------ extracao das marcacoes

def bars5(n, end_t, p=3996.0):
    return [[end_t - (n - 1 - i) * 300, p, p + 2, p - 2, p] for i in range(n)]


def test_registra_so_marcacoes_novas_com_tudo_o_que_foi_pedido():
    upto = int(NOW) - int(NOW) % 300 - 300                      # ultima barra fechada de 5 min
    since = upto - 300
    forming = dict(trap(direction="up", state="forming", level_=3990.0, extreme=3985.0, confirm=3995.0, score=72),
                   t_reclaim=upto, t_start=upto - 600)
    old = dict(trap(direction="down", state="forming", level_=4010.0, extreme=4015.0, confirm=4005.0), t_reclaim=since - 300)
    prov = dict(trap(direction="up", state="forming", level_=3980.0, extreme=3975.0, confirm=3985.0), t_reclaim=upto, provisional=True)
    bos = {"type": "BOS", "dir": "up", "t": upto, "level": 3993.0, "swing_t": upto - 3600, "age": 0, "provisional": False}
    dv = {"type": "bear", "dir": "down", "t1": upto - 3000, "p1": 4001.0, "r1": 71.0, "t2": upto - 900, "p2": 4004.0, "r2": 63.0,
          "known": 190, "t_known": upto, "age": 0}
    an = analysis(price=3996.0, atr=10.0, trend="up", traps=[forming, old, prov], events=[bos], tf="5m")
    an["last_time"] = upto + 300
    view = bars5(200, upto + 300)
    sc = build(an, news=news_snap(0))
    an["indicators"] = {"divergences": [dv]}
    quote = {"bid": 3996.0, "ask": 3996.3, "symbol": "GOLD"}
    news = news_snap(-1, [news_item(-1, "alto", "dado", age_min=30)])
    events = [{"time": upto + 1800, "title": "CPI m/m", "impact": "alto"}]
    mtf = [{"tf": "15m", "dir": -1}]
    recs = h.collect(an, view, 199, "5m", upto + 310, quote, since, upto, sc, mtf, news, events)
    kinds = sorted(r["kind"] for r in recs)
    assert kinds.count("armadilha") == 1 and kinds.count("bos") == 1 and kinds.count("divergencia") == 1, kinds
    a = next(r for r in recs if r["kind"] == "armadilha")
    # o que o pedido lista: horario, preco, ativo e periodo, tipo, interpretacao, justificativas, direcao, confianca,
    # confirmacao, invalidacao e o retrato do grafico
    assert a["identified_at"] == upto + 310 and a["price"] == {"bid": 3996.0, "ask": 3996.3, "spread": 0.3}
    assert a["symbol"] == "GOLD" and a["tf"] == "5m" and a["source"] == "mt5" and a["pattern"].startswith("Bear trap")
    assert a["direction"] == "alta" and "Expectativa de alta" in a["description"] and "evidência 72/100" in a["justification"]
    assert a["evidence"] == 72 and a["confidence"]["max"] == 10 and "confirmações a favor" in a["confidence"]["text"]
    assert a["confirm"]["level"] == 3995.0 and "acima de 3995,00" in a["confirm"]["text"]
    assert a["invalidation"]["level"] == 3985.0 and "abaixo de 3985,00" in a["invalidation"]["text"]
    assert a["target"]["price"] == 4030.0 and "EQH" in a["target"]["text"]       # liquidez oposta mais proxima
    assert len(a["snapshot"]["bars"]) == 80 and a["snapshot"]["bars"][-1][0] == upto
    assert {m["role"] for m in a["snapshot"]["marks"] if m["type"] == "hline"} == {"confirm", "invalid", "target"}
    assert a["criteria"] == h.CRITERIA_VERSION and a["detector"] == h.detector_signature() and a["horizon_min"] == 240
    ctx = a["context"]
    assert ctx["alignment"] == "contra" and ctx["trend_higher"] == "baixa" and ctx["session"] in ("asia", "londres", "ny")
    assert ctx["event_next"]["title"] == "CPI m/m" and ctx["event_next"]["in_min"] == 24 and ctx["event_near"]
    assert ctx["news_high_60"] and ctx["news_recent"][0]["impact"] == "negativo"
    b = next(r for r in recs if r["kind"] == "bos")
    assert b["direction"] == "alta" and b["target"]["price"] == 4006.0 and b["invalidation"]["level"] == 3993.0
    d = next(r for r in recs if r["kind"] == "divergencia")
    assert d["direction"] == "baixa" and d["invalidation"]["level"] == 4004.0 and d["target"]["price"] == 3986.0
    # a invalidacao estrutural fica limitada a 1,5 ATR
    far = dict(bos, level=3960.0, t=upto)
    capped = h.structure_record(far, an, "5m", upto + 310, quote, view, 199, sc)
    assert capped["invalidation"]["level"] == 3981.0 and "1,5 ATR" in capped["invalidation"]["text"]
    # cenario: entra quando surge; o que ja existia quando o registro comecou fica de fora
    scen = [r for r in recs if r["kind"] == "cenario"]
    keys = h.scenario_keys(an, "5m", sc)
    assert {r["key"] for r in scen} == keys
    again = h.collect(an, view, 199, "5m", upto + 310, quote, since, upto, sc, mtf, news, events, seen_scen=keys)
    assert not [r for r in again if r["kind"] == "cenario"]
    for r in scen:
        assert r["confirm"]["rule"] == "touch_zone" and r["invalidation"]["rule"] == "touch" and r["confidence"]
    # um cenario por lado e tempo grafico de cada vez: com um comprador de M5 em avaliacao, outro nao entra
    busy = h.busy_sides([dict(r, kind="cenario") for r in scen])
    later = h.collect(an, view, 199, "5m", upto + 310, quote, since, upto, sc, mtf, news, events, busy=busy)
    assert not [r for r in later if r["kind"] == "cenario"] and busy == {"5m|" + r["direction"] for r in scen}
    assert [r for r in later if r["kind"] == "armadilha"]                     # o resto continua entrando
    # janela sem nada novo
    assert h.collect(an, view, 199, "5m", upto + 310, quote, upto, upto, sc, seen_scen=keys) == []


def test_noticias_que_viram_analise():
    snap = news_snap(1, [news_item(1, "alto", "dado", age_min=5), news_item(-1, "alto", "relato", age_min=5),
                         news_item(1, "médio", "dado", age_min=5), news_item(-1, "alto", "dado", age_min=40),
                         dict(news_item(0, "alto", "dado", age_min=3), id="neutra")])
    c = h.news_candidates(snap, NOW)
    assert [x["id"] for x in c] == ["n1alto5"]
    rec = h.news_record(c[0], NOW, {"bid": 4000.0, "ask": 4000.3, "symbol": "GOLD"}, 6.0, bars5(100, int(NOW)))
    assert rec["kind"] == "noticia" and rec["direction"] == "alta" and rec["target"]["price"] == 4006.0
    assert rec["invalidation"]["level"] == 3994.0 and rec["horizon_min"] == 120 and rec["news"]["title"].startswith("US CPI")
    assert rec["description"].startswith("Notícia positiva para o ouro: US CPI")
    assert len(rec["snapshot"]["bars"]) == 60


# ------------------------------------------------------------------ estatisticas, sugestoes, filtros e planilha

def fake_rows(spec):
    rows = []
    for i, (kind, tf, direction, status, extra) in enumerate(spec):
        rec = {"id": "r%d" % i, "key": "k%d" % i, "kind": kind, "tf": tf, "direction": direction,
               "identified_at": NOW + i * 600, "price": {"bid": 4000.0, "ask": 4000.3}, "description": "teste %s" % kind,
               "justification": ["j"], "pattern": kind, "criteria": "1", "horizon_min": 60,
               "confidence": {"points": extra.get("pts", 5), "max": 10}, "context": dict({"session": "ny", "volatility": "normal",
                                                                                         "alignment": "a favor", "news_high_60": False},
                                                                                        **extra.get("ctx", {}))}
        out = None if status is None else {"id": rec["id"], "status": status, "final": status != "andamento",
                                           "confirm_min": extra.get("cm"), "resolve_min": extra.get("rm"),
                                           "mfe_atr": 1.0, "mae_atr": -0.5, "windows": {"60": {"move": 1.0, "move_atr": 0.5}}}
        if status == "andamento":
            out["status"], out["final"] = h.NAO, False
        rows.append((rec, out))
    return rows


def test_estatisticas_e_filtros():
    rows = fake_rows([("armadilha", "5m", "alta", h.ACERTO, {"cm": 4, "rm": 20}), ("armadilha", "5m", "baixa", h.ERRO, {"rm": 10}),
                      ("bos", "1m", "alta", h.PARCIAL, {}), ("bos", "1m", "alta", h.NAO, {}),
                      ("noticia", "news", "baixa", h.INC, {}), ("cenario", "15m", "alta", "andamento", {"cm": 6}),
                      ("divergencia", "1h", "baixa", None, {})])
    s = h.tally(rows)
    assert (s["total"], s["acertos"], s["erros"], s["parciais"], s["inconclusivas"]) == (7, 1, 1, 1, 1)
    assert s["nao_confirmadas"] == 1 and s["avaliadas"] == 3 and s["em_andamento"] == 2 and s["decididas"] == 5
    assert s["taxa_acerto"] == 33.3 and s["taxa_acerto_parcial"] == 66.7 and s["taxa_nao_confirmadas"] == 20.0
    assert s["ic_acerto"][0] < 33.3 < s["ic_acerto"][1] and s["tempo_confirmacao_min"] == 5.0 and s["tempo_desfecho_min"] == 15.0
    full = h.stats(rows)
    kinds = {g["group"]: g for g in full["by"]["kind"]["items"]}
    assert kinds["Armadilha de liquidez"]["total"] == 2 and kinds["Armadilha de liquidez"]["taxa_acerto"] == 50.0
    sides = {g["group"]: g["total"] for g in full["by"]["side"]["items"]}
    assert sides == {"Comprador (alta)": 4, "Vendedor (baixa)": 3}
    assert set(full["by"]) >= {"kind", "tf", "side", "news", "session", "volatility", "confidence", "criteria", "week"}
    # filtros
    pick = lambda **f: [r["id"] for r, o in rows if h.matches(r, o, f)]
    assert pick(tipo="armadilha") == ["r0", "r1"] and pick(tf="1m") == ["r2", "r3"] and pick(direcao="baixa") == ["r1", "r4", "r6"]
    assert pick(resultado=h.ACERTO) == ["r0"] and pick(resultado="andamento") == ["r5", "r6"] and pick(resultado=h.NAO) == ["r3"]
    assert pick(de=NOW + 3000) == ["r5", "r6"] and pick(ate=NOW + 600) == ["r0", "r1"]
    assert pick(noticias="noticia") == ["r4"] and pick(texto="TESTE BOS") == ["r2", "r3"] and pick(conf_min=6) == []


def test_sugestoes_so_com_diferenca_clara():
    assert "poucas análises" in h.suggestions(fake_rows([("bos", "1m", "alta", h.ACERTO, {})] * 5))[0]["text"]
    spec = [("armadilha", "15m", "alta", h.ACERTO, {})] * 26 + [("armadilha", "15m", "alta", h.ERRO, {})] * 4 + \
           [("armadilha", "1m", "baixa", h.ACERTO, {})] * 6 + [("armadilha", "1m", "baixa", h.ERRO, {})] * 24
    sug = h.suggestions(fake_rows(spec))
    tf = [s for s in sug if s.get("dimension") == "Tempo gráfico"]
    assert any(s["level"] == "pior" and s["group"] == "M1" and "20% de acerto (n=30" in s["text"] for s in tf)
    assert any(s["level"] == "melhor" and s["group"] == "M15" for s in tf)
    even = [("bos", "1m", "alta", h.ACERTO, {})] * 15 + [("bos", "1m", "alta", h.ERRO, {})] * 15 + \
           [("bos", "5m", "alta", h.ACERTO, {})] * 14 + [("bos", "5m", "alta", h.ERRO, {})] * 16
    assert h.suggestions(fake_rows(even))[0]["level"] == "info"
    # confianca alta acertando menos que a baixa: avisa que o grau nao separa acertos de erros
    cal = [("bos", "5m", "alta", h.ERRO, {"pts": 8})] * 20 + [("bos", "5m", "alta", h.ACERTO, {"pts": 2})] * 20
    assert any("não está separando" in s["text"] for s in h.suggestions(fake_rows(cal)))


def test_planilha_abre_no_excel_em_portugues():
    rows = fake_rows([("armadilha", "5m", "alta", h.ACERTO, {"cm": 4.5}), ("bos", "1m", "baixa", None, {})])
    rows[0][0]["description"] = 'Bull trap; "aspas" e quebra\nde linha'
    rows[0][0]["confirm"] = {"text": "Fechamento acima de 4.001,50"}
    rows[0][0]["target"] = {"price": 4012.25}
    text = h.export_csv(rows, altered={"r1"})
    assert text.startswith("﻿") and "\r\n" in text
    data = list(csv.reader(io.StringIO(text[1:]), delimiter=";"))
    head = data[0]
    assert head[:4] == ["id", "identificação (horário local)", "tempo gráfico", "tipo"] and len(data) == 3
    row = dict(zip(head, data[1]))
    assert row["alvo"] == "4012,25" and row["minutos até confirmar"] == "4,5" and row["resultado"] == h.ACERTO
    assert row["interpretação"] == 'Bull trap; "aspas" e quebra\nde linha' and row["integridade do registro"] == "ok"
    assert row["movimento em 60 min"] == "1,00" and row["acompanhamento encerrado"] == "sim"
    row2 = dict(zip(head, data[2]))
    assert row2["resultado"] == "EM ANDAMENTO" and row2["integridade do registro"] == "ALTERADO" and row2["direção esperada"] == "baixa"


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
