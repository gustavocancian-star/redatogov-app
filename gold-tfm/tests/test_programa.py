"""Janela do programa: abertura, estado, comandos, aviso no canto da tela, segunda copia e registro (sem rede e sem som).

    python tests/test_programa.py

A parte da janela precisa do Tk e de uma tela. Sem tela, usa o xvfb-run se houver; sem ele, avisa e pula.
"""
import copy
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import programa  # noqa: E402

SAIDAS = [{"id": "programa", "nome": "Programa no computador", "disponivel": True, "sons": True, "voz": True, "avisos": True},
          {"id": "mt5", "nome": "MetaTrader 5", "disponivel": False, "sons": True, "voz": True, "avisos": True}]
IA = {"estado": "ativo", "silencio_ate": 0, "falando": None, "ultima": None, "ultimo_evento": None, "fala_por": "programa", "saidas": SAIDAS,
      "analise": {"estado": "analisando", "texto": "Analisando M5, M15, H1", "ha_s": 1}, "config": {"voz": True}}


def ia(**kw):
    return dict(copy.deepcopy(IA), **kw)


def test_textos_dizem_o_que_foi_medido():
    p, now = programa, time.time()
    assert p.situacao(ia()) == ("Ativo", "ok") and p.quem_fala(ia()) == "Programa no computador"
    sem = [dict(SAIDAS[0], disponivel=False), SAIDAS[1]]
    assert p.situacao(ia(saidas=sem, fala_por=None)) == ("Sem saída de som", "falha") and "sem saída" in p.quem_fala(ia(saidas=sem, fala_por=None))
    assert p.quem_fala(ia(fala_por=None)) == "Só sinais sonoros"                               # voz desligada, sons ligados
    assert p.situacao(ia(estado="silenciado", silencio_ate=-1)) == ("Silenciado", "aviso")
    assert p.situacao(ia(estado="silenciado", silencio_ate=now + 60))[0].startswith("Silenciado até ")
    assert p.situacao(ia(estado="pausado"))[0] == "Pausado" and p.quem_fala(ia(estado="pausado")).startswith("Ninguém agora")
    u = {"hora": now, "titulo": "15 min: aviso", "texto": "Cancian. Frase.", "seq": 1}
    assert p.comunicacao(ia())[0].startswith("Nenhuma comunicação") and p.comunicacao(ia(ultima=u))[1] == "Cancian. Frase."
    assert p.comunicacao(ia(ultima=dict(u, texto=None)))[1] == "Só o sinal sonoro."
    assert p.comunicacao(ia(ultima=u, falando={"titulo": "15 min: aviso"}))[0] == "Falando agora: 15 min: aviso"
    e = {"time": now - 3 * 86400, "title": "1 h: cenário", "prioridade": "critica"}
    assert p.evento(ia())[0].startswith("Nenhum evento") and p.evento(ia(ultimo_evento=e))[1] == "Prioridade crítica"
    assert len(p.hora(now)) == 5 and "/" in p.hora(e["time"])                                    # outro dia: com a data


def test_texto_quebrado_com_reticencias():
    def mede(t):
        return 10 * len(t)
    assert programa.cabe(mede, "um dois tres", 1000, 2) == "um dois tres" and programa.cabe(mede, "", 100, 2) == ""
    r = programa.cabe(mede, "palavra " * 20, 200, 3).split("\n")
    assert len(r) == 3 and all(mede(x) <= 200 for x in r) and r[-1].endswith("…") and not r[-1].endswith(" …")
    assert programa.cabe(mede, "a" * 50 + " b c", 100, 1).endswith("…")


