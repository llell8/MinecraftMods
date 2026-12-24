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
GLINT_GRAY = (62, 86, 66)       # dull haze between the streaks
GLINT_GREEN = (100, 160, 84)    # venom streaks
ARMOR_STRENGTH = 0.85           # armor covers more of the screen, so it is dimmer

# Sword effect, drawn on the vanilla sword's own 16x16 pixel grid.
SWORDS = ("wooden", "stone", "copper", "iron", "golden", "diamond", "netherite")
VENOM_DARK, VENOM, VENOM_BRIGHT = (58, 112, 48), (112, 196, 72), (196, 255, 120)
FRAMES, FRAMETIME = 64, 2       # 6.4 second loop

# Blade pixels shared by every vanilla sword, without the lower outline.
BLADE = [(x, y) for y in range(10) for x in range(13 - y, 17 - y) if x < 15]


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


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def running_venom():
    """Two streaks, half a loop apart, wind from tip to guard along the blade's edge."""
    trail, length = 10, 16
    frames = []
    for f in range(FRAMES):
        img = Image.new("RGBA", (16, 16))
        heads = [(f / FRAMES + half) % 1 * (length + trail) for half in (0, 0.5)]
        for x, y in BLADE:
            along, across = (14 - x) + (y - 1), x + y - 15
            # Odd steps stay just inside the outline; even ones weave onto it or back in.
            side = -1 if along % 2 else (-2 if math.sin(along * 0.9) > -0.3 else 0)
            behind = min((h - along for h in heads if h >= along), default=trail)
            if across == side and behind < trail:
                fade = 1 - behind / trail
                colour = VENOM_BRIGHT if behind < 1.5 else mix(VENOM_DARK, VENOM, fade)
                img.putpixel((x, y), colour + (round(255 * min(1, fade * 1.6)),))
        frames.append(img)
    return frames


# Vanilla handheld transforms, repeated because the effect is a flat sheet, not an item layer.
DISPLAY = {
    "thirdperson_righthand": {"rotation": [0, -90, 55], "translation": [0, 4, 0.5], "scale": [0.85] * 3},
    "thirdperson_lefthand": {"rotation": [0, 90, -55], "translation": [0, 4, 0.5], "scale": [0.85] * 3},
    "firstperson_righthand": {"rotation": [0, -90, 25], "translation": [1.13, 3.2, 1.13], "scale": [0.68] * 3},
    "firstperson_lefthand": {"rotation": [0, 90, -25], "translation": [1.13, 3.2, 1.13], "scale": [0.68] * 3},
    "ground": {"translation": [0, 2, 0], "scale": [0.5] * 3},
    "head": {"rotation": [0, 180, 0], "translation": [0, 13, 7]},
    "fixed": {"rotation": [0, 180, 0]},
}


def write_effect(name, frames):
    """Save an effect's animation and a model that lays it flat on both sides of the sword."""
    strip = Image.new("RGBA", (16, 16 * len(frames)))
    for i, frame in enumerate(frames):
        strip.paste(frame, (0, 16 * i))
    path = PACK / f"assets/minecraft/textures/item/hydra/{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    strip.save(path, optimize=True)
    write_json(Path(f"{path}.mcmeta"), {"animation": {"frametime": FRAMETIME}})

    def sheet(z, side, uv):
        return {"from": [0, 0, z], "to": [16, 16, z], "shade": False, "light_emission": 8,
                "faces": {side: {"uv": uv, "texture": "#effect"}}}
    texture = f"minecraft:item/hydra/{name}"
    write_json(PACK / f"assets/minecraft/models/item/hydra/{name}.json", {
        "gui_light": "front", "textures": {"effect": texture, "particle": texture},
        "display": DISPLAY,
        "elements": [sheet(8.52, "south", [0, 0, 16, 16]), sheet(7.48, "north", [16, 0, 0, 16])]})
    return {"type": "minecraft:model", "model": texture}


def write_swords():
    venom = write_effect("running_venom", running_venom())
    for tier in SWORDS:
        write_json(PACK / f"assets/minecraft/items/{tier}_sword.json", {"model": {
            "type": "minecraft:composite", "models": [
                {"type": "minecraft:model", "model": f"minecraft:item/{tier}_sword"}, venom]}})


def main():
    shutil.rmtree(PACK, ignore_errors=True)
    write_json(PACK / "pack.mcmeta", {"pack": {
        "description": "\u00a72Poison Hydra\u00a7r\n\u00a77Venom on every blade",
        "min_format": 75, "max_format": 75}})

    misc = PACK / "assets/minecraft/textures/misc"
    misc.mkdir(parents=True)
    for name, strength in (("item", 1.0), ("armor", ARMOR_STRENGTH)):
        path = misc / f"enchanted_glint_{name}.png"
        glint_texture(strength).save(path, optimize=True)
        write_json(Path(f"{path}.mcmeta"), {"texture": {"blur": True}})
    write_swords()
    glint_texture().save(PACK / "pack.png")

    ZIP.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(PACK.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(PACK))
    print(f"wrote {ZIP} ({ZIP.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
