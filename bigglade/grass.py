"""
Grass ("grass2") density for a scaled world.

Stock grass is a fixed set of clumps laid out with a Hammersley sequence:
  * inner: P0 = 14336 points x 4 layers (clump = layer*P0 + i), spread over W
  * outer: O0 = 30720 points over a 190 m square (only a 30 m band outside the
    glade is used)
  * build_draws runs P0+O0 threads; outer clump index = thread + 3*P0
  * the cull pass gives each visible clump a slot < 88064 (= 4*P0+O0) and packs
    the slot into 17 bits of the bin record word0:
        slot:17 | exemplar:6 <<17 | bin:3 <<23 | x:2 <<26
At world scale S the counts must grow by S^2 to keep density, which overflows 17
bits, so the slot field is widened to 21 bits (fields shift up by 4; bits 28..31
were unused).

This module rewrites the grass shaders (counts in place, packing via new
constants) and lists the exe patches (dispatch size and buffer sizes).
"""
import struct

P0, O0 = 14336, 30720
T0 = 4 * P0 + O0             # 88064
OUTER0 = 190.0
SLOT_BITS0, SLOT_BITS = 17, 21
SHIFT_MAP = {17: 21, 23: 27, 26: 30}


def counts(scale):
    k = scale * scale
    P = int(round(P0 * k / 64)) * 64
    O = int(round(O0 * k / 64)) * 64
    return P, O, 4 * P + O


# ---------------------------------------------------------------- SPIR-V editing
class Module:
    def __init__(self, words):
        self.header = list(words[:5])
        self.ins = []
        p = 5
        while p < len(words):
            n = words[p] >> 16
            if n == 0:
                raise ValueError("bad spirv")
            self.ins.append([words[p] & 0xFFFF] + list(words[p + 1:p + n]))
            p += n

    def words(self):
        out = list(self.header)
        for i in self.ins:
            out.append(((len(i)) << 16) | i[0])
            out.extend(i[1:])
        return out

    def types(self):
        t = {}
        for i in self.ins:
            if i[0] == 21 and len(i) == 4:      # OpTypeInt id width sign
                t[i[1]] = ("i", i[2], i[3])
            elif i[0] == 22:                    # OpTypeFloat
                t[i[1]] = ("f", i[2])
        return t

    def consts(self):
        """id -> (type_id, raw_word, instruction)"""
        t = self.types()
        c = {}
        for i in self.ins:
            if i[0] == 43 and len(i) == 4 and i[1] in t and t[i[1]][1] == 32:
                c[i[2]] = (i[1], i[3], i)
        return c

    def add_const(self, type_id, raw):
        nid = self.header[3]
        self.header[3] += 1
        first_fn = next(k for k, i in enumerate(self.ins) if i[0] == 54)
        self.ins.insert(first_fn, [43, type_id, nid, raw])
        return nid

    def defs(self):
        """result id -> instruction (for ops whose word2 is the result id)"""
        d = {}
        for i in self.ins:
            if len(i) >= 3 and i[0] in RESULT_OPS:
                d[i[2]] = i
        return d


# ops with layout [op, result_type, result_id, operands...] that we care about
RESULT_OPS = {61, 65, 80, 81, 124, 128, 130, 132, 134, 137, 194, 195, 196, 197, 198,
              199, 245, 12, 43, 234, 109, 112}
OP_SHR, OP_SHL, OP_OR, OP_AND = 194, 196, 197, 199


def fbits(v):
    return struct.unpack("<I", struct.pack("<f", v))[0]


def patch_counts(m, scale, fname):
    """In-place value changes. Returns number of constants changed."""
    P, O, T = counts(scale)
    t = m.types()
    imap = {P0: P, 4 * P0: 4 * P, 3 * P0: 3 * P, P0 + O0: P + O, O0: O, T0: T,
            (-P0) & 0xFFFFFFFF: (-P) & 0xFFFFFFFF}
    fmap = {fbits(1.0 / P0): fbits(1.0 / P), fbits(1.0 / O0): fbits(1.0 / O),
            fbits(OUTER0): fbits(OUTER0 * scale), fbits(1.0 / OUTER0): fbits(1.0 / (OUTER0 * scale))}
    if fname == "extend_path_mask_margin.precomp":
        fmap[fbits(OUTER0 / 2)] = fbits(OUTER0 / 2 * scale)
    n = 0
    for tid, raw, ins in m.consts().values():
        kind = t[tid][0]
        if kind == "i" and raw in imap:
            ins[3] = imap[raw]; n += 1
        elif kind == "f" and raw in fmap:
            ins[3] = fmap[raw]; n += 1
    return n


