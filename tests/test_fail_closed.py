"""A check that could not run, or measured nothing, must never read as a pass. One test per path that used to."""
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from vdi import check, cli, release  # noqa: E402


# ── quick check ──────────────────────────────────────────────────────────────

def _script_diff(tmp_path, script, said, accepted=None):
    (tmp_path / "s.txt").write_text(script, encoding="utf-8")
    (tmp_path / "t.txt").write_text(said, encoding="utf-8")
    acc = None
    if accepted is not None:
        (tmp_path / "a.txt").write_text(accepted, encoding="utf-8")
        acc = str(tmp_path / "a.txt")
    return check._script_diff(str(tmp_path / "t.txt"), str(tmp_path / "s.txt"), acc)


def test_unrelated_accepted_pair_does_not_excuse_a_deletion(tmp_path):
    r = _script_diff(tmp_path, "alpha beta gamma delta epsilon zeta", "alpha beta delta epsilon zeta", "foo => beta gamma\n")
    assert r["status"] == "FAIL"


def test_accepted_deletion_at_its_own_place_passes(tmp_path):
    r = _script_diff(tmp_path, "we will ship it on friday", "we ship it on friday", "we ship => we will ship\n")
    assert r["status"] == "PASS" and r["measured"]["accepted"] == 1


def test_accepted_pair_is_tied_to_its_place(tmp_path):
    # "the" -> "a" is accepted inside "fixes the miss" only; the same swap elsewhere is still a deviation
    r = _script_diff(tmp_path, "it fixes the miss and checks the claim", "it fixes a miss and checks a claim",
                     "fixes a miss => fixes the miss\n")
    assert r["status"] == "FAIL" and r["measured"] == {"deviations": 2, "accepted": 1}


def test_unknown_check_id_is_rejected(tmp_path):
    f = tmp_path / "x.mp4"
    f.write_bytes(b"not a video")
    with pytest.raises(ValueError, match="unknown check id"):
        check.run(str(f), only=["G-NOPE"])


def test_res_blocking_only_applies_to_not_run():
    assert check._res("G-PII", "NOT_RUN", blocking=True)["blocking"] is True
    assert check._res("G-PII", "PASS", blocking=True)["blocking"] is False


class _Args:
    video = platform = transcript = script = accepted = joins = only = max_duration = out = None
    ads = json = allow_partial = False
    ocr_fps = 2.0


@pytest.mark.parametrize("verdict,allow,code", [("FAIL", False, 1), ("INCOMPLETE", False, 2), ("INCOMPLETE", True, 0),
                                                ("PASS-AUTOMATED", False, 0)])
def test_cli_exit_codes(monkeypatch, tmp_path, capsys, verdict, allow, code):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    monkeypatch.setattr(cli, "require", lambda **k: None)
    monkeypatch.setattr(check, "run", lambda *a, **k: {"verdict": verdict})
    monkeypatch.setattr(check, "format_report", lambda rep: rep["verdict"])
    a = _Args()
    a.video, a.platform, a.allow_partial = str(f), "youtube-shorts", allow
    assert cli._check(a) == code


# ── release gate ─────────────────────────────────────────────────────────────

GOOD_MANIFEST = {"id": "t", "script_text": "hello there", "source_audio": [{"path": "a.wav"}], "evidence_beats": []}


def test_manifest_valid():
    assert release.validate_manifest(GOOD_MANIFEST) == []


def test_manifest_misspelt_key_is_a_problem():
    m = dict(GOOD_MANIFEST)
    m["evidence_beat"] = m.pop("evidence_beats")
    probs = release.validate_manifest(m)
    assert any("unknown key 'evidence_beat'" in p for p in probs)
    assert any("evidence_beats" in p and "required" in p for p in probs)


def test_manifest_empty_is_a_problem():
    assert len(release.validate_manifest({})) >= 4


def test_manifest_comment_keys_allowed():
    assert release.validate_manifest({**GOOD_MANIFEST, "_todo": "x", "note": "y"}) == []


