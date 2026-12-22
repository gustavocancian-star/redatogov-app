"""Testes do script OURO_Configurar.mq5 rodando num MetaTrader 5 SIMULADO (mt5_grafico.h).

    python tests/test_configurar_script.py

Confere o que ele deixa nos graficos do ouro (cores, indicador, o que sai e o que fica), os modelos gravados, o
registro do que mudou e o resultado que o instalador le. Sem compilador C++ neste computador, os testes sao pulados.
"""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from mt5_grafico import Terminal, pulado  # noqa: E402

AGORA = int(time.time())
LEITURA, MEDIAS = "OURO Leitura IA", "OURO Medias"
NOSSOS = ("1m", "5m", "15m", "1h", "4h")
AZUL, PRETO, BRANCO = 0 | (90 << 8) | (230 << 16), 0, 0xFFFFFF
MODELO, COPIA = "XAUUSD_OPERACAO_LIMPA", "default-original"


def pedido(pasta, **troca):
    campos = dict(token="T1", utc=AGORA - 20, simbolo="GOLD", provisorio="GOLD", fechar=1, robo=0, programa=0)
    campos.update(troca)
    os.makedirs(os.path.join(pasta, "GoldTFM"), exist_ok=True)
    with open(os.path.join(pasta, "GoldTFM", "pedido.txt"), "w", encoding="ascii", newline="") as f:
        f.write("#GoldTFM-pedido;2\r\n" + "".join("%s;%s\r\n" % kv for kv in campos.items()))


def resultado(pasta):
    """-> (campos, {periodo: (certo?, o que falta)}, [(grafico, mudanca)])"""
    with open(os.path.join(pasta, "GoldTFM", "configuracao.txt"), encoding="ascii", newline="") as f:
        texto = f.read()
    assert texto.startswith("#GoldTFM-resultado;2\r\n") and texto.endswith("#END\r\n") and "\n" not in texto.replace("\r\n", "")
    campos, conf, reg = {}, {}, []
    for linha in texto.split("\r\n")[1:-2]:
        k, v = linha.split(";", 1)
        if k == "conf":
            graf, certo, falta = v.split(";", 2)
            conf[graf] = (certo == "1", falta)
        elif k == "graf":
            campos.setdefault("ids", {})[v.split(";")[0]] = int(v.split(";")[1])
        elif k == "reg":
            reg.append(tuple(v.split(";", 1)))
        else:
            assert k not in campos, "campo repetido: %s" % k
            campos[k] = v
    return campos, conf, reg


class Rodada:
    """Um terminal simulado com o script pronto para rodar. antes: comandos que montam os graficos do usuario."""

    def __init__(self, grafico="GOLD", periodo="2m", antes=(), compilados=None, simbolos=None, **ped):
        self.pasta = tempfile.mkdtemp()
        if ped.pop("com_pedido", True):
            pedido(self.pasta, **ped)
        if simbolos:
            os.environ["SIM_SIMBOLOS"] = simbolos
        try:
            self.t = Terminal("OURO_Configurar.mq5", self.pasta, grafico, periodo, script=True,
                              compilados=["GoldTFM\\OURO_Leitura_IA"] if compilados is None else compilados)
        finally:
            os.environ.pop("SIM_SIMBOLOS", None)
        self.t.manda("agora %d 7200" % AGORA, *antes)
        self.antes = {i: dict(g) for i, g in self.t.lista()[0].items()}
        self.t.manda("roda")
        self.graficos, self.modelos = self.t.lista()
        self.campos, self.conf, self.reg = resultado(self.pasta) if os.path.exists(
            os.path.join(self.pasta, "GoldTFM", "configuracao.txt")) else ({}, {}, [])

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.t.fecha()

    def do_ouro(self, simbolo="GOLD"):
        return {g["periodo"]: g for g in self.graficos.values() if g["simbolo"] == simbolo}


def no_padrao(g):
    assert g["modo"] == 1 and g["cor_fundo"] == BRANCO, g
    assert g["cor_alta"] == g["cor_corpo_alta"] == AZUL and g["cor_baixa"] == g["cor_corpo_baixa"] == PRETO, g
    assert not g.get("grade") and not g.get("volume") and not g.get("linha_ask") and g["linha_bid"] and not g.get("ohlc"), g
    assert not g.get("descricoes") and g["margem"] and g["cor_texto"] == 0x141414, g
    return True


