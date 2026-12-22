"""Padrao de cores dos graficos do MetaTrader 5 (pedido do usuario, obrigatorio):

    fundo branco ou cinza muito claro, uniforme; candles de alta azuis e de baixa pretos, com pavio e borda
    da mesma cor do candle; grade desligada (ou cinza extremamente discreto); eixos e precos escuros;
    o mesmo padrao nos cinco periodos, em todos os modelos e nos graficos novos.

    python tests/test_cores.py

Mede as cores escritas no OURO_Configurar.mq5, no OURO_Leitura_IA.mq5 e no painel e o contraste delas com o fundo branco (formula do WCAG 2). O que o
script aplica em cada grafico, modelo e grafico novo e conferido em test_configurar_script.py, com ele rodando no simulador.
"""
import colorsys
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import visual  # noqa: E402


def source(name):
    with open(os.path.join(ROOT, "mt5", name), encoding="ascii") as f:
        return f.read().replace("\r\n", "\n")


SCRIPT = source("OURO_Configurar.mq5")


def define(name):
    m = re.search(r"#define %s\s+C'(\d+),(\d+),(\d+)'" % name, SCRIPT)
    assert m, name
    return tuple(int(x) for x in m.groups())


def luminance(rgb):
    def lin(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def hue_gap(a, b):
    """Distancia de matiz, em graus (0 a 180)."""
    ha = colorsys.rgb_to_hsv(*(x / 255.0 for x in a))[0] * 360
    hb = colorsys.rgb_to_hsv(*(x / 255.0 for x in b))[0] * 360
    d = abs(ha - hb) % 360
    return min(d, 360 - d)


def test_cores_do_padrao():
    fundo, texto, grade = define("COR_FUNDO"), define("COR_TEXTO"), define("COR_GRADE")
    alta, baixa = define("COR_ALTA"), define("COR_BAIXA")
    assert min(fundo) >= 240 and max(fundo) - min(fundo) <= 6                 # branco ou cinza muito claro, sem tom
    assert baixa == (0, 0, 0)                                                 # candles de baixa: preto
    r, g, b = alta
    assert b >= 200 and b > g + 80 and b > r + 150                            # candles de alta: azul de verdade
    assert contrast(alta, fundo) >= 4.5 and contrast(baixa, fundo) >= 15      # bem visiveis no fundo
    assert contrast(alta, baixa) >= 3                                         # alta e baixa se distinguem entre si
    assert contrast(texto, fundo) >= 15 and max(texto) <= 40                  # eixos e precos escuros, bem legiveis
    assert min(grade) >= 230 and contrast(grade, fundo) < 1.25                # grade, se alguem religar: quase invisivel


def hexrgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def ler(*partes):
    with open(os.path.join(ROOT, *partes), encoding="utf-8") as f:
        return f.read()


def variaveis(css):
    """As cores nomeadas no :root da folha de estilo."""
    a = css.index(":root {")
    return dict(re.findall(r"--([a-z0-9-]+): (#[0-9a-fA-F]{6});", css[a:css.index("}", a)]))


def test_painel_no_mesmo_padrao():
    js, css = ler("static", "app.js"), ler("static", "app.css")

    def const(name):
        m = re.search(r"\b%s = '(#[0-9a-fA-F]{6})'" % name, js)
        assert m, name
        return hexrgb(m.group(1))

    fundo, alta, baixa = const("CHART_BG"), const("CANDLE_UP"), const("CANDLE_DOWN")
    assert (fundo, alta, baixa) == (define("COR_FUNDO"), define("COR_ALTA"), define("COR_BAIXA"))   # o mesmo do MT5
    assert contrast(const("AXIS"), fundo) >= 12 and contrast(const("INK"), fundo) >= 15
    # candles: corpo, borda e pavio na mesma cor; fundo solido; grade desligada
    assert "upColor: CANDLE_UP, downColor: CANDLE_DOWN, borderUpColor: CANDLE_UP, borderDownColor: CANDLE_DOWN," in js
    assert "wickUpColor: CANDLE_UP, wickDownColor: CANDLE_DOWN," in js
    assert "background: { type: LWC.ColorType.Solid, color: CHART_BG }" in js and "textColor: AXIS" in js
    assert re.search(r"grid: \{ vertLines: \{ visible: false[^}]*\}, horzLines: \{ visible: false", js)
    for name in ("BUY", "SELL", "ASK", "LAST", "FC", "MUTED"):
        assert contrast(const(name), fundo) >= 3.0, name                                         # desenhos legiveis no branco
    # pagina: fundo claro, textos escuros, nada do tema escuro sobrando
    var = {k: hexrgb(v) for k, v in variaveis(css).items()}
    for name in ("bg", "panel", "panel-2", "press"):
        assert luminance(var[name]) > 0.8, name
    assert contrast(var["text"], var["panel"]) >= 15
    for name in ("muted", "faint", "up", "down", "ok", "warn-text", "bad-text", "fc", "accent"):
        assert contrast(var[name], var["panel"]) >= 4.5 and contrast(var[name], var["panel-2"]) >= 4.5, name
    for folha in (css, ler("static", "historico.css")):
        for regra, h in re.findall(r"([^{}]+)\{[^{}]*background(?:-color)?: (#[0-9a-fA-F]{6})", folha):
            assert luminance(hexrgb(h)) > 0.5 or (".btn.primary" in regra and contrast((255, 255, 255), hexrgb(h)) >= 7), (regra, h)
    for dark in ("#0a0d12", "#10141b", "#151a23", "#1a212c", "#232b39", "#1c2330", "#0b0e14", "rgba(10,13,18", "rgba(16,20,27"):
        assert dark not in css and dark not in js, dark


def test_uma_cor_para_cada_finalidade():
    """visual.py e a unica tabela de cores das marcacoes: a pagina e o indicador do MetaTrader 5 repetem os mesmos valores."""
    js, css, mq5 = ler("static", "app.js"), ler("static", "app.css"), source("OURO_Leitura_IA.mq5")
    var, nomes = {k: hexrgb(v) for k, v in variaveis(css).items()}, list(visual.PALETTE)
    assert var["candle-up"] == hexrgb(visual.CANDLES["alta"]) and var["candle-down"] == hexrgb(visual.CANDLES["baixa"])
    assert var["up"] == hexrgb(visual.PALETTE["compra"]["text"]) and var["down"] == hexrgb(visual.PALETTE["venda"]["text"])
    assert "BUY = '%s', SELL = '%s'" % (visual.PALETTE["compra"]["text"].lower(), visual.PALETTE["venda"]["text"].lower()) in js

    def tabela(nome):
        linha = re.search(r"color  %s\[N_COR\]\s*= \{(.*)\};" % nome, mq5).group(1)
        return [tuple(int(x) for x in c) for c in re.findall(r"C'(\d+),(\d+),(\d+)'", linha)]

    assert re.findall(r'"(\w+)"', re.search(r"g_cor_id\[N_COR\]\s*= \{(.*)\};", mq5).group(1)) == nomes
    assert tabela("g_cor") == [hexrgb(visual.PALETTE[n]["hex"]) for n in nomes]
    assert tabela("g_letra") == [hexrgb(visual.PALETTE[n]["text"]) for n in nomes]
    assert tabela("g_clara") == [hexrgb(visual.blend(visual.PALETTE[n]["hex"])) for n in nomes]
    # atencao e falha do sistema tem cores proprias, as mesmas nos dois lugares, e nao repetem as das marcacoes
    estado = {n: tuple(int(x) for x in re.search(r"#define %s\s+C'(\d+),(\d+),(\d+)'" % n, mq5).groups()) for n in ("COR_OK", "COR_AVISO", "COR_FALHA")}
    assert (estado["COR_OK"], estado["COR_AVISO"], estado["COR_FALHA"]) == (var["ok"], var["warn-text"], var["bad"])
    usadas = {hexrgb(c[k]) for c in visual.PALETTE.values() for k in ("hex", "text")}
    assert not {var["warn"], var["warn-text"], var["bad"], var["bad-text"]} & usadas


def test_toda_cor_usada_existe():
    """Nome de cor que nao existe vira texto preto ou fundo transparente sem aviso nenhum."""
    nomes = set(re.findall(r"(--[a-z0-9-]+)\s*:", ler("static", "app.css") + ler("static", "historico.css")))
    for arquivo in ("app.css", "historico.css", "app.js", "historico.js", "marcas.js", "index.html", "historico.html"):
        texto = ler("static", arquivo)
        pedidas = set(re.findall(r"var\((--[a-z0-9-]+)\)", texto))                      # com valor de reserva, "var(--x, 3)", pode faltar
        assert pedidas <= nomes, (arquivo, sorted(pedidas - nomes))


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
