"""Seven animated, original, Chandigarh-inspired backgrounds (1080x1920), drawn with skia vector shapes.

Each Scene bakes its parallax layers once into tiles (period P) and draws animated 'life' on top every frame.
Scene.draw(canvas, t, scroll) paints everything that sits behind Simran; Scene.front() paints in front of her.
"""
import math
import random

import skia

from character import PLUM, PINK, GOLD, TEAL, CREAM, INK, col, fill, line, rect, oval, lerp

W, H, P = 1080, 1920, 2160
BS = 1.5                       # bake scale: tiles are sharper when the camera pushes in
SMP = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)
HY = 1010                      # horizon / ground top
GREEN, GREEN_D, GREEN_L = "#139A78", "#0B6E5A", "#4CC9A0"
SAND, BRICK, STONE = "#F2D4B0", "#B8452F", "#C79B72"


def mix(a, b, k):
    a, b = a.lstrip("#"), b.lstrip("#")
    return "#" + "".join("%02X" % round(int(a[i:i + 2], 16) * (1 - k) + int(b[i:i + 2], 16) * k) for i in (0, 2, 4))


def grad(c, r, stops, vertical=True):
    cols = [col(s[1]) for s in stops]
    pos = [s[0] for s in stops]
    pts = [(r.left(), r.top()), (r.left(), r.bottom())] if vertical else [(r.left(), r.top()), (r.right(), r.top())]
    p = skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(pts, cols, pos))
    c.drawRect(r, p)


def rr(c, x, y, w, h, r, color, a=255):
    c.drawRRect(skia.RRect.MakeRectXY(rect(x, y, x + w, y + h), r, r), fill(color, a))


def poly(c, pts, color, a=255):
    p = skia.Path()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    p.close()
    c.drawPath(p, fill(color, a))


def ridge(c, base, amps, color, seed, bottom=H, a=255):
    rnd = random.Random(seed)
    ph = [rnd.random() * 6.28 for _ in amps]
    p = skia.Path()
    p.moveTo(0, bottom)
    for x in range(0, P + 21, 20):
        y = base - sum(am * math.sin(2 * math.pi * k * x / P + f) for (am, k), f in zip(amps, ph))
        p.lineTo(x, y)
    p.lineTo(P, bottom)
    p.close()
    c.drawPath(p, fill(color, a))


def rep(c, x, fn):
    """Draw fn(c) translated to x, and again at x-P so items cross the tile seam."""
    for dx in (x, x - P):
        c.save()
        c.translate(dx, 0)
        fn(c)
        c.restore()


def tree(c, x, y, h, leaf, trunk, seed=0, w=1.0):
    rnd = random.Random(seed)
    c.drawRect(rect(x - h * .035, y - h * .5, x + h * .035, y), fill(trunk))
    for i in range(7):
        a = rnd.random() * 6.28
        d = rnd.random() * h * .17 * w
        r = h * (.17 + rnd.random() * .07) * w
        oval(c, x + math.cos(a) * d * 1.5, y - h * .66 + math.sin(a) * d, r, r * .92, fill(mix(leaf, "#000000", .12 * rnd.random()) if i % 3 else leaf))
    oval(c, x - h * .06, y - h * .74, h * .12 * w, h * .08, fill(mix(leaf, "#FFFFFF", .18), 140))


def cloud(c, x, y, s, a=200, color=CREAM):
    for dx, dy, r in ((0, 0, 42), (40, -14, 52), (88, 0, 40), (44, 10, 40)):
        oval(c, x + dx * s, y + dy * s, r * s * 1.2, r * s * .62, fill(color, a))


def bird(c, x, y, s, t, ph, color=INK):
    f = math.sin(t * 9 + ph)
    p = skia.Path()
    p.moveTo(x - 16 * s, y - 8 * s * f)
    p.quadTo(x - 7 * s, y - 14 * s * (f + .3), x, y)
    p.quadTo(x + 7 * s, y - 14 * s * (f + .3), x + 16 * s, y - 8 * s * f)
    c.drawPath(p, line(color, 3 * s))


def walker(c, x, y, s, t, ph, body, skin="#E7A27B", pack=None, hair=INK):
    """Small flat passer-by (anonymous silhouette-style figure)."""
    k = math.sin(t * 7 + ph)
    c.save()
    c.translate(x, y + -2 * s * abs(k))
    c.scale(s, s)
    c.drawLine(-7, -60, -7 + 12 * k, -2, line(mix(body, "#000000", .35), 12))
    c.drawLine(7, -60, 7 - 12 * k, -2, line(mix(body, "#000000", .35), 12))
    rr(c, -19, -124, 38, 70, 16, body)
    c.drawLine(-19, -112, -22 - 8 * k, -68, line(body, 10))
    c.drawLine(19, -112, 22 + 8 * k, -68, line(body, 10))
    c.drawCircle(0, -146, 17, fill(skin))
    oval(c, 0, -153, 18, 13, fill(hair))
    if pack:
        rr(c, -27, -118, 16, 40, 7, pack)
    c.restore()


def sitter(c, x, y, s, body, hair=INK, skin="#E7A27B"):
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    rr(c, -18, -80, 36, 60, 14, body)
    c.drawCircle(0, -100, 16, fill(skin))
    oval(c, 0, -107, 17, 12, fill(hair))
    c.restore()


def lamp(c, x, y, h, color=INK, glow=GOLD):
    c.drawRect(rect(x - 4, y - h, x + 4, y), fill(color))
    c.drawRect(rect(x - 12, y - 8, x + 12, y), fill(color))
    c.drawCircle(x, y - h - 12, 16, fill(glow))
    c.drawCircle(x, y - h - 12, 30, fill(glow, 60))


