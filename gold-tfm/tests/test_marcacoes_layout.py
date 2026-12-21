"""Executa o indicador OURO_Marcacoes num MetaTrader 5 SIMULADO (tests/mql5_run.h) e confere onde ficam o quadro
e os textos: tudo do lado direito do grafico, nada no comeco das linhas (a esquerda), rotulos sem sobreposicao.

    python tests/test_marcacoes_layout.py

O .mq5 e traduzido para C++ (como em test_mq5_syntax.py), compilado com o MetaTrader simulado e executado:
OnInit le o arquivo de marcacoes gravado pelo painel e desenha. Precisa de g++ ou clang++ (sem compilador, o
teste e pulado). NAO e o MetaTrader 5: confere a logica do indicador (posicoes, quebras de linha, vetores),
nao o desenho do terminal nem a fonte de verdade.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import mt5bridge as br  # noqa: E402
from test_mq5_syntax import SHIM, compiler, source, to_cpp  # noqa: E402
from test_scenario import NOW, analysis, build, news_snap, trap  # noqa: E402

RUNTIME = os.path.join(HERE, "mql5_run.h")
DRIVER = """
int main()
  {
   sim_setup();
   OnInit();
   %s
   sim_dump();
   return 0;
  }
"""
OBJ_TREND, OBJ_RECTANGLE, OBJ_ARROW, OBJ_TEXT, OBJ_VLINE, OBJ_LABEL = range(6)
ANCHOR_LEFT_UPPER, ANCHOR_LEFT_LOWER, ANCHOR_RIGHT_UPPER, ANCHOR_RIGHT_LOWER = range(4)
CORNER_LEFT_UPPER, CORNER_RIGHT_UPPER, CORNER_RIGHT_LOWER = range(3)
ROW8, ROW9 = 16, 18                                   # altura das linhas de texto a 96 dpi (RowHeight no .mq5)


def sample():
    """Marcacoes de um grafico de H1, como o painel grava (as mesmas do teste da ponte)."""
    bull = trap("down", level_=4010.0, extreme=4016.0, confirm=4004.0, target=3970.0, label="PDH")
    forming = trap(state="forming", level_=3980.0, extreme=3975.0, confirm=3986.0, label="Fundo")
    ev = [{"type": "CHOCH", "dir": "down", "t": int(NOW - 7200), "level": 3990.0, "swing_t": int(NOW - 30000), "age": 2,
           "provisional": False}]
    an = analysis(price=4003.0, trend="down", traps=[bull, forming], events=ev)
    an["last_time"] = int(NOW - NOW % 3600)
    an["sr"] = {"res": [{"price": 4031.8, "touches": 5, "t_last": int(NOW - 50000)}], "sup": []}
    sc = build(an, news=news_snap(0))
    meta = {"symbol": "GOLD", "main_tf": "1h", "bid": 4003.0, "ask": 4003.3, "stance": "AGUARDAR",
            "headline": "Aguardar: lado vendedor à frente, mas sem gatilho; esperar o recuo até a região de entrada "
                        "antes de qualquer decisão"}
    return br.compose(meta, [an], sc, None, None, NOW, 0), an


class Sim:
    """Compila o indicador (uma vez por variacao dos parametros) e roda num grafico simulado."""

    def __init__(self):
        self.work = tempfile.mkdtemp()
        self.files = os.path.join(self.work, "Files")
        os.makedirs(os.path.join(self.files, "GoldTFM"))
        self.exes = {}

    def close(self):
        shutil.rmtree(self.work, ignore_errors=True)

    def write(self, text):
        with open(os.path.join(self.files, "GoldTFM", "marcacoes.txt"), "w", encoding="utf-8", newline="\r\n") as f:
            f.write(text)

    def exe(self, inputs=(), text=None, event=True):
        key = (tuple(inputs), text is not None, event)
        if key in self.exes:
            return self.exes[key]
        src_text = text if text is not None else source("OURO_Marcacoes.mq5")
        for old, new in inputs:
            assert src_text.count(old) == 1, old
            src_text = src_text.replace(old, new)
        cpp = to_cpp(src_text).replace('#include "%s"' % SHIM.replace("\\", "/"),
                                       '#include "%s"' % RUNTIME.replace("\\", "/"), 1)
        cpp += DRIVER % ("{ long l = 0; double d = 0.0; string s; OnChartEvent(CHARTEVENT_CHART_CHANGE, l, d, s); }"
                         if event else "")
        n = len(self.exes)
        src, out = os.path.join(self.work, "ind%d.cpp" % n), os.path.join(self.work, "ind%d" % n)
        with open(src, "w", encoding="utf-8") as f:
            f.write(cpp)
        res = subprocess.run([compiler(), "-std=c++17", "-O0", "-w", src, "-o", out], capture_output=True, text=True,
                             timeout=300)
        assert res.returncode == 0, res.stderr[-3000:]
        self.exes[key] = out
        return out

    def run(self, an, inputs=(), text=None, event=True, **env):
        cfg = {"SIM_W": 1200, "SIM_H": 620, "SIM_SCALE": 3, "SIM_PERIOD": 3600, "SIM_TF": "1h", "SIM_SHIFT": 18,
               "SIM_PMIN": 3930, "SIM_PMAX": 4070, "SIM_BID": 4003.0, "SIM_LAST": an["last_time"], "SIM_NOW": int(NOW) + 3,
               "SIM_FILES": self.files, "SIM_SYMBOL": "GOLD"}
        cfg.update(env)
        res = subprocess.run([self.exe(inputs, text, event)], capture_output=True, text=True, timeout=60,
                             env=dict(os.environ, **{k: str(v) for k, v in cfg.items()}))
        assert res.returncode == 0, res.stderr
        rows = [json.loads(line) for line in res.stdout.splitlines() if line.strip()]
        return rows[0]["chart"], {o["name"]: o for o in rows[1:]}


def y_of(chart, p):
    return (chart["pmax"] - p) / (chart["pmax"] - chart["pmin"]) * chart["H"]


def panel(objs):
    return [objs["GTFM_P%d" % i] for i in range(8) if "GTFM_P%d" % i in objs]


def x_of(chart, t):
    return chart["W"] * (1 - chart["shift"] / 100.0) + (t - chart["last"]) / chart["period"] * (1 << chart["scale"])


def box(chart, o):
    """Retangulo aproximado de um texto (OBJ_TEXT), com a largura estimada que o indicador usa."""
    size = o.get("fontsize", 8)
    w, h = len(o["text"]) * size * 96 / 72.0 * 0.56, ROW8 if size <= 8 else ROW9
    x, y = x_of(chart, o["t"][0]), y_of(chart, o["p"][0])
    return (x, x + w, y - h, y) if o["anchor"] == ANCHOR_LEFT_LOWER else (x, x + w, y, y + h)


def overlap(a, b):
    return a[0] < b[1] and b[0] < a[1] and a[2] < b[3] - 0.5 and b[2] < a[3] - 0.5


def darker(rgb):
    r, g, b = (int(x) for x in rgb.split(","))
    return (r * 7 // 10) | ((g * 7 // 10) << 8) | ((b * 7 // 10) << 16)


def test_quadro_e_textos_do_lado_direito():
    if not compiler():
        print("      (pulado: sem g++ ou clang++ neste computador)")
        return
    text, an = sample()
    sim = Sim()
    try:
        sim.write(text)
        chart, objs = sim.run(an)
        # quadro: canto direito de cima, alinhado pela borda direita, linhas sem encostar umas nas outras
        rows = panel(objs)
        assert len(rows) >= 5 and all(o["type"] == OBJ_LABEL for o in rows)
        assert all(o["corner"] == CORNER_RIGHT_UPPER and o["anchor"] == ANCHOR_RIGHT_UPPER and o["xdistance"] == 8 for o in rows)
        ys = [o["ydistance"] for o in rows]
        assert ys[0] == 8 and ys[1] - ys[0] >= ROW9 and all(b - a >= ROW8 for a, b in zip(ys[1:], ys[2:])), ys
        assert rows[0]["text"] == "GOLD TFM  |  AGUARDAR" and rows[0]["font"] == "Arial Bold"
        assert all(len(o["text"]) <= 34 for o in rows[1:]), [o["text"] for o in rows]       # cabe na margem direita
        texts = [o["text"] for o in rows]
        assert texts[1].startswith("Aguardar: lado vendedor") and texts[3].endswith("...")   # resumo em 3 linhas
        assert "Painel 4003.00  |  grafico 4003.00" in texts and "Periodo principal: H1  (este)" in texts
        assert texts[-1] == "atualizado ha 3 s"
        # linhas, caixas e marcadores: nenhum texto no comeco (a esquerda); o texto completo fica na dica do mouse
        drawn = [o for o in objs.values() if o["type"] in (OBJ_TREND, OBJ_RECTANGLE, OBJ_ARROW)]
        assert drawn and all(o["text"] == "" and o["tooltip"] for o in drawn)
        # rotulos dos niveis: na margem direita, dois candles depois do ultimo, logo acima da linha
        lines = [f.split(";") for f in text.strip().split("\n")]
        want = {"GTFM_%s_r" % f[2]: f for f in lines if len(f) == 13 and f[1] == "T" and f[12] and f[0] in ("1h", "*")}
        assert len(want) >= 8
        labels = {n: o for n, o in objs.items() if n.endswith("_r")}
        assert set(labels) <= set(want)
        hidden = set(want) - set(labels)
        for name, o in labels.items():
            f = want[name]
            assert o["type"] == OBJ_TEXT and o["text"] == f[12] and o["anchor"] == ANCHOR_LEFT_LOWER and o["fontsize"] == 8
            assert o["t"][0] == chart["last"] + 2 * chart["period"]                         # na margem livre
            assert o["color"] == darker(f[7])                                              # a cor da linha, mais escura
            assert abs(y_of(chart, o["p"][0]) - y_of(chart, float(f[6]))) <= 2 * ROW8 + 0.5   # perto do proprio nivel
        # nem por cima dos nomes escritos nos candles que avancam pela margem
        names = [o for n, o in objs.items() if o["type"] == OBJ_TEXT and not n.endswith("_r")]
        assert names and any(x_of(chart, o["t"][0]) > chart["W"] * 0.7 for o in names)   # ha nomes perto do fim
        for o in labels.values():
            assert not any(overlap(box(chart, o), box(chart, c)) for c in names), o["name"]
        # rotulos visiveis nao se sobrepoem (niveis muito proximos: o de baixo desce, no maximo duas linhas)
        vis = sorted(y_of(chart, o["p"][0]) for o in labels.values() if 0 <= y_of(chart, o["p"][0]) <= chart["H"])
        assert all(b - a >= ROW8 - 0.5 for a, b in zip(vis, vis[1:])), vis
        eqh, res = labels["GTFM_LQ_1h_403000_r"], labels["GTFM_SR_1h_res_403180_r"]
        assert eqh["p"][0] < 4030.0 and res["p"][0] == 4031.8                               # 1,80 de distancia: separados
        # o rotulo que cairia embaixo do quadro (PWH, no alto do grafico) nao e escrito; nenhum fica por cima dele
        assert hidden == {"GTFM_LQ_1h_406000_r"}, hidden
        bottom = rows[-1]["ydistance"] + ROW8
        assert all(y_of(chart, o["p"][0]) - ROW8 >= bottom for o in labels.values() if 0 <= y_of(chart, o["p"][0]) <= chart["H"])
        # muitos niveis colados: nenhum rotulo vai parar longe do proprio nivel, e nenhum escondido ocupa lugar
        crowd = text.replace("#END", "\n".join(
            "1h;T;CL%d;%d;%.3f;%d;%.3f;0,130,160;0;1;1;Nivel %d;Nivel %d" % (k, an["last_time"] - 7200, 3955.0 - 0.4 * k,
                                                                           an["last_time"], 3955.0 - 0.4 * k, k, k)
            for k in range(8)) + "\n#END")
        sim.write(crowd)
        chart_c, objs_c = sim.run(an)
        shown = [o for n, o in objs_c.items() if n.startswith("GTFM_CL")]
        assert 2 <= len([o for o in shown if o["name"].endswith("_r")]) < 8                # alguns cabem, os outros nao
        for o in shown:
            if o["name"].endswith("_r"):
                lvl = 3955.0 - 0.4 * int(o["name"][7:-2])
                assert abs(y_of(chart_c, o["p"][0]) - y_of(chart_c, lvl)) <= 2 * ROW8 + 0.5, o["name"]
        sim.write(text)
        # numa tela larga ha espaco para os dois: o rotulo aparece
        chart_w, objs_w = sim.run(an, SIM_W=3000)
        assert "GTFM_LQ_1h_406000_r" in objs_w
        # a margem a direita: ligada pelo indicador quando faltava; respeitada quando ja existe
        assert sim.run(an, SIM_SHIFT=5)[0]["shift"] == 18 and sim.run(an, SIM_SHIFT=25)[0]["shift"] == 25
        assert sim.run(an, SIM_SHIFT_ON=0)[0]["shift_on"] == 1
    finally:
        sim.close()


def test_opcoes_e_situacoes_do_quadro():
    if not compiler():
        print("      (pulado: sem g++ ou clang++ neste computador)")
        return
    text, an = sample()
    sim = Sim()
    try:
        sim.write(text)
        # automatico: preco no alto do grafico -> quadro embaixo; preco embaixo -> quadro em cima
        assert all(o["corner"] == CORNER_RIGHT_LOWER for o in panel(sim.run(an, SIM_BID=4062)[1]))
        assert all(o["corner"] == CORNER_RIGHT_UPPER for o in panel(sim.run(an, SIM_BID=3936)[1]))
        # canto direito de baixo: o bloco cresce para cima, com a primeira linha no alto
        rows = panel(sim.run(an, [("InpCorner      = CANTO_DIREITA_AUTO", "InpCorner      = CANTO_DIREITA_BAIXO")])[1])
        assert all(o["corner"] == CORNER_RIGHT_LOWER and o["anchor"] == ANCHOR_RIGHT_LOWER for o in rows)
        ys = [o["ydistance"] for o in rows]
        assert ys[-1] == 8 and ys == sorted(ys, reverse=True) and rows[0]["text"].startswith("GOLD TFM")
        # como era antes: canto esquerdo, abaixo do nome do ativo
        rows = panel(sim.run(an, [("InpCorner      = CANTO_DIREITA_AUTO", "InpCorner      = CANTO_ESQUERDA_CIMA")])[1])
        assert all(o["corner"] == CORNER_LEFT_UPPER and o["anchor"] == ANCHOR_LEFT_UPPER for o in rows) and rows[0]["ydistance"] == 24
        # textos no comeco das linhas, como antes: sem rotulos na margem direita
        objs = sim.run(an, [("InpRight       = true", "InpRight       = false")])[1]
        assert not [n for n in objs if n.endswith("_r")]
        assert all(o["text"] for o in objs.values() if o["type"] in (OBJ_TREND, OBJ_RECTANGLE, OBJ_ARROW))
        # sem os nomes nos candles (BOS, CHOCH, armadilhas)
        objs = sim.run(an, [("InpCandleNames = true", "InpCandleNames = false")])[1]
        assert not [n for n, o in objs.items() if o["type"] == OBJ_TEXT and not n.endswith("_r")]
        # sem o quadro
        assert panel(sim.run(an, [("InpPanel       = true", "InpPanel       = false")])[1]) == []
        # margem: o indicador nao mexe quando o usuario desliga a opcao
        assert sim.run(an, [("InpMargin      = true", "InpMargin      = false")], SIM_SHIFT=5)[0]["shift"] == 5
        # painel parado
        rows = panel(sim.run(an, SIM_NOW=int(NOW) + 100)[1])
        assert rows[-2]["text"] == "PAINEL PARADO HA 100 s" and rows[-2]["font"] == "Arial Bold"
        # grafico de outro ativo: nenhuma marcacao, so o aviso
        chart, objs = sim.run(an, SIM_SYMBOL="EURUSD")
        assert set(objs) == {o for o in objs if o.startswith("GTFM_P")}
        assert panel(objs)[0]["text"] == "GOLD TFM: grafico de EURUSD" and panel(objs)[1]["text"] == "O painel analisa GOLD."
        # sem o arquivo do painel
        os.remove(os.path.join(sim.files, "GoldTFM", "marcacoes.txt"))
        rows = panel(sim.run(an)[1])
        assert rows[0]["text"] == "GOLD TFM: sem o arquivo de marcacoes" and all(len(o["text"]) <= 40 for o in rows)
    finally:
        sim.close()


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