def test_terminal_novo_fica_com_os_cinco_graficos():
    if pulado():
        return
    with Rodada() as r:
        ouro = r.do_ouro()
        assert sorted(ouro) == sorted(NOSSOS) and len(r.graficos) == 5                          # o provisorio (M2) foi fechado
        for g in ouro.values():
            assert no_padrao(g) and g["indicadores"] == [[LEITURA]] and g["escala"] == 3
        c = r.campos
        assert (c["token"], c["ok"], c["nota"], c["simbolo"], c["falhas"]) == ("T1", "1", "", "GOLD", "")
        assert c["graficos"] == c["novos"] == "M5,M15,H1,M1,H4" and c["modelo"] == MODELO and c["modelo_padrao"] == "1"
        assert c["robo_em"] == "" and c["robo_modelo"] == "" and c["copia_padrao"] == "nova" and c["build"] == "4000"
        assert r.conf == {k: (True, "") for k in ("M1", "M5", "M15", "H1", "H4")}
        assert c["fotos"] == ",".join("GOLD_%s.png" % k for k in ("M5", "M15", "H1", "M1", "H4"))
        foto = open(os.path.join(r.pasta, "GoldTFM", "telas", "GOLD_H1.png")).read().split()
        assert foto[1:3] == ["GOLD", "1h"] and int(foto[3]) > 1200 and int(foto[4]) > 620         # com as escalas de preco e de tempo
        assert {k: r.graficos[i]["periodo"] for k, i in c["ids"].items()} == {"M5": "5m", "M15": "15m", "H1": "1h", "M1": "1m", "H4": "4h"}
        assert ("M5", "grafico aberto") in r.reg and ("M5", "indicador adicionado: " + LEITURA) in r.reg
        assert not os.path.exists(os.path.join(r.pasta, "GoldTFM", "pedido.txt"))                # vale uma vez so
        assert not [a for a in r.t.avisos if a.startswith("ALERTA")]                             # sem janela de aviso na instalacao


def test_modelos_gravados():
    if pulado():
        return
    antes = ["modelo default", "modelo MEU MODELO", "modelo OURO-LIMPO", "desenho 1 minha linha"]
    with Rodada(antes=antes) as r:
        assert set(r.modelos) == {"default", "MEU MODELO", "OURO-LIMPO", MODELO, COPIA}
        for nome in ("MEU MODELO", "OURO-LIMPO", COPIA):                                         # os que existiam, iguais; o padrao, copiado
            assert r.modelos[nome]["cor_fundo"] == 0x123456 and r.modelos[nome]["cor_alta"] == 0x00FF00, nome
        limpo, padrao = r.modelos[MODELO], r.modelos["default"]
        assert no_padrao(limpo) and limpo["indicadores"] == [[LEITURA]] and limpo["objetos"] == [] and limpo["robo"] == ""
        assert no_padrao(padrao) and padrao["indicadores"] == [[]] and padrao["objetos"] == []   # grafico novo de qualquer ativo: so as cores
        assert ("modelos", "salvo: " + MODELO) in r.reg
    # sem conseguir guardar o modelo padrao de antes, ele nao e trocado
    with Rodada(antes=["modelo default", "falha ChartSaveTemplate default-original"]) as r:
        assert r.modelos["default"]["cor_fundo"] == 0x123456 and r.campos["modelo_padrao"] == "0" and r.campos["copia_padrao"] == "falhou"
        assert r.campos["ok"] == "1" and any("modelo padrao nao foi trocado" in x for _, x in r.reg)
    with Rodada(antes=["falha ChartSaveTemplate " + MODELO]) as r:
        assert r.campos["ok"] == "0" and r.campos["modelo"] == "" and any("nao consegui salvar" in x for _, x in r.reg)


