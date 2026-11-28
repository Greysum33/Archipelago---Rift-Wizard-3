# Rift Wizard 3 — Archipelago

This project connects [Rift Wizard 3](https://store.steampowered.com/app/4366330/Rift_Wizard_3/) to
[Archipelago](https://archipelago.gg), a multi-game randomizer.

In an Archipelago game (a "multiworld"), the items of all players are mixed. You find items for other
players in your game. Other players find your items in their games.

**Steam Workshop:** <https://steamcommunity.com/sharedfiles/filedetails/?id=3847645568>

This project is not an official product of the Rift Wizard 3 developer or of the Archipelago team.

## Contents

- [The parts](#the-parts)
- [How the game changes](#how-the-game-changes)
- [Your goal](#your-goal)
- [Checks](#checks)
- [Items](#items)
- [Installation](#installation)
- [Make a multiworld](#make-a-multiworld)
- [Connect and play](#connect-and-play)
- [Keys](#keys)
- [Options](#options)
- [Problems and solutions](#problems-and-solutions)
- [For developers](#for-developers)

## The parts

There are three files in the [`dist`](dist) folder.

| File | Function | Who needs it |
| --- | --- | --- |
| `rift_wizard_3.apworld` | Tells Archipelago about the game: items, checks, rules and options. | The person who makes the multiworld. |
| `RW3-Archipelago-mod.zip` | The mod for the game. It connects the game to the server. | Each Rift Wizard 3 player. |
| `Rift Wizard 3.yaml` | An example settings file for one player. | Each Rift Wizard 3 player. |

## How the game changes

The usual game lets you buy all spells from the start. With this mod, most things are locked.

- Each run starts with only the 11 level 1 spells in the spell list.
- The other 175 spells are items. You must receive a spell before you can learn it.
- Spell upgrades are items. You must receive an upgrade before you can buy it.
- Equipment blueprints are items. You must receive a blueprint before you can craft that equipment.
  You start with a small number of random blueprints.
- You pay the usual SP cost and the usual components. The item only removes the lock.

All items that you receive stay with you. If your wizard dies, you lose the run. You do not lose items,
unlocks or progress.

## Your goal

Clear the goal realm. The default goal realm is realm 21. To clear realm 21, you must defeat the final boss.

Two options change the goal:

- `goal_realm` sets a different realm (5 to 21). A smaller number gives a shorter game.
- `required_modes` sets the game modes that you must win. The default is `Normal` only. You can add the
  trials of the game (for example `Oner` or `Flawless`). Then you must clear the goal realm one time in each
  mode in the list.

Unlocks and checks are the same in all game modes. The F8 panel shows the modes that you must still win.

## Checks

A check is a task. When you complete a check, the server sends an item to a player.

| Check | Quantity (default settings) |
| --- | --- |
| Clear a realm for the first time. | 21 |
| Learn a spell for the first time. | 186 |
| Kill a type of monster for the first time. | 235 |
| Craft a piece of equipment for the first time (optional, off by default). | 365 |
| Milestones. | Approximately 240 |

Milestones count your progress across all runs. Examples:

- Enemies killed, and enemies killed with each damage type.
- Damage dealt and damage taken.
- Spells cast, and spells cast from each school.
- Components and memory orbs collected.
- Shrines used and minions summoned.
- Realms cleared without damage, and realms cleared quickly.

## Items

| Item | Effect |
| --- | --- |
| Spell | Unlocks one spell in the spell list. |
| Spell upgrade | Unlocks the upgrades of one spell, or one upgrade (refer to the options). |
| Blueprint | Unlocks one piece of equipment, or one group of equipment (refer to the options). |
| Progressive Rift Key (optional) | Some rifts stay closed until you have sufficient keys. |
| Starting SP +1 | Each run starts with one more SP. |
| Starting Max HP +10 | Each run starts with 10 more maximum HP. |
| Memory Orb, Component Cache, Healing Draught | A gift for your current run. If no run is in progress, you get it in the next run. |
| Traps | Stun, blind, silence, or a group of monsters that attacks you. |

## Installation

You need:

- Rift Wizard 3 on Steam (Windows).
- [Archipelago](https://github.com/ArchipelagoMW/Archipelago/releases) 0.6.7 or later. Only the person who
  makes the multiworld needs it.

### Install the mod (each player)

From the Steam Workshop: subscribe to the
[mod on the Steam Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3847645568), then do
steps 6 to 9 below.

Manual installation:

1. Download `RW3-Archipelago-mod.zip` from the [`dist`](dist) folder.
2. Open the Rift Wizard 3 folder. In Steam: right-click the game, then **Manage**, then **Browse local files**.
3. Open the `mods` folder.
4. Extract the zip file into the `mods` folder.
5. Make sure that this file exists: `Rift Wizard 3/mods/Archipelago/Archipelago.py`.
6. Start the game.
7. Open **Mods** in the main menu.
8. Enable **Archipelago**.
9. Close the game and start it again.

The mod does not change the files of the game. To remove the mod, disable it in **Mods** or delete the
`mods/Archipelago` folder.

### Install the apworld (the person who makes the multiworld)

1. Download `rift_wizard_3.apworld` from the [`dist`](dist) folder.
2. Double-click the file. Archipelago installs it.
3. If that does not work, copy the file into the `custom_worlds` folder of Archipelago.

## Make a multiworld

1. Download `Rift Wizard 3.yaml` from the [`dist`](dist) folder.
2. Open the file in a text editor.
3. Change `name` to your player name. Each player in the multiworld must have a different name.
4. Change the options if necessary. Refer to [Options](#options).
5. Put the file in the `Players` folder of Archipelago. Put the files of the other players there too.
6. Start **Archipelago Generate**. Archipelago writes a zip file into its `output` folder.
7. Host the zip file. Upload it to <https://archipelago.gg/uploads>, or start **Archipelago Server** on your
   computer.
8. Give the server address and the port to all players.

## Connect and play

1. Start Rift Wizard 3.
2. Press **F8**. The Archipelago panel opens.
3. Type the server address with the port. Example: `archipelago.gg:38281`.
4. Press **Tab**. Type your player name. It must be the same as `name` in your yaml file.
5. Press **Tab**. Type the password, if the server has one.
6. Press **Enter**. The panel shows the connection status.
7. Start a new run.

Important: a run that you started before the first connection is not randomized. Start a new run after you
connect.

The game keeps your connection data. The next time you start the game, it connects automatically.

During play:

- Messages about sent and received items show at the top left of the screen.
- The F8 panel shows your checks, your unlocks and the modes that you must still win.
- The spell list and the character sheet show a number near each spell, for example `2/4`. This is the
  quantity of unlocked upgrades and the total quantity of upgrades. The number is gold when all upgrades of
  that spell are unlocked.
- If the connection stops, you can continue to play. The mod sends your checks when the connection returns.

## Keys

| Key | Function |
| --- | --- |
| F8 | Open or close the Archipelago panel. |
| Tab | Go to the next field in the panel. |
| Enter | Connect to the server. |
| Ctrl+V | Paste text into the field. |
| F9 | Disconnect from the server. |
| F10 | Show locked spells and equipment in grey, or hide them. |
| F11 | Set DeathLink to on or off. |

The F9, F10 and F11 keys operate only while the panel is open.

## Options

Set these options in your yaml file.

| Option | Values | Default | Function |
| --- | --- | --- | --- |
| `goal_realm` | 5 to 21 | 21 | The realm that you must clear to complete your goal. |
| `required_modes` | List of modes | `[Normal]` | The game modes in which you must clear the goal realm. |
| `realm_keys` | 0 to 5 | 0 | The quantity of Progressive Rift Keys. Each key opens a group of deeper realms. |
| `logic_difficulty` | `relaxed`, `normal`, `strict` | `normal` | How many spells and upgrades the rules expect before deeper realms. |
| `spell_sanity` | `true`, `false` | `true` | Each spell that you learn for the first time is a check. |
| `bestiary` | `off`, `common`, `common_and_elite`, `all` | `common_and_elite` | Each type of monster that you kill for the first time is a check. |
| `craft_sanity` | `true`, `false` | `false` | Each piece of equipment that you craft for the first time is a check. |
| `milestones` | `off`, `reduced`, `full` | `full` | The quantity of milestone checks. |
| `upgrade_unlocks` | `unlocked`, `per_spell`, `individual` | `per_spell` | `per_spell`: one item unlocks all upgrades of a spell. `individual`: one item for each upgrade. |
| `blueprint_unlocks` | `unlocked`, `by_school`, `individual` | `individual` | `by_school`: one item unlocks a group of equipment. `individual`: one item for each piece. |
| `starting_blueprints` | 5 to 100 | 20 | The quantity of random blueprints that you have at the start. |
| `permanent_bonuses` | `true`, `false` | `true` | Adds the Starting SP and Starting Max HP items. |
| `trap_percentage` | 0 to 100 | 10 | The percentage of filler items that are traps. |
| `death_link` | `true`, `false` | `false` | When one DeathLink player dies, all DeathLink players die. |

The modes for `required_modes` are: `Normal`, `Limited Spellbook`, `Improviser`, `Pyromancer`,
`Electromancer`, `Cryomancer`, `Necromancer`, `Phytomancer`, `Manamancer`, `Sanctumancer`, `Ferromancer`,
`Hemomancer`, `Oner`, `Amnesiac`, `Wild Magic`, `Blood Rites`, `Flawless`, `Artificer`, `Scavenger`,
`Adventuring Party`, `Chronomancer`, `Vanguard`, `Mordred's Vengeance`.

## Problems and solutions

| Problem | Solution |
| --- | --- |
| **Archipelago** is not in the **Mods** list. | Make sure that `mods/Archipelago/Archipelago.py` exists. Do not put the folder inside a second `Archipelago` folder. |
| The F8 key does nothing. | Enable the mod in **Mods** and start the game again. |
| The connection fails. | Examine the address and the port. Make sure that the player name is the same as in the yaml file, with the same capital letters. |
| All spells are available. | You started the run before you connected. Start a new run. |
| An item or a check has the wrong name. | The game got an update. Refer to [After a game update](#after-a-game-update). |
| You need more data about an error. | Read `mod_data/Archipelago/ap_log.txt` in the game folder. |

The mod keeps its data in the `mod_data/Archipelago` folder, in the game folder (next to `RiftWizard3.exe`):

- `ap_config.json`: the connection data.
- `saves/`: your progress for each multiworld and each player name.
- `ap_log.txt`: the log.

The mod does not keep data in its own folder. Thus a mod update does not delete your progress. Older
versions of the mod kept the data in `mods/Archipelago`. The new version copies that data to
`mod_data/Archipelago` the first time that it starts. It does not delete the old files.

## For developers

### Folders

| Folder | Contents |
| --- | --- |
| `apworld/rift_wizard_3/` | The source of the Archipelago world. `data/gamedata.json` contains the spells, upgrades, equipment and monsters of the game. |
| `mod/Archipelago/` | The source of the mod. `Archipelago.py` connects to the functions of the game. `ap_net.py` is a websocket client and an Archipelago client that uses only the Python standard library. |
| `tools/` | The build scripts. |
| `dist/` | The files for players. |

### Upload to the Steam Workshop

1. Run `py tools/build.py`. The script also writes a clean mod folder to `workshop/Archipelago`.
2. Copy `workshop/Archipelago` into the `mods` folder of the game. Replace the folder that is there. The mod
   folder must contain only the mod files and `preview.png`. Your data is in `mod_data`, so it is safe.
3. Start the game through Steam. Open **Mods**, then **Upload Mod**, then select **Archipelago**.
4. The first upload makes a private item and writes `workshop_item_id.txt` into the mod folder. Copy this file
   to `mod/Archipelago` in this project. Then the next upload updates the same item.
5. On the Workshop page, set the title, the description and the visibility.

### Build

1. Install Python 3.10 or later.
2. Run this command in the project folder:

   ```
   py tools/build.py
   ```

The script writes `rift_wizard_3.apworld` and `RW3-Archipelago-mod.zip` into `dist`.

### After a game update

The item numbers and the check numbers come from the sequence of the data in the game. If an update adds
or removes spells, equipment or monsters, the numbers change.

1. Run `py tools/extract_data.py`. This reads the data from the installed game.
2. Run `py tools/build.py`.
3. Increase the world version in `apworld/rift_wizard_3/archipelago.json`.
4. Give the new files to all players.

A multiworld made with the old files does not work with the new files. Complete the old multiworld first,
or make a new one.

### Test status

These functions were tested with automatic tests in the game: locks, checks, items, traps, DeathLink, rift
keys, required modes, save and load. A full game from realm 1 to the final boss was not tested by a person.
A secure connection (`wss`) to archipelago.gg was not tested.
