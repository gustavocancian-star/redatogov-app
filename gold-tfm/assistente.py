"""CANCIAN Voice Assistant: decide o que merece ser comunicado, quando e por qual interface.

O nucleo (nucleo.py) entrega eventos unicos, ja classificados. Aqui cada evento passa por uma decisao so:

    registrar     prioridade baixa, tipo desligado, assistente pausado ou Modo Silencioso: fica no historico e na tela
    som           sinal discreto, sem fala
    voz           sinal e fala

e entra em uma fila com regras fixas:
    - uma mensagem por vez; so uma prioridade critica corta outra, e nunca outra critica
    - intervalo minimo entre mensagens (as criticas nao esperam)
    - a mensagem mais nova de um cenario substitui a anterior que ainda nao foi dita
    - o que passou da validade, ou depende de precos que pararam de chegar, nao e dito
    - UMA interface toca cada mensagem: o programa, o Chrome, outro aparelho ou o MetaTrader 5. As outras so mostram.

O Modo Silencioso e a pausa so calam o som. A analise, o registro e a tela continuam iguais. Nada aqui envia ordens.
"""
import copy
import json
import os
import queue
import threading
import time
import uuid

import falas
from nucleo import CLASSES, PRIORIDADES, TIPOS

INTERFACES = ("programa", "chrome", "aparelho", "mt5")
NOME_INTERFACE = {"programa": "Programa no computador", "chrome": "Chrome neste computador", "aparelho": "Outro aparelho",
                  "mt5": "MetaTrader 5"}
ORDEM = {                         # quem fala, na ordem de tentativa. Outro aparelho so quando escolhido
    "auto": ("programa", "chrome", "mt5"), "programa": ("programa", "chrome", "mt5"),
    "chrome": ("chrome", "programa", "mt5"), "mt5": ("mt5", "programa", "chrome"), "aparelho": ("aparelho", "programa", "chrome", "mt5"),
}
PADRAO = {
    "ativo": True, "sons": True, "voz": True, "volume": 70, "velocidade": 1.0, "voz_nome": "faber", "detalhe": "completa",
    "intervalo": 60, "silencio_ate": 0, "quem_fala": "auto", "aparelho": None,
    "eventos": {"formacao": "som", "oportunidade": "voz", "confirmacao": "voz", "invalidacao": "voz", "estrutura": "voz",
                "volatilidade": "voz", "noticias": "voz", "sistema": "voz"},
    "periodos": {"5m": True, "15m": True, "1h": True},
    "interfaces": {i: {"sons": True, "voz": True, "avisos": True} for i in INTERFACES},
}
MODOS = ("voz", "som", "registro")
SINAL = {"atencao": "atencao", "oportunidade": "oportunidade", "confirmacao": "confirmacao", "risco": "risco", "info": "info"}
AGRUPA = 1.5                      # segundos: o que chega junto e decidido junto
FIRMEZA = 12.0                    # segundos que uma queda de conexao precisa durar para ser falada
ESPERA_NAVEGADOR = 4.0            # segundos para a pagina assumir a mensagem; depois disso outra interface fala
ESPERA_MT5 = 8.0                  # o indicador le o arquivo a cada segundo e responde assim que toca
VIVO = 45.0                       # segundos sem sinal: o aparelho saiu
MESMO_LADO = 900                  # segundos: a mesma noticia, do mesmo lado, em outro periodo, nao e dita de novo
MESMA_FRASE = 3600                # segundos
GUARDA_AUDIO = 6                  # mensagens com audio mantidas na memoria (repetir a ultima, tocar em outro aparelho)


