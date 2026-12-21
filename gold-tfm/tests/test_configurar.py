"""Testes do configurador do MetaTrader 5 (configurar_mt5.py) com um Windows e um terminal de mentira.

    python tests/test_configurar.py

O "computador" simulado tem pastas de verdade (em uma pasta temporaria), uma lista de processos, um
relogio proprio e um terminal que se comporta como a documentacao descreve: so roda o script quando
aberto com /config, fecha quando a janela recebe o pedido e grava o perfil ao fechar. O "script" e um
modelo em Python do OURO_Configurar.mq5, e as chaves que ele grava sao lidas do proprio arquivo .mq5,
para os dois lados nunca divergirem.
"""
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "fake_mt5"))

import MetaTrader5 as fake  # noqa: E402  (o falso, nao o pacote real)
import configurar_mt5 as cfg  # noqa: E402
import mt5bridge  # noqa: E402
from mt5feed import Mt5Feed  # noqa: E402

SCRIPT_SRC = open(os.path.join(ROOT, "mt5", "OURO_Configurar.mq5"), encoding="ascii").read()
RESULT_KEYS = re.findall(r't \+= "([a-z_]+);"', SCRIPT_SRC)          # chaves gravadas por WriteResult, na ordem


class FakePC(object):
    """Windows + MetaTrader 5 de mentira. Tudo o que o configurador faz fica anotado em self.events."""

    def __init__(self, answers=("s",), package=True, running=True, paths_known=True, obey_close=True,
                 manual_close_after=None, script="ok", script_delay=12, compile_fail=None, editor=True,
                 portable=False, fake_state=None, gold_chart=True, extra_terminal=False, short_names=False):
        self.base = tempfile.mkdtemp()
        self.root = os.path.join(self.base, "GoldTFM")
        shutil.copytree(os.path.join(ROOT, "mt5"), os.path.join(self.root, "mt5"))
        self.install = os.path.join(self.base, "Program Files", "ActivTrades MetaTrader 5")     # com espaco, como no Windows
        self.appdata = os.path.join(self.base, "Roaming")
        self.data = self.install if portable else os.path.join(self.appdata, "MetaQuotes", "Terminal", "ABC123")
        self.exe = os.path.join(self.install, cfg.EXE)
        self.progdata = os.path.join(self.base, "ProgramData")
        for d in (self.install, self.progdata, os.path.join(self.data, "MQL5"), os.path.join(self.data, "config"),
                  os.path.join(self.data, "MQL5", "Profiles", "Charts", "Default")):
            os.makedirs(d, exist_ok=True)
        open(self.exe, "w").close()
        if editor:
            open(os.path.join(self.install, "MetaEditor64.exe"), "w").close()
        if not portable:
            with open(os.path.join(self.data, "origin.txt"), "w", encoding="utf-16") as f:
                f.write(self.install)
        with open(os.path.join(self.data, "config", "common.ini"), "w", encoding="utf-16") as f:
            f.write("[Common]\nLogin=12345678\n[Charts]\nProfileLast=Default\nMaxBars=100000\n")
        charts = ["EURUSD", "GOLD"] if gold_chart else ["EURUSD", "USDJPY"]
        for n, sym in enumerate(charts, 1):
            with open(os.path.join(self.data, "MQL5", "Profiles", "Charts", "Default", "chart%02d.chr" % n), "w",
                      encoding="utf-16") as f:
                f.write("<chart>\nid=1337\nsymbol=%s\ndescription=x\nperiod_type=1\nperiod_size=1\n</chart>\n" % sym)
        self.environ = {"APPDATA": self.appdata, "ProgramData": self.progdata}
        self.clock = 1700000000.0
        self.answers = list(answers)
        self.package, self.paths_known, self.obey_close = package, paths_known, obey_close
        self.short_names = short_names                    # o Windows mostra o caminho do processo escrito de outro jeito
        self.manual_close_after = manual_close_after
        self.script, self.script_delay, self.compile_fail = script, script_delay, compile_fail
        self.fake_state = dict(fake_state or {})
        self.events, self.said, self.prompts, self.launches, self.timers = [], [], [], [], []
        self.procs, self.sessions, self.pid = [], {}, 4000
        self.marks = "arquivo"
        self.feed_hint = None
        if running:
            self.start_session({"profile": "Default"})
        if extra_terminal:                                # outro MetaTrader 5 aberto, de outra corretora
            self.procs.append((999, os.path.join(self.base, "Outro MT5", cfg.EXE)))

    # ---- o que o configurador enxerga
    def say(self, text=""):
        self.said.append(text)

    def ask(self, prompt):
        self.prompts.append(prompt)
        self.events.append(("ask",))
        return self.answers.pop(0) if self.answers else ""

    def now(self):
        return self.clock

    def sleep(self, seconds):
        self.clock += seconds
        for when, fn in [t for t in self.timers if t[0] <= self.clock]:
            self.timers.remove((when, fn))
            fn()

    def processes(self):
        def shown(path):
            if not self.paths_known:
                return None
            return path.replace("Program Files", "PROGRA~1").upper() if self.short_names else path
        return [(pid, shown(path)) for pid, path in self.procs]

    def request_close(self, pid):
        self.events.append(("close", pid))
        if self.obey_close:
            self.timers.append((self.clock + 2, lambda: self.end_session(pid)))
        elif self.manual_close_after is not None:        # o usuario fecha a janela um tempo depois
            self.timers.append((self.clock + self.manual_close_after, lambda: self.end_session(pid)))
        return True

    def launch(self, cmdline, cwd):
        self.events.append(("launch", cmdline))
        self.launches.append(cmdline)
        assert cmdline.startswith('"%s"' % self.exe) and cwd == self.install
        assert not any(path == self.exe for _pid, path in self.procs), "abriu o terminal com ele ainda aberto"
        session = {"profile": "Default"}
        m = re.search(r' /profile:("[^"]+"|\S+)', cmdline)
        if m:
            session["profile"] = m.group(1).strip('"')
        m = re.search(r' /config:("[^"]+"|\S+)', cmdline)
        if m:
            path = m.group(1).strip('"')
            assert os.path.isfile(path), "o arquivo de configuracao nao existia na hora de abrir o terminal"
            raw = open(path, "rb").read()
            assert all(b < 128 for b in raw) and b"\r\n" in raw                    # texto simples, fim de linha do Windows
            text = raw.decode("ascii")
            assert "password" not in text.lower() and "login" not in text.lower() and "[experts]" not in text.lower()
            session["ini"] = text
            session["profile"] = cfg.ini_value(text, "Charts", "ProfileLast") or "Default"
            session["config_path"] = path
            if self.script != "never":
                self.timers.append((self.clock + self.script_delay, lambda: self.run_script(session)))
        session["portable"] = " /portable" in cmdline
        self.start_session(session)

    def feed(self, exe=None):
        self.feed_hint = exe
        if not self.package:
            return None
        fake.reset(path=self.install, data_path=self.data, **self.fake_state)
        f = Mt5Feed({}, module=fake, offset_file=os.path.join(self.base, "off.json"))
        f.sleep = lambda s: None
        f.is_running = lambda: bool(self.procs)
        real_close = f.close

        def close(*a, **k):
            self.events.append(("feed_close",))
            return real_close(*a, **k)

        f.close = close
        return f

    def compile_run(self):
        def run(cmd, **kw):
            m = re.fullmatch(r'"([^"]+)" /compile:"([^"]+)" /log', cmd)          # formato da documentacao do MetaEditor
            assert m and m.group(1).endswith("MetaEditor64.exe"), cmd
            src = m.group(2)
            name = os.path.basename(src)
            self.events.append(("compile", name))
            with open(src[:-4] + ".log", "w", encoding="utf-16") as f:
                if name == self.compile_fail:
                    f.write("%s(41,7) : error 165: 'Abc' - undeclared identifier\nResult: 1 errors, 0 warnings\n" % name)
                    return
                f.write("%s : information: compiling\nResult: 0 errors, 0 warnings, 310 msec elapsed\n" % name)
            open(src[:-4] + ".ex5", "w").close()
        return run

    def enable_marks(self):
        self.events.append(("marks",))
        return self.marks

    # ---- o terminal de mentira
    def start_session(self, session):
        self.pid += 1
        session.update(pid=self.pid, charts=session.get("charts", []))
        self.sessions[self.pid] = session
        self.procs.append((self.pid, self.exe))

    def end_session(self, pid):
        """O terminal fecha direito: grava no perfil os graficos abertos (menos o provisorio)."""
        session = self.sessions.pop(pid, None)
        self.procs = [p for p in self.procs if p[0] != pid]
        if session and session["charts"]:
            folder = os.path.join(self.data, "MQL5", "Profiles", "Charts", session["profile"])
            os.makedirs(folder, exist_ok=True)
            for n, name in enumerate(session["charts"], 1):
                with open(os.path.join(folder, "chart%02d.chr" % n), "w", encoding="utf-16") as f:
                    f.write("<chart>\nsymbol=GOLD\nperiod=%s\n</chart>\n" % name)

    def run_script(self, session):
        """Modelo em Python do OURO_Configurar.mq5 (leitura do pedido, graficos, resultado)."""
        files = os.path.join(self.data, "MQL5", "Files", "GoldTFM")
        ini = session["ini"]
        chart_symbol = cfg.ini_value(ini, "StartUp", "Symbol")
        assert cfg.ini_value(ini, "StartUp", "Script") == "GoldTFM\\OURO_Configurar"
        for kind, name in (("Scripts", "OURO_Configurar"), ("Indicators", "OURO_Medias"), ("Indicators", "OURO_Marcacoes")):
            assert os.path.isfile(os.path.join(self.data, "MQL5", kind, "GoldTFM", name + ".ex5")), name
        if not chart_symbol and not os.listdir(os.path.join(self.data, "MQL5", "Profiles", "Charts", session["profile"])):
            return                                         # sem Symbol e perfil vazio: o terminal nao roda o script
        req = {}
        path = os.path.join(files, "pedido.txt")
        if os.path.isfile(path):
            raw = open(path, "rb").read()
            assert b"\r\n" in raw and all(b < 128 for b in raw)
            for row in raw.decode("ascii").split("\r\n"):
                parts = row.split(";")
                if len(parts) >= 2:
                    req[parts[0]] = parts[1]
            os.remove(path)
        auto = bool(req.get("token")) and abs(self.clock - int(req.get("utc", "0"))) <= 900
        symbol = (req.get("simbolo") if auto else "") or chart_symbol or "GOLD"
        temp = (auto and req.get("fechar") == "1" and chart_symbol == req.get("provisorio")
                and cfg.ini_value(ini, "StartUp", "Period") == "M2")
        session["marks"] = req.get("marcacoes")
        session["temp_closed"] = temp
        vals = {"token": req.get("token", "") if auto else "", "utc": "%d" % self.clock, "ok": "1", "nota": "",
                "automatico": "1" if auto else "0", "simbolo": symbol, "graficos": "M5,M1,M15,H1,H4", "falhas": "",
                "novos": "5", "medias": "5", "marcacoes": "5" if req.get("marcacoes") == "1" else "0", "rsi_atr": "1",
                "modelo_analise": "1", "modelo_limpo": "1",
                "outros_graficos": "0" if session["profile"] != "Default" else "2", "modelo_padrao": "1",
                "copia_padrao": "nova", "build": "5000"}
        if self.script == "partial":
            vals.update(ok="0", graficos="M5,M1,M15,H1", falhas="H4", novos="4", medias="4", marcacoes="4")
        if self.script == "nogold":
            vals.update(ok="0", nota="nao encontrei o ouro (XAUUSD ou GOLD) na lista de simbolos da corretora", simbolo="",
                        graficos="", novos="0", medias="0", marcacoes="0", rsi_atr="0", modelo_analise="0", modelo_limpo="0",
                        modelo_padrao="0", copia_padrao="")
        if vals["graficos"]:
            session["charts"] = vals["graficos"].split(",")
        os.makedirs(files, exist_ok=True)
        assert set(vals) == set(RESULT_KEYS), set(vals) ^ set(RESULT_KEYS)
        with open(os.path.join(files, "configuracao.txt"), "wb") as f:
            f.write(("#GoldTFM-resultado;1\r\n" + "".join("%s;%s\r\n" % (k, vals[k]) for k in RESULT_KEYS) + "#END\r\n").encode("ascii"))

    # ---- ajudas para os testes
    def text(self):
        return "\n".join(self.said)

    def kinds(self):
        return [e[0] for e in self.events]

    def profile_dir(self):
        return os.path.join(self.data, "MQL5", "Profiles", "Charts", cfg.PROFILE)


