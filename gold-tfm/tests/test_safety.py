"""Garantia de somente leitura: nenhum arquivo do programa pode conter funcao de negociacao.

Unica excecao, pedida pelo usuario: o robo OURO_StopAlvo.mq5 (MetaTrader 5) coloca stop e alvo nas posicoes
abertas a mao. Ele so pode MODIFICAR stop e alvo; nunca abre, fecha, compra ou vende (conferido abaixo).

    python tests/test_safety.py
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# chamadas do pacote MetaTrader5 (Python) que enviam, alteram ou consultam ordens, posicoes e saldo
PY_FORBIDDEN = ("order_send", "order_check", "order_calc_margin", "order_calc_profit", "positions_get", "positions_total",
                "orders_get", "orders_total", "history_orders_get", "history_deals_get", "mt5.login", ".login(")
# funcoes e bibliotecas de negociacao do MQL5
MQ_FORBIDDEN = ("OrderSend", "OrderSendAsync", "OrderCheck", "OrderCalcMargin", "CTrade", "Trade.mqh", "PositionSelect",
                "PositionGet", "PositionsTotal", "OrdersTotal", "OrderSelect", "HistorySelect", "ACCOUNT_BALANCE",
                "ACCOUNT_EQUITY", "AccountInfoDouble", "#import", "WebRequest", "ShellExecute", "TerminalClose")
# o que o Gold TFM usa do pacote MetaTrader5: tudo de leitura
PY_ALLOWED = {"initialize", "shutdown", "last_error", "terminal_info", "account_info", "symbols_get", "symbol_info",
              "symbol_select", "symbol_info_tick", "copy_rates_from_pos", "copy_ticks_range"}


def sources(ext):
    out = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".venv", "__pycache__", "tests", ".git")]
        out.extend(os.path.join(base, f) for f in files if f.endswith(ext))
    return sorted(out)


def test_python_nao_tem_funcao_de_negociacao():
    files = sources(".py")
    assert len(files) >= 9
    for path in files:
        text = open(path, encoding="utf-8").read()
        for word in PY_FORBIDDEN:
            assert word not in text, "%s contem %s" % (os.path.basename(path), word)
        assert not re.search(r"password\s*=|senha\s*=", text, re.I), os.path.basename(path)


def test_chamadas_ao_metatrader5_sao_so_de_leitura():
    used = set()
    for name in ("mt5feed.py", "diagnostico.py"):
        text = open(os.path.join(ROOT, name), encoding="utf-8").read()
        used |= set(re.findall(r"\bmt5\.([a-z_0-9]+)\(", text))
    assert used and used <= PY_ALLOWED, sorted(used - PY_ALLOWED)
    # so o leitor (mt5feed) e o diagnostico falam com o pacote; o resto do programa passa por eles
    for path in sources(".py"):
        if os.path.basename(path) in ("mt5feed.py", "diagnostico.py"):
            continue
        text = open(path, encoding="utf-8").read()
        assert "import MetaTrader5" not in text and '__import__("MetaTrader5")' not in text, os.path.basename(path)


def test_arquivos_do_metatrader_nao_negociam():
    files = sources(".mq5")
    assert [os.path.basename(f) for f in files] == ["OURO_Configurar.mq5", "OURO_Marcacoes.mq5", "OURO_Medias.mq5",
                                                     "OURO_Remover_Marcacoes.mq5", "OURO_StopAlvo.mq5"]
    for path in files:
        if os.path.basename(path) == "OURO_StopAlvo.mq5":
            continue                                    # conferido em test_robo_de_stop_e_alvo_so_altera_stop_e_alvo
        raw = open(path, "rb").read()
        assert all(b < 128 for b in raw), "%s deve ser ASCII puro" % os.path.basename(path)
        text = raw.decode("ascii")
        for word in MQ_FORBIDDEN:
            assert word not in text, "%s contem %s" % (os.path.basename(path), word)
        code = re.sub(r"//[^\n]*", "", text)
        code = re.sub(r'"(?:\\.|[^"\\])*"', '""', code)
        code = re.sub(r"'(?:\\.|[^'\\])*'", "''", code)
        for a, b in ("{}", "()", "[]"):
            assert code.count(a) == code.count(b), "%s: %s e %s desbalanceados" % (os.path.basename(path), a, b)
        assert "Somente visualizacao" in text or "NAO envia ordens" in text
    marks = open(os.path.join(ROOT, "mt5", "OURO_Marcacoes.mq5"), encoding="ascii").read()
    assert "FILE_WRITE" not in marks and "FileDelete" not in marks          # o indicador so le o arquivo do painel
    medias = open(os.path.join(ROOT, "mt5", "OURO_Medias.mq5"), encoding="ascii").read()
    assert "FileOpen" not in medias and "ChartClose" not in medias
    # o script so grava o proprio relatorio, so apaga o pedido ja lido e so fecha o grafico provisorio que o configurador abriu
    script = open(os.path.join(ROOT, "mt5", "OURO_Configurar.mq5"), encoding="ascii").read()
    assert re.findall(r"FileOpen\(([A-Z_]+), FILE_WRITE", script) == ["RES_FILE"]
    assert re.findall(r"FILE_WRITE", script) == ["FILE_WRITE"] and re.findall(r"FileDelete\(([A-Z_]+)\)", script) == ["REQ_FILE"]
    lf = script.replace("\r\n", "\n")
    assert script.count("ChartClose(") == 2 and "      if(temp)\n         ChartClose(0);" in lf
    assert "   long tmp = ChartOpen(sym, TPL_PERIOD);" in lf and "   ChartClose(tmp);" in lf     # o grafico provisorio do modelo padrao
    # o modelo padrao so e trocado depois de guardada a copia do anterior (ou se ele ja estava no padrao)
    assert 'if(backup != "falhou")' in lf and lf.index("ChartSaveTemplate(tmp, TPL_BACKUP)") < lf.index('ChartSaveTemplate(tmp, "default")')
    assert "bool temp = (g_auto && g_close_self && _Symbol == g_temp_symbol && _Period == TEMP_PERIOD);" in script
    assert "ChartClose" not in marks
    # o script de remocao so tira o indicador de marcacoes e os desenhos dele: nao grava arquivo nem fecha grafico
    rem = open(os.path.join(ROOT, "mt5", "OURO_Remover_Marcacoes.mq5"), encoding="ascii").read()
    for word in ("FileOpen", "FILE_WRITE", "FileDelete", "ChartClose", "ChartSaveTemplate", "ObjectsDeleteAll"):
        assert word not in rem, "OURO_Remover_Marcacoes.mq5 contem %s" % word


def test_robo_de_stop_e_alvo_so_altera_stop_e_alvo():
    path = os.path.join(ROOT, "mt5", "OURO_StopAlvo.mq5")
    raw = open(path, "rb").read()
    assert all(b < 128 for b in raw), "OURO_StopAlvo.mq5 deve ser ASCII puro"
    text = raw.decode("ascii")
    code = re.sub(r"//[^\n]*", "", text)
    code = re.sub(r'"(?:\\.|[^"\\])*"', '""', code)
    for a, b in ("{}", "()", "[]"):
        assert code.count(a) == code.count(b), "%s e %s desbalanceados" % (a, b)
    # da biblioteca de negociacao, so a alteracao de stop e alvo e a leitura do resultado
    assert set(re.findall(r"g_trade\.(\w+)\(", code)) == {"PositionModify", "ResultRetcode", "ResultRetcodeDescription"}
    for word in ("OrderSend", "OrderSendAsync", "PositionOpen", "PositionClose", "PositionCloseBy", "OrderOpen",
                 "OrderDelete", "OrderModify", ".Buy(", ".Sell(", "BuyLimit", "SellLimit", "BuyStop", "SellStop",
                 "AccountInfoDouble", "ACCOUNT_BALANCE", "#import", "WebRequest", "ShellExecute", "TerminalClose",
                 "FileOpen", "FileDelete", "ChartClose"):
        assert word not in code, "OURO_StopAlvo.mq5 contem %s" % word
    # so mexe no que esta vazio (stop ou alvo zerado) e, por padrao, so nas posicoes abertas a mao
    assert "slAtual == 0.0" in code and "tpAtual == 0.0" in code
    for linha in ("input double DistanciaStop            = 15.0;", "input double DistanciaAlvo            = 15.0;",
                  "input bool   SoOrdensManuais          = true;", "input bool   IncluirPosicoesJaAbertas = false;"):
        assert linha in text, linha
    assert "PositionGetInteger(POSITION_MAGIC) != 0" in code
    assert "NUNCA faz" in text and "Abrir, fechar, aumentar ou inverter posicoes." in text


def test_instalador_do_mt5_so_liga_o_robo_de_stop_e_alvo():
    text = open(os.path.join(ROOT, "mt5", "instalar_mt5.ps1"), encoding="utf-8-sig").read()
    # fecha o terminal so com o pedido educado (o mesmo do botao fechar), depois de perguntar
    for word in ("Stop-Process", "taskkill", ".Kill(", "/login", "ExpertParameters", "AllowDllImport=1", "Login=",
                 "Password", "Senha="):
        assert word not in text, "instalar_mt5.ps1 contem %s" % word
    assert "CloseMainWindow()" in text and "Posso fechar o programa agora para instalar?" in text
    # a configuracao de inicio: liga o Algo Trading e poe SO o robo de stop e alvo num grafico do ouro
    assert "'[Experts]', 'AllowLiveTrading=1', 'Enabled=1'" in text
    assert "'[StartUp]', 'Expert=OURO_StopAlvo', \"Symbol=$Simbolo\", \"Period=$Periodo\"" in text
    assert len(re.findall(r"Expert=", text)) == 1 and "Script=" not in text


def test_configurador_nao_forca_o_terminal_nem_liga_robos():
    import configurar_mt5 as cfg
    text = open(os.path.join(ROOT, "configurar_mt5.py"), encoding="utf-8").read()
    for word in ('"/F"', "'/F'", "/IM", ".kill(", ".terminate(", "TerminateProcess", "os.kill", "AllowLiveTrading",
                 "[Experts]", "Expert=", "ExpertParameters", "AllowDllImport", "/login"):
        assert word not in text, "configurar_mt5.py contem %s" % word
    assert re.findall(r'\["taskkill", ([^\]]+)\]', text) == ['"/PID", str(int(pid))']        # so o pedido educado de fechar
    for sym, prof in ((None, None), ("GOLD", cfg.PROFILE), ("XAUUSD.r", None)):
        ini = cfg.ini_text(sym, prof)
        assert set(re.findall(r"^\[(\w+)\]", ini, re.M)) <= {"Charts", "StartUp"}
        assert set(re.findall(r"^(\w+)=", ini, re.M)) <= {"ProfileLast", "Script", "Symbol", "Period"}
    # so o leitor (somente leitura) fala com o terminal; o configurador nao importa o pacote
    assert "import MetaTrader5" not in text and "initialize(" not in text
    bat = open(os.path.join(ROOT, "CONFIGURAR_MT5.bat"), "rb").read()
    assert all(b < 128 for b in bat) and b"\r\n" in bat and b"taskkill" not in bat.lower()


def test_servidor_so_escuta_neste_computador():
    text = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    assert 'os.environ.get("HOST", "127.0.0.1")' in text
    assert 'self.headers.get("X-Requested-With") != "goldtfm"' in text      # acoes so a pedido da propria pagina


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
