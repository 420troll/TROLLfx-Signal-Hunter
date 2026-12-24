# TROLLfx Signal Hunter 0.5 — Antenna Lab

Receive-only SDRconnect companion (RSP1A). Retains the prior signal hunter, frequency library, discovery scans, live SNR graph, and SQLite history. Tested against a local simulated SDRconnect WebSocket; physical radio and Windows GUI acceptance are still required.

## Windows
Clone once, then use `git pull` for updates.

```powershell
git clone https://github.com/420troll/TROLLfx-Signal-Hunter.git
cd TROLLfx-Signal-Hunter
```

Use Python 3.10+ with Tk (standard Windows Python installer).
```powershell
py -m pip install -r requirements.txt
py TROLLfx_Signal_Hunter_V5.py --self-test
py TROLLfx_Signal_Hunter_V5.py
```
Close earlier Signal Hunter versions; keep SDRconnect running with its WebSocket server on ws://127.0.0.1:5454. In SDRconnect deselect the active Bands button (unframe) before cross-band scans. Start the receiver. Click Connect, then ANTENNA LAB.

## Experiment
1. Select Reference (11 target channels, about 5.2 min minimum per pass at 5 s dwell; timing excludes tuning/API overhead) or 40m + 20m survey (73 target channels, ~12.4 min minimum). Reference includes 5/10/15 MHz time signals, 40m and 20m FT8 and activity candidates. FT8 and WWV have extended dwell.
2. Select A: original circular powered MLA-30+. Use its correct power supply. Confirm the antenna is connected, note power/orientation in Variant if useful.
3. Run B: outside long wire as currently configured with its RF return. Do not alter protective grounding or make unsafe connections to plumbing.
4. Run C: same long wire and feedline with a separate experimental RF counterpoise, only if RF return can be changed without removing any bonding/lightning protection. Suggested initial 5 m insulated wire, then test 10 m as a separate variant if space permits. Keep away from power wiring, power lines, and people. Do not swap in a storm; power down/disconnect safely for swaps.
5. Repeat A (same profile **and** variant label) to see whether conditions changed during the experiment. Keep RF gain, sample rate, filters, and other settings identical as far as possible. If SDRconnect stops/disconnects during a swap, restart it and reconnect Signal Hunter.
6. Overlay median SNR and received power versus frequency; compare paired SNR deltas for identical frequencies, demodulation, bandwidth and reported receiver context. Low-SNR power is a contextual proxy only, never calibrated noise PSD. A repeated baseline helps identify fading, not eliminate it.
7. Export the current campaign CSV. Readings are stored in the existing local SQLite journal (~/TROLLfx_Signal_Hunter/measurements.sqlite3). A session with at least one stored row can be reopened after restart.

The app never writes gain, notch filters, Bias-T or memory settings. It verifies frequency/mode/filter, aborts on changed observed settings and attempts original frequency/centre/mode/filter restoration, including on Stop. Check status for restore errors. Settings not reported by the API remain unknown—comparison cannot establish antenna gain, loss, impedance or SWR. No live FFT is obtained by a stepped scan; no measurements are fabricated. Test frequencies are listening candidates, not guaranteed active. User performs all physical changes.

## Codex acceptance
- Run `--self-test` and verify GUI opens on Windows.
- Verify antenna lab can reopen sessions, export CSV and plot all passes.
- Run a real reference sweep on the connected RSP1A; verify original tuning restored; no gain/Bias-T/memory writes.
- If the receiver rejects a center change, unframe the band; log exact API diagnostics using `--diagnose SDR_diagnostics.json` if required.
- Keep existing settings and logs intact. Never change antenna power or protective ground automatically.