def valida(cfg, mudancas):
    """Aplica so o que e reconhecido e esta dentro dos limites. -> nova configuracao."""
    novo = copy.deepcopy(cfg)
    if not isinstance(mudancas, dict):
        return novo
    for k in ("ativo", "sons", "voz"):
        if isinstance(mudancas.get(k), bool):
            novo[k] = mudancas[k]
    for k, lo, hi, tipo in (("volume", 0, 100, int), ("velocidade", 0.7, 1.5, float), ("intervalo", 10, 1800, int)):
        v = mudancas.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v:
            novo[k] = tipo(min(hi, max(lo, v)))
    if mudancas.get("detalhe") in ("completa", "curta"):
        novo["detalhe"] = mudancas["detalhe"]
    if isinstance(mudancas.get("voz_nome"), str) and len(mudancas["voz_nome"]) <= 120:
        novo["voz_nome"] = mudancas["voz_nome"]
    if mudancas.get("quem_fala") in ORDEM:
        novo["quem_fala"] = mudancas["quem_fala"]
    if isinstance(mudancas.get("aparelho"), str) and len(mudancas["aparelho"]) <= 60:
        novo["aparelho"] = mudancas["aparelho"]
    v = mudancas.get("silencio_ate")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        novo["silencio_ate"] = int(v)
    ev = mudancas.get("eventos")
    if isinstance(ev, dict):
        novo["eventos"].update({k: x for k, x in ev.items() if k in CLASSES and x in MODOS})
    pe = mudancas.get("periodos")
    if isinstance(pe, dict):
        novo["periodos"].update({k: x for k, x in pe.items() if k in PADRAO["periodos"] and isinstance(x, bool)})
    it = mudancas.get("interfaces")
    if isinstance(it, dict):
        for nome, x in it.items():
            if nome in INTERFACES and isinstance(x, dict):
                novo["interfaces"][nome].update({k: b for k, b in x.items() if k in ("sons", "voz", "avisos") and isinstance(b, bool)})
    return novo