def go(pc):
    return cfg.run(pc, root=pc.root, environ=pc.environ)


def test_caminho_feliz_monta_os_graficos_no_perfil_novo():
    pc = FakePC()
    assert go(pc) == 0
    out = pc.text()
    # ordem: so depois de compilar pergunta; so depois do sim solta a ligacao... e pede para fechar
    kinds = pc.kinds()
    assert kinds == ["feed_close", "compile", "compile", "compile", "ask", "close", "launch", "close", "launch", "marks"], kinds
    assert [e[1] for e in pc.events if e[0] == "compile"] == ["OURO_Medias.mq5", "OURO_Marcacoes.mq5", "OURO_Configurar.mq5"]
    # 1a abertura: com o arquivo de configuracao, numa pasta sem espacos; 2a: normal, ja no perfil novo
    first, second = pc.launches
    ini = os.path.join(pc.progdata, "GoldTFM", cfg.INI)
    assert first == '"%s" /config:%s' % (pc.exe, ini) and " " not in ini
    assert second == '"%s" /profile:"%s"' % (pc.exe, cfg.PROFILE)
    # o terminal recebeu exatamente isto (e nada de conta, chave ou robos)
    done = [s for s in pc.sessions.values()]
    assert len(done) == 1 and done[0]["profile"] == cfg.PROFILE and "ini" not in done[0]
    # limpeza: arquivo de configuracao, pedido e pasta temporaria somem
    assert not os.path.exists(ini) and not os.path.exists(os.path.dirname(ini))
    assert not os.path.exists(os.path.join(pc.data, "MQL5", "Files", "GoldTFM", "pedido.txt"))
    # perfil gravado pelo terminal ao fechar, com os cinco graficos; o perfil antigo fica intacto
    assert len(cfg.chart_files(pc.profile_dir())) == 5
    assert len(cfg.chart_files(os.path.join(pc.data, "MQL5", "Profiles", "Charts", "Default"))) == 2
    for must in ("[1/5]", "[2/5]", "[3/5]", "[4/5]", "[5/5]", "ActivTrades MetaTrader 5", "conta demo", "Ouro na corretora: GOLD (Gold Spot)",
                 "3 arquivos copiados", "OURO_Configurar.mq5 compilado (0 erros, 0 avisos)", "informado pelo próprio terminal",
                 "Gráficos do ouro (GOLD): M5, M1, M15, H1, H4", "Médias de 20, 50 e 200 em 5 de 5 gráficos", "RSI 14 e ATR 14 no M5",
                 "Modelos salvos: OURO-ANALISE e OURO-LIMPO", 'Perfil "OURO - MONITORAMENTO E ANALISE" gravado com 5 gráficos',
                 "Cores: fundo branco, candles azuis nas altas e pretos nas baixas",
                 "Gráficos novos também abrem nesse padrão (modelo padrão do MetaTrader 5 atualizado; o anterior ficou guardado como default-original)",
                 'continuam no perfil "Default"', "Envio de marcações ligado", "Aperte Alt+R", "FALTA SÓ ISTO"):
        assert must in out, must
    assert "[X]" not in out and "NÃO" not in out.replace("NÃO faz", "")
    # relatorio salvo na pasta do Gold TFM, com o que o script gravou
    rep = open(os.path.join(pc.root, cfg.REPORT), encoding="utf-8").read()
    assert "Gráficos do ouro (GOLD)" in rep and "resultado gravado pelo script" in rep and "modelo_analise;1" in rep
    # nada de negociacao nem de conta: o terminal de mentira derruba o teste se alguma dessas for chamada
    assert not any(c[0] in ("order_send", "order_check", "positions_get", "orders_get", "login") for c in fake.STATE["calls"])
    assert "12345678" not in out and "10000" not in out                              # numero e saldo da conta nao aparecem


