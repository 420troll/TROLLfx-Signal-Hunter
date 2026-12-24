"""TROLLfx Signal Hunter 0.6.3 — SDRconnect companion, receive only.
Windows: py -m pip install "websockets>=15,<17"
Run: py TROLLfx_Signal_Hunter_V5.py
Protocol: https://sdrplay.com/websocket-api/
IMPORTANT: deselect the SDRconnect active Bands button before cross-band scans.
Logs: ~/TROLLfx_Signal_Hunter/measurements.sqlite3 (local only).
Enable WebSocket Server in SDRconnect Preferences; start your receiver there.
No automatic RF gain, Bias-T, device selection, or memory changes. Audio controls require explicit user action.
"""
import argparse, csv, json, math, queue, statistics, threading, time, sqlite3, uuid
from pathlib import Path
from collections import deque
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass

@dataclass(frozen=True)
class Preset:
    name: str
    hz: int
    mode: str
    bw: int
    group: str
    note: str = ""

PRESETS = [
    Preset("CFAX Victoria",1070000,"AM",6000,"HF"),
    Preset("160m FT8",1840000,"USB",3000,"HF"),
    Preset("WWV / WWVH 2.5",2500000,"AM",5000,"HF"),
    Preset("80m FT8",3573000,"USB",3000,"HF"),
    Preset("80m voice search",3750000,"LSB",2700,"HF"),
    Preset("WWV / WWVH 5",5000000,"AM",5000,"HF"),
    Preset("40m CW search",7025000,"CW",500,"HF"),
    Preset("40m FT8",7074000,"USB",3000,"HF"),
    Preset("40m voice search",7200000,"LSB",2700,"HF"),
    Preset("WWV / WWVH 10",10000000,"AM",5000,"HF"),
    Preset("30m FT8",10136000,"USB",3000,"HF"),
    Preset("20m FT8",14074000,"USB",3000,"HF"),
    Preset("20m voice search",14200000,"USB",2700,"HF"),
    Preset("WWV / WWVH 15",15000000,"AM",5000,"HF"),
    Preset("WWV 20",20000000,"AM",5000,"HF"),
    Preset("Marine channel 11",156550000,"NFM",12000,"VHF"),
    Preset("Marine channel 16",156800000,"NFM",12000,"VHF"),
    Preset("AIS A (RF activity only)",161975000,"NFM",15000,"VHF"),
    Preset("AIS B (RF activity only)",162025000,"NFM",15000,"VHF"),
    Preset("Victoria marine weather",162475000,"NFM",12000,"VHF"),
]
# Listening candidates, not a guarantee of present activity. All frequencies in Hz.
def add_targets(group, mode, bw, scale, targets, note=""):
    PRESETS.extend(Preset(name, round(f*scale), mode, bw, group, note) for f,name in targets)

add_targets("AM DX","AM",6000,1000,[
    (550,"KARI Blaine"),(600,"CKSP Surrey"),(660,"KAPS Mount Vernon"),
    (690,"CBU Vancouver"),(710,"KIRO Seattle"),(730,"CKNW Vancouver"),
    (790,"KGMI Bellingham"),(820,"KGNW Seattle"),(880,"KIXI Seattle"),
    (1000,"KNWN Seattle"),(1110,"KRPA Oak Harbor"),(1170,"KPUG Bellingham"),
    (1200,"CJRJ Vancouver"),(1320,"CHMB Vancouver"),(1340,"KWLE Anacortes"),
    (1450,"KSUH Puyallup"),(1550,"KRPI Ferndale"),(1600,"KVRI Blaine")
], "Nighttime MW skywave can extend reception; identify by on-air ID.")
add_targets("Local FM","WFM",180000,1e6,[
    (90.5,"CBC Radio One Victoria"),(91.3,"CJZN Victoria"),(92.1,"CBC Music Victoria"),
    (98.5,"CIOC Victoria"),(100.3,"CKKQ Victoria"),(103.1,"CHTT Victoria"),(107.3,"CHBE Victoria")
], "Best with VHF FM antenna; vertical or adjust orientation.")
add_targets("Regional FM","WFM",180000,1e6,[
    (88.1,"CBC Vancouver"),(93.7,"CJJR Vancouver"),(94.5,"CFBT Vancouver"),
    (96.1,"CHKG Vancouver"),(96.9,"CJAX Vancouver"),(97.7,"CBUF Vancouver")
], "Regional reception depends on terrain and antenna height.")
add_targets("Airband","AM",8000,1e6,[
    (118.8,"YYJ ATIS"),(119.7,"YYJ tower"),(121.9,"YYJ ground"),(126.4,"YYJ clearance")
], "Aircraft activity is intermittent; ATIS is the reference.")
add_targets("Aircraft tracking","WFM",180000,1e6,[(1090,"ADS-B activity")],
    "RF preview only: use an ADS-B IQ decoder for aircraft positions. Quarter-wave ~6.9 cm.")
add_targets("Marine weather","NFM",12000,1e6,[
    (162.425,"NOAA Puget Sound candidate"),(162.525,"NOAA Blaine candidate"),
    (162.550,"NOAA regional candidate")
], "Weather broadcasts may include buoy readings; not direct buoy telemetry.")
add_targets("World shortwave","AM",6000,1e6,[
    (7.390,"RNZ Pacific candidate"),(9.700,"RNZ Pacific candidate"),
    (11.725,"RNZ Pacific candidate"),(13.690,"RNZ Pacific candidate"),
    (15.720,"RNZ Pacific candidate"),(17.675,"RNZ Pacific candidate"),
    (5.130,"WBCQ candidate"),(6.160,"WBCQ candidate"),(7.490,"WBCQ candidate")
], "Seasonal frequency candidates; broadcast times and propagation vary.")
add_targets("Shortwave browse","AM",6000,1e6,[
    (3.95,"75m broadcast"),(4.85,"60m broadcast"),(6.1,"49m broadcast"),
    (7.35,"41m broadcast"),(9.6,"31m broadcast"),(11.9,"25m broadcast"),
    (13.7,"22m broadcast"),(15.4,"19m broadcast"),(17.7,"16m broadcast")
], "Starting points for exploring the band, not scheduled stations.")
# B26 (winter 2026/27) broadcast and utility candidates; see WORLD_RADIO.md.
add_targets("Independent shortwave","AM",6000,1000,[
    (4840,"WWCR Nashville 4840"),(5890,"WWCR Nashville 5890"),
], "Religious and independent talk; try after dark; check WWCR program guide.")
add_targets("Independent shortwave","AM",6000,1000,[
    (13845,"WWCR Nashville 13845"),
], "Religious and independent talk; try during daylight.")
add_targets("Independent shortwave","AM",6000,1000,[
    (7570,"WRMI Florida west beam"),(9455,"WRMI Florida northwest"),
    (5850,"WRMI Florida northwest"),(9395,"WRMI Florida north"),(5950,"WRMI Florida north")
], "Independent, religious and international programming; check WRMI schedule.")
add_targets("World shortwave","AM",6000,1000,[
    (7220,"Radio Romania International"),(7410,"Radio Romania alternate")
], "English West Coast service 04:00-05:00 UTC; alternate may be inactive.")
add_targets("World shortwave","AM",6000,1000,[
    (6075,"KNLS Alaska English"),(9680,"KNLS Alaska English")
], "Christian broadcaster aimed at East Asia; 6075 at 08 UTC, 9680 at 10 UTC.")
add_targets("World shortwave","AM",6000,1000,[
    (9435,"Voice of Korea candidate"),(11710,"Voice of Korea candidate")
], "North Korean international broadcasts; check language and schedule; difficult DX.")
add_targets("Pacific HF weather","USB",2700,1000,[
    (4426,"USCG Point Reyes night"),
], "Scheduled synthesized marine forecast 0430/1030 UTC.")
add_targets("Pacific HF weather","USB",2700,1000,[
    (8764,"USCG Pacific forecast 8764"),(13089,"USCG Pacific forecast 13089")
], "Point Reyes 0430/1030/1630/2230 UTC; also shared with Honolulu and other stations.")
add_targets("Pacific HF weather","USB",2700,1000,[
    (17314,"USCG Point Reyes day"),
], "Scheduled marine forecast 1630/2230 UTC.")
add_targets("Pacific HF weather","USB",2700,1000,[
    (6501,"USCG Kodiak / Honolulu"),
], "Kodiak 0203/1645 UTC; Honolulu 0600/1200 UTC; shared frequency.")
add_targets("Weather fax","USB",3000,1000,[
    (4344.1,"NMC fax 4346 night"),(8680.1,"NMC fax 8682"),
    (12784.1,"NMC fax 12786"),(17149.3,"NMC fax 17151.2"),
    (22525.1,"NMC fax 22527 day")
], "Point Reyes weather charts. USB dial is assigned frequency minus 1.9 kHz; external fax decoder required.")
add_targets("Victoria repeaters","NFM",12000,1e6,[
    (146.840,"VE7VIC WARA main"),
], "Local nets: Mon/Tue/Wed 7pm; Thu YL 7pm, newcomers 8:15pm; Wed Canada IRLP 8am Pacific. Holidays may vary.")
add_targets("Victoria repeaters","NFM",12000,1e6,[
    (146.660,"WARA Salt Spring"),(224.140,"WARA Mt McDonald 1.25m"),
    (444.875,"WARA Mt McDonald 70cm"),(443.575,"VE7RAA Island Trunk"),
    (147.120,"VE7RBA Saanich"),(146.760,"W7FEL Port Angeles")
], "Analog repeater output; receive only, no offset or tone needed. Activity varies.")
add_targets("HF radio nets","USB",2700,1000,[
    (14140,"Trans Canada Net"),
], "Sunday and most Canadian statutory holidays 1800 UTC (10am PST / 11am PDT).")
add_targets("HF radio nets","LSB",2700,1000,[
    (3729,"BC Public Service Net"),
], "Daily 0130 UTC (5:30pm PST / 6:30pm PDT, previous local day).")
add_targets("HF radio nets","LSB",2700,1000,[
    (3775,"BC Northern Net"),
], "Daily 0200 UTC (6pm PST / 7pm PDT, previous local day).")
add_targets("HF radio nets","LSB",2700,1000,[
    (7284,"Noontime Net 40m"),
], "Daily informal portion from 10:30am Pacific; formal portion follows.")
add_targets("HF radio nets","LSB",2700,1000,[
    (3970,"Noontime Net 75m"),
], "Daily informal portion from 11:30am Pacific; formal portion follows.")
HF_GROUPS=("40m / 20m","Amateur HF","Time signals","AM DX","HF radio nets","World shortwave","Independent shortwave","Pacific HF weather","Weather fax","Shortwave browse")
MARINE_GROUPS=("Marine weather","AIS tracking","Marine voice")
VHF_GROUPS=("Local FM","Regional FM","Airband","Victoria repeaters")+MARINE_GROUPS+("Aircraft tracking",)
PROFILES={
    "Original MLA-30+": HF_GROUPS,
    "Copper MegaLoop XL": HF_GROUPS,
    "Outdoor long wire": HF_GROUPS,
    "Long wire / water pipe": HF_GROUPS,
    "Long wire / counterpoise": HF_GROUPS,
    "Donut WB": HF_GROUPS+VHF_GROUPS,
    "Nagoya NA-701": MARINE_GROUPS+("Airband","Local FM","Regional FM","Victoria repeaters"),
    "Telescopic": VHF_GROUPS+HF_GROUPS,
    "ADS-B 1090 (planned)": ("Aircraft tracking",),
    "Marine 162 MHz (planned)": MARINE_GROUPS,
    "Airband 125 MHz (planned)": ("Airband",),
    "FM dipole (planned)": ("Local FM","Regional FM"),
    "AM loop (planned)": ("AM DX",),
    "Custom / general": HF_GROUPS+VHF_GROUPS,
}
MODES = ("AM","SAM","USB","LSB","CW","NFM","WFM")
TUNE_KEYS = ("device_center_frequency","device_vfo_frequency","demodulator","filter_bandwidth")
AUDIO_CONTROLS = {
    "audio_volume_percent": ("Playback volume (%)", "percent"),
    "agc_enable": ("Audio AGC", "bool"),
    "audio_limiters": ("Audio limiter", "bool"),
    "audio_filter": ("Audio filters", "bool"),
    "squelch_enable": ("Squelch", "bool"),
    "noise_reduction_enable": ("Noise reduction", "bool"),
}
AUDIO_READ_ONLY = {"agc_threshold":"Audio AGC threshold (API)", "device_sample_rate":"Hardware sample rate (Hz)",
                   "lna_state":"LNA state (optional / undocumented)", "rf_notch_enable":"RF notch (optional / undocumented)",
                   "dab_notch_enable":"DAB notch (optional / undocumented)"}
def audio_value(key,value):
    if key not in AUDIO_CONTROLS: raise ValueError("Not an allowed audio control")
    if AUDIO_CONTROLS[key][1]=="bool":
        v=str(value).strip().lower()
        if v not in ("true","false"): raise ValueError("Invalid Boolean")
        return v
    n=number(value)
    if n is None or not 0<=n<=100 or n!=int(n): raise ValueError("Volume must be a whole number from 0 to 100")
    return str(int(n))
def number(v):
    try:
        n = float(v)
        return n if math.isfinite(n) else None
    except (ValueError,TypeError):
        return None
