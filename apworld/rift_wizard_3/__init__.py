import math
from typing import Any, Callable, ClassVar, Dict, List, Optional, Set, Tuple

from BaseClasses import CollectionState, Item, ItemClassification, Location, Region, Tutorial
from worlds.AutoWorld import WebWorld, World

from . import data
from .options import (Bestiary, BlueprintUnlocks, LogicDifficulty, Milestones, RiftWizard3Options, UpgradeUnlocks,
					  option_groups)


class RiftWizard3Item(Item):
	game = data.GAME_NAME


class RiftWizard3Location(Location):
	game = data.GAME_NAME


class RiftWizard3Web(WebWorld):
	theme = "dirt"
	option_groups = option_groups
	tutorials = [Tutorial(
		"Multiworld Setup Guide",
		"A guide to setting up the Rift Wizard 3 Archipelago mod.",
		"English",
		"setup_en.md",
		"setup/en",
		["RW3 Archipelago"],
	)]


class RiftWizard3World(World):
	"""Rift Wizard 3 is a tough traditional roguelike with no meta progression: blast through 21 realms with
	whatever spells, upgrades and crafted equipment you can afford. In Archipelago your spellbook starts with
	only the tier 1 spells; every other spell, every spell upgrade and every blueprint is found in the multiworld."""

	game = data.GAME_NAME
	web = RiftWizard3Web()
	options_dataclass = RiftWizard3Options
	options: RiftWizard3Options
	topology_present = False

	item_name_to_id: ClassVar[Dict[str, int]] = data.item_name_to_id
	location_name_to_id: ClassVar[Dict[str, int]] = data.location_name_to_id
	item_name_groups = data.item_name_groups
	location_name_groups = data.location_name_groups

	# per-slot state built during generation
	goal: int
	required_modes: List[str]
	key_gates: List[int]
	spell_unlock: Dict[str, str]
	upgrade_unlock: Dict[Tuple[str, str], str]
	equip_unlock: Dict[str, str]
	active_locations: Dict[str, int]          # location name -> realm region it lives in
	active_milestones: List[data.Milestone]
	blueprints_are_progression: bool

	# ------------------------------------------------------------------ setup

	def generate_early(self) -> None:
		opts = self.options
		self.goal = opts.goal_realm.value
		chosen = set(opts.required_modes.value) or {data.MODE_NORMAL}
		self.required_modes = [m for m in data.GAME_MODES if m in chosen]

		keys = opts.realm_keys.value
		self.key_gates = sorted({max(1, min(self.goal - 1, round(j * self.goal / (keys + 1)))) for j in range(1, keys + 1)})

		self.spell_unlock = {name: data.spell_item(name) for name in data.LOCKED_SPELLS}

		self.upgrade_unlock = {}
		if opts.upgrade_unlocks == UpgradeUnlocks.option_per_spell:
			for s in data.SPELLS:
				for u in s["upgrades"]:
					self.upgrade_unlock[(s["name"], u)] = data.spell_upgrades_item(s["name"])
		elif opts.upgrade_unlocks == UpgradeUnlocks.option_individual:
			for s in data.SPELLS:
				for u in s["upgrades"]:
					self.upgrade_unlock[(s["name"], u)] = data.upgrade_item(s["name"], u)

		self.equip_unlock = {}
		if opts.blueprint_unlocks == BlueprintUnlocks.option_individual:
			self.equip_unlock = {e["name"]: data.blueprint_item(e["name"]) for e in data.EQUIPMENT}
		elif opts.blueprint_unlocks == BlueprintUnlocks.option_by_school:
			self.equip_unlock = {e["name"]: data.school_blueprints_item(e["tags"][0]) for e in data.EQUIPMENT}

		self.blueprints_are_progression = bool(opts.craft_sanity)

		# Which locations exist, and the deepest realm the player is expected to have reached for each.
		locs: Dict[str, int] = {}
		for n in range(1, self.goal):
			if n < data.LAST_LEVEL:
				locs[data.realm_location(n)] = n
		if opts.spell_sanity:
			for s in data.SPELLS:
				locs[data.learn_location(s["name"])] = min(self.goal, data.spell_learn_realm(s["level"]))
		wanted_sources = {
			Bestiary.option_off: set(),
			Bestiary.option_common: {"common"},
			Bestiary.option_common_and_elite: {"common", "elite"},
			Bestiary.option_all: {"common", "elite", "rare"},
		}[opts.bestiary.value]
		for m in data.MONSTERS:
			realm = data.monster_realm(m)
			if m["source"] in wanted_sources and realm <= min(self.goal, data.LAST_LEVEL - 1):
				locs[data.slay_location(m["name"])] = realm
		if opts.craft_sanity:
			for e in data.EQUIPMENT:
				locs[data.craft_location(e["name"])] = min(self.goal, 4)

		self.active_milestones = []
		if opts.milestones != Milestones.option_off:
			seen_per_counter: Dict[str, int] = {}
			for ms in data.MILESTONES:
				idx = seen_per_counter.get(ms.counter, 0)
				seen_per_counter[ms.counter] = idx + 1
				if opts.milestones == Milestones.option_reduced and idx % 2 == 1:
					continue
				if ms.realm > self.goal:
					continue
				self.active_milestones.append(ms)
				locs[ms.name] = ms.realm
		self.active_locations = locs

	# ---------------------------------------------------------------- regions

	def create_regions(self) -> None:
		player = self.player
		mw = self.multiworld
		menu = Region("Menu", player, mw)
		mw.regions.append(menu)
		realms: Dict[int, Region] = {}
		prev = menu
		for n in range(1, self.goal + 1):
			region = Region(f"Realm {n}", player, mw)
			mw.regions.append(region)
			realms[n] = region
			prev.connect(region, f"Rift to Realm {n}", self._entrance_rule(n))
			prev = region

		for name, realm in self.active_locations.items():
			region = realms[realm]
			loc = RiftWizard3Location(player, name, data.location_name_to_id[name], region)
			region.locations.append(loc)

		victory = RiftWizard3Location(player, "Victory", None, realms[self.goal])
		victory.place_locked_item(RiftWizard3Item(data.ITEM_VICTORY, ItemClassification.progression, None, player))
		victory.access_rule = self._victory_rule()
		realms[self.goal].locations.append(victory)
		mw.completion_condition[player] = lambda state: state.has(data.ITEM_VICTORY, player)

	# ------------------------------------------------------------------ rules

	def _arsenal(self, realm: int) -> Tuple[int, int]:
		"""Number of spell items and upgrade items the logic wants before `realm` is entered."""
		mult = {LogicDifficulty.option_relaxed: 1.5, LogicDifficulty.option_normal: 1.0,
				LogicDifficulty.option_strict: 0.4}[self.options.logic_difficulty.value]
		spells = max(0, 3 * (realm - 3)) * mult
		upgrades = max(0, 2 * (realm - 4)) * mult
		if self.options.upgrade_unlocks == UpgradeUnlocks.option_individual:
			upgrades *= 3
		elif self.options.upgrade_unlocks == UpgradeUnlocks.option_unlocked:
			upgrades = 0
		spells = min(int(math.ceil(spells)), len(data.LOCKED_SPELLS) // 2)
		upgrades = min(int(math.ceil(upgrades)), len(set(self.upgrade_unlock.values())) // 2)
		return spells, upgrades

	def _arsenal_rule(self, realm: int) -> Callable[[CollectionState], bool]:
		spells, upgrades = self._arsenal(realm)
		player = self.player
		if not spells and not upgrades:
			return lambda state: True
		return lambda state: (state.has_group("Spells", player, spells)
							  and (not upgrades or state.has_group("Upgrades", player, upgrades)))

	def _victory_rule(self) -> Callable[[CollectionState], bool]:
		"""The final realm's arsenal, plus enough spells of the school for every required single-school trial."""
		arsenal = self._arsenal_rule(self.goal + 1)
		player = self.player
		school_needs: List[Tuple[Tuple[str, ...], int]] = []
		for mode in self.required_modes:
			school = data.TRIAL_SCHOOLS.get(mode)
			if not school:
				continue
			items = tuple(sorted(data.spell_item(s["name"]) for s in data.SPELLS if s["level"] > 1 and school in s["tags"]))
			school_needs.append((items, min(8, len(items) // 2)))
		if not school_needs:
			return arsenal
		return lambda state: arsenal(state) and all(
			state.has_from_list_unique(items, player, count) for items, count in school_needs)

	def _keys_needed(self, realm: int) -> int:
		return sum(1 for gate in self.key_gates if realm > gate)

	def _entrance_rule(self, realm: int) -> Callable[[CollectionState], bool]:
		arsenal = self._arsenal_rule(realm)
		keys = self._keys_needed(realm)
		player = self.player
		if not keys:
			return arsenal
		return lambda state: state.has(data.ITEM_RIFT_KEY, player, keys) and arsenal(state)

	def set_rules(self) -> None:
		player = self.player
		mw = self.multiworld
		opts = self.options

		spells_by_tag: Dict[str, Set[str]] = {}
		starting_tags: Set[str] = {"Physical", "Poison"}
		for s in data.SPELLS:
			if s["level"] <= 1:
				starting_tags.update(s["tags"])
			else:
				for t in s["tags"]:
					spells_by_tag.setdefault(t, set()).add(data.spell_item(s["name"]))

		# One entry per spell: (items that unlock an upgrade of it, item that unlocks the spell or None)
		upgrade_sources: List[Tuple[Tuple[str, ...], Optional[str]]] = []
		for s in data.SPELLS:
			items = tuple(sorted({self.upgrade_unlock[(s["name"], u)] for u in s["upgrades"] if (s["name"], u) in self.upgrade_unlock}))
			if items:
				upgrade_sources.append((items, self.spell_unlock.get(s["name"])))

		def can_buy_upgrade(state: CollectionState) -> bool:
			for items, spell in upgrade_sources:
				if (spell is None or state.has(spell, player)) and state.has_any(items, player):
					return True
			return False

		milestone_by_name = {ms.name: ms for ms in self.active_milestones}
		spell_by_learn = {data.learn_location(s["name"]): s["name"] for s in data.SPELLS}
		equip_by_craft = {data.craft_location(e["name"]): e["name"] for e in data.EQUIPMENT}

		for name in self.active_locations:
			loc = mw.get_location(name, player)
			if name.startswith("Realm ") and name.endswith(" Cleared"):
				loc.access_rule = self._arsenal_rule(int(name.split()[1]) + 1)
			elif name in spell_by_learn:
				item = self.spell_unlock.get(spell_by_learn[name])
				if item:
					loc.access_rule = lambda state, item=item: state.has(item, player)
			elif name in equip_by_craft:
				item = self.equip_unlock.get(equip_by_craft[name])
				if item:
					loc.access_rule = lambda state, item=item: state.has(item, player)
			elif name in milestone_by_name:
				ms = milestone_by_name[name]
				if ms.kind in ("kills_tag", "casts_tag") and ms.tag not in starting_tags:
					items = tuple(sorted(spells_by_tag.get(ms.tag, ())))
					loc.access_rule = lambda state, items=items: state.has_any(items, player)
				elif ms.kind == "upgrades" and opts.upgrade_unlocks != UpgradeUnlocks.option_unlocked:
					loc.access_rule = can_buy_upgrade

	# ------------------------------------------------------------------ items

	def _classification(self, name: str) -> ItemClassification:
		if name in data.item_name_groups["Spells"] or name in data.item_name_groups["Upgrades"]:
			return ItemClassification.progression
		if name == data.ITEM_RIFT_KEY or name == data.ITEM_VICTORY:
			return ItemClassification.progression
		if name in data.item_name_groups["Blueprints"]:
			if getattr(self, "blueprints_are_progression", False):
				return ItemClassification.progression
			return ItemClassification.useful
		if name in (data.ITEM_START_SP, data.ITEM_START_HP):
			return ItemClassification.useful
		if name in data.TRAP_ITEMS:
			return ItemClassification.trap
		return ItemClassification.filler

	def create_item(self, name: str) -> RiftWizard3Item:
		return RiftWizard3Item(name, self._classification(name), data.item_name_to_id.get(name), self.player)

	def get_filler_item_name(self) -> str:
		return self.random.choice(data.FILLER_ITEMS)

	def create_items(self) -> None:
		opts = self.options
		rng = self.random
		slots = len(self.active_locations)

		spells = sorted(set(self.spell_unlock.values()))
		upgrades = sorted(set(self.upgrade_unlock.values()))
		blueprints = sorted(set(self.equip_unlock.values()))
		keys = [data.ITEM_RIFT_KEY] * len(self.key_gates)
		rng.shuffle(spells)
		rng.shuffle(upgrades)
		rng.shuffle(blueprints)

		precollected: List[str] = []
		# Some crafting must always be possible so the "craft N equipment" milestones never deadlock.
		if opts.blueprint_unlocks == BlueprintUnlocks.option_individual:
			start = min(opts.starting_blueprints.value, len(blueprints))
		elif opts.blueprint_unlocks == BlueprintUnlocks.option_by_school:
			start = min(2, len(blueprints))
		else:
			start = 0
		precollected += blueprints[:start]
		blueprints = blueprints[start:]

		# If the enabled checks cannot hold every unlock, the overflow simply starts unlocked.
		overflow = len(spells) + len(upgrades) + len(blueprints) + len(keys) - slots
		for pool in (blueprints, upgrades, spells):
			while overflow > 0 and pool:
				precollected.append(pool.pop())
				overflow -= 1
		if overflow > 0:
			raise Exception(f"Rift Wizard 3 ({self.player_name}): not enough locations enabled for the item pool.")

		pool_names = spells + upgrades + blueprints + keys
		free = slots - len(pool_names)

		if opts.permanent_bonuses and free > 0:
			bonus = min(free, 20)
			for i in range(bonus):
				pool_names.append(data.ITEM_START_SP if i % 2 == 0 else data.ITEM_START_HP)
			free -= bonus

		traps = (free * opts.trap_percentage.value) // 100
		for _ in range(traps):
			pool_names.append(rng.choice(data.TRAP_ITEMS))
		for _ in range(free - traps):
			pool_names.append(self.get_filler_item_name())

		for name in precollected:
			self.multiworld.push_precollected(self.create_item(name))
		self.multiworld.itempool += [self.create_item(name) for name in pool_names]

	# ------------------------------------------------------------- slot data

	def fill_slot_data(self) -> Dict[str, Any]:
		ids = data.item_name_to_id
		lids = data.location_name_to_id
		active = self.active_locations
		milestones: Dict[str, List[List[int]]] = {}
		for ms in self.active_milestones:
			milestones.setdefault(ms.counter, []).append([ms.threshold, lids[ms.name]])
		return {
			"version": 1,
			"goal_realm": self.goal,
			"required_modes": list(self.required_modes),
			"last_level": data.LAST_LEVEL,
			"death_link": bool(self.options.death_link.value),
			"key_gates": list(self.key_gates),
			"spell_unlock": {spell: ids[item] for spell, item in self.spell_unlock.items()},
			"upgrade_unlock": {f"{spell}|{upg}": ids[item] for (spell, upg), item in self.upgrade_unlock.items()},
			"equip_unlock": {equip: ids[item] for equip, item in self.equip_unlock.items()},
			"realm_loc": {str(n): lids[data.realm_location(n)] for n in range(1, data.LAST_LEVEL) if data.realm_location(n) in active},
			"learn_loc": {s["name"]: lids[data.learn_location(s["name"])] for s in data.SPELLS if data.learn_location(s["name"]) in active},
			"slay_loc": {m["name"]: lids[data.slay_location(m["name"])] for m in data.MONSTERS if data.slay_location(m["name"]) in active},
			"craft_loc": {e["name"]: lids[data.craft_location(e["name"])] for e in data.EQUIPMENT if data.craft_location(e["name"]) in active},
			"milestones": milestones,
			"items": {
				"rift_key": ids[data.ITEM_RIFT_KEY],
				"start_sp": ids[data.ITEM_START_SP],
				"start_hp": ids[data.ITEM_START_HP],
				"orb": ids[data.ITEM_ORB],
				"component": ids[data.ITEM_COMPONENT],
				"heal": ids[data.ITEM_HEAL],
				"trap_stun": ids[data.TRAP_STUN],
				"trap_blind": ids[data.TRAP_BLIND],
				"trap_silence": ids[data.TRAP_SILENCE],
				"trap_ambush": ids[data.TRAP_AMBUSH],
			},
		}
