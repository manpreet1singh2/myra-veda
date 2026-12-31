"""Seven animated, original, Chandigarh-inspired backgrounds (1080x1920), drawn with skia vector shapes.

Each Scene bakes its parallax layers once into tiles (period P, only the rows each layer needs) and draws animated
'life' on top every frame.  Static light grading (overlay) and top-corner foreground pieces are baked too.
Scene.draw(canvas, t, scroll) paints everything that sits behind Simran; Scene.front() paints in front of her.
Only the visible columns of each tile are blitted, so a frame costs less than the old full-tile blits.
"""
import math
import random

import skia

from character import PLUM, PINK, GOLD, TEAL, CREAM, INK, col, fill, line, rect, oval, lerp

W, H, P = 1080, 1920, 2160
BS = 1.5                       # bake scale: tiles are sharper when the camera pushes in
SMP = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)
HY = 1010                      # horizon / ground top
MG = 110                       # side margin blitted around the screen (camera shake / zoom-out safety)
GREEN, GREEN_D, GREEN_L = "#139A78", "#0B6E5A", "#4CC9A0"
SAND, BRICK, STONE = "#F2D4B0", "#B8452F", "#C79B72"


def mix(a, b, k):
    a, b = a.lstrip("#")[:6], b.lstrip("#")[:6]
    return "#" + "".join("%02X" % round(int(a[i:i + 2], 16) * (1 - k) + int(b[i:i + 2], 16) * k) for i in (0, 2, 4))


def c8(h):
    """'#RRGGBB' or '#RRGGBBAA' -> skia colour."""
    h = h.lstrip("#")
    return col("#" + h[:6], int(h[6:8], 16) if len(h) >= 8 else 255)


def grad(c, r, stops, vertical=True):
    cols = [c8(s[1]) for s in stops]
    pos = [s[0] for s in stops]
    pts = [(r.left(), r.top()), (r.left(), r.bottom())] if vertical else [(r.left(), r.top()), (r.right(), r.top())]
    p = skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(pts, cols, pos))
    c.drawRect(r, p)


def radial(c, x, y, r, color, a=255, ry=None, a1=0):
    sh = skia.GradientShader.MakeRadial((0, 0), r, [col(color, a), col(color, a1)], [0, 1])
    c.save()
    c.translate(x, y)
    if ry:
        c.scale(1, ry / r)
    c.drawCircle(0, 0, r, skia.Paint(AntiAlias=True, Shader=sh))
    c.restore()


def beam(c, x0, y0, x1, y1, w0, w1, color, a=90):
    p = skia.Path()
    p.moveTo(x0 - w0 / 2, y0)
    p.lineTo(x0 + w0 / 2, y0)
    p.lineTo(x1 + w1 / 2, y1)
    p.lineTo(x1 - w1 / 2, y1)
    p.close()
    sh = skia.GradientShader.MakeLinear([(x0, y0), (x1, y1)], [col(color, a), col(color, 0)], [0, 1])
    c.drawPath(p, skia.Paint(AntiAlias=True, Shader=sh))


def rr(c, x, y, w, h, r, color, a=255):
    c.drawRRect(skia.RRect.MakeRectXY(rect(x, y, x + w, y + h), r, r), fill(color, a))


def poly(c, pts, color, a=255):
    p = skia.Path()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    p.close()
    c.drawPath(p, fill(color, a))


def reflect(c, y, fn, depth=150, a=120, bx0=0, bx1=P):
    """Draw fn(c) mirrored about the line y, fading out with depth (water reflection)."""
    c.saveLayer(rect(bx0, y, bx1, y + depth), skia.Paint(Alpha=a))
    c.save()
    c.translate(0, 2 * y)
    c.scale(1, -1)
    fn(c)
    c.restore()
    sh = skia.GradientShader.MakeLinear([(0, y), (0, y + depth)], [col("#000000", 255), col("#000000", 0)], [0, 1])
    c.drawRect(rect(bx0, y, bx1, y + depth), skia.Paint(Shader=sh, BlendMode=skia.BlendMode.kDstIn))
    c.restore()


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
    """Shaded round-crown tree: dark underside, mid body, sun-lit crown, tapered trunk with a lit edge."""
    rnd = random.Random(seed)
    t0, t1 = h * .035, h * .022
    poly(c, [(x - t0, y), (x - t1, y - h * .56), (x + t1, y - h * .56), (x + t0, y)], trunk)
    poly(c, [(x - t0, y), (x - t1, y - h * .56), (x - t1 + h * .012, y - h * .56), (x - t0 + h * .014, y)], mix(trunk, "#FFFFFF", .25))
    for i in range(3):                                   # branch stubs
        c.drawLine(x, y - h * (.38 + i * .06), x + (i - 1) * h * .1, y - h * (.55 + i * .03), line(trunk, h * .016))
    dark, light = mix(leaf, "#000000", .32), mix(leaf, "#FFFFFF", .22)
    blobs = []
    for i in range(10):
        a = rnd.random() * 6.28
        d = rnd.random() * h * .19 * w
        r = h * (.15 + rnd.random() * .07) * w
        blobs.append((x + math.cos(a) * d * 1.5, y - h * .68 + math.sin(a) * d * .9, r))
    for bx, by, r in blobs:
        oval(c, bx + r * .12, by + r * .18, r, r * .9, fill(dark))
    for bx, by, r in blobs:
        oval(c, bx, by, r * .96, r * .86, fill(mix(leaf, "#000000", .1 * rnd.random()) if rnd.random() < .6 else leaf))
    for bx, by, r in blobs[::2]:
        oval(c, bx - r * .22, by - r * .3, r * .6, r * .42, fill(light, 190))
    for i in range(5):
        oval(c, x - h * .1 + rnd.random() * h * .12, y - h * (.8 + rnd.random() * .1), h * .035, h * .02, fill(mix(light, "#FFFFFF", .4), 150))


def cloud(c, x, y, s, a=200, color=CREAM, shade=None):
    shade = shade or mix(color, PLUM, .28)
    for dx, dy, r in ((0, 0, 42), (40, -14, 52), (88, 0, 40), (44, 10, 40)):
        oval(c, x + dx * s, y + dy * s + 9 * s, r * s * 1.2, r * s * .6, fill(shade, int(a * .7)))
    for dx, dy, r in ((0, 0, 42), (40, -14, 52), (88, 0, 40), (44, 10, 40)):
        oval(c, x + dx * s, y + dy * s, r * s * 1.2, r * s * .62, fill(color, a))
    oval(c, x + 34 * s, y - 28 * s, 36 * s, 14 * s, fill("#FFFFFF", int(a * .5)))


def bird(c, x, y, s, t, ph, color=INK):
    f = math.sin(t * 9 + ph)
    p = skia.Path()
    p.moveTo(x - 16 * s, y - 8 * s * f)
    p.quadTo(x - 7 * s, y - 14 * s * (f + .3), x, y)
    p.quadTo(x + 7 * s, y - 14 * s * (f + .3), x + 16 * s, y - 8 * s * f)
    c.drawPath(p, line(color, 3 * s))


def flock(c, t, x0, y0, n, speed, color=INK, s=1.0, span=1500, seed=0):
    """A loose V of birds crossing the sky."""
    for i in range(n):
        k = (i + 1) // 2 * (1 if i % 2 else -1)
        bx = (t * speed + x0) % span - 200 - abs(k) * 46 * s
        bird(c, bx, y0 + k * 22 * s + 10 * math.sin(t * .8 + seed), s * (1 - abs(k) * .06), t, i * .7 + seed, color)


def walker(c, x, y, s, t, ph, body, skin="#E7A27B", pack=None, hair=INK, face=1):
    """Small flat passer-by (anonymous silhouette-style figure) with shoes and a ground shadow."""
    k = math.sin(t * 7 + ph)
    oval(c, x, y + 2 * s, 34 * s, 7 * s, fill(INK, 55))
    c.save()
    c.translate(x, y + -2 * s * abs(k))
    c.scale(s * face, s)
    leg = mix(body, "#000000", .38)
    c.drawLine(-7, -60, -7 + 12 * k, -2, line(leg, 12))
    c.drawLine(7, -60, 7 - 12 * k, -2, line(leg, 12))
    oval(c, -7 + 12 * k + 3, -1, 9, 4.5, fill(INK))
    oval(c, 7 - 12 * k + 3, -1, 9, 4.5, fill(INK))
    rr(c, -19, -124, 38, 70, 16, body)
    rr(c, 6, -122, 11, 62, 5, mix(body, "#FFFFFF", .16))
    c.drawLine(-19, -112, -22 - 8 * k, -68, line(body, 10))
    c.drawLine(19, -112, 22 + 8 * k, -68, line(body, 10))
    c.drawCircle(-22 - 8 * k, -66, 5, fill(skin))
    c.drawCircle(22 + 8 * k, -66, 5, fill(skin))
    c.drawCircle(0, -146, 17, fill(skin))
    oval(c, -2, -153, 19, 13, fill(hair))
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


def lamp(c, x, y, h, color=INK, glow=GOLD, halo=True):
    c.drawRect(rect(x - 4, y - h, x + 4, y), fill(color))
    c.drawRect(rect(x - 12, y - 8, x + 12, y), fill(color))
    if halo:
        radial(c, x, y - h - 12, 90, glow, 90)
    c.drawCircle(x, y - h - 12, 16, fill(glow))
    c.drawCircle(x, y - h - 12, 9, fill("#FFFFFF", 200))


def text(c, font, s, x, y, size, color, a=255, center=True):
    f = skia.Font(skia.Typeface.MakeFromFile(font), size)
    tw = f.measureText(s)
    c.drawString(s, x - tw / 2 if center else x, y, f, fill(color, a))


def ground(c, top, base, edge, stripe, perspective=60, step=170, sheen=None):
    """Paved ground: gradient plus slanted joints and horizontal courses, with a lit band at the horizon."""
    grad(c, rect(0, top, P, H), [(0, base), (1, mix(base, "#000000", .26))])
    if sheen:
        grad(c, rect(0, top, P, top + 160), [(0, sheen + "70"), (1, sheen + "00")])
    c.drawRect(rect(0, top, P, top + 8), fill(edge))
    c.drawRect(rect(0, top + 8, P, top + 16), fill(mix(edge, "#000000", .25), 90))
    for i, y in enumerate((top + 70, top + 190, top + 360, top + 600)):
        c.drawRect(rect(0, y, P, y + 3 + i), fill(stripe, 90))
    for x in range(0, P, step):
        for (y0, y1) in ((top + 8, top + 70), (top + 70, top + 190), (top + 190, top + 360), (top + 360, top + 600), (top + 600, H)):
            sl0, sl1 = (y0 - top) / 600 * perspective, (y1 - top) / 600 * perspective
            c.drawLine(x - sl0, y0, x - sl1, y1, line(stripe, 3, 80))


def foliage_corner(c, color, seed, hi=None):
    """Hanging leafy branch for the top-left corner (local box ~330x300, origin top-left)."""
    rnd = random.Random(seed)
    hi = hi or mix(color, "#FFFFFF", .22)
    stems = []
    for i in range(3):
        x1, y1 = 60 + i * 80 + rnd.random() * 30, 130 + rnd.random() * 120
        p = skia.Path()
        p.moveTo(-20, 20 + i * 18)
        p.quadTo(x1 * .5, y1 * .1, x1, y1)
        c.drawPath(p, line(mix(color, "#000000", .4), 7 - i))
        stems.append((x1, y1))
    c.drawRect(rect(-40, -40, 220, 40), fill(color))
    for (x1, y1) in stems:
        for j in range(9):
            u = j / 8
            lx = lerp(-10, x1, u) + rnd.random() * 24 - 12
            ly = lerp(20, y1, u) + rnd.random() * 24 - 6
            c.save()
            c.translate(lx, ly)
            c.rotate(-40 + rnd.random() * 120)
            oval(c, 0, 0, 38, 15, fill(mix(color, "#000000", rnd.random() * .25)))
            oval(c, -6, -4, 22, 6, fill(hi, 110))
            c.restore()
    for j in range(14):
        oval(c, rnd.random() * 210 - 10, rnd.random() * 70, 44, 24, fill(mix(color, "#000000", rnd.random() * .2)))