def truth(v): return str(v).lower() == "true"
def utc(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def same(a,b):
    x,y = number(a), number(b)
    return x == y if x is not None and y is not None else str(a).upper()==str(b).upper()
def median(xs): return statistics.median(xs) if xs else None
def fmt(x): return "—" if x is None else f"{x:.1f}"
def select(group):
    if group=="40m / 20m": return [p for p in PRESETS if p.name.startswith(("40m","20m"))]
    if group=="Time signals": return [p for p in PRESETS if "WWV" in p.name]
    if group=="Amateur HF": return [p for p in PRESETS if p.group=="HF" and not ("WWV" in p.name or "CFAX" in p.name)]
    if group=="AM DX": return [PRESETS[0]] + [p for p in PRESETS if p.group==group]
    if group=="Marine weather": return [PRESETS[19]] + [p for p in PRESETS if p.group==group]
    if group=="AIS tracking": return PRESETS[17:19]
    if group=="Marine voice": return PRESETS[15:17]
    return [p for p in PRESETS if p.group==group]
def dwell_for(p, dwell): return max(32,dwell) if "FT8" in p.name else max(65,dwell) if "WWV" in p.name else dwell

class Radio:
    def __init__(self, url, trace=None):
        from websockets.sync.client import connect
        self.trace=trace
        self.observer=None
        self.ws=connect(url,open_timeout=4,close_timeout=1,proxy=None,compression=None)
    def close(self): self.ws.close()
    def send(self,event,prop="",value=""):
        msg={"event_type":event,"property":prop,"value":str(value)}
        if self.trace is not None: self.trace.append({"utc":utc(),"direction":"TX","message":msg})
        self.ws.send(json.dumps(msg))
    def get(self, prop, timeout=2):
        self.send("get_property",prop)
        deadline=time.monotonic()+timeout
        while True:
            left=deadline-time.monotonic()
            if left<=0: raise TimeoutError("No response: "+prop)
            raw=self.ws.recv(timeout=left)
            if self.observer is not None: self.observer(raw)
            if not isinstance(raw,str): continue
            try: m=json.loads(raw)
            except ValueError: continue
            if self.trace is not None: self.trace.append({"utc":utc(),"direction":"RX","message":m})
            if m.get("event_type")=="get_property_response" and m.get("property")==prop:
                return m.get("value")
    def require_control(self):
        if not truth(self.get("started")): raise RuntimeError("Start the RSP in SDRconnect first.")
        if not truth(self.get("can_control")): raise RuntimeError("SDRconnect does not permit hardware control.")
    def state(self): return {k:self.get(k) for k in TUNE_KEYS}
    def set_checked(self,prop,value):
        # Avoid writing unchanged settings, and allow time for hardware retuning.
        actual=self.get(prop)
        if same(actual,value): return actual
        self.send("set_property",prop,value)
        for _ in range(8):
            time.sleep(.18)
            actual=self.get(prop)
            if same(actual,value): return actual
        raise RuntimeError(f"Receiver did not accept {prop} = {value}; actual {actual}")
    def set_vfo(self,hz,center=None):
        hz=int(hz)
        current_center=number(self.get("device_center_frequency"))
        sample_rate=number(self.get("device_sample_rate"))
        # Outside the sampled window, verify the LO moved BEFORE setting the VFO.
        # This avoids silently clamping the VFO to the old passband edge.
        if current_center is not None and sample_rate and abs(hz-current_center)>sample_rate*.4:
            target=int(center) if center is not None else hz
            try:
                self.set_checked("device_center_frequency",target)
            except RuntimeError as exc:
                raise RuntimeError(str(exc)+"; SDRconnect: open Bands and click the selected band again to UNFRAME it; also check recording/centre lock.") from exc
        try:
            self.set_checked("device_vfo_frequency",hz)
        except RuntimeError:
            self.set_checked("device_center_frequency",int(center) if center is not None else hz)
            self.set_checked("device_vfo_frequency",hz)
    def apply(self,state):
        # Restoration: attempt original centre separately, verify original VFO/mode/filter.
        self.require_control()
        old=self.get("device_center_frequency")
        if not same(old,state["device_center_frequency"]):
            self.set_checked("device_center_frequency",state["device_center_frequency"])
        self.set_vfo(state["device_vfo_frequency"],state["device_center_frequency"])
        self.set_checked("demodulator",state["demodulator"])
        self.set_checked("filter_bandwidth",state["filter_bandwidth"])
        final=self.state()
        if any(not same(final[k],state[k]) for k in TUNE_KEYS):
            raise RuntimeError("Restoration incomplete: "+str(final))
        return final
    def tune(self,p):
        self.require_control()
        self.set_vfo(p.hz)
        self.set_checked("demodulator",p.mode)
        # Some modes clamp filter widths. Report actual setting instead of reverting the tune.
        try:
            self.set_checked("filter_bandwidth",p.bw)
        except RuntimeError as exc:
            print("Filter adjustment:",exc,flush=True)
        final=self.state()
        if not same(final["device_vfo_frequency"],p.hz) or not same(final["demodulator"],p.mode):
            raise RuntimeError("Tuning readback mismatch: "+str(final))
        if not (number(final["filter_bandwidth"]) or 0)>0:
            raise RuntimeError("Invalid filter bandwidth readback: "+str(final))
        return final
    def settings(self):
        # Read-only context for comparisons. Do not attempt to adjust hardware gain.
        result=[]
        for k in ("device_sample_rate","lna_state","agc_enable","agc_threshold","rf_notch_enable","dab_notch_enable","audio_filter","noise_reduction_enable"):
            try: result.append(str(self.get(k)))
            except Exception: result.append("")
        return tuple(result)
    def audio_settings(self):
        result={}
        for key in (*AUDIO_CONTROLS,*AUDIO_READ_ONLY):
            try:
                raw=self.get(key,timeout=1)
                result[key]=audio_value(key,raw) if key in AUDIO_CONTROLS else (str(raw) if raw not in ("",None) else None)
            except Exception: result[key]=None
        return result
    def set_audio(self,key,value):
        value=audio_value(key,value)
        self.require_control()
        audio_value(key,self.get(key))
        return audio_value(key,self.set_checked(key,value))
    def sample(self):
        freq=number(self.get("device_vfo_frequency"))
        power=number(self.get("signal_power"))
        snr=number(self.get("signal_snr"))
        return freq,power,snr

# Stepped receiver measurements, not FFT peak detection. Frequencies are Hz.
SWEEPS={
    "AM broadcast dial":(530000,1700000,10000,"AM",6000),
    "40m CW":(7000000,7040000,1000,"CW",500),
    "40m voice":(7125000,7299000,3000,"LSB",2700),
    "20m CW":(14000000,14060000,1000,"CW",500),
    "20m voice":(14150000,14347000,3000,"USB",2700),
    "49m shortwave":(5900000,6200000,5000,"AM",5000),
    "31m shortwave":(9400000,9900000,5000,"AM",5000),
    "25m shortwave":(11600000,12100000,5000,"AM",5000),
    "FM broadcast dial":(88100000,107900000,200000,"WFM",180000),
    "Weather channels":(162400000,162550000,25000,"NFM",12000),
}
def sweep_targets(key):
    lo,hi,step,mode,bw=SWEEPS[key]
    return [Preset(f"Hunt {hz/1e6:.6f} MHz",hz,mode,bw,"Discovery") for hz in range(lo,hi+1,step)]

FIELDS=("utc","antenna","target","frequency_hz","mode","filter_hz","power_samples",
        "snr_samples","median_power_api_db","median_snr_db","peak_snr_db","status",
        "run_id","kind","sample_rate","lna","audio_agc","agc_threshold","rf_notch","dab_notch",
        "audio_filter","noise_reduction","hit_threshold_db","hit")
DB_PATH=Path.home()/"TROLLfx_Signal_Hunter"/"measurements.sqlite3"
class Journal:
    def __init__(self,path):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(str(self.path))
        self.db.execute("CREATE TABLE IF NOT EXISTS readings (id INTEGER PRIMARY KEY,"+
            ",".join('"'+f+'" '+("REAL" if f in ("median_power_api_db","median_snr_db","peak_snr_db","hit_threshold_db") else "INTEGER" if f in ("frequency_hz","filter_hz","power_samples","snr_samples","hit") else "TEXT") for f in FIELDS)+")")
        self.db.commit()
    def add(self,row):
        self.db.execute("INSERT INTO readings ("+",".join(FIELDS)+") VALUES ("+",".join("?" for _ in FIELDS)+")",row)
        self.db.commit()
    def recent(self,limit=2000):
        return list(reversed(self.db.execute("SELECT "+",".join(FIELDS)+" FROM readings ORDER BY id DESC LIMIT ?",(limit,)).fetchall()))
    def runs(self):
        return self.db.execute("SELECT run_id, antenna, kind, MIN(utc) FROM readings WHERE kind != 'Manual' GROUP BY run_id ORDER BY MAX(id) DESC LIMIT 50").fetchall()
    def run_rows(self,run_id):
        return self.db.execute("SELECT "+",".join(FIELDS)+" FROM readings WHERE run_id=? ORDER BY id",(run_id,))
    def lab_sessions(self):
        return self.db.execute("SELECT kind, MIN(utc), MAX(utc) FROM readings WHERE kind LIKE 'Lab:%' GROUP BY kind ORDER BY MAX(id) DESC").fetchall()
    def lab_rows(self,kind):
        return self.db.execute("SELECT "+",".join(FIELDS)+" FROM readings WHERE kind=? ORDER BY id",(kind,)).fetchall()
    def all(self):
        return self.db.execute("SELECT "+",".join(FIELDS)+" FROM readings ORDER BY id")
    def close(self): self.db.close()

def measurement(antenna,p,actual,settings,powers,snrs,status,run_id,kind,threshold):
    m=median(snrs)
    hit=int(status=="complete" and len(snrs)>=2 and m is not None and m>=threshold)
    return (utc(),antenna,p.name,p.hz,p.mode,int(float(actual["filter_bandwidth"])),
            len(powers),len(snrs),median(powers),m,max(snrs) if snrs else None,status,
            run_id,kind,*settings,threshold,hit)

def report_rows(rows):
    # Group only by matched frequency/mode/filter and documented read-only context.
    # Conditions not exposed by the API and propagation can still differ.
    buckets={}
    for r in rows:
        if r[11]!="complete" or r[7]<2 or r[9] is None: continue
        key=(r[3],r[4],r[5],*r[14:22])
        if not r[14] or not r[15]: continue
        buckets.setdefault(key,{}).setdefault(r[1],[]).append(r)
    comparisons=[]; recurring=[]
    for key,ants in buckets.items():
        scores=sorted([(median([r[9] for r in rs]),a,len(rs)) for a,rs in ants.items()],reverse=True)
        if len(scores)>1:
            comparisons.append((key,scores))
        for a,rs in ants.items():
            hits=sum(r[23] for r in rs)
            quiet=[r[8] for r in rs if r[9]<=3 and r[8] is not None]
            if len(rs)>=3:
                recurring.append((key,a,len(rs),hits,median(quiet)))
    return comparisons,recurring

PLOT_METRICS={"Median SNR":9,"Peak SNR":10,"Received power":8}
def frequency_points(rows,metric):
    # Latest complete observation per channel/mode/filter, for the selected run only.
    # A stepped scan is not an instantaneous spectrum.
    index=PLOT_METRICS[metric]
    latest={}
    for row in rows:
        if row[11]!="complete" or number(row[index]) is None: continue
        latest[(row[3],row[4],row[5])]=row
    return sorted(latest.values(),key=lambda r:(r[3],r[4],r[5]))

def axis_bounds(values,minimum_span=10):
    if not values: return (0,minimum_span)
    lower=min(values); upper=max(values)
    span=max(upper-lower,minimum_span)
    mid=(upper+lower)/2
    step=10**math.floor(math.log10(span/4))
    return (math.floor((mid-span*.58)/step)*step,math.ceil((mid+span*.58)/step)*step)

RECORD_DIR=DB_PATH.parent/"recordings"
AUDIO_RATE=48000
MAX_RECORD_SECONDS=1800

def pcm_audio_frame(raw):
    """SDRconnect binary type 1: two-byte LE identifier followed by signed PCM16."""
    if not isinstance(raw,bytes) or len(raw)<2 or int.from_bytes(raw[:2],"little")!=1:
        return None
    payload=raw[2:]
    if len(payload)%2: raise ValueError("Malformed PCM16 audio frame")
    return payload

def detect_audio_channels(byte_count,elapsed):
    # Channel count is not specified by the published protocol; use measured
    # byte rate, and refuse ambiguous streams instead of mislabelling a WAV.
    if elapsed<2: return None
    ratio=byte_count/(elapsed*AUDIO_RATE*2)
    candidates=[n for n in (1,2) if abs(ratio-n)<=n*.17]
    return candidates[0] if len(candidates)==1 else None

def record_audio(radio,antenna,layout,cancel,emit,directory=RECORD_DIR,max_seconds=MAX_RECORD_SECONDS,
                 *, trigger=None, threshold=None, left_only=False):
    import os, re, wave
    directory=Path(directory)
    if not truth(radio.get("started")): raise RuntimeError("Start the receiver in SDRconnect before recording.")
    state=radio.state()
    freq=number(state["device_vfo_frequency"])
    bw=number(state["filter_bandwidth"])
    if not freq or not bw or state["demodulator"] not in MODES:
        raise RuntimeError("Cannot verify receiver frequency, mode or filter.")
    f,p,s=radio.sample()
    if f!=freq: raise RuntimeError("Receiver retuned before recording; try again.")
    directory.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    label=re.sub(r"[^A-Za-z0-9_-]+","_",antenna).strip("_")[:45] or "antenna"
    base=directory/f"{stamp}_{int(freq)}Hz_{state['demodulator']}_{label}_{uuid.uuid4().hex[:6]}"
    wavpath=base.with_suffix(".wav"); part=base.with_suffix(".wav.part"); jsonpath=base.with_suffix(".json")
    session_start=utc(); started=session_start; t0=time.monotonic(); last_packet=t0
    first_packet=None; first_size=0; received=0; frames=0; writer=None; stream_file=None
    channels={"Auto":None,"Mono":1,"Stereo":2}[layout]
    buffered=bytearray(); error=None; reason="stopped_by_user"; stream_requested=False
    snrs=[s] if s is not None else []; powers=[p] if p is not None else []
    stream_stopped=False
    armed=trigger is not None
    cause="direct" if not armed else "manual"
    pre_frames=0
    committed_at=None
    def write_pcm(data):
        nonlocal frames
        # Split only on complete interleaved sample frames; normally packets are aligned.
        if len(data)%(channels*2): raise RuntimeError("Audio packet is not aligned for the selected channel count.")
        remaining=max(0,int(max_seconds*AUDIO_RATE)-frames)
        data=data[:remaining*channels*2]
        if left_only and channels==2:
            # Preserve the left PCM16 sample exactly, even on big-endian hosts.
            data=memoryview(data).cast("H")[::2].tobytes()
        writer.writeframesraw(data)
        frames+=len(data)//(2 if left_only else channels*2)
    def begin_writer():
        nonlocal writer,stream_file
        stream_file=open(part,"xb")
        writer=wave.open(stream_file,"wb"); writer.setnchannels(1 if left_only else channels)
        writer.setsampwidth(2); writer.setframerate(AUDIO_RATE)
        if buffered: write_pcm(buffered); buffered.clear()
    def drain():
        nonlocal pre_frames,committed_at,started,wavpath,part,jsonpath
        if armed:
            limit=10*AUDIO_RATE*channels*2
            if len(buffered)>limit:
                del buffered[:-limit]
            if not trigger.is_set() or cancel.is_set(): return
            pre_frames=len(buffered)//(channels*2)
            emit("committed",cause,pre_frames/AUDIO_RATE)
            origin=datetime.now(timezone.utc)-timedelta(seconds=pre_frames/AUDIO_RATE)
            started=origin.isoformat(timespec="milliseconds")
            wavpath=wavpath.with_name(origin.strftime("%Y%m%dT%H%M%SZ")+wavpath.name[len(stamp):])
            part=wavpath.with_suffix(".wav.part")
            jsonpath=wavpath.with_suffix(".json")
        committed_at=utc()
        begin_writer()

    def observe(raw):
        nonlocal first_packet,first_size,last_packet,received,channels
        if isinstance(raw,str):
            try: m=json.loads(raw)
            except ValueError: return
            k=m.get("property")
            if m.get("event_type") in ("property_changed","get_property_response"):
                if k in state and not same(state[k],m.get("value")):
                    raise RuntimeError("Receiver tuning changed; saved capture may contain transition audio.")
                if k=="started" and not truth(m.get("value")):
                    raise RuntimeError("Receiver stopped streaming.")
            return
        payload=pcm_audio_frame(raw)
        if not payload: return
        now=time.monotonic(); last_packet=now
        if first_packet is None: first_packet=now; first_size=len(payload)
        received+=len(payload)
        if channels and len(payload)%(channels*2):
            raise ValueError("Misaligned audio stream")
        if armed and writer is None and channels and buffered and trigger.is_set():
            drain()
        if writer is not None: write_pcm(payload)
        else:
            buffered.extend(payload)
            if channels is None:
                channels=detect_audio_channels(received-first_size,now-first_packet) if now-first_packet>=3 else None
            if channels is not None: drain()
            elif len(buffered)>2_000_000 or now-first_packet>8:
                raise RuntimeError("Audio channel layout could not be detected. Select Mono or Stereo explicitly and retry.")
    try:
        # Use the existing sole receiver connection. No native recording command,
        # no hardware writes, and only one reader for interleaved JSON/PCM.
        radio.observer=observe
        if cancel.is_set(): return
        stream_requested=True
        radio.send("audio_stream_enable",value="true")
        next_poll=t0+1
        while not cancel.is_set():
            now=time.monotonic()
            if now-t0>=max_seconds:
                reason="duration_limit"; break
            if now-last_packet>5: raise TimeoutError("No demodulated audio packets for five seconds.")
            if now>=next_poll:
                # Radio.get forwards every packet to observe, even while waiting for JSON.
                f,p,s=radio.sample()
                if f!=freq: raise RuntimeError("VFO changed during recording.")
                if not truth(radio.get("started")): raise RuntimeError("Receiver stopped.")
                for k in ("demodulator","filter_bandwidth","device_center_frequency"):
                    if not same(radio.get(k),state[k]): raise RuntimeError("Receiver settings changed.")
                if p is not None: powers.append(p)
                if s is not None: snrs.append(s)
                emit("sample",f,p,s)
                if armed and writer is None:
                    if threshold is not None and s is not None and s>=threshold and not trigger.is_set():
                        cause="snr"
                        trigger.set()
                    if channels and buffered and trigger.is_set():
                        drain()
                    else:
                        emit("armed",len(buffered)/(2*channels*AUDIO_RATE) if channels else None,s)
                if writer is not None or not armed:
                    emit("record_progress",frames/AUDIO_RATE,1 if left_only and channels else channels,received)
                next_poll=time.monotonic()+1
            try: raw=radio.ws.recv(timeout=.2)
            except TimeoutError: continue
            observe(raw)
    except Exception as exc:
        error=str(exc); reason="interrupted"
    finally:
        radio.observer=None
        if stream_requested:
            try:
                radio.send("audio_stream_enable",value="false"); stream_stopped=True
            except Exception as exc:
                error=(error+"; " if error else "")+"Could not disable audio stream: "+str(exc)
        # An entirely empty/undetermined capture is not a successful audio file.
        if not armed and writer is None and buffered and channels is not None:
            try: begin_writer()
            except Exception as exc: error=(error+"; " if error else "")+str(exc)
        finalized=False
        if writer is not None:
            try: writer.close(); finalized=True
            except Exception as exc: error=(error+"; " if error else "")+"WAV finalization failed: "+str(exc)
        if stream_file is not None:
            try: stream_file.close()
            except Exception as exc: finalized=False; error=(error+"; " if error else "")+str(exc)
        if frames and finalized:
            os.replace(part,wavpath)
            meta={"utc_session":session_start,"utc_started":started,"utc_finished":utc(),"antenna":antenna,
                  "receiver":state,"sample_rate_hz":AUDIO_RATE,"sample_width_bits":16,
                  "channels":1 if left_only else channels,"input_channels":channels,
                  "trigger":cause,"snr_threshold_db":threshold,"utc_committed":committed_at,
                  "pre_roll_frames":pre_frames,"left_only":left_only,"layout_selection":layout,"frames":frames,
                  "duration_seconds":frames/AUDIO_RATE,"median_snr_db":median(snrs),
                  "median_power_api_db":median(powers),"stop_reason":reason,
                  "error":error,"audio_disable_sent":stream_stopped,"wav":wavpath.name}
            with jsonpath.open("x",encoding="utf-8") as fh: json.dump(meta,fh,indent=2)
            emit("record_saved",str(wavpath),meta)
        else:
            if part.exists() and finalized and not frames: part.unlink()
            if armed and not error:
                emit("status","Buffer discarded. No WAV saved.")
            else: emit("status","No WAV saved. "+(error or "Recording stopped before audio layout could be established; try a longer capture or select Mono/Stereo."))
        if not stream_stopped and stream_requested:
            # Disconnecting an unconfirmed stream prevents idle polling from accumulating audio.
            try: radio.close()
            except Exception: pass


# Gain Lab is a manual, read-only experiment at the currently tuned channel.
GAIN_FACTORS={
    "RF gain": ("lna_state",),
    "IF gain / IF AGC": (),
    "RF notch": ("rf_notch_enable",),
    "DAB notch": ("dab_notch_enable",),
    "Audio AGC": ("agc_enable","agc_threshold"),
    "Audio limiter": ("audio_limiters",),
}
GAIN_DIR=Path.home()/"TROLLfx_Signal_Hunter"/"gain_lab"

def gain_snapshot(radio):
    if not truth(radio.get("started")): raise RuntimeError("Start SDRconnect first.")
    state=radio.state()
    if any(not (number(state[k]) or 0)>0 for k in ("device_center_frequency","device_vfo_frequency","filter_bandwidth")) or state["demodulator"] not in MODES:
        raise RuntimeError("Missing or invalid tuning readback.")
    context=radio.audio_settings()
    if not (number(context.get("device_sample_rate")) or 0)>0:
        raise RuntimeError("Hardware sample rate unavailable; cannot match gain trials.")
    # Optional context from the documented API; blanks never mean off.
    for key in ("noise_reduction_strength","squelch_threshold"):
        try: context[key]=radio.get(key,timeout=1) or None
        except Exception: context[key]=None
    return {"state":state,"context":context}

def gain_mismatch(base, trial):
    for k in ("antenna","factor","dwell"):
        if base[k]!=trial[k]: return k+" changed"
    for k in TUNE_KEYS:
        if not same(base["state"][k],trial["state"][k]): return k+" changed"
    allowed=GAIN_FACTORS[base["factor"]]
    for k,v in base["context"].items():
        if k not in allowed and not same(v,trial["context"].get(k)):
            return k+" changed (or readback availability changed)"
    return None

def gain_capture(radio,trial,cancel,emit,interval=1.0):
    if cancel.is_set(): raise RuntimeError("Gain measurement canceled.")
    trial=dict(trial)
    reference=trial.pop("reference",None)
    before=gain_snapshot(radio); trial.update(before)
    if reference:
        mismatch=gain_mismatch(reference,trial)
        if mismatch: raise RuntimeError("Not comparable to baseline: "+mismatch+". Restore the setting or start a new session.")
    if cancel.wait(min(2.0,interval*2)): raise RuntimeError("Gain measurement canceled.")
    start=time.monotonic(); end=start+trial["dwell"]
    samples=[]
    while time.monotonic()<end:
        if cancel.is_set(): raise RuntimeError("Gain measurement canceled.")
        f,p,s=radio.sample()
        if not same(f,before["state"]["device_vfo_frequency"]): raise RuntimeError("Frequency changed during gain measurement.")
        samples.append({"elapsed_s":round(time.monotonic()-start,3),"power_api_db":p,"snr_db":s})
        emit("sample",f,p,s)
        emit("gain_progress",max(0,math.ceil(end-time.monotonic())),len(samples))
        cancel.wait(min(interval,max(0,end-time.monotonic())))
    if cancel.is_set(): raise RuntimeError("Gain measurement canceled.")
    after=gain_snapshot(radio)
    if any(not same(before["state"][k],after["state"][k]) for k in TUNE_KEYS) or any(not same(v,after["context"].get(k)) for k,v in before["context"].items()):
        raise RuntimeError("Receiver settings changed during capture; no trial saved.")
    if cancel.is_set(): raise RuntimeError("Gain measurement canceled.")
    snrs=[x["snr_db"] for x in samples if x["snr_db"] is not None]
    powers=[x["power_api_db"] for x in samples if x["power_api_db"] is not None]
    if len(snrs)<3: raise RuntimeError("Too few valid SNR samples; no trial saved.")
    trial.update(utc=utc(),samples=samples,median_snr_db=median(snrs),median_power_api_db=median(powers),
                 snr_min_db=min(snrs),snr_max_db=max(snrs),snr_count=len(snrs),
                 unknown_context=[k for k,v in before["context"].items() if v is None or v==""])
    return trial

def gain_best(rows):
    # Ranking is descriptive, not calibrated. Don't recommend a reported overload or unknown overload.
    candidates=[r for r in rows if r["overload"]=="No"]
    return max(candidates,key=lambda r:r["median_snr_db"]) if candidates else None

def save_gain_session(session,rows,directory=GAIN_DIR):
    directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    path=directory/(session+".json")
    tmp=path.with_suffix(".tmp")
    best=gain_best(rows)
    result={"schema":1,"session":session,"note":"Manual, uncalibrated matched receiver trials; reported overload and setting labels are user observations. Fading and unknown context limit conclusions.",
            "best_observed_no_reported_overload":best["setting"] if best else None,"trials":rows}
    tmp.write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    tmp.replace(path)
    return path

class Worker(threading.Thread):
    def __init__(self, cmds, events):
        super().__init__(daemon=True)
        self.cmds,self.events=cmds,events
        self.radio=None
        self.cancel=threading.Event()
        self.quit=threading.Event()
    def emit(self,*items):
        if items[0] in ("status","disconnected"): print(*items,flush=True)
        self.events.put(items)
    def disconnect(self):
        if self.radio:
            try: self.radio.close()
            except Exception: pass
        self.radio=None
    def scan(self, presets, dwell, antenna, duration=0, threshold=8, kind="Preset"):
        radio=self.radio
        radio.require_control()
        before=radio.state()
        deadline=time.monotonic()+duration if duration else None
        run_id=uuid.uuid4().hex[:12]
        count=hits=cycles=valid_count=0
        failure=None
        stopped=False
        try:
            while True:
                for p in presets:
                    if self.cancel.is_set() or (deadline and time.monotonic()>=deadline):
                        stopped=True; break
                    self.emit("status",f"Cycle {cycles+1} • Tuning {p.name} • {hits} hits")
                    actual=radio.tune(p)
                    # Capture actual settings after retuning (hardware gain can differ by band).
                    context=radio.settings()
                    if kind.startswith("Lab:") and not same(actual["filter_bandwidth"],p.bw):
                        raise RuntimeError(f"Lab requires exact filter {p.bw} Hz; radio reported {actual['filter_bandwidth']}")
                    self.cancel.wait(2)
                    end=time.monotonic()+dwell_for(p,dwell)
                    if deadline: end=min(end,deadline)
                    powers,snrs=[],[]
                    while not self.cancel.is_set() and time.monotonic()<end:
                        self.emit("status",f"Cycle {cycles+1} • {p.name} • {math.ceil(end-time.monotonic())}s • {hits} hits")
                        f,power,snr=radio.sample()
                        if f is None or abs(f-p.hz)>1: raise RuntimeError("Frequency changed during scan; aborting.")
                        if power is not None: powers.append(power)
                        if snr is not None: snrs.append(snr)
                        self.emit("sample",f,power,snr)
                        self.cancel.wait(1)
                    if not powers and not snrs:
                        if self.cancel.is_set() or (deadline and time.monotonic()>=deadline): continue
                        raise RuntimeError("No valid power or SNR measurements returned.")
                    final=radio.state()
                    if any(not same(final[k],actual[k]) for k in TUNE_KEYS):
                        raise RuntimeError("Receiver settings changed during dwell; scan stopped.")
                    if radio.settings()!=context:
                        raise RuntimeError("Gain or other measured context changed during dwell; scan stopped.")
                    state="partial" if self.cancel.is_set() or (deadline and time.monotonic()>=deadline) else "complete"
                    row=measurement(antenna,p,actual,context,powers,snrs,state,run_id,kind,threshold)
                    count+=1; hits+=row[23]; valid_count+=int(row[11]=="complete" and row[7]>=2 and row[9] is not None); self.emit("row",row)
                cycles+=1
                if stopped or self.cancel.is_set() or not deadline or time.monotonic()>=deadline: break
        except Exception as exc:
            failure=str(exc)
        finally:
            try:
                radio.apply(before)
                msg=f"{count} measurements, {hits} hits • original tuning restored."
            except Exception as exc:
                msg="RESTORE FAILED: "+str(exc)
            if failure: msg="Scan stopped: "+failure+" • "+msg
            self.emit("status",msg)
            self.emit("summary",run_id,count,hits,cycles)
            if kind.startswith("Lab:"):
                self.emit("lab_done",run_id,kind,count,not failure and not self.cancel.is_set() and valid_count==len(presets) and "RESTORE FAILED" not in msg,msg)
    def capture(self,antenna):
        radio=self.radio
        state=radio.state()
        f,power,snr=radio.sample()
        if f is None or not same(f,state["device_vfo_frequency"]): raise RuntimeError("Frequency changed during capture")
        target=Preset("Manual snapshot",int(f),state["demodulator"],int(float(state["filter_bandwidth"])),"Manual")
        context=radio.settings()
        self.emit("row",measurement(antenna,target,state,context,[power] if power is not None else [],[snr] if snr is not None else [],"snapshot",uuid.uuid4().hex[:12],"Manual",8))
    def run(self):
        while not self.quit.is_set():
            try:
                cmd,args=self.cmds.get(timeout=.7)
            except queue.Empty:
                if self.radio:
                    try: self.emit("sample",*self.radio.sample())
                    except Exception as e:
                        self.disconnect()
                        self.emit("disconnected",str(e))
                continue
            try:
                if cmd=="connect":
                    self.disconnect()
                    self.radio=Radio(args)
                    state=self.radio.state()
                    self.emit("connected",state,truth(self.radio.get("started")),truth(self.radio.get("can_control")))
                elif cmd=="disconnect": self.disconnect(); self.emit("disconnected","Disconnected.")
                elif cmd=="tune":
                    before=self.radio.state()
                    try: actual=self.radio.tune(args)
                    except Exception:
                        try: self.radio.apply(before)
                        except Exception as e: self.emit("status","RESTORE FAILED: "+str(e))
                        raise
                    self.emit("status",f"Tuned {args.name} • {args.hz/1e6:.6f} MHz • {actual['filter_bandwidth']} Hz filter")
                elif cmd=="scan": self.scan(*args)
                elif cmd=="capture": self.capture(args)
                elif cmd=="gain_capture":
                    result=gain_capture(self.radio,args,self.cancel,self.emit)
                    self.emit("gain_result",result)
                elif cmd=="audio_read":
                    self.emit("audio_state",self.radio.audio_settings())
                elif cmd=="audio_set":
                    key,value=args
                    actual=self.radio.set_audio(key,value)
                    self.emit("audio_changed",key,actual)
                elif cmd=="record":
                    antenna,layout,trigger,threshold,left_only=args
                    record_audio(self.radio,antenna,layout,self.cancel,self.emit,
                                 trigger=trigger,threshold=threshold,left_only=left_only)
            except Exception as e:
                self.emit("status",str(e))
                if cmd=="connect":
                    self.disconnect(); self.emit("disconnected",str(e))
                elif cmd in ("audio_read","audio_set"): self.emit("audio_error",str(e))
                elif cmd=="gain_capture": self.emit("gain_error",str(e))
            finally:
                if cmd in ("tune","scan","capture","record","audio_read","audio_set","gain_capture"): self.emit("busy",False)
        self.disconnect()

LAB_ANTENNAS=("Original MLA-30+","Long wire / water pipe","Long wire / counterpoise")
LAB_PLANS=("Reference","40m + 20m survey")
LAB_COLORS=("#a8e58b","#f4c46b","#74bdf7","#e3a6f0","#f7a883","#b5b5b5")

def lab_targets(plan):
    # Known reference frequencies and activity candidates, never guaranteed active.
    references=[PRESETS[i] for i in (0,5,7,9,11,13)]
    references += [Preset("40m CW activity",7025000,"CW",500,"Lab"),
                   Preset("40m voice activity",7150000,"LSB",2700,"Lab"),
                   Preset("20m voice activity",14200000,"USB",2700,"Lab"),
                   Preset("40m comparison channel",7090000,"USB",2700,"Lab"),
                   Preset("20m comparison channel",14100000,"USB",2700,"Lab")]
    if plan==LAB_PLANS[1]:
        # Coarse channel survey in identical USB 2700 Hz passbands; not a spectrum.
        references += [Preset(f"{band} survey {hz/1e6:.3f}",hz,"USB",2700,"Lab")
                       for band,lo,hi in (("40m",7000000,7290000),("20m",14000000,14340000))
                       for hz in range(lo,hi+1,10000)]
    unique={(p.hz,p.mode,p.bw):p for p in reversed(references)}
    return sorted(unique.values(),key=lambda p:(p.hz,p.mode,p.bw))

def lab_key(row):
    return (row[3],row[4],row[5],*row[14:22])

def lab_usable(row):
    return row[11]=="complete" and row[7]>=2 and number(row[9]) is not None

def lab_comparisons(rows, profiles):
    """Matched receiver conditions, channel and passband; no invented readings."""
    buckets={}
    for r in rows:
        if r[1] not in profiles or not lab_usable(r): continue
        # Missing sample rate or LNA readback is not evidence of equal conditions.
        if number(r[14]) is None or number(r[15]) is None: continue
        buckets.setdefault(lab_key(r),{}).setdefault(r[1],[]).append(r)
    matched=[]
    for key,by in sorted(buckets.items()):
        if all(a in by for a in profiles):
            matched.append((key,{a:median([r[9] for r in by[a]]) for a in profiles}))
    return matched

def lab_run_counts(rows,targets):
    expected={(p.hz,p.mode,p.bw) for p in targets}
    groups={}
    for r in rows:
        groups.setdefault((r[1],r[12]),set())
        if lab_usable(r): groups[(r[1],r[12])].add((r[3],r[4],r[5]))
    return {key:len(points & expected) for key,points in groups.items()}

class AntennaLab:
    def __init__(self,root,journal,worker,ready,start,bg,panel,fg,accent,dim):
        import tkinter as tk
        from tkinter import ttk, messagebox, filedialog
        self.tk,self.ttk,self.messagebox,self.filedialog=tk,ttk,messagebox,filedialog
        self.journal,self.worker,self.ready,self.start=journal,worker,ready,start
        self.bg,self.panel,self.fg,self.accent,self.dim=bg,panel,fg,accent,dim
        w=self.win=tk.Toplevel(root); w.title("TROLLfx  /  ANTENNA LAB 0.5"); w.geometry("1100x790"); w.minsize(780,580); w.configure(bg=bg)
        self.plan=tk.StringVar(value=LAB_PLANS[0]); self.dwell=tk.StringVar(value="5")
        self.session=tk.StringVar(value="New session"); self.kind=None
        self.profile=tk.StringVar(value=LAB_ANTENNAS[0]); self.variant=tk.StringVar(value="")
        self.metric=tk.StringVar(value="Median SNR"); self.status=tk.StringVar(value="Choose a plan and start the first antenna pass.")
        self.details=tk.StringVar(value=""); self.progress=tk.StringVar(value="")
        self.locked_plan=None; self.running=False
        def text(parent,t,**kw): return tk.Label(parent,text=t,bg=bg,fg=fg,**kw)
        text(w,"ANTENNA LAB  /  A · B · C",font=("Segoe UI",20,"bold")).pack(anchor="w",padx=12,pady=(10,4))
        config=tk.Frame(w,bg=bg); config.pack(fill="x",padx=12)
        text(config,"Session").pack(side="left")
        self.sessionbox=ttk.Combobox(config,textvariable=self.session,state="readonly",width=35)
        self.sessionbox.pack(side="left",padx=5); self.sessionbox.bind("<<ComboboxSelected>>",self.select_session)
        ttk.Button(config,text="New session",command=self.new_session).pack(side="left",padx=5)
        self.planbox=ttk.Combobox(config,textvariable=self.plan,state="readonly",values=LAB_PLANS,width=20); self.planbox.pack(side="left",padx=5)
        text(config,"Dwell s").pack(side="left")
        self.dwellbox=ttk.Entry(config,textvariable=self.dwell,width=5); self.dwellbox.pack(side="left",padx=5)
        controls=tk.Frame(w,bg=bg); controls.pack(fill="x",padx=12,pady=8)
        text(controls,"Antenna").pack(side="left")
        self.profilebox=ttk.Combobox(controls,textvariable=self.profile,values=LAB_ANTENNAS,state="readonly",width=29); self.profilebox.pack(side="left",padx=5)
        text(controls,"Variant / notes").pack(side="left")
        self.variantbox=ttk.Entry(controls,textvariable=self.variant,width=22); self.variantbox.pack(side="left",padx=5)
        self.startbtn=ttk.Button(controls,text="Run this antenna",command=self.run_pass); self.startbtn.pack(side="left",padx=4)
        self.stopbtn=ttk.Button(controls,text="Stop",command=worker.cancel.set); self.stopbtn.pack(side="left")
        text(w,"A = original MLA-30+  •  B = existing long wire / water pipe  •  C = same wire / experimental RF counterpoise",wraplength=1000,justify="left").pack(anchor="w",padx=12)
        text(w,"Power down/disconnect safely for swaps; never remove protective grounding; match RF gain and filters. Repeat A after C to check fading.",wraplength=1000,justify="left").pack(anchor="w",padx=12)
        tk.Label(w,textvariable=self.status,bg=panel,fg=accent,wraplength=1000,justify="left",anchor="w",padx=8,pady=5).pack(fill="x",padx=12,pady=4)
        tk.Label(w,textvariable=self.progress,bg=bg,fg=fg,anchor="w").pack(fill="x",padx=12)
        graphbar=tk.Frame(w,bg=bg); graphbar.pack(fill="x",padx=12)
        ttk.Combobox(graphbar,textvariable=self.metric,values=("Median SNR","Received power","Low-SNR power proxy"),state="readonly",width=23).pack(side="left")
        ttk.Button(graphbar,text="Export session CSV",command=self.export).pack(side="right")
        self.canvas=tk.Canvas(w,bg="#101a16",highlightthickness=0,height=240); self.canvas.pack(fill="both",expand=True,padx=12,pady=5)
        self.canvas.bind("<Configure>",lambda e:self.draw())
        self.canvas.bind("<Motion>",self.hover)
        tk.Label(w,textvariable=self.details,bg=bg,fg=dim,wraplength=1000,justify="left",anchor="w").pack(fill="x",padx=12)
        frame=tk.Frame(w,bg=bg); frame.pack(fill="both",expand=True,padx=12,pady=(3,10))
        self.report=tk.Text(frame,height=10,wrap="word",bg="#101a16",fg=fg,font=("Consolas",10))
        scrollbar=ttk.Scrollbar(frame,command=self.report.yview); self.report.configure(yscrollcommand=scrollbar.set); scrollbar.pack(side="right",fill="y"); self.report.pack(side="left",fill="both",expand=True)
        self.points=[]; self.rows=[]
        self.metric.trace_add("write",lambda *_:self.draw())
        self.plan.trace_add("write",lambda *_:self.refresh())
        self.dwell.trace_add("write",lambda *_:self.refresh())
        self.refresh()

    def new_session(self):
        if self.running: return
        self.kind=None; self.session.set("New session"); self.locked_plan=None; self.refresh()

    def select_session(self,event=None):
        if self.running: return
        key=self.session.get()
        if key not in self.sessionmap:
            self.new_session(); return
        kind=self.sessionmap[key]
        try:
            _,_,plan,dwell=kind.split(":")
            if plan not in LAB_PLANS or not 5<=int(dwell)<=300: raise ValueError()
        except ValueError:
            self.status.set("Unsupported session plan."); return
        self.kind=kind; self.locked_plan=(plan,int(dwell))
        self.plan.set(plan); self.dwell.set(dwell); self.refresh()

    def run_pass(self):
        if not self.ready() or self.running: return
        try:
            seconds=int(self.dwell.get())
            if not 5<=seconds<=300: raise ValueError()
        except ValueError: self.status.set("Use dwell time 5–300 seconds."); return
        plan=self.plan.get(); settings=(plan,seconds)
        if self.locked_plan and settings!=self.locked_plan:
            self.status.set("Session plan/dwell locked; start a new session to change."); return
        targets=lab_targets(plan)
        name=self.profile.get()
        variant=self.variant.get().strip()
        if variant: name+=" / "+variant
        est=sum(dwell_for(t,seconds)+2 for t in targets)/60
        if not self.messagebox.askyesno("Confirm physical antenna",f"Is this exact antenna connected and ready?\n{name}\n\n{len(targets)} channels; at least {est:.1f} minutes.\nComplete the safe antenna swap first. Confirm SDRconnect is started, Bands unframed, gain/notches unchanged and Bias-T appropriate.\n\nStart test?",parent=self.win): return
        if not self.kind:
            self.kind=f"Lab:{uuid.uuid4().hex[:8]}:{plan}:{seconds}"
            self.locked_plan=settings
        self.worker.cancel.clear(); self.running=True
        self.status.set("Pass started. Do not change antenna or settings until restoration finishes.")
        self.start((targets,seconds,name,0,8,self.kind)); self.refresh()

    def finish(self,run_id,kind,count,ok,msg):
        if kind==self.kind:
            self.running=False
            self.status.set(("PASS COMPLETE • " if ok else "PASS INCOMPLETE • ")+msg)
            self.refresh()

    def refresh(self):
        # Worker can fail before entering the scan's try/finally; clear stuck busy state.
        if self.running and self.ready(): self.running=False
        data=self.journal.lab_sessions(); self.sessionmap={f"{k.split(':')[1]}  |  {k.split(':')[2]}  |  {stamp[:16]}":k for k,stamp,_ in data if len(k.split(":"))==4}
        if self.kind and self.kind not in self.sessionmap.values():
            parts=self.kind.split(":"); self.sessionmap[f"{parts[1]}  |  {parts[2]}  |  new"]=self.kind
        self.sessionbox.configure(values=("New session",*self.sessionmap),state="disabled" if self.running else "readonly")
        if self.kind:
            display=next((l for l,k in self.sessionmap.items() if k==self.kind),None)
            if display: self.session.set(display)
        self.planbox.configure(state="disabled" if self.kind or self.running else "readonly")
        self.dwellbox.configure(state="disabled" if self.kind or self.running else "normal")
        self.profilebox.configure(state="disabled" if self.running else "readonly")
        self.variantbox.configure(state="disabled" if self.running else "normal")
        self.startbtn.configure(state="normal" if self.ready() and not self.running else "disabled")
        self.stopbtn.configure(state="normal" if self.running else "disabled")
        targets=lab_targets(self.plan.get())
        self.rows=self.journal.lab_rows(self.kind) if self.kind else []
        counts=lab_run_counts(self.rows,targets)
        try: est=sum(dwell_for(t,int(self.dwell.get()))+2 for t in targets)/60
        except ValueError: est=0
        self.progress.set(f"{len(targets)} channels/pass · minimum {est:.1f} min · {len(counts)} logged passes · {len(self.rows)} readings")
        names=list(dict.fromkeys(r[1] for r in self.rows))
        lines=["COVERAGE  /  valid SNR channels per pass"]
        for (name,rid),count in counts.items():
            lines.append(f"{name}  [{rid[:6]}]  {count}/{len(targets)}")
        if not counts: lines.append("No live results yet.")
        lines+=["","MATCHED ANTENNA COMPARISONS  /  same frequency, mode, filter, sample rate, LNA and reported context"]
        if len(names)>=2:
            for i,a in enumerate(names):
                for b in names[i+1:]:
                    pairs=lab_comparisons(self.rows,[a,b])
                    if not pairs:
                        lines.append(f"{a} vs {b}: no comparable points."); continue
                    diff=[v[a]-v[b] for _,v in pairs]
                    lines.append(f"{a} vs {b}: {median(diff):+.1f} dB median SNR delta · {len(pairs)} matched setting/channel points")
                    for band,lo,hi in (("40m",7000000,7300000),("20m",14000000,14350000)):
                        ds=[v[a]-v[b] for key,v in pairs if lo<=key[0]<=hi]
                        if ds: lines.append(f"  {band}: {median(ds):+.1f} dB  ({len(ds)} points)")
        else: lines.append("Run at least two antenna configurations to compare.")
        lines+=["","REFERENCE DRIFT / repeat the same setup to check changing propagation"]
        for a in names:
            ids=list(dict.fromkeys(r[12] for r in self.rows if r[1]==a))
            if len(ids)>=2:
                first={lab_key(r):r[9] for r in self.rows if r[12]==ids[0] and lab_usable(r)}
                last={lab_key(r):r[9] for r in self.rows if r[12]==ids[-1] and lab_usable(r)}
                ds=[last[k]-first[k] for k in first.keys() & last.keys() if number(k[3]) is not None and number(k[4]) is not None]
                if ds: lines.append(f"{a}: latest − first {median(ds):+.1f} dB ({len(ds)} matched points).")
        lines+=["","Not a calibrated antenna gain, loss or SWR measurement. Low-SNR power is only a relative interference/noise proxy.",
                "All valid points are provisional if a pass is incomplete. Blank API context fields are unknown; fading, unreported settings and AGC can still bias comparisons.",
                "Do not mistake a quiet channel for an interference-free channel. Compare the same settings and repeat A after B/C."]
        self.report.configure(state="normal"); self.report.delete("1.0","end"); self.report.insert("1.0","\n".join(lines)); self.report.configure(state="disabled")
        self.draw()

    def draw(self):
        c=self.canvas; c.delete("all"); self.points=[]
        w,h=c.winfo_width(),c.winfo_height()
        if min(w,h)<80: return
        metric=self.metric.get(); idx=9 if metric=="Median SNR" else 8
        buckets={}
        for r in self.rows:
            if not lab_usable(r) or number(r[idx]) is None: continue
            if metric=="Low-SNR power proxy" and r[9]>3: continue
            buckets.setdefault((r[1],lab_key(r)),[]).append(r)
        data=[(a,key,median([r[idx] for r in rs]),rs[-1]) for (a,key),rs in buckets.items()]
        if not data:
            c.create_text(w/2,h/2,text="No valid readings for this metric",fill=self.dim); return
        names=list(dict.fromkeys(a for a,*_ in data))
        colors={a:LAB_COLORS[i%len(LAB_COLORS)] for i,a in enumerate(names)}
        xlo=min(k[0]/1e6 for _,k,_,_ in data); xhi=max(k[0]/1e6 for _,k,_,_ in data)
        if xlo==xhi: xlo-=.01; xhi+=.01
        lo,hi=axis_bounds([v for _,_,v,_ in data])
        left,right,top,bottom=55,w-15,22+16*min(len(names),4),h-30
        if bottom<=top: return
        for i in range(5):
            y=top+(bottom-top)*i/4; x=left+(right-left)*i/4
            c.create_line(left,y,right,y,fill="#2c4036"); c.create_text(left-5,y,text=f"{hi-(hi-lo)*i/4:.1f}",anchor="e",fill=self.dim)
            c.create_line(x,top,x,bottom,fill="#2c4036"); c.create_text(x,bottom+12,text=f"{xlo+(xhi-xlo)*i/4:.2f}",fill=self.dim)
        c.create_text(left,8,text=metric+" (dB)  •  frequency (MHz)  •  point medians (by logged context)",anchor="w",fill=self.fg)
        for i,a in enumerate(names[:4]): c.create_text(left,24+16*i,text=a,anchor="w",fill=colors[a])
        for a,k,v,r in data:
            x=left+(k[0]/1e6-xlo)/(xhi-xlo)*(right-left); y=bottom-(v-lo)/(hi-lo)*(bottom-top)
            c.create_oval(x-4,y-4,x+4,y+4,fill=colors[a],outline="")
            self.points.append((x,y,a,k,v))

    def hover(self,event):
        if self.points:
            x,y,a,k,v=min(self.points,key=lambda p:(p[0]-event.x)**2+(p[1]-event.y)**2)
            if (x-event.x)**2+(y-event.y)**2<=225:
                self.details.set(f"{a} • {k[0]/1e6:.6f} MHz • {k[1]} / {k[2]} Hz • {v:.1f} dB • LNA {k[4]}")

    def export(self):
        if not self.rows: self.status.set("No session readings to export."); return
        path=self.filedialog.asksaveasfilename(parent=self.win,defaultextension=".csv",initialfile="TROLLfx_antenna_lab.csv",filetypes=[("CSV","*.csv")])
        if path:
            try:
                with open(path,"w",newline="",encoding="utf-8") as f:
                    writer=csv.writer(f); writer.writerow(FIELDS); writer.writerows(self.rows)
                self.status.set("Session exported: "+path)
            except OSError as e: self.status.set(str(e))


def pcm_chunks(w, start, stop, step=65536):
    import array,sys
    w.setpos(start)
    for pos in range(start,stop,step):
        count=min(stop-pos,step)
        data=array.array("h",w.readframes(count))
        if len(data)!=count*w.getnchannels(): raise ValueError("Incomplete WAV")
        if sys.byteorder!="little": data.byteswap()
        yield data


def sample_info(path):
    import wave
    with wave.open(str(path),"rb") as w:
        n=w.getnframes()
        if not n or w.getsampwidth()!=2 or w.getnchannels() not in (1,2):
            raise ValueError("Choose a mono or stereo PCM16 WAV.")
        peaks=[max(abs(min(d)),abs(max(d))) for d in pcm_chunks(w,0,n,math.ceil(n/640))]
        return n/w.getframerate(),peaks


def export_sample(path,start,end,normalize):
    import wave,sys
    path=Path(path)
    dest=path.with_name(path.stem[:120]+"_edit_"+uuid.uuid4().hex[:8]+".wav")
    with wave.open(str(path),"rb") as w:
        rate=w.getframerate()
        lo,hi=round(start*rate),round(end*rate)
        if w.getsampwidth()!=2 or w.getnchannels() not in (1,2) or not 0<=lo<hi<=w.getnframes():
            raise ValueError("Select a valid PCM16 interval in seconds.")
        peak=max((max(abs(min(d)),abs(max(d))) for d in pcm_chunks(w,lo,hi)),default=0) if normalize else 0
        gain=29204/peak if peak else 1.0
        part=dest.with_suffix(".wav.part")
        with part.open("xb") as stream:
            try:
                with wave.open(stream,"wb") as out:
                    out.setparams(w.getparams())
                    out.setnframes(hi-lo)
                    for d in pcm_chunks(w,lo,hi):
                        if gain!=1: d=type(d)("h",(round(x*gain) for x in d))
                        if sys.byteorder!="little": d.byteswap()
                        out.writeframesraw(d.tobytes())
            except Exception:
                stream.close()
                part.unlink(missing_ok=True)
                raise
        part.rename(dest)
    dest.with_suffix(".json").write_text(json.dumps(dict(source=path.name,start_frame=lo,
        end_frame_exclusive=hi,gain=gain,sample_rate_hz=rate,wav=dest.name),indent=2),encoding="utf-8")
    return dest


def sample_browser(root):
    import tkinter as tk
    from tkinter import ttk
    import os,sys,subprocess
    win=tk.Toplevel(root)
    win.title("Sample Hunter • local recordings")
    win.geometry("880x545")
    choices=tk.Listbox(win,font=("Consolas",10),exportselection=False,height=10)
    choices.pack(fill="both",expand=True)
    plot=tk.Canvas(win,height=180,bg="#101a16",highlightthickness=0)
    plot.pack(fill="x")
    row=ttk.Frame(win)
    row.pack(fill="x",pady=6)
    start=tk.StringVar(value="0")
    end=tk.StringVar(value="0")
    norm=tk.BooleanVar()
    info=tk.StringVar()
    ttk.Label(win,textvariable=info,wraplength=820).pack(anchor="w")
    for title,var in (("Start s",start),("End s",end)):
        ttk.Label(row,text=title).pack(side="left")
        ttk.Entry(row,width=11,textvariable=var).pack(side="left",padx=4)
    ttk.Checkbutton(row,text="Normalize −1 dBFS",variable=norm).pack(side="left")
    results=queue.Queue()
    current=None
    duration=0
    peaks=[]
    def draw(*_):
        plot.delete("all")
        if not peaks: return
        width=plot.winfo_width()
        try: a,b=float(start.get()),float(end.get())
        except ValueError: a=b=0
        for i,p in enumerate(peaks):
            x=(i+.5)*width/len(peaks)
            h=max(1,86*p/max(1,max_peak))
            color="#b5e48b" if a<=duration*x/width<b else "#49615a"
            plot.create_line(x,90-h,x,90+h,fill=color,width=max(1,width/len(peaks)))
    max_peak=1
    for var in (start,end): var.trace_add("write",draw)
    plot.bind("<Configure>",draw)
    def pick(event,var):
        var.set(f"{duration*max(0,min(1,event.x/plot.winfo_width())):.7f}")
    plot.bind("<Button-1>",lambda e:pick(e,start))
    plot.bind("<Button-3>",lambda e:pick(e,end))
    def job(fn,*args):
        choices.configure(state="disabled")
        for button in buttons: button.configure(state="disabled")
        info.set("Reading audio…" if fn==sample_info else "Writing a new WAV…")
        def work():
            try: results.put((fn,fn(*args)))
            except Exception as exc: results.put((None,str(exc)))
        threading.Thread(target=work,daemon=fn!=export_sample).start()
        win.after(60,finish)
    def finish():
        nonlocal duration,peaks,max_peak
        try: fn,result=results.get_nowait()
        except queue.Empty:
            win.after(60,finish)
            return
        choices.configure(state="normal")
        for button in buttons: button.configure(state="normal")
        if fn==sample_info:
            duration,peaks=result
            max_peak=max(peaks)
            start.set("0")
            end.set(f"{duration:.7f}")
            info.set(f"{duration:.3f}s • Left-click start, right-click end. Play opens the whole selected WAV.")
        elif fn==export_sample:
            refresh()
            info.set("Saved copy • "+result.name)
        else: info.set(result)
    def select(_):
        nonlocal current,peaks
        if not choices.curselection() or str(choices.cget("state"))=="disabled": return
        current=RECORD_DIR/choices.get(choices.curselection()[0])
        peaks=[]
        draw()
        job(sample_info,current)
    def refresh():
        nonlocal current,peaks
        current=None
        peaks=[]
        draw()
        choices.delete(0,"end")
        for path in sorted(RECORD_DIR.glob("*.wav"),reverse=True): choices.insert("end",path.name)
        info.set("Select a WAV." if choices.size() else "No samples yet. Record a clip, then refresh.")
    def play():
        if not current: return
        try:
            if sys.platform=="win32": os.startfile(str(current))
            else: subprocess.Popen(["open" if sys.platform=="darwin" else "xdg-open",str(current)])
        except OSError as exc: info.set(str(exc))
    def save():
        if not current or not peaks: return
        try: job(export_sample,current,float(start.get()),float(end.get()),norm.get())
        except ValueError: info.set("Enter seconds as numbers.")
    buttons=[]
    for title,fn in (("Play WAV",play),("Save copy",save),("Refresh",refresh)):
        button=ttk.Button(row,text=title,command=fn)
        button.pack(side="left",padx=3)
        buttons.append(button)
    choices.bind("<<ListboxSelect>>",select)
    refresh()


def configure_dark_theme(root,style,panel,fg,accent):
    style.theme_use("clam")
    field="#101a16"; selected="#42654d"; disabled="#26302a"; muted="#9eb2a5"
    style.configure(".",background=panel,foreground=fg,fieldbackground=field,font=("Segoe UI",10))
    for name in ("TCombobox","TEntry"):
        style.configure(name,foreground=fg,fieldbackground=field,background=panel,
                        selectbackground=selected,selectforeground="#ffffff",
                        insertcolor=fg,bordercolor="#52715c",lightcolor=panel,darkcolor=panel)
        style.map(name,foreground=[("disabled",muted),("readonly",fg),("focus",fg),("!disabled",fg)],
                  fieldbackground=[("disabled",disabled),("readonly",field),("focus",field),("!disabled",field)],
                  background=[("disabled",disabled),("pressed",selected),("active","#385544"),("!disabled",panel)],
                  selectbackground=[("!disabled",selected)],selectforeground=[("!disabled","#ffffff")])
    style.configure("TCombobox",arrowcolor=fg,padding=3)
    style.map("TCombobox",arrowcolor=[("disabled",muted),("!disabled",fg)])
    for key,value in {"background":field,"foreground":fg,"selectBackground":selected,
                      "selectForeground":"#ffffff","font":"{Segoe UI} 10"}.items():
        root.option_add("*TCombobox*Listbox."+key,value)
    style.configure("TButton",padding=7)
    style.map("TButton",background=[("disabled",disabled),("active","#385544")],
              foreground=[("disabled",muted),("!disabled",fg)])
    style.configure("Treeview",background=field,fieldbackground=field,foreground=fg,rowheight=25)
    style.configure("Treeview.Heading",background=panel,foreground=accent)
    style.map("Treeview",background=[("selected",selected)],foreground=[("selected","#ffffff")])


class AudioPanel:
    def __init__(self,root,request,ready):
        import tkinter as tk
        from tkinter import ttk
        self.win=tk.Toplevel(root); self.win.title("Signal Hunter • Audio / device status")
        self.win.transient(root); self.win.geometry("720x650")
        self.request=request; self.ready=ready; self.live={}; self.buttons={}
        frame=ttk.Frame(self.win,padding=12); frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="Audio chain controls",font=("Segoe UI",15,"bold")).grid(row=0,column=0,columnspan=3,sticky="w")
        ttk.Label(frame,text="Read current settings first. Apply one control at a time. No RF gain, notch or Bias-T writes.",
                  wraplength=620).grid(row=1,column=0,columnspan=3,sticky="w",pady=6)
        ttk.Label(frame,text="Control").grid(row=2,column=0,sticky="w")
        ttk.Label(frame,text="Last receiver readback").grid(row=2,column=1,sticky="w")
        self.values={}
        self.volume=tk.StringVar()
        for row,(key,(title,kind)) in enumerate(AUDIO_CONTROLS.items(),3):
            ttk.Label(frame,text=title).grid(row=row,column=0,sticky="w",pady=3)
            value=tk.StringVar(value="Not read"); self.values[key]=value
            ttk.Label(frame,textvariable=value).grid(row=row,column=1,sticky="w",padx=12)
            if kind=="percent":
                holder=ttk.Frame(frame); holder.grid(row=row,column=2,sticky="w")
                self.entry=ttk.Entry(holder,textvariable=self.volume,width=6); self.entry.pack(side="left")
                b=ttk.Button(holder,text="Apply",command=lambda:self.apply("audio_volume_percent",self.volume.get()))
                b.pack(side="left",padx=4)
            else:
                b=ttk.Button(frame,text="Toggle",command=lambda k=key:self.toggle(k))
                b.grid(row=row,column=2,sticky="w")
            self.buttons[key]=b
        row=3+len(AUDIO_CONTROLS)
        for key,title in AUDIO_READ_ONLY.items():
            value=tk.StringVar(value="Not read"); self.values[key]=value
            ttk.Label(frame,text=title).grid(row=row,column=0,sticky="w",pady=2)
            ttk.Label(frame,textvariable=value).grid(row=row,column=1,sticky="w",padx=12); row+=1
        self.refresh_button=ttk.Button(frame,text="Read / refresh",command=self.read); self.refresh_button.grid(row=row,column=0,sticky="w",pady=7)
        self.message=tk.StringVar(value="Read current SDRconnect settings.")
        ttk.Label(frame,textvariable=self.message,wraplength=620).grid(row=row+1,column=0,columnspan=3,sticky="w")
        ttk.Label(frame,text="For RF overload, open SDRconnect Device Settings: RF gain, IF AGC / IF gain, Bias-T, DAB/RF notch and PPM are hardware-side controls. This window controls audio only. Lower playback volume before comparing limiter on/off. Refresh after changing settings in SDRconnect.",
                  wraplength=620).grid(row=row+2,column=0,columnspan=3,sticky="w",pady=8)
        frame.columnconfigure(0,weight=1)
        self.sync()
    def sync(self):
        ok=self.ready()
        for key,b in self.buttons.items():
            b.configure(state="normal" if ok and self.live.get(key) is not None else "disabled")
            if AUDIO_CONTROLS[key][1]=="bool":
                b.configure(text={"true":"Set Off","false":"Set On"}.get(self.live.get(key),"Set"))
        self.entry.configure(state="normal" if ok and self.live.get("audio_volume_percent") is not None else "disabled")
        self.refresh_button.configure(state="normal" if ok else "disabled")
    def read(self):
        if self.ready():
            self.message.set("Reading receiver…")
            self.request("audio_read",None)
    def apply(self,key,value):
        if not self.ready() or self.live.get(key) is None: return
        try: value=audio_value(key,value)
        except ValueError as exc: self.message.set(str(exc)); return
        self.message.set("Applying one requested setting…")
        self.request("audio_set",(key,value))
    def toggle(self,key):
        if self.live.get(key) in ("true","false"):
            self.apply(key,"false" if self.live[key]=="true" else "true")
    def update(self,values):
        self.live.update(values)
        for key,value in values.items():
            self.values[key].set("Unavailable" if value is None else {"true":"On","false":"Off"}.get(value,value))
        if "audio_volume_percent" in values: self.volume.set(values["audio_volume_percent"] or "")
        self.sync()
    def invalidate(self,message):
        self.update({k:None for k in self.values})
        self.message.set(message)


