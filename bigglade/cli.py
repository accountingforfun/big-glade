"""Command-line interface (the window in gui.py does the same thing)."""
import argparse
import sys

from . import core, gamepath


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bigglade", description="Make Tiny Glade's world bigger.")
    ap.add_argument("action", choices=["apply", "restore", "status"])
    ap.add_argument("--game", help="Tiny Glade folder (auto-detected if omitted)")
    ap.add_argument("--scale", type=float, default=3.0, help="world size multiplier (default 3 = 390 m)")
    ap.add_argument("--max-height", type=float, default=48.0, help="max terrain height in m (default 48; stock 24)")
    ap.add_argument("--stock-grass", action="store_true", help="don't scale grass density")
    ap.add_argument("--sparse-plants", action="store_true", help="don't scale garden flower/bush density")
    ap.add_argument("--keep-camera-limits", action="store_true", help="leave the camera constrained")
    a = ap.parse_args(argv)
    game = a.game or gamepath.find_game()
    if not game:
        sys.exit("Couldn't find Tiny Glade; pass --game \"<folder with tiny-glade.exe>\"")
    try:
        if a.action == "status":
            print(core.status(game)[1])
        elif a.action == "restore":
            core.restore(game)
        else:
            core.apply(game, core.Options(scale=a.scale, max_height=a.max_height,
                                          dense_grass=not a.stock_grass,
                                          dense_plants=not a.sparse_plants,
                                          free_camera=not a.keep_camera_limits))
    except core.ModError as e:
        sys.exit("Stopped: %s" % e)


if __name__ == "__main__":
    main()
