"""Prepara as pecas da marca que o programa usa, a partir dos arquivos oficiais desta pasta.

    python marca/gera.py          (precisa do Pillow; o programa instalado nao usa este arquivo)

Nada e redesenhado: sao copias, reducoes proporcionais e recortes exatos dos arquivos recebidos. As duas pecas para
celular e tablet (icon-maskable e apple-touch-icon) so trocam os cantos transparentes do icone pelo azul do proprio icone,
porque esses sistemas nao aceitam transparencia.
"""
import os
import shutil

from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(os.path.dirname(AQUI), "static")
FUNDO = (0x0A, 0x14, 0x23)                    # azul da marca, medido no arquivo


def abre(nome):
    return Image.open(os.path.join(AQUI, nome))


def salva(im, *caminho):
    destino = os.path.join(STATIC, *caminho)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    im.save(destino, optimize=True)
    print("%-28s %4d x %-4d %6d bytes" % ("/".join(caminho), im.width, im.height, os.path.getsize(destino)))


def main():
    icone, horizontal = abre("GoldTFM_icone_simplificado.png").convert("RGBA"), abre("GoldTFM_logo_horizontal.png").convert("RGB")
    shutil.copyfile(os.path.join(AQUI, "GoldTFM.ico"), os.path.join(STATIC, "GoldTFM.ico"))
    for lado in (32, 192, 512):
        salva(icone.resize((lado, lado), Image.LANCZOS), "icon-%d.png" % lado)
    cheio = Image.new("RGBA", icone.size, FUNDO + (255,))
    cheio.alpha_composite(icone)
    cheio = cheio.convert("RGB")
    salva(cheio.resize((512, 512), Image.LANCZOS), "icon-maskable-512.png")
    salva(cheio.resize((180, 180), Image.LANCZOS), "apple-touch-icon.png")
    # assinatura completa: tela de abertura (pagina e janela do programa)
    salva(horizontal.resize((1200, 480), Image.LANCZOS), "marca", "logo.png")
    for escala in (100, 125, 150, 200):       # janela do programa: uma por escala de tela, porque o Tk nao reduz imagem com qualidade
        salva(horizontal.resize((320 * escala // 100, 128 * escala // 100), Image.LANCZOS), "marca", "janela_%d.png" % escala)
        salva(icone.resize((36 * escala // 100, 36 * escala // 100), Image.LANCZOS), "marca", "cartao_%d.png" % escala)
    # "GOLD TFM" com o filete dourado, recortado da assinatura, para o cabecalho
    nome = horizontal.crop((699, 248, 1527, 428))
    salva(nome.resize((414, 90), Image.LANCZOS), "marca", "nome.png")
    # painel do indicador no MetaTrader 5: icone e nome sobre o azul da marca. O MT5 nao redimensiona imagem: uma por escala de tela
    letras = horizontal.crop((707, 252, 1520, 368))
    for escala in (100, 125, 150, 200):
        def px(v):
            return int(round(v * escala / 100))
        alto = px(26)
        largo = px(15) * letras.width // letras.height
        faixa = Image.new("RGB", (px(36) + largo + px(4), alto), FUNDO)
        faixa.paste(cheio.resize((alto, alto), Image.LANCZOS), (px(5), 0))
        faixa.paste(letras.resize((largo, px(15)), Image.LANCZOS), (px(36), (alto - px(15)) // 2))
        destino = os.path.join(STATIC, "marca", "mt5", "marca_%d.bmp" % escala)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        faixa.save(destino)
        print("marca/mt5/marca_%d.bmp %d x %d" % (escala, faixa.width, faixa.height))


if __name__ == "__main__":
    main()
