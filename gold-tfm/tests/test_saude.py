"""Testes da auditoria (saude.py) e da rotina de leitura (leitura.py).

Cada verificacao e testada dos dois lados: passa com dados bons e acusa quando o que ela mede e quebrado de proposito.
No fim, o circuito completo: programa -> arquivos -> indicador rodando no MetaTrader 5 simulado -> resposta -> auditoria.

    python tests/test_saude.py
"""
import copy
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "fake_mt5"))

import app  # noqa: E402
import indicators  # noqa: E402
import mt5bridge as br  # noqa: E402
import saude  # noqa: E402
import structure  # noqa: E402
import visual  # noqa: E402
from mt5_grafico import Terminal, pulado  # noqa: E402
from test_mt5 import Sandbox, fake, feed  # noqa: E402
from velas import T0, barras  # noqa: E402

M1 = barras(5, n=4500, passo=60, fim=T0 + 59 * 60, vol=0.9)
AGORA = M1[-1][0] + 20.0


def junta(passo):
    out = []
    for b in M1:
        t = b[0] - b[0] % passo
        if out and out[-1][0] == t:
            p = out[-1]
            p[2], p[3], p[4], p[5] = max(p[2], b[2]), min(p[3], b[3]), b[4], p[5] + b[5]
        else:
            out.append([t] + b[1:])
    return out


BARS = {"1m": M1, "5m": junta(300), "15m": junta(900), "1h": junta(3600)}


def leitura(tf):
    bars = BARS[tf][-1500:]
    closed = len(bars) - 1
    an = structure.analyze(bars, tf, closed_upto=closed)
    an["indicators"] = indicators.compute(bars, closed)
    marks = visual.build(an, None, None, [], AGORA, None, True, bars)
    return {"tf": tf, "src": "mt5", "time": AGORA - 2, "every": 5, "an": an, "sc": None, "view": bars, "closed": closed, "marks": marks, "ms": 60.0}


LEITURAS = {tf: leitura(tf) for tf in ("1m", "5m", "15m")}


def retorno(tf="5m", **troca):
    ind, r = LEITURAS[tf]["an"]["indicators"], LEITURAS[tf]
    base = {"tf": tf, "utc": int(AGORA - 3), "seq": 111, "marks": 30, "visible": 6, "mode": 1, "panel": 1, "hovers": 0, "clicks": 0,
            "selftest": 1, "error": 0, "draw_ms": 4.0, "bid": M1[-1][4], "ask": M1[-1][4] + 0.3, "tick_msc": int(AGORA * 1000),
            "bar": r["view"][r["closed"] - 1][0] + 7200, "ema20": ind["ema20"], "ema50": ind["ema50"], "ema200": ind["ema200"],
            "rsi": ind["rsi"], "atr": ind["atr"], "build": 5000, "standard": 1, "symbol": "GOLD"}
    return {tf: dict(base, **troca)}


def robo(**troca):
    """O sinal de vida do OURO_StopAlvo, como mt5bridge.read_robot devolve."""
    return dict({"name": "OURO_StopAlvo", "version": "1.02", "utc": int(AGORA - 3), "on": True, "exit": -1, "blocked": "", "symbol": "GOLD",
                 "period": 300, "mode": "preco", "stop": 15.0, "target": 15.0, "handled": 0, "failure": 0}, **troca)


