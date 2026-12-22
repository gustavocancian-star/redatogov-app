"""Testes da camada visual (visual.py) e do painel lateral (painel.py): o desenho nunca muda a analise.

    python tests/test_visual.py
"""
import copy
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import indicators  # noqa: E402
import painel  # noqa: E402
import scenario  # noqa: E402
import structure  # noqa: E402
import visual  # noqa: E402
from test_scenario import NOW, analysis, level, news_item, news_snap, trap  # noqa: E402
from velas import T0, barras  # noqa: E402

PASSO = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400}


def leitura(semente, tf="5m", forming=True):
    """Analise do motor e cenarios sobre uma serie de teste."""
    bars = barras(semente, passo=PASSO[tf])
    closed = len(bars) - (1 if forming else 0)
    an = structure.analyze(bars, tf, closed_upto=closed)
    an["indicators"] = indicators.compute(bars, closed)
    now = bars[-1][0] + 30
    sc = scenario.build(an, [structure.trend_of(bars, tf)], None, None, [], now=now, market_open=True)
    return bars, an, sc, now


def luz(hexa):
    def f(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (f(x) for x in visual.rgb(hexa))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b="#FFFFFF"):
    x, y = sorted((luz(a), luz(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def test_paleta_e_identidade_dos_candles():
    assert visual.CANDLES["alta"].lower() == "#005ae6" and visual.CANDLES["baixa"].lower() == "#000000"     # azul e preto, fixos
    assert set(visual.PALETTE) == {"compra", "venda", "liquidez", "suporte", "resistencia", "neutro", "tendencia"}
    cores = [c["hex"].lower() for c in visual.PALETTE.values()]
    assert len(set(cores)) == len(cores) and not set(cores) & {"#005ae6", "#000000"}                      # nenhuma repete os candles
    for c in visual.PALETTE.values():
        assert contraste(c["hex"]) >= 3.0 and contraste(c["text"]) >= 5.0, c
        assert contraste(visual.blend(c["hex"])) < 1.35, c                                                # faixa clara: nao esconde candle
        assert contraste("#005ae6", visual.blend(c["hex"])) >= 4.0
    assert visual.ZONE_ALPHA <= 0.15
    # o estado nao depende so da cor: cada um tem um traco, e so o confirmado e continuo e cheio
    assert {k: v["line"] for k, v in visual.STATES.items()} == {"possible": "dash", "confirmed": "solid", "invalidated": "dot",
                                                               "neutral": "dot"}
    assert [k for k, v in visual.STATES.items() if v["fill"]] == ["confirmed"]


def test_modos_so_filtram():
    maior = 0
    for semente in range(12):
        bars, an, sc, now = leitura(semente)
        marks = visual.build(an, sc, None, [], now, None, True, bars)
        limpo, analise, completo = (visual.visible(marks, m) for m in ("limpo", "analise", "completo"))
        ids = [{m["id"] for m in x} for x in (limpo, analise, completo)]
        assert ids[0] <= ids[1] <= ids[2] and ids[2] == {m["id"] for m in marks}
        assert {m["cat"] for m in limpo} <= {"sr", "sinal", "trap", "media"}                              # Limpo: so o essencial
        maior = max(maior, len(limpo))
        assert visual.visible(marks) == limpo                                                             # Limpo e o padrao
        sem_sr = visual.visible(marks, "completo", off=("sr",))
        assert {m["id"] for m in marks if m["cat"] != "sr"} == {m["id"] for m in sem_sr}
    assert maior <= 8, "modo Limpo com %d marcacoes" % maior
    assert visual.DEFAULT_MODE == "limpo" and [m["id"] for m in visual.MODES] == ["limpo", "analise", "completo"]


def test_desenhar_nao_muda_a_analise():
    for semente in range(6):
        bars, an, sc, now = leitura(semente, "15m")
        antes = copy.deepcopy((bars, an, sc))
        visual.build(an, sc, news_snap(1, [news_item()]), [], now, None, True, bars)
        assert (bars, an, sc) == antes
    assert structure.PARAMS == {"swing_k": 5, "eq_tol": 0.10, "pierce_eps": 0.03, "max_pen": 1.5, "max_exc": 4, "max_wait": 8,
                                "min_score": 45, "fvg_min": 0.15, "ob_disp": 1.0, "level_max_age": 500, "trap_keep": 40,
                                "stop_buffer": 0.10}                       # criterios do motor: iguais aos da versao 2.0


def test_marcacoes_curtas_e_explicadas():
    vistos = set()
    for semente in range(12):
        for tf in ("5m", "1h"):
            bars, an, sc, now = leitura(semente, tf)
            marks = visual.build(an, sc, news_snap(1, [news_item()]), [{"time": int(now + 900), "impact": "alto", "title": "CPI"}],
                                 now, None, True, bars)
            assert len({m["id"] for m in marks}) == len(marks)
            for m in marks:
                vistos.add(m["code"])
                assert len(m["id"]) <= 40 and m["color"] in visual.PALETTE and m["state"] in visual.STATES
                if m["label"]:
                    assert len(m["label"]["text"]) <= 22, m["label"]                                      # nada de frase no grafico
                for key, _nome in visual.INFO_KEYS:
                    assert str(m["info"][key]).strip(), (m["id"], key)
                    assert len(m["info"][key]) <= 400, (m["id"], key, len(m["info"][key]))                # cabe no campo do MetaTrader
                assert m["info"]["confianca_ok"] is False and "%" not in m["info"]["confianca"].split("A nota")[0]
    assert {"BOS", "CHOCH", "OB", "FVG", "TRAP", "R", "S"} <= vistos, vistos


def test_possivel_nunca_vira_confirmada_sozinha():
    n = 0
    for semente in range(60):
        bars, an, sc, now = leitura(semente)
        marks = {m["id"]: m for m in visual.build(an, sc, None, [], now, None, True, bars)}
        for t in an["traps"]:
            m = marks.get("TR_%d_%d" % (t["t_start"], round(t["level"] * 100)))
            if not m:
                continue
            n += 1
            certo = "possible" if t["provisional"] else {"forming": "possible", "confirmed": "confirmed",      # o candle atual ainda
                                                         "invalidated": "invalidated", "failed": "invalidated"}[t["state"]]   # pode mudar
            assert m["state"] == certo, (t["state"], t["provisional"], m["state"])
        for e in an["events"]:
            m = marks.get("ST_%d" % e["t"])
            if m and e["provisional"]:
                assert m["state"] == "possible"
        for m in marks.values():                                  # possivel e tracejado; confirmado e continuo
            for k in m["strokes"]:
                if m["state"] == "possible" and k["kind"] == "level":
                    assert (k.get("line") or visual.STATES[m["state"]]["line"]) != "solid", m["id"]
    assert n > 20
    # armadilha confirmada por um candle que ainda nao fechou continua "possivel"
    an = analysis(traps=[trap(state="confirmed", provisional=True)])
    an["last_time"], an["indicators"] = int(NOW), None
    m = next(x for x in visual.build(an, None, None, [], NOW) if x["cat"] == "trap")
    assert m["state"] == "possible" and "confirmada" not in m["summary"].lower()


def test_cenario_sem_base_nao_vira_seta():
    """Sinal so aparece quando o cenario prevalece ou se arma; "aguardar" nao desenha seta de compra nem de venda."""
    for semente in range(20):
        bars, an, sc, now = leitura(semente)
        marks = visual.build(an, sc, None, [], now, None, True, bars)
        for sid, mid in (("buy", "SG_C"), ("sell", "SG_V")):
            s = next(x for x in sc["scenarios"] if x["id"] == sid)
            m = next((x for x in marks if x["id"] == mid), None)
            assert m is None or s.get("entry"), sid
            if m:
                assert m["color"] in ("compra" if sid == "buy" else "venda", "neutro")


def test_confianca_so_com_estatistica():
    poucos = {"armadilha": {"avaliadas": 29, "acertos": 20, "taxa_acerto": 69.0, "ic_acerto": (50.8, 82.7)}}
    muitos = {"armadilha": {"avaliadas": 40, "acertos": 22, "taxa_acerto": 55.0, "ic_acerto": (39.8, 69.3)}}
    c = visual.confidence("armadilha", "5m", visual.confidence_table(poucos), 80)
    assert not c["ok"] and "Sem base estatística: 29 de 30" in c["text"] and "não a chance de acerto" in c["text"]
    c = visual.confidence("armadilha", "5m", visual.confidence_table(muitos))
    assert c["ok"] and "55% de acerto em 40 análises" in c["text"] and "40% a 69%" in c["text"]
    assert not visual.confidence(None, "5m", {})["ok"]


def test_niveis_juntos_dividem_a_etiqueta():
    an = analysis(above=[level(4030.0, "EQH"), level(4030.8, "Topo")], below=[level(3970.0, "Fundo")])
    an["sr"] = {"res": [{"price": 4030.4, "touches": 3, "t_last": int(NOW - 7200)}], "sup": []}
    an["last_time"], an["indicators"] = int(NOW), None
    marks = {m["id"]: m for m in visual.build(an, None, None, [], NOW)}
    junto = [m for m in marks.values() if m["group"]]
    assert junto and all(m["group"] in marks and marks[m["group"]]["group"] is None for m in junto)


# ------------------------------------------------------------------ painel lateral

def mtf(**dirs):
    return [{"tf": tf, "dir": d, "run": 1} for tf, d in dirs.items()]


def test_tendencia_em_uma_linha():
    assert painel.trend_text(mtf(**{"1h": "up", "4h": "up", "1d": "up"}))[:2] == ("alta no H1, H4 e D1", "up")
    assert painel.trend_text(mtf(**{"1h": "up", "4h": "down", "1d": "down"}))[0] == "alta no H1; H4 e D1 em baixa"
    assert painel.trend_text(mtf(**{"1h": "down", "4h": "down", "1d": "up"}))[0] == "baixa no H1 e H4; D1 em alta"
    assert painel.trend_text(mtf(**{"15m": "up"}))[0] == "alta no M15" and painel.trend_text([])[0] == "indefinida"


def saude_ok(**troca):
    e = {"code": "ok", "text": "IA funcionando", "short": "funcionando"}
    return dict({"ai": e, "data": e, "news": e, "robot": e, "failed": [], "warned": []}, **troca)


def item(estado, titulo="Candles formados corretamente"):
    return {"n": 5, "id": "candles", "titulo": titulo, "estado": estado, "texto": "Texto do problema.", "prova": "prova"}


def test_painel_completo_e_sem_inventar():
    bars, an, sc, now = leitura(3, "15m")
    marks = visual.build(an, sc, None, [], now, None, True, bars)
    status = painel.status(saude_ok(), [item("ok")], now, now - 2, now - 1)
    p = painel.build(an, sc, marks, {"bid": bars[-1][4], "ask": bars[-1][4] + 0.3, "spread": 0.3}, bars, "15m",
                     mtf(**{"1h": "up"}), news_snap(1, [news_item()]), [{"time": int(now + 1500), "impact": "alto", "title": "CPI"}], status, now)
    assert [t for t, _ in p["titles"]] == ["mercado", "ia", "noticias", "status"]
    rotulos = {s: [r["k"] for r in p[s]] for s in ("mercado", "ia", "noticias", "status")}
    assert rotulos["mercado"] == ["Preço", "Bid / Ask", "Spread", "Volatilidade", "Tendência"]
    assert {"Último sinal", "Armadilha", "Liquidez", "Estrutura M15", "Comprador", "Vendedor", "Neutro"} <= set(rotulos["ia"])
    assert rotulos["noticias"][-1] == "Agenda" and p["noticias"][-1]["tone"] == "aviso"                    # indicador forte em 25 min
    assert rotulos["status"] == ["Módulo de IA", "MetaTrader 5", "Notícias", "Stop e alvo", "Último preço", "Última análise", "Erros",
                                 "Verificações"]
    ids = {m["id"] for m in marks}
    assert all(r["mark"] in ids for s in ("ia",) for r in p[s] if r.get("mark"))                           # cada atalho abre algo que existe
    # sem preco, sem noticia e sem analise: diz que nao tem, nao preenche
    v = painel.build(None, None, [], None, [], "15m", [], {"ready": False, "items": []}, [], [], now, False, "MetaTrader 5 desconectado.")
    assert v["mercado"][0]["v"] == "sem dados" and v["mercado"][1]["v"] == "sem dados" and v["ia"][0]["v"] == "sem dados"
    assert v["noticias"][0]["v"] == "ainda carregando"


def test_status_vem_das_verificacoes():
    ok = {r["k"]: r for r in painel.status(saude_ok(), [item("ok"), item("neutro")], T0, T0, T0)}
    assert ok["Erros"]["v"] == "nenhum" and ok["Verificações"]["v"] == "1 de 2 certas, 1 em espera"
    ruim = {r["k"]: r for r in painel.status(saude_ok(failed=["candles"]), [item("falha"), item("ok")], T0, T0, T0)}
    assert ruim["Erros"]["tone"] == "falha" and "Candles formados" in ruim["Erros"]["v"] and ruim["Verificações"]["tone"] == "falha"
    nada = {r["k"]: r for r in painel.status(saude_ok(), None, T0)}
    assert nada["Erros"]["v"] == "ainda verificando" and nada["Último preço"]["v"] == "sem dados" and "Verificações" not in nada


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
