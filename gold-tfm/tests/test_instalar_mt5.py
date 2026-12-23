"""Testes do instalador unico do MetaTrader 5 (mt5/instalar_mt5.ps1).

    python tests/test_instalar_mt5.py

Roda o instalador de verdade no PowerShell (pwsh), com um Windows e um terminal de mentira (tests/windows_falso.ps1): o script
OURO_Configurar que ele manda rodar e o arquivo .mq5 de verdade, no simulador. Confere a copia de seguranca, o que muda e o que
fica nos graficos, o robo num grafico que continua depois de reiniciar, o relatorio, o desfazer e cada jeito de dar errado.
Sem pwsh ou sem compilador C++, os testes sao pulados.
"""
import concurrent.futures
import glob
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import mt5_grafico  # noqa: E402
import mt5bridge  # noqa: E402

PWSH = shutil.which("pwsh") or next((p for p in ("/opt/pwsh-tool/pwsh",) if os.path.exists(p)), None)
PECAS = {"OURO_Leitura_IA": "Indicators/GoldTFM", "OURO_Configurar": "Scripts/GoldTFM", "OURO_StopAlvo": "Experts",
         "OURO_Scalper8": "Experts", "OURO_Remover_Marcacoes": "Scripts"}
AGORA = int(time.time())
CINCO = ["15m", "1h", "1m", "4h", "5m"]
PS1 = open(os.path.join(ROOT, "mt5", "instalar_mt5.ps1"), encoding="utf-8-sig").read()
BLOCO = "<expert>\r\nname=%s\r\npath=Experts\\%s.ex5\r\nexpertmode=5\r\n</expert>\r\n"


def pronto():
    if not PWSH or os.name != "posix" or not mt5_grafico.compiler():
        print("      (pulado: sem PowerShell (pwsh), sem compilador C++ ou fora de um sistema POSIX)")
        return False
    return True


def chr_(ident, simbolo="GOLD", tipo=0, tam=5, objetos=(), indicadores=(), robo="", extra="", props="cor_fundo=0\r\nmodo=0\r\ngrade=1\r\n"):
    """Um grafico salvo no formato texto do MetaTrader 5 (so os campos usados aqui)."""
    ind = "".join("<indicator>\r\nname=Custom Indicator\r\npath=Indicators\\%s.ex5\r\nshort=%s\r\n</indicator>\r\n" % (n.replace(" ", "_"), n)
                  for n in indicadores)
    obj = "".join("<object>\r\ntype=1\r\nname=%s\r\n</object>\r\n" % n for n in objetos)
    return ("<chart>\r\nid=%d\r\nsymbol=%s\r\ndescription=%s\r\nperiod_type=%d\r\nperiod_size=%d\r\n%s%s<window>\r\nheight=100.000000\r\n%s%s%s</window>\r\n"
            "</chart>\r\n" % (ident, simbolo, simbolo, tipo, tam, props, BLOCO % (robo, robo) if robo else "", ind, obj, extra))


def grava16(caminho, texto):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "wb") as f:
        f.write(b"\xff\xfe" + texto.encode("utf-16-le"))


def le16(caminho):
    raw = open(caminho, "rb").read()
    assert raw[:2] == b"\xff\xfe", "%s perdeu a marca UTF-16" % caminho
    return raw[2:].decode("utf-16-le")


def arvore(pasta):
    out = {}
    for d, _, nomes in os.walk(pasta):
        for n in nomes:
            p = os.path.join(d, n)
            out[os.path.relpath(p, pasta)] = hashlib.md5(open(p, "rb").read()).hexdigest()
    return out


SAUDE = {"itens": [{"n": n, "id": "x%d" % n, "titulo": "Verificação %d" % n, "estado": "ok", "texto": "Medido agora & certo", "prova": ""}
                   for n in range(1, 15)], "resumo": {}}
MEUS = {"chart01.chr": chr_(11, objetos=["minha tendência"], indicadores=["Moving Average(9)"]),
        "chart02.chr": chr_(12, "EURUSD", 1, 1, objetos=["linha do euro"])}


