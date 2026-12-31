"""Simran: the one recurring host. Drawn entirely with skia vector paths (no images, no stick figure).

Local coordinates: feet centre = (0, 0), +y is down, she is about 640 units tall.
Public API:
    pose_for(action, t, phase)       -> dict of pose numbers
    blend(a, b, k)                   -> lerp of two pose dicts
    Simran().draw(canvas, t, pose, mouth, phase)
"""
import math

import numpy as np
import skia

PLUM, PINK, GOLD, TEAL, CREAM, INK = "#2B1240", "#FF3D7F", "#FFB000", "#0FB5AE", "#FFF4E0", "#1C1A20"
SKIN, SKIN_D, SKIN_L = "#F3B58E", "#DB8F69", "#F9C9A8"
HAIR, HAIR_L = "#26122E", "#5B2D6E"
JEANS, JEANS_D = "#3B3F86", "#2D3070"


def col(h, a=255):
    h = h.lstrip("#")
    return skia.Color(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(a))


def fill(h, a=255):
    return skia.Paint(Color=col(h, a), AntiAlias=True)


def line(h, w, a=255, cap=skia.Paint.kRound_Cap):
    return skia.Paint(Color=col(h, a), AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=w,
                      StrokeCap=cap, StrokeJoin=skia.Paint.kRound_Join)


def lerp(a, b, k):
    return a + (b - a) * k


def ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def rect(x0, y0, x1, y1):
    return skia.Rect.MakeLTRB(x0, y0, x1, y1)


def oval(c, cx, cy, rx, ry, p):
    c.drawOval(rect(cx - rx, cy - ry, cx + rx, cy + ry), p)


def taper(c, x0, y0, x1, y1, r0, r1, h):
    """A limb piece: thicker at one end, round at both."""
    d = math.hypot(x1 - x0, y1 - y0) or 1
    nx, ny = -(y1 - y0) / d, (x1 - x0) / d
    p = skia.Path()
    p.moveTo(x0 + nx * r0, y0 + ny * r0)
    p.lineTo(x1 + nx * r1, y1 + ny * r1)
    p.lineTo(x1 - nx * r1, y1 - ny * r1)
    p.lineTo(x0 - nx * r0, y0 - ny * r0)
    p.close()
    paint = fill(h)
    c.drawPath(p, paint)
    c.drawCircle(x0, y0, r0, paint)
    c.drawCircle(x1, y1, r1, paint)


def seg(c, x0, y0, x1, y1, w, h):
    c.drawLine(x0, y0, x1, y1, line(h, w))


# ---------------------------------------------------------------- pose library
BASE = dict(turn=0, walk=0, lean=0, tilt=0, nod=0, sh=0, brow=0, smile=.55, eyeX=0, eyeY=0, close=0, wink=0, heart=0,
            mmin=0, bounce=0, think=0,
            Ru=12, Rf=6, Ro=.4, Rp=0, Lu=12, Lf=6, Lo=.4, Lp=0, Rl=108, Ll=108)


