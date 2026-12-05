---
id: VDI-LESSONS-003
title: "False FAILs on a clean re-cut: G-JOIN-LEVEL floor steps and a one-box G-FACE-MATCH (fixed 2026-12-05)"
status: Living document. Append; never delete a lesson, mark it superseded.
owner: ASV Labs - Video Design Intelligence
last_updated: 2026-12-05
source: AX-01 re-cut from the raw take (Remotion + v2, vdi-studio talking-head template), measured with vdi check G-JOIN-LEVEL before and after the change in vdi/check.py.
---

# G-JOIN-LEVEL: measure room tone, not "everything that isn't loud speech"

**What happened.** The AX-01 re-cut kept failing G-JOIN-LEVEL with room-tone floor steps of 4 to 8.6 dB at
tight joins, whatever the edit did to the audio (denoise, a continuous room-tone bed, crossfades). To test the
check itself we ran it on the *uncut* raw take with fake joins at the same times. The old check failed it:
5 floor steps (max 8.3 dB) out of 36 probe points. An uncut take has no joins, so those were false positives.

**Why.** The floor was the median of every 20 ms frame below the speech threshold within 1.5 s. In a tight edit
those frames are mostly word onsets, decays and soft syllables, not pauses, so the "floor" followed how much quiet
speech sat near the cut. In the re-cut, the real pauses all sat at the same level (about -38 to -43 dBFS), while the
old "floor" on one side of a join was -27 dB because that side had no pause at all.

**Rule.** Room tone is only the frames within `JOIN_GAP_DB` (6 dB) of the side's own 10th percentile, and only when
they are steady (interquartile range at most `JOIN_STEADY_DB`, 3 dB) for at least 0.15 s: a real pause. If either
side has no such pause, the floor is not measured at that join, and the check's note says how many joins that was,
so nobody reads it as a PASS on the floor.

**Check.**
- Uncut raw take, fake joins: 0 floor fails (max 1.3 dB); denoised take 0 (max 3.7 dB).
- A real +6 dB room-tone step injected at 30 s of the raw take: caught at that join only (7.6 dB).
- New selftest fixture `bad_floor` (room tone +8 dB from 3.0 to 6.0 s, voice unchanged) fails G-JOIN-LEVEL with
  floor steps of +8.1 and -8.0 dB; `good` and the other fixtures are unchanged.
- AX-01 re-cut (denoise from a room-tone profile, one continuous room-tone bed between words, speech leveller,
  per-join gain trim): speech steps max 1.06 dB at 22 joins, PASS. The floor was not measurable at its joins (no
  steady pause within 1.5 s), which the note now reports; the ear check at those joins stays on the list.

# G-FACE-MATCH: one detector box is not a measurement (same re-cut, same day)

**What happened.** The same AX-01 re-cut failed G-FACE-MATCH at 4.77 s with ΔE76 4.7, then 8.8 after a re-render.
Only one of the three sampled frames before the cut had a detected face, and its box was a different size from the
boxes after the cut (297 px vs 285-367 px), so the crop took in more forehead: L* 38.7 against 28.4-30.6 for every
other detected frame within half a second. The faces matched within about 2 ΔE; the check measured the detector.

**Rule.** Sample every frame up to 12 frames either side of a cut and take the median of at least 3 detections per
side. With fewer, the cut is not measured and the existing coverage note sends it to an eye check (WARN, never PASS).

**Check.** The re-cut: no false FAIL at 4.77 s; the measured cuts read 0.85-1.2 ΔE. Selftest `bad_face` still fails.
Cost: G-FACE-MATCH decodes up to 24 frames per cut instead of 6 (about 60 s instead of 35 s on a 42 s short).
