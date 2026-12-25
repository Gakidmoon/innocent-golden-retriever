#!/usr/bin/env python3
"""Deterministic procedural family portrait: Grandma and her robot relatives."""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2
SW = SH = W * SS


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else int(v)


def hexc(h):
    h = h.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def mix(c1, c2, t):
    return tuple(clamp(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.buf = bytearray(SW * SH * 3)

    def blend(self, x, y, col, a=1.0):
        if x < 0 or y < 0 or x >= SW or y >= SH or a <= 0:
            return
        i = (y * SW + x) * 3
        b = self.buf
        if a >= 1:
            b[i], b[i + 1], b[i + 2] = col
        else:
            ia = 1 - a
            b[i] = clamp(b[i] * ia + col[0] * a)
            b[i + 1] = clamp(b[i + 1] * ia + col[1] * a)
            b[i + 2] = clamp(b[i + 2] * ia + col[2] * a)

    def box(self, x0, y0, x1, y1, col, a=1.0):
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(SW, int(x1)), min(SH, int(y1))
        if x1 <= x0 or y1 <= y0:
            return
        if a >= 1:
            row = bytes(col) * (x1 - x0)
            for y in range(y0, y1):
                i = (y * SW + x0) * 3
                self.buf[i:i + len(row)] = row
        else:
            for y in range(y0, y1):
                for x in range(x0, x1):
                    self.blend(x, y, col, a)

    def background(self, top, bottom, glow_col, gx, gy, gr):
        for y in range(SH):
            t = y / SH
            base = mix(top, bottom, t)
            for x in range(SW):
                d = math.hypot((x - gx) / gr, (y - gy) / gr)
                g = max(0.0, 1.0 - d)
                g = g * g * 0.55
                i = (y * SW + x) * 3
                c = mix(base, glow_col, g)
                self.buf[i], self.buf[i + 1], self.buf[i + 2] = c

    def ellipse(self, cx, cy, rx, ry, col, a=1.0, angle=0.0, outline=None, ow=0):
        ca, sa = math.cos(angle), math.sin(angle)
        rad = max(rx, ry) + ow + 2
        x0, x1 = max(0, int(cx - rad)), min(SW, int(cx + rad) + 1)
        y0, y1 = max(0, int(cy - rad)), min(SH, int(cy + rad) + 1)
        irx, iry = max(1e-6, rx - ow), max(1e-6, ry - ow)
        for y in range(y0, y1):
            dy = y - cy
            for x in range(x0, x1):
                dx = x - cx
                u = (dx * ca + dy * sa) / rx
                v = (-dx * sa + dy * ca) / ry
                d2 = u * u + v * v
                if d2 <= 1:
                    if outline is not None and ow > 0:
                        u2 = (dx * ca + dy * sa) / irx
                        v2 = (-dx * sa + dy * ca) / iry
                        if u2 * u2 + v2 * v2 < 1:
                            self.blend(x, y, col, a)
                        else:
                            self.blend(x, y, outline, a)
                    else:
                        self.blend(x, y, col, a)

    def rrect(self, x, y, w, h, r, col, a=1.0, outline=None, ow=0):
        r = min(r, w / 2, h / 2)
        x0, y0 = max(0, int(x - ow - 1)), max(0, int(y - ow - 1))
        x1, y1 = min(SW, int(x + w + ow + 2)), min(SH, int(y + h + ow + 2))
        for py in range(y0, y1):
            for px in range(x0, x1):
                qx = max(x + r - px, 0, px - (x + w - r))
                qy = max(y + r - py, 0, py - (y + h - r))
                d = math.hypot(qx, qy)
                if d <= r:
                    if outline is not None and ow > 0 and d > r - ow:
                        self.blend(px, py, outline, a)
                    else:
                        self.blend(px, py, col, a)

    def capsule(self, x1, y1, x2, y2, r, col, a=1.0, outline=None, ow=0):
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        pad = r + ow + 2
        x0, x1b = max(0, int(min(x1, x2) - pad)), min(SW, int(max(x1, x2) + pad) + 1)
        y0, y1b = max(0, int(min(y1, y2) - pad)), min(SH, int(max(y1, y2) + pad) + 1)
        for py in range(y0, y1b):
            for px in range(x0, x1b):
                t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2))
                d = math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))
                if d <= r:
                    if outline is not None and ow > 0 and d > r - ow:
                        self.blend(px, py, outline, a)
                    else:
                        self.blend(px, py, col, a)

    def poly(self, pts, col, a=1.0, outline=None, ow=0):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0, x1 = max(0, int(min(xs) - ow - 2)), min(SW, int(max(xs) + ow + 2) + 1)
        y0, y1 = max(0, int(min(ys) - ow - 2)), min(SH, int(max(ys) + ow + 2) + 1)
        n = len(pts)
        for py in range(y0, y1):
            for px in range(x0, x1):
                inside = False
                for i in range(n):
                    ax, ay = pts[i]
                    bx, by = pts[(i + 1) % n]
                    if (ay > py) != (by > py):
                        if px < ax + (py - ay) * (bx - ax) / (by - ay):
                            inside = not inside
                if inside:
                    edge = False
                    if outline is not None and ow > 0:
                        for i in range(n):
                            ax, ay = pts[i]
                            bx, by = pts[(i + 1) % n]
                            dx, dy = bx - ax, by - ay
                            L2 = dx * dx + dy * dy
                            t = 0 if L2 == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L2))
                            if math.hypot(px - ax - t * dx, py - ay - t * dy) <= ow:
                                edge = True
                                break
                    self.blend(px, py, outline if edge else col, a)

    def arc(self, cx, cy, r, a0, a1, w, col):
        steps = max(12, int(abs(a1 - a0) * r / 2))
        for i in range(steps + 1):
            t = a0 + (a1 - a0) * i / steps
            self.ellipse(cx + math.cos(t) * r, cy + math.sin(t) * r, w / 2, w / 2, col)

    def downsample_png(self, path):
        raw = bytearray()
        for y in range(H):
            raw.append(0)
            y0 = y * SS
            for x in range(W):
                x0 = x * SS
                r = g = b = 0
                for dy in range(SS):
                    for dx in range(SS):
                        i = ((y0 + dy) * SW + x0 + dx) * 3
                        r += self.buf[i]
                        g += self.buf[i + 1]
                        b += self.buf[i + 2]
                raw.extend((r // 4, g // 4, b // 4))

        def chunk(tag, data):
            return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)

        png = b'\x89PNG\r\n\x1a\n'
        png += chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0))
        png += chunk(b'IDAT', zlib.compress(bytes(raw), 9))
        png += chunk(b'IEND', b'')
        with open(path, 'wb') as f:
            f.write(png)


