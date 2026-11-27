#!/usr/bin/env python3
"""
check_bundle.py - report whether the shaders inside an exported mod bundle carry the DisableBatching tag.

Usage
    python Tools/ShaderGraphPatch/check_bundle.py <bundle file>
    e.g.  python Tools/ShaderGraphPatch/check_bundle.py H:/test/bundle/dampmine
          python Tools/ShaderGraphPatch/check_bundle.py "<profile>/BepInEx/plugins/DampMine/DampMine.repobundle"

Reads a UnityFS bundle (LZMA / LZ4 / uncompressed) with the standard library only. Shader tags are stored as plain
strings, so counting them is enough: every Shader Graph shader has a "ShaderGraphShader" tag, and each one in a
NoBatching folder should additionally have "DisableBatching" (once per SubShader).
"""
import lzma
import struct
import sys


def cstr(f):
    b = bytearray()
    while True:
        c = f.read(1)
        if c in (b"\0", b""):
            return b.decode("utf8", "ignore")
        b += c


def decompress(data, comp, usize):
    if comp == 0:
        return data
    if comp == 1:   # LZMA: 5 property bytes, then a raw stream
        props = data[0]
        dict_size = struct.unpack("<I", data[1:5])[0]
        lc, r = props % 9, props // 9
        lp, pb = r % 5, r // 5
        d = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=[
            {"id": lzma.FILTER_LZMA1, "dict_size": dict_size, "lc": lc, "lp": lp, "pb": pb}])
        return d.decompress(data[5:], max_length=usize)
    if comp in (2, 3):   # LZ4 block
        out = bytearray()
        i, n = 0, len(data)
        while i < n:
            tok = data[i]
            i += 1
            ll = tok >> 4
            if ll == 15:
                while True:
                    b = data[i]
                    i += 1
                    ll += b
                    if b != 255:
                        break
            out += data[i:i + ll]
            i += ll
            if i >= n:
                break
            off = data[i] | (data[i + 1] << 8)
            i += 2
            ml = tok & 15
            if ml == 15:
                while True:
                    b = data[i]
                    i += 1
                    ml += b
                    if b != 255:
                        break
            for _ in range(ml + 4):
                out.append(out[-off])
        return bytes(out)
    raise SystemExit(f"unsupported compression type {comp}")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    f = open(sys.argv[1], "rb")
    sig = cstr(f)
    if sig != "UnityFS":
        sys.exit(f"Not a UnityFS bundle (signature {sig!r}).")
    ver = struct.unpack(">I", f.read(4))[0]
    cstr(f)
    unity_rev = cstr(f)
    size, csz, usz, flags = struct.unpack(">qIII", f.read(20))
    print(f"UnityFS v{ver}, built with {unity_rev}")
    if ver >= 7:
        f.seek((f.tell() + 15) // 16 * 16)
    if flags & 0x80:   # block info at the end of the file
        pos = f.tell()
        f.seek(size - csz)
        info = f.read(csz)
        f.seek(pos)
    else:
        info = f.read(csz)
    info = decompress(info, flags & 0x3F, usz)
    count = struct.unpack(">i", info[16:20])[0]
    blocks, o = [], 20
    for _ in range(count):
        u, c, fl = struct.unpack(">IIH", info[o:o + 10])
        o += 10
        blocks.append((u, c, fl))

    needles = {"shader graphs": b"ShaderGraphShader", "DisableBatching": b"DisableBatching"}
    counts = {k: 0 for k in needles}
    tail = b""
    for u, c, fl in blocks:
        out = decompress(f.read(c), fl & 0x3F, u)
        buf = tail + out
        for k, n in needles.items():
            counts[k] += buf.count(n) - tail.count(n)
        tail = buf[-64:]

    print(f"Shader Graph shader tags found:   {counts['shader graphs']}")
    print(f"DisableBatching tags found:       {counts['DisableBatching']}")
    if counts["DisableBatching"] == 0:
        print("-> NO shader in this bundle has the DisableBatching tag.")
    else:
        print("-> The tag is present in this bundle.")


if __name__ == "__main__":
    main()
