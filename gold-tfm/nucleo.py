"""CANCIAN Intelligence Core: uma inteligencia so, varias interfaces.

    leitura unica de cada periodo      leitura.py (structure.py + indicators.py + scenario.py + news.py)
              |
    NUCLEO (este arquivo)              junta os fatos do mesmo acontecimento, acompanha cada cenario do nascimento ao
              |                        fim, classifica por tipo e prioridade e garante que nada seja avisado duas vezes
              |
    assistente.py                      decide o que merece som e voz, e qual interface fala
              |
    programa no Windows  -  pagina no Chrome e no tablet  -  indicador no MetaTrader 5      (so recebem)

O nucleo NAO analisa o mercado: quem encontra armadilhas, rompimentos, zonas, divergencias e noticias continua sendo o
motor de sempre, com os mesmos parametros. Ele estende o motor de alertas (scenario.AlertEngine), que detecta cada fato
uma vez, e acrescenta a memoria:

    formacao       uma estrutura comeca a se formar                     tipo "atencao"
    oportunidade   varios criterios independentes convergem             tipo "oportunidade"   (desenvolvimento)
    reteste        confirmou, mas o preco se afastou da entrada         tipo "oportunidade"   (desenvolvimento)
    incompleto     o preco confirmou, o conjunto de criterios nao       tipo "atencao"        (desenvolvimento)
    confirmado     o criterio inteiro do motor foi atendido             tipo "confirmacao"
    invalidado     o preco fechou alem do limite do cenario             tipo "risco"
    encerrado      chegou ao alvo, expirou ou deixou de ser atual       tipo "info"

Um indicador sozinho nunca vira oportunidade: sao exigidos os mesmos 5 criterios, a mesma vantagem de 2 sobre o lado
oposto e o mesmo retorno de 1,5 que o motor ja usava para um cenario prevalecer. Nada aqui envia, altera ou fecha ordem.
"""
import threading
import time

import falas
import historico
import scenario
import structure
from scenario import TF_LABEL, TF_SECONDS, clock_local, money, sgn, trap_story, word

FORMATO = 2                       # historico_alertas.json com a memoria dos cenarios

# ------------------------------------------------------------------ classificacao

TIPOS = {"atencao": "Atenção", "oportunidade": "Possível oportunidade", "confirmacao": "Confirmação técnica", "risco": "Risco",
         "info": "Informativo"}
PRIORIDADES = {"baixa": 0, "media": 1, "alta": 2, "critica": 3}
SEVERIDADE = {"critica": "alta", "alta": "alta", "media": "media", "baixa": "info"}      # campo usado desde a versao 1
# grupos que o usuario liga e desliga na Central de Alertas
CLASSES = {
    "formacao": "Estrutura começando a se formar", "oportunidade": "Possível oportunidade", "confirmacao": "Confirmação técnica",
    "invalidacao": "Cenário invalidado ou encerrado", "estrutura": "Mudança de estrutura", "volatilidade": "Volatilidade acima do normal",
    "noticias": "Notícias e dados econômicos", "sistema": "Conexão com o MetaTrader 5",
}
ESTADO = {"formacao": "formação", "oportunidade": "desenvolvimento", "reteste": "desenvolvimento", "incompleto": "desenvolvimento",
          "confirmado": "confirmação", "invalidado": "invalidação", "encerrado": "encerramento"}
ATIVAS = ("formacao", "oportunidade", "reteste", "incompleto", "confirmado")
PESO = {"formacao": 1, "incompleto": 2, "oportunidade": 2, "reteste": 2, "confirmado": 3}

REGRAS = {
    # convergencia: os mesmos minimos que o motor exige para um cenario prevalecer (scenario.build)
    "pontos": 5, "vantagem": 2, "retorno": 1.5,
    # o mesmo movimento visto em dois periodos: extremos a menos de 0,2 ATR (0,5 no mesmo periodo, em ate 12 barras)
    "mesmo_extremo_atr": 0.2, "mesmo_periodo_atr": 0.5, "mesmo_periodo_barras": 12,
    "zona_folga_atr": 0.25, "zona_barras": 24, "zona_saida_atr": 1.0,
    # quantas vezes o ATR para (media, alta, critica). O motor avisa a partir de 2,5; no M5 isso e oscilacao comum
    "volatilidade": {"5m": (4.0, 6.0, 9.0), "15m": (2.5, 4.0, 6.0), "1h": (2.5, 4.0, 6.0), None: (2.5, 4.0, 6.0)},
    "estrutura_instavel_barras": 6,                                 # duas viradas seguidas em menos que isso: mercado sem rumo
    "noticia_repetida_s": 1800,
    "episodio_s": 900,                                              # barras fortes seguidas sao um episodio de volatilidade so
    "zona_repetida_barras": 24,                                     # a mesma regiao de novo, logo depois de falhar, nao e novidade
}
GUARDA = 2 * 86400                # segundos que um cenario encerrado fica na memoria
MIN_AMOSTRA = 20                  # menos que isso nao vira porcentagem na tela
MAX_PERDIDAS = 3                  # barras fechadas sem acompanhamento: ate aqui ainda e noticia; depois, e historia


def converge(s, outro):
    """Varios criterios independentes apontam para o mesmo lado, sem fator critico contra e sem bloqueio?"""
    return bool(s) and s["points"] >= REGRAS["pontos"] and s["points"] - outro["points"] >= REGRAS["vantagem"] and \
        not s["critical"] and (s["rr"] or 0) >= REGRAS["retorno"] and not s.get("blocked")


def lado(d, comprador="compradora", vendedor="vendedora"):
    return comprador if d > 0 else vendedor


