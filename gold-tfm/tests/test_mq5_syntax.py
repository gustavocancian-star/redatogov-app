"""Checagem de sintaxe e de tipos dos arquivos .mq5 com um compilador C++ (g++ ou clang++).

    python tests/test_mq5_syntax.py

NAO e o compilador do MetaEditor. O MQL5 e muito parecido com C++; aqui cada .mq5 e traduzido
(literais de cor, vetores dinamicos, textos) e compilado so para checagem contra tests/mql5_shim.h,
que declara as funcoes do MQL5 com as assinaturas da documentacao oficial. Pega erro de digitacao,
parenteses e chaves, ponto e virgula, numero e tipo de argumentos, variavel nao declarada e o uso
de qualquer funcao fora da lista (por exemplo, uma funcao de negociacao). Sem compilador C++ no
computador, o teste e pulado.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SHIM = os.path.join(HERE, "mql5_shim.h")
SHIM_NEGOCIACAO = os.path.join(HERE, "mql5_shim_negociacao.h")   # so para o robo de stop e alvo
FILES = ("OURO_Medias.mq5", "OURO_Configurar.mq5", "OURO_Remover_Marcacoes.mq5")
FILES_NEGOCIACAO = ("OURO_StopAlvo.mq5",)


def compiler():
    for name in ("g++", "clang++"):
        if shutil.which(name):
            return name
    return None


def to_cpp(text, shim=SHIM):
    """Traduz o que o MQL5 tem de diferente do C++, sem mudar o numero das linhas."""
    out = []
    for line in text.replace("\r\n", "\n").split("\n"):
        code = re.sub(r"//.*$", "", line)                                           # comentarios
        if re.match(r"\s*#property\b", code) or re.match(r"\s*#include\s*<Trade\\Trade\.mqh>", code):
            code = ""
        code = re.sub(r"\bC'(\d+),(\d+),(\d+)'", r"color_rgb(\1,\2,\3)", code)       # C'16,20,27'
        code = re.sub(r'"(?:\\.|[^"\\])*"', lambda m: "string(%s)" % m.group(0), code)   # todo texto e string
        code = re.sub(r"^(\s*)input\s+", r"\1static const ", code)                  # parametros nao mudam
        code = re.sub(r"(\b\w+)\s+&(\w+)\[\]", r"dynarray<\1> &\2", code)            # vetor recebido por referencia
        code = re.sub(r"^(\s*)(\w+)(\s+)(\w+)\[\];", r"\1dynarray<\2>\3\4;", code)   # vetor dinamico
        out.append(code)
    return '#include "%s"\n#line 1\n' % shim.replace("\\", "/") + "\n".join(out) + "\n"


def check(text, name="arquivo.mq5", shim=SHIM):
    """-> (passou?, mensagens do compilador)."""
    cc = compiler()
    work = tempfile.mkdtemp()
    src = os.path.join(work, name + ".cpp")
    with open(src, "w", encoding="ascii") as f:
        f.write(to_cpp(text, shim))
    res = subprocess.run([cc, "-std=c++17", "-fsyntax-only", "-Wall", "-Wextra", "-Werror=return-type",
                          "-Wno-unused-parameter", "-Wno-unused-variable", "-Wno-unused-function",
                          "-Wno-unused-value"] + (["-Wno-keyword-macro"] if "clang" in cc else []) + [src],
                         capture_output=True, text=True, timeout=120)
    shutil.rmtree(work, ignore_errors=True)
    return res.returncode == 0, (res.stdout + res.stderr).strip()


def source(name):
    with open(os.path.join(ROOT, "mt5", name), encoding="ascii") as f:
        return f.read()


def test_arquivos_mq5_passam_na_checagem():
    if not compiler():
        print("      (pulado: sem g++ ou clang++ neste computador)")
        return
    for name in FILES + FILES_NEGOCIACAO:
        ok, msg = check(source(name), name, SHIM_NEGOCIACAO if name in FILES_NEGOCIACAO else SHIM)
        assert ok, "%s:\n%s" % (name, msg)
        assert "warning" not in msg, "%s:\n%s" % (name, msg)


def test_a_checagem_pega_erros_de_verdade():
    if not compiler():
        print("      (pulado: sem g++ ou clang++ neste computador)")
        return
    base = source("OURO_Configurar.mq5")
    cases = {
        "ponto e virgula faltando": ("   int  opened = 0;", "   int  opened = 0"),
        "argumento faltando": ("id = ChartOpen(sym, tfs[i]);", "id = ChartOpen(sym);"),
        "argumento de tipo errado": ("ChartSetDouble(id, CHART_SHIFT_SIZE, 18.0);", 'ChartSetDouble(id, CHART_SHIFT_SIZE, "18");'),
        "variavel nao declarada": ("opened++;", "abertos++;"),
        "constante que nao existe": ("PERIOD_H4};", "PERIOD_H5};"),
        "parametro alterado": ("   string sym = GoldSymbol();", "   InpReuse = false;\n   string sym = GoldSymbol();"),
        "cor com tipo errado": ("   ChartSetInteger(id, CHART_COLOR_CANDLE_BULL, COR_ALTA);", '   ChartSetInteger(id, CHART_COLOR_CANDLE_BULL, "azul");'),
        "chave sobrando": ("   Sleep(800);", "   Sleep(800); }"),
        "funcao de negociacao": ("   Sleep(800);", "   Sleep(800);\n   OrderSend(request, result);"),
        "texto somado com numero": ('"novos;" + IntegerToString(opened)', '"novos;" + opened'),
    }
    for why, (old, new) in cases.items():
        assert base.count(old) == 1, "trecho de referência mudou: %s" % old
        ok, msg = check(base.replace(old, new), "erro.mq5")
        assert not ok and "error" in msg, "a checagem deixou passar: %s" % why


def test_robo_de_stop_e_alvo_nao_consegue_abrir_nem_fechar():
    """O robo so pode modificar stop e alvo: qualquer chamada que abre, fecha ou inverte posicao nao compila."""
    if not compiler():
        print("      (pulado: sem g++ ou clang++ neste computador)")
        return
    base = source("OURO_StopAlvo.mq5")
    ref = "   bool enviado = g_trade.PositionModify(ticket, novoSL, novoTP);"
    assert base.count(ref) == 1, "trecho de referencia mudou"
    for chamada in ("g_trade.PositionClose(ticket);", "g_trade.Buy(0.01);", "g_trade.Sell(0.01);",
                    "g_trade.PositionOpen(_Symbol, 0, 0.01, 0, 0, 0);", "OrderSend(req, res);",
                    "g_trade.OrderDelete(ticket);"):
        ok, msg = check(base.replace(ref, ref + "\n   " + chamada), "erro.mq5", SHIM_NEGOCIACAO)
        assert not ok and "error" in msg, "a checagem deixou passar: %s" % chamada
    # os outros arquivos nem enxergam as funcoes de posicao
    ok, msg = check(source("OURO_Remover_Marcacoes.mq5").replace("   ChartRedraw(id);", "   ChartRedraw(id);\n   PositionsTotal();", 1),
                    "erro.mq5")
    assert not ok and "error" in msg


def test_traducao_preserva_as_linhas():
    text = source("OURO_StopAlvo.mq5")
    cpp = to_cpp(text, SHIM_NEGOCIACAO)
    assert cpp.count("\n") == text.replace("\r\n", "\n").count("\n") + 3            # so o cabecalho a mais
    assert "color_rgb(0,90,230)" in to_cpp(source("OURO_Configurar.mq5"))
    assert "const dynarray<ulong> &lista" in cpp and "dynarray<ulong>     g_feitos;" in cpp and "#property" not in cpp
    assert "Trade.mqh" not in cpp


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
    sys.exit(0)
