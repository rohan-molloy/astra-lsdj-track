"""Minimal writer for Little Sound Dj 9.x songs (song format version 0x16).

Builds the 32 KiB LSDj "working song" memory image directly and packages it
as a 128 KiB battery save (.sav) and/or a single-song .lsdsng export.

Layout sources: liblsdj (MIT, Stijn Frishert), the lsdj-decompiled project
(LSDj 9.4.0 disassembly) and empirical checks against lsdj9_4_2.gb running in
an emulator (see render.py).
"""

from __future__ import annotations

from dataclasses import dataclass

SONG_SIZE = 0x8000
FORMAT_VERSION = 0x16

# --- Working-song memory map -------------------------------------------------
PHRASE_NOTES = 0x0000
BOOKMARKS = 0x0FF0
GROOVES = 0x1090
SEQUENCE = 0x1290
TABLE_ENVELOPES = 0x1690
WORD_NAMES = 0x1DD0
MEM_INIT_FLAG_1 = 0x1E78
INSTRUMENT_NAMES = 0x1E7A
TABLE_ALLOC = 0x2020
INSTRUMENT_ALLOC = 0x2040
CHAIN_PHRASES = 0x2080
CHAIN_TRANSPOSES = 0x2880
INSTRUMENTS = 0x3080
TABLE_TRANSPOSES = 0x3480
TABLE_CMD1 = 0x3680
TABLE_VAL1 = 0x3880
TABLE_CMD2 = 0x3A80
TABLE_VAL2 = 0x3C80
MEM_INIT_FLAG_2 = 0x3E80
PHRASE_ALLOC = 0x3E82
CHAIN_ALLOC = 0x3EA2
SYNTH_PARAMS = 0x3EB2
PROP_TEMPO = 0x3FB4
PROP_TRANSPOSE = 0x3FB5
PROP_KEY_DELAY = 0x3FBA
PROP_KEY_REPEAT = 0x3FBB
PROP_PRELISTEN = 0x3FC3
PROP_COLUMN_INSTRUMENTS = 0x3FC6
PHRASE_FX = 0x4000
PHRASE_FX_VAL = 0x4FF0
WAVE_FRAMES = 0x6000
PHRASE_INSTRUMENTS = 0x7000
MEM_INIT_FLAG_3 = 0x7FF0
FORMAT_VERSION_OFFSET = 0x7FFF

NUM_PHRASES = 0xFF
NUM_CHAINS = 0x80
NUM_INSTRUMENTS = 0x40
NUM_TABLES = 0x20
NUM_GROOVES = 0x20
NUM_SEQUENCE_ROWS = 0x100

EMPTY = 0xFF  # empty chain/phrase/instrument reference

# Command bytes index this string (LSDj 9.x, ROM "CommandMnemonics").
COMMANDS = {c: i for i, c in enumerate("-ABCDEFGHKLMOPRSTVWZ")}

# Default wave frame LSDj 9.x writes into every synth slot of a fresh song.
DEFAULT_WAVE_FRAME = bytes.fromhex("7132334445556677788999aaabbccdce")

# Instrument types (byte 0).
PULSE, WAVE, KIT, NOISE = 0, 1, 2, 3

# Pulse duty cycles (byte 7, bits 7-6).
DUTY_12, DUTY_25, DUTY_50, DUTY_75 = 0, 1, 2, 3

# Output routing (byte 7, bits 1-0).
OUT_L, OUT_R, OUT_LR = 1, 2, 3

CHANNELS = ("PU1", "PU2", "WAV", "NOI")

_NOTE_NAMES = {"C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4,
               "F": 5, "F#": 6, "GB": 6, "G": 7, "G#": 8, "AB": 8, "A": 9,
               "A#": 10, "BB": 10, "B": 11}

# LSDj 9.x shows note byte 1 as "C 2"; each byte above it is one semitone higher.
LOWEST_OCTAVE = 2