def contexto(**troca):
    """Um sistema saudavel, com o mercado aberto."""
    c = {"now": AGORA, "src": "mt5", "market_open": True, "uptime": 900.0, "radar": True, "offset": 7200,
         "health": {"phase": "ao_vivo", "live": True, "usable": True, "text": "Preços ao vivo da corretora.", "tick_age_s": 0.6},
         "mt5": {"connected": True, "symbol": "GOLD", "description": "Gold Spot", "company": "Corretora", "demo": True, "status": "conectado",
                 "terminal": {"build": 5000}, "spec": {"currency_profit": "USD", "contract_size": 100.0}},
         "quote": {"bid": M1[-1][4], "ask": M1[-1][4] + 0.3, "time_msc": int(AGORA * 1000)}, "bars": copy.deepcopy(BARS),
         "readings": dict(LEITURAS), "returns": retorno(), "page": {"time": AGORA - 30, "hover": True},
         "validation": {"state": "ok", "ref": M1[-1][4] - 0.4, "diff": 0.4, "text": "confere"},
         "ticks": {"ticks": 900, "seconds": 300, "spread_avg": 0.3},
         "history": {"enabled": True, "error": None, "last_scan": AGORA - 6, "count": 40, "last_record": AGORA - 400,
                     "integrity": {"ok": True, "problems": []}},
         "news": {"last_run": AGORA - 120, "sources_ok": 9, "sources_total": 11, "error": None, "agenda": AGORA - 900, "agenda_erro": None}, "errors": [], "logs": (1, []),
         "perf": {"loop_age": 1.0, "read_ms": 300, "cpu": 4.0},
         "robot": {"installed": True, "life": robo()},
         "bridge": {"enabled": True, "installed": True, "error": None, "log": {"5m": [(AGORA - 60, 99), (AGORA - 20, 111)]}}}
    for k, v in troca.items():
        c[k] = dict(c[k], **v) if isinstance(v, dict) and isinstance(c[k], dict) and k not in ("returns", "readings", "bars") else v
    return c


def so(numero, c):
    return next(x for x in saude.run(c) if x["n"] == numero)


def acusa(numero, estado, trecho="", **troca):
    x = so(numero, contexto(**troca))
    assert x["estado"] == estado, (numero, x)
    assert trecho.lower() in (x["texto"] + " " + x["prova"]).lower(), (trecho, x)
    return x


def test_tudo_certo_da_verde():
    itens = saude.run(contexto())
    assert [x["n"] for x in itens] == list(range(1, 15)) and all(x["estado"] == "ok" for x in itens), [x for x in itens if x["estado"] != "ok"]
    s = saude.summary(contexto(), itens)
    assert s["code"] == "ok" and s["text"] == "Conectado e recebendo dados" and s["ok"] == s["total"] == 14
    assert s["ai"]["text"] == "IA funcionando" and s["news"]["text"] == "Monitoramento de notícias funcionando"
    assert all(x["prova"] for x in itens)                                                      # todo verde mostra a medicao


def test_verde_so_com_medicao():
    """Programa aberto, sem conexao, sem leitura e sem nenhum dado: nada pode ficar verde por falta de prova."""
    vazio = contexto(health={"phase": "desconectado", "usable": False, "live": False, "tick_age_s": None, "text": "MetaTrader 5 desconectado."},
                     mt5={"connected": False, "symbol": None}, quote=None, bars={}, readings={}, returns={}, page=None, validation=None, ticks=None,
                     history={"enabled": False}, news={"last_run": None, "sources_ok": 0, "sources_total": 0}, logs=(0, []),
                     perf={"loop_age": None, "read_ms": None, "cpu": None}, uptime=5.0)
    itens = {x["id"]: x for x in saude.run(vazio)}
    assert [k for k, x in itens.items() if x["estado"] == "ok"] == ["erros"]                    # so "nenhum erro registrado" foi medido
    s = saude.summary(vazio, list(itens.values()))
    assert s["code"] == "falha" and s["text"] == "MetaTrader 5 desconectado"


def test_ao_abrir_ainda_nao_ha_falha_nem_verde():
    """Nos primeiros segundos o programa ainda procura o terminal: nada pode sair vermelho (nem verde) sem ter sido medido."""
    c = contexto(health={"phase": "conectando", "usable": False, "live": False, "tick_age_s": None, "text": "Procurando o MetaTrader 5 neste computador."},
                 mt5={"connected": False, "symbol": None}, quote=None, bars={}, readings={}, returns={}, page=None, validation=None, ticks=None,
                 history={"enabled": True, "last_scan": None, "count": 0, "last_record": None},
                 news={"last_run": None, "sources_ok": 0, "sources_total": 0}, logs=(0, []), perf={"loop_age": 1.0, "read_ms": None, "cpu": None},
                 robot={"installed": True, "life": None}, uptime=2.0)
    itens = {x["id"]: x for x in saude.run(c)}
    assert not [k for k, x in itens.items() if x["estado"] in ("falha", "aviso")], itens
    assert all(itens[k]["estado"] == "neutro" for k in ("conexao", "ticks", "precos", "marcacoes", "comunicacao"))
    s = saude.summary(c, list(itens.values()))
    assert (s["code"], s["text"], s["ai"]["text"]) == ("neutro", "Conectando ao MetaTrader 5", "IA iniciando")


