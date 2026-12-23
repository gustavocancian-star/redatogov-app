"""Executa a camada de desenho do painel (static/marcas.js) no Node e confere o que o operador ve no navegador.

As mesmas regras do indicador do MetaTrader 5 (test_leitura_ia.py), em graficos sorteados, seis tamanhos de tela e nos tres
modos: nenhum texto ou seta por cima dos candles ou de outro texto, etiquetas da margem na ordem dos precos, linhas finas e
faixas transparentes atras dos candles, estado visivel sem depender da cor e desenho que nunca muda a analise.

    python tests/test_marcas_js.py

Precisa do Node.js (sem ele o teste e pulado).
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import visual  # noqa: E402
from test_scenario import news_item, news_snap  # noqa: E402
from test_visual import leitura  # noqa: E402

NODE = shutil.which("node")
TFS = ("1m", "5m", "15m", "1h", "4h")


def caso(semente, tf):
    bars, an, sc, now = leitura(semente, tf)
    eventos = [{"time": int(now + 1500), "impact": "alto", "title": "CPI (inflação)"}]
    marks = visual.build(an, sc, news_snap(1, [news_item()]), eventos, now, None, True, bars)
    series = an["indicators"]["series"]
    return {"nome": "%d/%s" % (semente, tf), "marks": marks, "bars": bars, "emas": {k: [[b[0], v] for b, v in zip(bars, vs)] for k, vs in series.items()}}


def confere(casos):
    r = subprocess.run([NODE, os.path.join(HERE, "confere_marcas.js")], input=json.dumps({"spec": visual.spec(), "casos": casos}),
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout)


def test_nada_cobre_os_candles_no_painel():
    if not NODE:
        print("     (pulado: sem Node.js)")
        return
    r = confere([caso(s, TFS[s % 5]) for s in range(60)])
    assert not r["falhas"], (r["fora"], r["falhas"])
    assert r["textos"] > 3000 and r["setas"] > 200, r                                   # o teste viu desenho de verdade
    assert r["semTexto"] <= 0.06 * r["visiveis"], r                                     # quase toda marcacao tem etiqueta propria ou dividida
    assert r["trap"] > 150 and r["muda"] <= 0.03 * r["trap"], r                          # armadilha com seta e sem etiqueta: raridade
    assert r["limpo"] <= 9, r                                                           # modo Limpo: poucas etiquetas mesmo no pior caso
    assert r["tempo"] < 60, r                                                           # milissegundos para montar a cena mais pesada


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