class Scene:
    name = ""
    sky_top, sky_bot = PLUM, PINK
    fg_col = "#17304A"           # corner foliage colour
    ov_rows = (0, 0)             # rows of the baked light-grade overlay (y0, y1); (0, 0) = none

    def __init__(self, font):
        self.font = font
        self.imgs = []
        for spec in self.layers_list():
            par, fn = spec[0], spec[1]
            y0, y1 = spec[2] if len(spec) > 2 else (0, H)
            self.imgs.append((par, self.bake(P, y0, y1, fn, 0), y0, y1))
        self.ov = None
        if self.ov_rows[1] > self.ov_rows[0]:
            y0, y1 = self.ov_rows
            self.ov = (self.bake(W + 2 * MG, y0, y1, self.overlay, MG), y0, y1)
        self.fgs = self.make_fg()

    @staticmethod
    def bake(w, y0, y1, fn, pad):
        s = skia.Surface(int(w * BS), int((y1 - y0) * BS))
        cv = s.getCanvas()
        cv.scale(BS, BS)
        cv.translate(pad, -y0)
        fn(cv)
        return s.makeImageSnapshot()

    def layers_list(self):
        return []

    def overlay(self, c):
        pass

    def make_fg(self):
        """[(image, x, y, w, h, pivot_x, amp_deg, speed)] drawn in front() with a gentle sway."""
        out = []
        for side, seed in ((0, 5), (1, 9)):
            def fn(c, side=side, seed=seed):
                if side:
                    c.translate(330, 0)
                    c.scale(-1, 1)
                foliage_corner(c, self.fg_col, seed)
            out.append((self.bake(330, 0, 300, fn, 0), 0 if side == 0 else W - 330, 0, 330, 300,
                        0 if side == 0 else 330, 1.4, .7 + side * .13))
        return out

    def sky(self, c, t):
        grad(c, rect(-MG, 0, W + MG, HY + 40), [(0, self.sky_top), (1, self.sky_bot)])

    def live(self, i, c, t, off):
        pass

    def front(self, c, t, scroll):
        for k, (img, x, y, w, h, px, amp, sp) in enumerate(self.fgs):
            c.save()
            c.translate(x + px, y)
            c.rotate(amp * math.sin(t * sp + k * 1.7))
            c.drawImageRect(img, rect(-px, 0, w - px, h), SMP)
            c.restore()

    @staticmethod
    def sx(x, off):
        v = (x - off) % P
        return v - P if v > W + 300 else v

    def blit(self, c, img, off, y0, y1):
        s = (off - MG) % P
        wid = W + 2 * MG
        w1 = min(wid, P - s)
        h = y1 - y0
        c.drawImageRect(img, rect(s * BS, 0, (s + w1) * BS, h * BS), rect(-MG, y0, -MG + w1, y1), SMP)
        if w1 < wid:
            c.drawImageRect(img, rect(0, 0, (wid - w1) * BS, h * BS), rect(-MG + w1, y0, W + MG, y1), SMP)

    def draw(self, c, t, scroll):
        self.sky(c, t)
        for i, (par, img, y0, y1) in enumerate(self.imgs):
            self.blit(c, img, (scroll * par) % P, y0, y1)
            self.live(i, c, t, scroll * par)
        if self.ov:
            img, y0, y1 = self.ov
            c.drawImageRect(img, rect(0, 0, (W + 2 * MG) * BS, (y1 - y0) * BS), rect(-MG, y0, W + MG, y1), SMP)
        self.post(c, t)

    def post(self, c, t):
        """Animated light drawn after the baked grade (sun glints, rays, flicker)."""
        pass


def chhatri(c, x, y, s, color, lit=None):
    """Four-pillar domed pavilion (silhouette), base line at y."""
    rr(c, x - 100 * s, y - 16 * s, 200 * s, 16 * s, 3, color)
    rr(c, x - 90 * s, y - 28 * s, 180 * s, 12 * s, 3, color)
    if lit:
        grad(c, rect(x - 76 * s, y - 118 * s, x + 76 * s, y - 28 * s), [(0, lit + "C0"), (1, lit + "40")])
    for dx in (-76, -26, 26, 76):
        c.drawRect(rect(x + dx * s - 5 * s, y - 120 * s, x + dx * s + 5 * s, y - 28 * s), fill(color))
    for dx in (-51, 0, 51):                                          # cusped arch heads
        p = skia.Path()
        p.moveTo(x + dx * s - 26 * s, y - 118 * s)
        p.quadTo(x + dx * s, y - 150 * s, x + dx * s + 26 * s, y - 118 * s)
        c.drawPath(p, line(color, 7 * s))
    rr(c, x - 100 * s, y - 134 * s, 200 * s, 16 * s, 4, color)
    p = skia.Path()
    p.moveTo(x - 68 * s, y - 134 * s)
    p.cubicTo(x - 84 * s, y - 214 * s, x - 22 * s, y - 232 * s, x, y - 262 * s)
    p.cubicTo(x + 22 * s, y - 232 * s, x + 84 * s, y - 214 * s, x + 68 * s, y - 134 * s)
    p.close()
    c.drawPath(p, fill(color))
    c.drawLine(x, y - 262 * s, x, y - 300 * s, line(color, 4 * s))
    c.drawCircle(x, y - 262 * s, 7 * s, fill(color))
    for dx in (-84, 84):
        c.drawRect(rect(x + dx * s - 3 * s, y - 190 * s, x + dx * s + 3 * s, y - 134 * s), fill(color))
        c.drawCircle(x + dx * s, y - 194 * s, 9 * s, fill(color))


# ============================================================== 1. Sukhna Lake
class Sukhna(Scene):
    name = "Sukhna Lake"
    sky_top, sky_bot = "#3A1B58", "#FFB86B"
    fg_col = "#1F2A5E"
    ov_rows = (500, 1200)
    SUN = (640, 860)

    def layers_list(self):
        shore_c = "#2D3F7A"

        def shore_fn(c):
            for x in range(0, P, 110):
                tree(c, x + 40, 934, 84 + (x * 7 % 46), shore_c, shore_c, x)
            c.drawRect(rect(0, 926, P, 940), fill(shore_c))
            chhatri(c, 1530, 928, .78, shore_c, "#FFC070")
            chhatri(c, 420, 928, .5, shore_c)

        def hills(c):
            ridge(c, 775, [(62, 2), (26, 5), (10, 11)], "#A56AA4", 3)
            ridge(c, 830, [(46, 3), (20, 7), (9, 13)], "#7C4C98", 8)
            ridge(c, 890, [(34, 2), (14, 8), (7, 15)], "#563184", 14)
            grad(c, rect(0, 800, P, 960), [(0, "#FFC38A00"), (1, "#FFC38AC0")])
            rnd = random.Random(4)
            for i in range(60):
                x = rnd.random() * P
                c.drawCircle(x, 905 + rnd.random() * 18, 3, fill("#FFD9A0", 150))

        def lake(c):
            grad(c, rect(0, 925, P, 1100), [(0, "#FFB27A"), (.35, "#D07AAE"), (1, "#5F3792")])
            reflect(c, 934, shore_fn, 120, 150)
            for i in range(70):
                rnd = random.Random(i)
                x, y = rnd.random() * P, 944 + rnd.random() * 140
                c.drawRect(rect(x, y, x + 40 + rnd.random() * 120 * (1 + (y - 940) / 140), y + 2 + (y - 940) / 70), fill(CREAM, 60))
            shore_fn(c)
            grad(c, rect(0, 938, P, 975), [(0, "#FFC38A60"), (1, "#FFC38A00")])

        def prom(c):
            for x in range(0, P, 430):
                rep(c, x + 90, lambda c, x=x: tree(c, 0, HY + 20, 380 + (x % 3) * 30, "#127A72", "#4A2A36", x, 1.05))
            for x in range(0, P, 360):
                rep(c, x + 220, lambda c: lamp(c, 0, HY + 40, 210, "#3C2A52", GOLD))
            # the lake-front gateway with a name board
            def gate(c):
                for dx in (-170, 170):
                    grad(c, rect(dx - 26, 760, dx + 26, HY + 30), [(0, "#C98A62"), (1, "#8E5A44")], False)
                    rr(c, dx - 34, 746, 68, 20, 5, "#E8B890")
                    for r in range(5):
                        c.drawRect(rect(dx - 26, 790 + r * 44, dx + 26, 793 + r * 44), fill("#6E4030", 90))
                rr(c, -190, 714, 380, 20, 5, "#6E4030")
                rr(c, -160, 740, 320, 58, 10, "#3A1B58")
                rr(c, -156, 744, 312, 50, 8, "#5A2D78")
                text(c, self.font, "SUKHNA LAKE", 0, 781, 34, "#FFD27A")
                c.drawCircle(0, 706, 12, fill(GOLD))
            rep(c, 1560, gate)
            for x in range(0, P, 130):                            # pampas grass clumps on the lake edge
                rnd = random.Random(x)
                for k in range(7):
                    p = skia.Path()
                    p.moveTo(x + 70 + k * 3, HY + 34)
                    p.quadTo(x + 70 + (k - 3) * 9, HY - 14, x + 70 + (k - 3) * 17 + rnd.random() * 8, HY - 42 - rnd.random() * 24)
                    c.drawPath(p, line(mix("#FFE9C8", "#FFB27A", rnd.random() * .5), 2.5, 200))
            c.drawRect(rect(0, HY + 18, P, HY + 30), fill(CREAM))
            for x in range(0, P, 54):
                c.drawRect(rect(x, HY + 30, x + 12, HY + 90), fill(CREAM, 235))
            for x in range(0, P, 54):
                c.drawRect(rect(x + 8, HY + 30, x + 12, HY + 90), fill(PLUM, 60))
            c.drawRect(rect(0, HY + 88, P, HY + 100), fill(CREAM))
            c.drawRect(rect(0, HY + 98, P, HY + 104), fill(PLUM, 70))
            for x in range(0, P, 720):                            # lake-side benches
                rep(c, x + 500, lambda c: (rr(c, -50, HY + 56, 100, 8, 3, "#6B3F2E"), rr(c, -50, HY + 38, 100, 7, 3, "#6B3F2E"),
                                           c.drawRect(rect(-42, HY + 64, -37, HY + 90), fill(INK)), c.drawRect(rect(37, HY + 64, 42, HY + 90), fill(INK))))

        def gr(c):
            ground(c, HY + 100, "#F6C8A6", "#FFE3C9", "#B97B6A", 90, 200, "#FFC38A")
            for x in range(0, P, 600):
                rr(c, x + 120, HY + 130, 200, 20, 6, "#FFB000", 120)
            for x in range(0, P, 430):                            # long tree shadows across the walkway
                poly(c, [(x + 40, HY + 108), (x + 110, HY + 108), (x - 120, HY + 520), (x - 250, HY + 520)], PLUM, 26)

        return [(.03, hills, (560, 1000)), (.10, lake, (900, 1110)), (.45, prom, (420, 1130)), (1.0, gr, (HY + 100, H))]

    def overlay(self, c):
        sx, sy = self.SUN
        radial(c, sx + MG, sy, 760, "#FFB070", 55, 420)
        grad(c, rect(0, 940, W + 2 * MG, 1120), [(0, "#FFC38A00"), (.3, "#FFC38A38"), (1, "#FFC38A00")])

    def sky(self, c, t):
        super().sky(c, t)
        sx, sy = self.SUN
        radial(c, sx, sy, 520, "#FFD7A0", 95)
        for k in range(7):                                    # slow soft rays
            a = math.radians(-96 + k * 12 + 3 * math.sin(t * .3 + k))
            c.save()
            c.translate(sx, sy)
            c.rotate(math.degrees(a) + 90)
            beam(c, 0, 0, 0, -900, 26, 150, "#FFE9B8", int(26 + 10 * math.sin(t * .8 + k * 1.3)))
            c.restore()
        c.drawCircle(sx, sy, 150, fill(CREAM, 90))
        c.drawCircle(sx, sy, 96, fill("#FFE9A8"))
        c.drawCircle(sx - 18, sy - 18, 70, fill("#FFF6CC", 200))
        for i, (x, y, s) in enumerate(((120, 330, 1.2), (700, 470, 1.6), (880, 280, .9), (300, 620, 1.0), (560, 720, .8))):
            cloud(c, (x + t * (8 + i * 3)) % 1500 - 200, y, s, 160, mix(CREAM, PINK, .35), "#9A4A86")
        flock(c, t, 100, 420, 7, 55, "#3A1B58", 1.1)
        flock(c, t, 700, 560, 4, 38, "#3A1B58", .8, seed=2)

    def live(self, i, c, t, off):
        if i == 1:
            sx = self.SUN[0]
            for k in range(26):                               # sun-glitter column on the water
                u = k / 26
                y = 944 + u * 130
                wd = 40 + u * 190 + 30 * math.sin(t * 1.7 + k * 1.9)
                x = sx + 22 * math.sin(t * 1.3 + k * 2.1)
                a = 80 + 70 * math.sin(t * 2.4 + k * 1.3)
                c.drawRect(rect(x - wd / 2, y, x + wd / 2, y + 3 + u * 2), fill("#FFF1C0", int(max(8, a * (1 - u * .4)))))
            for bx, scale, sp in ((300, 1.0, 9), (1500, .8, 6), (900, .6, 7), (1900, .5, 8)):
                x = self.sx(bx + t * sp, off)
                y = 985 + 4 * math.sin(t * 1.4 + bx) + (scale - 1) * 30
                self.boat(c, x, y, scale)

    def boat(self, c, x, y, s):
        c.save()
        c.translate(x, y)
        c.scale(s, s)
        c.rotate(2 * math.sin(x * .01 + y))
        oval(c, 0, 28, 78, 7, fill("#FFE9B8", 70))
        poly(c, [(-70, -6), (70, -6), (52, 22), (-52, 22)], PINK)
        c.drawRect(rect(-70, -8, 70, 0), fill(CREAM))
        c.drawLine(0, -6, 0, -118, line(INK, 4))
        poly(c, [(4, -114), (4, -18), (64, -18)], "#FFF1DA")                 # main sail
        poly(c, [(-4, -100), (-4, -18), (-46, -18)], mix("#FFD7A0", PINK, .4))   # jib
        c.drawLine(2, -112, 62, -20, line(PLUM, 1.5, 80))
        poly(c, [(0, -118), (0, -108), (18, -113)], GOLD)
        c.drawRect(rect(-60, 24, 60, 30), fill(CREAM, 80))
        c.restore()