def test_o_que_e_do_usuario_fica():
    """Desenhos, robo, indicadores, zoom e o grafico de outro ativo continuam; so saem as pecas antigas do Gold TFM."""
    if pulado():
        return
    antes = ["abre GOLD 5m MeuRobo", "desenho 2 tendencia que eu fiz", "opcao 2 11 5", "indicador 2 0 " + MEDIAS, "indicador 2 0 Moving Average(9)",
             "indicador 2 1 RSI(14)", "indicador 2 2 ATR(14)", "indicador 2 3 MACD(12,26,9)",
             "abre GOLD 1h", "indicador 3 0 Bands(20)", "indicador 3 1 RSI(14)",
             "abre EURUSD 5m", "indicador 4 0 Ichimoku(9,26,52)", "opcao 4 2 1", "abre GOLD 1d", "abre GOLD 5m"]
    with Rodada(antes=antes) as r:
        m5 = r.graficos[2]
        assert no_padrao(m5) and m5["robo"] == "MeuRobo" and m5["escala"] == 5
        assert m5["indicadores"] == [["Moving Average(9)", LEITURA], ["MACD(12,26,9)"]]
        assert [o["nome"] for o in m5["objetos"]][0] == "tendencia que eu fiz"
        assert r.graficos[3]["indicadores"] == [["Bands(20)", LEITURA], ["RSI(14)"]]             # RSI posto pelo usuario fica
        euro = r.graficos[4]                                                                     # outro ativo: so as cores
        assert euro["cor_fundo"] == BRANCO and euro["cor_corpo_alta"] == AZUL and euro["indicadores"] == [["Ichimoku(9,26,52)"]] and euro["volume"] == 1
        assert r.graficos[6]["indicadores"] == [[LEITURA]] and no_padrao(r.graficos[6])          # o segundo grafico M5 tambem entra
        assert r.campos["novos"] == "M15,M1,H4" and r.campos["outros_graficos"] == "2" and r.campos["ok"] == "1"
        do_m5 = [x for g, x in r.reg if g == "M5"]
        for trecho in ("indicador retirado: " + MEDIAS, "indicador retirado: RSI(14)", "indicador retirado: ATR(14)", "grade: 1 -> 0",
                       "volume no rodape: 1 -> 0", "cor do fundo: 0,0,0 -> 255,255,255"):
            assert trecho in do_m5, (trecho, do_m5)
        assert not any("MACD" in x or "Moving" in x or "MeuRobo" in x for _, x in r.reg)


def test_rodar_de_novo_nao_muda_nada():
    if pulado():
        return
    with Rodada() as r:
        pedido(r.pasta, token="T2")
        r.t.manda("abre GOLD 2m")
        primeiro = {i: g for i, g in r.graficos.items()}
        r.t.manda("roda")
        graficos, modelos = r.t.lista()
        campos, conf, reg = resultado(r.pasta)
        assert campos["token"] == "T2" and campos["novos"] == "" and campos["ok"] == "1" and all(ok for ok, _ in conf.values())
        assert campos["copia_padrao"] == "existente"                                             # a copia do original nunca e sobrescrita
        assert modelos[COPIA]["cor_fundo"] == 0
        for i, g in primeiro.items():
            assert graficos[i] == g, i
        assert [x for x in reg if x[0] != "modelos"] == [], reg


def test_robo_de_stop_e_alvo():
    """O instalador liga o robo no grafico provisorio; o script so grava o modelo dele, para o instalador copiar."""
    if pulado():
        return
    with Rodada(antes=["robo 1 OURO_StopAlvo"], robo=1) as r:
        assert r.campos["robo_em"] == "" and r.campos["robo_modelo"] == "GoldTFM-robo"
        assert r.modelos["GoldTFM-robo"]["robo"] == "OURO_StopAlvo" and r.modelos[MODELO]["robo"] == ""
        assert all(g["robo"] == "" for g in r.graficos.values())                                 # o script nao poe robo em grafico nenhum
    # ja esta num grafico salvo: nada a fazer (o do grafico provisorio nao conta)
    with Rodada(antes=["robo 1 OURO_StopAlvo", "abre GOLD 15m OURO_StopAlvo"], robo=1) as r:
        assert r.campos["robo_em"] == "15" and r.campos["robo_modelo"] == "" and "GoldTFM-robo" not in r.modelos
        assert r.do_ouro()["15m"]["robo"] == "OURO_StopAlvo"
    # o terminal nao ligou o robo, ou nao deu para gravar o modelo: conta o que houve e segue com os graficos
    with Rodada(robo=1) as r:
        assert r.campos["robo_modelo"] == "" and r.campos["ok"] == "1" and any(g == "robo" and "nao ligou" in x for g, x in r.reg)
    with Rodada(antes=["robo 1 OURO_StopAlvo", "falha ChartSaveTemplate GoldTFM-robo"], robo=1) as r:
        assert r.campos["robo_modelo"] == "" and any(g == "robo" and "nao consegui gravar" in x for g, x in r.reg)
    with Rodada(antes=["robo 1 OURO_StopAlvo"], robo=0) as r:
        assert r.campos["robo_modelo"] == "" and "GoldTFM-robo" not in r.modelos


