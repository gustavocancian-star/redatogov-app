"""Executa os robos do Gold TFM num MetaTrader 5 SIMULADO e confere as decisoes deles.

    python tests/test_robo_simulado.py

O .mq5 de verdade e traduzido para C++ (test_mq5_syntax.py), junta com mt5_simulado.h, que faz o papel do
MetaTrader (conta, conexao, posicoes, historico, candles e arquivos), e roda. Confere:
  - OURO_Scalper8: nenhuma ordem fora do testador ou de conta demo identificada; as operacoes iguais as da
    simulacao do painel; os limites do dia; e o relatorio que ele grava, lido pelo painel;
  - OURO_StopAlvo: depois de reiniciar o MetaTrader, nao mexe em posicao antiga; e o sinal de vida que ele grava.
Nao substitui o teste no MetaTrader 5 de verdade. Sem compilador C++ no computador, os testes sao pulados.
"""
import atexit
import calendar
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import mt5bridge  # noqa: E402
import scalp  # noqa: E402
from test_mq5_syntax import SHIM_NEGOCIACAO, SHIM_ROBO, compiler, source, to_cpp  # noqa: E402
from test_scalp import SEG_0, passeio  # noqa: E402

DEMO, TORNEIO, REAL = 0, 1, 2
CABECALHO = """#define ulong ulong_do_sistema
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <map>
#include <string>
#include <vector>
#undef ulong
#undef SEEK_SET
#undef SEEK_CUR
#undef SEEK_END
"""
_TEMP = tempfile.mkdtemp()
atexit.register(shutil.rmtree, _TEMP, ignore_errors=True)
_prontos = {}


def compilar(nome, texto=None):
    """Compila o robo junto com o MetaTrader simulado (uma vez so por robo) -> caminho do programa."""
    if nome in _prontos and texto is None:
        return _prontos[nome]
    scalper = nome == "OURO_Scalper8.mq5"
    exe = os.path.join(_TEMP, "%s_%d" % (nome[:-4], len(os.listdir(_TEMP))))
    # os parametros viram variaveis comuns, para o teste poder muda-los
    robo = to_cpp(texto or source(nome), SHIM_ROBO if scalper else SHIM_NEGOCIACAO).replace("static const ", "static ")
    with open(exe + ".cpp", "w", encoding="ascii") as f:
        f.write(CABECALHO + ("#define ROBO_SCALP\n" if scalper else "") + robo +
                '#include "%s"\n' % os.path.join(HERE, "mt5_simulado.h").replace("\\", "/"))
    res = subprocess.run([compiler(), "-std=c++17", "-O1", "-w", "-o", exe, exe + ".cpp"], capture_output=True,
                         text=True, timeout=300)
    assert res.returncode == 0, res.stderr[:3000]
    if texto is None:
        _prontos[nome] = exe
    return exe


def rodar(exe, comandos, pasta=None, casas=2):
    """-> {tipo da linha: [linhas ja separadas em campos]} do que o robo fez."""
    res = subprocess.run([exe, pasta or _TEMP], input="\n".join(comandos) + "\n", capture_output=True, text=True,
                         timeout=300, env=dict(os.environ, CASAS=str(casas)))
    assert res.returncode == 0, (res.returncode, res.stdout[-500:], res.stderr[-500:])
    out = {}
    for linha in res.stdout.splitlines():
        tipo, _, resto = linha.partition(" ")
        out.setdefault(tipo, []).append(resto if tipo in ("ALERTA", "DIARIO", "TELA") else resto.split())
    assert "OLHOU_FUTURO" not in out, "o robo leu o candle que ainda esta se formando"
    return out


def serie(dias, seed, vol=1.4):
    """Candles que terminam na pausa das 22h, para a ultima sessao ter o mesmo fim no painel e no robo."""
    rows, sp = passeio(dias=dias, seed=seed, vol=vol)
    rows = [r for r in rows if r[0] < SEG_0 + (dias - 1) * 86400 + 22 * 3600]
    return rows, sp[:len(rows)]


def velas(rows):
    """Candles e indicadores (os do painel, conferidos com os do MT5 em test_scalp.py) no formato do simulador."""
    a = np.array([r[:5] for r in rows], float)
    f = scalp.campos(a[:, 4], a[:, 2], a[:, 3])
    atr = np.r_[f["atrAnt"][1:], np.nan]
    cols = np.c_[a[:, 1:], np.array([r[6] for r in rows]), f["ema200"], f["emaRecuo"], f["bandaSup"], f["bandaInf"], atr]
    return ["vela %d %s" % (t, " ".join(map(repr, linha))) for t, linha in zip(a[:, 0].astype(int).tolist(), cols.tolist())]


