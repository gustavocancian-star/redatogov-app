"""Compila um .mq5 de grafico (indicador ou script) com o MetaTrader 5 SIMULADO de mt5_grafico.h e conversa com ele.

Usado por test_leitura_ia.py (indicador) e test_configurar_script.py (scripts). Nao e o MetaTrader 5: confere a
logica (posicoes, cores, modos, mouse, cliques, arquivos, modelos salvos), nao a fonte nem o terminal de verdade.
"""
import atexit
import json
import os
import shutil
import subprocess
import tempfile

from test_mq5_syntax import SHIM, compiler, source, to_cpp

HERE = os.path.dirname(os.path.abspath(__file__))
CABECALHO = """#define ulong ulong_do_sistema
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <chrono>
#include <filesystem>
#include <map>
#include <random>
#include <string>
#include <thread>
#include <vector>
#undef ulong
"""
_TEMP = tempfile.mkdtemp()
atexit.register(shutil.rmtree, _TEMP, ignore_errors=True)
_prontos = {}


def compilar(nome, trocar=(), script=False):
    """-> caminho do programa. trocar: pares (texto antigo, texto novo) para variar os parametros do .mq5."""
    chave = (nome, tuple(trocar))
    if chave in _prontos:
        return _prontos[chave]
    texto = source(nome)
    for antigo, novo in trocar:
        assert texto.count(antigo) == 1, "trecho de referencia mudou: %s" % antigo
        texto = texto.replace(antigo, novo)
    exe = os.path.join(_TEMP, "%s_%d" % (nome[:-4], len(_prontos)))
    with open(exe + ".cpp", "w", encoding="ascii") as f:
        f.write(CABECALHO + ("#define SIM_SCRIPT\n" if script else "") + to_cpp(texto, SHIM) +
                '#include "%s"\n' % os.path.join(HERE, "mt5_grafico.h").replace("\\", "/"))
    res = subprocess.run([compiler(), "-std=c++17", "-O1", "-w", "-o", exe, exe + ".cpp"], capture_output=True,
                         text=True, timeout=300)
    assert res.returncode == 0, res.stderr[:4000]
    _prontos[chave] = exe
    return exe


class Terminal:
    """Um programa .mq5 rodando no MetaTrader 5 simulado. manda() envia comandos; mostra() devolve a tela."""

    def __init__(self, nome, pasta, simbolo="GOLD", periodo="5m", script=False, trocar=(), compilados=None, globais=None):
        """globais: arquivo que divide as variaveis globais entre varios graficos do mesmo terminal."""
        env = dict(os.environ, SIM_SIMBOLO=simbolo, SIM_PERIODO=periodo, SIM_GLOBAIS=globais or "")
        if compilados is not None:
            env["SIM_COMPILADOS"] = ",".join(compilados)
        self.avisos, self.graficos, self.modelos, self.globais = [], {}, {}, {}
        self.p = subprocess.Popen([compilar(nome, trocar, script), pasta], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, encoding="utf-8", env=env)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.fecha()

    def fecha(self):
        if self.p.poll() is None:
            self.p.stdin.close()
            self.p.wait(timeout=30)
        self.p.stdout.close()

    def _le(self, ate):
        while True:
            linha = self.p.stdout.readline()
            if not linha:
                raise AssertionError("o programa parou (codigo %s): %s" % (self.p.wait(), self.avisos[-5:]))
            tipo, _, resto = linha.rstrip("\n").partition(" ")
            if tipo == "TELA":
                self.tela = json.loads(resto)
            elif tipo == "GRAFICO":
                g = json.loads(resto)
                self.graficos[g["id"]] = g
            elif tipo == "MODELO":
                m = json.loads(resto)
                self.modelos[m["nome"]] = m
            elif tipo == "GLOBAL":
                k, v = resto.rsplit(" ", 1)
                self.globais[k] = float(v)
            else:
                self.avisos.append(linha.rstrip("\n"))
            if tipo == ate:
                return

    def manda(self, *comandos):
        try:
            self.p.stdin.write("\n".join(comandos) + "\n")
            self.p.stdin.flush()
        except (BrokenPipeError, OSError):
            self._le("TELA")
        return self

    def mostra(self):
        self.manda("mostra")
        self._le("TELA")
        self.tela["objetos"] = {o["nome"]: o for o in self.tela["objetos"]}
        return self.tela

    def lista(self):
        """-> ({id: grafico}, {nome: modelo}) para os scripts."""
        self.graficos, self.modelos, self.globais = {}, {}, {}
        self.manda("lista", "globais", "marco")
        self._le("MARCO")
        return self.graficos, self.modelos

    def candles(self, barras):
        return self.manda(*["barra %d %s" % (b[0], " ".join(repr(float(x)) for x in b[1:5])) for b in barras])


def pulado():
    if compiler():
        return False
    print("      (pulado: sem g++ ou clang++ neste computador)")
    return True
