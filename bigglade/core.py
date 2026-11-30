"""
Big Glade - makes Tiny Glade's world bigger.

Tiny Glade's playable world is a hardcoded 130 x 130 m square. This patches the
user's own installed copy (exe, compiled shaders, a few asset files) so the
world is `scale` times wider, keeping detail and plant/grass density.

Every patch is byte-verified against the exact game build it was made for; the
originals are backed up next to the game files and every Apply starts from those
backups, so applying again with other options or restoring is always clean.
"""
import hashlib
import json
import os
import shutil
import struct
from dataclasses import dataclass, asdict

from . import assets as assets_mod
from . import grass as grass_mod
from .pdb import pe_sections, find_pub_symbol

MOD_VERSION = "1.0.0"
W = 130.0                       # stock world size (m)
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

MIN_SCALE, MAX_SCALE = 1.0, 4.0  # grass slot field allows < 4.88; assets grow with scale^2
MIN_HEIGHT, MAX_HEIGHT = 24.0, 96.0


class ModError(Exception):
    """Something the user should be told about (no files were changed)."""


@dataclass
class Options:
    scale: float = 3.0           # world size multiplier (1 = stock 130 m)
    max_height: float = 48.0     # max terrain height in m (stock 24)
    dense_grass: bool = True     # scale grass clump count with the world
    dense_plants: bool = True    # scale garden flower/bush spawn grids
    free_camera: bool = True     # turn off CONSTRAIN_CAMERA_TO_GLADE

    def validate(self):
        if not (MIN_SCALE <= self.scale <= MAX_SCALE):
            raise ModError("World size must be between %gx and %gx." % (MIN_SCALE, MAX_SCALE))
        if not (MIN_HEIGHT <= self.max_height <= MAX_HEIGHT):
            raise ModError("Max height must be between %g and %g m." % (MIN_HEIGHT, MAX_HEIGHT))


# --------------------------------------------------------------------------- paths
class Game:
    def __init__(self, root):
        self.root = root
        self.exe = os.path.join(root, "tiny-glade.exe")
        self.exe_bak = self.exe + ".orig"
        self.pdb = os.path.join(root, "tiny_glade.pdb")
        self.sh = os.path.join(root, "compiled-shaders")
        self.sh_bak = self.sh + ".orig"
        self.assets = os.path.join(root, "assets")
        self.assets_bak = self.assets + ".orig"
        self.state = os.path.join(root, "bigglade_state.json")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def spec():
    with open(os.path.join(DATA, "exe_patches.json")) as f:
        return json.load(f)


def supported_hash():
    return spec()["exe_sha256"]


def load_state(g):
    try:
        with open(g.state) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def status(game_root):
    """(kind, message) where kind is stock | modded | unsupported | missing."""
    if not game_root or not os.path.isfile(os.path.join(game_root, "tiny-glade.exe")):
        return "missing", "Tiny Glade not found in this folder."
    g = Game(game_root)
    cur = sha256(g.exe)
    st = load_state(g)
    if st and cur == st.get("patched_sha256"):
        o = st.get("options", {})
        return "modded", "Modded: %g m world (%gx), max height %g m." % (
            W * o.get("scale", 1), o.get("scale", 1), o.get("max_height", 24))
    if cur == supported_hash():
        return "stock", "Unmodded Tiny Glade - supported version."
    return "unsupported", ("This Tiny Glade version isn't supported by this version of the mod "
                           "(the game was probably updated). Check for a newer mod release. "
                           "Your game files were not changed.")


def ensure_not_running(g):
    try:
        with open(g.exe, "r+b"):
            pass
    except PermissionError:
        raise ModError("Tiny Glade is running (or its files are locked). Close the game and try again.")


