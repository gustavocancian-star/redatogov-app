"""Voz neural em portugues, neste computador e sem internet. Roda em um processo separado do Gold TFM.

Quem chama e o voz.py, com o Python do ambiente .voz (criado pelo instalar_voz.py). Fica separado por dois motivos: um
problema na voz nunca derruba a analise, e a biblioteca Piper (licenca GPL-3.0) nao se mistura com o resto do programa.

Entrada e saida: uma linha JSON por pedido.
    {"id": 7, "texto": "...", "modelo": "C:\\...\\pt_BR-faber-medium.onnx", "velocidade": 1.0, "saida": "C:\\...\\fala.wav"}
    {"id": 7, "ok": true, "segundos": 9.8, "ms": 420}
"""
import json
import os
import sys
import time
import wave

OCIOSO = 1800                     # o voz.py encerra este processo depois de tanto tempo sem uso


def main():
    try:
        from piper_tts import PiperVoice, SynthesisConfig
    except ImportError:
        from piper import PiperVoice, SynthesisConfig
    saida = sys.stdout.buffer
    vozes = {}

    def responde(obj):
        saida.write((json.dumps(obj) + "\n").encode("ascii"))
        saida.flush()

    responde({"id": 0, "ok": True, "pronto": True})
    for linha in sys.stdin.buffer:
        if not linha.strip():
            continue
        pedido = {}
        try:
            pedido = json.loads(linha.decode("utf-8"))
            t0, modelo, destino = time.time(), pedido["modelo"], pedido["saida"]
            if modelo not in vozes:
                vozes.clear()                              # so uma voz na memoria por vez
                vozes[modelo] = PiperVoice.load(modelo)
            config = SynthesisConfig(length_scale=1.0 / min(2.0, max(0.5, float(pedido.get("velocidade") or 1.0))))
            parcial = destino + ".tmp"
            with wave.open(parcial, "wb") as w:
                vozes[modelo].synthesize_wav(pedido["texto"], w, syn_config=config)
            with wave.open(parcial, "rb") as w:
                segundos = w.getnframes() / float(w.getframerate())
            os.replace(parcial, destino)
            responde({"id": pedido["id"], "ok": True, "segundos": round(segundos, 2), "ms": round((time.time() - t0) * 1000)})
        except Exception as e:  # noqa: BLE001 - o erro volta para quem pediu, que troca de voz
            responde({"id": pedido.get("id"), "ok": False, "erro": "%s: %s" % (e.__class__.__name__, str(e)[:200])})


if __name__ == "__main__":
    main()
