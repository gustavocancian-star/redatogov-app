"""Painel no celular pelo Tailscale: nomes de endereco aceitos pelo servidor, "adicionar a tela inicial" e o
script CELULAR_LIGAR/CELULAR_DESLIGAR (rodado de verdade no PowerShell, com um tailscale de mentira).

    python tests/test_celular.py
"""
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import app  # noqa: E402

PWSH = shutil.which("pwsh") or next((p for p in ("/opt/pwsh-tool/pwsh",) if os.path.exists(p)), None)
NOME = "meu-pc.tail1234.ts.net"


def test_nomes_de_endereco_aceitos():
    ok = ("127.0.0.1:8765", "127.0.0.1", "localhost:8765", "[::1]:8765", NOME, NOME + ".", NOME.upper(), "", None)
    for h in ok:
        assert app.host_permitido(h), h
    for h in ("evil.example.com", "evil.example.com:8765", "127.0.0.1.evil.com", "ts.net.evil.com", "192.168.0.10:8765",
              "meu-pc.ts.net.example.com"):
        assert not app.host_permitido(h), h
    antigo = dict(app.CONFIG)
    try:
        app.CONFIG["hosts_permitidos"] = ["Meu-PC.lan", "192.168.0.10"]       # quem precisar de outro nome, no config.json
        assert app.host_permitido("meu-pc.lan:8765") and app.host_permitido("192.168.0.10:8765")
        app.CONFIG["hosts_permitidos"] = "192.168.0.10"                        # formato errado: ignorado
        assert not app.host_permitido("192.168.0.10:8765")
    finally:
        app.CONFIG.clear()
        app.CONFIG.update(antigo)


def _servidor():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _pedir(srv, metodo, caminho, host, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=20)
    c.putrequest(metodo, caminho, skip_host=True)
    c.putheader("Host", host)
    for k, v in (headers or {}).items():
        c.putheader(k, v)
    c.endheaders()
    r = c.getresponse()
    corpo = r.read()
    c.close()
    return r.status, r.getheader("Content-Type") or "", corpo


def test_servidor_recusa_outros_nomes_e_serve_o_app_do_celular():
    srv = _servidor()
    porta = srv.server_address[1]
    try:
        for host in ("127.0.0.1:%d" % porta, NOME):
            st, ct, corpo = _pedir(srv, "GET", "/", host)
            assert st == 200 and "text/html" in ct and b'rel="manifest"' in corpo, host
        st, _ct, corpo = _pedir(srv, "GET", "/", "evil.example.com:%d" % porta)          # "DNS rebinding"
        assert st == 403 and "não permitido".encode("utf-8") in corpo
        st, _ct, _ = _pedir(srv, "GET", "/api/history", "evil.example.com")
        assert st == 403
        st, _ct, _ = _pedir(srv, "POST", "/api/mt5/install", "evil.example.com", {"X-Requested-With": "goldtfm"})
        assert st == 403                                       # nem com o cabecalho da propria pagina
        st, ct, corpo = _pedir(srv, "GET", "/manifest.webmanifest", NOME)
        m = json.loads(corpo)
        assert st == 200 and "application/manifest+json" in ct and m["start_url"] == "/" and m["display"] == "standalone"
        for ic in m["icons"]:
            st, ct, png = _pedir(srv, "GET", ic["src"], NOME)
            assert st == 200 and ct == "image/png" and png[:8] == b"\x89PNG\r\n\x1a\n", ic
        st, ct, png = _pedir(srv, "GET", "/apple-touch-icon.png", NOME)
        assert st == 200 and ct == "image/png"
    finally:
        srv.shutdown()
        srv.server_close()


def _tamanho_png(caminho):
    """(largura, altura) lidas do cabecalho IHDR do PNG, sem bibliotecas extras."""
    import struct
    with open(caminho, "rb") as f:
        cab = f.read(24)
    assert cab[:8] == b"\x89PNG\r\n\x1a\n" and cab[12:16] == b"IHDR", caminho
    return struct.unpack(">II", cab[16:24])


def test_icones_e_paginas():
    m = json.load(open(os.path.join(ROOT, "static", "manifest.webmanifest"), encoding="utf-8"))
    tamanhos = set()
    for ic in m["icons"]:
        larg, alt = _tamanho_png(os.path.join(ROOT, "static", ic["src"].lstrip("/")))
        assert "%dx%d" % (larg, alt) == ic["sizes"]
        tamanhos.add(larg)
    assert {192, 512} <= tamanhos and _tamanho_png(os.path.join(ROOT, "static", "apple-touch-icon.png")) == (180, 180)
    for pagina in ("index.html", "historico.html"):
        html = open(os.path.join(ROOT, "static", pagina), encoding="utf-8").read()
        for tag in ('<link rel="manifest" href="/manifest.webmanifest">', '<link rel="apple-touch-icon" href="/apple-touch-icon.png">',
                    'name="viewport" content="width=device-width, initial-scale=1"', 'name="apple-mobile-web-app-title" content="Gold TFM"'):
            assert tag in html, (pagina, tag)


def test_endereco_do_celular_no_status():
    pasta = tempfile.mkdtemp()
    antigo = app.ROOT
    try:
        app.ROOT = pasta
        assert app.endereco_celular() is None
        arq = os.path.join(pasta, "endereco_celular.txt")
        open(arq, "w").write("https://%s\r\n" % NOME)
        assert app.endereco_celular() == "https://" + NOME
        for ruim in ("http://%s" % NOME, "https://evil.example.com", "https://a b.ts.net", "\u00e9"):
            open(arq, "w", encoding="utf-8").write(ruim)
            assert app.endereco_celular() is None, ruim
    finally:
        app.ROOT = antigo


