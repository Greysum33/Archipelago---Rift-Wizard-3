"""Static tables for the Rift Wizard 3 world.

Everything here is derived from data/gamedata.json, which tools/extract_data.py
produces from the game's own python sources.  IDs are index based, so the json
must only ever be regenerated together with a new world version.
"""
import json
import pkgutil
from typing import Dict, List, NamedTuple, Optional, Tuple

GAME_NAME = "Rift Wizard 3"

ITEM_BASE = 7_730_000
LOCATION_BASE = 7_740_000

_raw = json.loads(pkgutil.get_data(__name__, "data/gamedata.json").decode("utf-8"))

LAST_LEVEL: int = _raw["last_level"]  # 21: the final boss realm
DAMAGE_TAGS: List[str] = _raw["damage_tags"]
SPELLS: List[dict] = _raw["spells"]
EQUIPMENT: List[dict] = _raw["equipment"]
MONSTERS: List[dict] = _raw["monsters"]

# Game modes a win can be required in. "Normal" is the regular game, the rest are the game's trials.
MODE_NORMAL = "Normal"
TRIAL_SCHOOLS: Dict[str, str] = {
	"Pyromancer": "Fire", "Electromancer": "Lightning", "Cryomancer": "Ice", "Necromancer": "Dark",
	"Phytomancer": "Nature", "Manamancer": "Arcane", "Sanctumancer": "Holy", "Ferromancer": "Metallic",
	"Hemomancer": "Blood",
}
GAME_MODES: List[str] = [
	MODE_NORMAL, "Limited Spellbook", "Improviser", "Pyromancer", "Electromancer", "Cryomancer", "Necromancer",
	"Phytomancer", "Manamancer", "Sanctumancer", "Ferromancer", "Hemomancer", "Oner", "Amnesiac", "Wild Magic",
	"Blood Rites", "Flawless", "Artificer", "Scavenger", "Adventuring Party", "Chronomancer", "Vanguard",
	"Mordred's Vengeance",
]

SPELL_TAGS: List[str] = sorted({t for s in SPELLS for t in s["tags"]})
BLUEPRINT_SCHOOLS: List[str] = sorted({e["tags"][0] for e in EQUIPMENT})

# ---------------------------------------------------------------- item names

ITEM_VICTORY = "Victory"
ITEM_RIFT_KEY = "Progressive Rift Key"
ITEM_START_SP = "Starting SP +1"
ITEM_START_HP = "Starting Max HP +10"
ITEM_ORB = "Memory Orb"
ITEM_COMPONENT = "Component Cache"
ITEM_HEAL = "Healing Draught"
TRAP_STUN = "Stun Trap"
TRAP_BLIND = "Blind Trap"
TRAP_SILENCE = "Silence Trap"
TRAP_AMBUSH = "Ambush Trap"

MISC_ITEMS: List[str] = [
	ITEM_RIFT_KEY, ITEM_START_SP, ITEM_START_HP, ITEM_ORB, ITEM_COMPONENT, ITEM_HEAL,
	TRAP_STUN, TRAP_BLIND, TRAP_SILENCE, TRAP_AMBUSH,
]
FILLER_ITEMS: List[str] = [ITEM_ORB, ITEM_COMPONENT, ITEM_HEAL]
TRAP_ITEMS: List[str] = [TRAP_STUN, TRAP_BLIND, TRAP_SILENCE, TRAP_AMBUSH]


def spell_item(spell: str) -> str:
	return f"Spell: {spell}"


def spell_upgrades_item(spell: str) -> str:
	return f"Upgrades: {spell}"


def upgrade_item(spell: str, upgrade: str) -> str:
	return f"Upgrade: {spell} - {upgrade}"


def blueprint_item(equipment: str) -> str:
	return f"Blueprint: {equipment}"


def school_blueprints_item(school: str) -> str:
	return f"Blueprints: {school}"


STARTING_SPELLS: List[str] = [s["name"] for s in SPELLS if s["level"] <= 1]
LOCKED_SPELLS: List[str] = [s["name"] for s in SPELLS if s["level"] > 1]

item_name_to_id: Dict[str, int] = {}
for _i, _name in enumerate(MISC_ITEMS):
	item_name_to_id[_name] = ITEM_BASE + 1 + _i
