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
    salva(horizontal.resize((640, 256), Image.LANCZOS), "marca", "logo-janela.png")
    # "GOLD TFM" com o filete dourado, recortado da assinatura, para o cabecalho
    nome = horizontal.crop((699, 248, 1527, 428))
    salva(nome.resize((414, 90), Image.LANCZOS), "marca", "nome.png")


if __name__ == "__main__":
    main()