class GainLab:
    def __init__(self,root,request,ready,get_antenna,cancel):
        import tkinter as tk
        from tkinter import ttk, messagebox
        self.win=tk.Toplevel(root); self.win.title("TROLLfx • Gain Lab ALPHA")
        self.win.geometry("950x720"); self.win.minsize(760,600)
        self.win.transient(root); self.win.configure(bg="#17211e")
        self.win.protocol("WM_DELETE_WINDOW",self.win.withdraw)
        self.request=request; self.ready=ready; self.get_antenna=get_antenna
        self.cancel=cancel; self.messagebox=messagebox
        self.rows=[]; self.pending=False; self.session=uuid.uuid4().hex[:12]
        self.factor=tk.StringVar(value="RF gain"); self.setting=tk.StringVar()
        self.overload=tk.StringVar(value="Unknown"); self.dwell=tk.StringVar(value="15")
        self.notes=tk.StringVar(); self.live=tk.StringVar(value="Waiting for receiver")
        self.status=tk.StringVar(value="Tune a stable signal first, then capture the starting setting.")
        self.summary=tk.StringVar(value="No baseline yet.")
        self.file=tk.StringVar(value="Completed trials are saved locally.")
        frame=ttk.Frame(self.win,padding=12); frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="GAIN LAB  /  Manual A/B tests",font=("Segoe UI",17,"bold")).pack(anchor="w")
        ttk.Label(frame,text="Keep the same antenna, tuned channel, bandwidth and other controls. Adjust one setting in SDRconnect between captures; do not change anything during capture.",wraplength=880).pack(anchor="w",pady=5)
        ttk.Label(frame,textvariable=self.live,font=("Consolas",14,"bold")).pack(anchor="w",pady=3)
        config=ttk.Frame(frame); config.pack(fill="x",pady=4)
        ttk.Label(config,text="Test one control").grid(row=0,column=0,sticky="w")
        self.factor_box=ttk.Combobox(config,textvariable=self.factor,values=tuple(GAIN_FACTORS),state="readonly",width=19)
        self.factor_box.grid(row=0,column=1,sticky="w",padx=5)
        ttk.Label(config,text="Dwell (s)").grid(row=0,column=2,sticky="w")
        self.dwell_entry=ttk.Entry(config,textvariable=self.dwell,width=6); self.dwell_entry.grid(row=0,column=3,sticky="w",padx=5)
        ttk.Label(config,text="Overload shown?").grid(row=0,column=4,sticky="w")
        self.overload_box=ttk.Combobox(config,textvariable=self.overload,values=("Unknown","No","Yes"),state="readonly",width=9)
        self.overload_box.grid(row=0,column=5,sticky="w",padx=5)
        ttk.Label(config,text="Actual setting label").grid(row=1,column=0,sticky="w",pady=5)
        self.setting_entry=ttk.Entry(config,textvariable=self.setting,width=42); self.setting_entry.grid(row=1,column=1,columnspan=5,sticky="ew",padx=5)
        ttk.Label(config,text="Notes (optional)").grid(row=2,column=0,sticky="w")
        self.notes_entry=ttk.Entry(config,textvariable=self.notes,width=42); self.notes_entry.grid(row=2,column=1,columnspan=5,sticky="ew",padx=5)
        config.columnconfigure(5,weight=1)
        bar=ttk.Frame(frame); bar.pack(fill="x",pady=5)
        self.capture_btn=ttk.Button(bar,text="Capture baseline",command=self.start); self.capture_btn.pack(side="left")
        self.stop_btn=ttk.Button(bar,text="Cancel capture",command=self.cancel.set); self.stop_btn.pack(side="left",padx=5)
        self.new_btn=ttk.Button(bar,text="New session",command=self.new_session); self.new_btn.pack(side="left")
        self.chart_mode=tk.StringVar(value="Median SNR")
        ttk.Combobox(bar,textvariable=self.chart_mode,values=("Median SNR","Received power"),state="readonly",width=17).pack(side="right")
        ttk.Label(frame,textvariable=self.status,wraplength=880).pack(anchor="w",pady=4)
        self.canvas=tk.Canvas(frame,bg="#101a16",height=155,highlightthickness=0)
        self.canvas.pack(fill="x",pady=4); self.canvas.bind("<Configure>",self.draw)
        self.chart_mode.trace_add("write",self.draw)
        tableframe=ttk.Frame(frame); tableframe.pack(fill="both",expand=True)
        columns=("setting","snr","delta","power","overload","n")
        self.table=ttk.Treeview(tableframe,columns=columns,show="headings",height=6)
        for col,heading,width in zip(columns,("Setting / trial","Median SNR","Δ SNR","API power","Overload","Samples"),(280,100,90,105,100,80)):
            self.table.heading(col,text=heading); self.table.column(col,width=width,minwidth=60,anchor="w" if col=="setting" else "center")
        scroll=ttk.Scrollbar(tableframe,command=self.table.yview); self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y"); self.table.pack(fill="both",expand=True)
        ttk.Label(frame,textvariable=self.summary,wraplength=900).pack(anchor="w",pady=5)
        ttk.Label(frame,textvariable=self.file,wraplength=900).pack(anchor="w")
        self.sync()
    def sync(self):
        ok=self.ready() and not self.pending
        self.capture_btn.configure(text="Capture trial" if self.rows else "Capture baseline",state="normal" if ok else "disabled")
        self.stop_btn.configure(state="normal" if self.pending else "disabled")
        self.new_btn.configure(state="normal" if not self.pending else "disabled")
        for widget in (self.factor_box,self.dwell_entry):
            widget.configure(state="disabled" if self.rows or self.pending else "readonly" if widget is self.factor_box else "normal")
        self.overload_box.configure(state="disabled" if self.pending else "readonly")
        for widget in (self.setting_entry,self.notes_entry): widget.configure(state="disabled" if self.pending else "normal")
    def new_session(self):
        if self.pending: return
        if self.rows and not self.messagebox.askyesno("New Gain Lab session","Start a fresh baseline? Previous trials remain in the saved local JSON if saving succeeded.",parent=self.win): return
        self.rows=[]; self.session=uuid.uuid4().hex[:12]; self.setting.set(""); self.notes.set(""); self.overload.set("Unknown")
        self.status.set("Tune a stable signal and capture the starting setting.")
        self.file.set("Completed trials are saved locally."); self.refresh(); self.sync()
    def start(self):
        if not self.ready() or self.pending: return
        try:
            dwell=int(self.dwell.get())
            if not 5<=dwell<=120: raise ValueError()
        except ValueError: self.status.set("Dwell must be 5–120 seconds."); return
        setting=self.setting.get().strip()
        if not setting: self.status.set("Enter the actual setting from SDRconnect, e.g. RF gain 4, or RF notch Off."); return
        trial={"setting":setting,"factor":self.factor.get(),"overload":self.overload.get(),
               "dwell":dwell,"antenna":self.get_antenna(),"notes":self.notes.get().strip()}
        if self.rows: trial["reference"]={k:v for k,v in self.rows[0].items() if k!="samples"}
        self.pending=True
        self.status.set("Reading current receiver settings… Keep device controls unchanged.")
        self.sync()
        self.request(trial)
    def progress(self,seconds,count):
        self.status.set(f"Capturing • {seconds}s remaining • {count} samples • do not adjust controls")
    def sample(self,f,p,s):
        self.live.set(("—" if f is None else f"{f/1e6:.6f} MHz")+f"   |   SNR {fmt(s)} dB   |   Power {fmt(p)} API dB")
    def finish(self,result):
        self.pending=False; self.rows.append(result)
        self.status.set("Measurement complete. Change only the selected control, label the new setting, and capture again.")
        try: self.file.set("Local results: "+str(save_gain_session(self.session,self.rows)))
        except Exception as e: self.file.set("SAVE FAILED: "+str(e)+". Trials remain in this window; retry by capturing another trial.")
        self.overload.set("Unknown"); self.refresh(); self.sync()
    def fail(self,msg):
        self.pending=False; self.status.set(msg); self.sync()
    def refresh(self):
        self.table.delete(*self.table.get_children())
        if not self.rows: self.summary.set("No baseline yet."); self.draw(); return
        baseline=self.rows[0]
        for i,r in enumerate(self.rows):
            self.table.insert("","end",values=(("A • " if i==0 else f"{i+1} • ")+r["setting"],fmt(r["median_snr_db"]),
                f"{r['median_snr_db']-baseline['median_snr_db']:+.1f}",fmt(r["median_power_api_db"]),r["overload"],r["snr_count"]))
        best=gain_best(self.rows)
        message=("Highest observed SNR without reported overload: "+best["setting"]+f" ({best['median_snr_db']:.1f} dB, {best['median_snr_db']-baseline['median_snr_db']:+.1f} dB vs A)." if best else "No trial explicitly marked overload-free. No preferred setting suggested.")
        repeats=[r for r in self.rows[1:] if r["setting"]==baseline["setting"]]
        if repeats:
            diff=repeats[-1]["median_snr_db"]-baseline["median_snr_db"]
            message+=f" A-repeat drift {diff:+.1f} dB." + (" Fading/conditions may dominate." if abs(diff)>=2 else "")
        else: message+=" Repeat the original A setting to check fading."
        unknown=sorted({k for r in self.rows for k in r["unknown_context"]})
        if unknown: message+=f" {len(unknown)} unavailable context fields; manual labels are not verified."
        self.summary.set(message); self.draw()
    def draw(self,*_):
        c=self.canvas; c.delete("all"); w=max(1,c.winfo_width()); h=max(155,c.winfo_height())
        key="median_snr_db" if self.chart_mode.get()=="Median SNR" else "median_power_api_db"
        rows=self.rows if len(self.rows)<=8 else [self.rows[0]]+self.rows[-7:]
        vals=[r[key] for r in rows if r[key] is not None]
        if not vals: c.create_text(w/2,h/2,text="Capture a baseline to compare settings",fill="#91a999"); return
        lo,hi=min(vals),max(vals)
        if key=="median_snr_db": lo=min(0,lo); hi=max(0,hi)
        else: lo=lo-5
        if hi-lo<1: hi=lo+1
        left=48; right=max(left+1,w-12); top=16; bottom=h-37
        def y(v): return bottom-(v-lo)/(hi-lo)*(bottom-top)
        for v in (lo,(lo+hi)/2,hi):
            c.create_line(left,y(v),right,y(v),fill="#344a40")
            c.create_text(left-5,y(v),text=f"{v:.1f}",anchor="e",fill="#91a999")
        step=(right-left)/len(rows)
        for i,r in enumerate(rows):
            x=left+step*(i+.5); v=r[key]
            if v is not None:
                color="#e9ae72" if r["overload"]=="Yes" else "#a8e58b" if r["overload"]=="No" else "#74bdf7"
                base_y=y(0) if key=="median_snr_db" else bottom
                c.create_rectangle(x-step*.32,min(y(v),base_y),x+step*.32,max(y(v),base_y),fill=color,outline="")
                c.create_text(x,max(8,y(v)-9),text=f"{v:.1f}",fill="#d5e5c6")
            tag="A" if r is self.rows[0] else r["setting"][:12]
            c.create_text(x,bottom+12,text=tag,fill="#d5e5c6",font=("Segoe UI",9))
        c.create_text(left,h-8,anchor="w",text="dB SNR" if key=="median_snr_db" else "API power dB • offset axis",fill="#91a999")

