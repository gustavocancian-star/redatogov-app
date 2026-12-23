"""Testes do instalador e do desinstalador do Gold TFM no Windows (instalar.ps1, desinstalar.ps1 e atalhos.ps1).

    python tests/test_instalar.py
    python tests/test_instalar.py lista        refaz o arquivos.txt depois de criar ou apagar um arquivo do programa

Roda os scripts de verdade no PowerShell (pwsh), com um Windows de mentira (tests/windows_instalar.ps1), a partir de uma copia do
pacote: primeira instalacao, atualizacao da 3.0.0 com dados do usuario, repeticao, e cada resposta do desinstalador.
Sem pwsh, essa parte e pulada.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PWSH = shutil.which("pwsh") or next((p for p in ("/opt/pwsh-tool/pwsh",) if os.path.exists(p)), None)
VERSAO = open(os.path.join(ROOT, "VERSION"), encoding="ascii").read().strip()
SCRIPTS = ("instalar.ps1", "desinstalar.ps1", "atalhos.ps1")
DADOS = {"config.json": '{"mt5_symbol": "GOLD"}', "assistente.json": '{"volume": 40}', "historico_alertas.json": "[1]", "historico_noticias.json": "[2]",
         "historico_ia/2026-12.jsonl": "marcas\n", "historico_ia/alertas/2026-12.jsonl": "alertas\n", "historico_ia/alertas/comunicacoes.jsonl": "falas\n",
         "basis.json": "{}", "mt5_offset.json": "{}"}
GERADOS = {".venv/Lib/site-packages/torch/x.py": "t", ".voz/modelos/v.onnx": "v", "audio/a.wav": "w", "__pycache__/app.pyc": "c", "tests/__pycache__/t.pyc": "c",
           "programa.log": "l", "programa.1.log": "l", "diagnostico.txt": "d"}
PYTHON = """#!/bin/sh
echo "$*" >> "$PY_LOG"
if [ "$1 $2" = "-m venv" ]; then mkdir -p "$3/Scripts"; cp "$0" "$3/Scripts/python.exe"; cp "$0" "$3/Scripts/pythonw.exe"; exit 0; fi
if [ "$1" = "-c" ]; then case "$2" in *version_info*) echo 3.12;; esac; exit 0; fi
case "$1" in *instalar_voz.py) [ -n "$FALHA_VOZ" ] && exit 1; mkdir -p .voz/modelos; echo v > .voz/modelos/v.onnx;; esac
exit 0
"""
MESA = {"Gold TFM", "Configurar MetaTrader 5 (Gold TFM)", "Gold TFM no celular"}
MENU = MESA | {"Instalar a voz do Gold TFM", "Desinstalar o Gold TFM"}


def do_pacote():
    """O que vai no pacote: o que esta no git ou, fora dele, o que esta na pasta e nao e dado do usuario nem gerado."""
    r = subprocess.run(["git", "-C", ROOT, "ls-files", "-co", "--exclude-standard", "."], capture_output=True, text=True) if shutil.which("git") else None
    if r and r.returncode == 0 and r.stdout.strip():
        nomes = [n for n in r.stdout.split("\n") if n and os.path.isfile(os.path.join(ROOT, n))]
    else:
        fora = {n.split("/")[0] for n in list(DADOS) + list(GERADOS)} - {"tests"}
        nomes = [os.path.relpath(os.path.join(d, a), ROOT).replace(os.sep, "/") for d, _, aa in os.walk(ROOT) for a in aa]
        nomes = [n for n in nomes if n.split("/")[0] not in fora and "__pycache__" not in n]
    return sorted(n for n in nomes if "__pycache__" not in n)


def lista():
    return open(os.path.join(ROOT, "arquivos.txt"), encoding="ascii").read().split("\n")[:-1]


def test_lista_de_arquivos_do_pacote():
    """O desinstalador so apaga o que esta nesta lista: ela precisa ser exatamente o que o pacote traz."""
    nomes = [n.replace("\\", "/") for n in lista()]
    assert nomes == do_pacote(), "rode: python tests/test_instalar.py lista  %s" % sorted(set(nomes) ^ set(do_pacote()))
    assert not {n.split("/")[0] for n in nomes} & ({n.split("/")[0] for n in list(DADOS) + list(GERADOS)} - {"tests"})        # nada do usuario


def poe(raiz, arquivos):
    for nome, texto in arquivos.items():
        p = os.path.join(raiz, nome)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(texto)


def arvore(raiz):
    out = {}
    for d, _, aa in os.walk(raiz):
        for a in aa:
            p = os.path.join(d, a)
            out[os.path.relpath(p, raiz).replace(os.sep, "/")] = hashlib.md5(open(p, "rb").read()).hexdigest()
    return out


class Pc:
    """Um computador de mentira: pasta do usuario, Area de Trabalho, menu Iniciar e o pacote extraido."""

    def __init__(self):
        self.casa = tempfile.mkdtemp(prefix="goldtfm-")
        self.usuario = os.path.join(self.casa, "Users", "Joao da Silva")
        self.inst = os.path.join(self.usuario, "GoldTFM")
        self.mesa, self.menu = os.path.join(self.usuario, "Desktop"), os.path.join(self.usuario, "Menu")
        self.pacote = os.path.join(self.casa, "Downloads", "GoldTFM")
        self.temp, self.registro, self.lar = (os.path.join(self.casa, n) for n in ("temp", "registro", "lar"))
        self.copias = os.path.join(self.lar, "Documents", "Gold TFM - versoes anteriores")        # Documentos do .NET no Linux
        for d in (self.usuario, self.mesa, self.menu, self.temp, self.registro, os.path.dirname(self.copias)):
            os.makedirs(d)
        for n in do_pacote():
            os.makedirs(os.path.dirname(os.path.join(self.pacote, n)), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, n), os.path.join(self.pacote, n))
        self.python = os.path.join(self.casa, "python")
        with open(self.python, "w") as f:
            f.write(PYTHON)
        os.chmod(self.python, 0o755)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        shutil.rmtree(self.casa, ignore_errors=True)

    def roda(self, script="instalar.ps1", de=None, env=None, **kw):
        op = dict(usuario=self.usuario, temp=self.temp, registro=self.registro, python=self.python, script=os.path.join(de or self.pacote, script), aberto=0, respostas=[],
                  desinstalar=script.startswith("des"), saida_powershell=0, pastas={"Desktop": self.mesa, "Programs": self.menu, "MyDocuments": self.usuario})
        op.update(kw)
        arq = os.path.join(self.casa, "cenario.json")
        with open(arq, "w", encoding="utf-8") as f:
            json.dump(op, f)
        r = subprocess.run([PWSH, "-NoProfile", "-NonInteractive", "-File", os.path.join(HERE, "windows_instalar.ps1"), "-Opcoes", arq], capture_output=True, text=True, timeout=120,
                           env=dict(os.environ, HOME=self.lar, PY_LOG=os.path.join(self.casa, "python.log"), **(env or {})), cwd=self.temp)
        assert "###RESULTADO###" in r.stdout, (r.stdout[-1500:], r.stderr[-1500:])
        self.tela, x = r.stdout.split("###RESULTADO###")
        return json.loads(x)

    def atalhos(self, onde):
        return {a[:-4]: json.load(open(os.path.join(onde, a), encoding="utf-8")) for a in os.listdir(onde) if a.endswith(".lnk")} if os.path.isdir(onde) else {}

    def le(self, *partes):
        with open(os.path.join(self.inst, *partes), encoding="utf-8") as f:
            return f.read()

    def instalada(self):
        """Deixa o programa instalado, com dados do usuario e um arquivo que o usuario guardou na pasta."""
        r = self.roda()
        assert r["codigo"] == 0, (r["erro"], self.tela)
        poe(self.inst, dict(DADOS, **GERADOS))
        poe(self.inst, {"minhas anotacoes.txt": "do usuario"})


def so_com_pwsh():
    if PWSH and os.name == "posix":
        return True
    print("      (pulado: sem PowerShell (pwsh) ou fora de um sistema POSIX)")
    return False


def do_atalho(a):
    return a["TargetPath"].replace("\\", "/"), a["Arguments"].replace("\\", "/").strip('"'), a["IconLocation"].replace("\\", "/")


def test_primeira_instalacao():
    if not so_com_pwsh():
        return
    with Pc() as pc:
        r = pc.roda()
        assert r["codigo"] == 0 and not r["erro"], (r, pc.tela)
        faltam = [n for n in lista() if not os.path.isfile(os.path.join(pc.inst, n.replace("\\", "/")))]
        assert not faltam, faltam[:5]
        mesa, menu = pc.atalhos(pc.mesa), pc.atalhos(os.path.join(pc.menu, "Gold TFM"))
        assert set(mesa) == MESA and set(menu) == MENU, (set(mesa), set(menu))
        for a in list(mesa.values()) + list(menu.values()):                       # todos abrem algo que existe, com o icone oficial
            alvo, arg, icone = do_atalho(a)
            assert os.path.isfile(alvo) and (not arg or os.path.isfile(arg)) and a["WorkingDirectory"] == pc.inst and a["Description"], a
            assert icone.endswith("/static/GoldTFM.ico,0") and os.path.isfile(icone[:-2]), icone
        for a in (mesa["Gold TFM"], menu["Gold TFM"]):
            assert do_atalho(a)[:2] == (pc.inst + "/.venv/Scripts/pythonw.exe", pc.inst + "/programa.py")
        # abre o programa pela janela propria, depois chama o instalador do MetaTrader 5
        assert len(r["abertos"]) == 1 and r["abertos"][0][0].replace("\\", "/").endswith("/.venv/Scripts/pythonw.exe") and "programa.py" in r["abertos"][0][1], r["abertos"]
        assert len(r["chamadas"]) == 1 and "instalar_mt5.ps1" in r["chamadas"][0] and "-Remover" not in r["chamadas"][0]
        assert os.path.isfile(os.path.join(pc.inst, ".voz", "modelos", "v.onnx")) and "Voz em português pronta" in pc.tela
        g = r["registro"]
        assert g["DisplayName"] == ["String", "Gold TFM"] and g["DisplayVersion"][1] == VERSAO and g["Publisher"][1] == "CANCIAN", g
        assert g["UninstallString"][1].endswith('desinstalar.ps1"') and g["InstallLocation"][1] == pc.inst and g["EstimatedSize"][0] == "DWord" and g["EstimatedSize"][1] > 0
        ordem = open(os.path.join(pc.casa, "python.log")).read()
        assert ordem.index("-m venv") < ordem.index("requirements.txt") < ordem.index("import torch") < ordem.index("timesfm") < ordem.index("instalar_voz.py")


def test_atualizacao_da_3_0_0_preserva_os_dados_e_nao_duplica():
    if not so_com_pwsh():
        return
    with Pc() as pc:
        # como a 3.0.0 deixava: atalhos do run.bat sem icone; o usuario renomeou um e tirou outro da Area de Trabalho
        poe(pc.inst, dict(DADOS, **GERADOS))
        poe(pc.inst, {"VERSION": "3.0.0\n", "app.py": "antigo", "run.bat": "antigo", "mt5/OURO_Medias.mq5": "saiu", "peca_antiga.py": "saiu", "minha.txt": "do usuario",
                      "arquivos.txt": "app.py\nVERSION\npeca_antiga.py\n..\\fora.txt\nconfig.json\n"})
        poe(os.path.dirname(pc.inst), {"fora.txt": "nao e do programa"})
        velho = {"TargetPath": pc.inst + "/run.bat", "Arguments": "", "WorkingDirectory": pc.inst, "Description": "antigo", "IconLocation": ",0"}
        poe(pc.mesa, {"Ouro.lnk": json.dumps(velho), "Configurar MetaTrader 5 (Gold TFM).lnk": json.dumps(dict(velho, TargetPath=pc.inst + "/CONFIGURAR_MT5.bat")),
                      "Navegador.lnk": json.dumps(dict(velho, TargetPath="/usr/bin/navegador")), "GoldTFM2.lnk": json.dumps(dict(velho, TargetPath=pc.inst + "2/run.bat")),
                      "estragado.lnk": "isto nao e um atalho"})
        outros = {k: v for k, v in arvore(pc.mesa).items() if k in ("Navegador.lnk", "GoldTFM2.lnk", "estragado.lnk")}
        antes = arvore(pc.inst)
        r = pc.roda()
        assert r["codigo"] == 0 and not r["erro"], (r, pc.tela)
        depois = arvore(pc.inst)
        meus = list(DADOS) + ["minha.txt"]
        assert {n: depois[n] for n in meus} == {n: antes[n] for n in meus}                            # byte a byte
        assert pc.le("VERSION").strip() == VERSAO and depois["app.py"] == arvore(pc.pacote)["app.py"]
        assert "mt5/OURO_Medias.mq5" not in depois and "peca_antiga.py" not in depois                 # pecas que sairam do programa
        assert open(os.path.join(pc.usuario, "fora.txt")).read() == "nao e do programa"               # a lista nunca alcanca fora da pasta
        mesa = {a[:-4] for a in os.listdir(pc.mesa)}
        assert mesa == {"Ouro", "Configurar MetaTrader 5 (Gold TFM)", "Navegador", "GoldTFM2", "estragado"}, mesa     # nenhum duplicado
        a = json.load(open(os.path.join(pc.mesa, "Ouro.lnk"), encoding="utf-8"))
        assert do_atalho(a)[0].endswith("pythonw.exe") and do_atalho(a)[1].endswith("programa.py") and "GoldTFM.ico" in a["IconLocation"]
        assert {k: v for k, v in arvore(pc.mesa).items() if k in outros} == outros                    # atalhos de outros programas: iguais
        assert set(pc.atalhos(os.path.join(pc.menu, "Gold TFM"))) == MENU                             # o do celular continua no menu
        copias = pc.copias
        assert len(os.listdir(copias)) == 1 and os.listdir(copias)[0].startswith("3.0.0 guardada em ")
        copia = arvore(os.path.join(copias, os.listdir(copias)[0]))
        assert all(copia[n] == antes[n] for n in list(DADOS) + ["app.py", "minha.txt"]) and not any(n.startswith((".venv", ".voz", "audio")) for n in copia)
        # de novo, com a mesma versao: nada a guardar, nada duplicado, nada mudado
        mesa1, menu1, inst1 = arvore(pc.mesa), arvore(pc.menu), arvore(pc.inst)
        r = pc.roda()
        assert r["codigo"] == 0 and arvore(pc.mesa) == mesa1 and arvore(pc.menu) == menu1 and arvore(pc.inst) == inst1 and len(os.listdir(copias)) == 1
        # e a partir da propria pasta instalada (consertar)
        r = pc.roda(de=pc.inst)
        assert r["codigo"] == 0 and arvore(pc.mesa) == mesa1 and arvore(pc.inst) == inst1 and not any(p.startswith("copia") for p in r["passos"])


def test_programa_aberto_espera_fechar_antes_de_copiar():
    if not so_com_pwsh():
        return
    with Pc() as pc:
        r = pc.roda(aberto=2)
        assert r["codigo"] == 0 and r["passos"][:3] == ["pergunta", "pergunta", "copia " + pc.inst], r["passos"]
        assert "feche a janela dele" in pc.tela and "seguindo" in pc.tela


def test_partes_que_falham_nao_estragam_a_instalacao():
    if not so_com_pwsh():
        return
    with Pc() as pc:
        r = pc.roda(env={"FALHA_VOZ": "1"}, sem_com=True, sem_registro=True)
        assert r["codigo"] == 0 and "Não consegui instalar a voz agora" in pc.tela and "Não consegui criar os atalhos" in pc.tela and "Não consegui registrar" in pc.tela
        assert len(r["abertos"]) == 1 and not pc.atalhos(pc.mesa)
    with Pc() as pc:
        os.remove(os.path.join(pc.pacote, "arquivos.txt"))                        # aberto de dentro do .zip
        r = pc.roda()
        assert r["codigo"] == 1 and "Extraia o .zip inteiro" in r["erro"] and not os.path.exists(pc.inst)


def test_desinstalar_guardando_os_dados():
    if not so_com_pwsh():
        return
    with Pc() as pc:
        pc.instalada()
        poe(pc.mesa, {"Navegador.lnk": json.dumps({"TargetPath": "/usr/bin/navegador", "Arguments": ""})})
        poe(pc.usuario, {"AppData/Roaming/MetaQuotes/Terminal/ABC/MQL5/Experts/OURO_StopAlvo.ex5": "robo",
                         ".cache/huggingface/hub/models--google--timesfm-2.5-200m-pytorch/m.bin": "modelo"})
        antes = arvore(pc.usuario)
        # Enter na primeira pergunta: nada acontece
        r = pc.roda("desinstalar.ps1", de=pc.inst, respostas=[""])
        assert r["codigo"] == 1 and len(r["perguntas"]) == 1 and arvore(pc.usuario) == antes, r["perguntas"]
        # sim, e Enter no resto: guarda os dados, nao mexe no MetaTrader 5 nem no modelo
        r = pc.roda("desinstalar.ps1", de=pc.inst, respostas=["s"], aberto=1)
        assert r["codigo"] == 0 and not r["erro"], (r, pc.tela)
        ficou = arvore(pc.inst)
        assert ficou == {n: antes["GoldTFM/" + n] for n in list(DADOS) + ["minhas anotacoes.txt"]}, sorted(ficou)
        assert set(pc.atalhos(pc.mesa)) == {"Navegador"} and not os.path.exists(os.path.join(pc.menu, "Gold TFM"))
        assert not r["chamadas"] and os.path.isfile(os.path.join(pc.usuario, "AppData/Roaming/MetaQuotes/Terminal/ABC/MQL5/Experts/OURO_StopAlvo.ex5"))
        assert os.path.isfile(os.path.join(pc.usuario, ".cache/huggingface/hub/models--google--timesfm-2.5-200m-pytorch/m.bin"))
        assert not [f for _, _, ff in os.walk(pc.registro) for f in ff]                               # saiu de Aplicativos instalados
        assert "minhas anotacoes.txt" in pc.tela and "SEM stop e alvo" in pc.tela and len(r["perguntas"]) == 5, r["perguntas"]
        # instalar de novo continua de onde parou
        r = pc.roda()
        assert r["codigo"] == 0 and {n: arvore(pc.inst)[n] for n in DADOS} == {n: antes["GoldTFM/" + n] for n in DADOS} and set(pc.atalhos(pc.mesa)) == MESA | {"Navegador"}


def test_desinstalar_tudo():
    if not so_com_pwsh():
        return
    with Pc() as pc:
        pc.instalada()
        poe(pc.inst, {"endereco_celular.txt": "https://x.ts.net"})
        modelo = os.path.join(pc.usuario, ".cache/huggingface/hub")
        poe(pc.usuario, {"AppData/Roaming/MetaQuotes/Terminal/ABC/MQL5/Experts/OURO_StopAlvo.ex5": "robo",
                         ".cache/huggingface/hub/models--google--timesfm-2.5-200m-pytorch/m.bin": "modelo", ".cache/huggingface/hub/models--outro/m.bin": "de outro programa"})
        antes = arvore(pc.inst)
        # "apagar" sem confirmar com a palavra certa guarda os dados
        r = pc.roda("desinstalar.ps1", de=pc.inst, respostas=["s", "n", "apagar", "n", "n"], preso="/programa.py")
        assert r["codigo"] == 1 and "ficam guardados" in pc.tela and "Não consegui apagar 1 itens" in pc.tela, pc.tela      # arquivo em uso: conta e diz qual
        assert set(arvore(pc.inst)) == set(DADOS) | {"minhas anotacoes.txt", "programa.py"}
        assert ["-Desligar" in c for c in r["chamadas"]] == [True], r["chamadas"]                     # o endereco do celular foi desligado
        shutil.rmtree(pc.inst)
        pc.instalada()
        os.remove(os.path.join(pc.inst, "minhas anotacoes.txt"))
        r = pc.roda("desinstalar.ps1", de=pc.inst, respostas=["s", "n", "APAGAR", "s", "s"])
        assert r["codigo"] == 0 and not os.path.exists(pc.inst), (pc.tela, antes and sorted(arvore(pc.inst))[:5])
        assert [("-Remover" in c and "-SemPerguntas" in c and "instalar_mt5.ps1" in c) for c in r["chamadas"]] == [True]
        assert os.listdir(modelo) == ["models--outro"]


def test_desinstalar_acha_a_pasta_certa():
    if not so_com_pwsh():
        return
    with Pc() as pc:
        antes = arvore(pc.pacote)
        r = pc.roda("desinstalar.ps1", respostas=["s"] * 5)                       # nada instalado
        assert r["codigo"] == 1 and not r["perguntas"] and "Não encontrei" in pc.tela and arvore(pc.pacote) == antes
        pc.instalada()
        r = pc.roda("desinstalar.ps1", respostas=["s"])                           # aberto do pacote extraido: tira o instalado, nao o pacote
        assert r["codigo"] == 0 and arvore(pc.pacote) == antes and set(arvore(pc.inst)) == set(DADOS) | {"minhas anotacoes.txt"}
    with Pc() as pc:                                                              # uma copia de desenvolvimento nunca e apagada
        pc.instalada()
        poe(pc.inst, {".git/HEAD": "x"})
        assert pc.roda("desinstalar.ps1", de=pc.inst, respostas=["s"] * 5)["codigo"] == 1 and os.path.isfile(os.path.join(pc.inst, "app.py"))


def test_formato_e_seguranca_dos_scripts():
    """O Windows traz o PowerShell 5.1: marca UTF-8, quebras CRLF e nada so do PowerShell 7. E nada e fechado ou baixado sem dizer."""
    for nome in SCRIPTS:
        raw = open(os.path.join(ROOT, nome), "rb").read()
        assert raw[:3] == b"\xef\xbb\xbf" and b"\n" not in raw.replace(b"\r\n", b""), nome
        t = raw.decode("utf-8-sig")
        for proibido in ("??", "?.", "-Parallel", "&&", "||", "-AsHashtable", "Get-Error", " ? ", "-SkipHttpErrorCheck", "utf8NoBOM", "::new(", "Stop-Process", "taskkill", ".Kill("):
            assert proibido not in t, (nome, proibido)
    for bat in ("INSTALAR.bat", "DESINSTALAR.bat", "INSTALAR_VOZ.bat", "run.bat", "CONFIGURAR_MT5.bat"):
        b = open(os.path.join(ROOT, bat), "rb").read()
        assert all(x < 128 for x in b) and b.startswith(b"@echo off\r\n") and b"\n" not in b.replace(b"\r\n", b""), bat
    b = open(os.path.join(ROOT, "DESINSTALAR.bat"), encoding="ascii").read()
    assert 'start "Desinstalar o Gold TFM" /d "%TEMP%" powershell' in b                               # roda fora da pasta que vai ser apagada
    for bat, rotulos in (("DESINSTALAR.bat", ("falta",)), ("INSTALAR.bat", ("semzip",))):
        t = open(os.path.join(ROOT, bat), encoding="ascii").read()
        assert all("\n:%s\n" % r in t and "goto :%s" % r in t for r in rotulos)


if __name__ == "__main__":
    if sys.argv[1:] == ["lista"]:
        open(os.path.join(ROOT, "arquivos.txt"), "a").close()                     # a propria lista tambem vai no pacote
        nomes = do_pacote()
        with open(os.path.join(ROOT, "arquivos.txt"), "w", encoding="ascii", newline="\n") as f:
            f.write("\n".join(n.replace("/", "\\") for n in nomes) + "\n")
        print("%d arquivos" % len(nomes))
        sys.exit(0)
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print("%d testes passaram" % len(tests))
