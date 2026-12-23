"""CANCIAN Intelligence Core: eventos unicos, memoria dos cenarios, prioridades e historico medido (sem rede).

    python tests/test_nucleo.py
"""
import json
import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import historico  # noqa: E402
import nucleo  # noqa: E402
import structure  # noqa: E402
from test_scenario import MTF_DOWN, MTF_UP, NOW, OB_BULL, Clock, analysis, build, news_item, news_snap, trap  # noqa: E402

SPAN = {"5m": 300, "15m": 900, "1h": 3600}
QUOTE = {"bid": 3996.0, "ask": 3996.35}


def barras(tf, now, fechamento=3996.0, n=60, ultima=None):
    """Barras calmas ate a que esta aberta em `now`. -> (barras, quantas fecharam)."""
    st = SPAN[tf]
    aberta = int(now) - int(now) % st
    bs = [[aberta - st * (n - i), fechamento, fechamento + 2.0, fechamento - 2.0, fechamento, 100.0] for i in range(n)]
    if ultima:
        bs[-1] = [bs[-1][0]] + ultima
    return bs + [[aberta, fechamento, fechamento + 0.5, fechamento - 0.5, fechamento, 5.0]], n


def leitura(an, now, tf="1h", mtf=MTF_UP, news=None, ultima=None, src="mt5", **kw):
    """Uma leitura como a do leitura.py, com o cenario montado pelo motor de verdade."""
    view, closed = barras(tf, now, an["price"] if an else 3996.0, ultima=ultima)
    if an:
        an["last_time"] = view[closed - 1][0]
    return {"tf": tf, "src": src, "an": an, "sc": build(an, mtf=mtf, news=news, now=now, **kw) if an else None, "view": view, "closed": closed}


def novo(now=NOW, **kw):
    rel = Clock(now)
    nu = nucleo.Nucleo(clock=rel, **kw)
    nu.ativo = "GOLD"
    ditos = []
    nu.ouvintes.append(ditos.append)
    return nu, rel, ditos


def formando(now, tf="1h", **kw):
    t = trap(state="forming", **kw)
    t["t_reclaim"] = int(now - SPAN[tf])
    return t


def test_vida_de_um_cenario_do_nascimento_a_invalidacao():
    nu, rel, ditos = novo()
    # 1. a estrutura comeca a se formar, sem conjunto de criterios: so atencao
    fraca = formando(NOW, score=55, rvol=0.7)
    nu.processa(leitura(analysis(price=3992.0, trend=None, traps=[fraca], pos=0.5), NOW, mtf=()), quote=QUOTE)
    assert [(r["tipo"], r["estado"]) for r in ditos] == [("atencao", "formação")]
    # 2. varios criterios independentes convergem: possivel oportunidade, ainda sem confirmacao
    rel.t += 300
    boa = formando(NOW)
    nu.processa(leitura(analysis(price=3992.0, traps=[boa], obs=[OB_BULL]), rel.t, news=news_snap(1)), quote=QUOTE)
    r = ditos[-1]
    assert (r["tipo"], r["estado"], r["prioridade"], r["dir"]) == ("oportunidade", "desenvolvimento", "media", 1)
    assert "não confirmação" in r["text"] and "não probabilidade" in r["text"] and r["criterios"]["pontos"] >= 5
    assert r["confirma"] == {"texto": "Fechamento de 1 h acima de 3995,00.", "nivel": 3995.0}
    assert r["invalida"] == {"texto": "Fechamento de 1 h abaixo de 3985,00.", "nivel": 3985.0}
    assert len(r["fundamentos"]) >= 5 and r["ativo"] == "GOLD" and r["tf"] == "1h" and r["cenario"] == ditos[0]["cenario"]
    # 3. o criterio inteiro do motor foi atendido
    rel.t += 3600
    ok = trap(t_confirm=int(rel.t - 3600))
    nu.processa(leitura(analysis(traps=[ok], obs=[OB_BULL]), rel.t, news=news_snap(1)), quote=QUOTE)
    r = ditos[-1]
    assert (r["tipo"], r["estado"], r["prioridade"], r["kind"]) == ("confirmacao", "confirmação", "alta", "scenario_confirmed")
    assert "É uma análise, não uma ordem" in r["text"] and "stop técnico" in r["text"] and r["fala"].startswith("Cancian. Atualização")
    # 4. o limite caiu: critica, porque o operador ja tinha ouvido a confirmacao
    rel.t += 3600
    fim = trap(state="failed")
    fim["t_end"] = int(rel.t - 60)
    nu.processa(leitura(analysis(price=3983.0, traps=[fim]), rel.t), quote=QUOTE)
    r = ditos[-1]
    assert (r["tipo"], r["estado"], r["prioridade"], r["dir"]) == ("risco", "invalidação", "critica", -1)
    assert "Desconsidere a análise anterior" in r["text"] and "foi invalidado" in r["fala"]
    assert len(ditos) == 4 and len({r["cenario"] for r in ditos}) == 1
    h = nu.historia(ditos[0]["cenario"])
    assert [x["estado"] for x in h["linhas"]] == ["formação", "desenvolvimento", "confirmação", "invalidação"] and h["estado"] == "invalidação"
    # nada disso se repete quando a mesma leitura chega de novo
    for _ in range(3):
        nu.processa(leitura(analysis(price=3983.0, traps=[fim]), rel.t), quote=QUOTE)
    assert len(ditos) == 4 and nu.andamento() == []


