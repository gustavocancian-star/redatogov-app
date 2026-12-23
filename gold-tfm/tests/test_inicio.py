"""Abertura do programa com a porta ja ocupada: o proprio Gold TFM (mesma versao) so abre o navegador; uma versao
anterior aberta e avisada (senao ela continuaria rodando o codigo antigo e o usuario nao veria a versao nova).
E a atualizacao: a versao instalada e guardada antes de ser trocada.

    python tests/test_inicio.py
"""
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
PWSH = shutil.which("pwsh") or next((p for p in ("/opt/pwsh-tool/pwsh",) if os.path.exists(p)), None)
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
        assert r.returncode != 0 and "versao anterior do Gold TFM" in saida and "Feche a janela dela" in saida, saida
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
    comum = open(os.path.join(ROOT, "atalhos.ps1"), encoding="utf-8-sig").read()
    assert "function Wait-GoldTfmFechado" in comum and "'http://127.0.0.1:8765/api/status'" in comum
    assert text.index("Wait-GoldTfmFechado 'atualizar'") < text.index("Step 1 'Copiando a plataforma'")    # antes de copiar
    assert "Stop-Process" not in text + comum                               # so pede; nao fecha nada a forca
    assert open(os.path.join(ROOT, "VERSION"), encoding="ascii").read().strip() == app.VERSION


RODA_COPIA = r"""
$ErrorActionPreference = 'Stop'
$arvore = [System.Management.Automation.Language.Parser]::ParseFile($env:T_SCRIPT, [ref]$null, [ref]$null)
$f = $arvore.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Save-VersaoAnterior' }, $true)[0]
. ([scriptblock]::Create($f.Extent.Text))
function robocopy {                       # imita o do Windows: copia a arvore, menos as pastas pedidas; 1 = copiou, 16 = erro
    $de, $para = $args[0], $args[1]
    if ($env:T_FALHA) { $global:LASTEXITCODE = 16; return }
    $fora = @($args[($args.IndexOf('/XD') + 1)..($args.Count - 1)] | Where-Object { -not $_.StartsWith('/') })
    foreach ($a in Get-ChildItem -LiteralPath $de -Recurse -File -Force) {
        $rel = $a.FullName.Substring($de.Length + 1)
        if (@($rel -split '[\\/]' | Where-Object { $fora -contains $_ }).Count) { continue }
        $d = [IO.Path]::Combine($para, $rel)
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($d)); Copy-Item -LiteralPath $a.FullName -Destination $d
    }
    $global:LASTEXITCODE = 1
}
try { $c = Save-VersaoAnterior $env:T_INSTALADA '3.0.0'; "COPIA:$c" } catch { "ERRO:" + $_.Exception.Message }
"""


def test_atualizar_guarda_a_versao_anterior():
    """A versao instalada (com historico e configuracoes) vai para Documentos antes de qualquer arquivo ser trocado."""
    text = open(os.path.join(ROOT, "instalar.ps1"), encoding="utf-8-sig").read()
    corpo = text[text.index("Step 1 'Copiando a plataforma'"):]
    assert corpo.index("Save-VersaoAnterior $Dest") < corpo.index("Copy-Plataforma $Src $Dest")
    if not PWSH or os.name != "posix":
        print("      (parte pulada: sem PowerShell (pwsh) ou fora de um sistema POSIX)")
        return
    casa = tempfile.mkdtemp()
    try:
        inst = os.path.join(casa, "GoldTFM")
        arquivos = {"app.py": "velho", "VERSION": "2.0.1\n", "config.json": "{}", "INSTALAR.bat": "x", "historico_ia/2026-12.jsonl": "marcas",
                    ".venv/Scripts/python.exe": "grande", "__pycache__/app.pyc": "z", "mt5/OURO_Medias.mq5": "antigo"}
        for nome, texto in arquivos.items():
            os.makedirs(os.path.dirname(os.path.join(inst, nome)), exist_ok=True)
            with open(os.path.join(inst, nome), "w") as f:
                f.write(texto)

        def roda(**extra):
            env = dict(os.environ, T_SCRIPT=os.path.join(ROOT, "instalar.ps1"), T_INSTALADA=inst, HOME=casa, USERPROFILE=casa, **extra)
            r = subprocess.run([PWSH, "-NoProfile", "-NonInteractive", "-Command", RODA_COPIA], capture_output=True, text=True, timeout=120, env=env)
            assert r.returncode == 0, r.stderr[-1500:]
            return r.stdout.strip().splitlines()[-1]

        fim = roda()
        assert fim.startswith("COPIA:") and "2.0.1 guardada em " in fim, fim
        copia = fim[6:]
        achados = {os.path.relpath(os.path.join(d, a), copia).replace(os.sep, "/") for d, _, aa in os.walk(copia) for a in aa}
        assert achados == {"app.py", "VERSION", "config.json", "INSTALAR.bat", "historico_ia/2026-12.jsonl", "mt5/OURO_Medias.mq5"}, achados
        assert "Gold TFM - versoes anteriores" in copia and copia.startswith(casa)
        assert roda(T_FALHA="1").startswith("ERRO:") and "não mudei nada" in roda(T_FALHA="1")      # sem copia, nao atualiza
        with open(os.path.join(inst, "VERSION"), "w") as f:
            f.write("3.0.0\n")
        assert roda() == "COPIA:"                                                                     # mesma versao: nada a guardar
        shutil.rmtree(inst)
        assert roda() == "COPIA:"                                                                     # primeira instalacao
    finally:
        shutil.rmtree(casa, ignore_errors=True)


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