@pytest.mark.parametrize("path", sorted((REPO / "examples").rglob("*.manifest.json")), ids=lambda p: p.name)
def test_example_manifests_validate(path):
    assert release.validate_manifest(json.loads(path.read_text(encoding="utf-8"))) == []


def test_not_run_is_never_a_pass():
    r = release.not_run("x", "nothing to measure")
    assert r["status"] == "NOT_RUN" and r["blocking"] is False
    assert release.not_run("x", "skipped", blocking=True)["blocking"] is True


def test_no_evidence_beats_is_not_run():
    pytest.importorskip("numpy")
    r, rows = release.check_evidence([], {}, (1080, 1920), [])
    assert r["status"] == "NOT_RUN" and rows == []


def test_no_caption_events_with_a_band_blocks():
    r = release.check_caption_clearance([], {})
    assert r["status"] == "NOT_RUN" and r["blocking"] is True
    rs = release.check_captions([], [], [], [], {}, (1080, 1920))
    assert [x["status"] for x in rs] == ["NOT_RUN"] and rs[0]["blocking"] is True


def test_no_joins_is_not_run():
    np = pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    rng = np.random.default_rng(0)
    r = release.check_join_levels((rng.standard_normal(48000 * 2) * 0.05).astype("float32"), [])
    assert r["status"] == "NOT_RUN"


def test_release_exit_code_for_invalid_manifest(tmp_path, monkeypatch, capsys):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    m = tmp_path / "m.json"
    m.write_text(json.dumps({"id": "t", "evidence_beat": []}), encoding="utf-8")
    monkeypatch.setattr(release, "preflight", lambda a: None)
    assert release.main([str(v), "--manifest", str(m), "--out", str(tmp_path / "o")]) == 2
    assert "does not match" in capsys.readouterr().err


# ── names, masking and paths ─────────────────────────────────────────────────

@pytest.mark.parametrize("name,canon", [("shorts", "youtube-shorts"), ("YouTube Shorts", "youtube-shorts"),
                                        ("youtube-shorts", "youtube-shorts"), ("reels", "instagram-reels"),
                                        ("Instagram_Reels", "instagram-reels"), ("twitter", "x"), ("tiktok", "tiktok")])
def test_platform_spellings(name, canon):
    from vdi import knowledge
    assert knowledge.canonical_platform(name) == canon
    assert knowledge.platform_spec(name)["key"] == canon


@pytest.mark.parametrize("name", ["youtube-shorts", "YouTube Shorts", "shorts", "instagram-reels", "tiktok, reels", "all"])
def test_brief_accepts_the_names_check_uses(name):
    from vdi.corpus import corpus
    r = corpus().brief("product-demo", name, 45, True, True)
    assert "error" not in r, r.get("error")


def test_brief_names_platforms_it_has_no_notes_for():
    from vdi.corpus import corpus
    assert "linkedin" in corpus().brief("product-demo", "linkedin", 45, True, True)["error"]


def test_tiktok_length_does_not_cite_an_instagram_source():
    from vdi import knowledge
    assert knowledge.platform_spec("tiktok")["max_duration_s"]["source"] != "reels-length"


def test_check_masks_what_it_finds():
    assert "jane@example.org" not in check._mask("email", "jane@example.org")
    assert check._mask("api key", "sk-abcdefghijklmnop") == "[redacted, 19 chars]"
    assert check._mask("plan wall", "PLAN_REQUIRED") == "PLAN_REQUIRED"


@pytest.mark.parametrize("addr", ["jane@uni.edu", "sam@agency.gov", "kim@firma.de", "pat@corp.co.uk", "ann@site.com", "joe@startup.xyz"])
def test_release_email_pattern_is_general(addr):
    assert dict(release.PII)["email"].search(f"contact {addr} today")


