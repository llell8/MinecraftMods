#!/usr/bin/env python3
"""Generates the Poison Hydra resource pack (Minecraft 1.21.11) and its zip.

    python3 generate.py      (needs Pillow)

pack/ is rebuilt from scratch on every run, so change the art here, not there.
"""
import json
import math
import random
import shutil
import zipfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
PACK = HERE / "pack"
ZIP = HERE / "build" / "PoisonHydra.zip"

# Enchantment glint. The game adds this light on top of the item, and squares it
# first, so mid-tones come out much darker in game than they look here.
GLINT_GRAY = (100, 132, 104)     # dull haze between the streaks
GLINT_GREEN = (142, 216, 122)   # venom streaks
ARMOR_STRENGTH = 0.85           # armor covers more of the screen, so it is dimmer


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def glint_texture(strength=1.0, size=128):
    """Tileable winding streaks. The game scrolls this over enchanted items."""
    rng = random.Random(9)
    turn = 2 * math.pi / size

    def streaks(count):
        return [(rng.randrange(size), rng.uniform(2, 6), rng.uniform(0.35, 1))
                for _ in range(count)]

    def level(v, lines):
        total = 0
        for centre, width, power in lines:
            d = abs((v - centre + size / 2) % size - size / 2)
            total += power * math.exp(-(d / width) ** 2)
        return min(1, total)

    # Whole waves and whole-number slopes across the tile keep the edges seamless.
    serpents, veins = streaks(12), streaks(10)
    img = Image.new("RGB", (size, size))
    for x in range(size):
        for y in range(size):
            a = level(x + 7 * math.sin(2 * turn * y), serpents)
            b = level(y + x + 5 * math.sin(3 * turn * x), veins)
            venom = min(1, 0.75 * a + 0.55 * b)
            haze = 0.75 + 0.25 * math.sin(turn * (x + 2 * y))
            img.putpixel((x, y), tuple(
                round(strength * (g * haze * (1 - venom) + v * venom))
                for g, v in zip(GLINT_GRAY, GLINT_GREEN)))
    return img


def main():
    shutil.rmtree(PACK, ignore_errors=True)
    write_json(PACK / "pack.mcmeta", {"pack": {
        "description": "\u00a72Poison Hydra\u00a7r\n\u00a77Venom-green enchantments",
        "min_format": 75, "max_format": 75}})

    misc = PACK / "assets/minecraft/textures/misc"
    misc.mkdir(parents=True)
    for name, strength in (("item", 1.0), ("armor", ARMOR_STRENGTH)):
        path = misc / f"enchanted_glint_{name}.png"
        glint_texture(strength).save(path, optimize=True)
        write_json(Path(f"{path}.mcmeta"), {"texture": {"blur": True}})
    glint_texture().save(PACK / "pack.png")

    ZIP.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(PACK.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(PACK))
    print(f"wrote {ZIP} ({ZIP.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