def run_gui(url):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    root=tk.Tk(); root.title("TROLLfx // SIGNAL HUNTER 0.6.3")
    root.geometry("1380x900"); root.minsize(800,600)
    bg="#17211e"; panel="#22312b"; fg="#d5e5c6"; accent="#b5e48b"; dim="#91a999"
    root.configure(bg=bg)
    style=ttk.Style(root); configure_dark_theme(root,style,panel,fg,accent)
    cmds,events=queue.Queue(),queue.Queue()
    worker=Worker(cmds,events); worker.start()
    connected=False; busy=False; closing=False; last_sample=None; recording=False
    audio_panel=None; gain_panel=None
    rows=[]; trace=deque(maxlen=120)
    try: journal=Journal(DB_PATH)
    except Exception as exc:
        messagebox.showerror("Log unavailable",str(exc)); root.destroy(); worker.quit.set(); return
    setup=tk.StringVar(value="")
    hunt=tk.StringVar(value="AM broadcast dial")
    threshold=tk.StringVar(value="8")
    hours=tk.StringVar(value="8")
    summary=tk.StringVar(value="No scan started")
    hit_only=tk.BooleanVar(value=False)
    def setup_name(): return antenna.get()+(" / "+setup.get().strip() if setup.get().strip() else "")
    status=tk.StringVar(value="Enable WebSocket Server in SDRconnect Preferences, then start the receiver.")
    freq=tk.StringVar(value="—"); power=tk.StringVar(value="—"); snr=tk.StringVar(value="—")
    endpoint=tk.StringVar(value=url); antenna=tk.StringVar(value="Original MLA-30+")
    dwell=tk.StringVar(value="30"); group=tk.StringVar(value="40m / 20m")
    mhz=tk.StringVar(value="5.000000"); mode=tk.StringVar(value="AM"); bw=tk.StringVar(value="5000")
    def label(parent,text,size=10,color=fg):
        return tk.Label(parent,text=text,font=("Segoe UI",size),bg=bg,fg=color)
    header=tk.Frame(root,bg=bg); header.pack(fill="x",padx=16,pady=(12,4))
    label(header,"TROLLfx  /  SIGNAL HUNTER 0.6.3",21,accent).pack(side="left")
    conn=ttk.Button(header,text="Connect",command=lambda: cmds.put(("connect",endpoint.get().strip())))
    conn.pack(side="right"); ttk.Entry(header,textvariable=endpoint,width=26).pack(side="right",padx=6)
    toolsbar=tk.Frame(root,bg=bg); toolsbar.pack(fill="x",padx=16)
    pinned=tk.BooleanVar(value=False)
    def live_audio(): return audio_panel is not None and audio_panel.win.winfo_exists()
    def live_gain(): return gain_panel is not None and gain_panel.win.winfo_exists()
    def float_window():
        root.attributes("-topmost",pinned.get())
        if live_audio(): audio_panel.win.attributes("-topmost",pinned.get())
        if live_gain(): gain_panel.win.attributes("-topmost",pinned.get())
    ttk.Checkbutton(toolsbar,text="Always on top",variable=pinned,command=float_window).pack(side="left")
    def audio_request(cmd,args):
        if connected and not busy and not closing:
            setbusy(True); cmds.put((cmd,args))
    def open_audio():
        nonlocal audio_panel
        if live_audio(): audio_panel.win.lift(); return
        audio_panel=AudioPanel(root,audio_request,lambda:connected and not busy and not closing)
        audio_panel.win.attributes("-topmost",pinned.get())
        if connected and not busy and not closing: audio_panel.read()
    ttk.Button(toolsbar,text="Audio / device status",command=open_audio).pack(side="left",padx=6)
    def gain_request(trial):
        if connected and not busy and not closing:
            worker.cancel.clear(); setbusy(True); cmds.put(("gain_capture",trial))
    def open_gain():
        nonlocal gain_panel
        if live_gain(): gain_panel.win.deiconify(); gain_panel.win.lift(); return
        gain_panel=GainLab(root,gain_request,lambda:connected and not busy and not closing,setup_name,worker.cancel)
        gain_panel.win.attributes("-topmost",pinned.get())
    ttk.Button(toolsbar,text="GAIN LAB",command=open_gain).pack(side="left",padx=6)
    meter=tk.Frame(root,bg=bg); meter.pack(fill="x",padx=16,pady=6)
    for title,var in [("TUNED MHz",freq),("POWER (API dB)",power),("SNR (dB)",snr)]:
        frame=tk.Frame(meter,bg=panel,padx=15,pady=9); frame.pack(side="left",expand=True,fill="both",padx=3)
        tk.Label(frame,text=title,bg=panel,fg=dim).pack(anchor="w")
        tk.Label(frame,textvariable=var,bg=panel,fg=accent,font=("Consolas",26)).pack(anchor="w")
    recbar=tk.Frame(root,bg=bg); recbar.pack(fill="x",padx=16,pady=(0,4))
    rec_layout=tk.StringVar(value="Auto"); rec_status=tk.StringVar(value="WAV / 48 kHz · Auto needs ~3s; Mono/Stereo for short clips")
    armed=False
    trigger=threading.Event()
    left_only=tk.BooleanVar(value=False)
    trigger_threshold=tk.StringVar(value="Off")

    def toggle_record(arm=False):
        nonlocal recording,armed
        if recording:
            if armed and not arm:
                trigger.set()
                rec_status.set("Capture requested • waiting for audio layout…")
                rec_btn.configure(state="disabled")
                return
            worker.cancel.set()
            rec_btn.configure(state="disabled")
            arm_btn.configure(state="disabled")
            rec_status.set("Stopping…")
        elif connected and not busy and not closing:
            worker.cancel.clear()
            trigger.clear()
            recording=True
            armed=arm
            setbusy(True)
            rec_status.set("Waiting for SDRconnect audio…")
            db=float(trigger_threshold.get()) if arm and trigger_threshold.get()!="Off" else None
            cmds.put(("record",(setup_name(),rec_layout.get(),trigger if arm else None,db,left_only.get())))
    rec_btn=ttk.Button(recbar,text="● Record audio",command=toggle_record); rec_btn.pack(side="left")
    arm_btn=ttk.Button(recbar,text="Arm 10s",command=lambda:toggle_record(True)); arm_btn.pack(side="left")
    ttk.Label(recbar,text="SNR dB").pack(side="left",padx=4)
    gate=ttk.Combobox(recbar,textvariable=trigger_threshold,values=("Off",3,6,9,12,15,20,25,30),width=4,state="readonly")
    gate.pack(side="left")
    mono_btn=ttk.Checkbutton(recbar,text="Save L mono",variable=left_only)
    mono_btn.pack(side="left",padx=4)
    ttk.Button(recbar,text="Samples",command=lambda:sample_browser(root)).pack(side="left")
    layout_box=ttk.Combobox(recbar,textvariable=rec_layout,values=("Auto","Mono","Stereo"),state="readonly",width=8); layout_box.pack(side="left",padx=5)
    def open_recordings():
        import os,sys,subprocess
        try:
            RECORD_DIR.mkdir(parents=True,exist_ok=True)
            if sys.platform=="win32": os.startfile(str(RECORD_DIR))
            elif sys.platform=="darwin": subprocess.Popen(["open",str(RECORD_DIR)])
            else: subprocess.Popen(["xdg-open",str(RECORD_DIR)])
        except Exception as exc: status.set(str(exc))
    ttk.Button(recbar,text="Open recordings",command=open_recordings).pack(side="left",padx=5)
    tk.Label(recbar,textvariable=rec_status,bg=bg,fg="#f4c46b").pack(side="left",padx=6)
    upper=tk.Frame(root,bg=bg); upper.pack(fill="x",padx=16,pady=4)
    label(upper,"Antenna").pack(side="left"); antenna_box=ttk.Combobox(upper,textvariable=antenna,width=26,values=tuple(PROFILES),state="readonly"); antenna_box.pack(side="left",padx=5)
    label(upper,"MHz").pack(side="left"); ttk.Entry(upper,textvariable=mhz,width=12).pack(side="left",padx=4)
    ttk.Combobox(upper,textvariable=mode,values=MODES,width=5,state="readonly").pack(side="left")
    label(upper,"Filter Hz").pack(side="left",padx=(6,0)); ttk.Entry(upper,textvariable=bw,width=7).pack(side="left",padx=4)
    def setbusy(v):
        nonlocal busy,recording,armed
        busy=v
        if not v: recording=armed=False
        rec_btn.configure(text="Capture now" if armed else "Stop recording" if recording else "● Record audio",state="normal" if connected and (not busy or recording) else "disabled")
        arm_btn.configure(text="Cancel arm" if armed else "Arm 10s",
                          state="normal" if connected and (armed or not busy) else "disabled")
        mono_btn.configure(state="disabled" if busy else "normal")
        gate.configure(state="disabled" if busy else "readonly")
        layout_box.configure(state="disabled" if busy else "readonly")
        for b in (tune_btn,preset_btn,scan_btn,save_btn,hunt_btn,overnight_btn): b.configure(state="normal" if connected and not busy else "disabled")
        stop_btn.configure(state="normal" if busy else "disabled")
        lab_btn.configure(state="disabled" if busy else "normal")
        conn.configure(state="disabled" if busy else "normal")
        antenna_box.configure(state="disabled" if busy else "readonly")
        group_box.configure(state="disabled" if busy else "readonly")
        setup_entry.configure(state="disabled" if busy else "normal")
        if live_audio(): audio_panel.sync()
        if live_gain(): gain_panel.sync()
    def tune(p):
        if connected and not busy: setbusy(True); cmds.put(("tune",p))
    def manual():
        try:
            f=round(float(mhz.get())*1e6); b=int(bw.get())
            if not 1000<=f<=2_000_000_000 or not 100<=b<=250000: raise ValueError()
            tune(Preset("Manual",f,mode.get(),b,"custom"))
        except ValueError: status.set("Enter a valid MHz frequency and filter bandwidth (Hz).")
    tune_btn=ttk.Button(upper,text="Tune",command=manual); tune_btn.pack(side="left")
    experiments=tk.Frame(root,bg=bg); experiments.pack(fill="x",padx=16,pady=4)
    label(experiments,"Setup / ground").pack(side="left")
    setup_entry=ttk.Entry(experiments,textvariable=setup,width=18); setup_entry.pack(side="left",padx=4)
    label(experiments,"Discovery").pack(side="left",padx=4)
    ttk.Combobox(experiments,textvariable=hunt,values=tuple(SWEEPS),state="readonly",width=19).pack(side="left")
    label(experiments,"Hit ≥ dB").pack(side="left",padx=4); ttk.Entry(experiments,textvariable=threshold,width=4).pack(side="left")
    label(experiments,"Repeat hours").pack(side="left",padx=4); ttk.Entry(experiments,textvariable=hours,width=4).pack(side="left")
    body=tk.PanedWindow(root,orient="horizontal",bg=bg,sashwidth=6); body.pack(fill="both",expand=True,padx=16,pady=5)
    left=tk.Frame(body,bg=bg); right=tk.Frame(body,bg=bg); body.add(left,minsize=285); body.add(right,minsize=450)
    controls=tk.Frame(left,bg=bg); controls.pack(fill="x")
    group_box=ttk.Combobox(controls,textvariable=group,values=PROFILES[antenna.get()],state="readonly",width=20); group_box.pack(side="left")
    label(controls,"Dwell s").pack(side="left",padx=4); ttk.Entry(controls,textvariable=dwell,width=4).pack(side="left")
    choices=tk.Listbox(left,bg="#101a16",fg=fg,selectbackground="#42654d",font=("Consolas",10),height=14,exportselection=False)
    choices.pack(fill="both",expand=True,pady=5)
    def populate(*_):
        choices.delete(0,"end")
        for p in select(group.get()): choices.insert("end",f"{p.hz/1e6:10.6f} {p.name}")
    group.trace_add("write",populate); populate()
    def profile_changed(*_):
        groups=PROFILES[antenna.get()]
        group_box.configure(values=groups)
        group.set(groups[0])
    antenna.trace_add("write",profile_changed)
    note=tk.StringVar(value="Select a target. Antenna profiles are suggestions, not measured bandwidths.")
    tk.Label(left,textvariable=note,wraplength=330,bg=bg,fg=dim,justify="left").pack(fill="x")
    def preview(event=None):
        sel=choices.curselection()
        if sel:
            p=select(group.get())[sel[0]]
            mhz.set(f"{p.hz/1e6:.6f}"); mode.set(p.mode); bw.set(str(p.bw))
            note.set(p.note or ("Digital signal: separate decoder required." if "FT8" in p.name or "AIS" in p.name else "Tune selected to listen or compare SNR."))
    choices.bind("<<ListboxSelect>>",preview)

    def pick():
        sel=choices.curselection()
        if sel: tune(select(group.get())[sel[0]])
    def start_scan(discovery=False,overnight=False):
        if not connected or busy: return
        try:
            seconds=int(dwell.get()); level=float(threshold.get())
            duration=float(hours.get())*3600 if overnight else 0
            if not 5<=seconds<=300 or not math.isfinite(level) or not -10<=level<=60 or (overnight and not 0.05<=duration/3600<=24): raise ValueError()
        except ValueError: status.set("Dwell 5–300 s; threshold −10 to 60 dB; repeat 0.05–24 h."); return
        presets=sweep_targets(hunt.get()) if discovery else select(group.get())
        if not presets: return
        estimate=sum(dwell_for(p,seconds)+2 for p in presets)
        if overnight:
            answer=messagebox.askyesnocancel("Overnight scan","Repeat discovery sweep?\nYes = discovery sweep; No = current preset group; Cancel = stop.\nThe scanner stops at the requested duration and restores tuning.")
            if answer is None: return
            discovery=answer
            presets=sweep_targets(hunt.get()) if discovery else select(group.get())
        elif discovery and not messagebox.askyesno("Discovery sweep",f"{len(presets)} channels, about {estimate/60:.1f}+ minutes. Start?"):
            return
        worker.cancel.clear(); setbusy(True)
        summary.set("Scan running • results saved automatically")
        cmds.put(("scan",(presets,seconds,setup_name(),duration,level,"Discovery" if discovery else "Preset")))
    def scan(): start_scan()
    hunt_btn=ttk.Button(experiments,text="Find signals",command=lambda:start_scan(True)); hunt_btn.pack(side="left",padx=4)
    overnight_btn=ttk.Button(experiments,text="Overnight",command=lambda:start_scan(False,True)); overnight_btn.pack(side="left")
    buttons=tk.Frame(left,bg=bg); buttons.pack(fill="x")
    preset_btn=ttk.Button(buttons,text="Tune selected",command=pick); preset_btn.pack(side="left")
    scan_btn=ttk.Button(buttons,text="Scan group",command=scan); scan_btn.pack(side="left",padx=3)
    stop_btn=ttk.Button(buttons,text="Stop",command=worker.cancel.set); stop_btn.pack(side="left")
    choices.bind("<Double-Button-1>",lambda e: pick())
    graph_bar=tk.Frame(right,bg=bg); graph_bar.pack(fill="x")
    graph_view=tk.StringVar(value="Frequency sweep")
    graph_metric=tk.StringVar(value="Median SNR")
    graph_run=tk.StringVar(value="Latest run")
    graph_detail=tk.StringVar(value="Run a scan to build a frequency plot. Double-click a measured point to tune.")
    ttk.Combobox(graph_bar,textvariable=graph_view,values=("Frequency sweep","Live time history"),state="readonly",width=19).pack(side="left")
    metric_box=ttk.Combobox(graph_bar,textvariable=graph_metric,values=tuple(PLOT_METRICS),state="readonly",width=15); metric_box.pack(side="left",padx=4)
    run_box=ttk.Combobox(graph_bar,textvariable=graph_run,values=("Latest run",),state="readonly",width=30); run_box.pack(side="left",fill="x",expand=True)
    run_ids={}; plotted=[]; graph_cache=[]
    canvas=tk.Canvas(right,bg="#101a16",height=215,highlightthickness=0); canvas.pack(fill="x",pady=4)
    tk.Label(right,textvariable=graph_detail,bg=bg,fg=dim,anchor="w",justify="left",wraplength=740).pack(fill="x")
    def load_graph():
        records=journal.runs()
        run_ids.clear()
        for rid,ant,kind,stamp in records:
            run_ids[f"{stamp[:16].replace('T',' ')} UTC • {ant[:18]} • {rid[:6]}"]=rid
        run_box.configure(values=("Latest run",*run_ids))
        if graph_run.get()!="Latest run" and graph_run.get() not in run_ids: graph_run.set("Latest run")
        selected=(records[0][0] if records else None) if graph_run.get()=="Latest run" else run_ids.get(graph_run.get())
        graph_cache[:]=list(journal.run_rows(selected)) if selected else []
    def chart(event=None):
        canvas.delete("all"); plotted.clear()
        w=canvas.winfo_width(); h=canvas.winfo_height()
        if w<120 or h<70: return
        x0=58; x1=w-16; y0=20; y1=h-32
        live=graph_view.get()=="Live time history"
        metric=graph_metric.get()
        if live:
            vals=[(i,number(v[1] if metric=="Received power" else v[0])) for i,v in enumerate(trace)]
            yy=[v for _,v in vals if v is not None]
            lower,upper=axis_bounds(yy)
            xmin,xmax=0,119
            title="Received power (API dB)" if metric=="Received power" else "Live SNR (dB) • current frequency"
        else:
            points=frequency_points(graph_cache,metric)
            if not points:
                canvas.create_text(w/2,h/2,text="No completed measurements for this run",fill=dim)
                graph_detail.set("Scan a group or use Find signals to populate the frequency graph.")
                return
            idx=PLOT_METRICS[metric]
            yy=[float(r[idx]) for r in points]
            lower,upper=axis_bounds(yy)
            xmin=min(r[3]/1e6 for r in points); xmax=max(r[3]/1e6 for r in points)
            if xmin==xmax: xmin-=.005; xmax+=.005
            title=metric+" (API dB)" if metric=="Received power" else metric+" (dB)"
        def xy(x,y):
            return x0+(x-xmin)/(xmax-xmin)*(x1-x0), y1-(y-lower)/(upper-lower)*(y1-y0)
        canvas.create_text(x0,8,text=title,fill=fg,anchor="w",font=("Segoe UI",9))
        for j in range(5):
            v=lower+(upper-lower)*j/4; _,py=xy(xmin,v)
            canvas.create_line(x0,py,x1,py,fill="#2c4036")
            canvas.create_text(x0-6,py,text=f"{v:.1f}",anchor="e",fill=dim,font=("Consolas",8))
        for j in range(5):
            v=xmin+(xmax-xmin)*j/4; px,_=xy(v,lower)
            canvas.create_line(px,y0,px,y1,fill="#2c4036")
            canvas.create_text(px,y1+10,text=str(round(v)) if live else f"{v:.3f}",fill=dim,font=("Consolas",8))
        canvas.create_text((x0+x1)/2,h-7,text="Sample age (oldest → newest)" if live else "Frequency (MHz)",fill=dim,font=("Segoe UI",9))
        if live:
            segment=[]
            for x,v in vals:
                if v is None:
                    if len(segment)>=4: canvas.create_line(*segment,fill=accent,width=2)
                    segment=[]; continue
                segment.extend(xy(x,v))
            if len(segment)>=4: canvas.create_line(*segment,fill=accent,width=2)
            elif len(segment)==2: canvas.create_oval(segment[0]-2,segment[1]-2,segment[0]+2,segment[1]+2,fill=accent,outline="")
            graph_detail.set("Current tuned frequency only • history resets when you retune.")
        else:
            idx=PLOT_METRICS[metric]
            for row in points:
                x,y=xy(row[3]/1e6,float(row[idx]))
                color="#f4c46b" if row[23] else accent
                canvas.create_line(x,y1,x,y,fill="#385544")
                canvas.create_oval(x-4,y-4,x+4,y+4,fill=color,outline="")
                plotted.append((x,y,row))
            graph_detail.set(f"{len(points)} completed channel measurements • {points[-1][1]} • gold = SNR hit • stepped scan, not live FFT")
    def graph_change(*_):
        live=graph_view.get()=="Live time history"
        run_box.configure(state="disabled" if live else "readonly")
        metric_box.configure(values=("Live SNR","Received power") if live else tuple(PLOT_METRICS))
        if live and graph_metric.get() in ("Median SNR","Peak SNR"): graph_metric.set("Live SNR")
        if not live and graph_metric.get()=="Live SNR": graph_metric.set("Median SNR")
        if not live: load_graph()
        chart()
    def nearest(event):
        if not plotted: return None
        x,y,row=min(plotted,key=lambda v:(v[0]-event.x)**2+(v[1]-event.y)**2)
        return row if (x-event.x)**2+(y-event.y)**2<225 else None
    def hover(event):
        row=nearest(event)
        if row: graph_detail.set(f"{row[3]/1e6:.6f} MHz • {row[2]} • {row[4]} / {row[5]} Hz • SNR {fmt(row[9])} dB • Power {fmt(row[8])} API dB")
    def graph_tune(event):
        row=nearest(event)
        if row and connected and not busy:
            mhz.set(f"{row[3]/1e6:.6f}"); mode.set(row[4]); bw.set(str(row[5]))
            tune(Preset(row[2],row[3],row[4],row[5],"History"))
    canvas.bind("<Configure>",chart)
    canvas.bind("<Motion>",hover)
    canvas.bind("<Leave>",chart)
    canvas.bind("<Double-Button-1>",graph_tune)
    graph_view.trace_add("write",graph_change); graph_metric.trace_add("write",graph_change); graph_run.trace_add("write",graph_change)
    graph_change()
    label(right,"MEASUREMENTS  •  median SNR / peak SNR",11,accent).pack(anchor="w")
    table=ttk.Treeview(right,columns=("name","antenna","p","s","peak","n"),show="headings",height=9)
    for key,title,w in [("name","Target",155),("antenna","Antenna",135),("p","Power",65),("s","SNR",55),("peak","Peak",55),("n","n",35)]:
        table.heading(key,text=title); table.column(key,width=w,stretch=key in ("name","antenna"))
    table.pack(fill="both",expand=True)
    row_items={}
    def showrow(row):
        if hit_only.get() and not row[23]: return
        iid=table.insert("","end",values=(("★ " if row[23] else "")+row[2],row[1],fmt(row[8]),fmt(row[9]),fmt(row[10]),row[7]))
        row_items[iid]=row
    def refresh():
        table.delete(*table.get_children()); row_items.clear()
        for row in rows: showrow(row)
        table.yview_moveto(1)
    rows.extend(journal.recent()); refresh()
    def tune_result(event=None):
        ids=table.selection()
        if not ids or not connected or busy: return
        r=row_items[ids[0]]
        mhz.set(f"{r[3]/1e6:.6f}"); mode.set(r[4]); bw.set(str(r[5]))
        tune(Preset(r[2],r[3],r[4],r[5],"History"))
    table.bind("<Double-Button-1>",tune_result)
    def addrow(row):
        try: journal.add(row)
        except Exception as exc:
            worker.cancel.set(); messagebox.showerror("Log write failed","Scan stopping. "+str(exc)); return
        rows.append(row)
        if len(rows)>2000:
            rows.pop(0); refresh()
        else: showrow(row)
        table.yview_moveto(1)
        if graph_view.get()=="Frequency sweep":
            load_graph(); chart()
    lab_window=None
    def launch_lab():
        nonlocal lab_window
        if lab_window and lab_window.win.winfo_exists():
            lab_window.win.lift(); return
        lab_window=AntennaLab(root,journal,worker,lambda: connected and not busy and not closing,
                              lambda args: (setbusy(True),cmds.put(("scan",args))),bg,panel,fg,accent,dim)
    def capture():
        if connected and not busy:
            setbusy(True); cmds.put(("capture",setup_name()))
    footer=tk.Frame(right,bg=bg); footer.pack(fill="x",pady=5)
    save_btn=ttk.Button(footer,text="Capture reading",command=capture); save_btn.pack(side="left")
    def export():
        filename=filedialog.asksaveasfilename(defaultextension=".csv",initialfile="TROLLfx_measurements.csv",filetypes=[("CSV","*.csv")])
        if filename:
            try:
                with open(filename,"w",encoding="utf-8",newline="") as f:
                    writer=csv.writer(f); writer.writerow(FIELDS); writer.writerows(journal.all())
                status.set("Saved "+filename)
            except OSError as exc: status.set(str(exc))
    ttk.Button(footer,text="Export all CSV",command=export).pack(side="left",padx=4)
    def report():
        comparisons,recurring=report_rows(journal.all())
        win=tk.Toplevel(root); win.title("Antenna shootout / Interference clues"); win.geometry("920x620")
        report=tk.Text(win,wrap="word",bg="#101a16",fg=fg,font=("Consolas",10))
        report.pack(fill="both",expand=True)
        lines=["ANTENNA SHOOTOUT — matched frequency, mode, bandwidth and read-only settings",
               "Rank by median SNR. Compare close in time; propagation, AGC and other unobserved settings may differ.",""]
        for key,scores in sorted(comparisons):
            lines.append(f"{key[0]/1e6:.6f} MHz  {key[1]}  {key[2]} Hz")
            lines.extend(f"  {a}: {v:.1f} dB median SNR ({n} dwells)" for v,a,n in scores)
            lines.append("")
        if not comparisons: lines.append("No matched runs yet. Scan the same group with each antenna / ground label.")
        lines.extend(["","RECURRING ACTIVITY / QUIET-CHANNEL POWER",
                      "Repeated hits may be stations OR interference. Low-SNR power is a relative proxy, not a calibrated noise floor.",
                      "Hit counts use the threshold recorded during each dwell. Double-click a logged result to tune it."])
        for key,a,n,hits,quiet in sorted(recurring,key=lambda r:(-r[3],r[0][0]))[:200]:
            lines.append(f"{key[0]/1e6:.6f} MHz {key[1]} | {a} | {hits}/{n} hits | low-SNR power {fmt(quiet)} API dB")
        if not recurring: lines.append("Repeat scans at least three times to populate this section.")
        report.insert("1.0","\n".join(lines)); report.configure(state="disabled")
    ttk.Button(footer,text="Compare / noise clues",command=report).pack(side="left",padx=4)
    lab_btn=ttk.Button(footer,text="ANTENNA LAB",command=launch_lab); lab_btn.pack(side="left",padx=4)
    ttk.Checkbutton(footer,text="Hits only",variable=hit_only,command=refresh).pack(side="left")
    tk.Label(right,textvariable=summary,bg=bg,fg=accent,anchor="w").pack(fill="x")
    label(right,"Local log: "+str(DB_PATH),9,dim).pack(anchor="w")
    # Reserve visible status area at the top, not below a growing table.
    tk.Label(root,textvariable=status,bg=panel,fg=fg,anchor="w",wraplength=1000,padx=12,pady=8).pack(fill="x",before=meter,padx=16)
    label(root,"Before scanning: deselect active SDRconnect Bands button (unframe) • no automatic RF gain/Bias-T writes • AIS/ADS-B RF only",9,dim).pack(anchor="w",padx=16)
    setbusy(False)
    def pump():
        nonlocal connected,last_sample,busy,armed
        while True:
            try: ev=events.get_nowait()
            except queue.Empty: break
            kind,*a=ev
            if kind=="connected":
                connected=True; state,started,control=a
                if live_audio(): audio_panel.invalidate("Connected; read current settings.")
                status.set("Connected • "+("receiver ready" if started and control else "start receiver / check control in SDRconnect"))
                setbusy(False)
                if lab_window and lab_window.win.winfo_exists(): lab_window.refresh()
            elif kind=="disconnected":
                connected=False; last_sample=None; freq.set("—"); power.set("—"); snr.set("—"); trace.clear(); chart(); status.set(a[0]); setbusy(False)
                if live_audio(): audio_panel.invalidate("Disconnected.")
            elif kind=="status":
                status.set(a[0])
                if recording: rec_status.set(a[0])
                if lab_window and lab_window.win.winfo_exists(): lab_window.status.set(a[0])
            elif kind=="busy":
                setbusy(a[0])
                if lab_window and lab_window.win.winfo_exists(): lab_window.refresh()
            elif kind=="gain_progress":
                if live_gain(): gain_panel.progress(*a)
            elif kind=="gain_result":
                if live_gain(): gain_panel.finish(a[0])
            elif kind=="gain_error":
                if live_gain(): gain_panel.fail(a[0])
            elif kind=="audio_state":
                if live_audio():
                    audio_panel.update(a[0]); audio_panel.message.set("Readback refreshed. Unavailable = unsupported or no response.")
            elif kind=="audio_changed":
                if live_audio():
                    key,actual=a; audio_panel.update({key:actual}); audio_panel.message.set("Verified receiver readback: "+AUDIO_CONTROLS[key][0]+" = "+actual)
            elif kind=="audio_error":
                if live_audio(): audio_panel.invalidate("Change/read not verified: "+a[0]+"; refresh before retrying.")
            elif kind=="row":
                addrow(a[0])
                if lab_window and lab_window.win.winfo_exists() and a[0][13].startswith("Lab:"): lab_window.refresh()
            elif kind=="lab_done":
                if lab_window and lab_window.win.winfo_exists(): lab_window.finish(*a)
            elif kind=="summary": summary.set(f"Run {a[0]} • {a[1]} measurements • {a[2]} hits • {a[3]} cycle(s)")
            elif kind=="armed":
                sec,db=a
                if not trigger.is_set():
                    rec_status.set("ARMED • "+(f"{sec:.1f}s / 10s" if sec is not None else "detecting input")+f" • SNR {db}")
            elif kind=="committed":
                rec_btn.configure(text="Stop recording",state="normal")
                arm_btn.configure(text="Arm 10s",state="disabled")
                armed=False
                rec_status.set(f"REC • {a[0]} • {a[1]:.1f}s buffered")
            elif kind=="record_progress":
                sec,ch,size=a
                rec_status.set(f"● REC  {int(sec)//60:02d}:{int(sec)%60:02d}   |   {ch or 'detecting'} ch   |   {size/1024:.0f} KiB")
            elif kind=="record_saved":
                path,meta=a
                rec_status.set(f"Saved {meta['duration_seconds']:.1f}s • {Path(path).name}")
                status.set(("Partial capture: "+str(meta["error"])+" • " if meta["error"] else "")+"WAV saved: "+path)
            elif kind=="sample":
                f,p,s=a
                if live_gain(): gain_panel.sample(f,p,s)
                if last_sample and last_sample[0]!=f: trace.clear()
                last_sample=(f,p,s,time.monotonic())
                freq.set("—" if f is None else f"{f/1e6:.6f}"); power.set(fmt(p)); snr.set(fmt(s)); trace.append((s,p));
                if graph_view.get()=="Live time history": chart()
        if closing and not busy:
            worker.quit.set(); journal.close(); root.destroy(); return
        root.after(100,pump)
    def close():
        nonlocal closing
        if closing: return
        closing=True; worker.cancel.set(); status.set("Closing; waiting for receiver restoration or WAV finalization…")
    root.protocol("WM_DELETE_WINDOW",close)
    root.after(100,pump); root.mainloop()
    worker.quit.set(); worker.join(timeout=2)

