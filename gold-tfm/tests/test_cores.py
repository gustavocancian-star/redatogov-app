"""Padrao de cores dos graficos do MetaTrader 5 (pedido do usuario, obrigatorio):

    fundo branco ou cinza muito claro, uniforme; candles de alta azuis e de baixa pretos, com pavio e borda
    da mesma cor do candle; grade desligada (ou cinza extremamente discreto); eixos e precos escuros;
    o mesmo padrao nos cinco periodos, em todos os modelos e nos graficos novos.

    python tests/test_cores.py

Confere o que esta escrito nos arquivos .mq5 (que so rodam dentro do MetaTrader 5) e mede o contraste
das cores com o fundo branco pela formula do WCAG 2.
"""
import colorsys
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import mt5bridge  # noqa: E402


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


def body(func):
    """Corpo de uma funcao do .mq5."""
    start = SCRIPT.index(func)
    open_brace = SCRIPT.index("{", start)
    depth, i = 0, open_brace
    while True:
        if SCRIPT[i] == "{":
            depth += 1
        elif SCRIPT[i] == "}":
            depth -= 1
            if depth == 0:
                return SCRIPT[open_brace:i + 1]
        i += 1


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


def test_pavio_e_borda_acompanham_o_candle():
    cores = body("void ApplyColors(const long id)")
    assert "ChartSetInteger(id, CHART_SHOW_GRID, false);" in cores
    pares = dict(re.findall(r"ChartSetInteger\(id, (CHART_\w+),\s*(\w+)\);", cores))
    assert pares["CHART_COLOR_BACKGROUND"] == "COR_FUNDO" and pares["CHART_COLOR_FOREGROUND"] == "COR_TEXTO"
    assert pares["CHART_COLOR_GRID"] == "COR_GRADE"
    # pela documentacao: CHART_UP/DOWN = barra, pavios e bordas; CANDLE_BULL/BEAR = corpo
    assert pares["CHART_COLOR_CHART_UP"] == pares["CHART_COLOR_CANDLE_BULL"] == "COR_ALTA"
    assert pares["CHART_COLOR_CHART_DOWN"] == pares["CHART_COLOR_CANDLE_BEAR"] == "COR_BAIXA"
    # nenhum outro lugar do script pinta fundo, textos ou candles (nada de tema escuro sobrando)
    for prop in ("CHART_COLOR_BACKGROUND", "CHART_COLOR_FOREGROUND", "CHART_COLOR_CHART_UP", "CHART_COLOR_CHART_DOWN",
                 "CHART_COLOR_CANDLE_BULL", "CHART_COLOR_CANDLE_BEAR", "CHART_SHOW_GRID, true"):
        assert SCRIPT.count("ChartSetInteger(id, " + prop) <= 1, prop
    assert "InpDark" not in SCRIPT and "CHART_SHOW_GRID, true" not in SCRIPT


def test_padrao_em_todos_os_periodos_modelos_e_graficos_novos():
    assert "ApplyColors(id);" in body("void Style(const long id)")
    principal = body("void OnStart()")
    assert re.search(r"ENUM_TIMEFRAMES tfs\[5\] = \{PERIOD_M5, PERIOD_M1, PERIOD_M15, PERIOD_H1, PERIOD_H4\};", principal)
    # cada um dos cinco graficos recebe o estilo antes de qualquer modelo ser salvo a partir dele
    assert principal.index("Style(id);") < principal.index('ChartSaveTemplate(id, "OURO-LIMPO")')
    assert principal.index("Style(id);") < principal.index('ChartSaveTemplate(mainId, "OURO-ANALISE")')
    # o modelo "default" (aplicado pelo MetaTrader 5 em todo grafico novo) sai de um grafico com o mesmo estilo
    padrao = body("bool SaveDefaultTemplate(const string sym, string &backup)")
    assert padrao.index("Style(tmp);") < padrao.index('ChartSaveTemplate(tmp, "default")')
    assert principal.index("SaveDefaultTemplate(sym, backup)") < principal.index("for(int i = 0; i < 5; i++)")
    # os outros graficos abertos no perfil ficam com as mesmas cores
    assert "ApplyColors(id);" in body("int RecolorOthers(const string sym, const long skip)")
    assert "RecolorOthers(sym, skip)" in principal


