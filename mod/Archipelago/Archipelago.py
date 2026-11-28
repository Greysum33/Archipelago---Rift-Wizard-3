"""Archipelago multiworld client for Rift Wizard 3.

Spells above tier 1, spell upgrades and equipment blueprints stay locked until the matching item
arrives from the multiworld.  Clearing realms, learning spells, slaying new monsters and a long list
of cumulative milestones send checks.  Press F8 in game to connect.

Nothing in here edits game files: every hook wraps a method at load time, and every hook falls back
to the original behaviour if this mod is not connected to (or has never joined) a multiworld.
"""
import json
import os
import random
import sys
import time
import traceback
from collections import Counter

import pygame

import Level as LevelModule
from Level import (EventOnDamaged, EventOnDeath, EventOnItemPickup, EventOnLevelComplete, EventOnSpellCast,
				   EventOnUnitAdded, TEAM_ENEMY, TEAM_PLAYER, are_hostile, BlindBuff, ComponentPickup, Equipment,
				   MemoryOrb, Silence, Spell, Stun, Unit, Upgrade)
import Game as GameModule
from Game import Game

MOD_DIR = os.path.dirname(os.path.abspath(__file__))

try:
	from mods.Archipelago import ap_net
except Exception:
	# The mod loader normally exposes this folder as the package mods.Archipelago; load by path if it did not.
	import importlib.util
	_spec = importlib.util.spec_from_file_location("rw3_archipelago_net", os.path.join(MOD_DIR, "ap_net.py"))
	ap_net = importlib.util.module_from_spec(_spec)
	_spec.loader.exec_module(ap_net)

def find_data_dir():
	"""Settings and progress live in <game folder>/mod_data/Archipelago, never in the mod folder itself.

	A Steam Workshop copy of the mod sits in Steam's download folder, which Steam may replace on every
	update, and a mod folder that holds no personal data is also safe to upload as it is.
	"""
	if getattr(sys, "frozen", False):
		game_dir = os.path.dirname(os.path.abspath(sys.executable))
	else:
		main = sys.modules.get("__main__")
		main_file = getattr(main, "__file__", None)
		game_dir = os.path.dirname(os.path.abspath(main_file)) if main_file else os.getcwd()
	return os.path.join(game_dir, "mod_data", "Archipelago")


DATA_DIR = find_data_dir()
CONFIG_PATH = os.path.join(DATA_DIR, "ap_config.json")
SAVE_DIR = os.path.join(DATA_DIR, "saves")
CACHE_DIR = os.path.join(DATA_DIR, "cache")
LOG_PATH = os.path.join(DATA_DIR, "ap_log.txt")


def migrate_old_data():
	"""Copy settings, saves and cache from where older versions kept them (inside the mod folder).

	Files are copied, not moved, and nothing that already exists in the new place is overwritten.
	Returns the list of copied paths, relative to the data folder.
	"""
	import shutil
	copied = []
	os.makedirs(DATA_DIR, exist_ok=True)
	if os.path.normcase(os.path.abspath(MOD_DIR)) == os.path.normcase(os.path.abspath(DATA_DIR)): return copied
	for name in ("ap_config.json", "saves", "cache"):
		old = os.path.join(MOD_DIR, name)
		new = os.path.join(DATA_DIR, name)
		if os.path.isfile(old):
			if not os.path.exists(new):
				shutil.copy2(old, new)
				copied.append(name)
		elif os.path.isdir(old):
			os.makedirs(new, exist_ok=True)
			for entry in os.listdir(old):
				src = os.path.join(old, entry)
				dst = os.path.join(new, entry)
				if os.path.isfile(src) and not os.path.exists(dst):
					shutil.copy2(src, dst)
					copied.append(name + "/" + entry)
	return copied


try:
	MIGRATED = migrate_old_data()
except Exception:
	MIGRATED = ["failed: " + traceback.format_exc()]

COLOR_INFO = (200, 200, 255)
COLOR_GOOD = (120, 255, 140)
COLOR_BAD = (255, 110, 110)
COLOR_ITEM = (255, 217, 102)
COLOR_DIM = (150, 150, 150)

DEFAULT_CONFIG = {
	"host": "localhost:38281",
	"slot": "",
	"password": "",
	"auto_connect": True,
	"show_locked": False,     # False hides locked spells and blueprints from the shop lists, True greys them out
	"death_link": None,       # None follows the option from your yaml, True/False overrides it
	"hotkey": "f8",
	"last_save": "",
	"uuid": "",
}


# ------------------------------------------------------------------- logging

def log(message):
	try:
		with open(LOG_PATH, "a", encoding="utf-8") as f:
			f.write("%s %s\n" % (time.strftime("%H:%M:%S"), message))
	except Exception:
		pass


def log_exception(where):
	log("ERROR in %s:\n%s" % (where, traceback.format_exc()))


def guarded(where):
	"""Decorator: a failure inside mod code must never take the game down with it."""
	def decorate(fn):
		def wrapper(*args, **kwargs):
			try:
				return fn(*args, **kwargs)
			except Exception:
				log_exception(where)
				return None
		return wrapper
	return decorate


# --------------------------------------------------------------------- state

