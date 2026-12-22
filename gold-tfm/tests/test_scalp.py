"""Testes do scalp de US$ 8 (scalp.py, aba Scalp do painel) e da logica do robo OURO_Scalper8.

    python tests/test_scalp.py

O teste mais importante compila a funcao Sinal() do robo (o trecho entre "INICIO DA LOGICA" e "FIM DA
LOGICA" do .mq5) com um compilador C++ e confere, candle a candle, que ela decide igual ao painel.
"""
import math
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "fake_mt5"))

import scalp  # noqa: E402
from test_mq5_syntax import compiler  # noqa: E402

SEG_0 = 1796342400        # segunda-feira, 00:00 UTC


def barras(precos_por_minuto, inicio=SEG_0 + 3600, spread=0.30, depois=60):
    """Candles M1 a partir de uma lista de (abertura, maxima, minima, fechamento), seguidos de `depois` candles
    parados no ultimo fechamento (para a sessao nao acabar logo depois da operacao)."""
    plano = list(precos_por_minuto)
    ultimo = plano[-1][3]
    plano += [(ultimo, ultimo + 0.2, ultimo - 0.2, ultimo)] * depois
    rows = [[inicio + 60 * i, o, h, l, c, 100.0, spread] for i, (o, h, l, c) in enumerate(plano)]
    return rows, [r[6] for r in rows]


def passeio(dias=6, seed=3, vol=1.2):
    """Passeio aleatorio M1 com pausa diaria de 1 hora (22:00-23:00 UTC) e trechos de tendencia."""
    rng = np.random.default_rng(seed)
    rows, p, t = [], 4000.0, SEG_0
    tend = 0.0
    while t < SEG_0 + dias * 86400:
        if 22 * 3600 <= t % 86400 < 23 * 3600:
            t += 60
            continue
        if rng.random() < 0.004:
            tend = rng.normal(0, 0.25)
        o = p
        passos = o + np.cumsum(rng.normal(tend / 4, vol / 2, 4))
        c = float(passos[-1])
        h = max(o, c, float(passos.max())) + abs(rng.normal(0, 0.2))
        l = min(o, c, float(passos.min())) - abs(rng.normal(0, 0.2))
        rows.append([t, o, h, l, c, 100.0, 0.30])
        p = c
        t += 60
    return rows, [r[6] for r in rows]


def acaso_puro(dias, seed, vol=1.2):
    """Passeio aleatorio SEM tendencia: o futuro nao depende do passado, entao nenhuma regra pode ganhar."""
    rng = np.random.default_rng(seed)
    rows, p, t = [], 4000.0, SEG_0
    while t < SEG_0 + dias * 86400:
        if 22 * 3600 <= t % 86400 < 23 * 3600:
            t += 60
            continue
        o = p
        passos = o + np.cumsum(rng.normal(0, vol / 2, 4))
        c = float(passos[-1])
        h = max(o, c, float(passos.max())) + abs(rng.normal(0, 0.2))
        l = min(o, c, float(passos.min())) - abs(rng.normal(0, 0.2))
        rows.append([t, o, h, l, c, 100.0, 0.30])
        p = c
        t += 60
    return rows, [r[6] for r in rows]


# ------------------------------------------------------------------ simulacao

def test_compra_paga_o_spread_na_entrada_e_bate_o_alvo():
    plano = [(4000, 4000.5, 3999.5, 4000)] * 30 + [(4000, 4001, 3999, 4000.5)] + [(4000.5, 4009.0, 4000.2, 4008.8)] * 3
    rows, sp = barras(plano)
    B = scalp.preparar(rows, sp)
    sinal = np.zeros(B["n"], np.int8)
    sinal[29] = 1                                   # entra na abertura do candle 30, a 4000 + 0,30
    op = scalp.simular(B, sinal, stop=8.0)
    assert len(op) == 1 and op["tipo"][0] == 1 and abs(op["res"][0] - 8.0) < 1e-9
    assert op["saida"][0] == 31                     # 4008,30 so e alcancado no candle seguinte (maxima 4009)


