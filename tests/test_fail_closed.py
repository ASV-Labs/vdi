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