class APState(object):

	def __init__(self):
		self.config = dict(DEFAULT_CONFIG)
		self.client = None
		self.view = None
		self.frame = 0

		# Per multiworld slot, persisted in saves/<seed>_<slot>.json
		self.save_path = None
		self.seed = None
		self.slot_name = None
		self.slot_data = None
		self.counters = Counter()
		self.checked = set()        # every location id found locally
		self.received = []          # item ids as the server lists them, in order
		self.applied = 0            # how many of `received` already had their one-off effect queued
		self.pending = []           # one-off item ids waiting for a run to land in
		self.goal_done = False
		self.mode_wins = []         # game modes the goal realm has been cleared in

		# Session only
		self.counts = Counter()     # item id -> copies received
		self.server_checked = set()
		self.sent = set()
		self.total_locations = 0
		self.dirty_counters = False
		self.dirty_save = False
		self.last_save_time = 0.0
		self.notifications = []     # [text, color, expiry]
		self.pending_death = None
		self.death_from_link = False
		self.last_death_sent = 0.0
		self.turn_level = None
		self.turn_last = 0
		self.was_connected = False
		self.reported_failure = False
		self.last_gate_notice = 0.0

		self.panel_open = False
		self.panel_field = 0
		self.text_cache = {}

	# ------------------------------------------------------------- config

	def load_config(self):
		try:
			with open(CONFIG_PATH, "r", encoding="utf-8") as f:
				loaded = json.load(f)
			if isinstance(loaded, dict): self.config.update(loaded)
		except FileNotFoundError:
			pass
		except Exception:
			log_exception("load_config")
		if not self.config.get("uuid"):
			self.config["uuid"] = ap_net.make_uuid()
			self.save_config()

	def save_config(self):
		try:
			with open(CONFIG_PATH, "w", encoding="utf-8") as f:
				json.dump(self.config, f, indent=1)
		except Exception:
			log_exception("save_config")

	# -------------------------------------------------------- persistence

	@property
	def active(self):
		return self.slot_data is not None

	def item_id(self, key):
		return (self.slot_data.get("items") or {}).get(key)

	def reset_slot(self):
		self.save_path = None
		self.seed = None
		self.slot_name = None
		self.slot_data = None
		self.counters = Counter()
		self.checked = set()
		self.received = []
		self.applied = 0
		self.pending = []
		self.goal_done = False
		self.mode_wins = []
		self.counts = Counter()
		self.server_checked = set()
		self.sent = set()

	def load_save(self, path):
		with open(path, "r", encoding="utf-8") as f:
			raw = json.load(f)
		self.reset_slot()
		self.save_path = path
		self.seed = raw.get("seed")
		self.slot_name = raw.get("slot_name")
		self.slot_data = raw.get("slot_data")
		self.counters = Counter(raw.get("counters") or {})
		self.checked = set(raw.get("checked") or [])
		self.received = list(raw.get("received") or [])
		self.applied = int(raw.get("applied") or 0)
		self.pending = list(raw.get("pending") or [])
		self.goal_done = bool(raw.get("goal_done"))
		self.mode_wins = list(raw.get("mode_wins") or [])
		self.counts = Counter(self.received)

	def write_save(self):
		if not self.save_path or not self.active: return
		raw = {
			"seed": self.seed,
			"slot_name": self.slot_name,
			"slot_data": self.slot_data,
			"counters": dict(self.counters),
			"checked": sorted(self.checked),
			"received": self.received,
			"applied": self.applied,
			"pending": self.pending,
			"goal_done": self.goal_done,
			"mode_wins": self.mode_wins,
		}
		try:
			os.makedirs(SAVE_DIR, exist_ok=True)
			tmp = self.save_path + ".tmp"
			with open(tmp, "w", encoding="utf-8") as f:
				json.dump(raw, f)
			os.replace(tmp, self.save_path)
		except Exception:
			log_exception("write_save")
		self.dirty_save = False
		self.last_save_time = time.time()

	# ------------------------------------------------------ notifications

	def notify(self, text, color=COLOR_INFO, seconds=7.0):
		text = str(text).replace("\n", " ")
		log("> " + text)
		self.notifications.append([text, color, time.time() + seconds])
		if len(self.notifications) > 8: self.notifications = self.notifications[-8:]

	# ------------------------------------------------------------- locks

	def spell_locked(self, spell):
		item = self.slot_data["spell_unlock"].get(spell.name)
		return item is not None and not self.counts[item]

	def upgrade_locked(self, upgrade):
		prereq = getattr(upgrade, "prereq", None)
		if prereq is None: return False
		item = self.slot_data["upgrade_unlock"].get("%s|%s" % (prereq.name, upgrade.name))
		return item is not None and not self.counts[item]

	def equipment_locked(self, equipment):
		item = self.slot_data["equip_unlock"].get(equipment.name)
		return item is not None and not self.counts[item]

	def is_locked(self, thing):
		if not self.active: return False
		if isinstance(thing, Spell): return self.spell_locked(thing)
		if isinstance(thing, Equipment): return self.equipment_locked(thing)
		if isinstance(thing, Upgrade): return self.upgrade_locked(thing)
		return False

	def keys_needed(self, realm):
		return sum(1 for gate in self.slot_data.get("key_gates") or [] if realm > gate)

	def death_link_enabled(self):
		override = self.config.get("death_link")
		if override is not None: return bool(override)
		return bool(self.slot_data and self.slot_data.get("death_link"))

	# ------------------------------------------------------------ checks

	def check(self, location_id):
		if location_id is None or location_id in self.checked: return
		self.checked.add(location_id)
		self.dirty_save = True

	def add(self, counter, amount=1):
		if amount <= 0: return
		self.counters[counter] += amount
		self.dirty_counters = True

	def high_water(self, counter, value):
		if value > self.counters[counter]:
			self.counters[counter] = value
			self.dirty_counters = True

	def evaluate_milestones(self):
		self.dirty_counters = False
		self.dirty_save = True
		counters = self.counters
		for counter, tiers in self.slot_data["milestones"].items():
			value = counters[counter]
			if not value: continue
			for threshold, location in tiers:
				if value >= threshold: self.check(location)

	def required_modes(self):
		"""None means any run counts (seeds generated before the option existed)."""
		modes = self.slot_data.get("required_modes")
		return list(modes) if modes else None

	def modes_remaining(self):
		return [m for m in (self.required_modes() or []) if m not in self.mode_wins]

	def goal_run_finished(self, game):
		"""The goal realm was just cleared; credit the mode this run was played in."""
		required = self.required_modes()
		if required is None:
			self.complete_goal()
			return
		mode = getattr(game, "trial_name", None) or "Normal"
		if mode not in required:
			if not self.goal_done:
				self.notify("This run's mode (%s) is not one of your required modes: %s" % (mode, ", ".join(self.modes_remaining())), COLOR_BAD, 15.0)
			return
		if mode not in self.mode_wins:
			self.mode_wins.append(mode)
			self.dirty_save = True
			left = self.modes_remaining()
			self.notify("%s cleared! %d of %d required modes done.%s" % (
				mode, len(required) - len(left), len(required), " Still to beat: " + ", ".join(left) if left else ""), COLOR_GOOD, 15.0)
		if not self.modes_remaining(): self.complete_goal()

	def complete_goal(self):
		if self.goal_done: return
		self.goal_done = True
		self.dirty_save = True
		self.notify("Goal complete!", COLOR_GOOD, 15.0)
		if self.client and self.client.connected:
			self.client.send({"cmd": "StatusUpdate", "status": ap_net.CLIENT_GOAL})

	# -------------------------------------------------------- connection

	def connect(self):
		self.disconnect(quiet=True)
		host = (self.config.get("host") or "").strip()
		slot = (self.config.get("slot") or "").strip()
		if not host or not slot:
			self.notify("Archipelago: enter a server and slot name first (press %s)." % self.config["hotkey"].upper(), COLOR_BAD)
			return
		tags = ["DeathLink"] if self.death_link_enabled() else []
		self.reported_failure = False
		self.was_connected = False
		self.client = ap_net.APClient(host, slot, self.config.get("password") or "", CACHE_DIR, self.config["uuid"], tags=tags, log=log)
		self.notify("Archipelago: connecting to %s as %s..." % (host, slot))

	def disconnect(self, quiet=False):
		if self.client:
			self.client.stop()
			self.client = None
			if not quiet: self.notify("Archipelago: disconnected.")

	def status_text(self):
		if self.client and self.client.connected:
			return "Connected to %s as %s" % (self.config.get("host"), self.slot_name or self.config.get("slot"))
		if self.client:
			return "%s..." % self.client.status.capitalize()
		if self.active:
			return "Offline (playing %s, checks are saved for later)" % (self.slot_name,)
		return "Not connected"