def pose_for(action, t, phase):
    p = dict(BASE)
    s = math.sin
    p["lean"] = 3 * s(t * 1.3)
    p["turn"] = .22 * s(t * .9) + .1 * s(t * 2.3)
    if action == "walk":
        p.update(walk=1, smile=.8, nod=-1.5, tilt=2 * s(phase),
                 Ru=12 + 20 * s(phase), Rf=14 + 30 * s(phase), Lu=12 - 20 * s(phase), Lf=14 - 30 * s(phase), Ro=.3, Lo=.3)
    elif action == "wave":
        p.update(smile=1, brow=.5, tilt=4, Ru=112, Rf=170 + 24 * s(t * 9), Ro=1, Lu=40, Lf=-36, Lo=.5)
    elif action == "point":
        p.update(smile=.9, brow=.35, tilt=-4, Ru=82, Rf=152 + 6 * s(t * 5), Rp=1, Ro=0, Lu=38, Lf=-34, Lo=.4, turn=.3)
    elif action == "laugh":
        p.update(smile=1.3, brow=.7, close=1, tilt=-5 + 2 * s(t * 11), nod=-3, mmin=.75, bounce=1,
                 Ru=26, Rf=-128, Lu=30, Lf=-52, Ro=.7, Lo=.7, sh=-4)
    elif action == "talk":
        # three hand gestures, cross-faded so she never repeats one pose for long
        gest = ((48, 118, 1, 0, 30, -38, .5),   # explaining with the right hand
                (42, 96, 1, 0, 42, 96, 1),      # both hands open
                (30, -130, .8, 0, 26, 40, .7))  # hand on the heart
        x = (t / 1.9) % 3
        i, k = int(x), ease((x % 1 - .7) / .3)
        a, b = gest[i], gest[(i + 1) % 3]
        g = [lerp(m, n, k) for m, n in zip(a, b)]
        p.update(smile=.85, brow=.25 + .25 * max(0, s(t * 4)), tilt=4 * s(t * 1.7), nod=2.5 * s(t * 3.1),
                 Ru=g[0] + 5 * s(t * 4), Rf=g[1] + 9 * s(t * 4.6), Ro=g[2], Lu=g[4], Lf=g[5] + 7 * s(t * 3.7), Lo=g[6])
    elif action == "shrug":
        p.update(smile=.35, brow=1, tilt=8, sh=-16, Ru=46, Rf=104, Ro=1, Lu=46, Lf=104, Lo=1, eyeY=-.3)
    elif action == "heart":
        p.update(smile=1.1, brow=.4, tilt=6, heart=1, Ru=20, Rf=-136, Lu=20, Lf=-136, Ro=.5, Lo=.5, close=.15)
    elif action == "think":
        p.update(smile=.25, brow=.7, tilt=-8, eyeX=-.6, eyeY=-.7, think=1, turn=-.4,
                 Ru=34, Rf=-150, Rp=1, Ro=0, Lu=38, Lf=-34, Lo=.4)
    elif action == "wink":
        p.update(smile=1.15, brow=.3, tilt=8, wink=1, Ru=78, Rf=158, Rp=1, Ro=0, Lu=38, Lf=-34, Lo=.4)
    return p


def blend(a, b, k):
    return {key: lerp(a[key], b[key], k) for key in a}


# ---------------------------------------------------------------- geometry helpers
def ik(hx, hy, fx, fy, l1, l2, side):
    dx, dy = fx - hx, fy - hy
    d = max(1e-3, min(math.hypot(dx, dy), l1 + l2 - .5))
    a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    h = math.sqrt(max(0, l1 * l1 - a * a))
    ux, uy = dx / d, dy / d
    return hx + ux * a - uy * h * side * -1, hy + uy * a + ux * h * side * -1