def test_registro_em_arquivo():
    pasta = tempfile.mkdtemp()
    caminho, antes = os.path.join(pasta, "programa.log"), (sys.stdout, sys.stderr)
    with open(caminho, "w") as f:
        f.write("x" * 50)
    try:
        f = programa.abre_registro(caminho, limite=40)
        print("ação registrada")
    finally:
        sys.stdout, sys.stderr = antes
    f.close()
    with open(caminho, encoding="utf-8") as g:
        texto = g.read()
    assert "ação registrada" in texto and "aberto em" in texto and "xxx" not in texto and os.path.getsize(os.path.join(pasta, "programa.1.log")) == 50
    assert programa.abre_registro(os.path.join(pasta, "nao", "existe.log")) is None              # sem onde gravar: segue sem registro
    assert (sys.stdout, sys.stderr) == antes


class Outro:
    """Um programa que ja ocupa a porta."""

    def __init__(self, status, janela=True):
        pedidos = self.pedidos = []

        class H(http.server.BaseHTTPRequestHandler):
            def responde(self, corpo):
                pedidos.append((self.command, self.path, self.headers.get("X-Requested-With")))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(corpo)

            def do_GET(self):  # noqa: N802
                self.responde(status)

            def do_POST(self):  # noqa: N802
                self.responde(json.dumps({"janela": janela}).encode())

            def log_message(self, *a):
                pass
        self.srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        self.porta = self.srv.server_address[1]
        self.url = "http://127.0.0.1:%d" % self.porta
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def fecha(self):
        self.srv.shutdown()
        self.srv.server_close()


def test_segunda_copia_mostra_a_que_ja_existe():
    meu = json.dumps({"model": {}, "version": programa.versao()}).encode()
    abertos = []
    for status, janela, espera, abre in ((meu, True, None, 0), (meu, False, None, 1), (json.dumps({"model": {}, "version": "3.0.0-x"}).encode(), True, "3.0.0-x", 0),
                                         (b"<html>outro programa</html>", True, "ocupada por outro programa", 0)):
        o = Outro(status, janela)
        del abertos[:]
        assert not programa.porta_livre("127.0.0.1", o.porta)
        r = programa.ja_aberto(o.url, abertos.append)
        assert (r is None) if espera is None else (espera in r), r
        assert len(abertos) == abre and ("POST", "/api/programa/mostrar", "goldtfm") in o.pedidos or espera
        o.fecha()
        assert programa.porta_livre("127.0.0.1", o.porta)
    assert "ocupada" in programa.ja_aberto("http://127.0.0.1:9")                                 # quem ocupa nem responde


def test_uma_copia_por_porta_e_pedido_so_deste_computador():
    import app
    from test_central import Servidor
    a = app.Servidor(("127.0.0.1", 0), app.Handler)
    try:
        app.Servidor(("127.0.0.1", a.server_address[1]), app.Handler)
        raise AssertionError("duas copias na mesma porta")
    except OSError:
        pass
    finally:
        a.server_close()
    vistos = []
    with Servidor() as s:
        assert s.pede("POST", "/api/programa/mostrar", {})[1] == {"janela": False}                # aberto pela janela preta
        app.JANELA[:] = [lambda: vistos.append(1) or True]
        try:
            assert s.pede("POST", "/api/programa/mostrar", {})[1] == {"janela": True} and vistos == [1]
            assert s.pede("POST", "/api/programa/mostrar", {}, {"X-Forwarded-For": "100.64.0.7"})[1] == {"janela": False} and vistos == [1]
        finally:
            del app.JANELA[:]


