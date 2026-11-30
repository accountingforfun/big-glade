![Big Glade](docs/banner.jpg)

# Big Glade: a bigger world for Tiny Glade

Tiny Glade's building area is a fixed 130 × 130 m square. **Big Glade** makes
the whole world bigger, up to 4× wider, while keeping it looking like Tiny Glade:

- a bigger build area (default 390 × 390 m), with terrain, painting, paths, water,
  trees, critters and the background scenery all covering it
- grass and painted flowers stay as dense as normal
- ground detail stays as fine as normal
- a free camera, with no pull back toward the centre and no zoom limit
- optional: higher maximum terrain height (default 2×, 48 m)

## Install

1. Download **BigGlade.exe** from [Releases](../../releases).
2. Close Tiny Glade.
3. Run BigGlade.exe. It finds your Tiny Glade install automatically (use
   **Browse...** if it doesn't).
4. Pick a world size and options, then click **Apply**. It takes about a minute.
5. Start Tiny Glade and **make a new glade**.

You can run it again any time to change the options.

## Uninstall

Run BigGlade.exe and click **Restore original game**. Or, in Steam, right-click
Tiny Glade → Properties → Installed Files → **Verify integrity of game files**.

## Good to know

- **Game updates:** when Tiny Glade updates, Steam replaces the modded files and
  the game is back to normal. Big Glade won't touch an updated game until a new
  version of the mod supports it, so check here for updates.
- **Existing glades:** they still load. With a changed max height, old glades
  made at normal height may load with their terrain distorted (hills taller,
  ground raised). Start fresh glades, or keep max height at 24 m for old saves.
  Back up `Saved Games\Tiny Glade` if you care about your saves.
- **Performance:** grass work grows with the world area. At 3× expect a bit more
  GPU load. Loading takes a bit longer, and the scenery files use about 1 GB of
  extra disk space (more above 3×).
- **Zoomed far out** over a big world, some distant grass may thin out.
- **Windows SmartScreen / antivirus** may warn about an unsigned exe from the
  internet. Run it via the command line from source (below) if you prefer.

## How it works

Nothing is downloaded and no game files are distributed. Big Glade edits your
own installed copy:

- `tiny-glade.exe`: about 200 hardcoded world-size values, the camera limit,
  ground-mesh and plant/grass grid sizes, and terrain height limits. Every edit is
  checked byte by byte against the exact game build it was made for.
- `compiled-shaders/`: world-size constants in the GPU shaders. The grass shaders
  are also changed so the number of grass clumps grows with the world's area
  (about 9× at the default 3× size).
- `assets/`: the background ground, forest and distant scenery are moved out to
  the new edge, and the glade-wide detail meshes are tiled.

The originals are backed up next to the game files (`*.orig`). Every Apply
starts from those, and Restore puts them back and deletes the backups.

## Run from source

Needs Python 3.10+ (standard library only):

```
python BigGlade.pyw                         # the window
python -m bigglade.cli apply --scale 3      # or the command line
python -m bigglade.cli restore
python -m bigglade.cli status
```

Build the exe with `build.bat` (needs `pip install pyinstaller`).

## Supported game version

Tiny Glade build `shipping-3b90074387` (exe SHA-256 in
`bigglade/data/exe_patches.json`). For updating the mod to a new game version,
see [tools/UPDATING.md](tools/UPDATING.md).

Licensed under the [MIT License](LICENSE).

*Not affiliated with or endorsed by Pounce Light. Tiny Glade and its artwork belong to Pounce Light. Use at your own risk.*