def test_o_pedido_e_o_arquivo_de_configuracao_que_o_terminal_recebe():
    pc = FakePC()
    seen = {}
    real = pc.launch

    def spy(cmdline, cwd):
        if "/config:" in cmdline:
            seen["ini"] = open(os.path.join(pc.progdata, "GoldTFM", cfg.INI), "rb").read().decode("ascii")
            seen["req"] = open(os.path.join(pc.data, "MQL5", "Files", "GoldTFM", "pedido.txt"), "rb").read().decode("ascii")
            seen["clock"] = pc.clock
            seen["profile_ready"] = os.path.isdir(pc.profile_dir())
        return real(cmdline, cwd)

    pc.launch = spy
    assert go(pc) == 0
    assert seen["ini"] == ("[Charts]\r\nProfileLast=OURO - MONITORAMENTO E ANALISE\r\n[StartUp]\r\n"
                           "Script=GoldTFM\\OURO_Configurar\r\nSymbol=GOLD\r\nPeriod=M2\r\n")
    rows = seen["req"].split("\r\n")
    assert rows[0] == "#GoldTFM-pedido;1" and rows[1].startswith("token;") and len(rows[1]) > 15
    assert rows[2] == "utc;%d" % seen["clock"] and rows[3:] == ["simbolo;GOLD", "provisorio;GOLD", "fechar;1", "marcacoes;1", ""]
    assert seen["profile_ready"]                                                    # perfil criado antes de o terminal abrir


