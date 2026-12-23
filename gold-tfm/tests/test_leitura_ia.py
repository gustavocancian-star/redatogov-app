"""Executa o indicador OURO_Leitura_IA num MetaTrader 5 SIMULADO (mt5_grafico.h) e confere o que o operador ve.

A regra principal vira geometria: nenhum texto, seta ou janela por cima dos candles; linhas finas e faixas sempre atras
deles; etiquetas sem se sobrepor. Tambem confere os tres modos, as explicacoes ao passar o mouse, os cliques, as
categorias, o que fica guardado e o que acontece quando o programa para.

    python tests/test_leitura_ia.py

Na parte do assistente, confere que cada aviso toca uma vez so (com dois graficos de verdade disputando a mesma trava),
que o botao Silenciar cala so o MetaTrader e que o programa fica sabendo na hora.

Precisa de g++ ou clang++ (sem compilador, os testes sao pulados). Nao substitui o MetaTrader 5 de verdade: confere a
logica do indicador, nao o desenho do terminal.
"""
import os
import re
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import mt5bridge as br  # noqa: E402
import painel  # noqa: E402
import visual  # noqa: E402
from mt5_grafico import Terminal, pulado  # noqa: E402
from test_scenario import news_item, news_snap  # noqa: E402
from test_visual import item, leitura, mtf, saude_ok  # noqa: E402

FUSO = 7200
MODOS = {"limpo": "Limpo", "analise": "Análise", "completo": "Completo"}


class Caso:
    """Os arquivos que o programa grava para um periodo e o grafico simulado que os le."""

    def __init__(self, semente=1, tf="5m", simbolo="GOLD", codigo="ok", texto="Conectado e recebendo dados"):
        self.tf, self.dir = tf, tempfile.mkdtemp()
        os.makedirs(os.path.join(self.dir, "MQL5", "Files"))
        self.bars, self.an, self.sc, self.now = leitura(semente, tf)
        self.news, self.events = news_snap(1, [news_item()]), [{"time": int(self.now + 1500), "impact": "alto", "title": "CPI (inflação)"}]
        self.marks = visual.build(self.an, self.sc, self.news, self.events, self.now, None, True, self.bars)
        self.bid = self.bars[-1][4]
        self.simbolo, self.codigo, self.texto = simbolo, codigo, texto
        self.grava()

    def grava(self, marks=None, idade=0):
        now = self.now - idade
        marks = self.marks if marks is None else marks
        status = painel.status(saude_ok(), [item("ok")], now, now - 1, now - 1)
        p = painel.build(self.an, self.sc, marks, {"bid": self.bid, "ask": self.bid + 0.3, "spread": 0.3}, self.bars, self.tf,
                         mtf(**{"1h": "up", "4h": "down"}), self.news, self.events, status, now)
        self.seq, texto = br.marks_text(self.tf, marks, FUSO, now)
        assert br.write(self.dir, "marcas_%s.txt" % self.tf, texto)[0]
        meta = {"symbol": self.simbolo, "bid": self.bid, "ask": self.bid + 0.3, "version": "3.0", "code": self.codigo, "text": self.texto}
        assert br.write(self.dir, "estado.txt", br.state_text(meta, {self.tf: p}, {self.tf: self.seq}, now, FUSO))[0]

    def abre(self, largura=1300, altura=640, escala=3, globais=(), simbolo="GOLD", dpi=96, antes=(), terminal=None):
        t = Terminal("OURO_Leitura_IA.mq5", os.path.join(self.dir, "MQL5", "Files"), simbolo=simbolo, periodo=self.tf, globais=terminal)
        t.manda("tela %d %d %d" % (largura, altura, escala), "dpi %d" % dpi, "agora %d %d" % (self.now + 1, FUSO),
                "preco %.2f %.2f" % (self.bid, self.bid + 0.3))
        t.candles([[b[0] + FUSO] + b[1:5] for b in self.bars])
        t.manda(*["global %s %g" % (k, v) for k, v in globais], *antes)
        return t.manda("liga", "calcula", "mudou", "tempo 2", "mudou", "tempo 1")

    def marca(self, mid):
        return next(m for m in self.marks if m["id"] == mid)


# ------------------------------------------------------------------ geometria

def cruza(a, b, folga=0.0):
    return a[0] < b[2] - folga and b[0] < a[2] - folga and a[1] < b[3] - folga and b[1] < a[3] - folga


def y_de(tela, p):
    return (tela["pmax"] - p) / (tela["pmax"] - tela["pmin"]) * tela["H"]


def velas(tela):
    """Caixa de cada candle na tela: (corpo, pavio)."""
    meio = {1: 0.5, 2: 0.5, 4: 1.5, 8: 2.5, 16: 5.5, 32: 11.5}[tela["passo"]]
    out = []
    for x, o, h, l, c, *_ in tela["barras"]:
        out.append(((x - meio, y_de(tela, max(o, c)), x + meio, y_de(tela, min(o, c)) + 1), (x - 0.5, y_de(tela, h), x + 0.5, y_de(tela, l) + 1)))
    return out


def marcas(tela, tipos=("texto", "seta")):
    return {n: o for n, o in tela["objetos"].items() if n.startswith("XAUIA_M_") and o["tipo"] in tipos}


def botao(t, texto):
    """Clica no botao com esse texto (em grafico estreito os botoes dos modos trazem so a primeira letra)."""
    letras = [o for o in t.mostra()["objetos"].values() if o["tipo"] == "letra"]
    o = next((o for o in letras if o.get("texto") == texto), None) or next(o for o in letras if o.get("texto") == texto[0])
    return t.manda("clique %d %d" % (o["x"] + 4, o["y"] + 5), "tempo 1")