def test_estados_do_indicador():
    """Os nomes combinados com o usuario, cada um pela condicao que o define."""
    def nome(parte, **troca):
        c = contexto(**troca)
        return saude.summary(c, saude.run(c))[parte]
    h = {"phase": "sem_ticks", "usable": False}
    assert nome("text") == "Conectado e recebendo dados"
    assert nome("text", health={"tick_age_s": 45.0}) == "Conectado, mas sem novos ticks"
    assert nome("text", health=dict(h, tick_age_s=300.0)) == "Dados desatualizados"
    assert nome("ai")["text"] == "IA funcionando" and nome("ai", health=dict(h, tick_age_s=300.0))["text"] == "IA sem novas análises"
    velha = {tf: dict(r, time=AGORA - 400) for tf, r in LEITURAS.items()}
    assert nome("ai", readings=velha) == {"code": "falha", "text": "IA sem novas análises", "short": "sem novas análises"}
    assert nome("text", readings=velha).startswith("Falha em algum módulo")
    assert nome("news")["text"] == "Monitoramento de notícias funcionando"
    assert nome("news", news={"last_run": AGORA - 3000})["code"] == "falha"
    assert nome("text", history={"error": "OSError"}) == "Falha em algum módulo: histórico das análises"
    fechado = contexto(market_open=False, health={"phase": "mercado_fechado", "tick_age_s": 9000.0})
    s = saude.summary(fechado, saude.run(fechado))
    assert s["code"] == "neutro" and s["text"] == "Mercado fechado" and s["ai"]["text"] == "IA em espera"


def test_conexao_simbolo_e_precos():
    for fase in ("sem_pacote", "desconectado", "sem_servidor"):
        acusa(1, "falha", health={"phase": fase, "usable": False})
    acusa(1, "ok", "conta de demonstração")
    acusa(2, "falha", "EURUSD", mt5={"symbol": "EURUSD"})
    acusa(2, "falha", mt5={"spec": {"currency_profit": "EUR", "contract_size": 100.0}})
    acusa(2, "aviso", "difere", validation={"state": "atencao", "text": "Preço da corretora difere +60,00."})
    acusa(3, "falha", quote={"bid": M1[-1][4] + 12.0, "ask": M1[-1][4] + 12.3})                # candle e cotacao de precos diferentes
    acusa(3, "falha", "gráfico M5", returns=retorno(bid=M1[-1][4] + 0.5))                      # mesmo tick, outro preco
    acusa(3, "ok", returns=retorno(bid=M1[-1][4] + 0.2, tick_msc=int(AGORA * 1000) - 1500))    # tick anterior: diferenca normal


def test_ticks():
    acusa(4, "ok", "900 ticks")
    acusa(4, "aviso", health={"tick_age_s": 40.0})
    acusa(4, "falha", "nenhum preço novo", health={"tick_age_s": 200.0, "phase": "sem_ticks"})
    acusa(4, "neutro", market_open=False, health={"phase": "mercado_fechado", "tick_age_s": 5000.0})


def quebra(tf, i, j, delta):
    bars = copy.deepcopy(BARS)
    bars[tf][i][j] += delta
    return bars


def test_candles_refeitos_do_m1():
    assert "candles conferidos" in acusa(5, "ok")["prova"]
    acusa(5, "falha", "M5", bars=quebra("5m", -5, 2, 0.8))              # maxima diferente da dos candles de 1 minuto
    acusa(5, "falha", "H1", bars=quebra("1h", -3, 4, -0.5))             # fechamento diferente
    acusa(5, "falha", "impossível", bars=quebra("15m", -40, 3, 50.0))   # minima acima da abertura
    rep = copy.deepcopy(BARS)
    rep["5m"].insert(-20, list(rep["5m"][-20]))
    acusa(5, "falha", "repetidos", bars=rep)
    acusa(5, "neutro", bars={})


