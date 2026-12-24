# TROLLfx Signal Hunter

- Preserve the existing single-file Python/Tkinter application and its receive-only behavior.
- Use Python 3.10+ and install requirements.txt. Run `python -m py_compile TROLLfx_Signal_Hunter_V5.py` and `python TROLLfx_Signal_Hunter_V5.py --self-test` before committing.
- Do not treat mocked WebSocket tests as physical RSP1A validation. Verify actual readbacks when hardware is available.
- For live tests, ensure SDRconnect is running, WebSocket enabled and active Bands framing deselected. Capture original center, VFO, demodulator and filter, verify tuning, and restore in a finally block.
- Do not modify Bias-T, gain, notch filters, device selection, stored receiver memories, antenna power or protective grounding without explicit user authorization.
- Never publish local reception logs, user-specific settings, traces, credentials or measurements. Keep generated data outside the repository.
- Keep antenna comparisons matched by frequency, demodulator, bandwidth and observed receiver settings. Label unverified conditions, fading and noise proxies honestly.
- See README.md for the antenna test plan and hardware acceptance steps.

- Audio capture is user-triggered only, via audio_stream_enable; no native SDRconnect recording state changes. Keep WAV files and JSON sidecars local. Verify actual 48 kHz playback and channel layout on live hardware before considering capture validated. Do not publish live audio.