def _prepare_backups(g, log):
    """Make sure pristine backups of the supported build exist. Returns nothing;
    raises ModError if the installed files aren't something we recognise."""
    sup = supported_hash()
    cur = sha256(g.exe)
    st = load_state(g)
    if cur == sup:
        # Stock exe on disk (fresh install, or Steam verified the files). Any old
        # backups are of the same build, so they can stay; otherwise make them.
        if os.path.exists(g.exe_bak) and sha256(g.exe_bak) != sup:
            _drop_backups(g)
    elif st and cur == st.get("patched_sha256"):
        if not (os.path.exists(g.exe_bak) and sha256(g.exe_bak) == sup):
            raise ModError("The mod's backup of tiny-glade.exe is missing or damaged. "
                           "Use Steam > Tiny Glade > Properties > Installed Files > "
                           "Verify integrity, then apply again.")
    else:
        raise ModError(status(g.root)[1])
    if not os.path.exists(g.exe_bak):
        log("Backing up tiny-glade.exe ...")
        shutil.copy2(g.exe, g.exe_bak)
    if not os.path.exists(g.sh_bak):
        log("Backing up compiled-shaders ...")
        shutil.copytree(g.sh, g.sh_bak)


def _drop_backups(g):
    for p in (g.exe_bak,):
        if os.path.exists(p):
            os.remove(p)
    for p in (g.sh_bak, g.assets_bak):
        if os.path.isdir(p):
            shutil.rmtree(p)


# --------------------------------------------------------------------------- exe
GRID_N0 = 93                                     # ground mesh grid (vertices per side)
GRID_CALL_IMMS = [0xA5D698, 0xA5D6A7, 0xA5D6AD]  # grid_gen_cw(.., 92, 92, 92) args
SPAWN_GRIDS = [(0x9AE4B5, 90), (0x9AE56A, 150), (0x9AE6DC, 400)]  # garden spawners (movabs imm64)

H_LO, H_HI0 = -2.5, 24.0
H_PAIR_HI = 0x30218E4                            # (-2.5, 24) range pair, terrain-only
H_CMP_INSN = 0x19C0F52                           # cmpneqss xmm0,[rip+d] vs 24 (shared)
H_MATRIX = [(0x3028D88, -1 / (H_HI0 - H_LO), "inv"), (0x3028D98, 2.5 / (H_HI0 - H_LO), "off")]
STROKE_MAX0 = 20.0                               # terrain brush cap (m)
STROKE_20_DISPS = [0xA094C0, 0x1B29EC0, 0x1B29FAC, 0xC10DFA, 0xC9FCD6]


def grid_n(scale):
    return int(round((GRID_N0 - 3) * scale)) + 3


def _rva2off(secs, rva):
    for va, sz, raw, _ in secs:
        if va <= rva < va + sz:
            return raw + rva - va
    raise ValueError(hex(rva))