def test_indicadores_por_outra_conta():
    closes = [b[4] for b in M1[-1500:]]
    assert abs(saude.ema(closes, 200) - structure.ema_list(closes, 200)[-1]) < 1e-6              # contas diferentes, mesmo resultado
    assert abs(saude.rsi(closes) - indicators.rsi_list(closes)[-1]) < 1e-6
    assert abs(saude.atr(M1[-300:]) - structure.atr_list(M1[-300:])[-1]) < 1e-9
    assert "5 comparados com os indicadores nativos" in acusa(6, "ok")["prova"]
    ruim = dict(LEITURAS)
    ruim["5m"] = dict(ruim["5m"], an=dict(ruim["5m"]["an"], indicators=dict(ruim["5m"]["an"]["indicators"], rsi=10.0)))
    acusa(6, "falha", "M5 RSI", readings=ruim)
    acusa(6, "falha", "MetaTrader", returns=retorno(ema50=LEITURAS["5m"]["an"]["indicators"]["ema50"] + 3.0))
    assert "4 comparados" in acusa(6, "ok", returns=retorno(rsi=0.0))["prova"]                   # RSI ainda calculando no terminal
    acusa(6, "neutro", readings={})


def test_marcacoes_geradas_e_no_criterio():
    acusa(7, "falha", "atrasada", readings={tf: dict(r, time=AGORA - 200) for tf, r in LEITURAS.items()})
    acusa(7, "aviso", "suspensa", health={"usable": False, "phase": "sem_ticks", "tick_age_s": 200.0})
    acusa(7, "falha", readings={})
    acusa(7, "aviso", "M5", readings=dict(LEITURAS, **{"5m": dict(LEITURAS["5m"], marks=[])}))
    total = 0
    for semente in range(60):                                         # o conferidor independente concorda com o motor...
        for passo, tf in ((300, "5m"), (3600, "1h")):
            bars = barras(semente, passo=passo)
            an = structure.analyze(bars, tf, closed_upto=len(bars) - 1)
            n, ruins = saude.check_marks(an, bars)
            assert not ruins, (semente, tf, ruins)
            total += n
    assert total > 2500, total


def test_conferidor_acusa_marcacao_errada():
    """... e acusa quando a marcacao e adulterada: nivel, estado, zona, toques."""
    achou = set()

    def tenta(nome, an, bars, mexe):
        ruim = copy.deepcopy(an)
        if mexe(ruim) is False:
            return
        n, ruins = saude.check_marks(ruim, bars)
        assert ruins, nome
        achou.add(nome)

    def troca(lista, fn, filtro=lambda x: True):
        def mexe(an):
            alvo = [x for x in lista(an) if filtro(x)]
            if not alvo:
                return False
            return fn(alvo[-1])
        return mexe

    for semente in range(25):
        bars = barras(semente)
        an = structure.analyze(bars, "5m", closed_upto=len(bars) - 1)
        dentro = {b[0] for b in bars}
        a = an["atr"]
        tenta("nivel do BOS", an, bars, troca(lambda x: x["events"], lambda e: e.update(level=e["level"] + 5 * a)))
        tenta("barra do BOS", an, bars, troca(lambda x: x["events"], lambda e: e.update(t=e["swing_t"] + 300)))
        tenta("extremo da armadilha", an, bars, troca(lambda x: x["traps"], lambda t: t.update(extreme=t["extreme"] + (a if t["dir"] == "down" else -a))))
        tenta("armadilha confirmada cedo", an, bars, troca(
            lambda x: x["traps"], lambda t: t.update(state="confirmed", t_confirm=t["t_reclaim"]), lambda t: t["state"] == "forming"))
        tenta("zona do order block", an, bars, troca(lambda x: x["order_blocks"], lambda z: z.update(hi=z["hi"] + a), lambda z: z["t"] in dentro))
        tenta("tamanho da FVG", an, bars, troca(lambda x: x["fvgs"], lambda z: z.update(lo=z["lo"] - a)))
        tenta("liquidez ja varrida", an, bars, troca(
            lambda x: x["levels"]["above"], lambda v: v.update(price=v["price"] - 3 * a), lambda v: v["kind"] != "ref"))
        tenta("toques do suporte", an, bars, troca(lambda x: x["sr"]["sup"], lambda z: z.update(touches=z["touches"] + 9)))
    assert len(achou) == 8, achou
    s = {"scenarios": [{"id": "buy", "entry": [1, 2], "entry_ref": 4000.0, "stop": 4005.0, "target": 4010.0},
                       {"id": "sell", "entry": None}, {"id": "wait"}]}
    assert saude.check_scenarios(s) == (1, ["cenário comprador: stop ou alvo do lado errado"])


