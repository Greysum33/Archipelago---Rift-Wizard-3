# Rift Wizard 3 Archipelago Setup Guide

## Required Software

- [Rift Wizard 3](https://store.steampowered.com/app/4366330/Rift_Wizard_3/) on Steam
- The `Archipelago` mod folder for Rift Wizard 3
- `rift_wizard_3.apworld`

## Installing

1. Double click `rift_wizard_3.apworld` (or copy it into Archipelago's `custom_worlds` folder).
2. Copy the `Archipelago` mod folder into `Rift Wizard 3/mods/`, so that
   `Rift Wizard 3/mods/Archipelago/Archipelago.py` exists.
3. Start the game, open **Mods**, enable **Archipelago**, and restart the game when asked.

## Joining a MultiWorld Game

1. Start Rift Wizard 3. Press **F8** to open the Archipelago panel.
2. Type the server address (for example `archipelago.gg:38281`), your slot name and the password if there is one.
   Tab switches field, Enter connects, Escape closes the panel.
3. Start a new run. The connection is remembered and re-established automatically next time.

Messages about items sent and received appear in the top left corner. The panel (F8) shows your progress.

## Notes

- Progress is stored in `mod_data/Archipelago/saves/` (in the game folder) per multiworld seed and slot. You can keep playing if the
  connection drops; checks are sent when it comes back.
- Runs started before connecting are not randomized. Start a new run after connecting for the first time.
