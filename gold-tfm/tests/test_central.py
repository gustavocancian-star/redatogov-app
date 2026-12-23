"""Central de Alertas Inteligentes: os enderecos do servidor e a pagina usada num navegador de verdade.

Servidor: preferencias, Modo Silencioso, canal de avisos, quem toca cada mensagem, historico e planilha.
Navegador: o som so depois da autorizacao, cada mensagem tocada uma vez mesmo com duas abas, Modo Silencioso, avisos do sistema,
telas do computador, do tablet e do celular, e o programa fechado.

    python tests/test_central.py

A parte do navegador precisa do Node.js com o Playwright (sem eles ela e pulada).
"""
import csv
import http.client
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "fake_mt5"))

import app  # noqa: E402
import assistente  # noqa: E402
import nucleo  # noqa: E402
import test_pagina  # noqa: E402
import voz  # noqa: E402
from test_pagina import NODE, Pedido, Programa, pulado  # noqa: E402

CELULAR = {"X-Forwarded-For": "100.64.0.7"}               # assim chega o acesso pelo Tailscale


class VozDeTeste(voz.Voz):
    """A mixagem de verdade; no lugar da fala, um tom de duracao conhecida (0,04 s por letra)."""

    def motor(self, nome):
        return "faber"

    def narra(self, texto, voz=None, velocidade=1.0):
        return [int(6000 * math.sin(k / 9.0)) for k in range(int(len(texto) * 0.04 * 22050))], "faber"


def novo_assistente(nu, com_voz=True):
    pasta = tempfile.mkdtemp()
    audio = (VozDeTeste if com_voz else voz.Voz)(pasta)
    a = assistente.Assistente(nu, audio, None, None, usavel=app.precos_usaveis, vigia=app.vigia_analise, erro=app.note_error)
    a.abre(os.path.join(pasta, "assistente.json"), os.path.join(pasta, "comunicacoes.jsonl"))
    a.configura({"intervalo": 10})
    return a


def evento(nu, classe="oportunidade", prio="media", d=1, tf="15m", titulo=None, fala=None, resumo=None):
    """Um evento do nucleo com todos os campos preenchidos."""
    n = nu.seq + 1
    tipo = {"formacao": "atencao", "oportunidade": "oportunidade", "confirmacao": "confirmacao"}.get(classe, "risco")
    return nu._emite([("teste", n)], {"oportunidade": "scenario", "confirmacao": "scenario_confirmed", "invalidacao": "trap_invalid"}.get(classe, classe),
                     tipo, classe, prio, titulo or "Aviso de teste %d" % n, "Explicação do aviso %d." % n,
                     "Cancian. Mensagem de teste número %d, com duração conhecida." % n if fala is None else fala, tf, 4000.0, None, d, resumo=resumo,
                     fundamentos=["Varredura da mínima do dia anterior", "Estrutura M15 de alta"], contra=["Tendência de H4 de baixa"], faltam=["Fechamento acima de 4.016,00"],
                     criterios={"pontos": 7, "max": 10}, confirma={"texto": "Fechamento de M15 acima de 4.016,00", "nivel": 4016.0},
                     invalida={"texto": "Fechamento de M15 abaixo de 3.990,00", "nivel": 3990.0}, alvo={"texto": "Liquidez acima", "preco": 4040.0})


# ---------------------------------------------------------------- servidor

class Servidor:
    """So o servidor, com um nucleo e um assistente proprios. A rotina do assistente anda quando o teste manda."""

    def __enter__(self):
        self.antes = (app.ALERTS, app.ASSISTENTE)
        self.nu = app.ALERTS = nucleo.Nucleo()
        self.nu.fonte = "mt5"
        self.nu.abre_arquivo(tempfile.mkdtemp())
        self.a = app.ASSISTENTE = novo_assistente(self.nu)
        self.a.usavel = lambda: True
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Pedido)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.srv.shutdown()
        self.srv.server_close()
        app.ALERTS, app.ASSISTENTE = self.antes

    def pede(self, metodo, caminho, corpo=None, cab=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=20)
        cabecalho = {"X-Requested-With": "goldtfm"} if metodo == "POST" else {}
        cabecalho.update(cab or {})
        c.request(metodo, caminho, None if corpo is None else json.dumps(corpo), cabecalho)
        r = c.getresponse()
        dados = r.read()
        c.close()
        tipo = r.getheader("Content-Type") or ""
        return r.status, json.loads(dados) if "json" in tipo and "manifest" not in tipo else dados, tipo

    def canal(self, ident, cab=None):
        """Abre o canal de avisos de uma pagina e guarda o que chega nele."""
        recebidos, c = [], http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=20)
        c.request("GET", "/api/fluxo?aparelho=" + ident, headers=cab or {})
        r = c.getresponse()
        assert r.status == 200 and r.getheader("Content-Type").startswith("text/event-stream")

        def le():
            nome = None
            try:
                for linha in r:
                    linha = linha.decode("utf-8").rstrip("\n")
                    if linha.startswith("event: "):
                        nome = linha[7:]
                    elif linha.startswith("data: "):
                        recebidos.append((nome, json.loads(linha[6:])))
            except (OSError, ValueError, AttributeError):
                pass
        threading.Thread(target=le, daemon=True).start()
        return recebidos

    def anda(self, condicao, limite=8.0):
        """Roda a rotina do assistente ate a condicao valer."""
        fim = time.time() + limite
        while time.time() < fim:
            self.a.passo()
            if condicao():
                return True
            time.sleep(0.05)
        return False