def pulado():
    if compiler():
        return False
    print("      (pulado: sem g++ ou clang++ neste computador)")
    return True


# ------------------------------------------------------------------ OURO_Scalper8

SEM_LIMITES = ["param MaxOperacoesDia 1000000", "param MaxPerdasDia 1000000"]


def test_robo_faz_as_mesmas_operacoes_da_simulacao_do_painel():
    if pulado():
        return
    exe = compilar("OURO_Scalper8.mq5")
    rows, sp = serie(9, 21)
    B = scalp.preparar(rows, sp)
    f = scalp.campos(B["c"], B["h"], B["l"])
    candles, total, motivos = velas(rows), 0, set()
    for regra in range(6):
        for stop in (5.0, 12.0):
            op = scalp.simular(B, scalp.sinais(f, regra), stop=stop)
            r = rodar(exe, SEM_LIMITES + ["param Regra %d" % regra, "param StopDolares %r" % stop,
                                          "conta 500001 %d 1 USD" % DEMO, "init"] + candles, casas=8)
            tipo = {1: "alvo", 2: "stop", 3: "mercado"}
            painel = [(int(x["t"]), int(x["lado"]), tipo[int(x["tipo"])]) for x in op]
            robo = [(int(s[0]), int(s[2]), s[4]) for s in r.get("SAIDA", [])]
            assert robo == painel, "regra %d, stop %g: robo %d operacoes, painel %d; primeira diferenca: %s" % (
                regra, stop, len(robo), len(painel), next((p for p in zip(robo, painel) if p[0] != p[1]), None))
            assert all(abs(float(s[3]) - x["res"]) < 1e-6 for s, x in zip(r["SAIDA"], op))
            assert "PROIBIDO" not in r and all(e[5] == "0.01" for e in r["ENTRADA"])      # lote minimo, sempre
            total += len(painel)
            motivos |= {p[2] for p in painel}
    assert total > 500 and motivos == {"alvo", "stop", "mercado"}, (total, motivos)


