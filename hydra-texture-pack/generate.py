#!/usr/bin/env python3
"""Generates the Poison Hydra resource pack (Minecraft 1.21.11) and its zip.

    python3 generate.py path/to/1.21.11/client.jar      (needs Pillow)

The game's own jar is only read for the outlines of armor and cobwebs and for the
item definitions the pack adds its venom layers to. No vanilla picture is copied.

pack/ is rebuilt from scratch on every run, so change the art here, not there.
"""
import io
import json
import math
import random
import shutil
import sys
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


def write_effect(name, frames, display=DISPLAY):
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
        "display": display,
        "elements": [sheet(8.52, "south", [0, 0, 16, 16]), sheet(7.48, "north", [16, 0, 0, 16])]})
    return {"type": "minecraft:model", "model": texture}


def write_swords():
    venom = write_effect("running_venom", running_venom())
    for tier in SWORDS:
        write_json(PACK / f"assets/minecraft/items/{tier}_sword.json", {"model": {
            "type": "minecraft:composite", "models": [
                {"type": "minecraft:model", "model": f"minecraft:item/{tier}_sword"}, venom]}})


# --- armor -----------------------------------------------------------------

# Armor item name -> worn armor texture name.
ARMOR = {"leather": "leather", "chainmail": "chainmail", "copper": "copper", "iron": "iron",
         "golden": "gold", "diamond": "diamond", "netherite": "netherite", "turtle": "turtle_scute"}
ARMOR_VENOM = (82, 146, 58)     # darker than on swords, since armor shows much more of it
PIECES = ("helmet", "chestplate", "leggings", "boots")
# Vanilla transforms for flat items that are not tools.
ITEM_DISPLAY = {
    "ground": DISPLAY["ground"], "head": DISPLAY["head"], "fixed": DISPLAY["fixed"],
    "thirdperson_righthand": {"translation": [0, 3, 1], "scale": [0.55] * 3},
    "firstperson_righthand": DISPLAY["firstperson_righthand"],
}


class Vanilla:
    """Reads outlines and JSON out of the game's client.jar."""

    def __init__(self, jar):
        self.zip = zipfile.ZipFile(jar)
        self.names = set(self.zip.namelist())

    def json(self, path):
        return json.loads(self.zip.read(f"assets/minecraft/{path}.json"))

    def average_colour(self, path):
        img = Image.open(io.BytesIO(self.zip.read(f"assets/minecraft/textures/{path}.png"))).convert("RGBA")
        pixels = [p[:3] for y in range(img.height) for x in range(img.width)
                  if (p := img.getpixel((x, y)))[3] > 25]
        return tuple(sum(c) / len(pixels) for c in zip(*pixels))

    def light(self, path):
        """Brightness 0..1 of every visible pixel, by position."""
        name = f"assets/minecraft/textures/{path}.png"
        if name not in self.names:
            return {}
        img = Image.open(io.BytesIO(self.zip.read(name))).convert("RGBA")
        return {(x, y): sum(img.getpixel((x, y))[:3]) / 765
                for x in range(img.width) for y in range(img.height)
                if img.getpixel((x, y))[3] > 25}


def worn_armor(light, metal, legs):
    """Venom layer for a 64x32 worn armor sheet, drawn only where the armor has pixels."""
    img = Image.new("RGBA", (64, 32))
    if not light:
        return img
    average = sum(light.values()) / len(light)

    def put(x, y, colour):
        if (x, y) in light:             # follow the armor's own light and shadow
            shade = max(0.7, min(1.2, 1 + (light[x, y] - average)))
            img.putpixel((x, y), tuple(min(255, round(c * shade)) for c in colour) + (255,))

    # Scales: faint staggered marks, mostly the armor's own colour.
    scale = mix(metal, VENOM_DARK, 0.38)
    for x, y in light:
        if (8 <= y < 16 or y >= 20) and y % 2 == 0 and (x + y) % 4 == 0:
            put(x, y, scale)
    # Rim: the lowest pixel of each column, with some columns running higher.
    for x in range(64):
        for top, bottom in ((8, 16), (20, 32)):
            column = [y for y in range(top, bottom) if (x, y) in light]
            if column:
                put(x, max(column), ARMOR_VENOM)
                if x % 4 == 1:
                    put(x, max(column) - 1, VENOM_DARK)
    if not legs:
        for start in (20, 32):          # veins down the chest and the back
            for y in range(21, 31):
                put(start + 3 + round(1.4 * math.sin(y * 0.9)), y, ARMOR_VENOM)
        for x in (10, 13):              # snake eyes on the brow
            put(x, 9, VENOM_BRIGHT)
    return img


