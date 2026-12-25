"""Renders every brand asset from code: python brand/build_assets.py  (needs: pip install playwright && playwright install chromium)"""
import asyncio
import json
from pathlib import Path

B = Path(__file__).resolve().parent
WHO = json.loads((B.parent / "identity/identity_profile.json").read_text(encoding="utf-8"))
NAME, FIRST = WHO["name"], WHO.get("first_name") or WHO["name"].split()[0]
INITIALS = FIRST[0].upper() + (WHO.get("surname") or WHO["name"].split()[-1])[0].upper()
AGE = {18: "Eighteen", 19: "Nineteen", 20: "Twenty", 21: "Twenty-one", 22: "Twenty-two", 23: "Twenty-three", 24: "Twenty-four", 25: "Twenty-five"}.get(WHO["age"], str(WHO["age"]))
OUT = B / "assets"
INK, PAPER, CHAMP, GOLD, BLACK = "#2b1d15", "#f8f3ea", "#e9dcc7", "#b08d57", "#14100d"
CSS = f"""@font-face{{font-family:Bodoni;src:url({(B/'fonts/BodoniModa.woff2').as_uri()});font-weight:400 900}}
@font-face{{font-family:Bodoni;src:url({(B/'fonts/BodoniModa-Italic.woff2').as_uri()});font-weight:400 900;font-style:italic}}
@font-face{{font-family:Hanken;src:url({(B/'fonts/HankenGrotesk.woff2').as_uri()});font-weight:100 900}}
*{{box-sizing:border-box;margin:0}}body{{background:transparent;font-family:Hanken;color:{INK}}}#a{{position:relative;overflow:hidden}}
h1{{font:400 120px/1.02 Bodoni;letter-spacing:-.02em}}p{{font-size:40px;line-height:1.42}}"""


def mark(size, ink, v):
    """The monogram. For the initials M and V it is drawn: the V already lives inside the M. Any other initials are set in the serif."""
    if INITIALS != "MV":
        return (f'<div style="width:{size}px;height:{size}px;display:grid;place-items:center;font:500 {size * .56:.0f}px/1 Bodoni;letter-spacing:-.04em;color:{ink}">'
                f'<span>{INITIALS[0]}<span style="color:{v}">{INITIALS[1]}</span></span></div>')
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 200 200" fill="none"><clipPath id="t"><path d="M0 40h200v160H0z"/></clipPath><path d="M34 158V42M166 158V42" stroke="{ink}" stroke-width="13"/>'
            f'<path d="M18 158h32M150 158h32M18 42h22M160 42h22" stroke="{ink}" stroke-width="3.5"/><path clip-path="url(#t)" d="M30 36l70 102L170 36" stroke="{v}" stroke-width="13" stroke-linejoin="miter"/></svg>')


ICON = {  # one-weight line drawings
    "Mornings": '<path d="M40 130h120M62 130a38 38 0 0 1 76 0M100 66v-22M52 86l-14-14M148 86l14-14"/>',
    "Style": '<path d="M100 74c0-12 18-10 18-24a18 18 0 0 0-36 0M100 74L36 124a6 6 0 0 0 4 10h120a6 6 0 0 0 4-10z"/>',
    "Study": '<path d="M100 62c-16-12-38-14-62-12v88c24-2 46 0 62 12 16-12 38-14 62-12V50c-24-2-46 0-62 12zM100 62v88"/>',
    "Business": '<path d="M44 152V48h112v104zM68 124V98M92 124V76M116 124V90M140 124V66"/>',
    "Travel": '<path d="M56 68h88v84H56zM82 68V44h36v24M78 68v84M122 68v84"/>',
    "Table": '<path d="M70 40h60l-6 44a24 24 0 0 1-48 0zM100 108v44M74 152h52M74 66h52"/>',
    "Home": '<path d="M42 152V96a58 58 0 0 1 116 0v56zM100 38v114M42 104h116"/>',
    "About": None,
}


def highlight(name, i):
    bg, fg = [(PAPER, INK), (CHAMP, INK), (INK, PAPER), (BLACK, CHAMP)][i % 4]
    art = mark(330, fg, GOLD) if name == "About" else f'<svg width="380" height="380" viewBox="0 0 200 200" fill="none" stroke="{fg}" stroke-width="3.6" stroke-linejoin="round" stroke-linecap="round">{ICON[name]}</svg>'
    return 1080, 1920, f'<div id="a" style="width:1080px;height:1920px;background:{bg};display:grid;place-items:center">{art}</div>'