def textos(tela, prefixo="XAUIA_P"):
    return [o.get("texto", "") for n, o in tela["objetos"].items() if n.startswith(prefixo) and o["tipo"] == "letra"]


def caixas_do_painel(tela):
    return [(o["x"], o["y"], o["x"] + o["larg"], o["y"] + o["alt"]) for n, o in tela["objetos"].items()
            if n.startswith("XAUIA_P") and o["tipo"] == "quadro"]


def resposta(c, t):
    """O arquivo de volta depois de o indicador atender a todos os comandos enviados."""
    t.mostra()
    return br.read_returns(c.dir)[c.tf]


def titulo(rotulo):
    """Na janelinha o titulo do motivo e curto, para caber em duas colunas."""
    return "Motivo" if rotulo == "Por que a IA marcou" else rotulo


def margem(tela):
    """Precos escritos nas etiquetas da margem direita, de cima para baixo."""
    fila = sorted((o["caixa"][1], o["texto"]) for o in marcas(tela, ("texto",)).values())
    achados = (re.match(r"(?:R|S|SL|TP|Compra\??|Venda\??) (\d{1,3}(?:\.\d{3})*,\d\d)", texto) for _, texto in fila)
    return [float(a.group(1).replace(".", "").replace(",", ".")) for a in achados if a]


def ids(tela):
    return {n[len("XAUIA_M_"):].rsplit("_", 1)[0] for n in tela["objetos"] if n.startswith("XAUIA_M_")}


# ------------------------------------------------------------------ testes

def test_nada_cobre_os_candles():
    """Tres modos, varios graficos, periodos e tamanhos de janela."""
    if pulado():
        return
    n = 0
    for semente, tf, larg, alt, escala, dpi in (
            (1, "5m", 1300, 640, 3, 96), (2, "1m", 1300, 640, 3, 96), (3, "15m", 1000, 520, 3, 96), (4, "1h", 1600, 800, 4, 96),
            (5, "4h", 1300, 640, 2, 96), (6, "5m", 760, 420, 3, 96), (7, "5m", 1300, 640, 1, 96), (127, "4h", 1920, 420, 5, 96),
            (180, "1m", 760, 640, 4, 144), (188, "5m", 760, 300, 1, 96), (191, "4h", 1600, 640, 5, 120), (216, "1h", 1600, 420, 2, 144),
            (48, "1m", 1920, 420, 2, 120), (77, "15m", 760, 300, 2, 120)):                    # etiqueta larga que nao cabe na ordem dos precos
        t = Caso(semente, tf).abre(larg, alt, escala, dpi=dpi)
        for modo in ("limpo", "analise", "completo"):
            if modo != "limpo":
                botao(t, MODOS[modo])
            tela, onde = t.mostra(), (semente, tf, modo)
            assert not t.avisos, t.avisos[:3]                                          # nomes e textos dentro do limite do terminal
            caixas, painel_ = velas(tela), caixas_do_painel(tela)
            soltos = marcas(tela)
            for nome, o in soltos.items():
                c = o["caixa"]
                n += 1
                assert not o["atras"], (onde, nome)
                f = 6 if o["tipo"] == "seta" else 1                                                              # seta no topo: ate meia seta
                assert c[0] >= -f and c[1] >= -f and c[3] <= alt + f and c[2] <= larg + f, (onde, nome, c)        # dentro do grafico
                assert not any(cruza(c, q, 0.6) for q in painel_), (onde, nome, c)                                # nem embaixo do painel
                for corpo, pavio in caixas:
                    assert not cruza(c, corpo, 0.6) and not cruza(c, pavio, 0.6), (onde, nome, o.get("texto"), c, corpo, pavio)
            nomes = sorted(soltos)
            for i, a in enumerate(nomes):
                for b in nomes[i + 1:]:
                    assert not cruza(soltos[a]["caixa"], soltos[b]["caixa"], 0.6), (onde, a, b, soltos[a]["caixa"], soltos[b]["caixa"])
            niveis = margem(tela)
            assert niveis == sorted(niveis, reverse=True), (onde, niveis)             # etiquetas da margem na ordem dos precos
            for nome, o in marcas(tela, ("linha", "retangulo", "vertical")).items():
                assert o["atras"] == 1 and o["espessura"] == 1, (onde, nome)          # linhas finas e faixas atras dos candles
            assert not marcas(tela, ("vertical",))                                    # nenhuma linha atravessa o grafico de cima a baixo
            for nome, o in tela["objetos"].items():
                if nome.startswith("XAUIA_"):
                    assert o["dica"] == "\n" and not o["selecionavel"] and o["oculto"], (onde, nome)     # sem dica amarela nem selecao
        t.fecha()
    assert n > 200, n


def test_armadilha_na_borda_da_tela_tem_etiqueta():
    """Bull trap no ponto mais alto (ou bear trap no mais baixo): sem espaco alem da seta, a etiqueta fica ao lado dela."""
    if pulado():
        return
    borda = 0
    for semente, tf, larg, alt, escala in ((53, "15m", 1600, 640, 3), (58, "1h", 1300, 640, 4), (59, "1h", 1000, 420, 4), (4, "1m", 1600, 420, 4),
                                           (5, "4h", 1300, 420, 4), (0, "1h", 1300, 420, 3)):
        t = Caso(semente, tf).abre(larg, alt, escala)
        for modo in ("limpo", "analise"):
            if modo != "limpo":
                botao(t, MODOS[modo])
            tela = t.mostra()
            for nome, o in marcas(tela, ("seta",)).items():
                if "_M_TR_" not in nome:
                    continue
                onde, s = (semente, tf, modo, nome), o["caixa"]
                texto = tela["objetos"].get(nome.rsplit("_", 1)[0] + "_e")
                assert texto and texto["texto"].startswith("TRAP"), onde                 # nenhuma seta muda
                c = texto["caixa"]
                assert c[0] >= 0 and c[1] >= 0 and c[2] <= larg and c[3] <= alt, (onde, c)
                assert not (c[0] < 200 and c[1] < 14), (onde, c)                          # nem por cima do nome do ativo, no canto
                if s[1] < 16 or s[3] > alt - 16:
                    borda += 1
                    vao = max(s[0] - c[2], c[0] - s[2])
                    assert 0 <= vao <= max(12, tela["passo"]) and cruza((0, c[1], 1, c[3]), (0, s[1], 1, s[3])), (onde, s, c)
        t.fecha()
    assert borda >= 8, borda