def test_um_criterio_sozinho_nunca_e_oportunidade():
    """O pedido: nao considerar um unico indicador como confirmacao. Sem o conjunto, nada passa de atencao."""
    nu, rel, ditos = novo()
    for i, (an, mtf) in enumerate((
            (analysis(price=3992.0, trend="down", traps=[formando(NOW)], pos=0.5), MTF_DOWN),          # contra a estrutura
            (analysis(price=3996.0, trend="down", traps=[trap(level_=3989.0)], pos=0.5), MTF_DOWN))):  # confirmou contra tudo
        nu.processa(leitura(an, NOW, mtf=mtf, news=news_snap(-1)), quote=QUOTE)
    assert ditos and all(r["tipo"] == "atencao" and r["prioridade"] == "baixa" for r in ditos)
    assert "isso sozinho não é confirmação operacional" in ditos[-1]["text"]
    # noticia de alto impacto no meio: o cenario perfeito tambem espera
    nu, rel, ditos = novo()
    r = leitura(analysis(traps=[trap()], obs=[OB_BULL]), NOW, news=news_snap(-1, [news_item(-1, "alto", "dado", age_min=4)]))
    nu.processa(r, quote=QUOTE)
    assert not [x for x in ditos if x["tipo"] in ("oportunidade", "confirmacao")]


def test_preco_longe_pede_reteste_sem_chamar_de_confirmacao():
    nu, rel, ditos = novo()
    nu.processa(leitura(analysis(price=4004.0, traps=[trap()], obs=[OB_BULL]), NOW, news=news_snap(1)), quote=QUOTE)
    r = ditos[-1]
    assert r["tipo"] == "oportunidade" and "reteste" in r["title"] and "aguarde o reteste" in r["fala"]
    assert "Reteste da região" in r["confirma"]["texto"]


def test_o_mesmo_movimento_em_dois_periodos_e_um_aviso_so():
    nu, rel, ditos = novo()
    m15 = formando(NOW, "15m")
    h1 = dict(formando(NOW), level=3990.5, extreme=3985.4, invalid=3985.4)
    nu.processa(leitura(analysis(price=3992.0, tf="15m", traps=[m15], obs=[OB_BULL]), NOW, "15m", news=news_snap(1)), quote=QUOTE)
    n = len(ditos)
    rev = nu.revisao
    nu.processa(leitura(analysis(price=3992.0, traps=[h1], obs=[OB_BULL]), NOW, news=news_snap(1)), quote=QUOTE)
    assert n == 1 and len(ditos) == 1 and nu.revisao > rev
    assert ditos[0]["juntos"][0]["tf"] == "1h" and "1 h" in ditos[0]["juntos"][0]["title"]
    # um movimento do outro lado e outra historia: sai aviso proprio
    v = trap("down", state="forming", level_=4010.0, extreme=4016.0, confirm=4004.0, label="PDH")
    v["t_reclaim"] = int(NOW - 3600)
    nu.processa(leitura(analysis(price=4006.0, trend="down", traps=[v], pos=0.7), NOW, mtf=MTF_DOWN, news=news_snap(-1)), quote=QUOTE)
    assert len(ditos) == 2 and ditos[1]["dir"] == -1