class PC:
    """Um computador de mentira com o MetaTrader 5 da ActivTrades. roda() chama o instalador e guarda o que aconteceu."""

    def __init__(self, graficos=None, modelos=("default", "MEU MODELO"), instalacao="ActivTrades MetaTrader 5", editor=True, terminal=True):
        self.base = tempfile.mkdtemp()
        self.inst = os.path.join(self.base, "Program Files", instalacao)
        self.raiz = os.path.join(self.base, "AppData", "MetaQuotes", "Terminal")
        self.dados = os.path.join(self.raiz, "ABCDEF0123")
        self.docs = os.path.join(self.base, "Documentos", "Gold TFM - MetaTrader 5")
        self.programdata = os.path.join(self.base, "ProgramData")
        for p in (self.inst, self.programdata, self.raiz):
            os.makedirs(p)
        if terminal:
            self.novo_terminal(self.inst, self.dados, editor)
            self.perfil = os.path.join(self.dados, "MQL5", "Profiles", "Charts", "Meu perfil")
            for nome, texto in (MEUS if graficos is None else graficos).items():
                grava16(os.path.join(self.perfil, nome), texto)
            grava16(os.path.join(self.dados, "MQL5", "Profiles", "Charts", "Default", "chart01.chr"), chr_(5, "USDJPY"))
            for m in modelos:
                grava16(os.path.join(self.dados, "MQL5", "Profiles", "Templates", m + ".tpl"), "<chart>\r\ncor_fundo=1193046\r\n<window>\r\n</window>\r\n</chart>\r\n")
            grava16(os.path.join(self.dados, "config", "common.ini"), "[Common]\r\nLogin=0\r\n[Charts]\r\nProfileLast=Meu perfil\r\n")

    def novo_terminal(self, inst, dados, editor=True):
        os.makedirs(inst, exist_ok=True)
        for nome in ["terminal64.exe"] + (["metaeditor64.exe"] if editor else []):
            open(os.path.join(inst, nome), "w").close()
        os.makedirs(os.path.join(dados, "MQL5"), exist_ok=True)
        grava16(os.path.join(dados, "origin.txt"), inst)

    def roda(self, **troca):
        c = dict(exe=os.path.join(self.inst, "terminal64.exe"), dados=self.dados, raiz=self.raiz, documentos=self.docs, programdata=self.programdata,
                 usuario=self.base, agora=AGORA, aberto=True, answers=["S"], simbolos="EURUSD,XAUEUR,GOLD,SILVER", fecha="obedece", script="normal",
                 painel="aberto", saude=SAUDE, algo=True, conta=True, ids_diferentes=0, python=sys.executable,
                 exe_script=mt5_grafico.compilar("OURO_Configurar.mq5", (), True))
        c.update(troca)
        arq = os.path.join(tempfile.mkdtemp(dir=self.base), "cenario.json")
        with open(arq, "w", encoding="utf-8") as f:
            json.dump(c, f)
        r = subprocess.run([PWSH, "-NoProfile", "-NonInteractive", "-File", os.path.join(HERE, "windows_falso.ps1"), "-Opcoes", arq],
                           capture_output=True, text=True, encoding="utf-8", timeout=180)
        assert "###RESULTADO###" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]
        self.fim = json.loads(r.stdout.split("###RESULTADO###")[1])
        self.tela = "\n".join(self.fim["linhas"])
        self.pasta = self.fim["pasta"]
        self.html = self.relatorio()
        assert self.fim["erros"] == [], self.fim["erros"]
        return self

    def relatorio(self):
        p = os.path.join(self.pasta or "", "relatorio.html")
        return html.unescape(open(p, encoding="utf-8-sig").read()) if self.pasta and os.path.exists(p) else ""

    def graficos(self):
        """Graficos salvos no perfil em uso: [(simbolo, periodo, robo, texto)]."""
        out = []
        for f in sorted(glob.glob(os.path.join(self.perfil, "*.chr"))):
            t = le16(f)
            tipo, tam = re.search(r"(?m)^period_type=(\d+)", t).group(1), re.search(r"(?m)^period_size=(\d+)", t).group(1)
            robo = re.search(r"(?s)<expert>.*?name=(\w+)", t)
            out.append((re.search(r"(?m)^symbol=(\S+)", t).group(1), tam + "mh"[int(tipo)], robo.group(1) if robo else "", t))
        return out

    def do_ouro(self):
        return {g[1]: g for g in self.graficos() if g[0] == "GOLD"}


