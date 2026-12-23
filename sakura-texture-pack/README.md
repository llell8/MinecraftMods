# Sakura Swords

A resource pack for Minecraft Java 1.21.11. No mods needed.

- Swords keep their vanilla look, with a light pink tint.
- Animated 2D petals fall across the sword in hand, on the ground and in item frames, and
  drift over its inventory icon.
- The enchantment glint is pink. Minecraft shares one glint texture between
  items, so other enchanted items turn pink too.

`python3 generate.py` (needs Pillow) redraws `pack/` and writes
`build/SakuraSwords.zip`. Put the zip in `.minecraft/resourcepacks` and enable
it under Options > Resource Packs. `BLADE_TINT` and `GLINT` at the top of the
script set the colours.