def _patch_exe(g, o, log):
    b = bytearray(open(g.exe_bak, "rb").read())
    sp = spec()
    secs = pe_sections(b)
    s = o.scale
    h_hi = o.max_height
    h_rng0, h_rng = H_HI0 - H_LO, h_hi - H_LO
    stroke_max = STROKE_MAX0 * h_hi / H_HI0

    def chk(cond, what):
        if not cond:
            raise ModError("Unexpected game data at %s - is this the supported game version?" % what)

    # world size constants
    for e in sp["mem"] + sp["imm"]:
        off = _rva2off(secs, e["rva"])
        ob = bytes.fromhex(e["orig"])
        chk(b[off:off + 4] == ob, hex(e["rva"]))
        v = struct.unpack("<f", ob)[0]
        nv = {"mul": v * s, "div": v / s, "sq": v * s * s}[e["kind"]]
        b[off:off + 4] = struct.pack("<f", nv)
    # garden spawn grids
    for rva, res in SPAWN_GRIDS:
        off = _rva2off(secs, rva)
        chk(struct.unpack_from("<II", b, off) == (res, res), hex(rva))
        r = int(round(res * s)) if o.dense_plants else res
        struct.pack_into("<II", b, off, r, r)
    # terrain height range + brush cap
    off = _rva2off(secs, H_PAIR_HI)
    chk(struct.unpack_from("<f", b, off)[0] == H_HI0, "height range")
    struct.pack_into("<f", b, off, h_hi)
    for rva, v0, k in H_MATRIX:
        off = _rva2off(secs, rva)
        chk(abs(struct.unpack_from("<f", b, off)[0] - v0) < 1e-7, hex(rva))
        struct.pack_into("<f", b, off, -1 / h_rng if k == "inv" else 2.5 / h_rng)
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    nsec = struct.unpack_from("<H", b, pe + 6)[0]
    shdr = pe + 24 + struct.unpack_from("<H", b, pe + 20)[0]
    slot = None
    for i in range(nsec):
        hh = shdr + 40 * i
        if bytes(b[hh:hh + 8]).rstrip(b"\0") == b".rdata":
            vsz, va, rawsz, raw = struct.unpack_from("<IIII", b, hh + 8)
            slot = va + ((vsz + 15) & ~15)
            chk(slot + 8 - va <= rawsz, ".rdata slack")
            struct.pack_into("<ff", b, raw + slot - va, h_hi, stroke_max)
            struct.pack_into("<I", b, hh + 8, slot + 8 - va)
    chk(slot is not None, ".rdata")
    off = _rva2off(secs, H_CMP_INSN)
    chk(b[off:off + 4] == bytes.fromhex("f30fc205") and b[off + 8] == 4, "height check")
    struct.pack_into("<i", b, off + 4, slot - (H_CMP_INSN + 9))
    for d in STROKE_20_DISPS:
        off = _rva2off(secs, d)
        tgt = d + 4 + struct.unpack_from("<i", b, off)[0]
        chk(struct.unpack_from("<f", b, _rva2off(secs, tgt))[0] == STROKE_MAX0, hex(d))
        struct.pack_into("<i", b, off, (slot + 4) - (d + 4))
    # grass buffers / dispatch
    if o.dense_grass:
        for rva, old, new in grass_mod.exe_patches(s):
            off = _rva2off(secs, rva)
            k = bytes(b[off:off + 10]).find(struct.pack("<I", old))
            chk(k >= 0, "grass %x" % rva)
            struct.pack_into("<I", b, off + k, new)
    # ground mesh grid
    n = grid_n(s)
    for rva in GRID_CALL_IMMS:
        off = _rva2off(secs, rva)
        chk(struct.unpack_from("<I", b, off)[0] == GRID_N0 - 1, hex(rva))
        struct.pack_into("<I", b, off, n - 1)
    # camera
    if o.free_camera:
        rva = find_pub_symbol(g.pdb, "CONSTRAIN_CAMERA_TO_GLADE", secs)
        if rva is None:
            log("Warning: camera setting not found; camera stays limited.")
        else:
            off = _rva2off(secs, rva)
            chk(b[off] == 1, "camera flag")
            b[off] = 0
    with open(g.exe, "wb") as f:
        f.write(b)
    log("Patched tiny-glade.exe")
    return hashlib.sha256(b).hexdigest()


# --------------------------------------------------------------------------- shaders
def _shader_targets():
    t = {}

    def add(v, k):
        for sg in (1, -1):
            t[struct.pack("<f", sg * v)] = k
    add(W, "mul"); add(W / 2, "mul"); add(W / 4, "mul")
    add(0.5 / W, "div"); add(0.25 / W, "div")
    for k in range(14):
        p = 2 ** k
        add(p / W, "div")
        if p > 4:
            add(W / p, "mul")
    return t


def _spirv_float_consts(b, start):
    floats = set()
    p = start + 20
    while p + 4 <= len(b):
        w = struct.unpack_from("<I", b, p)[0]
        op, n = w & 0xFFFF, w >> 16
        if n == 0:
            break
        if op == 22 and n == 3 and struct.unpack_from("<I", b, p + 8)[0] == 32:
            floats.add(struct.unpack_from("<I", b, p + 4)[0])
        elif op == 43 and n == 4 and struct.unpack_from("<I", b, p + 4)[0] in floats:
            yield p + 12
        p += 4 * n