def test_sem_autorizacao_nada_e_fechado():
    for answer in ("n", "", "talvez"):
        pc = FakePC(answers=(answer,))
        assert go(pc) == 1
        assert "close" not in pc.kinds() and "launch" not in pc.kinds() and len(pc.procs) == 1
        assert "não fechei nada" in pc.text() and "dê dois cliques em OURO_Configurar" in pc.text()
        assert not os.path.exists(pc.profile_dir())
        # os arquivos ficaram prontos para o caminho manual
        assert os.path.isfile(os.path.join(pc.data, "MQL5", "Scripts", "GoldTFM", "OURO_Configurar.ex5"))
    assert "Posso fechar e reabrir o MetaTrader 5 agora?" in pc.prompts[0]


def test_metatrader_fechado_ou_sem_conta():
    pc = FakePC(running=False)
    assert go(pc) == 1 and "O MetaTrader 5 não está aberto" in pc.text() and pc.events == []
    # aberto, mas sem conta logada: usa as pastas do Windows e o ouro dos graficos salvos
    pc = FakePC(fake_state={"logged": False})
    assert go(pc) == 0
    out = pc.text()
    assert "sem conta logada" in out and "Vou procurar nas pastas do Windows" in out
    assert "Ouro na corretora (lido dos seus gráficos salvos): GOLD" in out and "achado nas pastas do Windows" in out
    assert out.count("Ouro na corretora") == 1


