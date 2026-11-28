from dataclasses import dataclass

from Options import Choice, DeathLink, DefaultOnToggle, OptionGroup, OptionSet, PerGameCommonOptions, Range, Toggle

from .data import GAME_MODES, MODE_NORMAL


class GoalRealm(Range):
	"""Which realm you have to clear to finish your game.
	21 is the full game (defeat the final boss). Lower numbers make for a shorter game:
	deeper realms, and the monsters and milestones that only show up there, are removed."""
	display_name = "Goal Realm"
	range_start = 5
	range_end = 21
	default = 21


class RequiredModes(OptionSet):
	"""Which game modes you have to clear the goal realm in before your game counts as finished.
	Tick as many as you like; you need a win in every one of them. Unlocks and checks are shared between modes.
	"Normal" is the regular game. The others are the game's trials (New Game -> Trials):
	Limited Spellbook, Improviser, Pyromancer, Electromancer, Cryomancer, Necromancer, Phytomancer, Manamancer,
	Sanctumancer, Ferromancer, Hemomancer, Oner, Amnesiac, Wild Magic, Blood Rites, Flawless, Artificer, Scavenger,
	Adventuring Party, Chronomancer, Vanguard, Mordred's Vengeance.
	Trials stack their own restrictions on top of your locked spellbook, so they are considerably harder.
	Weekly, mutated and custom runs never count."""
	display_name = "Required Game Modes"
	valid_keys = frozenset(GAME_MODES)
	default = frozenset({MODE_NORMAL})


class SpellSanity(DefaultOnToggle):
	"""Learning each spell for the first time is a check (186 checks)."""
	display_name = "Spell Checks"


class Bestiary(Choice):
	"""Slaying each kind of monster for the first time is a check.
	common: regular monsters only (177 checks)
	common_and_elite: also their elite variants (235 checks)
	all: also rare monsters, idols, wizards and kaiju (363 checks, some need a lot of luck to find)"""
	display_name = "Bestiary Checks"
	option_off = 0
	option_common = 1
	option_common_and_elite = 2
	option_all = 3
	default = 2


class CraftSanity(Toggle):
	"""Crafting each piece of equipment for the first time is a check (365 checks).
	This is a long hunt: you need the blueprint and the right components in the same run."""
	display_name = "Crafting Checks"


class Milestones(Choice):
	"""Cumulative feats are checks: slay X enemies, deal/take X damage, cast X spells of a school,
	clear realms without being hit and so on. Progress carries over between runs.
	reduced: about half of the tiers (roughly 125 checks)
	full: every tier (roughly 240 checks)"""
	display_name = "Milestone Checks"
	option_off = 0
	option_reduced = 1
	option_full = 2
	default = 2


class UpgradeUnlocks(Choice):
	"""How spell upgrades are locked. You always start with no upgrade unlocked unless this is 'unlocked'.
	unlocked: upgrades are not randomized
	per_spell: one item per spell unlocks all of that spell's upgrades (186 items)
	individual: every single upgrade is its own item (747 items, wants a lot of checks enabled)"""
	display_name = "Spell Upgrade Unlocks"
	option_unlocked = 0
	option_per_spell = 1
	option_individual = 2
	default = 1


class BlueprintUnlocks(Choice):
	"""How equipment crafting recipes are locked.
	unlocked: equipment is not randomized
	by_school: one item per magic school unlocks every recipe whose first tag is that school (20 items)
	individual: every piece of equipment needs its own blueprint (365 items)"""
	display_name = "Equipment Blueprint Unlocks"
	option_unlocked = 0
	option_by_school = 1
	option_individual = 2
	default = 2


class StartingBlueprints(Range):
	"""How many random blueprints you start with when blueprints are individual.
	(With by_school you always start with two random schools.)"""
	display_name = "Starting Blueprints"
	range_start = 5
	range_end = 100
	default = 20


class RealmKeys(Range):
	"""Adds this many Progressive Rift Keys. Rifts refuse to open past evenly spaced realms until you
	hold enough keys, giving the game hard progression gates. 0 turns the gates off, leaving only
	the soft logic (deeper realms expect more unlocked spells and upgrades)."""
	display_name = "Rift Keys"
	range_start = 0
	range_end = 5
	default = 0


class LogicDifficulty(Choice):
	"""How many unlocked spells and upgrades the logic expects before it considers a realm beatable.
	relaxed: expects a larger arsenal (easier seeds)
	normal: balanced
	strict: expects very little (for players who can win with scraps)"""
	display_name = "Logic Difficulty"
	option_relaxed = 0
	option_normal = 1
	option_strict = 2
	default = 1


class PermanentBonuses(DefaultOnToggle):
	"""Adds up to ten 'Starting SP +1' and ten 'Starting Max HP +10' items when there is room in the pool.
	They apply to every run from then on."""
	display_name = "Permanent Bonus Items"


class TrapPercentage(Range):
	"""Percentage of filler items replaced by traps (stun, blind, silence, monster ambush)."""
	display_name = "Trap Percentage"
	range_start = 0
	range_end = 100
	default = 10


@dataclass
class RiftWizard3Options(PerGameCommonOptions):
	goal_realm: GoalRealm
	required_modes: RequiredModes
	spell_sanity: SpellSanity
	bestiary: Bestiary
	craft_sanity: CraftSanity
	milestones: Milestones
	upgrade_unlocks: UpgradeUnlocks
	blueprint_unlocks: BlueprintUnlocks
	starting_blueprints: StartingBlueprints
	realm_keys: RealmKeys
	logic_difficulty: LogicDifficulty
	permanent_bonuses: PermanentBonuses
	trap_percentage: TrapPercentage
	death_link: DeathLink


option_groups = [
	OptionGroup("Goal", [GoalRealm, RequiredModes, RealmKeys, LogicDifficulty]),
	OptionGroup("Checks", [SpellSanity, Bestiary, CraftSanity, Milestones]),
	OptionGroup("Items", [UpgradeUnlocks, BlueprintUnlocks, StartingBlueprints, PermanentBonuses, TrapPercentage]),
]