def test_programa_liga_uma_vez_e_conta_o_erro():
    """O caminho inteiro, sem o modelo nem o MetaTrader: porta, servidor, retrato e aviso visual; e a segunda copia vai embora."""
    codigo = r'''
import os, sys, time
sys.path[:0] = [%r, %r]
os.environ.update(PORT="0", GOLD_TFM_RADAR="0", HISTORICO="0", OPEN_BROWSER="0")
import programa, socket
s = socket.socket(); s.bind(("127.0.0.1", 0)); porta = s.getsockname()[1]; s.close(); os.environ["PORT"] = str(porta)
import app
app.MODEL.load = lambda: None
app.MT5_ENABLED = False
m = programa.Motor(False); m.comeca()
fim = time.time() + 20
while not m.retrato and not m.erro and time.time() < fim: time.sleep(0.05)
assert m.retrato and m.app is app and not m.erro, m.erro
assert app.ASSISTENTE.avisos == [m.avisos.put] and m.retrato["ia"]["avisa_por"] == "programa"
app.ALERTS.fonte = "mt5"
app.ALERTS._emite([("t", 1)], "scenario", "oportunidade", "oportunidade", "media", "aviso", "texto", "fala", "15m", 4000.0, None, 1, validade=300)
assert m.avisos.get(timeout=2)["title"] == "aviso"
app.ASSISTENTE.aparelho({"id": "pagina", "nome": "Chrome", "audio": "pronto", "visivel": True}, True)      # painel na tela: ele mostra
app.ALERTS._emite([("t", 2)], "scenario", "oportunidade", "oportunidade", "media", "outro", "texto", "fala", "1h", 4000.0, None, -1, validade=300)
assert m.avisos.empty()
d = programa.Motor(False); d.comeca()                      # o atalho foi aberto de novo
while not d.sair and not d.erro and time.time() < fim: time.sleep(0.05)
assert d.sair and d.app is None and m.mostrar.is_set(), d.erro
app.Servidor = None                                        # e um defeito de verdade vira texto, nao silencio
os.environ["PORT"] = str(porta + 1)
e = programa.Motor(False); e.comeca()
while not e.erro and time.time() < fim: time.sleep(0.05)
assert "não conseguiu abrir" in e.erro
print("tudo certo"); sys.stdout.flush()
app.encerra(7)
''' % (os.path.dirname(HERE), HERE)
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=60)
    assert r.returncode == 7 and "tudo certo" in r.stdout, (r.returncode, r.stdout[-600:], r.stderr[-1500:])


def motivo_para_pular():
    try:
        import tkinter  # noqa: F401
    except ImportError:
        return "este Python nao tem o Tk"
    if os.name != "nt" and not os.environ.get("DISPLAY") and not shutil.which("xvfb-run"):
        return "sem tela e sem o xvfb-run"
    return None


def test_janela():
    motivo = motivo_para_pular()
    if motivo:
        print("     (pulado: %s)" % motivo)
        return
    tela = [] if os.name == "nt" or os.environ.get("DISPLAY") else ["xvfb-run", "-a", "-s", "-screen 0 1366x768x24 -dpi 96"]
    r = subprocess.run(tela + [sys.executable, os.path.abspath(__file__), "janela"], capture_output=True, text=True, timeout=90)
    assert r.returncode == 0 and "janela ok" in r.stdout, (r.stdout[-600:], r.stderr[-2500:])