def _spirv_consts(b, start):
    floats, ints = set(), set()
    p = start + 20
    while p + 4 <= len(b):
        w = struct.unpack_from("<I", b, p)[0]
        op, n = w & 0xFFFF, w >> 16
        if n == 0 or p + 4 * n > len(b):
            break
        if op == 22 and n == 3 and struct.unpack_from("<I", b, p + 8)[0] == 32:
            floats.add(struct.unpack_from("<I", b, p + 4)[0])
        elif op == 21 and n == 4 and struct.unpack_from("<I", b, p + 8)[0] == 32:
            ints.add(struct.unpack_from("<I", b, p + 4)[0])
        elif op == 43 and n == 4:
            t = struct.unpack_from("<I", b, p + 4)[0]
            if t in floats:
                yield p + 12, "f", struct.unpack_from("<f", b, p + 12)[0]
            elif t in ints:
                yield p + 12, "i", struct.unpack_from("<I", b, p + 12)[0]
        p += 4 * n


def _patch_height_range(b, fname, h_hi):
    h_rng0, h_rng = H_HI0 - H_LO, h_hi - H_LO
    stroke_max = STROKE_MAX0 * h_hi / H_HI0
    hits = 0
    i = b.find(b"\x03\x02\x23\x07")
    while i >= 0:
        floats, consts, uses = set(), {}, {}
        p = i + 20
        while p + 4 <= len(b):
            w = struct.unpack_from("<I", b, p)[0]
            op, n = w & 0xFFFF, w >> 16
            if n == 0 or p + 4 * n > len(b):
                break
            a = struct.unpack_from("<%dI" % (n - 1), b, p + 4) if n > 1 else ()
            if op == 22 and n == 3 and a[1] == 32:
                floats.add(a[0])
            elif op == 43 and n == 4 and a[0] in floats:
                consts[a[1]] = (p + 12, struct.unpack_from("<f", b, p + 12)[0])
            elif op in (5, 6, 15, 16, 71, 72, 79, 81, 82, 246, 247, 248, 249, 250, 251):
                pass
            elif op == 12 and len(a) > 4:
                for x in a[4:]:
                    uses.setdefault(x, set()).add("mix" if a[3] == 46 else "ext%d" % a[3])
            elif len(a) > 2:
                for x in a[2:]:
                    uses.setdefault(x, set()).add(op)
            p += 4 * n
        stroke = fname == "rasterize_terrain_stroke.precomp"
        for cid, (off, v) in consts.items():
            u = uses.get(cid, set())
            if not u:
                continue
            if v == H_HI0 and (u <= {"mix"} or (fname == "mouse_terrain_raycast.precomp" and u <= {"mix", 131})):
                struct.pack_into("<f", b, off, h_hi); hits += 1
            elif v == h_rng0 and u <= {142}:
                struct.pack_into("<f", b, off, h_rng); hits += 1
            elif stroke and abs(v - 1 / h_rng0) < 1e-8:
                struct.pack_into("<f", b, off, 1 / h_rng); hits += 1
            elif stroke and v == STROKE_MAX0 and u <= {133}:
                struct.pack_into("<f", b, off, stroke_max); hits += 1
            elif stroke and abs(v - 1 / STROKE_MAX0) < 1e-9 and u <= {133}:
                struct.pack_into("<f", b, off, 1 / stroke_max); hits += 1
        i = b.find(b"\x03\x02\x23\x07", i + 4)
    return hits


def _patch_floor_grid(b, scale):
    n = grid_n(scale)
    inv0 = struct.pack("<f", 1.0 / GRID_N0)
    ext0 = struct.pack("<f", W / 2 * GRID_N0 / (GRID_N0 - 3))
    i = b.find(b"\x03\x02\x23\x07")
    while i >= 0:
        cs = list(_spirv_consts(b, i))
        if any(k == "f" and b[o:o + 4] == inv0 for o, k, v in cs):
            for o, k, v in cs:
                if k == "i" and v == GRID_N0:
                    struct.pack_into("<I", b, o, n)
                elif k == "i" and v == GRID_N0 - 1:
                    struct.pack_into("<I", b, o, n - 1)
                elif k == "f" and b[o:o + 4] == inv0:
                    struct.pack_into("<f", b, o, 1.0 / n)
                elif k == "f" and b[o:o + 4] == ext0:
                    struct.pack_into("<f", b, o, W * scale / 2 * n / (n - 3))
        i = b.find(b"\x03\x02\x23\x07", i + 4)