def test_confirmacao_aguardada_que_vem_incompleta_e_explicada():
    nu, rel, ditos = novo()
    nu.processa(leitura(analysis(price=3992.0, traps=[formando(NOW)], obs=[OB_BULL]), NOW, news=news_snap(1)), quote=QUOTE)
    assert ditos[-1]["tipo"] == "oportunidade"
    rel.t += 3600
    # confirmou, mas as noticias e o tempo maior viraram contra: nao e confirmacao operacional
    nu.processa(leitura(analysis(trend="down", traps=[trap(t_confirm=int(rel.t - 3600))], pos=0.5), rel.t, mtf=MTF_DOWN, news=news_snap(-1)), quote=QUOTE)
    r = ditos[-1]
    assert len(ditos) == 2 and (r["tipo"], r["prioridade"], r["estado"]) == ("atencao", "media", "desenvolvimento")
    assert "Sem confirmação operacional" in r["fala"] and "sem o conjunto de critérios" in r["title"]
    # o fechamento ja aconteceu: nao pode aparecer como algo que ainda falta
    assert r["confirma"]["texto"].startswith("Falta o conjunto de critérios") and "já ocorreu" in r["confirma"]["texto"] and r["confirma"]["nivel"]
    assert "Invalida com fechamento" in r["resumo"] and "Fechamento de" not in r["resumo"]


def test_fim_de_cenario_que_ninguem_ouviu_fica_calado():
    nu, rel, ditos = novo()
    fim = trap(state="invalidated")
    fim["t_end"] = int(NOW - 60)
    nu.processa(leitura(analysis(price=3983.0, traps=[fim]), NOW), quote=QUOTE)
    assert ditos == []
    # alvo atingido depois da confirmacao: encerramento, sem virar alarme
    nu.processa(leitura(analysis(traps=[trap()], obs=[OB_BULL]), NOW, news=news_snap(1)), quote=QUOTE)
    rel.t += 3600
    nu.processa(leitura(analysis(price=4031.0, traps=[trap(hit=True)]), rel.t), quote=QUOTE)
    assert [r["tipo"] for r in ditos] == ["confirmacao", "info"] and ditos[-1]["estado"] == "encerramento"
    # prazo vencido sem confirmar: avisa que a possibilidade deixou de valer, e so depois de outra barra fechar
    nu, rel, ditos = novo()
    nu.processa(leitura(analysis(price=3992.0, traps=[formando(NOW)], obs=[OB_BULL]), NOW, news=news_snap(1)), quote=QUOTE)
    nu.processa(leitura(analysis(price=3992.0), rel.t), quote=QUOTE)
    assert len(ditos) == 1
    rel.t += 3600
    nu.processa(leitura(analysis(price=3992.0), rel.t), quote=QUOTE)
    assert ditos[-1]["kind"] == "scenario_expired" and "perdeu a validade" in ditos[-1]["fala"]


def test_zona_avisa_a_chegada_e_a_perda():
    fvg = {"dir": "bull", "lo": 3980.0, "hi": 3986.0, "t": int(NOW - 5 * 3600), "fill": 0.0}
    nu, rel, ditos = novo()
    nu.processa(leitura(analysis(price=3996.0, fvgs=[fvg]), NOW, news=news_snap(1)), quote=QUOTE)
    assert ditos == []                                         # ainda longe da regiao
    nu.processa(leitura(analysis(price=3984.0, fvgs=[fvg]), NOW, news=news_snap(1)), quote=QUOTE)
    assert len(ditos) == 1 and ditos[0]["kind"] == "zone" and "região de demanda" in ditos[0]["title"]
    assert "Possibilidade, não confirmação" in ditos[0]["text"]
    nu.processa(leitura(analysis(price=3983.0, fvgs=[fvg]), NOW + 30, news=news_snap(1)), quote=QUOTE)
    assert len(ditos) == 1                                     # continua dentro: sem repetir
    rel.t += 3600
    nu.processa(leitura(analysis(price=3975.0, fvgs=[]), rel.t, ultima=[3984.0, 3985.0, 3974.0, 3975.0, 300.0]), quote=QUOTE)
    perdas = [r for r in ditos if r["estado"] == "invalidação"]
    assert len(perdas) == 1 and "deixou de valer: o preço fechou abaixo de 3980,00" in perdas[0]["text"]