def note(name: str) -> int:
    """Convert a name such as "C#5" or "Bb4" to an LSDj note byte (C2 = 1)."""
    name = name.strip().upper()
    pitch, octave = name[:-1], int(name[-1])
    if pitch not in _NOTE_NAMES:
        raise ValueError(f"bad note name {name!r}")
    value = (octave - LOWEST_OCTAVE) * 12 + _NOTE_NAMES[pitch] + 1
    if not 1 <= value <= 0x77:
        raise ValueError(f"note {name!r} out of LSDj range")
    return value


@dataclass
class Step:
    """One phrase row: note (0 = none), instrument (None = none), command."""

    note: int = 0
    instrument: int | None = None
    command: str = "-"
    value: int = 0


def _bits_set(mem: bytearray, offset: int, index: int) -> None:
    mem[offset + index // 8] |= 1 << (index % 8)


def default_song() -> bytearray:
    """The working song LSDj 9.4.x writes when it formats a blank cartridge."""
    mem = bytearray(SONG_SIZE)
    mem[BOOKMARKS:BOOKMARKS + 16] = b"\xff" * 16
    for g in range(NUM_GROOVES):
        mem[GROOVES + g * 16:GROOVES + g * 16 + 2] = b"\x06\x06"
    mem[SEQUENCE:SEQUENCE + 0x400] = b"\xff" * 0x400
    for w in range(14):
        mem[WORD_NAMES + w * 3:WORD_NAMES + w * 3 + 3] = f"W-{w:X}".encode()
    mem[MEM_INIT_FLAG_1:MEM_INIT_FLAG_1 + 2] = b"rb"
    mem[CHAIN_PHRASES:CHAIN_PHRASES + 0x800] = b"\xff" * 0x800
    for s in range(16):
        base = SYNTH_PARAMS + s * 16
        mem[base + 5:base + 7] = b"\x10\xff"
        mem[base + 9:base + 11] = b"\x10\xff"
    mem[MEM_INIT_FLAG_2:MEM_INIT_FLAG_2 + 2] = b"rb"
    mem[PROP_TEMPO] = 128
    mem[PROP_KEY_DELAY] = 7
    mem[PROP_KEY_REPEAT] = 2
    mem[PROP_PRELISTEN] = 1
    mem[PROP_COLUMN_INSTRUMENTS:PROP_COLUMN_INSTRUMENTS + 4] = b"\xff" * 4
    mem[WAVE_FRAMES:WAVE_FRAMES + 0x1000] = DEFAULT_WAVE_FRAME * 256
    mem[PHRASE_INSTRUMENTS:PHRASE_INSTRUMENTS + 0xFF0] = b"\xff" * 0xFF0
    mem[MEM_INIT_FLAG_3:MEM_INIT_FLAG_3 + 2] = b"rb"
    mem[FORMAT_VERSION_OFFSET] = FORMAT_VERSION
    return mem


# --- Instrument records -------------------------------------------------------

def envelope(*segments: tuple[int, int]) -> tuple[int, int, int]:
    """Encode LSDj 9.x's three-segment amplitude envelope (bytes 1, 9, 10).

    Each segment is (level, speed) with level 0-F. The sound starts at the
    first level and moves towards the next one at the given speed (0 = hold
    forever). A non-zero speed on the third segment releases to silence.
    """
    if not 1 <= len(segments) <= 3:
        raise ValueError("envelope needs 1-3 segments")
    raw = [((lvl & 0xF) << 4) | (spd & 0xF) for lvl, spd in segments]
    raw += [0] * (3 - len(raw))
    return raw[0], raw[1], raw[2]


def _table_byte(table: int | None) -> int:
    return 0 if table is None else 0x20 | (table & 0x1F)


def _length_byte(length: int | None) -> int:
    return 0 if length is None else 0x40 | ((0x3F - length) & 0x3F)


def pulse_instrument(env: tuple[int, int, int], duty: int = DUTY_50,
                     output: int = OUT_LR, length: int | None = None,
                     table: int | None = None, table_step: bool = False,
                     finetune: int = 0, pu2_transpose: int = 0,
                     command_rate: int = 0) -> bytes:
    rec = bytearray.fromhex("0088" "00" "00" "7f" "01" "00" "03" "00" "00" "00" "00" "00000000")
    rec[1], rec[9], rec[10] = env
    rec[2] = pu2_transpose & 0xFF
    rec[3] = _length_byte(length)
    rec[5] = 0x01 | (0x08 if table_step else 0)
    rec[6] = _table_byte(table)
    rec[7] = ((duty & 3) << 6) | (output & 3)
    rec[8] = command_rate & 0x0F
    rec[11] = finetune & 0xFF
    return bytes(rec)


def noise_instrument(env: tuple[int, int, int], output: int = OUT_LR,
                     length: int | None = None, table: int | None = None,
                     table_step: bool = False, safe: bool = False,
                     command_rate: int = 0) -> bytes:
    rec = bytearray.fromhex("0388" "00" "00" "31" "01" "00" "03" "00" "00" "00" "00" "00000000")
    rec[1], rec[9], rec[10] = env
    rec[2] = 1 if safe else 0
    rec[3] = _length_byte(length)
    rec[5] = 0x01 | (0x08 if table_step else 0)
    rec[6] = _table_byte(table)
    rec[7] = output & 3
    rec[8] = command_rate & 0x0F
    return bytes(rec)


WAVE_VOLUME = {0: 0x00, 1: 0x60, 2: 0x40, 3: 0x20}  # display value -> NR32 bits


def wave_instrument(volume: int = 3, synth: int = 0, frame: int = 0,
                    output: int = OUT_LR, table: int | None = None,
                    table_step: bool = False, finetune: int = 0) -> bytes:
    """A MANUAL-mode wave instrument that plays one stored wave frame."""
    rec = bytearray.fromhex("01a8" "00" "00" "ff" "01" "00" "03" "00" "00" "d0" "00" "00" "00" "0000")
    rec[1] = 0x88 | WAVE_VOLUME[volume]
    rec[3] = ((synth & 0xF) << 4) | (frame & 0xF)
    rec[5] = 0x01 | (0x08 if table_step else 0)
    rec[6] = _table_byte(table)
    rec[7] = output & 3
    rec[12] = finetune & 0xFF
    return bytes(rec)


# --- Song builder ---------------------------------------------------------------

class Song:
    def __init__(self) -> None:
        self.mem = default_song()

    # Song settings
    @property
    def tempo(self) -> int:
        t = self.mem[PROP_TEMPO]
        return t + 256 if t < 40 else t

    @tempo.setter
    def tempo(self, bpm: int) -> None:
        if not 40 <= bpm <= 295:
            raise ValueError("LSDj tempo must be 40-295 BPM")
        self.mem[PROP_TEMPO] = bpm & 0xFF

    # Phrases
    def set_phrase(self, index: int, steps: list[Step]) -> None:
        if not 0 <= index < NUM_PHRASES:
            raise ValueError(f"phrase {index:#x} out of range")
        if len(steps) != 16:
            raise ValueError(f"phrase {index:#x} must have 16 steps, got {len(steps)}")
        base = index * 16
        for i, st in enumerate(steps):
            if not 0 <= st.note <= 0x77:
                raise ValueError(f"phrase {index:#x} step {i}: bad note {st.note}")
            self.mem[PHRASE_NOTES + base + i] = st.note
            self.mem[PHRASE_INSTRUMENTS + base + i] = EMPTY if st.instrument is None else st.instrument
            self.mem[PHRASE_FX + base + i] = COMMANDS[st.command]
            self.mem[PHRASE_FX_VAL + base + i] = st.value & 0xFF
        _bits_set(self.mem, PHRASE_ALLOC, index)

    # Chains
    def set_chain(self, index: int, entries: list[tuple[int, int]]) -> None:
        if not 0 <= index < NUM_CHAINS:
            raise ValueError(f"chain {index:#x} out of range")
        if not 1 <= len(entries) <= 16:
            raise ValueError("a chain holds 1-16 phrases")
        for i, (phrase, transpose) in enumerate(entries):
            self.mem[CHAIN_PHRASES + index * 16 + i] = phrase
            self.mem[CHAIN_TRANSPOSES + index * 16 + i] = transpose & 0xFF
        _bits_set(self.mem, CHAIN_ALLOC, index)

    # Arrangement
    def set_row(self, row: int, chains: tuple[int | None, int | None, int | None, int | None]) -> None:
        for ch, chain in enumerate(chains):
            self.mem[SEQUENCE + row * 4 + ch] = EMPTY if chain is None else chain

    # Instruments
    def set_instrument(self, index: int, name: str, record: bytes) -> None:
        if len(record) != 16:
            raise ValueError("instrument records are 16 bytes")
        name = name.upper()
        if len(name) > 5 or any(not (c.isalnum() or c in " x") for c in name):
            raise ValueError(f"bad instrument name {name!r}")
        self.mem[INSTRUMENTS + index * 16:INSTRUMENTS + index * 16 + 16] = record
        self.mem[INSTRUMENT_NAMES + index * 5:INSTRUMENT_NAMES + index * 5 + 5] = name.encode().ljust(5, b"\0")
        self.mem[INSTRUMENT_ALLOC + index] = 1

    # Tables: rows of (volume, transpose, cmd1, val1, cmd2, val2)
    def set_table(self, index: int, rows: list[tuple[int, int, str, int, str, int]]) -> None:
        if len(rows) > 16:
            raise ValueError("tables have 16 rows")
        for i, (vol, tsp, c1, v1, c2, v2) in enumerate(rows):
            self.mem[TABLE_ENVELOPES + index * 16 + i] = vol
            self.mem[TABLE_TRANSPOSES + index * 16 + i] = tsp & 0xFF
            self.mem[TABLE_CMD1 + index * 16 + i] = COMMANDS[c1]
            self.mem[TABLE_VAL1 + index * 16 + i] = v1 & 0xFF
            self.mem[TABLE_CMD2 + index * 16 + i] = COMMANDS[c2]
            self.mem[TABLE_VAL2 + index * 16 + i] = v2 & 0xFF
        self.mem[TABLE_ALLOC + index] = 1

    def set_groove(self, index: int, ticks: list[int]) -> None:
        if not 1 <= len(ticks) <= 16:
            raise ValueError("grooves have 1-16 steps")
        row = bytes(ticks) + bytes(16 - len(ticks))
        self.mem[GROOVES + index * 16:GROOVES + index * 16 + 16] = row

    def set_wave(self, synth: int, frame: int, samples: list[int]) -> None:
        """Store a 32-sample, 4-bit wave frame (synth 0-F, frame 0-F)."""
        if len(samples) != 32 or any(not 0 <= s <= 15 for s in samples):
            raise ValueError("a wave frame is 32 samples of 0-15")
        packed = bytes((samples[i] << 4) | samples[i + 1] for i in range(0, 32, 2))
        base = WAVE_FRAMES + synth * 0x100 + frame * 0x10
        self.mem[base:base + 16] = packed

    def to_bytes(self) -> bytes:
        return bytes(self.mem)


# --- Compression / containers -----------------------------------------------------

BLOCK_SIZE = 0x200
BLOCK_COUNT = 191
HEADER_OFFSET = 0x8000
FIRST_BLOCK_OFFSET = 0x8200
SAV_SIZE = 0x20000
PROJECT_NAME_LENGTH = 8


def _events(song: bytes):
    """Yield compressed events (RLE + literal escapes only).

    LSDj's E0 F0/F1 "default wave/instrument" shortcuts are deliberately not
    used: their defaults changed between LSDj versions.
    """
    i, end = 0, len(song)
    while i < end:
        c = song[i]
        if c == 0xC0:
            yield b"\xc0\xc0"
            i += 1
        elif c == 0xE0:
            yield b"\xe0\xe0"
            i += 1
        elif i + 3 < end and song[i + 1] == c and song[i + 2] == c and song[i + 3] == c:
            n = 0
            while i < end and song[i] == c and n < 0xFF:
                n += 1
                i += 1
            yield bytes((0xC0, c, n))
        else:
            yield bytes((c,))
            i += 1


def compress(song: bytes, first_block: int) -> list[bytes]:
    """Compress a working song into 512-byte blocks numbered from first_block."""
    if len(song) != SONG_SIZE:
        raise ValueError("song must be 32 KiB")
    blocks: list[bytes] = []
    cur = bytearray()
    block_no = first_block
    for ev in _events(song):
        if len(cur) + len(ev) + 2 >= BLOCK_SIZE:
            cur += bytes((0xE0, block_no + 1))
            blocks.append(bytes(cur.ljust(BLOCK_SIZE, b"\0")))
            cur = bytearray()
            block_no += 1
        cur += ev
    cur += b"\xe0\xff"
    blocks.append(bytes(cur.ljust(BLOCK_SIZE, b"\0")))
    return blocks


def decompress(blocks: dict[int, bytes], first_block: int) -> bytes:
    """Inverse of compress(); blocks maps block number -> 512 bytes."""
    out = bytearray()
    block_no = first_block
    data, pos = blocks[block_no], 0
    while True:
        b = data[pos]
        pos += 1
        if b == 0xC0:
            v = data[pos]
            pos += 1
            if v == 0xC0:
                out.append(0xC0)
            else:
                out += bytes((v,)) * data[pos]
                pos += 1
        elif b == 0xE0:
            v = data[pos]
            pos += 1
            if v == 0xE0:
                out.append(0xE0)
            elif v == 0xFF:
                break
            elif v in (0xF0, 0xF1):
                raise ValueError("default wave/instrument runs are not supported")
            else:
                block_no = v
                data, pos = blocks[block_no], 0
        else:
            out.append(b)
    if len(out) != SONG_SIZE:
        raise ValueError(f"decompressed {len(out):#x} bytes, expected {SONG_SIZE:#x}")
    return bytes(out)


def _project_name(name: str) -> bytes:
    name = name.upper()
    if len(name) > PROJECT_NAME_LENGTH or any(not (c.isalnum() or c in " x") for c in name):
        raise ValueError(f"bad project name {name!r}")
    return name.encode().ljust(PROJECT_NAME_LENGTH, b"\0")


def make_lsdsng(name: str, song: bytes, version: int = 0) -> bytes:
    return _project_name(name) + bytes((version,)) + b"".join(compress(song, 1))


def make_sav(name: str, song: bytes, version: int = 0) -> bytes:
    """A 128 KiB save holding `song` both as working memory and in file slot 0."""
    sav = bytearray(SAV_SIZE)
    sav[:SONG_SIZE] = song
    blocks = compress(song, 1)
    if len(blocks) > BLOCK_COUNT:
        raise ValueError("song does not fit in SRAM")
    sav[HEADER_OFFSET:HEADER_OFFSET + PROJECT_NAME_LENGTH] = _project_name(name)
    sav[HEADER_OFFSET + 0x100] = version
    sav[HEADER_OFFSET + 0x13E:HEADER_OFFSET + 0x140] = b"jk"
    sav[HEADER_OFFSET + 0x140] = 0  # active project = slot 0
    table = HEADER_OFFSET + 0x141
    sav[table:table + BLOCK_COUNT] = b"\xff" * BLOCK_COUNT
    for i, blk in enumerate(blocks):
        sav[table + i] = 0
        sav[FIRST_BLOCK_OFFSET + i * BLOCK_SIZE:FIRST_BLOCK_OFFSET + (i + 1) * BLOCK_SIZE] = blk
    return bytes(sav)


def read_sav_project(sav: bytes, slot: int) -> bytes:
    """Decompress project `slot` from a .sav (used for self-checks)."""
    table = sav[HEADER_OFFSET + 0x141:HEADER_OFFSET + 0x141 + BLOCK_COUNT]
    owned = [i for i, p in enumerate(table) if p == slot]
    blocks = {i + 1: sav[FIRST_BLOCK_OFFSET + i * BLOCK_SIZE:FIRST_BLOCK_OFFSET + (i + 1) * BLOCK_SIZE] for i in owned}
    return decompress(blocks, owned[0] + 1)
