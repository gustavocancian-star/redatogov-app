"""Faz o papel do MetaTrader 5 quando o instalador manda rodar o script: roda o OURO_Configurar.mq5 no simulador.

Chamado por tests/windows_falso.ps1: recebe um JSON (graficos abertos, modelos, relogio) e devolve outro com os graficos e
modelos depois do script. O pedido e o resultado passam pelos arquivos de verdade em MQL5\\Files\\GoldTFM.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import mt5_grafico  # noqa: E402

PROPS = ["modo", "grade", "volume", "linha_bid", "linha_ask", "separador", "ohlc", "um_clique", "descricoes", "margem", "rolagem",
         "escala", "cor_fundo", "cor_texto", "cor_grade", "cor_alta", "cor_baixa", "cor_corpo_alta", "cor_corpo_baixa", "cor_linha",
         "cor_volume", "cor_bid", "cor_ask", "cor_ultimo", "cor_stop"]


def main(entrada, saida):
    with open(entrada, encoding="utf-8-sig") as f:
        e = json.load(f)
    if e.get("exe"):
        mt5_grafico._prontos[("OURO_Configurar.mq5", ())] = e["exe"]
    os.environ["SIM_SIMBOLOS"] = e["simbolos"]
    prov, graficos = e.get("provisorio"), list(e["graficos"])
    um = prov or graficos[0]                                       # sem grafico provisorio, o script roda no primeiro do perfil
    with mt5_grafico.Terminal("OURO_Configurar.mq5", e["files"], um["simbolo"], um["tf"], script=True, compilados=e["compilados"]) as t:
        c = ["agora %d 7200" % e["agora"]]
        if prov and prov.get("robo"):
            c.append("robo 1 " + prov["robo"])
        for i, g in enumerate(graficos, 2 if prov else 1):
            if i > 1:
                c.append("abre %s %s" % (g["simbolo"], g["tf"]))
            c += ["opcao %d %d %d" % (i, PROPS.index(k), v) for k, v in g["props"].items()]
            c += ["indicador %d %d %s" % (i, w, nome) for w, nomes in enumerate(g["janelas"]) for nome in nomes]
            c += ["desenho %d %s" % (i, nome) for nome in g["objetos"]]
            if g["robo"]:
                c.append("robo %d %s" % (i, g["robo"]))
        c += ["modelo " + m for m in e["modelos"]] + ["falha " + x for x in e.get("falhas") or []] + ["roda"]
        t.manda(*c)
        ficam, modelos = t.lista()

    def limpo(g):
        return {"id": g["id"], "simbolo": g["simbolo"], "tf": g["periodo"], "robo": g["robo"], "janelas": g["indicadores"],
                "objetos": [o["nome"] for o in g["objetos"] if not o["nome"].startswith("XAUIA_")],
                "props": {k: g[k] for k in PROPS if k in g}}

    with open(saida, "w", encoding="utf-8") as f:
        json.dump({"graficos": [limpo(g) for _, g in sorted(ficam.items())],
                   "modelos": [dict(limpo(m), nome=n) for n, m in sorted(modelos.items())],
                   "avisos": [a for a in t.avisos if a.startswith(("ALERTA", "NOME"))]}, f)


if __name__ == "__main__":
    main(*sys.argv[1:3])