AP = APState()


def safe_name(text):
	return "".join(c if c.isalnum() or c in "-_" else "_" for c in str(text))[:60]


# ------------------------------------------------------------ network events

@guarded("on_connected")
def on_connected(info):
	seed = info["seed_name"]
	slot_name = AP.client.slot
	path = os.path.join(SAVE_DIR, "%s_%s.json" % (safe_name(seed), safe_name(slot_name)))
	if AP.save_path != path:
		if os.path.exists(path):
			AP.load_save(path)
		else:
			AP.reset_slot()
			AP.save_path = path
	AP.seed = seed
	AP.slot_name = slot_name
	if info["slot_data"]: AP.slot_data = info["slot_data"]
	if not AP.active:
		AP.notify("Archipelago: the server sent no slot data. Is this a Rift Wizard 3 slot?", COLOR_BAD, 15.0)
		return
	AP.config["last_save"] = os.path.basename(path)
	AP.save_config()

	AP.server_checked = set(info["checked_locations"])
	AP.total_locations = len(info["checked_locations"]) + len(info["missing_locations"])
	AP.checked |= AP.server_checked
	AP.sent = set()
	AP.was_connected = True
	AP.reported_failure = False
	AP.dirty_counters = True
	AP.write_save()
	AP.notify("Archipelago: connected as %s." % slot_name, COLOR_GOOD)

	wanted_tags = ["DeathLink"] if AP.death_link_enabled() else []
	if wanted_tags != AP.client.tags:
		AP.client.tags = wanted_tags
		AP.client.send({"cmd": "ConnectUpdate", "items_handling": 0b111, "tags": wanted_tags})
	if AP.goal_done: AP.client.send({"cmd": "StatusUpdate", "status": ap_net.CLIENT_GOAL})
	refresh_shop()


@guarded("on_items")
def on_items(index, items):
	if not AP.active: return
	if index == 0:
		AP.received = list(items)
	elif index == len(AP.received):
		AP.received.extend(items)
	elif index < len(AP.received):
		AP.received = AP.received[:index] + list(items)
	else:
		AP.client.send({"cmd": "Sync"})
		return
	AP.counts = Counter(AP.received)
	if AP.applied > len(AP.received): AP.applied = len(AP.received)

	ids = AP.slot_data.get("items") or {}
	one_off = {ids.get(k) for k in ("orb", "component", "heal", "trap_stun", "trap_blind", "trap_silence", "trap_ambush")}
	for item in AP.received[AP.applied:]:
		if item in one_off: AP.pending.append(item)
	AP.applied = len(AP.received)
	AP.dirty_save = True
	refresh_shop()