def test_explicacoes_do_mouse():
    assert "8 campos" in acusa(9, "ok")["prova"]
    acusa(9, "falha", "FALHOU", page={"hover": False})
    acusa(9, "falha", "MetaTrader M5", returns=retorno(selftest=0))
    acusa(9, "neutro", "falta abrir", page=None, returns={})
    acusa(9, "neutro", page={"time": AGORA - 4000}, returns=retorno(utc=int(AGORA - 900)))        # testes velhos nao valem
    marks = copy.deepcopy(LEITURAS["5m"]["marks"])
    marks[0]["info"]["criterios"] = " "
    acusa(9, "falha", marks[0]["id"], readings=dict(LEITURAS, **{"5m": dict(LEITURAS["5m"], marks=marks)}))


def test_historico_noticias_erros_e_carga():
    acusa(10, "falha", "linha 3", history={"integrity": {"ok": False, "problems": ["registros: a linha 3 foi alterada"]}})
    acusa(10, "falha", "OSError", history={"error": "OSError"})
    acusa(10, "falha", history={"last_scan": AGORA - 300})
    acusa(10, "neutro", history={"enabled": False})
    acusa(11, "falha", news={"last_run": AGORA - 3600})
    acusa(11, "falha", "nenhuma fonte", news={"sources_ok": 0})
    acusa(11, "aviso", news={"sources_ok": 3})
    acusa(11, "neutro", news={"last_run": None}, uptime=20.0)
    acusa(11, "falha", news={"last_run": None}, uptime=600.0)
    acusa(11, "ok", "agenda econômica recebida há 15 min")
    acusa(11, "ok", "agenda econômica recebida há 3 h", news={"agenda": AGORA - 3 * 3600, "agenda_erro": "OSError"})
    acusa(11, "aviso", "sem atualização há 7 h", news={"agenda": AGORA - 7 * 3600, "agenda_erro": "OSError"})
    acusa(11, "aviso", "agenda: HTTPError", news={"agenda": None, "agenda_erro": "HTTPError"})
    erro = {"where": "rotina de mercado", "text": "KeyError: 'x'", "count": 3, "time": AGORA - 20, "first": AGORA - 90}
    acusa(12, "falha", "KeyError", errors=[erro])
    acusa(12, "aviso", errors=[dict(erro, time=AGORA - 1200)])
    acusa(12, "ok", errors=[dict(erro, time=AGORA - 7200)])
    acusa(12, "aviso", "array out of range", logs=(1, ["OURO_Leitura_IA (GOLD,M5) array out of range"]))
    acusa(13, "falha", "parou", perf={"loop_age": 200.0})
    acusa(13, "aviso", perf={"read_ms": 5000})
    acusa(13, "aviso", "MetaTrader M5", returns=retorno(draw_ms=900.0))


def test_comunicacao_entre_os_modulos():
    acusa(14, "ok", "M5")
    acusa(14, "neutro", "INSTALAR_NO_MT5", bridge={"installed": False}, returns={})
    acusa(14, "aviso", "nenhum gráfico respondeu", returns={})
    acusa(14, "aviso", returns=retorno(utc=int(AGORA - 300)))                                     # resposta velha nao vale
    acusa(14, "falha", "PermissionError", bridge={"error": "PermissionError: pasta protegida"})
    log = {"5m": [(AGORA - 200, 99), (AGORA - 100, 111), (AGORA - 90, 222)]}
    acusa(14, "falha", "não recebeu", bridge={"log": log}, returns=retorno(seq=99))               # ficou para tras
    acusa(14, "ok", bridge={"log": {"5m": [(AGORA - 100, 111), (AGORA - 4, 222)]}})                # trocada agora ha pouco: normal
    acusa(14, "falha", bridge={"log": log}, returns=retorno(seq=777))


