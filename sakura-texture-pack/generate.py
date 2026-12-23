#!/usr/bin/env python3
"""Generates the Sakura Swords resource pack (Minecraft 1.21.11) and its zip.

    python3 generate.py      (needs Pillow)

pack/ is rebuilt from scratch on every run, so change the art here, not there.
The swords keep their vanilla textures; the petals and glint are drawn here.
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
ZIP = HERE / "build" / "SakuraSwords.zip"
ITEM = PACK / "assets/minecraft/textures/item/sakura"
MODELS = PACK / "assets/minecraft/models/item/sakura"
ITEMS = PACK / "assets/minecraft/items"

TIERS = ("wooden", "stone", "copper", "iron", "golden", "diamond", "netherite")
BLADE_TINT = 0xFFD6E6      # multiplied over the vanilla sword; 0xFFFFFF = no tint
GLINT = (225, 45, 120)     # enchantment glint at its brightest

PINK_DARK, PINK, PINK_MID, PINK_LIGHT = (
    "#a33a68", "#e8709f", "#f79cbf", "#ffc9dd")
GOLD = "#ffd866"

AURA_FRAMES = 64    # 1 tick each
AURA = 24           # petal sheet frame size: 1 texel per model unit, same pixels as the sword


def rgba(hex_colour, alpha=255):
    h = hex_colour.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (alpha,)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def save_animation(name, frames, frametime):
    w, h = frames[0].size
    strip = Image.new("RGBA", (w, h * len(frames)))
    for i, frame in enumerate(frames):
        strip.paste(frame, (0, i * h))
    ITEM.mkdir(parents=True, exist_ok=True)
    strip.save(ITEM / f"{name}.png", optimize=True)
    write_json(ITEM / f"{name}.png.mcmeta",
               {"animation": {"frametime": frametime, "width": w, "height": h}})


# --- enchantment glint -----------------------------------------------------

def glint_texture(size=128):
    """Tileable crossing streaks. The game scrolls this over enchanted items."""
    rng = random.Random(3)
    def streaks(count):
        lines = [(rng.randrange(size), rng.uniform(1.5, 5), rng.uniform(0.25, 1))
                 for _ in range(count)]
        def level(v):
            total = 0
            for centre, width, power in lines:
                d = abs((v - centre + size / 2) % size - size / 2)
                total += power * math.exp(-(d / width) ** 2)
            return min(1, total)
        return [level(v) for v in range(size)]
    upright, slanted = streaks(9), streaks(9)
    img = Image.new("RGB", (size, size))
    for x in range(size):
        for y in range(size):
            # Whole-number slope across the tile keeps the edges seamless.
            v = 0.15 + 0.4 * upright[x] + 0.4 * slanted[(y + x // 2 * 2) % size]
            img.putpixel((x, y), tuple(round(c * v) for c in GLINT))
    return img


# --- petals ----------------------------------------------------------------

# Drawn on the sword's own 16x pixel grid.
# o = shade, m = mid, l = light, w = highlight, g = gold.
PETALS = [["wl", "lm"], ["wl"], ["lw", "ml"], ["w", "m"]]
BUD = ["l"]
BLOSSOM = [".w.", "wgw", ".w."]
CODES = {"o": PINK_DARK, "m": PINK, "l": PINK_MID, "w": PINK_LIGHT, "g": GOLD}
# The game darkens held items, so the petals around them use brighter pinks than the icon.
HELD_CODES = {"o": "#f0649c", "m": "#ff8ebb", "l": "#ffb0cf", "w": "#ffd6e6", "g": "#ffe27a"}


def stamp(img, sprite, cx, cy, codes=CODES):
    h, w = len(sprite), len(sprite[0])
    x0, y0 = round(cx - w / 2), round(cy - h / 2)
    for j, row in enumerate(sprite):
        for i, code in enumerate(row):
            if code == ".":
                continue
            x, y = x0 + i, y0 + j
            if 0 <= x < img.width and 0 <= y < img.height:
                img.putpixel((x, y), rgba(codes[code]))


def aura_frames():
    """Flat petals falling across the sword, which lies on the frame's diagonal.

    Each petal crosses once per loop, so the last frame meets the first.
    """
    rng = random.Random(11)
    count = 11
    petals = [dict(along=(i + 0.5) / count, off=(i * 0.382) % 1,
                   sway=rng.uniform(0.5, 1), blossom=i % 5 == 2) for i in range(count)]

    def on_blade(along):            # hilt at bottom left, tip at top right
        return 3.5 + along * 17, 20.5 - along * 17

    frames = []
    for f in range(AURA_FRAMES):
        t = f / AURA_FRAMES
        img = Image.new("RGBA", (AURA, AURA))
        for p in petals:
            fall = (t + p["off"]) % 1
            x, y = on_blade(p["along"])
            x += p["sway"] * math.sin(2 * math.pi * (2 * fall + p["off"])) - (fall - 0.5) * 3
            y += (fall - 0.5) * 14
            if fall < 0.07 or fall > 0.93:          # bud in and out at the ends
                sprite = BUD
            elif p["blossom"]:
                sprite = BLOSSOM
            else:
                sprite = PETALS[int((fall * 4 + p["off"]) * len(PETALS)) % len(PETALS)]
            stamp(img, sprite, x, y, HELD_CODES)
        frames.append(img)
    return frames


def icon_petal_frames():
    """Petals drifting across the flat inventory icon."""
    starts = [(3, 0.0), (8, 0.3), (13, 0.62), (16, 0.12), (6, 0.75)]
    frames = []
    for f in range(AURA_FRAMES):
        t = f / AURA_FRAMES
        img = Image.new("RGBA", (16, 16))
        for i, (x0, off) in enumerate(starts):
            fall = (t + off) % 1
            y = fall * 20 - 2
            x = x0 - fall * 4 + 0.8 * math.sin(2 * math.pi * (fall * 2 + off))
            stamp(img, PETALS[int(t * 8 + i) % len(PETALS)], x, y)
        frames.append(img)
    return frames


# --- models ----------------------------------------------------------------

# Vanilla handheld transforms, repeated because the petal sheet is not a flat item model.
DISPLAY = {
    "thirdperson_righthand": {"rotation": [0, -90, 55], "translation": [0, 4, 0.5], "scale": [0.85] * 3},
    "thirdperson_lefthand": {"rotation": [0, 90, -55], "translation": [0, 4, 0.5], "scale": [0.85] * 3},
    "firstperson_righthand": {"rotation": [0, -90, 25], "translation": [1.13, 3.2, 1.13], "scale": [0.68] * 3},
    "firstperson_lefthand": {"rotation": [0, 90, -25], "translation": [1.13, 3.2, 1.13], "scale": [0.68] * 3},
    "ground": {"translation": [0, 2, 0], "scale": [0.5] * 3},
    "head": {"rotation": [0, 180, 0], "translation": [0, 13, 7]},
    "fixed": {"rotation": [0, 180, 0]},
}


def aura_model():
    """One flat sheet on each side of the sword, each visible from its own side."""
    lo, hi = -4, 20
    def sheet(z, side, uv):
        return {"from": [lo, lo, z], "to": [hi, hi, z], "shade": False, "light_emission": 10,
                "faces": {side: {"uv": uv, "texture": "#petals"}}}
    return {"gui_light": "front",
            "textures": {"petals": "minecraft:item/sakura/petals",
                         "particle": "minecraft:item/sakura/petals"},
            "display": DISPLAY,
            "elements": [sheet(8.6, "south", [0, 0, 16, 16]),
                         sheet(7.4, "north", [16, 0, 0, 16])]}


def main():
    shutil.rmtree(PACK, ignore_errors=True)

    write_json(PACK / "pack.mcmeta", {"pack": {
        "description": "\u00a7dSakura Swords\u00a7r\n\u00a77Petals fall across every blade",
        "min_format": 75, "max_format": 75}})

    save_animation("petals", aura_frames(), 1)
    save_animation("petal_drift", icon_petal_frames(), 1)
    write_json(MODELS / "petals.json", aura_model())

    misc = PACK / "assets/minecraft/textures/misc"
    misc.mkdir(parents=True)
    glint_texture().save(misc / "enchanted_glint_item.png", optimize=True)
    write_json(misc / "enchanted_glint_item.png.mcmeta", {"texture": {"blur": True}})

    tint = {"tints": [{"type": "minecraft:constant", "value": BLADE_TINT}]}
    for tier in TIERS:
        name = f"{tier}_sword"
        icon = f"minecraft:item/sakura/{name}_icon"
        write_json(MODELS / f"{name}_icon.json",
                   {"parent": "minecraft:item/handheld",
                    "textures": {"layer0": f"minecraft:item/{name}",
                                 "layer1": "minecraft:item/sakura/petal_drift"}})
        # Flat icon in slots; vanilla sword plus flat falling petals everywhere else.
        write_json(ITEMS / f"{name}.json", {"model": {
            "type": "minecraft:select", "property": "minecraft:display_context",
            "cases": [{"when": "gui",
                       "model": {"type": "minecraft:model", "model": icon, **tint}}],
            "fallback": {"type": "minecraft:composite", "models": [
                {"type": "minecraft:model", "model": f"minecraft:item/{name}", **tint},
                {"type": "minecraft:model", "model": "minecraft:item/sakura/petals"}]}}})

    icon = Image.new("RGBA", (8, 8), rgba("#5a2f55"))
    stamp(icon, BLOSSOM, 4, 4)
    icon.resize((128, 128), Image.NEAREST).save(PACK / "pack.png")

    ZIP.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(PACK.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(PACK))
    print(f"wrote {ZIP} ({ZIP.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
