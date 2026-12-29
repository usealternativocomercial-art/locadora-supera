"""Identidade visual da SUPERA RENT; usa o arquivo original fornecido."""
from functools import lru_cache
from pathlib import Path

LOGO_PATH = Path(__file__).resolve().with_name('logo_supera.webp')


@lru_cache(maxsize=1)
def logo_bytes():
    try:
        return LOGO_PATH.read_bytes()
    except OSError:
        return b''


def desenhar_logo_pdf(canvas, x, centro_y, largura=225, altura=45):
    """Desenha a imagem original, aparando apenas a margem branca na exibição.
    Retorna False se o arquivo não estiver disponível; quem chama fornece texto.
    """
    from io import BytesIO
    from reportlab.lib.utils import ImageReader
    dados = logo_bytes()
    if not dados:
        return False
    try:
        reader = ImageReader(BytesIO(dados))
        w, h = reader.getSize()
    except (OSError, ValueError):
        return False
    altura_imagem = largura * h / w
    canvas.saveState()
    try:
        # A marca é muito horizontal; recorte visual de margem branca sem alterar
        # a arte, as proporções, os pixels nem o arquivo recebido.
        janela = canvas.beginPath()
        janela.rect(x, centro_y-altura/2, largura, altura)
        canvas.clipPath(janela, stroke=0, fill=0)
        canvas.drawImage(reader, x, centro_y-altura_imagem/2,
                         width=largura, height=altura_imagem, mask='auto')
    finally:
        canvas.restoreState()
    return True
