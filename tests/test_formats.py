"""The quick check's limits hold at other frame rates and frame sizes (audit items 10 and 11).

Synthetic frames and fake OCR boxes only: no ffmpeg, no tesseract, so these run in a second."""
import numpy as np
import pytest

from vdi import check

H, W = 128, 72


def _flat(level, n):
    return np.full((n, H, W), level, dtype=np.uint8)


def _moving(n, seed=1):
    base = np.random.default_rng(seed).integers(0, 256, size=(H, W), dtype=np.uint8)
    return np.stack([np.roll(base, 5 * i, axis=1) for i in range(n)])


def _programme():
    """At 30 fps: a still shot, a hard cut, a shot that moves for 10 frames, a hard cut, a still shot."""
    return np.concatenate([_flat(40, 30), _flat(120, 20), _moving(10), _flat(200, 30)])


# ── frame rate ───────────────────────────────────────────────────────────────
def test_30fps_reference():
    cuts = check._cuts(_programme())
    assert cuts == [30, 50], cuts  # the cut, then one boundary where the motion starts (it runs into the next cut)


def test_doubled_frames_no_longer_read_as_two_frame_shots():
    g30 = _programme()
    g60 = np.repeat(g30, 2, axis=0)   # what a 60 fps export of 30 fps material looks like
    old = check._cuts(g60)            # the 0.1.x behaviour: every moving frame pair is a "cut"
    assert len(old) > 6
    new = check._cuts(g60, check._analysis_step(60.0))
    assert new == [2 * c for c in check._cuts(g30)], new
    _, short = check._short_shots(g60, 60.0, new)
    assert short == []


@pytest.mark.parametrize("fps,step", [(23.976, 1), (24, 1), (25, 1), (29.97, 1), (30, 1), (50, 2), (59.94, 2), (60, 2), (120, 4)])
def test_analysis_step(fps, step):
    assert check._analysis_step(fps) == step


@pytest.mark.parametrize("fps,frames,short", [(30, 12, False), (30, 11, True), (60, 24, False), (60, 23, True),
                                              (24, 10, False), (24, 9, True), (25, 10, False), (29.97, 12, False)])
def test_minimum_shot_is_a_time_not_a_frame_count(fps, frames, short):
    g = np.concatenate([_flat(40, 3 * int(fps)), _flat(200, frames), _flat(90, 3 * int(fps))])
    cuts = check._cuts(g, check._analysis_step(fps))
    _, found = check._short_shots(g, fps, cuts)
    assert bool(found) is short, (cuts, found)


@pytest.mark.parametrize("at", [120, 121])
def test_one_frame_flash_at_60fps_is_found_on_either_field(at):
    g = _flat(40, 240)
    g[at] = 230
    cuts = check._cuts(g, 2)
    _, found = check._short_shots(g, 60.0, cuts)
    assert len(found) == 1 and abs(found[0][0] - at) <= 2, found


def test_flash_is_reported_once_not_once_per_pass():
    g = _flat(40, 240)
    g[120:124] = 230                  # 4 frames at 60 fps: both passes see it
    _, found = check._short_shots(g, 60.0, check._cuts(g, 2))
    assert len(found) == 1, found


# ── frame size ───────────────────────────────────────────────────────────────
def _frames(w, h, box_h, x=200, n=6):
    words = [{"text": "ledger", "box": (x, 600, 120, box_h), "conf": 95, "line": (False, 1, 1, 1)},
             {"text": "entry", "box": (x + 140, 600, 100, box_h), "conf": 95, "line": (False, 1, 1, 1)}]
    return [{"i": i, "t": i / 2, "w": w, "h": h, "words": words} for i in range(n)]


def _status(frames, cid):
    out = check._ocr_checks(frames, {cid}, "youtube-shorts", False, 2.0)
    return next(r for r in out if r["id"] == cid)