_prontos = {}
CENARIOS = {
    "tudo certo": (dict(), dict()),
    "desligado no comeco": (dict(graficos={}, modelos=()), dict(aberto=False)),
    "outro robo no M5": (dict(graficos={"chart01.chr": chr_(11, robo="MeuRobo")}), dict()),
    "robo ja esta la": (dict(graficos={"chart01.chr": chr_(11), "chart02.chr": chr_(12, tipo=1, tam=1, robo="OURO_StopAlvo")}), dict()),
    "terminal recusa o grafico mexido": (dict(), dict(rejeita_robo=True)),
    "ids que nao batem": (dict(), dict(ids_diferentes=7000)),
    "algo trading ligado depois": (dict(), dict(algo=False, liga_algo_em=150)),
    "algo trading nunca": (dict(), dict(algo=False)),
    "sem conta": (dict(), dict(conta=False)),
    "script so sem o robo": (dict(), dict(script="so sem robo")),
    "script nunca": (dict(), dict(script="nunca")),
    "robo nao liga": (dict(), dict(robo_nao_liga=True)),
    "indicador nao compila": (dict(), dict(nao_compila=["OURO_Leitura_IA.mq5"])),
    "robo nao compila": (dict(), dict(nao_compila=["OURO_StopAlvo.mq5"])),
    "fecha a mao": (dict(), dict(fecha="a mao")),
    "nao fecha": (dict(), dict(fecha="nunca")),
    "resposta nao": (dict(), dict(answers=["n"])),
    "sem metaeditor": (dict(editor=False), dict()),
    "sem metatrader": (dict(terminal=False), dict(aberto=False)),
    "h4 nao abre": (dict(), dict(falhas=["ChartOpen 4h"])),
    "corretora com XAUUSD": (dict(graficos={"chart01.chr": chr_(11, "EURUSD")}), dict(simbolos="EURUSD,XAUUSD")),
    "sem ouro na corretora": (dict(graficos={"chart01.chr": chr_(11, "EURUSD")}), dict(simbolos="EURUSD,SILVER")),
    "painel fechado": (dict(), dict(painel="fechado")),
    "painel antigo": (dict(), dict(painel="antigo")),
    "sem o robo, a pedido": (dict(), dict(sem_robo=True)),
    "marcacoes antigas": (dict(graficos={"chart01.chr": chr_(11, objetos=["GTFM_alvo_1", "Horizontal Line 25612"], indicadores=["GoldTFM\\OURO_Marcacoes", "Moving Average(9)"])}),
                          dict()),
}


def rodadas():
    """Roda todos os cenarios de uma vez, quatro por vez (cada um leva perto de 2 segundos)."""
    if not _prontos:
        mt5_grafico.compilar("OURO_Configurar.mq5", (), True)

        def um(nome):
            montar, rodar = CENARIOS[nome]
            pc = PC(**montar)
            pc.antes = arvore(pc.base) if os.path.isdir(pc.base) else {}
            return nome, pc.roda(**rodar)

        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            _prontos.update(pool.map(um, CENARIOS))
    return _prontos


def test_tudo_certo():
    if not pronto():
        return
    pc = rodadas()["tudo certo"]
    f = pc.fim
    assert f["codigo"] == 0 and f["falta"] == [] and "Tudo instalado e conferido depois de reabrir" in pc.tela, pc.tela
    # uma pergunta so; fecha, roda o script, fecha para salvar e reabre do jeito normal
    assert len(f["prompts"]) == 1 and [e for e in f["events"] if not e.startswith("compila")] == ["fecha", "abre", "script", "fecha", "abre"]
    assert f["launches"][0].startswith("/config:") and f["launches"][1] == "" and f["segundos"] < 240
    assert sorted(e[8:-4] for e in f["events"] if e.startswith("compila")) == sorted(PECAS)
    assert f["inis"] == ["[Experts]\r\nAllowLiveTrading=1\r\nEnabled=1\r\n[StartUp]\r\nScript=GoldTFM\\OURO_Configurar\r\nExpert=OURO_StopAlvo\r\nSymbol=GOLD\r\nPeriod=M2\r\n"]
    for nome, pasta in PECAS.items():
        for ext in (".mq5", ".ex5"):
            assert os.path.exists(os.path.join(pc.dados, "MQL5", pasta, nome + ext)), nome
    # os cinco graficos do ouro no perfil do usuario; o robo no M5; o que era dele ficou
    ouro = pc.do_ouro()
    assert sorted(ouro) == CINCO and len(pc.graficos()) == 6 and [k for k, g in ouro.items() if g[2]] == ["5m"]
    assert "minha tendência" in ouro["5m"][3] and "short=Moving Average(9)" in ouro["5m"][3] and "short=OURO Leitura IA" in ouro["5m"][3]
    assert "expertmode=5" in ouro["5m"][3] and "DistanciaStop=15.0" in ouro["5m"][3]                 # o trecho que o proprio terminal gravou
    euro = next(g for g in pc.graficos() if g[0] == "EURUSD")[3]
    assert "linha do euro" in euro and "OURO Leitura IA" not in euro
    assert "Robô de stop e alvo LIGADO no gráfico GOLD M5" in pc.tela and "Verificações do sistema: 14 de 14 certas" in pc.tela
    # modelos: o do usuario igual byte a byte, o novo salvo, o padrao antigo guardado e nenhum provisorio esquecido
    modelos = os.path.join(pc.dados, "MQL5", "Profiles", "Templates")
    assert sorted(os.listdir(modelos)) == ["MEU MODELO.tpl", "XAUUSD_OPERACAO_LIMPA.tpl", "default-original.tpl", "default.tpl"]
    assert arvore(modelos)["MEU MODELO.tpl"] == pc.antes[os.path.relpath(os.path.join(modelos, "MEU MODELO.tpl"), pc.base)]
    assert os.listdir(pc.programdata) == ["GoldTFM"] and not os.listdir(os.path.join(pc.programdata, "GoldTFM"))   # nada sobrando
    assert not os.path.exists(os.path.join(pc.dados, "MQL5", "Files", "GoldTFM", "pedido.txt"))