def test_venda_so_bate_o_alvo_quando_o_ask_chega_la():
    # venda a 4000 (bid). Alvo de 8: o ASK precisa chegar a 3992, ou seja, o bid a 3991,70
    plano = [(4000, 4000.5, 3999.5, 4000)] * 30 + [(4000, 4000.2, 3991.8, 3992.0)] * 2 + [(3992, 3992.5, 3991.6, 3991.9)]
    rows, sp = barras(plano)
    B = scalp.preparar(rows, sp)
    sinal = np.zeros(B["n"], np.int8)
    sinal[29] = -1
    op = scalp.simular(B, sinal, stop=8.0)
    assert op["tipo"][0] == 1 and op["saida"][0] == 32 and abs(op["res"][0] - 8.0) < 1e-9


def test_alvo_e_stop_no_mesmo_candle_conta_stop():
    plano = [(4000, 4000.5, 3999.5, 4000)] * 30 + [(4000, 4012, 3988, 4000)]
    rows, sp = barras(plano)
    B = scalp.preparar(rows, sp)
    sinal = np.zeros(B["n"], np.int8)
    sinal[29] = 1
    op = scalp.simular(B, sinal, stop=8.0)
    assert op["tipo"][0] == 2 and abs(op["res"][0] - (-8.0 - scalp.DESLIZ)) < 1e-9


def test_stop_com_salto_sai_na_abertura():
    plano = [(4000, 4000.5, 3999.5, 4000)] * 30 + [(4000, 4001, 3999, 4000), (3985, 3986, 3984, 3985)]
    rows, sp = barras(plano)
    B = scalp.preparar(rows, sp)
    sinal = np.zeros(B["n"], np.int8)
    sinal[29] = 1
    op = scalp.simular(B, sinal, stop=8.0)
    assert op["tipo"][0] == 2 and abs(op["res"][0] - (3985 - 4000.3 - scalp.DESLIZ)) < 1e-9


def test_saida_por_tempo_e_antes_da_pausa():
    plano = [(4000, 4000.5, 3999.5, 4000)] * 200
    rows, sp = barras(plano)
    B = scalp.preparar(rows, sp)
    sinal = np.zeros(B["n"], np.int8)
    sinal[29] = 1
    op = scalp.simular(B, sinal, stop=8.0)
    assert op["tipo"][0] == 3 and op["saida"][0] - op["k"][0] + 1 == scalp.TEMPO_MAX
    assert abs(op["res"][0] - (4000 - 4000.3 - scalp.DESLIZ)) < 1e-9
    # 120 candles e a pausa: entrada aos 80 minutos sai 5 minutos antes do fim
    rows = rows[:120] + [[rows[119][0] + 3600 + 60 * i] + r[1:] for i, r in enumerate(rows[:100])]
    B = scalp.preparar(rows, [r[6] for r in rows])
    assert B["sessao"][119] == 0 and B["sessao"][120] == 1
    sinal = np.zeros(B["n"], np.int8)
    sinal[60] = 1                                  # entra no candle 61: fim da sessao em 120 -> sai no 114
    op = scalp.simular(B, sinal, stop=8.0)
    assert op["tipo"][0] == 3 and op["saida"][0] == 114


def test_sem_entrada_perto_da_pausa_nem_com_spread_alto():
    plano = [(4000, 4000.5, 3999.5, 4000)] * 120
    rows, sp = barras(plano, depois=0)
    B = scalp.preparar(rows, sp)
    sinal = np.zeros(B["n"], np.int8)
    sinal[5] = 1                                   # 6 minutos depois da abertura
    sinal[100] = 1                                 # 19 minutos antes da pausa
    assert len(scalp.simular(B, sinal)) == 0
    sp = [0.30] * 120
    sp[41] = 0.90                                  # spread alto no candle da entrada
    B = scalp.preparar(rows, sp)
    sinal = np.zeros(B["n"], np.int8)
    sinal[40] = 1
    assert len(scalp.simular(B, sinal)) == 0
    sinal[40], sinal[50] = 0, 1
    assert len(scalp.simular(B, sinal)) == 1


def test_uma_posicao_por_vez():
    rows, sp = passeio(dias=2)
    B = scalp.preparar(rows, sp)
    sinal = np.ones(B["n"], np.int8)
    op = scalp.simular(B, sinal, stop=8.0)
    assert len(op) > 20 and all(b >= a for a, b in zip(op["saida"][:-1], op["i"][1:]))


