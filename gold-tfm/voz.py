"""Audio do CANCIAN Voice Assistant: sinal sonoro + fala em portugues, em UM arquivo WAV por mensagem.

Um arquivo so por mensagem porque o MetaTrader 5 corta o som que esta tocando quando outro comeca, e porque assim o sinal
e a fala nunca se desencontram. Ordem das vozes:
    1. neural (Piper), neste computador e sem internet, em processo separado (voz_local.py, ambiente .voz)
    2. a voz em portugues instalada no Windows (voz_windows.ps1)
    3. so no navegador: a voz do proprio Chrome (static/assistente.js), quando nenhuma das duas existe
Nenhum texto sai deste computador para gerar a fala.
"""
import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time

import sons

VOZES = {                         # vozes neurais em portugues do Brasil (conjunto de dados CC0)
    "faber": {"nome": "Faber", "arquivo": "pt_BR-faber-medium.onnx", "md5": "9bf6f0670e3651512a786434bd0a6efe"},
    "cadu": {"nome": "Cadu", "arquivo": "pt_BR-cadu-medium.onnx", "md5": "323b2ccfbe2d82de949cac94813855e7"},
}
PADRAO = "faber"
WINDOWS = "windows"               # id da voz do Windows na configuracao
GUARDA = 40                       # quantos arquivos de audio ficam na pasta (os antigos sao apagados)
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def ganho(volume):
    """0 a 100 -> multiplicador. A curva acompanha o ouvido: 50 soa como metade."""
    v = min(100.0, max(0.0, float(volume))) / 100.0
    return v ** 1.6


def junta(sinal, fala=None, volume=100, pausa=0.25):
    """Sinal sonoro + pausa + fala -> amostras prontas, com o volume aplicado e a fala no mesmo patamar do sinal."""
    out = list(sinal or [])
    if fala is not None and len(fala):
        if out:
            # a cauda do sinal ainda soa quando a fala comeca: corta o silencio, nao a nota
            corte = min(len(out), int(0.95 * sons.TAXA))
            out = [v * min(1.0, (corte - i) / (0.12 * sons.TAXA)) for i, v in enumerate(out[:corte])]
            out += [0] * int(pausa * sons.TAXA)
        pico = max(1, max(abs(v) for v in fala))
        k = 0.85 * 32767 / pico
        out += [v * k for v in fala]
    g = ganho(volume)
    return [int(max(-32767, min(32767, v * g))) for v in out]


class Neural:
    """Conversa com o voz_local.py. Sobe o processo no primeiro uso e o encerra depois de meia hora parado."""

    def __init__(self, raiz, comando=None, limite=25.0):
        self.raiz, self.limite, self.comando = raiz, limite, comando
        self.trava = threading.Lock()
        self.proc, self.respostas, self.numero, self.uso, self.falhas = None, None, 0, 0.0, 0

    def python(self):
        base = os.path.join(self.raiz, ".voz")
        for p in (os.path.join(base, "Scripts", "python.exe"), os.path.join(base, "bin", "python")):
            if os.path.isfile(p):
                return p
        return None

    def modelo(self, voz):
        nome = (VOZES.get(voz) or VOZES[PADRAO])["arquivo"]
        path = os.path.join(self.raiz, ".voz", "modelos", nome)
        return path if os.path.isfile(path) and os.path.isfile(path + ".json") else None

    def instaladas(self):
        return [v for v in VOZES if self.modelo(v)] if self.comando or self.python() else []

    def disponivel(self, voz=PADRAO):
        return self.falhas < 3 and bool(self.comando or self.python()) and self.modelo(voz) is not None

    def _liga(self):
        if self.proc and self.proc.poll() is None:
            return
        cmd = self.comando or [self.python(), "-I", os.path.join(self.raiz, "voz_local.py")]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     cwd=self.raiz, creationflags=SEM_JANELA)
        self.respostas = queue.Queue()

        def le(proc, fila):
            for linha in proc.stdout:
                fila.put(linha)
            fila.put(None)
        threading.Thread(target=le, args=(self.proc, self.respostas), name="voz-neural", daemon=True).start()
        self._espera(0, max(self.limite, 40.0))            # a primeira carga abre a biblioteca

    def _espera(self, numero, limite):
        fim = time.monotonic() + limite
        while True:
            try:
                linha = self.respostas.get(timeout=max(0.05, fim - time.monotonic()))
            except queue.Empty:
                raise RuntimeError("a voz neural não respondeu em %d segundos" % limite) from None
            if linha is None:
                raise RuntimeError("a voz neural fechou")
            try:
                r = json.loads(linha.decode("utf-8", "replace"))
            except ValueError:
                continue
            if r.get("id") == numero:
                if not r.get("ok"):
                    raise RuntimeError(r.get("erro") or "a voz neural recusou o texto")
                return r

    def fala(self, texto, voz, velocidade, destino):
        """Grava a fala em `destino`. Erro -> RuntimeError (quem chama troca de voz)."""
        with self.trava:
            try:
                self._liga()
                self.numero += 1
                pedido = {"id": self.numero, "texto": texto, "modelo": self.modelo(voz), "velocidade": velocidade, "saida": destino}
                self.proc.stdin.write((json.dumps(pedido) + "\n").encode("ascii"))
                self.proc.stdin.flush()
                r = self._espera(self.numero, self.limite)
                self.falhas, self.uso = 0, time.monotonic()
                return r
            except (OSError, ValueError, RuntimeError) as e:
                self.falhas += 1
                self._fecha()
                raise RuntimeError(str(e)) from e

    def _fecha(self):
        proc, self.proc = self.proc, None
        if proc:
            try:
                proc.kill()
                proc.wait(5)
            except (OSError, subprocess.TimeoutExpired):
                pass
            for s in (proc.stdin, proc.stdout):
                try:
                    s.close()
                except OSError:
                    pass

    def descansa(self):
        """Encerra o processo parado ha mais de meia hora (libera cerca de 200 MB de memoria)."""
        if self.proc and self.uso and time.monotonic() - self.uso > 1800 and self.trava.acquire(blocking=False):
            try:
                self._fecha()
            finally:
                self.trava.release()

    def encerra(self):
        with self.trava:
            self._fecha()