def test_estrutura_virada_rompimento_e_vaivem():
    def ev(tipo, lado, t, nivel_):
        return {"type": tipo, "dir": lado, "t": int(t), "level": nivel_, "age": 1, "provisional": False}
    nu, rel, ditos = novo()
    nu.processa(leitura(analysis(events=[ev("BOS", "up", NOW - 3600, 4001.0)]), NOW), quote=QUOTE)
    assert (ditos[-1]["tipo"], ditos[-1]["prioridade"], ditos[-1]["fala"]) == ("info", "baixa", "")      # continuacao so fica registrada
    nu.processa(leitura(analysis(events=[ev("CHOCH", "down", NOW - 1800, 3990.0)]), NOW), quote=QUOTE)
    assert (ditos[-1]["classe"], ditos[-1]["prioridade"]) == ("estrutura", "alta") and "passou para baixa" in ditos[-1]["fala"]
    rel.t += 2 * 3600
    nu.processa(leitura(analysis(events=[ev("CHOCH", "up", rel.t - 1800, 4002.0)]), rel.t), quote=QUOTE)
    assert ditos[-1]["prioridade"] == "baixa" and "sem rumo definido" in ditos[-1]["text"]
    # contra um cenario em andamento e risco, e diz isso
    nu, rel, ditos = novo()
    nu.processa(leitura(analysis(price=3992.0, tf="15m", traps=[formando(NOW, "15m")], obs=[OB_BULL]), NOW, "15m", news=news_snap(1)), quote=QUOTE)
    assert ditos[-1]["tipo"] == "oportunidade"
    nu.processa(leitura(analysis(events=[ev("CHOCH", "down", NOW - 1800, 3990.0)]), NOW), quote=QUOTE)
    assert ditos[-1]["tipo"] == "risco" and "contraria o cenário comprador" in ditos[-1]["fala"]


def test_volatilidade_e_um_episodio_so():
    nu, rel, ditos = novo()
    forte = [4000.0, 4001.0, 3988.0, 3989.0, 400.0]            # 13 de amplitude contra 4 do normal
    nu.processa(leitura(analysis(tf="15m"), NOW, "15m", ultima=forte), quote=QUOTE)
    assert [(r["classe"], r["prioridade"]) for r in ditos] == [("volatilidade", "media")]
    nu.processa(leitura(analysis(tf="5m"), NOW, "5m", ultima=forte), quote=QUOTE)
    macro = {"ready": True, "items": [{"id": "gold", "name": "Ouro (futuro GC)", "kind": "pct", "last": 4000.0, "stale": False,
                                       "chg30": -0.6, "z30": -4.0, "abrupt": True, "gold_effect": 0}]}
    nu.check_macro(macro)
    assert len(ditos) == 1 and [j["tf"] for j in ditos[0]["juntos"]] == ["5m", None]       # M5 e o contrato futuro: o mesmo movimento
    rel.t += 900
    nu.processa(leitura(analysis(tf="15m"), rel.t, "15m", ultima=[4000.0, 4001.0, 3970.0, 3971.0, 900.0]), quote=QUOTE)
    assert ditos[-1]["prioridade"] == "critica" and len(ditos) == 2                        # piorou de verdade: avisa de novo


def test_noticia_agenda_dolar_e_conexao():
    nu, rel, ditos = novo()
    a, b = news_item(-1, "alto", "dado", age_min=3), news_item(-1, "alto", "oficial", age_min=2, title="Outra fonte, mesmo dado")
    nu.check_news(news_snap(-1, [a]))
    nu.check_news(news_snap(-1, [a, b]))
    assert len(ditos) == 1 and ditos[0]["juntos"][0]["kind"] == "news" and "desfavorável ao ouro" in ditos[0]["fala"]
    evs = [{"time": int(NOW + 9 * 60), "title": t, "impact": "alto"} for t in ("Core CPI m/m", "CPI y/y")]
    nu.check_events(evs)
    nu.check_events(evs)
    assert len(ditos) == 2 and ditos[1]["title"] == "Em 9 min: Core CPI m/m e mais 1" and "inflação ao consumidor" in ditos[1]["fala"]
    assert "Em nove minutos" in ditos[1]["fala"]
    nu.check_macro({"ready": True, "items": [{"id": "dxy", "name": "Dólar (índice DXY)", "kind": "pct", "last": 102.9, "stale": False,
                                              "chg30": 0.31, "z30": 3.8, "abrupt": True, "gold_effect": -1}]})
    assert ditos[-1]["prioridade"] == "media" and "do dólar" in ditos[-1]["fala"]

    def saude(fase):
        return {"phase": fase, "text": "estado", "usable": fase == "ao_vivo"}
    nu.check_connection(saude("ao_vivo"), {"symbol": "GOLD"})
    assert ditos[-1]["prioridade"] == "baixa" and ditos[-1]["fala"] == "" and ditos[-1]["severity"] == "info"
    rel.t += 60
    nu.check_connection(saude("desconectado"), {})
    assert (ditos[-1]["tipo"], ditos[-1]["prioridade"]) == ("risco", "alta") and "caiu" in ditos[-1]["fala"]
    rel.t += 60
    nu.check_connection(saude("ao_vivo"), {})
    assert ditos[-1]["tipo"] == "info" and "voltou" in ditos[-1]["fala"]