def test_entradas_sorteadas_perdem_so_o_custo():
    """Num passeio aleatorio sem tendencia, a media por operacao e o custo (spread + deslizamento), nao lucro."""
    rows, sp = passeio(dias=15, seed=11, vol=1.6)
    rows = [r for r in rows]
    B = scalp.preparar(rows, sp)
    base = scalp.base_aleatoria(B, 8.0, np.random.default_rng(5), quantos=6000)
    assert base and base["n"] > 3000
    erro = 1.96 * base["dp"] / math.sqrt(base["n"]) + 0.15
    assert abs(base["media"] - (-0.30 - 0.5 * scalp.DESLIZ)) < erro, base


# ------------------------------------------------------------------ indicadores iguais aos do MT5

def test_campos_iguais_aos_indicadores_do_mt5():
    rows, sp = passeio(dias=2, seed=8)
    c = np.array([r[4] for r in rows])
    h = np.array([r[2] for r in rows])
    l = np.array([r[3] for r in rows])
    f = scalp.campos(c, h, l)
    i = 900
    # EMA do MT5: comeca no primeiro preco
    e, a = c[0], 2.0 / 201
    for v in c[1:i + 1]:
        e = v * a + e * (1 - a)
    assert abs(f["ema200"][i] - e) < 1e-9 and abs(f["ema200Ant"][i] - f["ema200"][i - 15]) < 1e-12
    # maxima e minima dos 60 candles ANTES do fechado
    assert f["maxN"][i] == h[i - 60:i].max() and f["minN"][i] == l[i - 60:i].min()
    assert f["hAnt"][i] == h[i - 1] and f["lAnt"][i] == l[i - 1]
    # Bollinger com desvio populacional (iBands) incluindo o candle fechado
    w = c[i - 19:i + 1]
    assert abs(f["bandaSup"][i] - (w.mean() + 3 * w.std())) < 1e-9
    assert abs(f["bandaInf"][i] - (w.mean() - 3 * w.std())) < 1e-9
    # ATR(60) do candle anterior: media simples do true range
    tr = [max(h[j], c[j - 1]) - min(l[j], c[j - 1]) for j in range(i - 60, i)]
    assert abs(f["atrAnt"][i] - sum(tr) / 60) < 1e-9
    assert np.isnan(f["maxN"][30]) and np.isnan(f["atrAnt"][30])


# ------------------------------------------------------------------ o robo decide igual ao painel

_MAIN = r"""
#include <cstdio>
int main()
  {
   int regra, filtro;
   double mult;
   Velas v;
   while(std::scanf("%d %d %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf", &regra, &filtro, &mult, &v.c,
                    &v.h, &v.l, &v.hAnt, &v.lAnt, &v.maxN, &v.minN, &v.ema200, &v.ema200Ant, &v.emaRecuo, &v.bandaSup,
                    &v.bandaInf, &v.atrAnt) == 16)
      std::printf("%d\n", Sinal(regra, v, filtro != 0, mult));
   return 0;
  }
"""
ORDEM = ("c", "h", "l", "hAnt", "lAnt", "maxN", "minN", "ema200", "ema200Ant", "emaRecuo", "bandaSup", "bandaInf", "atrAnt")


def logica_do_robo():
    text = open(os.path.join(ROOT, "mt5", "OURO_Scalper8.mq5"), encoding="ascii").read().replace("\r\n", "\n")
    ini = text.index("//--- INICIO DA LOGICA")
    fim = text.index("//--- FIM DA LOGICA")
    return text[ini:fim]


def test_trecho_da_logica_e_so_conta():
    trecho = logica_do_robo()
    for proibido in ("g_trade", "Position", "Order", "Symbol", "Copy", "iMA", "File", "Account", "input "):
        assert proibido not in trecho, proibido
    assert "int Sinal(const int regra, const Velas &v, const bool filtroTendencia, const double multiploExplosivo)" in trecho