class Simran:
    def __init__(self):
        self.pat_cache = {}

    # ------------------------------------------------------------ pieces
    def shadow(self, c, k=1.0):
        p = fill(INK, 70)
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 9))
        oval(c, 0, 4, 92 * k, 17 * k, p)

    def leg(self, c, side, phase, walk, t):
        hx, hy = side * 24, -236
        ph = phase + (0 if side < 0 else math.pi)
        lift = max(0.0, math.sin(ph)) * 46 * walk
        spread = 24 + 4 * math.cos(ph) * walk
        fx, fy = side * spread, -24 - lift
        kx, ky = ik(hx, hy, fx, fy, 106.5, 106.5, side)
        kx = lerp((hx + fx) / 2, kx, .35)  # seen from the front, a knee bends towards us more than sideways
        taper(c, hx, hy, kx, ky, 27, 19, JEANS)
        taper(c, kx, ky, fx, fy, 19, 13, JEANS)
        c.drawLine(hx + side * 6, hy + 14, fx + side * 3, fy - 8, line(JEANS_D, 5, 130))
        c.drawLine(fx - 11, fy - 3, fx + 11, fy - 3, line(GOLD, 5))
        return fx, fy, math.cos(ph) * walk

    def shoe(self, c, side, fx, fy, depth):
        """Punjabi jutti with a curled toe and embroidery."""
        c.save()
        c.translate(fx + side * 4, fy + 14)
        s = 1 + .1 * depth
        c.scale(s * side, s)
        j = skia.Path()
        j.moveTo(-16, -11)
        j.cubicTo(-22, 2, -18, 14, 2, 14)
        j.cubicTo(20, 15, 34, 10, 36, -6)
        j.cubicTo(28, 0, 22, -4, 14, -9)
        j.cubicTo(4, -1, -8, -2, -16, -11)
        j.close()
        c.drawPath(j, fill(GOLD))
        c.drawPath(j, line("#B86E00", 2.4))
        for k, colr in enumerate((PINK, TEAL, PINK)):
            c.drawCircle(-6 + k * 10, 6, 3.2, fill(colr))
        c.restore()

    def hand(self, c, op, pt, mirror):
        """Hand drawn with wrist at origin, fingers pointing +y."""
        sk, sd = fill(SKIN), line(SKIN, 9)
        c.drawRRect(skia.RRect.MakeRectXY(rect(-14, 2, 14, 32), 11, 12), sk)
        flen = lerp(8, 22, op)
        angs = (-24, -8, 8, 24)
        for i, a in enumerate(angs):
            ln = flen
            if pt > .5:
                ln = 34 if i == 1 else 8
                a = a * (0.2 if i == 1 else 1)
            c.save()
            c.translate(a * .5, 28)
            c.rotate(-a * (1 if pt < .5 else .35))
            c.drawLine(0, 0, 0, ln, line(SKIN, 9.5 if i != 1 or pt < .5 else 9))
            c.restore()
        # thumb
        c.save()
        c.translate(-12 * mirror, 12)
        c.rotate(-(35 + 10 * (1 - op)) * mirror)
        c.drawLine(0, 0, 0, 17, line(SKIN, 10.5))
        c.restore()
        c.drawLine(-9, 14, 9, 14, line(SKIN_D, 1.6, 90))

    def arm(self, c, side, u, f, op, pt, sh, l1=108):
        sx, sy = side * 58, -394 + sh
        l2 = 98
        ux, uy = side * math.sin(math.radians(u)), math.cos(math.radians(u))
        ex, ey = sx + ux * l1, sy + uy * l1
        fxs, fys = side * math.sin(math.radians(f)), math.cos(math.radians(f))
        wx, wy = ex + fxs * l2, ey + fys * l2
        taper(c, ex, ey, wx, wy, 14, 9.5, SKIN)
        px, py = ex + fxs * l2 * .34, ey + fys * l2 * .34
        nx, ny = -fys, fxs
        taper(c, sx, sy, ex, ey, 22, 17, PINK)
        taper(c, ex, ey, px, py, 17, 15, PINK)
        c.drawLine(px - nx * 15, py - ny * 15, px + nx * 15, py + ny * 15, line(GOLD, 6))
        for k, colr in enumerate((GOLD, TEAL, GOLD)):   # bangles
            bx, by = wx - fxs * (7 + k * 7), wy - fys * (7 + k * 7)
            c.drawLine(bx - nx * 11, by - ny * 11, bx + nx * 11, by + ny * 11, line(colr, 4.5))
        c.save()
        c.translate(wx, wy)
        c.rotate(-math.degrees(math.atan2(fxs, fys)))
        c.scale(1.08, 1.08)
        self.hand(c, op, pt, side)
        c.restore()
        return wx, wy

    def kurti(self, c, t):
        body = skia.Path()
        body.moveTo(-66, -408)
        body.cubicTo(-30, -424, 30, -424, 66, -408)
        body.cubicTo(66, -380, 56, -340, 52, -316)
        body.cubicTo(54, -285, 68, -230, 82, -178)
        body.quadTo(0, -150, -82, -178)
        body.cubicTo(-68, -230, -54, -285, -52, -316)
        body.cubicTo(-56, -340, -66, -380, -66, -408)
        body.close()
        c.drawPath(body, fill(PINK))
        c.save()
        c.clipPath(body, doAntiAlias=True)
        # soft fold shading
        c.drawLine(-28, -330, -46, -168, line("#D91D63", 14, 90))
        c.drawLine(30, -330, 50, -168, line("#D91D63", 14, 90))
        c.drawLine(0, -372, 0, -165, line(GOLD, 4))
        for i in range(6):
            y = -350 + i * 32
            c.drawCircle(0, y, 3.4, fill(CREAM))
        # hem border with cream motifs
        hem = skia.Path()
        hem.moveTo(-90, -214)
        hem.quadTo(0, -186, 90, -214)
        c.drawPath(hem, line(GOLD, 24, 255, skia.Paint.kButt_Cap))
        hem2 = skia.Path()
        hem2.moveTo(-90, -229)
        hem2.quadTo(0, -201, 90, -229)
        c.drawPath(hem2, line(TEAL, 5, 255, skia.Paint.kButt_Cap))
        for i in range(-4, 5):
            x = i * 18
            y = -200 + (x * x) / 3000 - 17 + 4
            c.drawCircle(x, y + 13, 4.5, fill(PINK))
            c.drawCircle(x, y + 13, 1.8, fill(CREAM))
        c.restore()
        # neckline
        neck = skia.Path()
        neck.moveTo(-26, -414)
        neck.quadTo(0, -352, 26, -414)
        neck.close()
        c.drawPath(neck, fill(SKIN_D))
        q = skia.Path()
        q.moveTo(-26, -414)
        q.quadTo(0, -352, 26, -414)
        c.drawPath(q, line(GOLD, 5))

    def dupatta(self, c, t, phase, walk):
        # U-drape across the chest
        u = skia.Path()
        u.moveTo(-60, -412)
        u.quadTo(0, -322, 60, -412)
        c.drawPath(u, line(TEAL, 30))
        c.drawPath(u, line(GOLD, 3.5, 255))
        # long end falling over the left shoulder (screen left)
        sw = 7 * math.sin(t * 2.2) + 9 * walk * math.sin(phase)
        end = skia.Path()
        end.moveTo(-86, -412)
        end.cubicTo(-52, -420, -42, -412, -36, -400)
        end.cubicTo(-30 + sw * .3, -330, -34 + sw * .6, -270, -26 + sw, -190)
        end.lineTo(-84 + sw, -186)
        end.cubicTo(-90 + sw * .6, -270, -94 + sw * .3, -330, -86, -412)
        end.close()
        c.drawPath(end, fill(TEAL))
        c.save()
        c.clipPath(end, doAntiAlias=True)
        c.translate(sw * .5, 0)
        for r in range(7):
            y = -388 + r * 31
            for k in range(2):
                x = -76 + k * 34 + (r % 2) * 17 - 16
                d = skia.Path()
                d.moveTo(x, y - 11)
                d.lineTo(x + 11, y)
                d.lineTo(x, y + 11)
                d.lineTo(x - 11, y)
                d.close()
                c.drawPath(d, fill(GOLD if (r + k) % 2 == 0 else PINK))
                c.drawCircle(x, y, 3.4, fill(CREAM))
        c.restore()
        c.drawLine(-86, -190, -26 + sw, -194, line(GOLD, 9, 255, skia.Paint.kButt_Cap))
        for i in range(6):
            x = -82 + i * 11 + sw
            c.drawCircle(x, -178 + (i % 2) * 3, 4, fill(PINK))

    def braid(self, c, t, phase, walk):
        sway = 8 * math.sin(t * 2.0 + .5) + 12 * walk * math.sin(phase + 1)
        n = 11
        pts = []
        for i in range(n):
            k = i / (n - 1)
            pts.append((66 + 4 * k + sway * k * k, -430 + k * 212))
        for i, (x, y) in enumerate(pts):
            w = lerp(24, 15, i / (n - 1))
            c.save()
            c.translate(x, y)
            c.rotate((-24 if i % 2 else 24))
            oval(c, 0, 0, w * .55, w * .85, fill(HAIR))
            oval(c, -2, -3, w * .28, w * .5, fill(HAIR_L, 120))
            c.restore()
        ex, ey = pts[-1]
        c.drawRRect(skia.RRect.MakeRectXY(rect(ex - 11, ey + 6, ex + 11, ey + 18), 4, 4), fill(GOLD))
        for k in (-8, 0, 8):
            c.drawLine(ex + k * .4, ey + 18, ex + k + sway * .1, ey + 46, line(PINK, 3))
            c.drawCircle(ex + k + sway * .1, ey + 48, 5, fill(PINK if k else GOLD))

    # ------------------------------------------------------------ head
    def eye(self, c, x, openness, gx, gy, happy, wink, side):
        o = openness * (1 - wink)
        if happy > .55 or wink > .6:
            p = skia.Path()
            p.moveTo(x - 20, -510)
            p.quadTo(x, -536, x + 20, -510)
            c.drawPath(p, line(INK, 6))
            c.drawLine(x + side * 19, -512, x + side * 28, -518, line(INK, 4.5))
            return
        ry = 20 * max(o, .02)
        if o < .12:
            p = skia.Path()
            p.moveTo(x - 20, -513)
            p.quadTo(x, -503, x + 20, -513)
            c.drawPath(p, line(INK, 5.5))
            return
        c.save()
        clip = skia.Path()
        clip.addOval(rect(x - 21, -514 - ry, x + 21, -514 + ry))
        c.clipPath(clip, doAntiAlias=True)
        c.drawPaint(fill("#FFFFFF"))
        ix, iy = x + gx * 6, -513 + gy * 4
        iris = skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
            [(ix, iy - 16), (ix, iy + 16)], [col("#24100A"), col("#9A5523")], [0, 1]))
        c.drawCircle(ix, iy, 16, iris)
        c.drawCircle(ix, iy, 8, fill("#120708"))
        c.drawCircle(ix + 6, iy - 7, 5.5, fill("#FFFFFF"))
        c.drawCircle(ix - 6, iy + 7, 2.8, fill("#FFFFFF", 220))
        oval(c, x, -514 - ry, 26, 7, fill("#C9A0A8", 90))
        c.restore()
        up = skia.Path()
        up.moveTo(x - 22, -512)
        up.cubicTo(x - 14, -514 - ry * 1.3, x + 14, -514 - ry * 1.3, x + 22, -512)
        c.drawPath(up, line(INK, 6.5))
        for k, (dx, dy) in enumerate(((21, 0), (17, -8), (11, -14))):
            bx, by = x + side * dx, -512 + dy * (ry / 20)
            c.drawLine(bx, by, bx + side * (9 - k), by - 6 - k, line(INK, 3.4))
        crease = skia.Path()
        crease.moveTo(x - 17, -520 - ry)
        crease.quadTo(x, -531 - ry, x + 17, -520 - ry)
        c.drawPath(crease, line(SKIN_D, 2.4, 170))

    def mouth(self, c, m, smile, wide=0.0, rnd=0.0):
        w = (20 + 7 * smile - 4 * m) * (1 + .3 * wide - .48 * rnd)
        y0 = -458
        lip = "#C92A5C"
        if m < .08:
            p = skia.Path()
            p.moveTo(-w, y0 - 3)
            p.quadTo(-w * .4, y0 - 5 + 6 * smile, 0, y0 - 3 + 4 * smile)
            p.quadTo(w * .4, y0 - 5 + 6 * smile, w, y0 - 3)
            p.quadTo(0, y0 + 9 + 14 * smile, -w, y0 - 3)
            p.close()
            c.drawPath(p, fill(lip))
            q = skia.Path()
            q.moveTo(-w * .7, y0 + 1 + 2 * smile)
            q.quadTo(0, y0 + 3 + 9 * smile, w * .7, y0 + 1 + 2 * smile)
            c.drawPath(q, line("#FF8DAA", 2.6, 200))
            return
        h = (5 + 24 * m) * (1 + .25 * rnd - .2 * wide)
        top = y0 - 5 + smile * 2 - 8 * rnd
        op = skia.Path()
        op.moveTo(-w, y0)
        op.cubicTo(-w * .6, top, w * .6, top, w, y0)
        op.cubicTo(w * .75, y0 + h * 1.25, -w * .75, y0 + h * 1.25, -w, y0)
        op.close()
        c.drawPath(op, fill("#5E0F2B"))
        c.save()
        c.clipPath(op, doAntiAlias=True)
        c.drawRect(rect(-w, top - 4, w, y0 + 3.5), fill("#FFFFFF"))
        oval(c, 0, y0 + h * .85 + 3, w * .62, h * .42, fill("#FF6F8E"))
        c.restore()
        c.drawPath(op, line(lip, 5.5))

    def head(self, c, t, pose, m, ph, wide=0.0, rnd=0.0):
        c.save()
        c.translate(0, pose["nod"])
        c.rotate(pose["tilt"])
        # back hair
        oval(c, 0, -522, 91, 104, fill(HAIR))
        # neck
        c.drawRect(rect(-17, -450, 17, -396), fill(SKIN))
        oval(c, 0, -440, 24, 16, fill(SKIN_D, 160))
        # ears + jhumkas
        for s in (-1, 1):
            oval(c, s * 77, -505, 9, 14, fill(SKIN))
            sw = 6 * math.sin(t * 5 + s) * (0.4 + abs(pose["tilt"]) * .08) + pose["tilt"] * -.6
            c.drawCircle(s * 79, -488, 4.5, fill(GOLD))
            c.save()
            c.translate(s * 79, -482)
            c.rotate(sw)
            bell = skia.Path()
            bell.moveTo(-11, 12)
            bell.cubicTo(-11, -4, 11, -4, 11, 12)
            bell.close()
            c.drawPath(bell, fill(GOLD))
            c.drawPath(bell, line("#D98A00", 1.8))
            c.drawLine(-7, 6, 7, 6, line("#D98A00", 1.6))
            c.drawCircle(0, 17, 3.8, fill(GOLD))
            c.drawCircle(-6, 15, 2.2, fill(CREAM))
            c.drawCircle(6, 15, 2.2, fill(CREAM))
            c.restore()
        # face
        face = skia.Path()
        face.moveTo(0, -603)
        face.cubicTo(50, -603, 78, -566, 78, -516)
        face.cubicTo(78, -468, 44, -424, 0, -424)
        face.cubicTo(-44, -424, -78, -468, -78, -516)
        face.cubicTo(-78, -566, -50, -603, 0, -603)
        face.close()
        c.drawPath(face, skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeRadial(
            (-20, -540), 140, [col(SKIN_L), col(SKIN), col(SKIN_D)], [0, .58, 1])))
        turn = pose["turn"]
        fx = turn * 11   # features slide with the head turn, which reads as depth
        c.save()
        c.clipPath(face, doAntiAlias=True)
        oval(c, 0, -420, 60, 14, fill(SKIN_D, 70))
        c.restore()
        c.save()
        c.translate(fx, 0)
        for s in (-1, 1):   # soft blush
            p_ = fill(PINK, 85)
            p_.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 7))
            oval(c, s * 50, -481, 19, 11, p_)
        # brows
        br = pose["brow"] * 7
        for s in (-1, 1):
            bp = skia.Path()
            bp.moveTo(s * 14, -546 - br * .5)
            bp.quadTo(s * 32, -562 - br, s * 52, -548 - br * .6)
            c.drawPath(bp, line("#2A1418", 6.5))
        # eyes
        blink = 1.0
        bt = (t + .7) % 3.4
        if bt < .17:
            blink = abs(bt - .085) / .085
        elif ((t * 0.77 + 1.9) % 5.3) < .15:
            blink = abs(((t * .77 + 1.9) % 5.3) - .075) / .075
        op = (1 - pose["close"] * .0) * blink
        happy = pose["close"]
        self.eye(c, -32, op, pose["eyeX"], pose["eyeY"], happy, 0, -1)
        self.eye(c, 32, op, pose["eyeX"], pose["eyeY"], happy, pose["wink"], 1)
        # nose
        np_ = skia.Path()
        np_.moveTo(-5, -486)
        np_.quadTo(0, -477, 6, -486)
        c.drawPath(np_, line(SKIN_D, 3.4))
        c.drawLine(-1, -500, -3, -488, line(SKIN_D, 2, 90))
        # bindi
        c.drawCircle(0, -566, 5, fill("#C21456"))
        # mouth
        self.mouth(c, max(m, pose["mmin"] * (.6 + .4 * math.sin(t * 13) ** 2)), pose["smile"], wide, rnd)
        c.drawCircle(9, -484, 2.6, fill(GOLD))   # nose pin
        c.restore()
        # front hair
        for s in (-1, 1):
            hp = skia.Path()
            hp.moveTo(0, -610)
            hp.cubicTo(s * 56, -612, s * 92, -580, s * 91, -520)
            hp.cubicTo(s * 90, -490, s * 86, -462, s * 80, -448)
            hp.cubicTo(s * 84, -490, s * 82, -520, s * 76, -534)
            hp.cubicTo(s * 62, -566, s * 30, -580, 0, -583)
            hp.close()
            c.drawPath(hp, fill(HAIR))
            hl = skia.Path()
            hl.moveTo(s * 18, -602)
            hl.cubicTo(s * 50, -602, s * 78, -580, s * 84, -540)
            c.drawPath(hl, line(HAIR_L, 4, 140))
        c.drawLine(0, -608, 0, -583, line(SKIN_D, 2.4))
        c.drawLine(0, -606, fx * .4, -582, line(GOLD, 3))
        c.drawCircle(fx * .4, -579, 7.5, fill(GOLD))
        c.drawCircle(fx * .4, -579, 3.4, fill(PINK))
        for k in (-1, 1):
            st = skia.Path()
            st.moveTo(k * 62, -565)
            st.cubicTo(k * 84, -530, k * 62, -500, k * (74 + 4 * math.sin(t * 2.6 + k)), -462)
            c.drawPath(st, line(HAIR, 4))
        c.restore()

    # ------------------------------------------------------------ fast outline
    @staticmethod
    def _wmax(a, r, axis):
        """Sliding max over a window of 2r+1 along axis (same result as a box dilate), O(log r) passes."""
        if r <= 0:
            return a
        n = a.shape[axis]
        pad = [(0, 0), (0, 0)]
        pad[axis] = (r, r)
        a = np.pad(a, pad)
        L = 2 * r + 1
        cur, s = a, 1
        sl = lambda lo, hi: (slice(lo, hi), slice(None)) if axis == 0 else (slice(None), slice(lo, hi))
        while s * 2 <= L:
            m = cur.shape[axis] - s
            cur = np.maximum(cur[sl(0, m)], cur[sl(s, s + m)])
            s *= 2
        if s < L:
            m = cur.shape[axis] - (L - s)
            cur = np.maximum(cur[sl(0, m)], cur[sl(L - s, L - s + m)])
        return cur[sl(0, n)]

    def outline_fast(self, c, pic, bounds):
        """Dark outline = box dilate of the figure's alpha, done on the pixels with numpy.
        Skia's CPU Dilate costs ~0.9 s a frame here; this is the same maths in a few ms."""
        m = c.getTotalMatrix()
        if abs(m.getSkewX()) > 1e-6 or abs(m.getSkewY()) > 1e-6 or m.hasPerspective():
            return False
        sx, sy = abs(m.getScaleX()), abs(m.getScaleY())
        rx, ry = int(round(3.6 * sx)), int(round(3.6 * sy))
        clip = c.getDeviceClipBounds()
        dev = m.mapRect(bounds)
        x0 = max(int(math.floor(dev.left())), clip.left() - rx)
        y0 = max(int(math.floor(dev.top())), clip.top() - ry)
        x1 = min(int(math.ceil(dev.right())), clip.right() + rx)
        y1 = min(int(math.ceil(dev.bottom())), clip.bottom() + ry)
        if x1 <= x0 or y1 <= y0:
            return True
        w, h = x1 - x0, y1 - y0
        buf = np.zeros((h, w, 4), np.uint8)
        surf = skia.Surface.MakeRasterDirect(skia.ImageInfo.Make(w, h, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType), buf)
        cv = surf.getCanvas()
        cv.translate(-x0, -y0)
        cv.concat(m)
        cv.drawPicture(pic)
        a = np.ascontiguousarray(buf[:, :, 3])
        a = self._wmax(self._wmax(a, rx, 1), ry, 0)
        out = np.zeros((h, w, 4), np.uint8)
        k = a.astype(np.uint16)
        for i, v in enumerate((0x2B, 0x12, 0x40)):
            out[:, :, i] = (k * v + 127) // 255
        out[:, :, 3] = a
        img = skia.Image.fromarray(out, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
        c.save()
        c.resetMatrix()
        c.drawImage(img, x0, y0)
        c.restore()
        return True

    # ------------------------------------------------------------ whole figure
    def draw(self, c, t, pose, mouth, phase):
        """Figure with a dark outline and one consistent light from the upper left."""
        bounds = rect(-340, -760, 340, 60)
        self.shadow(c)
        rec = skia.PictureRecorder()
        self.figure(rec.beginRecording(bounds), t, pose, mouth, phase)
        pic = rec.finishRecordingAsPicture()
        if not self.outline_fast(c, pic, bounds):
            outline = skia.Paint(AntiAlias=True)
            outline.setImageFilter(skia.ImageFilters.Dilate(
                3.6, 3.6, skia.ImageFilters.ColorFilter(skia.ColorFilters.Blend(col("#2B1240"), skia.BlendMode.kSrcIn), None)))
            c.saveLayer(bounds, outline)
            c.drawPicture(pic)
            c.restore()
        c.saveLayer(bounds, None)
        c.drawPicture(pic)
        light = skia.Paint(Shader=skia.GradientShader.MakeLinear(
            [(-150, -620), (160, -120)], [col("#FFE3B0", 60), col("#FFFFFF", 0), col("#3A0F5C", 75)], [0, .45, 1]))
        light.setBlendMode(skia.BlendMode.kSrcATop)
        c.drawRect(bounds, light)
        c.restore()

    def figure(self, c, t, pose, mouth, phase):
        m, wide, rnd = mouth if isinstance(mouth, (tuple, list)) else (mouth, 0.0, 0.0)
        walk = pose["walk"]
        bob = (-5 * abs(math.sin(phase)) * walk) + pose["bounce"] * (-5 * abs(math.sin(t * 11)))
        sway = 5 * math.sin(phase) * walk + pose["lean"] * 1.6
        l = self.leg(c, -1, phase, walk, t)
        r = self.leg(c, 1, phase, walk, t)
        self.shoe(c, -1, l[0], l[1], l[2])
        self.shoe(c, 1, r[0], r[1], r[2])
        c.save()
        c.translate(sway, bob)
        c.rotate(sway * .14)
        breath = 1 + .008 * math.sin(t * 2.3)
        c.translate(0, -236)
        c.scale(1, breath)
        c.translate(0, 236)
        self.kurti(c, t)
        lf = pose["Lf"] < -60 or pose["Lu"] < 0
        rf = pose["Rf"] < -60
        if not lf:
            self.arm(c, -1, pose["Lu"], pose["Lf"], pose["Lo"], pose["Lp"], pose["sh"], pose["Ll"])
        self.dupatta(c, t, phase, walk)
        if not rf:
            self.arm(c, 1, pose["Ru"], pose["Rf"], pose["Ro"], pose["Rp"], pose["sh"], pose["Rl"])
        self.braid(c, t, phase, walk)
        self.head(c, t, pose, m, phase, wide, rnd)
        if lf:
            self.arm(c, -1, pose["Lu"], pose["Lf"], pose["Lo"], pose["Lp"], pose["sh"], pose["Ll"])
        if rf:
            self.arm(c, 1, pose["Ru"], pose["Rf"], pose["Ro"], pose["Rp"], pose["sh"], pose["Rl"])
        if pose["heart"] > .01:
            self.float_heart(c, t, pose["heart"])
        c.restore()

    def float_heart(self, c, t, k):
        for i in range(3):
            ph = (t * .7 + i / 3) % 1
            sc = (.5 + .8 * ph) * (1 if i == 0 else .6)
            x = (0, -125, 125)[i] + 8 * math.sin(t * 3 + i)
            y = -470 - ph * (170 if i == 0 else 110) - (120 if i == 0 else 0)
            a = int(255 * (1 - ph ** 3) * k)
            c.save()
            c.translate(x, y)
            c.scale(sc * 30, sc * 30)
            hp = skia.Path()
            hp.moveTo(0, .9)
            hp.cubicTo(-1.7, -.2, -.9, -1.3, 0, -.5)
            hp.cubicTo(.9, -1.3, 1.7, -.2, 0, .9)
            c.drawPath(hp, fill(PINK, a))
            c.restore()