def buffer_self_test():
    """Deliver 13 seconds without sleeping. Each second has a distinct frame tag."""
    import struct,tempfile,wave
    cancel=threading.Event()
    fire=threading.Event()
    events=[]
    class Burst:
        index=0
        def state(self): return dict(zip(TUNE_KEYS,("5000000","5000000","AM","5000")))
        def sample(self): return 5000000,-90,11
        def get(self,key): return "true" if key=="started" else self.state()[key]
        def send(self,event,value): assert event=="audio_stream_enable"
        def recv(self,timeout):
            self.index+=1
            if self.index==12: fire.set()
            if self.index==13: cancel.set()
            return b"\x01\x00"+struct.pack("<hh",self.index,-900)*AUDIO_RATE
    radio=Burst()
    radio.ws=radio
    def collect(*event): events.append(event)
    with tempfile.TemporaryDirectory() as d:
        record_audio(radio,"TEST","Stereo",cancel,collect,Path(d),20,trigger=fire,left_only=True)
        _,path,meta=next(e for e in events if e[0]=="record_saved")
        assert meta["pre_roll_frames"]==10*AUDIO_RATE and meta["frames"]==12*AUDIO_RATE
        with wave.open(path,"rb") as w:
            for tag in range(2,14):
                assert w.readframes(AUDIO_RATE)==struct.pack("<h",tag)*AUDIO_RATE
        edited=export_sample(path,1,2,True)
        with wave.open(str(edited),"rb") as w:
            assert w.readframes(AUDIO_RATE)==struct.pack("<h",29204)*AUDIO_RATE
    print("PASS: ten-second rollover, exact stereo left extraction, continuous tail and normalized trim.")


