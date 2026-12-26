"""Knitting. A sweater is a grid of stitches; every stitch is one letter of PALETTE.

The same grid is drawn on the web page (canvas) and as a PNG for Telegram.
No image libraries: a PNG is just zlib and a bit of patience.
"""
import struct
import zlib

W = 48  # stitches across the body

PALETTE = {
    "g": (15, 92, 60),     # tree green, the base yarn
    "d": (9, 62, 42),      # darker green, ribbing
    "r": (196, 28, 48),    # santa red
    "p": (255, 77, 157),   # regrettable pink
    "y": (247, 184, 1),    # mustard
    "t": (0, 178, 180),    # clearance-rack turquoise
    "w": (247, 240, 225),  # wool white
    "k": (36, 18, 40),     # aubergine, almost black
    "a": (190, 255, 0),    # acid, for shame
}

FONT5 = {
    "A": "01110 10001 10001 11111 10001 10001 10001", "B": "11110 10001 11110 10001 10001 10001 11110",
    "C": "01111 10000 10000 10000 10000 10000 01111", "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 11110 10000 10000 10000 11111", "F": "11111 10000 11110 10000 10000 10000 10000",
    "G": "01111 10000 10000 10011 10001 10001 01111", "H": "10001 10001 11111 10001 10001 10001 10001",
    "I": "11111 00100 00100 00100 00100 00100 11111", "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 11100 10010 10001 10001 10001", "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001", "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110", "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101", "R": "11110 10001 10001 11110 10010 10001 10001",
    "S": "01111 10000 01110 00001 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110", "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 11011 10001", "X": "10001 01010 00100 00100 00100 01010 10001",
    "Y": "10001 01010 00100 00100 00100 00100 00100", "Z": "11111 00010 00100 00100 01000 10000 11111",
    " ": "00000 00000 00000 00000 00000 00000 00000",
}
FONT3 = {
    "A": "010 101 111 101 101", "B": "110 101 110 101 110", "C": "011 100 100 100 011", "D": "110 101 101 101 110",
    "E": "111 100 110 100 111", "F": "111 100 110 100 100", "G": "011 100 101 101 011", "H": "101 101 111 101 101",
    "I": "111 010 010 010 111", "J": "001 001 001 101 010", "K": "101 101 110 101 101", "L": "100 100 100 100 111",
    "M": "101 111 111 101 101", "N": "110 101 101 101 101", "O": "010 101 101 101 010", "P": "110 101 110 100 100",
    "Q": "010 101 101 110 011", "R": "110 101 110 101 101", "S": "011 100 010 001 110", "T": "111 010 010 010 010",
    "U": "101 101 101 101 111", "V": "101 101 101 101 010", "W": "101 101 111 111 101", "X": "101 101 010 101 101",
    "Y": "101 101 010 010 010", "Z": "111 001 010 100 111", " ": "000 000 000 000 000", "0": "111 101 101 101 111",
    "1": "010 110 010 010 111", "2": "110 001 010 100 111", "3": "110 001 010 001 110", "4": "101 101 111 001 001",
    "5": "111 100 110 001 110", "6": "011 100 110 101 010", "7": "111 001 010 010 010", "8": "010 101 010 101 010",
    "9": "010 101 011 001 110",
}

# Motifs, 12 stitches wide, repeated four times across the chest. '.' is the band's own yarn.
MOTIFS = {
    "reindeer": ["y.y.........", ".yy.........", "..www.......", ".wrw........", "...ww.....w.", "...wwwwwwww.",
                 "....wwwwww..", "....w.ww.w..", "....w.w..w..", "....w.w..w.."],
    "tree": [".....y......", ".....w......", "....www.....", "...wwrww....", "....www.....", "...wwwww....",
             "..wrwwwyw...", "...wwwww....", "..wwwpwwww..", ".....r......"],
    "snowflake": [".....w......", "..w..w..w...", "...w.w.w....", "....www.....", ".wwwwtwwww..", "....www.....",
                  "...w.w.w....", "..w..w..w...", ".....w......", "............"],
    "gnome": [".....r......", "....rrr.....", "...rrrrr....", "..rrrrrrr...", "...wpww.....", "...wwwww....",
              "....www.....", "...ttwtt....", "...ttttt....", "...kk.kk...."],
    "mitten": ["....rrrr....", "...rrrrrr...", "...rwrwrr...", ".rrrrrrrr...", ".rrrwrwrr...", "..rrrrrrr...",
               "....rrrrr...", "....wwwww...", "....rrrrr...", "....wwwww..."],
    "robin": ["....kkkk....", "...kwkkkk...", ".yykkkkkkk..", "...rrrkkkkk.", "...rrrrkkk..", "....rrrkk...",
              ".....www....", ".....y.y....", "....yy.yy...", "............"],
}
KEPT = list(MOTIFS)
BANDS = ["r", "t", "k", "p"]  # yarn behind a motif


