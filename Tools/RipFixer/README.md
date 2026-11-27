# Rip Fixer

Repairs an AssetRipper / R.E.P.O. Project Patcher export (`Assets/REPO`):

- WAV files with zeroed headers (silent footsteps, UI and door sounds)
- Garbled `NavMeshModifier` agent masks (empty runtime navmesh)
- Placeholder TextMeshPro shaders (dark or wrong text)
- Re-links your own assets to the vanilla assets after a re-rip (GUID remap)

## Install

1. Copy this folder (`RipFixer`, containing `rip_fixer.py` and `RipFixer.bat`) anywhere inside your Unity project.
   `Tools/RipFixer` or the project root both work. The project root is found automatically by walking up
   from the script until a folder holds both `Assets` and `ProjectSettings`.
2. Install Python 3.8+ (https://www.python.org/downloads/, tick "Add python.exe to PATH"). Nothing else is needed.

Do not copy the `snapshots` folder from someone else. Snapshots are specific to the rip they were taken from.

## Use

Double-click `RipFixer.bat` and pick from the menu. Every preview is a dry run. Close Unity before applying.

After each rip:

1. In Unity: Window > TextMeshPro > Import TMP Essential Resources (once per fresh project).
2. `RipFixer.bat` > 1 (preview), then 2 (apply).

Across a game update, to keep your mod assets linked:

1. Before re-ripping: option 3 (snapshot).
2. Re-rip the game, import TMP, option 2 (apply fixes).
3. Option 4 (preview remap), then option 5 (apply remap).

Command line equivalent: `python rip_fixer.py --help`.