def test_pasta_do_relatorio():
    """Copia de seguranca igual ao que existia, modelo novo, fotos, registro com antes e depois e o relatorio aberto no fim."""
    if not pronto():
        return
    pc = rodadas()["tudo certo"]
    guardado = os.path.join(pc.pasta, "copia-de-seguranca", "Profiles")           # os graficos, como o terminal os gravou ao fechar
    copia = arvore(guardado)
    raiz = os.path.relpath(os.path.join(pc.dados, "MQL5", "Profiles"), pc.base) + os.sep
    assert sorted(copia) == sorted(k[len(raiz):] for k in pc.antes if k.startswith(raiz)) and len(copia) == 5
    assert all(copia[k] == pc.antes[raiz + k] for k in copia if k.endswith(".tpl"))
    m5 = le16(os.path.join(guardado, "Charts", "Meu perfil", "chart01.chr"))
    assert "minha tendência" in m5 and "cor_fundo=0\r\n" in m5 and "OURO" not in m5
    assert os.path.exists(os.path.join(pc.pasta, "XAUUSD_OPERACAO_LIMPA.tpl"))
    assert sorted(os.listdir(os.path.join(pc.pasta, "telas"))) == ["GOLD_%s.png" % p for p in ("H1", "H4", "M1", "M15", "M5")]
    assert pc.fim["abertos"] == [os.path.join(pc.pasta, "relatorio.html")]
    for trecho in ('<section class="resumo ok">Tudo instalado', "As 14 verificações do sistema", "Medido agora & certo", 'src="telas/GOLD_M5.png"',
                   "grade: 1 -> 0", "cor do fundo: 0,0,0 -> 255,255,255", "robô OURO_StopAlvo colocado neste gráfico", "DESFAZER_NO_MT5.bat", "\u2713 certo"):
        assert trecho in pc.html, trecho
    assert "Medido agora &amp; certo" in open(os.path.join(pc.pasta, "relatorio.html"), encoding="utf-8-sig").read()      # texto nunca vira HTML
    assert "Falta você fazer" not in pc.html
    registro = open(os.path.join(pc.pasta, "registro.txt"), encoding="utf-8-sig").read()
    assert "M5: grade: 1 -> 0" in registro and "arquivos: MQL5\\Experts\\OURO_StopAlvo: arquivo novo" in registro and "[ok] Cópia de segurança feita: 2 modelos, 3 gráficos" in registro


def test_terminal_novo_e_fechado():
    if not pronto():
        return
    pc = rodadas()["desligado no comeco"]
    assert pc.fim["codigo"] == 0 and [e for e in pc.fim["events"] if not e.startswith("compila")] == ["abre", "script", "fecha", "abre"]
    assert sorted(pc.do_ouro()) == CINCO and pc.do_ouro()["5m"][2] == "OURO_StopAlvo" and "Expert=OURO_StopAlvo\r\nSymbol=GOLD" in pc.fim["inis"][0]


def test_robo_num_grafico_que_fica_salvo():
    """O defeito da 2.0.1: o robo ia para o grafico do [StartUp], que o MetaTrader nao guarda, e sumia ao reiniciar."""
    if not pronto():
        return
    r = rodadas()
    pc = r["outro robo no M5"]                                                 # o robo do usuario fica no M5; o nosso vai para o M15
    robos = {k: g[2] for k, g in pc.do_ouro().items() if g[2]}
    assert robos == {"5m": "MeuRobo", "15m": "OURO_StopAlvo"} and "LIGADO no gráfico GOLD M15" in pc.tela and pc.fim["codigo"] == 0
    pc = r["robo ja esta la"]                                                  # nao poe um segundo
    assert {k: g[2] for k, g in pc.do_ouro().items() if g[2]} == {"1h": "OURO_StopAlvo"} and "Expert=" not in pc.fim["inis"][0]
    assert "já estava num gráfico do ouro" in pc.tela and "robo;0" in pc.fim["pedidos"][0]
    pc = r["ids que nao batem"]                                                # sem o numero do grafico, acha pelo simbolo e periodo
    assert pc.do_ouro()["5m"][2] == "OURO_StopAlvo" and pc.fim["codigo"] == 0
    pc = r["terminal recusa o grafico mexido"]                                 # volta o grafico como estava e pede o passo a mao
    assert pc.fim["codigo"] == 1 and "M5 não voltou com o robô: ponho de volta como estava" in pc.tela
    assert sorted(pc.do_ouro()) == CINCO and not any(g[2] for g in pc.graficos()) and "minha tendência" in pc.do_ouro()["5m"][3]
    assert any("arraste OURO_StopAlvo" in x for x in pc.fim["falta"]) and "ficam SEM stop automático" in pc.tela
    pc = r["robo nao liga"]
    assert pc.fim["codigo"] == 1 and any("arraste OURO_StopAlvo" in x for x in pc.fim["falta"]) and sorted(pc.do_ouro()) == CINCO
    pc = r["sem o robo, a pedido"]
    assert pc.fim["codigo"] == 0 and not any(g[2] for g in pc.graficos()) and "Expert=" not in pc.fim["inis"][0]