def test_erro_de_compilacao_para_antes_de_mexer_no_terminal():
    pc = FakePC(compile_fail="OURO_Marcacoes.mq5")
    assert go(pc) == 1
    out = pc.text()
    assert "OURO_Marcacoes.mq5 NÃO compilou" in out and "error 165" in out and "Parei aqui" in out
    assert "ask" not in pc.kinds() and "close" not in pc.kinds() and "launch" not in pc.kinds()
    rep = open(os.path.join(pc.root, cfg.REPORT), encoding="utf-8").read()
    assert "registro do MetaEditor: OURO_Marcacoes.mq5" in rep and "undeclared identifier" in rep
    # sem MetaEditor: explica como compilar a mao
    pc = FakePC(editor=False)
    assert go(pc) == 1 and "Não encontrei o MetaEditor" in pc.text() and "tecle F7" in pc.text()
    assert "ask" not in pc.kinds() and "launch" not in pc.kinds()


def test_script_que_nao_responde_devolve_o_terminal_ao_normal():
    pc = FakePC(script="never")
    assert go(pc) == 1
    out = pc.text()
    assert "o script não avisou que terminou" in out and "dê dois cliques em OURO_Configurar" in out
    assert pc.kinds() == ["feed_close", "compile", "compile", "compile", "ask", "close", "launch", "close", "launch"]
    assert pc.launches[1] == '"%s"' % pc.exe                                         # reabre do jeito normal, no perfil de antes
    assert not os.path.exists(pc.profile_dir())                                      # o perfil vazio que eu criei some
    assert len(pc.procs) == 1 and "ini" not in list(pc.sessions.values())[0]
    assert not os.path.exists(os.path.join(pc.progdata, "GoldTFM"))
    assert "o MetaTrader 5 está abrindo e montando os gráficos (140 s)" in out      # avisa enquanto espera


def test_terminal_que_demora_ou_nao_fecha():
    # ignora o pedido, mas o usuario fecha a janela 90 s depois: segue normalmente
    pc = FakePC(obey_close=False, manual_close_after=90)
    assert go(pc) == 0
    assert "não fechou sozinho" in pc.text() and "clique no X" in pc.text()
    # nunca fecha: nada e aberto, o perfil criado some e fica a instrucao manual
    pc = FakePC(obey_close=False)
    assert go(pc) == 1
    assert "launch" not in pc.kinds() and "continua aberto, então não rodei o script" in pc.text()
    assert not os.path.exists(pc.profile_dir()) and len(pc.procs) == 1
    assert not os.path.exists(os.path.join(pc.data, "MQL5", "Files", "GoldTFM", "pedido.txt"))


def test_resultado_parcial_ou_sem_ouro():
    pc = FakePC(script="partial")
    assert go(pc) == 1
    out = pc.text()
    assert "Gráficos do ouro (GOLD): M5, M1, M15, H1 (M5" in out and "Não consegui abrir: H4" in out and "marks" not in pc.kinds()
    assert "Alguma parte não entrou" in out and "não montou os gráficos" not in out
    pc = FakePC(script="nogold")
    assert go(pc) == 1
    assert "nao encontrei o ouro" in pc.text() and "marks" not in pc.kinds()
    assert pc.launches[1] == '"%s"' % pc.exe and not os.path.exists(pc.profile_dir())


def test_sem_o_pacote_usa_as_pastas_e_pergunta_o_que_faltar():
    # ouro lido dos graficos salvos
    pc = FakePC(package=False)
    assert go(pc) == 0 and "pacote MetaTrader5 não instalado" in pc.text()
    assert len(cfg.chart_files(pc.profile_dir())) == 5
    # sem grafico do ouro salvo: pergunta o nome; resposta valida segue igual
    pc = FakePC(package=False, gold_chart=False, answers=("XAUUSD.r", "s"))
    assert go(pc) == 0
    assert "Digite-o como aparece na Observação do Mercado" in pc.prompts[0]
    assert "Symbol=XAUUSD.r" not in pc.text() and len(cfg.chart_files(pc.profile_dir())) == 5
    # resposta vazia: roda no perfil atual, sem grafico provisorio nem perfil novo
    pc = FakePC(package=False, gold_chart=False, answers=("", "s"))
    seen = {}
    real = pc.launch

    def spy(cmdline, cwd):
        if "/config:" in cmdline:
            seen["ini"] = open(os.path.join(pc.progdata, "GoldTFM", cfg.INI), "rb").read().decode("ascii")
            seen["req"] = open(os.path.join(pc.data, "MQL5", "Files", "GoldTFM", "pedido.txt"), "rb").read().decode("ascii")
        return real(cmdline, cwd)

    pc.launch = spy
    assert go(pc) == 0
    assert seen["ini"] == "[StartUp]\r\nScript=GoldTFM\\OURO_Configurar\r\n" and "fechar;0" in seen["req"] and "simbolo;\r\n" in seen["req"]
    assert not os.path.exists(pc.profile_dir()) and pc.launches[1] == '"%s"' % pc.exe
    out = pc.text()
    assert "Não sei o nome do ouro" in out and "Salvar como" in out and "Há 2 outros gráficos abertos" in out
    # sem o pacote e sem saber a pasta dos processos (tasklist): um terminal so, e ele mesmo
    pc = FakePC(package=False, paths_known=False)
    assert go(pc) == 0
    # dois terminais abertos sem dar para saber qual (sem as pastas dos processos): o usuario fecha o certo
    pc = FakePC(package=False, paths_known=False, extra_terminal=True, answers=("s",))
    pc.timers.append((pc.clock + 30, lambda: pc.end_session(4001)))
    go(pc)
    assert "não consegui saber qual é o do ouro" in pc.text() and "close" not in pc.kinds() and len(pc.launches) == 1
    assert (999, os.path.join(pc.base, "Outro MT5", cfg.EXE)) in pc.procs