class Nucleo(scenario.AlertEngine):
    """O motor de alertas com memoria de cenarios. Cada linha da lista de alertas e um evento unico."""

    def __init__(self, clock=time.time, keep=400, path=None):
        self.cenarios = {}                # id -> memoria do cenario (ativo, periodo, lado e o acontecimento que o originou)
        self.movimentos = []              # episodios de volatilidade ja avisados: {"ini", "fim", "prio", "seq"}
        self.ouvintes = []                # funcoes chamadas com cada evento novo (o assistente se inscreve aqui)
        self.erros = None                 # funcao que registra erro inesperado (app.note_error)
        self.arquivo = None               # historico permanente, com o resultado medido depois (historico.Journal)
        self.ativo = None                 # simbolo da corretora
        self.cotacao = lambda: None       # preco da corretora agora ({"bid", "ask"}), para o historico medir o que veio depois
        self.visto = {}                   # periodo -> ultima barra fechada ja acompanhada
        self.fonte = "mt5"                # de onde vieram os precos da leitura em andamento
        self.revisao = 0                  # muda quando uma linha ja enviada e completada
        self._local = threading.local()
        super().__init__(clock=clock, keep=keep, path=path)

    # ---------------------------------------------------------------- memoria em disco

    def _extra(self):
        return {"formato": FORMATO, "cenarios": self.cenarios, "movimentos": self.movimentos[-40:], "visto": self.visto}

    def _load_extra(self, data):
        cen, mov, vis = data.get("cenarios"), data.get("movimentos"), data.get("visto")
        self.visto = {str(k): int(v) for k, v in vis.items()} if isinstance(vis, dict) else {}
        self.cenarios = {str(k): v for k, v in cen.items() if isinstance(v, dict) and v.get("fase")} if isinstance(cen, dict) else {}
        self.movimentos = [m for m in mov if isinstance(m, dict) and "ini" in m and "prio" in m] if isinstance(mov, list) else []

    # ---------------------------------------------------------------- entrada dos fatos

    def push(self, key, kind, severity, title, text, tf=None, price=None, link=None, direction=0, fact=None):
        """Um fato detectado pelo motor. Dentro de uma leitura ele so e recolhido; fora dela vira evento na hora."""
        if self.has(key):
            return False
        fato = {"key": key, "kind": kind, "severity": severity, "title": title, "text": text, "tf": tf, "price": price, "link": link,
                "dir": direction, "fact": fact}
        lote = getattr(self._local, "lote", None)
        if lote is None:
            self._avulso(fato)
            return True
        if any(x["key"] == key for x in lote):
            return False
        lote.append(fato)
        return True

    def _coleta(self, funcao, *args):
        """Roda uma verificacao do motor recolhendo os fatos, sem avisar ainda."""
        self._local.lote = []
        try:
            funcao(*args)
            return self._local.lote
        finally:
            self._local.lote = None

    def _marca(self, *chaves):
        now = self.clock()
        with self.lock:
            for k in chaves:
                self._remember(repr(k), now)

    # ---------------------------------------------------------------- saida: eventos

    def _emite(self, chaves, kind, tipo, classe, prioridade, titulo, texto, fala, tf=None, preco=None, link=None, d=0, resumo=None,
               validade=300, curta=None, cenario=None, fundamentos=(), contra=(), faltam=(), criterios=None, confirma=None,
               invalida=None, alvo=None, marca=None, registro=None, severidade=None):
        """Cria um evento novo na lista, no historico permanente, e avisa os ouvintes."""
        now = self.clock()
        with self.lock:
            for k in chaves:
                self._remember(repr(k), now)
            self.seq += 1
            row = {"seq": self.seq, "time": int(now), "kind": kind, "severity": severidade or SEVERIDADE[prioridade], "title": titulo, "text": texto,
                   "tf": tf, "price": preco, "link": link, "dir": d,
                   "id": "C%06d" % self.seq, "tipo": tipo, "classe": classe, "prioridade": prioridade, "ativo": self.ativo or "XAUUSD",
                   "fonte": self.fonte if tf else None,
                   "resumo": resumo or titulo, "fala": fala, "fala_curta": curta or fala, "validade": int(now + validade),
                   "cenario": cenario["id"] if cenario else None, "estado": ESTADO[cenario["fase"]] if cenario else None,
                   "fundamentos": [str(x) for x in fundamentos if x], "contra": [str(x) for x in contra if x],
                   "faltam": [str(x) for x in faltam if x], "criterios": criterios, "confirma": confirma, "invalida": invalida,
                   "alvo": alvo, "marca": marca, "juntos": [], "voz": None}
            if cenario:
                cenario["eventos"] = (cenario.get("eventos") or [])[-19:] + [row["seq"]]
                cenario["dito"] = max(cenario.get("dito") or 0, PRIORIDADES[prioridade])
            self.alerts.append(row)
            self._limpa(now)
            self._save()
        self._arquiva(row, registro)
        self._avisa(row)
        return row

    def _avisa(self, row):
        for f in list(self.ouvintes):
            try:
                f(row)
            except Exception as e:  # noqa: BLE001 - quem recebe um evento nunca derruba a analise
                if self.erros:
                    self.erros("aviso de evento", e)

    def _junta(self, row, fato, tf=None):
        """O mesmo acontecimento visto por outro modulo ou periodo: completa a linha que ja existe, sem novo aviso."""
        now = self.clock()
        with self.lock:
            for k in fato.get("chaves") or [fato["key"]]:
                self._remember(repr(k), now)
            if row is not None:
                row.setdefault("juntos", [])
                row["juntos"] = row["juntos"][-9:] + [{"time": int(now), "kind": fato["kind"], "tf": tf or fato.get("tf"),
                                                     "title": fato["title"]}]
                self.revisao += 1
            self._save()

    def anota(self, seq, voz):
        """O assistente escreve no alerta o que foi feito com ele (falado, so registrado, interrompido...)."""
        with self.lock:
            row = self._linha(seq)
            if row is not None:
                row["voz"] = voz
                self.revisao += 1

    def _linha(self, seq):
        return next((a for a in reversed(self.alerts) if a["seq"] == seq), None)

    def _limpa(self, now):
        """Esquece cenarios encerrados ha mais de dois dias (chamado com a trava em maos)."""
        velhos = [k for k, c in self.cenarios.items() if c["fase"] not in ATIVAS and now - c["mudou"] > GUARDA]
        for k in velhos:
            del self.cenarios[k]
        self.movimentos = [m for m in self.movimentos if now - m["fim"] < 86400]

    # ---------------------------------------------------------------- uma leitura pronta de um periodo

    def processa(self, r, news=None, macro=None, quote=None, simbolo=None):
        """Transforma uma leitura (leitura.Leitura.read) em eventos. -> quantos eventos novos sairam.

        A leitura e a mesma que desenha o grafico, alimenta o historico e vai para o MetaTrader 5.
        """
        tf, an, sc, view, closed = r["tf"], r["an"], r["sc"], r["view"], r["closed"]
        if not an or not sc or not view or closed < 2:
            return 0
        self.ativo, self.fonte = simbolo or self.ativo, r.get("src") or "mt5"
        antes, ultima = self.seq, view[closed - 1][0]
        perdidas = 0
        if self.visto.get(tf) is not None:                 # quantas barras fecharam desde a ultima vez que este periodo foi lido
            for b in reversed(view[:closed]):
                if b[0] <= self.visto[tf]:
                    break
                perdidas += 1
        self.visto[tf] = ultima
        fatos = self._coleta(self.check_technical, tf, an, view, closed, structure.atr_list(view))
        fatos += self._coleta(self.check_confluence, tf, an, news, macro)
        fatos += self._coleta(self.check_divergence, tf, an, news)
        x = {"r": r, "tf": tf, "an": an, "sc": sc, "view": view, "closed": closed, "now": self.clock(), "atr": an["atr"] or 0.0,
             "span": TF_SECONDS[tf], "fechada": view[closed - 1], "quote": quote or {}, "sairam": []}
        if perdidas > MAX_PERDIDAS:                        # o programa ficou fechado ou sem precos: o que houve no intervalo e passado
            self._retoma(x)
        self._armadilhas(x, [f for f in fatos if f["kind"] in ("trap_forming", "sweep_reversal", "fakeout", "trap_invalid")])
        self._zonas(x)
        self._estruturas(x, [f for f in fatos if f["kind"] == "structure"])
        self._demais(x, [f for f in fatos if f["kind"] in ("volatility", "confluence", "divergence")])
        return self.seq - antes

    def _retoma(self, x):
        """Depois de uma parada, os cenarios que terminaram no intervalo saem em silencio; os que ainda valem continuam."""
        vivas = {(t["t_start"], t["level"]) for t in x["an"]["traps"] if t["state"] in ("forming", "confirmed") and not t["hit_target"]}
        for c in self.cenarios.values():
            if c["tf"] != x["tf"] or c["fase"] not in ATIVAS:
                continue
            if c["causa"] == "zona" or (c["t0"], c["nivel"]) not in vivas:
                c["motivo"] = "sem acompanhamento: o programa ficou fechado ou sem preços"
                self._muda(x, c, "encerrado")

    def _lado(self, x, d):
        a, b = x["sc"]["scenarios"][0], x["sc"]["scenarios"][1]
        return (a, b) if d > 0 else (b, a)

    # ---------------------------------------------------------------- cenarios

    def _nasce(self, x, cid, causa, d, t0, **campos):
        c = {"id": cid, "ativo": self.ativo, "tf": x["tf"], "dir": d, "causa": causa, "t0": t0, "fase": None, "avisado": 0,
             "dito": 0, "criado": int(x["now"]), "mudou": int(x["now"]), "grupo": cid, "atr": x["atr"], "eventos": []}
        c.update(campos)
        irmao = self._parente(c, x["now"])
        if irmao:
            c["grupo"] = irmao["grupo"]
        self.cenarios[cid] = c
        return c

    def _parente(self, c, now):
        """Cenario em andamento, do mesmo lado, nascido do mesmo movimento do preco (outro periodo ou outra tecnica)."""
        for o in sorted(self.cenarios.values(), key=lambda o: -o["mudou"]):
            if o is c or o["dir"] != c["dir"] or o["fase"] not in ATIVAS:
                continue
            a, mesmo = max(o["atr"] or 0.0, c["atr"] or 0.0), o["tf"] == c["tf"]
            span = max(TF_SECONDS[o["tf"]], TF_SECONDS[c["tf"]])
            if o["causa"] == c["causa"] == "armadilha":
                dt, dp = abs(o["t_ext"] - c["t_ext"]), abs(o["extremo"] - c["extremo"])
                if mesmo and dt <= REGRAS["mesmo_periodo_barras"] * span and dp <= REGRAS["mesmo_periodo_atr"] * a:
                    return o
                if not mesmo and dt < span and dp <= REGRAS["mesmo_extremo_atr"] * a:
                    return o
                continue
            folga = REGRAS["zona_folga_atr"] * a          # zona com zona, ou zona com a armadilha que nasceu nela
            if now - o["criado"] <= REGRAS["zona_barras"] * span and o["lo"] - folga <= c["hi"] and c["lo"] - folga <= o["hi"]:
                return o
        return None

    def _outros_do_grupo(self, c):
        return [o for o in self.cenarios.values() if o["grupo"] == c["grupo"] and o is not c]

    def _ultima_do_grupo(self, c):
        """A linha mais recente que falou deste acontecimento."""
        seqs = [s for o in [c] + self._outros_do_grupo(c) for s in o.get("eventos") or []]
        return self._linha(max(seqs)) if seqs else None

    def _muda(self, x, c, fase):
        c["fase"], c["mudou"] = fase, int(x["now"])

    def _armadilhas(self, x, fatos):
        """Cada armadilha do motor e um cenario: nasce com o fato novo e e seguida ate confirmar, invalidar ou expirar."""
        tf, traps = x["tf"], {(t["t_start"], t["level"]): t for t in x["an"]["traps"]}
        for f in fatos:
            tr = f["fact"]
            cid = "%s|armadilha|%s|%d|%d" % (tf, tr["side"], tr["t_start"], round(tr["level"] * 100))
            if f["kind"] != "trap_invalid" and cid not in self.cenarios:
                lo, hi = sorted((tr["level"], tr["extreme"]))
                self._nasce(x, cid, "armadilha", sgn(tr["dir"]), tr["t_start"], nivel=tr["level"], t_ext=tr["t_extreme"],
                            extremo=tr["extreme"], confirma=tr["confirm"], invalida=tr["invalid"], lo=lo, hi=hi)
        if fatos:
            self._marca(*[f["key"] for f in fatos])
        for c in [c for c in self.cenarios.values() if c["tf"] == tf and c["causa"] == "armadilha" and (
                c["fase"] is None or c["fase"] in ATIVAS)]:
            self._segue(x, c, traps.get((c["t0"], c["nivel"])))

    def _segue(self, x, c, tr):
        """Um passo da vida de um cenario nascido de uma armadilha."""
        if tr is None:                                     # expirou ou terminou: so vale quando outra barra fecha sem ele
            if c.get("sumiu") is None:
                c["sumiu"] = x["fechada"][0]
            elif x["fechada"][0] > c["sumiu"]:
                self._encerra(x, c, "expirou" if c["fase"] in ("formacao", "oportunidade", None) else "fim")
            return
        c.pop("sumiu", None)
        if tr.get("provisional"):                          # mudou na barra ainda aberta: espera o fechamento
            return
        s, outro = self._lado(x, c["dir"])
        meu = s if s.get("trap_id") == tr["id"] else None
        c.update(confirma=tr["confirm"], invalida=tr["invalid"], alvo=tr.get("target") or c.get("alvo"))
        if tr["state"] in ("invalidated", "failed"):
            return self._invalida(x, c, tr)
        if tr["hit_target"]:
            return self._encerra(x, c, "alvo", tr)
        if tr["state"] == "confirmed":
            fase = "confirmado" if meu and meu["prevails"] else ("reteste" if meu and meu["state"] == "reteste" and converge(meu, outro)
                                                                else "incompleto")
        else:
            fase = "oportunidade" if converge(meu, outro) else "formacao"
        atual = c["fase"]
        if fase == atual or (atual and PESO[fase] < PESO[atual]):         # um cenario nao volta para tras: so avanca ou termina
            return None
        if atual == "reteste" and fase in ("oportunidade", "incompleto"):
            return None
        return self._avanca(x, c, fase, tr, meu, outro)

    def _avanca(self, x, c, fase, tr, s, outro):
        """O cenario mudou de fase para a frente. Avisa so se isso for novidade para o operador."""
        tf, d, peso = x["tf"], c["dir"], PESO[fase]
        proprio, demais = c["avisado"], max([o["avisado"] for o in self._outros_do_grupo(c)] or [0])
        esperado = fase in ("incompleto", "reteste") and proprio == 2          # a condicao aguardada aconteceu, mas nao basta
        self._muda(x, c, fase)
        titulo = {"formacao": "%s: estrutura %s em formação" % (TF_LABEL[tf], lado(d)),
                  "oportunidade": "%s: possível oportunidade %s" % (TF_LABEL[tf], lado(d)),
                  "reteste": "%s: possível oportunidade %s no reteste" % (TF_LABEL[tf], lado(d)),
                  "incompleto": "%s: %s confirmada, sem o conjunto de critérios" % (TF_LABEL[tf], tr["title"].split(" · ")[0].lower()),
                  "confirmado": "%s: cenário %s confirmado" % (TF_LABEL[tf], lado(d, "comprador", "vendedor"))}[fase]
        if peso <= max(proprio, demais) and not (esperado and proprio >= demais):
            self._junta(self._ultima_do_grupo(c), {"key": ("cen", c["id"], fase), "kind": "scenario", "title": titulo}, tf)
            return None
        ja = max(proprio, demais) >= 2
        codigos = (s or {}).get("codes") or {"ok": [], "bad": [], "miss": []}
        alem, volta = ("acima", "abaixo") if d > 0 else ("abaixo", "acima")
        conf, inv, curta = tr["confirm"], tr["invalid"], {"curta": True}
        confirma = {"texto": "Fechamento de %s %s de %s." % (TF_LABEL[tf], alem, money(conf)), "nivel": conf}
        invalida = {"texto": "Fechamento de %s %s de %s." % (TF_LABEL[tf], volta, money(inv)), "nivel": inv}
        if fase == "formacao":
            firme = tf != "5m" and s and s["points"] >= 4 and s["points"] > outro["points"]
            tipo, classe, prio = "atencao", "formacao", "media" if firme else "baixa"
            args = (tr, tf, d, conf, inv)
            fala, breve = falas.formacao(*args), falas.formacao(*args, **curta)
            final = "Ainda NÃO confirmada: falta fechamento %s de %s." % (alem, money(conf))
        elif fase == "oportunidade":
            tipo, classe, prio = "oportunidade", "oportunidade", "media"
            args = (tr, tf, d, codigos["ok"], conf, inv)
            fala, breve = falas.oportunidade(*args), falas.oportunidade(*args, **curta)
            final = "Possibilidade, não confirmação: falta fechamento %s de %s." % (alem, money(conf))
        elif fase == "reteste":
            tipo, classe, prio = "oportunidade", "oportunidade", "media"
            args = (tr, tf, d, codigos["ok"], s["entry"]["lo"], s["entry"]["hi"], inv)
            fala, breve = falas.reteste(*args), falas.reteste(*args, **curta)
            final = s["trigger"]
            confirma = {"texto": "Reteste da região %s–%s sem perder a invalidação." % (money(s["entry"]["lo"]), money(s["entry"]["hi"])),
                        "nivel": s["entry_ref"]}
        elif fase == "incompleto":
            tipo, classe, prio = "atencao", "oportunidade" if ja else "formacao", "media" if esperado else "baixa"
            confirma["texto"] = "Falta o conjunto de critérios; o fechamento %s de %s já ocorreu." % (alem, money(conf))
            args = (tf, d, conf, codigos["miss"] if s else [])
            fala, breve = falas.incompleta(*args), falas.incompleta(*args, **curta)
            final = "O preço fechou %s de %s, mas isso sozinho não é confirmação operacional%s." % (
                alem, money(conf), ": %s" % "; ".join(b["text"].rstrip(".") for b in x["sc"]["blockers"][:1]) if x["sc"]["blockers"] else "")
        else:
            tipo, classe, prio = "confirmacao", "confirmacao", "alta"
            args = (tr, tf, d, codigos["ok"], s["points"], s["max"], conf, inv, ja)
            fala, breve = falas.confirmacao(*args), falas.confirmacao(*args, **curta)
            final = "Fechou %s de %s e o conjunto de critérios foi atendido. Região de entrada %s–%s, stop técnico %s. %s" % (
                alem, money(conf), money(s["entry"]["lo"]), money(s["entry"]["hi"]), money(s["stop"]), "É uma análise, não uma ordem.")
        c["avisado"] = max(proprio, peso)
        crit = {"pontos": s["points"], "max": s["max"]} if s else None
        texto = "%s. %s %s%s Invalida com fechamento %s de %s." % (
            tr["title"], trap_story(tr), final, " Critérios a favor: %d de %d (contagem, não probabilidade)." % (crit["pontos"], crit["max"])
            if crit else "", volta, money(inv))
        row = self._emite(
            [("cen", c["id"], fase)], {"formacao": "trap_forming", "confirmado": "scenario_confirmed"}.get(fase, "scenario"), tipo, classe, prio,
            titulo, texto, fala, tf, conf, None, d, "%s. %s" % (titulo, confirma["texto"] if fase not in ("incompleto", "confirmado") else invalida["texto"].replace(
                "Fechamento", "Invalida com fechamento", 1)), min(300, max(120, x["span"])), breve, c,
            list(s["confirm"] if s else []) + list(tr.get("evidence") or []), s["against"] if s else (), s["missing"] if s else (), crit,
            confirma, invalida, {"texto": s["target_label"], "preco": s["target"]} if s and s.get("target") is not None else None,
            registro=self._registro(x, "armadilha", tr))
        x["sairam"].append(row)
        return row

    def _invalida(self, x, c, tr=None):
        """O preco fechou alem do limite. O aviso e tao forte quanto o que ja tinha sido dito sobre o cenario."""
        tf, d, fase = c["tf"], c["dir"], c["avisado"]
        self._muda(x, c, "invalidado")
        titulo = "%s: cenário %s invalidado" % (TF_LABEL[tf], lado(d, "comprador", "vendedor"))
        chaves = [("cen", c["id"], "invalidado")]
        if not fase:                                       # nunca foi avisado: nao ha o que desmentir
            return self._marca(*chaves)
        prio = "baixa" if not c.get("dito") else ("critica" if fase == 3 else "alta")
        volta = "abaixo" if d > 0 else "acima"
        origem = "%s em %s %s" % (tr["title"], tr["level_label"], money(tr["level"])) if tr else "A região de %s %s–%s" % (
            "demanda" if d > 0 else "oferta", money(c["lo"]), money(c["hi"]))
        row = self._emite(
            chaves, "trap_invalid", "risco", "invalidacao", prio, titulo,
            "%s deixou de valer: o preço fechou %s de %s. Desconsidere a análise anterior e aguarde uma nova configuração." % (
                origem, volta, money(c["invalida"])), falas.invalidado(tf, d, c["invalida"], fase == 3), tf, c["invalida"], None, -d,
            "%s. Fechou %s de %s." % (titulo, volta, money(c["invalida"])), 600, None, c,
            ["Fechamento de %s %s de %s" % (TF_LABEL[tf], volta, money(c["invalida"]))],
            invalida={"texto": "Fechamento de %s %s de %s." % (TF_LABEL[tf], volta, money(c["invalida"])), "nivel": c["invalida"]})
        x["sairam"].append(row)
        return row

    def _encerra(self, x, c, motivo, tr=None):
        """Fim sem invalidacao: alvo atingido, prazo de confirmacao vencido ou cenario que ja nao e atual."""
        tf, d, fase, dito = c["tf"], c["dir"], c["avisado"], c.get("dito")
        self._muda(x, c, "encerrado")
        c["motivo"] = motivo
        chaves = [("cen", c["id"], "encerrado")]
        nome = "%s: cenário %s" % (TF_LABEL[tf], lado(d, "comprador", "vendedor"))
        if motivo == "alvo" and fase and tr and tr.get("target"):
            row = self._emite(chaves, "scenario_target", "info", "invalidacao", "media" if dito and fase == 3 else "baixa",
                              nome + " chegou ao alvo",
                              "O preço tocou a região de liquidez em %s. Cenário encerrado: a análise anterior já cumpriu o seu papel." %
                              money(tr["target"]), falas.alvo_atingido(tf, d, tr["target"]), tf, tr["target"], None, d, None, 300, None, c,
                              ["Toque em %s" % money(tr["target"])])
        elif motivo == "expirou" and fase >= 2:
            row = self._emite(chaves, "scenario_expired", "info", "invalidacao", "media" if dito else "baixa", nome + " perdeu a validade",
                              "A confirmação não veio em %d barras. A possível oportunidade deixa de valer; aguarde uma nova configuração."
                              % structure.PARAMS["max_wait"], falas.expirado(tf, d), tf, c.get("confirma"), None, d, None, 300, None, c,
                              ["Sem fechamento além de %s no prazo" % money(c["confirma"])] if c.get("confirma") else [])
        else:
            return self._marca(*chaves)
        x["sairam"].append(row)
        return row

    def _zonas(self, x):
        """Chegada do preco a um order block ou FVG a favor da estrutura, e o fim dessas regioes."""
        tf, now, preco, atr = x["tf"], x["now"], x["an"]["price"], x["atr"]
        fechamento = x["fechada"][4]
        for c in [c for c in self.cenarios.values() if c["tf"] == tf and c["causa"] == "zona" and c["fase"] in ATIVAS]:
            d, borda = c["dir"], c["hi"] if c["dir"] > 0 else c["lo"]
            if d * (fechamento - (c["lo"] if d > 0 else c["hi"])) < 0 and x["fechada"][0] + x["span"] > c["criado"]:
                self._invalida(x, c)
            elif now - c["criado"] > REGRAS["zona_barras"] * x["span"] or d * (preco - borda) > REGRAS["zona_saida_atr"] * atr:
                self._encerra(x, c, "fim")
        if x["sc"]["blockers"]:
            return
        for d in (1, -1):
            s, outro = self._lado(x, d)
            z = s.get("zone")
            if not z or not z["inside"] or s["state"] != "aguardando":
                continue
            fase = "oportunidade" if converge(s, outro) else "formacao"
            cid = "%s|zona|%s|%d|%d|%d" % (tf, "C" if d > 0 else "V", z["t"], round(z["lo"] * 100), round(z["hi"] * 100))
            c = self.cenarios.get(cid)
            if c is None:
                c = self._nasce(x, cid, "zona", d, z["t"], lo=z["lo"], hi=z["hi"], invalida=z["lo"] if d > 0 else z["hi"], confirma=None,
                                alvo=s.get("target"))
            elif c["fase"] not in ATIVAS or PESO[fase] <= PESO[c["fase"]]:
                continue
            self._chegada(x, c, fase, s, outro, z)

    def _chegada(self, x, c, fase, s, outro, z):
        tf, d = x["tf"], c["dir"]
        self._muda(x, c, fase)
        tipo = "demanda" if d > 0 else "oferta"
        oportuna = fase == "oportunidade"
        titulo = "%s: possível oportunidade %s em região de %s" % (TF_LABEL[tf], lado(d), tipo) if oportuna else \
            "%s: preço em região de %s" % (TF_LABEL[tf], tipo)
        if PESO[fase] <= max([c["avisado"]] + [o["avisado"] for o in self._outros_do_grupo(c)]):
            self._junta(self._ultima_do_grupo(c), {"key": ("cen", c["id"], fase), "kind": "zone", "title": titulo}, tf)
            return
        c["avisado"] = PESO[fase]
        repetida = any(o["causa"] == "zona" and o["tf"] == tf and o["dir"] == d and o is not c and o["fase"] not in ATIVAS and
                       x["now"] - o["mudou"] <= REGRAS["zona_repetida_barras"] * x["span"] and o["lo"] <= c["hi"] and c["lo"] <= o["hi"]
                       for o in self.cenarios.values())
        volta, alem = ("abaixo", "acima") if d > 0 else ("acima", "abaixo")
        limite = z["lo"] if d > 0 else z["hi"]
        crit = {"pontos": s["points"], "max": s["max"]}
        args = (tf, d, z, s["codes"]["ok"], oportuna)
        invalida = {"texto": "Fechamento de %s %s de %s." % (TF_LABEL[tf], volta, money(limite)), "nivel": limite}
        row = self._emite(
            [("cen", c["id"], fase)], "zone", "oportunidade" if oportuna else "atencao", "oportunidade" if oportuna else "formacao",
            "media" if oportuna and tf != "5m" and not repetida else "baixa", titulo,
            "O preço chegou a uma região de %s (%s %s–%s) a favor da estrutura. Possibilidade, não confirmação: espere o pavio de "
            "rejeição e o fechamento de volta %s. Critérios a favor: %d de %d (contagem, não probabilidade)." % (
                tipo, z["kind"], money(z["lo"]), money(z["hi"]), alem, crit["pontos"], crit["max"]),
            falas.zona(*args), tf, x["an"]["price"], None, d, "%s. %s–%s." % (titulo, money(z["lo"]), money(z["hi"])),
            min(300, max(120, x["span"])), falas.zona(*args, curta=True), c, s["confirm"], s["against"], s["missing"], crit,
            {"texto": "Pavio de rejeição e fechamento de volta %s, ou varredura do extremo da zona seguida de retorno." % alem, "nivel": None},
            invalida, {"texto": s["target_label"], "preco": s["target"]} if s.get("target") is not None else None,
            registro=self._registro(x, "cenario", s))
        x["sairam"].append(row)

    # ---------------------------------------------------------------- estrutura, volatilidade e contexto

    def _estruturas(self, x, fatos):
        tf, span = x["tf"], x["span"]
        for f in fatos:
            e, d = f["fact"], f["dir"]
            if e["type"] != "CHOCH":                       # continuacao da tendencia: so fica registrada
                self._emite([f["key"]], f["kind"], "info", "estrutura", "baixa", f["title"], f["text"], "", tf, f["price"], None, d,
                            registro=self._registro(x, "estrutura", e))
                continue
            irmas = [r for r in x["sairam"] if r["dir"] == d and r["cenario"]]
            recente = next((c for c in self.cenarios.values() if c["tf"] == tf and c["dir"] == d and c["fase"] in ATIVAS and c["avisado"] >= 2
                            and x["now"] - c["mudou"] <= 3 * span), None)
            if irmas or recente:                           # a virada faz parte do cenario que acabou de ser avisado
                self._junta(irmas[-1] if irmas else self._ultima_do_grupo(recente), f)
                continue
            contra = next((c for c in self.cenarios.values() if c["dir"] == -d and c["fase"] in ATIVAS and c["avisado"] >= 2
                           and TF_SECONDS[c["tf"]] <= span), None)
            virou = next((a for a in reversed(self.alerts) if a.get("marca") == "choch|" + tf), None)
            instavel = virou is not None and x["now"] - virou["time"] <= REGRAS["estrutura_instavel_barras"] * span
            prio = "baixa" if instavel and not contra else {"1h": "alta", "15m": "media"}.get(tf, "media" if contra else "baixa")
            row = self._emite(
                [f["key"]], f["kind"], "risco" if contra else "atencao", "estrutura", prio, f["title"],
                f["text"] + (" Isso contraria o cenário %s em andamento no %s." % (lado(-d, "comprador", "vendedor"), TF_LABEL[contra["tf"]])
                             if contra else "") + (" É a segunda virada em pouco tempo: mercado sem rumo definido." if instavel else ""),
                falas.estrutura(tf, d, e["level"], bool(contra)), tf, f["price"], None, d, f["title"], min(300, span),
                fundamentos=["Fechamento de %s %s de %s" % (TF_LABEL[tf], "acima" if d > 0 else "abaixo", money(e["level"]))],
                marca="choch|" + tf, registro=self._registro(x, "estrutura", e))
            x["sairam"].append(row)

    def _episodio(self, ini, fim):
        folga = REGRAS["episodio_s"]
        return next((m for m in reversed(self.movimentos) if m["ini"] < fim + folga and ini < m["fim"] + folga), None)

    def _demais(self, x, fatos):
        for f in fatos:
            if f["kind"] == "volatility":
                v = f["fact"]
                self._volatil(f, v["t"], v["t"] + v["span"], v["ratio"], falas.volatilidade(f["tf"], v["dir"], v["ratio"]))
            elif f["kind"] == "confluence":
                tr = f["fact"]["trap"]
                c = next((c for c in self.cenarios.values() if c["causa"] == "armadilha" and c["tf"] == f["tf"] and c["t0"] == tr["t_start"]
                          and c["nivel"] == tr["level"]), None)
                linha = self._ultima_do_grupo(c) if c else None
                if linha:                                  # reforca o cenario que o operador ja conhece
                    self._junta(linha, f)
                else:
                    self._emite([f["key"]], f["kind"], "atencao", "noticias", "baixa", f["title"], f["text"], "", f["tf"], f["price"],
                                f["link"], f["dir"])
            else:
                self._emite([f["key"]], f["kind"], "atencao", "noticias", "baixa", f["title"], f["text"], "", f["tf"], f["price"], None,
                            f["dir"])

    def _volatil(self, f, ini, fim, vezes, fala):
        """O mesmo movimento forte aparece em varios periodos, em barras seguidas e no futuro: avisa uma vez, e de novo so se piorar."""
        prio = ("baixa", "media", "alta", "critica")[sum(vezes >= v for v in REGRAS["volatilidade"][f["tf"]])]
        antes = self._episodio(ini, fim)
        if antes:
            antes["fim"], antes["ini"] = max(antes["fim"], fim), min(antes["ini"], ini)
            ja_dito = antes["prio"] >= PRIORIDADES["media"]
            if PRIORIDADES[prio] <= antes["prio"] or (ja_dito and prio != "critica"):
                self._junta(self._linha(antes["seq"]), f)
                return
        row = self._emite([f["key"]], f["kind"], "risco", "volatilidade", prio, f["title"], f["text"], fala, f["tf"], f["price"], None,
                          f["dir"], None, 180, fundamentos=["Amplitude de %s vezes o ATR" % ("%.1f" % vezes).replace(".", ",")])
        if antes:
            antes.update(seq=row["seq"], prio=PRIORIDADES[prio])
        else:
            self.movimentos.append({"ini": ini, "fim": fim, "prio": PRIORIDADES[prio], "seq": row["seq"]})

    # ---------------------------------------------------------------- noticias, agenda, dolar e juros, conexao

    def check_news(self, snap):
        antes = self.seq
        for f in sorted(self._coleta(super().check_news, snap), key=lambda f: f["fact"]["published"]):
            it = f["fact"]
            marca = "noticia|%s|%d" % (it["label"], it["sign"])
            igual = next((a for a in reversed(self.alerts) if a.get("marca") == marca and
                          self.clock() - a["time"] <= REGRAS["noticia_repetida_s"]), None)
            if igual:
                self._junta(igual, f)
                continue
            self._emite([f["key"]], f["kind"], "risco", "noticias", "alta", f["title"], f["text"], falas.noticia(it["label"], it["sign"]),
                        None, None, f["link"], f["dir"], None, 900, fundamentos=[it["title"], it["source"], it.get("why")], marca=marca)
        return self.seq - antes

    def check_macro(self, snap):
        antes, now = self.seq, self.clock()
        for f in self._coleta(super().check_macro, snap):
            row = f["fact"]
            if row["id"] == "gold":
                self._volatil(f, now - 1800, now, abs(row["z30"]) / 1.5, falas.volatilidade_macro(f["dir"], abs(row["z30"]), row["chg30"]))
                continue
            self._emite([f["key"]], f["kind"], "risco", "noticias", "media", f["title"], f["text"],
                        falas.macro(row["id"], row["name"], row["chg30"] > 0, row.get("gold_effect", 0)), None, f["price"], None, f["dir"],
                        None, 600, fundamentos=["%s× o normal em 30 minutos" % ("%.1f" % abs(row["z30"])).replace(".", ",")])
        return self.seq - antes

    def check_events(self, events):
        """Indicadores divulgados no mesmo horario saem em um aviso so."""
        antes, juntos = self.seq, {}
        for f in self._coleta(super().check_events, events):
            juntos.setdefault(f["fact"]["time"], []).append(f)
        for quando, fatos in sorted(juntos.items()):
            falta = quando - self.clock()
            nomes = [f["fact"]["title"] for f in fatos]
            titulo = fatos[0]["title"] + (" e mais %d" % (len(fatos) - 1) if len(fatos) > 1 else "")
            self._emite([f["key"] for f in fatos], "event", "risco", "noticias", "alta", titulo,
                        fatos[0]["text"] if len(fatos) == 1 else "%s. %s" % ("; ".join(nomes), fatos[0]["text"]),
                        falas.evento(nomes, round(falta / 60.0)), None, None, None, 0, titulo, max(60, falta - 30),
                        fundamentos=["%s às %s" % (n, clock_local(quando)) for n in nomes])
        return self.seq - antes

    def _avulso(self, f):
        """Fato fora de uma leitura: a conexao com o terminal (as noticias tem caminho proprio)."""
        if f["kind"] != "connection":
            self._emite([f["key"]], f["kind"], "atencao", "noticias", {"alta": "alta", "media": "media"}.get(f["severity"], "baixa"),
                        f["title"], f["text"], "", f["tf"], f["price"], f["link"], f["dir"])
            return
        fase = f["key"][1]
        confirmado = any(c["fase"] == "confirmado" for c in self.cenarios.values())
        prio = {"alta": "critica" if confirmado else "alta", "media": "media"}.get(f["severity"], "baixa")
        if fase in ("inicio", "ausente"):
            prio, fala = "baixa", ""                       # o programa acabou de abrir: a tela ja mostra
        else:
            fala = falas.conexao({"volta": "voltou"}.get(fase, fase))
        self._emite([f["key"]], f["kind"], "risco" if f["severity"] == "alta" else "info", "sistema", prio, f["title"], f["text"], fala, None,
                    None, None, 0, f["title"], 180, severidade=f["severity"])

    # ---------------------------------------------------------------- historico permanente e resultado medido

    def abre_arquivo(self, pasta):
        """Liga o historico permanente dos alertas (o mesmo armazenamento com cadeia de integridade das marcacoes)."""
        self.arquivo = historico.Journal(pasta)

    def _registro(self, x, familia, fonte):
        """Dados que o avaliador do historico precisa para medir depois o que o preco fez (historico.evaluate)."""
        q = x["quote"]
        if not q.get("bid") or self.arquivo is None:
            return None
        base = (x["an"], x["tf"], x["now"], {"bid": q["bid"], "ask": q.get("ask"), "symbol": self.ativo}, x["view"], x["closed"], x["sc"])
        if familia == "armadilha":
            rec = historico.trap_record(fonte, *base)
        elif familia == "cenario":
            rec = historico.scenario_record(fonte, *base)
        else:
            rec = historico.structure_record(fonte, *base)
        return {k: rec[k] for k in ("kind", "tf", "bar_time", "price", "direction", "confirm", "invalidation", "target", "atr", "horizon_min",
                                    "entry_ref") if k in rec}

    def _arquiva(self, row, registro):
        """Grava o aviso para sempre (os de prioridade baixa ficam so na lista recente)."""
        if self.arquivo is None or row["prioridade"] == "baixa":
            return
        fixo = {k: v for k, v in row.items() if k not in ("voz", "juntos", "severity", "marca", "fala_curta", "validade")}
        rec = dict(registro or {"kind": None, "tf": row["tf"]}, key="alerta|%s|%d" % (row["id"], row["time"]), alerta=fixo,
                   identified_at=round(self.clock(), 3), identified_text=historico.local_text(row["time"]),
                   criteria=historico.CRITERIA_VERSION)
        if not rec.get("price"):
            q = self.cotacao() or {}
            rec["price"] = {"bid": q["bid"], "ask": q.get("ask")} if q.get("bid") else None
        try:
            self.arquivo.add(rec)
        except OSError as e:
            if self.erros:
                self.erros("histórico de alertas", e)

    @staticmethod
    def _mede(rec, m1, now):
        """Aviso sem criterio de acerto (noticia, volatilidade, encerramento): so mede quanto o preco andou depois."""
        out = {"id": rec["id"], "status": None, "decided": False, "final": False, "evaluated_at": int(now),
               "criteria": historico.CRITERIA_VERSION, "windows": {}, "reason": "Medindo o que o preço faz na hora seguinte."}
        t0, p0 = rec["identified_at"], (rec.get("price") or {}).get("bid")
        if not p0:
            return dict(out, final=True, reason="Sem cotação da corretora no momento do aviso: nada a medir.")
        post = [b for b in m1 if b[0] >= t0][:60]
        if not m1 or m1[0][0] > t0 + 60:
            return dict(out, final=True, reason="As barras do MetaTrader 5 disponíveis não cobrem este aviso.")
        for w in (5, 15, 30, 60):
            if len(post) >= w:
                seg = post[:w]
                out["windows"][str(w)] = {"move": round(seg[-1][4] - p0, 2), "up": round(max(b[2] for b in seg) - p0, 2),
                                          "down": round(min(b[3] for b in seg) - p0, 2)}
        if len(post) >= 60:
            w = out["windows"]["60"]
            out.update(final=True, reason="Em 60 minutos o preço variou %+.2f (máxima %+.2f, mínima %+.2f)." % (w["move"], w["up"], w["down"]))
        elif now - t0 > 4 * 86400:
            out.update(final=True, reason="Faltam barras do MetaTrader 5 para completar a medição.")
        return out

    def avalia(self, now, m1, m5, barras_tf, events=()):
        """Mede com os precos do MetaTrader 5 o que aconteceu depois de cada aviso. -> quantos mudaram de situacao."""
        n = 0
        for rec in self.arquivo.open_records() if self.arquivo else ():
            if rec.get("kind") and rec.get("price"):
                bars, passo = historico.evaluation_bars(rec, m1, m5)
                out = historico.evaluate(rec, bars, barras_tf(rec["tf"]) if rec["kind"] == "armadilha" else None, now, events, passo)
            else:
                out = self._mede(rec, m1, now)
            n += bool(self.arquivo.set_outcome(out))
        return n

    def resultados(self):
        """Por tipo de aviso: quantos ja tem resultado medido e quantos deram certo. Contagem, nunca promessa."""
        linhas = {}
        for rec, out in self.arquivo.rows() if self.arquivo else ():
            if not rec.get("kind") or not out or not historico.is_decided(out):
                continue
            t = linhas.setdefault(rec["alerta"]["tipo"], {"n": 0, "acertos": 0, "parciais": 0, "erros": 0, "outros": 0})
            t["n"] += 1
            t[{historico.ACERTO: "acertos", historico.PARCIAL: "parciais", historico.ERRO: "erros"}.get(out["status"], "outros")] += 1
        for t in linhas.values():
            medidos = t["acertos"] + t["parciais"] + t["erros"]
            t["medidos"] = medidos
            t["faixa"] = [round(100 * v) for v in historico.wilson(t["acertos"], medidos)] if medidos >= MIN_AMOSTRA else None
        return linhas

    # ---------------------------------------------------------------- consultas

    def andamento(self):
        """Cenarios vivos que o operador ja conhece, do mais avancado para o menos."""
        with self.lock:
            vivos = [dict(c) for c in self.cenarios.values() if c["fase"] in ATIVAS and c["avisado"]]
        vivos.sort(key=lambda c: (-PESO[c["fase"]], -c["mudou"]))
        return [{"id": c["id"], "tf": c["tf"], "dir": c["dir"], "estado": ESTADO[c["fase"]], "fase": c["fase"], "desde": c["criado"],
                 "mudou": c["mudou"], "confirma": c.get("confirma"), "invalida": c.get("invalida"), "alvo": c.get("alvo"),
                 "causa": c["causa"], "eventos": c.get("eventos") or []} for c in vivos]

    def historia(self, cid):
        """As etapas de um cenario: formacao, desenvolvimento, confirmacao, invalidacao e encerramento."""
        with self.lock:
            c = self.cenarios.get(cid)
            return None if not c else dict(c, estado=ESTADO.get(c["fase"]), linhas=[a for a in self.alerts if a.get("cenario") == cid])


__all__ = ["Nucleo", "TIPOS", "CLASSES", "PRIORIDADES", "REGRAS", "converge", "word"]