def test_faixas_claras_e_estados():
    """Preenchimento quase branco, atras dos candles; tracejado no que ainda se forma, continuo no confirmado."""
    if pulado():
        return
    vistos = set()
    for semente in range(1, 7):
        c = Caso(semente, "5m")
        t = c.abre()
        botao(t, "Completo")
        tela = t.mostra()
        for nome, o in marcas(tela, ("linha", "retangulo")).items():
            m = c.marca(nome[len("XAUIA_M_"):].rsplit("_", 1)[0])
            if o["tipo"] == "retangulo" and o["cheio"]:
                claro = [(o["cor"] >> k) & 255 for k in (0, 8, 16)]
                assert min(claro) >= 200, (nome, claro)                               # faixa clara: candle azul e preto aparecem inteiros
                assert claro == list(visual.rgb(visual.blend(visual.PALETTE[m["color"]]["hex"]))), nome
            elif o["tipo"] == "linha" and m["cat"] == "sr":
                vistos.add((m["state"], o["estilo"]))
        t.fecha()
    assert vistos == {("confirmed", 0), ("possible", 1)}, vistos


def test_modos_e_padrao():
    if pulado():
        return
    c = Caso(1)
    t = c.abre()
    for modo in ("limpo", "analise", "completo"):
        if modo != "limpo":
            botao(t, MODOS[modo])
        quer = {m["id"] for m in visual.visible(c.marks, modo) if m["cat"] != "media"}
        assert ids(t.mostra()) <= quer, (modo, ids(t.mostra()) - quer)
        assert len(ids(t.mostra())) >= 0.6 * len(quer), (modo, len(ids(t.mostra())), len(quer))       # o resto esta fora da tela
    # o modo escolhido fica guardado no terminal e volta no proximo inicio
    t.lista()
    guardado = {k: v for k, v in t.globais.items() if k.startswith("XAUIA_")}
    assert guardado["XAUIA_5m_modo"] == 3
    t.fecha()
    t = c.abre(globais=guardado.items())
    assert ids(t.mostra()) - {m["id"] for m in visual.visible(c.marks, "analise")}
    t.fecha()


def test_explicacao_ao_passar_o_mouse():
    if pulado():
        return
    assert sum(_explicacoes(semente, tf) for semente, tf in ((1, "5m"), (3, "15m"), (4, "1h"))) >= 15


def _explicacoes(semente, tf):
    c = Caso(semente, tf)
    t = c.abre()
    botao(t, "Análise")
    tela, vistas = t.mostra(), 0
    assert not [n for n in tela["objetos"] if n.startswith("XAUIA_J")]                # sem mouse em cima, sem janela
    for nome, o in sorted(marcas(tela, ("texto",)).items()):
        m = c.marca(nome[len("XAUIA_M_"):].rsplit("_", 1)[0])
        x, y = (o["caixa"][0] + o["caixa"][2]) / 2, (o["caixa"][1] + o["caixa"][3]) / 2
        t.manda("mouse %d %d" % (x, y))
        aberta = t.mostra()
        janela = {n: v for n, v in aberta["objetos"].items() if n.startswith("XAUIA_J")}
        if nome.endswith("t"):                                                        # "SL" e "TP" do mesmo cenario
            continue
        assert janela, nome
        vistas += 1
        escrito = " ".join(v.get("texto", "") for _n, v in sorted(janela.items(), key=lambda k: (k[1]["y"], k[1]["x"])))
        assert m["info"]["nome"].split(" ")[0] in escrito, (nome, escrito[:80])
        for _chave, rotulo in visual.INFO_KEYS[1:]:
            assert titulo(rotulo) in escrito, (nome, rotulo)
        fundo = next(v for v in janela.values() if v["tipo"] == "quadro")
        q = (fundo["x"], fundo["y"], fundo["x"] + fundo["larg"], fundo["y"] + fundo["alt"])
        assert q[0] >= 0 and q[1] >= 0 and q[2] <= tela["W"] and q[3] <= tela["H"], (nome, q)          # inteira dentro do grafico
        assert not (q[0] <= x <= q[2] and q[1] <= y <= q[3]), nome                                     # nunca embaixo do mouse
        for v in janela.values():
            if v["tipo"] == "letra":
                assert v["caixa"][2] <= q[2] + 1 and v["caixa"][3] <= q[3] + 1, (nome, v["texto"])      # texto nao vaza da janela
        t.manda("mouse 3 %d" % (tela["H"] - 3))
        assert not [n for n in t.mostra()["objetos"] if n.startswith("XAUIA_J")], nome                 # saiu de cima: fecha sozinha
    t.fecha()
    return vistas