def test_outro_terminal_aberto_nao_e_tocado():
    other = None
    for kw in ({}, {"short_names": True}, {"package": False}):
        pc = FakePC(extra_terminal=True, answers=("1", "s"), **kw)
        other = (999, os.path.join(pc.base, "Outro MT5", cfg.EXE))
        assert go(pc) == 0, kw
        assert "Há mais de um MetaTrader 5 aberto:" in pc.text() and "Digite o número" in pc.prompts[0]
        assert other in pc.procs and all(e[1] != 999 for e in pc.events if e[0] == "close")
        assert pc.kinds().count("close") == 2 and len(cfg.chart_files(pc.profile_dir())) == 5
        if kw.get("package", True):
            assert cfg.same_path(pc.feed_hint.replace("PROGRA~1", "Program Files"), pc.exe)   # o pacote fala com o escolhido
    # sem escolher (ou escolhendo um numero que nao existe), nada e tocado
    for answer in ("", "3", "x"):
        pc = FakePC(extra_terminal=True, answers=(answer, "s"))
        assert go(pc) == 1 and pc.kinds() == ["ask"] and "não mexi em nada" in pc.text() and len(pc.procs) == 2


def test_caminho_do_processo_escrito_de_outro_jeito():
    # um so terminal aberto: e ele, mesmo que o Windows escreva o caminho diferente do que o terminal informa
    for package in (True, False):
        pc = FakePC(short_names=True, package=package)
        assert go(pc) == 0
        assert pc.kinds().count("close") == 2 and len(pc.launches) == 2 and len(cfg.chart_files(pc.profile_dir())) == 5
    assert FakePC(short_names=True).feed_hint is None
    pc = FakePC(short_names=True)
    go(pc)
    assert "PROGRA~1" in pc.feed_hint                                                # o pacote e apontado para o terminal aberto
    # com outro MetaTrader 5 aberto ao mesmo tempo e sem o pacote, na duvida nada e fechado: pede para deixar so o do ouro
    pc = FakePC(short_names=True, extra_terminal=True, package=False, answers=("1", "s"))
    assert go(pc) == 1 and pc.kinds() == ["ask"]
    assert "não consegui saber qual é o do ouro" in pc.text() and "deixe só o do ouro aberto" in pc.text() and len(pc.procs) == 2
    assert not os.path.exists(os.path.join(pc.data, "MQL5", "Scripts"))              # nada foi copiado nem alterado


def test_modo_portatil_e_segunda_execucao():
    pc = FakePC(portable=True)
    assert go(pc) == 0
    assert all(" /portable" in c for c in pc.launches) and "modo portátil" in pc.text()
    # rodar de novo: o perfil ja existe, os graficos sao reaproveitados, nada se perde
    pc = FakePC()
    assert go(pc) == 0
    pc.answers = ["s"]
    pc.script = "never"
    assert go(pc) == 1
    assert len(cfg.chart_files(pc.profile_dir())) == 5                               # perfil de antes continua la
    assert pc.launches[-1] == '"%s" /profile:"%s"' % (pc.exe, cfg.PROFILE)


def test_avisos_de_conta_real_e_algo_trading():
    pc = FakePC(fake_state={"demo": False, "trade_allowed": True})
    assert go(pc) == 0
    out = pc.text()
    assert "Conta REAL" in out and "Algo Trading está LIGADO" in out and "não mexo nele" in out


