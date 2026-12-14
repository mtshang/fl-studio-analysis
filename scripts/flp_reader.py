"""Read-only FL Studio helpers. Tested with FL 25.1.6.4997, Python >= 3.10."""
from dataclasses import dataclass, field
from pathlib import Path
from struct import Struct, unpack_from
from collections import Counter

HEADER = Struct("<4sIHHH4sI")
NOTE = Struct("<IHHIHH8B")
MIX = Struct("<4xBxHi")


@dataclass(frozen=True)
class Event:
    id: int
    data: bytes = field(repr=False)
    offset: int

    @property
    def value(self):
        if self.id >= 192:
            raise ValueError("Variable event: inspect .data")
        return int.from_bytes(self.data, "little")

    @property
    def text(self):
        return self.data.decode("ascii" if self.id == 199 else "utf-16le",
                                errors="replace").rstrip("\0")


def _load(path):
    buf = Path(path).read_bytes()
    if len(buf) < HEADER.size:
        raise ValueError("Incomplete FLP header")
    magic, size, fmt, channels, ppq, tag, length = HEADER.unpack_from(buf)
    if (magic, size, fmt, tag) != (b"FLhd", 6, 0, b"FLdt") or not ppq:
        raise ValueError("Expected a standard uncompressed FLP project")
    if length != len(buf) - HEADER.size:
        raise ValueError("FLdt length mismatch: check file version or save state")
    events, i = [], HEADER.size
    while i < len(buf):
        start = i
        eid = buf[i]
        i += 1
        if eid < 192:
            n = 1 << (eid // 64)
        else:
            n = 0
            for shift in range(0, 35, 7):
                if i >= len(buf):
                    raise ValueError(f"Truncated size at {start}")
                part = buf[i]
                i += 1
                n |= (part & 127) << shift
                if part < 128:
                    break
            else:
                raise ValueError(f"Invalid size at {start}")
        if n > len(buf) - i:
            raise ValueError(f"Truncated event {eid} at {start}")
        events.append(Event(eid, buf[i:i+n], start))
        i += n
    return ppq, channels, events


def read_events(path):
    return _load(path)[2]


@dataclass(frozen=True)
class Note:
    tick: int
    flags: int
    channel: int
    length: int
    key: int
    group: int
    fine: int
    unknown: int
    release: int
    color: int
    pan: int
    velocity: int
    mod_x: int
    mod_y: int

    @property
    def pitch(self):
        return "C C# D D# E F F# G G# A A# B".split()[self.key % 12] + str(self.key // 12)

    @property
    def step(self):
        return self.length == 0


def position(ticks, ppq):
    if ppq <= 0 or ppq % 4:
        raise ValueError("Need PPQ divisible by four for grid notation")
    g, t = divmod(ticks, ppq // 4)
    return f"{g}+{t}" if t else str(g)


def excerpt(notes, ppq):
    """Two discussion lines. Step length stays unspecified, never invent a MIDI gate."""
    ordered = sorted(notes, key=lambda n: (n.tick, n.length, n.key))
    def token(n):
        length = position(n.length, ppq)
        return length + n.pitch + "[" + position(n.tick, ppq) + "]" + ("*" if n.step else "")
    return "  ".join(map(token, ordered)), " ".join(str(n.velocity) for n in ordered)


def _state(name, data):
    if name == "Fruity Blood Overdrive" and len(data) in (32, 36):
        pre, color, amp, x, filt, gain, _, _ = unpack_from("<8I", data, len(data)-32)
        if x in (0, 1) and max(pre, color, amp, filt, gain) <= 10000:
            return dict(pre_band=pre/10000, color=color/10000, pre_amp=amp/10000,
                        x100=bool(x), post_filter=filt/10000, post_gain=(gain-10000)/10000)
    if name == "Fruity Fast Dist" and len(data) == 20:
        return dict(zip(("pre", "threshold", "kind", "mix", "post"), unpack_from("<5I", data)))
    return None


class Project:
    """IDs are original file IDs. Unrecognized events remain available in .events."""
    def __init__(self, path):
        self.ppq, self.channel_count, self.events = _load(path)
        self.version = next((e.text for e in self.events if e.id == 199), None)
        self.bpm = next((e.value / 1000 for e in self.events if e.id == 156), None)
        self.patterns, self.channels, self.inserts = {}, {}, {}
        self.playlist_sizes, self.warnings = [], []
        if self.version != "25.1.6.4997":
            self.warnings.append("Different FL version: verify record layouts and routing")
        self._index()
        if len(self.channels) != self.channel_count:
            self.warnings.append("Channel count differs from header")
        self._mix()

    def _index(self):
        pat = channel = marker = pending_name = fx = None
        insert = -1
        for e in self.events:
            k = e.id
            if k == 65:
                channel = marker = None
                pat = self.patterns.setdefault(e.value, dict(name="", notes=[], markers=[]))
            elif k == 64:
                pat = marker = None
                channel = self.channels.setdefault(e.value, {})
            elif k == 99:
                pat = marker = channel = None
            elif k == 233:
                self.playlist_sizes.append(len(e.data))
            elif k == 204:
                pending_name = e.text
            elif k == 236:
                channel = pat = marker = fx = None
                insert += 1
                flags = unpack_from("<I", e.data, 4)[0] if len(e.data) == 12 else None
                self.inserts[insert] = dict(name=pending_name, flags=flags, slots={})
                pending_name = None
            elif insert >= 0:
                if k == 201:
                    fx = dict(plugin=e.text)
                elif k == 212 and len(e.data) >= 8 and fx is not None:
                    fx["address"] = unpack_from("<II", e.data)
                elif k == 213 and fx is not None:
                    fx.update(state=e, params=_state(fx["plugin"], e.data))
                elif k == 98 and fx is not None:
                    if fx.get("address", (insert, e.value)) != (insert, e.value):
                        self.warnings.append(f"Verify insert {insert} slot {e.value} address")
                    self.inserts[insert]["slots"][e.value] = fx
                    fx = None
            elif pat is not None:
                if k == 193:
                    pat["name"] = e.text
                elif k == 224:
                    if len(e.data) % NOTE.size:
                        self.warnings.append(f"Unsupported notes at {e.offset}")
                        continue
                    pat["notes"].extend(Note(*a) for a in NOTE.iter_unpack(e.data))
                elif k == 148:
                    marker = dict(raw=e.value)
                    # High byte 0x0B occurs on FL 25 loop markers, not a meter change.
                    if e.value >> 24 in (0, 8):
                        marker.update(tick=e.value & 0xffffff, signature=bool(e.value & 0x8000000))
                    pat["markers"].append(marker)
                elif marker is not None:
                    if k in (33, 34):
                        marker["numerator" if k == 33 else "denominator"] = e.value
                    elif k == 205:
                        marker["name"] = e.text
            elif channel is not None:
                if k in (201, 203, 196):
                    channel[{201:"plugin", 203:"name", 196:"sample"}[k]] = e.text
                elif k == 213:
                    channel["state"] = e
                    if channel.get("plugin") == "FLEX" and e.data[:4] == b"\x01\0\0\0" and len(e.data) >= 2066:
                        for label, offset in (("pack_hint", 16), ("preset_hint", 1041)):
                            raw = e.data[offset:offset+1024].split(b"\0")[0]
                            if raw and raw.isascii() and raw.decode().isprintable():
                                channel[label] = raw.decode()
                elif k in (104, 22):
                    channel["insert"] = int.from_bytes(e.data, "little", signed=True)
                elif k == 0:
                    channel["enabled_raw"] = e.value
        if sum(len(e.data) for e in self.events if e.id == 224) != sum(
                len(p["notes"]) * NOTE.size for p in self.patterns.values()):
            self.warnings.append("Some note data unassigned: inspect event 224")

    def _mix(self):
        for e in self.events:
            if e.id != 225:
                continue
            if len(e.data) % MIX.size:
                self.warnings.append("Unsupported mixer parameter layout")
                continue
            for param, address, value in MIX.iter_unpack(e.data):
                if address >> 12 != 7:
                    continue
                ins = self.inserts.get((address >> 6) & 63)
                if ins is None:
                    continue
                slot = ins["slots"].get(address & 63)
                if param in (192, 193):
                    ins["volume_raw" if param == 192 else "pan_raw"] = value
                if slot is not None:
                    if param == 0:
                        slot["enabled_raw"] = value
                    elif param == 1:
                        slot["mix_raw"] = value
                        slot["mix_pct_est"] = round(value * 100 / 12800, 2)

    def notes(self, pattern, channel=None, start=0, end=None):
        """Onsets in pattern-local [start,end) ticks. Stable order for ties."""
        return sorted((n for n in self.patterns[pattern]["notes"]
                       if (channel is None or n.channel == channel) and n.tick >= start
                       and (end is None or n.tick < end)),
                      key=lambda n: (n.tick, n.length, n.key))

    def summary(self):
        return dict(version=self.version, bpm=self.bpm, ppq=self.ppq, channels=len(self.channels),
                    patterns={i: (p["name"], dict(Counter(n.channel for n in p["notes"])))
                              for i, p in self.patterns.items()},
                    playlist_bytes=self.playlist_sizes, warnings=self.warnings)