# ------------------------------------------------------------------ o script, no PowerShell
TAILSCALE = """#!/bin/sh
d="$(dirname "$0")"
printf '%s\\n' "$*" >> "$d/args.txt"
case "$1" in
  status) cat "$d/status.json";;
  serve)
    if [ -f "$d/falha_serve" ]; then echo "Serve is not enabled on your tailnet. To enable, visit: https://login.tailscale.com/f/serve?node=x"; exit 1; fi
    echo "Available within your tailnet:"; echo "https://meu-pc.tail1234.ts.net/";;
esac
"""


def _preparar(estado="Running"):
    base = tempfile.mkdtemp()
    ts = os.path.join(base, "tailscale")
    with open(ts, "w") as f:
        f.write(TAILSCALE)
    os.chmod(ts, 0o755)
    with open(os.path.join(base, "status.json"), "w") as f:
        json.dump({"BackendState": estado, "Self": {"DNSName": NOME + ".", "HostName": "meu-pc"}}, f)
    pasta = os.path.join(base, "GoldTFM")
    os.makedirs(pasta)
    shutil.copy(os.path.join(ROOT, "celular.ps1"), pasta)
    return base, ts, pasta


def _rodar(pasta, ts, porta, *extra):
    cmd = [PWSH, "-NoProfile", "-File", os.path.join(pasta, "celular.ps1"), "-Tailscale", ts, "-Porta", str(porta)] + list(extra)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120)


class _Status(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        self.send_response(200 if self.path == "/api/status" else 404)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *a):
        pass


def test_script_liga_e_desliga_o_acesso():
    if not PWSH or os.name != "posix":
        print("      (pulado: sem PowerShell (pwsh) ou fora de um sistema POSIX)")
        return
    base, ts, pasta = _preparar()
    painel = ThreadingHTTPServer(("127.0.0.1", 0), _Status)                # o Gold TFM aberto
    threading.Thread(target=painel.serve_forever, daemon=True).start()
    try:
        porta = painel.server_address[1]
        r = _rodar(pasta, ts, porta)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "Gold TFM aberto neste computador" in r.stdout and "https://" + NOME in r.stdout
        assert open(os.path.join(base, "args.txt")).read().splitlines() == ["status --json", "serve --bg %d" % porta]
        assert open(os.path.join(pasta, "endereco_celular.txt")).read().strip() == "https://" + NOME
    finally:
        painel.shutdown()
        painel.server_close()
    r = _rodar(pasta, ts, porta)                                           # painel fechado: avisa, mas liga
    assert r.returncode == 0 and "nao esta aberto agora" in r.stdout
    r = _rodar(pasta, ts, porta, "-Desligar")
    assert r.returncode == 0 and "desligado" in r.stdout
    assert open(os.path.join(base, "args.txt")).read().splitlines()[-1] == "serve reset"
    assert not os.path.exists(os.path.join(pasta, "endereco_celular.txt"))


def test_script_explica_o_que_falta():
    if not PWSH or os.name != "posix":
        print("      (pulado: sem PowerShell (pwsh) ou fora de um sistema POSIX)")
        return
    base, ts, pasta = _preparar()
    r = _rodar(pasta, os.path.join(base, "nao-existe"), 8765)
    assert r.returncode == 1 and "nao esta instalado" in r.stdout and "tailscale.com/download" in r.stdout
    base, ts, pasta = _preparar(estado="NeedsLogin")
    r = _rodar(pasta, ts, 8765)
    assert r.returncode == 1 and "nao esta conectado" in r.stdout
    base, ts, pasta = _preparar()
    open(os.path.join(base, "falha_serve"), "w").close()                  # Serve/HTTPS ainda nao ativado na conta
    r = _rodar(pasta, ts, 8765)
    assert r.returncode == 1 and "login.tailscale.com/f/serve" in r.stdout and "Se ele mostrou um link" in r.stdout
    assert not os.path.exists(os.path.join(pasta, "endereco_celular.txt"))


def test_arquivos_para_o_windows():
    raw = open(os.path.join(ROOT, "celular.ps1"), "rb").read()
    assert raw[:3] == b"\xef\xbb\xbf" and b"\n" not in raw.replace(b"\r\n", b"")
    text = raw[3:].decode("utf-8")
    assert all(ord(c) < 128 for c in text)                                # mensagens sem acento: console do Windows
    for proibido in ("??", "?.", "-Parallel", "&&", "||", "Stop-Process", "Remove-Item -Recurse", "funnel"):
        assert proibido not in text, proibido                             # funnel abriria para a internet
    assert "serve --bg $Porta" in text and "serve reset" in text
    for nome, extra in (("CELULAR_LIGAR.bat", b'celular.ps1"\r\n'), ("CELULAR_DESLIGAR.bat", b'celular.ps1" -Desligar\r\n')):
        bat = open(os.path.join(ROOT, nome), "rb").read()
        assert all(b < 128 for b in bat) and bat.startswith(b"@echo off\r\n") and extra in bat and b"-ExecutionPolicy Bypass" in bat
    atalhos = open(os.path.join(ROOT, "atalhos.ps1"), encoding="utf-8-sig").read()
    assert "Nome = 'Gold TFM no celular'" in atalhos and "'CELULAR_LIGAR.bat'" in atalhos
    # o servidor continua escutando so neste computador: o Tailscale entrega o painel aos seus aparelhos
    assert 'os.environ.get("HOST", "127.0.0.1")' in open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