def roda_janela():
    """Dentro de uma tela: a janela inteira com um motor de mentira."""
    import queue
    import tkinter as tk
    import tkinter.font as tkfont

    class Ass:
        def __init__(self):
            self.pedidos = []

        def __getattr__(self, nome):
            return lambda *a: self.pedidos.append((nome,) + a)

    class Motor:
        url, fase, erro, sair, retrato, app = "http://127.0.0.1:1", "Preparando a análise…", None, False, None, type("App", (), {})()

        def __init__(self):
            self.app.ASSISTENTE, self.avisos, self.mostrar = Ass(), queue.Queue(), threading.Event()

        def manda(self, f, *a):
            f(*a)
    m = Motor()
    j = programa.Janela(tk, tkfont, m)
    r, abertos = j.r, []
    programa.webbrowser.open = abertos.append

    def passa(s=0.6):
        fim = time.time() + s
        while time.time() < fim:
            r.update()
            time.sleep(0.02)

    def retrato(code="ok", text="Conectado e recebendo dados", **kw):
        m.retrato = {"saude": {"code": code, "text": text}, "ia": ia(**kw), "hora": time.time()}
        passa()

    def textos(w=None):
        out = []
        for f in (w or r).winfo_children():
            if f.winfo_manager() and f.winfo_class() in ("Label", "Button") and f.cget("text"):
                out.append(str(f.cget("text")))
            if f.winfo_manager() and f.winfo_class() != "Toplevel":
                out += textos(f)
        return out

    def botao(nome, w=None):
        fila = [w or r]
        while fila:
            f = fila.pop()
            if f.winfo_class() == "Button" and f.cget("text") == nome and f.winfo_manager():
                return f
            fila += f.winfo_children()
        raise AssertionError("sem o botao %s: %s" % (nome, textos()))
    passa(0.4)
    assert j.modo == "abertura" and "Preparando a análise…" in textos() and "CANCIAN Intelligence Core" in textos()
    x0 = j.fio.coords(j.trilho)
    passa(0.6)
    assert j.fio.coords(j.trilho) != x0 and r.title() == "Gold TFM"                              # a abertura se mexe
    # painel: estado, o que foi dito e o evento; nada maior que a tela
    now = time.time()
    longa = "Cancian. " + "Atenção para possível oportunidade compradora no ouro. " * 9
    retrato(ultima={"hora": now, "titulo": "15 min: possível oportunidade compradora", "texto": longa, "seq": 3},
            ultimo_evento={"time": now, "title": "15 min: possível oportunidade compradora em região de demanda", "prioridade": "media"})
    ts = textos()
    assert j.modo == "painel" and "Conectado e recebendo dados" in ts and "● Ativo" in ts and "Analisando M5, M15, H1" in ts and "Prioridade média" in ts, ts
    assert any(t.count("\n") == 3 and t.endswith("…") for t in ts) and "Programa no computador" in ts
    r.update_idletasks()
    assert r.winfo_reqwidth() == j.px(j.LARGURA) and r.winfo_reqheight() <= 768 - 48 - 30, (r.winfo_reqwidth(), r.winfo_reqheight())
    for w in (j.bt_testar, j.bt_voz, j.bt_sil[-1]):
        assert w.winfo_rootx() + w.winfo_width() <= r.winfo_rootx() + r.winfo_width(), w.cget("text")
    # as barras so andam quando a analise foi medida ha pouco
    quadros = set()
    for _ in range(6):
        quadros.add(tuple(j.ondas.coords(j.barras[0])))
        passa(0.26)
    assert len(quadros) > 1
    retrato("falha", "Sem cotações do MetaTrader 5", analise={"estado": "sem_precos", "texto": "Sem preços atuais", "ha_s": 90})
    assert str(j.lb_saude.cget("fg")) == programa.VERMELHO and j.ondas.coords(j.barras[0]) == j.ondas.coords(j.barras[0])
    quadros = {tuple(j.ondas.coords(j.barras[0]))}
    passa(0.6)
    assert quadros == {tuple(j.ondas.coords(j.barras[0]))}
    # parou de receber retratos: nunca repete um estado velho como se fosse atual
    retrato()
    m.retrato = dict(m.retrato, hora=time.time() - 30)
    passa()
    assert any("não respondeu" in t for t in textos()) and str(j.lb_saude.cget("fg")) == programa.VERMELHO
    retrato()
    assert "Conectado e recebendo dados" in textos() and "Nenhuma comunicação desde que o programa abriu" in textos()
    # comandos
    botao("Testar som e voz").invoke()
    botao("Voz ligada").invoke()
    botao("1 h").invoke()
    botao("Até eu voltar").invoke()
    botao("Abrir painel").invoke()
    assert m.app.ASSISTENTE.pedidos == [("testa", "oportunidade", True), ("configura", {"voz": False}), ("silencia", 60), ("silencia", None)]
    assert abertos == [m.url]
    retrato(estado="silenciado", silencio_ate=time.time() + 3600, config={"voz": False})
    assert "Voz desligada" in textos() and "15 min" not in textos()
    botao("Reativar os sons e a voz").invoke()
    assert m.app.ASSISTENTE.pedidos[-1] == ("silencia", 0)
    retrato()
    assert "15 min" in textos() and "Reativar os sons e a voz" not in textos()
    # aviso no canto: dentro da tela, sem tomar o foco, some sozinho, e um novo toma o lugar do anterior
    r.focus_force()
    passa(0.2)
    row = {"title": "15 min: possível oportunidade compradora em região de demanda", "resumo": "x", "text": "", "tipo": "oportunidade", "prioridade": "media",
           "time": now, "confirma": {"texto": "Fechamento de 15 min acima de 3656,00."}, "invalida": {"texto": "Fechamento de 15 min abaixo de 3636,61."}}
    m.avisos.put(row)
    passa()
    c = j.cartao
    assert c and c.w.winfo_viewable() and c.w.winfo_rootx() + c.w.winfo_width() <= 1366 and c.w.winfo_rooty() + c.w.winfo_height() <= 768 - 48
    ct = textos(c.w)
    assert "CANCIAN" in ct and any("Confirma: fechamento de 15 min" in t for t in ct) and any("Invalida: fechamento" in t for t in ct), ct
    assert r.focus_get() is r                                                                    # o teclado continua onde estava
    c.nasceu = time.time()
    c.clique(c.abre)
    assert c.w is not None and len(abertos) == 1                                                 # clique que ja estava a caminho: ignorado
    m.avisos.put(dict(row, title="outro", resumo="outro", tipo="risco", prioridade="critica", confirma=None, invalida=None, text="Texto do aviso."))
    passa()
    assert c.w is None and j.cartao is not c and "Texto do aviso." in textos(j.cartao.w) and j.cartao.dura == 20
    j.cartao.nasceu -= 21
    passa()
    assert j.cartao is None
    m.avisos.put(row)
    passa()
    j.cartao.nasceu -= 1
    j.cartao.clique(j.cartao.abre)
    passa()
    assert len(abertos) == 2 and (j.cartao is None or j.cartao.w is None)
    # o atalho aberto de novo traz a janela de volta
    r.iconify()
    passa(0.3)
    m.mostrar.set()
    passa()
    assert r.state() == "normal" and not m.mostrar.is_set()
    # fechar pergunta antes; "Voltar" desiste
    j.pergunta_fechar()
    j.pergunta_fechar()
    passa(0.2)
    assert textos().count("Encerrar o Gold TFM?") == 1 and r.winfo_rooty() + r.winfo_reqheight() <= 768 - 48 + 2
    botao("Voltar").invoke()
    passa(0.2)
    assert "Encerrar o Gold TFM?" not in textos() and any("não envia ordens" in t for t in textos())
    # um erro ao desenhar nao para a janela
    bom, antes = j.mostra_retrato, sys.stderr
    sys.stderr = open(os.devnull, "w")

    def ruim(_x):
        raise RuntimeError("defeito de teste")
    j.mostra_retrato = ruim
    passa()
    j.mostra_retrato, sys.stderr = bom, antes
    p = j.passo
    passa()
    assert j.passo > p
    j.pergunta_fechar()
    botao("Encerrar").invoke()
    try:
        r.winfo_exists()
        raise AssertionError("a janela nao fechou")
    except tk.TclError:
        pass
    # o programa nao abriu: a mensagem aparece inteira, com o lugar do registro
    m = Motor()
    m.erro = "A porta 8765 deste computador está ocupada por outro programa."
    j = programa.Janela(tk, tkfont, m)
    r = j.r
    passa()
    assert j.modo == "falha" and m.erro in textos() and any("programa.log" in t for t in textos())
    botao("Fechar").invoke()
    # e a segunda copia fecha sozinha
    m = Motor()
    m.sair = True
    r = programa.Janela(tk, tkfont, m).r
    r.mainloop()
    print("janela ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["janela"]:
        roda_janela()
        sys.exit(0)
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print("%d testes passaram" % len(tests))