def S(v):
    return v * SS


WALL = hexc('#f6ead8')
WALL_D = hexc('#e2cbb0')
FLOOR = hexc('#d9b58e')
FLOOR_D = hexc('#b98e67')
SOFA = hexc('#7f9b84')
SOFA_D = hexc('#5d7a64')
SOFA_L = hexc('#a2bca4')
FLUFF = hexc('#fffaf0')
FLUFF_S = hexc('#e9dfd0')
FUR = hexc('#e6b667')
FUR_L = hexc('#f6d79b')
FUR_D = hexc('#c38e48')
FUR_R = hexc('#b97c3b')
NOSE = hexc('#3a2d29')
TONGUE = hexc('#eb8b91')
DARK = hexc('#3a322c')
COLLAR = hexc('#c9575f')
BRASS = hexc('#e7be68')
SPRING = hexc('#88959e')


def fluff(c, x, y, r, alpha=1.0):
    """A soft cloud of sofa stuffing with a few overlapping lobes."""
    lobes = [(-0.48, 0.06, 0.52), (0.46, 0.04, 0.5), (-0.14, -0.34, 0.55),
             (0.2, -0.28, 0.5), (0.0, 0.28, 0.52)]
    c.ellipse(S(x + 2), S(y + 4), S(r * 1.02), S(r * 0.88), FLUFF_S, alpha * 0.75)
    for dx, dy, rr in lobes:
        c.ellipse(S(x + dx * r), S(y + dy * r), S(r * rr), S(r * rr * 0.92), FLUFF, alpha)
    c.ellipse(S(x - r * 0.22), S(y - r * 0.32), S(r * 0.18), S(r * 0.13), hexc('#ffffff'), alpha * 0.8)