def test_robo_de_stop_e_alvo_so_ligado_com_sinal_de_vida():
    def estado(vida, installed=True):
        return saude.robot_state(contexto(robot={"installed": installed, "life": vida}))
    assert estado(robo()) == {"code": "ok", "text": "Robô de stop e alvo ligado no gráfico GOLD M5", "short": "ligado no GOLD M5"}
    parado = estado(robo(utc=int(AGORA - 600)))                                                    # ex.: nao voltou depois de reabrir o MT5
    assert parado["code"] == "falha" and "ficam sem stop automático" in parado["text"] and "10 min" in parado["short"]
    assert estado(robo(on=False, exit=9))["code"] == "falha"                                       # o terminal fechou e ele nao voltou
    assert estado(robo(on=False, exit=1)) == {"code": "neutro", "text": "Robô de stop e alvo desligado: foi retirado do gráfico",
                                              "short": "desligado por você"}
    for motivo, trecho in (("algo", "Algo Trading está desligado"), ("robo", "Permitir Algo Trading"), ("conta", "não aceita robôs")):
        assert estado(robo(blocked=motivo))["code"] == "falha" and trecho in estado(robo(blocked=motivo))["text"]
    assert estado(robo(blocked="conectando"))["code"] == "neutro"
    assert estado(robo(failure=10016))["code"] == "aviso" and "10016" in estado(robo(failure=10016))["text"]
    assert estado(None)["short"] == "instalado, fora dos gráficos" and estado(None, False)["short"] == "não instalado"
    # na auditoria: parado ou sem permissao aparece como falha de comunicacao; fora dos graficos por escolha, nao
    acusa(14, "falha", "ficam sem stop", robot={"life": robo(utc=int(AGORA - 600))})
    acusa(14, "falha", "Algo Trading", robot={"life": robo(blocked="algo")})
    acusa(14, "ok", "desligado por você", robot={"life": robo(on=False, exit=1)})
    acusa(14, "ok", "ligado no GOLD M5")
    # grafico de outro ativo nao responde pelo do ouro
    acusa(14, "aviso", "nenhum gráfico respondeu", returns=retorno(symbol="XAUEUR"))


def test_verificacao_que_quebra_nao_derruba_as_outras():
    itens = saude.run(contexto(bars={"1m": M1, "5m": [["estragado"]], "15m": [], "1h": []}))
    assert len(itens) == 14 and itens[4]["estado"] == "falha" and "própria verificação" in itens[4]["texto"]
    assert itens[3]["estado"] == "ok" and itens[5]["estado"] == "ok"


def test_registros_do_terminal_so_leitura():
    pasta, dia = tempfile.mkdtemp(), time.strftime("%Y%m%d", time.localtime(AGORA))
    os.makedirs(os.path.join(pasta, "MQL5", "Logs"))
    linhas = ["AB\t0\t10:00:00.100\tOURO_Leitura_IA (GOLD,M5)\tiniciado", "AB\t3\t10:01:00.200\tOURO_Leitura_IA (GOLD,M5)\tarray out of range in 'x.mq5' (10,5)",
              "AB\t3\t10:02:00.300\tOutroRobo (EURUSD,H1)\tarray out of range", "AB\t2\t10:03:00.400\tOURO_StopAlvo (GOLD,M1)\torder #123456789 failed"]
    arq = os.path.join(pasta, "MQL5", "Logs", dia + ".log")
    with open(arq, "w", encoding="utf-16") as f:
        f.write("\r\n".join(linhas))
    antes = open(arq, "rb").read()
    n, erros = saude.terminal_log_errors(pasta, AGORA)
    assert n == 1 and len(erros) == 2 and "array out of range" in erros[0] and "OutroRobo" not in " ".join(erros)
    assert "123456789" not in " ".join(erros) and "•••" in erros[1]                                # numero de ordem nao aparece
    assert open(arq, "rb").read() == antes and saude.terminal_log_errors(None, AGORA) == (0, [])


# ------------------------------------------------------------------ rotina de leitura e circuito completo

