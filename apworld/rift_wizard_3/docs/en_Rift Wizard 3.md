# Rift Wizard 3

## Where is the options page?

The [player options page for this game](../player-options) contains all the options you need to configure
and export a config file.

## What does randomization do to this game?

Rift Wizard 3 has no meta progression of its own: every run starts with the whole spellbook on offer.
In Archipelago the spellbook is taken apart and scattered across the multiworld.

- You start every run with only the eleven tier 1 spells in the spellbook.
- Every other spell is an item. Once received it can be learned (for its usual SP cost) in this and every later run.
- Spell upgrades are locked too, either one item per spell or one item per upgrade.
- Equipment blueprints are items. Without the blueprint an item cannot be crafted, whatever components you hold.
  You start with a handful of random blueprints.

Everything you receive is permanent. Dying only costs you the run.

## What is a check?

- Clearing each realm for the first time.
- Learning each spell for the first time.
- Slaying each kind of monster for the first time.
- (optional) Crafting each piece of equipment for the first time.
- Milestones that add up across all your runs: enemies slain, damage dealt and taken, spells cast per school,
  kills per damage type, components and memory orbs collected, shrines used, minions summoned,
  realms cleared without being hit, and more.

## What other items are there?

- Starting SP +1 and Starting Max HP +10: permanent bonuses for every run.
- Memory Orb, Component Cache, Healing Draught: one-off gifts for your current (or next) run.
- Traps: stun, blind, silence, and a monster ambush.
- Progressive Rift Key (optional): rifts past certain realms stay shut until you hold enough keys.

## What is the goal?

Clear the goal realm. By default that is realm 21: defeat the final boss.

The `required_modes` option can demand that win in several game modes: the normal game and any of the
game's trials (Oner, Flawless, Pyromancer and so on). You then need one win in each listed mode. Unlocks and
checks are shared between modes, and the F8 panel shows which modes are still to beat.

## What happens when I die?

You start a new run, keeping every unlock and all milestone progress. With DeathLink on, your death is shared.