def test_reinicio_continua_de_onde_parou_e_parada_longa_nao_vira_noticia():
    path = os.path.join(tempfile.mkdtemp(), "historico_alertas.json")
    nu, rel, ditos = novo(path=path)
    r = leitura(analysis(price=3992.0, traps=[formando(NOW)], obs=[OB_BULL]), NOW, news=news_snap(1))
    nu.processa(r, quote=QUOTE)
    assert len(ditos) == 1
    # fechou e abriu: a mesma leitura nao avisa de novo, e o cenario segue do ponto em que estava
    nu2, rel2, ditos2 = novo(NOW + 120, path=path)
    nu2.processa(r, quote=QUOTE)
    assert ditos2 == [] and nu2.andamento()[0]["fase"] == "oportunidade" and nu2.seq == 1
    rel2.t = NOW + 3600
    nu2.processa(leitura(analysis(traps=[trap(t_confirm=int(NOW))], obs=[OB_BULL]), rel2.t, news=news_snap(1)), quote=QUOTE)
    assert [x["tipo"] for x in ditos2] == ["confirmacao"]
    # doze horas sem acompanhamento: o que terminou no intervalo e passado, e sai em silencio
    nu3, rel3, ditos3 = novo(NOW + 13 * 3600, path=path)
    nu3.processa(leitura(analysis(price=3970.0), rel3.t), quote=QUOTE)
    assert ditos3 == [] and nu3.andamento() == []
    assert "sem acompanhamento" in list(nu3.cenarios.values())[0]["motivo"]