def _patch_shaders(g, o, log):
    tg = _shader_targets()
    s = o.scale
    for root, _, fs in os.walk(g.sh_bak):
        for f in fs:
            src = os.path.join(root, f)
            dst = os.path.join(g.sh, os.path.relpath(src, g.sh_bak))
            b = bytearray(open(src, "rb").read())
            if f.endswith(".precomp"):
                i = 0
                while True:
                    i = b.find(b"\x03\x02\x23\x07", i)
                    if i < 0:
                        break
                    for off in list(_spirv_float_consts(b, i)):
                        k = tg.get(bytes(b[off:off + 4]))
                        if k:
                            v = struct.unpack_from("<f", b, off)[0]
                            struct.pack_into("<f", b, off, v * s if k == "mul" else v / s)
                    i += 4
                _patch_height_range(b, f, o.max_height)
                if o.dense_grass and f in grass_mod.GRASS_FILES:
                    b = bytearray(grass_mod.patch_file(bytes(b), f, s)[0])
                if f == "floor.precomp":
                    _patch_floor_grid(b, s)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as fo:
                fo.write(b)
    log("Patched compiled shaders")


# --------------------------------------------------------------------------- public API
def apply(game_root, opts, log=print):
    opts.validate()
    g = Game(game_root)
    if not os.path.isfile(g.exe):
        raise ModError("tiny-glade.exe not found in %s" % game_root)
    ensure_not_running(g)
    _prepare_backups(g, log)
    log("Applying: %g m world, max height %g m ..." % (W * opts.scale, opts.max_height))
    patched = _patch_exe(g, opts, log)
    _patch_shaders(g, opts, log)
    log("Rescaling scenery (this can take a minute) ...")
    assets_mod.run(g.assets, g.assets_bak, opts.scale, log)
    with open(g.state, "w") as f:
        json.dump({"mod_version": MOD_VERSION, "orig_sha256": supported_hash(),
                   "patched_sha256": patched, "options": asdict(opts)}, f, indent=1)
    log("Done. Start Tiny Glade and make a new glade to try it.")


def restore(game_root, log=print):
    g = Game(game_root)
    if not os.path.isfile(g.exe):
        raise ModError("tiny-glade.exe not found in %s" % game_root)
    ensure_not_running(g)
    kind, msg = status(game_root)
    if kind == "stock":
        if os.path.exists(g.exe_bak) or os.path.isdir(g.sh_bak) or os.path.isdir(g.assets_bak):
            # exe is stock already; make sure shaders/assets are too, then clean up
            if os.path.isdir(g.sh_bak) and sha256(g.exe_bak) == supported_hash():
                _copy_back(g, log)
            _drop_backups(g)
        if os.path.exists(g.state):
            os.remove(g.state)
        log("Tiny Glade is already unmodded.")
        return
    if kind == "unsupported":
        raise ModError("The game files don't match what this mod installed (probably a game "
                       "update). Nothing to restore - if anything looks wrong, use Steam's "
                       "'Verify integrity of game files'.")
    _copy_back(g, log)
    _drop_backups(g)
    if os.path.exists(g.state):
        os.remove(g.state)
    log("Restored the original game files.")


def _copy_back(g, log):
    shutil.copy2(g.exe_bak, g.exe)
    if os.path.isdir(g.sh_bak):
        shutil.rmtree(g.sh)
        shutil.copytree(g.sh_bak, g.sh)
    assets_mod.restore(g.assets, g.assets_bak, log)
    log("Copied back original exe, shaders and scenery files")