def blank(rows, yarn="g", width=W):
    return [[yarn] * width for _ in range(rows)]


def text(grid, x, y, s, yarn, font=FONT3, scale=1, shadow=None):
    """Knit letters into a grid. Unknown characters become a space."""
    width = len(next(iter(font.values())).split()[0])
    for ch in s.upper():
        rows = font.get(ch, font[" "]).split()
        if ch == " " and font is FONT5:
            x += 3 * scale
            continue
        for ry, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == "1":
                    for sy in range(scale):
                        for sx in range(scale):
                            px, py = x + rx * scale + sx, y + ry * scale + sy
                            if shadow and py + 1 < len(grid) and px + 1 < len(grid[0]) and grid[py + 1][px + 1] != yarn:
                                grid[py + 1][px + 1] = shadow
                            if 0 <= py < len(grid) and 0 <= px < len(grid[0]):
                                grid[py][px] = yarn
        x += (width + 1) * scale


def zigzag(yarn, base, width=W):
    rows = blank(3, base, width)
    for x in range(width):
        rows[[0, 1, 2, 1][x % 4]][x] = yarn
    return rows


def label(s):
    """What fits across the chest: eleven letters, no surprises."""
    words, out = "".join(c for c in s.upper() if c in FONT3).split(), ""
    for w in words:
        if out and len(out) + 1 + len(w) > 11:
            break
        out = (out + " " + w).strip()[:11]
    return out or "OOPS"