def draw_room(c):
    c.background(WALL, WALL_D, hexc('#fff8e6'), S(512), S(280), S(620))
    c.box(0, S(812), SW, SH, FLOOR)
    c.box(0, S(808), SW, S(818), FLOOR_D)
    # A quiet picture frame on the wall: the calm before the disaster
    c.rrect(S(104), S(128), S(116), S(132), S(6), hexc('#b88c65'), outline=hexc('#8c6849'), ow=S(4))
    c.rrect(S(116), S(140), S(92), S(108), S(3), hexc('#d9e6e0'))
    c.ellipse(S(162), S(196), S(28), S(28), hexc('#e4b7a0'), 0.75)
    # Soft rug
    c.ellipse(S(512), S(920), S(360), S(62), hexc('#caa27d'), 0.55)
    # Sofa frame and arms
    c.rrect(S(70), S(440), S(884), S(390), S(44), SOFA_D)
    c.rrect(S(96), S(460), S(832), S(310), S(34), SOFA)
    c.rrect(S(66), S(610), S(116), S(220), S(34), SOFA_D)
    c.rrect(S(842), S(610), S(116), S(220), S(34), SOFA_D)
    c.rrect(S(78), S(622), S(92), S(194), S(28), SOFA)
    c.rrect(S(854), S(622), S(92), S(194), S(28), SOFA)
    # Seat base, torn open on both sides of the dog
    c.rrect(S(150), S(724), S(724), S(106), S(22), SOFA_D)
    c.rrect(S(166), S(730), S(692), S(84), S(18), SOFA_L)
    # Torn cushion holes, jagged fabric edges and exposed stuffing
    for hx, hy, hw, hh in [(284, 762, 118, 62), (742, 762, 116, 62)]:
        c.ellipse(S(hx), S(hy), S(hw * 0.62), S(hh * 0.62), SOFA_D)
        # Torn fabric flap curling up from the ripped seam
        c.poly([(S(hx - hw * 0.74), S(hy + 6)), (S(hx - hw * 0.55), S(hy - hh * 0.72)),
                (S(hx - hw * 0.22), S(hy - hh * 0.34)), (S(hx + hw * 0.06), S(hy - hh * 0.8)),
                (S(hx + hw * 0.28), S(hy - hh * 0.3)), (S(hx + hw * 0.72), S(hy + 8)),
                (S(hx + hw * 0.4), S(hy + hh * 0.5)), (S(hx), S(hy + hh * 0.64)),
                (S(hx - hw * 0.4), S(hy + hh * 0.48))], SOFA_L, outline=SOFA_D, ow=S(3))
        # Bursting stuffing pouring out of the tear
        fluff(c, hx - 26, hy - 4, 26)
        fluff(c, hx + 14, hy - 18, 24)
        fluff(c, hx + 36, hy + 4, 18)
        c.capsule(S(hx - 18), S(hy + 4), S(hx - 8), S(hy - 16), S(3), SPRING)
        c.capsule(S(hx - 8), S(hy - 16), S(hx + 4), S(hy + 6), S(3), SPRING)
        c.capsule(S(hx + 4), S(hy + 6), S(hx + 16), S(hy - 12), S(3), SPRING)
    # A cushion flung sideways on the right armrest, seam split
    c.ellipse(S(876), S(580), S(72), S(56), SOFA_L, angle=-0.35, outline=SOFA_D, ow=S(4))
    c.capsule(S(848), S(552), S(902), S(598), S(4), SOFA_D)
    fluff(c, 898, 592, 30)
    # A lost button
    c.ellipse(S(196), S(884), S(10), S(10), hexc('#e9d3ae'), outline=SOFA_D, ow=S(2))
    c.ellipse(S(192), S(880), S(2), S(2), SOFA_D)
    c.ellipse(S(200), S(888), S(2), S(2), SOFA_D)