def test_preferencias_e_silencio_pela_pagina():
    with Servidor() as s:
        st, r, _ = s.pede("GET", "/api/assistente")
        assert st == 200 and r["estado"]["estado"] == "ativo" and set(r["opcoes"]["classes"]) == set(nucleo.CLASSES)
        assert s.pede("POST", "/api/assistente", {"volume": 10}, {"X-Requested-With": "outra"})[0] == 403       # so a propria pagina
        assert s.pede("POST", "/api/assistente", {"volume": 10}, {"Host": "evil.example.com"})[0] == 403
        r = s.pede("POST", "/api/assistente", {"volume": 35, "velocidade": 1.2, "eventos": {"noticias": "som"}, "interfaces": {"mt5": {"voz": False}}, "nada": 1})[1]
        c = r["estado"]["config"]
        assert (c["volume"], c["velocidade"], c["eventos"]["noticias"], c["interfaces"]["mt5"]["voz"]) == (35, 1.2, "som", False) and "nada" not in c
        assert json.load(open(s.a.path, encoding="utf-8"))["volume"] == 35                                      # guardado para a proxima vez
        e = s.pede("POST", "/api/assistente/silencio", {"minutos": 15})[1]["estado"]
        assert e["estado"] == "silenciado" and 14 * 60 < e["silencio_ate"] - e["agora"] <= 15 * 60
        assert s.pede("POST", "/api/assistente/silencio", {"minutos": None})[1]["estado"]["silencio_ate"] == -1
        assert s.pede("POST", "/api/assistente/silencio", {"minutos": 0})[1]["estado"]["estado"] == "ativo"
        for corpo in ("[1, 2]", "{", '"x"'):                                                                     # corpo estranho nao derruba nem muda nada
            c = http.client.HTTPConnection("127.0.0.1", s.srv.server_address[1], timeout=20)
            c.request("POST", "/api/assistente", corpo, {"X-Requested-With": "goldtfm"})
            assert c.getresponse().status < 600
            c.close()
        assert s.a.cfg["volume"] == 35


def test_canal_entrega_a_mensagem_a_uma_pagina_so():
    with Servidor() as s:
        pc, cel = s.canal("pc"), s.canal("cel", CELULAR)
        assert s.anda(lambda: pc and cel) and pc[0][0] == "estado" and pc[0][1]["estado"] == "ativo"             # o estado chega assim que abre
        r = s.pede("POST", "/api/assistente/aparelho", {"id": "pc", "nome": "Chrome (Windows)", "audio": "pronto", "visivel": True})[1]
        assert r == {"ok": True, "tipo": "chrome"}
        r = s.pede("POST", "/api/assistente/aparelho", {"id": "cel", "nome": "Chrome no celular", "audio": "pronto", "visivel": True}, CELULAR)[1]
        assert r == {"ok": True, "tipo": "aparelho"}
        row = evento(s.nu)
        assert s.anda(lambda: any(e == "falar" for e, _ in pc))
        falar = [d for e, d in pc if e == "falar"][0]
        assert not [d for e, d in cel if e == "falar"] and [d for e, d in cel if e == "evento"]                 # o celular so mostra
        st, wav, tipo = s.pede("GET", falar["audio"])
        assert st == 200 and tipo == "audio/wav" and wav[:4] == b"RIFF" and s.pede("GET", "/api/assistente/audio?msg=nada")[0] == 404
        assert not s.pede("POST", "/api/assistente/aparelho", {"id": "cel", "acao": "tocar", "msg": falar["msg"]}, CELULAR)[1]["ok"]
        assert s.pede("POST", "/api/assistente/aparelho", {"id": "pc", "acao": "tocar", "msg": falar["msg"]})[1]["ok"]
        assert not s.pede("POST", "/api/assistente/aparelho", {"id": "pc", "acao": "tocar", "msg": falar["msg"]})[1]["ok"]          # uma vez so
        e = s.pede("GET", "/api/assistente")[1]["estado"]
        assert e["falando"]["titulo"] == row["title"] and e["falando"]["saida"] == "chrome" and e["ultima"]["aparelho"] == "Chrome (Windows)"
        s.pede("POST", "/api/assistente/aparelho", {"id": "pc", "acao": "fim", "msg": falar["msg"]})
        assert s.pede("GET", "/api/assistente")[1]["estado"]["falando"] is None
        # o alerta mostra o que foi feito com ele, a pagina percebe pela revisao, e o registro permanente guarda a frase
        a = s.pede("GET", "/api/alerts?since=0")[1]
        assert a["alerts"][-1]["voz"]["estado"] == "falado" and a["alerts"][-1]["voz"]["aparelho"] == "Chrome (Windows)" and a["rev"] > 0
        linha = s.pede("GET", "/api/assistente/comunicacoes")[1]["linhas"][0]
        assert linha["estado"] == "falado" and linha["texto"].startswith("Cancian. ") and linha["evento"] == row["id"]


