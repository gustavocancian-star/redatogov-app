"""Testes da ponte com o grafico do MetaTrader 5, do instalador dos .mq5 e do diagnostico (sem rede).

    python tests/test_bridge.py
"""
import os
import re
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "fake_mt5"))

import app  # noqa: E402
import diagnostico  # noqa: E402
import mt5bridge as br  # noqa: E402
from test_mt5 import Sandbox, fake, feed  # noqa: E402
from test_scenario import NOW, analysis, build, news_item, news_snap, trap  # noqa: E402

ROOT = os.path.dirname(HERE)
OFF = 2 * 3600


def rows(text):
    return [line.split(";") for line in text.strip().split("\n")]


def test_arquivo_de_marcacoes():
    bull = trap("down", level_=4010.0, extreme=4016.0, confirm=4004.0, target=3970.0, label="PDH")
    forming = trap(state="forming", level_=3980.0, extreme=3975.0, confirm=3986.0, label="Fundo; velho\nnível")
    dead = trap(state="invalidated", level_=3960.0, extreme=3955.0, confirm=3966.0)
    ev = [{"type": "CHOCH", "dir": "down", "t": int(NOW - 7200), "level": 3990.0, "swing_t": int(NOW - 30000), "age": 2,
           "provisional": False},
          {"type": "BOS", "dir": "up", "t": int(NOW - 600), "level": 4020.0, "swing_t": int(NOW - 9000), "age": 0,
           "provisional": True}]
    an = analysis(price=4003.0, trend="down", traps=[bull, forming, dead], events=ev)
    an["last_time"] = int(NOW - NOW % 3600)
    an["sr"] = {"res": [{"price": 4031.8, "touches": 5, "t_last": int(NOW - 50000)}], "sup": []}
    sc = build(an, news=news_snap(0))
    news = news_snap(-1, [news_item(-1, "alto", "dado", age_min=30), news_item(1, "médio", "fato", age_min=10)])
    events = [{"time": int(NOW + 3600), "title": "CPI m/m", "impact": "alto"},
              {"time": int(NOW + 3 * 86400), "title": "Longe", "impact": "alto"},
              {"time": int(NOW + 600), "title": "Leilão", "impact": "medio"}]
    meta = {"symbol": "GOLD", "main_tf": "1h", "bid": 4003.0, "ask": 4003.3, "stance": "AGUARDAR",
            "headline": "Aguardar confirmação; lado vendedor\nà frente"}
    text = br.compose(meta, [an, None], sc, news, events, NOW, OFF)
    r = rows(text)
    assert r[0] == ["#GoldTFM", "1"] and r[-1][0] == "#END" and int(r[-1][1]) == len(r) - 3
    m = r[1]
    assert m[0] == "META" and int(m[1]) == int(NOW) and int(m[2]) == int(NOW) + OFF and m[3] == "GOLD" and m[4] == "1h"
    assert m[5] == "4003.000" and m[6] == "4003.300" and m[7] == "AGUARDAR" and ";" not in m[8] and "\n" not in m[8]
    body = r[2:-1]
    counts = {"T": 13, "R": 11, "A": 8, "L": 9, "V": 7}
    for f in body:
        assert f[0] in ("1h", "*") and f[1] in counts and len(f) == counts[f[1]], f      # numero exato de campos
        assert f[2] and all(ch.isalnum() or ch == "_" for ch in f[2]), f                 # id simples e estavel
    ids = [f[2] for f in body]
    assert len(ids) == len(set(ids))
    # horarios no relogio do servidor
    liq = [f for f in body if f[2].startswith("LQ_")]
    assert len(liq) == 4 and all(f[7] == br.GOLD and f[8] == "1" and f[10] == "1" for f in liq)
    assert int(liq[0][3]) == an["levels"]["above"][0]["t0"] + OFF and "Liquidez EQH 4030.00" in liq[0][11]
    assert liq[0][12].startswith("EQH 4030.00") and all(f[12] for f in liq)       # rotulo curto para a margem direita
    sr = [f for f in body if f[2].startswith("SR_")]
    assert len(sr) == 1 and "Resistência 4031.80 (5 toques)" in sr[0][11] and sr[0][12] == "Resistência 4031.80"
    # armadilhas: confirmada (caixa cheia, alvo), em formacao (tracejada, sem alvo), invalidada (cinza, so a caixa)
    box = {f[2]: f for f in body if f[1] == "R"}
    kb = [k for k in box if "401000" in k][0]
    assert box[kb][7] == br.MAG and box[kb][8] == "1" and "Bull trap confirmada" in box[kb][10] and "PDH" in box[kb][10]
    kf = [k for k in box if "398000" in k][0]
    assert box[kf][7] == br.CYAN and box[kf][8] == "0" and box[kf][9] == "1" and "em formação" in box[kf][10]
    assert ";" not in box[kf][10] and "\n" not in box[kf][10]
    kd = [k for k in box if "396000" in k][0]
    assert box[kd][7] == br.GREY and "invalidada" in box[kd][10]
    base = kb[:-4]
    assert base + "_tg" in ids and base + "_cf" in ids and base + "_rev" in ids and base + "_txt" in ids
    assert kf[:-4] + "_cf" in ids and kf[:-4] + "_tg" not in ids
    assert kd[:-4] + "_cf" not in ids and kd[:-4] + "_tg" not in ids
    tg = [f for f in body if f[2] == base + "_tg"][0]
    assert tg[6] == "3970.000" and "Alvo provável 3970.00" in tg[11] and tg[12] == ""        # diagonal: sem rotulo
    cf = {f[2]: f for f in body if f[2].endswith("_cf")}
    assert cf[kf[:-4] + "_cf"][12] == "Confirma bear trap 3986.00" and cf[base + "_cf"][12] == ""
    # estrutura: so o evento em barra fechada
    evs = [f for f in body if f[2].startswith("EV_")]
    assert len(evs) == 2 and "CHOCH" in evs[0][11] and not any("BOS" in f[-1] for f in evs)
    assert [f[12] for f in evs if f[1] == "T"] == [""]                             # estrutura: o nome fica no candle
    # cenario: quatro linhas por lado com entrada, em todos os graficos
    scn = [f for f in body if f[2].startswith("SC_")]
    assert scn and all(f[0] == "*" for f in scn) and {f[2] for f in scn} >= {"SC_sell_lo", "SC_sell_hi", "SC_sell_sl", "SC_sell_tp"}
    assert any("SL venda" in f[11] for f in scn) and any("R:R" in f[11] for f in scn)
    short = {f[2]: f[12] for f in scn}
    assert short["SC_sell_lo"].startswith("Entrada venda ") and short["SC_sell_hi"] == ""   # a faixa de entrada: um rotulo so
    assert short["SC_sell_sl"].startswith("SL venda ") and short["SC_sell_tp"].startswith("TP venda ")
    # noticias: so alto impacto confirmado; agenda: so alto impacto nas proximas 24 h
    v = [f for f in body if f[1] == "V"]
    assert len(v) == 2 and v[0][4] == br.VIOLET and int(v[0][3]) == int(NOW - 1800) + OFF and "negativo" in v[0][6]
    assert v[1][4] == br.AMBER and "CPI m/m" in v[1][6]
    # cenarios bloqueados (dados parados, mercado fechado...) nao sao desenhados; periodo diario nao tem marcacoes
    blocked = build(an, news=news_snap(0), market_open=False)
    assert br.scenario_marks(blocked, int(NOW)) == []
    assert br.marks_for(dict(an, tf="1d"), OFF) == []
    empty = rows(br.compose({"symbol": "GOLD", "main_tf": "5m", "stance": "SUSPENSA", "headline": "x"}, [], now=NOW))
    assert len(empty) == 3 and empty[1][7] == "SUSPENSA" and empty[2] == ["#END", "0"]