@guarded("pump_network")
def pump_network():
	client = AP.client
	if not client: return
	for _ in range(200):
		try:
			event = client.events.get_nowait()
		except Exception:
			break
		kind = event[0]
		if kind == "connected": on_connected(event[1])
		elif kind == "items": on_items(event[1], event[2])
		elif kind == "checked":
			AP.server_checked |= set(event[1])
			AP.checked |= set(event[1])
		elif kind == "print":
			AP.notify(event[1], COLOR_ITEM if event[2] == "ItemSend" else COLOR_INFO)
		elif kind == "refused":
			AP.notify("Archipelago refused the connection: %s" % ", ".join(event[1]), COLOR_BAD, 20.0)
			AP.client = None
			return
		elif kind == "disconnected":
			if AP.was_connected:
				AP.notify("Archipelago: connection lost, retrying. (%s)" % event[1], COLOR_BAD)
				AP.was_connected = False
			elif not AP.reported_failure:
				AP.notify("Archipelago: %s. Retrying in the background." % event[1], COLOR_BAD, 12.0)
				AP.reported_failure = True
		elif kind == "deathlink":
			data = event[1]
			if AP.death_link_enabled() and data.get("source") != AP.slot_name and time.time() - AP.last_death_sent > 3:
				AP.pending_death = data

	if client.connected and AP.active:
		unsent = AP.checked - AP.server_checked - AP.sent
		if unsent:
			client.send({"cmd": "LocationChecks", "locations": sorted(unsent)})
			AP.sent |= unsent


# -------------------------------------------------------------- game tracking

class LevelHandlers(object):
	"""Global event triggers for one level. Never pickled: Level.__getstate__ drops its event manager."""

	def __init__(self, game):
		self.game = game

	@guarded("on_death")
	def on_death(self, evt):
		if not AP.active: return
		unit = evt.unit
		player = self.game.p1
		if unit is player or not are_hostile(player, unit): return
		AP.add("kills")
		damage_event = evt.damage_event
		dtype = getattr(damage_event, "damage_type", None)
		if dtype is not None: AP.add("kills_" + dtype.name)
		slay = AP.slot_data["slay_loc"]
		AP.check(slay.get(unit.name))
		parent = getattr(unit, "parent", None)
		if parent is not None: AP.check(slay.get(parent.name))
		gen_params = getattr(unit.level, "gen_params", None)
		if gen_params is not None and any(boss is unit for boss in getattr(gen_params, "bosses", ())):
			AP.add("boss_kills")

	@guarded("on_damaged")
	def on_damaged(self, evt):
		if not AP.active or evt.damage <= 0: return
		unit = evt.unit
		player = self.game.p1
		if unit is player:
			AP.add("dmg_taken", evt.damage)
			unit.level._ap_hit = True
		elif are_hostile(player, unit):
			AP.add("dmg_dealt", evt.damage)
			AP.high_water("max_hit", evt.damage)

	@guarded("on_cast")
	def on_cast(self, evt):
		if not AP.active or not evt.pay_costs or evt.caster is not self.game.p1: return
		AP.add("casts")
		for tag in evt.spell.tags: AP.add("casts_" + tag.name)

	@guarded("on_pickup")
	def on_pickup(self, evt):
		if not AP.active: return
		if isinstance(evt.item, MemoryOrb): AP.add("orbs")
		elif isinstance(evt.item, ComponentPickup): AP.add("components")

	@guarded("on_unit_added")
	def on_unit_added(self, evt):
		if not AP.active: return
		unit = evt.unit
		if unit.team == TEAM_PLAYER and not unit.is_player_controlled: AP.add("summons")

	@guarded("on_level_complete")
	def on_level_complete(self, evt):
		if not AP.active: return
		game = self.game
		level = game.cur_level
		AP.add("realms")
		AP.check(AP.slot_data["realm_loc"].get(str(game.level_num)))
		if not getattr(level, "_ap_hit", False): AP.add("flawless")
		if level.turn_no <= 10: AP.add("swift")
		goal = AP.slot_data.get("goal_realm", 21)
		if goal < AP.slot_data.get("last_level", 21) and game.level_num == goal: AP.goal_run_finished(game)
		AP.evaluate_milestones()
		AP.write_save()


@guarded("register_handlers")
def register_handlers(game):
	level = getattr(game, "cur_level", None)
	manager = getattr(level, "event_manager", None)
	if manager is None or getattr(manager, "_ap_registered", False): return
	manager._ap_registered = True
	handlers = LevelHandlers(game)
	manager.register_global_trigger(EventOnDeath, handlers.on_death)
	manager.register_global_trigger(EventOnDamaged, handlers.on_damaged)
	manager.register_global_trigger(EventOnSpellCast, handlers.on_cast)
	manager.register_global_trigger(EventOnItemPickup, handlers.on_pickup)
	manager.register_global_trigger(EventOnUnitAdded, handlers.on_unit_added)
	manager.register_global_trigger(EventOnLevelComplete, handlers.on_level_complete)


def run_is_live(game):
	return bool(game) and not game.gameover and not game.victory and game.p1.is_alive()


@guarded("apply_bonuses")
def apply_bonuses(game):
	"""Permanent bonuses are stamped on the run so a reloaded save never gets them twice."""
	if not AP.active or not run_is_live(game): return
	if not hasattr(game, "_ap_seed"):
		game._ap_seed = AP.seed
		game._ap_bonus = [0, 0]
	if game._ap_seed != AP.seed: return
	player = game.p1
	want_sp = AP.counts[AP.item_id("start_sp")]
	want_hp = AP.counts[AP.item_id("start_hp")]
	if want_sp > game._ap_bonus[0]:
		player.xp += want_sp - game._ap_bonus[0]
		game._ap_bonus[0] = want_sp
	if want_hp > game._ap_bonus[1]:
		gain = 10 * (want_hp - game._ap_bonus[1])
		player.max_hp += gain
		player.cur_hp += gain
		game._ap_bonus[1] = want_hp


def roll_ambush(game):
	import Monsters
	from CommonContent import get_spawn_min_max
	low, high = get_spawn_min_max(game.level_num)
	options = [entry[0] for entry in Monsters.spawn_options if low <= entry[1] <= high]
	if not options: options = [entry[0] for entry in Monsters.spawn_options if entry[1] <= high]
	level = game.cur_level
	for _ in range(3):
		unit = random.choice(options)()
		level.summon(game.p1, unit, radius=7, team=TEAM_ENEMY, sort_dist=False)