def kept_band(seed):
    motif, yarn = MOTIFS[KEPT[seed % len(KEPT)]], BANDS[(seed // len(KEPT) + seed) % len(BANDS)]
    if any(yarn in row for row in motif) and KEPT[seed % len(KEPT)] in ("mitten", "gnome", "robin"):
        yarn = "g"
    rows = blank(1, yarn)
    for line in motif:
        rows.append([yarn if c == "." else c for c in line * (W // 12)])
    return rows + blank(1, yarn) + zigzag("y" if yarn != "y" else "r", "g")


def shame_band(tag):
    """A broken promise. Acid yarn, dropped stitches, the evidence in capitals. It never comes off."""
    rows = blank(11, "a")
    for y in range(11):
        for x in range(W):
            if (y in (0, 10)) and x % 2 == 0:
                rows[y][x] = "k"
    s = label(tag)
    text(rows, (W - len(s) * 4 + 1) // 2, 3, s, "k")
    return rows + zigzag("p", "k")


FACES = {  # eyes are 7x7 blobs, the page puts moving pupils on top
    "calm": ["......................", "...rr............rr...", "....rrrrrrrrrrrrrr...."],
    "itchy": ["...rr..rr..rr..rr.....", "..r..rr..rr..rr..rr...", "......................"],
    "furious": ["....rrrrrrrrrrrrrr....", "...rwwkwwkwwkwwkwwr...", "....rrrrrrrrrrrrrr...."],
    "hurt": ["....rrrrrrrrrrrrrr....", "...rr............rr...", "..rr..............rr.."],
    "proud": ["..rrrrrrrrrrrrrrrrrr..", "...rwwwwwwwwwwwwwwr...", ".....rrrrrrrrrrrr....."],
}


def face(mood):
    rows = blank(14, "g")
    eye = ["..www..", ".wwwww.", "wwwwwww", "wwwkkww", "wwwkkww", ".wwwww.", "..www.."]
    for ox in (11, 30):
        for y, line in enumerate(eye):
            for x, c in enumerate(line):
                if c != ".":
                    rows[y + 1][ox + x] = c
    if mood in ("furious", "itchy"):
        for i in range(7):
            drop = i // 3 if mood == "furious" else 0
            rows[drop][11 + i] = "k"
            rows[drop if mood == "itchy" else 2 - drop][30 + i] = "k"
    for y, line in enumerate(FACES.get(mood, FACES["calm"])):
        for x, c in enumerate(line):
            if c != ".":
                rows[10 + y][13 + x] = c
    return rows


def sweater(events, mood="calm"):
    """events: list of (kind, seed, tag), oldest first. New rows are knitted under the old ones."""
    rows = [["d" if x % 3 else "g" for x in range(W)] for _ in range(4)]
    rows += zigzag("r", "g") + blank(1) + face(mood) + blank(1) + zigzag("w", "r")
    for kind, seed, tag in events:
        rows += kept_band(seed) if kind == "kept" else shame_band(tag)
    while len(rows) < 72:  # room for the promises you have not made yet
        rows += blank(1)
    rows += [["d" if x % 3 else "r" for x in range(W)] for _ in range(4)]
    return ["".join(r) for r in rows]


def hero(wide):
    """The headline is knitted too."""
    if wide:
        cols, lines, scale, x0 = 196, ["I ITCH", "TILL YOU", "DO IT"], 2, 5
    else:
        cols, lines, scale, x0 = 46, ["I ITCH", "TILL", "YOU", "DO IT"], 1, 3
    rows = [["k" if x % 3 else "r" for x in range(cols)] for _ in range(3)] + zigzag("p", "k", cols)
    body = blank(len(lines) * (8 * scale) + 4, "k", cols)
    for i, line in enumerate(lines):
        text(body, x0, 2 + i * 8 * scale, line, "w", FONT5, scale, shadow="r" if scale > 1 else None)
    rows += body + zigzag("y", "r", cols)
    band = blank(1, "r", cols)
    names = ["reindeer", "tree", "snowflake", "robin"]
    for y in range(10):
        line = "".join(MOTIFS[names[i % 4]][y] for i in range(cols // 12 + 1))[:cols]
        band.append(["r" if c == "." else ("p" if c == "r" else c) for c in line])
    rows += band + blank(1, "r", cols) + zigzag("t", "r", cols)
    return ["".join(r) for r in rows]


def pocket(word):
    """A patch pocket, for the pickpocket test."""
    rows = blank(40, "t", 70)
    for y in range(3, 38):
        inset = max(0, y - 30)
        for x in range(4 + inset, 66 - inset):
            edge = y in (4, 9, 36) or x in (6 + inset, 63 - inset)
            rows[y][x] = "w" if edge and (x + y) % 2 else "r"
    wide = len(word) * 12 - 2
    text(rows, (70 - wide) // 2, 15, word, "w", FONT5, 2, shadow="k")
    return ["".join(r) for r in rows]


# ---------------------------------------------------------------- drawing
SW, SH = 10, 8  # one stitch in pixels


def _tile(rgb):
    """A knit stitch is a V: two slanted legs, light on top, dark in the gap."""
    base, light = rgb, tuple(min(255, int(c * 1.12) + 10) for c in rgb)
    gap, dark = tuple(int(c * 0.55) for c in rgb), tuple(int(c * 0.8) for c in rgb)
    rows = []
    for y in range(SH):
        line = b""
        for x in range(SW):
            d = x if x < SW // 2 else SW - 1 - x      # distance from the outer edge
            leg = d - (y * 0.45 - 1.0)                # legs lean towards the middle
            c = gap if leg < 0 or leg > 4.2 else light if leg < 1.2 else dark if leg > 3.2 else base
            line += bytes(c)
        rows.append(line)
    return rows


_TILES = {k: _tile(v) for k, v in PALETTE.items()}


def png(grid):
    raw = bytearray()
    for row in grid:
        tiles = [_TILES[c] for c in row]
        for y in range(SH):
            raw.append(0)
            raw += b"".join([t[y] for t in tiles])
    w, h = len(grid[0]) * SW, len(grid) * SH

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))