def test_pedidos_por_botao():
    with Servidor() as s:
        pc = s.canal("pc")
        s.pede("POST", "/api/assistente/aparelho", {"id": "pc", "nome": "Chrome", "audio": "pronto", "visivel": True})

        def tocou(n):
            falas = [d for e, d in pc if e == "falar"]
            if len(falas) == n:
                s.pede("POST", "/api/assistente/aparelho", {"id": "pc", "acao": "tocar", "msg": falas[-1]["msg"]})
                s.pede("POST", "/api/assistente/aparelho", {"id": "pc", "acao": "fim", "msg": falas[-1]["msg"]})
            return len(falas) == n
        s.pede("POST", "/api/assistente/silencio", {"minutos": None})
        assert s.pede("POST", "/api/assistente/teste", {"tipo": "risco", "voz": True})[1]["ok"] and s.anda(lambda: tocou(1))     # um pedido toca ate no silencio
        s.pede("POST", "/api/assistente/teste", {"tipo": "critico", "voz": False})
        assert s.anda(lambda: tocou(2)) and s.a.ultima["voz"] is False
        s.pede("POST", "/api/assistente/teste", {"tipo": "nao existe", "voz": True, "saida": "mt5"})                             # fechado: nao vai para outro lugar
        s.anda(lambda: False, 0.5)
        assert len([1 for e, _ in pc if e == "falar"]) == 2
        antes = app.LEITURA.rows
        app.LEITURA.rows = {}
        try:
            s.pede("POST", "/api/assistente/situacao", {"tf": "15m"})
            assert s.anda(lambda: tocou(3)) and "Sem preços atuais" in s.a.ultima["texto"]                       # sem leitura, nao inventa
        finally:
            app.LEITURA.rows = antes
        s.pede("POST", "/api/assistente/repetir")
        assert s.anda(lambda: tocou(4)) and "Sem preços atuais" in s.a.ultima["texto"]
        assert s.a.contagem["comunicados"] == 0
        assert s.pede("POST", "/api/assistente/voz", {"voz": "../x"})[0] == 503


def test_historico_e_planilha():
    with Servidor() as s:
        evento(s.nu, titulo="=cmd|' /C calc'!A0")                                                                # texto de fora nunca vira formula
        evento(s.nu, "invalidacao", "alta", -1, "1h")
        evento(s.nu, "noticias", "critica", 0, None)
        s.nu._emite([("m", 1)], "sistema", "info", "sistema", "baixa", "Dados voltaram", "texto", "", None, None, None, 0)
        r = s.pede("GET", "/api/alertas/historico?limit=2")[1]
        assert r["total"] >= 3 and len(r["linhas"]) == 2 and r["linhas"][0]["time"] >= r["linhas"][1]["time"] and r["integridade"]["ok"]
        assert r["minimo"] == nucleo.MIN_AMOSTRA and all(x["faixa"] is None for x in r["resultados"].values())   # nada de percentual com poucos casos
        so = s.pede("GET", "/api/alertas/historico?tipo=oportunidade&tf=15m&dias=1")[1]
        assert so["total"] == 1 and so["linhas"][0]["confirma"]["nivel"] == 4016.0 and so["linhas"][0]["criterios"] == {"pontos": 7, "max": 10}
        assert s.pede("GET", "/api/alertas/historico?offset=x&limit=y&dias=z")[0] == 200
        st, corpo, tipo = s.pede("GET", "/api/alertas/export.csv?tipo=oportunidade")
        linhas = list(csv.reader(io.StringIO(corpo.decode("utf-8-sig")), delimiter=";"))
        assert st == 200 and tipo.startswith("text/csv") and len(linhas) == 2 and len(linhas[0]) == len(linhas[1]) == 18
        d = dict(zip(*linhas))
        assert d["Título"].startswith("'=cmd") and d["Critérios a favor"] == "7 de 10" and d["Alvo"] == "4040,00" and d["Direção"] == "comprador"