@pytest.mark.parametrize("w,h,box_h,status", [
    (1080, 1920, 28, "PASS"), (1080, 1920, 27, "FAIL"),
    (720, 1280, 19, "PASS"), (720, 1280, 18, "FAIL"),          # 28 px at 1080 is 18.7 px at 720
    (2160, 3840, 56, "PASS"), (2160, 3840, 40, "FAIL"),        # 4K: the old absolute 28 px let 40 px text through
    (1920, 1080, 28, "PASS"), (1920, 1080, 27, "FAIL"),        # landscape: scaled by the short side
])
def test_text_size_scales_with_the_frame(w, h, box_h, status):
    r = _status(_frames(w, h, box_h), "G-TEXT-SIZE")
    assert r["status"] == status, r


@pytest.mark.parametrize("w,h,x,status", [(1080, 1920, 16, "PASS"), (1080, 1920, 12, "FAIL"),
                                          (720, 1280, 12, "PASS"), (720, 1280, 9, "FAIL"),
                                          (2160, 3840, 20, "FAIL")])
def test_edge_margin_scales_with_the_frame(w, h, x, status):
    r = _status(_frames(w, h, 60, x=x), "G-TEXT-EDGE")
    assert r["status"] == status, r


def test_scaled_limits_say_they_are_unproven():
    assert _status(_frames(1080, 1920, 28), "G-TEXT-SIZE")["note"] is None
    assert "not yet proven" in _status(_frames(720, 1280, 19), "G-TEXT-SIZE")["note"]


# ── release gate: one dropout definition, first and last shot ────────────────
import json  # noqa: E402
import shutil  # noqa: E402
import wave  # noqa: E402
from pathlib import Path  # noqa: E402

from vdi import release  # noqa: E402


def test_both_gates_use_one_dropout_definition():
    spec = json.loads((Path(release.__file__).parent / "release_data" / "gate-spec.json").read_text(encoding="utf-8"))
    d = spec["thresholds"]["dropouts"]
    assert (d["max_zero_run_ms"], d["below_dbfs"]) == (check.ZERO_RUN_MS, check.ZERO_DBFS)


def _wav(path, x, sr=48000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_release_dropout_check_finds_a_gap_that_is_not_exactly_zero(tmp_path):
    x = np.random.default_rng(3).standard_normal(48000 * 3) * 0.01      # room tone near -40 dBFS
    _wav(tmp_path / "clean.wav", x)
    gap = x.copy()
    gap[72000:72480] *= 1e-3                                             # 10 ms at about -100 dBFS: not exact zero
    _wav(tmp_path / "gap.wav", gap)
    assert release.check_dropouts(str(tmp_path / "clean.wav"))["status"] == "PASS"
    r = release.check_dropouts(str(tmp_path / "gap.wav"))
    assert r["status"] == "FAIL" and "1.50 s" in r["detail"][0], r


def _rgb(level, n, h=320, w=180):
    return np.full((n, h, w, 3), level, dtype=np.uint8)


def _shots(frames):
    return release.check_shots(np.concatenate(frames), 30.0)[0]


def test_release_shot_check_counts_the_first_and_last_shot():
    assert _shots([_rgb(40, 60), _rgb(200, 60)])["status"] == "PASS"
    assert _shots([_rgb(40, 5), _rgb(200, 60)])["status"] == "FAIL"                 # 5-frame flash at t = 0
    assert _shots([_rgb(40, 60), _rgb(200, 5)])["status"] == "FAIL"                 # 5-frame shot at the end
    assert _shots([_rgb(40, 60), _rgb(200, 5), _rgb(90, 60)])["status"] == "FAIL"   # in the middle, as before


def test_release_shot_check_does_not_fail_a_fade():
    fade_in = [_rgb(int(v), 1) for v in np.linspace(0, 200, 10)]
    fade_out = [_rgb(int(v), 1) for v in np.linspace(200, 0, 10)]
    assert _shots(fade_in + [_rgb(200, 60)])["status"] == "PASS"
    assert _shots([_rgb(200, 60)] + fade_out + [_rgb(0, 4)])["status"] == "PASS"   # 4 black frames after the fade