for _i, _s in enumerate(SPELLS):
	if _s["level"] > 1:
		item_name_to_id[spell_item(_s["name"])] = ITEM_BASE + 1000 + _i
	item_name_to_id[spell_upgrades_item(_s["name"])] = ITEM_BASE + 2000 + _i
	for _j, _u in enumerate(_s["upgrades"]):
		item_name_to_id[upgrade_item(_s["name"], _u)] = ITEM_BASE + 3000 + _i * 8 + _j
for _i, _e in enumerate(EQUIPMENT):
	item_name_to_id[blueprint_item(_e["name"])] = ITEM_BASE + 6000 + _i
for _i, _t in enumerate(BLUEPRINT_SCHOOLS):
	item_name_to_id[school_blueprints_item(_t)] = ITEM_BASE + 7000 + _i

item_name_groups: Dict[str, set] = {
	"Spells": {spell_item(s) for s in LOCKED_SPELLS},
	"Upgrades": {spell_upgrades_item(s["name"]) for s in SPELLS}
	| {upgrade_item(s["name"], u) for s in SPELLS for u in s["upgrades"]},
	"Blueprints": {blueprint_item(e["name"]) for e in EQUIPMENT}
	| {school_blueprints_item(t) for t in BLUEPRINT_SCHOOLS},
	"Traps": set(TRAP_ITEMS),
}

# ------------------------------------------------------------ location names


def realm_location(n: int) -> str:
	return f"Realm {n} Cleared"


def learn_location(spell: str) -> str:
	return f"Learn Spell: {spell}"


def slay_location(monster: str) -> str:
	return f"Slay: {monster}"


def craft_location(equipment: str) -> str:
	return f"Craft: {equipment}"


# Realm in which a regular monster of a given spawn level starts showing up (CommonContent.get_spawn_min_max).
_SPAWN_LEVEL_REALM = {1: 1, 2: 2, 3: 3, 4: 5, 5: 8, 6: 10, 7: 12, 8: 16, 9: 18}
# Rare monsters: difficulty class -> realm at which that class is rolled (RareMonsters.get_rare_spawn_bounds).
_RARE_REALM = {1: 4, 2: 9, 3: 17}


def monster_realm(monster: dict) -> int:
	if monster["source"] == "rare":
		return _RARE_REALM.get(monster["level"], 9)
	realm = _SPAWN_LEVEL_REALM.get(monster["level"], 10)
	if monster["source"] == "elite":
		realm = min(realm + 1, LAST_LEVEL - 1)
	return realm