class VozWindows:
    """A voz em portugues que ja vem no Windows (Microsoft Maria ou Daniel)."""

    def __init__(self, raiz, powershell=None):
        self.script = os.path.join(raiz, "voz_windows.ps1")
        self.powershell = powershell or (shutil.which("powershell") if os.name == "nt" else None)
        self.nomes = None if self.powershell else []       # None: ainda nao conferiu

    def _roda(self, *args, limite=25):
        return subprocess.run([self.powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", self.script,
                               *args], capture_output=True, timeout=limite, creationflags=SEM_JANELA)

    def confere(self):
        """Descobre as vozes em portugues instaladas (leva cerca de 1 segundo; roda uma vez, em segundo plano)."""
        if self.nomes is None:
            try:
                r = self._roda("-Listar")
                saida = r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""
                self.nomes = [x.strip() for x in saida.splitlines() if x.strip()]
            except (OSError, subprocess.TimeoutExpired):
                self.nomes = []
        return self.nomes

    def disponivel(self):
        return bool(self.nomes)

    def fala(self, texto, velocidade, destino):
        entrada = destino + ".txt"
        with open(entrada, "w", encoding="utf-8") as f:
            f.write(texto)
        try:
            ritmo = round(10 * (float(velocidade) - 1.0))
            r = self._roda("-Texto", entrada, "-Saida", destino, "-Ritmo", str(ritmo))
        except (OSError, subprocess.TimeoutExpired) as e:
            raise RuntimeError("a voz do Windows não respondeu (%s)" % e.__class__.__name__) from e
        finally:
            try:
                os.remove(entrada)
            except OSError:
                pass
        if r.returncode != 0 or not os.path.isfile(destino):
            raise RuntimeError("voz do Windows: %s" % r.stdout.decode("utf-8", "replace").strip()[:160])