def test_medias_e_marcacoes_legiveis_no_fundo_branco():
    fundo, alta, baixa = define("COR_FUNDO"), define("COR_ALTA"), define("COR_BAIXA")
    medias = source("OURO_Medias.mq5")
    cores = re.findall(r"#property indicator_color\d\s+(\w+)", medias)
    web = {"clrDarkOrange": (255, 140, 0), "clrForestGreen": (34, 139, 34), "clrMediumVioletRed": (199, 21, 133)}
    assert cores == ["clrDarkOrange", "clrForestGreen", "clrMediumVioletRed"]
    for c in cores:
        rgb = web[c]
        h, sat, _v = colorsys.rgb_to_hsv(*(x / 255.0 for x in rgb))
        assert contrast(rgb, fundo) >= 2.3 and sat >= 0.5 and contrast(rgb, baixa) >= 3, c   # visivel no branco e no preto
        assert hue_gap(rgb, alta) >= 60, c                                                    # nao se confunde com o azul
    for i, a in enumerate(cores):
        for b in cores[i + 1:]:
            assert hue_gap(web[a], web[b]) >= 60, (a, b)                                       # uma media nao parece a outra
    # marcacoes gravadas pelo painel e quadro do indicador: nada claro demais para o fundo branco
    for name in ("GOLD", "MAG", "CYAN", "GREEN", "RED", "VIOLET", "AMBER", "PALE", "SLATE"):
        rgb = tuple(int(x) for x in getattr(mt5bridge, name).split(","))
        assert contrast(rgb, fundo) >= 3.0, name
    grey = tuple(int(x) for x in mt5bridge.GREY.split(","))
    assert 2.5 <= contrast(grey, fundo) < 3.5                                 # invalidadas: apagadas, mas visiveis
    marks = source("OURO_Marcacoes.mq5")
    for name in ("COR_TEXTO", "COR_COMPRA", "COR_VENDA", "COR_ALERTA", "COR_NEUTRA"):
        m = re.search(r"#define %s\s+C'(\d+),(\d+),(\d+)'" % name, marks)
        assert m and contrast(tuple(int(x) for x in m.groups()), fundo) >= 3.0, name
    assert "clrSilver" not in marks and "clrGold" not in marks and "clrLimeGreen" not in marks


def hexrgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def test_painel_no_mesmo_padrao():
    js = open(os.path.join(ROOT, "static", "app.js"), encoding="utf-8").read()
    css = open(os.path.join(ROOT, "static", "app.css"), encoding="utf-8").read()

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
    assert "ema20: '#ff8c00', ema50: '#228b22', ema200: '#c71585'" in js                        # medias iguais as do MT5
    for name in ("UP", "DOWN", "FC", "MUTED", "WARN", "GOLD", "MAG", "CYAN", "VIOLET", "PALE"):
        assert contrast(const(name), fundo) >= 3.0, name                                         # desenhos legiveis no branco
    # pagina: fundo claro, textos escuros, nada do tema escuro sobrando
    a = css.index(":root {")
    root = css[a:css.index("}", a)]

    def var(name):
        return hexrgb(re.search(r"--%s: (#[0-9a-fA-F]{6});" % name, root).group(1))

    for name in ("bg", "panel", "panel-2", "press"):
        assert luminance(var(name)) > 0.8, name
    assert contrast(var("text"), var("panel")) >= 15
    for name in ("muted", "warn-text", "down-text", "news-text", "up", "down"):
        assert contrast(var(name), var("panel")) >= 4.5, name
    for h in re.findall(r"background(?:-color)?: (#[0-9a-fA-F]{6})", css):
        sat = colorsys.rgb_to_hsv(*(x / 255.0 for x in hexrgb(h)))[1]
        assert luminance(hexrgb(h)) > 0.5 or sat >= 0.5, h                                     # fundo claro ou botao de destaque
    for dark in ("#0a0d12", "#10141b", "#151a23", "#1a212c", "#232b39", "#1c2330", "#0b0e14", "rgba(10,13,18", "rgba(16,20,27"):
        assert dark not in css and dark not in js, dark


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
