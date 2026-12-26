#!/usr/bin/env python3
"""Eight Arms, One Ramen Pot.

A deterministic, standard-library-only program that draws one square
illustration: a focused octopus chef in a hachimaki headband running a
busy ramen kitchen, all eight arms working at once across a warm,
lantern-lit counter.  The picture is rendered with scanline shapes
(ellipses, polygons, tapered bezier tentacles) into an RGB buffer and
encoded as a PNG with zlib -- no image libraries, no network, no input.
"""

import math
import os
import struct
import zlib

W = H = 1024

# ---------------------------------------------------------------- palette
INK = (56, 30, 30)
WALL_TOP = (34, 44, 74)
WALL_BOT = (104, 58, 46)
WOOD_D = (92, 52, 34)
WOOD = (140, 84, 48)
WOOD_L = (196, 128, 74)
GLOW = (255, 176, 92)
LANTERN_R = (226, 72, 52)
LANTERN_O = (248, 142, 60)
CREAM = (255, 240, 214)
OCTO = (240, 108, 86)
OCTO_D = (204, 72, 66)
OCTO_L = (255, 158, 122)
CHEEK = (255, 140, 140)
TEAL = (36, 110, 112)
TEAL_D = (24, 78, 86)
BROTH = (248, 176, 84)
BROTH_D = (226, 128, 52)
NOODLE = (255, 214, 120)
GREEN = (92, 178, 92)
GREEN_D = (52, 128, 66)
RED = (214, 48, 48)
WHITE = (255, 252, 244)
STEAM = (255, 246, 232)
STEEL = (176, 182, 190)
STEEL_D = (110, 118, 130)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def _blend_row(self, y, x0, x1, color, alpha):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        base = y * W * 3
        r, g, b = color
        if alpha >= 255:
            seg = bytes(color) * (x1 - x0 + 1)
            self.px[base + x0 * 3: base + (x1 + 1) * 3] = seg
        else:
            ia = 255 - alpha
            for x in range(x0, x1 + 1):
                i = base + x * 3
                self.px[i] = (r * alpha + self.px[i] * ia) // 255
                self.px[i + 1] = (g * alpha + self.px[i + 1] * ia) // 255
                self.px[i + 2] = (b * alpha + self.px[i + 2] * ia) // 255

    def rect(self, x0, y0, x1, y1, color, alpha=255):
        for y in range(int(y0), int(y1) + 1):
            self._blend_row(y, int(x0), int(x1), color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._blend_row(y, int(cx - dx), int(cx + dx), color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def polygon(self, pts, color, alpha=255):
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._blend_row(y, int(nodes[i]), int(nodes[i + 1]), color, alpha)

    def thick_line(self, pts, width, color, alpha=255):
        r = width / 2.0
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(1, int(dist / max(2.0, r * 0.45)))
            for s in range(steps + 1):
                t = s / steps
                self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=255):
        pts = []
        steps = max(8, int(abs(a1 - a0) * 28))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.thick_line(pts, width, color, alpha)

    def rrect(self, x0, y0, x1, y1, rad, color, alpha=255):
        for y in range(int(y0), int(y1) + 1):
            dy = 0
            if y < y0 + rad:
                dy = y0 + rad - y
            elif y > y1 - rad:
                dy = y - (y1 - rad)
            inset = rad - math.sqrt(max(0.0, rad * rad - dy * dy)) if dy else 0
            self._blend_row(y, int(x0 + inset), int(x1 - inset), color, alpha)


def bezier(p0, p1, p2, p3, n=42):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def tentacle(cv, p0, p1, p2, p3, r0=34, r1=15):
    """One tapered octopus arm: dark outline pass, coral fill, suckers."""
    pts = bezier(p0, p1, p2, p3, 46)
    for grow, color in ((7, INK), (0, OCTO)):
        for i, (x, y) in enumerate(pts):
            t = i / (len(pts) - 1)
            r = r0 + (r1 - r0) * t + grow
            cv.circle(x, y, r, color)
    # lighter top sheen following the same curve, offset up-left
    for i, (x, y) in enumerate(pts[::2]):
        t = i * 2 / (len(pts) - 1)
        r = (r0 + (r1 - r0) * t) * 0.42
        cv.circle(x - r * 0.55, y - r * 0.8, r, OCTO_L, 120)
    # cream suckers along the underside
    for i in range(6, len(pts) - 3, 6):
        x, y = pts[i]
        t = i / (len(pts) - 1)
        r = (r0 + (r1 - r0) * t) * 0.30
        cv.circle(x, y + r * 1.15, r, CREAM, 210)
        cv.circle(x, y + r * 1.15, r * 0.45, OCTO_D, 160)
    return pts[-1]


def steam(cv, x, y, height=120, sway=26, width=17):
    pts = []
    for i in range(25):
        t = i / 24
        pts.append((x + math.sin(t * 5.2) * sway * t, y - height * t))
    for i, (px, py) in enumerate(pts):
        t = i / (len(pts) - 1)
        cv.circle(px, py, width * (0.45 + 0.62 * t), STEAM, int(82 * (1 - t * 0.6)))


def bowl(cv, cx, cy, s=1.0, steam_h=0):
    """A steaming ramen bowl centred on its rim at (cx, cy)."""
    rx, depth = 92 * s, 58 * s
    cv.polygon([(cx - rx, cy), (cx + rx, cy), (cx + rx * 0.52, cy + depth),
                (cx - rx * 0.52, cy + depth)], TEAL_D)
    cv.polygon([(cx - rx + 6 * s, cy + 4 * s), (cx + rx - 6 * s, cy + 4 * s),
                (cx + rx * 0.52, cy + depth - 4 * s), (cx - rx * 0.52, cy + depth - 4 * s)], TEAL)
    cv.ellipse(cx, cy + depth, rx * 0.40, 9 * s, TEAL_D)
    # painted wave stripe on the bowl body
    for k in range(-2, 3):
        cv.arc(cx + k * 34 * s, cy + depth * 0.55, 15 * s, 10 * s,
               math.pi, 2 * math.pi, 4.5 * s, CREAM, 220)
    cv.ellipse(cx, cy, rx, 26 * s, CREAM)
    cv.ellipse(cx, cy, rx - 8 * s, 21 * s, BROTH)
    cv.ellipse(cx - rx * 0.3, cy - 4 * s, rx * 0.42, 10 * s, BROTH_D, 130)
    # noodle squiggles in the broth
    for row in range(3):
        pts = [(cx - rx * 0.62 + i * 7 * s,
                cy - 8 * s + row * 8 * s + math.sin(i * 1.5 + row) * 3.4 * s)
               for i in range(17)]
        cv.thick_line(pts, 4.6 * s, NOODLE)
    # nori sheet, egg half, narutomaki, spring onions
    cv.polygon([(cx + rx * 0.34, cy - 34 * s), (cx + rx * 0.72, cy - 26 * s),
                (cx + rx * 0.66, cy + 6 * s), (cx + rx * 0.30, cy + 2 * s)], (34, 58, 48))
    cv.ellipse(cx - rx * 0.52, cy - 2 * s, 21 * s, 14 * s, WHITE)
    cv.ellipse(cx - rx * 0.52, cy - 3 * s, 10.5 * s, 8 * s, (250, 166, 52))
    cv.circle(cx + rx * 0.08, cy + 6 * s, 13 * s, WHITE)
    cv.arc(cx + rx * 0.08, cy + 6 * s, 7.5 * s, 7.5 * s, 0, 5.2, 4 * s, (244, 120, 160))
    for dx, dy in ((-18, 10), (2, -11), (26, 12), (-38, -8), (44, -4), (14, 14)):
        cv.circle(cx + dx * s, cy + dy * s, 4.6 * s, GREEN)
        cv.circle(cx + dx * s, cy + dy * s, 2.0 * s, GREEN_D)
    if steam_h:
        steam(cv, cx - 26 * s, cy - 22 * s, steam_h, 20, 14 * s)
        steam(cv, cx + 24 * s, cy - 22 * s, steam_h * 0.8, 16, 12 * s)


FONT = {
    "R": ["1110", "1001", "1001", "1110", "1010", "1001", "1001"],
    "A": ["0110", "1001", "1001", "1111", "1001", "1001", "1001"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "E": ["1111", "1000", "1000", "1110", "1000", "1000", "1111"],
    "N": ["1001", "1101", "1011", "1001", "1001", "1001", "1001"],
    "!": ["1", "1", "1", "1", "1", "0", "1"],
    "8": ["0110", "1001", "1001", "0110", "1001", "1001", "0110"],
}


def text(cv, s, x, y, scale, color):
    cx = x
    for ch in s:
        glyph = FONT[ch]
        for row, line in enumerate(glyph):
            for col, bit in enumerate(line):
                if bit == "1":
                    cv.rect(cx + col * scale, y + row * scale,
                            cx + (col + 1) * scale - 2, y + (row + 1) * scale - 2, color)
        cx += (len(glyph[0]) + 1) * scale
    return cx


def lantern(cv, cx, cy, color, s=1.0):
    for i in range(7, 0, -1):  # warm halo
        cv.ellipse(cx, cy, (52 + i * 17) * s, (64 + i * 19) * s, GLOW, 13)
    cv.thick_line([(cx, cy - 150 * s), (cx, cy - 62 * s)], 5, INK)
    cv.ellipse(cx, cy, 54 * s, 66 * s, color)
    cv.ellipse(cx - 16 * s, cy - 14 * s, 30 * s, 44 * s, (255, 196, 110), 150)
    for k in (-0.66, -0.33, 0.0, 0.33, 0.66):  # ribs
        cv.arc(cx + k * 52 * s, cy, 15 * s, 63 * s, -1.25, 1.25, 3.2 * s, INK, 90)
    cv.rect(cx - 22 * s, cy - 74 * s, cx + 22 * s, cy - 58 * s, WOOD_D)
    cv.rect(cx - 22 * s, cy + 58 * s, cx + 22 * s, cy + 74 * s, WOOD_D)
    cv.thick_line([(cx, cy + 74 * s), (cx, cy + 104 * s)], 4, RED)
    for dx in (-9, -4, 0, 4, 9):
        cv.thick_line([(cx, cy + 102 * s), (cx + dx * s, cy + 134 * s)], 3.4, LANTERN_O)


def draw(cv):
    # ---------------------------------------------------------- room
    for y in range(H):
        t = y / H
        color = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t) for i in range(3))
        cv._blend_row(y, 0, W - 1, color, 255)
    for x in range(64, W, 128):  # wall planks
        cv.rect(x, 0, x + 3, 760, (0, 0, 0), 42)
    cv.rect(0, 0, W, 34, WOOD_D)                      # top beam
    cv.rect(0, 34, W, 44, WOOD)
    # noren curtain panels behind the chef
    for i, x0 in enumerate((196, 420, 644)):
        cv.rect(x0, 44, x0 + 184, 196, (40, 62, 104))
        cv.rect(x0, 44, x0 + 184, 56, (28, 44, 78))
        cv.rect(x0 + 84, 56, x0 + 100, 196, (52, 78, 122))
    # wooden RAMEN sign over the curtain
    cv.rrect(382, 52, 642, 128, 14, WOOD_D)
    cv.rrect(392, 60, 632, 120, 10, (250, 226, 178))
    text(cv, "RAMEN", 421, 68, 7, RED)
    # shelves with jars and stacked bowls, both sides
    for sx in (36, 800):
        for sy in (300, 452):
            cv.rect(sx, sy, sx + 188, sy + 13, WOOD_D)
            cv.rect(sx, sy, sx + 188, sy + 5, WOOD_L)
        for j, (jx, jc) in enumerate(((58, TEAL), (116, LANTERN_O), (172, RED))):
            cv.rrect(sx + jx - 36, 238, sx + jx + 2, 300, 9, jc)
            cv.rect(sx + jx - 30, 226, sx + jx - 4, 240, WOOD_D)
            cv.ellipse(sx + jx - 17, 266, 11, 17, CREAM, 160)
        for j in range(3):
            cv.polygon([(sx + 22, 452 - j * 17), (sx + 96, 452 - j * 17),
                        (sx + 84, 436 - j * 17), (sx + 34, 436 - j * 17)],
                       (TEAL, CREAM, LANTERN_R)[j])
        cv.rrect(sx + 116, 404, sx + 168, 452, 8, GREEN_D)   # pickle jar
        cv.ellipse(sx + 142, 428, 15, 19, GREEN, 170)
    # hanging order tickets
    for tx in (258, 742):
        cv.thick_line([(tx, 44), (tx, 150)], 3, INK)
        for k in range(3):
            y0 = 92 + k * 56
            cv.rect(tx - 30, y0, tx + 30, y0 + 46, CREAM)
            cv.rect(tx - 30, y0, tx + 30, y0 + 8, RED)
            for ln in range(3):
                cv.rect(tx - 20, y0 + 16 + ln * 9, tx + 12 - ln * 7, y0 + 19 + ln * 9, (120, 96, 84))
    lantern(cv, 116, 176, LANTERN_R)
    lantern(cv, 908, 176, LANTERN_O)
    # big warm glow behind the chef
    for i in range(16, 0, -1):
        cv.ellipse(512, 470, 190 + i * 29, 200 + i * 28, GLOW, 8)

    # ------------------------------------------------- back four arms
    # 1: upper-left arm lifts a noodle strainer out of the pot steam
    tip_strainer = tentacle(cv, (392, 520), (238, 452), (196, 356), (252, 300))
    # 2: left arm works a ladle over the big pot
    tip_ladle = tentacle(cv, (372, 590), (214, 556), (196, 620), (292, 556))
    # 3: upper-right arm hoists chopsticks full of noodles
    tip_sticks = tentacle(cv, (636, 512), (790, 420), (838, 330), (772, 262))
    # 4: right arm pours from a kettle
    tip_kettle = tentacle(cv, (652, 592), (806, 574), (862, 640), (796, 618))

    # ---------------------------------------------------------- body
    cv.ellipse(512, 700, 196, 168, OCTO_D)            # lower body shade
    cv.ellipse(512, 686, 188, 162, OCTO)
    cv.polygon([(424, 612), (600, 612), (640, 790), (384, 790)], TEAL)   # apron
    cv.polygon([(424, 612), (600, 612), (612, 668), (412, 668)], TEAL_D)
    cv.rrect(472, 700, 552, 758, 10, TEAL_D)          # apron pocket
    cv.thick_line([(452, 606), (512, 656), (572, 606)], 13, WHITE)  # coat collar
    cv.ellipse(512, 408, 216, 208, OCTO_D)            # head shade rim
    cv.ellipse(512, 396, 208, 200, OCTO)
    cv.ellipse(440, 300, 96, 66, OCTO_L, 110)         # head sheen
    for sx, sy, sr in ((356, 348, 15), (382, 300, 10), (668, 330, 13),
                       (646, 282, 9), (330, 420, 9), (694, 412, 10)):
        cv.circle(sx, sy, sr, OCTO_D, 120)            # spots

    # face: focused, eyes flicked toward the serving side
    for ex in (440, 584):
        cv.ellipse(ex, 424, 44, 52, WHITE)
        cv.ellipse(ex, 424, 44, 52, INK, 0)
        cv.circle(ex + 13, 430, 21, INK)
        cv.circle(ex + 20, 421, 7.5, WHITE)
        cv.arc(ex, 424, 44, 52, math.pi * 1.08, math.pi * 1.92, 7, INK)
    cv.thick_line([(398, 356), (478, 376)], 15, INK)  # determined brows
    cv.thick_line([(626, 356), (546, 376)], 15, INK)
    cv.ellipse(378, 500, 34, 20, CHEEK, 165)          # cheeks
    cv.ellipse(646, 500, 34, 20, CHEEK, 165)
    cv.ellipse(512, 512, 27, 20, (122, 44, 44))       # small open mouth
    cv.ellipse(512, 521, 17, 9, (244, 130, 140))
    cv.arc(512, 496, 30, 22, 0.25, math.pi - 0.25, 6, INK)
    # flying sweat drops: the rush is real
    for dx, dy, s in ((292, 318, 1.0), (262, 386, 0.7)):
        cv.polygon([(dx, dy - 26 * s), (dx - 15 * s, dy + 12 * s),
                    (dx + 15 * s, dy + 12 * s)], (150, 214, 244))
        cv.circle(dx, dy + 12 * s, 15 * s, (150, 214, 244))
        cv.circle(dx - 5 * s, dy + 6 * s, 4.5 * s, WHITE, 200)

    # hachimaki headband with knot and flowing tails
    band = [(512 + 214 * math.cos(a), 396 + 202 * math.sin(a))
            for a in [math.pi + i * math.pi / 24 for i in range(25)]]
    band += [(512 + 196 * math.cos(a), 396 + 150 * math.sin(a))
             for a in [2 * math.pi - i * math.pi / 24 for i in range(25)]]
    cv.polygon(band, WHITE)
    cv.thick_line(band[:25], 6, INK)
    cv.circle(512, 252, 34, RED)
    cv.circle(512, 252, 34, INK, 0)
    cv.arc(512, 252, 34, 34, 0, 2 * math.pi, 5, (150, 30, 30))
    cv.polygon([(724, 282), (812, 252), (826, 302), (736, 322)], WHITE)   # tails
    cv.polygon([(716, 306), (796, 322), (782, 368), (708, 340)], (244, 236, 220))
    cv.thick_line([(724, 282), (812, 252), (826, 302)], 5, INK)
    cv.thick_line([(716, 306), (796, 322), (782, 368)], 5, INK)
    cv.thick_line([(786, 272), (792, 300)], 7, RED)
    cv.circle(722, 298, 23, WHITE)                    # knot over the tails
    cv.arc(722, 298, 23, 23, 0, 2 * math.pi, 5, INK)

    # --------------------------------------------------------- counter
    cv.polygon([(0, 768), (1024, 768), (1024, 1024), (0, 1024)], WOOD_D)
    cv.polygon([(0, 736), (1024, 736), (1024, 786), (0, 786)], WOOD_L)
    cv.rect(0, 780, W, 792, WOOD_D)
    for x in range(42, W, 118):
        cv.rect(x, 800, x + 4, 1024, (0, 0, 0), 46)
    cv.rect(0, 884, W, 892, (0, 0, 0), 40)
    for x in range(70, W, 118):                       # counter studs
        cv.circle(x, 838, 6, (70, 38, 26))

    # ---------------------------------------------- front four arms
    # (arm 5, the knife arm, is drawn after the pot so it stays visible)
    # 6: steadies the centre bowl while it is garnished
    tip_bowl = tentacle(cv, (452, 742), (392, 822), (408, 856), (462, 836), 30, 13)
    # 7: sprinkles spring onions over that bowl
    tip_sprinkle = tentacle(cv, (590, 716), (664, 778), (650, 700), (578, 678), 29, 13)
    # 8: serves a finished bowl out to the right-hand customer
    tip_serve = tentacle(cv, (624, 712), (786, 766), (858, 738), (868, 664), 30, 14)

    # ------------------------------------------------------------- pot
    cv.ellipse(238, 758, 118, 20, (40, 26, 24))       # burner shadow
    for fx in range(-70, 71, 24):                     # blue-orange flames
        cv.polygon([(238 + fx - 9, 756), (238 + fx + 9, 756), (238 + fx, 724)],
                   (248, 140, 52) if fx % 48 else (96, 170, 240))
    cv.polygon([(128, 618), (348, 618), (330, 748), (146, 748)], STEEL_D)
    cv.polygon([(140, 626), (336, 626), (322, 740), (154, 740)], STEEL)
    cv.ellipse(238, 618, 112, 30, STEEL_D)
    cv.ellipse(238, 616, 102, 25, BROTH)
    cv.ellipse(206, 610, 52, 13, BROTH_D, 150)
    for bx, by, br in ((188, 620, 9), (252, 606, 7), (292, 622, 11), (224, 628, 6)):
        cv.circle(bx, by, br, (255, 226, 160), 190)   # broth bubbles
    cv.arc(128, 664, 26, 34, math.pi * 0.5, math.pi * 1.5, 11, STEEL_D)
    cv.arc(348, 664, 26, 34, -math.pi * 0.5, math.pi * 0.5, 11, STEEL_D)
    steam(cv, 196, 586, 150, 30, 17)
    steam(cv, 282, 586, 118, 24, 14)
    # 5: chops spring onions on a board in front of the pot (lower left)
    tip_knife = tentacle(cv, (404, 706), (286, 776), (168, 792), (158, 716), 30, 13)

    # props in the back arms
    # strainer basket of noodles (arm 1)
    sx, sy = tip_strainer
    cv.thick_line([(sx, sy), (sx - 44, sy + 62)], 9, WOOD_D)
    cv.arc(sx - 78, sy + 62, 56, 44, 0, math.pi, 7, STEEL_D)
    for k in range(-3, 4):
        cv.thick_line([(sx - 78 + k * 15, sy + 62), (sx - 78 + k * 9, sy + 102)], 3.4, STEEL)
    cv.ellipse(sx - 78, sy + 58, 58, 17, NOODLE)
    for i in range(5):
        pts = [(sx - 118 + i * 20 + math.sin(j * 1.8 + i) * 5, sy + 66 + j * 9)
               for j in range(6)]
        cv.thick_line(pts, 4.4, NOODLE)
    steam(cv, sx - 78, sy + 40, 84, 18, 13)
    # ladle dripping broth back into the pot (arm 2)
    lx, ly = tip_ladle
    cv.thick_line([(lx, ly), (lx - 62, ly + 30)], 10, WOOD_D)
    cv.ellipse(lx - 82, ly + 40, 42, 19, STEEL_D)
    cv.ellipse(lx - 82, ly + 35, 35, 14, BROTH)
    cv.ellipse(lx - 94, ly + 31, 16, 6, (255, 226, 160), 200)
    for dx in (-18, 0, 18):
        cv.thick_line([(lx - 82 + dx, ly + 54), (lx - 82 + dx, ly + 96)], 5, BROTH)
        cv.circle(lx - 82 + dx, ly + 102, 5.5, BROTH)
    # chopsticks hoisting a noodle bundle (arm 3)
    kx, ky = tip_sticks
    cv.thick_line([(kx - 6, ky + 8), (kx + 96, ky - 66)], 8, WOOD_D)
    cv.thick_line([(kx + 8, ky + 16), (kx + 112, ky - 44)], 8, WOOD_D)
    for i in range(9):
        x0 = kx + 34 + i * 7
        pts = [(x0 + math.sin(j * 1.6 + i * 0.9) * 7, ky - 18 + j * 17) for j in range(9)]
        cv.thick_line(pts, 4.6, NOODLE)
    cv.ellipse(kx + 62, ky - 22, 40, 15, NOODLE)
    steam(cv, kx + 62, ky + 128, 70, 14, 11)
    # kettle pouring a thin stream (arm 4)
    tx, ty = tip_kettle
    cv.ellipse(tx + 34, ty - 26, 52, 46, (196, 84, 60))
    cv.ellipse(tx + 18, ty - 40, 26, 26, (232, 128, 92), 170)
    cv.polygon([(tx + 76, ty - 44), (tx + 122, ty - 8), (tx + 104, ty + 4),
                (tx + 66, ty - 18)], (176, 70, 52))
    cv.arc(tx + 34, ty - 66, 34, 26, math.pi, 2 * math.pi, 8, INK)
    cv.circle(tx + 34, ty - 76, 9, WOOD_D)
    cv.thick_line([(tx + 116, ty - 2), (tx + 104, ty + 96)], 5, (196, 228, 240))
    steam(cv, tx + 104, ty + 96, 66, 12, 10)

    # bowls and board on the counter
    bowl(cv, 512, 798, 1.06, steam_h=96)              # centre, being garnished
    bowl(cv, 884, 700, 0.82, steam_h=72)              # served bowl (arm 8)
    bowl(cv, 690, 812, 0.72, steam_h=60)
    # chopping board with spring onions (arm 5), front-left of the pot
    cv.rrect(52, 756, 292, 800, 12, (222, 178, 120))
    cv.rrect(52, 756, 292, 769, 8, (240, 202, 148))
    for i in range(14):
        gx = 84 + (i * 37) % 150
        gy = 774 + (i * 13) % 16
        cv.circle(gx, gy, 6, GREEN)
        cv.circle(gx, gy, 2.6, CREAM)
    for i in range(5):                                # onion stalks
        cv.thick_line([(222 + i * 6, 788), (272 + i * 4, 766 - i * 3)], 6, GREEN)
    nx, ny = tip_knife                                # knife mid-chop
    cv.polygon([(nx + 6, ny - 4), (nx + 98, ny + 40), (nx + 88, ny + 60),
                (nx, ny + 18)], STEEL)
    cv.thick_line([(nx + 10, ny + 2), (nx + 88, ny + 46)], 4, STEEL_D)
    cv.thick_line([(nx - 38, ny - 34), (nx + 8, ny - 2)], 14, WOOD_D)
    cv.circle(nx, ny, 14, OCTO)                       # tip gripping the handle
    for dx, dy in ((84, 74), (112, 58), (62, 92)):    # flying onion bits
        cv.circle(nx + dx, ny + dy, 5.5, GREEN)
    # garnish sprinkle falling from arm 7
    gx, gy = tip_sprinkle
    for i in range(12):
        cv.circle(gx - 34 + (i * 23) % 68, gy + 26 + (i * 17) % 52, 4.6, GREEN)
    cv.circle(gx, gy, 15, OCTO)                       # gripping tips over props
    cv.circle(tip_bowl[0], tip_bowl[1], 15, OCTO)
    cv.circle(tip_serve[0] - 6, tip_serve[1] + 34, 16, OCTO)
    # service bell + chopstick pot on the counter
    cv.ellipse(356, 806, 30, 19, (246, 196, 92))
    cv.rect(322, 804, 390, 812, WOOD_D)
    cv.circle(356, 784, 7, RED)
    cv.polygon([(648, 742), (696, 742), (690, 800), (654, 800)], RED)
    for i in range(5):
        cv.thick_line([(660 + i * 7, 744), (650 + i * 11, 692)], 5, WOOD_D)

    # motion splashes where broth and noodles are flying
    for dx, dy in ((150, 566), (330, 560), (806, 636), (640, 640)):
        for ang in (-0.9, -0.45, 0.0, 0.45):
            ex, ey = dx + 34 * math.sin(ang), dy - 34 * math.cos(ang)
            cv.thick_line([(dx + 12 * math.sin(ang), dy - 12 * math.cos(ang)), (ex, ey)],
                          3.6, (255, 226, 160), 170)
            cv.circle(ex, ey, 3.4, (255, 226, 160), 190)
    # painted plaque on the counter front
    cv.rrect(372, 896, 652, 972, 16, (70, 38, 28))
    cv.rrect(382, 904, 642, 964, 12, (250, 226, 178))
    cv.circle(424, 934, 21, RED)
    text(cv, "RAMEN", 462, 916, 5, RED)
    text(cv, "8!", 596, 916, 5, TEAL_D)

    # ------------------------------------------- customers (foreground)
    # cat, bottom-left, paws up waiting
    cv.circle(118, 952, 86, (66, 58, 84))
    cv.polygon([(52, 908), (66, 828), (116, 884)], (66, 58, 84))
    cv.polygon([(184, 908), (170, 828), (120, 884)], (66, 58, 84))
    cv.polygon([(66, 892), (74, 852), (102, 884)], (244, 150, 160))
    cv.polygon([(170, 892), (162, 852), (134, 884)], (244, 150, 160))
    cv.circle(188, 918, 27, (66, 58, 84))             # raised paw
    cv.circle(188, 918, 13, (244, 150, 160))
    # rabbit, bottom-right, ears up for the served bowl
    cv.ellipse(906, 952, 82, 80, (238, 226, 214))
    cv.ellipse(862, 806, 24, 86, (238, 226, 214))
    cv.ellipse(950, 806, 24, 86, (238, 226, 214))
    cv.ellipse(862, 812, 11, 62, (244, 170, 182))
    cv.ellipse(950, 812, 11, 62, (244, 170, 182))
    cv.circle(836, 916, 25, (238, 226, 214))
    # warm vignette to finish
    for i in range(9):
        cv.rect(0, i * 3, W, i * 3 + 2, (20, 10, 18), 26 - i * 3)
        cv.rect(0, H - i * 3 - 3, W, H - i * 3 - 1, (20, 10, 18), 26 - i * 3)


def encode_png(cv):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += cv.px[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def main():
    cv = Canvas()
    draw(cv)
    data = encode_png(cv)
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
    except OSError:
        out = os.path.join("output", "entry.png")
        os.makedirs("output", exist_ok=True)
    with open(out, "wb") as fh:
        fh.write(data)
    print(f"wrote {out}: {W}x{H}, {len(data)} bytes")


if __name__ == "__main__":
    main()