def test_sinal_do_robo_igual_ao_painel():
    cc = compiler()
    if not cc:
        print("      (pulado: sem g++ ou clang++ neste computador)")
        return
    work = tempfile.mkdtemp()
    try:
        src, exe = os.path.join(work, "logica.cpp"), os.path.join(work, "logica")
        with open(src, "w", encoding="ascii") as f:
            f.write(logica_do_robo() + _MAIN)
        res = subprocess.run([cc, "-std=c++17", "-O1", "-o", exe, src], capture_output=True, text=True, timeout=120)
        assert res.returncode == 0, res.stderr
        rows, sp = passeio(dias=8, seed=21, vol=1.4)
        c = np.array([r[4] for r in rows]); h = np.array([r[2] for r in rows]); l = np.array([r[3] for r in rows])
        linhas, esperado = [], []
        casos = [(0, True, 3.0), (1, True, 3.0), (0, False, 3.0), (1, False, 3.0), (2, True, 3.0), (3, True, 3.0),
                 (4, True, 3.0), (5, True, 3.0), (4, True, 2.0), (5, True, 2.0)]
        for regra, filtro, mult in casos:
            p = {"ema": 50 if regra == 2 and mult == 2.0 else 20, "desvios": 2.0 if regra == 3 else 3.0}
            f = scalp.campos(c, h, l, p)
            s = scalp.sinais(f, regra, filtro, mult)
            assert (s != 0).sum() >= 3, (regra, filtro, mult, int((s != 0).sum()))   # cada caso tem sinais
            for i in range(len(c)):
                vals = " ".join("nan" if not np.isfinite(f[k][i]) else repr(float(f[k][i])) for k in ORDEM)
                linhas.append("%d %d %r %s" % (regra, int(filtro), mult, vals))
                esperado.append(int(s[i]))
        res = subprocess.run([exe], input="\n".join(linhas) + "\n", capture_output=True, text=True, timeout=300)
        got = [int(x) for x in res.stdout.split()]
        assert len(got) == len(esperado), (len(got), len(esperado))
        dif = [i for i, (a, b) in enumerate(zip(got, esperado)) if a != b]
        assert not dif, "o robo decide diferente do painel em %d candles (ex.: linha %d)" % (len(dif), dif[0])
        assert sum(1 for x in esperado if x) > 300                  # houve sinais de verdade para comparar
    finally:
        shutil.rmtree(work, ignore_errors=True)