@guarded("apply_pending")
def apply_pending(game, view):
	"""Land one queued one-off item (or a DeathLink) in the current run, when the game is waiting for input."""
	if not run_is_live(game) or game.deploying: return
	if view.state != MAIN.STATE_LEVEL or not game.cur_level.is_awaiting_input: return
	player = game.p1
	level = game.cur_level

	if AP.pending_death is not None:
		data, AP.pending_death = AP.pending_death, None
		AP.death_from_link = True
		cause = data.get("cause") or "%s died" % data.get("source", "Someone")
		AP.notify("DeathLink: %s" % cause, COLOR_BAD, 12.0)
		level.log("[Wizard:wizard] was claimed by DeathLink.")
		player.cur_hp = 0
		game.check_triggers()
		return

	if not AP.pending or AP.frame % 8: return
	ids = AP.slot_data.get("items") or {}
	in_combat = level.has_enemy_units()
	for index, item in enumerate(AP.pending):
		if item == ids.get("orb"):
			player.xp += 1
			AP.notify("Memory Orb: +1 SP", COLOR_GOOD)
		elif item == ids.get("heal"):
			if player.cur_hp >= player.max_hp: continue  # keep the draught until it is worth drinking
			player.cur_hp = player.max_hp
			AP.notify("Healing Draught: fully healed", COLOR_GOOD)
		elif item == ids.get("component"):
			import Components
			component = Components.roll_random_component()()
			player.add_component(component)
			try: component.on_pickup(player, level)
			except Exception: log_exception("component.on_pickup")
			AP.notify("Component Cache: %s" % component.name, COLOR_GOOD)
		else:
			if not in_combat: continue  # traps wait for a fight
			if item == ids.get("trap_stun"):
				player.apply_buff(Stun(), 2)
				AP.notify("Stun Trap!", COLOR_BAD)
			elif item == ids.get("trap_blind"):
				player.apply_buff(BlindBuff(), 5)
				AP.notify("Blind Trap!", COLOR_BAD)
			elif item == ids.get("trap_silence"):
				player.apply_buff(Silence(), 3)
				AP.notify("Silence Trap!", COLOR_BAD)
			elif item == ids.get("trap_ambush"):
				roll_ambush(game)
				AP.notify("Ambush Trap!", COLOR_BAD)
		del AP.pending[index]
		AP.dirty_save = True
		break


@guarded("track_frame")
def track_frame(game, view):
	level = game.cur_level
	if AP.turn_level is not level:
		AP.turn_level = level
		AP.turn_last = level.turn_no
	elif level.turn_no > AP.turn_last:
		AP.add("turns", level.turn_no - AP.turn_last)
		AP.turn_last = level.turn_no

	if AP.frame % 15 == 0:
		player = game.p1
		AP.high_water("max_spells", len(player.spells))
		AP.high_water("max_equipment", len(player.equipment))
		AP.high_water("max_hp", player.max_hp)
		AP.high_water("max_sp", player.xp)
		apply_bonuses(game)

	apply_pending(game, view)
	if AP.dirty_counters: AP.evaluate_milestones()


def refresh_shop():
	view = AP.view
	if view is None: return
	try: view.invalidate_shop_options()
	except Exception: pass


# ---------------------------------------------------------------- game hooks

_original = {}


def wrap(cls, name, make):
	original = getattr(cls, name)
	_original[(cls.__name__, name)] = original
	setattr(cls, name, make(original))


