#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M. -- make.fun entry.

Gag (one frame, one joke): the milk carton is the fridge's night guard.
It stands on the bottom shelf, flashlight in hand, and its beam has just
caught the cake red-handed on the middle shelf -- a slice already missing,
crumbs on its cheek, wide guilty eyes staring back down the beam.
A wall clock reads 3:00. No words anywhere: the food tells the story.

Pure Python standard library only (math/os/sys/zlib/struct/binascii).
The grader's pinned python3.13 image has no Pillow and no numpy --
earlier versions importing either died with exit code 1 -- so this
version carries its own tiny rasterizer: shapes are scan-converted to
row spans on a 2048x2048 bytearray framebuffer, box-downsampled to
1024x1024 for anti-aliasing, and encoded as PNG by hand.

Writes /output/entry.png (1024x1024 PNG, under 1 MiB).
Usage: python3 main.py [output_path]
"""
import binascii
import math
import os
import struct
import sys
import zlib

W = H = 1024
S = 2                 # supersample factor
SW, SH = W * S, H * S

# ---------------------------------------------------------------- palette
INK = (18, 40, 61)          # dark navy outline
WALL_TOP = (12, 24, 40)
WALL_BOT = (27, 48, 73)
FRAME = (36, 56, 78)
FRAME_HI = (61, 90, 118)
SHELF = (43, 67, 92)
SHELF_HI = (72, 104, 138)
MILK = (245, 248, 249)
MILK_BLUE = (47, 127, 193)
CAKE_FROST = (247, 168, 184)
CAKE_BODY = (246, 227, 194)
CAKE_SPONGE = (232, 185, 111)
PLATE = (223, 232, 238)
BEAM = (255, 217, 122)
GLOW = (255, 233, 168)
WHITE = (255, 255, 255)


# ------------------------------------------------------------- rasterizer
# Shapes are described in 1024-space and scan-converted to row spans in
# supersampled space: {y: [(x0, x1), ...]} with runs covering [x0, x1).
class Canvas:
    def __init__(self):
        self.fb = bytearray(SW * SH * 3)

    # -- span builders ---------------------------------------------------
    @staticmethod
    def _clamp_runs(runs):
        out = []
        for x0, x1 in runs:
            x0 = max(0, x0)
            x1 = min(SW, x1)
            if x1 > x0:
                out.append((x0, x1))
        return out

    def spans_rect(self, x0, y0, x1, y1):
        xa, xb = int(round(x0 * S)), int(round(x1 * S))
        spans = {}
        for y in range(max(0, int(round(y0 * S))), min(SH, int(round(y1 * S)))):
            runs = self._clamp_runs([(xa, xb)])
            if runs:
                spans[y] = runs
        return spans

    def spans_rrect(self, x0, y0, x1, y1, rad):
        rad = max(0.0, min(rad, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
        spans = {}
        ya = max(0, int(math.floor(y0 * S)))
        yb = min(SH, int(math.ceil(y1 * S)))
        for y in range(ya, yb):
            yc = (y + 0.5) / S
            if yc < y0 or yc >= y1:
                continue
            dy = max(y0 + rad - yc, yc - (y1 - rad), 0.0)
            inset = rad - math.sqrt(max(0.0, rad * rad - dy * dy)) if rad else 0.0
            runs = self._clamp_runs([(int(round((x0 + inset) * S)),
                                      int(round((x1 - inset) * S)))])
            if runs:
                spans[y] = runs
        return spans

    def spans_ellipse(self, cx, cy, rx, ry):
        spans = {}
        if rx <= 0 or ry <= 0:
            return spans
        ya = max(0, int(math.floor((cy - ry) * S)))
        yb = min(SH, int(math.ceil((cy + ry) * S)))
        for y in range(ya, yb):
            t = ((y + 0.5) / S - cy) / ry
            if -1.0 < t < 1.0:
                half = rx * math.sqrt(1.0 - t * t)
                runs = self._clamp_runs([(int(round((cx - half) * S)),
                                          int(round((cx + half) * S)))])
                if runs:
                    spans[y] = runs
        return spans

    def spans_poly(self, pts):
        spans = {}
        ys = [p[1] for p in pts]
        ya = max(0, int(math.floor(min(ys) * S)))
        yb = min(SH, int(math.ceil(max(ys) * S)))
        n = len(pts)
        for y in range(ya, yb):
            yc = (y + 0.5) / S
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            runs = []
            for i in range(0, len(xs) - 1, 2):
                runs.append((int(round(xs[i] * S)), int(round(xs[i + 1] * S))))
            runs = self._clamp_runs(runs)
            if runs:
                spans[y] = runs
        return spans

    @staticmethod
    def spans_minus(outer, inner):
        """Outer spans with inner spans cut out (for outlines)."""
        out = {}
        for y, runs in outer.items():
            cuts = inner.get(y)
            if not cuts:
                out[y] = runs
                continue
            kept = []
            for x0, x1 in runs:
                segs = [(x0, x1)]
                for cx0, cx1 in cuts:
                    nxt = []
                    for a, b in segs:
                        if cx1 <= a or cx0 >= b:
                            nxt.append((a, b))
                        else:
                            if cx0 > a:
                                nxt.append((a, cx0))
                            if cx1 < b:
                                nxt.append((cx1, b))
                    segs = nxt
                kept.extend(segs)
            if kept:
                out[y] = kept
        return out

    # -- painting ---------------------------------------------------------
    def paint(self, spans, color, alpha=255):
        fb = self.fb
        r, g, b = color
        if alpha >= 255:
            for y, runs in spans.items():
                base = y * SW * 3
                for x0, x1 in runs:
                    i = base + x0 * 3
                    fb[i:i + 3 * (x1 - x0)] = bytes((r, g, b)) * (x1 - x0)
        elif alpha > 0:
            ia = 255 - alpha
            sr, sg, sb = r * alpha, g * alpha, b * alpha
            for y, runs in spans.items():
                base = y * SW * 3
                for x0, x1 in runs:
                    i = base + x0 * 3
                    for _ in range(x1 - x0):
                        fb[i] = (sr + fb[i] * ia + 127) // 255
                        fb[i + 1] = (sg + fb[i + 1] * ia + 127) // 255
                        fb[i + 2] = (sb + fb[i + 2] * ia + 127) // 255
                        i += 3

    def soft_ellipse(self, cx, cy, rx, ry, color, peak):
        """Ellipse with alpha falling off as peak * (1 - d^2): fake blur
        for glows and shadows."""
        fb = self.fb
        r, g, b = color
        ya = max(0, int(math.floor((cy - ry) * S)))
        yb = min(SH, int(math.ceil((cy + ry) * S)))
        for y in range(ya, yb):
            t = ((y + 0.5) / S - cy) / ry
            if not -1.0 < t < 1.0:
                continue
            half = rx * math.sqrt(1.0 - t * t)
            xa = max(0, int(round((cx - half) * S)))
            xb = min(SW, int(round((cx + half) * S)))
            base = y * SW * 3
            tt = t * t
            for x in range(xa, xb):
                u = ((x + 0.5) / S - cx) / rx
                a = int(peak * (1.0 - tt - u * u))
                if a <= 0:
                    continue
                ia = 255 - a
                i = base + x * 3
                fb[i] = (r * a + fb[i] * ia + 127) // 255
                fb[i + 1] = (g * a + fb[i + 1] * ia + 127) // 255
                fb[i + 2] = (b * a + fb[i + 2] * ia + 127) // 255

    # -- shape helpers (fill + optional outline) --------------------------
    def rect(self, x0, y0, x1, y1, color, alpha=255):
        self.paint(self.spans_rect(x0, y0, x1, y1), color, alpha)

    def rrect(self, x0, y0, x1, y1, rad, color, outline=None, ow=4):
        outer = self.spans_rrect(x0, y0, x1, y1, rad)
        self.paint(outer, color)
        if outline is not None:
            inner = self.spans_rrect(x0 + ow, y0 + ow, x1 - ow, y1 - ow,
                                     max(0.0, rad - ow))
            self.paint(self.spans_minus(outer, inner), outline)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255, outline=None, ow=4):
        outer = self.spans_ellipse(cx, cy, rx, ry)
        if color is not None:
            self.paint(outer, color, alpha)
        if outline is not None:
            inner = self.spans_ellipse(cx, cy, rx - ow, ry - ow)
            self.paint(self.spans_minus(outer, inner), outline)

    def poly(self, pts, color, alpha=255, outline=None, ow=4):
        self.paint(self.spans_poly(pts), color, alpha)
        if outline is not None:
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                self.line(x1, y1, x2, y2, ow, outline)

    def line(self, x0, y0, x1, y1, width, color, alpha=255):
        """Thick line: quad body plus round caps."""
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length == 0:
            self.ellipse(x0, y0, width / 2.0, width / 2.0, color, alpha)
            return
        px, py = -dy / length * width / 2.0, dx / length * width / 2.0
        quad = [(x0 + px, y0 + py), (x1 + px, y1 + py),
                (x1 - px, y1 - py), (x0 - px, y0 - py)]
        self.paint(self.spans_poly(quad), color, alpha)
        r = width / 2.0
        self.ellipse(x0, y0, r, r, color, alpha)
        self.ellipse(x1, y1, r, r, color, alpha)

    def arc(self, cx, cy, rx, ry, deg0, deg1, width, color):
        """Elliptical arc, degrees clockwise from 3 o'clock (y down),
        stamped with small discs."""
        steps = max(2, int(abs(deg1 - deg0) / 4))
        r = width / 2.0
        for i in range(steps + 1):
            th = math.radians(deg0 + (deg1 - deg0) * i / steps)
            self.ellipse(cx + rx * math.cos(th), cy + ry * math.sin(th),
                         r, r, color)


# ------------------------------------------------------------------ scene
def draw():
    c = Canvas()

    # background: vertical gradient
    for y in range(SH):
        t = y / (SH - 1)
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        i = y * SW * 3
        c.fb[i:i + SW * 3] = bytes(col) * SW

    # fridge frame
    c.rect(0, 0, W, 30, FRAME)
    c.rect(0, 0, 30, H, FRAME)
    c.rect(0, H - 30, W, H, FRAME)
    c.rect(W - 30, 0, W, H, FRAME)
    c.line(30, 30, W - 30, 30, 3, FRAME_HI)
    c.line(30, 30, 30, H - 30, 3, FRAME_HI)

    # fridge bulb + glow, top centre
    c.soft_ellipse(512, 78, 210, 210, GLOW, 150)
    c.rrect(492, 52, 532, 74, 6, (90, 110, 130), outline=INK, ow=4)
    c.ellipse(512, 89, 16, 19, (255, 243, 196), outline=INK, ow=4)
    c.ellipse(512, 89, 6, 7, WHITE)

    # wall clock, 3:00, upper left
    c.ellipse(170, 170, 62, 62, (233, 238, 242), outline=INK, ow=6)
    c.ellipse(170, 170, 54, 54, None, outline=(51, 80, 107), ow=3)
    for (x1, y1, x2, y2) in [(170, 122, 170, 132), (170, 208, 170, 218),
                             (122, 170, 132, 170), (208, 170, 218, 170)]:
        c.line(x1, y1, x2, y2, 5, INK)
    c.line(170, 170, 198, 170, 7, INK)    # hour hand -> 3
    c.line(170, 170, 170, 134, 6, INK)    # minute hand -> 12
    c.ellipse(170, 170, 6, 6, INK)

    # background jars on the top shelf
    def jar(x, y, w, h, body, lid):
        c.rrect(x, y, x + w, y + h, 12, body, outline=INK, ow=4)
        c.rrect(x - 4, y - 14, x + w + 4, y + 6, 8, lid, outline=INK, ow=4)
        c.ellipse(x + w / 2.0, y + 22, w / 2.0 - 8, 12, WHITE, alpha=40)

    jar(700, 196, 92, 104, (30, 50, 71), (58, 84, 106))
    jar(806, 216, 72, 84, (36, 60, 52), (70, 96, 84))
    jar(892, 180, 102, 120, (30, 50, 71), (58, 84, 106))
    c.ellipse(829, 257, 9, 11, (96, 140, 90))     # pickles in middle jar
    c.ellipse(852, 262, 8, 10, (110, 156, 102))

    # shelves
    def shelf(y):
        c.rrect(30, y, 994, y + 30, 8, SHELF, outline=INK, ow=4)
        c.rect(34, y, 990, y + 5, SHELF_HI)

    shelf(300)    # top shelf (jars)
    shelf(640)    # middle shelf (cake)
    shelf(880)    # bottom shelf (milk)

    # soft shadows on shelves
    c.soft_ellipse(800, 644, 170, 30, (0, 0, 0), 115)
    c.soft_ellipse(460, 884, 170, 28, (0, 0, 0), 125)

    # cake (middle shelf, right)
    c.ellipse(800, 641, 160, 23, PLATE, outline=INK, ow=5)
    c.rrect(690, 540, 920, 640, 14, CAKE_BODY, outline=INK, ow=6)
    c.ellipse(805, 541.5, 115, 36.5, CAKE_FROST, outline=INK, ow=6)
    # missing wedge: dark hole, sponge cut faces, pink layer line
    c.poly([(694, 640), (796, 640), (745, 548)], WALL_BOT, outline=INK, ow=6)
    c.line(700, 634, 744, 556, 12, CAKE_SPONGE)
    c.line(790, 634, 746, 556, 12, CAKE_SPONGE)
    c.line(700, 634, 744, 556, 3, INK)
    c.line(790, 634, 746, 556, 3, INK)
    c.line(724, 610, 766, 610, 7, CAKE_FROST)
    # the removed slice on the plate, bite taken out of it
    c.poly([(918, 640), (954, 640), (936, 612)], CAKE_SPONGE,
           outline=INK, ow=4)
    c.ellipse(936, 613, 12, 11, CAKE_FROST, outline=INK, ow=3)
    c.ellipse(948, 634, 8, 8, PLATE)      # bite mark
    for (x, y, r) in [(662, 646, 4), (678, 652, 3), (700, 650, 4),
                      (920, 652, 3)]:
        c.ellipse(x, y, r, r, CAKE_SPONGE, outline=INK, ow=2)
    # fork beside the plate
    c.line(962, 636, 992, 592, 7, (180, 192, 200))
    for dx in (-6, 0, 6):
        c.line(986 + dx, 602, 996 + dx, 584, 4, (180, 192, 200))
    c.ellipse(992, 588, 8, 8, CAKE_FROST)
    # guilty face: wide eyes glancing left, raised brows, crumbs on cheek
    for cx in (848, 888):
        c.ellipse(cx, 595, 17, 17, WHITE, outline=INK, ow=5)
        c.ellipse(cx - 5, 594, 7, 7, INK)
        c.arc(cx, 571, 18, 13, 200, 340, 5, INK)
    c.ellipse(868, 628, 8, 8, None, outline=INK, ow=5)   # small "o" mouth
    for (x, y, r) in [(828, 624, 3), (836, 630, 3), (822, 632, 2)]:
        c.ellipse(x, y, r, r, CAKE_SPONGE, outline=INK, ow=2)

    # milk carton guard (bottom shelf, left-centre, big)
    c.rrect(296, 700, 330, 800, 13, MILK, outline=INK, ow=5)   # left arm
    c.ellipse(313, 802, 17, 16, MILK, outline=INK, ow=5)       # left hand
    c.rrect(330, 540, 580, 880, 10, MILK, outline=INK, ow=7)   # body
    c.poly([(330, 540), (455, 452), (580, 540)], MILK, outline=INK, ow=7)
    c.line(455, 452, 455, 540, 5, (200, 212, 220))              # gable seam
    c.rrect(428, 420, 482, 460, 7, MILK_BLUE, outline=INK, ow=5)  # cap
    c.rect(330, 664, 580, 760, MILK_BLUE)                       # label band
    c.line(330, 664, 580, 664, 4, INK)
    c.line(330, 760, 580, 760, 4, INK)
    c.ellipse(455, 724, 24, 24, WHITE)                          # droplet
    c.poly([(455, 676), (431, 712), (479, 712)], WHITE)
    for cx in (398, 512):                                       # stern eyes
        c.ellipse(cx, 600, 16, 12, WHITE, outline=INK, ow=4)
        c.ellipse(cx, 602, 6, 6, INK)
    c.line(378, 576, 416, 586, 6, INK)                          # brows
    c.line(532, 576, 494, 586, 6, INK)
    c.line(428, 640, 482, 640, 7, INK)                          # flat mouth
    c.rrect(566, 636, 646, 668, 14, MILK, outline=INK, ow=5)   # right arm
    c.ellipse(645, 647, 17, 17, MILK, outline=INK, ow=5)       # right hand

    # flashlight beam over the scene, light pool on the cake
    c.poly([(720, 606), (960, 460), (960, 700), (720, 626)], BEAM, alpha=55)
    c.poly([(720, 608), (940, 495), (940, 655), (720, 620)], BEAM, alpha=130)
    c.soft_ellipse(805, 570, 160, 112, BEAM, 95)

    # flashlight, over the beam's start
    c.line(644, 652, 720, 608, 34, (58, 74, 90))
    c.line(652, 636, 726, 594, 4, INK)
    c.line(638, 668, 712, 624, 4, INK)
    c.ellipse(721, 607, 19, 19, GLOW, outline=INK, ow=5)
    c.ellipse(721, 607, 9, 9, WHITE)

    return c.fb


# ------------------------------------------------------- finish and encode
def downsample_vignette(fb):
    """Box-downsample 2048 -> 1024, applying the vignette on the way."""
    out = bytearray(W * H * 3)
    # vignette alpha lookup over squared normalized distance
    table = []
    for i in range(600):
        d = math.sqrt(i / 400.0)
        v = max(0.0, min(1.0, (d - 0.62) / 0.38)) ** 1.6 * 150
        table.append(int(v))
    dx2 = [((x - W / 2) / (W * 0.62)) ** 2 for x in range(W)]
    row = SW * 3
    for y in range(H):
        dy2 = ((y - H / 2) / (H * 0.62)) ** 2
        r0 = (2 * y) * row
        r1 = r0 + row
        o = y * W * 3
        for x in range(W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            r = (fb[i0] + fb[i0 + 3] + fb[i1] + fb[i1 + 3] + 2) >> 2
            g = (fb[i0 + 1] + fb[i0 + 4] + fb[i1 + 1] + fb[i1 + 4] + 2) >> 2
            b = (fb[i0 + 2] + fb[i0 + 5] + fb[i1 + 2] + fb[i1 + 5] + 2) >> 2
            a = table[min(599, int((dx2[x] + dy2) * 400))]
            if a:
                ia = 255 - a
                r = (4 * a + r * ia + 127) // 255
                g = (8 * a + g * ia + 127) // 255
                b = (16 * a + b * ia + 127) // 255
            out[o] = r
            out[o + 1] = g
            out[o + 2] = b
            o += 3
    return out


def encode_png(rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", binascii.crc32(tag + data) & 0xFFFFFFFF))

    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)                       # filter: none
        raw += rgb[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.environ.get(
        "OUTPUT", "/output/entry.png")
    png = encode_png(downsample_vignette(draw()))
    parent = os.path.dirname(os.path.abspath(out))
    os.makedirs(parent, exist_ok=True)
    with open(out, "wb") as f:
        f.write(png)
    os.chmod(out, 0o644)    # grader reads /output as a different user
    print("wrote %s: %dx%d, %d bytes" % (out, W, H, len(png)))


if __name__ == "__main__":
    main()
