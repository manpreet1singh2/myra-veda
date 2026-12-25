import json
import re

from . import settings

PHOTO = ("Professional real-world lifestyle photograph, natural colour, realistic skin with visible pores and fine texture, true fabric texture, correct anatomy and hands, "
         "physically plausible light and reflections, natural depth of field, unbranded clothing and objects, no text, no logos, no watermark")


def profile() -> dict:
    return json.loads(settings.path("identity/identity_profile.json").read_text(encoding="utf-8"))


def persona() -> dict:
    """The character's public name, in one place. `python -m myra rename` changes it everywhere."""
    p = profile()
    parts = p["name"].split()
    return {"name": p["name"], "first": p.get("first_name") or parts[0], "surname": p.get("surname") or parts[-1],
            "hashtag": p.get("hashtag") or re.sub(r"\W", "", p["name"]), "token": re.sub(r"\W", "", p["name"]).lower()}


def disclosure() -> str:
    return profile()["disclosure"].format(name=persona()["name"])


def identity_text() -> str:
    p = profile()
    f = p["face"]
    return (f"An original fictional {p['age']}-year-old adult Indian woman. Face: {f['shape']}; {f['skin']}; {f['eyes']}; {f['brows']}; {f['nose']}; {f['lips']}; {f['jaw']}; "
            f"{f['signature_mark']}. Hair: {p['hair']}. {p['body']}")


def casting() -> str:
    return (f"{identity_text()}. Front-facing head-and-shoulders portrait, looking straight into the lens, relaxed neutral expression, hair behind the shoulders, "
            f"plain ivory crew-neck top, seamless warm-grey studio background, large soft window light from the left, 85mm lens. {PHOTO}")


def with_reference(change: str) -> str:
    """Prompt for reference-conditioned generation: the images carry the identity, words carry the change."""
    mark = profile()["face"]["signature_mark"]
    return ("The same adult woman as in the reference images. Keep her identity exactly: identical face shape, eyes, nose, lips, jawline, skin tone and facial proportions, "
            f"including {mark}. {change}. {PHOTO}")


def shot(s: dict) -> str:
    return with_reference(f"New photograph: {s['camera']}. She is {s['scene']}. She wears {s['outfit']}. Hair: {s['hair']}. Jewellery: {s['jewellery']}. Light: {s['light']}. "
                          "Tasteful, elegant, unposed editorial mood")


REFERENCE_SET = {
    "front_reference": "Front-facing portrait, neutral expression, plain ivory top, warm-grey studio background, soft even light",
    "side_left": "Exact left profile view of her head and shoulders, plain ivory top, warm-grey studio background, soft light",
    "side_right": "Exact right profile view of her head and shoulders, plain ivory top, warm-grey studio background, soft light",
    "three_quarter": "Three-quarter view portrait, face turned about 40 degrees, plain ivory top, warm-grey studio background",
    "full_body": "Full-length standing photograph from head to shoes, relaxed posture, ivory knit and straight ivory trousers, plain studio background",
    "expressions/smile": "Front-facing portrait with a natural warm smile, plain ivory top, warm-grey studio background",
    "expressions/neutral": "Front-facing portrait with a calm neutral expression, lips closed, plain ivory top, warm-grey studio background",
    "expressions/laugh": "Portrait mid-laugh, candid, plain ivory top, warm-grey studio background",
    "lighting/daylight": "Portrait outdoors in overcast daylight, plain cream coat, blurred stone wall",
    "lighting/golden_hour": "Portrait in low golden-hour sunlight from the side, plain cream shirt, blurred garden",
    "lighting/evening": "Portrait indoors at night lit by a warm table lamp, plain black knit",
    "hair": "Portrait from slightly behind the shoulder showing her long espresso-brown hair clearly, face in partial profile",
}
PROFILE_VIEWS = {"side_left", "side_right", "hair", "full_body"}   # face too turned or too small for the strict score; a person checks these