def draw_dog(c):
    """A proudly upright golden retriever with a transparently innocent look."""
    cx = 512
    # Tail wagging behind, visible to the right
    c.capsule(S(600), S(770), S(666), S(690), S(22), FUR, outline=FUR_D, ow=S(3))
    c.capsule(S(666), S(690), S(692), S(642), S(16), FUR_L, outline=FUR_D, ow=S(3))
    # Haunches and straight proud sitting body
    c.ellipse(S(cx - 78), S(738), S(72), S(88), FUR, outline=FUR_D, ow=S(3))
    c.ellipse(S(cx + 78), S(738), S(72), S(88), FUR, outline=FUR_D, ow=S(3))
    c.ellipse(S(cx), S(668), S(112), S(148), FUR, outline=FUR_D, ow=S(4))
    c.ellipse(S(cx), S(664), S(68), S(112), FUR_L)
    # Fluffy chest bib
    c.ellipse(S(cx), S(626), S(58), S(72), FUR_L, 0.85)
    # Straight front legs and tidy paws, planted in the wreckage
    for sx in (-1, 1):
        c.capsule(S(cx + sx * 54), S(690), S(cx + sx * 52), S(810), S(26), FUR, outline=FUR_D, ow=S(3))
        c.ellipse(S(cx + sx * 52), S(822), S(34), S(20), FUR_L, outline=FUR_D, ow=S(3))
        for k in (-1, 0, 1):
            c.capsule(S(cx + sx * 52 + k * 12), S(822), S(cx + sx * 52 + k * 12), S(834), S(2.5), FUR_R)
    # A telltale torn fabric corner still clutched under the right paw
    c.poly([(S(548), S(818)), (S(592), S(806)), (S(578), S(846)), (S(540), S(836))], SOFA_L, outline=SOFA_D, ow=S(2))
    # Red collar with brass tag
    c.rrect(S(cx - 76), S(540), S(152), S(30), S(14), COLLAR, outline=hexc('#9e3e46'), ow=S(3))
    c.ellipse(S(cx), S(578), S(15), S(15), BRASS, outline=hexc('#b58d3f'), ow=S(3))
    # Neck
    c.ellipse(S(cx), S(512), S(76), S(74), FUR, outline=FUR_D, ow=S(3))
    # Long floppy golden ears
    c.ellipse(S(cx - 100), S(444), S(38), S(94), FUR_R, angle=0.2, outline=FUR_D, ow=S(3))
    c.ellipse(S(cx + 100), S(444), S(38), S(94), FUR_R, angle=-0.2, outline=FUR_D, ow=S(3))
    # Head, lifted a little in feigned innocence
    c.ellipse(S(cx), S(418), S(100), S(96), FUR, outline=FUR_D, ow=S(4))
    c.ellipse(S(cx), S(442), S(60), S(54), FUR_L)
    # Eyebrows raised way up: the classic innocent-dog look
    c.ellipse(S(cx - 42), S(360), S(23), S(8), FUR_L, angle=-0.3)
    c.ellipse(S(cx + 42), S(358), S(23), S(8), FUR_L, angle=0.28)
    # Big dark eyes deliberately glancing up and away, as if whistling
    for sx in (-1, 1):
        c.ellipse(S(cx + sx * 44), S(402), S(20), S(23), hexc('#fff8ea'), outline=FUR_D, ow=S(2))
        c.ellipse(S(cx + sx * 44 + 6), S(392), S(13), S(15), NOSE)
        c.ellipse(S(cx + sx * 44 + 2), S(386), S(4.5), S(5), hexc('#ffffff'))
        c.ellipse(S(cx + sx * 44 + 10), S(398), S(3), S(3), hexc('#ffffff'), 0.7)
    # Muzzle and glossy black nose
    c.ellipse(S(cx), S(458), S(48), S(36), FUR_L)
    c.ellipse(S(cx), S(442), S(24), S(17), NOSE)
    c.ellipse(S(cx - 7), S(437), S(6), S(4), hexc('#7a6a64'), 0.8)
    # Closed, smugly content smile
    c.arc(S(cx - 17), S(462), 16, 0.15, math.pi * 0.85, S(4), NOSE)
    c.arc(S(cx + 17), S(462), 16, 0.15, math.pi * 0.85, S(4), NOSE)
    c.ellipse(S(cx), S(478), S(12), S(8), TONGUE)
    # A single tuft of sofa fluff stuck on top of his head (the giveaway)
    fluff(c, cx + 30, 324, 22)
    # One more tuft caught on the whisker side
    fluff(c, cx - 74, 474, 13)


def draw_explosion(c):
    """Cotton fluff bursting outward in a frozen comic halo around the dog."""
    tufts = [
        (204, 486, 34), (156, 560, 26), (186, 648, 30), (232, 706, 24),
        (132, 730, 22), (274, 548, 20), (314, 486, 16), (352, 818, 26),
        (260, 872, 28), (166, 896, 20), (392, 892, 18),
        (820, 488, 34), (868, 560, 26), (840, 650, 30), (796, 704, 24),
        (896, 724, 22), (752, 542, 20), (710, 486, 16),
        (676, 830, 26), (766, 880, 28), (864, 896, 20), (632, 898, 18),
        (426, 330, 15), (614, 316, 16), (492, 258, 14), (350, 380, 12),
        (690, 376, 13), (222, 404, 18), (804, 408, 18),
    ]
    for x, y, r in tufts:
        fluff(c, x, y, r)
    # Wispy flying fibers for motion
    for x1, y1, x2, y2 in [(174, 520, 146, 492), (852, 522, 886, 490),
                           (292, 826, 258, 858), (730, 828, 768, 858),
                           (390, 294, 372, 268), (652, 292, 676, 266)]:
        c.capsule(S(x1), S(y1), S(x2), S(y2), S(3), FLUFF_S)


def main():
    c = Canvas()
    draw_room(c)
    draw_dog(c)
    draw_explosion(c)
    dest = '/output/entry.png'
    try:
        os.makedirs('/output', exist_ok=True)
        c.downsample_png(dest)
    except OSError:
        dest = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'entry.png')
        c.downsample_png(dest)


if __name__ == '__main__':
    main()


