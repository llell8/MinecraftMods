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


# Opacity of the see-through poison wave, from its fading tail to its soft front.
WAVE = (0.0, 0.0, 0.06, 0.13, 0.21, 0.29, 0.36, 0.18)
WAVE_SLOPE = 0.6                # how pointed the arrow is; 1 is a sharp V
WAVE_SPEED = 10                 # texels a second on worn armor

# Worn armor cannot be animated by a texture, so the armor shader draws the wave. This
# pixel, in a corner no armor uses, tells the shader which textures to do it on.
WAVE_MARK = (71, 13, 200, 3)
WAVE_SHADER = """
    // Poison Hydra: see-through, arrow-shaped waves sliding down worn armor.
    if (textureSize(Sampler0, 0) == ivec2(64, 32) && color.a > 0.0 && color.a < 0.1
            && ivec4(round(texelFetch(Sampler0, ivec2(0), 0) * 255.0)) == ivec4(%(mark)s)) {
        ivec2 texel = ivec2(floor(texCoord0 * vec2(64.0, 32.0)));
        bool head = texel.y >= 8 && texel.y < 16;
        if (!head && texel.y < 20) discard;
        // Middle of the body-part side this texel is on: 8 wide on head, chest and back.
        float centre = float(texel.x / 4 * 4) + 1.5;
        if (head) centre = float(texel.x / 8 * 8) + 3.5;
        else if (texel.x >= 20 && texel.x < 28) centre = 23.5;
        else if (texel.x >= 32 && texel.x < 40) centre = 35.5;
        float place = mod(float(texel.y) + abs(float(texel.x) - centre) * %(slope)s
                - GameTime * 1200.0 * %(speed)s, 8.0);
        float wave[8] = float[8](%(wave)s);
        int step = int(place) %% 8;
        float opacity = mix(wave[step], wave[(step + 1) %% 8], fract(place));
        if (opacity < 0.01) discard;
        vec3 venom = mix(vec3(%(dark)s), vec3(%(venom)s), clamp(place - 4.0, 0.0, 1.0));
        color = vec4(mix(color.rgb, venom / 255.0, opacity), 1.0);
    }
"""


def write_armor_shader(vanilla):
    """The game's own entity shader with the wave added; other textures are untouched."""
    path = "assets/minecraft/shaders/core/entity.fsh"
    source = vanilla.zip.read(path).decode()
    include = "#moj_import <minecraft:dynamictransforms.glsl>\n"
    sample = "    vec4 color = texture(Sampler0, texCoord0);\n"
    if source.count(include) != 1 or source.count(sample) != 1:
        sys.exit("entity.fsh is not the 1.21.11 version this script knows")
    def numbers(values):
        return ", ".join(str(v) for v in values)
    wave = WAVE_SHADER % {
        "mark": numbers(WAVE_MARK), "wave": numbers(float(v) for v in WAVE),
        "slope": WAVE_SLOPE, "speed": float(WAVE_SPEED), "venom": numbers(VENOM), "dark": numbers(ARMOR_VENOM)}
    source = source.replace(include, include + "#moj_import <minecraft:globals.glsl>\n")
    source = source.replace(sample, sample + wave)
    target = PACK / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source)


def worn_armor(light, metal, legs):
    """Nearly invisible layer (alpha 16) carrying the metal colour the wave blends with."""
    img = Image.new("RGBA", (64, 32))
    if not light:
        return img
    average = sum(light.values()) / len(light)
    for (x, y), level in light.items():
        img.putpixel((x, y), tuple(min(255, round(c * level / average)) for c in metal) + (16,))
    if not legs:
        for x in (10, 13):              # snake eyes on the brow
            if (x, 9) in light:
                img.putpixel((x, 9), VENOM_BRIGHT + (255,))
    img.putpixel((0, 0), WAVE_MARK)
    return img


def armor_icon(light):
    """Arrow-shaped poison waves sliding down the icon, inside its outline."""
    inside = [(x, y) for x, y in light if all(
        p in light for p in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)))]
    size, passes = len(WAVE), 4         # texels between waves, waves per loop
    frames = []
    for f in range(FRAMES):
        img = Image.new("RGBA", (16, 16))
        for x, y in inside:
            place = (y + abs(x - 7.5) * WAVE_SLOPE - f / FRAMES * size * passes) % size
            step = int(place) % size
            opacity = WAVE[step] + (WAVE[(step + 1) % size] - WAVE[step]) * (place % 1)
            colour = mix(ARMOR_VENOM, VENOM, max(0, min(1, place - 4)))
            # Icons are tiny, so the wave is a little stronger there.
            img.putpixel((x, y), tuple(round(c) for c in colour) + (round(255 * 1.3 * opacity),))
        frames.append(img)
    return frames


def write_armor(vanilla):
    write_armor_shader(vanilla)
    for item, worn in ARMOR.items():
        equipment = vanilla.json(f"equipment/{worn}")
        for layer in ("humanoid", "humanoid_leggings"):
            if layer not in equipment["layers"]:
                continue
            path = f"textures/entity/equipment/{layer}/hydra/{worn}.png"
            light = vanilla.light(f"entity/equipment/{layer}/{worn}")
            metal = vanilla.average_colour(f"entity/equipment/{layer}/{worn}")
            if worn == "leather":       # drawn in gray and dyed by the game; use undyed brown
                metal = tuple(m * c / 255 for m, c in zip(metal, (160, 101, 64)))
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
    for name, picture in (("item", glint_texture()), ("armor", glint_texture(ARMOR_STRENGTH))):
        path = misc / f"enchanted_glint_{name}.png"
        picture.save(path, optimize=True)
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
