"""Abre o painel num navegador de verdade, com o programa inteiro rodando sobre o terminal de teste (sem rede).

Uso: periodos e modos sem erro e sem candle sumir, explicacao em cada etiqueta, clique, painel recolhido, categorias,
celular e tablet. Quedas: sem ticks, terminal fechado, programa fechado e analise com erro: nada pode continuar verde nem
parecer ao vivo, e tudo volta sozinho.

    python tests/test_pagina.py

Precisa do Node.js com o Playwright (sem eles o teste e pulado: o programa do usuario nao usa nenhum dos dois).
"""
import json
import os
import shutil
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
import MetaTrader5 as fake  # noqa: E402
from test_mt5 import Sandbox, _ContaLenta, feed, modelo_com  # noqa: E402

NODE = shutil.which("node")


def pulado():
    if NODE and subprocess.run([NODE, "-e", "require('playwright')"], capture_output=True, cwd=HERE).returncode == 0:
        return False
    print("     (pulado: precisa do Node.js com o Playwright)")
    return True


class Pedido(app.Handler):
    """O servidor de verdade, mais um endereco que so existe no teste: muda o estado do terminal simulado."""

    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlparse(self.path)
        if url.path != "/teste/estado":
            return super().do_GET()
        for k, v in urllib.parse.parse_qsl(url.query):
            if k == "abrindo" and int(v):                       # como nos primeiros segundos do programa: ainda procura o terminal
                app.MT5._disconnect("ainda não verificado")
                app.MT5.first_try = True
            fake.STATE[k] = (time.time() - float(v) if float(v) else False) if k == "frozen" else bool(int(v))
        return self.send_json({"ok": True})

    def log_message(self, fmt, *args):
        pass


class Programa:
    """O programa com a rotina de leitura e a de conexao rodando, como na maquina do usuario."""

    def __init__(self, modelo=None, agenda=None):
        self.meu_modelo, self.agenda = modelo, agenda

    def __enter__(self):
        f = feed(fast=True, data_path=tempfile.mkdtemp())
        f.connect()
        self.caixa, self.fim, self.modelo, self.erro = Sandbox(f), False, app.MODEL, app.MODEL.error
        self.caixa.__enter__()
        if self.meu_modelo:
            app.MODEL = self.meu_modelo
        else:
            app.MODEL.error = "sem o modelo opcional neste teste"
        if self.agenda:
            app.AGENDA.update(self.agenda)
        app.LEITURA.reset()
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Pedido)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.rotina = threading.Thread(target=self.roda, args=(f,), daemon=True)
        self.rotina.start()
        return "http://127.0.0.1:%d/" % self.srv.server_address[1]

    def roda(self, f):
        while not self.fim:
            if not fake.STATE.get("abrindo"):
                f.health_check() if f.connected else f.connect()
            app.LEITURA.step()
            time.sleep(1.0)

    def __exit__(self, *exc):
        self.fim = True
        self.srv.shutdown()
        self.srv.server_close()
        self.rotina.join(10)
        app.MODEL = self.modelo
        app.MODEL.error = self.erro
        app.LEITURA.reset()
        self.caixa.__exit__(*exc)


def confere(roteiro, **opcoes):
    """Roda um roteiro no navegador. -> (o que foi conferido, o que a pagina informou ao programa)."""
    with Programa(**opcoes) as url:
        r = subprocess.run([NODE, os.path.join(HERE, "confere_pagina.js"), url, roteiro], capture_output=True, text=True, timeout=170,
                           cwd=HERE, env=dict(os.environ, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost"))
        assert r.returncode == 0 and r.stdout, (r.stdout[-500:], r.stderr[-3000:])
        d = json.loads(r.stdout)
        assert not d["falhas"], "\n".join(d["falhas"][:12])
        return d["conferidos"], dict(app.LEITURA.page or {})


def test_modos_e_periodos_sem_perder_os_candles():
    if not pulado():
        n, pagina = confere("modos")
        assert n["telas"] == 9, n
        assert pagina["hover"] is True and pagina["marks"] > 0, pagina                # a propria pagina testou as explicacoes e avisou


def test_explicacao_ao_passar_o_mouse_e_analise_ao_clicar():
    if not pulado():
        n, _ = confere("mouse")
        assert n["explicacoes"] >= 12 and n["cliques"] == 2, n


def test_painel_recolhido_ocultar_e_categorias():
    if not pulado():
        assert confere("controles")[0]["controles"] == 1


def test_celular_e_tablet():
    if not pulado():
        assert confere("toque")[0]["toques"] == 3


def test_programa_abrindo_nao_mostra_falha():
    if not pulado():
        assert confere("abertura")[0]["aberturas"] == 3


def test_modelo_ocupado_nao_segura_os_precos():
    """A previsao leva 8 s e o backtest ocupa o modelo: o grafico abre antes, avisa, e a previsao entra sozinha. E a agenda
    fora do ar aparece na tela, em vez de o quadro sumir."""
    if not pulado():
        n, _ = confere("modelo", modelo=modelo_com(_ContaLenta(lambda n: 8.0 if n == 1 else 0.6)),
                       agenda={"dados": {"events": [], "error": "OSError"}, "recebida": None})
        assert n["previsoes"] == 1 and n["agendas"] == 1 and n["pedidos"] >= 3, n


def test_ticks_parados_e_terminal_fechado_nunca_ficam_verdes():
    if not pulado():
        n, _ = confere("ticks")
        assert n["quedas"] == 2 and n["voltas"] == 3, n


def test_programa_fechado_nunca_fica_verde():
    if not pulado():
        n, _ = confere("programa")
        assert n["quedas"] == 1 and n["voltas"] == 3, n


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
