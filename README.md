# The Wayward Realms Voice Acting

Voice acting for the dialogue in The Wayward Realms playtest. It reads the conversations out loud.

## How to install

You need **Windows 10 or 11** and **The Wayward Realms Playtest** on Steam.

1. **Download** [Wayward-Voice-Reader.zip](https://github.com/heliburger/The-Wayward-Realms-Voice-Acting/raw/download/Wayward-Voice-Reader.zip).
2. **Open the game's main folder.** In Steam, right-click the game, then **Manage**, then **Browse local files**. Close the game if it is open.
3. **Open the zip** and copy everything inside it into that folder.

That is all. **Start the game.** The voice reader opens by itself.

**The first time only,** it downloads the voices. A small window shows how far it is.
- After 0.5 GB it starts reading, with simple voices.
- After another 2.3 GB it changes to the best voices.
- If you close the game, it carries on next time.

You need about 4 GB of free space.

## New versions

When there is a new version, the reader tells you and shows a button. The button opens this page. Close the game, download the zip again, and copy it over the old one. Your saved voices stay.

To turn this check off, make an empty text file called `do not check for updates.txt` in `Voice Reader\data`.

## What it does

- Each race has its own voices. Each person keeps the same voice every time you meet them.
- The voices can sound happy, sad, tearful, angry or afraid.
- It runs on your own PC. Your game text is never sent to the internet. It only goes online to download the voices, and to look for a new version when it opens.
- It only reads from the game. It does not change your game or your saves.

This is a fan-made add-on. It is not made or approved by OnceLost Games. No game files are included.

**Slower PC?** The reader times itself when it starts. If your PC is too slow for the best voices, it keeps the simpler voices, which have less feeling. To skip the big download, delete the `acting` folder inside `Voice Reader`.

## Keys

| Keys | What they do |
|---|---|
| Ctrl + F7 | Read my answers |
| Ctrl + F8 | Pause or start |
| Ctrl + F9 | Say it again |
| Ctrl + F10 | Stop talking |

## Turn it off or remove it

To open it yourself, use `Start Voice Reader.bat` in the `Voice Reader` folder.

- **Stop it opening by itself:** in `Voice Reader\data`, make an empty text file called `do not open with the game.txt`.
- **Remove it:** close the game. Delete the `Voice Reader` folder, and delete `WaywardVoice.dll` from `BepInEx\plugins`.
- **Remove BepInEx too:** if you have no other add-ons, also delete the `BepInEx` folder, `winhttp.dll`, `doorstop_config.ini` and `.doorstop_version`.

## What has been tested

- It works in the real game on **one PC**: Windows with a fast AMD graphics card (16 GB).
- The easy install was tested on a pretend Windows PC, not yet on a real one.
- Not tested: NVIDIA or Intel cards, or slower PCs.
- The game is still being made. A game update can stop the reader until it is changed to match.
- Windows may warn you about files from the internet. They are not signed by a company.
- If it does not work, look in `BepInEx\LogOutput.log` and `Voice Reader\data\log.txt`. The second file can hold lines from your game, so check it before you share it.

## For programmers

- `addon/` is the C# add-on. It sends each line to the reader over UDP on 127.0.0.1:47823. Build it with `dotnet build -c Release -p:GameFolder="path to the game"`. You need your own copy of the game.
- `game-folder/Voice Reader/wayward/` is the Python reader.
- `engine/` explains how the voice engine was built.
- `tools/make_release.py` makes the download. It adds Python and BepInEx, each from its own home.
- For a new version: change `VERSION` in `wayward/updates.py`, make the download, and put it on the `download` branch with the same number in `version.txt`.
- Tests: install `tools/requirements.txt` and `pytest`, set `PYTHONPATH` to `game-folder/Voice Reader`, then run `pytest tests`.

## Licence

The code here is under the [MIT licence](LICENSE). Other people's work keeps its own licence: see [THIRD-PARTY.md](THIRD-PARTY.md).