def test_robo_so_e_dado_como_ligado_com_sinal_de_vida():
    if not pronto():
        return
    r = rodadas()
    pc = r["algo trading ligado depois"]
    assert "clique no botão Algo Trading" in pc.tela and "LIGADO no gráfico" in pc.tela and pc.fim["codigo"] == 0
    pc = r["algo trading nunca"]
    assert "LIGADO" not in pc.tela and pc.fim["codigo"] == 1 and any("Algo Trading" in x and "sem stop automático" in x for x in pc.fim["falta"])
    assert '<section class="resumo aviso">Instalado, com pendências' in pc.html and "Falta você fazer" in pc.html
    pc = r["sem conta"]
    assert "LIGADO" not in pc.tela and any("Login da Conta" in x for x in pc.fim["falta"])


def test_script_que_nao_responde():
    if not pronto():
        return
    r = rodadas()
    pc = r["script so sem o robo"]                                             # segunda tentativa sem o robo: os graficos entram
    assert len(pc.fim["inis"]) == 2 and "Expert=" not in pc.fim["inis"][1] and sorted(pc.do_ouro()) == CINCO
    assert pc.fim["codigo"] == 1 and any("arraste OURO_StopAlvo" in x for x in pc.fim["falta"])
    pc = r["script nunca"]
    assert pc.fim["codigo"] == 1 and "os gráficos ficaram como estavam" in pc.tela and '<section class="resumo falha">' in pc.html
    assert any("dois cliques em OURO_Configurar" in x for x in pc.fim["falta"]) and len(pc.do_ouro()) == 1


def test_compilacao_que_falha():
    if not pronto():
        return
    r = rodadas()
    pc = r["indicador nao compila"]                                            # para antes de tocar nos graficos e reabre o programa
    perfis = os.path.relpath(os.path.join(pc.dados, "MQL5", "Profiles"), pc.base)
    depois = {k: v for k, v in arvore(pc.base).items() if k.startswith(perfis) and not k.endswith(".dele")}
    assert pc.fim["codigo"] == 1 and "OURO_Leitura_IA NÃO compilou" in pc.tela and "error 165" in pc.tela and "script" not in pc.fim["events"]
    assert len(depois) == 5 and pc.fim["launches"] == [""] and pc.fim["procs"]
    registro = open(os.path.join(pc.pasta, "registro.txt"), encoding="utf-8-sig").read()
    assert "--- MetaEditor: OURO_Leitura_IA" in registro and "undeclared identifier" in registro
    pc = r["robo nao compila"]                                                 # os graficos seguem; avisa que as ordens ficam sem stop
    assert sorted(pc.do_ouro()) == CINCO and pc.fim["codigo"] == 1 and any("não compilou" in x and "à mão" in x for x in pc.fim["falta"])


def test_nada_muda_sem_licenca_ou_sem_como():
    if not pronto():
        return
    r = rodadas()
    for nome, trecho in (("resposta nao", "não mexi em nada"), ("nao fecha", "continua aberto, então não mudei nada"),
                         ("sem metaeditor", "Não encontrei o MetaEditor"), ("sem metatrader", "Não encontrei o MetaTrader 5")):
        pc = r[nome]
        depois = {k: v for k, v in arvore(pc.base).items() if not k.startswith("tmp")}
        assert pc.fim["codigo"] == 1 and trecho in pc.tela and depois == {k: v for k, v in pc.antes.items() if not k.startswith("tmp")}, nome
        assert not pc.pasta and not pc.fim["abertos"], nome
    pc = r["fecha a mao"]                                                      # o usuario fechou no X: continua sozinho
    assert "Feche você o MetaTrader 5" in pc.tela and pc.fim["codigo"] == 0


def test_partes_que_faltam_sao_contadas():
    if not pronto():
        return
    r = rodadas()
    pc = r["h4 nao abre"]
    assert pc.fim["codigo"] == 1 and "Não consegui abrir: H4" in pc.tela and "não responderam H4" in pc.tela and "Tudo instalado" not in pc.html
    pc = r["corretora com XAUUSD"]                                             # sem grafico do ouro e com outro nome: segunda tentativa sem simbolo
    assert "Symbol=GOLD" in pc.fim["inis"][0] and "Symbol=" not in pc.fim["inis"][1] and "Gráficos do ouro (XAUUSD) abertos no padrão" in pc.tela
    assert "simbolo;\r\nprovisorio;\r\nfechar;0" in pc.fim["pedidos"][1]
    pc = r["sem ouro na corretora"]
    assert pc.fim["codigo"] == 1 and "nao encontrei o ouro" in pc.tela and not any("OURO Leitura IA" in g[3] for g in pc.graficos())
    pc = r["painel fechado"]
    assert any("instale o Gold TFM" in x for x in pc.fim["falta"]) and "14 verificações" not in pc.html
    pc = r["painel antigo"]
    assert any("Atualize o Gold TFM com o INSTALAR.bat" in x for x in pc.fim["falta"])


