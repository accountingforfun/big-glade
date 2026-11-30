# Updating Big Glade for a new Tiny Glade version

Big Glade refuses to touch any `tiny-glade.exe` whose SHA-256 isn't the one in
`bigglade/data/exe_patches.json`. After a game update, the patch addresses have
to be found again in the new build. The game ships `tiny_glade.pdb`, which
makes this much easier.

## Setup

```
pip install capstone pefile
copy "<Tiny Glade>\tiny-glade.exe" tools\orig.exe            (the *unmodded* exe)
python tools\pdbsyms.py "<Tiny Glade>\tiny_glade.pdb" tools\orig.exe tools\syms.txt
set TGEXE=%CD%\tools\orig.exe
```

`tgdis.py <hex address> <hex length>` then disassembles with symbol names and
shows float values of RIP-relative loads. `xref2.py <hex addr...>` finds code
referencing addresses, and `callers.py <hex addr...>` finds calls/jumps to functions.

## What gets patched, and how to find each part again

World size is `W = 130` m. `S` is the user's scale factor.

| Group | Where / how to find | Notes |
|---|---|---|
| **World-size floats** (`exe_patches.json` `mem` + `imm`) | `python tools\catalog.py` lists every load/immediate equal to 130, 65, 32.5, 2^k/130, 130/2^k. Also run `tools\rawsweep.py`, which catches leaf functions that are missing from `.pdata`. | Exclude the ivy noise offset (-32.5 in `IvyDirectionProposer::get_direction`). Add by hand: `game_config::is_within_glade_shape` (±65 vectors) and the `NormalCamera::update` constant block. That block holds 0.69W, 0.515W, 0.345W, 0.2575W and their squares, which get kind `sq`. Also add the 4 `movabs reg, 0x4302000043020000` canvas sites (`ui_edit_terrain`, `clear_canvas`, `UiState::clearing_canvas_w_layer_and_sound`, `WidgetVolumeShape::clearing_canvas`). |
| **GladeBorder** | A system creating `Rectangle2d::new(130,130,..)` (or `Circle2d` radius 15 in the demo). It reads the shared 130 constant, so the world-size floats cover it. | |
| **Camera** | Public symbol `CONSTRAIN_CAMERA_TO_GLADE` (looked up from the PDB at run time). | Nothing to update unless the symbol is renamed. |
| **Ground mesh grid** (`GRID_CALL_IMMS` in `core.py`) | `startup_terrain::startup_glade_terrain` calls `grid_gen_cw(.., 92, 92, 92)`. | Shader side is `terrain_editing/floor.precomp`: ints 93/92, float 1/93 and half-extent 65·93/90. These are found automatically. |
| **Garden spawn grids** (`SPAWN_GRIDS`) | `compute_garden::garden_spawn_vegetation`: `movabs reg, (res,res)` with res = 90 (bushes), 150 (flowers), 400 (small flowers). | Leave marching squares (180) alone. |
| **Terrain height** (`H_*`, `STROKE_*`) | (-2.5, 24) pair used by `TerrainSystems::insert_terrain_res` and `TerrainHeightsData::copy_from_gpu`. The `cmpneqss` against 24 is in `copy_from_gpu`. The raster matrix row (-1/26.5, 2.5/26.5) is in `read_terrain_data::raster_visual_terrain_and_read_terrain`. The brush cap is 20.0 loads in `edit_terrain_stroke`, `ui_edit_terrain` (×2), `ui_draw_terrain` and `ui_terrain_focus_mode`. | The shared 24.0 and 20.0 constants are redirected to private copies in `.rdata` slack, because sheep/fish/audio code also uses them. |
| **Grass** (`bigglade/grass.py`, `EXE_SITES`) | Build dispatch constant `(1, 45056, 1, 1)` used in `grass2::grass2_compute_main`. In `init_populate_ssbo_library`: 0x15800 and 0x56000. `TypedStorageBuffer<..>::new_storage_buffer`: `cmp 0x56003` and `mov 0x56000` (two copies). `GpuWorld::new`: 0x15800. Render-graph buffer "grass2 splat clump records" is 0x158000. | Shader side is automatic: counts 14336/57344/43008/45056/30720/88064/−14336, 1/count, outer extent 190, and the bin-record slot field (17 → 21 bits via data flow from `& 131071`). |
| **Shaders, generic** | Automatic: every float OpConstant equal to the world-size targets, plus height-range constants by use analysis. | |
| **Scenery assets** | `bigglade/assets.py` lists of files. | Check that the files still exist and have similar extents. |

After updating addresses, put the new exe hash in `exe_patches.json`. Then test
in a sandbox copy of the game folder: Apply at 2 and 3, then Restore, and check
the restored files equal the originals. If the game crashes at startup, its
panic log is in `Saved Games\Tiny Glade\panics\*\log.txt` and usually names the
problem directly (for example "Excessive data size supplied for buffer ...").
