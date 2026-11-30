"""
Asset side of the world scaler: everything in assets/ that is laid out for a
130 m world.

  stretch : background ground meshes  -> x,z * S (normals corrected)
  move    : background billboards/rocks -> each connected piece moved outward
            (centroid * S), size unchanged
  tile    : world-covering detail meshes (clover, meadow flowers, ice cracks,
            water stones) -> copied ceil(S) x ceil(S) times to cover the bigger
            world, pieces outside it dropped
  place   : tree / plant placement lists for every season -> position x,z * S

Pristine copies of every touched file are kept under assets.orig/ and each run
rebuilds from those.
"""
import glob, json, math, os, shutil

W = 130.0

STRETCH = ["meshes/terrain.json", "meshes/forest_terrain.json",
           "meshes/distant_billboard.json", "meshes/terrain_rt/*.json"]
MOVE = ["meshes/billboard_plants.json", "meshes/billboard_plants_2.json",
        "meshes/tree_billboard.json", "meshes/terrain_rocks.json"]
TILE = ["meshes/clover.json", "meshes/clover_flowers.json",
        "meshes/meadow_lowpoly_flowers.json", "meshes/ice_cracks.json",
        "meshes/water_stones.json"]
PLACE = ["glade/*/trees/*.json", "glade/*/plants/*.json"]

# per-vertex attributes that hold world positions besides Vertex_Position
POINT_ATTRS = {"flower_pivot": 3, "prim_center": 2}


def files(root, pats):
    out = []
    for p in pats:
        out += sorted(os.path.relpath(f, root).replace("\\", "/")
                      for f in glob.glob(os.path.join(root, p)))
    return out


def nverts(d):
    return len(d["Vertex_Position"]["buffer"])


def components(d):
    n = nverts(d)
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    idx = d["indices"]["buffer"]
    for t in range(0, len(idx) - 2, 3):
        a, b, c = find(idx[t]), find(idx[t + 1]), find(idx[t + 2])
        parent[b] = a; parent[c] = a
    comp = [find(i) for i in range(n)]
    pos = d["Vertex_Position"]["buffer"]
    acc = {}
    for i, r in enumerate(comp):
        s = acc.setdefault(r, [0.0, 0.0, 0])
        s[0] += pos[i][0]; s[1] += pos[i][2]; s[2] += 1
    cent = {r: (s[0] / s[2], s[1] / s[2]) for r, s in acc.items()}
    return comp, cent


def shift_vertex(d, i, dx, dz):
    p = d["Vertex_Position"]["buffer"][i]
    p[0] += dx; p[2] += dz
    for k, dim in POINT_ATTRS.items():
        if k in d:
            q = d[k]["buffer"][i]
            q[0] += dx
            q[2 if dim == 3 else 1] += dz


def stretch(d, S):
    for p in d["Vertex_Position"]["buffer"]:
        p[0] *= S; p[2] *= S
    if "Vertex_Normal" in d:
        for n in d["Vertex_Normal"]["buffer"]:
            x, y, z = n[0] / S, n[1], n[2] / S
            l = math.sqrt(x * x + y * y + z * z) or 1.0
            n[0], n[1], n[2] = x / l, y / l, z / l


def move(d, S):
    comp, cent = components(d)
    for i, r in enumerate(comp):
        cx, cz = cent[r]
        shift_vertex(d, i, cx * (S - 1), cz * (S - 1))


def tile(d, S):
    comp, cent = components(d)
    n = math.ceil(S)
    half = W * S / 2
    nv = nverts(d)
    per_vertex = [k for k, v in d.items()
                  if isinstance(v, dict) and isinstance(v.get("buffer"), list)
                  and len(v["buffer"]) == nv and k != "indices"]
    src = {k: d[k]["buffer"] for k in per_vertex}
    out = {k: [] for k in per_vertex}
    out_idx = []
    idx = d["indices"]["buffer"]
    offs = [(i - (n - 1) / 2) * W for i in range(n)]
    for ox in offs:
        for oz in offs:
            keep = {r for r, (cx, cz) in cent.items()
                    if abs(cx + ox) <= half and abs(cz + oz) <= half}
            remap = {}
            for i in range(nv):
                if comp[i] not in keep:
                    continue
                remap[i] = len(out["Vertex_Position"])
                for k in per_vertex:
                    v = src[k][i]
                    out[k].append(list(v) if isinstance(v, list) else v)
                j = remap[i]
                p = out["Vertex_Position"][j]; p[0] += ox; p[2] += oz
                for k, dim in POINT_ATTRS.items():
                    if k in out:
                        q = out[k][j]; q[0] += ox; q[2 if dim == 3 else 1] += oz
            for t in range(0, len(idx) - 2, 3):
                a = idx[t]
                if a in remap:
                    out_idx += [remap[idx[t]], remap[idx[t + 1]], remap[idx[t + 2]]]
    for k in per_vertex:
        d[k]["buffer"] = out[k]
    d["indices"]["buffer"] = out_idx


def place(d, S):
    for p in d:
        p["position"][0] *= S; p["position"][2] *= S


def run(assets, bak, S, log=None):
    jobs = [(f, stretch) for f in files(assets, STRETCH)]
    jobs += [(f, move) for f in files(assets, MOVE)]
    jobs += [(f, tile) for f in files(assets, TILE)]
    jobs += [(f, place) for f in files(assets, PLACE)]
    for rel, fn in jobs:
        src = os.path.join(bak, rel)
        dst = os.path.join(assets, rel)
        if not os.path.exists(src):
            os.makedirs(os.path.dirname(src), exist_ok=True)
            shutil.copy2(dst, src)
        with open(src, encoding="utf-8") as f:
            d = json.load(f)
        if S != 1.0:
            fn(d, S)
        with open(dst, "w", encoding="utf-8") as f:
            json.dump(d, f, separators=(",", ":"))
    if log:
        log("Rescaled %d scenery files" % len(jobs))


def restore(assets, bak, log=None):
    if not os.path.isdir(bak):
        return
    n = 0
    for r, _, fs in os.walk(bak):
        for f in fs:
            src = os.path.join(r, f)
            shutil.copy2(src, os.path.join(assets, os.path.relpath(src, bak))); n += 1
    if log:
        log("Restored %d scenery files" % n)