def test_marcacoes_antigas_saem_dos_graficos():
    if not pronto():
        return
    pc = rodadas()["marcacoes antigas"]
    t = pc.do_ouro()["5m"][3]
    assert "OURO_Marcacoes" not in t and "GTFM_alvo_1" not in t and "Horizontal Line 25612" in t and "Moving Average(9)" in t
    assert "Marcações antigas do Gold TFM retiradas dos gráficos: 2" in pc.tela and t.count("<indicator>") == t.count("</indicator>") == 2


def test_de_novo_e_desfazer():
    """Rodar de novo nao duplica nada; desfazer devolve os arquivos iguais, byte a byte."""
    if not pronto():
        return
    pc = PC()
    antes = arvore(os.path.join(pc.dados, "MQL5", "Profiles"))
    pc.roda(aberto=False)
    primeira = pc.pasta
    pc.roda()                                                                  # o terminal que ficou aberto na primeira
    assert pc.fim["codigo"] == 0 and sorted(pc.do_ouro()) == CINCO and len(pc.graficos()) == 6 and pc.pasta != primeira
    assert [g[2] for g in pc.graficos() if g[2]] == ["OURO_StopAlvo"] and "já estava num gráfico do ouro" in pc.tela and "Todos já existiam" in pc.tela
    assert "2 modelos" not in pc.tela and "5 arquivos do Gold TFM" not in pc.tela and "10 arquivos do Gold TFM que já estavam lá" in pc.tela
    # desfazer: escolhe a copia mais antiga
    pc.roda(restaurar=True, answers=["2", "S"])
    assert pc.fim["codigo"] == 0 and arvore(os.path.join(pc.dados, "MQL5", "Profiles")) == antes and pc.fim["launches"] == [""]
    assert "ficam SEM stop automático" in pc.tela and len(os.listdir(pc.docs)) == 3
    guardado = arvore(os.path.join(pc.pasta, "copia-de-seguranca", "Profiles"))
    assert any("XAUUSD_OPERACAO_LIMPA.tpl" in k for k in guardado)                # o que havia antes de desfazer tambem fica guardado
    # sem copia, numero errado ou resposta "n": nada muda
    agora = arvore(pc.dados)
    pc.roda(restaurar=True, answers=["9"])
    assert pc.fim["codigo"] == 1 and "fora da lista" in pc.tela and arvore(pc.dados) == agora
    pc.roda(restaurar=True, answers=["1", "n"])
    assert pc.fim["codigo"] == 1 and arvore(pc.dados) == agora
    vazio = PC()
    vazio.roda(restaurar=True)
    assert vazio.fim["codigo"] == 1 and "Não há cópia de segurança" in vazio.tela