def terminal_com_indicador():
    """Pasta de dados de um MetaTrader 5 com o indicador ja compilado."""
    data = tempfile.mkdtemp()
    os.makedirs(os.path.join(data, "MQL5", "Indicators", "GoldTFM"))
    open(os.path.join(data, "MQL5", "Indicators", "GoldTFM", "OURO_Leitura_IA.ex5"), "w").close()
    return data


def test_rotina_grava_so_quando_o_indicador_existe():
    L, data = app.LEITURA, tempfile.mkdtemp()
    f = feed(fast=True, data_path=data)
    f.connect()
    with Sandbox(f):
        L.reset()
        L.step()
        assert set(L.rows) == set(br.BRIDGE_TFS) and all(r["marks"] for r in L.rows.values()) and not L.installed
        assert not os.path.exists(br.folder(data))                                                  # sem indicador, nada e gravado
        os.makedirs(os.path.join(data, "MQL5", "Indicators", "GoldTFM"))
        open(os.path.join(data, "MQL5", "Indicators", "GoldTFM", "OURO_Leitura_IA.ex5"), "w").close()
        L.step()
        nomes = sorted(os.listdir(br.folder(data)))
        assert nomes == sorted(["estado.txt"] + ["marcas_%s.txt" % tf for tf in br.BRIDGE_TFS]), nomes
        estado = open(os.path.join(br.folder(data), "estado.txt"), encoding="utf-8").read()
        assert "SEQ;5m;%d" % L.log["5m"][-1][1] in estado and estado.rstrip().split("\n")[-1].startswith("#END;")
        # preco igual: a conta nao e refeita nem o arquivo regravado
        for _tentativa in range(6):                                                                # o preco simulado muda sozinho a cada minuto
            quando, antes = os.path.getmtime(os.path.join(br.folder(data), "marcas_4h.txt")), L.rows["4h"]
            L.due.clear()
            L.step()
            if L.rows["4h"]["stamp"] == antes["stamp"]:
                break
        assert L.rows["4h"]["stamp"] == antes["stamp"] and L.rows["4h"]["made"] == antes["made"]
        assert os.path.getmtime(os.path.join(br.folder(data), "marcas_4h.txt")) == quando
        # entrega desligada nas configuracoes: a analise continua, os arquivos param
        L.enabled, L.next_state = False, 0.0
        antes = os.path.getmtime(os.path.join(br.folder(data), "estado.txt"))
        time.sleep(0.02)
        L.due.clear()
        L.step()
        assert os.path.getmtime(os.path.join(br.folder(data), "estado.txt")) == antes and L.rows["5m"]["marks"]
        L.enabled = True
    L.reset()


def test_verde_exige_verificacao_recente():
    L = app.LEITURA
    f = feed(fast=True, data_path=tempfile.mkdtemp())
    f.connect()
    with Sandbox(f):
        app.RADAR.update(enabled=True, started=time.time() - 5, last_market=int(time.time()))
        L.reset()
        now = time.time()
        f.last_tick_server = int(now + f.offset_s)
        assert L.summary(now)["code"] == "neutro" and "primeira verificação" in L.summary(now)["text"]
        L.src, L.items, L.checked = "mt5", [], now - 5
        assert L.summary(now)["code"] == "ok"
        L.checked = now - 500
        s = L.summary(now)
        assert s["code"] == "falha" and "verificações pararam" in s["text"]
    L.reset()


def test_falha_de_medicao_precisa_se_repetir():
    """Preco, candle e indicador sao lidos em instantes diferentes: uma diferenca isolada vira aviso e e conferida de novo."""
    L = app.LEITURA
    L.reset()
    ruim, bom = contexto(quote={"bid": M1[-1][4] + 12.0, "ask": M1[-1][4] + 12.3}), contexto()
    real = L.context
    try:
        L.context = lambda now, full=True: ruim
        x = next(i for i in L.check(AGORA) if i["id"] == "precos")
        assert x["estado"] == "aviso" and "Conferindo de novo" in x["texto"] and L.next_check - AGORA < 10
        x = next(i for i in L.check(AGORA + 4) if i["id"] == "precos")
        assert x["estado"] == "falha"
        L.context = lambda now, full=True: bom
        assert next(i for i in L.check(AGORA + 8) if i["id"] == "precos")["estado"] == "ok"
    finally:
        L.context = real
        L.reset()