def slide(bg, fg, body): return 1080, 1350, f'<div id="a" style="width:1080px;height:1350px;background:{bg};color:{fg};padding:96px 90px;display:flex;flex-direction:column;justify-content:space-between">{body}</div>'


def story(top, bottom, window):
    x, y, w, h = window
    hole = f'<div style="position:absolute;left:{x}px;top:{y}px;width:{w}px;height:{h}px;box-shadow:0 0 0 2400px {PAPER}"></div>'
    return 1080, 1920, f'<div id="a" style="width:1080px;height:1920px">{hole}<div style="position:absolute;left:90px;right:90px;top:{top[0]}px">{top[1]}</div><div style="position:absolute;left:90px;right:90px;top:{bottom[0]}px">{bottom[1]}</div></div>'


line = f'<div style="border-top:2px solid {INK};height:92px"></div>'
P = {
    "profile_monogram": (1080, 1080, f'<div id="a" style="width:1080px;height:1080px;background:{INK};display:grid;place-items:center">{mark(560, PAPER, GOLD)}</div>'),
    "youtube_banner": (2560, 1440, f'<div id="a" style="width:2560px;height:1440px;background:{INK};color:{PAPER};display:grid;place-items:center"><div style="width:1480px;height:400px;display:flex;align-items:center;gap:80px">{mark(330, PAPER, GOLD)}<div><h1 style="font-size:172px;white-space:nowrap">{NAME}</h1><p style="font-size:39px;margin-top:26px;color:{CHAMP}">Luxury travel, fashion and quiet everyday living.<br>A fictional, AI-generated creator.</p></div></div></div>'),
    "pinned_intro_1": slide(INK, PAPER, f'{mark(150, PAPER, GOLD)}<h1 style="font-size:172px">Hello,<br>I’m {FIRST}.</h1><p>{AGE}. Chandigarh, mostly.<br>Suitcase, always.</p>'),
    "pinned_intro_2": slide(PAPER, INK, f'<h1>One thing first: I’m not real.</h1><p style="max-width:830px">I’m a fictional character, made with AI. My family, our companies and my trips are a story. The places I dream about are real, and I’ll always tell you which is which.</p>'),
    "pinned_intro_3": slide(CHAMP, INK, f'<h1>What you’ll find here</h1><div style="font-size:44px;line-height:1.3">{"".join(f"<div style=\'border-top:2px solid {INK};padding:26px 0\'>{t}</div>" for t in ("Slow mornings", "What I’m wearing, and why", "Notes from my private lessons", "Places worth a detour", "Dinners that run late"))}</div>'),
    "story_diary": story((110, '<h1 style="font-size:92px">Today’s page</h1>'), (1530, line * 3), (90, 270, 900, 1190)),
    "story_schedule": story((110, '<h1 style="font-size:92px">The day, roughly</h1>'), (1010, line * 7), (90, 270, 900, 660)),
    "story_question": story((1130, '<h1 style="font-size:104px">Your turn.</h1>'), (1290, line * 4), (0, 0, 1080, 1040)),
}
P |= {f"highlight_{n.lower()}": highlight(n, i) for i, n in enumerate(ICON)}


async def main():
    from playwright.async_api import async_playwright
    OUT.mkdir(exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page()
        tmp = B / "_render.html"
        for name, (w, h, html) in P.items():
            tmp.write_text(f"<!doctype html><meta charset=utf-8><style>{CSS}</style>{html}", encoding="utf-8")
            await pg.set_viewport_size({"width": w, "height": h})
            await pg.goto(tmp.as_uri())
            await pg.evaluate("document.fonts.ready")
            over = await pg.evaluate("(()=>{const a=document.querySelector('#a');return a.scrollHeight>a.clientHeight+1&&!a.querySelector('[style*=box-shadow]')})()")
            assert not over, f"{name} overflows"
            await pg.screenshot(path=OUT / f"{name}.png", omit_background=True)
        tmp.unlink()
        await b.close()
    print(len(P), "assets")


if __name__ == "__main__":
    asyncio.run(main())