def recording_self_test():
    buffer_self_test()
    import tempfile, wave
    from websockets.sync.server import serve
    state=dict(zip(TUNE_KEYS,("5000000","5000000","AM","5000")))
    state.update(started="true",signal_power="-90",signal_snr="11")
    commands=[]
    behavior={"channels":1,"retune":False,"quiet":False}
    def handler(ws):
        stop=threading.Event(); th=None
        def stream():
            began=time.monotonic()
            while not stop.is_set():
                try:
                    # Synthetic silent PCM, not a captured station.
                    ws.send(b"\x02\x00"+bytes(16))  # IQ frames must be ignored
                    if not behavior["quiet"]:
                        ws.send(b"\x01\x00"+bytes(4800*behavior["channels"]))
                    if behavior["retune"] and time.monotonic()-began>.25:
                        ws.send(json.dumps({"event_type":"property_changed","property":"device_vfo_frequency","value":"5000100"}))
                        return
                except Exception: return
                stop.wait(.05)
        try:
            for raw in ws:
                msg=json.loads(raw); commands.append(msg)
                if msg["event_type"]=="audio_stream_enable":
                    if msg["value"]=="true":
                        stop.clear(); th=threading.Thread(target=stream,daemon=True); th.start()
                    else:
                        stop.set()
                        if th: th.join(1)
                elif msg["event_type"]=="get_property":
                    k=msg["property"]
                    ws.send(json.dumps({"event_type":"get_property_response","property":k,"value":state.get(k,"")}))
                else: raise AssertionError("Unexpected write: "+str(msg))
        finally:
            stop.set()
            if th: th.join(1)
    assert pcm_audio_frame(b"\x02\x00"+bytes(4)) is None
    assert pcm_audio_frame(b"\x01\x00"+bytes(4))==bytes(4)
    try: pcm_audio_frame(b"\x01\x00\x00"); raise AssertionError("odd byte packet accepted")
    except ValueError: pass
    assert detect_audio_channels(288000,3)==1 and detect_audio_channels(576000,3)==2
    assert detect_audio_channels(420000,3) is None
    with tempfile.TemporaryDirectory() as d, serve(handler,"127.0.0.1",0) as server:
        url=f"ws://127.0.0.1:{server.socket.getsockname()[1]}"
        thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        r=Radio(url); events=[]
        def emit(*a): events.append(a)
        try:
            for layout,ch,limit in (("Auto",1,3.9),("Auto",2,3.9),("Mono",1,0.5)):
                behavior["channels"]=ch
                cancel=threading.Event(); events.clear()
                if layout=="Mono":
                    timer=threading.Timer(.4,cancel.set); timer.start()
                record_audio(r,"TEST",layout,cancel,emit,Path(d),limit)
                saved=[e for e in events if e[0]=="record_saved"]
                assert len(saved)==1,events
                _,path,meta=saved[0]
                with wave.open(path,"rb") as wav:
                    assert wav.getnchannels()==ch and wav.getsampwidth()==2 and wav.getframerate()==48000
                    assert wav.getnframes()==meta["frames"]>0 and not any(wav.readframes(wav.getnframes()))
                assert meta["error"] is None and meta["receiver"]["device_vfo_frequency"]=="5000000"
                assert Path(path).with_suffix(".json").exists()
                assert r.state()=={k:state[k] for k in TUNE_KEYS}
            behavior.update(retune=True,channels=1)
            events.clear(); record_audio(r,"TEST","Mono",threading.Event(),emit,Path(d),2)
            saved=[e for e in events if e[0]=="record_saved"]
            assert saved and "tuning changed" in saved[0][2]["error"],events
            behavior.update(retune=False,quiet=True)
            events.clear(); record_audio(r,"TEST","Mono",threading.Event(),emit,Path(d),.3)
            assert not any(e[0]=="record_saved" for e in events)
            assert not list(Path(d).glob("*.part"))
            behavior.update(quiet=False,channels=2)
            for action in ("discard","manual","snr"):
                events.clear()
                fire=threading.Event()
                if action=="manual":
                    threading.Timer(.25,fire.set).start()
                record_audio(r,"TEST","Stereo",threading.Event(),emit,Path(d),
                             1.4 if action=="snr" else .6,trigger=fire,
                             threshold=9 if action=="snr" else None,left_only=True)
                saved=[e for e in events if e[0]=="record_saved"]
                if action=="discard":
                    assert not saved and not list(Path(d).glob("*.part"))
                    continue
                _,path,meta=saved[0]
                assert meta["trigger"]==action and meta["input_channels"]==2
                assert meta["channels"]==1 and 0<meta["pre_roll_frames"]<=meta["frames"]
                assert meta["error"] is None,events
                duration,peaks=sample_info(path)
                assert duration==meta["duration_seconds"] and not any(peaks)
                edited=export_sample(path,.05,.15,True)
                with wave.open(str(edited),"rb") as w:
                    assert w.getnchannels()==1 and w.getnframes()==4800
            assert truth(r.get("started"))  # barrier: mock has processed last disable
            stream_commands=[c["value"] for c in commands if c["event_type"]=="audio_stream_enable"]
            assert stream_commands==["true","false"]*8,stream_commands
            assert all(c["event_type"] in ("get_property","audio_stream_enable") for c in commands)
        finally:
            r.close(); server.shutdown()
    print("PASS: real WebSocket audio mock, PCM16 frame validation, mono/stereo detection, WAV and metadata, stop/retune/no-audio handling, no receiver writes or unfinished files.")


