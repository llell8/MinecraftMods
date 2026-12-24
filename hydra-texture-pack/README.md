# Poison Hydra

A resource pack for Minecraft Java 1.21.11. No mods needed. Work in progress:

- Swords keep their vanilla look, with 2D venom running down the blade's edge.
- Armor keeps its vanilla look, with see-through, arrow-shaped poison waves sliding down
  it and snake eyes on the helmet. The worn armor wave comes from a small addition to the
  game's `entity.fsh` shader, so it does not show while an Iris/OptiFine shader pack is on.
- Cobwebs are pale gray-green with falling venom drops.
- The enchantment glint is a dark green-gray on items and armor.

`python3 generate.py path/to/client.jar` (needs Pillow and the 1.21.11 game jar, for
armor and cobweb outlines) redraws `pack/` and writes
`build/PoisonHydra.zip`. The colours are set at the top of the script.