def spell_learn_realm(level: int) -> int:
	"""You start with 1 SP and find 3 per realm; a spell costs its level in SP."""
	return max(1, (level + 4) // 3)


class Milestone(NamedTuple):
	counter: str           # counter key the client tracks
	threshold: int
	realm: int             # realm the player should be able to reach before this is expected
	name: str
	tag: Optional[str]     # spell tag / damage type the milestone depends on, if any
	kind: str              # category, used for special logic rules


def _tiers(counter: str, fmt: str, tiers: List[Tuple[int, int]], tag: Optional[str] = None, kind: str = "") -> List[Milestone]:
	return [Milestone(counter, t, r, fmt.format(n=t), tag, kind or counter) for t, r in tiers]


MILESTONES: List[Milestone] = []
MILESTONES += _tiers("kills", "Slay {n} Enemies", [(10, 1), (25, 1), (50, 2), (100, 3), (200, 4), (350, 5), (500, 6), (750, 7), (1000, 8), (1500, 10), (2000, 12), (3000, 14), (4000, 16), (5000, 18)])
MILESTONES += _tiers("dmg_dealt", "Deal {n} Damage", [(500, 1), (1000, 2), (2500, 3), (5000, 4), (10000, 5), (25000, 7), (50000, 9), (100000, 11), (200000, 13), (350000, 15), (500000, 17), (750000, 18), (1000000, 19)])
MILESTONES += _tiers("dmg_taken", "Take {n} Damage", [(50, 1), (100, 2), (250, 3), (500, 4), (1000, 6), (2000, 8), (3500, 10), (5000, 12), (7500, 14), (10000, 16)])
MILESTONES += _tiers("casts", "Cast {n} Spells", [(25, 1), (50, 1), (100, 2), (250, 3), (500, 5), (1000, 7), (1500, 9), (2500, 12), (4000, 15)])
MILESTONES += _tiers("realms", "Clear {n} Realms in Total", [(5, 2), (10, 3), (20, 5), (30, 6), (50, 8), (75, 10), (100, 12)])
MILESTONES += _tiers("orbs", "Collect {n} Memory Orbs", [(5, 2), (10, 3), (25, 4), (50, 6), (100, 9), (150, 12)])
MILESTONES += _tiers("components", "Collect {n} Components", [(5, 2), (10, 3), (25, 5), (50, 7), (100, 10), (150, 13)])
MILESTONES += _tiers("crafts", "Craft {n} Equipment in Total", [(1, 3), (3, 4), (5, 5), (10, 7), (20, 9), (35, 12), (50, 14)])
MILESTONES += _tiers("upgrades", "Buy {n} Spell Upgrades", [(1, 2), (3, 3), (5, 4), (10, 6), (20, 8), (35, 11), (50, 13)])
for _t in DAMAGE_TAGS:
	MILESTONES += _tiers(f"kills_{_t}", "Slay {n} Enemies with " + _t, [(10, 1), (50, 3), (150, 5), (400, 8), (1000, 12)], tag=_t, kind="kills_tag")
for _t in SPELL_TAGS:
	MILESTONES += _tiers(f"casts_{_t}", "Cast {n} " + _t + " Spells", [(10, 1), (50, 3), (150, 6), (400, 10)], tag=_t, kind="casts_tag")
MILESTONES += _tiers("boss_kills", "Slay {n} Elite Monsters", [(1, 2), (5, 5), (10, 8), (25, 12), (50, 16)])
MILESTONES += _tiers("deaths", "Die {n} Times", [(1, 1), (3, 1), (5, 1), (10, 1)])
MILESTONES += _tiers("summons", "Summon {n} Minions", [(10, 1), (50, 2), (200, 4), (500, 7), (1000, 10)])
MILESTONES += _tiers("shrines", "Use {n} Shrines", [(1, 2), (5, 4), (10, 6), (25, 10)])
MILESTONES += _tiers("turns", "Take {n} Turns", [(100, 1), (500, 3), (1000, 5), (2500, 8), (5000, 11), (10000, 15)])
MILESTONES += _tiers("flawless", "Clear {n} Realms Without Taking Damage", [(1, 1), (3, 2), (5, 3), (10, 5)])
MILESTONES += _tiers("swift", "Clear {n} Realms Within 10 Turns", [(1, 1), (5, 3), (10, 5)])
MILESTONES += _tiers("max_hit", "Deal {n} Damage in One Hit", [(50, 3), (100, 6), (250, 10), (500, 14)])
MILESTONES += _tiers("max_spells", "Know {n} Spells at Once", [(3, 2), (5, 3), (8, 5), (10, 7)])
MILESTONES += _tiers("max_equipment", "Wear {n} Equipment at Once", [(2, 4), (4, 7), (6, 10)])
MILESTONES += _tiers("max_hp", "Reach {n} Max HP", [(100, 3), (150, 5), (200, 8), (300, 12)])
MILESTONES += _tiers("max_sp", "Hold {n} Unspent SP", [(10, 4), (20, 8)])

location_name_to_id: Dict[str, int] = {}
for _n in range(1, LAST_LEVEL):
	location_name_to_id[realm_location(_n)] = LOCATION_BASE + _n
for _i, _s in enumerate(SPELLS):
	location_name_to_id[learn_location(_s["name"])] = LOCATION_BASE + 1000 + _i
for _i, _m in enumerate(MONSTERS):
	location_name_to_id[slay_location(_m["name"])] = LOCATION_BASE + 2000 + _i
for _i, _e in enumerate(EQUIPMENT):
	location_name_to_id[craft_location(_e["name"])] = LOCATION_BASE + 3000 + _i
for _i, _ms in enumerate(MILESTONES):
	location_name_to_id[_ms.name] = LOCATION_BASE + 5000 + _i

location_name_groups: Dict[str, set] = {
	"Realms": {realm_location(n) for n in range(1, LAST_LEVEL)},
	"Spells": {learn_location(s["name"]) for s in SPELLS},
	"Bestiary": {slay_location(m["name"]) for m in MONSTERS},
	"Crafting": {craft_location(e["name"]) for e in EQUIPMENT},
	"Milestones": {m.name for m in MILESTONES},
}

assert len(item_name_to_id) == len(set(item_name_to_id.values()))
assert len(location_name_to_id) == len(set(location_name_to_id.values()))