def test_grava_e_instala_na_pasta_do_terminal():
    data = tempfile.mkdtemp()
    okw, where = br.write(data, "#GoldTFM;1\nMETA;1;2;GOLD;5m;1;2;AGUARDAR;x\n#END;0\n")
    assert okw and where == os.path.join(data, "MQL5", "Files", "GoldTFM", "marcacoes.txt")
    assert open(where, encoding="utf-8").read().endswith("#END;0\n") and not os.path.exists(where + ".novo")
    okw, where = br.write(data, "#GoldTFM;1\nMETA;9;9;GOLD;5m;1;2;SUSPENSA;ação\n#END;0\n")     # regrava por cima, em UTF-8
    assert okw and "SUSPENSA;ação" in open(where, encoding="utf-8").read()
    bad, why = br.write(os.path.join(data, "MQL5", "Files", "GoldTFM", "marcacoes.txt"), "x")      # pasta invalida
    assert not bad and why
    rep = br.install(data, os.path.join(ROOT, "mt5"), terminal_path=None)
    assert rep["ok"] and len(rep["copied"]) == 3 and not rep["compiled"] and not rep["failed"]
    for name, kind in br.TARGETS.items():
        dest = os.path.join(data, "MQL5", kind, "GoldTFM", name)
        assert open(dest, "rb").read() == open(os.path.join(ROOT, "mt5", name), "rb").read()
    assert "MetaEditor não encontrado" in br.report_text(rep) and "3 arquivos copiados" in br.report_text(rep)
    # com o MetaEditor presente: compila os indicadores antes do script e le o registro de erros
    term = tempfile.mkdtemp()
    open(os.path.join(term, "MetaEditor64.exe"), "w").close()
    calls = []

    def fake_run(cmd, **kw):
        m = re.fullmatch(r'"([^"]+)" /compile:"([^"]+)" /log', cmd)          # formato da documentacao do MetaEditor
        calls.append(m.groups())
        src = m.group(2)
        if "Marcacoes" in src:                                  # este "falha": sem .ex5, com erro no registro
            with open(src[:-4] + ".log", "w", encoding="utf-16") as f:
                f.write("OURO_Marcacoes.mq5(10,5) : error 123: algo errado\nResult: 1 errors, 0 warnings\n")
        else:
            time.sleep(0.01)
            open(src[:-4] + ".ex5", "w").close()
            with open(src[:-4] + ".log", "w", encoding="utf-16") as f:
                f.write("Result: 0 errors, 0 warnings\n")

    rep = br.install(data, os.path.join(ROOT, "mt5"), terminal_path=term, run=fake_run)
    assert [os.path.basename(c[1]) for c in calls] == ["OURO_Medias.mq5", "OURO_Marcacoes.mq5", "OURO_Configurar.mq5"]
    assert all(c[0].endswith("MetaEditor64.exe") for c in calls) and rep["editor"].endswith("MetaEditor64.exe")
    assert "error 123" in rep["failed"][0]["log"] and "0 errors" in rep["compiled"][0]["log"]
    # compilar de novo com sucesso: vale a data nova do arquivo compilado; se falhar, o compilado anterior continua la
    old_ex5 = os.path.join(data, "MQL5", "Indicators", "GoldTFM", "OURO_Medias.ex5")
    stamp = os.path.getmtime(old_ex5)

    def broken_run(cmd, **kw):
        src = re.fullmatch(r'"([^"]+)" /compile:"([^"]+)" /log', cmd).group(2)
        with open(src[:-4] + ".log", "w", encoding="utf-16") as f:
            f.write("x.mq5(1,1) : error 100: quebrou\nResult: 1 errors, 0 warnings\n")

    again = br.install(data, os.path.join(ROOT, "mt5"), terminal_path=term, run=broken_run)
    assert len(again["failed"]) == 3 and not again["compiled"] and os.path.getmtime(old_ex5) == stamp

    def crash_run(cmd, **kw):
        raise OSError("sem permissao")

    crashed = br.install(data, os.path.join(ROOT, "mt5"), terminal_path=term, run=crash_run)
    assert len(crashed["failed"]) == 3 and "o MetaEditor não rodou" in crashed["failed"][0]["detail"]
    assert [c["file"] for c in rep["compiled"]] == ["OURO_Medias.mq5", "OURO_Configurar.mq5"]
    assert rep["failed"][0]["file"] == "OURO_Marcacoes.mq5" and "error 123" in rep["failed"][0]["detail"]
    assert "compilação falhou em: OURO_Marcacoes.mq5" in br.report_text(rep)
    missing = br.install(os.path.join(data, "nao_existe"), os.path.join(ROOT, "mt5"))
    assert not missing["ok"] and "não encontrada" in br.report_text(missing)


