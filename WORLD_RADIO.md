# Victoria listening guide — winter 2026/27
Updated 2026-12-24. Receive-only listening candidates, not live signal reports. Times are Pacific Standard Time (PST, UTC−8) unless otherwise noted. Holiday schedules and propagation can change; identify the station by its own on-air ID. For fixed UTC events add one hour to the PST times during PDT. Local-time nets normally follow local clocks.

## Local and nationwide amateur voice nets
Use the repeater OUTPUT frequency, NFM (12 kHz) for VHF/UHF; no transmit offset or CTCSS tone is required for ordinary receive. Try the Nagoya NA-701 vertically, near a window, or the telescopic whip; the long wire is primarily an HF antenna.

| MHz | Mode | Target | Regular local schedule |
|---|---|---|---|
| 146.840 | NFM | VE7VIC WARA, Mt. McDonald | Mon night net 7pm; Tue ragchew 7pm; Wed trans-Canada IRLP 8am and ECT 7pm; Thu YL 7pm and newcomers 8:15pm |
| 146.660 | NFM | WARA Salt Spring | linked system |
| 224.140 | NFM | WARA Mt. McDonald | linked system |
| 444.875 | NFM | WARA Mt. McDonald | linked system |
| 443.575 | NFM | VE7RAA Island Trunk | intermittent |
| 147.120 | NFM | VE7RBA Saanich | intermittent |
| 146.760 | NFM | W7FEL Port Angeles | intermittent |
| 14.140 | USB | Trans Canada Net | Sunday and most Canadian statutory holidays, 1800 UTC (10am PST) |
| 3.729 | LSB | BC Public Service Net | daily 0130 UTC (5:30pm PST previous local date) |
| 3.775 | LSB | BC Northern Net | daily 0200 UTC (6pm PST previous local date) |
| 7.284 | LSB | Noontime Net 40m | daily informal portion from 10:30am Pacific |
| 3.970 | LSB | Noontime Net 75m | daily informal portion from 11:30am Pacific |

Sources: [WARA repeaters](https://www.ve7vic.ca/repeaters/), [WARA net listing](https://www.ve7vic.ca/field-day-2026/), [Victoria amateur frequencies](https://ve7alb.ca/?page=frequencies), [Trans Canada Net](https://ontars.com/TCN/index.html), [NORAC](https://www.norac.bc.ca/index.php/nets), [BC Public Service Net](https://www.bcpsn.com/), [Noontime Net](https://thenoontimenet.org/thenoontimenet/Home.html).

## Unusual and independent shortwave
Use AM at 6 kHz initially. Search 4–7 MHz after sunset and 9–18 MHz during daylight as starting points (not guaranteed). WRMI and WWCR broadcast many different programs; check their published schedules for the exact date.

| MHz | Station | Notes |
|---|---|---|
| 4.840, 5.890, 13.845 | WWCR Nashville | religious preaching, independent talk; lower channels at night; 13.845 daytime |
| 7.570, 9.455, 5.850, 9.395, 5.950 | WRMI Florida | independent/religious and international programming; 7.570 aimed west, 9.455 and 5.850 northwest; varying schedule |
| 7.490, 5.130, 6.160 | WBCQ Maine | independent shows, religious broadcasts, radio theatre; 7.490 priority |
| 7.220, 7.410 alternate | Radio Romania International | English West Coast service 0400–0500 UTC (8–9pm PST previous date); alternate not necessarily active |
| 6.075, 9.680 | KNLS Alaska | English Christian transmissions aimed toward East Asia; 0800 and 1000 UTC respectively |
| 7.390, 9.700, 11.725, 13.690, 15.720, 17.675 | RNZ Pacific | English news and Pacific programming; schedule varies. 15.720 worth trying afternoon/evening; 7.390 around early morning |
| 9.435, 11.710 | Voice of Korea | international state broadcaster; difficult DX; check language/time |

Sources: [WWCR program guide](https://wwcr.com/program-guides/WWCR_Program_Guide.pdf), [WWCR schedule](https://shortwaveschedule.com/index.php?station=5593), [WRMI](https://wrmi.net/), [WBCQ schedule](https://wbcq.com/schedule/), [RRI winter schedule](https://www.rri.ro/en/useful-information-en/how-to-listen/rri-2026-2027-winter-broadcast-frequencies-and-alternative-frequencies-id1073489.html), [KNLS EiBi B26](https://skywavedx.com/shortwave/knls-new-life-station), [RNZ EiBi B26](https://skywavedx.com/shortwave/rnz-pacific), [Voice of Korea EiBi B26](https://skywavedx.com/shortwave/voice-of-korea). Third-party schedule listings may differ; these are tuning candidates.

## Pacific marine weather
USB 2.7 kHz. Scheduled synthesized voice, not continuous. Multiple stations share channels.

| UTC | PST | MHz | Station |
|---|---|---|---|
| 0430, 1030 | 8:30pm previous evening, 2:30am | 4.426, 8.764, 13.089 | Point Reyes |
| 1630, 2230 | 8:30am, 2:30pm | 8.764, 13.089, 17.314 | Point Reyes |
| 0203, 1645 | 6:03pm previous evening, 8:45am | 6.501 | Kodiak |
| 0005, 1800 | 4:05pm previous evening, 10am | 8.764, 13.089 | Honolulu |
| 0600, 1200 | 10pm previous evening, 4am | 6.501, 8.764 | Honolulu |

[NOAA USCG broadcast schedule](https://preview.weather.gov/marine/uscg_broadcasts)

## Weather fax
Point Reyes sends marine weather charts over shortwave. USB, 3 kHz filter. The receiver dials below are 1.9 kHz below the published assigned frequencies; an external radiofax decoder is required to turn the tones into images.

| Assigned MHz | USB dial MHz |
|---|---|
| 4.346 | 4.3441 |
| 8.682 | 8.6801 |
| 12.786 | 12.7841 |
| 17.1512 | 17.1493 |
| 22.527 | 22.5251 |

[NOAA published chart schedule and frequencies](https://ocean.weather.gov/shtml/pacsch.php). Scan during scheduled transmissions, not just at random. For station checks, existing WWV/WWVH entries at 2.5, 5, 10 and 15 MHz remain useful.

## Signal Hunter
Choose an antenna profile and a library category. Local repeaters: Nagoya, telescopic, Donut WB or Custom/general. HF: long wire, MLA-30+, or Custom/general. Deselect Bands framing in SDRconnect before cross-band tuning; keep gain and antenna powering unchanged for comparisons. Select a preset and Tune selected. A silent observation is not evidence that a station is off air. Stay receive-only. The library has no automatic live broadcast schedule detection.