class Voz:
    """Monta o arquivo de audio de cada mensagem. `erro(onde, excecao)` registra falhas sem parar nada."""

    def __init__(self, raiz, pasta=None, neural=None, windows=None, erro=None):
        self.raiz = raiz
        self.pasta = pasta or os.path.join(raiz, "audio")
        self.neural = neural or Neural(raiz)
        self.windows = windows or VozWindows(raiz)
        self.erro = erro or (lambda onde, e: None)
        self.ultimo_erro = None
        self._sinais = {}

    def sinal(self, nome):
        if nome not in self._sinais:
            try:
                self._sinais[nome], taxa = sons.le_wav(os.path.join(sons.PASTA, nome + ".wav"))
                if taxa != sons.TAXA:
                    raise ValueError("taxa inesperada")
            except (OSError, ValueError, EOFError):
                self._sinais[nome] = sons.sintetiza(nome)  # arquivo apagado ou trocado: gera de novo
        return self._sinais[nome]

    def lista(self):
        """As vozes que o usuario pode escolher, com o que ja esta pronto para usar."""
        prontas = self.neural.instaladas()
        out = [{"id": v, "nome": "%s (neural, sem internet)" % d["nome"], "pronta": v in prontas} for v, d in VOZES.items()]
        nomes = self.windows.nomes or []
        out.append({"id": WINDOWS, "nome": "Voz do Windows%s" % (" (%s)" % nomes[0] if nomes else ""), "pronta": bool(nomes)})
        return out

    def motor(self, voz):
        """Qual motor vai falar: a voz escolhida; se ela nao estiver pronta, a proxima da ordem. None: so o Chrome sabe falar."""
        ordem = ([WINDOWS] if voz == WINDOWS else []) + [voz if voz in VOZES else PADRAO] + [v for v in VOZES if v != voz] + [WINDOWS]
        return next((v for v in ordem if (self.windows.disponivel() if v == WINDOWS else self.neural.disponivel(v))), None)

    def _nome(self, *partes):
        return hashlib.sha1("|".join(str(p) for p in partes).encode("utf-8")).hexdigest()[:20]

    def narra(self, texto, voz=PADRAO, velocidade=1.0):
        """-> (amostras, motor usado) da fala sozinha. Guarda em disco para nao gerar duas vezes. (None, None) sem voz."""
        os.makedirs(self.pasta, exist_ok=True)
        for _tentativa in range(3):
            motor = self.motor(voz)
            if motor is None:
                return None, None
            path = os.path.join(self.pasta, "fala_%s.wav" % self._nome(texto, motor, "%.2f" % velocidade))
            try:
                if not os.path.isfile(path):
                    if motor == WINDOWS:
                        self.windows.fala(texto, velocidade, path)
                    else:
                        self.neural.fala(texto, motor, velocidade, path)
                    self._limpa()
                amostras, taxa = sons.le_wav(path)
                if taxa != sons.TAXA or not len(amostras):
                    raise RuntimeError("a voz gravou um áudio fora do formato")
                self.ultimo_erro = None
                return amostras, motor
            except (RuntimeError, OSError, ValueError, EOFError) as e:
                self.ultimo_erro = str(e)[:200]
                self.erro("voz", e)
                try:
                    os.remove(path)
                except OSError:
                    pass
                if motor == WINDOWS:
                    self.windows.nomes = []                # nao insiste em uma voz que falhou
                elif self.neural.falhas < 3:
                    self.neural.falhas = max(self.neural.falhas, 2)      # a proxima falha troca de motor
        return None, None

    def monta(self, sinal=None, texto=None, voz=PADRAO, velocidade=1.0, volume=100):
        """-> {"wav": bytes, "segundos": x, "motor": ...}. Sem voz disponivel, sai so o sinal e motor None."""
        fala, motor = self.narra(texto, voz, velocidade) if texto else (None, None)
        am = junta(self.sinal(sinal) if sinal else None, fala, volume)
        return {"wav": sons.em_wav(am), "segundos": round(len(am) / float(sons.TAXA), 2), "motor": motor, "falou": fala is not None}

    def _limpa(self):
        try:
            arqs = [os.path.join(self.pasta, n) for n in os.listdir(self.pasta) if n.startswith("fala_") and n.endswith(".wav")]
            for p in sorted(arqs, key=os.path.getmtime)[:-GUARDA]:
                os.remove(p)
        except OSError:
            pass


# ------------------------------------------------------------------ alto-falantes deste computador

class AltoFalante:
    """Toca pelo proprio programa, sem depender do navegador nem do MetaTrader 5 (so Windows)."""

    def __init__(self, pasta, winsound=None):
        self.pasta = pasta
        self.api = winsound
        if self.api is None and os.name == "nt":
            try:
                import winsound as api
                self.api = api
            except ImportError:
                self.api = None
        self.erro, self._n = None, 0

    def disponivel(self):
        return self.api is not None

    def toca(self, wav):
        """Comeca a tocar e volta na hora. -> True se o Windows aceitou."""
        if not self.api:
            return False
        self._n = (self._n + 1) % 4                        # o arquivo em uso nao pode ser regravado
        path = os.path.join(self.pasta, "tocando_%d.wav" % self._n)
        try:
            os.makedirs(self.pasta, exist_ok=True)
            self.para()
            with open(path, "wb") as f:
                f.write(wav)
            self.api.PlaySound(path, self.api.SND_FILENAME | self.api.SND_ASYNC | self.api.SND_NODEFAULT)
            self.erro = None
            return True
        except (OSError, RuntimeError) as e:
            self.erro = str(e)[:160]
            return False

    def para(self):
        if self.api:
            try:
                self.api.PlaySound(None, 0)                # None: para o que estiver tocando
            except (OSError, RuntimeError):
                pass


if __name__ == "__main__":                                 # teste rapido: python voz.py "texto" saida.wav
    v = Voz(os.path.dirname(os.path.abspath(__file__)))
    v.windows.confere()
    r = v.monta("oportunidade", sys.argv[1] if len(sys.argv) > 1 else "Cancian. Teste de voz.")
    print("motor: %s, %.1f segundos%s" % (r["motor"], r["segundos"], ", erro: %s" % v.ultimo_erro if v.ultimo_erro else ""))
    if len(sys.argv) > 2:
        with open(sys.argv[2], "wb") as f:
            f.write(r["wav"])