def self_test():
    assert len(select("Independent shortwave")) == 8
    assert len(select("Victoria repeaters")) == 7
    assert len(select("HF radio nets")) == 5
    assert select("HF radio nets")[0].hz == 14140000
    assert select("Victoria repeaters")[0].hz == 146840000
    assert len(select("World shortwave")) == 15
    assert [p.hz for p in select("Pacific HF weather")] == [4426000,8764000,13089000,17314000,6501000]
    assert [p.hz for p in select("Weather fax")] == [4344100,8680100,12784100,17149300,22525100]
    assert all(p.mode=="USB" and p.bw==3000 for p in select("Weather fax"))
    assert all(g in PROFILES["Long wire / water pipe"] for g in ("Independent shortwave","Pacific HF weather","Weather fax"))
    recording_self_test()
    from websockets.sync.server import serve
    data=dict(zip(TUNE_KEYS,("5000000","5000000","AM","5000")))
    data.update(started="true",can_control="true",signal_power="-91.2",signal_snr="10.4",device_sample_rate="10000000",lna_state="3")
    requests=[]
    behavior={"lo_locked":True,"vfo_requires_center":False,"filter_locked":False}
    def handler(ws):
        for raw in ws:
            m=json.loads(raw); requests.append(m); k=m["property"]
            if m["event_type"]=="set_property":
                if k=="filter_bandwidth" and behavior["filter_locked"]: pass
                elif k=="device_center_frequency" and behavior["lo_locked"]: pass
                elif k=="device_vfo_frequency" and behavior["vfo_requires_center"] and abs(int(m["value"])-int(data["device_center_frequency"]))>50000: pass
                else: data[k]=m["value"]
                ws.send(json.dumps({"event_type":"property_changed","property":k,"value":data[k]}))
            else:
                ws.send(json.dumps({"event_type":"get_property_response","property":k,"value":data.get(k,"")}))
    with serve(handler,"127.0.0.1",0) as server:
        port=server.socket.getsockname()[1]; th=threading.Thread(target=server.serve_forever,daemon=True); th.start()
        r=Radio(f"ws://127.0.0.1:{port}")
        before=r.state(); r.tune(PRESETS[7]); assert r.sample()==(7074000.,-91.2,10.4); assert data["device_center_frequency"]=="5000000"
        r.apply(before); assert r.state()==before
        data["device_sample_rate"]="250000"
        behavior.update(lo_locked=False,vfo_requires_center=True)
        r.tune(PRESETS[7]); assert r.sample()[0]==7074000 and data["device_center_frequency"]=="7074000"
        r.apply(before); assert r.state()==before
        behavior.update(lo_locked=True,vfo_requires_center=False)
        n=len(requests)
        try: r.tune(PRESETS[7]); raise AssertionError("Expected LO rejection")
        except RuntimeError as e: assert "device_center_frequency" in str(e)
        assert not any(m["event_type"]=="set_property" and m["property"]=="device_vfo_frequency" for m in requests[n:])
        data["device_sample_rate"]="10000000"
        data["can_control"]="false"
        try: r.tune(PRESETS[0]); raise AssertionError("Should refuse no-control")
        except RuntimeError: pass
        data["can_control"]="true"
        # Exercise entire scanner and cancellation/restoration using a real local WebSocket.
        w=Worker(queue.Queue(),queue.Queue()); w.radio=r
        th2=threading.Thread(target=w.scan,args=([PRESETS[0]],5,"TEST")); th2.start()
        time.sleep(3.5); w.cancel.set(); th2.join(10); assert not th2.is_alive()
        assert r.state()==before
        events=list(w.events.queue); results=[e[1] for e in events if e[0]=="row"]
        assert len(results)==1 and results[0][9]==10.4 and results[0][11]=="partial"
        # Bounded repeated scan using a short test dwell (GUI requires >=5s).
        w.cancel.clear(); w.scan([PRESETS[0]],0.1,"TEST",duration=7,threshold=8,kind="Discovery")
        assert r.state()==before
        summaries=[e for e in list(w.events.queue) if e[0]=="summary"]
        assert summaries[-1][2]>=2 and summaries[-1][4]>=2
        # Actual Lab worker path over the simulated WebSocket: strict readback and restoration.
        w.cancel.clear()
        w.scan([PRESETS[0]],1.2,"TEST",kind="Lab:test:Reference:5")
        assert r.state()==before
        done=[e for e in list(w.events.queue) if e[0]=="lab_done"]
        assert done[-1][4] is True, done[-1]
        behavior["filter_locked"]=True
        w.scan([PRESETS[0]],1.2,"TEST",kind="Lab:test:Reference:5")
        behavior["filter_locked"]=False
        done=[e for e in list(w.events.queue) if e[0]=="lab_done"]
        assert done[-1][4] is False and "Lab requires exact filter" in done[-1][5], done[-1]
        assert r.state()==before
        assert all(m["property"] in TUNE_KEYS for m in requests if m["event_type"]=="set_property")
        data.update(audio_volume_percent="35",audio_limiters="true",agc_enable="true")
        n=len(requests)
        settings=r.audio_settings()
        assert settings["audio_volume_percent"]=="35" and settings["audio_limiters"]=="true"
        assert settings["squelch_enable"] is None and all(m["event_type"]=="get_property" for m in requests[n:])
        n=len(requests)
        assert r.set_audio("audio_volume_percent",25)=="25"
        assert r.set_audio("audio_limiters","false")=="false"
        for key,value in (("lna_state","0"),("audio_volume_percent",101),("audio_volume_percent",2.5),("agc_enable","maybe"),("squelch_enable","true")):
            try: r.set_audio(key,value); raise AssertionError("Unsafe or unsupported write accepted")
            except ValueError: pass
        assert [m["property"] for m in requests[n:] if m["event_type"]=="set_property"]==["audio_volume_percent","audio_limiters"]
        assert r.state()==before
        print("PASS: audio readback and explicit allowlisted writes; unsupported fields, out-of-range volume and RF writes rejected.")
        # Gain Lab real local WebSocket mock: deliberately vary only RF gain state.
        start_req=len(requests)
        trial={"setting":"RF A","factor":"RF gain","overload":"No","dwell":.25,"antenna":"TEST","notes":""}
        a=gain_capture(r,trial,threading.Event(),lambda *e:None,interval=.035)
        assert a["median_snr_db"]==10.4 and a["snr_count"]>=3
        data.update(lna_state="4",signal_snr="14.4",signal_power="-85")
        b=gain_capture(r,dict(trial,setting="RF B",reference=a),threading.Event(),lambda *e:None,interval=.035)
        assert gain_mismatch(a,b) is None and abs(b["median_snr_db"]-a["median_snr_db"]-4)<.001
        assert gain_best([a,b]) is b and gain_best([a,dict(b,overload="Yes")]) is a
        assert gain_best([dict(a,overload="Unknown")]) is None
        data["filter_bandwidth"]="6000"
        try:
            gain_capture(r,dict(trial,reference=a),threading.Event(),lambda *e:None,interval=.035)
            raise AssertionError("Mismatched filter accepted")
        except RuntimeError as exc: assert "filter_bandwidth changed" in str(exc)
        data["filter_bandwidth"]=before["filter_bandwidth"]
        data["audio_limiters"]="true"
        try:
            gain_capture(r,dict(trial,reference=a),threading.Event(),lambda *e:None,interval=.035)
            raise AssertionError("Mismatched audio setting accepted")
        except RuntimeError as exc: assert "audio_limiters changed" in str(exc)
        data["audio_limiters"]="false"
        c=threading.Event(); c.set()
        try: gain_capture(r,trial,c,lambda *e:None); raise AssertionError("Canceled trial accepted")
        except RuntimeError as exc: assert "canceled" in str(exc)
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            path=save_gain_session("mock",[a,b],td)
            saved=json.loads(path.read_text())
            assert saved["best_observed_no_reported_overload"]=="RF B" and len(saved["trials"])==2
        assert all(m["event_type"]=="get_property" for m in requests[start_req:])
        assert r.state()==before
        print("PASS: read-only Gain Lab, matched RF trials, overload ranking, mismatches, cancellation and local JSON.")
        r.close(); server.shutdown()
    assert len(select("40m / 20m"))==5 and len(select("Time signals"))==5
    assert number("NaN") is None and number("--") is None
    assert dwell_for(PRESETS[2],5)==65 and dwell_for(PRESETS[7],5)==32
    assert all(select(g) for groups in PROFILES.values() for g in groups)
    assert len(sweep_targets("AM broadcast dial"))==118
    assert len(sweep_targets("FM broadcast dial"))==100
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"test.sqlite3"
        j=Journal(path)
        for a,v in (("A",12),("B",8)):
            for _ in range(3):
                row=measurement(a,PRESETS[0],{"filter_bandwidth":"6000"},("1000000","3","true","0","false","false","false","false"),[-90,-90],[v,v],"complete","run","Preset",8)
                j.add(row)
        j.close(); j=Journal(path)
        assert len(j.recent())==6
        pairs,recurring=report_rows(j.all())
        assert pairs[0][1][0]==(12,"A",3) and len(recurring)==2
        assert len(FIELDS)==len(row)
        points=frequency_points(j.run_rows("run"),"Median SNR")
        assert len(points)==1 and points[0][9]==8
        assert j.runs()[0][0]=="run"
        assert axis_bounds([-113,-95])[0]<=-113 and axis_bounds([-113,-95])[1]>=-95
        assert frequency_points([], "Peak SNR")==[]
        other=measurement("A",PRESETS[5],{"filter_bandwidth":"5000"},("1000000","3","true","0","false","false","false","false"),[-95,-95],[14,14],"complete","other","Preset",8)
        j.add(other)
        assert len(frequency_points(j.run_rows("run"),"Received power"))==1
        assert frequency_points(j.run_rows("other"),"Peak SNR")[0][3]==5000000
        j.close()
    # Lab: separate sessions, deterministic grids, strict matching, coverage and unavailable data.
    assert len(lab_targets("Reference"))==11
    assert len(lab_targets("40m + 20m survey"))==73
    for plan in LAB_PLANS:
        ts=lab_targets(plan)
        assert len({(p.hz,p.mode,p.bw) for p in ts})==len(ts)
    context=("1000000","3","true","0","false","false","false","false")
    target=lab_targets("Reference")[0]
    kind="Lab:test:Reference:5"
    def labrow(a,snr,context=context,status="complete",run="test-run",kind=kind):
        return measurement(a,target,{"filter_bandwidth":str(target.bw)},context,[-100,-100],[snr,snr],status,run,kind,8)
    x=labrow("A",12); y=labrow("B",8,run="second-run")
    assert lab_comparisons([x,y],["A","B"])[0][1]=={"A":12,"B":8}
    assert not lab_comparisons([x,labrow("B",30,context=("1000000","9",*context[2:]))],["A","B"])
    assert not lab_comparisons([x,labrow("B",30,context=("1000000","",*context[2:]))],["A","B"])
    assert not lab_comparisons([x,labrow("B",30,status="partial")],["A","B"])
    assert lab_run_counts([x,y],lab_targets("Reference"))=={("A","test-run"):1,("B","second-run"):1}
    with tempfile.TemporaryDirectory() as d:
        j=Journal(Path(d)/"lab.sqlite3")
        for row in (x,y,labrow("B",55,kind="Lab:other:Reference:5")): j.add(row)
        assert len(j.lab_sessions())==2 and len(j.lab_rows(kind))==2
        j.close()
    print("PASS: Lab test plans, channel coverage, session isolation and matching by exact readbacks; partial and missing-context rows excluded from comparisons.")
    print("PASS: real WebSocket mock, tuning verification, cancellation, restoration, metrics, dwell limits, restricted writes, sweep grids, persistent journal and matched antenna reports, run-isolated frequency points and graph axis scaling.")

