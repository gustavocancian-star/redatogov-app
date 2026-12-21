"""Abertura do programa com a porta ja ocupada: o proprio Gold TFM (mesma versao) so abre o navegador; uma versao
anterior aberta e avisada (senao ela continuaria rodando o codigo antigo e o usuario nao veria a versao nova).

    python tests/test_inicio.py
"""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import app  # noqa: E402


def _servidor(status):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            body = json.dumps(status).encode()
            self.send_response(200 if self.path == "/api/status" else 404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _abrir(porta):
    env = dict(os.environ, PORT=str(porta), OPEN_BROWSER="0", NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
    return subprocess.run([sys.executable, os.path.join(ROOT, "app.py")], capture_output=True, text=True, timeout=120,
                          env=env, cwd=ROOT)


def test_versao_anterior_aberta_e_avisada():
    srv = _servidor({"ready": True, "model": "google/timesfm"})            # versoes antigas nao informam a versao
    try:
        r = _abrir(srv.server_address[1])
        saida = r.stdout + r.stderr
        assert r.returncode != 0 and "versao anterior do Gold TFM" in saida and "Feche a janela preta" in saida, saida
        assert app.VERSION in saida
    finally:
        srv.shutdown()
        srv.server_close()


def test_mesma_versao_aberta_so_abre_o_navegador():
    srv = _servidor({"ready": True, "model": "google/timesfm", "version": app.VERSION})
    try:
        r = _abrir(srv.server_address[1])
        assert r.returncode == 0 and "ja esta aberto" in r.stdout, r.stdout + r.stderr
    finally:
        srv.shutdown()
        srv.server_close()


def test_instalador_pede_para_fechar_o_gold_tfm_aberto():
    text = open(os.path.join(ROOT, "instalar.ps1"), encoding="utf-8-sig").read()
    assert "function GoldTfmAberto" in text and "'http://127.0.0.1:8765/api/status'" in text
    assert text.index("if (GoldTfmAberto)") < text.index("Step 1 'Copiando a plataforma'")    # antes de copiar
    assert "Stop-Process" not in text                                       # so pede; nao fecha nada a forca
    assert open(os.path.join(ROOT, "VERSION"), encoding="ascii").read().strip() == app.VERSION


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
