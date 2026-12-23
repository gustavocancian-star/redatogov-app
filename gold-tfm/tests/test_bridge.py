"""Testes da ponte com o MetaTrader 5 (arquivos lidos e gravados), do instalador dos .mq5 e do diagnostico (sem rede).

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

ROOT = os.path.dirname(HERE)
OFF = 2 * 3600


def rows(text):
    return [line.split(";") for line in text.strip().split("\n")]


def test_instala_na_pasta_do_terminal():
    data = tempfile.mkdtemp()
    assert not br.installed(data)                                                      # sem o indicador compilado, nada e gravado
    rep = br.install(data, os.path.join(ROOT, "mt5"), terminal_path=None)
    assert rep["ok"] and len(rep["copied"]) == len(br.TARGETS) and not rep["compiled"] and not rep["failed"]
    assert not br.installed(data)                                                      # copiado, mas ainda nao compilado
    assert not os.path.exists(os.path.join(data, "MQL5", "Indicators", "GoldTFM", "OURO_Marcacoes.mq5"))
    for name, kind in br.TARGETS.items():
        dest = os.path.join(data, "MQL5", kind, "GoldTFM", name)
        assert open(dest, "rb").read() == open(os.path.join(ROOT, "mt5", name), "rb").read()
    assert "MetaEditor não encontrado" in br.report_text(rep) and "%d arquivos copiados" % len(br.TARGETS) in br.report_text(rep)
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
    ordem = [os.path.basename(c[1]) for c in calls]
    assert ordem == list(br.TARGETS) and ordem[-1] == "OURO_Configurar.mq5"             # o script por ultimo: usa os indicadores
    assert br.installed(data)
    assert all(c[0].endswith("MetaEditor64.exe") for c in calls) and rep["editor"].endswith("MetaEditor64.exe")
    assert "error 123" in rep["failed"][0]["log"] and "0 errors" in rep["compiled"][0]["log"]
    # compilar de novo com sucesso: vale a data nova do arquivo compilado; se falhar, o compilado anterior continua la
    old_ex5 = os.path.join(data, "MQL5", "Indicators", "GoldTFM", "OURO_Leitura_IA.ex5")
    stamp = os.path.getmtime(old_ex5)

    def broken_run(cmd, **kw):
        src = re.fullmatch(r'"([^"]+)" /compile:"([^"]+)" /log', cmd).group(2)
        with open(src[:-4] + ".log", "w", encoding="utf-16") as f:
            f.write("x.mq5(1,1) : error 100: quebrou\nResult: 1 errors, 0 warnings\n")

    again = br.install(data, os.path.join(ROOT, "mt5"), terminal_path=term, run=broken_run)
    assert len(again["failed"]) == len(br.TARGETS) and not again["compiled"] and os.path.getmtime(old_ex5) == stamp

    def crash_run(cmd, **kw):
        raise OSError("sem permissao")

    crashed = br.install(data, os.path.join(ROOT, "mt5"), terminal_path=term, run=crash_run)
    assert len(crashed["failed"]) == len(br.TARGETS) and "o MetaEditor não rodou" in crashed["failed"][0]["detail"]
    assert [c["file"] for c in rep["compiled"]] == ordem[:-1]
    assert rep["failed"][0]["file"] == "OURO_Configurar.mq5" and "error 123" in rep["failed"][0]["detail"]
    assert "compilação falhou em: OURO_Configurar.mq5" in br.report_text(rep)
    missing = br.install(os.path.join(data, "nao_existe"), os.path.join(ROOT, "mt5"))
    assert not missing["ok"] and "não encontrada" in br.report_text(missing)


def test_arquivos_da_ponte():
    """O que o painel grava para o indicador: formato, relogio do servidor, numero que so muda com o conteudo."""
    import painel
    import visual
    from test_visual import item, leitura, mtf, saude_ok
    bars, an, sc, now = leitura(1, "5m")
    marks = visual.build(an, sc, None, None, now, None, True, bars)
    seq, text = br.marks_text("5m", marks, OFF, now)
    r = rows(text)
    assert r[0] == ["#GoldTFM", "3", "5m", str(seq), str(int(now))] and r[-1] == ["#END", str(len(r) - 2)]
    assert sum(x[0] == "M" for x in r) == len(marks) and sum(x[0] == "I" for x in r) == 8 * len(marks)
    assert all(len(x) == 18 for x in r if x[0] == "M") and all(len(x) == 11 for x in r if x[0] == "T")
    nivel = next(x for x in r if x[0] == "T" and x[2] == "level")                      # horarios no relogio do servidor
    traco = next(k for m in marks if m["id"] == nivel[1] for k in m["strokes"] if k["kind"] == "level")
    assert int(nivel[4]) == traco["t1"] + OFF and abs(float(nivel[5]) - traco["p"]) < 0.001
    assert br.marks_text("5m", marks, OFF, now + 60)[0] == seq                          # mesma analise: mesmo numero
    assert br.marks_text("5m", marks[1:], OFF, now)[0] != seq
    # texto com ponto e virgula ou quebra de linha nao quebra o arquivo
    sujo = [dict(marks[0], summary="a;b\nc")]
    assert [x for x in rows(br.marks_text("5m", sujo, OFF, now)[1]) if x[0] == "M"][0][-1] == "a,b c"
    p = painel.build(an, sc, marks, {"bid": 4000.0, "ask": 4000.3, "spread": 0.3}, bars, "5m", mtf(**{"1h": "up"}), None, None,
                     painel.status(saude_ok(), [item("ok")], now, now - 1, now - 1), now)
    e = rows(br.state_text({"symbol": "GOLD", "bid": 4000.0, "ask": 4000.3, "version": "3", "code": "ok", "text": "Tudo; certo"},
                           {"5m": p}, {"5m": seq}, now, OFF))
    assert e[1][:6] == ["META", str(int(now)), str(int(now + OFF)), "GOLD", "4000.000", "4000.300"] and e[1][-1] == "Tudo, certo"
    assert ["SEQ", "5m", str(seq)] in e and [x[2] for x in e if x[0] == "SEC"] == [t for _k, t in p["titles"]]
    assert len([x for x in e if x[0] == "C"]) == len(visual.PALETTE) and len([x for x in e if x[0] == "CAT"]) == len(visual.CATEGORIES)
    assert not any(x[0] == "L" and x[3] in ("Preço", "Bid / Ask", "Spread") for x in e)  # esses o indicador le no terminal


def test_gravar_e_ler_de_volta():
    data = tempfile.mkdtemp()
    ok, path = br.write(data, "estado.txt", "linha 1\nlinha 2\n")
    assert ok and open(path, "rb").read() == b"linha 1\r\nlinha 2\r\n" and os.listdir(br.folder(data)) == ["estado.txt"]
    # o terminal esta com o arquivo aberto (o Windows recusa a troca): grava por cima
    real = os.replace
    try:
        def ocupado(*_a):
            raise PermissionError("em uso")
        os.replace = ocupado
        assert br.write(data, "estado.txt", "novo\n")[0] and open(path, "rb").read() == b"novo\r\n"
    finally:
        os.replace = real
    assert os.listdir(br.folder(data)) == ["estado.txt"]                               # sem sobra do arquivo provisorio
    arquivo = tempfile.NamedTemporaryFile(delete=False).name
    assert br.write(arquivo, "x.txt", "y")[0] is False                                  # pasta impossivel: diz que falhou
    linha = "R;5m;1794398436;679809476;23;3;1;1;7;2;1;0;0.4;4142.57;4142.87;1794405636000;1794405300;4135.391;4124.827;4081.915;82.195;1.3907;4000;1;GOLD"
    bom = "#GoldTFM;3\r\n%s\r\n#END;1\r\n" % linha
    r = br.parse_return(bom)
    assert (r["tf"], r["seq"], r["marks"], r["visible"], r["mode"], r["hovers"], r["selftest"]) == ("5m", 679809476, 23, 3, 1, 7, 1)
    assert (r["bid"], r["ask"], r["ema200"], r["atr"], r["build"]) == (4142.57, 4142.87, 4081.915, 1.3907, 4000)
    for ruim in ("", bom[:60], bom.replace("#END;1", ""), bom.replace("#GoldTFM;3", "#GoldTFM;2"), bom.replace("4142.57", "abc")):
        assert br.parse_return(ruim) is None, ruim[:40]
    for nome, texto in (("retorno_5m.txt", bom), ("retorno_1h.txt", bom), ("retorno_15m.txt", bom[:50])):
        with open(os.path.join(br.folder(data), nome), "w", encoding="utf-8", newline="") as f:
            f.write(texto)
    assert list(br.read_returns(data)) == ["5m"] and br.read_returns(None) == {}        # periodo trocado e arquivo cortado: fora


def alerta(seq, **kw):
    return dict({"seq": seq, "time": 1000 + seq, "tipo": "oportunidade", "prioridade": "media", "tf": "15m", "dir": 1, "title": "aviso %d" % seq,
                 "resumo": "aviso %d" % seq, "text": ""}, **kw)


def test_avisos_para_o_metatrader():
    """O avisos.txt: estado, corte antes do som, som com prazo, no maximo 6 avisos e nada que quebre o arquivo."""
    data, agora = tempfile.mkdtemp(), [5000.0]
    a = br.Avisos(lambda: data, clock=lambda: agora[0])
    zona = alerta(1, title="15 min: possível compra; zona", resumo="15 min: possível compra; zona. 4000,10–4003,20.",
                  confirma={"texto": "Fechamento acima\nde 4003,20."}, invalida={"texto": "BOS de baixa."}, estado="desenvolvimento")
    assert a.grava(5000, ("ativo", "Analisando M5", "ok", "Programa no computador"), [zona], OFF)

    def linhas():
        with open(os.path.join(br.folder(data), "avisos.txt"), encoding="utf-8") as f:
            r = rows(f.read())
        assert r[0] == ["#GoldTFM", "3", "avisos"] and r[-1] == ["#END", str(len(r) - 2)]
        return r[1:-1]
    r = linhas()
    assert r[0] == ["A", "5000", str(5000 + OFF), "ativo", "Analisando M5", "1", "ok", "Programa no computador"] and r[1] == ["P", "0"]
    assert r[2] == ["E", "1", "1001", str(1001 + OFF), "oportunidade", "1", "15m", "1", "15 min: possível compra, zona", "4000,10–4003,20.",
                    "desenvolvimento", "fechamento acima de 4003,20.", "BOS de baixa."]
    # o som: numero que cresce sempre, prazo curto, e o corte escrito antes dele
    assert a.toca({"id": "m1"}, {"wav": b"RIFFabc", "segundos": 7.4}, 5000)
    r = linhas()
    assert [x[0] for x in r] == ["A", "P", "T", "E"] and r[2][1:3] == ["5000", "5008"] and r[2][4] == "7"
    with open(os.path.join(data, "MQL5", "Files", *r[2][3].split("\\")), "rb") as f:
        assert f.read() == b"RIFFabc"
    assert a.toca({"id": "m2"}, {"wav": b"RIFFdef", "segundos": 3}, 5000) and linhas()[2][1] == "5001" and linhas()[2][3] != r[2][3]
    a.grava(5009, ("ativo", "Analisando M5", "ok", ""), [], OFF)
    assert "T" not in [x[0] for x in linhas()]                                          # passou do prazo: ninguem toca mais
    a.para()
    a.para()
    assert linhas()[1] == ["P", "1"]                                                    # um corte por som
    outro = br.Avisos(lambda: data, clock=lambda: agora[0])
    outro.toca({"id": "m3"}, {"wav": b"x", "segundos": 1}, 6000)
    assert int(linhas()[2][1]) > 5001                                                   # reiniciou o programa: o numero continua subindo
    a.grava(6001, ("silenciado", "x", "aviso", ""), [alerta(n) for n in range(1, 12)], OFF, False)
    r = linhas()
    assert [x[1] for x in r if x[0] == "E"] == ["6", "7", "8", "9", "10", "11"] and r[0][5] == "0"
    # sem repetir a condicao no detalhe; sem condicoes, a explicacao do aviso
    c = {"title": "1 h: cenário vendedor confirmado", "resumo": "1 h: cenário vendedor confirmado. Invalida com fechamento de 1 h acima de 3680,11.",
         "text": "longo", "invalida": {"texto": "Fechamento de 1 h acima de 3680,11."}}
    assert br.detalhe(c) == "" and br.detalhe(alerta(1, text="Explicação.")) == "Explicação." and br.detalhe(dict(c, resumo=c["title"])) == ""
    assert br.detalhe(dict(c, resumo="outra coisa")) == "outra coisa"
    # sem terminal: nada e gravado e nada quebra
    vazio = br.Avisos(lambda: None)
    assert not vazio.grava(1) and not vazio.toca({"id": "x"}, {"wav": b"", "segundos": 1}, 1) and not vazio.disponivel(1) and vazio.para() is None


def test_quem_responde_no_metatrader():
    """So vale o grafico que respondeu agora ha pouco; um botao Silenciar em qualquer grafico vale para o terminal."""
    data = tempfile.mkdtemp()
    os.makedirs(br.folder(data))
    base = "R;%s;%d;1;1;1;1;1;0;0;1;0;0.4;1;1;1;1;1;1;1;1;1;4000;1;GOLD"

    def responde(tf, utc, som=None):
        linha = base % (tf, utc) + (";%d;%d;%d" % som if som else "")
        with open(os.path.join(br.folder(data), "retorno_%s.txt" % tf), "w", encoding="utf-8", newline="") as f:
            f.write("#GoldTFM;3\r\n%s\r\n#END;1\r\n" % linha)
        a._visto = 0
    a = br.Avisos(lambda: data, clock=lambda: 5000.0)
    responde("5m", 4999)                                                                # indicador da versao 3: nao toca som
    assert br.read_returns(data)["5m"]["utc"] == 4999 and not a.disponivel(5000)
    responde("5m", 4999, (0, 0, 0))
    assert a.disponivel(5000) and not a.silenciado(5000) and not a.disponivel(5020)     # parou de responder: nao conta
    a.toca({"id": "m"}, {"wav": b"x", "segundos": 1}, 5000)
    responde("15m", 5000, (5000, 0, 0))
    assert not a.confirmou({"id": "m"})                                                 # tentou e nao tocou
    responde("15m", 5000, (5000, 1, 0))
    assert a.confirmou({"id": "m"}) and not a.confirmou({"id": "outra"})
    responde("1h", 5000, (0, 0, 1))
    assert a.silenciado(5000) and not a.disponivel(5000)


def test_marca_no_metatrader():
    """A imagem oficial em BMP de 24 bits (o que o MetaTrader 5 aceita), uma por escala de tela, levada uma vez."""
    origem = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "marca", "mt5")
    tamanhos = {}
    for nome in sorted(os.listdir(origem)):
        with open(os.path.join(origem, nome), "rb") as f:
            b = f.read()
        campo = lambda i, n: int.from_bytes(b[i:i + n], "little", signed=True)  # noqa: E731, B023
        assert b[:2] == b"BM" and campo(28, 2) == 24 and campo(30, 4) == 0 and campo(2, 4) == len(b), nome
        tamanhos[nome] = (campo(18, 4), campo(22, 4))
        fundo = campo(10, 4)
        assert b[fundo:fundo + 3] == bytes((35, 20, 10)), nome                         # canto no azul da marca, #0A1423
    assert tamanhos == {"marca_100.bmp": (145, 26), "marca_125.bmp": (183, 32), "marca_150.bmp": (214, 39), "marca_200.bmp": (290, 52)}
    data = tempfile.mkdtemp()
    assert br.leva_marca(data, origem) == 4 and br.leva_marca(data, origem) == 0
    alvo = os.path.join(data, "MQL5", "Images", "GoldTFM", "marca_100.bmp")
    with open(alvo, "wb") as f:
        f.write(b"cortado")
    assert br.leva_marca(data, origem) == 1 and os.path.getsize(alvo) == os.path.getsize(os.path.join(origem, "marca_100.bmp"))


def test_metatrader_recebe_o_estado_verdadeiro():
    """publica_avisos: verde so com analise medida ha pouco, quem fala de verdade e so avisos de prioridade media para cima."""
    import assistente
    data = tempfile.mkdtemp()
    os.makedirs(os.path.join(data, "MQL5", "Indicators", "GoldTFM"))
    f = feed(fast=False, data_path=data)
    f.connect()
    antes = app.ASSISTENTE, app.AVISOS_MT5, dict(app.RADAR), app.LEITURA.installed
    with Sandbox(f):
        try:
            nu, now = app.ALERTS, time.time()
            nu.fonte = "mt5"
            app.AVISOS_MT5 = br.Avisos(app.pasta_mt5)
            app.ASSISTENTE = ia = assistente.Assistente(nu, app.VOZ, None, app.AVISOS_MT5, usavel=lambda: True, vigia=app.vigia_analise)
            caminho = os.path.join(br.folder(data), "avisos.txt")

            def publica():
                app.publica_avisos(time.time())
                with open(caminho, encoding="utf-8") as arq:
                    return rows(arq.read())[1:-1]
            app.LEITURA.installed = False
            app.publica_avisos(now)
            assert not os.path.exists(caminho)                                          # indicador nao instalado: nada e gravado
            app.LEITURA.installed = True
            for n, prio in enumerate(("baixa", "media", "critica")):
                nu._emite([("t", n)], "scenario", "oportunidade", "oportunidade", prio, "aviso " + prio, "texto", "fala", "15m", 4000.0, None, 1, validade=300)
            app.RADAR.update(enabled=True, last_tech=now)
            r = publica()
            assert r[0][3:5] == ["ativo", "Analisando M5, M15, H1"] and r[0][6:] == ["ok", "Ninguém: sem saída de som"], r[0]
            assert int(r[0][2]) - int(r[0][1]) == f.offset_s and [x[8] for x in r if x[0] == "E"] == ["aviso media", "aviso critica"]
            app.RADAR["last_tech"] = now - 95
            r = publica()
            assert r[0][6] == "falha" and "95 s" in r[0][4]
            app.RADAR.update(enabled=False)
            assert publica()[0][6] == "falha"
            app.RADAR.update(enabled=True, last_tech=now)
            ia.silencia(10)
            assert publica()[0][3:7] == ["silenciado", "Modo Silencioso: a análise continua", "1", "aviso"]
            ia.silencia(0)
            ia.configura({"interfaces": {"mt5": {"avisos": False}}, "sons": False, "voz": False})
            assert publica()[0][3:7] == ["pausado", "Som e voz desligados no painel", "0", "aviso"]
        finally:
            app.ASSISTENTE, app.AVISOS_MT5, _radar, app.LEITURA.installed = antes
            app.RADAR.clear()
            app.RADAR.update(antes[2])


def test_diagnostico_com_o_terminal_simulado():
    data = tempfile.mkdtemp()
    f = feed(fast=False, data_path=data, aberto_agora=True)              # o teste passa a qualquer hora, com o mercado fechado
    f.connect()
    now = time.time()
    mid = f.quote()["mid"]
    text, good = diagnostico.run(feed=f, spot_price=mid - 0.4, now=now)
    for must in ("DIAGNÓSTICO DO GOLD TFM", "Somente leitura", "ActivTrades MetaTrader 5, build 5000", "Pasta de dados: " + data,
                 "Corretora: ActivTrades Corp | servidor: ActivTrades-Demo", "Conta de demonstração",
                 "Símbolo usado pelo painel: GOLD (Gold Spot)", "Venda (bid)", "spread 0.30", "Relógio do servidor: UTC+2 h",
                 "M1 ", "M5 ", "M15", "H1 ", "H4 ", "D1 ", "ticks | spread médio", "gold-api.com", "Pasta gravável",
                 "OURO_Leitura_IA: ainda não copiado", "Botão Algo Trading desligado", ">>> Compare com a Observação do Mercado"):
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
    # o painel roda o mesmo diagnostico pela aba Sistema
    with Sandbox(f, ref=mid):
        res = app.api_diagnostic()
        assert "DIAGNÓSTICO DO GOLD TFM" in res["text"] and "gold-api.com" in res["text"]


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