def test_gravar_com_varias_rotinas_ao_mesmo_tempo():
    path = os.path.join(tempfile.mkdtemp(), "historico_alertas.json")
    nu, rel, ditos = novo(path=path)
    erros = []

    def tecnica():
        try:
            for i in range(60):
                t = formando(NOW, "15m", level_=3990.0 - i, extreme=3985.0 - i, confirm=3995.0 - i)
                nu.processa(leitura(analysis(price=3992.0 - i, tf="15m", traps=[t], obs=[OB_BULL]), NOW, "15m", news=news_snap(1)), quote=QUOTE)
        except Exception as e:  # noqa: BLE001
            erros.append(e)

    def noticias():
        try:
            for i in range(200):
                nu.push(("teste", i), "news", "media", "t%d" % i, "x")
        except Exception as e:  # noqa: BLE001
            erros.append(e)
    ts = [threading.Thread(target=f) for f in (tecnica, noticias, noticias)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not erros, erros
    seqs = [r["seq"] for r in ditos]
    assert len(seqs) == len(set(seqs))
    with open(path, encoding="utf-8") as f:
        assert json.load(f)["seq"] == nu.seq


def test_historico_grava_fundamentos_e_mede_o_que_veio_depois():
    pasta = tempfile.mkdtemp()
    nu, rel, ditos = novo()
    nu.abre_arquivo(pasta)
    nu.cotacao = lambda: dict(QUOTE)
    nu.processa(leitura(analysis(traps=[trap()], obs=[OB_BULL]), NOW, news=news_snap(1)), quote=QUOTE)
    nu.check_news(news_snap(-1, [news_item(-1, "alto", "dado", age_min=3)]))
    nu.push(("baixa", 1), "news", "info", "detalhe", "so na lista")
    linhas = nu.arquivo.rows()
    assert len(linhas) == 2                                    # prioridade baixa nao entra no historico permanente
    rec = linhas[0][0]
    a = rec["alerta"]
    for campo in ("time", "ativo", "tf", "tipo", "dir", "fundamentos", "criterios", "confirma", "invalida", "alvo", "text", "fala"):
        assert a.get(campo) not in (None, "", []), campo
    assert rec["price"]["bid"] == 3996.0 and rec["target"]["price"] == 4030.0 and rec["invalidation"]["level"] == 3985.0
    assert "confianca" not in a and "confidence" not in a      # sem porcentagem inventada: so a contagem de criterios
    # uma hora de alta ate o alvo
    ini = int(NOW) - int(NOW) % 60
    m1 = [[ini + 60 * i, 3996.0 + i * 0.6, 3996.5 + i * 0.6, 3995.8 + i * 0.6, 3996.3 + i * 0.6] for i in range(-10, 80)]
    h1 = [[int(NOW - NOW % 3600) + 3600 * i, 3996.0, 4030.0, 3995.0, 4028.0] for i in range(-30, 1)]
    agora = NOW + 75 * 60
    n = nu.avalia(agora, m1, m1, lambda tf: h1)
    linhas = nu.arquivo.rows()
    assert n == 2 and linhas[0][1]["status"] == historico.ACERTO and linhas[0][1]["target_at"]
    movimento = linhas[1][1]
    assert movimento["status"] is None and movimento["final"] and "Em 60 minutos o preço variou" in movimento["reason"]
    post = [b for b in m1 if b[0] >= rel.t][:60]
    assert abs(movimento["windows"]["60"]["move"] - (post[-1][4] - 3996.0)) < 0.011
    # contagem crua, sem porcentagem enquanto a amostra for pequena
    r = nu.resultados()
    assert r["confirmacao"]["acertos"] == 1 and r["confirmacao"]["faixa"] is None
    # reabrir: tudo continua la, integro
    j = historico.Journal(pasta)
    assert j.integrity()["ok"] and len(j.rows()) == 2 and j.rows()[0][1]["status"] == historico.ACERTO


def test_ouvinte_com_defeito_nao_derruba_a_analise():
    nu, rel, ditos = novo()
    anotados = []
    nu.erros = lambda onde, e: anotados.append((onde, e))
    nu.ouvintes.insert(0, lambda row: 1 / 0)
    nu.push(("x", 1), "news", "alta", "t", "x")
    assert len(ditos) == 1 and anotados[0][0] == "aviso de evento"


def test_os_textos_nao_prometem_nada():
    """Nenhum texto do nucleo fala em lucro, garantia de resultado, porcentagem de acerto ou ordem para entrar."""
    nu, rel, ditos = novo()
    casos = [leitura(analysis(price=3992.0, traps=[formando(NOW)], obs=[OB_BULL]), NOW, news=news_snap(1)),
             leitura(analysis(traps=[trap()], obs=[OB_BULL]), NOW, news=news_snap(1)),
             leitura(analysis(price=4004.0, traps=[trap()], obs=[OB_BULL]), NOW, news=news_snap(1))]
    for c in casos:
        nu, rel, ditos = novo()
        nu.processa(c, quote=QUOTE)
        for r in ditos:
            t = (r["title"] + " " + r["text"] + " " + r["fala"] + " " + r["fala_curta"]).lower()
            assert not any(p in t for p in ("lucro", "garantid", "certeza", "% de acerto", "compre", "venda agora", "entre agora")), t
            assert r["fala"].startswith("Cancian.") and "%" not in r["fala"]


def test_limites_iguais_aos_do_motor():
    """O nucleo exige os mesmos minimos do motor para falar em convergencia (e nao cria criterio novo)."""
    base = {"points": 5, "critical": [], "rr": 1.5, "blocked": False}
    outro = {"points": 3}
    assert nucleo.converge(base, outro)
    for k, v in (("points", 4), ("critical", ["x"]), ("rr", 1.4), ("rr", None), ("blocked", True)):
        assert not nucleo.converge(dict(base, **{k: v}), outro)
    assert not nucleo.converge(base, {"points": 4}) and not nucleo.converge(None, outro)
    assert structure.PARAMS["max_wait"] == historico.CRITERIA["trap_max_wait_bars"]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print("%d testes passaram" % len(tests))
