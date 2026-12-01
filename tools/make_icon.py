"""Erzeugt das App-Icon (Kapsel hellblau/rosa mit dunkler Kontur auf Violett) als PNG, ohne externe Bibliotheken."""
import struct, sys, zlib, math

def png(path, size, S=4):
    # S = Supersampling für weiche Kanten
    bg = (98, 100, 196); cream = (94, 199, 223); pink = (236, 102, 166); ink = (24, 24, 24)
    # Kapsel: Strecke von A nach B, Radius r (diagonal)
    ax, ay, bx, by, r = 0.30, 0.70, 0.70, 0.30, 0.15
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            acc = [0, 0, 0]
            for sy in range(S):
                for sx in range(S):
                    px = (x + (sx + .5) / S) / size; py = (y + (sy + .5) / S) / size
                    dx, dy = bx - ax, by - ay
                    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
                    d = math.hypot(px - (ax + t * dx), py - (ay + t * dy))
                    c = bg
                    if d <= r:
                        c = cream if t < .5 else pink
                        if d >= r - 0.016 or abs(t - .5) < 0.008:  # dünne dunkle Kontur + Fuge
                            c = ink
                    for i in range(3):
                        acc[i] += c[i]
            row += bytes(int(v / (S * S)) for v in acc)
        rows.append(bytes(row))
    raw = b"".join(rows)
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    open(path, "wb").write(data)


def ico(path, sizes=(16, 24, 32, 48, 64, 128, 256)):
    """Windows-Icon: ICO-Datei mit eingebetteten PNGs (geht ab Windows Vista)."""
    import os, tempfile
    imgs = []
    with tempfile.TemporaryDirectory() as tmp:
        for n in sizes:
            f = os.path.join(tmp, f"{n}.png")
            png(f, n)
            imgs.append((n, open(f, "rb").read()))
    head = struct.pack("<HHH", 0, 1, len(imgs))
    offset, entries, blobs = 6 + 16 * len(imgs), b"", b""
    for n, data in imgs:
        entries += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data); blobs += data
    open(path, "wb").write(head + entries + blobs)


if __name__ == "__main__":
    # Aufruf: make_icon.py ZIELORDNER [GRÖSSEN …]  – ohne Größen: 180 und 512 (Web)
    #         make_icon.py --ico ZIELDATEI.ico     – Windows-Icon
    if sys.argv[1] == "--ico":
        ico(sys.argv[2])
    else:
        sizes = [int(x) for x in sys.argv[2:]] or [180, 512]
        for n in sizes:
            png(f"{sys.argv[1]}/icon-{n}.png", n, S=4 if n <= 512 else 2)