def armor_icon(light):
    """Venom rim along the bottom of the icon, with two drops running down to it."""
    def inside(x, y):
        return all(p in light for p in ((x, y), (x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)))
    columns = {}
    for x in range(16):
        ys = [y for y in range(16) if inside(x, y)]
        if ys:
            columns[x] = ys
    xs = sorted(columns)
    runs = [(xs[len(xs) // 5], 0.0), (xs[-1 - len(xs) // 5], 0.5)]
    frames = []
    for f in range(FRAMES):
        img = Image.new("RGBA", (16, 16))
        for x, ys in columns.items():
            img.putpixel((x, ys[-1]), (ARMOR_VENOM if x % 3 else VENOM_DARK) + (255,))
        for x, offset in runs:
            ys = columns[x]
            head = (f / FRAMES + offset) % 1 * (len(ys) + 5)
            for i, y in enumerate(ys):
                if 0 <= head - i < 4:
                    colour = VENOM_BRIGHT if head - i < 1 else VENOM
                    img.putpixel((x, y), colour + (round(255 * (1 - (head - i) / 5)),))
        frames.append(img)
    return frames


def write_armor(vanilla):
    for item, worn in ARMOR.items():
        equipment = vanilla.json(f"equipment/{worn}")
        for layer in ("humanoid", "humanoid_leggings"):
            if layer not in equipment["layers"]:
                continue
            path = f"textures/entity/equipment/{layer}/hydra/{worn}.png"
            light = vanilla.light(f"entity/equipment/{layer}/{worn}")
            metal = vanilla.average_colour(f"entity/equipment/{layer}/{worn}")
            target = PACK / "assets/minecraft" / path
            target.parent.mkdir(parents=True, exist_ok=True)
            worn_armor(light, metal, layer == "humanoid_leggings").save(target, optimize=True)
            equipment["layers"][layer].append({"texture": f"minecraft:hydra/{worn}"})
        write_json(PACK / f"assets/minecraft/equipment/{worn}.json", equipment)

        for piece in PIECES:
            name = f"{item}_{piece}"
            light = vanilla.light(f"item/{name}") | vanilla.light(f"item/{name}_overlay")
            if light:
                effect = write_effect(name, armor_icon(light), ITEM_DISPLAY)
                definition = vanilla.json(f"items/{name}")
                definition["model"] = {"type": "minecraft:composite",
                                       "models": [definition["model"], effect]}
                write_json(PACK / f"assets/minecraft/items/{name}.json", definition)


# --- cobweb ----------------------------------------------------------------

WEB = ((112, 140, 104), (158, 184, 146), (204, 224, 190))   # shadow, strand, highlight


def write_cobweb(vanilla):
    """Vanilla strands in pale gray-green, so webs stay easy to see, with falling drops."""
    light = vanilla.light("block/cobweb")
    hanging = [p for p in light if p[1] < 12 and all((p[0], p[1] + d) not in light for d in (1, 2))]
    drips = [hanging[i * len(hanging) // 5] for i in range(5)]
    count = 32
    strip = Image.new("RGBA", (16, 16 * count))
    for f in range(count):
        for (x, y), level in light.items():
            strip.putpixel((x, 16 * f + y), WEB[0 if level < 0.83 else 1 if level < 0.95 else 2] + (255,))
        for i, (x, y) in enumerate(drips):
            t = (f / count + i * 0.382) % 1
            strip.putpixel((x, 16 * f + y), (VENOM_BRIGHT if 0.25 < t < 0.6 else VENOM) + (255,))
            fall = 1 if 0.35 < t <= 0.6 else 1 + int((t - 0.6) * 14) if t > 0.6 else 0
            if fall and y + fall < 16 and t < 0.95:
                strip.putpixel((x, 16 * f + y + fall), VENOM_BRIGHT + (255,))
    path = PACK / "assets/minecraft/textures/block/cobweb.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    strip.save(path, optimize=True)
    write_json(Path(f"{path}.mcmeta"), {"animation": {"frametime": 3}})


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: generate.py path/to/client.jar")
    vanilla = Vanilla(sys.argv[1])
    shutil.rmtree(PACK, ignore_errors=True)
    write_json(PACK / "pack.mcmeta", {"pack": {
        "description": "\u00a72Poison Hydra\u00a7r\n\u00a77Venom on swords, armor and cobwebs",
        "min_format": 75, "max_format": 75}})

    misc = PACK / "assets/minecraft/textures/misc"
    misc.mkdir(parents=True)
    for name, strength in (("item", 1.0), ("armor", ARMOR_STRENGTH)):
        path = misc / f"enchanted_glint_{name}.png"
        glint_texture(strength).save(path, optimize=True)
        write_json(Path(f"{path}.mcmeta"), {"texture": {"blur": True}})
    write_swords()
    write_armor(vanilla)
    write_cobweb(vanilla)
    glint_texture().save(PACK / "pack.png")

    ZIP.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(PACK.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(PACK))
    print(f"wrote {ZIP} ({ZIP.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
