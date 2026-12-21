"""Testes do instalador dos .mq5 na pasta do MetaTrader 5 e do diagnostico (sem rede).

As marcacoes nao vao mais para o MetaTrader 5 (ficam so no painel): a ponte que gravava o arquivo saiu.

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


def test_instala_na_pasta_do_terminal():
    data = tempfile.mkdtemp()
    assert not hasattr(br, "write") and not hasattr(br, "compose")                     # nada de marcacoes no MT5
    rep = br.install(data, os.path.join(ROOT, "mt5"), terminal_path=None)
    assert rep["ok"] and len(rep["copied"]) == 2 and not rep["compiled"] and not rep["failed"]
    assert not os.path.exists(os.path.join(data, "MQL5", "Files", "GoldTFM"))           # nem a pasta do arquivo antigo
    assert not os.path.exists(os.path.join(data, "MQL5", "Indicators", "GoldTFM", "OURO_Marcacoes.mq5"))
    for name, kind in br.TARGETS.items():
        dest = os.path.join(data, "MQL5", kind, "GoldTFM", name)
        assert open(dest, "rb").read() == open(os.path.join(ROOT, "mt5", name), "rb").read()
    assert "MetaEditor não encontrado" in br.report_text(rep) and "2 arquivos copiados" in br.report_text(rep)
    # com o MetaEditor presente: compila o indicador antes do script e le o registro de erros
    term = tempfile.mkdtemp()
    open(os.path.join(term, "MetaEditor64.exe"), "w").close()
    calls = []

    def fake_run(cmd, **kw):
        m = re.fullmatch(r'"([^"]+)" /compile:"([^"]+)" /log', cmd)          # formato da documentacao do MetaEditor
        calls.append(m.groups())
        src = m.group(2)
        if "Configurar" in src:                                 # este "falha": sem .ex5, com erro no registro
            with open(src[:-4] + ".log", "w", encoding="utf-16") as f:
                f.write("OURO_Configurar.mq5(10,5) : error 123: algo errado\nResult: 1 errors, 0 warnings\n")
        else:
            time.sleep(0.01)
            open(src[:-4] + ".ex5", "w").close()
            with open(src[:-4] + ".log", "w", encoding="utf-16") as f:
                f.write("Result: 0 errors, 0 warnings\n")

    rep = br.install(data, os.path.join(ROOT, "mt5"), terminal_path=term, run=fake_run)
    assert [os.path.basename(c[1]) for c in calls] == ["OURO_Medias.mq5", "OURO_Configurar.mq5"]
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
    assert len(again["failed"]) == 2 and not again["compiled"] and os.path.getmtime(old_ex5) == stamp

    def crash_run(cmd, **kw):
        raise OSError("sem permissao")

    crashed = br.install(data, os.path.join(ROOT, "mt5"), terminal_path=term, run=crash_run)
    assert len(crashed["failed"]) == 2 and "o MetaEditor não rodou" in crashed["failed"][0]["detail"]
    assert [c["file"] for c in rep["compiled"]] == ["OURO_Medias.mq5"]
    assert rep["failed"][0]["file"] == "OURO_Configurar.mq5" and "error 123" in rep["failed"][0]["detail"]
    assert "compilação falhou em: OURO_Configurar.mq5" in br.report_text(rep)
    missing = br.install(os.path.join(data, "nao_existe"), os.path.join(ROOT, "mt5"))
    assert not missing["ok"] and "não encontrada" in br.report_text(missing)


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
                 "OURO_Medias: ainda não copiado", "Botão Algo Trading desligado", ">>> Compare com a Observação do Mercado"):
        assert must in text, must
    assert "OURO_Marcacoes" not in text                                     # o indicador de marcacoes saiu do programa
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