@pytest.mark.parametrize("text", ["logo@2x.png", "lodash@4.17.21", "icon@3x.svg"])
def test_release_email_pattern_skips_file_names_and_versions(text):
    assert not dict(release.PII)["email"].search(text)


def test_face_model_is_pinned_and_checksummed():
    assert release.YUNET_COMMIT in release.YUNET_URL and "/main/" not in release.YUNET_URL
    assert len(release.YUNET_SHA256) == 64


# ── second independent review (round 3): what the first set of fixes left open ─────────────────────────────

import shutil  # noqa: E402
import subprocess  # noqa: E402


def test_accepted_single_word_excuses_one_place_only(tmp_path):
    script = "we will ship it and we will test it"
    assert _script_diff(tmp_path, script, "we ship it and we will test it", " => will\n")["status"] == "PASS"
    r = _script_diff(tmp_path, script, "we ship it and we test it", " => will\n")
    assert r["status"] == "FAIL" and r["measured"] == {"deviations": 2, "accepted": 1}
    assert _script_diff(tmp_path, script, "we ship it and we test it", " => will\n => will\n")["status"] == "PASS"


def _agreed(words):
    return [dict(w=w, t0=i * 0.3, t1=i * 0.3 + 0.25) for i, w in enumerate(words)]


def test_release_script_check_ties_a_deviation_to_its_place():
    man = dict(script_text="We will ship it. Then we will test it.", accepted_deviations=[dict(script="will", spoken="")])
    once = release.check_script(_agreed("we ship it then we will test it".split()), [], man)
    twice = release.check_script(_agreed("we ship it then we test it".split()), [], man)
    assert once["status"] == "PASS", once
    assert twice["status"] == "FAIL", twice


def test_release_script_check_passes_the_real_v3_deviations():
    man = json.loads((REPO / "examples" / "v3" / "AX-01-v3.manifest.json").read_text(encoding="utf-8"))
    spoken = " ".join(release.words_of(man["script_text"]))
    for d in man["accepted_deviations"]:
        sc, sp = " ".join(release.words_of(d["script"])), " ".join(release.words_of(d["spoken"]))
        assert f" {sc} " in f" {spoken} ", sc
        spoken = f" {spoken} ".replace(f" {sc} ", f" {sp} ", 1).strip()
    r = release.check_script(_agreed(spoken.split()), [], man)
    assert r["status"] == "PASS", r
    r = release.check_script(_agreed(spoken.split()[:-3]), [], man)   # the last three words never said
    assert r["status"] == "FAIL", r


needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    """16 s, 1080x1920, 30 fps, pink noise: a file both gates accept as a container. No speech, no text, no faces."""
    d = tmp_path_factory.mktemp("clip")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x303840:s=1080x1920:r=30:d=16",
                    "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.05:d=16:r=48000", "-c:v", "libx264",
                    "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2",
                    "-movflags", "+faststart", str(d / "v.mp4")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(d / "v.mp4"), "-vn", "-ac", "1", str(d / "src.wav")], check=True)
    return d


@needs_ffmpeg
@pytest.mark.parametrize("cid", ["G-SCRIPT-DIFF", "G-TAIL", "G-JOIN-LEVEL", "G-FACE-MATCH"])
def test_a_check_asked_for_by_name_that_does_not_run_is_incomplete(clip, cid):
    rep = check.run(str(clip / "v.mp4"), only=[cid])
    assert rep["checks"][0]["status"] == "NOT_RUN", rep["checks"][0]
    assert rep["verdict"] == "INCOMPLETE" and rep["blocked"] == [cid]


@needs_ffmpeg
def test_the_same_check_in_a_full_run_does_not_block(clip):
    rep = check.run(str(clip / "v.mp4"), only=["G-FORMAT", "G-TAIL"])
    assert rep["blocked"] == ["G-TAIL"]            # named, so it blocks
    real = shutil.which
    try:   # a default run on a machine with no OCR: the OCR checks block, the "nothing to measure" ones do not
        shutil.which = lambda n, *a, **k: None if n == "tesseract" else real(n, *a, **k)
        rep = check.run(str(clip / "v.mp4"))
    finally:
        shutil.which = real
    assert "G-SCRIPT-DIFF" not in rep["blocked"] and "G-PII" in rep["blocked"]
    assert rep["verdict"] in ("INCOMPLETE", "FAIL")


