#!/usr/bin/env python3
"""Monta os graficos do ouro no MetaTrader 5 com um duplo clique (no Windows: CONFIGURAR_MT5.bat).

Passos, sempre mostrando na tela o que esta sendo feito:
  1. acha o MetaTrader 5 aberto (pasta do programa, pasta de dados e nome do ouro na corretora);
  2. copia o script OURO_Configurar e os indicadores OURO_Medias e OURO_Marcacoes para a pasta do
     terminal e os compila com o MetaEditor do proprio terminal;
  3. pergunta se pode fechar e reabrir o MetaTrader 5. Com o seu "sim", pede para a janela fechar
     (como clicar no X) e o reabre mandando rodar o script num perfil novo, chamado
     "OURO - MONITORAMENTO E ANALISE". O script abre os graficos M1, M5, M15, H1 e H4 do ouro com
     medias, RSI, ATR, volume e as marcacoes do painel, e salva os modelos OURO-ANALISE e OURO-LIMPO;
  4. confere o que o script gravou, fecha e reabre o MetaTrader 5 do jeito normal, ja no perfil novo;
  5. diz o pouco que sobra para fazer a mao (Alt+R) e salva o relatorio em configuracao_mt5.txt.

O que este programa NAO faz: nao envia ordens, nao abre nem fecha posicoes, nao le saldo, nao pede
nem guarda a chave de acesso da conta, nao liga negociacao automatica (Algo Trading), nao mexe nas
configuracoes da conta e nunca encerra o MetaTrader 5 a forca. Os graficos que voce ja tinha
continuam guardados no perfil em que estavam.

Como o MetaTrader 5 e mandado rodar o script: pelo arquivo de configuracao de inicializacao
documentado pela MetaQuotes (terminal64.exe /config:arquivo, secao [StartUp], chave Script).
"""

import json
import os
import re
import subprocess
import sys
import time

import mt5bridge

ROOT = os.path.dirname(os.path.abspath(__file__))
PROFILE = "OURO - MONITORAMENTO E ANALISE"      # sem acento de proposito: o nome vai num arquivo de texto simples
SCRIPT = mt5bridge.FOLDER + "\\OURO_Configurar"  # relativo a MQL5\Scripts
TEMP_PERIOD = "M2"                               # grafico provisorio em que o script roda (o script o fecha no fim)
EXE = "terminal64.exe"
REQUEST, RESULT, INI, REPORT = "pedido.txt", "configuracao.txt", "goldtfm_configurar.ini", "configuracao_mt5.txt"
RESULT_WAIT, CLOSE_WAIT, MANUAL_WAIT, SETTLE = 150, 45, 300, 4
ANSI = "mbcs" if sys.platform == "win32" else "latin-1"
TFS = ("M5", "M1", "M15", "H1", "H4")
_NOT_USD_GOLD = ("EUR", "AUD", "GBP", "CHF", "JPY", "CNH", "SGD", "TRY", "XAG", "SILVER", "MINER", "ETF")
PS_LIST = ("[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
           "Get-CimInstance Win32_Process -Filter \"Name='terminal64.exe'\" | "
           "ForEach-Object { \"$($_.ProcessId)|$($_.ExecutablePath)\" }")
MANUAL = ("no MetaTrader 5, abra o Navegador (Ctrl+N), depois Scripts, depois GoldTFM, e dê dois cliques em "
          "OURO_Configurar. Ele abre os cinco gráficos do ouro. Em seguida aperte Alt+R e use Arquivo > Perfis > "
          "Salvar como, com o nome %s." % PROFILE)


# --------------------------------------------------------------------------- funcoes sem efeito no sistema

