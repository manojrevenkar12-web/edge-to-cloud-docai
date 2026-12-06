"""Renders a document page to an image and degrades it the way scanners and phone cameras do."""
from __future__ import annotations

import random
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
WIDTH, MARGIN, LINE = 1100, 48, 34


@lru_cache(maxsize=4)
def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT, size)


def render(lines: list[str], quality: str, seed: int) -> Image.Image:
    r = random.Random(seed)
    h = MARGIN * 2 + LINE * len(lines)
    img = Image.new("L", (WIDTH, h), 255)
    draw = ImageDraw.Draw(img)
    for i, text in enumerate(lines):
        draw.text((MARGIN, MARGIN + i * LINE), text, fill=0, font=_font(26 if i == 1 else 22))
    if quality in ("digital", "clean_scan"):
        return img if quality == "digital" else img.filter(ImageFilter.GaussianBlur(0.4))
    rng = np.random.default_rng(seed)
    if quality == "poor_scan":
        small = img.resize((int(img.width * 0.8), int(img.height * 0.8)), Image.BILINEAR)
        img = small.rotate(r.uniform(-1.5, 1.5), expand=True, fillcolor=255).filter(ImageFilter.GaussianBlur(0.85))
        a = np.asarray(img, dtype=np.float32)
        a = a * r.uniform(0.75, 0.9) + 35 + rng.normal(0, 17, a.shape)
    else:  # phone_photo: low resolution, uneven light, blur
        small = img.resize((int(img.width * 0.55), int(img.height * 0.55)), Image.BILINEAR)
        img = small.rotate(r.uniform(-2.5, 2.5), expand=True, fillcolor=235).filter(ImageFilter.GaussianBlur(0.8))
        a = np.asarray(img, dtype=np.float32)
        grad = np.linspace(r.uniform(-35, 0), r.uniform(0, 35), a.shape[1])[None, :]
        a = a * 0.85 + 25 + grad + rng.normal(0, 10, a.shape)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