@needs_ffmpeg
def test_mov_is_not_mp4(clip):
    mov = clip / "v.mov"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip / "v.mp4"), "-c", "copy", "-movflags", "+faststart", str(mov)], check=True)
    r = check.run(str(mov), only=["G-FORMAT"])["checks"][0]
    assert r["status"] == "FAIL" and any("QuickTime" in f["detail"] for f in r["findings"]), r
    assert check.run(str(clip / "v.mp4"), only=["G-FORMAT"])["checks"][0]["status"] == "PASS"


@needs_ffmpeg
def test_surround_audio_fails_format(clip):
    s51 = clip / "v51.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip / "v.mp4"), "-c:v", "copy", "-c:a", "aac", "-ac", "6",
                    "-movflags", "+faststart", str(s51)], check=True)
    r = check.run(str(s51), only=["G-FORMAT"])["checks"][0]
    assert r["status"] == "FAIL" and any("audio channels" in f["detail"] for f in r["findings"]), r


def _ocr_frame(words, n=6, w=1080, h=1920):
    ws = [{"text": t, "box": box, "conf": 95, "line": (False, 1, 1, 1)} for t, box in words]
    return [{"i": i, "t": i / 2, "w": w, "h": h, "words": ws} for i in range(n)]


@pytest.mark.parametrize("cid,words", [
    ("G-TEXT-EDGE", [("jane.doe@example.org", (2, 600, 300, 40))]),                                    # at the left edge
    ("G-TEXT-SAFE", [("sk-test4Fq9Zt2Lm8Xw99", (300, 1850, 300, 40))]),                                # in the bottom UI zone
    ("G-TEXT-SIZE", [("contact", (200, 600, 90, 16)), ("jane.doe@example.org", (300, 600, 240, 16))]),  # too small
])
def test_layout_findings_do_not_quote_the_secret_the_pii_sweep_found(cid, words):
    out = check._ocr_checks(_ocr_frame(words), {cid, "G-PII"}, "youtube-shorts", False, 2.0)
    r = next(x for x in out if x["id"] == cid)
    assert r["status"] == "FAIL", r
    dump = json.dumps(out)
    assert "jane.doe" not in dump and "4Fq9Zt2Lm8Xw" not in dump, dump
    assert "redacted" in dump


def test_layout_findings_still_quote_ordinary_text():
    out = check._ocr_checks(_ocr_frame([("ledger", (2, 600, 120, 40))]), {"G-TEXT-EDGE"}, "youtube-shorts", False, 2.0)
    assert "ledger" in json.dumps(out)


@pytest.mark.parametrize("addr", ["ana@correo.com.py", "ion@mail.md", "sam@studio.mov"])
def test_release_email_pattern_keeps_country_endings_that_look_like_file_types(addr):
    assert dict(release.PII)["email"].search(f"write to {addr}")


@pytest.mark.parametrize("mid,name", [("../../escape", "escape"), ("/etc/passwd", "passwd"), ("a/b\\c d", "b_c_d"), ("..", "v.mp4"), ("", "v.mp4")])
def test_report_name_cannot_leave_the_output_folder(mid, name):
    assert release.report_id(mid, "/x/v.mp4") == name


def test_release_verdict():
    ok, f = dict(check="a", status="PASS"), dict(check="b", status="FAIL")
    soft, hard = dict(check="c", status="NOT_RUN", blocking=False), dict(check="d", status="NOT_RUN", blocking=True)
    assert release.verdict_of([ok, soft]) == ("PASS", [])
    assert release.verdict_of([ok, hard]) == ("INCOMPLETE", ["d"])
    assert release.verdict_of([ok, hard, f]) == ("FAIL", ["d"])


