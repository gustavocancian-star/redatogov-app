"""Testes do instalador do MetaTrader 5 (mt5/instalar_mt5.ps1): copia e compila o robo de stop e alvo, o script
de remocao e o robo de scalp (que fica desligado), tira as marcacoes antigas dos graficos e modelos salvos (com
copia) e abre o MT5 so com o robo de stop e alvo.

Roda o script de verdade no PowerShell (pwsh), numa pasta que imita a do Windows: terminal e MetaEditor de mentira
(guardam os argumentos recebidos) e graficos salvos no formato do MetaTrader 5 (UTF-16 com BOM). Sem pwsh, pulado.

    python tests/test_instalar_mt5.py
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PWSH = shutil.which("pwsh") or next((p for p in ("/opt/pwsh-tool/pwsh",) if os.path.exists(p)), None)
FONTES = ("instalar_mt5.ps1", "OURO_StopAlvo.mq5", "OURO_Remover_Marcacoes.mq5", "OURO_Scalper8.mq5")

EDITOR = """#!/bin/sh
for a in "$@"; do case "$a" in /compile:*) src="${a#/compile:}";; esac; done
printf '%s\\n' "$@" >> "$(dirname "$0")/editor-args.txt"
base="${src%.mq5}"
printf 'ex5' > "$base.ex5"
printf 'Result: 0 errors, 0 warnings' > "$base.log"
"""
TERMINAL = """#!/bin/sh
printf '%s\\n' "$@" > "$(dirname "$0")/terminal-args.txt"
"""
GRAFICO = """<chart>
symbol=GOLD
<window>
<indicator>
name=Main
path=
</indicator>
<indicator>
name=Moving Average
path=
<graph>
color=255
</graph>
</indicator>
<indicator>
name=Custom Indicator
path=Indicators\\GoldTFM\\OURO_Marcacoes.ex5
<graph>
name=marcas
</graph>
</indicator>
<object>
type=1
name=GTFM_alvo_1
</object>
<object>
type=1
name=Horizontal Line 25612
</object>
</window>
</chart>
"""


def utf16(path, text):
    with open(path, "wb") as f:
        f.write(b"\xff\xfe" + text.replace("\n", "\r\n").encode("utf-16-le"))


def ler16(path):
    raw = open(path, "rb").read()
    assert raw[:2] == b"\xff\xfe", "%s perdeu o BOM UTF-16" % path
    return raw[2:].decode("utf-16-le")


def ambiente(editor=True):
    """Pasta que imita %APPDATA%\\MetaQuotes\\Terminal e a instalacao (com espaco no nome, como no Windows)."""
    base = tempfile.mkdtemp()
    inst = os.path.join(base, "Program Files", "ActivTrades MetaTrader 5")
    dados = os.path.join(base, "MetaQuotes", "Terminal", "ABCDEF0123")
    for p in (inst, os.path.join(dados, "MQL5", "Profiles", "Charts", "Default"), os.path.join(dados, "MQL5", "Profiles", "Templates"),
              os.path.join(base, "MetaQuotes", "Terminal", "Common")):
        os.makedirs(p)
    for nome, texto in (("terminal64.exe", TERMINAL), ("metaeditor64.exe", EDITOR if editor else None)):
        if texto:
            with open(os.path.join(inst, nome), "w") as f:
                f.write(texto)
            os.chmod(os.path.join(inst, nome), 0o755)
    utf16(os.path.join(dados, "origin.txt"), inst)
    utf16(os.path.join(dados, "MQL5", "Profiles", "Charts", "Default", "chart01.chr"), GRAFICO)
    utf16(os.path.join(dados, "MQL5", "Profiles", "Templates", "default.tpl"), GRAFICO.replace("symbol=GOLD\n", ""))
    pacote = os.path.join(base, "pacote")
    os.makedirs(pacote)
    for f in FONTES:
        shutil.copy(os.path.join(ROOT, "mt5", f), pacote)
    return base, inst, dados, pacote


def rodar(base, pacote, *extra):
    cmd = [PWSH, "-NoProfile", "-File", os.path.join(pacote, "instalar_mt5.ps1"), "-SemPerguntas",
           "-PastaTerminais", os.path.join(base, "MetaQuotes", "Terminal")] + list(extra)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180)


def pronto():
    if not PWSH or os.name != "posix":
        print("      (pulado: sem PowerShell (pwsh) ou fora de um sistema POSIX)")
        return False
    return True


def test_instala_limpa_as_marcacoes_e_abre_o_mt5_com_o_robo():
    if not pronto():
        return
    base, inst, dados, pacote = ambiente()
    r = rodar(base, pacote)
    assert r.returncode == 0, r.stdout + r.stderr
    # robo e script copiados e compilados no lugar certo
    for pasta, nome in (("Experts", "OURO_StopAlvo"), ("Scripts", "OURO_Remover_Marcacoes"), ("Experts", "OURO_Scalper8")):
        for ext in (".mq5", ".ex5"):
            assert os.path.exists(os.path.join(dados, "MQL5", pasta, nome + ext)), nome + ext
    args = open(os.path.join(inst, "editor-args.txt")).read().split("\n")
    for nome in ("OURO_StopAlvo.mq5", "OURO_Remover_Marcacoes.mq5", "OURO_Scalper8.mq5"):
        assert any(a.startswith("/compile:") and a.endswith(nome) for a in args), nome
    assert "/log" in args
    assert ("/inc:" + os.path.join(dados, "MQL5")) in args
    # marcacoes fora dos graficos e do modelo; medias e o desenho do usuario ficam; UTF-16 com BOM preservado
    for arq in (os.path.join(dados, "MQL5", "Profiles", "Charts", "Default", "chart01.chr"),
                os.path.join(dados, "MQL5", "Profiles", "Templates", "default.tpl")):
        t = ler16(arq)
        assert "OURO_Marcacoes" not in t and "GTFM_alvo_1" not in t, arq
        assert "Moving Average" in t and "Horizontal Line 25612" in t and "name=Main" in t, arq
        assert t.count("<indicator>") == t.count("</indicator>") == 2 and t.count("<object>") == t.count("</object>") == 1
    copia = glob.glob(os.path.join(dados, "MQL5", "Profiles-copia-GoldTFM-*", "Charts", "Default", "chart01.chr"))
    assert copia and "OURO_Marcacoes" in ler16(copia[0])                    # a copia de seguranca tem o original
    # o MT5 abre com o Algo Trading ligado e SO o robo de stop e alvo num grafico GOLD M5
    ini = ler16(os.path.join(dados, "GoldTFM-inicio.ini")).split("\r\n")
    assert ini == ["[Experts]", "AllowLiveTrading=1", "Enabled=1", "[StartUp]", "Expert=OURO_StopAlvo", "Symbol=GOLD",
                   "Period=M5", ""]
    assert "OURO_Scalper8 foi instalado DESLIGADO" in r.stdout                # o robo de scalp nao vai para grafico nenhum
    assert open(os.path.join(inst, "terminal-args.txt")).read().strip() == "/config:" + os.path.join(dados, "GoldTFM-inicio.ini")
    assert "Marcacoes retiradas: 2 indicador(es) e 2 desenho(s)" in r.stdout
    # de novo: nada a limpar e o robo ja esta num grafico -> nao abre um segundo
    utf16(os.path.join(dados, "MQL5", "Profiles", "Charts", "Default", "chart02.chr"),
          "<chart>\nsymbol=GOLD\n<expert>\nname=OURO_StopAlvo\npath=Experts\\OURO_StopAlvo.ex5\n</expert>\n</chart>\n")
    r = rodar(base, pacote)
    assert r.returncode == 0 and "ja estava num grafico" in r.stdout and "Nao encontrei marcacoes" in r.stdout
    assert ler16(os.path.join(dados, "GoldTFM-inicio.ini")) == "[Experts]\r\nAllowLiveTrading=1\r\nEnabled=1\r\n"


def test_falhas_explicadas():
    if not pronto():
        return
    base, inst, dados, pacote = ambiente(editor=False)                     # sem MetaEditor: compilar a mao, sem robo no grafico
    r = rodar(base, pacote, "-NaoAbrirMT5")
    assert r.returncode == 0 and "nao consegui compilar sozinho" in r.stdout and "Compile a mao" in r.stdout
    assert "OURO_StopAlvo.mq5 e OURO_Remover_Marcacoes.mq5 e OURO_Scalper8.mq5" in r.stdout
    assert "Depois arraste o robo OURO_StopAlvo para o grafico do ouro." in r.stdout
    assert "Expert=" not in ler16(os.path.join(dados, "GoldTFM-inicio.ini"))
    os.remove(os.path.join(pacote, "OURO_StopAlvo.mq5"))                   # zip nao extraido
    r = rodar(base, pacote)
    assert r.returncode == 1 and "Extraia o .zip inteiro" in r.stdout
    r = subprocess.run([PWSH, "-NoProfile", "-File", os.path.join(pacote, "instalar_mt5.ps1"), "-SemPerguntas",
                        "-PastaTerminais", os.path.join(base, "nao-existe")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 1 and ("Falta o arquivo" in r.stdout or "Nao encontrei o MetaTrader 5" in r.stdout)


def test_compativel_com_o_windows_powershell_5_1():
    """O Windows traz o PowerShell 5.1: nada de recursos so do PowerShell 7, e o arquivo com BOM e CRLF."""
    raw = open(os.path.join(ROOT, "mt5", "instalar_mt5.ps1"), "rb").read()
    assert raw[:3] == b"\xef\xbb\xbf" and b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    text = raw[3:].decode("utf-8")
    for proibido in ("??", "?.", "-Parallel", "&&", "||", "Join-Path -AdditionalChildPath", "ConvertFrom-Json -AsHashtable",
                     "$IsWindows -and", "Get-Error", "ForEach-Object -Parallel"):
        assert proibido not in text, proibido
    bat = open(os.path.join(ROOT, "mt5", "INSTALAR_NO_MT5.bat"), "rb").read()
    assert all(b < 128 for b in bat) and bat.startswith(b"@echo off\r\n") and b"-ExecutionPolicy Bypass" in bat


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
