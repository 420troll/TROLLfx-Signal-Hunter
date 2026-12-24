# TROLLfx Signal Hunter 0.6.3 alpha — Sample Hunter + Antenna Lab + Gain Lab

Receive-only SDRconnect companion (RSP1A). Retains the prior signal hunter, frequency library, discovery scans, live SNR graph, and SQLite history. Tested against a local simulated SDRconnect WebSocket; physical radio and Windows GUI acceptance are still required.

## Gain Lab alpha (0.6.3)

Open **GAIN LAB** from the main toolbar. It can float over SDRconnect when Always on top is enabled. This is a manual read-only receiver experiment; SDRplay's documented API does not expose RF/IF gain setters.

1. Tune a stable AM or other signal and select your current antenna and setup in the main window. Keep the antenna, frequency, demodulation, bandwidth, sample rate, and other settings unchanged. For shortwave, fading can be substantial.
2. Select one test control: RF gain, IF gain / IF AGC, RF notch, DAB notch, audio AGC, or audio limiter. Enter its actual displayed setting as a label. Mark SDRconnect's visible overload status **No**, **Yes**, or **Unknown**; this is a manual observation, not an API overload detector. Optional notes can include other hardware settings and audible distortion.
3. Capture the baseline (15 seconds default, 5–120 selectable). Its frequency and available receiver readbacks are captured automatically. Then change only the selected control in SDRconnect and measure a second trial using its new label. Do not change anything during measurement. Repeat the original label and actual A setting after B to estimate fading; the summary shows A-repeat drift.
4. Compare median SNR, delta against baseline, and API received power. A rise in power alone does not establish improved reception. The chart switches between SNR and power (power uses an offset vertical axis). The table retains all trials; the chart shows A and the last seven when there are more than eight. The highest measured SNR among trials marked no overload is highlighted in the summary, not automatically applied. Audio control tests evaluate reported RF metrics, not perceived loudness or audio quality. Use notes for those.
5. Completed trials are saved to **~/TROLLfx_Signal_Hunter/gain_lab/<session>.json** with raw sampled readings, settings, optional metadata, and best observed overload-free setting label. New session resets the baseline but preserves prior files; closing the panel hides it until reopened. A new app launch starts a new session; old JSON files remain available for analysis.

Trials are rejected if observed tuning or context changes between baseline and trial (except the intended test control), or between capture start and end, or if frequency changes during sampling. The sample-rate readback is mandatory; unsupported optional settings remain unknown, not off. The manual gain/overload labels and unexposed settings cannot be verified. A change and immediate reversal between observations may be missed. Cancelled or invalid captures are not added to the results. No device or audio settings are written by the Gain Lab itself, and your manual adjustments remain in place. Comparison ranking is descriptive, not calibrated or a guarantee of best performance.

### Windows acceptance
With a stable station and SDRconnect connected, open Gain Lab, enable Always on top, record A and B while adjusting RF gain manually, then return to A. Confirm labels stay readable, readbacks are matched, the SNR delta is sensible, and JSON is written locally. Retune or change the filter and confirm the next capture is refused. Cancel a capture and confirm no row is added. Keep Bias-T, PPM, and other controls untouched. No tests on actual hardware have been performed by the developer.

## Audio / device status and visibility (0.6.2)

- **Always on top** pins the main window (and the audio window if opened). Off by default; uncheck to return to ordinary window stacking.
- Dark combobox text, fields, dropdown list, disabled/focus states and selection colors are specified explicitly instead of inheriting native colors. Windows visual acceptance is still needed.
- **Audio / device status** reads current receiver settings, then enables supported playback controls. Click **Apply** for whole-number volume (0–100), or the explicit **Set On/Off** button for audio AGC, audio limiter, audio filters, squelch and noise reduction. Each action is checked against the server readback. Refresh after changing settings in SDRconnect. Unsupported/missing properties are marked unavailable; an unverified change is not claimed successful. Lower your playback volume before removing the limiter.
- No settings are written on open, refresh, connect, tune, or automatic scan (other than existing tuning/recording operations). Audio changes are disabled during scans and recording, and persist in SDRconnect only when explicitly requested. The API has a documented sample-rate readback and audio controls but not documented hardware RF/IF gain, IF AGC, bias-T, RF/DAB notch or PPM setters. Optional LNA / RF-notch / DAB-notch readbacks from earlier code are marked undocumented; unavailable does not mean off. Adjust hardware controls in SDRconnect Device Settings itself.
- The discovery hit threshold and pre-roll SNR trigger now have separate variables. Defaults are 8 dB and Off, respectively.

### Gain listening experiment
Use the same antenna and frequency, keep IF AGC at its existing setting initially, and set comfortable playback volume. Tune a weak station that stays on long enough to compare. If SDRconnect shows RF overload or you hear ghost signals, reduce RF gain gradually in Device Settings; watch whether SNR improves and false signals disappear. An audio limiter does not fix RF overload. Keep RF gain, notch, IF settings and other conditions fixed during antenna-comparison runs. On HF, test the broadcast notch only if strong AM/FM stations are causing overload; it can reject stations you actually want to hear. Don't change bias-T or PPM simply to improve signal strength.

