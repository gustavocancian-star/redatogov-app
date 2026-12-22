"""Garantia de somente leitura: nenhum arquivo do programa pode conter funcao de negociacao.

Duas excecoes, pedidas pelo usuario, ambas no MetaTrader 5 (conferidas abaixo):
- o robo OURO_StopAlvo.mq5 coloca stop e alvo nas posicoes abertas a mao. Ele so pode MODIFICAR stop e alvo;
  nunca abre, fecha, compra ou vende;
- o robo OURO_Scalper8.mq5 (scalp de US$ 8) so opera no Testador de Estrategia e em conta DEMO. Em conta real,
  de torneio ou nao identificada ele nao abre nada, e nao existe parametro que libere conta real.
O painel (Python) continua so lendo: nenhuma ordem sai dele.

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
    assert [os.path.basename(f) for f in files] == ["OURO_Configurar.mq5", "OURO_Leitura_IA.mq5", "OURO_Medias.mq5",
                                                     "OURO_Remover_Marcacoes.mq5", "OURO_Scalper8.mq5",
                                                     "OURO_StopAlvo.mq5"]
    for path in files:
        if os.path.basename(path) in ("OURO_StopAlvo.mq5", "OURO_Scalper8.mq5"):
            continue                                    # conferidos nos testes dos robos, logo abaixo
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
    assert "if(!IncluirPosicoesJaAbertas && (datetime)PositionGetInteger(POSITION_TIME) < g_corte)" in code
    assert "NUNCA faz" in text and "Abrir, fechar, aumentar ou inverter posicoes." in text


def _codigo(text):
    code = re.sub(r"//[^\n]*", "", text)
    code = re.sub(r'"(?:\\.|[^"\\])*"', '""', code)
    return re.sub(r"'(?:\\.|[^'\\])*'", "''", code)


def _funcao(code, assinatura):
    """Corpo de uma funcao do .mq5 (da assinatura ate a chave que fecha)."""
    ini = code.index(assinatura)
    abre = code.index("{", ini)
    nivel, i = 0, abre
    while True:
        nivel += {"{": 1, "}": -1}.get(code[i], 0)
        if nivel == 0:
            return code[abre:i + 1]
        i += 1


def test_robo_de_scalp_so_no_testador_ou_demo():
    path = os.path.join(ROOT, "mt5", "OURO_Scalper8.mq5")
    raw = open(path, "rb").read()
    assert all(b < 128 for b in raw), "OURO_Scalper8.mq5 deve ser ASCII puro"
    text = raw.decode("ascii").replace("\r\n", "\n")
    code = _codigo(text)
    for a, b in ("{}", "()", "[]"):
        assert code.count(a) == code.count(b), "%s e %s desbalanceados" % (a, b)
    # a trava: testador ou conta DEMO identificada (conectada, com numero e moeda); nada mais libera
    trava = _funcao(code, "bool ContaPermitida()")
    assert "if(NoTestador())" in trava and "return ContaIdentificada() && modo == ACCOUNT_TRADE_MODE_DEMO;" in trava
    assert trava.count("return") == 2
    ident = " ".join(_funcao(code, "bool ContaIdentificada()").split())
    assert ident == ('{ return AccountInfoInteger(ACCOUNT_LOGIN) > 0 && TerminalInfoInteger(TERMINAL_CONNECTED) != 0 && '
                     'AccountInfoString(ACCOUNT_CURRENCY) != ""; }'), ident
    assert set(re.findall(r"AccountInfo\w+\((\w+)\)", code)) == {"ACCOUNT_LOGIN", "ACCOUNT_CURRENCY", "ACCOUNT_TRADE_MODE"}
    assert "MQLInfoInteger(MQL_TESTER) != 0 || MQLInfoInteger(MQL_OPTIMIZATION) != 0" in _funcao(code, "bool NoTestador()")
    assert "ACCOUNT_TRADE_MODE_REAL" not in code and "ACCOUNT_TRADE_MODE_CONTEST" not in code
    inputs = re.findall(r"^input\s+(\w+)\s+(\w+)", code, re.M)
    assert len(inputs) == 18
    for tipo, nome in inputs:
        assert not re.search(r"real|conta|demo|liberar|permit|senha|login|servidor", nome, re.I), nome
        assert tipo != "bool" or nome == "FiltroTendencia", nome       # nenhuma chave liga/desliga alem do filtro
    ini = _funcao(code, "int OnInit()")
    # so a conta que ja da para ver que nao e demo tira o robo do grafico; sem identificar, ele espera sem operar
    assert ini.index("if(ContaIdentificada() && !ContaPermitida())") < ini.index("return INIT_FAILED;") < ini.index("iMA(")
    tick = _funcao(code, "void OnTick()")
    assert tick.lstrip("{ \n").startswith("if(!ContaPermitida())") and "return;" in tick.split("ulong ticket")[0]
    entrar = _funcao(code, "void Entrar(const int lado)")
    assert entrar.lstrip("{ \n").startswith("if(!ContaPermitida())")   # segunda trava antes da ordem
    # da biblioteca de negociacao: comprar, vender, fechar a propria posicao e ler o resultado; mais nada
    assert set(re.findall(r"g_trade\.(\w+)\(", code)) == {"Buy", "Sell", "PositionClose", "ResultRetcode",
                                                           "ResultRetcodeDescription", "SetExpertMagicNumber",
                                                           "SetDeviationInPoints", "SetTypeFillingBySymbol"}
    assert code.count("g_trade.Buy(") == 1 and code.count("g_trade.Sell(") == 1 and code.count("g_trade.PositionClose(") == 1
    assert "g_trade.Buy(lote, _Symbol, 0.0, sl, tp," in entrar and "g_trade.Sell(lote, _Symbol, 0.0, sl, tp," in entrar
    for word in ("OrderSend", "OrderSendAsync", "PositionOpen", "PositionCloseBy", "PositionModify", "OrderOpen",
                 "OrderDelete", "OrderModify", "BuyLimit", "SellLimit", "BuyStop", "SellStop", "AccountInfoDouble",
                 "ACCOUNT_BALANCE", "ACCOUNT_EQUITY", "#import", "WebRequest", "ShellExecute", "TerminalClose",
                 "ChartClose", "ObjectCreate", "OnTimer", "EventSetTimer", "GlobalVariableSet"):
        assert word not in code, "OURO_Scalper8.mq5 contem %s" % word
    # risco: lote minimo por padrao, uma posicao por vez, lote fixo (sem martingale, grade ou aumento depois de perda)
    assert "input double Lote                = 0.0;" in text
    assert "double lote = Lote > 0 ? Lote : minimo;" in code
    assert re.findall(r"\blote\s*(?:\*=|\+=|=\s*lote\s*[*+])", code, re.I) == []
    assert "if(ticket > 0)\n      CuidarDaPosicao(ticket);" in code
    espera = "if(MinhaPosicao() > 0)\n     {\n      Mostrar();\n      return;\n     }"
    assert espera in tick and tick.index(espera) < tick.index("Entrar(lado);")   # com posicao aberta, nao entra de novo
    assert len(re.findall(r"\bEntrar\(", code)) == 2                               # a funcao e uma unica chamada
    for limite in ("input int    MaxOperacoesDia     = 10;", "input int    MaxPerdasDia        = 3;",
                   "input double SpreadMaximo        = 0.60;"):
        assert limite in text, limite
    # arquivos: so o proprio relatorio, na pasta comum; so apaga o do testador ao comecar um teste novo
    assert re.findall(r"FileOpen\(([^,]+), ([^)]+)\)", code) == [
        ("arquivo", "FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ"),
        ("arquivo", "FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ | FILE_SHARE_WRITE")]
    assert code.count("string arquivo = NomeDoRelatorio();") == 2 and len(re.findall(r"\barquivo\s*=[^=]", code)) == 2
    assert re.findall(r"FileDelete\((\w+)\(\), (\w+)\)", code) == [("NomeDoRelatorio", "FILE_COMMON")] and code.count("FileDelete(") == 1
    rel = _funcao(code, "void AbrirRelatorio()")
    assert rel.index("if(NoTestador() && MQLInfoInteger(MQL_OPTIMIZATION) == 0)") < rel.index("FileDelete(")
    nome = _funcao(text, "string NomeDoRelatorio()")
    assert nome.index("if(NoTestador())") < nome.index('return "OURO_Scalper8_testador.csv";') < nome.index('return "OURO_Scalper8_demo_" +')
    assert "SO FUNCIONA NO TESTADOR DE ESTRATEGIA E EM CONTA DEMO" in text and "NAO APROVADO" in text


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
    # o robo de scalp so e copiado e compilado: nunca vai para um grafico pelo instalador
    assert "'OURO_Scalper8.mq5' = 'Experts'" in text and "Expert=OURO_Scalper8" not in text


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