def test_problemas_sao_contados():
    if pulado():
        return
    with Rodada(compilados=[]) as r:                                                             # indicador nao compilado
        assert r.campos["ok"] == "0" and r.conf["M5"] == (False, "sem o indicador " + LEITURA) and r.campos["modelo"] == ""
        assert no_padrao(r.do_ouro()["5m"]) and any("nao encontrado em MQL5\\Indicators\\GoldTFM" in x for _, x in r.reg)
    with Rodada(antes=["falha ChartOpen 4h"]) as r:                                              # um grafico nao abriu: os outros seguem
        assert r.campos["ok"] == "0" and r.campos["falhas"] == "H4" and r.campos["graficos"] == "M5,M15,H1,M1" and "H4" not in r.conf
    with Rodada(antes=["falha ChartOpen 3m"]) as r:                                              # sem o provisorio dos modelos
        assert r.campos["ok"] == "0" and r.campos["modelo"] == "" and len(r.do_ouro()) == 5
    with Rodada(antes=["falha ChartScreenShot"]) as r:
        assert r.campos["ok"] == "1" and r.campos["fotos"] == "" and any("foto" in x for _, x in r.reg)
    with Rodada(grafico="EURUSD", simbolo="", simbolos="EURUSD,SILVER,XAUEUR", provisorio="EURUSD") as r:
        assert r.campos["ok"] == "0" and "nao encontrei o ouro" in r.campos["nota"] and r.campos["simbolo"] == "" and not r.modelos


def test_acha_o_ouro_na_corretora():
    if pulado():
        return
    for lista, certo in (("EURUSD,XAUEUR,XAUUSD.r,GOLDmicro", "XAUUSD.r"), ("SILVER,GOLD,XAUUSD", "XAUUSD"), ("GOLDMINERS,GOLD.ETF,GOLD#", "GOLD#")):
        with Rodada(grafico="EURUSD", simbolo="", simbolos=lista + ",EURUSD", provisorio="EURUSD") as r:
            assert r.campos["simbolo"] == certo, (lista, r.campos)


def test_aberto_a_mao():
    """Dois cliques no Navegador: sem pedido do instalador, avisa na tela e nao fecha o grafico em que rodou."""
    if pulado():
        return
    with Rodada(periodo="5m", com_pedido=False, antes=["desenho 1 minha linha"]) as r:
        assert r.campos["token"] == "" and r.campos["ok"] == "1" and sorted(r.do_ouro()) == sorted(NOSSOS) and 1 in r.graficos
        assert any(a.startswith("ALERTA Graficos do ouro (GOLD) no padrao: M5,M15,H1,M1,H4. Modelo %s salvo." % MODELO) for a in r.t.avisos), r.t.avisos
        assert "minha linha" in [o["nome"] for o in r.graficos[1]["objetos"]]
    # pedido velho (o computador desligou no meio, por exemplo) nao fecha grafico nenhum
    with Rodada(utc=AGORA - 5000) as r:
        assert r.campos["token"] == "" and 1 in r.graficos


def test_remover_tira_so_as_marcacoes_da_ia():
    """OURO_Remover_Marcacoes: sai o indicador (o novo e o antigo) e os desenhos dele; o resto do grafico fica."""
    if pulado():
        return
    pasta = tempfile.mkdtemp()
    with Terminal("OURO_Remover_Marcacoes.mq5", pasta, "GOLD", "5m", script=True) as t:
        t.manda("indicador 1 0 " + LEITURA, "indicador 1 0 Moving Average(9)", "indicador 1 1 RSI(14)", "desenho 1 XAUIA_btn_1",
                "desenho 1 XAUIA_m12", "desenho 1 Trendline 48213", "desenho 1 minha marca",
                "abre GOLD 1h MeuRobo", "indicador 2 0 OURO Marcacoes", "indicador 2 0 " + MEDIAS, "desenho 2 GTFM_1",
                "abre EURUSD 5m", "indicador 3 0 Bands(20)", "desenho 3 Horizontal Line 7", "roda")
        g, _ = t.lista()
        assert g[1]["indicadores"] == [["Moving Average(9)"], ["RSI(14)"]], g[1]["indicadores"]
        assert [o["nome"] for o in g[1]["objetos"]] == ["Trendline 48213", "minha marca"], g[1]["objetos"]
        assert g[2]["indicadores"] == [[MEDIAS]] and g[2]["objetos"] == [] and g[2]["robo"] == "MeuRobo"
        assert g[3]["indicadores"] == [["Bands(20)"]] and [o["nome"] for o in g[3]["objetos"]] == ["Horizontal Line 7"]
        aviso = [a for a in t.avisos if a.startswith("ALERTA")][-1]
        assert "removidos: 2" in aviso and "apagados: 3" in aviso and "OURO_Configurar" in aviso, aviso
        t.manda("roda")                                                             # de novo: nada a tirar, e diz isso
        t.lista()
        assert "Nenhum indicador" in [a for a in t.avisos if a.startswith("ALERTA")][-1]


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
