from myra import looks, settings

class FakePin:
    """Stands in for myra.pinterest: two boards, three outfit pins and two video pins. Reads only; nothing is posted."""
    def call(self, method, path, **kw):
        assert method == "GET"
        if path == "boards":
            return {"items": [{"id": "b1", "name": "Myra Looks"}, {"id": "b2", "name": "Myra Video Looks"}]}
        if path == "boards/b1/pins":
            return {"items": [
                {"id": "11", "title": "Sage green chanderi kurta set", "description": "Beautiful girl in Fabindia kurta for summer #ethnic https://x.y/z"},
                {"id": "12", "title": "Camel wool overcoat", "description": "winter coat with cream turtleneck, travel look"},
                {"id": "13", "title": "Red bikini", "description": "beach"},
                {"id": "14", "title": "My cat", "description": "so cute"}]}
        if path == "boards/b2/pins":
            return {"items": [{"id": "21", "title": "Golden hour slow push-in", "description": "warm tones film grain, hair moving gently"},
                              {"id": "22", "title": "Sexy slow motion", "description": "golden hour"}]}
        raise AssertionError(path)

def test_outfit_rules():
    o = looks.outfit_from_text("Beautiful girl in Zara ivory silk shirt with camel wool trousers for office")
    assert "zara" not in o["description"] and "girl" not in o["description"]
    assert "ivory" in o["description"] and "business" in o["occasions"]
    assert looks.outfit_from_text("red bikini beach") is None
    assert looks.outfit_from_text("my cat is cute") is None

def test_video_rules():
    assert "golden hour" in looks.video_look_from_text("golden hour, slow push-in, film grain")
    assert looks.video_look_from_text("sexy golden hour slow push-in") is None

def test_sync_is_idempotent_and_text_only(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ROOT", str(tmp_path))
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    a = looks.sync(FakePin())
    assert (a["outfits"], a["video_looks"]) == (2, 1)
    b = looks.sync(FakePin())
    assert (b["outfits"], b["video_looks"]) == (0, 0)
    for o in looks.outfits():
        assert set(o) >= {"id", "description", "bands", "occasions"}
        assert "http" not in o["description"]
    assert looks.video_looks()

def test_pinterest_down_still_reads_text_file(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ROOT", str(tmp_path))
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    (tmp_path / "fashion").mkdir()
    (tmp_path / "fashion" / "look_ideas.txt").write_text("# ideas\nivory linen kaftan resort\nvideo: soft window light, slow pan, muted tones\n")
    class Down:
        def call(self, *a, **k): raise RuntimeError("401")
    r = looks.sync(Down())
    assert r["outfits"] == 1 and r["video_looks"] == 1 and r["notes"]

def test_video_style_is_safe_and_deterministic(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ROOT", str(tmp_path))
    assert looks.video_style(5) == {"move": None, "grade": ""}  # nothing saved: no change to the Reel
    (tmp_path / "fashion").mkdir()
    (tmp_path / "fashion" / "pinterest_looks.yaml").write_text("video_looks:\n- {id: a, look: 'golden hour, slow push-in, warm tones, film grain'}\n")
    s = looks.video_style(7)
    assert s["move"] == 0 and "colorbalance" in s["grade"] and "noise" in s["grade"]
    monkeypatch.setenv("LOOKS_STYLE", "NO")
    assert looks.video_style(7) == {"move": None, "grade": ""}