def test_robo_respeita_os_limites_do_dia():
    if pulado():
        return
    exe = compilar("OURO_Scalper8.mq5")
    rows, _ = serie(9, 21)
    base = ["param Regra 2", "conta 500001 %d 1 USD" % DEMO, "init"] + velas(rows)

    def pior_dia(r):
        dias = {}
        for s in r["SAIDA"]:
            dias.setdefault(int(s[1]) // 86400, []).append(float(s[3]))
        return max(len(d) for d in dias.values()), max(sum(x < 0 for x in d) for d in dias.values())

    livre = pior_dia(rodar(exe, SEM_LIMITES + base))
    assert livre[0] > 10 and livre[1] > 3, livre                     # sem limite, passaria deles
    assert pior_dia(rodar(exe, base)) == (10, 3)


def test_robo_nunca_opera_fora_da_demo_identificada():
    if pulado():
        return
    exe = compilar("OURO_Scalper8.mq5")
    rows, _ = serie(3, 21)
    candles = velas(rows)
    # controle: na demo identificada, a mesma serie gera operacoes
    r = rodar(exe, SEM_LIMITES + ["conta 500001 %d 1 USD" % DEMO, "init"] + candles + ["tela"])
    assert len(r["ENTRADA"]) > 5 and "PROIBIDO" not in r and "ALERTA" not in r and "(DEMO)" in r["TELA"][0]
    # conta que ja da para ver que nao e demo: o robo recusa (sai do grafico) e, mesmo que os ticks cheguem, nao opera
    for modo in (REAL, TORNEIO):
        r = rodar(exe, SEM_LIMITES + ["conta 900001 %d 1 USD" % modo, "init"] + candles + ["tela"])
        assert r["INIT"] == [["1"]] and r["ALERTA"] and "ENTRADA" not in r and "PROIBIDO" not in r
        assert "(DEMO)" not in r["TELA"][0]
    # conta ainda nao identificada: espera no grafico, sem alarme falso e sem operar. O tipo zerado e igual a "demo".
    for conta in ("0 0 0 -", "0 0 1 -", "500001 0 0 USD", "500001 0 1 -", "0 0 1 USD", "900001 0 0 -"):
        r = rodar(exe, SEM_LIMITES + ["conta " + conta, "init"] + candles + ["tela"])
        assert r["INIT"] == [["0"]] and "ALERTA" not in r and "ENTRADA" not in r and "PROIBIDO" not in r, conta
        assert "(DEMO)" not in r["TELA"][0] and "conectar" in r["TELA"][0], r["TELA"]


def test_robo_sobrevive_ao_reinicio_do_metatrader():
    """O MetaTrader inicia o robo antes de conectar. Ele nao pode sair do grafico: tem de esperar e voltar a operar."""
    if pulado():
        return
    exe = compilar("OURO_Scalper8.mq5")
    rows, _ = serie(4, 21)
    candles = velas(rows)
    n = len(candles) // 3
    demo, fora, real = "conta 500001 %d 1 USD" % DEMO, "conta 0 0 0 -", "conta 900001 %d 1 USD" % REAL
    r = rodar(exe, SEM_LIMITES + ["param Regra 1", fora, "init"] + candles[:n] + [demo] + candles[n:2 * n] + [real] + candles[2 * n:] + ["tela"])
    inicio, fim = rows[n][0], rows[2 * n][0]
    horas = [int(e[0]) for e in r["ENTRADA"]]
    assert r["INIT"] == [["0"]] and len(horas) > 5 and all(inicio <= t < fim for t in horas)   # so enquanto foi demo
    assert len(r["ALERTA"]) == 1 and "nao e DEMO" in r["ALERTA"][0]     # um aviso so quando a conta vira real
    assert "PROIBIDO" not in r and "Parado: esta conta nao e demo." in r["TELA"][0] and "(DEMO)" not in r["TELA"][0]


def test_robo_com_a_conta_mudando_ao_acaso():
    """Conta caindo, trocando e voltando em qualquer candle: toda ordem sai de conta demo identificada."""
    if pulado():
        return
    exe = compilar("OURO_Scalper8.mq5")
    rows, _ = serie(5, 22)
    candles = velas(rows)
    estados = ["500001 0 1 USD", "500002 0 1 USD", "900001 2 1 USD", "900001 0 0 -", "0 0 0 -", "0 0 1 -", "700001 1 1 USD",
               "900001 0 1 -", "900001 2 0 USD"]
    feitas = 0
    for seed in range(6):
        sorte, cmds = random.Random(seed), ["param Regra 1", "conta 0 0 0 -", "init"]
        for v in candles:
            if sorte.random() < 0.01:
                cmds.append("conta " + sorte.choice(estados))
                if sorte.random() < 0.5:                             # o MetaTrader reinicia o robo ao trocar de conta
                    cmds += ["deinit 6", "init"]
            cmds.append(v)
        r = rodar(exe, SEM_LIMITES + cmds)
        assert "PROIBIDO" not in r, r["PROIBIDO"][:3]
        assert {e[6] for e in r.get("ENTRADA", [])} <= {"500001", "500002"}
        feitas += len(r.get("ENTRADA", []))
    assert feitas > 60, feitas


def test_relatorio_gravado_pelo_robo_e_lido_pelo_painel():
    """Cada conta demo vence em cerca de um mes: o painel soma as contas com os mesmos ajustes."""
    if pulado():
        return
    exe = compilar("OURO_Scalper8.mq5")
    rows, _ = serie(9, 21)
    candles = velas(rows)
    # tres contas demo, uma depois da outra, trocadas na pausa diaria (sem posicao aberta)
    trocas = [next(i for i, r in enumerate(rows) if r[0] >= SEG_0 + d * 86400 + 23 * 3600) for d in (2, 5)]
    pasta = tempfile.mkdtemp(dir=_TEMP)
    cmds = list(SEM_LIMITES)
    for i, (a, b) in enumerate(zip([0] + trocas, trocas + [len(rows)])):
        cmds += ["conta %d %d 1 USD" % (500001 + i, DEMO), "init"] + candles[a:b] + ["deinit 6"]
    saidas = rodar(exe, cmds, pasta)["SAIDA"]
    assert {s[5] for s in saidas} == {"500001", "500002", "500003"}
    reps = scalp.relatorios_do_robo(pasta)
    assert len(reps) == 1, [(r["regra"], r["n"]) for r in reps]
    d = reps[0]
    assert d["modo"] == "demo" and d["contas"] == 3 and d["n"] == len(saidas)
    assert d["regra"] == "rompimento contrariado" and d["alvo"] == 8.0 and d["stop"] == 12.0
    assert abs(d["total"] - sum(float(s[3]) for s in saidas)) < 0.01 * len(saidas)
    assert d["motivos"] == {"alvo": sum(s[4] == "alvo" for s in saidas), "stop": sum(s[4] == "stop" for s in saidas),
                            "a mercado": sum(s[4] == "mercado" for s in saidas), "a mao": 0}
    # outro stop e outro teste: nao entra na mesma soma; e o testador tem relatorio proprio, refeito a cada teste
    r2 = rodar(exe, SEM_LIMITES + ["param StopDolares 5", "conta 500003 %d 1 USD" % DEMO, "init"] + candles, pasta)["SAIDA"]
    for _ in range(2):
        # no testador o robo opera mesmo com o terminal logado numa conta real: as ordens sao simuladas
        r3 = rodar(exe, SEM_LIMITES + ["testador 1", "conta 900001 %d 1 USD" % REAL, "init"] + candles, pasta)["SAIDA"]
    reps = scalp.relatorios_do_robo(pasta)
    assert sorted((r["modo"], r["stop"], r["n"]) for r in reps) == [
        ("demo", 5.0, len(r2)), ("demo", 12.0, len(saidas)), ("testador", 12.0, len(r3))]


def test_relatorio_da_demo_nao_perde_operacao():
    """A corretora encerra pelo stop ou pelo alvo com o MetaTrader fechado, o usuario fecha uma a mao, o arquivo esta
    aberto em outro programa: tudo entra no relatorio, uma vez so."""
    if pulado():
        return
    exe = compilar("OURO_Scalper8.mq5")
    rows, _ = serie(4, 21)
    candles = velas(rows)
    demo, fora = "conta 500001 %d 1 USD" % DEMO, "conta 0 0 0 -"

    def conferir(cmds, preciso=()):
        pasta = tempfile.mkdtemp(dir=_TEMP)
        saidas = rodar(exe, SEM_LIMITES + ["param Regra 1"] + cmds, pasta)["SAIDA"]
        assert set(preciso) <= {s[4] for s in saidas}
        with open(os.path.join(pasta, "OURO_Scalper8_demo_500001.csv"), encoding="cp1252", newline="") as f:
            linhas = [l.split(";") for l in f.read().split("\r\n")[1:-1]]
        esperado = [(s[1], {"mercado": "a mercado", "mao": "a mao"}.get(s[4], s[4]), "%.2f" % float(s[3])) for s in saidas]
        gravado = [(str(calendar.timegm(time.strptime(l[0], "%Y.%m.%d %H:%M:%S"))), l[10], l[9]) for l in linhas]
        assert sorted(gravado) == sorted(esperado), (len(gravado), len(esperado), set(esperado) ^ set(gravado))
        d, = scalp.relatorios_do_robo(pasta)
        assert d["n"] == len(saidas) and d["motivos"]["a mao"] == sum(s[4] == "mao" for s in saidas)
        return saidas

    conferir([demo, "init"] + candles)
    # o MetaTrader fecha e abre de novo varias vezes, com ou sem posicao aberta
    sorte, cmds, ligado = random.Random(5), [demo, "init"], True
    for v in candles:
        if sorte.random() < 0.02:
            ligado = not ligado
            cmds += [demo, "init"] if ligado else ["deinit 9", fora]
        cmds.append(v)
    perdidas = conferir(cmds + ([] if ligado else [demo, "init"]) + candles[-1:], ("stop", "alvo"))
    assert len(perdidas) > 30, len(perdidas)
    # fechadas a mao, de vez em quando
    cmds = [demo, "init"]
    for i, v in enumerate(candles):
        cmds += [v] + (["mao"] if i % 97 == 0 else [])
    conferir(cmds, ("mao", "stop", "alvo"))
    # o arquivo aberto no Excel (so da para ler) ou por um programa que nao deixa nem ler
    for preso in (1, 2):
        n = len(candles) // 3
        conferir([demo, "init"] + candles[:n] + ["preso %d" % preso] + candles[n:2 * n] + ["preso 0"] + candles[2 * n:])


# ------------------------------------------------------------------ OURO_StopAlvo

def cenario_reinicio(conexao):
    """Posicao A ja existia antes do robo; B nasceu com ele ligado e o usuario tirou o stop; o MetaTrader reinicia;
    C foi aberta pelo celular com ele fechado."""
    t = SEG_0 + 10 * 3600
    c = ["conta 700001 %d 1 -" % REAL, "preco 4000.00 4000.30", "relogio %d" % t,
         "posicao 11 700001 %d 1 4000.00 0 0 0" % (t - 3600), "init"]
    c += ["segundo %d" % (t + i) for i in range(1, 5)]
    c += ["posicao 12 700001 %d -1 4000.00 0 0 0" % (t + 5)] + ["segundo %d" % (t + i) for i in range(5, 9)]
    c += ["stop 12 0 0"] + ["segundo %d" % (t + i) for i in range(9, 13)]
    c += ["deinit 9", "posicao 13 700001 %d 1 4001.00 0 0 0" % (t + 600)]
    return c + conexao(t + 1200)


def antes_de_conectar(t):
    return (["conta 0 0 0 -", "relogio %d" % (t - 600), "init"] + ["segundo %d" % (t - 600)] * 3 +
            ["conta 700001 %d 1 -" % REAL] + ["segundo %d" % (t + i) for i in range(4)])


def posicoes_atrasadas(t):
    return (["conta 700001 %d 1 -" % REAL, "sincronizada 0", "relogio %d" % t, "init"] +
            ["segundo %d" % (t + i) for i in range(3)] + ["sincronizada 1"] + ["segundo %d" % (t + i) for i in range(3, 7)])


def ja_conectado(t):
    return ["relogio %d" % t, "init"] + ["segundo %d" % (t + i) for i in range(4)]


def test_stop_alvo_nao_mexe_em_posicao_antiga_depois_de_reiniciar():
    if pulado():
        return
    exe = compilar("OURO_StopAlvo.mq5")
    for conexao in (ja_conectado, antes_de_conectar, posicoes_atrasadas):
        r = rodar(exe, cenario_reinicio(conexao))
        assert r["MODIFICOU"] == [["12", "4015.00", "3985.00"], ["13", "3986.00", "4016.00"]], (
            conexao.__name__, r["MODIFICOU"])
        assert "ALERTA" not in r, (conexao.__name__, r["ALERTA"])    # sem alarme falso enquanto conecta


def test_stop_alvo_protege_a_posicao_depois_de_ligar_o_algo_trading():
    """Posicao aberta com o Algo Trading desligado: o robo avisa e pede para liga-lo. Ligar nas propriedades do robo
    o reinicia; a posicao tem de ganhar stop e alvo mesmo assim."""
    if pulado():
        return
    exe = compilar("OURO_StopAlvo.mq5")
    t = SEG_0 + 10 * 3600
    c = ["conta 700001 %d 1 -" % REAL, "preco 4000.00 4000.30", "relogio %d" % t, "init"]
    c += ["segundo %d" % (t + i) for i in range(1, 4)] + ["algo 0"]
    c += ["posicao 21 700001 %d 1 4000.00 0 0 0" % (t + 4)] + ["segundo %d" % (t + i) for i in range(4, 60)]
    c += ["deinit 5", "algo 1", "init"] + ["segundo %d" % (t + i) for i in range(60, 63)]
    r = rodar(exe, c)
    assert r["MODIFICOU"] == [["21", "3985.00", "4015.00"]] and len(r["ALERTA"]) == 1, r
    assert "Algo Trading" in r["ALERTA"][0]


def test_stop_alvo_ao_trocar_de_conta():
    """Cada conta tem a sua marca: a posicao aberta pelo celular na outra conta e tratada quando se entra nela."""
    if pulado():
        return
    exe = compilar("OURO_StopAlvo.mq5")
    t = SEG_0 + 10 * 3600
    seg = lambda a, b: ["segundo %d" % (t + i) for i in range(a, b)]
    c = ["preco 4000.00 4000.30", "relogio %d" % t, "conta 700001 2 1 -", "init"] + seg(1, 5)
    c += ["conta 700002 2 1 -", "deinit 6", "init"] + seg(5, 9)      # ao encerrar, a conta ja e a nova
    c += ["posicao 31 700001 %d 1 4000.00 0 0 0" % (t + 20)]         # aberta no celular, na primeira conta
    c += seg(30, 33) + ["conta 700001 2 1 -", "deinit 6", "init"] + seg(40, 43)
    r = rodar(exe, c)
    assert r["MODIFICOU"] == [["31", "3985.00", "4015.00"]] and "ALERTA" not in r, r


def test_stop_alvo_posicao_fechada_antes_de_ganhar_stop_nao_trava_a_marca():
    """A corretora recusa o stop, o usuario fecha a posicao e abre outra, de onde depois tira o stop. Reiniciar o
    MetaTrader nao pode devolver o stop que ele tirou."""
    if pulado():
        return
    exe = compilar("OURO_StopAlvo.mq5")
    t = SEG_0 + 10 * 3600
    seg = lambda a, b: ["segundo %d" % (t + i) for i in range(a, b)]
    c = ["conta 700001 %d 1 -" % REAL, "preco 4000.00 4000.30", "relogio %d" % t, "init"] + seg(1, 4)
    c += ["recusar 1", "posicao 41 700001 %d 1 4000.00 0 0 0" % (t + 4)] + seg(4, 8)
    recusada = rodar(exe, c + ["recusar 0"] + seg(8, 80))            # se continuar aberta, ele tenta de novo e consegue
    assert recusada["MODIFICOU"] == [["41", "3985.00", "4015.00"]] and len(recusada["ALERTA"]) == 1, recusada
    c += ["fechou 41", "recusar 0", "posicao 42 700001 %d 1 4000.00 0 0 0" % (t + 9)] + seg(9, 12)
    c += ["stop 42 0 0"] + seg(12, 20) + ["deinit 9", "init"] + seg(20, 24)
    r = rodar(exe, c)
    assert r["MODIFICOU"] == [["42", "3985.00", "4015.00"]], r["MODIFICOU"]


def sinal_de_vida(exe, comandos):
    """-> (o que o painel le do arquivo de vida, o que o robo fez)."""
    pasta = tempfile.mkdtemp(dir=_TEMP)
    dados = os.path.join(pasta, "terminal")
    os.makedirs(mt5bridge.folder(dados))
    os.symlink(os.path.join(dados, "MQL5", "Files"), os.path.join(pasta, "MQL5_Files"))
    r = rodar(exe, comandos, pasta)
    return mt5bridge.read_robot(dados), r


def test_stop_alvo_da_sinal_de_vida():
    """O painel e o instalador so dizem que o robo esta ligado depois de ler este arquivo."""
    if pulado():
        return
    exe = compilar("OURO_StopAlvo.mq5")
    t = SEG_0 + 10 * 3600
    seg = lambda a, b: ["segundo %d" % (t + i) for i in range(a, b)]
    base = ["conta 700001 %d 1 -" % REAL, "preco 4000.00 4000.30", "relogio %d" % t, "init"]
    vida, _ = sinal_de_vida(exe, base)
    assert vida == {"name": "OURO_StopAlvo", "version": "1.02", "utc": t - 7200, "on": True, "exit": -1, "blocked": "", "symbol": "GOLD",
                    "period": 300, "mode": "preco", "stop": 15.0, "target": 15.0, "handled": 0, "failure": 0}, vida
    # grava a cada 5 segundos, conta o que tratou e diz se a ultima alteracao foi recusada
    vida, r = sinal_de_vida(exe, base + ["posicao 51 700001 %d 1 4000.00 0 0 0" % (t + 1)] + seg(1, 13))
    assert vida["handled"] == 1 and vida["utc"] == t + 10 - 7200 and vida["failure"] == 0 and len(r["MODIFICOU"]) == 1
    vida, _ = sinal_de_vida(exe, base + ["recusar 1", "posicao 52 700001 %d 1 4000.00 0 0 0" % (t + 1)] + seg(1, 7))
    assert vida["handled"] == 0 and vida["failure"] == 10018
    # o que impede: botao Algo Trading, permissao do robo, ou ainda sem conexao
    assert sinal_de_vida(exe, base + ["algo 0"] + seg(1, 7))[0]["blocked"] == "algo"
    assert sinal_de_vida(exe, base + ["permissao 0"] + seg(1, 7))[0]["blocked"] == "robo"
    assert sinal_de_vida(exe, ["conta 0 0 0 -", "relogio %d" % t, "init"])[0]["blocked"] == "conectando"
    # ao sair, conta o motivo: 1 = tirado do grafico, 9 = o MetaTrader 5 fechou
    vida, _ = sinal_de_vida(exe, base + seg(1, 3) + ["deinit 9"])
    assert vida["on"] is False and vida["exit"] == 9
    # sem poder gravar o arquivo, continua protegendo as posicoes
    vida, r = sinal_de_vida(exe, ["preso 2"] + base + ["posicao 53 700001 %d 1 4000.00 0 0 0" % (t + 1)] + seg(1, 4))
    assert vida is None and r["MODIFICOU"] == [["53", "3985.00", "4015.00"]]


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
    sys.exit(0)