def test_parametros_padrao_do_robo_iguais_aos_do_painel():
    text = open(os.path.join(ROOT, "mt5", "OURO_Scalper8.mq5"), encoding="ascii").read()
    p = scalp.ROBO
    nomes = {0: "ROMPIMENTO_CONTRA", 1: "ROMPIMENTO_A_FAVOR", 2: "RECUO_NA_EMA", 3: "EXAGERO_BOLLINGER",
             4: "EXPLOSIVO_SEGUIR", 5: "EXPLOSIVO_CONTRA"}
    assert "input ENUM_REGRA_SCALP Regra = %s;" % nomes[p["regra"]] in text
    for linha in ("input double AlvoDolares         = %.1f;" % scalp.ALVO,
                  "input double StopDolares         = %.1f;" % p["stop"],
                  "input int    TempoMaximoMin      = %d;" % scalp.TEMPO_MAX,
                  "input int    CandlesRompimento   = %d;" % p["candles"],
                  "input bool   FiltroTendencia     = %s;" % ("true" if p["filtro"] else "false"),
                  "input int    PeriodoEmaRecuo     = %d;" % p["ema"],
                  "input double DesviosBollinger    = %.1f;" % p["desvios"],
                  "input double MultiploExplosivo   = %.1f;" % p["multiplo"],
                  "input double SpreadMaximo        = %.2f;" % scalp.SPREAD_MAX,
                  "input int    MinutosAposAbertura = %d;" % (scalp.APOS_ABERTURA_S // 60),
                  "input int    MinutosAntesDoFim   = %d;" % (scalp.ANTES_DO_FIM_S // 60),
                  "input int    FecharAntesDoFimMin = %d;" % (scalp.FECHAR_ANTES_S // 60)):
        assert linha in text, linha
    for i, nome in nomes.items():
        assert "%-18s = %d," % (nome, i) in text or "%-18s = %d " % (nome, i) in text, nome
    # o robo le os mesmos numeros que o painel calcula: EMA 200 e 15 candles antes, Bollinger 20, ATR(60) anterior
    for trecho in ("iMA(_Symbol, PERIOD_M1, 200, 0, MODE_EMA, PRICE_CLOSE)",
                   "iMA(_Symbol, PERIOD_M1, PeriodoEmaRecuo, 0, MODE_EMA, PRICE_CLOSE)",
                   "iBands(_Symbol, PERIOD_M1, 20, 0, DesviosBollinger, PRICE_CLOSE)", "iATR(_Symbol, PERIOD_M1, 60)",
                   "LerUm(g_hEma200, 0, 1, v.ema200) && LerUm(g_hEma200, 0, 16, v.ema200Ant)",
                   "LerUm(g_hBandas, 1, 1, v.bandaSup)", "LerUm(g_hBandas, 2, 1, v.bandaInf) && LerUm(g_hAtr, 0, 2, v.atrAnt)",
                   "CopyRates(_Symbol, PERIOD_M1, 1, n + 1, r) != n + 1"):
        assert trecho in text, trecho


# ------------------------------------------------------------------ laboratorio, agora e veredito

def test_laboratorio_e_agora():
    rows, sp = passeio(dias=10, seed=4, vol=1.5)
    lab = scalp.laboratorio(rows, sp)
    assert lab["ok"] and lab["candles"] == len(rows) and len(lab["linhas"]) == 18
    assert [x["regra"] for x in lab["linhas"]] == [r for r in range(6) for _ in range(3)]
    assert sum(1 for x in lab["linhas"] if x["robo"]) == 1
    assert all(x["veredito"] in ("candidata", "sem_vantagem", "poucos") and x["texto"] and x["curto"] for x in lab["linhas"])
    assert lab["aleatorio"]["8"]["media"] < 0                        # ao acaso, perde o custo
    ag = scalp.agora(rows, sp, spread_atual=0.32)
    assert ag["ok"] and len(ag["por_hora"]) == 24 and ag["custo_pct"] == 4.0 and ag["spread"] == 0.32
    assert ag["por_hora"][22]["mediana"] is None                     # pausa diaria: nao ha candle
    assert [x["stop"] for x in ag["sorteio"]] == [5.0, 8.0, 15.0]
    assert ag["sorteio"][2]["acerto"] > ag["sorteio"][0]["acerto"]   # stop maior, mais acerto ...
    assert all(x["media"] < 0.2 for x in ag["sorteio"])              # ... e mesmo assim sem lucro
    curto = scalp.laboratorio(rows[:1500], sp[:1500])
    assert not curto["ok"] and "poucos candles" in curto["motivo"]


def test_laboratorio_nao_acha_vantagem_no_acaso():
    """Guarda contra olhar o futuro: num passeio aleatorio sem tendencia, toda regra perde mais ou menos o custo
    (spread 0,30 + deslizamento) e nenhuma vira candidata. Se uma mudanca fizer a simulacao ou os sinais
    enxergarem o candle seguinte, este teste falha."""
    medias = []
    for seed in (5000, 5001, 5002):
        lab = scalp.laboratorio(*acaso_puro(45, seed), seed=seed)
        assert lab["ok"]
        validas = [x for x in lab["linhas"] if x["n"] >= scalp.N_MIN]
        assert len(validas) >= 9, len(validas)
        assert all(x["veredito"] != "candidata" for x in lab["linhas"])
        assert all(x["t"] < 2.5 for x in validas), max(x["t"] for x in validas)
        medias += [x["media"] for x in validas]
    assert -0.6 < float(np.mean(medias)) < -0.1, np.mean(medias)     # perde o custo, nem mais nem menos


def test_veredito_exige_evidencia_forte():
    bom = {"n": 400, "media": 0.9, "t": 3.4, "fl": 1.3}
    base = {"media": -0.3, "dp": 7.0, "n": 3000}
    assert scalp.veredito(bom, {"n": 400, "media": 0.5}, base)[0] == "candidata"
    assert scalp.veredito(dict(bom, t=2.6), {"n": 400, "media": 0.5}, base)[0] == "sem_vantagem"   # t 2,6 nao basta
    assert scalp.veredito(bom, {"n": 400, "media": -0.1}, base)[0] == "sem_vantagem"               # morre no estresse
    assert scalp.veredito(dict(bom, fl=1.05), {"n": 400, "media": 0.5}, base)[0] == "sem_vantagem"
    assert scalp.veredito(dict(bom, n=60), {"n": 60, "media": 0.5}, base)[0] == "poucos"
    cod, txt, curto = scalp.veredito(dict(bom, media=-0.2, t=-1.0), {"n": 400, "media": -0.4}, base)
    assert cod == "sem_vantagem" and curto == "média negativa" and "negativo" in txt


# ------------------------------------------------------------------ relatorio do robo

CSV = ("saida;conta;modo;regra;posicao;lado;volume;preco_entrada;preco_saida;resultado;motivo;minutos\r\n"
       "2026.12.15 10:02:11;123;demo;rompimento contrariado;1;compra;0.01;3771.20;3779.20;8.00;alvo;7\r\n"
       "2026.12.15 11:30:40;123;demo;rompimento contrariado;2;venda;0.01;3785.10;3797.12;-12.02;stop;14\r\n"
       "2026.12.16 14:01:59;123;demo;rompimento contrariado;3;compra;0.01;3748.00;3749.10;1.10;a mercado;60\r\n")


def test_relatorio_do_robo():
    pasta = tempfile.mkdtemp()
    try:
        with open(os.path.join(pasta, "OURO_Scalper8_demo_123.csv"), "w", encoding="cp1252", newline="") as f:
            f.write(CSV)
        with open(os.path.join(pasta, "OURO_Scalper8_testador.csv"), "w", encoding="cp1252", newline="") as f:
            f.write(CSV.replace(";demo;", ";testador;"))
        with open(os.path.join(pasta, "outro.csv"), "w") as f:
            f.write("nada")
        reps = scalp.relatorios_do_robo(pasta)
        assert [r["modo"] for r in reps] == ["demo", "testador"]
        d = reps[0]
        assert d["n"] == 3 and d["total"] == -2.92 and d["acerto"] == round(2 / 3, 3)
        assert d["motivos"] == {"alvo": 1, "stop": 1, "a mercado": 1, "a mao": 0} and d["veredito"] == "poucos"
        assert d["ultimas"][0]["motivo"] == "a mercado" and abs(d["ultimas"][2]["pontos"] - 8.0) < 1e-9
        assert abs(d["ultimas"][1]["pontos"] - (3785.10 - 3797.12)) < 1e-9
        assert "veredito" not in reps[1]                       # o testador nao recebe veredito de demo
        assert d["contas"] == 1 and d["regra"] == "rompimento contrariado" and d["alvo"] is None    # robo da 2.0.0
        # 260 operacoes: com lucro consistente passa; sem lucro, nao (acertar 55% com alvo 8 e stop 12 ainda perde)
        linhas = [{"resultado": 8.0 if i % 20 < 11 else -12.0, "saida": "", "regra": "x", "motivo": "alvo"} for i in range(260)]
        aval = scalp.avaliar_robo(linhas, "demo")
        assert aval["acerto"] == 0.55 and aval["media"] == -1.0 and aval["veredito"] == "nao_aprovado"
        linhas = [{"resultado": 8.0 if i % 5 else -12.0, "saida": "", "regra": "x", "motivo": "alvo"} for i in range(250)]
        assert scalp.avaliar_robo(linhas, "demo")["veredito"] == "passou"
        assert scalp.relatorios_do_robo(os.path.join(pasta, "nao_existe")) == []
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


def test_relatorio_soma_as_contas_demo_com_os_mesmos_ajustes():
    """A demo da ActivTrades vence em 30 dias e a regra padrao faz ~50 operacoes por mes: uma conta so nunca chega
    as 200 do veredito."""
    novo = CSV.split("\r\n")[0] + ";alvo;stop;ajustes\r\n"

    def linhas(conta, dia, n, stop="12.00", ajustes="lote 0.01 moeda USD", ganha=5):
        return "".join("2026.%02d.%02d %02d:%02d:00;%s;demo;rompimento contrariado;%d;compra;0.01;4000.00;4008.00;%s;%s;9;8.00;%s;%s\r\n" % (
            1 + dia // 28, 1 + dia % 28, i // 60, i % 60, conta, i, "8.00" if i % ganha else "-12.05",
            "alvo" if i % ganha else "stop", stop, ajustes) for i in range(n))

    pasta = tempfile.mkdtemp()
    try:
        def grava(nome, texto):
            with open(os.path.join(pasta, "OURO_Scalper8_%s.csv" % nome), "w", encoding="cp1252", newline="") as f:
                f.write(texto)
        for i in range(4):                                     # quatro contas de um mes, da mais nova para a mais velha
            grava("demo_%d" % (900 - i), novo + linhas(str(900 - i), 28 * i, 55))
        d, = scalp.relatorios_do_robo(pasta)
        assert d["n"] == 220 and d["contas"] == 4 and d["veredito"] == "passou"      # 80% no alvo: so para o teste
        assert d["de"][:10] == "2026.01.01" and d["ate"][:10] == "2026.04.01"        # em ordem de tempo, nao de arquivo
        # o robo em dois graficos grava a mesma operacao duas vezes: conta uma
        grava("demo_900", novo + linhas("900", 0, 55) * 2)
        assert [r["n"] for r in scalp.relatorios_do_robo(pasta)] == [220]
        # outro stop, outro lote ou outra moeda e outro teste, mesmo na mesma conta
        grava("demo_901", novo + linhas("901", 120, 30, stop="5.00") + linhas("901", 121, 20, ajustes="lote 0.05 moeda USD"))
        reps = scalp.relatorios_do_robo(pasta)
        assert [(r["n"], r["stop"], r["contas"]) for r in reps] == [(20, 12.0, 1), (30, 5.0, 1), (220, 12.0, 4)]
        assert [r["veredito"] for r in reps] == ["poucos", "poucos", "passou"]       # o mais recente primeiro
        # arquivo comecado na 2.0.0 (cabecalho antigo) e continuado pelo robo novo: as linhas novas valem inteiras
        for f in os.listdir(pasta):
            os.remove(os.path.join(pasta, f))
        grava("demo_123", CSV + linhas("123", 11 * 28 + 20, 40))      # 21/12, depois das linhas da 2.0.0
        reps = scalp.relatorios_do_robo(pasta)
        assert [(r["n"], r["alvo"], r["stop"]) for r in reps] == [(40, 8.0, 12.0), (3, None, None)]
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


# ------------------------------------------------------------------ painel com o MT5 (falso)

def test_candles_do_laboratorio_aceitam_configuracao_ruim():
    import app
    old = dict(app.CONFIG)
    try:
        for valor, esperado in ((None, 100000), ("abc", 100000), (50, scalp.AQUECIMENTO + 2000), (10 ** 9, 200000),
                                ("60000", 60000), (0, 100000)):
            app.CONFIG["scalp_candles_lab"] = valor
            assert app.candles_do_laboratorio() == esperado, (valor, app.candles_do_laboratorio())
    finally:
        app.CONFIG.clear()
        app.CONFIG.update(old)


def test_api_scalp_usa_so_o_mt5():
    import app
    from test_mt5 import Sandbox, feed
    pasta = tempfile.mkdtemp()
    old = dict(app.CONFIG)
    try:
        with open(os.path.join(pasta, "OURO_Scalper8_demo_123.csv"), "w", encoding="cp1252", newline="") as f:
            f.write(CSV)
        app.CONFIG.update({"mt5_common_files": pasta, "scalp_candles_lab": 6000})
        f = feed(fast=False)
        with Sandbox(f):
            # sem o MT5: nada e calculado, mas o relatorio do robo continua visivel
            d = app.api_scalp()
            assert d["agora"]["ok"] is False and "não conectado" in d["agora"]["motivo"] and d["robo"][0]["n"] == 3
            try:
                app.api_scalp_lab()
                raise AssertionError("o laboratorio deveria exigir o MetaTrader 5")
            except app.SourceDown:
                pass
            f.connect()
            d = app.api_scalp()
            assert d["symbol"] == "GOLD" and d["agora"]["ok"] and abs(d["agora"]["spread"] - 0.30) < 0.011
            assert d["contrato"] == 100.0 and d["padrao"]["regra"] == 0 and len(d["regras"]) == 6
            pedidos = [c for c in fake_calls() if c[0] == "copy_rates_from_pos"]
            assert pedidos and all(c[2] == 1 for c in pedidos[-1:])        # candles de M1
            lab = app.api_scalp_lab()
            assert lab["ok"] and lab["candles"] >= 5000 and lab["symbol"] == "GOLD" and len(lab["linhas"]) == 18
            assert lab["spread_mediano"] == 0.25                           # o spread que o MT5 informa no candle
    finally:
        app.CONFIG.clear()
        app.CONFIG.update(old)
        shutil.rmtree(pasta, ignore_errors=True)


def fake_calls():
    import MetaTrader5 as fake
    return fake.STATE["calls"]


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