class Scene:
    name = ""
    sky_top, sky_bot = PLUM, PINK
    layers = ()                  # [(parallax, fn(c))] back to front

    def __init__(self, font):
        self.font = font
        self.imgs = []
        for par, fn in self.layers_list():
            s = skia.Surface(int(P * BS), int(H * BS))
            s.getCanvas().scale(BS, BS)
            fn(s.getCanvas())
            self.imgs.append((par, s.makeImageSnapshot()))

    def layers_list(self):
        return []

    def sky(self, c, t):
        grad(c, rect(0, 0, W, HY + 40), [(0, self.sky_top), (1, self.sky_bot)])

    def live(self, i, c, t, off):
        pass

    def front(self, c, t, scroll):
        pass

    @staticmethod
    def sx(x, off):
        v = (x - off) % P
        return v - P if v > W + 300 else v

    def draw(self, c, t, scroll):
        self.sky(c, t)
        for i, (par, img) in enumerate(self.imgs):
            off = (scroll * par) % P
            c.save()
            c.scale(1 / BS, 1 / BS)
            c.drawImage(img, -off * BS, 0, SMP)
            c.drawImage(img, (P - off) * BS, 0, SMP)
            c.restore()
            self.live(i, c, t, scroll * par)


def ground(c, top, base, edge, stripe, perspective=60, step=170):
    """Paved ground: gradient plus slanted joints and horizontal courses."""
    grad(c, rect(0, top, P, H), [(0, base), (1, mix(base, "#000000", .22))])
    c.drawRect(rect(0, top, P, top + 8), fill(edge))
    for i, y in enumerate((top + 70, top + 190, top + 360, top + 600)):
        c.drawRect(rect(0, y, P, y + 3 + i), fill(stripe, 90))
    for x in range(0, P, step):
        for (y0, y1) in ((top + 8, top + 70), (top + 70, top + 190), (top + 190, top + 360), (top + 360, top + 600), (top + 600, H)):
            sl0, sl1 = (y0 - top) / 600 * perspective, (y1 - top) / 600 * perspective
            c.drawLine(x - sl0, y0, x - sl1, y1, line(stripe, 3, 80))


# ============================================================== 1. Sukhna Lake
class Sukhna(Scene):
    name = "Sukhna Lake"
    sky_top, sky_bot = "#3A1B58", "#FFB86B"

    def layers_list(self):
        def hills(c):
            ridge(c, 800, [(55, 2), (22, 5), (10, 11)], "#7A4C94", 3)
            ridge(c, 870, [(40, 3), (16, 7), (8, 13)], "#53307A", 8)
            grad(c, rect(0, 820, P, 960), [(0, "#FF9F7A00"), (1, "#FFC38A90")])

        def lake(c):
            grad(c, rect(0, 925, P, 1085), [(0, "#FFB27A"), (.4, "#C76FA3"), (1, "#6A3C9A")])
            for i in range(34):
                rnd = random.Random(i)
                x, y = rnd.random() * P, 940 + rnd.random() * 130
                c.drawRect(rect(x, y, x + 40 + rnd.random() * 120, y + 3), fill(CREAM, 70))
            def shore(c):
                for x in range(0, P, 130):
                    tree(c, x + 40, 934, 90 + (x * 7 % 40), "#2D3F7A", "#2D3F7A", x)
            shore(c)
            c.drawRect(rect(0, 926, P, 936), fill("#2D3F7A"))

        def prom(c):
            for x in range(0, P, 430):
                rep(c, x + 90, lambda c, x=x: tree(c, 0, HY + 20, 360 + (x % 3) * 30, "#127A72", "#4A2A36", x, 1.05))
            for x in range(0, P, 360):
                rep(c, x + 220, lambda c: lamp(c, 0, HY + 40, 210, "#3C2A52", GOLD))
            c.drawRect(rect(0, HY + 18, P, HY + 30), fill(CREAM))
            for x in range(0, P, 54):
                c.drawRect(rect(x, HY + 30, x + 12, HY + 90), fill(CREAM, 235))
            c.drawRect(rect(0, HY + 88, P, HY + 100), fill(CREAM))

        def gr(c):
            ground(c, HY + 100, "#F6C8A6", "#FFE3C9", "#B97B6A", 90, 200)
            for x in range(0, P, 600):
                rr(c, x + 120, HY + 130, 200, 20, 6, "#FFB000", 120)

        return [(.04, hills), (.12, lake), (.45, prom), (1.0, gr)]

    def sky(self, c, t):
        super().sky(c, t)
        c.drawCircle(640, 860, 230, fill(CREAM, 50))
        c.drawCircle(640, 860, 150, fill(CREAM, 90))
        c.drawCircle(640, 860, 96, fill("#FFE9A8"))
        for i, (x, y, s) in enumerate(((120, 330, 1.2), (700, 470, 1.6), (880, 280, .9), (300, 620, 1.0))):
            cloud(c, (x + t * (8 + i * 3)) % 1500 - 200, y, s, 150, mix(CREAM, PINK, .35))
        for i in range(4):
            bird(c, (t * (60 + 15 * i) + i * 300) % 1400 - 150, 400 + i * 70 + 20 * math.sin(t + i), 1 + i * .15, t, i)

    def live(self, i, c, t, off):
        if i == 1:
            for k in range(14):
                y = 950 + (k * 53 % 120)
                a = 70 + 60 * math.sin(t * 2 + k)
                x = 640 + 90 * math.sin(k * 2.1) + 14 * math.sin(t * 1.5 + k)
                c.drawRect(rect(x - 60 + k * 3, y, x + 60 - k * 3, y + 3), fill(CREAM, int(max(10, a))))
            for bx, scale in ((300, 1.0), (1500, .8), (900, .65)):
                x = self.sx(bx + t * 12, off)
                y = 985 + 6 * math.sin(t * 1.4 + bx)
                self.boat(c, x, y, scale)

    def boat(self, c, x, y, s):
        c.save()
        c.translate(x, y)
        c.scale(s, s)
        c.rotate(2 * math.sin(x * .01))
        p = skia.Path()
        p.moveTo(-70, -6)
        p.lineTo(70, -6)
        p.lineTo(52, 22)
        p.lineTo(-52, 22)
        p.close()
        c.drawPath(p, fill(PINK))
        c.drawRect(rect(-70, -8, 70, 0), fill(CREAM))
        c.drawLine(-40, -6, -40, -52, line(INK, 4))
        c.drawLine(40, -6, 40, -52, line(INK, 4))
        c.drawPath(skia.Path().moveTo(-56, -52).quadTo(0, -78, 56, -52).lineTo(56, -46).lineTo(-56, -46).close(), fill(GOLD))
        c.drawRect(rect(-60, 24, 60, 30), fill(CREAM, 80))
        c.restore()


