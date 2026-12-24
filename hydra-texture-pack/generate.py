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
ARMOR_LIGHT = 0.64              # armor brightness; 1 is vanilla, lower is blacker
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

    def model(self, name):
        """Textures and display transforms of an item model, with its parents' included."""
        textures, display = {}, {}
        while name and "builtin/" not in name:
            data = self.json("models/" + name.removeprefix("minecraft:"))
            textures = data.get("textures", {}) | textures
            display = data.get("display", {}) | display
            name = data.get("parent")
        return textures, display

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


def worn_armor(light, shades):
    """Darkened armor at alpha 16, which the shader draws solid with the wave on top."""
    img = Image.new("RGBA", (64, 32))
    for (x, y), level in light.items():
        shade = shades[min(7, int(level * 8 + 1e-6))]
        img.putpixel((x, y), tuple(round(c * ARMOR_LIGHT) for c in shade) + (16,))
    img.putpixel((0, 0), WAVE_MARK)
    return img


def wave_icon(light, tint=(0, 0, 0), dark=1 - ARMOR_LIGHT):
    """Darkened icon with arrow-shaped poison waves sliding down inside its outline."""
    size, passes = len(WAVE), 4         # texels between waves, waves per loop
    frames = []
    for f in range(FRAMES):
        img = Image.new("RGBA", (16, 16))
        for x, y in light:
            opacity, colour = 0, tint
            if all(p in light for p in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))):
                place = (y + abs(x - 7.5) * WAVE_SLOPE - f / FRAMES * size * passes) % size
                step = int(place) % size
                # Icons are tiny, so the wave is a little stronger there.
                opacity = 1.3 * (WAVE[step] + (WAVE[(step + 1) % size] - WAVE[step]) * (place % 1))
                colour = mix(ARMOR_VENOM, VENOM, max(0, min(1, place - 4)))
            alpha = opacity + dark * (1 - opacity)
            if alpha:
                rgb = mix(tint, colour, opacity / alpha)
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
                worn_armor(light, vanilla.shades(source)).save(target, optimize=True)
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
                effect = write_effect(name, wave_icon(light), ITEM_DISPLAY)
                definition = vanilla.json(f"items/{name}")
                definition["model"] = {"type": "minecraft:composite",
                                       "models": [definition["model"], effect]}
                write_json(PACK / f"assets/minecraft/items/{name}.json", definition)


# --- utility items ---------------------------------------------------------

TOOLS = [f"{tier}_{tool}" for tier in SWORDS for tool in ("pickaxe", "axe", "shovel", "hoe")]
UTILITIES = """ender_eye golden_apple enchanted_golden_apple totem_of_undying experience_bottle
    end_crystal wind_charge firework_rocket bow crossbow arrow spectral_arrow trident mace elytra
    fishing_rod shears flint_and_steel bucket water_bucket lava_bucket powder_snow_bucket
    milk_bucket snowball egg chorus_fruit spyglass""".split()
POTIONS = "potion splash_potion lingering_potion tipped_arrow".split()
UTILITY_TINT = (10, 30, 12)
UTILITY_DARK = 0.24             # potions get none, so their colours stay readable


def write_utilities(vanilla):
    done = {}

    def overlay(name, dark):
        """The wave for one item model, or None if it is not a flat 16x16 picture."""
        if name not in done:
            textures, display = vanilla.model(name)
            light = {}
            for key, texture in textures.items():
                if key.startswith("layer"):
                    light |= vanilla.light(texture.removeprefix("minecraft:"))
            flat = light and max(max(p) for p in light) < 16
            done[name] = write_effect(name.split("/")[-1], wave_icon(light, UTILITY_TINT, dark),
                                      display) if flat else None
        return done[name]

    def add(node, dark):
        """Lay the wave over every plain model in an item definition."""
        if isinstance(node, list):
            return [add(n, dark) for n in node]
        if not isinstance(node, dict):
            return node
        if node.get("type") == "minecraft:model":
            effect = overlay(node["model"], dark)
            return {"type": "minecraft:composite", "models": [node, effect]} if effect else node
        return {k: add(v, dark) for k, v in node.items()}

    for name in TOOLS + UTILITIES + POTIONS:
        definition = vanilla.json(f"items/{name}")
        definition["model"] = add(definition["model"], 0 if name in POTIONS else UTILITY_DARK)
        write_json(PACK / f"assets/minecraft/items/{name}.json", definition)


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
        "description": "\u00a72Poison Hydra\u00a7r\n\u00a77Venom on swords, armor, tools and webs",
        "min_format": 75, "max_format": 75}})

    misc = PACK / "assets/minecraft/textures/misc"
    misc.mkdir(parents=True)
    for name, picture in (("item", glint_texture()), ("armor", glint_texture(ARMOR_STRENGTH))):
        path = misc / f"enchanted_glint_{name}.png"
        picture.save(path, optimize=True)
        write_json(Path(f"{path}.mcmeta"), {"texture": {"blur": True}})
    write_swords()
    write_armor(vanilla)
    write_utilities(vanilla)
    write_pearl(vanilla)
    write_shield(vanilla)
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