def test_painel_grava_as_marcacoes_so_quando_ligado():
    data = tempfile.mkdtemp()
    f = feed(fast=False, data_path=data)
    f.connect()
    path = br.marks_path(data)
    old_state, old_file = dict(app.STATE), app.STATE_FILE
    app.STATE_FILE = os.path.join(tempfile.mkdtemp(), "estado.json")
    try:
        with Sandbox(f, open_market=True):
            app.STATE["mt5_draw"] = False
            assert app.bridge_tick() is None and not os.path.exists(path)          # desligado: nada e gravado
            res = app.api_mt5_draw({"on": ["1"]})
            assert res["on"] and "gravando em" in res["text"] and os.path.exists(path) and os.path.exists(app.STATE_FILE)
            r = rows(open(path, encoding="utf-8").read())
            assert r[1][0] == "META" and r[1][3] == "GOLD" and r[1][4] == "15m" and r[1][7] in ("AGUARDAR", "COMPRADOR", "VENDEDOR")
            assert abs(int(r[1][1]) - time.time()) < 5 and int(r[1][2]) - int(r[1][1]) == 2 * 3600
            assert abs(float(r[1][5]) - f.quote()["bid"]) < 2.0 and r[-1][0] == "#END"
            tfs = {x[0] for x in r[2:-1]}
            assert tfs <= {"1m", "5m", "15m", "1h", "4h", "*"} and len(tfs) >= 3
            # periodo principal segue o grafico aberto no painel
            app.api_data(app.params({"tf": ["5m"], "src": ["mt5"]}))
            app.bridge_tick()
            assert rows(open(path, encoding="utf-8").read())[1][4] == "5m" and app.RADAR["bridge"]["ok"]
            # precos parados: as marcacoes somem e o quadro avisa
            fake.STATE["frozen"] = time.time() - 300
            f.health_check()
            app.bridge_tick()
            r = rows(open(path, encoding="utf-8").read())
            assert len(r) == 3 and r[1][7] == "SUSPENSA" and "não recebe preços novos" in r[1][8]
            fake.STATE["frozen"] = False
            f.health_check()
            # desligar limpa o grafico do MetaTrader 5 e para de gravar
            res = app.api_mt5_draw({"on": ["0"]})
            r = rows(open(path, encoding="utf-8").read())
            assert not res["on"] and len(r) == 3 and r[1][7] == "DESLIGADO"
            stamp = os.path.getmtime(path)
            time.sleep(0.05)
            assert app.bridge_tick() is None and os.path.getmtime(path) == stamp
            # instalar pelo painel copia para a pasta informada pelo terminal
            out = app.api_mt5_install()
            assert out["report"]["ok"] and os.path.exists(os.path.join(data, "MQL5", "Scripts", "GoldTFM", "OURO_Configurar.mq5"))
            f._disconnect("teste")
            try:
                app.api_mt5_install()
                raise AssertionError("sem terminal nao ha onde instalar")
            except RuntimeError as e:
                assert "Abra o MetaTrader 5" in str(e)
            assert "assim que o MetaTrader 5 conectar" in app.api_mt5_draw({"on": ["1"]})["text"]
    finally:
        app.STATE.clear()
        app.STATE.update(old_state)
        app.STATE_FILE = old_file