def diagnose(url, filename):
    trace=[]
    report={"tests":[],"trace":trace}
    r=None
    try:
        r=Radio(url,trace)
        r.require_control()
        before=r.state()
        report["before"]=before
        for k in ("started","can_control","device_sample_rate","api_version"):
            try: report[k]=r.get(k)
            except Exception as e: report[k]=str(e)
        try:
            for p in (PRESETS[12],PRESETS[5],PRESETS[7]):
                item={"requested":p.__dict__}
                try: item["actual"]=r.tune(p)
                except Exception as e: item["error"]=str(e); item["actual"]=r.state()
                report["tests"].append(item)
                print(json.dumps(item),flush=True)
        finally:
            try: report["restored"]=r.apply(before)
            except Exception as e: report["restore_error"]=str(e)
    except Exception as e: report["error"]=str(e)
    finally:
        if r: r.close()
        with open(filename,"w",encoding="utf-8") as f: json.dump(report,f,indent=2)
        print("Diagnostic saved:",filename,flush=True)
    return 1 if "error" in report or "restore_error" in report or any("error" in t for t in report["tests"]) else 0

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url",default="ws://127.0.0.1:5454")
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--diagnose",metavar="JSON_FILE",help="Test three frequencies, log API trace and restore receiver.")
    args=parser.parse_args()
    try: import websockets
    except ImportError: raise SystemExit('Install dependency: py -m pip install "websockets>=15,<17"')
    if args.self_test: self_test()
    elif args.diagnose: raise SystemExit(diagnose(args.url,args.diagnose))
    else: run_gui(args.url)
