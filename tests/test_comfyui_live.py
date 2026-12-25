"""The studio talking to a real ComfyUI. Skipped unless you point it at one:

    COMFYUI_LIVE=http://127.0.0.1:8188 .venv/bin/python -m pytest tests/test_comfyui_live.py -v

Most of these graphs use only ComfyUI's built-in image and video nodes, so no model file is needed: they prove the
studio's side of the conversation (upload, queue, wait, fetch, cancel, error messages), not the models. The validation
test asks ComfyUI itself whether the two real graphs are well formed; it needs the model files to exist, and it cancels
the jobs straight away."""
import os
import time

import pytest
from PIL import Image

from myra import backends, comfy, settings, video

LIVE = os.environ.get("COMFYUI_LIVE", "")
pytestmark = pytest.mark.skipif(not LIVE, reason="set COMFYUI_LIVE to the address of a running ComfyUI")


@pytest.fixture
def real(home):
    settings.cfg()["comfyui"].update(url=LIVE, autostart=False)
    assert comfy.version(), f"nothing answers at {LIVE}"
    pic = home / "in.png"
    Image.linear_gradient("L").resize((640, 960)).convert("RGB").save(pic)
    return pic


def film_graph(name, frames=25):
    """The same last three nodes as the Wan graph (frames -> CreateVideo -> SaveVideo), fed by a still instead of a model."""
    return {"image": {"class_type": "LoadImage", "inputs": {"image": name}},
            "size": {"class_type": "ImageScale", "inputs": {"image": ["image", 0], "upscale_method": "bilinear", "width": 704, "height": 1280, "crop": "center"}},
            "frames": {"class_type": "RepeatImageBatch", "inputs": {"image": ["size", 0], "amount": frames}},
            "video": {"class_type": "CreateVideo", "inputs": {"images": ["frames", 0], "fps": 24.0}},
            "save": {"class_type": "SaveVideo", "inputs": {"video": ["video", 0], "filename_prefix": "myra/test", "format": "auto", "codec": "auto"}}}


def test_it_answers_and_has_every_node_the_graphs_use(real):
    c = comfy.check(deep=False)
    assert c["running"] and c["version"]
    for which in ("photos", "motion"):
        assert "nodes" not in c[which]["problems"], c[which]["problems"]


def test_a_picture_goes_there_and_comes_back(real, home):
    name = comfy.upload(real)
    out = home / "out.png"
    g = {"image": {"class_type": "LoadImage", "inputs": {"image": name}},
         "scale": {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["image", 0], "upscale_method": "lanczos", "megapixels": 0.25, "resolution_steps": 1}},
         "save": {"class_type": "SaveImage", "inputs": {"images": ["scale", 0], "filename_prefix": "myra/test"}}}
    assert comfy.run(g, out, minutes=3) >= 0
    with Image.open(out) as im:
        assert im.format == "PNG" and abs(im.width * im.height - 0.25 * 1024 * 1024) < 4000 and abs(im.width / im.height - 640 / 960) < .01


def test_a_film_comes_back_as_a_film(real, home):
    out = home / "out.mp4"
    comfy.run(film_graph(comfy.upload(real)), out, minutes=5)
    i = video.probe(out)
    assert (i["width"], i["height"], i["vcodec"]) == (704, 1280, "h264") and abs(i["seconds"] - 25 / 24) < .1
    frames = list(video.clip_frames(out, 12, 30))          # and the film maker can read it
    assert len(frames) == 12 and frames[0].shape == (1920, 1080, 3)


def test_both_studio_graphs_pass_comfyuis_own_validation(real):
    for which in ("photos", "motion"):
        missing = [f["name"] for f in comfy.models()[which]["files"] if f["name"] not in comfy.listed(f["folder"])]
        if missing:
            pytest.skip(f"model files not in ComfyUI's folders: {missing}")
    name = comfy.upload(real)
    for g in (backends.comfy_image_graph("a woman in a garden", 7, [], 896, 1600), backends.comfy_image_graph("a woman in a garden", 7, [name, name, name], 896, 1600),
              backends.comfy_motion_graph(name, "she turns to the light", 7, 3.0)):
        j = comfy.api("/prompt", "POST", json={"prompt": g, "client_id": "studio-test"}).json()       # a refusal raises BackendError
        assert j["node_errors"] == {}
        comfy.cancel(j["prompt_id"])


def test_a_job_that_overruns_is_cancelled_not_left_running(real, home):
    with pytest.raises(comfy.BackendError, match="cancelled"):
        comfy.run(film_graph(comfy.upload(real), frames=240), home / "late.mp4", minutes=0.0005)
    for _ in range(40):
        q = comfy.api("/queue").json()
        if not q["queue_running"] and not q["queue_pending"]:
            break
        time.sleep(.5)
    assert not q["queue_running"] and not q["queue_pending"]


def test_refusals_come_back_as_sentences(real, home):
    with pytest.raises(comfy.BackendError, match="not-there.safetensors.* is not in ComfyUI's models folder"):
        g = backends.comfy_image_graph("a woman in a garden", 7, [], 896, 1600)
        g["unet"]["inputs"]["unet_name"] = "not-there.safetensors"
        comfy.run(g, home / "x.png")
    with pytest.raises(comfy.BackendError, match="ComfyUI refused the job"):
        comfy.run({"image": {"class_type": "LoadImage", "inputs": {"image": "never-uploaded.png"}},
                   "save": {"class_type": "SaveImage", "inputs": {"images": ["image", 0], "filename_prefix": "myra/test"}}}, home / "x.png")