def test_clique_abre_os_detalhes_no_painel():
    if pulado():
        return
    c = Caso(1)
    t = c.abre()
    nome, o = next((n, o) for n, o in marcas(t.mostra(), ("texto",)).items() if "_M_SR_" in n)
    m = c.marca(nome[len("XAUIA_M_"):].rsplit("_", 1)[0])
    t.manda("clique %d %d" % (o["caixa"][0] + 4, (o["caixa"][1] + o["caixa"][3]) / 2), "tempo 1")
    lado = textos(t.mostra())
    assert m["info"]["nome"] in lado and all(any(r in x for x in lado) for _k, r in visual.INFO_KEYS[1:]), lado
    assert "Mercado" not in lado
    botao(t, next(x for x in lado if "Voltar" in x))
    assert "Mercado" in textos(t.mostra())
    t.fecha()


def test_painel_recolhe_e_ocultar_tudo():
    if pulado():
        return
    c = Caso(1)
    t = c.abre()
    cheio = t.mostra()
    assert all(s in textos(cheio) for s in ("Mercado", "Análise da IA", "Notícias", "Status do robô", "Conectado e recebendo dados"))
    botao(t, ">>")
    curto = t.mostra()
    assert "Mercado" not in textos(curto) and curto["margem_pct"] < cheio["margem_pct"]                # sobra mais grafico
    assert ids(curto) >= ids(cheio)
    botao(t, "<<")
    assert "Mercado" in textos(t.mostra())
    # um clique tira tudo da frente; outro traz de volta. A leitura continua chegando
    botao(t, "Ocultar")
    limpo = t.mostra()
    assert not ids(limpo) and [x for x in textos(limpo)] == ["Mostrar IA"], textos(limpo)
    t.manda("tempo 6")
    r = resposta(c, t)
    assert r["mode"] == 0 and r["marks"] == len(c.marks) and r["visible"] == 0                         # a analise segue inteira
    botao(t, "Mostrar IA")
    assert ids(t.mostra()) == ids(cheio)
    t.fecha()


def test_categorias_so_escondem():
    if pulado():
        return
    c = Caso(1)
    t = c.abre()
    antes = ids(t.mostra())
    botao(t, "Categorias e legenda")
    nomes = textos(t.mostra())
    assert all(x["label"] in nomes for x in visual.CATEGORIES), nomes
    botao(t, "Suportes e resistências")
    depois = ids(t.mostra())
    assert antes - depois == {i for i in antes if i.startswith("SR_")} and len(c.marks) == len(visual.visible(c.marks, "completo"))
    t.lista()
    assert t.globais["XAUIA_5m_cat_sr"] == 1                                          # 1 = categoria desligada
    botao(t, "Suportes e resistências")
    assert ids(t.mostra()) == antes
    t.fecha()


def test_programa_parado_nao_parece_vivo():
    """O programa fechou ha 2 minutos: o painel diz isso, some o verde e nenhum sinal continua na tela."""
    if pulado():
        return
    c = Caso(1)
    t = c.abre()
    assert any(i.startswith(("SG_", "TR_")) for i in ids(t.mostra()))
    t.manda("tempo 120")
    velho = t.mostra()
    lado = " ".join(textos(velho))
    assert "parado há 2 min" in lado and "(antiga)" in lado and "sem resposta há 2 min" in lado
    assert "Conectado e recebendo dados" not in lado and "funcionando" not in lado
    assert not any(i.startswith(("SG_", "TR_")) for i in ids(velho)), ids(velho)
    c.now += 121                                                                      # o programa voltou: tudo volta sozinho
    c.grava()
    t.manda("tempo 3")
    assert "Conectado e recebendo dados" in textos(t.mostra())
    t.fecha()