def install_game_hooks():

	def can_buy_upgrade(original):
		def patched(self, upgrade):
			try:
				if AP.is_locked(upgrade): return False
			except Exception: log_exception("can_buy_upgrade")
			return original(self, upgrade)
		return patched
	wrap(Game, "can_buy_upgrade", can_buy_upgrade)

	def can_craft_equipment(original):
		def patched(self, equipment, *args, **kwargs):
			try:
				if AP.is_locked(equipment): return False
			except Exception: log_exception("can_craft_equipment")
			return original(self, equipment, *args, **kwargs)
		return patched
	wrap(Game, "can_craft_equipment", can_craft_equipment)

	def subscribe_mutators(original):
		def patched(self, *args, **kwargs):
			result = original(self, *args, **kwargs)
			register_handlers(self)
			return result
		return patched
	wrap(Game, "subscribe_mutators", subscribe_mutators)

	def init(original):
		def patched(self, *args, **kwargs):
			original(self, *args, **kwargs)
			try:
				if AP.active:
					self._ap_seed = AP.seed
					self._ap_bonus = [0, 0]
					apply_bonuses(self)
					AP.add("runs")
					AP.death_from_link = False
					if getattr(self, "logdir", None): self.save_game()
			except Exception: log_exception("Game.__init__")
		return patched
	wrap(Game, "__init__", init)

	def buy_upgrade(original):
		def patched(self, upgrade, *args, **kwargs):
			result = original(self, upgrade, *args, **kwargs)
			try:
				if AP.active and isinstance(upgrade, Upgrade) and getattr(upgrade, "prereq", None) is not None:
					AP.add("upgrades")
			except Exception: log_exception("buy_upgrade")
			return result
		return patched
	wrap(Game, "buy_upgrade", buy_upgrade)

	def record_equipment_crafted(original):
		def patched(self, equipment, *args, **kwargs):
			result = original(self, equipment, *args, **kwargs)
			try:
				if AP.active:
					AP.add("crafts")
					AP.check(AP.slot_data["craft_loc"].get(equipment.name))
			except Exception: log_exception("record_equipment_crafted")
			return result
		return patched
	wrap(Game, "record_equipment_crafted", record_equipment_crafted)

	def try_shop(original):
		def patched(self, item, *args, **kwargs):
			in_shrine = item is not None and bool(self.cur_level.cur_shop)
			result = original(self, item, *args, **kwargs)
			try:
				if AP.active and in_shrine and result: AP.add("shrines")
			except Exception: log_exception("try_shop")
			return result
		return patched
	wrap(Game, "try_shop", try_shop)

	def finalize_save(original):
		def patched(self, victory, *args, **kwargs):
			result = original(self, victory, *args, **kwargs)
			try:
				if AP.active and not getattr(self, "_ap_finalized", False):
					self._ap_finalized = True
					if victory:
						AP.add("wins")
						if AP.slot_data.get("goal_realm", 21) >= AP.slot_data.get("last_level", 21): AP.goal_run_finished(self)
					else:
						AP.add("deaths")
						if AP.death_link_enabled() and not AP.death_from_link and AP.client and AP.client.connected:
							AP.last_death_sent = time.time()
							AP.client.send({"cmd": "Bounce", "tags": ["DeathLink"], "data": {
								"time": time.time(),
								"source": AP.slot_name,
								"cause": "%s was slain in realm %d." % (AP.slot_name, self.level_num),
							}})
						AP.death_from_link = False
					AP.evaluate_milestones()
					AP.write_save()
			except Exception: log_exception("finalize_save")
			return result
		return patched
	wrap(Game, "finalize_save", finalize_save)

	def enter_portal(original):
		def patched(self, *args, **kwargs):
			try:
				if AP.active:
					needed = AP.keys_needed(self.level_num + 1)
					have = AP.counts[AP.item_id("rift_key")]
					if have < needed:
						self.cur_level.cur_portal = None
						if time.time() - AP.last_gate_notice > 3:
							AP.last_gate_notice = time.time()
							AP.notify("The rift is sealed. Realm %d needs %d Rift Key%s (you have %d)." % (
								self.level_num + 1, needed, "" if needed == 1 else "s", have), COLOR_BAD)
						return None
			except Exception: log_exception("enter_portal")
			return original(self, *args, **kwargs)
		return patched
	wrap(Game, "enter_portal", enter_portal)

	def add_spell(original):
		def patched(self, spell, *args, **kwargs):
			result = original(self, spell, *args, **kwargs)
			try:
				if AP.active and self.is_player_controlled and spell in self.spells:
					AP.check(AP.slot_data["learn_loc"].get(spell.name))
			except Exception: log_exception("add_spell")
			return result
		return patched
	wrap(Unit, "add_spell", add_spell)


# ------------------------------------------------------------------ interface

MAIN = sys.modules.get("__main__")

INPUT_EVENTS = (pygame.KEYDOWN, pygame.KEYUP, pygame.TEXTINPUT, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEWHEEL)
PANEL_FIELDS = (("host", "Server"), ("slot", "Slot name"), ("password", "Password"))


def hotkey_code():
	try:
		return pygame.key.key_code(str(AP.config.get("hotkey") or "f8").lower())
	except Exception:
		return pygame.K_F8


def render(view, text, color):
	key = (text, color)
	surface = AP.text_cache.get(key)
	if surface is None:
		if len(AP.text_cache) > 300: AP.text_cache.clear()
		surface = view.font.render(text, True, color)
		AP.text_cache[key] = surface
	return surface


def draw_text(view, text, x, y, color=(255, 255, 255), backing=False):
	surface = render(view, text, color)
	if backing:
		rect = pygame.Rect(x - 6, y - 2, surface.get_width() + 12, surface.get_height() + 4)
		shade = pygame.Surface(rect.size, pygame.SRCALPHA)
		shade.fill((0, 0, 0, 190))
		view.screen.blit(shade, rect.topleft)
	view.screen.blit(surface, (x, y))
	return surface.get_height()


def open_panel(view):
	AP.panel_open = True
	AP.panel_field = 0 if not AP.config.get("slot") else AP.panel_field
	try: pygame.key.start_text_input()
	except Exception: pass


def close_panel(view):
	AP.panel_open = False
	AP.save_config()
	try:
		if not getattr(view, "search_focused", False): pygame.key.stop_text_input()
	except Exception: pass


def paste_text():
	try:
		if not pygame.scrap.get_init(): pygame.scrap.init()
		raw = pygame.scrap.get(pygame.SCRAP_TEXT)
		if not raw: return ""
		text = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else str(raw)
		return "".join(c for c in text if c.isprintable()).strip()
	except Exception:
		return ""


@guarded("handle_input")
def handle_input(view):
	events = view.events
	if not events: return
	hotkey = hotkey_code()
	rebinding = view.state == getattr(MAIN, "STATE_REBIND", -1)

	if not AP.panel_open:
		for evt in events:
			if evt.type == pygame.KEYDOWN and evt.key == hotkey and not rebinding:
				open_panel(view)
				view.events = [e for e in events if e.type not in INPUT_EVENTS]
				return
		return

	field = PANEL_FIELDS[AP.panel_field][0]
	for evt in events:
		if evt.type == pygame.TEXTINPUT:
			AP.config[field] = (AP.config.get(field) or "") + evt.text
		elif evt.type == pygame.KEYDOWN:
			key = evt.key
			mods = pygame.key.get_mods()
			if key in (pygame.K_ESCAPE, hotkey):
				close_panel(view)
				break
			elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
				close_panel(view)
				AP.connect()
				break
			elif key in (pygame.K_TAB, pygame.K_DOWN):
				AP.panel_field = (AP.panel_field + 1) % len(PANEL_FIELDS)
			elif key == pygame.K_UP:
				AP.panel_field = (AP.panel_field - 1) % len(PANEL_FIELDS)
			elif key == pygame.K_BACKSPACE:
				AP.config[field] = (AP.config.get(field) or "")[:-1]
			elif key == pygame.K_v and mods & (pygame.KMOD_CTRL | pygame.KMOD_META):
				AP.config[field] = (AP.config.get(field) or "") + paste_text()
			elif key == pygame.K_F9:
				AP.disconnect()
			elif key == pygame.K_F10:
				AP.config["show_locked"] = not AP.config.get("show_locked")
				refresh_shop()
			elif key == pygame.K_F11:
				AP.config["death_link"] = not AP.death_link_enabled()
				if AP.client and AP.client.connected:
					tags = ["DeathLink"] if AP.death_link_enabled() else []
					AP.client.tags = tags
					AP.client.send({"cmd": "ConnectUpdate", "items_handling": 0b111, "tags": tags})
			field = PANEL_FIELDS[AP.panel_field][0]
	# The panel is modal: the game must not see any of this input.
	view.events = [e for e in view.events if e.type not in INPUT_EVENTS]


