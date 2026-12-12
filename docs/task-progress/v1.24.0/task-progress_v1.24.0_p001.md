# v1.24.0 workflow review

The full Python test suite passed on Apple Silicon macOS (206 tests).
The source launcher also passed its built-in self-test. A six-frame synthetic
SER exercised real project import, desktop open, quality diagnostics, preview,
and English and Chinese MP4/GIF exports. The independent preview matched the
export preview pixel for pixel. Both MP4s decoded to the end.

Small-window desktop checks covered reaching the export and station save
controls, switching languages, and opening a GIF-only result. The report
tool generated a workbook and prepared a station EML with synthetic evidence.
The independent verifier accepted the resulting local packet.

Windows and Intel macOS distributables still need release-build testing.