def test_tirar_do_metatrader():
    """O desinstalador tira o indicador, os scripts e os robos do Gold TFM; graficos, modelos, desenhos e outros robos ficam."""
    if not pronto():
        return
    pc = PC(graficos=dict(MEUS, **{"chart09.chr": chr_(19, "GOLD", 1, 24, robo="MeuRobo", indicadores=["RSI(14)"])}))
    mql5 = os.path.join(pc.dados, "MQL5")
    vazio = arvore(pc.dados)
    pc.roda(aberto=False, remover=True)
    assert pc.fim["codigo"] == 0 and "Não há nada do Gold TFM" in pc.tela and not pc.fim["prompts"] and arvore(pc.dados) == vazio
    pc.roda()
    for nome in ("Files/GoldTFM/avisos.txt", "Files/GoldTFM/aviso_1.wav", "Images/GoldTFM/marca_100.bmp", "Files/do usuario.txt", "Experts/MeuRobo.ex5", "Indicators/OURO_Medias.ex5"):
        os.makedirs(os.path.dirname(os.path.join(mql5, nome)), exist_ok=True)
        with open(os.path.join(mql5, nome), "w") as f:
            f.write("x")
    m15 = next(f for f in glob.glob(os.path.join(pc.perfil, "*.chr")) if "period_size=15" in le16(f))
    grava16(m15, le16(m15).replace("</window>", "<object>\r\ntype=1\r\nname=XAUIA_P_fundo\r\n</object>\r\n<object>\r\ntype=1\r\nname=Meu XAUIA_ alvo\r\n</object>\r\n</window>", 1))
    antes, eram = arvore(pc.dados), {g[:2]: g for g in pc.graficos()}
    # resposta nao, ou um MetaTrader 5 que nao fecha: nada muda
    pc.roda(remover=True, answers=["n"])
    assert pc.fim["codigo"] == 1 and arvore(pc.dados) == antes and "SEM stop e alvo automáticos" in pc.tela
    pc.roda(remover=True, sem_perguntas=True, fecha="nunca")
    assert pc.fim["codigo"] == 1 and arvore(pc.dados) == antes and "Continua aberto" in pc.tela and "Parte do Gold TFM continua" in pc.html
    pc.roda(remover=True, sem_perguntas=True)
    f = pc.fim
    assert f["codigo"] == 0 and f["events"] == ["fecha", "abre"] and f["launches"] == [""], (f["codigo"], f["events"], f["launches"], pc.tela)
    depois = arvore(pc.dados)
    sobra = [k for k in depois if re.search(r"GoldTFM|OURO_", k)]
    assert not sobra and not os.path.exists(os.path.join(mql5, "Indicators", "GoldTFM")) and not os.path.exists(os.path.join(mql5, "Scripts", "GoldTFM")), sobra
    assert all(os.path.join("MQL5", *n.split("/")) in depois for n in ("Files/do usuario.txt", "Experts/MeuRobo.ex5"))
    sao = {g[:2]: g for g in pc.graficos()}
    assert set(sao) == set(eram) and len(sao) == len(eram)
    assert {k: g[2] for k, g in sao.items() if g[2]} == {("GOLD", "24h"): "MeuRobo"} and sao[("GOLD", "24h")][3] != "" and "short=RSI(14)" in sao[("GOLD", "24h")][3]
    for k, g in sao.items():
        assert "Leitura" not in g[3] and "OURO_" not in g[3] and "name=XAUIA_" not in g[3] and g[3].count("<window>") == eram[k][3].count("<window>"), k
    assert "minha tendência" in sao[("GOLD", "5m")][3] and "short=Moving Average(9)" in sao[("GOLD", "5m")][3] and "name=Meu XAUIA_ alvo" in sao[("GOLD", "15m")][3]
    iguais = [k for k in antes if re.search(r"MEU MODELO|USDJPY|Default.chart01|default-original", k)]
    assert len(iguais) >= 3 and all(antes[k] == depois[k] for k in iguais)
    limpo = le16(os.path.join(mql5, "Profiles", "Templates", "XAUUSD_OPERACAO_LIMPA.tpl"))
    assert "Leitura" not in limpo and "<window>" in limpo                                                # o padrao de cores continua, sem o indicador
    copia = arvore(os.path.join(pc.pasta, "copia-de-seguranca"))
    assert sum("OURO_" in k for k in copia) >= 10 and any("chart01.chr" in k for k in copia) and "saiu do MetaTrader 5" in pc.html
    # o desfazer devolve os graficos de antes da retirada
    pc.roda(restaurar=True, answers=["1", "S"])
    def sem_id(t):                                                             # o numero do grafico e o terminal de mentira que da
        return re.sub(r"(?m)^id=\d+", "", t)
    assert pc.fim["codigo"] == 0 and {g[:2]: sem_id(g[3]) for g in pc.graficos()} == {k: sem_id(g[3]) for k, g in eram.items()}


def test_relatorio_tem_a_marca():
    if not pronto():
        return
    pc = rodadas()["tudo certo"]
    oficial = open(os.path.join(ROOT, "static", "marca", "janela_200.png"), "rb").read()
    assert open(os.path.join(pc.pasta, "marca.png"), "rb").read() == oficial and '<header><div><img src="marca.png" alt="Gold TFM"><span>CANCIAN</span>' in pc.html
    assert "http" not in re.sub(r"<[^>]*>|http://127\.0\.0\.1:8765\S*", " ", pc.html[:pc.html.index("<main>")])     # nada vem da internet
    sozinho = os.path.join(pc.base, "so a pasta do MT5")                                              # o GoldTFM-MT5.zip sem a imagem: a marca em texto
    shutil.copytree(os.path.join(ROOT, "mt5"), sozinho)
    outro = PC()
    outro.roda(pacote=sozinho)
    assert "<b>GOLD TFM</b><span>CANCIAN</span>" in outro.html and not os.path.exists(os.path.join(outro.pasta, "marca.png"))