def unlock_progress():
	"""(have, total) for spells, upgrades and blueprints, counted in unlock items."""
	rows = []
	for label, key in (("Spells", "spell_unlock"), ("Upgrades", "upgrade_unlock"), ("Blueprints", "equip_unlock")):
		items = set((AP.slot_data.get(key) or {}).values())
		if items: rows.append((label, sum(1 for i in items if AP.counts[i]), len(items)))
	return rows


def draw_panel(view):
	screen = view.screen
	width, height = screen.get_size()
	line = view.linesize
	panel = pygame.Rect(0, 0, min(1000, width - 80), line * 16 + 40)
	panel.center = (width // 2, height // 2)
	pygame.draw.rect(screen, (8, 8, 16), panel)
	pygame.draw.rect(screen, (140, 120, 200), panel, 2)

	x = panel.x + 24
	y = panel.y + 18
	draw_text(view, "Archipelago", x, y, COLOR_ITEM)
	y += line * 2
	blink = (AP.frame // 15) % 2 == 0
	for index, (key, label) in enumerate(PANEL_FIELDS):
		value = AP.config.get(key) or ""
		if key == "password": value = "*" * len(value)
		selected = index == AP.panel_field
		if selected and blink: value += "_"
		draw_text(view, "%s:" % label, x, y, (255, 255, 255) if selected else COLOR_DIM)
		draw_text(view, value, x + 200, y, COLOR_GOOD if selected else (220, 220, 220))
		y += line
	y += line
	connected = bool(AP.client and AP.client.connected)
	draw_text(view, AP.status_text(), x, y, COLOR_GOOD if connected else COLOR_BAD)
	y += line
	if AP.active:
		total = AP.total_locations or len(AP.checked)
		draw_text(view, "Checks: %d / %d     Items received: %d%s" % (
			len(AP.checked), total, len(AP.received), "     GOAL COMPLETE" if AP.goal_done else ""), x, y)
		y += line
		draw_text(view, "     ".join("%s %d/%d" % row for row in unlock_progress()), x, y)
		y += line
		keys = len(AP.slot_data.get("key_gates") or [])
		extras = ["Goal: realm %d" % AP.slot_data.get("goal_realm", 21)]
		if keys: extras.append("Rift Keys %d/%d" % (AP.counts[AP.item_id("rift_key")], keys))
		extras.append("Kills %d" % AP.counters["kills"])
		extras.append("Realms cleared %d" % AP.counters["realms"])
		draw_text(view, "     ".join(extras), x, y, COLOR_DIM)
		y += line
		required = AP.required_modes()
		if required:
			left = AP.modes_remaining()
			text = "Modes beaten %d/%d" % (len(required) - len(left), len(required))
			if left: text += "   To beat: " + ", ".join(left)
			if len(text) > 70: text = text[:67] + "..."
			draw_text(view, text, x, y, COLOR_GOOD if not left else (255, 255, 255))
		y += line
	else:
		y += line * 4
	y += line
	draw_text(view, "Enter: connect     Tab: next field     Ctrl+V: paste     Esc: close", x, y, COLOR_DIM)
	y += line
	draw_text(view, "F9: disconnect     F10: locked entries %s     F11: DeathLink %s" % (
		"greyed out" if AP.config.get("show_locked") else "hidden", "on" if AP.death_link_enabled() else "off"), x, y, COLOR_DIM)


@guarded("draw_overlay")
def draw_overlay(view):
	if getattr(view, "window_minimized", False): return
	screen = view.screen
	width, height = screen.get_size()
	line = view.linesize
	now = time.time()

	if AP.notifications:
		AP.notifications = [n for n in AP.notifications if n[2] > now]
		shown = AP.notifications[-6:]
		x = getattr(view, "h_margin", 0) + 14
		y = 14
		# Menus keep their headings and filters along the top, so stack upwards from the bottom there.
		if view.state in (MAIN.STATE_SHOP, MAIN.STATE_CHAR_SHEET): y = height - line * 3 - len(shown) * (line + 4)
		for text, color, _expiry in shown:
			if len(text) > 110: text = text[:107] + "..."
			draw_text(view, text, x, y, color, backing=True)
			y += line + 4

	state = view.state
	if state == MAIN.STATE_TITLE and not AP.panel_open:
		connected = bool(AP.client and AP.client.connected)
		text = "Archipelago: %s   [%s]" % (AP.status_text(), str(AP.config.get("hotkey") or "f8").upper())
		draw_text(view, text, 14, height - line - 10, COLOR_GOOD if connected else COLOR_DIM, backing=True)
	elif AP.active and state == MAIN.STATE_SHOP and not AP.panel_open:
		target = getattr(view, "examine_target", None)
		if target is not None and AP.is_locked(target) and not (view.game and view.game.has_upgrade(target)):
			text = "Locked: find it in the multiworld"
			surface = render(view, text, COLOR_BAD)
			draw_text(view, text, (width - surface.get_width()) // 2, height - line * 2, COLOR_BAD, backing=True)

	if AP.panel_open: draw_panel(view)


def upgrade_progress(spell):
	"""(unlocked, total) over the spell's upgrades that are multiworld items; None when none are."""
	table = AP.slot_data.get("upgrade_unlock") or {}
	items = [table.get("%s|%s" % (spell.name, u.name)) for u in getattr(spell, "spell_upgrades", None) or []]
	items = [i for i in items if i is not None]
	if not items: return None
	return sum(1 for i in items if AP.counts[i]), len(items)


def draw_upgrade_marker(view, spell, string, surface, x, y, kwargs):
	"""Spell lists show 'unlocked/total' upgrades beside each spell, gold once every upgrade is unlocked."""
	if surface is not getattr(view, "middle_menu_display", None) or string is not spell.name: return
	in_shop = view.state == MAIN.STATE_SHOP
	if in_shop and view.shop_type != MAIN.SHOP_TYPE_SPELLS: return
	if not in_shop and view.state != MAIN.STATE_CHAR_SHEET: return
	progress = upgrade_progress(spell)
	if progress is None: return
	have, total = progress
	color = COLOR_ITEM if have == total else (200, 200, 200) if have else (105, 105, 105)
	font = kwargs.get("font") or view.font
	linesize = kwargs.get("linesize_override")
	if linesize is None: linesize = view.linesize
	text = "%d/%d" % (have, total)
	key = (id(font), text, color)
	mark = AP.text_cache.get(key)
	if mark is None:
		if len(AP.text_cache) > 300: AP.text_cache.clear()
		mark = font.render(text, True, color)
		AP.text_cache[key] = mark
	name_end = x + font.size(MAIN.resolve_text(string))[0]
	if in_shop:
		# A tidy column just left of the SP cost. The few names long enough to reach it lose their tail.
		mark_x = MAIN.SPRITE_SIZE * 7 - mark.get_width() - 14
		if name_end + 4 > mark_x:
			surface.fill((0, 0, 0), pygame.Rect(mark_x - 8, y, mark.get_width() + 8, linesize))
	else:
		mark_x = name_end + 14
	surface.blit(mark, (mark_x, y + view.get_text_blit_y_offset(font, linesize)))


def install_view_hooks():
	view_class = getattr(MAIN, "PyGameView", None)
	if view_class is None:
		log("PyGameView not found, interface hooks skipped")
		return

	def draw_screen(original):
		def patched(self, *args, **kwargs):
			try:
				AP.view = self
				AP.frame += 1
				pump_network()
				if AP.active and self.game: track_frame(self.game, self)
				if AP.dirty_save and time.time() - AP.last_save_time > 5: AP.write_save()
				handle_input(self)
				draw_overlay(self)
			except Exception: log_exception("frame")
			return original(self, *args, **kwargs)
		return patched
	wrap(view_class, "draw_screen", draw_screen)

	def draw_string(original):
		def patched(self, string, surface, x, y, *args, **kwargs):
			result = original(self, string, surface, x, y, *args, **kwargs)
			content = kwargs.get("mouse_content")
			if content is not None and AP.active and isinstance(content, Spell):
				try: draw_upgrade_marker(self, content, string, surface, x, y, kwargs)
				except Exception: log_exception("draw_upgrade_marker")
			return result
		return patched
	wrap(view_class, "draw_string", draw_string)

	def hide(view, option):
		if not AP.active or AP.config.get("show_locked") or not view.game: return False
		if isinstance(option, Spell):
			return AP.spell_locked(option) and not any(s.name == option.name for s in view.game.p1.spells)
		if isinstance(option, Equipment):
			return AP.equipment_locked(option) and not view.game.p1.has_equipment(option)
		return False

	def is_valid_shop_option(original):
		def patched(self, opt, *args, **kwargs):
			try:
				if hide(self, opt): return False
			except Exception: log_exception("is_valid_shop_option")
			return original(self, opt, *args, **kwargs)
		return patched
	wrap(view_class, "is_valid_shop_option", is_valid_shop_option)

	def has_dynamic_shop_filters(original):
		def patched(self, *args, **kwargs):
			if AP.active and not AP.config.get("show_locked"): return True
			return original(self, *args, **kwargs)
		return patched
	wrap(view_class, "has_dynamic_shop_filters", has_dynamic_shop_filters)

	def get_shop_options_cache_key(original):
		def patched(self, *args, **kwargs):
			key = original(self, *args, **kwargs)
			if AP.active: return key + (len(AP.received), bool(AP.config.get("show_locked")))
			return key
		return patched
	wrap(view_class, "get_shop_options_cache_key", get_shop_options_cache_key)


# ---------------------------------------------------------------------- start

def start():
	try:
		if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > 512 * 1024: os.remove(LOG_PATH)
	except Exception:
		pass
	log("---- Archipelago mod loading ----")
	log("data folder %s" % DATA_DIR)
	if MIGRATED: log("copied from the mod folder: %s" % ", ".join(MIGRATED))
	AP.load_config()

	last = AP.config.get("last_save")
	if last:
		path = os.path.join(SAVE_DIR, os.path.basename(last))
		if os.path.exists(path):
			try:
				AP.load_save(path)
				log("resumed %s" % path)
			except Exception:
				log_exception("load_save")
				AP.reset_slot()

	install_game_hooks()
	install_view_hooks()

	if AP.config.get("auto_connect") and AP.config.get("host") and AP.config.get("slot"):
		AP.connect()
	log("loaded (active=%s)" % AP.active)


start()
