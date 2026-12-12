#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M. -- make.fun entry.

Gag (one frame, one joke): the milk carton is the fridge's night guard.
It stands on the bottom shelf, flashlight in hand, and its beam has just
caught the cake red-handed on the middle shelf -- a slice already missing,
crumbs on its cheek, wide guilty eyes staring back down the beam.
A wall clock reads 3:00. No words anywhere: the food tells the story.

Drawn entirely with Pillow (flat illustration, original art, no photos).
Rendered at 2x and downscaled for smooth edges.
Writes /output/entry.png (1024x1024 PNG, under 1 MiB).
Usage: python3 main.py [output_path]
"""
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFilter

W = H = 1024
SS = 2  # supersample factor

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
MILK_BLUE_DK = (31, 95, 168)
CAKE_FROST = (247, 168, 184)
CAKE_BODY = (246, 227, 194)
CAKE_SPONGE = (232, 185, 111)
PLATE = (223, 232, 238)
BEAM = (255, 217, 122)
GLOW = (255, 233, 168)


def sc(*pts):
    """Scale 1024-space points to supersampled space."""
    return [(x * SS, y * SS) for x, y in pts]


def lw(w):
    return max(1, int(round(w * SS)))


def rr(d, box, radius, **kw):
    d.rounded_rectangle([v * SS for v in box], radius=radius * SS, **kw)


def el(d, box, **kw):
    d.ellipse([v * SS for v in box], **kw)


def poly(d, pts, **kw):
    d.polygon([(x * SS, y * SS) for x, y in pts], **kw)


def line(d, pts, width, **kw):
    d.line([(x * SS, y * SS) for x, y in pts], width=lw(width), **kw)


def arc(d, box, start, end, width, **kw):
    d.arc([v * SS for v in box], start, end, width=lw(width), **kw)


# ------------------------------------------------------------------ scene
# NOTE (2026-12-12 fix): the helpers below were rewritten in pure
# Pillow. The original used numpy (np.linspace / np.mgrid); the grader's
# python3.13 image has no numpy, so `import numpy` failed with exit code 1
# and the round-1 run was rejected. No numpy is imported anywhere now.
# Masks are computed on a small grid and resized up: visually identical,
# far less memory than 2048x2048 float64 arrays.
_MASK_GRID = 256


def vertical_gradient(top, bot):
    """Row-by-row vertical gradient (truncation matches old np uint8 cast)."""
    img = Image.new("RGB", (W * SS, H * SS))
    d = ImageDraw.Draw(img)
    steps = H * SS
    for y in range(steps):
        t = y / max(1, steps - 1)
        c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        d.line([(0, y), (W * SS - 1, y)], fill=c)
    return img


def vignette(img):
    small = Image.new("L", (_MASK_GRID, _MASK_GRID))
    px = small.load()
    for yy in range(_MASK_GRID):
        y1024 = yy / (_MASK_GRID - 1) * H
        dy = (y1024 - H / 2) / (H * 0.62)
        for xx in range(_MASK_GRID):
            x1024 = xx / (_MASK_GRID - 1) * W
            dx = (x1024 - W / 2) / (W * 0.62)
            dist = math.sqrt(dx * dx + dy * dy)
            v = max(0.0, min(1.0, (dist - 0.62) / 0.38)) ** 1.6 * 150
            px[xx, yy] = int(min(255, max(0, v)))
    mask = small.resize(img.size, Image.BICUBIC)
    black = Image.new("RGB", img.size, (4, 8, 16))
    img.paste(black, (0, 0), mask)


def draw():
    img = vertical_gradient(WALL_TOP, WALL_BOT)
    d = ImageDraw.Draw(img, "RGBA")

    # ---- fridge frame -------------------------------------------------
    d.rectangle([0, 0, W * SS - 1, 30 * SS], fill=FRAME)
    d.rectangle([0, 0, 30 * SS, H * SS - 1], fill=FRAME)
    d.rectangle([0, (H - 30) * SS, W * SS - 1, H * SS - 1], fill=FRAME)
    d.rectangle([(W - 30) * SS, 0, W * SS - 1, H * SS - 1], fill=FRAME)
    d.line([(30 * SS, 30 * SS), (W * SS - 30 * SS, 30 * SS)], fill=FRAME_HI, width=lw(3))
    d.line([(30 * SS, 30 * SS), (30 * SS, H * SS - 30 * SS)], fill=FRAME_HI, width=lw(3))

    # ---- fridge bulb + glow, top centre -------------------------------
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    el(gd, (512 - 170, 78 - 170, 512 + 170, 78 + 170), fill=GLOW + (70,))
    el(gd, (512 - 90, 78 - 90, 512 + 90, 78 + 90), fill=GLOW + (110,))
    glow = glow.filter(ImageFilter.GaussianBlur(SS * 22))
    img = Image.alpha_composite(img.convert("RGBA"), glow)
    d = ImageDraw.Draw(img, "RGBA")
    # bulb fitting
    rr(d, (492, 52, 532, 74), 6, fill=(90, 110, 130), outline=INK, width=lw(4))
    el(d, (496, 70, 528, 108), fill=(255, 243, 196), outline=INK, width=lw(4))
    el(d, (506, 82, 518, 96), fill=(255, 255, 255))

    # ---- wall clock, 3:00, upper left ---------------------------------
    el(d, (108, 108, 232, 232), fill=(233, 238, 242), outline=INK, width=lw(6))
    el(d, (116, 116, 224, 224), outline=(51, 80, 107), width=lw(3))
    for (x1, y1, x2, y2) in [(170, 122, 170, 132), (170, 208, 170, 218),
                             (122, 170, 132, 170), (208, 170, 218, 170)]:
        line(d, [(x1, y1), (x2, y2)], 5, fill=INK)
    line(d, [(170, 170), (198, 170)], 7, fill=INK)   # hour hand -> 3
    line(d, [(170, 170), (170, 134)], 6, fill=INK)   # minute hand -> 12
    el(d, (164, 164, 176, 176), fill=INK)

    # ---- background jars on the top shelf ------------------------------
    def jar(x, y, w, h, body, lid):
        rr(d, (x, y, x + w, y + h), 12, fill=body, outline=INK, width=lw(4))
        rr(d, (x - 4, y - 14, x + w + 4, y + 6), 8, fill=lid, outline=INK, width=lw(4))
        el(d, (x + 8, y + 10, x + w - 8, y + 34), fill=(255, 255, 255, 40))

    jar(700, 196, 92, 104, (30, 50, 71), (58, 84, 106))
    jar(806, 216, 72, 84, (36, 60, 52), (70, 96, 84))
    jar(892, 180, 102, 120, (30, 50, 71), (58, 84, 106))
    # pickle silhouettes inside the middle jar
    el(d, (820, 246, 838, 268), fill=(96, 140, 90))
    el(d, (844, 252, 860, 272), fill=(110, 156, 102))

    # ---- shelves -------------------------------------------------------
    def shelf(y):
        rr(d, (30, y, 994, y + 30), 8, fill=SHELF, outline=INK, width=lw(4))
        d.rectangle([34 * SS, y * SS, 990 * SS, (y + 5) * SS], fill=SHELF_HI)

    shelf(300)   # top shelf (jars stand on it)
    shelf(640)   # middle shelf (cake)
    shelf(880)   # bottom shelf (milk)

    # ---- soft shadows on shelves ---------------------------------------
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    el(sd, (640, 620, 960, 668), fill=(0, 0, 0, 110))   # under cake plate
    el(sd, (300, 862, 620, 906), fill=(0, 0, 0, 120))   # under milk
    sh = sh.filter(ImageFilter.GaussianBlur(SS * 10))
    img = Image.alpha_composite(img, sh)
    d = ImageDraw.Draw(img, "RGBA")

    # ---- cake (middle shelf, right) ------------------------------------
    # plate
    el(d, (640, 618, 960, 664), fill=PLATE, outline=INK, width=lw(5))
    # body
    rr(d, (690, 540, 920, 640), 14, fill=CAKE_BODY, outline=INK, width=lw(6))
    # frosting top
    el(d, (690, 505, 920, 578), fill=CAKE_FROST, outline=INK, width=lw(6))
    # missing wedge: a dark hole cut from the cake's front-left, slice gone;
    # sponge cut faces line its two edges, pink layer line crosses it
    poly(d, [(694, 640), (796, 640), (745, 548)], fill=(27, 48, 73),
         outline=INK, width=lw(6))
    line(d, [(700, 634), (744, 556)], 12, fill=CAKE_SPONGE)
    line(d, [(790, 634), (746, 556)], 12, fill=CAKE_SPONGE)
    line(d, [(700, 634), (744, 556)], 3, fill=INK)
    line(d, [(790, 634), (746, 556)], 3, fill=INK)
    line(d, [(724, 610), (766, 610)], 7, fill=CAKE_FROST)
    # the removed slice, lying on the plate with a bite out of it
    poly(d, [(918, 640), (954, 640), (936, 612)], fill=CAKE_SPONGE,
         outline=INK, width=lw(4))
    el(d, (924, 602, 948, 624), fill=CAKE_FROST, outline=INK, width=lw(3))
    el(d, (940, 626, 956, 642), fill=PLATE)  # bite mark
    # crumbs on the plate
    for (x, y, r) in [(662, 646, 4), (678, 652, 3), (700, 650, 4), (920, 652, 3)]:
        el(d, (x - r, y - r, x + r, y + r), fill=CAKE_SPONGE, outline=INK, width=lw(2))
    # fork, lying on the shelf right of the plate
    line(d, [(962, 636), (992, 592)], 7, fill=(180, 192, 200))
    for dx in (-6, 0, 6):
        line(d, [(986 + dx, 602), (996 + dx, 584)], 4, fill=(180, 192, 200))
    el(d, (984, 580, 1000, 596), fill=CAKE_FROST)
    # cake face: wide guilty eyes looking left at the milk, crumbs on cheek
    for cx in (848, 888):
        el(d, (cx - 17, 578, cx + 17, 612), fill=(255, 255, 255), outline=INK, width=lw(5))
        el(d, (cx - 12, 587, cx + 2, 601), fill=INK)  # pupils pulled left
    # raised eyebrows
    arc(d, (830, 558, 866, 584), 200, 340, 5, fill=INK)
    arc(d, (870, 558, 906, 584), 200, 340, 5, fill=INK)
    el(d, (860, 620, 876, 636), outline=INK, width=lw(5))  # small "o" mouth
    for (x, y, r) in [(828, 624, 3), (836, 630, 3), (822, 632, 2)]:
        el(d, (x - r, y - r, x + r, y + r), fill=CAKE_SPONGE, outline=INK, width=lw(2))

    # ---- milk carton (bottom shelf, left-centre, big) -------------------
    # left arm down at its side
    rr(d, (296, 700, 330, 800), 13, fill=MILK, outline=INK, width=lw(5))
    el(d, (296, 786, 330, 818), fill=MILK, outline=INK, width=lw(5))
    # body
    rr(d, (330, 540, 580, 880), 10, fill=MILK, outline=INK, width=lw(7))
    # gable roof
    poly(d, [(330, 540), (455, 452), (580, 540)], fill=MILK, outline=INK, width=lw(7))
    line(d, [(455, 452), (455, 540)], 5, fill=(200, 212, 220))
    # cap on the ridge
    rr(d, (428, 420, 482, 460), 7, fill=MILK_BLUE, outline=INK, width=lw(5))
    # blue label band + droplet logo
    d.rectangle([330 * SS, 664 * SS, 580 * SS, 760 * SS], fill=MILK_BLUE)
    line(d, [(330, 664), (580, 664)], 4, fill=INK)
    line(d, [(330, 760), (580, 760)], 4, fill=INK)
    el(d, (431, 700, 479, 748), fill=(255, 255, 255))
    poly(d, [(455, 676), (431, 712), (479, 712)], fill=(255, 255, 255))
    # stern guard face
    for cx in (398, 512):
        el(d, (cx - 16, 588, cx + 16, 612), fill=(255, 255, 255), outline=INK, width=lw(4))
        el(d, (cx - 6, 596, cx + 6, 608), fill=INK)
    line(d, [(378, 576), (416, 586)], 6, fill=INK)   # brows angled down in
    line(d, [(532, 576), (494, 586)], 6, fill=INK)
    line(d, [(428, 640), (482, 640)], 7, fill=INK)   # flat stern mouth
    # right arm raised, holding the flashlight
    rr(d, (566, 636, 646, 668), 14, fill=MILK, outline=INK, width=lw(5))
    el(d, (628, 630, 662, 664), fill=MILK, outline=INK, width=lw(5))

    # ---- flashlight beam (soft, over the scene) ------------------------
    beam = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(beam)
    # wide faint fan
    bd.polygon([(x * SS, y * SS) for x, y in
                [(720, 606), (960, 460), (960, 700), (720, 626)]],
               fill=BEAM + (55,))
    # core beam
    bd.polygon([(x * SS, y * SS) for x, y in
                [(720, 608), (940, 495), (940, 655), (720, 620)]],
               fill=BEAM + (130,))
    beam = beam.filter(ImageFilter.GaussianBlur(SS * 6))
    img = Image.alpha_composite(img, beam)
    d = ImageDraw.Draw(img, "RGBA")
    # light pool on the cake
    pool = Image.new("RGBA", img.size, (0, 0, 0, 0))
    pd = ImageDraw.Draw(pool)
    el(pd, (660, 470, 950, 670), fill=BEAM + (72,))
    pool = pool.filter(ImageFilter.GaussianBlur(SS * 18))
    img = Image.alpha_composite(img, pool)
    d = ImageDraw.Draw(img, "RGBA")

    # ---- flashlight (drawn over the beam's start) ----------------------
    line(d, [(644, 652), (720, 608)], 34, fill=(58, 74, 90))
    # outline the barrel with two edge lines
    line(d, [(652, 636), (726, 594)], 4, fill=INK)
    line(d, [(638, 668), (712, 624)], 4, fill=INK)
    el(d, (702, 588, 740, 626), fill=(255, 233, 168), outline=INK, width=lw(5))
    el(d, (712, 598, 730, 616), fill=(255, 255, 255))

    # ---- vignette -------------------------------------------------------
    vignette(img)

    return img.convert("RGB").resize((W, H), Image.LANCZOS)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("OUTPUT", "/output/entry.png")
    img = draw()
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    img.save(out, "PNG", optimize=True)
    os.chmod(out, 0o644)  # grader reads /output as a different user
    print(f"wrote {out}: {img.size[0]}x{img.size[1]}, {os.path.getsize(out)} bytes")


if __name__ == "__main__":
    main()