def patch_packing(m):
    """Widen the bin-record slot field 17 -> 21 bits. Returns #instructions changed."""
    c = m.consts()
    by_val = {}
    for cid, (tid, raw, _) in c.items():
        by_val.setdefault(raw, []).append((cid, tid))
    if (1 << SLOT_BITS0) - 1 not in by_val:
        return 0
    new = {}

    def nc(val, tid):
        key = (val, tid)
        if key not in new:
            new[key] = m.add_const(tid, val)
        return new[key]

    mask_ids = {cid: tid for cid, tid in by_val[(1 << SLOT_BITS0) - 1]}
    shift_ids = {cid: (raw, tid) for raw in SHIFT_MAP for cid, tid in by_val.get(raw, [])}
    changed = 0
    ins = m.ins
    uses = {}
    for i in ins:
        if i[0] == OP_OR and len(i) == 5:
            uses.setdefault(i[3], []).append(i); uses.setdefault(i[4], []).append(i)
    defs = m.defs()
    for i in list(ins):
        if not (i[0] == OP_AND and len(i) == 5 and (i[4] in mask_ids or i[3] in mask_ids)):
            continue
        mpos = 4 if i[4] in mask_ids else 3
        x = i[7 - mpos]
        tid = mask_ids[i[mpos]]
        i[mpos] = nc((1 << SLOT_BITS) - 1, tid); changed += 1
        # reader side: x >> {17,23,26}
        for j in ins:
            if j[0] == OP_SHR and len(j) == 5 and j[3] == x and j[4] in shift_ids:
                raw, st = shift_ids[j[4]]
                j[4] = nc(SHIFT_MAP[raw], st); changed += 1
        # writer side: follow the OR chain from the masked slot
        cur, seen = i[2], 0
        while cur in uses and seen < 8:
            nxt = None
            for o in uses[cur]:
                other = o[4] if o[3] == cur else o[3]
                d = defs.get(other)
                if d is not None and d[0] == OP_SHL and d[4] in shift_ids:
                    raw, st = shift_ids[d[4]]
                    d[4] = nc(SHIFT_MAP[raw], st); changed += 1
                nxt = o[2]
            cur = nxt; seen += 1
    return changed


GRASS_FILES = {
    "build_draws.precomp", "card_splat_cull.precomp", "card_splat_shadow_cull.precomp",
    "card_splats.precomp", "card_splats_shadow.precomp", "card_splat_resolve.precomp",
    "debug_cull_sphere.precomp", "debug_hiz_tiles.precomp", "lod0.precomp",
    "cull_and_bucket_grass2_lod0.precomp", "distant_terrain.precomp",
    "extend_path_mask_margin.precomp",
}


def patch_file(b, fname, scale):
    """b: bytes of a .precomp. Returns (new_bytes, counts_changed, packing_changed)."""
    out = bytearray(b)
    nc = npk = 0
    i = out.find(b"\x03\x02\x23\x07")
    while i >= 0:
        nwords = struct.unpack_from("<I", out, i - 4)[0]
        words = list(struct.unpack_from("<%dI" % nwords, out, i))
        m = Module(words)
        a = patch_counts(m, scale, fname)
        p = patch_packing(m)
        if a or p:
            neww = m.words()
            blob = struct.pack("<%dI" % len(neww), *neww)
            out[i - 4:i + 4 * nwords] = struct.pack("<I", len(neww)) + blob
            nwords = len(neww)
        nc += a; npk += p
        i = out.find(b"\x03\x02\x23\x07", i + 4 * nwords)
    return bytes(out), nc, npk


# ---------------------------------------------------------------- exe side
# (VA of instruction or data, old u32 value, kind) -- the u32 is searched for in
# the few bytes at/after the VA, so instruction encodings don't need hardcoding.
EXE_SITES = [
    (0x1430556A4, P0 + O0, "threads"),     # build_draws dispatch (1, 45056, 1, 1)
    (0x140B7F7A2, T0 * 4, "bytes4"),       # clump_attribs / active_instances buffers
    (0x140B7F7BE, T0, "total"),
    (0x140B7F7D7, T0 * 4, "bytes4"),
    (0x140B7F7F3, T0 * 4, "bytes4"),
    (0x140B7F80F, T0, "total"),
    (0x140B7F828, T0 * 4, "bytes4"),
    (0x140B7FBF7, T0 * 4, "bytes4"),
    (0x140B7FCDF, T0 * 4, "bytes4"),
    (0x140B7FD4F, T0 * 4, "bytes4"),
    (0x1409D3A3A, T0, "total"),            # GpuWorld: grass lod0 instance capacity
    (0x140B22213, T0 * 16, "bytes16"),     # 'grass2 splat clump records' (slot cap * 16)
    # TypedStorageBuffer<Grass2ClumpAttribSsbo / active list>::new_storage_buffer:
    # size check (len > cap+3 -> panic "Excessive data size") and buffer size
    (0x141B12CFC, T0 * 4 + 3, "bytes4p3"),
    (0x141B12D41, T0 * 4, "bytes4"),
    (0x141B12EBC, T0 * 4 + 3, "bytes4p3"),
    (0x141B12F01, T0 * 4, "bytes4"),
]


def exe_patches(scale):
    P, O, T = counts(scale)
    new = {"threads": P + O, "bytes4": T * 4, "bytes4p3": T * 4 + 3, "total": T, "bytes16": T * 16}
    return [(va - 0x140000000, old, new[k]) for va, old, k in EXE_SITES]