def test_mais_de_um_metatrader():
    if not pronto():
        return
    pc = PC()
    pc.novo_terminal(os.path.join(pc.base, "Program Files", "MetaTrader 5"), os.path.join(pc.raiz, "FFFF"))
    pc.roda(aberto=False)
    assert "ActivTrades MetaTrader 5" in pc.tela and len(pc.fim["prompts"]) == 1                       # o da ActivTrades tem preferencia
    outro = PC(instalacao="Corretora A MetaTrader 5")
    outro.novo_terminal(os.path.join(outro.base, "Program Files", "Corretora B MetaTrader 5"), os.path.join(outro.raiz, "0000"))
    outro.roda(aberto=False, answers=["x", "2", "S"])
    assert "Digite o número" in outro.fim["prompts"][0] and "[ok] MetaTrader 5: " + outro.inst in outro.tela and outro.fim["codigo"] == 0
    outro.roda(aberto=False, answers=["x", "9", ""])
    assert outro.fim["codigo"] == 1 and "Sem saber qual é o MetaTrader 5" in outro.tela


def test_faltam_arquivos_ao_lado():
    if not pronto():
        return
    pc = PC()
    pacote = os.path.join(pc.base, "aberto de dentro do zip")
    os.makedirs(pacote)
    pc.roda(pacote=pacote)
    assert pc.fim["codigo"] == 1 and "Faltam arquivos ao lado do instalador" in pc.tela and "Extraia o .zip inteiro" in pc.tela and pc.fim["events"] == []


def test_combina_com_o_script_e_com_o_indicador():
    """Os campos trocados entre o instalador, o script, o indicador e o robo sao os mesmos dos dois lados."""
    script = open(os.path.join(ROOT, "mt5", "OURO_Configurar.mq5"), encoding="ascii").read()
    pede = set(re.findall(r"\('(\w+);'", PS1[PS1.index("function New-RequestText"):PS1.index("function Read-Result")]))
    assert pede == set(re.findall(r'f\[0\] == "(\w+)"', script[:script.index("GoldScore")])) == {"token", "utc", "simbolo", "provisorio", "fechar", "robo", "programa"}
    grava = set(re.findall(r't \+= "(\w+);', script))
    assert set(re.findall(r"\$r\['(\w+)'\]", PS1[PS1.index("function Show-Result"):PS1.index("function Read-Robo")])) <= grava
    assert '#define TPL_ROBO    "%s"' % re.search(r"ModeloRobo = '([^']+)'", PS1).group(1) in script
    assert "$script:Modelo = 'XAUUSD_OPERACAO_LIMPA'" in PS1 and '#define TPL_LIMPO   "XAUUSD_OPERACAO_LIMPA"' in script
    nomes = [k for k, _ in mt5bridge.RETURN_FIELDS]
    for campo, i in (("visible", 5), ("selftest", 10), ("error", 11), ("standard", 23), ("symbol", 24)):
        assert nomes.index(campo) + 1 == i and "$p[%d]" % i in PS1, campo
    robo = open(os.path.join(ROOT, "mt5", "OURO_StopAlvo.mq5"), encoding="ascii").read()
    assert "robo_stopalvo.txt" in robo and all('"%s;' % k in robo for k in ("utc", "ligado", "impede", "segundos", "stop", "alvo"))
    assert set(re.findall(r'return "(\w*)";', robo[robo.index("string Impedimento"):robo.index("void SinalDeVida")])) == {"", "conectando", "algo", "robo", "conta"}


def test_compativel_com_o_windows_powershell_5_1():
    """O Windows traz o PowerShell 5.1: nada de recursos so do PowerShell 7, e os arquivos com a marca e as quebras certas."""
    raw = open(os.path.join(ROOT, "mt5", "instalar_mt5.ps1"), "rb").read()
    assert raw[:3] == b"\xef\xbb\xbf" and b"\n" not in raw.replace(b"\r\n", b"")
    for proibido in ("??", "?.", "-Parallel", "&&", "||", "-AsHashtable", "Get-Error", " ? ", "-SkipHttpErrorCheck", "utf8NoBOM", "::new("):
        assert proibido not in PS1, proibido
    for bat in ("INSTALAR_NO_MT5.bat", "DESFAZER_NO_MT5.bat"):
        b = open(os.path.join(ROOT, "mt5", bat), "rb").read()
        assert all(x < 128 for x in b) and b.startswith(b"@echo off\r\n") and b"-ExecutionPolicy Bypass" in b and b"\n" not in b.replace(b"\r\n", b"")
    assert b"-Restaurar" in open(os.path.join(ROOT, "mt5", "DESFAZER_NO_MT5.bat"), "rb").read()


def test_nao_pede_senha_nem_forca_o_fechamento():
    for proibido in ("Stop-Process", "taskkill", ".Kill(", "password", "accounts.dat", "ACCOUNT_"):
        assert proibido.lower() not in PS1.lower(), proibido
    assert "Invoke-WebRequest" in PS1 and PS1.count("http://") == 1 and "http://127.0.0.1:8765" in PS1        # so fala com o proprio computador
    assert PS1.count("Remove-Item") == PS1.count("Remove-Item -LiteralPath")


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
