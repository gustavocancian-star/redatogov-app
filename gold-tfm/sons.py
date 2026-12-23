"""Sinais sonoros do CANCIAN Voice Assistant, sintetizados aqui mesmo (nenhum som de terceiros).

Um desenho para cada tipo de aviso, para reconhecer sem olhar a tela:
    atencao        uma nota suave                      uma estrutura comecou a se formar
    oportunidade   duas notas subindo                  varios criterios convergem
    confirmacao    tres notas subindo, com acorde      os criterios foram atendidos
    risco          duas notas graves descendo          invalidacao, volatilidade, noticia
    critico        o risco, repetido e mais marcado    prioridade critica
    info           um toque curto                      encerramentos e recados do sistema

Os arquivos prontos ficam em static/sons. Para gerar de novo: python sons.py
"""
import array
import io
import math
import os
import sys
import wave

TAXA = 22050                      # a mesma da voz neural: sinal e fala cabem em um arquivo so, sem conversao
PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "sons")
SINAIS = ("atencao", "oportunidade", "confirmacao", "risco", "critico", "info")

# parciais de um sino macio: (multiplo da frequencia, forca, quanto mais rapido some)
SINO = ((1.0, 1.0, 1.0), (2.0, 0.32, 1.7), (3.01, 0.12, 2.6), (4.2, 0.05, 3.8))
GRAVE = ((1.0, 1.0, 1.0), (2.0, 0.45, 1.3), (3.0, 0.20, 1.9), (5.0, 0.07, 3.0))

# (inicio em s, frequencia em Hz, forca, meia-vida em s, timbre)
NOTAS = {
    "atencao": ((0.0, 659.26, 0.80, 0.16, SINO),),
    "oportunidade": ((0.0, 587.33, 0.75, 0.10, SINO), (0.17, 880.00, 0.85, 0.17, SINO)),
    "confirmacao": ((0.0, 523.25, 0.65, 0.10, SINO), (0.13, 659.26, 0.70, 0.12, SINO), (0.26, 783.99, 0.80, 0.24, SINO),
                    (0.26, 1046.50, 0.40, 0.24, SINO)),
    "risco": ((0.0, 440.00, 0.90, 0.10, GRAVE), (0.20, 329.63, 0.95, 0.17, GRAVE)),
    "critico": ((0.0, 440.00, 1.00, 0.07, GRAVE), (0.15, 329.63, 1.00, 0.09, GRAVE), (0.42, 440.00, 1.00, 0.07, GRAVE),
                (0.57, 329.63, 1.00, 0.17, GRAVE)),
    "info": ((0.0, 1174.66, 0.45, 0.05, SINO),),
}
PICO = {"atencao": 0.34, "oportunidade": 0.40, "confirmacao": 0.44, "risco": 0.46, "critico": 0.55, "info": 0.22}


def sintetiza(nome):
    """-> amostras de 16 bits, mono, TAXA Hz."""
    notas = NOTAS[nome]
    fim = max(t + 6.0 * m for t, _f, _a, m, _s in notas)
    n = int(fim * TAXA)
    x = [0.0] * n
    ataque = int(0.006 * TAXA)                             # sobe em 6 ms: sem estalo
    for t0, freq, forca, meia, timbre in notas:
        i0 = int(t0 * TAXA)
        for mult, peso, rapidez in timbre:
            w, k, a = 2 * math.pi * freq * mult / TAXA, math.log(2) * rapidez / (meia * TAXA), forca * peso
            for i in range(n - i0):
                e = a * math.exp(-k * i)
                if e < 1e-4:
                    break
                x[i0 + i] += e * math.sin(w * i) * (min(1.0, i / ataque) if i < ataque else 1.0)
    saida = int(0.03 * TAXA)
    for i in range(saida):                                 # termina em zero
        x[n - 1 - i] *= i / saida
    g = PICO[nome] * 32767 / (max(abs(v) for v in x) or 1.0)
    return array.array("h", (int(round(v * g)) for v in x))


def em_wav(amostras, taxa=TAXA):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        dados = array.array("h", amostras)
        if sys.byteorder == "big":
            dados.byteswap()
        w.writeframes(dados.tobytes())
    return buf.getvalue()


def le_wav(origem):
    """Caminho ou bytes -> (amostras de 16 bits mono, taxa). Recusa o que nao for PCM de 16 bits."""
    with wave.open(io.BytesIO(origem) if isinstance(origem, (bytes, bytearray)) else origem, "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("áudio fora do formato esperado (16 bits)")
        dados, canais, taxa = array.array("h"), w.getnchannels(), w.getframerate()
        dados.frombytes(w.readframes(w.getnframes()))
    if sys.byteorder == "big":
        dados.byteswap()
    return (dados if canais == 1 else dados[::canais]), taxa


def grava():
    os.makedirs(PASTA, exist_ok=True)
    for nome in SINAIS:
        with open(os.path.join(PASTA, nome + ".wav"), "wb") as f:
            f.write(em_wav(sintetiza(nome)))


if __name__ == "__main__":
    grava()
    print("Sinais gravados em", PASTA)