# ============================================================== 2. Rock Garden
class RockGarden(Scene):
    name = "Rock Garden"
    sky_top, sky_bot = "#7BD0C8", "#FFE8C4"
    fg_col = "#0F6E56"
    ov_rows = (500, 1200)

    def rock_wall(self, c, y0, y1, base, seed, tone=.2, x0=0, x1=P):
        rnd = random.Random(seed)
        grad(c, rect(x0, y0, x1, y1), [(0, base), (1, mix(base, "#000000", .2))])
        x = x0
        while x < x1:
            w = 50 + rnd.random() * 70
            y = y0 + rnd.random() * 20
            while y < y1:
                h = 40 + rnd.random() * 60
                cc = mix(base, "#FFFFFF" if rnd.random() < .5 else "#000000", rnd.random() * tone)
                pts = [(x + rnd.random() * 8, y + rnd.random() * 8), (x + w - rnd.random() * 8, y + rnd.random() * 10),
                       (x + w - rnd.random() * 8, y + h - rnd.random() * 8), (x + rnd.random() * 10, y + h - rnd.random() * 8)]
                poly(c, pts, cc)
                c.drawLine(pts[0][0], pts[0][1], pts[1][0], pts[1][1], line("#FFFFFF", 2, 60))     # lit top edge
                c.drawLine(pts[3][0], pts[3][1], pts[2][0], pts[2][1], line("#000000", 3, 50))     # shadow edge
                if rnd.random() < .26:
                    self.tile(c, x + w * .5, y + h * .5, 5 + rnd.random() * 6, rnd)
                y += h
            x += w

    @staticmethod
    def tile(c, x, y, r, rnd):
        """A piece of broken bangle / ceramic tile, the Nek Chand mosaic."""
        c.save()
        c.translate(x, y)
        c.rotate(rnd.random() * 180)
        colr = rnd.choice([PINK, TEAL, GOLD, CREAM, "#7B3FA0", "#E8284F"])
        if rnd.random() < .45:
            c.drawArc(rect(-r, -r, r, r), 0, 250, False, line(colr, max(2, r * .5)))
        else:
            c.drawRect(rect(-r, -r * .6, r, r * .6), fill(colr))
        c.restore()

    def figure(self, c, x, y, s, seed):
        rnd = random.Random(seed)
        pal = [PINK, TEAL, GOLD, CREAM, "#7B3FA0", "#E8284F"]
        kind = seed // 340 % 3
        c.save()
        c.translate(x, y)
        c.scale(s, s)
        oval(c, 0, 4, 54, 9, fill(INK, 60))
        base = rnd.choice(pal)
        body = skia.Path()
        body.moveTo(-36, 0)
        body.quadTo(-28, -110, -17, -150)
        body.lineTo(17, -150)
        body.quadTo(28, -110, 36, 0)
        body.close()
        c.drawPath(body, fill(base))
        c.save()
        c.clipPath(body, doAntiAlias=True)
        for i in range(28):
            self.tile(c, -30 + rnd.random() * 60, -rnd.random() * 150, 3 + rnd.random() * 3, rnd)
        grad(c, rect(-40, -150, 40, 0), [(0, "#FFFFFF30"), (.5, "#FFFFFF00"), (1, "#00000050")], False)
        c.restore()
        arm = rnd.choice(pal)
        if kind == 2:                                                   # dancer, one arm up
            c.drawLine(-22, -128, -52, -190, line(arm, 11))
            c.drawLine(22, -126, 52, -84, line(arm, 11))
        else:
            c.drawLine(-24, -124, -50, -76, line(arm, 11))
            c.drawLine(24, -124, 50, -76, line(arm, 11))
        oval(c, 0, -180, 25, 29, fill(rnd.choice(pal)))
        for i in range(10):
            self.tile(c, -17 + rnd.random() * 34, -180 + rnd.random() * 50 - 25, 3, rnd)
        c.drawCircle(-8, -184, 3.2, fill(INK))
        c.drawCircle(8, -184, 3.2, fill(INK))
        if kind == 0:                                                   # water-pot on the head
            oval(c, 0, -218, 22, 20, fill(rnd.choice(pal)))
            c.drawRect(rect(-10, -240, 10, -228), fill(INK, 120))
            c.drawArc(rect(-20, -226, 20, -204), 0, 180, False, line(CREAM, 4))
        elif kind == 1:                                                 # turban
            oval(c, 0, -204, 29, 17, fill(rnd.choice(pal)))
            c.drawLine(0, -220, 8, -246, line(GOLD, 4))
        c.restore()

    def layers_list(self):
        def far(c):
            ridge(c, 800, [(36, 3), (16, 8)], "#5AB59E", 2)
            ridge(c, 850, [(40, 3), (18, 8)], "#1E8F7A", 1)
            for x in range(0, P, 170):
                tree(c, x + 60, 925, 300 + (x % 5) * 22, "#127A5A" if x % 340 else "#0E6A50", "#4A2A36", x)
            grad(c, rect(0, 860, P, 940), [(0, "#FFE8C400"), (1, "#FFE8C480")])
            c.drawRect(rect(0, 915, P, 1010), fill("#6E4A3A"))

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
                    grad(c, rect(-100, 760, 100, HY + 30), [(0, "#2D1A40"), (.6, "#5A3358"), (1, "#7A4A6A")])
                    # far gallery glimpsed through the arch
                    for k in range(5):
                        c.drawRect(rect(-80 + k * 36, 930, -70 + k * 36, HY + 28), fill("#1D0F2E", 130))
                    rnd = random.Random(x)
                    for i in range(40):
                        a = rnd.random() * math.pi
                        r = 112 + rnd.random() * 28
                        self.tile(c, math.cos(a) * r * 1.1, 900 - math.sin(a) * (r + 110), 4 + rnd.random() * 4, rnd)
                rep(c, x, arch)
            # the giant swing frame, with the seat animated in live()
            def swing(c):
                for dx in (-130, 130):
                    self.rock_wall(c, 740, HY + 30, "#A5603F", 31 + dx, .18, dx - 28, dx + 28)
                rr(c, -170, 706, 340, 40, 12, "#8E4E36")
                for i in range(10):
                    self.tile(c, -150 + i * 33, 726, 7, random.Random(i))
            rep(c, 1560, swing)
            self.rock_wall(c, HY + 5, HY + 32, "#8A5238", 12)

        def near(c):
            for x in range(0, P, 340):
                self.figure(c, x + 120, HY + 90, 1.0 + (x % 3) * .08, x)
            self.rock_wall(c, HY + 70, HY + 140, "#9A5A3C", 7)
            c.drawRect(rect(0, HY + 66, P, HY + 76), fill("#E8B890"))

        def gr(c):
            ground(c, HY + 140, "#D8A878", "#F2CB9C", "#8A5A3A", 50, 150, "#FFE2B0")
            rnd = random.Random(11)
            for i in range(160):
                x, y = rnd.random() * P, HY + 160 + rnd.random() * 760
                self.tile(c, x, y, 3 + rnd.random() * 4, rnd)

        return [(.05, far, (640, 1010)), (.3, mid, (680, HY + 40)), (.7, near, (760, HY + 145)), (1.0, gr, (HY + 140, H))]

    def overlay(self, c):
        for k, x in enumerate((140, 560, 900)):                          # soft dappled light through the canopy
            radial(c, x + MG, 800 + k * 40, 330, "#FFF1C0", 55, 200)
        grad(c, rect(0, 940, W + 2 * MG, 1100), [(0, "#FFE8C400"), (.5, "#FFE8C430"), (1, "#FFE8C400")])

    def sky(self, c, t):
        super().sky(c, t)
        radial(c, 880, 280, 420, "#FFF6D0", 160)
        for i, (x, y, s) in enumerate(((120, 300, 1.3), (760, 420, 1.0), (460, 200, .8))):
            cloud(c, (x + t * 6 * (i + 1)) % 1500 - 200, y, s, 205, CREAM, "#9FD0C8")
        flock(c, t, 300, 470, 5, 60, INK, 1.0)

    def live(self, i, c, t, off):
        if i == 1:
            x = self.sx(640, off)
            if -200 < x < W + 200:                                      # waterfall with mist and a pool
                grad(c, rect(x - 55, 800, x + 55, HY + 30), [(0, "#A8F0EC"), (1, "#32B8B0")])
                for k in range(22):
                    yy = 800 + ((t * 260 + k * 30) % 260) * 0.85
                    c.drawRect(rect(x - 48 + (k * 31 % 90), yy, x - 42 + (k * 31 % 90), yy + 40), fill(CREAM, 190))
                oval(c, x, HY + 26, 90, 14, fill("#7FE0D8", 200))
                for k in range(4):
                    r = (t * .5 + k * .25) % 1
                    c.drawOval(rect(x - 90 * r - 10, HY + 24 - 8 * r, x + 90 * r + 10, HY + 28 + 8 * r), line(CREAM, 2, int(220 * (1 - r))))
                for k in range(7):
                    u = (t * .7 + k * .14) % 1
                    c.drawCircle(x + (k - 3) * 18 + 6 * math.sin(t * 3 + k), HY + 10 - u * 50, 5 + u * 8, fill(CREAM, int(120 * (1 - u))))
                c.drawRect(rect(x - 70, HY + 20, x + 70, HY + 30), fill(CREAM, 120))
            sw = self.sx(1560, off)
            if -300 < sw < W + 300:                                     # swing
                a = .28 * math.sin(t * 1.5)
                px, py = sw, 746
                ex, ey = px + 230 * math.sin(a), py + 230 * math.cos(a)
                c.drawLine(px - 24, py, ex - 24, ey, line("#3A2A2A", 4))
                c.drawLine(px + 24, py, ex + 24, ey, line("#3A2A2A", 4))
                rr(c, ex - 38, ey, 76, 12, 5, GOLD)
                sitter(c, ex, ey + 4, .7, PINK, hair=INK)
            for bx, bb in ((400, 1), (1400, -1)):                       # light shafts, pulsing
                lx = self.sx(bx, off)
                beam(c, lx, 700, lx + 260 * bb, HY + 30, 40, 180, "#FFF1C0", int(34 + 14 * math.sin(t * .9 + bx)))
        if i == 2:
            for k, bx in enumerate((140, 560, 1000, 1540)):
                x = self.sx(bx, off)
                self.butterfly(c, x + 90 * math.sin(t * .6 + k), 900 + 40 * math.sin(t * 1.3 + k * 2), t, k)

    @staticmethod
    def butterfly(c, x, y, t, k):
        f = abs(math.sin(t * 10 + k))
        for s in (-1, 1):
            c.save()
            c.translate(x, y)
            c.scale(s * (.3 + .7 * f), 1)
            oval(c, 9, -4, 10, 8, fill([PINK, GOLD, CREAM, TEAL][k % 4]))
            oval(c, 7, 6, 7, 6, fill(mix([PINK, GOLD, CREAM, TEAL][k % 4], "#FFFFFF", .3)))
            c.restore()
        c.drawLine(x, y - 5, x, y + 8, line(INK, 3))


