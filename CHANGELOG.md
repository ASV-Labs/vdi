# Changelog

## Unreleased (0.2)

Wrong results on valid video, from the audit's "gates that fail good video" list.

- **Frame rate.** A clean 60 fps file failed `G-SHOT-MIN` with 2-frame "shots". The cut detector's rule was tuned
  at 30 fps; above that it now compares every 2nd (or Nth) frame at each offset, so a one-frame flash is still
  found. The minimum shot is 0.4 s at any rate (12 frames at 30 fps) and the black-frame allowance is one 30 fps
  frame of time. Proven on the self-test fixtures re-encoded at 60 fps and on synthetic frames at 24–120 fps.
  Not yet proven on footage shot at 60 fps.
- **Frame size.** The 28 px text floor and 16 px edge margin were absolute. They now scale with the frame's short
  side from the 1080-wide frame they were measured on, and the result says when a limit was scaled. Proven on the
  fixtures at 720×1280; the scaled limits themselves are an extrapolation, not a measurement.
- **One dropout definition.** `vdi release` looked for exact zeros longer than 1 ms; `vdi check` for 4 ms below
  −80 dBFS. Both now use the second, from one function.
- **`vdi release` counts the first and last shot** when a hard cut bounds them. A fade in or out is not a shot.
- Checked end to end: `vdi release` with both Whisper models on the real v3 render gives the same 18 results as
  0.1.0 (13 FAIL, 1 WARN, 4 PASS).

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
- `vdi release`: the email pattern knew only 8 domain endings; it now matches any ending.
- `vdi release`: a manifest `id` containing `../` wrote the report outside `--out`.
- `vdi release`: the face-detection model was fetched from a moving branch with no check. It is now pinned to
  one commit and verified against its SHA-256; a failed download is reported instead of read as "no faces".
- `vdi check`, `vdi platform` and `vdi_brief` accept the same platform names (`shorts`, `youtube-shorts`,
  `YouTube Shorts`, `reels`, `instagram-reels`, ...). TikTok's length limit no longer cites an Instagram article.

### Fixed after a second independent review of this release

The first version of these fixes was reviewed by a second model before merging. It confirmed 7 fixes, could not
see 3 (its reader cut `release.py` short), and found these gaps, now closed:

- `vdi check --only <id>` still exited 0 when the one check asked for did not run (no transcript, no speech, no
  cuts, no faces). A check asked for by name that does not run now gives INCOMPLETE; so does a run where nothing
  at all was measured.
- `G-FORMAT` passed `.mov` and `.3gp` files: ffprobe reports them under the same name as MP4. It now reads the
  file's brand. It also fails surround audio and an unreadable AAC profile. Mono is accepted, with a note where
  the platform's upload spec asks for stereo.
- The text-edge, UI-zone and text-size findings quoted the on-screen text, so an email or key that sat near an
  edge was printed unmasked next to its masked PII finding. Those quotes are now masked too.
- `vdi release` kept the old script rule: one accepted deviation excused the same words anywhere. Both gates now
  share one rule: an accepted deviation excuses one place; a second place needs a second entry.
- The release gate's email pattern skipped addresses ending in `.py`, `.md` or `.mov` (real country endings). Only
  retina asset names (`logo@2x.png`) are skipped now.
- Face model: the file was re-hashed for every frame, two runs could share one partial download, and one failed
  download blocked every later run in the same process.
- `vdi log-lesson` from an installed package wrote to the working directory, which fails when an MCP client
  starts the server from `/`. It now writes to `~/.local/share/vdi/lessons-inbox.md` (or `$VDI_LESSONS_INBOX`).
- `vdi release`: zero comparable word endings with sources declared now blocks.
- The tesseract warning is printed only when an OCR check was asked for.
- CI now runs the release gate on a generated clip with the speech and OCR stages skipped.

The reviewer then ruled on that second set: all five of its merge conditions met, verdict "yes, merge and tag as
experimental". It listed follow-ups, also done here:

- `G-DIGITAL-ZERO` judges only the programme, from the first to the last sound above −60 dBFS, so a fade to
  silence at the end is not a dropout. A voice track gated to digital silence in its pauses still fails.
- `vdi check` knows the key shapes `vdi release` knows (`github_pat_…`, JWTs, `api_key=…`), and a sign-in code on
  a different line from the word "code" is masked in layout findings.
- `vdi release` stops with exit 2 when a source file named in the manifest is missing, instead of checking the
  takes it could find. A full speech run that hears no words says so (it was labelled "skipped by --skip-asr").
- `jsonschema` is checked in the release gate's pre-flight.

### Documentation

- README: corrected seven claims the code did not support, including the proof graphic's "human reviewer"
  (24 of the 59 listed blockers came from an AI review) and the "86% backed by data or a source" headline.
- New: this changelog, the audit, a security policy.

### Not changed yet (tracked in the audit)

- The two gates still use separate thresholds and separate measurement code.
- A clean 60 fps file can fail `G-SHOT-MIN`; pixel limits are not scaled to frame width.
- `vdi release` accepts only 1080×1920, 30 fps, 15–60 s. Its speech and OCR checks do not run in CI.
- Caption logic gaps; the release gate's shot check skips the first and last shot.

## 0.1.0 — 2026-11-23

First public version.
