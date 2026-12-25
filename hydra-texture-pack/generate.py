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
ITEM_STRENGTH = 0.8             # 1 is the strongest; the game squares this too
ARMOR_STRENGTH = 0.68           # armor covers more of the screen, so it is dimmer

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
NETHERITE_LIGHT = 0.75          # worn netherite is darkened; all other armor keeps its brightness
# Vanilla's netherite icons are very dark already, so they are lifted slightly instead.
NETHERITE_ICON, NETHERITE_OUTLINE = ((176, 196, 172), 0.1), (78, 90, 75, 255)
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

    def shades(self, path):
        """The texture's average colour at each of eight brightness steps."""
        img = Image.open(io.BytesIO(self.zip.read(f"assets/minecraft/textures/{path}.png"))).convert("RGBA")
        steps = {}
        for y in range(img.height):
            for x in range(img.width):
                *rgb, alpha = img.getpixel((x, y))
                if alpha > 25:
                    steps.setdefault(min(7, sum(rgb) * 8 // 765), []).append(rgb)
        return {k: tuple(sum(c) / len(v) for c in zip(*v)) for k, v in steps.items()}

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
        bool side = head || texel.y >= 20;
        // Middle of the body-part side this texel is on: 8 wide on head, chest and back.
        float centre = float(texel.x / 4 * 4) + 1.5;
        if (head) centre = float(texel.x / 8 * 8) + 3.5;
        else if (texel.x >= 20 && texel.x < 28) centre = 23.5;
        else if (texel.x >= 32 && texel.x < 40) centre = 35.5;
        float place = mod(float(texel.y) + abs(float(texel.x) - centre) * %(slope)s
                - GameTime * 1200.0 * %(speed)s, 8.0);
        float wave[8] = float[8](%(wave)s);
        int step = int(place) %% 8;
        float opacity = mix(wave[step], wave[(step + 1) %% 8], fract(place)) * float(side);
        vec3 venom = mix(vec3(%(dark)s), vec3(%(venom)s), clamp(place - 4.0, 0.0, 1.0));
#ifdef PER_FACE_LIGHTING
        vec3 dye = vertexPerFaceColorFront.rgb;
#else
        vec3 dye = vertexColor.rgb;
#endif
        // Dyed leather is tinted later on; take that back out of the venom.
        dye = max(dye / max(max(dye.r, dye.g), max(dye.b, 0.001)), 0.1);
        color = vec4(mix(color.rgb, venom / 255.0 / dye, opacity), 1.0);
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


def worn_armor(light, shades, brightness):
    """The armor's shading at alpha 16, which the shader draws solid with the wave on top."""
    img = Image.new("RGBA", (64, 32))
    for (x, y), level in light.items():
        shade = shades[min(7, int(level * 8 + 1e-6))]
        img.putpixel((x, y), tuple(round(c * brightness) for c in shade) + (16,))
    img.putpixel((0, 0), WAVE_MARK)
    return img


def wave_icon(light, outline, tint=((0, 0, 0), 0)):
    """Armor icon overlay: poison waves inside, and a soft outline over vanilla's black one.

    outline is the colour and opacity drawn over the icon's outermost pixels, and tint the
    colour and strength laid over the rest.
    """
    size, passes = len(WAVE), 4         # texels between waves, waves per loop
    frames = []
    for f in range(FRAMES):
        img = Image.new("RGBA", (16, 16))
        for x, y in light:
            opacity, colour = 0, tint[0]
            if all(p in light for p in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))):
                place = (y + abs(x - 7.5) * WAVE_SLOPE - f / FRAMES * size * passes) % size
                step = int(place) % size
                # Icons are tiny, so the wave is a little stronger there.
                opacity = 1.3 * (WAVE[step] + (WAVE[(step + 1) % size] - WAVE[step]) * (place % 1))
                colour = mix(ARMOR_VENOM, VENOM, max(0, min(1, place - 4)))
            else:
                img.putpixel((x, y), outline)
                continue
            alpha = opacity + tint[1] * (1 - opacity)
            if alpha:
                rgb = mix(tint[0], colour, opacity / alpha)
                img.putpixel((x, y), tuple(round(c) for c in rgb) + (round(255 * alpha),))
        frames.append(img)
    return frames