# ============================================================== 3. Sector 17 plaza
class Plaza(Scene):
    name = "Sector 17 Plaza"
    sky_top, sky_bot = "#58C9D0", "#FFF0D4"
    ov_rows = (420, 1200)
    TOWER = 1720

    def block(self, c, x, y, w, h, color, seed, arcade=True):
        """Chandigarh-style exposed-concrete block: floor slabs, deep brise-soleil bays, columns at street level."""
        rnd = random.Random(seed)
        grad(c, rect(x, y, x + w, y + h), [(0, color), (1, mix(color, "#000000", .18))])
        grad(c, rect(x, y, x + w * .22, y + h), [(0, "#FFFFFF30"), (1, "#FFFFFF00")], False)
        c.drawRect(rect(x - 14, y - 16, x + w + 14, y + 8), fill(mix(color, "#FFFFFF", .32)))
        c.drawRect(rect(x - 14, y + 8, x + w + 14, y + 16), fill(mix(color, "#000000", .35), 130))
        floors = int((h - 120) // 96)
        cols = max(2, int(w // 66))
        for r in range(floors):
            fy = y + 34 + r * 96
            c.drawRect(rect(x, fy + 80, x + w, fy + 90), fill(mix(color, "#FFFFFF", .22)))
            c.drawRect(rect(x, fy + 90, x + w, fy + 96), fill(mix(color, "#000000", .3), 120))
            bw = (w - 28) / cols
            for k in range(cols):
                wx = x + 14 + k * bw
                lit = rnd.random() < .22
                grad(c, rect(wx + 5, fy, wx + bw - 5, fy + 76), [(0, "#FFE8B0" if lit else "#1F3A5A"), (1, "#FFC070" if lit else "#35607F")])
                for f in range(1, 4):                                   # brise-soleil fins
                    c.drawRect(rect(wx + 5 + f * (bw - 10) / 4 - 1.5, fy, wx + 5 + f * (bw - 10) / 4 + 1.5, fy + 76), fill(mix(color, "#FFFFFF", .5), 230))
                c.drawRect(rect(wx + 2, fy - 2, wx + bw - 2, fy + 8), fill(mix(color, "#FFFFFF", .4)))
                c.drawRect(rect(wx + 5, fy + 8, wx + bw - 5, fy + 14), fill("#000000", 60))
        if arcade:
            c.drawRect(rect(x, y + h - 68, x + w, y + h), fill(mix(color, "#000000", .45)))
            for k in range(0, int(w), 70):
                c.drawRect(rect(x + k + 4, y + h - 68, x + k + 24, y + h), fill(mix(color, "#FFFFFF", .15)))

    def layers_list(self):
        def far(c):
            ridge(c, 900, [(24, 3), (10, 9)], "#A9D3D0", 2)
            for x in range(0, P, 260):
                self.block(c, x, 700 + (x * 3 % 90), 190, 330, mix(mix(SAND, TEAL, .2), "#FFFFFF", .3), x, False)
            grad(c, rect(0, 820, P, 1010), [(0, "#FFF0D400"), (1, "#FFF0D4D0")])

        def facade(c):
            cs = [SAND, "#E9B89A", "#F4DCC0", "#D8A98A", SAND, "#EFC9A8"]
            x = 0
            for i, w in enumerate((330, 280, 350, 300, 330, 270, 300)):
                top = 600 + (i * 41 % 70)
                if x < self.TOWER - 40 or x > self.TOWER + 200:
                    self.block(c, x, top, w, HY - top - 40, cs[i % len(cs)], i)
                x += w + 12
            # the plaza clock tower: slim concrete shaft with a lit clock head and a pennant
            tx = self.TOWER
            grad(c, rect(tx - 62, 500, tx + 62, HY), [(0, "#D9C2A4"), (1, "#B9987A")], False)
            for r in range(9):
                c.drawRect(rect(tx - 62, 520 + r * 54, tx + 62, 526 + r * 54), fill("#8A6A52", 100))
            for r in range(5):
                grad(c, rect(tx - 14, 770 + r * 38, tx + 14, 796 + r * 38), [(0, "#2B4A6A"), (1, "#3F6A88")])
            rr(c, tx - 82, 470, 164, 30, 5, "#E4C8A8")
            rr(c, tx - 82, 440, 164, 14, 4, "#8A6A52")
            c.drawCircle(tx, 590, 62, fill("#8A6A52"))
            c.drawCircle(tx, 590, 54, fill("#FFF7E4"))
            c.drawCircle(tx, 590, 54, line("#5A3A28", 3))
            for k in range(12):
                a = k * math.pi / 6
                c.drawLine(tx + math.sin(a) * 44, 590 - math.cos(a) * 44, tx + math.sin(a) * 50, 590 - math.cos(a) * 50, line(INK, 3 if k % 3 == 0 else 1.6))
            c.drawLine(tx, 440, tx, 392, line(INK, 4))
            poly(c, [(tx, 392), (tx + 56, 406), (tx, 420)], PINK)
            c.drawRect(rect(0, HY - 40, P, HY + 14), fill("#D9B896"))
            grad(c, rect(0, HY - 44, P, HY - 30), [(0, "#FFFFFF60"), (1, "#FFFFFF00")])

        def arcade(c):
            x = 0
            for i, w in enumerate((330, 280, 350, 300, 330, 270, 300)):
                bc = [PINK, TEAL, GOLD, PLUM][i % 4]
                if not (self.TOWER - 40 < x < self.TOWER + 200):
                    grad(c, rect(x + 12, HY - 112, x + w - 12, HY + 6), [(0, "#FFE9B8"), (1, "#FFB98C")])
                    for k in range(1, 4):
                        c.drawRect(rect(x + 12 + k * (w - 24) / 4 - 2, HY - 112, x + 12 + k * (w - 24) / 4 + 2, HY + 6), fill(INK, 90))
                    poly(c, [(x + 10, HY - 128), (x + w - 10, HY - 128), (x + w - 2, HY - 100), (x + 2, HY - 100)], bc)
                    for k in range(0, int(w - 20), 28):
                        poly(c, [(x + 10 + k, HY - 100), (x + 24 + k, HY - 100), (x + 17 + k, HY - 90)], mix(bc, "#000000", .22))
                    rr(c, x + 30, HY - 168, w - 60, 38, 8, mix(bc, "#FFFFFF", .15))
                    ic = x + w / 2
                    if i % 4 == 0:
                        rr(c, ic - 14, HY - 162, 28, 26, 5, CREAM)
                        c.drawArc(rect(ic - 10, HY - 174, ic + 10, HY - 156), 180, 180, False, line(CREAM, 3))
                    elif i % 4 == 1:
                        c.drawCircle(ic, HY - 149, 13, fill(CREAM))
                        c.drawCircle(ic, HY - 149, 6, fill(bc))
                    elif i % 4 == 2:
                        poly(c, [(ic - 16, HY - 138), (ic, HY - 164), (ic + 16, HY - 138)], CREAM)
                    else:
                        rr(c, ic - 16, HY - 160, 32, 22, 5, CREAM)
                    for k in range(2):
                        mx = x + w * (k + 1) / 3
                        c.drawCircle(mx, HY - 64, 9, fill("#DB8F69"))
                        poly(c, [(mx - 18, HY + 6), (mx - 8, HY - 54), (mx + 8, HY - 54), (mx + 18, HY + 6)], [PLUM, bc][k])
                x += w + 12
            for k in range(0, P, 150):
                grad(c, rect(k + 4, HY - 130, k + 26, HY + 12), [(0, "#CDB089"), (1, "#A88868")], False)
            c.drawRect(rect(0, HY + 8, P, HY + 20), fill("#C99F7C"))

        def near(c):
            for x in range(0, P, 720):                                   # avenue trees
                rep(c, x + 140, lambda c, x=x: tree(c, 0, HY + 74, 380 + (x % 3) * 26, "#1C9A74", "#5A3A32", x + 3, 1.0))
            for x in range(0, P, 540):
                def bench(c, x=x):
                    rr(c, x + 80, HY + 80, 150, 12, 5, "#6B3F2E")
                    rr(c, x + 80, HY + 50, 150, 10, 5, "#6B3F2E")
                    c.drawRect(rect(x + 92, HY + 92, x + 100, HY + 124), fill(INK))
                    c.drawRect(rect(x + 210, HY + 92, x + 218, HY + 124), fill(INK))
                rep(c, 0, bench)
            for x in range(0, P, 360):
                rep(c, x + 250, lambda c: lamp(c, 0, HY + 72, 190, "#2D3A5A", GOLD))
            for x in range(0, P, 540):                                   # planters
                rep(c, x + 370, lambda c: (rr(c, -34, HY + 82, 68, 38, 8, "#B8452F"), [oval(c, (k - 2) * 12, HY + 66 - (k % 2) * 14, 13, 22, fill(GREEN if k % 2 else GREEN_L)) for k in range(5)]))

        def gr(c):
            ground(c, HY + 20, "#E9C9A6", "#F7DFC2", "#B98866", 120, 150, "#FFF0D0")
            for x in range(0, P, 300):
                for y in range(HY + 100, H, 120):
                    if ((x // 300) + (y // 120)) % 2 == 0:
                        c.drawRect(rect(x, y, x + 300, y + 120), fill("#B98866", 28))
            for x in range(0, P, 430):
                poly(c, [(x + 40, HY + 80), (x + 120, HY + 80), (x - 60, HY + 520), (x - 190, HY + 520)], PLUM, 22)

        return [(.04, far, (620, 1010)), (.2, facade, (380, HY + 20)), (.38, arcade, (HY - 180, HY + 22)),
                (.6, near, (540, HY + 130)), (1.0, gr, (HY + 20, H))]

    def overlay(self, c):
        radial(c, 900 + MG, 440, 700, "#FFF4C8", 80, 380)
        grad(c, rect(0, 900, W + 2 * MG, 1100), [(0, "#FFF0D400"), (.5, "#FFF0D440"), (1, "#FFF0D400")])

    def make_fg(self):
        def bunting(c):
            rnd = random.Random(3)
            for (x0, y0, x1, y1, sag) in ((-20, 8, W + 20, 30, 70),):
                n = 22
                prev = None
                for k in range(n + 1):
                    u = k / n
                    x = lerp(x0, x1, u)
                    y = lerp(y0, y1, u) + sag * 4 * u * (1 - u)
                    if prev:
                        c.drawLine(prev[0], prev[1], x, y, line("#5A3A5A", 2.5))
                        mx, my = (prev[0] + x) / 2, (prev[1] + y) / 2
                        poly(c, [(prev[0] + 4, prev[1] + 2), (x - 4, y + 2), (mx, my + 34)], [PINK, GOLD, TEAL, "#FF7B3D", CREAM][k % 5])
                    prev = (x, y)
        w = W + 40
        img = self.bake(w, 0, 180, lambda c: (c.translate(20, 0), bunting(c)), 0)
        return [(img, -20, 0, w, 180, w / 2, .5, .8)]

    def sky(self, c, t):
        super().sky(c, t)
        radial(c, 900, 260, 460, "#FFF8D8", 150)
        for i, (x, y, s) in enumerate(((100, 300, 1.2), (650, 430, 1.5), (900, 260, .8))):
            cloud(c, (x + t * 7 * (i + 1)) % 1500 - 200, y, s, 215, CREAM, "#B9DAD8")
        flock(c, t, 300, 470, 5, 70, INK, .9)
        for k in range(8):                                               # pigeons wheeling over the plaza
            a = t * .9 + k * .8
            c.save()
            bird(c, 540 + 330 * math.cos(a) * (.8 + .2 * math.sin(t * .3)), 640 + 70 * math.sin(a * 1.3 + k), .7, t, k, "#6B7A8A")
            c.restore()

    def live(self, i, c, t, off):
        if i == 1:
            tx = self.sx(self.TOWER, off)
            if -200 < tx < W + 200:                                      # time-lapse clock hands
                m, h = math.radians(t * 40), math.radians(t * 40 / 12)
                c.drawLine(tx, 590, tx + math.sin(m) * 40, 590 - math.cos(m) * 40, line(INK, 3))
                c.drawLine(tx, 590, tx + math.sin(h) * 26, 590 - math.cos(h) * 26, line(INK, 5))
                c.drawCircle(tx, 590, 4, fill(PINK))
                radial(c, tx, 590, 110, "#FFF3B0", int(40 + 14 * math.sin(t * 2)))
        if i == 2:
            for k, wx in enumerate((200, 640, 1300)):
                x = self.sx(wx + 25 * math.sin(t * .5 + k), off)
                if k % 2:
                    sitter(c, x, HY + 6, .45, [PINK, TEAL, GOLD][k % 3])
        if i == 3:
            fx = self.sx(840, off)
            if -300 < fx < W + 300:
                self.fountain(c, fx, HY + 98, t)
            for k, (wx, body) in enumerate(((300, PLUM), (1100, TEAL), (1700, PINK), (540, GOLD))):
                dr = 1 if k % 2 == 0 else -1
                x = self.sx(wx + t * 26 * dr, off)
                walker(c, x, HY + 108 + k * 6, .52, t, k, body, pack=GOLD if k == 1 else None, face=dr)

    def fountain(self, c, x, y, t):
        radial(c, x, y - 20, 240, "#9FF0EA", 50, 60)
        oval(c, x, y + 6, 206, 38, fill("#8A6A52"))
        oval(c, x, y - 4, 196, 33, fill("#E4C8A8"))
        oval(c, x, y - 6, 176, 28, fill(TEAL))
        oval(c, x, y - 8, 150, 20, fill("#7FE0D8"))
        c.drawRect(rect(x - 14, y - 124, x + 14, y - 8), fill("#C99F7C"))
        c.drawRect(rect(x - 14, y - 124, x - 6, y - 8), fill("#E4C8A8"))
        oval(c, x, y - 124, 64, 11, fill("#B98866"))
        oval(c, x, y - 126, 56, 8, fill("#7FE0D8"))
        for k in range(11):
            a = -math.pi / 2 + (k - 5) * .2
            for j in range(14):
                u = (j / 14 + t * 1.1 + k * .13) % 1
                px = x + math.cos(a) * u * 160 * abs(math.sin(a + 1.57) + .3) * .9
                py = y - 124 - math.sin(a) * u * 200 * (1 - u) + u * u * 150
                c.drawCircle(px, py, 4, fill("#E8FFFC", int(210 * (1 - u * .6))))
        for k in range(5):
            r = ((t * .6 + k * .2) % 1)
            c.drawOval(rect(x - 140 * r - 20, y - 8 - 15 * r, x + 140 * r + 20, y - 8 + 15 * r), line(CREAM, 2, int(200 * (1 - r))))


# ============================================================== 4. Elante mall
class Mall(Scene):
    name = "Elante Mall"
    sky_top, sky_bot = "#2B1240", "#6A2B7A"
    ov_rows = (0, 1250)
    ESC = 1500

    def layers_list(self):
        def back(c):
            # glass atrium roof: steel trusses with daylight panels
            grad(c, rect(0, 0, P, 430), [(0, "#CDE9FF"), (.12, "#6F5AA6"), (1, "#3A1B58")])
            for x in range(0, P, 180):
                poly(c, [(x + 10, 0), (x + 170, 0), (x + 150, 400), (x + 30, 400)], "#FFFFFF", 22)
            for x in range(0, P, 180):
                c.drawLine(x, 0, x + 90, 430, line("#9FB4D8", 4, 180))
                c.drawLine(x + 90, 0, x, 430, line(PINK, 3, 90))
            c.drawRect(rect(0, 0, P, 14), fill("#E8F2FF"))
            c.drawRect(rect(0, 150, P, 160), fill("#8A9BC4", 170))
            c.drawRect(rect(0, 400, P, 430), fill("#2A1245"))
            # upper floor
            grad(c, rect(0, 430, P, 760), [(0, "#4A2070"), (1, "#7A3A8C")])
            for x in range(0, P, 360):
                rr(c, x + 30, 470, 300, 210, 18, "#1D0B30")
                grad(c, rect(x + 42, 482, x + 318, 668), [(0, "#FFD27A"), (1, "#FF7FA6")])
                radial(c, x + 180, 600, 190, "#FFE0A0", 70, 120)
                for k in range(3):
                    sx = x + 90 + k * 80
                    oval(c, sx, 560, 14, 16, fill(CREAM))
                    poly(c, [(sx - 22, 668), (sx - 10, 575), (sx + 10, 575), (sx + 22, 668)], [PLUM, TEAL, PINK][k])
                rr(c, x + 60, 440, 240, 30, 8, [PINK, TEAL, GOLD][(x // 360) % 3])
                c.drawRect(rect(x + 60, 466, x + 300, 472), fill("#FFFFFF", 160))
            c.drawRect(rect(0, 730, P, 760), fill(CREAM))
            c.drawRect(rect(0, 760, P, 776), fill(TEAL))
            grad(c, rect(0, 776, P, 846), [(0, "#9FE8F030"), (1, "#9FE8F010")])   # glass balustrade
            for x in range(0, P, 90):
                c.drawRect(rect(x, 776, x + 4, 846), fill(CREAM, 200))
            c.drawRect(rect(0, 840, P, 852), fill(CREAM, 230))
            c.drawRect(rect(0, 852, P, 860), fill(PLUM, 120))

        def stores(c):
            grad(c, rect(0, 850, P, HY + 20), [(0, "#5B2A7E"), (1, "#8B4A98")])
            xs = 0
            for i, w in enumerate((330, 300, 360, 310, 340, 290, 230)):
                bc = [PINK, TEAL, GOLD, PINK, TEAL, GOLD, PLUM][i]
                if not (self.ESC - 120 < xs + w / 2 < self.ESC + 480):
                    rr(c, xs + 20, 860, w - 40, 36, 8, bc)
                    radial(c, xs + w / 2, 900, w * .7, bc, 60, 60)
                    c.drawRect(rect(xs + 26, 862, xs + w - 26, 868), fill("#FFFFFF", 150))
                    grad(c, rect(xs + 24, 902, xs + w - 24, HY + 10), [(0, "#FFE4B0"), (1, "#FFA9C0")])
                    for k in range(2):
                        mx = xs + w * (k + 1) / 3
                        oval(c, mx, 930, 10, 12, fill("#EDB090"))
                        poly(c, [(mx - 22, HY + 10), (mx - 9, 944), (mx + 9, 944), (mx + 22, HY + 10)], [PLUM, bc][k])
                    c.drawRect(rect(xs + w / 2 - 3, 902, xs + w / 2 + 3, HY + 10), fill(CREAM, 160))
                    rr(c, xs + 30, 1000 - 14, 70, 10, 3, "#FFFFFF", 120)
                xs += w
            c.drawRect(rect(0, HY + 6, P, HY + 24), fill(CREAM))
            # the escalator (steps animate in live)
            ex = self.ESC
            poly(c, [(ex, HY + 8), (ex + 400, 770), (ex + 400, 800), (ex, HY + 8)], "#2A1245")
            poly(c, [(ex - 20, HY + 8), (ex + 400, 740), (ex + 420, 770), (ex + 60, HY + 8)], "#4A2A6E")
            c.drawLine(ex, HY - 70, ex + 400, 716, line("#E8F2FF", 6, 230))                      # handrail
            grad(c, rect(ex + 40, 760, ex + 400, 820), [(0, "#9FE8F000"), (1, "#9FE8F000")])
            for k in range(0, 400, 40):
                c.drawLine(ex + k, HY - 70 - k * 0.775, ex + k, HY + 8 - k * .72, line("#9FE8F0", 3, 140))
            poly(c, [(ex, HY - 64), (ex + 400, 722), (ex + 400, 770), (ex, HY + 8)], "#9FE8F0", 46)

        def pend(c):
            for x in range(0, P, 270):
                rnd = random.Random(x)
                h = 120 + rnd.random() * 160
                c.drawLine(x + 100, 0, x + 100, h, line(CREAM, 2, 150))
                radial(c, x + 100, h, 60, GOLD, 110)
                c.drawCircle(x + 100, h, 20, fill(GOLD, 70))
                c.drawCircle(x + 100, h, 12, fill(rnd.choice([GOLD, PINK, TEAL])))
                c.drawCircle(x + 96, h - 4, 4, fill("#FFFFFF", 220))

        def palms(c):
            for px in (500, 1800):
                def palm(c, px=px):
                    rr(c, -52, HY + 70, 104, 62, 10, "#2A1245")
                    rr(c, -52, HY + 70, 104, 10, 5, "#6A3A8C")
                    p = skia.Path()
                    p.moveTo(-8, HY + 72)
                    p.quadTo(14, HY - 120, 4, HY - 300)
                    c.drawPath(p, line("#6A3A2A", 18))
                    for k in range(8):
                        a = -150 + k * 42
                        c.save()
                        c.translate(4, HY - 300)
                        c.rotate(a)
                        pp = skia.Path()
                        pp.moveTo(0, 0)
                        pp.quadTo(60, -70, 170, -26)
                        pp.quadTo(70, -36, 0, 4)
                        c.drawPath(pp, fill(mix(GREEN, "#000000", .1 * (k % 3))))
                        c.restore()
                rep(c, px, palm)

        def gr(c):
            grad(c, rect(0, HY + 24, P, H), [(0, "#F4DDC6"), (.4, "#D9BCAE"), (1, "#B08C96")])
            for x in range(0, P, 240):
                c.drawLine(x, HY + 24, x - 70, H, line("#B08C86", 3, 90))
            for y in (HY + 110, HY + 260, HY + 480):
                c.drawRect(rect(0, y, P, y + 3), fill("#B08C86", 100))
            c.drawRect(rect(0, HY + 24, P, HY + 120), fill(CREAM, 60))
            for x in range(0, P, 330):                                    # store-light reflections on the polished floor
                grad(c, rect(x + 20, HY + 30, x + 300, HY + 260), [(0, "#FFC8A090"), (1, "#FFC8A000")])
            for x in range(0, P, 540):
                oval(c, x + 200, HY + 360, 240, 30, fill("#FFFFFF", 36))

        return [(.06, back, (0, 870)), (.3, stores, (690, HY + 30)), (.5, pend, (0, 330)),
                (.5, palms, (640, HY + 140)), (1.0, gr, (HY + 24, H))]

    def overlay(self, c):
        grad(c, rect(0, 0, W + 2 * MG, 520), [(0, "#CDE9FF58"), (1, "#CDE9FF00")])
        radial(c, 540 + MG, 1010, 640, "#FFC8A0", 40, 200)

    def make_fg(self):
        out = []
        for side in (0, 1):
            def fn(c, side=side):
                for j, (x, h) in enumerate(((20, 120), (70, 210), (120, 90))):
                    c.drawLine(x + 6, 0, x + 6, h, line(CREAM, 2, 170))
                    radial(c, x + 6, h, 46, GOLD, 120)
                    c.drawCircle(x + 6, h, 13, fill([GOLD, PINK, TEAL][(j + side) % 3]))
                    c.drawCircle(x + 2, h - 4, 4, fill("#FFFFFF", 230))
            out.append((self.bake(150, 0, 270, fn, 0), 0 if side == 0 else W - 150, 0, 150, 270, 75, 2.0, .9 + side * .2))
        return out

    def live(self, i, c, t, off):
        if i == 1:
            for k, (wx, body) in enumerate(((200, PINK), (700, GOLD), (1000, TEAL), (1800, CREAM))):
                dr = 1 if k % 2 else -1
                x = self.sx(wx + t * 20 * dr, off)
                walker(c, x, HY + 70 + (k % 2) * 12, .62, t, k, body, pack=PINK if k % 2 else None, face=dr)
            ex = self.sx(self.ESC, off)
            if -500 < ex < W + 300:                                      # moving escalator steps
                for k in range(12):
                    u = (k / 12 + t * .12) % 1
                    x = ex + 10 + u * 380
                    y = HY + 6 - u * 244
                    c.drawRect(rect(x - 12, y - 5, x + 12, y), fill("#E8F2FF", 210))
                if True:
                    u = (t * .05) % 1
                    walker(c, ex + 20 + u * 360, HY - 4 - u * 232, .3, t, 3, PLUM)
        if i == 0:
            for k in range(14):
                x = self.sx(k * 160 + 20, off)
                c.drawCircle(x, 100 + 60 * ((k * 37) % 5), 3, fill(CREAM, int(120 + 100 * math.sin(t * 3 + k))))
        if i == 2:
            for k in range(10):
                x = self.sx(k * 230 + 100, off)
                c.drawCircle(x, 200 + 130 * ((k * 3) % 4) + 8 * math.sin(t * 2 + k), 7, fill(GOLD, int(100 + 90 * math.sin(t * 4 + k))))
        if i == 4:
            c.drawRect(rect(0, HY + 30, W, HY + 90), fill(CREAM, int(24 + 14 * math.sin(t * 2))))
            for k in range(5):
                x = (k * 260 + t * 40) % 1300 - 100
                c.drawRect(rect(x, HY + 130 + k * 90, x + 120, HY + 134 + k * 90), fill("#FFFFFF", int(50 + 30 * math.sin(t * 2 + k))))


# ============================================================== 5. Rose Garden
class RoseGarden(Scene):
    name = "Rose Garden"
    sky_top, sky_bot = "#8EE0D4", "#FFF1D6"
    fg_col = "#0E7A5C"
    ov_rows = (420, 1200)

    def rose(self, c, x, y, r, color):
        c.drawCircle(x, y, r, fill(mix(color, "#000000", .16)))
        c.drawCircle(x, y, r * .82, fill(color))
        for k in range(3):
            c.drawArc(rect(x - r * (.6 - k * .17), y - r * (.6 - k * .17), x + r * (.6 - k * .17), y + r * (.6 - k * .17)), k * 100, 230, False, line(mix(color, "#000000", .3), max(1.5, r * .12)))
        c.drawCircle(x - r * .3, y - r * .3, r * .15, fill(CREAM, 120))

    def layers_list(self):
        pal = [PINK, "#E8284F", GOLD, "#FF8FB2", CREAM, "#FF6B3D"]

        def far(c):
            ridge(c, 870, [(35, 3), (14, 8)], "#7CCDB4", 4)
            for x in range(0, P, 230):
                tree(c, x + 50, 960, 330 + (x % 4) * 30, "#0E8068" if x % 460 else "#0A6A56", "#4A2A36", x, 1.1)
            grad(c, rect(0, 820, P, 1000), [(0, "#FFF1D600"), (1, "#FFF1D6B0")])

        def pav(c):
            # white marble pavilion and a tiered fountain, set back among hedges
            def pavilion(c):
                chhatri(c, 0, HY + 6, 1.6, "#F4E6D4", "#8EE0D4")
                for dx in (-120, -40, 40, 120):
                    c.drawRect(rect(dx - 7, HY - 186, dx - 3, HY - 40), fill("#FFFFFF", 110))
            rep(c, 560, pavilion)

            def tiers(c):
                oval(c, 0, HY + 4, 170, 26, fill("#CDB8A0"))
                oval(c, 0, HY - 4, 154, 20, fill("#7FE0D8"))
                c.drawRect(rect(-20, HY - 130, 20, HY - 4), fill("#E4D4BC"))
                oval(c, 0, HY - 130, 78, 12, fill("#CDB8A0"))
                oval(c, 0, HY - 134, 68, 8, fill("#7FE0D8"))
                c.drawRect(rect(-8, HY - 200, 8, HY - 130), fill("#E4D4BC"))
                oval(c, 0, HY - 200, 40, 7, fill("#CDB8A0"))
            rep(c, 1560, tiers)
            for x in range(0, P, 120):                                 # clipped hedge row with topiary
                rr(c, x, HY - 40, 126, 70, 18, mix(GREEN_D, "#000000", .1 * (x // 120 % 2)))
            for x in range(0, P, 360):
                rep(c, x + 60, lambda c: (poly(c, [(-34, HY - 38), (0, HY - 150), (34, HY - 38)], GREEN),
                                          poly(c, [(-34, HY - 38), (0, HY - 150), (-8, HY - 38)], GREEN_L)))

        def mid(c):
            for x in range(0, P, 720):
                def arch(c, x=x):
                    c.drawRect(rect(-170, 760, -150, HY + 40), fill(CREAM))
                    c.drawRect(rect(150, 760, 170, HY + 40), fill(CREAM))
                    c.drawRect(rect(-170, 760, -162, HY + 40), fill("#FFFFFF", 110))
                    p = skia.Path()
                    p.moveTo(-180, 800)
                    p.quadTo(0, 640, 180, 800)
                    c.drawPath(p, line(CREAM, 18))
                    rnd = random.Random(x)
                    for k in range(64):
                        u = rnd.random()
                        px = -180 + 360 * u
                        py = (1 - u) ** 2 * 800 + 2 * u * (1 - u) * 640 + u * u * 800
                        c.drawCircle(px + rnd.random() * 14, py + rnd.random() * 20, 12 + rnd.random() * 8, fill(GREEN if k % 3 else GREEN_D))
                    for k in range(22):
                        u = rnd.random()
                        px = -180 + 360 * u
                        py = (1 - u) ** 2 * 800 + 2 * u * (1 - u) * 640 + u * u * 800
                        self.rose(c, px, py + rnd.random() * 12, 11 + rnd.random() * 6, rnd.choice(pal))
                    for k in range(18):
                        self.rose(c, rnd.choice((-160, 160)) + rnd.random() * 16 - 8, 800 + rnd.random() * 220, 11 + rnd.random() * 5, rnd.choice(pal))
                rep(c, x + 360, arch)
            ridge(c, HY - 10, [(8, 4), (5, 11)], GREEN_D, 6, HY + 60)

        def near(c):
            rnd = random.Random(21)
            grad(c, rect(0, HY + 20, P, HY + 120), [(0, GREEN), (1, GREEN_D)])
            for x in range(0, P, 30):
                oval(c, x, HY + 22, 26, 20, fill(GREEN_D if (x // 30) % 2 else GREEN))
            for x in range(0, P, 30):
                oval(c, x - 6, HY + 14, 12, 7, fill(GREEN_L, 110))
            for i in range(140):
                x, y = rnd.random() * P, HY + 30 + rnd.random() * 80
                self.rose(c, x, y, 9 + rnd.random() * 7, rnd.choice(pal))

        def gr(c):
            ground(c, HY + 120, "#F3D7B6", "#FFE9CC", "#C99E7C", 120, 220, "#FFF4D8")
            for x in range(0, P, 540):
                oval(c, x + 100, HY + 270, 30, 9, fill(GREEN, 60))
            rnd = random.Random(8)
            for i in range(60):                                          # fallen petals on the path
                x, y = rnd.random() * P, HY + 160 + rnd.random() * 700
                c.save()
                c.translate(x, y)
                c.rotate(rnd.random() * 180)
                oval(c, 0, 0, 8, 4, fill(rnd.choice(pal), 190))
                c.restore()
            for x in range(0, P, 480):
                poly(c, [(x + 40, HY + 140), (x + 130, HY + 140), (x - 40, HY + 560), (x - 190, HY + 560)], PLUM, 20)

        return [(.04, far, (620, 1010)), (.14, pav, (640, HY + 40)), (.3, mid, (600, HY + 70)),
                (.7, near, (HY - 10, HY + 125)), (1.0, gr, (HY + 120, H))]

    def overlay(self, c):
        radial(c, 860 + MG, 330, 700, "#FFF6C8", 70, 520)
        grad(c, rect(0, 930, W + 2 * MG, 1120), [(0, "#FFF1D600"), (.5, "#FFF1D638"), (1, "#FFF1D600")])

    def sky(self, c, t):
        super().sky(c, t)
        c.drawCircle(860, 300, 110, fill("#FFF6C8", 120))
        c.drawCircle(860, 300, 70, fill("#FFF3B0"))
        for k in range(6):
            beam(c, 860, 300, 860 - 520 + k * 190, 1000, 20, 180, "#FFF6C8", int(24 + 10 * math.sin(t * .7 + k * 1.4)))
        for i, (x, y, s) in enumerate(((60, 330, 1.2), (600, 500, 1.4), (900, 220, .9))):
            cloud(c, (x + t * 7 * (i + 1)) % 1500 - 200, y, s, 215, CREAM, "#B5DDD2")
        flock(c, t, 100, 560, 4, 50, "#3A5A5A", .9, seed=1)

    def live(self, i, c, t, off):
        if i == 1:
            fx = self.sx(1560, off)
            if -300 < fx < W + 300:
                for k in range(9):
                    a = (k - 4) * .22
                    for j in range(10):
                        u = (j / 10 + t * 1.0 + k * .11) % 1
                        c.drawCircle(fx + math.sin(a) * u * 150, HY - 204 + (-u * 70 + u * u * 190) * (1 - abs(a) * .4), 3.6, fill("#E8FFFC", int(200 * (1 - u * .6))))
                for k in range(4):
                    r = (t * .5 + k * .25) % 1
                    c.drawOval(rect(fx - 140 * r - 10, HY - 4 - 11 * r, fx + 140 * r + 10, HY - 4 + 11 * r), line(CREAM, 2, int(200 * (1 - r))))
        if i == 2:
            for k in range(26):
                u = (t * .09 + k * .0386) % 1
                x = (k * 83 + 90 * math.sin(t * .8 + k)) % 1200 - 60
                y = 360 + u * 1000
                c.save()
                c.translate(x, y)
                c.rotate(math.degrees(t * 1.4 + k))
                oval(c, 0, 0, 9, 5, fill([PINK, "#FF8FB2", GOLD][k % 3], 200))
                c.restore()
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
        if i == 3:
            for k in range(14):                                           # drifting pollen sparkle
                x = (k * 97 + t * 18 * (1 + k % 3)) % 1200 - 60
                y = 760 + (k * 61 % 260) + 14 * math.sin(t * 1.3 + k)
                c.drawCircle(x, y, 2.6, fill("#FFF6C8", int(120 + 100 * math.sin(t * 3 + k))))


# ============================================================== 6. Sector cafe street (dusk)
class Cafe(Scene):
    name = "Sector Cafe"
    sky_top, sky_bot = "#1E0B33", "#C2487A"
    fg_col = "#1A1030"
    ov_rows = (420, 1250)
    STARS = [(random.Random(i).random() * W, random.Random(i + 99).random() * 480, 1 + random.Random(i + 7).random() * 2) for i in range(70)]
    HEROES = (620, 1670)

    def layers_list(self):
        def far(c):
            ridge(c, 900, [(25, 3), (10, 8)], "#4A2570", 5)
            for x in range(0, P, 180):
                top = 700 + (x * 5 % 160)
                grad(c, rect(x, top, x + 120, 1100), [(0, "#3A1B5E"), (1, "#2F1650")])
                rnd = random.Random(x)
                for r in range(6):
                    for k in range(3):
                        if rnd.random() < .5:
                            c.drawRect(rect(x + 14 + k * 34, 730 + (x * 5 % 160) + r * 48, x + 36 + k * 34, 756 + (x * 5 % 160) + r * 48), fill(GOLD, 200))
            grad(c, rect(0, 860, P, 1010), [(0, "#C2487A00"), (1, "#C2487A70")])

        def cafe(c):
            x = 0
            for i, (w, bc) in enumerate(((360, "#40205F"), (520, "#5A2A6E"), (330, "#40205F"), (360, "#4B2468"), (520, "#5A2A6E"), (70, "#40205F"))):
                if x >= P:
                    break
                grad(c, rect(x, 560, x + w, HY + 60), [(0, bc), (1, mix(bc, "#000000", .25))])
                c.drawRect(rect(x - 6, 540, x + w + 6, 570), fill(mix(bc, "#FFFFFF", .15)))
                c.drawRect(rect(x - 6, 566, x + w + 6, 572), fill("#000000", 80))
                hero = w > 480
                wy = 740 if hero else 760
                grad(c, rect(x + 30, wy, x + w - 30, HY + 40), [(0, "#FFD488"), (1, "#FF9A6A")])
                radial(c, x + w / 2, HY - 20, w * .6, "#FFC070", 80, 170)
                c.drawRect(rect(x + w / 2 - 3, wy, x + w / 2 + 3, HY + 40), fill(INK, 120))
                if not hero:                                              # upper windows with warm lamps
                    for k in range(2):
                        rr(c, x + 40 + k * (w - 120), 590, 50, 90, 6, "#FFD488", 200 if (i + k) % 2 else 80)
                for k in range(3 if hero else 2):
                    sitter(c, x + 80 + k * (w - 160) / (2 if hero else 1), HY + 40, .9, [PINK, TEAL, CREAM][k], hair=INK)
                for k in range(9 if hero else 6):
                    aw = (w - 20) / (9 if hero else 6)
                    poly(c, [(x + 10 + k * aw, 650), (x + 10 + (k + 1) * aw, 650), (x + 10 + (k + 1) * aw + 6, 730), (x + 10 + k * aw - 6, 730)], PINK if k % 2 == 0 else CREAM)
                    c.drawArc(rect(x + 10 + k * aw - 6, 718, x + 10 + (k + 1) * aw + 6, 744), 0, 180, False, line(PINK if k % 2 == 0 else CREAM, 6))
                if hero:
                    rr(c, x + w / 2 - 110, 586, 220, 56, 12, "#1C1A20")
                    c.drawRRect(skia.RRect.MakeRectXY(rect(x + w / 2 - 105, 591, x + w / 2 + 105, 637), 9, 9), line("#FF5C9A", 2.5))
                    c.drawRRect(skia.RRect.MakeRectXY(rect(x + w / 2 - 84, 606, x + w / 2 - 54, 630), 6, 6), fill(CREAM))
                    c.drawArc(rect(x + w / 2 - 58, 610, x + w / 2 - 44, 624), -90, 180, False, line(CREAM, 3))
                    text(c, self.font, "CAFE", x + w / 2 + 24, 628, 36, GOLD)
                x += w
            for k in range(0, P, 170):                                    # hanging pendant bulbs under the awnings
                c.drawLine(k + 60, 650, k + 60, 690, line(INK, 2, 150))
                c.drawCircle(k + 60, 696, 8, fill("#FFE0A0"))

        def street(c):
            for x in range(0, P, 360):
                def table(c, x=x):
                    oval(c, x + 120, HY + 108, 64, 11, fill(INK, 60))
                    c.drawRect(rect(x + 116, HY + 40, x + 124, HY + 106), fill("#2B1240"))
                    oval(c, x + 120, HY + 40, 56, 11, fill(GOLD))
                    oval(c, x + 120, HY + 38, 44, 7, fill("#FFE9A8"))
                    c.drawRect(rect(x + 40, HY + 52, x + 52, HY + 106), fill("#2B1240"))
                    c.drawRect(rect(x + 190, HY + 52, x + 202, HY + 106), fill("#2B1240"))
                    rr(c, x + 34, HY + 36, 28, 22, 6, PINK)
                    rr(c, x + 180, HY + 36, 28, 22, 6, TEAL)
                    rr(c, x + 108, HY + 18, 20, 18, 5, CREAM)
                rep(c, 0, table)
                def plant(c, x=x):
                    rr(c, x + 300, HY + 60, 44, 46, 8, "#C2487A")
                    for k in range(5):
                        oval(c, x + 322 + (k - 2) * 12, HY + 38 - (k % 2) * 16, 14, 28, fill(GREEN))
                rep(c, 0, plant)
            def board(c):                                                 # sidewalk chalkboard
                poly(c, [(-44, HY + 108), (-30, HY - 40), (30, HY - 40), (44, HY + 108)], "#6B3F2E")
                poly(c, [(-34, HY + 96), (-24, HY - 28), (24, HY - 28), (34, HY + 96)], "#24202C")
                text(c, self.font, "FRESH", 0, HY + 2, 18, CREAM)
                text(c, self.font, "COFFEE", 0, HY + 26, 20, GOLD)
                c.drawArc(rect(-16, HY + 40, 16, HY + 70), 0, 180, False, line(CREAM, 3, 200))
            rep(c, 1180, board)
            def bike(c):
                for dx in (-44, 44):
                    c.drawCircle(dx, HY + 80, 32, line("#2B1240", 5))
                    c.drawCircle(dx, HY + 80, 4, fill(GOLD))
                c.drawLine(-44, HY + 80, -8, HY + 34, line(PINK, 6))
                c.drawLine(-8, HY + 34, 44, HY + 80, line(PINK, 6))
                c.drawLine(-8, HY + 34, 28, HY + 34, line(PINK, 6))
                c.drawLine(28, HY + 34, 44, HY + 80, line(PINK, 6))
                c.drawLine(-14, HY + 26, 4, HY + 26, line(INK, 6))
                c.drawLine(28, HY + 34, 34, HY + 18, line(INK, 5))
                rr(c, 32, HY + 40, 34, 22, 6, "#FFB000")
            rep(c, 1890, bike)

        def gr(c):
            ground(c, HY + 60, "#4A3A58", "#6A5878", "#2B1B3C", 80, 180, "#C2487A")
            for x in range(0, P, 360):
                oval(c, x + 120, HY + 200, 190, 36, fill(GOLD, 38))
            for x in range(0, P, 180):                                    # wet-road streaks mirroring the shop lights
                grad(c, rect(x + 30, HY + 64, x + 110, HY + 330), [(0, "#FFC07080"), (1, "#FFC07000")])
            for x in range(0, P, 720):
                grad(c, rect(x + 280, HY + 64, x + 380, HY + 380), [(0, "#FF5C9A60"), (1, "#FF5C9A00")])

        return [(.05, far, (620, 1020)), (.3, cafe, (500, HY + 70)), (.62, street, (HY - 50, HY + 130)), (1.0, gr, (HY + 60, H))]

    def overlay(self, c):
        radial(c, 540 + MG, 1000, 700, "#FF7BA0", 60, 260)
        grad(c, rect(0, 420, W + 2 * MG, 700), [(0, "#1E0B3340"), (1, "#1E0B3300")])

    def make_fg(self):
        def strings(c):
            rnd = random.Random(2)
            for (x0, x1, y0, sag) in ((-20, W + 20, 18, 90), (-20, W + 20, 6, 50)):
                n = 16
                prev = None
                for k in range(n + 1):
                    u = k / n
                    x, y = lerp(x0, x1, u), y0 + sag * 4 * u * (1 - u)
                    if prev:
                        c.drawLine(prev[0], prev[1], x, y, line("#2B1B3C", 2.5))
                    radial(c, x, y + 8, 34, "#FFC070", 110)
                    c.drawCircle(x, y + 9, 8, fill("#FFE0A0"))
                    prev = (x, y)
        w = W + 40
        return [(self.bake(w, 0, 190, lambda c: (c.translate(20, 0), strings(c)), 0), -20, 0, w, 190, w / 2, .35, .9)]

    def sky(self, c, t):
        super().sky(c, t)
        for i, (x, y, r) in enumerate(self.STARS):
            c.drawCircle(x, y, r, fill(CREAM, int(120 + 110 * math.sin(t * 2 + i))))
        radial(c, 220, 360, 260, "#FFE9B8", 80)
        c.saveLayer(rect(140, 280, 300, 440), None)
        c.drawCircle(220, 360, 56, fill("#FFE9B8"))
        c.drawCircle(244, 346, 52, skia.Paint(AntiAlias=True, BlendMode=skia.BlendMode.kClear))
        c.restore()
        cloud(c, (t * 5 + 600) % 1500 - 200, 520, 1.1, 90, "#6A2B7A", "#3A1B58")

    def live(self, i, c, t, off):
        if i == 1:
            for k in range(30):
                x = self.sx(k * 74 + 10, off)
                y = 548 + 26 * math.sin(k * .6 + .2) ** 2
                c.drawCircle(x, y + 22, 7, fill(GOLD, int(150 + 100 * math.sin(t * 3 + k))))
                c.drawCircle(x, y + 22, 18, fill(GOLD, 38))
            for hx in self.HEROES:                                         # neon sign flicker + glow
                x = self.sx(hx, off)
                fl = 200 + 55 * math.sin(t * 23) * (1 if math.sin(t * 1.7) > -.92 else -1)
                radial(c, x, 614, 150, "#FF5C9A", int(max(30, min(255, fl)) * .3), 60)
            for k in range(0, P, 170):
                x = self.sx(k + 60, off)
                radial(c, x, 696, 40, "#FFE0A0", int(70 + 40 * math.sin(t * 2.2 + k)))
        if i == 2:
            for k in range(0, 4):
                bx = self.sx(k * 360 + 120, off)
                for s in range(3):
                    u = (t * .55 + s * .33 + k * .2) % 1
                    c.drawLine(bx + 8 * math.sin(u * 6 + s), HY + 10 - u * 50, bx + 4 + 8 * math.sin(u * 6 + s + 1), HY - u * 50 - 12, line(CREAM, 3, int(150 * (1 - u))))
                rr(c, bx - 12, HY + 22, 22, 14, 4, CREAM)
            for k in range(12):                                            # fireflies / dust in the lamplight
                x = (k * 91 + 30 * math.sin(t * .6 + k) + t * 6) % 1200 - 60
                y = 700 + (k * 53 % 300) + 20 * math.sin(t * .9 + k * 2)
                c.drawCircle(x, y, 2.4, fill("#FFE9A8", int(90 + 90 * math.sin(t * 2.4 + k))))
        if i == 3:
            for k, (wx, body, dr) in enumerate(((100, GOLD, 1), (800, TEAL, -1))):
                x = self.sx(wx + t * 22 * dr, off)
                walker(c, x, HY + 150 + k * 40, .62, t, k, body, face=dr, hair=INK)


# ============================================================== 7. Panjab University
class PU(Scene):
    name = "Panjab University"
    sky_top, sky_bot = "#5CC4DA", "#FFEBCB"
    fg_col = "#C98A18"
    ov_rows = (380, 1250)
    GX = 1000

    def gandhi_bhawan(self, c, gx):
        """Gandhi Bhawan: exposed concrete hall on a podium, cantilevered canopy, brick wings, fins and a name plate."""
        cream, shade, brick = "#EAD7BA", "#C7AE8E", "#B9533A"
        for s in (-1, 1):                                              # brick wings framed in concrete
            x0 = gx + (150 if s > 0 else -340)
            grad(c, rect(x0, HY - 200, x0 + 190, HY - 20), [(0, brick), (1, mix(brick, "#000000", .22))])
            for k in range(4):
                c.drawRect(rect(x0 + 8 + k * 48, HY - 200, x0 + 18 + k * 48, HY - 20), fill(cream))
                for r in range(3):
                    c.drawRect(rect(x0 + 22 + k * 48 - 2, HY - 170 + r * 50, x0 + 46 + k * 48, HY - 150 + r * 50), fill("#2B3F5A", 230))
            rr(c, x0 - 14, HY - 218, 218, 20, 4, cream)
            c.drawRect(rect(x0 - 14, HY - 200, x0 + 204, HY - 194), fill("#000000", 70))
        grad(c, rect(gx - 170, HY - 450, gx + 170, HY - 20), [(0, cream), (1, shade)], False)
        for k in range(15):                                             # vertical concrete fins
            c.drawRect(rect(gx - 160 + k * 23, HY - 440, gx - 154 + k * 23, HY - 30), fill("#FFFFFF", 90))
            c.drawRect(rect(gx - 154 + k * 23, HY - 440, gx - 150 + k * 23, HY - 30), fill("#7A6246", 80))
        grad(c, rect(gx - 130, HY - 340, gx + 130, HY - 120), [(0, "#2B4A6A"), (1, "#4F7C9A")])        # glazed hall
        for k in range(1, 6):
            c.drawRect(rect(gx - 130 + k * 43.3 - 2, HY - 340, gx - 130 + k * 43.3 + 2, HY - 120), fill(cream))
        c.drawRect(rect(gx - 130, HY - 232, gx + 130, HY - 228), fill(cream))
        poly(c, [(gx - 130, HY - 340), (gx - 40, HY - 340), (gx - 130, HY - 250)], "#FFFFFF", 36)
        rr(c, gx - 232, HY - 470, 464, 26, 5, cream)                    # the projecting canopy
        c.drawRect(rect(gx - 232, HY - 446, gx + 232, HY - 438), fill("#000000", 80))
        grad(c, rect(gx - 100, HY - 560, gx + 100, HY - 470), [(0, brick), (1, mix(brick, "#000000", .2))])
        for k in range(4):
            c.drawRect(rect(gx - 88 + k * 50, HY - 548, gx - 72 + k * 50, HY - 484), fill("#2B3F5A", 220))
        rr(c, gx - 112, HY - 580, 224, 22, 5, cream)
        c.drawRect(rect(gx - 2, HY - 650, gx + 2, HY - 580), fill(INK))
        rr(c, gx - 130, HY - 106, 260, 46, 8, "#3A2A22")
        text(c, self.font, "GANDHI BHAWAN", gx, HY - 72, 26, "#FFE9B8")
        for k in range(6):                                              # podium steps
            c.drawRect(rect(gx - 250 - k * 6, HY - 20 + k * 5, gx + 250 + k * 6, HY - 15 + k * 5), fill(mix(cream, "#000000", .06 * k)))
        rr(c, gx - 350, HY - 24, 700, 14, 3, cream)

    def layers_list(self):
        def far(c):
            ridge(c, 880, [(30, 3), (12, 9)], "#9FD6C6", 3)
            for x in range(0, P, 210):
                tree(c, x + 70, 930, 360 + (x % 4) * 30, "#0F8A6C" if x % 420 else "#0B7A5E", "#4A2A36", x, 1.15)
            grad(c, rect(0, 820, P, 1000), [(0, "#FFEBCB00"), (1, "#FFEBCBB0")])

        def wings(c):
            def building(c, x, w, h):
                top = HY - h
                grad(c, rect(x, top, x + w, HY + 10), [(0, "#D2674A"), (1, "#B04A34")])
                grad(c, rect(x, top, x + w * .2, HY + 10), [(0, "#FFFFFF30"), (1, "#FFFFFF00")], False)
                c.drawRect(rect(x - 10, top - 20, x + w + 10, top + 6), fill("#E4B08A"))
                c.drawRect(rect(x - 10, top + 6, x + w + 10, top + 12), fill("#000000", 70))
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
                    if h > 260:
                        for r in range(2):
                            c.drawRect(rect(ax + aw * .2, top + 40 + r * 70, ax + aw * .8, top + 92 + r * 70), fill("#2B4A6A", 220))
                            c.drawRect(rect(ax + aw * .2, top + 40 + r * 70, ax + aw * .8, top + 46 + r * 70), fill("#E4B08A"))
                c.drawRect(rect(x, HY - 18, x + w, HY + 10), fill("#E4B08A"))

            gx = self.GX
            xs = 0
            for i, (w, h) in enumerate(((420, 300), (260, 460), (420, 300), (360, 340), (420, 300), (300, 360))):
                if xs >= P:
                    break
                if gx - 420 < xs + w and xs < gx + 420:                  # keep the middle free for Gandhi Bhawan
                    xs += w + 10
                    continue
                building(c, xs, w, h)
                if h == 460:                                              # clock tower
                    c.drawRect(rect(xs + w / 2 - 6, HY - h - 90, xs + w / 2 + 6, HY - h - 20), fill(INK))
                    poly(c, [(xs + w / 2 + 6, HY - h - 90), (xs + w / 2 + 70, HY - h - 70), (xs + w / 2 + 6, HY - h - 50)], PINK)
                    p = skia.Path()
                    p.moveTo(xs + 40, HY - h - 20)
                    p.quadTo(xs + w / 2, HY - h - 150, xs + w - 40, HY - h - 20)
                    p.close()
                    c.drawPath(p, fill("#E4B08A"))
                xs += w + 10
            grad(c, rect(0, 560, P, HY + 12), [(0, "#FFEBCB60"), (1, "#FFEBCB30")])        # haze over the distant blocks

        def main(c):
            gx = self.GX
            grad(c, rect(0, HY + 10, P, HY + 125), [(0, "#7A4A5A"), (1, "#2D8FA0")])
            reflect(c, HY + 10, lambda c: self.gandhi_bhawan(c, gx), 150, 130, gx - 420, gx + 420)
            for x in range(0, P, 140):
                c.drawRect(rect(x + 20, HY + 26 + (x % 3) * 30, x + 100, HY + 29 + (x % 3) * 30), fill(CREAM, 90))
            for k in range(8):
                c.drawRect(rect(gx - 300, HY + 28 + k * 11, gx + 300, HY + 30 + k * 11), fill("#2D8FA0", 110))
            self.gandhi_bhawan(c, gx)
            c.drawRect(rect(0, HY + 114, P, HY + 132), fill("#E4B08A"))
            c.drawRect(rect(0, HY + 114, P, HY + 120), fill("#FFFFFF", 90))

        def trees(c):
            for x in range(0, P, 540):
                def tr(c, x=x):
                    amal = (x // 540) % 2 == 0
                    tree(c, x + 270, HY + 150, 520, "#F2C230" if amal else "#1C9A74", "#5A3228", x + 5, 1.15)
                    if amal:                                              # golden-shower pods hanging down
                        rnd = random.Random(x)
                        for k in range(28):
                            px = x + 270 + rnd.random() * 220 - 110
                            py = HY + 150 - 520 * .55 + rnd.random() * 70
                            c.drawLine(px, py, px + rnd.random() * 6 - 3, py + 30 + rnd.random() * 50, line("#FFD84A", 3.4, 220))
                rep(c, 0, tr)
            for x in range(0, P, 360):
                rep(c, x + 90, lambda c: lamp(c, 0, HY + 150, 220, "#3C2A52", "#FFE9A8", False))

        def gr(c):
            ground(c, HY + 130, "#CDB295", "#E8D2B0", "#8D6F58", 120, 260, "#FFF2D0")
            for y in (HY + 400, HY + 520):
                for x in range(0, P, 220):
                    c.drawRect(rect(x, y, x + 110, y + 8), fill(CREAM, 150))
            for x in range(0, P, 540):
                poly(c, [(x + 240, HY + 140), (x + 330, HY + 140), (x + 130, HY + 560), (x - 20, HY + 560)], PLUM, 22)

        return [(.04, far, (620, 1010)), (.18, wings, (380, HY + 20)), (.3, main, (HY - 660, HY + 135)),
                (.55, trees, (HY - 520, HY + 160)), (1.0, gr, (HY + 130, H))]

    def overlay(self, c):
        radial(c, 780 + MG, 420, 720, "#FFF2C0", 70, 480)
        grad(c, rect(0, 930, W + 2 * MG, 1120), [(0, "#FFEBCB00"), (.5, "#FFEBCB34"), (1, "#FFEBCB00")])

    def sky(self, c, t):
        super().sky(c, t)
        radial(c, 780, 300, 420, "#FFF6D0", 140)
        for i, (x, y, s) in enumerate(((100, 300, 1.2), (700, 450, 1.5), (880, 240, .9))):
            cloud(c, (x + t * 8 * (i + 1)) % 1500 - 200, y, s, 220, CREAM, "#A9D3D8")
        flock(c, t, 300, 440, 5, 70, INK, .9)

    def live(self, i, c, t, off):
        if i == 2:
            gx = self.sx(self.GX, off)
            if -500 < gx < W + 500:
                for sdx in (-170, 170):                                   # fountain jets in the reflecting pool
                    for j in range(14):
                        u = (j / 14 + t * 1.2 + sdx * .002) % 1
                        c.drawCircle(gx + sdx + math.sin(u * 6 + sdx) * 6 * u, HY + 90 - 80 * math.sin(math.pi * u), 3.8, fill("#E8FFFC", int(220 * (1 - u * .5))))
                    for k in range(3):
                        r = (t * .5 + k * .33) % 1
                        c.drawOval(rect(gx + sdx - 60 * r - 8, HY + 88 - 7 * r, gx + sdx + 60 * r + 8, HY + 92 + 7 * r), line(CREAM, 2, int(200 * (1 - r))))
                fx = gx
                p = skia.Path()                                           # flag on the tower, rippling
                p.moveTo(fx + 2, HY - 650)
                for k in range(1, 9):
                    p.lineTo(fx + 2 + k * 9, HY - 650 + 3 * math.sin(t * 5 - k * .8) * k / 4 + k * 1.2)
                for k in range(8, -1, -1):
                    p.lineTo(fx + 2 + k * 9, HY - 628 + 3 * math.sin(t * 5 - k * .8) * k / 4 + k * 1.2)
                p.close()
                c.drawPath(p, fill(PINK))
            for k, (wx, body, pk) in enumerate(((140, PINK, TEAL), (520, TEAL, None), (1000, GOLD, PINK), (1500, PLUM, GOLD), (1850, PINK, None))):
                dr = 1 if k % 2 else -1
                x = self.sx(wx + t * 18 * dr, off)
                walker(c, x, HY + 150 + (k % 2) * 8, .55, t, k, body, pack=pk, face=dr)
            for k in range(6):                                             # pigeons strolling by the pool
                x = self.sx(300 + k * 330 + 10 * math.sin(t * 2 + k), off)
                oval(c, x, HY + 134 - 2 * abs(math.sin(t * 6 + k)), 9, 6, fill("#8A94A4"))
                c.drawCircle(x + 8, HY + 128, 3.5, fill("#6A7484"))

    def front(self, c, t, scroll):
        super().front(c, t, scroll)
        for k in range(22):                                                # falling leaves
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