API: [official SDRconnect WebSocket API](https://www.sdrplay.com/docs/SDRconnect_WebSocket_API.pdf). The mock tests validate documented audio readbacks/writes and safe rejection, not physical receiver acceptance or Windows rendering.

## World radio and local nets (0.6.1)

Added 36 receive-only presets for independent shortwave, international broadcasters, Pacific HF weather, weather fax, Victoria repeaters and HF amateur nets. See [the Victoria listening guide](WORLD_RADIO.md) for frequencies, schedules, antenna choices and sources. The library contains listening candidates, not a live broadcast schedule or a decoder.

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

## Sample Hunter 0.6

The original V5 Python filename stays in place for existing launchers. Close 0.5.1 before starting this version.

1. Tune first. Choose **Auto** for the incoming stream. For a verified dual-mono stereo source, tick **Save L mono** to halve WAV storage. This discards the right channel, including any unique audio there. Selecting Mono as the input for a stereo stream would change playback speed.
2. Click **Arm 10s**. After layout detection the meter shows the available history. Only RAM is used for pending audio. Wait for the full ten seconds if you need them. **Cancel arm** or Stop discards uncommitted history. Tuning and scanning are locked during this session.
3. Click **Capture now** and continue listening. **Stop recording** finalizes the buffered audio plus everything since capture. During Auto detection, a request waits for a reliable layout. External retunes interrupt the session.
4. Optional one-shot trigger — before arming, select an SNR in dB. The first reported SNR at or above the threshold starts saving, even if already high. Checking is roughly once a second. Short bursts can be missed. Missing SNR never triggers. Capture now still works. Stop manually. The 30-minute safety limit counts from arming. Off is the default.
5. **Samples** lists local WAVs. Select one to preview a peak waveform scaled to that file. Left-click start and right-click end or enter seconds. **Play WAV** opens the whole selected file in the system player. **Save copy** exports the selection with optional −1 dBFS peak normalization and a separate edit JSON. Refresh after a new recording. Normalization also raises background noise.

Capture metadata distinguishes input and saved channels, session start, estimated audio start, commit time, trigger and pre-roll frames. Reported RF medians cover the whole session including arming. Filename time is UTC. Keep WAVs and JSON local.

### Windows acceptance
At a stable authorized non-musical source, compare a direct recording with a fully armed capture. Confirm 480000 pre-roll frames after ten seconds, realistic duration, left-only playback speed, clean cancellation, trigger behavior, edited duration and unchanged receiver readbacks. Test with a short clip first. The local self-test uses simulated PCM and does not validate the Windows interface or live hardware.

## Record radio audio
- Connect and tune the receiver; select the actual antenna/setup. Click **Record audio**. Click **Stop recording** to finalize the WAV. Use **Open recordings** to view the local folder.
- Receives SDRconnect's documented binary type-1 signed 16-bit PCM stream at 48 kHz directly over the existing WebSocket. No microphone, virtual audio cable or extra dependencies. [API documentation](https://www.sdrplay.com/docs/SDRconnect_WebSocket_API.pdf).
- Auto detects mono/stereo from incoming byte rate (allow at least 3–5 seconds); the API does not explicitly declare channel count. Choose Mono or Stereo manually for short clips if you know the stream layout. If playback is too fast/slow or channels sound wrong, retry using the other layout. Auto detection can fail on delayed or irregular streams rather than saving an ambiguous WAV.
- Saves under `~/TROLLfx_Signal_Hunter/recordings/`. Each WAV has a JSON sidecar with UTC, antenna, actual frequency/mode/filter, median reported signal/SNR, duration and stop reason. Record only audio you are authorized to capture.
- Recording requires Record audio or explicit arming. Manual tuner and scan buttons are disabled while recording. External retunes/errors stop the capture; any finalized partial audio is marked as interrupted, with transition audio possible. Recording is capped at 30 minutes. No change to gain, Bias-T, hardware notch, memories, SDRconnect's own recording settings or audio volume.
- File format, stream commands, and capture lifecycle are tested with synthetic test PCM on a local mock server; actual SDRconnect audio format and playback still need validation.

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
- Record 10 seconds from an authorized non-musical radio signal. Verify audible playback speed, channel count, 48 kHz PCM WAV, duration, JSON metadata, stop/reconnect behavior, and unchanged receiver settings. Do not upload clips or sidecars.
- Run a real reference sweep on the connected RSP1A; verify original tuning restored; no gain/Bias-T/memory writes.
- If the receiver rejects a center change, unframe the band; log exact API diagnostics using `--diagnose SDR_diagnostics.json` if required.
- Keep existing settings and logs intact. Never change antenna power or protective ground automatically.
