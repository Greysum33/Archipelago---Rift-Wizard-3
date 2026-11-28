"""Regenerate apworld/rift_wizard_3/data/gamedata.json from an installed copy of Rift Wizard 3.

Usage: py tools/extract_data.py "E:\\SteamLibrary\\steamapps\\common\\Rift Wizard 3"

Runs on any CPython 3: the game's python files are imported with their native dependencies stubbed out,
which is enough to build the spell, equipment and monster tables. Nothing is written to the game folder
(SteamAdapter is stubbed too, so no stats are touched).
"""
import json
import os
import sys
import warnings
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "apworld", "rift_wizard_3", "data", "gamedata.json")

game_dir = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else r"E:\SteamLibrary\steamapps\common\Rift Wizard 3"
sys.dont_write_bytecode = True
sys.path.insert(0, game_dir)
for name in ("tcod", "tcod.libtcodpy", "numpy", "steamworks", "dill", "pygame", "SteamAdapter"):
	sys.modules[name] = mock.MagicMock(name=name)
os.chdir(game_dir)  # the game loads its text and localisation relative to its own folder
warnings.simplefilter("ignore")

import Game  # noqa: E402  (must come first: the game's modules import each other in a circle)
import Level  # noqa: E402
import Spells, Equipment, Monsters, RareMonsters  # noqa: E402

spells = []
for constructor in Spells.all_player_spell_constructors:
	s = constructor()
	spells.append({"name": s.name, "level": s.level, "tags": [t.name for t in s.tags],
				   "upgrades": [u.name for u in s.spell_upgrades]})

equipment = []
for constructor in Equipment.all_equipment:
	e = constructor()
	equipment.append({"name": e.name, "slot": e.slot, "tags": [t.name for t in e.tags]})

monsters = []
seen = set()


def record(unit, source, level):
	if unit.name in seen: return
	seen.add(unit.name)
	monsters.append({"name": unit.name, "source": source, "level": level})


for spawner, level, elite in Monsters.spawn_options:
	record(spawner(), "common", level)
	if elite: record(elite(), "elite", level)
for entry in RareMonsters.rare_monsters:
	record(entry[0](), "rare", entry[1])

data = {"last_level": Level.LAST_LEVEL, "damage_tags": [t.name for t in Level.damage_tags],
		"spells": spells, "equipment": equipment, "monsters": monsters}
with open(OUT, "w", encoding="utf-8") as f:
	json.dump(data, f, separators=(",", ":"))
print("wrote %s: %d spells, %d upgrades, %d equipment, %d monsters" % (
	OUT, len(spells), sum(len(s["upgrades"]) for s in spells), len(equipment), len(monsters)))