def test_circuito_completo_com_o_indicador():
    """O programa grava, o indicador (rodando no MetaTrader 5 simulado) le, desenha e responde, e a auditoria confere."""
    if pulado():
        return
    L, data = app.LEITURA, terminal_com_indicador()
    f = feed(fast=True, data_path=data)
    f.connect()
    with Sandbox(f):
        L.reset()
        L.step()
        graficos = {}
        try:
            for tf in ("5m", "1h"):
                t = graficos[tf] = Terminal("OURO_Leitura_IA.mq5", os.path.join(data, "MQL5", "Files"), periodo=tf)
                q = f.quote()
                t.manda("tela 1300 640 3", "agora %d %d" % (time.time(), f.offset_s), "preco %.2f %.2f" % (q["bid"], q["ask"]))
                t.candles([[b[0] + f.offset_s] + b[1:5] for b in L.rows[tf]["view"]])
                t.manda("liga", "calcula", "mudou", "tempo 6")
                t.mostra()
            itens = {x["id"]: x for x in L.check()}
            assert itens["comunicacao"]["estado"] == "ok" and "M5, H1" in itens["comunicacao"]["prova"], itens["comunicacao"]
            assert itens["indicadores"]["estado"] == "ok" and "10 comparados" in itens["indicadores"]["prova"], itens["indicadores"]
            assert itens["precos"]["estado"] == "ok" and "gráfico H1 leu" in itens["precos"]["prova"], itens["precos"]
            for k in ("criterios", "candles", "marcacoes"):
                assert itens[k]["estado"] == "ok", itens[k]
            assert "MetaTrader M5: teste passou" in itens["explicacoes"]["prova"] and itens["explicacoes"]["estado"] == "ok"
            r = L.returns["5m"]
            assert r["seq"] == L.log["5m"][-1][1] and r["marks"] == len(L.rows["5m"]["marks"]) and r["mode"] == 1
            assert 0 < r["visible"] <= len(visual.visible(L.rows["5m"]["marks"], "limpo"))
            # o indicador para de responder: em poucos segundos a comunicacao deixa de ficar verde
            depois = {x["id"]: x for x in L.check(time.time() + 60)}
            assert depois["comunicacao"]["estado"] == "aviso" and "nenhum gráfico respondeu" in depois["comunicacao"]["texto"]
        finally:
            for t in graficos.values():
                t.fecha()
    L.reset()


def test_enderecos_do_painel():
    f = feed(fast=True, data_path=tempfile.mkdtemp())
    f.connect()
    with Sandbox(f):
        app.LEITURA.reset()
        app.LEITURA.src = "mt5"
        d = app.api_data(app.params({"tf": ["5m"], "src": ["mt5"]}))
        assert d["marks"] and d["visual"]["default_mode"] == "limpo" and [t for t, _ in d["panel"]["titles"]][-1] == "status"
        assert d["saude"]["code"] == "neutro"                                                      # nada verificado ainda: nao e verde
        s = app.api_saude({"agora": ["1"]})
        assert len(s["itens"]) == 14 and s["resumo"]["total"] == 14 and app.LEITURA.checked
        assert app.api_quote(app.params({"tf": ["5m"], "src": ["mt5"]}))["saude"]["checked"]
        app.api_saude_pagina({"hover": True, "marks": 9, "draw_ms": 3.2})
        assert app.LEITURA.page["hover"] is True and "página: teste do mouse passou" in {
            x["id"]: x for x in app.api_saude({"agora": ["1"]})["itens"]}["explicacoes"]["prova"]
    app.LEITURA.reset()


def test_erros_do_programa_ficam_registrados():
    app._errors.clear()
    antes, sys.stderr = sys.stderr, open(os.devnull, "w")
    try:
        for _ in range(3):
            try:
                {}["nada"]
            except KeyError as e:
                app.note_error("teste", e)
    finally:
        sys.stderr.close()
        sys.stderr = antes
    assert len(app.errors()) == 1 and app.errors()[0]["count"] == 3 and app.errors()[0]["where"] == "teste"
    app._errors.clear()


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