# ============================================================== 2. Rock Garden
class RockGarden(Scene):
    name = "Rock Garden"
    sky_top, sky_bot = "#7BD0C8", "#FFE8C4"

    def rock_wall(self, c, y0, y1, base, seed, tone=.2):
        rnd = random.Random(seed)
        grad(c, rect(0, y0, P, y1), [(0, base), (1, mix(base, "#000000", .2))])
        x = 0
        while x < P:
            w = 50 + rnd.random() * 70
            y = y0 + rnd.random() * 20
            while y < y1:
                h = 40 + rnd.random() * 60
                cc = mix(base, "#FFFFFF" if rnd.random() < .5 else "#000000", rnd.random() * tone)
                p = skia.Path()
                pts = [(x + rnd.random() * 8, y + rnd.random() * 8), (x + w - rnd.random() * 8, y + rnd.random() * 10),
                       (x + w - rnd.random() * 8, y + h - rnd.random() * 8), (x + rnd.random() * 10, y + h - rnd.random() * 8)]
                p.moveTo(*pts[0])
                for q in pts[1:]:
                    p.lineTo(*q)
                p.close()
                c.drawPath(p, fill(cc))
                if rnd.random() < .22:
                    c.drawCircle(x + w * .5, y + h * .5, 5 + rnd.random() * 4, fill(rnd.choice([PINK, TEAL, GOLD, CREAM])))
                y += h
            x += w

    def figure(self, c, x, y, s, seed):
        rnd = random.Random(seed)
        pal = [PINK, TEAL, GOLD, CREAM, "#7B3FA0"]
        c.save()
        c.translate(x, y)
        c.scale(s, s)
        body = skia.Path()
        body.moveTo(-34, 0)
        body.quadTo(-26, -120, -18, -150)
        body.lineTo(18, -150)
        body.quadTo(26, -120, 34, 0)
        body.close()
        c.drawPath(body, fill(rnd.choice(pal)))
        c.save()
        c.clipPath(body, doAntiAlias=True)
        for i in range(18):
            c.drawCircle(-24 + rnd.random() * 48, -rnd.random() * 150, 4 + rnd.random() * 5, fill(rnd.choice(pal)))
        c.restore()
        oval(c, 0, -178, 26, 30, fill(rnd.choice(pal)))
        for i in range(8):
            c.drawCircle(-18 + rnd.random() * 36, -178 + rnd.random() * 48 - 24, 4, fill(rnd.choice(pal)))
        c.drawCircle(-8, -184, 3, fill(INK))
        c.drawCircle(8, -184, 3, fill(INK))
        c.drawLine(-24, -120, -50, -70, line(rnd.choice(pal), 10))
        c.drawLine(24, -120, 50, -70, line(rnd.choice(pal), 10))
        c.restore()

    def layers_list(self):
        def far(c):
            ridge(c, 850, [(40, 3), (18, 8)], "#1E8F7A", 1)
            for x in range(0, P, 200):
                tree(c, x + 60, 920, 280 + (x % 5) * 20, "#127A5A", "#4A2A36", x)
            c.drawRect(rect(0, 915, P, H), fill("#6E4A3A"))

        def mid(c):
            self.rock_wall(c, 800, HY + 30, "#B9724A", 5)
            for x in (260, 1180, 1900):
                def arch(c, x=x):
                    p = skia.Path()
                    p.moveTo(-150, HY + 30)
                    p.lineTo(-150, 880)
                    p.quadTo(-150, 700, 0, 700)
                    p.quadTo(150, 700, 150, 880)
                    p.lineTo(150, HY + 30)
                    p.lineTo(100, HY + 30)
                    p.lineTo(100, 900)
                    p.quadTo(100, 760, 0, 760)
                    p.quadTo(-100, 760, -100, 900)
                    p.lineTo(-100, HY + 30)
                    p.close()
                    c.drawPath(p, fill("#8E4E36"))
                    inner = skia.Path()
                    inner.moveTo(-100, HY + 30)
                    inner.lineTo(-100, 900)
                    inner.quadTo(-100, 760, 0, 760)
                    inner.quadTo(100, 760, 100, 900)
                    inner.lineTo(100, HY + 30)
                    inner.close()
                    grad(c, rect(-100, 760, 100, HY + 30), [(0, "#2D1A40"), (1, "#7A4A6A")])
                    c.drawPath(inner, fill("#2D1A40", 0))
                    rnd = random.Random(x)
                    for i in range(34):
                        a = rnd.random() * math.pi
                        r = 112 + rnd.random() * 28
                        c.drawCircle(math.cos(a) * r * 1.1, 900 - math.sin(a) * (r + 110), 4 + rnd.random() * 4, fill(rnd.choice([PINK, TEAL, GOLD, CREAM])))
                rep(c, x, arch)

        def near(c):
            for x in range(0, P, 340):
                self.figure(c, x + 120, HY + 80, 1.0 + (x % 3) * .08, x)
            self.rock_wall(c, HY + 60, HY + 130, "#9A5A3C", 7)

        def gr(c):
            ground(c, HY + 130, "#D8A878", "#F2CB9C", "#8A5A3A", 50, 150)
            rnd = random.Random(11)
            for i in range(140):
                x, y = rnd.random() * P, HY + 150 + rnd.random() * 780
                c.drawCircle(x, y, 3 + rnd.random() * 4, fill(rnd.choice([PINK, TEAL, GOLD, CREAM]), 160))

        return [(.05, far), (.3, mid), (.7, near), (1.0, gr)]

    def sky(self, c, t):
        super().sky(c, t)
        for i, (x, y, s) in enumerate(((120, 300, 1.3), (760, 420, 1.0))):
            cloud(c, (x + t * 6 * (i + 1)) % 1500 - 200, y, s, 190)
        for i in range(3):
            bird(c, (t * 70 + i * 420) % 1400 - 150, 480 + i * 60 + 14 * math.sin(t + i), 1, t, i)

    def live(self, i, c, t, off):
        if i == 1:
            x = self.sx(640, off)
            if -200 < x < W + 200:
                grad(c, rect(x - 55, 800, x + 55, HY + 30), [(0, "#A8F0EC"), (1, "#32B8B0")])
                for k in range(16):
                    yy = 800 + ((t * 260 + k * 38) % 260) * 0.85
                    c.drawRect(rect(x - 48 + (k * 31 % 90), yy, x - 42 + (k * 31 % 90), yy + 40), fill(CREAM, 190))
                c.drawRect(rect(x - 70, HY + 20, x + 70, HY + 30), fill(CREAM, 120))
        if i == 2:
            for k, bx in enumerate((140, 560, 1000, 1540)):
                x = self.sx(bx + 20 * math.sin(t + k) * 0, off)
                oval(c, x, HY + 52, 40, 6, fill(INK, 40))


