"""Minimal PDB reader: look up a public symbol's RVA by (partial) name.

Tiny Glade ships tiny_glade.pdb next to the exe; we use it to find
CONSTRAIN_CAMERA_TO_GLADE without hardcoding its address.
"""
import struct


def pe_sections(b):
    """[(virtual_address, size, raw_offset, name)] for a PE image in bytes."""
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    nsec = struct.unpack_from("<H", b, pe + 6)[0]
    optsz = struct.unpack_from("<H", b, pe + 20)[0]
    off = pe + 24 + optsz
    out = []
    for i in range(nsec):
        h = off + 40 * i
        name = bytes(b[h:h + 8]).rstrip(b"\0").decode(errors="replace")
        vsz, va, rawsz, raw = struct.unpack_from("<IIII", b, h + 8)
        out.append((va, max(vsz, rawsz), raw, name))
    return out


def find_pub_symbol(pdb_path, needle, sections):
    """RVA of the first S_PUB32 whose name contains `needle`, or None."""
    try:
        f = open(pdb_path, "rb")
    except OSError:
        return None
    with f:
        hdr = f.read(56)
        if not hdr.startswith(b"Microsoft C/C++ MSF 7.00"):
            return None
        bs, _, _, ndir, _, bma = struct.unpack_from("<6I", hdr, 32)

        def block(i):
            f.seek(i * bs)
            return f.read(bs)
        ndb = (ndir + bs - 1) // bs
        dirblocks = struct.unpack_from("<%dI" % ndb, block(bma))
        d = b"".join(block(x) for x in dirblocks)[:ndir]
        ns = struct.unpack_from("<I", d)[0]
        sizes = [0 if s == 0xFFFFFFFF else s for s in struct.unpack_from("<%dI" % ns, d, 4)]
        off = 4 + 4 * ns
        bls = []
        for s in sizes:
            n = (s + bs - 1) // bs
            bls.append(struct.unpack_from("<%dI" % n, d, off))
            off += 4 * n

        def stream(i):
            return b"".join(block(x) for x in bls[i])[:sizes[i]]
        sr = stream(struct.unpack_from("<H", stream(3), 20)[0])
        key = needle.encode()
        p = 0
        while p + 4 <= len(sr):
            ln, kind = struct.unpack_from("<HH", sr, p)
            if kind == 0x110E:                       # S_PUB32
                end = sr.index(b"\0", p + 14)
                name = sr[p + 14:end]
                if key in name and not name.startswith(b"__imp_"):
                    o, seg = struct.unpack_from("<IH", sr, p + 8)
                    return sections[seg - 1][0] + o
            p += ln + 2
    return None
