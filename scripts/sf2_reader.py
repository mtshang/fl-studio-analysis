"""Read local, caller-chosen SF2 preset headers. No sample decoding or path following."""
from pathlib import Path
from struct import Struct, unpack

PRESET = Struct("<20sHH14x")


def _chunks(f, start, end):
    while start < end:
        if start + 8 > end:
            raise ValueError("Truncated RIFF chunk")
        f.seek(start)
        kind, size = unpack("<4sI", f.read(8))
        data = start + 8
        start = data + size + size % 2
        if start > end:
            raise ValueError("RIFF chunk exceeds container")
        yield kind, data, size


def presets(path):
    """Candidate FL index order, confirmed with SGM-V2.01. Reject ambiguous banks."""
    path = Path(path)
    with path.open("rb") as f:
        header = f.read(12)
        if len(header) != 12 or header[:4] != b"RIFF" or header[8:] != b"sfbk":
            raise ValueError("Expected RIFF sfbk")
        end = 8 + int.from_bytes(header[4:8], "little")
        if end != path.stat().st_size:
            raise ValueError("Unexpected SF2 size")
        for kind, pos, size in _chunks(f, 12, end):
            if kind != b"LIST" or size < 4 or f.read(4) != b"pdta":
                continue
            for key, offset, length in _chunks(f, pos+4, pos+size):
                if key != b"phdr":
                    continue
                if not 38 <= length <= 38 * 65537 or length % PRESET.size:
                    raise ValueError("Unexpected phdr size")
                rows = list(PRESET.iter_unpack(f.read(length)))
                if rows[-1][0].split(b"\0")[0] != b"EOP":
                    raise ValueError("Missing EOP sentinel")
                entries = [(bank, program, raw.split(b"\0")[0].decode("utf8", "replace"))
                           for raw, program, bank in rows[:-1]]
                if len({row[:2] for row in entries}) != len(entries):
                    raise ValueError("Duplicate bank/program: verify player menu order")
                return sorted(entries)
    raise ValueError("Missing pdta/phdr")


def selection(channel):
    """Returns saved path and zero-based preset index, not a MIDI program number."""
    if channel.get("plugin", "").casefold() != "soundfont player" or "state" not in channel:
        raise ValueError("Expected a Soundfont Player channel")
    v = channel["state"].data
    if len(v) < 89 or v[:4] != b"\x06\0\0\0" or v[56] >= 128 or len(v) != 89 + v[56]:
        raise ValueError("Unverified Soundfont Player layout; inspect event 213")
    path = v[57:57+v[56]].decode("utf8")
    if not path.lower().endswith(".sf2"):
        raise ValueError("Unrecognized bank path")
    return path, int.from_bytes(v[-11:-7], "little")


def resolve(channel, path, table=None):
    saved, idx = selection(channel)
    if Path(path).name.casefold() != Path(saved).name.casefold():
        raise ValueError("SoundFont basename differs from saved path")
    rows = presets(path) if table is None else table
    if idx >= len(rows):
        raise ValueError(f"Preset index {idx} out of range")
    bank, program, name = rows[idx]
    return f"{Path(path).stem}-[{bank << 7:04X}:{program:02X}]", name