def test_arquivos_ruins_nao_travam():
    if pulado():
        return
    c = Caso(1)
    pasta = br.folder(c.dir)
    # sem nenhum arquivo: explica o que falta e nao desenha
    vazio = Caso(1)
    for f in os.listdir(br.folder(vazio.dir)):
        os.remove(os.path.join(br.folder(vazio.dir), f))
    t = vazio.abre()
    assert not ids(t.mostra()) and "Gold TFM" in " ".join(textos(t.mostra())) and not t.avisos
    t.fecha()
    # arquivo de marcacoes cortado no meio (sem a linha final): fica com a ultima leitura boa
    t = c.abre()
    bom = ids(t.mostra())
    caminho = os.path.join(pasta, "marcas_5m.txt")
    texto = open(caminho, encoding="utf-8", newline="").read()
    estado = open(os.path.join(pasta, "estado.txt"), encoding="utf-8", newline="").read()
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        f.write(texto[:len(texto) // 2].replace(";%d;" % c.seq, ";123;"))
    with open(os.path.join(pasta, "estado.txt"), "w", encoding="utf-8", newline="") as f:
        f.write(estado.replace("SEQ;5m;%d" % c.seq, "SEQ;5m;123"))
    t.manda("tempo 4")
    assert ids(t.mostra()) == bom
    t.fecha()
    # analise de outro simbolo: nao desenha no grafico do ouro de outro ativo
    t = Caso(1).abre(simbolo="EURUSD")
    assert not ids(t.mostra()), ids(t.mostra())
    t.fecha()


def test_resposta_ao_programa():
    """O arquivo de volta traz a leitura, a tela e os indicadores nativos: e o que a auditoria confere."""
    if pulado():
        return
    c = Caso(1)
    t = c.abre()
    t.manda("mouse 400 300", "tempo 6")
    r = resposta(c, t)
    ind = c.an["indicators"]
    assert r["seq"] == c.seq and r["marks"] == len(c.marks) and r["mode"] == 1 and r["panel"] == 1 and r["selftest"] == 1
    assert 0 < r["visible"] <= 8 and abs(r["bid"] - c.bid) < 0.006 and r["bar"] - FUSO == c.bars[-2][0]
    for k, tol in (("ema20", 0.02), ("ema50", 0.02), ("ema200", 0.02), ("rsi", 0.06), ("atr", 0.01)):
        assert abs(r[k] - ind[k]) <= tol, (k, r[k], ind[k])
    t.fecha()


def test_sair_limpa_so_o_que_e_nosso():
    if pulado():
        return
    c = Caso(1)
    t = c.abre(antes=("desenho 1 minha linha de tendencia",))
    assert len(t.mostra()["objetos"]) > 20
    t.manda("desliga")
    assert list(t.mostra()["objetos"]) == ["minha linha de tendencia"]
    t.fecha()


# ------------------------------------------------------------------ assistente CANCIAN: avisos, som e voz

WAV = b"RIFF" + bytes(60)
AVISOS = [
    dict(seq=41, tipo="risco", prioridade="media", tf="15m", dir=1, title="15 min: volatilidade atípica no ouro",
         resumo="15 min: volatilidade atípica no ouro", text="A última barra andou $16,33, 2,7× a média recente. Espere o preço assentar."),
    dict(seq=42, tipo="oportunidade", prioridade="media", tf="15m", dir=1, title="15 min: possível oportunidade compradora em região de demanda",
         resumo="15 min: possível oportunidade compradora em região de demanda. 3625,91–3631,68.", text="",
         confirma={"texto": "Pavio de rejeição e fechamento de volta acima."}, invalida={"texto": "Fechamento de 15 min abaixo de 3625,91."}),
    dict(seq=43, tipo="confirmacao", prioridade="alta", tf="1h", dir=-1, title="1 h: cenário vendedor confirmado",
         resumo="1 h: cenário vendedor confirmado. Invalida com fechamento de 1 h acima de 3680,11.", text="",
         confirma={"texto": "Fechamento de 1 h abaixo de 3644,33."}, invalida={"texto": "Fechamento de 1 h acima de 3680,11."})]
ATIVO = ("ativo", "Analisando M5, M15, H1", "ok", "Programa no computador")


class Relogio:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def avisos(c, quantos=3, idades=(4000, 900, 30), mostrar=True, estado=ATIVO):
    """O avisos.txt gravado pela classe que o programa usa, com um relogio que o teste controla."""
    rel = Relogio(c.now + 5)
    a = br.Avisos(lambda: c.dir, clock=rel)
    a.linhas = [dict(x, time=int(c.now - i)) for x, i in zip(AVISOS[:quantos], idades)]
    a.grava(rel.t, estado, a.linhas, FUSO, mostrar)
    return a, rel


def anda(rel, segundos, *graficos):
    """O tempo passa para todos os graficos do terminal ao mesmo tempo."""
    for _ in range(segundos):
        rel.t += 1
        for t in graficos:
            t.manda("tempo 1")
    for t in graficos:
        t.mostra()


def sons(*graficos):
    return [x for t in graficos for x in t.avisos if x.startswith("SOM ")]


def cobertos(tela):
    """Letras do painel atras de um quadro ou de uma imagem criados depois delas (no MetaTrader, quem chega depois fica por cima)."""
    objs = [(n, o) for n, o in tela["objetos"].items() if n.startswith(("XAUIA_P", "XAUIA_J"))]
    ruins = []
    for i, (_n, o) in enumerate(objs):
        if o["tipo"] != "letra" or not o.get("texto", "").strip():
            continue
        cx, cy = (o["caixa"][0] + o["caixa"][2]) / 2, (o["caixa"][1] + o["caixa"][3]) / 2
        for m, q in objs[i + 1:]:
            r = (q["x"], q["y"], q["x"] + q["larg"], q["y"] + q["alt"]) if q["tipo"] == "quadro" else (q.get("caixa") if q["tipo"] == "imagem" else None)
            if r and r[0] <= cx <= r[2] and r[1] <= cy <= r[3]:
                ruins.append((o["texto"], m))
    return ruins


def test_letras_nunca_atras_de_um_quadro():
    """Recolher uma secao, abrir as categorias, os detalhes ou um aviso: nenhuma letra pode ficar escondida."""
    if pulado():
        return
    c = Caso(1)
    avisos(c)
    t = c.abre()
    passos = [None, "Categorias", "Suportes e resistências", "< Voltar", "Completo", "Categorias", "< Voltar", "Análise", "Assistente CANCIAN",
              "Notícias", "Mercado", "Análise da IA", "Mercado", "Assistente CANCIAN", "Notícias", "Análise da IA", "Silenciar", "Ativar som",
              "Ocultar", "Mostrar IA", ">>", "<<", "Limpo"]
    for p in passos:
        if p:
            botao(t, next((x for x in textos(t.mostra()) if x.startswith(p)), p))
        assert not cobertos(t.mostra()), (p, cobertos(t.mostra()))
    t.fecha()


def test_avisos_do_assistente_no_painel():
    if pulado():
        return
    c = Caso(1)
    a, rel = avisos(c)
    t = c.abre()
    tela = t.mostra()
    lado, corrido = textos(tela), " ".join(textos(tela))
    assert "Assistente CANCIAN" in lado and "Analisando M5, M15, H1" in lado and "Silenciar" in lado
    assert "Quem fala" in lado and "Programa no computador" in corrido
    # o mais novo vem aberto, com a condicao; os anteriores em uma linha; "confirmou" so no que ja foi confirmado
    assert "1 h: cenário vendedor confirmado" in lado and "Confirmou: fechamento de 1 h abaixo" in corrido and "Invalida: fechamento de 1 h acima" in corrido
    assert "possível oportunidade compradora em região de demanda" in corrido                       # fechado, mas com a direcao
    assert "Confirma: " not in corrido and any(x.startswith("15 min: possível") for x in lado) and any(x.startswith("15 min: volatilidade") for x in lado)
    ordem = [next(o["y"] for o in tela["objetos"].values() if o.get("texto", "").startswith(x)) for x in ("1 h: cen", "15 min: poss", "15 min: vola", "Mercado")]
    assert ordem == sorted(ordem)
    hora = time.strftime("%H:%M", time.gmtime(a.linhas[-1]["time"] - 10800))                     # relogio do computador (Brasil)
    assert hora in lado, (hora, lado)
    # um clique abre outro aviso; outro clique fecha
    velho = next(x for x in lado if x.startswith("15 min: poss"))
    botao(t, velho)
    corrido = " ".join(textos(t.mostra()))
    assert "Confirma: pavio de rejeição" in corrido and "Confirmou:" not in corrido and "3625,91–3631,68" in corrido
    botao(t, next(x for x in textos(t.mostra()) if x.startswith("15 min: poss")))
    assert "Confirma: " not in " ".join(textos(t.mostra()))
    # chegou um aviso novo: ele abre
    a.linhas.append(dict(AVISOS[1], seq=44, time=int(rel.t), title="5 min: possível oportunidade vendedora"))
    a.grava(rel.t, ATIVO, a.linhas, FUSO)
    anda(rel, 2, t)
    assert "5 min: possível oportunidade" in " ".join(textos(t.mostra())) and "Confirma: pavio" in " ".join(textos(t.mostra()))
    # avisos desligados para o MetaTrader: fica so o estado
    a.grava(rel.t, ATIVO, a.linhas, FUSO, False)
    anda(rel, 2, t)
    lado = textos(t.mostra())
    assert "Analisando M5, M15, H1" in lado and not any("cenário" in x or "oportunidade" in x for x in lado)
    t.fecha()


def test_assistente_nunca_parece_vivo_sem_noticia():
    """Verde so com analise conferida ha pouco. Programa fechado: vermelho, "sem contato" e avisos apagados."""
    if pulado():
        return
    verde, amarelo, vermelho = 47 | 100 << 8 | 41 << 16, 111 | 89 << 8, 176 | 32 << 8 | 48 << 16      # COR_OK, COR_AVISO e COR_FALHA
    c = Caso(1)
    a, rel = avisos(c)
    t = c.abre()

    def cor(texto):
        return next(o["cor"] for o in t.mostra()["objetos"].values() if o.get("texto", "").startswith(texto))

    assert cor("Analisando M5") == verde
    a.grava(rel.t, ("ativo", "A última leitura foi há 95 s", "falha", "Programa no computador"), a.linhas, FUSO)
    anda(rel, 2, t)
    assert cor("A última leitura") == vermelho
    a.grava(rel.t, ("silenciado", "Modo Silencioso: a análise continua", "aviso", ""), a.linhas, FUSO)
    anda(rel, 2, t)
    assert cor("Modo Silencioso") == amarelo and "Quem fala" not in textos(t.mostra())
    for _ in range(3):                                                                            # o programa segue vivo, mas nao escreve mais avisos
        c.now += 20
        c.grava()
        anda(rel, 20, t)
    assert cor("Sem contato com o assistente") == vermelho and "Quem fala" not in textos(t.mostra())
    t.fecha()


def test_cada_aviso_toca_uma_vez_em_um_grafico_so():
    """Tres graficos de verdade (um processo cada), a mesma trava: um toca, os outros se calam, e o programa recebe a resposta."""
    if pulado():
        return
    c = Caso(1)
    a, rel = avisos(c)
    globais = os.path.join(c.dir, "globais.txt")
    outros = [Caso(1, tf) for tf in ("15m", "1h")]
    for o in outros:                                                                              # o mesmo terminal: a mesma pasta de arquivos
        o.dir, o.now = c.dir, c.now
        o.grava()
    c.grava()
    gs = [x.abre(terminal=globais) for x in [c] + outros]

    # cada grafico precisa achar o seu periodo no estado.txt; aqui vale o de cada caso, entao confere quem esta pronto
    anda(rel, 1, *gs)
    msgs = [{"id": "m%d" % i} for i in range(4)]
    assert not sons(*gs)
    for i, m in enumerate(msgs[:3]):
        assert a.toca(m, {"wav": WAV, "segundos": 6.0}, rel.t) and not a.confirmou(m)
        anda(rel, 3, *gs)
        a._visto = 0
        assert len(sons(*gs)) == i + 1, sons(*gs)
        assert a.confirmou(m), br.read_returns(c.dir)
        anda(rel, 9, *gs)
        assert len(sons(*gs)) == i + 1                                                            # nada de repetir
    # o programa reiniciou: o numero continua crescendo, e o aviso seguinte toca
    b = br.Avisos(lambda: c.dir, clock=rel)
    b.grava(rel.t, ATIVO, a.linhas, FUSO)
    b.toca(msgs[3], {"wav": WAV, "segundos": 6.0}, rel.t)
    anda(rel, 2, *gs)
    assert len(sons(*gs)) == 4 and [x.split()[1] for x in sons(*gs)][0].startswith("\\Files\\GoldTFM\\aviso_")
    # vencido: o MetaTrader estava parado e so voltou depois do prazo
    b.toca({"id": "velho"}, {"wav": WAV, "segundos": 6.0}, rel.t)
    for t in gs:
        t.manda("passa 30")
    rel.t += 30
    for t in gs:
        t.manda("tempo 1")
    anda(rel, 2, *gs)
    assert len(sons(*gs)) == 4
    for t in gs:
        t.fecha()


def test_primeiro_aviso_com_os_graficos_se_atropelando():
    """A variavel que divide os sons ainda nao existe e os graficos chegam juntos: mesmo assim, um so toca."""
    if pulado():
        return
    c = Caso(1)
    a, rel = avisos(c)
    gs = [c.abre(terminal=os.path.join(c.dir, "globais.txt")) for _ in range(3)]
    for t in gs:
        t.manda("atraso 4000")
    for n in range(12):
        antes = len(sons(*gs))
        for f in ("globais.txt",):                                                                # como num terminal que nunca tocou nada
            os.remove(os.path.join(c.dir, f)) if os.path.exists(os.path.join(c.dir, f)) else None
        for t in gs:
            t.manda("esquece")
            t.mostra()
        a.toca({"id": str(n)}, {"wav": WAV, "segundos": 1.0}, rel.t)
        anda(rel, 2, *gs)
        assert len(sons(*gs)) == antes + 1, (n, sons(*gs)[antes:])
    for t in gs:
        t.fecha()


def test_corte_para_o_som_e_nao_o_seguinte():
    if pulado():
        return
    c = Caso(1)
    a, rel = avisos(c)
    t = c.abre()
    a.toca({"id": "x"}, {"wav": WAV, "segundos": 9.0}, rel.t)
    anda(rel, 2, t)
    assert len(sons(t)) == 1
    a.para()                                                                                      # aviso critico: corta o atual e toca o novo
    a.toca({"id": "y"}, {"wav": WAV, "segundos": 9.0}, rel.t)
    anda(rel, 3, t)
    ordem = [x.split()[0] for x in t.avisos if x.startswith("SOM")]
    assert ordem == ["SOM", "SOM_PARA", "SOM"], ordem
    anda(rel, 12, t)
    a.para()                                                                                      # nada tocando: nao para o som de outro programa
    anda(rel, 2, t)
    assert [x.split()[0] for x in t.avisos if x.startswith("SOM")] == ordem
    t.fecha()


def test_silenciar_cala_so_o_metatrader():
    if pulado():
        return
    c = Caso(1)
    a, rel = avisos(c)
    globais = os.path.join(c.dir, "globais.txt")
    t = c.abre(terminal=globais)
    anda(rel, 5, t)                                                                               # a primeira resposta sai em ate 5 s
    a._visto = 0
    assert a.disponivel(rel.t) and not a.silenciado(rel.t)
    a.toca({"id": "x"}, {"wav": WAV, "segundos": 9.0}, rel.t)
    anda(rel, 2, t)
    botao(t, "Silenciar")                                                                         # no meio da fala: para na hora
    t.mostra()
    assert [x.split()[0] for x in t.avisos if x.startswith("SOM")] == ["SOM", "SOM_PARA"]
    a._visto = 0
    assert a.silenciado(rel.t) and not a.disponivel(rel.t)                                        # o programa sabe e usa outra saida
    lado = " ".join(textos(t.mostra()))
    assert "Som desligado neste MetaTrader" in lado and "Ativar som" in lado and "1 h: cenário vendedor confirmado" in lado    # os avisos continuam
    a.toca({"id": "y"}, {"wav": WAV, "segundos": 9.0}, rel.t)
    anda(rel, 3, t)
    assert len(sons(t)) == 1
    t.fecha()
    t = c.abre(terminal=globais)                                                                  # reiniciou o terminal: continua silenciado
    assert "Ativar som" in textos(t.mostra())
    botao(t, "Ativar som")
    rel.t += 40
    t.manda("passa 40")
    a.grava(rel.t, ATIVO, a.linhas, FUSO)
    a.toca({"id": "z"}, {"wav": WAV, "segundos": 9.0}, rel.t)
    c.now = rel.t
    c.grava()
    anda(rel, 3, t)
    assert len(sons(t)) == 1, t.avisos[-3:]
    t.fecha()


def test_som_que_nao_toca_e_avisado():
    """Arquivo que o terminal nao acha: tenta o outro jeito de escrever o caminho e, sem som, responde que falhou."""
    if pulado():
        return
    c = Caso(1)
    a, rel = avisos(c)
    t = c.abre(antes=("falha PlaySound",))
    m = {"id": "x"}
    a.toca(m, {"wav": WAV, "segundos": 6.0}, rel.t)
    anda(rel, 2, t)
    a._visto = 0
    r = br.read_returns(c.dir)["5m"]
    assert not sons(t) and r["sound"] == a.numero and r["sound_ok"] == 0 and not a.confirmou(m)
    t.fecha()


def test_painel_recolhido_avisa_sem_cobrir_nada():
    if pulado():
        return
    c = Caso(1)
    a, rel = avisos(c)
    for largura, escala in ((1300, 3), (760, 3), (1300, 4)):
        t = c.abre(largura=largura, escala=escala, globais=(("XAUIA_5m_painel", 0),))
        tela = t.mostra()
        nota = [o for n, o in tela["objetos"].items() if "1 h: cenário" in o.get("texto", "")]
        assert len(nota) == 1 and "Mercado" not in textos(tela), (largura, escala, textos(tela))
        assert "Som" in textos(tela)
        caixa = next((o["x"], o["y"], o["x"] + o["larg"], o["y"] + o["alt"]) for o in tela["objetos"].values()
                     if o["tipo"] == "quadro" and o["x"] <= nota[0]["x"] <= o["x"] + o["larg"] and o["y"] <= nota[0]["y"] <= o["y"] + o["alt"])
        for corpo, pavio in velas(tela):
            assert not cruza(caixa, corpo) and not cruza(caixa, pavio), (largura, caixa)
        for n, o in marcas(tela, ("texto",)).items():
            assert not cruza(caixa, o["caixa"], 1), (largura, n)
        t.manda("clique %d %d" % (nota[0]["x"] + 5, nota[0]["y"] + 5), "tempo 1")                  # visto: sai da frente
        assert not any("1 h: cenário" in x for x in textos(t.mostra()))
        t.fecha()
    t = c.abre(globais=(("XAUIA_5m_painel", 0),))
    anda(rel, 100, t)
    a.grava(rel.t, ATIVO, a.linhas, FUSO)
    anda(rel, 1, t)
    assert not any("1 h: cenário" in x for x in textos(t.mostra()))                                # depois de dois minutos some sozinho
    t.fecha()


def test_tudo_oculto_da_para_calar():
    if pulado():
        return
    c = Caso(1)
    a, rel = avisos(c)
    t = c.abre(globais=(("XAUIA_5m_oculto", 1),))
    assert textos(t.mostra()) == ["Mostrar IA"]                                                   # nada mais, nem o aviso curto
    a.toca({"id": "x"}, {"wav": WAV, "segundos": 9.0}, rel.t)
    anda(rel, 2, t)
    assert textos(t.mostra()) == ["Mostrar IA", "Silenciar"] and not cobertos(t.mostra())
    botao(t, "Silenciar")
    assert textos(t.mostra()) == ["Mostrar IA"] and t.avisos[-1].startswith("SOM_PARA")
    t.fecha()


def test_marca_no_painel():
    """A imagem oficial, na escala da tela, dentro da faixa; sem o arquivo, o nome escrito."""
    if pulado():
        return
    origem = os.path.join(os.path.dirname(HERE), "static", "marca", "mt5")
    for dpi, escala in ((96, 100), (120, 125), (144, 150), (168, 150), (192, 200)):
        c = Caso(1)
        assert br.leva_marca(c.dir, origem) == 4 and br.leva_marca(c.dir, origem) == 0            # a segunda vez nao regrava
        avisos(c)
        t = c.abre(largura=2600, altura=1200, dpi=dpi)
        tela = t.mostra()
        im = next(o for o in tela["objetos"].values() if o["tipo"] == "imagem")
        assert im["arquivo"] == "\\Images\\GoldTFM\\marca_%d.bmp" % escala and "caixa" in im
        azul = 10 | (20 << 8) | (35 << 16)
        q = next(o for o in tela["objetos"].values() if o["tipo"] == "quadro" and o["fundo"] == azul)
        assert q["x"] <= im["caixa"][0] and q["y"] <= im["caixa"][1] and im["caixa"][3] <= q["y"] + q["alt"] + 0.5, (dpi, im, q)
        nome, cancian = (next(o for o in tela["objetos"].values() if o.get("texto") == x) for x in ("GOLD TFM", "CANCIAN"))
        assert im["caixa"][0] <= nome["caixa"][0] and nome["caixa"][2] <= im["caixa"][2] and im["caixa"][2] < cancian["caixa"][0], dpi
        assert cancian["cor"] == 224 | (181 << 8) | (82 << 16)
        assert [x for x in cobertos(tela) if x[0] != "GOLD TFM"] == []
        t.fecha()
    c = Caso(1)
    t = c.abre()
    assert "GOLD TFM" in textos(t.mostra()) and "CANCIAN" in textos(t.mostra()) and not cobertos(t.mostra())
    t.fecha()


def test_da_analise_ao_som_no_metatrader():
    """A corrente inteira, com as pecas de verdade: nucleo -> assistente -> arquivo -> indicador -> resposta -> registro."""
    if pulado():
        return
    import assistente
    import nucleo
    from test_assistente import Audio
    c = Caso(1)
    a, rel = avisos(c, 0)
    t = c.abre()
    anda(rel, 6, t)
    nu = nucleo.Nucleo(clock=rel)
    nu.fonte = "mt5"
    ia = assistente.Assistente(nu, Audio(), None, a, clock=rel, usavel=lambda: True,
                               vigia=lambda: {"estado": "analisando", "texto": "Analisando", "ha_s": 1})

    def evento(n, prioridade="media"):
        return nu._emite([("t", n)], "scenario", "oportunidade", "oportunidade", prioridade, "aviso %d" % n, "texto", "Cancian. Aviso %d." % n,
                         "15m", 4000.0, None, 1, validade=300)

    def passa(segundos):
        for _ in range(segundos):
            c.now = rel.t
            c.grava()
            a.grava(rel.t, ATIVO, [], FUSO)
            for _ in range(4):
                ia.passo()
                rel.t += 0.25
            t.manda("tempo 1")
            t.mostra()
        a._visto = 0
    um = evento(1)
    passa(20)
    assert len(sons(t)) == 1 and ia.ultima["saida"] == "mt5" and nu._linha(um["seq"])["voz"]["estado"] == "falado"
    botao(t, "Silenciar")
    passa(2)
    dois = evento(2)
    passa(90)
    assert len(sons(t)) == 1 and nu._linha(dois["seq"])["voz"]["estado"] == "sem_saida"          # so havia o MetaTrader, e ele esta silenciado
    botao(t, "Ativar som")
    passa(2)
    tres = evento(3)
    passa(20)
    assert len(sons(t)) == 2 and nu._linha(tres["seq"])["voz"]["estado"] == "falado"
    t.fecha()


def test_nao_mexe_em_ordens():
    """O indicador so le e desenha: nenhuma funcao de negociacao no codigo."""
    texto = open(os.path.join(os.path.dirname(HERE), "mt5", "OURO_Leitura_IA.mq5"), encoding="ascii").read()
    for proibido in ("OrderSend", "CTrade", "PositionClose", "PositionModify", "OrderDelete", "TRADE_ACTION", "WebRequest", "#import"):
        assert proibido not in texto, proibido


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