class Assistente:
    """audio: voz.Voz; alto: voz.AltoFalante (programa); mt5: objeto com disponivel(), toca(), para() e confirmou()."""

    def __init__(self, nucleo, audio, alto=None, mt5=None, clock=time.time, usavel=None, vigia=None, erro=None):
        self.nucleo, self.audio, self.alto, self.mt5, self.clock = nucleo, audio, alto, mt5, clock
        self.usavel = usavel or (lambda: True)             # os precos da corretora estao chegando?
        self.vigia = vigia or (lambda: None)               # o que a analise esta fazendo agora (medido, nao presumido)
        self.erro = erro or (lambda onde, e: None)
        self.trava = threading.RLock()
        self.cfg = copy.deepcopy(PADRAO)
        self.path = self.registro = None
        self.fila, self.atual, self.fim_ultima, self.ultima = [], None, 0.0, None
        self.queda_dita = False                            # a voz avisou que a conexao caiu (e deve avisar que voltou)
        self.recentes = {}                                 # (classe, direcao) -> ultima mensagem dita sobre isso
        self.frases = {}                                   # frase -> quando foi dita (a mesma frase nao volta em menos de uma hora)
        self.aparelhos, self.assinantes, self.audios = {}, {}, {}
        self.avisos = []                                   # funcoes que mostram um aviso visual no computador (programa.py)
        self.contagem = {"dia": None, "eventos": 0, "comunicados": 0}
        self._ultimo_estado, self._conferido = None, 0.0
        self.vida, self.ordem = uuid.uuid4().hex[:8], 0    # cada estado sai numerado: as respostas podem chegar as paginas fora de ordem
        nucleo.ouvintes.append(self.recebe)

    # ---------------------------------------------------------------- configuracao

    def abre(self, path, registro=None):
        """Carrega as preferencias do usuario (assistente.json) e liga o registro das comunicacoes."""
        self.path, self.registro = path, registro
        try:
            with open(path, encoding="utf-8") as f:
                self.cfg = valida(PADRAO, json.load(f))
        except (OSError, ValueError):
            pass

    def _salva(self):
        if not self.path:
            return
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except OSError as e:
            self.erro("preferências do assistente", e)

    def configura(self, mudancas):
        with self.trava:
            antes, self.cfg = self.cfg, valida(self.cfg, mudancas)
            if self.cfg != antes:
                self._salva()
            calou = (antes["ativo"] and not self.cfg["ativo"]) or (self.cfg["silencio_ate"] and self.silenciado() and not antes["silencio_ate"])
            if calou:
                self._cala("Modo Silencioso" if self.silenciado() else "assistente pausado")
        self.publica_estado()
        return self.cfg

    def silencia(self, minutos):
        """Modo Silencioso: minutos > 0 por um tempo, None ate o usuario desligar, 0 desliga. A analise nao para."""
        ate = 0 if minutos == 0 else (-1 if minutos is None else int(self.clock() + 60 * float(minutos)))
        return self.configura({"silencio_ate": ate})

    def silenciado(self):
        ate = self.cfg["silencio_ate"]
        return ate == -1 or ate > self.clock()

    def _cala(self, motivo):
        """Corta o que esta tocando e esvazia a fila (os avisos continuam registrados)."""
        for m in self.fila:
            self._anota(m, "registro", motivo)
        self.fila = []
        if self.atual:
            self._para_atual(motivo)

    # ---------------------------------------------------------------- decisao

    def decide(self, row):
        """-> ("voz" | "som" | "registro", motivo)."""
        c = self.cfg
        if PRIORIDADES[row["prioridade"]] < PRIORIDADES["media"]:
            return "registro", "prioridade baixa: não interrompe"
        if not c["ativo"]:
            return "registro", "assistente pausado"
        if self.silenciado():
            return "registro", "Modo Silencioso"
        modo = c["eventos"].get(row["classe"], "voz")
        if modo == "registro":
            return "registro", "tipo de aviso desligado"
        if row.get("tf") and not c["periodos"].get(row["tf"], True):
            return "registro", "período desligado"
        if row["classe"] == "invalidacao" and row["prioridade"] != "critica" and not self._cenario(row).get("falado"):
            return "registro", "o cenário não tinha sido comunicado"
        if row.get("fonte") == "yahoo":
            return "registro", "preço de referência com atraso: só os preços da corretora são falados"
        if row["classe"] == "sistema" and row["tipo"] == "info" and not self.queda_dita:
            return "registro", "a queda da conexão não chegou a ser comunicada"
        r = self.recentes.get((row["classe"], row["dir"]))
        if row["classe"] in ("formacao", "oportunidade", "invalidacao") and row["prioridade"] != "critica" and r and \
                r["tf"] != row["tf"] and self.clock() - r["hora"] < MESMO_LADO:
            return "registro", "o mesmo movimento já foi comunicado em outro período"
        if modo == "voz" and c["voz"] and row.get("fala"):
            if row["prioridade"] != "critica" and self.clock() - self.frases.get(self._fala(row), 0) < MESMA_FRASE:
                return "registro", "a mesma frase foi dita há menos de uma hora"
            return "voz", None
        return ("som", None) if c["sons"] else ("registro", "sons e voz desligados")

    def _fala(self, row):
        return row["fala"] if self.cfg["detalhe"] == "completa" else row.get("fala_curta") or row["fala"]

    def _cenario(self, row):
        return self.nucleo.cenarios.get(row.get("cenario")) or {}

    def recebe(self, row):
        """Um evento novo do nucleo. So decide e poe na fila: quem prepara o audio e o passo()."""
        with self.trava:
            now = self.clock()
            dia = time.strftime("%Y-%m-%d", time.localtime(now))
            if self.contagem["dia"] != dia:
                self.contagem = {"dia": dia, "eventos": 0, "comunicados": 0}
            self.contagem["eventos"] += 1
            grupo = "sistema" if row["classe"] == "sistema" else self._cenario(row).get("grupo")
            for m in [m for m in self.fila if grupo and m["grupo"] == grupo]:
                self.fila.remove(m)
                self._anota(m, "substituido", "chegou uma atualização do mesmo cenário")
            modo, motivo = self.decide(row)
            msg = self._mensagem(row, modo == "voz", grupo)
            if modo == "registro":
                self._anota(msg, "registro", motivo)
            else:
                self._anota(msg, "fila", None)
                self.fila.append(msg)
        self.publica("evento", {"seq": row["seq"]})
        if PRIORIDADES[row["prioridade"]] >= PRIORIDADES["media"]:
            self._avisa(row)

    def _mensagem(self, row, voz, grupo=None):
        return {"id": uuid.uuid4().hex[:12], "seq": row["seq"], "evento": row["id"], "tipo": row["tipo"], "classe": row["classe"],
                "prioridade": PRIORIDADES[row["prioridade"]], "titulo": row["title"], "resumo": row["resumo"],
                "fala": self._fala(row),
                "voz": voz, "sinal": "critico" if row["prioridade"] == "critica" else SINAL[row["tipo"]], "chegou": self.clock(),
                "validade": row["validade"], "grupo": grupo, "cenario": row.get("cenario"), "fase": self._cenario(row).get("fase"),
                "dir": row["dir"], "tf": row.get("tf"),
                "nivel": (row.get("invalida") or {}).get("nivel"), "kind": row["kind"], "excluidas": [], "pedido": False}

    def _avisa(self, row):
        """Aviso visual no computador: um lugar so mostra (o painel, se estiver na tela; senao o programa; sem ele, o navegador)."""
        if self.silenciado() or not self.cfg["ativo"] or not self.cfg["interfaces"]["programa"]["avisos"]:
            return
        now = self.clock()
        if any(x["visivel"] and x.get("tipo") == "chrome" and now - x.get("visto", 0) < VIVO for x in self.aparelhos.values()):
            return
        for f in list(self.avisos):
            try:
                f(row)
            except Exception as e:  # noqa: BLE001 - um aviso que falha nao para o assistente
                self.erro("aviso do Windows", e)

    # ---------------------------------------------------------------- fila

    def passo(self):
        """Um passo do assistente: encerra o que terminou, limpa a fila, prepara e entrega a proxima mensagem."""
        with self.trava:
            now = self.clock()
            self._acompanha(now)
            self._arruma(now)
            msg = self._proxima(now)
        if msg is None:
            self.audio.neural.descansa()
            self._estado_mudou()
            return None
        if "audio" not in msg:
            c = self.cfg
            try:
                msg["audio"] = self.audio.monta(msg["sinal"] if c["sons"] or not msg["voz"] else None, msg["fala"] if msg["voz"] else None,
                                                c["voz_nome"], c["velocidade"], c["volume"])
            except Exception as e:  # noqa: BLE001 - sem audio, a mensagem continua na tela e no historico
                self.erro("áudio do assistente", e)
                msg["audio"] = None
        with self.trava:
            now = self.clock()
            if msg not in self.fila or (self.atual and not self._corta(msg)):
                return None                                # foi substituida ou silenciada enquanto o audio era preparado
            self.fila.remove(msg)
            return self._entrega(msg, now)

    def _arruma(self, now):
        for m in list(self.fila):
            motivo = None
            if now > m["validade"]:
                motivo = ("expirou", "passou da validade antes da vez")
            elif m["tf"] and not self.usavel():
                motivo = ("cancelado", "os preços da corretora pararam de chegar")
            if motivo and not m["pedido"]:
                self.fila.remove(m)
                self._anota(m, *motivo)

    def _corta(self, msg):
        return msg["prioridade"] == 3 and self.atual["msg"]["prioridade"] < 3

    def _proxima(self, now):
        if not self.fila:
            return None
        ordem = sorted(self.fila, key=lambda m: (m["pedido"], m["prioridade"], m["seq"]))
        if self.atual and ordem[-1]["pedido"]:
            ordem.pop()                                    # o pedido espera a fala terminar, mas nao segura um aviso critico
        if not ordem:
            return None
        topo = ordem[-1]
        if topo["pedido"]:
            return topo
        if topo["classe"] == "sistema" and now - topo["chegou"] < FIRMEZA:
            return None                                    # uma queda de poucos segundos nao vira aviso
        if now - max(m["chegou"] for m in self.fila) < AGRUPA and now - min(m["chegou"] for m in self.fila) < 2 * AGRUPA:
            return None
        if self.atual:
            return self._une(topo) if self._corta(topo) else None
        if topo["prioridade"] < 3 and now - self.fim_ultima < self.cfg["intervalo"]:
            return None
        return self._une(topo)

    def _une(self, topo):
        """O mesmo fechamento pode mexer com o cenario em varios periodos ao mesmo tempo: sai uma mensagem so, a do maior."""
        if topo.get("unida") or topo["classe"] not in ("oportunidade", "confirmacao", "invalidacao", "estrutura"):
            return topo
        ordem = {"5m": 0, "15m": 1, "1h": 2}
        # so o que diz a mesma coisa: "possivel oportunidade" em um periodo e "faltam criterios" em outro sao duas mensagens
        iguais = [m for m in self.fila if all(m[k] == topo[k] for k in ("kind", "classe", "tipo", "fase", "dir")) and not m["pedido"]]
        topo = max(iguais, key=lambda m: (m["prioridade"], ordem.get(m["tf"], 9)))
        topo["unida"] = True
        outros = [m for m in iguais if m is not topo]
        for m in outros:
            self.fila.remove(m)
            self._anota(m, "junto", "dito na mesma mensagem que %s" % topo["evento"])
        tfs = sorted({m["tf"] for m in outros if m["tf"]} - {topo["tf"]}, key=lambda t: ordem.get(t, 9))
        if tfs:
            topo["fala"] = falas.invalidado(topo["tf"], -topo["dir"], None, periodos=tfs + [topo["tf"]]) if topo["kind"] == "trap_invalid" \
                else falas.tambem(topo["fala"], tfs)
            topo.pop("audio", None)
        return topo

    # ---------------------------------------------------------------- saidas

    def _aparelhos(self, tipo, now, so=None):
        """Paginas abertas que conseguem tocar agora, da mais recente para a mais antiga. so: aquele aparelho e nenhum outro."""
        so = so or (self.cfg["aparelho"] if tipo == "aparelho" else None)          # escolhido um celular, so ele: se sair, volta o computador
        vivos = [a for a in self.aparelhos.values() if a["tipo"] == tipo and a["audio"] == "pronto" and now - a["visto"] < VIVO
                 and a["id"] in self.assinantes and so in (None, a["id"])]
        return sorted(vivos, key=lambda a: (a["visivel"], a["visto"]), reverse=True)

    def _disponivel(self, nome, now, so=None):
        if nome == "programa":
            return self.alto is not None and self.alto.disponivel()
        if nome == "mt5":
            return self.mt5 is not None and self.mt5.disponivel(now)
        return bool(self._aparelhos(nome, now, so))

    def _escolhe(self, msg, now):
        """-> (interface, com voz?) ou None. Primeiro quem pode falar; se ninguem puder, quem pode ao menos tocar o sinal."""
        ordem = [s for s in ORDEM[self.cfg["quem_fala"]] if s not in msg["excluidas"] and self._disponivel(s, now)]
        prefere = self.cfg["interfaces"]
        if msg.get("so") in INTERFACES:
            livre = msg["so"] not in msg["excluidas"] and self._disponivel(msg["so"], now, msg.get("aparelho"))
            return (msg["so"], msg["voz"]) if livre else None
        if msg["voz"]:
            for s in ordem:
                if prefere[s]["voz"]:
                    return s, True
        for s in ordem:
            if prefere[s]["sons"] and self.cfg["sons"]:
                return s, False
        return None

    def _entrega(self, msg, now):
        escolha = self._escolhe(msg, now)
        audio = msg.get("audio")
        if escolha is None or audio is None:
            self._anota(msg, "sem_saida", "nenhuma interface disponível para tocar" if audio else "o áudio não pôde ser gerado")
            return None
        saida, com_voz = escolha
        if self.atual:
            self._para_atual("interrompida por um aviso crítico")
        if msg["voz"] and not com_voz:                     # so o sinal, nesta interface
            audio = self.audio.monta(msg["sinal"], None, volume=self.cfg["volume"])
        alvo = self._aparelhos(saida, now, msg.get("aparelho"))[0] if saida in ("chrome", "aparelho") else None
        so_chrome = com_voz and not audio["falou"]         # sem voz neural nem do Windows: a do navegador
        if so_chrome and alvo and not alvo["fala"]:        # este navegador nao tem voz em portugues: sai so o sinal, e o registro diz isso
            com_voz = so_chrome = False
        segundos = audio["segundos"] + (len(msg["fala"].split()) / 2.3 if so_chrome and saida in ("chrome", "aparelho") else 0.0)
        if saida == "programa":
            if not self.alto.toca(audio["wav"]):
                msg["excluidas"].append("programa")
                self.fila.append(msg)
                return None
            self._comeca(msg, saida, None, now, segundos, com_voz and audio["falou"])
        elif saida == "mt5":
            if not self.mt5.toca(msg, audio, now):
                msg["excluidas"].append("mt5")
                self.fila.append(msg)
                return None
            self._comeca(msg, saida, None, now, segundos + 1.0, com_voz and audio["falou"], espera=now + ESPERA_MT5)
        else:
            self._guarda_audio(msg, audio)
            self._comeca(msg, saida, alvo["id"], now, segundos, com_voz, espera=now + ESPERA_NAVEGADOR)
            self.publica("falar", {"msg": msg["id"], "seq": msg["seq"], "audio": "/api/assistente/audio?msg=" + msg["id"],
                                   "falar_texto": msg["fala"] if so_chrome else None, "volume": self.cfg["volume"],
                                   "velocidade": self.cfg["velocidade"], "titulo": msg["titulo"]}, so=alvo["id"])
        return self.atual

    def _guarda_audio(self, msg, audio):
        self.audios[msg["id"]] = audio
        for velho in list(self.audios)[:-GUARDA_AUDIO]:
            del self.audios[velho]

    def _comeca(self, msg, saida, aparelho, now, segundos, com_voz, espera=None):
        self.atual = {"msg": msg, "saida": saida, "aparelho": aparelho, "inicio": now, "fim": now + segundos, "segundos": segundos,
                      "voz": com_voz, "espera": espera}
        if espera is None:
            self._confirmada(now)

    def _confirmada(self, now):
        """A interface comecou mesmo a tocar: so agora a mensagem conta como dita."""
        a = self.atual
        a["espera"], a["inicio"], a["fim"] = None, now, now + a["segundos"]
        msg, onde = a["msg"], a["saida"]
        nome = (self.aparelhos.get(a["aparelho"]) or {}).get("nome") if a["aparelho"] else None
        self.ultima = {"hora": int(now), "titulo": msg["titulo"], "texto": msg["fala"] if a["voz"] else None, "tipo": msg["tipo"],
                       "prioridade": msg["prioridade"], "saida": onde, "aparelho": nome, "seq": msg["seq"], "voz": a["voz"], "msg": msg["id"]}
        if not msg["pedido"]:
            self.contagem["comunicados"] += 1
            self.recentes[(msg["classe"], msg["dir"])] = {"tf": msg["tf"], "hora": now}
            self.frases = {t: h for t, h in self.frases.items() if now - h < MESMA_FRASE}
            if a["voz"]:
                self.frases[msg["fala"]] = now
            if msg["classe"] == "sistema":
                self.queda_dita = msg["tipo"] == "risco"
        with self.nucleo.lock:
            c = self.nucleo.cenarios.get(msg["cenario"])
            if c:
                c["falado"] = int(now)
        self._anota(msg, "falado" if a["voz"] else "som", None, onde, nome)

    def _acompanha(self, now):
        """A mensagem em andamento terminou? A interface escolhida assumiu mesmo?"""
        a = self.atual
        if not a:
            return
        if a["saida"] == "mt5" and a["espera"] is not None and self.mt5.confirmou(a["msg"]):
            self._confirmada(a["inicio"])
        if a["espera"] is not None and now > a["espera"]:
            msg, self.atual = a["msg"], None               # ninguem assumiu: tenta a proxima interface
            if a["saida"] == "mt5":
                self.mt5.para()
            msg["excluidas"].append(a["saida"])
            self.fila.append(msg)
        elif a["espera"] is None and now >= a["fim"]:
            self._termina(now)

    def _termina(self, now):
        self.atual, self.fim_ultima = None, now

    def _para_atual(self, motivo):
        a, self.atual = self.atual, None
        self.fim_ultima = self.clock()
        if a["saida"] == "programa":
            self.alto.para()
        elif a["saida"] == "mt5":
            self.mt5.para()
        else:
            self.publica("parar", {"msg": a["msg"]["id"]}, so=a["aparelho"])
        self._anota(a["msg"], "interrompido", motivo, a["saida"])

    # ---------------------------------------------------------------- pedidos do usuario

    def _pede(self, texto, sinal, titulo, voz=True, so=None, aparelho=None, tipo="info"):
        """Uma fala pedida por um botao: nao espera intervalo nem Modo Silencioso, mas tambem nunca fala por cima de outra."""
        now = self.clock()
        msg = {"id": uuid.uuid4().hex[:12], "seq": 0, "evento": None, "tipo": tipo, "classe": None, "prioridade": 2, "titulo": titulo,
               "resumo": titulo, "fala": texto, "voz": voz, "sinal": sinal, "chegou": now, "validade": now + 60, "grupo": None, "cenario": None, "fase": None,
               "dir": 0, "tf": None, "nivel": None, "kind": "pedido", "excluidas": [], "pedido": True, "so": so, "aparelho": aparelho}
        with self.trava:
            if self.atual and self.atual["msg"]["pedido"]:
                self._para_atual("novo pedido")
            self.fila = [m for m in self.fila if not m["pedido"]] + [msg]
        return msg["id"]

    def testa(self, tipo="oportunidade", voz=True, so=None, aparelho=None):
        sinal = tipo if tipo in ("atencao", "oportunidade", "confirmacao", "risco", "critico", "info") else "info"
        return self._pede(falas.TESTE if voz else "", sinal, "Teste de som%s" % (" e voz" if voz else ""), voz, so, aparelho)

    def situacao(self, sc, tf, usavel, aparelho=None):
        """Botao "Ouvir a situacao agora"."""
        return self._pede(falas.situacao(sc, tf, usavel), "info", "Situação do ouro agora", so="aparelho" if aparelho else None, aparelho=aparelho)

    def repete(self):
        with self.trava:
            u = self.ultima
        return self._pede(u["texto"], SINAL.get(u["tipo"], "info"), u["titulo"], tipo=u["tipo"]) if u and u["texto"] else None

    # ---------------------------------------------------------------- navegadores

    def aparelho(self, dados, local):
        """Uma pagina se apresenta, assume, termina ou devolve uma mensagem. -> resposta para ela."""
        ident = str(dados.get("id") or "")[:60]
        if not ident:
            return {"ok": False}
        with self.trava:
            now = self.clock()
            a = self.aparelhos.setdefault(ident, {"id": ident, "audio": "bloqueado", "visivel": False, "fala": False})
            a.update(visto=now, tipo="chrome" if local else "aparelho", nome=str(dados.get("nome") or a.get("nome") or "Navegador")[:60])
            if dados.get("audio") in ("pronto", "bloqueado", "sem_suporte"):
                a["audio"] = dados["audio"]
            a.update({k: dados[k] for k in ("visivel", "fala") if isinstance(dados.get(k), bool)})
            for velho in [k for k, x in self.aparelhos.items() if now - x["visto"] > 86400]:
                del self.aparelhos[velho]
            acao, t = dados.get("acao"), self.atual
            meu = t is not None and t["aparelho"] == ident and t["msg"]["id"] == dados.get("msg")
            if acao == "tocar":                            # so quem recebeu a mensagem, uma vez, dentro do prazo
                if not meu or t["espera"] is None or now > t["espera"]:
                    return {"ok": False}
                self._confirmada(now)
            elif acao == "fim" and meu:
                self._termina(now)
            elif acao == "falhou" and meu:
                msg, self.atual = t["msg"], None
                a["audio"] = "bloqueado"
                msg["excluidas"].append(t["saida"])
                self.fila.append(msg)
        return {"ok": True, "tipo": a["tipo"]}

    def assina(self, ident):
        """Canal de avisos de uma pagina (SSE). -> fila de (evento, dados)."""
        q = queue.Queue(maxsize=200)
        with self.trava:
            self.assinantes[ident] = q
        q.put(("estado", self.estado()))
        return q

    def vivo(self, ident):
        """O canal com a pagina continua aberto."""
        with self.trava:
            if ident in self.aparelhos:
                self.aparelhos[ident]["visto"] = self.clock()

    def cancela(self, ident, q):
        with self.trava:
            if self.assinantes.get(ident) is q:
                del self.assinantes[ident]

    def publica(self, evento, dados, so=None):
        with self.trava:
            alvos = [q for k, q in self.assinantes.items() if so is None or k == so]
        for q in alvos:
            try:
                q.put_nowait((evento, dados))
            except queue.Full:
                pass

    def publica_estado(self):
        e = self.estado()
        self._ultimo_estado = self._resumo(e)
        self.publica("estado", e)

    @staticmethod
    def _resumo(e):
        return json.dumps([e["estado"], e["falando"], e["ultima"], e["fila"], e["silencio_ate"], (e["analise"] or {}).get("estado"),
                           [(s["id"], s["disponivel"]) for s in e["saidas"]]], default=str)

    def _estado_mudou(self):
        """Avisa as paginas quando algo mudou. No maximo uma conferencia por segundo: a rotina passa aqui 4 vezes por segundo."""
        if abs(self.clock() - self._conferido) < 1.0 or not self.assinantes:
            return
        self._conferido = self.clock()
        e = self.estado()
        if self._resumo(e) != self._ultimo_estado:
            self._ultimo_estado = self._resumo(e)
            self.publica("estado", e)

    # ---------------------------------------------------------------- registro e estado

    def _anota(self, msg, estado, motivo, saida=None, aparelho=None):
        """Escreve no proprio alerta o que foi feito com ele e, se foi comunicado, no registro permanente."""
        now = int(self.clock())
        if msg["seq"]:
            self.nucleo.anota(msg["seq"], {"estado": estado, "motivo": motivo, "saida": saida, "aparelho": aparelho, "hora": now})
        if self.registro and estado not in ("fila", "registro"):
            linha = {"hora": now, "evento": msg["evento"], "titulo": msg["titulo"], "tipo": msg["tipo"], "prioridade": msg["prioridade"],
                     "estado": estado, "saida": saida, "aparelho": aparelho, "motivo": motivo, "texto": msg["fala"] if estado == "falado" else None}
            try:
                os.makedirs(os.path.dirname(self.registro), exist_ok=True)
                with open(self.registro, "a", encoding="utf-8") as f:
                    f.write(json.dumps(linha, ensure_ascii=False) + "\n")
            except OSError as e:
                self.erro("registro das comunicações", e)

    def comunicacoes(self, limite=100):
        """As ultimas mensagens comunicadas, da mais nova para a mais antiga."""
        if not self.registro:
            return []
        try:
            with open(self.registro, "rb") as f:
                f.seek(0, os.SEEK_END)
                f.seek(max(0, f.tell() - 400000))
                linhas = f.read().decode("utf-8", "replace").splitlines()
        except OSError:
            return []
        out = []
        for x in reversed(linhas):
            try:
                out.append(json.loads(x))
            except ValueError:
                continue
            if len(out) >= limite:
                break
        return out

    def estado(self):
        """Tudo o que os paineis mostram. O estado vem do que foi medido, nao de o programa estar aberto."""
        with self.trava:
            now, c = self.clock(), self.cfg
            a = self.atual
            self.ordem += 1
            silencio = self.silenciado()
            saidas = [{"id": s, "nome": NOME_INTERFACE[s], "disponivel": self._disponivel(s, now), **c["interfaces"][s]} for s in INTERFACES]
            pode = [s for s in saidas if s["disponivel"] and (s["voz"] or s["sons"])]
            ordem = ORDEM[c["quem_fala"]]
            fala = next((s for s in ordem if any(x["id"] == s and x["voz"] for x in pode)), None)
            with self.nucleo.lock:
                ev = next((r for r in reversed(self.nucleo.alerts) if r.get("prioridade") and r["prioridade"] != "baixa"), None)
            return {
                "vida": self.vida, "ordem": self.ordem,
                "estado": "pausado" if not c["ativo"] or not (c["sons"] or c["voz"]) else ("silenciado" if silencio else "ativo"),
                "silencio_ate": c["silencio_ate"] if silencio else 0, "agora": int(now), "fila": len(self.fila),
                "falando": {"titulo": a["msg"]["titulo"], "saida": a["saida"], "voz": a["voz"], "seq": a["msg"]["seq"]} if a and a["espera"] is None
                else None,
                "ultima": self.ultima, "analise": self.vigia(),
                "ultimo_evento": {k: ev.get(k) for k in ("seq", "time", "title", "resumo", "tipo", "prioridade", "tf", "dir", "estado")} if ev else None,
                "cenarios": self.nucleo.andamento()[:4], "contagem": dict(self.contagem), "saidas": saidas, "fala_por": fala,
                "aparelhos": [{k: x.get(k) for k in ("id", "nome", "tipo", "audio", "visivel", "fala")} for x in self.aparelhos.values()
                              if now - x["visto"] < VIVO],
                "avisa_por": "programa" if self.avisos and c["interfaces"]["programa"]["avisos"] else "chrome",   # um aviso visual so neste computador
                "motor": self.audio.motor(c["voz_nome"]), "erro_voz": self.audio.ultimo_erro, "config": copy.deepcopy(c)}

    def opcoes(self):
        """O que a tela de configuracoes precisa para montar os controles."""
        return {"tipos": TIPOS, "classes": CLASSES, "prioridades": ["baixa", "média", "alta", "crítica"], "vozes": self.audio.lista(),
                "interfaces": NOME_INTERFACE, "modos": {"voz": "Som e voz", "som": "Só som", "registro": "Só registrar"}}

    # ---------------------------------------------------------------- rotina

    def roda(self, parar=None):
        while not (parar and parar.is_set()):
            try:
                self.passo()
            except Exception as e:  # noqa: BLE001 - o assistente nunca derruba o programa
                self.erro("assistente de voz", e)
                time.sleep(2)
            time.sleep(0.25)

    def liga(self):
        threading.Thread(target=self.audio.windows.confere, name="vozes-do-windows", daemon=True).start()
        threading.Thread(target=self.roda, name="assistente", daemon=True).start()