def test_diagnostico_com_o_terminal_simulado():
    data = tempfile.mkdtemp()
    f = feed(fast=False, data_path=data)
    f.connect()
    now = time.time()
    mid = f.quote()["mid"]
    text, good = diagnostico.run(feed=f, spot_price=mid - 0.4, now=now)
    for must in ("DIAGNÓSTICO DO GOLD TFM", "Somente leitura", "ActivTrades MetaTrader 5, build 5000", "Pasta de dados: " + data,
                 "Corretora: ActivTrades Corp | servidor: ActivTrades-Demo", "Conta de demonstração",
                 "Símbolo usado pelo painel: GOLD (Gold Spot)", "Venda (bid)", "spread 0.30", "Relógio do servidor: UTC+2 h",
                 "M1 ", "M5 ", "M15", "H1 ", "H4 ", "D1 ", "ticks | spread médio", "gold-api.com", "Pasta gravável",
                 "OURO_Marcacoes: ainda não copiado", "Botão Algo Trading desligado", ">>> Compare com a Observação do Mercado"):
        assert must in text, must
    assert "saldo e posições não são lidos" in text.lower() and "10000" not in text and "12345678" not in text   # nada da conta vaza
    # fora do Windows o proprio relatorio avisa; no resto, nenhum problema com o terminal simulado
    assert good == (sys.platform == "win32") and ("Tudo certo" in text) == good
    assert not any(c[0] in ("order_send", "order_check", "positions_get", "orders_get", "login") for c in fake.STATE["calls"])
    # conta real, Algo Trading ligado e referencia muito diferente: avisos, sem travar
    g = feed(fast=False, demo=False, trade_allowed=True, data_path=data)
    g.connect()
    text, _ = diagnostico.run(feed=g, spot_price=mid - 60.0, now=now)
    assert "Conta REAL" in text and "Algo Trading está LIGADO" in text
    assert "Diferença acima do normal" in text or "mercado fechado" in text
    # terminal sem conexao com o servidor
    h = feed(fast=False, server_connected=False, data_path=data)
    h.connect()
    text, good = diagnostico.run(feed=h, spot_price=mid, now=now)
    assert not good and "SEM conexão com o servidor" in text and "Falta resolver" in text
    # MetaTrader 5 fechado: diz o que fazer e para por ai
    c = feed(fast=False)
    c.is_running = lambda: False
    text, good = diagnostico.run(feed=c, now=now)
    assert not good and "O MetaTrader 5 não está aberto" in text and "Abra o MetaTrader 5 da sua corretora" in text
    assert "6. COTAÇÃO" not in text and not any(c[0] == "initialize" for c in fake.STATE["calls"])    # nao abre o terminal sozinho
    # terminal aberto, mas o painel ainda nao conectou (ex.: sem login): o relatorio diz o motivo e para
    w = feed(fast=False, logged=False)
    assert not w.connect()
    text, good = diagnostico.run(feed=w, now=now, connect=False)
    assert not good and "sem conta logada" in text and "6. COTAÇÃO" not in text
    # o painel roda o mesmo diagnostico pela aba MT5
    with Sandbox(f, ref=mid):
        res = app.api_diagnostic()
        assert "DIAGNÓSTICO DO GOLD TFM" in res["text"] and "gold-api.com" in res["text"]


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
