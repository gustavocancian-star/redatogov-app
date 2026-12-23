"""CANCIAN Voice Assistant: o que fala, quando, por onde, e o Modo Silencioso (sem som de verdade e sem rede).

    python tests/test_assistente.py
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import assistente  # noqa: E402
import nucleo  # noqa: E402
from test_scenario import NOW, Clock  # noqa: E402

MIN = 60


class Audio:
    """No lugar do voz.Voz: diz quanto a fala duraria, sem gerar som."""
    ultimo_erro = None

    class neural:  # noqa: N801
        @staticmethod
        def descansa():
            pass

    def __init__(self):
        self.pedidos, self.tem_voz, self.quebra = [], True, False

    def monta(self, sinal=None, texto=None, voz=None, velocidade=1.0, volume=100):
        if self.quebra:
            raise RuntimeError("sem disco")
        self.pedidos.append((sinal, texto, voz, velocidade, volume))
        falou = bool(texto) and self.tem_voz
        return {"wav": b"RIFF" + (texto or "").encode(), "segundos": 1.0 + (9.0 if falou else 0.0), "motor": "faber" if falou else None, "falou": falou}

    def motor(self, v):
        return "faber" if self.tem_voz else None

    def lista(self):
        return [{"id": "faber", "nome": "Faber", "pronta": True}]


class Alto:
    """No lugar dos alto-falantes do computador."""

    def __init__(self, ligado=True):
        self.ligado, self.tocados, self.paradas, self.recusa = ligado, [], 0, False

    def disponivel(self):
        return self.ligado

    def toca(self, wav):
        if self.recusa:
            return False
        self.tocados.append(wav)
        return True

    def para(self):
        self.paradas += 1


class Mt5:
    def __init__(self, ligado=True, responde=True):
        self.ligado, self.responde, self.tocados, self.paradas = ligado, responde, [], 0

    def disponivel(self, now):
        return self.ligado

    def toca(self, msg, audio, now):
        self.tocados.append(msg["id"])
        return True

    def confirmou(self, msg):
        return self.responde and msg["id"] in self.tocados

    def para(self):
        self.paradas += 1


class Bancada:
    """Nucleo e assistente com relogio de mentira. avanca(segundos) roda a rotina como o programa roda."""

    def __init__(self, alto=True, mt5=None, cfg=None):
        self.rel = Clock(NOW)
        self.nu = nucleo.Nucleo(clock=self.rel)
        self.audio, self.alto = Audio(), Alto(alto)
        self.usavel = True
        self.a = assistente.Assistente(self.nu, self.audio, self.alto, mt5, clock=self.rel, usavel=lambda: self.usavel,
                                       vigia=lambda: {"estado": "analisando", "texto": "Analisando M5, M15, H1", "ha_s": 2})
        if cfg:
            self.a.configura(cfg)
        self.ditas, original = [], self.a._confirmada

        def confirmada(now):
            original(now)
            t = self.a.atual
            self.ditas.append({"ini": now, "fim": t["fim"], "titulo": t["msg"]["titulo"], "saida": t["saida"], "voz": t["voz"],
                               "prio": t["msg"]["prioridade"], "fala": t["msg"]["fala"]})
        self.a._confirmada = confirmada
        self.n = 0

    def evento(self, classe="oportunidade", prio="media", d=1, tf="15m", titulo=None, fala=None, tipo=None, cenario=None, validade=300, fonte=None):
        self.n += 1
        self.nu.fonte = fonte or "mt5"
        tipo = tipo or {"formacao": "atencao", "oportunidade": "oportunidade", "confirmacao": "confirmacao"}.get(classe, "risco")
        kind = {"invalidacao": "trap_invalid", "oportunidade": "scenario", "confirmacao": "scenario_confirmed"}.get(classe, classe)
        return self.nu._emite([("t", self.n)], kind, tipo, classe, prio, titulo or "aviso %d" % self.n, "texto",
                              "Cancian. Aviso %d." % self.n if fala is None else fala, tf, 4000.0, None, d,
                              validade=validade, cenario=cenario)

    def avanca(self, segundos, passo=0.5):
        fim = self.rel.t + segundos
        while self.rel.t < fim:
            self.a.passo()
            self.rel.t += passo
        self.a.passo()

    def estado_de(self, row):
        return (self.nu._linha(row["seq"])["voz"] or {}).get("estado")


def cenario(b, cid="x", fase="oportunidade", **kw):
    c = dict({"id": cid, "tf": "15m", "dir": 1, "fase": fase, "avisado": 2, "dito": 0, "grupo": cid, "criado": NOW, "mudou": NOW, "eventos": []}, **kw)
    b.nu.cenarios[cid] = c
    return c


def test_uma_mensagem_por_vez_com_intervalo():
    b = Bancada()
    linhas = [b.evento(d=(-1) ** i, classe=c) for i, c in enumerate(("oportunidade", "estrutura", "noticias", "volatilidade"))]
    b.avanca(290)
    assert len(b.ditas) == 4 and len(b.alto.tocados) == 4
    for x, y in zip(b.ditas, b.ditas[1:]):
        assert y["ini"] - x["fim"] >= 60, "sem respeitar o intervalo"
    assert all(b.estado_de(r) == "falado" for r in linhas)


def test_prioridade_e_o_que_nao_interrompe():
    b = Bancada()
    baixa = b.evento(prio="baixa")
    b.avanca(5)
    assert b.ditas == [] and b.estado_de(baixa) == "registro"
    b.evento("noticias", "media", titulo="media", tf=None)
    b.evento("confirmacao", "alta", titulo="alta")
    b.avanca(4)
    assert [x["titulo"] for x in b.ditas] == ["alta"]                    # a mais importante sai primeiro
    b.evento("noticias", "alta", titulo="outra alta", tf=None)
    b.avanca(3)
    assert len(b.ditas) == 1                                              # alta nao corta alta
    b.evento("invalidacao", "critica", titulo="critica")
    b.avanca(4)
    assert [x["titulo"] for x in b.ditas] == ["alta", "critica"] and b.alto.paradas == 1     # so a critica corta
    b.evento("invalidacao", "critica", titulo="critica 2", d=-1)
    b.avanca(4)
    assert len(b.ditas) == 2                                              # critica nao corta critica: espera acabar
    b.avanca(12)
    assert b.ditas[2]["titulo"] == "critica 2" and b.ditas[2]["ini"] >= b.ditas[1]["fim"]


def test_cada_estado_sai_numerado():
    """As respostas podem chegar as paginas fora de ordem; o numero diz qual e a mais nova. Reaberto o programa, a contagem e outra."""
    a, b = Bancada().a, Bancada().a
    n = [a.estado()["ordem"] for _ in range(3)]
    a.configura({"intervalo": 90})
    assert n == sorted(set(n)) and a.estado()["ordem"] > n[-1] and a.estado()["config"]["intervalo"] == 90
    assert a.estado()["vida"] == a.vida != b.estado()["vida"]


def test_pedido_na_fila_nao_segura_um_aviso_critico():
    """Um botao apertado no meio de uma fala espera a vez; se um aviso critico chega nesse meio tempo, ele sai primeiro."""
    b = Bancada()
    b.evento("confirmacao", "alta", titulo="alta")
    b.avanca(4)
    b.a.testa("oportunidade")
    b.avanca(2)
    assert [x["titulo"] for x in b.ditas] == ["alta"]                     # o pedido nao fala por cima
    b.evento("invalidacao", "critica", titulo="critica", d=-1)
    b.avanca(4)
    assert [x["titulo"] for x in b.ditas] == ["alta", "critica"] and b.alto.paradas == 1
    b.avanca(12)
    assert b.ditas[2]["titulo"] == "Teste de som e voz" and b.ditas[2]["ini"] >= b.ditas[1]["fim"]      # e o pedido nao se perde


def test_atualizacao_do_cenario_substitui_a_que_ainda_nao_foi_dita():
    b = Bancada()
    b.evento("noticias", "alta", tf=None, titulo="primeira")
    b.avanca(5)
    c = cenario(b)
    velha = b.evento("oportunidade", "media", cenario=c, titulo="possivel")
    b.avanca(3)
    c["fase"] = "confirmado"
    nova = b.evento("confirmacao", "alta", cenario=c, titulo="confirmado")
    b.avanca(120)
    assert [x["titulo"] for x in b.ditas] == ["primeira", "confirmado"]
    assert b.estado_de(velha) == "substituido" and b.estado_de(nova) == "falado"


def test_validade_e_precos_parados():
    b = Bancada()
    b.evento("noticias", "alta", tf=None)
    b.avanca(3)
    curta = b.evento("estrutura", "media", validade=20)
    b.avanca(100)
    assert len(b.ditas) == 1 and b.estado_de(curta) == "expirou"
    preso = b.evento("oportunidade", "media", d=-1)
    b.usavel = False                                                     # o MetaTrader parou de receber precos
    b.avanca(100)
    assert len(b.ditas) == 1 and b.estado_de(preso) == "cancelado"
    atraso = b.evento("oportunidade", "media", fonte="yahoo")
    assert b.estado_de(atraso) == "registro"                             # cotacao externa atrasada nunca e falada


def test_modo_silencioso_cala_na_hora_e_a_analise_continua():
    b = Bancada()
    fila = b.evento("noticias", "media", tf=None)
    b.evento("confirmacao", "alta")
    b.avanca(3)
    assert len(b.ditas) == 1 and b.a.atual
    b.a.silencia(30)
    assert b.a.atual is None and b.alto.paradas == 1 and b.estado_de(fila) == "registro"
    assert b.a.estado()["estado"] == "silenciado" and b.a.estado()["analise"]["estado"] == "analisando"
    durante = b.evento("invalidacao", "critica")
    b.avanca(60)
    assert len(b.ditas) == 1 and b.estado_de(durante) == "registro"      # nem a critica fala, mas fica registrada
    assert b.nu._linha(durante["seq"])["voz"]["motivo"] == "Modo Silencioso"
    b.rel.t += 30 * MIN
    assert b.a.estado()["estado"] == "ativo"                             # acabou o prazo: volta sozinho
    b.evento("confirmacao", "alta", d=-1)
    b.avanca(5)
    assert len(b.ditas) == 2
    b.a.silencia(None)
    b.rel.t += 86400
    assert b.a.silenciado()                                              # ate o usuario desligar
    b.a.silencia(0)
    assert not b.a.silenciado()


def test_uma_interface_so_e_a_proxima_quando_falha():
    mt5 = Mt5()
    b = Bancada(mt5=mt5)
    b.a.aparelho({"id": "aba1", "nome": "Chrome", "audio": "pronto", "visivel": True}, True)
    b.a.assina("aba1")
    b.evento()
    b.avanca(5)
    assert len(b.ditas) == 1 and b.ditas[0]["saida"] == "programa" and mt5.tocados == []     # tres abertas, uma fala
    # sem o programa: fala o Chrome, que precisa assumir a mensagem
    b = Bancada(alto=False, mt5=Mt5())
    b.a.aparelho({"id": "aba1", "nome": "Chrome", "audio": "pronto", "visivel": True}, True)
    q = b.a.assina("aba1")
    b.evento()
    b.avanca(2)
    falar = [d for e, d in list(q.queue) if e == "falar"]
    assert len(falar) == 1 and b.ditas == []                             # ainda nao conta como dita
    assert b.a.aparelho({"id": "aba1", "acao": "tocar", "msg": falar[0]["msg"], "audio": "pronto"}, True)["ok"]
    assert not b.a.aparelho({"id": "aba1", "acao": "tocar", "msg": falar[0]["msg"], "audio": "pronto"}, True)["ok"]     # uma vez so
    assert not b.a.aparelho({"id": "outra", "acao": "tocar", "msg": falar[0]["msg"], "audio": "pronto"}, True)["ok"]
    assert b.ditas[0]["saida"] == "chrome" and b.a.audios[falar[0]["msg"]]["wav"]
    # a pagina nao assumiu em 4 segundos: o MetaTrader 5 fala
    b = Bancada(alto=False, mt5=Mt5())
    b.a.aparelho({"id": "aba1", "nome": "Chrome", "audio": "pronto", "visivel": False}, True)
    b.a.assina("aba1")
    b.evento()
    b.avanca(12)
    assert [x["saida"] for x in b.ditas] == ["mt5"]
    # ninguem disponivel: a mensagem fica so na tela e no historico, e o motivo e registrado
    b = Bancada(alto=False)
    r = b.evento()
    b.avanca(10)
    assert b.ditas == [] and b.estado_de(r) == "sem_saida"


def test_metatrader_que_nao_confirma_nao_fala_duas_vezes():
    mudo = Mt5(responde=False)
    b = Bancada(mt5=mudo, cfg={"quem_fala": "mt5"})
    b.evento()
    b.avanca(20)
    assert len(mudo.tocados) == 1 and mudo.paradas == 1 and [x["saida"] for x in b.ditas] == ["programa"]
    ok = Mt5()
    b = Bancada(mt5=ok, cfg={"quem_fala": "mt5"})
    b.evento()
    b.avanca(20)
    assert [x["saida"] for x in b.ditas] == ["mt5"] and b.alto.tocados == []


def test_so_fala_no_aparelho_escolhido():
    """O tablet escolhido fala no lugar do computador. Se ele sair, volta o computador, nunca outro aparelho aberto."""
    b = Bancada(cfg={"quem_fala": "aparelho", "aparelho": "tablet"})
    filas = {}
    for ident in ("tablet", "celular"):
        b.a.aparelho({"id": ident, "nome": ident, "audio": "pronto", "visivel": True, "fala": True}, False)
        filas[ident] = b.a.assina(ident)

    def pedidos(ident):
        return [d for e, d in list(filas[ident].queue) if e == "falar"]
    b.evento()
    b.avanca(2)
    assert len(pedidos("tablet")) == 1 and not pedidos("celular") and b.a.estado()["fala_por"] == "aparelho"
    b.a.aparelho({"id": "tablet", "acao": "tocar", "msg": pedidos("tablet")[0]["msg"]}, False)
    assert b.ditas[-1]["saida"] == "aparelho"
    b.avanca(20)
    b.a.situacao(None, "15m", False, "celular")                          # um pedido feito no celular toca no celular
    b.avanca(2)
    assert len(pedidos("celular")) == 1
    b.a.aparelho({"id": "celular", "acao": "fim", "msg": pedidos("celular")[0]["msg"]}, False)
    b.a.cancela("tablet", filas["tablet"])                               # o tablet fechou
    b.avanca(80)
    b.evento("confirmacao", "alta", d=-1)
    b.avanca(3)
    assert b.ditas[-1]["saida"] == "programa" and len(pedidos("celular")) == 1 and b.a.estado()["fala_por"] == "programa"


def test_controles_por_interface():
    """Voz desligada no Chrome e mantida no programa; MetaTrader 5 calado sem parar a analise."""
    mt5 = Mt5()
    b = Bancada(alto=False, mt5=mt5, cfg={"interfaces": {"chrome": {"voz": False, "sons": False}, "mt5": {"voz": False, "sons": False}}})
    b.a.aparelho({"id": "aba1", "nome": "Chrome", "audio": "pronto", "visivel": True}, True)
    q = b.a.assina("aba1")
    r = b.evento()
    b.avanca(15)
    assert b.ditas == [] and mt5.tocados == [] and not [1 for e, _ in list(q.queue) if e == "falar"]
    assert b.estado_de(r) == "sem_saida" and b.nu.seq == 1               # o evento existe e aparece nas telas
    b.a.configura({"interfaces": {"chrome": {"sons": True}}})            # so o sinal, sem a fala
    b.evento(d=-1)
    b.avanca(1)
    b.avanca(2)
    d = [d for e, d in list(q.queue) if e == "falar"][-1]
    b.a.aparelho({"id": "aba1", "acao": "tocar", "msg": d["msg"], "audio": "pronto"}, True)
    assert b.ditas[-1]["voz"] is False and b.audio.pedidos[-1][1] is None and d["falar_texto"] is None


def test_tipos_periodos_e_so_som():
    b = Bancada(cfg={"eventos": {"noticias": "registro", "estrutura": "som"}, "periodos": {"5m": False}})
    n, m5, est = b.evento("noticias", "alta", tf=None), b.evento(tf="5m"), b.evento("estrutura", "media")
    b.avanca(5)
    assert b.estado_de(n) == "registro" and b.estado_de(m5) == "registro" and b.estado_de(est) == "som"
    assert len(b.ditas) == 1 and not b.ditas[0]["voz"] and b.audio.pedidos[-1][1] is None
    b.a.configura({"voz": False})
    b.evento("confirmacao", "alta")
    b.avanca(80)
    assert len(b.ditas) == 2 and not b.ditas[1]["voz"]
    b.a.configura({"sons": False})
    r = b.evento("confirmacao", "alta", d=-1)
    b.avanca(80)
    assert b.estado_de(r) == "registro" and b.a.estado()["estado"] == "pausado"


def test_nao_fala_do_que_o_operador_nunca_ouviu():
    b = Bancada()
    c = cenario(b)
    r = b.evento("invalidacao", "alta", d=-1, cenario=c)
    b.avanca(5)
    assert b.ditas == [] and "não tinha sido comunicado" in b.nu._linha(r["seq"])["voz"]["motivo"]
    c2 = cenario(b, "y", falado=int(NOW))
    b.evento("invalidacao", "alta", d=-1, cenario=c2)
    b.avanca(5)
    assert len(b.ditas) == 1
    # a conexao que voltou so e dita se a queda tinha sido dita
    v = b.evento("sistema", "media", tf=None, tipo="info", titulo="voltou")
    b.avanca(90)
    assert b.estado_de(v) == "registro"
    b.evento("sistema", "alta", tf=None, titulo="caiu")
    b.avanca(5)
    assert len(b.ditas) == 1                                              # espera para ver se a queda dura
    b.avanca(80)
    assert b.ditas[-1]["titulo"] == "caiu"
    b.evento("sistema", "media", tf=None, tipo="info", titulo="voltou")
    b.avanca(90)
    assert b.ditas[-1]["titulo"] == "voltou"
    # queda de poucos segundos: caiu e voltou antes de falar, nada e dito
    n = len(b.ditas)
    b.a.queda_dita = False
    b.evento("sistema", "alta", tf=None, titulo="caiu")
    b.avanca(5)
    b.evento("sistema", "media", tf=None, tipo="info", titulo="voltou")
    b.avanca(90)
    assert len(b.ditas) == n


def test_mesmo_lado_em_outro_periodo():
    b = Bancada()
    b.evento(tf="15m")
    b.avanca(80)
    r = b.evento(tf="1h")
    b.avanca(80)
    assert len(b.ditas) == 1 and "outro período" in b.nu._linha(r["seq"])["voz"]["motivo"]
    b.evento(tf="1h", d=-1)                                               # o outro lado e outra noticia
    b.avanca(80)
    assert len(b.ditas) == 2
    # o mesmo fechamento derruba o cenario em dois periodos: uma mensagem so
    b = Bancada()
    for tf in ("5m", "15m"):
        c = cenario(b, tf, tf=tf, falado=int(NOW))
        b.evento("invalidacao", "critica", d=-1, tf=tf, cenario=c, titulo="invalidado " + tf)
    b.avanca(40)
    assert len(b.ditas) == 1 and "cinco minutos e de quinze minutos" in b.ditas[0]["fala"]
    b = Bancada()
    for tf in ("15m", "1h"):
        b.evento("estrutura", "alta" if tf == "1h" else "media", tf=tf, tipo="atencao")
    b.avanca(80)
    assert len(b.ditas) == 1 and b.ditas[0]["fala"].endswith("Isso também aparece no gráfico de quinze minutos.")
    # possivel oportunidade em um periodo e "faltam criterios" em outro nao sao a mesma mensagem
    b = Bancada()
    b.evento(tf="5m", cenario=cenario(b, "a", "oportunidade", tf="5m"))
    b.evento(tf="15m", cenario=cenario(b, "b", "incompleto"), tipo="atencao")
    b.avanca(1)
    b.avanca(5)
    assert len(b.ditas) == 1 and "também" not in b.ditas[0]["fala"]


def test_a_mesma_frase_nao_volta_em_menos_de_uma_hora():
    b = Bancada()
    b.evento("volatilidade", "media", fala="Cancian. Volatilidade.")
    b.avanca(80)
    r = b.evento("volatilidade", "media", fala="Cancian. Volatilidade.")
    b.avanca(80)
    assert len(b.ditas) == 1 and "mesma frase" in b.nu._linha(r["seq"])["voz"]["motivo"]
    b.evento("volatilidade", "critica", fala="Cancian. Volatilidade.")
    b.avanca(80)
    assert len(b.ditas) == 2                                              # a critica sempre e dita
    b.rel.t += 3600
    b.evento("volatilidade", "media", fala="Cancian. Volatilidade.")
    b.avanca(80)
    assert len(b.ditas) == 3


def test_teste_situacao_e_repetir():
    b = Bancada()
    b.a.silencia(None)
    b.a.testa("oportunidade")                                            # um pedido do usuario toca mesmo em silencio
    b.avanca(3)
    assert b.ditas[-1]["titulo"].startswith("Teste de som") and b.audio.pedidos[-1][0] == "oportunidade"
    b.a.silencia(0)
    b.avanca(15)
    assert b.a.repete() is not None                                       # repete a ultima fala
    b.avanca(3)
    assert b.ditas[-1]["fala"] == b.ditas[-2]["fala"]
    b.a.situacao(None, "15m", False)
    b.avanca(20)
    assert "Sem preços atuais" in b.ditas[-1]["fala"]
    assert b.a.contagem["comunicados"] == 0                              # pedidos nao contam como alertas


def test_audio_que_falha_nao_trava_a_fila():
    b = Bancada()
    b.audio.quebra = True
    r = b.evento()
    b.avanca(5)
    assert b.ditas == [] and b.estado_de(r) == "sem_saida"
    b.audio.quebra = False
    b.evento(d=-1)
    b.avanca(5)
    assert len(b.ditas) == 1
    # sem voz neural nem do Windows, no Chrome quem fala e o navegador
    b = Bancada(alto=False)
    b.audio.tem_voz = False
    b.a.aparelho({"id": "aba1", "nome": "Chrome", "audio": "pronto", "visivel": True, "fala": True}, True)
    q = b.a.assina("aba1")
    b.evento(fala="Cancian. Frase de prova.")
    b.avanca(2)
    d = [d for e, d in list(q.queue) if e == "falar"][0]
    assert d["falar_texto"] == "Cancian. Frase de prova."
    # e se este navegador nao tem voz em portugues, sai so o sinal: o registro nao diz que a frase foi falada
    b.a.aparelho({"id": "aba1", "acao": "tocar", "msg": d["msg"], "fala": False}, True)
    b.avanca(200)
    r = b.evento("noticias", "alta", tf=None, fala="Cancian. Outra frase.")
    b.a.vivo("aba1")
    b.avanca(3)
    d = [d for e, d in list(q.queue) if e == "falar"][-1]
    b.a.aparelho({"id": "aba1", "acao": "tocar", "msg": d["msg"]}, True)
    assert d["falar_texto"] is None and b.estado_de(r) == "som" and not b.ditas[-1]["voz"]
    # alto-falante recusou: tenta outra interface, sem perder a mensagem
    mt5 = Mt5()
    b = Bancada(mt5=mt5)
    b.alto.recusa = True
    b.evento()
    b.avanca(10)
    assert [x["saida"] for x in b.ditas] == ["mt5"]


def test_preferencias_validadas_e_guardadas():
    pasta = tempfile.mkdtemp()
    b = Bancada()
    b.a.abre(os.path.join(pasta, "assistente.json"), os.path.join(pasta, "h", "comunicacoes.jsonl"))
    b.a.configura({"volume": 300, "velocidade": 9, "intervalo": 1, "quem_fala": "ninguem", "eventos": {"oportunidade": "grito", "x": "voz"},
                   "interfaces": {"chrome": {"voz": False}, "outra": {"voz": True}}, "ativo": "sim", "estranho": 1})
    c = b.a.cfg
    assert (c["volume"], c["velocidade"], c["intervalo"], c["quem_fala"], c["ativo"]) == (100, 1.5, 10, "auto", True)
    assert c["eventos"]["oportunidade"] == "voz" and "x" not in c["eventos"] and "estranho" not in c
    assert c["interfaces"]["chrome"]["voz"] is False and "outra" not in c["interfaces"]
    b.evento()
    b.avanca(20)
    linhas = b.a.comunicacoes()
    assert linhas[0]["estado"] == "falado" and linhas[0]["texto"] == "Cancian. Aviso 1." and linhas[0]["saida"] == "programa"
    outro = Bancada()
    outro.a.abre(os.path.join(pasta, "assistente.json"))
    assert outro.a.cfg == c                                               # sobrevive ao reinicio
    with open(os.path.join(pasta, "assistente.json"), "w") as f:
        f.write("{quebrado")
    outro = Bancada()
    outro.a.abre(os.path.join(pasta, "assistente.json"))
    assert outro.a.cfg == assistente.PADRAO


def test_estado_para_o_painel():
    b = Bancada()
    e = b.a.estado()
    assert e["estado"] == "ativo" and e["ultima"] is None and e["ultimo_evento"] is None and e["fala_por"] == "programa"
    assert e["analise"] == {"estado": "analisando", "texto": "Analisando M5, M15, H1", "ha_s": 2}
    b.evento("confirmacao", "alta", titulo="confirmado")
    b.avanca(3)
    e = b.a.estado()
    assert e["falando"]["titulo"] == "confirmado" and e["ultimo_evento"]["prioridade"] == "alta"
    b.avanca(15)
    e = b.a.estado()
    assert e["falando"] is None and e["ultima"]["titulo"] == "confirmado" and e["contagem"]["comunicados"] == 1
    json.dumps(e)
    b.a.configura({"ativo": False})
    assert b.a.estado()["estado"] == "pausado"
    r = b.evento("invalidacao", "critica")
    b.avanca(5)
    assert b.estado_de(r) == "registro"
    o = b.a.opcoes()
    assert set(o["classes"]) == set(assistente.PADRAO["eventos"]) and o["vozes"]


def test_aviso_visual_uma_vez_e_calado_no_silencio():
    b = Bancada()
    vistos = []
    b.a.avisos.append(vistos.append)
    b.evento()
    b.evento(prio="baixa")
    b.a.silencia(None)
    b.evento("invalidacao", "critica")
    assert len(vistos) == 1
    b.a.silencia(0)
    b.a.configura({"interfaces": {"programa": {"avisos": False}}})
    b.evento(d=-1)
    assert len(vistos) == 1


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print("%d testes passaram" % len(tests))