# ============================================================== 3. Sector 17 plaza
class Plaza(Scene):
    name = "Sector 17 Plaza"
    sky_top, sky_bot = "#58C9D0", "#FFF0D4"

    def block(self, c, x, y, w, h, color, seed, signs=True):
        grad(c, rect(x, y, x + w, y + h), [(0, color), (1, mix(color, "#000000", .16))], True)
        c.drawRect(rect(x - 14, y - 16, x + w + 14, y + 6), fill(mix(color, "#FFFFFF", .3)))
        rnd = random.Random(seed)
        cols = max(2, int(w // 64))
        for r in range(int(h // 90)):
            for k in range(cols):
                wx = x + 18 + k * (w - 36) / cols
                ww = (w - 36) / cols - 10
                c.drawRect(rect(wx, y + 26 + r * 90, wx + ww, y + 90 + r * 90 - 18), fill("#2B4A6A", 210))
                c.drawRect(rect(wx, y + 26 + r * 90, wx + ww, y + 34 + r * 90), fill(mix(color, "#FFFFFF", .45)))
                for s in range(2):
                    c.drawRect(rect(wx + ww * (s + 1) / 3, y + 26 + r * 90, wx + ww * (s + 1) / 3 + 3, y + 72 + r * 90), fill(mix(color, "#FFFFFF", .45)))
        return rnd

    def layers_list(self):
        def far(c):
            ridge(c, 900, [(25, 3), (10, 9)], "#8FC6C8", 2)
            for x in range(0, P, 260):
                self.block(c, x, 640 + (x * 3 % 90), 200, 400, mix(SAND, TEAL, .15), x)

        def mid(c):
            cs = [SAND, "#E9B89A", "#F4DCC0", "#D8A98A", SAND, "#EFC9A8"]
            x = 0
            for i, w in enumerate((330, 280, 350, 300, 330, 270, 300)):
                x0 = x
                self.block(c, x0, 560 + (i * 41 % 70), w, HY - 560 - (i * 41 % 70) + 10, cs[i % len(cs)], i)
                x += w + 12
            # shop fascia boards (blank, generic icons only)
            x = 0
            for i, w in enumerate((330, 280, 350, 300, 330, 270, 300)):
                bc = [PINK, TEAL, GOLD, PLUM][i % 4]
                rr(c, x + 20, HY - 118, w - 40, 62, 10, bc)
                ic = x + w / 2
                if i % 4 == 0:
                    rr(c, ic - 20, HY - 106, 40, 38, 6, CREAM)
                    c.drawArc(rect(ic - 14, HY - 124, ic + 14, HY - 96), 180, 180, False, line(CREAM, 4))
                elif i % 4 == 1:
                    rr(c, ic - 18, HY - 106, 30, 34, 6, CREAM)
                    c.drawArc(rect(ic + 4, HY - 102, ic + 24, HY - 80), -90, 180, False, line(CREAM, 4))
                elif i % 4 == 2:
                    c.drawCircle(ic, HY - 87, 18, fill(CREAM))
                    c.drawCircle(ic, HY - 87, 8, fill(bc))
                else:
                    poly(c, [(ic - 22, HY - 70), (ic, HY - 108), (ic + 22, HY - 70)], CREAM)
                x += w + 12
            c.drawRect(rect(0, HY - 50, P, HY + 20), fill("#E6C7A4"))
            for k in range(0, P, 90):
                c.drawRect(rect(k + 10, HY - 50, k + 40, HY + 20), fill("#C99F7C"))

        def near(c):
            for x in range(0, P, 540):
                def bench(c, x=x):
                    rr(c, x + 80, HY + 80, 150, 12, 5, "#6B3F2E")
                    rr(c, x + 80, HY + 50, 150, 10, 5, "#6B3F2E")
                    c.drawRect(rect(x + 92, HY + 92, x + 100, HY + 124), fill(INK))
                    c.drawRect(rect(x + 210, HY + 92, x + 218, HY + 124), fill(INK))
                rep(c, 0, bench)
            for x in range(0, P, 360):
                rep(c, x + 250, lambda c: lamp(c, 0, HY + 72, 190, "#2D3A5A", GOLD))

        def gr(c):
            ground(c, HY + 20, "#E9C9A6", "#F7DFC2", "#B98866", 120, 150)
            for x in range(0, P, 300):
                for y in range(HY + 100, H, 120):
                    if ((x // 300) + (y // 120)) % 2 == 0:
                        c.drawRect(rect(x, y, x + 300, y + 120), fill("#B98866", 28))

        return [(.05, far), (.22, mid), (.55, near), (1.0, gr)]

    def sky(self, c, t):
        super().sky(c, t)
        for i, (x, y, s) in enumerate(((100, 300, 1.2), (650, 430, 1.5), (900, 260, .8))):
            cloud(c, (x + t * 7 * (i + 1)) % 1500 - 200, y, s, 200)
        for i in range(3):
            bird(c, (t * 80 + i * 380) % 1400 - 150, 450 + i * 50 + 12 * math.sin(t + i), 1, t, i)

    def live(self, i, c, t, off):
        if i == 2:
            fx = self.sx(840, off)
            if -300 < fx < W + 300:
                self.fountain(c, fx, HY + 98, t)
            for k, (wx, body) in enumerate(((300, PLUM), (1100, TEAL), (1700, PINK))):
                x = self.sx(wx + t * 26 * (1 if k % 2 == 0 else -1), off)
                walker(c, x, HY + 104 + k * 6, .5, t, k, body, pack=GOLD if k == 1 else None)
        if i == 1:
            for k in range(8):
                x = self.sx(220 + k * 270 + 40 * math.sin(t * .5 + k), off)
                if k % 2:
                    sitter(c, x, HY + 16, .4, [PINK, TEAL, GOLD][k % 3])

    def fountain(self, c, x, y, t):
        oval(c, x, y, 190, 34, fill("#B98866"))
        oval(c, x, y - 6, 172, 28, fill(TEAL))
        oval(c, x, y - 8, 150, 20, fill("#7FE0D8"))
        c.drawRect(rect(x - 12, y - 120, x + 12, y - 8), fill("#C99F7C"))
        oval(c, x, y - 120, 60, 10, fill("#B98866"))
        for k in range(9):
            a = -math.pi / 2 + (k - 4) * .22
            for j in range(14):
                u = (j / 14 + t * 1.1 + k * .13) % 1
                px = x + math.cos(a) * u * 150 * abs(math.sin(a + 1.57) + .3) * .9
                py = y - 120 - math.sin(a) * u * 190 * (1 - u) * 1.0 - u * 0 + u * u * 150
                c.drawCircle(px, py, 4, fill("#E8FFFC", int(200 * (1 - u * .6))))
        for k in range(5):
            r = ((t * .6 + k * .2) % 1)
            c.drawOval(rect(x - 120 * r - 20, y - 8 - 14 * r, x + 120 * r + 20, y - 8 + 14 * r), line(CREAM, 2, int(200 * (1 - r))))


# ============================================================== 4. Elante mall
class Mall(Scene):
    name = "Elante Mall"
    sky_top, sky_bot = "#2B1240", "#6A2B7A"

    def layers_list(self):
        def back(c):
            # skylight roof with glowing beams
            grad(c, rect(0, 0, P, 420), [(0, "#1D0B30"), (1, "#4A1E66")])
            for x in range(0, P, 180):
                c.drawLine(x, 0, x + 90, 420, line(TEAL, 5, 150))
                c.drawLine(x + 90, 0, x, 420, line(PINK, 3, 90))
            # upper floor
            grad(c, rect(0, 420, P, 760), [(0, "#4A2070"), (1, "#7A3A8C")])
            for x in range(0, P, 360):
                rr(c, x + 30, 470, 300, 210, 18, "#1D0B30")
                grad(c, rect(x + 42, 482, x + 318, 668), [(0, "#FFD27A"), (1, "#FF7FA6")])
                for k in range(3):
                    sx = x + 90 + k * 80
                    oval(c, sx, 560, 14, 16, fill(CREAM))
                    poly(c, [(sx - 22, 668), (sx - 10, 575), (sx + 10, 575), (sx + 22, 668)], [PLUM, TEAL, PINK][k])
                rr(c, x + 60, 440, 240, 30, 8, [PINK, TEAL, GOLD][(x // 360) % 3])
            c.drawRect(rect(0, 730, P, 760), fill(CREAM))
            c.drawRect(rect(0, 760, P, 780), fill(TEAL))
            for x in range(0, P, 60):
                c.drawRect(rect(x, 780, x + 6, 840), fill(CREAM, 170))
            c.drawRect(rect(0, 840, P, 850), fill(CREAM, 220))

        def stores(c):
            grad(c, rect(0, 850, P, HY + 20), [(0, "#5B2A7E"), (1, "#8B4A98")])
            xs = 0
            for i, w in enumerate((330, 300, 360, 310, 340, 290, 230)):
                bc = [PINK, TEAL, GOLD, PINK, TEAL, GOLD, PLUM][i]
                rr(c, xs + 20, 860, w - 40, 36, 8, bc)
                grad(c, rect(xs + 24, 902, xs + w - 24, HY + 10), [(0, "#FFE4B0"), (1, "#FFA9C0")])
                for k in range(2):
                    mx = xs + w * (k + 1) / 3
                    oval(c, mx, 930, 10, 12, fill(mix(SKIN_D(), "#FFFFFF", .2)))
                    poly(c, [(mx - 22, HY + 10), (mx - 9, 944), (mx + 9, 944), (mx + 22, HY + 10)], [PLUM, bc][k])
                c.drawRect(rect(xs + w / 2 - 3, 902, xs + w / 2 + 3, HY + 10), fill(CREAM, 160))
                xs += w
            c.drawRect(rect(0, HY + 6, P, HY + 24), fill(CREAM))

        def pend(c):
            for x in range(0, P, 270):
                rnd = random.Random(x)
                h = 120 + rnd.random() * 160
                c.drawLine(x + 100, 0, x + 100, h, line(CREAM, 2, 150))
                c.drawCircle(x + 100, h, 20, fill(GOLD, 70))
                c.drawCircle(x + 100, h, 12, fill(rnd.choice([GOLD, PINK, TEAL])))

        def gr(c):
            grad(c, rect(0, HY + 24, P, H), [(0, "#F4DDC6"), (1, "#C4A29A")])
            for x in range(0, P, 240):
                c.drawLine(x, HY + 24, x - 70, H, line("#B08C86", 3, 90))
            for y in (HY + 110, HY + 260, HY + 480):
                c.drawRect(rect(0, y, P, y + 3), fill("#B08C86", 100))
            c.drawRect(rect(0, HY + 24, P, HY + 120), fill(CREAM, 60))

        return [(.06, back), (.3, stores), (.5, pend), (1.0, gr)]

    def live(self, i, c, t, off):
        if i == 1:
            for k, (wx, body) in enumerate(((200, PINK), (700, GOLD), (1300, TEAL), (1800, CREAM))):
                x = self.sx(wx + t * 20 * (1 if k % 2 else -1), off)
                walker(c, x, HY + 70 + (k % 2) * 12, .62, t, k, body, pack=PINK if k % 2 else None)
        if i == 0:
            for k in range(14):
                x = self.sx(k * 160 + 20, off)
                c.drawCircle(x, 90 + 60 * ((k * 37) % 5), 3, fill(CREAM, int(120 + 100 * math.sin(t * 3 + k))))
        if i == 2:
            for k in range(10):
                x = self.sx(k * 230 + 100, off)
                c.drawCircle(x, 200 + 130 * ((k * 3) % 4) + 8 * math.sin(t * 2 + k), 7, fill(GOLD, int(100 + 90 * math.sin(t * 4 + k))))
        if i == 3:
            c.drawRect(rect(0, HY + 30, W, HY + 90), fill(CREAM, int(24 + 14 * math.sin(t * 2))))

    def front(self, c, t, scroll):
        pass


def SKIN_D():
    return "#DB8F69"


# ============================================================== 5. Rose Garden
class RoseGarden(Scene):
    name = "Rose Garden"
    sky_top, sky_bot = "#8EE0D4", "#FFF1D6"

    def rose(self, c, x, y, r, color):
        c.drawCircle(x, y, r, fill(mix(color, "#000000", .16)))
        c.drawCircle(x, y, r * .82, fill(color))
        for k in range(3):
            c.drawArc(rect(x - r * (.6 - k * .17), y - r * (.6 - k * .17), x + r * (.6 - k * .17), y + r * (.6 - k * .17)), k * 100, 230, False, line(mix(color, "#000000", .3), max(1.5, r * .12)))
        c.drawCircle(x - r * .3, y - r * .3, r * .15, fill(CREAM, 120))

    def layers_list(self):
        pal = [PINK, "#E8284F", GOLD, "#FF8FB2", CREAM, "#FF6B3D"]

        def far(c):
            ridge(c, 880, [(35, 3), (14, 8)], "#4CB69A", 4)
            for x in range(0, P, 230):
                tree(c, x + 50, 960, 330 + (x % 4) * 30, "#0E8068", "#4A2A36", x, 1.1)

        def mid(c):
            # gazebo + pergola arches covered in roses
            for x in range(0, P, 720):
                def arch(c, x=x):
                    c.drawRect(rect(-170, 760, -150, HY + 40), fill(CREAM))
                    c.drawRect(rect(150, 760, 170, HY + 40), fill(CREAM))
                    p = skia.Path()
                    p.moveTo(-180, 800)
                    p.quadTo(0, 640, 180, 800)
                    c.drawPath(p, line(CREAM, 18))
                    rnd = random.Random(x)
                    for k in range(46):
                        u = rnd.random()
                        px = -180 + 360 * u
                        py = (1 - u) ** 2 * 800 + 2 * u * (1 - u) * 640 + u * u * 800
                        c.drawCircle(px + rnd.random() * 14, py + rnd.random() * 20, 12 + rnd.random() * 8, fill(GREEN if k % 3 else GREEN_D))
                    for k in range(18):
                        u = rnd.random()
                        px = -180 + 360 * u
                        py = (1 - u) ** 2 * 800 + 2 * u * (1 - u) * 640 + u * u * 800
                        self.rose(c, px, py + rnd.random() * 12, 11 + rnd.random() * 6, rnd.choice(pal))
                    for k in range(14):
                        self.rose(c, rnd.choice((-160, 160)) + rnd.random() * 16 - 8, 800 + rnd.random() * 220, 11 + rnd.random() * 5, rnd.choice(pal))
                rep(c, x + 360, arch)
            ridge(c, HY - 10, [(8, 4), (5, 11)], GREEN_D, 6, HY + 60)

        def near(c):
            rnd = random.Random(21)
            c.drawRect(rect(0, HY + 20, P, HY + 120), fill(GREEN))
            for x in range(0, P, 30):
                oval(c, x, HY + 22, 26, 20, fill(GREEN_D if (x // 30) % 2 else GREEN))
            for i in range(110):
                x, y = rnd.random() * P, HY + 30 + rnd.random() * 80
                self.rose(c, x, y, 9 + rnd.random() * 7, rnd.choice(pal))

        def gr(c):
            ground(c, HY + 120, "#F3D7B6", "#FFE9CC", "#C99E7C", 120, 220)
            for x in range(0, P, 540):
                oval(c, x + 100, HY + 270, 30, 9, fill(GREEN, 60))

        return [(.05, far), (.3, mid), (.7, near), (1.0, gr)]

    def sky(self, c, t):
        super().sky(c, t)
        c.drawCircle(860, 300, 110, fill("#FFF6C8", 120))
        c.drawCircle(860, 300, 70, fill("#FFF3B0"))
        for i, (x, y, s) in enumerate(((60, 330, 1.2), (600, 500, 1.4), (900, 220, .9))):
            cloud(c, (x + t * 7 * (i + 1)) % 1500 - 200, y, s, 210)

    def live(self, i, c, t, off):
        if i == 1:
            for k in range(26):
                u = (t * .09 + k * .0386) % 1
                x = (k * 83 + 90 * math.sin(t * .8 + k)) % 1200 - 60
                y = 360 + u * 1000
                c.save()
                c.translate(x, y)
                c.rotate(math.degrees(t * 1.4 + k))
                oval(c, 0, 0, 9, 5, fill([PINK, "#FF8FB2", GOLD][k % 3], 200))
                c.restore()
        if i == 2:
            for k, (bx, bc) in enumerate(((300, GOLD), (900, TEAL), (1500, PINK), (1900, GOLD))):
                x = self.sx(bx, off) + 70 * math.sin(t * .9 + k)
                y = 700 + k * 40 + 30 * math.sin(t * 1.7 + k * 2)
                f = abs(math.sin(t * 11 + k))
                for s in (-1, 1):
                    c.save()
                    c.translate(x, y)
                    c.scale(s * (.25 + .75 * f), 1)
                    oval(c, 16, -6, 17, 13, fill(bc))
                    oval(c, 12, 10, 12, 10, fill(mix(bc, "#FFFFFF", .3)))
                    c.restore()
                c.drawLine(x, y - 10, x, y + 12, line(INK, 4))

    def front(self, c, t, scroll):
        pass


# ============================================================== 6. Sector cafe street (dusk)
class Cafe(Scene):
    name = "Sector Cafe"
    sky_top, sky_bot = "#1E0B33", "#C2487A"

    def layers_list(self):
        def far(c):
            ridge(c, 900, [(25, 3), (10, 8)], "#3C1E5E", 5)
            for x in range(0, P, 180):
                rr(c, x, 700 + (x * 5 % 160), 120, 400, 8, "#2F1650")
                rnd = random.Random(x)
                for r in range(6):
                    for k in range(3):
                        if rnd.random() < .5:
                            c.drawRect(rect(x + 14 + k * 34, 730 + (x * 5 % 160) + r * 48, x + 36 + k * 34, 756 + (x * 5 % 160) + r * 48), fill(GOLD, 200))

        def cafe(c):
            # row of storefronts, a hero cafe in the middle of each period
            x = 0
            for i, (w, bc) in enumerate(((360, "#40205F"), (520, "#5A2A6E"), (330, "#40205F"), (360, "#4B2468"), (520, "#5A2A6E"), (70, "#40205F"))):
                if x >= P:
                    break
                grad(c, rect(x, 560, x + w, HY + 60), [(0, bc), (1, mix(bc, "#000000", .25))])
                c.drawRect(rect(x - 6, 540, x + w + 6, 570), fill(mix(bc, "#FFFFFF", .15)))
                hero = w > 480
                wy = 740 if hero else 760
                grad(c, rect(x + 30, wy, x + w - 30, HY + 40), [(0, "#FFD488"), (1, "#FF9A6A")])
                c.drawRect(rect(x + w / 2 - 3, wy, x + w / 2 + 3, HY + 40), fill(INK, 120))
                rnd = random.Random(i)
                for k in range(3 if hero else 2):
                    sitter(c, x + 80 + k * (w - 160) / (2 if hero else 1), HY + 40, .9, [PINK, TEAL, CREAM][k], hair=INK)
                # striped awning
                for k in range(9 if hero else 6):
                    aw = (w - 20) / (9 if hero else 6)
                    poly(c, [(x + 10 + k * aw, 650), (x + 10 + (k + 1) * aw, 650), (x + 10 + (k + 1) * aw + 6, 730), (x + 10 + k * aw - 6, 730)], PINK if k % 2 == 0 else CREAM)
                if hero:
                    rr(c, x + w / 2 - 110, 590, 220, 52, 12, "#1C1A20")
                    f = skia.Font(skia.Typeface.MakeFromFile(self.font), 36)
                    tw = f.measureText("CAFE")
                    c.drawString("CAFE", x + w / 2 - tw / 2 + 24, 628, f, fill(GOLD))
                    c.drawRRect(skia.RRect.MakeRectXY(rect(x + w / 2 - 84, 606, x + w / 2 - 54, 630), 6, 6), fill(CREAM))
                    c.drawArc(rect(x + w / 2 - 58, 610, x + w / 2 - 44, 624), -90, 180, False, line(CREAM, 3))
                x += w

        def street(c):
            for x in range(0, P, 120):
                c.drawCircle(x + 30, 520 + 12 * math.sin(x), 0.1, fill(GOLD))
            # tables and chairs in front of the cafe, plants
            for x in range(0, P, 360):
                def table(c, x=x):
                    oval(c, x + 120, HY + 108, 64, 11, fill(INK, 60))
                    c.drawRect(rect(x + 116, HY + 40, x + 124, HY + 106), fill("#2B1240"))
                    oval(c, x + 120, HY + 40, 56, 11, fill(GOLD))
                    c.drawRect(rect(x + 40, HY + 52, x + 52, HY + 106), fill("#2B1240"))
                    c.drawRect(rect(x + 190, HY + 52, x + 202, HY + 106), fill("#2B1240"))
                    rr(c, x + 34, HY + 36, 28, 22, 6, PINK)
                    rr(c, x + 180, HY + 36, 28, 22, 6, TEAL)
                    rr(c, x + 108, HY + 18, 20, 18, 5, CREAM)
                rep(c, 0, table)
            for x in range(0, P, 360):
                def plant(c, x=x):
                    rr(c, x + 300, HY + 60, 44, 46, 8, "#C2487A")
                    for k in range(5):
                        oval(c, x + 322 + (k - 2) * 12, HY + 38 - (k % 2) * 16, 14, 28, fill(GREEN))
                rep(c, 0, plant)

        def gr(c):
            ground(c, HY + 60, "#4A3A58", "#6A5878", "#2B1B3C", 80, 180)
            for x in range(0, P, 360):
                oval(c, x + 120, HY + 200, 190, 36, fill(GOLD, 38))

        return [(.05, far), (.3, cafe), (.62, street), (1.0, gr)]

    def sky(self, c, t):
        super().sky(c, t)
        for i in range(60):
            rnd = random.Random(i)
            c.drawCircle(rnd.random() * W, rnd.random() * 500, 1 + rnd.random() * 2, fill(CREAM, int(120 + 110 * math.sin(t * 2 + i))))
        c.drawCircle(220, 360, 56, fill("#FFE9B8"))
        c.drawCircle(244, 346, 52, fill(self.sky_top, 255))

    def live(self, i, c, t, off):
        if i == 1:
            for k in range(30):
                x = self.sx(k * 74 + 10, off)
                y = 548 + 26 * math.sin(k * .6 + .2) ** 2
                c.drawCircle(x, y + 22, 7, fill(GOLD, int(150 + 100 * math.sin(t * 3 + k))))
                c.drawCircle(x, y + 22, 18, fill(GOLD, 38))
        if i == 2:
            for k in range(0, 4):
                bx = self.sx(k * 360 + 120, off)
                for s in range(3):
                    u = (t * .55 + s * .33 + k * .2) % 1
                    c.drawLine(bx + 8 * math.sin(u * 6 + s), HY + 10 - u * 50, bx + 4 + 8 * math.sin(u * 6 + s + 1), HY - u * 50 - 12, line(CREAM, 3, int(150 * (1 - u))))
                rr(c, bx - 12, HY + 22, 22, 14, 4, CREAM)
        if i == 3:
            for k, (wx, body) in enumerate(((100, GOLD), (800, TEAL))):
                pass

    def front(self, c, t, scroll):
        pass


# ============================================================== 7. Panjab University
class PU(Scene):
    name = "Panjab University"
    sky_top, sky_bot = "#5CC4DA", "#FFEBCB"

    def layers_list(self):
        def far(c):
            ridge(c, 880, [(30, 3), (12, 9)], "#74C3B2", 3)
            for x in range(0, P, 210):
                tree(c, x + 70, 930, 360 + (x % 4) * 30, "#0F8A6C", "#4A2A36", x, 1.15)

        def mid(c):
            # sandstone academic blocks with arched arcades and a tower, a pond with reflection in front
            def building(c, x, w, h):
                grad(c, rect(x, HY - h, x + w, HY + 10), [(0, "#D2674A"), (1, "#B04A34")])
                c.drawRect(rect(x - 10, HY - h - 20, x + w + 10, HY - h + 6), fill("#E4B08A"))
                n = int(w // 84)
                for k in range(n):
                    ax = x + 20 + k * (w - 40) / n
                    aw = (w - 40) / n - 14
                    p = skia.Path()
                    p.moveTo(ax, HY + 10)
                    p.lineTo(ax, HY - 110)
                    p.quadTo(ax + aw / 2, HY - 170, ax + aw, HY - 110)
                    p.lineTo(ax + aw, HY + 10)
                    p.close()
                    c.drawPath(p, fill("#2B1A38"))
                    c.drawRect(rect(ax, HY - 130 - 90, ax + aw, HY - 190 + 40), fill(CREAM, 0))
                    if h > 260:
                        c.drawRect(rect(ax + aw * .2, HY - h + 60, ax + aw * .8, HY - h + 120), fill("#2B4A6A", 220))
                c.drawRect(rect(x, HY - 18, x + w, HY + 10), fill("#E4B08A"))

            xs = 0
            for i, (w, h) in enumerate(((420, 300), (260, 460), (420, 300), (360, 340), (420, 300), (300, 360))):
                if xs >= P:
                    break
                building(c, xs, w, h)
                if h == 460:
                    c.drawRect(rect(xs + w / 2 - 6, HY - h - 90, xs + w / 2 + 6, HY - h - 20), fill(INK))
                    poly(c, [(xs + w / 2 + 6, HY - h - 90), (xs + w / 2 + 70, HY - h - 70), (xs + w / 2 + 6, HY - h - 50)], PINK)
                    p = skia.Path()
                    p.moveTo(xs + 40, HY - h - 20)
                    p.quadTo(xs + w / 2, HY - h - 150, xs + w - 40, HY - h - 20)
                    p.close()
                    c.drawPath(p, fill("#E4B08A"))
                xs += w + 10

        def pond(c):
            # pond strip with reflection of the building colours
            grad(c, rect(0, HY + 10, P, HY + 120), [(0, "#7A4A5A"), (1, "#2D8FA0")])
            for x in range(0, P, 140):
                c.drawRect(rect(x + 20, HY + 26 + (x % 3) * 30, x + 100, HY + 29 + (x % 3) * 30), fill(CREAM, 90))
            c.drawRect(rect(0, HY + 114, P, HY + 130), fill("#E4B08A"))

        def trees(c):
            for x in range(0, P, 540):
                def tr(c, x=x):
                    c.drawRect(rect(x + 250, 380, x + 290, HY + 150), fill("#5A3228"))
                    c.drawRect(rect(x + 250, 380, x + 262, HY + 150), fill("#7A4A3A"))
                    p = skia.Path()
                    p.moveTo(x + 270, 700)
                    p.lineTo(x + 330, 560)
                    c.drawPath(p, line("#5A3228", 18))
                rep(c, 0, tr)

        def gr(c):
            ground(c, HY + 130, "#CDB295", "#E8D2B0", "#8D6F58", 120, 260)
            for y in (HY + 400, HY + 520):
                for x in range(0, P, 220):
                    c.drawRect(rect(x, y, x + 110, y + 8), fill(CREAM, 150))

        return [(.05, far), (.25, mid), (.3, pond), (1.0, gr)]

    def sky(self, c, t):
        super().sky(c, t)
        for i, (x, y, s) in enumerate(((100, 300, 1.2), (700, 450, 1.5), (880, 240, .9))):
            cloud(c, (x + t * 8 * (i + 1)) % 1500 - 200, y, s, 215)
        for i in range(3):
            bird(c, (t * 75 + i * 400) % 1400 - 150, 430 + i * 60 + 12 * math.sin(t + i), 1, t, i)

    def live(self, i, c, t, off):
        if i == 1:
            for k, (wx, body, pk) in enumerate(((140, PINK, TEAL), (520, TEAL, None), (1000, GOLD, PINK), (1500, PLUM, GOLD), (1850, PINK, None))):
                x = self.sx(wx + t * 18 * (1 if k % 2 else -1), off)
                walker(c, x, HY + 92 + (k % 2) * 8, .55, t, k, body, pack=pk)
        if i == 2:
            pass

    def front(self, c, t, scroll):
        # avenue tree trunks drifting past in the foreground, plus falling leaves
        for k in range(22):
            u = (t * .07 + k * .047) % 1
            x = (k * 97 + 60 * math.sin(t * .7 + k)) % 1200 - 60
            y = 300 + u * 1300
            c.save()
            c.translate(x, y)
            c.rotate(math.degrees(t * 1.2 + k))
            oval(c, 0, 0, 10, 5, fill([GOLD, "#E0763A", GREEN_L][k % 3], 210))
            c.restore()


SCENES = {"sukhna_lake": Sukhna, "rock_garden": RockGarden, "sector17_plaza": Plaza, "elante_mall": Mall,
          "rose_garden": RoseGarden, "sector_cafe": Cafe, "panjab_university": PU}
