"""Candles de teste: passeio aleatorio com semente fixa (sempre os mesmos) e com cara de ouro.

A volatilidade muda aos poucos e o preco faz varreduras, tendencias e lateralidades; serve para conferir regras em
muitos graficos diferentes, nao para medir estrategia nenhuma.
"""
import random

T0 = 1_794_398_400                 # quarta-feira, com o mercado aberto, multiplo de 4 h


def barras(semente, n=700, passo=300, fim=T0, preco=4000.0, vol=1.6):
    """[[t, o, h, l, c, v]] com a ultima barra comecando em `fim`."""
    r, out, p, s, drift = random.Random(semente), [], preco, vol, 0.0
    for i in range(n):
        s = min(max(s * (1.0 + r.gauss(0, 0.06)), vol * 0.4), vol * 2.6)
        if r.random() < 0.02:
            drift = r.gauss(0, 0.25) * vol
        o = p
        pts = [o]
        for _ in range(6):
            pts.append(pts[-1] + drift / 6 + r.gauss(0, s / 2.2))
        if r.random() < 0.05:                                  # pavio longo: o que costuma varrer topos e fundos
            pts.insert(3, pts[3] + r.choice((-1, 1)) * s * r.uniform(1.5, 3.0))
        p = pts[-1]
        out.append([fim - (n - 1 - i) * passo] + [round(x, 2) for x in (o, max(pts), min(pts), p)] + [float(r.randint(80, 900))])
    return out
