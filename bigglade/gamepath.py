"""Find the Tiny Glade install folder."""
import os
import re

APP_ID = "2198150"          # Tiny Glade's Steam app id
FOLDER = "Tiny Glade"
EXE_NAME = "tiny-glade.exe"


def _steam_roots():
    roots = []
    try:
        import winreg
        for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam")):
            for val in ("SteamPath", "InstallPath"):
                try:
                    with winreg.OpenKey(hive, key) as k:
                        roots.append(winreg.QueryValueEx(k, val)[0])
                except OSError:
                    pass
    except ImportError:
        pass
    roots += [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"]
    out = []
    for r in roots:
        r = os.path.normpath(r)
        if r not in out and os.path.isdir(r):
            out.append(r)
    return out


def _libraries(root):
    libs = [root]
    vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
    try:
        text = open(vdf, encoding="utf-8", errors="replace").read()
    except OSError:
        return libs
    for m in re.finditer(r'"path"\s+"([^"]+)"', text):
        p = os.path.normpath(m.group(1).replace("\\\\", "\\"))
        if p not in libs:
            libs.append(p)
    return libs


def is_game_dir(path):
    return bool(path) and os.path.isfile(os.path.join(path, EXE_NAME))


def find_game():
    """Best guess at the install folder, or None."""
    for root in _steam_roots():
        for lib in _libraries(root):
            cand = os.path.join(lib, "steamapps", "common", FOLDER)
            if is_game_dir(cand):
                return cand
    return None