def test_funcoes_de_apoio():
    assert cfg.parse_ps_list("4321|C:\\Program Files\\MT5\\terminal64.exe\r\n77|\r\nlixo\r\n") == \
        [(4321, "C:\\Program Files\\MT5\\terminal64.exe"), (77, None)]
    assert cfg.parse_tasklist('"terminal64.exe","4321","Console","1","250.000 K"\r\n"notepad.exe","9","Console","1","1 K"\r\n') == [(4321, None)]
    assert cfg.parse_tasklist("INFO: No tasks are running which match the specified criteria.\r\n") == []
    assert cfg.same_path("C:\\Program Files\\MT5\\", "c:/program files/mt5") and not cfg.same_path("", "") and not cfg.same_path("a", "b")
    assert cfg.guess_gold(["EURUSD", "XAUEUR", "GOLDMINERS_ETF", "XAGUSD", "GOLD.c", "XAUUSD.m", "GOLD"]) == "GOLD"
    assert cfg.guess_gold(["XAUUSD.m", "XAUUSD"]) == "XAUUSD" and cfg.guess_gold(["EURUSD", "XAUEUR"]) is None
    assert cfg.valid_symbol("XAUUSD.r") and cfg.valid_symbol("GOLD#") and not cfg.valid_symbol("XAU USD") and not cfg.valid_symbol("a;b") and not cfg.valid_symbol("")
    # linha de comando: aspas so onde ha espaco, como nos exemplos da MetaQuotes
    exe = "C:\\Program Files\\MetaTrader 5\\terminal64.exe"
    assert cfg.command_line(exe) == '"%s"' % exe
    assert cfg.command_line(exe, config="C:\\ProgramData\\GoldTFM\\x.ini") == '"%s" /config:C:\\ProgramData\\GoldTFM\\x.ini' % exe
    assert cfg.command_line(exe, config="C:\\Users\\Jo Silva\\x.ini", profile=cfg.PROFILE, portable=True) == \
        '"%s" /portable /config:"C:\\Users\\Jo Silva\\x.ini" /profile:"OURO - MONITORAMENTO E ANALISE"' % exe
    assert cfg.ini_text(None) == "[StartUp]\r\nScript=GoldTFM\\OURO_Configurar\r\n"
    assert cfg.ini_value("[A]\nx=1\n[Charts]\n ProfileLast = Euro \n", "charts", "profilelast") == "Euro"
    assert cfg.ini_value("[A]\nx=1\n", "Charts", "ProfileLast") is None
    assert cfg.decode("ação".encode("utf-16")) == "ação" and cfg.decode(b"\xef\xbb\xbfok") == "ok" and cfg.decode("ação".encode("utf-8")) == "ação"
    assert cfg.is_plain("C:\\ProgramData") and not cfg.is_plain("C:\\Program Files") and not cfg.is_plain("C:\\Users\\João") and not cfg.is_plain("")
    # resultado: so vale completo e desta execucao
    data = tempfile.mkdtemp()
    folder = os.path.join(data, "MQL5", "Files", "GoldTFM")
    os.makedirs(folder)
    assert cfg.read_result(data) is None
    path = os.path.join(folder, "configuracao.txt")
    open(path, "wb").write(b"#GoldTFM-resultado;1\r\ntoken;abc\r\nok;1\r\n")
    assert cfg.read_result(data) is None                                             # pela metade
    open(path, "wb").write(b"#GoldTFM-resultado;1\r\ntoken;abc\r\nok;1\r\nnota;\r\n#END\r\n")
    assert cfg.read_result(data, "abc") == {"token": "abc", "ok": "1", "nota": ""} and cfg.read_result(data, "outro") is None
    # pasta para o arquivo de configuracao: sem espaco; se nao houver, a do proprio terminal
    base = tempfile.mkdtemp()
    plain = os.path.join(base, "ProgramData")
    spaced = os.path.join(base, "Com Espaco")
    os.makedirs(plain)
    os.makedirs(spaced)
    assert cfg.plain_dir({"ProgramData": plain}, "reserva") == os.path.join(plain, "GoldTFM")
    assert cfg.plain_dir({"ProgramData": spaced, "PUBLIC": os.path.join(base, "nao_existe")}, "reserva") == "reserva"
    # terminais instalados e perfil em uso
    pc = FakePC()
    assert cfg.installed_terminals(pc.appdata) == [(pc.install, pc.data)] and cfg.installed_terminals(os.path.join(pc.base, "x")) == []
    assert cfg.last_profile(pc.data) == "Default" and cfg.last_profile(pc.base) is None
    assert sorted(cfg.chart_symbols(pc.data)) == ["EURUSD", "GOLD"] and cfg.chart_files(os.path.join(pc.base, "x")) == []