@needs_ffmpeg
def test_release_gate_end_to_end_with_stages_skipped(clip, tmp_path):
    """The release gate runs on a real file in CI (speech and OCR stages skipped: no Whisper here). Skipped stages
    must show as NOT_RUN and block, and a manifest id with a path in it must not write outside --out."""
    pytest.importorskip("scipy"); pytest.importorskip("cv2")
    man = tmp_path / "m.json"
    man.write_text(json.dumps({"id": "../../escape", "script_text": "hello there", "evidence_beats": [],
                               "source_audio": [{"path": str(clip / "src.wav"), "label": "take 1"}]}), encoding="utf-8")
    out = tmp_path / "deep" / "out"
    code = release.main([str(clip / "v.mp4"), "--manifest", str(man), "--out", str(out), "--cache", str(tmp_path / "cache"),
                         "--skip-asr", "--skip-ocr"])
    assert sorted(p.name for p in out.iterdir()) == ["escape.gate.json", "escape.gate.md"]
    assert not list(tmp_path.glob("escape*")) and not list((tmp_path / "deep").glob("escape*"))
    rep = json.loads((out / "escape.gate.json").read_text(encoding="utf-8"))
    assert code in (1, 2) and rep["verdict"] in ("FAIL", "INCOMPLETE")
    by = {c["check"]: c for c in rep["checks"]}
    for name in ("inter-sentence gaps", "PII and plan-wall sweep (OCR of every sampled frame)"):
        assert by[name]["status"] == "NOT_RUN" and by[name]["blocking"], by[name]
    assert rep["counts"]["passed"] >= 1 and len(rep["blocked"]) >= 6


def test_face_detector_errors_do_not_outlive_a_run(monkeypatch):
    import numpy as np
    release._DETECTOR_ERRORS.append("old failure")
    r = release.check_faces(np.zeros((30, 320, 180, 3), dtype=np.uint8), 30.0, [])
    assert release._DETECTOR_ERRORS == [] and r["status"] == "NOT_RUN" and not r["blocking"]