def decode(raw):
    """Texto de um arquivo do terminal (UTF-16 com marca, UTF-8 ou ANSI)."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    if raw[:3] == b"\xef\xbb\xbf":
        return raw[3:].decode("utf-8", "replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode(ANSI, "replace")


def same_path(a, b):
    def norm(p):
        return str(p or "").replace("/", "\\").rstrip("\\").lower()
    return bool(a) and bool(b) and norm(a) == norm(b)


def join(*parts):
    """Junta caminhos do Windows mesmo quando os testes rodam em outro sistema."""
    return os.path.join(*parts)


def parse_ps_list(text):
    """Saida do PowerShell 'pid|caminho' -> [(pid, caminho ou None)]."""
    out = []
    for row in text.splitlines():
        pid, sep, path = row.strip().partition("|")
        if sep and pid.strip().isdigit():
            out.append((int(pid), path.strip() or None))
    return out


def parse_tasklist(text):
    """Saida de 'tasklist /FO CSV /NH' -> [(pid, None)] (o tasklist nao informa a pasta)."""
    out = []
    for row in text.splitlines():
        m = re.match(r'\s*"terminal64\.exe"\s*,\s*"(\d+)"', row, re.I)
        if m:
            out.append((int(m.group(1)), None))
    return out


def gold_score(name):
    """Nota de um simbolo: None = nao e o ouro em dolar; quanto menor, melhor (mesma regra do painel)."""
    u = str(name).upper()
    if not ("XAU" in u or "GOLD" in u) or any(x in u for x in _NOT_USD_GOLD):
        return None
    if u in ("XAUUSD", "XAU/USD"):
        return 0
    if u == "GOLD":
        return 1
    if u.startswith("XAUUSD"):
        return 2
    if u.startswith("GOLD"):
        return 3
    return 6


def guess_gold(symbols):
    ranked = sorted((gold_score(s), len(s), s) for s in symbols if gold_score(s) is not None)
    return ranked[0][2] if ranked else None


def valid_symbol(text):
    return bool(re.fullmatch(r"[A-Za-z0-9._#+!\-]{2,32}", text or ""))


def ini_value(text, section, key):
    cur = None
    for row in text.splitlines():
        row = row.strip()
        if row.startswith("[") and row.endswith("]"):
            cur = row[1:-1].strip().lower()
        elif cur == section.lower() and "=" in row:
            k, _, v = row.partition("=")
            if k.strip().lower() == key.lower():
                return v.strip()
    return None


def profiles_dir(data_path):
    return join(data_path, "MQL5", "Profiles", "Charts")


def files_dir(data_path):
    return join(data_path, "MQL5", "Files", mt5bridge.FOLDER)


def chart_files(folder):
    try:
        return sorted(f for f in os.listdir(folder) if f.lower().endswith(".chr"))
    except OSError:
        return []


def chart_symbols(data_path):
    """Simbolos dos graficos salvos nos perfis do terminal (arquivos .chr, que sao texto)."""
    found = []
    for folder, _dirs, files in os.walk(profiles_dir(data_path)):
        for name in files:
            if not name.lower().endswith(".chr"):
                continue
            try:
                with open(join(folder, name), "rb") as f:
                    text = decode(f.read(20000))
            except OSError:
                continue
            m = re.search(r"^symbol=(.+)$", text, re.M)
            if m and m.group(1).strip() not in found:
                found.append(m.group(1).strip())
    return found


def last_profile(data_path):
    """Perfil em uso no terminal, lido de config\\common.ini (so para dizer onde ficaram os graficos antigos)."""
    try:
        with open(join(data_path, "config", "common.ini"), "rb") as f:
            return ini_value(decode(f.read()), "Charts", "ProfileLast")
    except OSError:
        return None


def installed_terminals(appdata):
    """Terminais instalados do jeito normal: [(pasta do programa, pasta de dados)], pelo origin.txt de cada um."""
    base = join(appdata, "MetaQuotes", "Terminal")
    out = []
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return out
    for name in names:
        data = join(base, name)
        try:
            with open(join(data, "origin.txt"), "rb") as f:
                install = decode(f.read()).strip().strip("﻿").strip()
        except OSError:
            continue
        if install and os.path.isdir(join(data, "MQL5")) and os.path.isfile(join(install, EXE)):
            out.append((install, data))
    return out


def quoted(value):
    return '"%s"' % value if re.search(r"\s", value) else value


def command_line(exe, config=None, profile=None, portable=False):
    """Linha de comando do terminal, no formato da documentacao (aspas so onde ha espaco)."""
    parts = ['"%s"' % exe]
    if portable:
        parts.append("/portable")
    if config:
        parts.append("/config:" + quoted(config))
    if profile:
        parts.append("/profile:" + quoted(profile))
    return " ".join(parts)


def ini_text(symbol, profile=None):
    """Configuracao de inicializacao: so o perfil e o script. Sem conta, sem chave e sem a secao de robos."""
    rows = []
    if profile:
        rows += ["[Charts]", "ProfileLast=" + profile]
    rows += ["[StartUp]", "Script=" + SCRIPT]
    if symbol:
        rows += ["Symbol=" + symbol, "Period=" + TEMP_PERIOD]
    return "\r\n".join(rows) + "\r\n"


def is_plain(path):
    return bool(path) and not re.search(r"[^\x21-\x7e]", path)


def plain_dir(environ, fallback):
    """Pasta sem espacos nem acentos para o arquivo de configuracao (o caminho vai na linha de comando)."""
    for key in ("ProgramData", "PUBLIC"):
        base = environ.get(key)
        if not base or not is_plain(base) or not os.path.isdir(base):
            continue
        path = join(base, "GoldTFM")
        try:
            os.makedirs(path, exist_ok=True)
            probe = join(path, "teste.tmp")
            with open(probe, "w") as f:
                f.write("ok")
            os.remove(probe)
            return path
        except OSError:
            continue
    return fallback


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding=ANSI, errors="replace", newline="") as f:
        f.write(text)
    return path


def request_text(token, symbol, close_self, now, marks=True):
    """Pedido lido pelo script: quem pediu, quando, o ouro, o grafico provisorio e se poe as marcacoes."""
    return "\r\n".join(["#GoldTFM-pedido;1", "token;" + token, "utc;%d" % now, "simbolo;" + (symbol or ""),
                        "provisorio;" + (symbol or "" if close_self else ""), "fechar;%d" % (1 if close_self else 0),
                        "marcacoes;%d" % (1 if marks else 0)]) + "\r\n"


def read_result(data_path, token=None):
    """O que o script gravou em MQL5\\Files\\GoldTFM\\configuracao.txt -> dict, ou None se ainda nao ha."""
    try:
        with open(join(files_dir(data_path), RESULT), "rb") as f:
            text = decode(f.read())
    except OSError:
        return None
    rows = [r.strip() for r in text.splitlines() if r.strip()]
    if len(rows) < 3 or not rows[0].startswith("#GoldTFM-resultado") or rows[-1] != "#END":
        return None                                   # arquivo ainda pela metade
    out = {}
    for row in rows[1:-1]:
        key, _, value = row.partition(";")
        out[key] = value
    if token is not None and out.get("token") != token:
        return None                                   # resultado de outra execucao
    return out


def remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def remove_empty(folder):
    try:
        os.rmdir(folder)                              # so apaga se estiver vazia
    except OSError:
        pass


# --------------------------------------------------------------------------- o que toca o Windows

class Windows:
    """Tudo que mexe no sistema fica aqui, para os testes trocarem por uma imitacao."""

    def __init__(self, root=ROOT):
        self.root = root
        self.flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    def say(self, text=""):
        print(text, flush=True)

    def ask(self, prompt):
        try:
            return input(prompt)
        except EOFError:
            return ""

    def sleep(self, seconds):
        time.sleep(seconds)

    def now(self):
        return time.time()

    def processes(self):
        """Terminais MetaTrader 5 abertos: [(pid, caminho do executavel ou None se nao deu para saber)]."""
        try:
            res = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PS_LIST],
                                 capture_output=True, encoding="utf-8", errors="replace", timeout=40,
                                 creationflags=self.flags)
            if res.returncode == 0:
                return parse_ps_list(res.stdout)
        except Exception:  # noqa: BLE001 - sem PowerShell: usa o tasklist, que nao informa a pasta
            pass
        try:
            res = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + EXE, "/FO", "CSV", "/NH"],
                                 capture_output=True, text=True, timeout=20, creationflags=self.flags)
            return parse_tasklist(res.stdout)
        except Exception:  # noqa: BLE001
            return []

    def request_close(self, pid):
        """Pede para a janela fechar, como um clique no X (o terminal salva tudo e sai). Nunca a forca."""
        try:
            res = subprocess.run(["taskkill", "/PID", str(int(pid))], capture_output=True, text=True, timeout=20,
                                 creationflags=self.flags)
            return res.returncode == 0
        except Exception:  # noqa: BLE001
            return False

    def launch(self, cmdline, cwd):
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen(cmdline, cwd=cwd, creationflags=flags, close_fds=True)

    def feed(self, exe=None):
        """Leitor do MetaTrader 5 (somente leitura), o mesmo que o painel usa.

        `exe` e o terminal que esta aberto (ou o que o usuario escolheu): informar o caminho faz o pacote
        falar com ele, e nao abrir outro MetaTrader 5 instalado no computador.
        """
        import diagnostico
        from mt5feed import Mt5Feed
        conf = dict(diagnostico._config())
        if exe:
            conf["mt5_path"] = exe
        return Mt5Feed(conf, offset_file=os.path.join(self.root, "mt5_offset.json"))

    def compile_run(self):
        return subprocess.run

    def enable_marks(self):
        """Liga o envio das marcacoes do painel ao MetaTrader 5. -> "painel", "arquivo" ou None."""
        how = None
        path = os.path.join(self.root, "estado.json")
        try:
            data = {}
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                pass
            if not isinstance(data, dict):
                data = {}
            data["mt5_draw"] = True
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
            how = "arquivo"
        except OSError:
            pass
        try:                                          # painel aberto: avisa na hora (so neste computador)
            import urllib.request
            port = int(os.environ.get("PORT", "8765"))
            req = urllib.request.Request("http://127.0.0.1:%d/api/mt5/draw?on=1" % port, data=b"", method="POST",
                                         headers={"X-Requested-With": "goldtfm"})
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=4) as res:
                if res.status == 200:
                    how = "painel"
        except Exception:  # noqa: BLE001 - painel fechado: vale o arquivo, lido quando ele abrir
            pass
        return how


class Report:
    """Mostra na tela e guarda para o relatorio."""

    def __init__(self, env):
        self.env = env
        self.lines = []
        self.extra = []

    def say(self, text=""):
        self.lines.append(text)
        self.env.say(text)

    def ok(self, text):
        self.say("  [ok] " + text)

    def warn(self, text):
        self.say("  [!]  " + text)

    def bad(self, text):
        self.say("  [X]  " + text)

    def save(self, path):
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(self.lines + ([""] + self.extra if self.extra else [])) + "\n")
            return True
        except OSError:
            return False


# --------------------------------------------------------------------------- passos

def choose_terminal(env, rep, procs):
    """Qual dos terminais abertos e o do ouro. -> (caminho do executavel ou None, pode continuar?)."""
    known = [path for _pid, path in procs if path]
    if len(procs) == 1:
        return (known[0] if known else None), True
    if len(known) < len(procs):
        return None, True                              # nao da para listar: segue e confere mais adiante
    rep.say("  Há mais de um MetaTrader 5 aberto:")
    for n, path in enumerate(known, 1):
        rep.say("    %d. %s" % (n, os.path.dirname(path) or path))
    answer = env.ask("  Digite o número do que você usa para o ouro e tecle Enter: ").strip()
    if not answer.isdigit() or not 1 <= int(answer) <= len(known):
        return None, False
    return known[int(answer) - 1], True


def from_package(env, target):
    """Pergunta ao proprio terminal (pacote MetaTrader5, somente leitura). -> (dados, motivo da falha)."""
    try:
        feed = env.feed(target)
    except Exception as e:  # noqa: BLE001
        return None, "o leitor do MetaTrader 5 não carregou (%s)" % e.__class__.__name__
    if feed is None:
        return None, "pacote MetaTrader5 não instalado"
    try:
        good = feed.connect()
    except Exception as e:  # noqa: BLE001
        good = False
        feed.status = "erro ao conectar (%s)" % e.__class__.__name__
    if not good:
        why = feed.status
        feed.close()
        return None, why
    term = dict(feed.terminal or {})
    info = {"install": term.get("path"), "data": term.get("data_path"), "symbol": feed.symbol, "desc": feed.symbol_desc,
            "name": term.get("name"), "company": feed.account.get("company"), "server": feed.account.get("server"),
            "mode": feed.account.get("mode"), "algo": term.get("trade_allowed"), "via": "informado pelo próprio terminal"}
    feed.close()                                       # solta a ligacao antes de o terminal ser fechado
    if not info["install"] or not info["data"] or not os.path.isdir(info["data"]):
        return None, "o terminal não informou as pastas dele"
    return info, None


def from_folders(env, rep, environ, procs, target=None):
    """Sem o pacote: procura o terminal nas pastas do Windows e o ouro nos graficos salvos."""
    found = installed_terminals(environ.get("APPDATA") or "")
    paths = [target] if target else [path for _pid, path in procs if path]
    if paths:                                          # so interessa o que esta aberto agora (ou o escolhido)
        running = [(i, d) for i, d in found if any(same_path(p, join(i, EXE)) for p in paths)]
        if running or len(found) != 1 or len(procs) != 1:
            found = running                            # (um so instalado e um so aberto: e ele, mesmo escrito diferente)
    if not found:
        return None
    install, data = found[0]
    if len(found) > 1:
        rep.say("  Encontrei mais de um MetaTrader 5 neste computador:")
        for n, (i, _d) in enumerate(found, 1):
            rep.say("    %d. %s" % (n, i))
        answer = env.ask("  Digite o número do que você usa para o ouro e tecle Enter: ").strip()
        if not answer.isdigit() or not 1 <= int(answer) <= len(found):
            return None
        install, data = found[int(answer) - 1]
    symbol = guess_gold(chart_symbols(data))
    shown = None
    if symbol:
        rep.ok("Ouro na corretora (lido dos seus gráficos salvos): %s" % symbol)
        shown = True
    else:
        typed = env.ask("  Não consegui ler o nome do ouro. Digite-o como aparece na Observação do Mercado "
                        "(por exemplo XAUUSD ou GOLD) e tecle Enter: ").strip()
        symbol = typed if valid_symbol(typed) else None
    return {"install": install, "data": data, "symbol": symbol, "desc": None, "shown": shown, "name": os.path.basename(install),
            "company": None, "server": None, "mode": None, "algo": None, "via": "achado nas pastas do Windows"}


def compile_summary(item):
    """"0 erros, 0 avisos", tirado do registro do MetaEditor (ou o trecho final dele)."""
    m = re.search(r"(\d+)\s+errors?,\s*(\d+)\s+warnings?", item.get("log") or item.get("detail") or "", re.I)
    if m:
        return "%s erros, %s avisos" % (m.group(1), m.group(2))
    return item.get("detail") or ""


def wait_until(env, test, seconds, step=1):
    end = env.now() + seconds
    while True:
        if test():
            return True
        if env.now() >= end:
            return False
        env.sleep(step)


def close_terminal(env, rep, names, expect=False):
    """Pede ao MetaTrader 5 para fechar e espera ele sair. -> True se fechou.

    `names` sao os caminhos pelos quais este terminal e conhecido (o informado por ele e, se o Windows
    o escrever de outro jeito, o que apareceu na lista de processos). `expect` diz que ele esta aberto
    com certeza: havendo um unico terminal, e ele, mesmo que o caminho venha escrito diferente.
    """
    procs = env.processes()
    exact = [pid for pid, path in procs if path and any(same_path(path, n) for n in names)]
    unknown = [pid for pid, path in procs if not path]
    if exact:
        pids = exact
    elif len(unknown) == 1 and (expect or len(procs) == 1):
        pids = unknown
    elif expect and len(procs) == 1:
        pids = [procs[0][0]]
        names.append(procs[0][1])                      # mesmo terminal, caminho escrito de outro jeito
    elif not procs or not (unknown or expect):
        return True                                    # nenhum dos abertos e este terminal: ja esta fechado
    else:
        pids = []                                      # varios, e nao da para saber qual e qual
    count = len(procs)

    def closed():
        now = env.processes()
        if pids:
            return not any(pid in pids for pid, _path in now)
        return len(now) < count

    if pids:
        asked = [pid for pid in pids if env.request_close(pid)]
        if asked and wait_until(env, closed, CLOSE_WAIT):
            return True
        rep.say("  O MetaTrader 5 não fechou sozinho (pode haver uma janela de aviso aberta nele, ou ele foi aberto "
                "como administrador).")
    else:
        rep.say("  Há mais de um MetaTrader 5 aberto e não consegui saber qual é o do ouro.")
    rep.say("  Feche você o MetaTrader 5 do ouro (clique no X da janela). Eu continuo sozinho assim que ele fechar; "
            "espero até 5 minutos...")
    return wait_until(env, closed, MANUAL_WAIT)


def wait_result(env, rep, data_path, token):
    start = env.now()
    state = {"said": 0}

    def ready():
        waited = int(env.now() - start)
        if waited >= state["said"] + 20:
            state["said"] = waited - waited % 20
            rep.say("  ... o MetaTrader 5 está abrindo e montando os gráficos (%d s)" % state["said"])
        return read_result(data_path, token) is not None

    wait_until(env, ready, RESULT_WAIT)
    return read_result(data_path, token)


def show_result(rep, res):
    """Traduz o que o script gravou. -> True se os cinco graficos ficaram prontos."""
    done = [x for x in res.get("graficos", "").split(",") if x]
    failed = [x for x in res.get("falhas", "").split(",") if x]
    sym = res.get("simbolo") or "?"
    if not done:
        rep.bad("O script rodou, mas não montou os gráficos: %s." % (res.get("nota") or "falhou em %s" % (", ".join(failed) or "?")))
        return False
    rep.ok("Gráficos do ouro (%s): %s (M5 é o principal). Abertos agora: %s." % (sym, ", ".join(done), res.get("novos", "?")))
    n = len(done)
    (rep.ok if res.get("medias") == str(n) else rep.warn)("Médias de 20, 50 e 200 em %s de %d gráficos" % (res.get("medias", "0"), n))
    (rep.ok if res.get("rsi_atr") == "1" else rep.warn)("RSI 14 e ATR 14 no M5" + ("" if res.get("rsi_atr") == "1" else ": NÃO entraram"))
    (rep.ok if res.get("marcacoes") == str(n) else rep.warn)("Indicador de marcações do painel em %s de %d gráficos" % (res.get("marcacoes", "0"), n))
    saved = [name for key, name in (("modelo_analise", "OURO-ANALISE"), ("modelo_limpo", "OURO-LIMPO")) if res.get(key) == "1"]
    (rep.ok if len(saved) == 2 else rep.warn)("Modelos salvos: %s" % (" e ".join(saved) or "nenhum"))
    rep.ok("Cores: fundo branco, candles azuis nas altas e pretos nas baixas (pavio e borda da mesma cor), sem grade, textos escuros")
    if res.get("modelo_padrao") == "1":
        rep.ok("Gráficos novos também abrem nesse padrão (modelo padrão do MetaTrader 5 atualizado%s)" % (
            "; o anterior ficou guardado como default-original" if res.get("copia_padrao") == "nova" else ""))
    else:
        rep.warn("Não consegui trocar o modelo padrão: gráficos novos podem abrir com as cores antigas. Neles, use botão "
                 "direito > Modelos > OURO-LIMPO.")
    if failed:
        rep.warn("Não consegui abrir: %s" % ", ".join(failed))
    return not failed


def run(env=None, root=ROOT, environ=None):
    """-> 0 se os graficos ficaram prontos, 1 se faltou algo (o relatorio diz o que)."""
    env = env or Windows(root)
    environ = os.environ if environ is None else environ
    rep = Report(env)
    try:
        good = _run(env, root, environ, rep)
    except KeyboardInterrupt:
        rep.say("")
        rep.say("Interrompido por você. Nada mais será feito.")
        good = False
    except Exception as e:  # noqa: BLE001 - o usuario precisa ver o motivo, nao um erro do Python
        import traceback
        rep.say("")
        rep.bad("Erro inesperado: %s: %s" % (e.__class__.__name__, e))
        rep.say("  Envie o arquivo %s para o Claude." % REPORT)
        rep.extra.append(traceback.format_exc())
        good = False
    path = os.path.join(root, REPORT)
    if rep.save(path):
        env.say("")
        env.say("Relatório salvo em %s" % path)
    return 0 if good else 1


def _run(env, root, environ, rep):
    say = rep.say
    say("CONFIGURAR O METATRADER 5 PARA O OURO (Gold TFM)")
    say("Este programa só organiza gráficos: não envia ordens, não liga robôs e não pede a chave da sua conta.")

    # ------------------------------------------------------------------ 1. terminal
    say("")
    say("[1/5] Procurando o MetaTrader 5")
    procs = env.processes()
    if not procs:
        rep.bad("O MetaTrader 5 não está aberto.")
        say("  Abra o MetaTrader 5 da sua corretora, entre na sua conta (a de demonstração serve) e rode de novo.")
        return False
    target, go_on = choose_terminal(env, rep, procs)
    if not go_on:
        rep.bad("Sem saber qual é o MetaTrader 5 do ouro, não mexi em nada.")
        say("  Rode de novo e digite o número que aparece ao lado do MetaTrader 5 em que você opera o ouro.")
        return False
    info, why = from_package(env, target)
    if info is None:
        rep.warn("Não consegui perguntar ao terminal (%s). Vou procurar nas pastas do Windows." % why)
        info = from_folders(env, rep, environ, procs, target)
    if info is None and len(procs) > 1:
        rep.bad("Há mais de um MetaTrader 5 aberto e não consegui saber qual é o do ouro.")
        say("  Feche o MetaTrader 5 que NÃO é o do ouro, deixe só o do ouro aberto e rode de novo.")
        return False
    if info is None:
        rep.bad("Não encontrei a pasta do MetaTrader 5 que está aberto.")
        say("  Rode o DIAGNOSTICO.bat e envie o arquivo diagnostico.txt para o Claude.")
        return False
    exe = join(info["install"], EXE)
    portable = same_path(info["install"], info["data"])
    who = ", ".join(x for x in (info.get("company"), "servidor %s" % info["server"] if info.get("server") else None,
                                "conta %s" % info["mode"] if info.get("mode") else None) if x)
    rep.ok("%s%s; %s" % (info.get("name") or "MetaTrader 5", " (%s)" % who if who else "", info["via"]))
    rep.ok("Programa: %s" % info["install"])
    rep.ok("Pasta de dados: %s%s" % (info["data"], " (modo portátil)" if portable else ""))
    if info.get("symbol"):
        if info.get("shown") is None:
            rep.ok("Ouro na corretora: %s%s" % (info["symbol"], " (%s)" % info["desc"] if info.get("desc") else ""))
    else:
        rep.warn("Não sei o nome do ouro nesta corretora: o script vai procurar sozinho e usar o perfil atual.")
    if info.get("mode") == "real":
        rep.warn("Conta REAL. Este programa não negocia; para testes e estudo, prefira a conta de demonstração.")
    if info.get("algo"):
        rep.warn("O botão Algo Trading está LIGADO no MetaTrader 5. Não preciso dele e não mexo nele; "
                 "recomendo desligar, para nenhum robô poder operar.")

    # ------------------------------------------------------------------ 2. arquivos
    say("")
    say("[2/5] Copiando e compilando os arquivos do Gold TFM no MetaTrader 5")
    inst = mt5bridge.install(info["data"], os.path.join(root, "mt5"), info["install"], run=env.compile_run())
    if not inst["ok"]:
        rep.bad(" ".join(inst["notes"]) or "Não consegui copiar os arquivos.")
        return False
    rep.ok("%d arquivos copiados para %s" % (len(inst["copied"]), join(info["data"], "MQL5")))
    for item in inst["compiled"]:
        text = compile_summary(item)
        rep.ok("%s compilado%s" % (item["file"], " (%s)" % text if text else ""))
    for item in inst["failed"]:
        rep.bad("%s NÃO compilou: %s" % (item["file"], item["detail"] or "sem detalhe do MetaEditor"))
        rep.extra.append("--- registro do MetaEditor: %s\n%s" % (item["file"], item.get("log") or "(vazio)"))
    for item in inst["compiled"]:
        if not re.search(r"\b0\s+warning", item.get("log") or "", re.I):      # avisos (ou registro ilegivel): guarda para conferir
            rep.extra.append("--- registro do MetaEditor: %s\n%s" % (item["file"], item.get("log") or "(vazio)"))
    if inst["failed"] or len(inst["compiled"]) < len(mt5bridge.TARGETS):
        if not inst["editor"]:
            rep.bad("Não encontrei o MetaEditor na pasta do MetaTrader 5, então não deu para compilar.")
            say("  No MetaTrader 5, tecle F4 (abre o MetaEditor). No Navegador dele, abra Indicators > GoldTFM e "
                "Scripts > GoldTFM, dê dois cliques em cada um dos três arquivos e tecle F7. Depois rode este "
                "configurador de novo.")
        else:
            say("  Parei aqui para não mexer no seu MetaTrader 5 com arquivos que não compilaram.")
            say("  Envie o arquivo %s para o Claude: ele traz a mensagem exata do MetaEditor." % REPORT)
        return False

    # ------------------------------------------------------------------ 3. licenca
    say("")
    say("[3/5] Fechar e reabrir o MetaTrader 5")
    say("  Para o MetaTrader 5 montar os gráficos, ele precisa ser fechado e aberto de novo (duas vezes; leva cerca")
    say("  de um minuto). As suas operações e ordens não são tocadas: elas ficam no servidor da corretora.")
    say("  Só responda N se estiver, neste minuto, acompanhando uma operação pela tela do MetaTrader 5.")
    answer = env.ask("  Posso fechar e reabrir o MetaTrader 5 agora? Digite S e tecle Enter (N deixa para depois): ")
    if answer.strip().lower() not in ("s", "sim", "y", "yes"):
        say("")
        say("Tudo bem, não fechei nada. Os arquivos já estão copiados e compilados.")
        say("Quando quiser, rode este configurador de novo. Ou faça à mão: " + MANUAL)
        return False

    # ------------------------------------------------------------------ 4. graficos
    say("")
    say("[4/5] Montando os gráficos")
    symbol = info.get("symbol")
    pdir = join(profiles_dir(info["data"]), PROFILE)
    old_profile = last_profile(info["data"])
    profile, created = None, False
    if symbol:                                         # perfil novo so da para usar sabendo o simbolo (ver ini_text)
        try:
            created = not os.path.isdir(pdir)
            os.makedirs(pdir, exist_ok=True)
            profile = PROFILE
        except OSError as e:
            rep.warn("Não consegui criar a pasta do perfil (%s): os gráficos vão para o perfil atual." % e.__class__.__name__)
    names = [exe] + ([target] if target else [])       # o mesmo terminal, como ele se informa e como o Windows o lista
    token = "%d-%s" % (int(env.now()), os.urandom(4).hex())
    cfg_dir = plain_dir(environ, files_dir(info["data"]))
    cfg = join(cfg_dir, INI)
    req = join(files_dir(info["data"]), REQUEST)
    res = None
    try:
        say("  Pedindo para o MetaTrader 5 fechar...")
        if not close_terminal(env, rep, names, expect=True):
            rep.bad("O MetaTrader 5 continua aberto, então não rodei o script.")
            say("  Nada foi alterado nos seus gráficos. Para fazer à mão: " + MANUAL)
            if created:
                remove_empty(pdir)
            return False
        remove(join(files_dir(info["data"]), RESULT))
        write_text(req, request_text(token, symbol, bool(symbol), env.now()))
        write_text(cfg, ini_text(symbol, profile))
        say("  Abrindo o MetaTrader 5 com o script OURO_Configurar%s..." % (" no perfil novo" if profile else ""))
        env.launch(command_line(exe, config=cfg, portable=portable), info["install"])
        res = wait_result(env, rep, info["data"], token)
        if res is not None:
            env.sleep(SETTLE)                          # deixa o terminal terminar de desenhar antes de salvar
        say("  Fechando para o MetaTrader 5 gravar o perfil e reabrindo do jeito normal...")
        closed = close_terminal(env, rep, names)
    finally:
        remove(cfg)
        remove(req)
        if not same_path(cfg_dir, files_dir(info["data"])):
            remove_empty(cfg_dir)
    saved = chart_files(pdir) if profile else []
    if not closed:
        rep.warn("O MetaTrader 5 ficou aberto na sessão de configuração. Quando puder, feche-o e abra de novo.")
    else:
        if created and not saved:
            remove_empty(pdir)
        env.launch(command_line(exe, profile=PROFILE if saved else None, portable=portable), info["install"])

    # ------------------------------------------------------------------ 5. resultado
    say("")
    say("[5/5] Resultado")
    if res is None:
        rep.bad("O MetaTrader 5 abriu, mas o script não avisou que terminou (esperei %d segundos)." % RESULT_WAIT)
        say("  Os arquivos estão no lugar e compilados; falta só rodar o script: " + MANUAL)
        say("  Se quiser que eu investigue, envie o arquivo %s para o Claude." % REPORT)
        return False
    rep.extra.append("--- resultado gravado pelo script\n" + "\n".join("%s;%s" % kv for kv in sorted(res.items())))
    good = show_result(rep, res)
    others = int(res["outros_graficos"]) if res.get("outros_graficos", "").isdigit() else 0
    if others:
        rep.ok("Os outros %d gráficos abertos nesse perfil também ficaram com essas cores" % others)
    if saved:
        rep.ok("Perfil \"%s\" gravado com %d gráficos%s" % (
            PROFILE, len(saved), "; os gráficos que você já tinha continuam no perfil \"%s\"" % old_profile
            if old_profile and not same_path(old_profile, PROFILE) else ""))
    elif profile:
        rep.warn("Não encontrei os gráficos gravados no perfil novo: eles devem ter ido para o perfil que você já usava.")
    marks = None
    if good and res.get("marcacoes", "0") not in ("", "0"):
        marks = env.enable_marks()
        if marks == "painel":
            rep.ok("Envio de marcações do painel Gold TFM ligado (o painel está aberto)")
        elif marks == "arquivo":
            rep.ok("Envio de marcações ligado: começa quando você abrir o painel Gold TFM")

    say("")
    say("FALTA SÓ ISTO, NO METATRADER 5:")
    step = 1
    if not good:
        say("  %d. Alguma parte não entrou (veja os avisos acima). Para repetir: %s" % (step, MANUAL))
        step += 1
    if saved:
        say("  %d. Se os gráficos do ouro não estiverem na tela: menu Arquivo > Perfis > %s." % (step, PROFILE))
    else:
        say("  %d. Confira se os gráficos do ouro estão abertos. Se estiverem: Arquivo > Perfis > Salvar como, com o nome "
            "%s. Se não estiverem: %s" % (step, PROFILE, MANUAL))
    step += 1
    say("  %d. Aperte Alt+R: os gráficos ficam lado a lado, e o MetaTrader 5 guarda essa arrumação no perfil." % step)
    step += 1
    if others and not saved:
        say("  %d. Há %d outros gráficos abertos: feche os que não quiser ver antes do Alt+R." % (step, others))
        step += 1
    if marks is None:
        say("  %d. Para as marcações aparecerem nos gráficos: abra o painel Gold TFM e, na aba MT5, marque "
            "\"Enviar marcações ao MT5\"." % step)
    else:
        say("  %d. Deixe o painel Gold TFM aberto: é ele que envia as marcações (liquidez, armadilhas, cenários) "
            "para os gráficos. Sem o painel, os gráficos mostram o aviso de painel parado." % step)
    say("")
    say("O nome do perfil ficou sem acento para não dar problema de compatibilidade. Se quiser com acento, use")
    say("Arquivo > Perfis > Salvar como e digite OURO - MONITORAMENTO E ANÁLISE.")
    return good


def main():
    if sys.platform != "win32":
        print("Este configurador só funciona no Windows, no computador em que o MetaTrader 5 está instalado.")
        return 1
    return run()


if __name__ == "__main__":
    sys.exit(main())
