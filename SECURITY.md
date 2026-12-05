# Security

VDI runs locally. It reads the video, manifest and source audio you point it at, runs ffmpeg and tesseract on
them, and writes reports. It uploads nothing.

**Network use.** `vdi release` downloads two Whisper models (through faster-whisper) and one face-detection model
on first run. The face model is pinned to a commit and checked against its SHA-256. `vdi check`, `vdi mcp` and `vdi validate` make no network calls.

**Things to know before you wire it into CI or an agent**

- Both gates mask the emails, keys and codes they find, so reports carry the kind and length, not the value.
  Reports still name your file paths and quote other on-screen text (cropped lines, small text), so treat them
  as you would the video itself.
- The MCP tool `vdi_quick_gate` will read any local video or image path the agent gives it and return findings
  that can include on-screen text. Only connect it to agents you would let read those files.
- `vdi_log_lesson` writes to disk and is off unless `VDI_ENABLE_WRITE_TOOLS=1`.
- A manifest is trusted input: it names files to read and where the report is written.

**Reporting a problem.** Open a GitHub issue for gate errors. For anything that could expose someone's data, use
GitHub's private vulnerability reporting if it is enabled on this repository; if it is not, open an issue that
says only "security report" and a maintainer will arrange a private channel.
