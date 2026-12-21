"""Testes do configurador so de graficos (mt5/configurar_graficos.ps1), com um Windows de mentira.

    python tests/test_configurar_graficos.py

Precisa do PowerShell (pwsh) neste computador; sem ele, os testes que rodam o script sao pulados e
fica so a checagem de compatibilidade com o Windows PowerShell 5.1. O Windows de mentira esta em
tests/fake_windows.ps1; as pastas da instalacao de mentira sao as mesmas do tests/test_configurar.py.
"""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from test_configurar import RESULT_KEYS, FakePC  # noqa: E402

SCRIPT = os.path.join(ROOT, "mt5", "configurar_graficos.ps1")
BAT = os.path.join(ROOT, "mt5", "CONFIGURAR_GRAFICOS.bat")
HARNESS = os.path.join(HERE, "fake_windows.ps1")
PROFILE = "OURO - MONITORAMENTO E ANALISE"
PWSH = shutil.which("pwsh") or next((p for p in ("/opt/pwsh-tool/pwsh",) if os.path.exists(p)), None)


def run(pc, **kw):
    opts = dict(appdata=pc.appdata, programdata=pc.progdata, data=pc.data, exe=pc.exe,
                relatorio=os.path.join(pc.base, "relatorio.txt"), running=True, extra_terminal=False,
                outro_exe=os.path.join(pc.base, "Outro MT5", "terminal64.exe"), paths_known=True, short_names=False,
                obey_close=True, manual_close_after=None, script="ok", script_delay=12, compile_fail=None,
                answers=["s"], result_keys=RESULT_KEYS)
    opts.update(kw)
    path = os.path.join(pc.base, "cenario.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(opts, f)
    res = subprocess.run([PWSH, "-NoProfile", "-NonInteractive", "-File", HARNESS, "-Opcoes", path],
                         capture_output=True, text=True, timeout=300)
    assert "###RESULTADO###" in res.stdout, res.stdout[-3000:] + res.stderr[-3000:]
    head, _, tail = res.stdout.partition("###RESULTADO###")
    out = json.loads(tail.strip())
    out["text"] = "\n".join(out["linhas"] or [])
    out["kinds"] = [e.split(" ")[0] for e in out["events"] or []]
    assert not out["erros"], out["erros"]
    assert not res.stderr.strip(), res.stderr
    return out


def pc_(**kw):
    return FakePC(running=False, **kw)


def chr_files(folder):
    try:
        return sorted(f for f in os.listdir(folder) if f.endswith(".chr"))
    except OSError:
        return []


def profile_dir(pc):
    return os.path.join(pc.data, "MQL5", "Profiles", "Charts", PROFILE)


def need_pwsh():
    if not PWSH:
        print("      (pulado: PowerShell não encontrado neste computador)")
        return False
    return True


def test_caminho_feliz():
    if not need_pwsh():
        return
    pc = pc_()
    r = run(pc)
    assert r["code"] == 0, r["text"]
    assert r["kinds"] == ["compile", "compile", "ask", "close", "launch", "close", "launch"], r["events"]
    assert r["events"][:2] == ["compile OURO_Medias.mq5", "compile OURO_Configurar.mq5"]
    ini = os.path.join(pc.progdata, "GoldTFM", "goldtfm_graficos.ini")
    first, second = r["launches"]
    assert first == '"%s" /config:%s /profile:"%s"' % (pc.exe, ini, PROFILE), first
    assert second == '"%s" /profile:"%s"' % (pc.exe, PROFILE), second
    assert r["ini"] == ("[Charts]\r\nProfileLast=%s\r\n[StartUp]\r\nScript=GoldTFM\\OURO_Configurar\r\n"
                        "Symbol=GOLD\r\nPeriod=M2\r\n" % PROFILE)
    req = r["req"].split("\r\n")
    assert req[0] == "#GoldTFM-pedido;1" and req[1].startswith("token;1700000000-") and req[2].startswith("utc;17000000")
    assert req[3:] == ["simbolo;GOLD", "provisorio;GOLD", "fechar;1", "marcacoes;0", ""], req
    assert r["profile_ready"] and r["temp_closed"] and r["marks"] == "0"
    # o perfil novo ficou com os cinco graficos; o antigo, intacto; nada de arquivo temporario sobrando
    assert len(chr_files(profile_dir(pc))) == 5
    assert len(chr_files(os.path.join(pc.data, "MQL5", "Profiles", "Charts", "Default"))) == 2
    assert not os.path.exists(os.path.dirname(ini))
    assert not os.path.exists(os.path.join(pc.data, "MQL5", "Files", "GoldTFM", "pedido.txt"))
    for kind, name in (("Indicators", "OURO_Medias"), ("Scripts", "OURO_Configurar")):
        assert os.path.isfile(os.path.join(pc.data, "MQL5", kind, "GoldTFM", name + ".ex5"))
    assert not os.path.exists(os.path.join(pc.data, "MQL5", "Indicators", "GoldTFM", "OURO_Marcacoes.mq5"))   # so graficos
    text = r["text"]
    for must in ("[1/5]", "[2/5]", "[3/5]", "[4/5]", "[5/5]", "MetaTrader 5 aberto: " + pc.install, "Pasta de dados: " + pc.data,
                 "Ouro na corretora (lido dos seus gráficos): GOLD", "2 arquivos copiados", "OURO_Medias.mq5 compilado (0 erros, 0 avisos)",
                 "OURO_Configurar.mq5 compilado (0 erros, 0 avisos)", "Gráficos do ouro (GOLD): M5, M1, M15, H1, H4",
                 "Médias de 20, 50 e 200 nos 5 gráficos", "RSI 14 e ATR 14 no M5", "Modelos salvos: OURO-ANALISE e OURO-LIMPO",
                 "Cores: fundo branco, candles azuis nas altas e pretos nas baixas (pavio e borda da mesma cor), sem grade, textos escuros",
                 "Gráficos novos também abrem nesse padrão (modelo padrão do MetaTrader 5 atualizado; o anterior ficou guardado como default-original)",
                 'Perfil "%s" gravado com 5 gráficos; os gráficos que você já tinha continuam no perfil "Default"' % PROFILE,
                 "FALTA SÓ ISTO", "Aperte Alt+R", "não pede a senha"):
        assert must in text, must
    assert "[X]" not in text and "[!]" not in text and "marcaç" not in text.lower()
    assert "Posso fechar e reabrir o MetaTrader 5 agora?" in r["prompts"][0]
    rep = open(os.path.join(pc.base, "relatorio.txt"), "rb").read()
    assert rep[:3] == b"\xef\xbb\xbf" and b"\r\n" in rep                            # UTF-8 com marca: abre certo no Bloco de Notas
    rep = rep.decode("utf-8-sig")
    assert "Gráficos do ouro (GOLD)" in rep and "resultado gravado pelo script" in rep and "modelo_limpo;1" in rep


def test_sem_grafico_do_ouro_o_script_procura_sozinho():
    if not need_pwsh():
        return
    pc = pc_(gold_chart=False)
    r = run(pc)
    assert r["code"] == 0, r["text"]
    assert "Symbol=EURUSD\r\nPeriod=M2" in r["ini"] and "ProfileLast=" + PROFILE in r["ini"]
    assert "simbolo;\r\nprovisorio;EURUSD\r\nfechar;1" in r["req"] and r["temp_closed"]
    assert "o script vai procurar o ouro sozinho" in r["text"] and "Gráficos do ouro (GOLD)" in r["text"]
    assert len(chr_files(profile_dir(pc))) == 5
    # sem nenhum grafico salvo: roda no perfil atual, sem grafico provisorio
    pc = pc_(gold_chart=False)
    shutil.rmtree(os.path.join(pc.data, "MQL5", "Profiles", "Charts", "Default"))
    os.makedirs(os.path.join(pc.data, "MQL5", "Profiles", "Charts", "Default"))
    r = run(pc)
    assert r["ini"] == "[StartUp]\r\nScript=GoldTFM\\OURO_Configurar\r\n" and "fechar;0" in r["req"]
    assert r["code"] == 1 and "o script não avisou que terminou" in r["text"]           # perfil vazio: o terminal nao roda
    assert r["launches"][1] == '"%s"' % pc.exe and not os.path.exists(profile_dir(pc))


def test_sem_autorizacao_nada_e_fechado():
    if not need_pwsh():
        return
    for answer in ("n", "", "talvez"):
        pc = pc_()
        r = run(pc, answers=[answer])
        assert r["code"] == 1 and r["kinds"] == ["compile", "compile", "ask"], r["events"]
        assert "não fechei nada" in r["text"] and "dê dois cliques em OURO_Configurar" in r["text"]
        assert not os.path.exists(profile_dir(pc)) and r["procs"] == [pc.exe]
        assert os.path.isfile(os.path.join(pc.data, "MQL5", "Scripts", "GoldTFM", "OURO_Configurar.ex5"))


def test_metatrader_fechado_e_problemas_de_compilacao():
    if not need_pwsh():
        return
    pc = pc_()
    r = run(pc, running=False)
    assert r["code"] == 1 and r["events"] == [] and "O MetaTrader 5 não está aberto" in r["text"]
    pc = pc_()
    r = run(pc, compile_fail="OURO_Configurar.mq5")
    assert r["code"] == 1 and r["kinds"] == ["compile", "compile"]
    assert "OURO_Configurar.mq5 NÃO compilou: OURO_Configurar.mq5(41,7) : error 165" in r["text"] and "Parei aqui" in r["text"]
    rep = open(os.path.join(pc.base, "relatorio.txt"), encoding="utf-8-sig").read()
    assert "registro do MetaEditor: OURO_Configurar.mq5" in rep and "undeclared identifier" in rep
    pc = pc_(editor=False)
    r = run(pc)
    assert r["code"] == 1 and r["events"] == [] and "Não encontrei o MetaEditor" in r["text"] and "tecle F7" in r["text"]


def test_script_que_nao_responde_e_terminal_que_nao_fecha():
    if not need_pwsh():
        return
    pc = pc_()
    r = run(pc, script="never")
    assert r["code"] == 1 and "esperei 150 segundos" in r["text"] and "dê dois cliques em OURO_Configurar" in r["text"]
    assert r["kinds"] == ["compile", "compile", "ask", "close", "launch", "close", "launch"]
    assert r["launches"][1] == '"%s"' % pc.exe and not os.path.exists(profile_dir(pc))
    assert "montando os gráficos (140 s)" in r["text"] and not os.path.exists(os.path.join(pc.progdata, "GoldTFM"))
    # o usuario fecha a janela 90 s depois do pedido: segue normalmente
    pc = pc_()
    r = run(pc, obey_close=False, manual_close_after=90)
    assert r["code"] == 0 and "não fechou sozinho" in r["text"] and "clique no X" in r["text"]
    # nunca fecha: nada e aberto, o perfil criado some e fica a instrucao manual
    pc = pc_()
    r = run(pc, obey_close=False)
    assert r["code"] == 1 and "launch" not in r["kinds"] and "continua aberto, então não rodei o script" in r["text"]
    assert not os.path.exists(profile_dir(pc)) and r["procs"] == [pc.exe]
    assert not os.path.exists(os.path.join(pc.data, "MQL5", "Files", "GoldTFM", "pedido.txt"))


def test_resultado_parcial_ou_sem_ouro():
    if not need_pwsh():
        return
    pc = pc_()
    r = run(pc, script="partial")
    assert r["code"] == 1 and "Gráficos do ouro (GOLD): M5, M1, M15, H1 (M5" in r["text"] and "Não consegui abrir: H4" in r["text"]
    assert "Alguma parte não entrou" in r["text"] and "não montou os gráficos" not in r["text"]
    pc = pc_()
    r = run(pc, script="nogold")
    assert r["code"] == 1 and "nao encontrei o ouro" in r["text"]
    assert r["launches"][1] == '"%s"' % pc.exe and not os.path.exists(profile_dir(pc))


def test_dois_terminais_abertos():
    if not need_pwsh():
        return
    pc = pc_()
    other = os.path.join(pc.base, "Outro MT5", "terminal64.exe")
    r = run(pc, extra_terminal=True, answers=["1", "s"])
    assert r["code"] == 0 and "Há mais de um MetaTrader 5 aberto:" in r["text"] and "Digite o número" in r["prompts"][0]
    assert other in r["procs"] and "close 999" not in r["events"] and len(chr_files(profile_dir(pc))) == 5
    for answer in ("", "3", "x"):
        pc = pc_()
        r = run(pc, extra_terminal=True, answers=[answer, "s"])
        assert r["code"] == 1 and r["kinds"] == ["ask"] and "não mexi em nada" in r["text"]


def test_casos_do_windows():
    if not need_pwsh():
        return
    # aberto como administrador: o Windows nao mostra a pasta do processo
    pc = pc_()
    r = run(pc, paths_known=False)
    assert r["code"] == 1 and r["events"] == [] and "como administrador" in r["text"]
    # modo portatil: dados na pasta do programa e /portable em todas as aberturas
    pc = pc_(portable=True)
    r = run(pc)
    assert r["code"] == 0 and all(" /portable " in c + " " for c in r["launches"]) and "(modo portátil)" in r["text"]
    # origin.txt em UTF-16 sem marca de inicio tambem e lido
    pc = pc_()
    with open(os.path.join(pc.data, "origin.txt"), "wb") as f:
        f.write(pc.install.encode("utf-16-le"))
    assert run(pc)["code"] == 0
    # caminho do processo escrito de outro jeito (nome curto do Windows): nao adivinha, explica
    pc = pc_()
    r = run(pc, short_names=True)
    assert r["code"] == 1 and "Não encontrei a pasta de dados" in r["text"] and "Abrir pasta de dados" in r["text"]
    # sem ProgramData: o arquivo de configuracao vai para a pasta de arquivos do proprio terminal
    pc = pc_()
    r = run(pc, programdata=os.path.join(pc.base, "nao existe"))
    files = os.path.join(pc.data, "MQL5", "Files", "GoldTFM")
    assert r["code"] == 0 and r["ini_path"] == os.path.join(files, "goldtfm_graficos.ini") and not os.path.exists(r["ini_path"])
    assert '/config:"%s"' % r["ini_path"] in r["launches"][0] or "/config:%s" % r["ini_path"] in r["launches"][0]
    # segunda vez: o perfil ja existe, nada se perde
    pc = pc_()
    assert run(pc)["code"] == 0
    r = run(pc, script="never")
    assert r["code"] == 1 and len(chr_files(profile_dir(pc))) == 5 and r["launches"][-1] == '"%s" /profile:"%s"' % (pc.exe, PROFILE)


def test_compativel_com_o_windows_powershell_5_1_e_seguro():
    raw = open(SCRIPT, "rb").read()
    assert raw[:3] == b"\xef\xbb\xbf", "o Windows PowerShell 5.1 precisa da marca UTF-8 para ler os acentos"
    assert b"\r\n" in raw and raw.replace(b"\r\n", b"").count(b"\n") == 0
    text = raw[3:].decode("utf-8")
    code = re.sub(r"(?m)#.*$", "", text)
    code = re.sub(r"'[^'\r\n]*'", "''", code)
    code = re.sub(r'"[^"\r\n]*"', '""', code)
    for bad in (r"\?\?", r"\?\.", r"&&", r"\|\|", r"\s\?\s", r"-Parallel", r"-AsHashtable", r"\[IO\.Path\]::Join", r"::new\(",
                r"\bclass\s+\w+", r"\busing\s+namespace", r"-Encoding\s+utf8NoBOM", r"Join-Path\s+\S+\s+\S+\s+\S+",
                r"\$PSStyle", r"ForEach-Object\s+-Parallel", r"\bTernary"):
        assert not re.search(bad, code), "sintaxe que o PowerShell 5.1 não entende: " + bad
    for bad in ("Stop-Process", "taskkill", ".Kill(", "Kill()", "TerminateProcess", "AllowLiveTrading", "[Experts]", "Expert=",
                "ExpertParameters", "AllowDllImport", "/login", "Login=", "Password", "OrderSend", "Remove-Item -Recurse",
                "Invoke-WebRequest", "Invoke-Expression", "iex ", "DownloadString"):
        assert bad.lower() not in text.lower(), "configurar_graficos.ps1 contém " + bad
    # so mexe nas pastas do proprio MetaTrader 5 e na pasta temporaria dele; os unicos apagamentos sao dos proprios arquivos
    assert sorted(set(re.findall(r"Remove-Item -LiteralPath \$(\w+)", text))) == ["dir", "ini", "log", "pedido", "resultado", "t"]
    bat = open(BAT, "rb").read()
    assert all(b < 128 for b in bat) and b"\r\n" in bat and b"-ExecutionPolicy Bypass -File" in bat


def test_sintaxe_no_powershell():
    if not need_pwsh():
        return
    cmd = ("$e = $null; $t = $null; [void][System.Management.Automation.Language.Parser]::ParseFile('%s', [ref]$t, [ref]$e); "
           "if ($e.Count) { $e | ForEach-Object { $_.ToString() }; exit 1 } else { 'ok' }" % SCRIPT)
    res = subprocess.run([PWSH, "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True, timeout=120)
    assert res.returncode == 0 and res.stdout.strip() == "ok", res.stdout + res.stderr


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
