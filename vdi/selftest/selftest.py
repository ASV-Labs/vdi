"""Prove the quick check: the good fixture passes every check; every bad fixture FAILS the
check it was built to break. Run: python3 -m vdi selftest   (exit 0 = quick gate proven)."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .. import check as gate
from . import make_fixtures

EXPECT_FAIL = {
    "bad_format": ["G-FORMAT"],
    "bad_loud": ["G-LOUDNESS", "G-TRUEPEAK"],
    "bad_black": ["G-BLACK"],
    "bad_flash": ["G-SHOT-MIN"],
    "bad_tail": ["G-TAIL"],
    "bad_zero": ["G-DIGITAL-ZERO"],
    "bad_join": ["G-JOIN-LEVEL"],
    "bad_edge": ["G-TEXT-EDGE"],
    "bad_safe": ["G-TEXT-SAFE"],
    "bad_small": ["G-TEXT-SIZE"],
    "bad_pii": ["G-PII"],
    "bad_face": ["G-FACE-MATCH"],
}


def main(keep: bool = False) -> int:
    import functools, builtins
    global print
    print = functools.partial(builtins.print, flush=True)  # progress shows up live in CI logs
    t0 = time.time()
    out = Path.cwd() / "vdi-selftest-fixtures" if keep else Path(tempfile.mkdtemp(prefix="vdi_fx_"))
    print(f"building fixtures in {out} …")
    fx = make_fixtures.build(out)
    print(f"  built {len(fx)} files in {time.time() - t0:.0f} s")
    failures = []

    def expect(label, cond, detail=""):
        print(f"  {'ok ' if cond else 'BAD'}  {label}" + (f" — {detail}" if detail and not cond else ""))
        if not cond:
            failures.append(label)

    print("good fixture — every check must PASS:")
    rep = gate.run(str(fx["good"]), transcript=str(out / "transcript_good.txt"), script=str(out / "script.txt"))
    for r in rep["checks"]:
        expect(f"good {r['id']} = {r['status']}", r["status"] == "PASS", f"measured={r['measured']} findings={r['findings'][:3]}")
    expect("good verdict PASS-AUTOMATED", rep["verdict"] == "PASS-AUTOMATED")

    print("known-bad fixtures — the targeted check must FAIL:")
    for name, ids in EXPECT_FAIL.items():
        r = gate.run(str(fx[name]), only=ids)
        for cid in ids:
            res = next((c for c in r["checks"] if c["id"] == cid), None)
            expect(f"{name} → {cid} FAIL", res is not None and res["status"] == "FAIL",
                   f"got {res and res['status']} measured={res and res['measured']}")
    r = gate.run(str(fx["good"]), only=["G-DURATION"], max_duration=5)
    expect("good with 5 s ceiling → G-DURATION FAIL", r["checks"][0]["status"] == "FAIL")
    r = gate.run(str(fx["good"]), only=["G-SCRIPT-DIFF"], transcript=str(out / "transcript_bad.txt"), script=str(out / "script.txt"))
    expect("ad-libbed transcript → G-SCRIPT-DIFF FAIL", r["checks"][0]["status"] == "FAIL")
    r = gate.run(str(fx["good"]), only=["G-SCRIPT-DIFF"], transcript=str(out / "transcript_bad.txt"),
                 script=str(out / "script.txt"), accepted=str(out / "accepted.txt"))
    expect("same ad-libs owner-accepted → G-SCRIPT-DIFF PASS", r["checks"][0]["status"] == "PASS", str(r["checks"][0]))
    r = gate.run(str(fx["good"]), only=["G-SCRIPT-DIFF"])
    expect("no transcript → G-SCRIPT-DIFF NOT_RUN (never PASS)", r["checks"][0]["status"] == "NOT_RUN")
    (out / "accepted_elsewhere.txt").write_text("checks all claims => checks every claim\n", encoding="utf-8")
    r = gate.run(str(fx["good"]), only=["G-SCRIPT-DIFF"], transcript=str(out / "transcript_bad.txt"),
                 script=str(out / "script.txt"), accepted=str(out / "accepted_elsewhere.txt"))
    expect("accepted deviation elsewhere in the script does not excuse these → G-SCRIPT-DIFF FAIL",
           r["checks"][0]["status"] == "FAIL", str(r["checks"][0]["measured"]))

    print("fail closed — a check that cannot run is never a pass:")
    try:
        gate.run(str(fx["good"]), only=["G-NOPE"])
        expect("unknown --only id is rejected", False, "ran without error")
    except ValueError:
        expect("unknown --only id is rejected", True)
    real_which = shutil.which
    shutil.which = lambda name, *a, **k: None if name == "tesseract" else real_which(name, *a, **k)
    try:
        r = gate.run(str(fx["bad_pii"]), only=["G-PII", "G-TEXT-EDGE"])
    finally:
        shutil.which = real_which
    expect("tesseract missing → verdict INCOMPLETE, G-PII blocked", r["verdict"] == "INCOMPLETE" and "G-PII" in r["blocked"],
           f"verdict={r['verdict']} blocked={r.get('blocked')}")
    audio_only, mkv = out / "audio_only.m4a", out / "good.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(fx["good"]), "-vn", "-c:a", "copy", str(audio_only)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(fx["good"]), "-c", "copy", str(mkv)], check=True)
    r = gate.run(str(audio_only), only=["G-PII", "G-BLACK"])
    expect("no video stream → requested video checks NOT_RUN, verdict INCOMPLETE",
           r["verdict"] == "INCOMPLETE" and {c["id"] for c in r["checks"]} == {"G-PII", "G-BLACK"}, f"{r['verdict']} {r['checks']}")
    r = gate.run(str(mkv), only=["G-FORMAT"])
    expect("MKV container → G-FORMAT FAIL", r["checks"][0]["status"] == "FAIL", str(r["checks"][0]["findings"]))
    r = gate.run(str(fx["good"]), only=["G-JOIN-LEVEL"])
    jl = r["checks"][0]
    expect("G-JOIN-LEVEL counts only cuts it measured", jl["status"] in ("PASS", "NOT_RUN")
           and all(len(row) > 1 for row in (jl["measured"] or [])), str(jl["measured"])[:160])

    print("other frame rates and sizes — the same rule, not the same number of frames or pixels:")

    def variant(src, name, *vf):
        dst = out / f"{name}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(fx[src]), *vf, "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(dst)], check=True)
        return str(dst)

    def status(path, cid):
        return next(c for c in gate.run(path, only=[cid])["checks"] if c["id"] == cid)

    r = gate.run(variant("good", "good_60", "-r", "60"))
    expect("clean file at 60 fps → nothing fails", not r["failed"], f"failed={r['failed']}")
    c = status(variant("bad_flash", "bad_flash_60", "-r", "60"), "G-SHOT-MIN")
    expect("bad_flash at 60 fps → G-SHOT-MIN FAIL", c["status"] == "FAIL", str(c["measured"]))
    c = status(variant("bad_black", "bad_black_60", "-r", "60"), "G-BLACK")
    expect("bad_black at 60 fps → G-BLACK FAIL", c["status"] == "FAIL", str(c["measured"]))
    good_720 = variant("good", "good_720", "-vf", "scale=720:1280:flags=lanczos")
    for cid in ("G-TEXT-SIZE", "G-TEXT-EDGE"):
        c = status(good_720, cid)
        expect(f"clean file at 720×1280 → {cid} PASS", c["status"] == "PASS", str(c["findings"])[:200])
    c = status(variant("bad_small", "bad_small_720", "-vf", "scale=720:1280:flags=lanczos"), "G-TEXT-SIZE")
    expect("bad_small at 720×1280 → G-TEXT-SIZE FAIL", c["status"] == "FAIL", str(c["measured"]))
    c = status(variant("bad_edge", "bad_edge_720", "-vf", "scale=720:1280:flags=lanczos"), "G-TEXT-EDGE")
    expect("bad_edge at 720×1280 → G-TEXT-EDGE FAIL", c["status"] == "FAIL", str(c["measured"]))


    if not keep:
        shutil.rmtree(out, ignore_errors=True)
    print(f"\nselftest: {'PASS — gate proven on every claimed defect class' if not failures else f'{len(failures)} FAILURE(S)'}"
          f" ({time.time() - t0:.0f} s)")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main(keep="--keep" in sys.argv))