def test_lessons_inbox_for_an_installed_package_is_writable_from_anywhere(monkeypatch, tmp_path):
    from vdi import knowledge, paths
    monkeypatch.setattr(paths, "IN_CLONE", False)
    monkeypatch.delenv("VDI_CORPUS_DIR", raising=False)
    monkeypatch.delenv("VDI_LESSONS_INBOX", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.chdir("/")
    p = paths.lessons_inbox()
    assert p == tmp_path / "data" / "vdi" / "lessons-inbox.md"
    monkeypatch.setattr(knowledge, "lessons_inbox", paths.lessons_inbox)
    assert Path(knowledge.log_lesson("what", "rule", "check", "source")).is_file()


# ── the reviewer's last pass (round 4) ───────────────────────────────────────

def _tone(seconds=3.0, sr=48000, level=0.01, seed=5):
    import numpy as np
    return np.random.default_rng(seed).standard_normal(int(seconds * sr)).astype("float32") * level


def test_dropout_in_the_middle_is_found():
    x = _tone()
    x[72000:72480] = 0.0
    runs, quietest = check._dropouts(x)
    assert len(runs) == 1 and abs(runs[0][0] - 1.5) < 0.001 and quietest < -100


def test_fade_out_and_silence_at_either_end_are_not_dropouts():
    import numpy as np
    x = _tone()
    x[-7200:] *= np.linspace(1, 0, 7200) ** 3                   # 150 ms fade to digital silence
    x = np.concatenate([np.zeros(9600, "float32"), x, np.zeros(24000, "float32")])   # 0.2 s lead-in, 0.5 s of nothing after
    runs, quietest = check._dropouts(x)
    assert runs == [] and quietest > -70, (runs, quietest)


def test_a_silent_file_has_no_programme_to_judge():
    import numpy as np
    assert check._dropouts(np.zeros(48000 * 2, "float32")) == ([], None)


@pytest.mark.parametrize("secret", ["github_pat_11ABCDEF1234567890", "eyJhbGciOiJIUzI1NiIs.eyJzdWIiOiIxMjM0NTYifQ", "API_KEY=supersecret99"])
def test_quick_check_knows_the_key_shapes_the_release_gate_knows(secret):
    out = check._ocr_checks(_ocr_frame([("token", (200, 600, 90, 16)), (secret, (300, 600, 400, 16))]), {"G-PII", "G-TEXT-SIZE"},
                            "youtube-shorts", False, 2.0)
    assert next(x for x in out if x["id"] == "G-PII")["status"] == "FAIL"
    assert secret not in json.dumps(out) and secret.split("=")[-1] not in json.dumps(out)


def test_sign_in_code_on_another_line_is_masked_in_layout_findings():
    words = [("OTP:", (300, 39, 80, 30)), ("Your", (420, 38, 80, 30)), ("verification", (520, 38, 200, 30)), ("839201", (300, 1850, 140, 40))]
    out = check._ocr_checks(_ocr_frame(words), {"G-TEXT-SAFE"}, "youtube-shorts", False, 2.0)
    assert next(x for x in out if x["id"] == "G-TEXT-SAFE")["status"] == "FAIL"
    assert "839201" not in json.dumps(out)


def test_missing_tesseract_hint_is_shown_for_a_named_ocr_check(monkeypatch, tmp_path, capsys):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    real = shutil.which
    monkeypatch.setattr(cli.shutil, "which", lambda n, *a, **k: None if n == "tesseract" else (real(n, *a, **k) or "/usr/bin/" + n))
    monkeypatch.setattr(check, "run", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("stop here")))
    for only, shown in (("G-PII", True), ("G-LOUDNESS", False)):
        try:
            cli.main(["check", str(v), "--only", only])
        except BaseException:
            pass
        assert ("tesseract not found" in capsys.readouterr().err) is shown, only


def test_release_stops_when_a_named_source_file_is_missing(tmp_path, monkeypatch, capsys):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    (tmp_path / "take1.wav").write_bytes(b"x")
    m = tmp_path / "m.json"
    m.write_text(json.dumps({"id": "t", "script_text": "hi", "evidence_beats": [],
                             "source_audio": [{"path": str(tmp_path / "take1.wav")}, {"path": str(tmp_path / "missing_take2.wav")}]}), encoding="utf-8")
    monkeypatch.setattr(release, "preflight", lambda a: None)
    assert release.main([str(v), "--manifest", str(m), "--out", str(tmp_path / "o")]) == 2
    err = capsys.readouterr().err
    assert "missing_take2.wav" in err and "nothing was checked" in err and not (tmp_path / "o").exists()


@needs_ffmpeg
def test_release_says_when_the_speech_model_heard_nothing(clip, tmp_path, monkeypatch):
    pytest.importorskip("scipy"); pytest.importorskip("cv2")
    man = tmp_path / "m.json"
    man.write_text(json.dumps({"id": "quiet", "script_text": "hello there", "evidence_beats": [],
                               "source_audio": [{"path": str(clip / "src.wav")}]}), encoding="utf-8")
    monkeypatch.setattr(release, "preflight", lambda a: None)
    monkeypatch.setattr(release, "transcribe", lambda *a, **k: [])
    release.main([str(clip / "v.mp4"), "--manifest", str(man), "--out", str(tmp_path / "o"), "--cache", str(tmp_path / "c"), "--skip-ocr"])
    rep = json.loads((tmp_path / "o" / "quiet.gate.json").read_text(encoding="utf-8"))
    gaps = next(c for c in rep["checks"] if c["check"].startswith("inter-sentence gaps"))
    assert gaps["status"] == "NOT_RUN" and gaps["blocking"] and "heard no words" in json.dumps(gaps) and "skip-asr" not in json.dumps(gaps)
