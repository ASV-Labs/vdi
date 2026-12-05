# Changelog

## 0.1.1 — 2026-12-04

The gates now fail closed. This release fixes defects found by a self-audit and an independent model review
(see [docs/audit-2026-12-04.md](docs/audit-2026-12-04.md)). **Status: experimental.**

### Behaviour changes you will notice

- **New verdict `INCOMPLETE`, exit code 2.** If a check could not run, the run is not a pass.
  - `vdi check` without tesseract used to print "checks passed" and exit 0 with the personal-data sweep skipped.
    It now exits 2. `--allow-partial` restores exit 0; the verdict still reads INCOMPLETE.
  - `vdi release --skip-asr` / `--skip-ocr` list every skipped check as NOT_RUN and exit 2.
- **`--only` rejects unknown check ids** instead of running zero checks and passing.
- **`vdi release` validates the manifest** against its schema before measuring. Unknown keys are errors, so a
  misspelt key can no longer switch a check off. Keys starting with `_` are comments.
- **`G-FORMAT` is stricter:** the container must be MP4, AAC must be the LC profile, and an MP4 whose faststart
  layout cannot be read fails instead of passing.
- **`G-DIGITAL-ZERO` counts digital silence, not only exact zeros:** a run of 4 ms where every sample is below
  −80 dBFS. The exact-zero test depended on the AAC encoder: the same 12 ms dropout that fails with ffmpeg 6.1
  passed on a CI runner with ffmpeg 9.1. The result now also reports the quietest 4 ms in the file.

### Fixed

- `vdi release` reported PASS for checks that measured nothing (evidence beats, run ids, join levels, sentence
  gaps, word endings, captions, face continuity). They now report NOT_RUN.
- A face detector that fails to load was read as "no faces" and passed. It is now reported and blocks.
- `G-JOIN-LEVEL` counted cuts where nothing could be measured.
- A requested check could be dropped without a result (video checks on an audio-only file).
- `G-SCRIPT-DIFF`: an owner-accepted deviation could excuse the same words changing elsewhere in the script. An
  accepted deviation now applies only at its own place.
- A normal install (`pip install`, pipx, `uv tool install`) had no rulebook, so `vdi mcp` and `vdi validate`
  failed. The corpus and reference docs now ship inside the package.
- `vdi_quick_gate` (MCP) ran a multi-minute job on the server's event loop.
- Running the guidance checks rewrote two tracked files. They are written only with `--write`.
- `vdi check` printed the emails and keys it found into its report, `--out` file and MCP reply. Findings are now
  masked (`email: [redacted, 21 chars]`).
- `vdi release`: the email pattern knew only 8 domain endings; it now matches any ending except file types.
- `vdi release`: a manifest `id` containing `../` wrote the report outside `--out`.
- `vdi release`: the face-detection model was fetched from a moving branch with no check. It is now pinned to
  one commit and verified against its SHA-256; a failed download is reported instead of read as "no faces".
- `vdi check`, `vdi platform` and `vdi_brief` accept the same platform names (`shorts`, `youtube-shorts`,
  `YouTube Shorts`, `reels`, `instagram-reels`, ...). TikTok's length limit no longer cites an Instagram article.

### Documentation

- README: corrected seven claims the code did not support, including the proof graphic's "human reviewer"
  (24 of the 59 listed blockers came from an AI review) and the "86% backed by data or a source" headline.
- New: this changelog, the audit, a security policy.

### Not changed yet (tracked in the audit)

- The two gates still use separate thresholds and separate measurement code.
- A clean 60 fps file can fail `G-SHOT-MIN`; pixel limits are not scaled to frame width.
- `vdi release` accepts only 1080×1920, 30 fps, 15–60 s, and its checks do not run in CI.
- Caption logic gaps; the release gate's shot check skips the first and last shot.

## 0.1.0 — 2026-11-23

First public version.