def write_armor(vanilla):
    write_armor_shader(vanilla)
    for item, worn in ARMOR.items():
        equipment = vanilla.json(f"equipment/{worn}")
        for layer in ("humanoid", "humanoid_leggings"):
            if layer not in equipment["layers"]:
                continue
            # Leather is two pictures: a dyed one, and undyed details on top.
            details = vanilla.light(f"entity/equipment/{layer}/{worn}_overlay")
            for name, hidden in ((worn, details), (f"{worn}_overlay", {})):
                source = f"entity/equipment/{layer}/{name}"
                light = {p: v for p, v in vanilla.light(source).items() if p not in hidden}
                if not light:
                    continue
                target = PACK / f"assets/minecraft/textures/entity/equipment/{layer}/hydra/{name}.png"
                target.parent.mkdir(parents=True, exist_ok=True)
                worn_armor(light, vanilla.shades(source),
                           NETHERITE_LIGHT if worn == "netherite" else 1).save(target, optimize=True)
                entry = {"texture": f"minecraft:hydra/{name}"}
                base = equipment["layers"][layer][0]
                if name == worn and "dyeable" in base:
                    entry["dyeable"] = base["dyeable"]
                equipment["layers"][layer].append(entry)
        write_json(PACK / f"assets/minecraft/equipment/{worn}.json", equipment)

        for piece in PIECES:
            name = f"{item}_{piece}"
            light = vanilla.light(f"item/{name}") | vanilla.light(f"item/{name}_overlay")
            if light:
                if item == "leather":       # white works with any dye
                    outline = (255, 255, 255, 60)
                else:                       # the metal's own colour, a little green and dim
                    shades = vanilla.shades(f"item/{name}")
                    metal = shades[sorted(shades)[len(shades) // 2]]
                    outline = tuple(round(0.8 * c) for c in mix(metal, VENOM_DARK, 0.3)) + (255,)
                if item == "netherite":
                    icon = wave_icon(light, NETHERITE_OUTLINE, NETHERITE_ICON)
                else:
                    icon = wave_icon(light, outline)
                effect = write_effect(name, icon, ITEM_DISPLAY)
                definition = vanilla.json(f"items/{name}")
                definition["model"] = {"type": "minecraft:composite",
                                       "models": [definition["model"], effect]}
                write_json(PACK / f"assets/minecraft/items/{name}.json", definition)


# --- pearl, shield, wind charge, mace --------------------------------------

def ramp(colours, t):
    t = max(0, min(1, t)) * (len(colours) - 1)
    i = min(int(t), len(colours) - 2)
    return mix(colours[i], colours[i + 1], t - i)


def save_strip(path, frames, frametime):
    width, height = frames[0].size
    strip = Image.new("RGBA", (width, height * len(frames)))
    for i, frame in enumerate(frames):
        strip.paste(frame, (0, i * height))
    path.parent.mkdir(parents=True, exist_ok=True)
    strip.save(path, optimize=True)
    write_json(Path(f"{path}.mcmeta"), {"animation": {"frametime": frametime}})


def write_pearl(vanilla):
    """Ender pearl in poison greens with venom swirling inside; thrown pearls match."""
    light = vanilla.light("item/ender_pearl")
    top = max(light.values())
    greens = ((8, 18, 10), (30, 62, 28), (74, 138, 52), VENOM_BRIGHT)
    frames = []
    for f in range(32):
        img = Image.new("RGBA", (16, 16))
        for (x, y), level in light.items():
            colour = ramp(greens, level / top)
            dx, dy = x - 7.5, y - 7.5
            radius = math.hypot(dx, dy)
            if radius < 5.6:
                arm = math.cos(2 * math.atan2(dy, dx) + radius * 0.9 - 2 * math.pi * f / 32)
                colour = mix(colour, VENOM, 0.6 * max(0, arm) ** 2)
            img.putpixel((x, y), tuple(round(c) for c in colour) + (255,))
        frames.append(img)
    save_strip(PACK / "assets/minecraft/textures/item/ender_pearl.png", frames, 2)


def write_shield(vanilla):
    """Plain shield in dark green-gray with one wave at a time sliding down its front.

    Banner shields stay vanilla.
    """
    light = vanilla.light("entity/shield_base_nopattern")
    size, gap = len(WAVE), 22           # gap: bare texels between waves, so only one shows
    count = size + gap
    frames = []
    for f in range(2 * count):
        img = Image.new("RGBA", (64, 64))
        for (x, y), level in light.items():
            colour = ramp(((8, 12, 8), (52, 66, 52), (112, 132, 108)), level * 1.3)
            if 2 <= x < 12 and 2 <= y < 22:
                place = (y + abs(x - 6.5) * WAVE_SLOPE - f / 2) % count - gap
                if place >= 0:
                    step = int(place) % size
                    opacity = WAVE[step] + (WAVE[(step + 1) % size] - WAVE[step]) * (place % 1)
                    colour = mix(colour, VENOM, 1.3 * opacity)
            img.putpixel((x, y), tuple(round(c) for c in colour) + (255,))
        frames.append(img)
    save_strip(PACK / "assets/minecraft/textures/entity/shield_base_nopattern.png", frames, 1)

    # The game keeps a still picture of the shield for the hotbar, because it only looks
    # for animation in flat item models. An invisible animated speck makes it redraw.
    blank = [Image.new("RGBA", (16, 16)) for _ in range(2)]
    save_strip(PACK / "assets/minecraft/textures/item/hydra/redraw.png", blank, 1)
    texture = "minecraft:item/hydra/redraw"
    write_json(PACK / "assets/minecraft/models/item/hydra/redraw.json", {
        "textures": {"blank": texture, "particle": "minecraft:block/dark_oak_planks"},
        "elements": [{"from": [7, 7, 8], "to": [9, 9, 8],
                      "faces": {"south": {"uv": [0, 0, 16, 16], "texture": "#blank"}}}]})
    definition = vanilla.json("items/shield")
    definition["model"] = {"type": "minecraft:composite", "models": [
        definition["model"], {"type": "minecraft:model", "model": texture}]}
    write_json(PACK / "assets/minecraft/items/shield.json", definition)


def write_wind_charge(vanilla):
    """A pale green gust whose shape spins: its layers sway and puffs circle round it.

    Each layer keeps its own colours, so it is the wind that moves and not the shading.
    It is much lighter than the pearl, so the two never look alike.
    """
    greens = ((44, 92, 46), (104, 172, 84), (172, 226, 140), (232, 255, 212))
    count = 24
    frames = []
    for f in range(count):
        img = Image.new("RGBA", (16, 16))
        turn = 2 * math.pi * f / count

        def put(x, y, level):
            if 0 <= x < 16 and 0 <= y < 16:
                img.putpixel((x, y), tuple(round(c) for c in ramp(greens, level)) + (255,))

        def puffs(front):
            for start, y, reach in ((0, 4, 6.4), (2.1, 7, 7.4), (4.2, 11, 6.2)):
                for tail in range(4):           # a short curved streak behind each puff
                    angle = turn + start - 0.2 * tail
                    if (math.sin(angle) > 0) == front:
                        put(round(7.5 + reach * math.cos(angle)),
                            round(y + 1.4 * math.sin(angle)), 1 - 0.13 * tail - (0 if front else 0.45))

        puffs(front=False)
        for y in range(2, 14):
            half = math.sqrt(36 - (y - 7.5) ** 2) * (0.92 if y // 2 % 2 else 0.74)
            centre = 7.5 + 1.5 * math.sin(turn + 1.1 * (y // 2))
            for x in range(16):
                across = (x - centre) / half
                if abs(across) <= 1:
                    put(x, y, 0.72 - 0.34 * across - (0.2 if y % 2 else 0) - 0.015 * (y - 7))
        puffs(front=True)
        frames.append(img)
    save_strip(PACK / "assets/minecraft/textures/item/wind_charge.png", frames, 1)

    # The thrown one is a see-through sheet that the game already spins: recolour it.
    path = "assets/minecraft/textures/entity/projectiles/wind_charge.png"
    img = Image.open(io.BytesIO(vanilla.zip.read(path))).convert("RGBA")
    for x in range(img.width):
        for y in range(img.height):
            *rgb, alpha = img.getpixel((x, y))
            if alpha:
                colour = ramp(greens, 1.7 * sum(rgb) / 765 - 0.45)
                img.putpixel((x, y), tuple(round(c) for c in colour) + (alpha,))
    (PACK / path).parent.mkdir(parents=True, exist_ok=True)
    img.save(PACK / path, optimize=True)


MACE_SPIKES = ((10, 0), (6, 1), (14, 1), (5, 5), (15, 5), (14, 9), (10, 10))
MACE_CRACKS = {(10, 5): 0, (9, 5): 0, (10, 4): 0, (9, 4): 0,        # core, then outwards
               (8, 3): 1, (11, 3): 1, (8, 6): 1, (11, 6): 1,
               (7, 3): 2, (12, 2): 2, (8, 7): 2, (12, 6): 2, (11, 7): 2, (13, 5): 3, (9, 2): 3}


def write_mace():
    """A spiked ball of dark scales, cracked open by glowing venom that runs down the grip."""
    iron = ((12, 18, 13), (34, 48, 36), (66, 86, 66), (120, 144, 112))
    count = 40
    frames = []
    for f in range(count):
        img = Image.new("RGBA", (16, 16))

        def put(x, y, colour):
            img.putpixel((x, y), tuple(round(c) for c in colour) + (255,))

        for x in range(1, 8):           # grip, with bands of venom sliding down it
            glow = max(0, math.cos(2 * math.pi * (x / 4 + 2 * f / count))) ** 2
            put(x, 14 - x, mix(iron[2], VENOM_DARK, glow))
            put(x, 15 - x, mix(iron[1], VENOM, glow))
            put(x + 1, 15 - x, mix(iron[0], VENOM_DARK, 0.6 * glow))
        for x in range(3):              # pommel
            for y in range(13, 16):
                put(x, y, VENOM if (x, y) == (1, 14) else iron[0 if y == 15 or x == 2 else 1])
        for x in range(6, 15):          # ball
            for y in range(1, 10):
                radius = math.hypot(x - 10, y - 5)
                if radius <= 4.3:
                    light = 0.55 - 0.09 * (x - 10) - 0.09 * (y - 5) - (0.35 if radius > 3.7 else 0)
                    scale = 0.12 if (x + 2 * y) % 4 == 0 else 0
                    put(x, y, ramp(iron, light + scale))
        for x, y in MACE_SPIKES:
            put(x, y, (188, 206, 164))
        for (x, y), ring in MACE_CRACKS.items():        # a pulse spreading from the core
            pulse = 0.5 + 0.5 * math.cos(2 * math.pi * (f / count * 2 - ring / 5))
            put(x, y, mix(VENOM_DARK if ring else VENOM, VENOM_BRIGHT if ring < 2 else VENOM, pulse))
        frames.append(img)
    save_strip(PACK / "assets/minecraft/textures/item/mace.png", frames, 1)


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
        "description": "\u00a72Poison Hydra\u00a7r\n\u00a77Venom on swords, armor, maces and webs",
        "min_format": 75, "max_format": 75}})

    misc = PACK / "assets/minecraft/textures/misc"
    misc.mkdir(parents=True)
    for name, picture in (("item", glint_texture(ITEM_STRENGTH)), ("armor", glint_texture(ARMOR_STRENGTH))):
        path = misc / f"enchanted_glint_{name}.png"
        picture.save(path, optimize=True)
        write_json(Path(f"{path}.mcmeta"), {"texture": {"blur": True}})
    write_swords()
    write_armor(vanilla)
    write_pearl(vanilla)
    write_shield(vanilla)
    write_wind_charge(vanilla)
    write_mace()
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
