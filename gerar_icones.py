"""Gera os icones do app a partir do seu desenho (icone/icone_arredondado.webp).

Todos os tamanhos usam o desenho original. Nos pequenos (ate 64 px) a reducao e
feita em etapas (metade por vez) e recebe um pouco de nitidez, para as bordas nao
ficarem moles; o desenho em si nao muda.

Gera:
- icone/icone_16.png ... icone_512.png
- icone/favicon.png (32 px)
- icone/icone.ico (todos os tamanhos: atalhos do Windows, futuro .exe)
- icone/previa_tamanhos.png (para conferir: tamanho real e ampliado)

Uso: python gerar_icones.py
"""
from pathlib import Path

from PIL import Image, ImageFilter

AQUI = Path(__file__).resolve().parent / "icone"
TAMANHOS = [16, 20, 24, 32, 40, 48, 64, 96, 128, 192, 256, 512]


def reduzir(base, tam):
    """Reduz pela metade ate chegar perto e faz o ultimo passo com Lanczos
    (menos borrado que reduzir de 1024 para 24 de uma vez)."""
    im = base
    while im.width // 2 >= tam * 2:
        im = im.resize((im.width // 2, im.height // 2), Image.LANCZOS)
    im = im.resize((tam, tam), Image.LANCZOS)
    if tam <= 64:
        # nitidez leve, mais forte quanto menor o icone
        forca = {16: 160, 20: 150, 24: 140, 32: 120, 40: 100, 48: 90, 64: 70}.get(tam, 80)
        rgb = im.convert("RGB").filter(ImageFilter.UnsharpMask(radius=0.8, percent=forca, threshold=1))
        rgb.putalpha(im.getchannel("A"))
        im = rgb
    return im


def main():
    base = Image.open(AQUI / "icone_arredondado.webp").convert("RGBA")
    icones = {t: reduzir(base, t) for t in TAMANHOS}
    for t, im in icones.items():
        im.save(AQUI / f"icone_{t}.png")
    icones[32].save(AQUI / "favicon.png")
    no_ico = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
    icones[256].save(AQUI / "icone.ico", sizes=[(t, t) for t in no_ico],
                     append_images=[icones[t] for t in no_ico if t != 256])
    # previa: tamanho real em cima; 16, 24 e 32 ampliados 4x (sem suavizar) embaixo
    prev = Image.new("RGBA", (420, 60 + 32 * 4 + 20), (240, 240, 240, 255))
    x = 10
    for t in (16, 20, 24, 32, 40, 48):
        prev.alpha_composite(icones[t], (x, 30 - t // 2 + 5))
        x += t + 10
    x = 10
    for t in (16, 24, 32):
        prev.alpha_composite(icones[t].resize((t * 4, t * 4), Image.NEAREST), (x, 70))
        x += t * 4 + 10
    prev.save(AQUI / "previa_tamanhos.png")
    print("ok: icone.ico, favicon.png e", ", ".join(f"{t}px" for t in TAMANHOS))


if __name__ == "__main__":
    main()