def test_arquivos_da_pagina():
    with Servidor() as s:
        st, corpo, tipo = s.pede("GET", "/sw.js")
        assert st == 200 and "javascript" in tipo and b"notificationclick" in corpo and b"'fetch'" not in corpo          # nao guarda nada: preco velho nunca aparece
        st, ico, _ = s.pede("GET", "/favicon.ico")
        assert st == 200 and ico[:4] == b"\x00\x00\x01\x00"
        pagina = s.pede("GET", "/")[1].decode("utf-8")
        assert "<title>Gold TFM · CANCIAN" in pagina and pagina.index("assistente.js") < pagina.index("app.js")
        for nome in ("/icon-32.png", "/marca/logo.png", "/marca/nome.png", "/sons/risco.wav"):
            assert s.pede("GET", nome)[0] == 200, nome
        assert s.pede("GET", "/marca/../../config.json")[0] in (403, 404)


# ---------------------------------------------------------------- navegador

class PedidoCentral(Pedido):
    """Mais um endereco que so existe no teste: faz o nucleo registrar um evento."""

    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlparse(self.path)
        if url.path == "/teste/cenarios":                  # um cenario em cada fase que o operador acompanha
            for k, fase in enumerate(("confirmado", "reteste", "incompleto", "oportunidade")):
                app.ALERTS.cenarios["teste%d" % k] = {"id": "teste%d" % k, "tf": "15m", "dir": 1 if k % 2 else -1, "fase": fase, "avisado": 2, "criado": int(time.time()),
                                                      "mudou": time.time() - k, "confirma": 4016.0, "invalida": 3990.0, "alvo": 4040.0, "causa": "armadilha"}
            app.ASSISTENTE.publica_estado()
            return self.send_json({"ok": True})
        if url.path != "/teste/evento":
            return super().do_GET()
        q = {k: v for k, v in urllib.parse.parse_qsl(url.query)}
        r = evento(app.ALERTS, q.get("classe", "oportunidade"), q.get("prio", "media"), int(q.get("d", 1)), q.get("tf", "15m") or None, q.get("titulo"), q.get("fala"))
        return self.send_json({"seq": r["seq"], "id": r["id"]})


class ProgramaCompleto(Programa):
    def __enter__(self):
        url = super().__enter__()
        self.guardado = app.ASSISTENTE
        app.ALERTS.fonte = "mt5"
        app.ALERTS.abre_arquivo(tempfile.mkdtemp())
        a = app.ASSISTENTE = novo_assistente(app.ALERTS)
        a.vigia = lambda: {"estado": "analisando", "texto": "Analisando M5, M15, H1", "ha_s": 2}
        self.srv.RequestHandlerClass = PedidoCentral
        self.parar = threading.Event()
        threading.Thread(target=a.roda, args=(self.parar,), daemon=True).start()
        return url

    def __exit__(self, *exc):
        self.parar.set()
        super().__exit__(*exc)
        app.ASSISTENTE = self.guardado


def confere(roteiro):
    with ProgramaCompleto() as url:
        r = subprocess.run([NODE, os.path.join(HERE, "confere_central.js"), url, roteiro], capture_output=True, text=True, timeout=170, cwd=HERE,
                           env=dict(os.environ, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost"))
        assert r.returncode == 0 and r.stdout, (r.stdout[-500:], r.stderr[-3000:])
        d = json.loads(r.stdout)
        assert not d["falhas"], "\n".join(d["falhas"][:12])
        return d["conferidos"]


def test_som_so_depois_da_autorizacao_e_uma_mensagem_por_vez():
    if not pulado():
        assert confere("som") == {"mudo": 1, "ditas": 3, "critica": 1}


def test_duas_abas_uma_voz():
    if not pulado():
        assert confere("abas") == {"trocas": 3}


def test_celular_so_fala_se_for_escolhido():
    if not pulado():
        assert confere("celular") == {"mudo": 1, "ditas": 1, "pedidos": 1}


def test_modo_silencioso_e_controles():
    if not pulado():
        assert confere("silencio") == {"controles": 5}


def test_avisos_do_sistema_com_a_pagina_escondida():
    if not pulado():
        assert confere("avisos") == {"avisos": 3}


def test_central_no_computador_no_tablet_e_no_celular():
    if not pulado():
        assert confere("telas") == {"telas": 4, "ajustes": 1}


def test_programa_fechado_o_assistente_nao_parece_ativo():
    if not pulado():
        assert confere("fechado") == {"quedas": 1, "voltas": 1}


if __name__ == "__main__":
    testes = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for nome, f in testes:
        f()
        print("ok  ", nome)
    print("%d testes passaram" % len(testes))
