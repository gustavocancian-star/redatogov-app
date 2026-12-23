"""Instala a voz neural em portugues (Piper) em um ambiente proprio, a pasta .voz. Chamado pelo instalador e pelo INSTALAR_VOZ.bat.

    python instalar_voz.py            instala a voz Faber (padrao)
    python instalar_voz.py cadu       instala tambem a voz Cadu

Baixa cerca de 130 MB na primeira vez (biblioteca em pypi.org e voz em huggingface.co) e depois funciona sem internet.
Pode ser executado de novo: reaproveita o que ja estiver certo. Se falhar, o Gold TFM usa a voz do Windows.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request

import voz

RAIZ = os.path.dirname(os.path.abspath(__file__))
FONTE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/%s/medium/%s"


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def baixa(url, destino):
    """Baixa para um arquivo provisorio e so troca o nome no fim: um download interrompido nunca fica pela metade."""
    parcial = destino + ".parcial"
    pedido = urllib.request.Request(url, headers={"User-Agent": "gold-tfm"})
    with urllib.request.urlopen(pedido, timeout=60) as r, open(parcial, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 18)
    os.replace(parcial, destino)


def modelo(nome, raiz=RAIZ, baixar=baixa):
    """Garante o arquivo da voz, conferido pelo codigo de integridade. -> caminho."""
    v = voz.VOZES[nome]
    pasta = os.path.join(raiz, ".voz", "modelos")
    os.makedirs(pasta, exist_ok=True)
    path = os.path.join(pasta, v["arquivo"])
    if not os.path.isfile(path + ".json"):
        baixar(FONTE % (nome, v["arquivo"] + ".json"), path + ".json")
    if not os.path.isfile(path) or md5(path) != v["md5"]:
        baixar(FONTE % (nome, v["arquivo"]), path)
        if md5(path) != v["md5"]:
            os.remove(path)
            raise RuntimeError("o arquivo da voz chegou diferente do esperado e foi descartado")
    return path


def ambiente(raiz=RAIZ, python=None):
    """Garante o ambiente .voz com a biblioteca de voz. -> caminho do Python dele."""
    base = os.path.join(raiz, ".voz")
    exe = os.path.join(base, "Scripts", "python.exe") if os.name == "nt" else os.path.join(base, "bin", "python")

    def funciona():
        return os.path.isfile(exe) and subprocess.run([exe, "-I", "-c", "import piper_tts, onnxruntime"], capture_output=True).returncode == 0
    if funciona():
        return exe
    for sobra in ("Scripts", "Lib", "lib", "lib64", "bin", "Include", "include"):      # ambiente quebrado: refaz, sem perder as vozes
        alvo = os.path.join(base, sobra)
        if os.path.islink(alvo):
            os.unlink(alvo)
        elif os.path.isdir(alvo):
            shutil.rmtree(alvo)
    subprocess.run([python or sys.executable, "-m", "venv", base], check=True)
    subprocess.run([exe, "-m", "pip", "install", "--disable-pip-version-check", "--quiet", "-r",
                    os.path.join(raiz, "requisitos_voz.txt")], check=True)
    if not funciona():
        raise RuntimeError("a biblioteca de voz foi instalada, mas não abriu neste computador")
    return exe


def instala(nomes=(voz.PADRAO,), raiz=RAIZ, passo=print):
    passo("Preparando o ambiente da voz (.voz)...")
    ambiente(raiz)
    for nome in nomes:
        passo("Baixando a voz %s (63 MB, só na primeira vez)..." % voz.VOZES[nome]["nome"])
        modelo(nome, raiz)
    passo("Testando a voz...")
    v = voz.Voz(raiz, neural=voz.Neural(raiz))
    try:
        r = v.monta("info", "Cancian. A voz está pronta.", voz=nomes[0])
    finally:
        v.neural.encerra()
    if r["motor"] not in voz.VOZES:
        raise RuntimeError(v.ultimo_erro or "a voz não gerou áudio")
    passo("Voz pronta (%.1f segundos de teste)." % r["segundos"])
    return r


if __name__ == "__main__":
    escolhidas = [a.lower() for a in sys.argv[1:] if a.lower() in voz.VOZES] or [voz.PADRAO]
    try:
        instala(escolhidas)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as e:
        print("Não consegui instalar a voz neural: %s" % e)
        print("O Gold TFM continua funcionando com a voz do Windows. Para tentar de novo: INSTALAR_VOZ.bat")
        raise SystemExit(1)