def test_script_e_configurador_falam_a_mesma_lingua():
    """Nomes e formatos que precisam bater entre o .mq5 e o Python (nao ha como compilar o .mq5 aqui)."""
    marks = open(os.path.join(ROOT, "mt5", "OURO_Marcacoes.mq5"), encoding="ascii").read()
    medias = open(os.path.join(ROOT, "mt5", "OURO_Medias.mq5"), encoding="ascii").read()
    assert '#define REQ_FILE    "GoldTFM\\\\pedido.txt"' in SCRIPT_SRC and cfg.REQUEST == "pedido.txt"
    assert '#define RES_FILE    "GoldTFM\\\\configuracao.txt"' in SCRIPT_SRC and cfg.RESULT == "configuracao.txt"
    assert "#define TEMP_PERIOD PERIOD_M2" in SCRIPT_SRC and cfg.TEMP_PERIOD == "M2"
    assert "script_show_inputs" not in SCRIPT_SRC                                    # sem janela de pergunta: roda sozinho
    assert "input bool   InpMarks  = false;" in SCRIPT_SRC                              # marcacoes so quando pedidas
    assert "marcacoes;1" in cfg.request_text("t", "GOLD", True, 1) and "marcacoes;0" in cfg.request_text("t", "GOLD", True, 1, marks=False)
    ps = open(os.path.join(ROOT, "mt5", "configurar_graficos.ps1"), encoding="utf-8-sig").read()
    assert "'marcacoes;0'" in ps and "('provisorio;' + $grafico)" in ps                  # o configurador so de graficos
    for key in ("token", "utc", "simbolo", "provisorio", "fechar", "marcacoes"):    # o que o pedido leva, o script le
        assert 'f[0] == "%s"' % key in SCRIPT_SRC and key + ";" in cfg.request_text("t", "GOLD", True, 1)
    for key in ("token", "ok", "nota", "simbolo", "graficos", "falhas", "novos", "medias", "marcacoes", "rsi_atr",
                "modelo_analise", "modelo_limpo", "outros_graficos"):                 # o que o configurador le, o script grava
        assert key in RESULT_KEYS, key
    assert '"#GoldTFM-resultado;1\\r\\n"' in SCRIPT_SRC and 't += "#END\\r\\n";' in SCRIPT_SRC
    assert 'string names[5] = {"M5", "M1", "M15", "H1", "H4"};' in SCRIPT_SRC and cfg.TFS == ("M5", "M1", "M15", "H1", "H4")
    assert cfg.PROFILE in SCRIPT_SRC and '"OURO-ANALISE"' in SCRIPT_SRC and '"OURO-LIMPO"' in SCRIPT_SRC
    # o script procura os indicadores onde o instalador os coloca, pelos nomes que eles mesmos se dao
    assert cfg.SCRIPT == "GoldTFM\\OURO_Configurar" and mt5bridge.TARGETS["OURO_Configurar.mq5"] == "Scripts"
    for name, short, src in (("OURO_Medias", "OURO Medias", medias), ("OURO_Marcacoes", "OURO Marcacoes", marks)):
        assert mt5bridge.TARGETS[name + ".mq5"] == "Indicators" and '"GoldTFM\\\\%s"' % name in SCRIPT_SRC
        assert 'IndicatorSetString(INDICATOR_SHORTNAME, "%s")' % short in src and '"%s"' % short in SCRIPT_SRC
    # o indicador le o arquivo que o painel grava, e o painel grava com o fim de linha que o MQL5 documenta
    assert re.search(r'InpFile\s+= "GoldTFM\\\\marcacoes\.txt"', marks) and mt5bridge.FILE == "marcacoes.txt"
    data = tempfile.mkdtemp()
    okw, where = mt5bridge.write(data, mt5bridge.compose({"symbol": "GOLD", "main_tf": "5m", "stance": "AGUARDAR", "headline": "x"}, []))
    raw = open(where, "rb").read()
    assert okw and raw.count(b"\r\n") == 3 and raw.replace(b"\r\n", b"").count(b"\n") == 0 and raw.endswith(b"#END;0\r\n")
    # mesma regra de escolha do ouro nos dois lados
    for word in cfg._NOT_USD_GOLD:
        assert '"%s"' % word in SCRIPT_SRC, word


def test_ligar_as_marcacoes_do_painel():
    root = tempfile.mkdtemp()
    with open(os.path.join(root, "estado.json"), "w", encoding="utf-8") as f:
        json.dump({"mt5_draw": False, "outra": 7}, f)
    got = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got.update(path=self.path, header=self.headers.get("X-Requested-With"))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    old = os.environ.get("PORT")
    try:
        os.environ["PORT"] = str(srv.server_address[1])
        assert cfg.Windows(root).enable_marks() == "painel"
        assert got == {"path": "/api/mt5/draw?on=1", "header": "goldtfm"}
        assert json.load(open(os.path.join(root, "estado.json"), encoding="utf-8")) == {"mt5_draw": True, "outra": 7}
        srv.shutdown()
        srv.server_close()
        os.remove(os.path.join(root, "estado.json"))
        assert cfg.Windows(root).enable_marks() == "arquivo"                         # painel fechado: fica para quando abrir
        assert json.load(open(os.path.join(root, "estado.json"), encoding="utf-8")) == {"mt5_draw": True}
    finally:
        if old is None:
            os.environ.pop("PORT", None)
        else:
            os.environ["PORT"] = old


def test_fora_do_windows_avisa_e_nao_faz_nada():
    win = cfg.Windows(tempfile.mkdtemp())
    assert win.processes() == [] and win.request_close(1) is False                   # sem PowerShell nem tasklist aqui
    if sys.platform != "win32":
        assert cfg.main() == 1


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
