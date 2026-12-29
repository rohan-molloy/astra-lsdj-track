"""Build REDLINE for LSDj 9.4.2. Run from the repository root."""

from math import pi, sin
from pathlib import Path

from lsdj import (Song, Step, envelope, make_lsdsng, make_sav, noise_instrument,
                  note, pulse_instrument, wave_instrument)

song = Song()
song.tempo = 180

for i, (name, duty, attack, sustain, release) in enumerate([
    ("FLARE", 1, 12, 8, 6), ("EDGE", 2, 11, 7, 5), ("GLASS", 0, 10, 5, 3),
    ("ECHO", 1, 5, 3, 2), ("SPARK", 0, 7, 4, 2), ("BELL", 2, 6, 4, 4),
]):
    song.set_instrument(i, name, pulse_instrument(
        envelope((attack, 2), (sustain, release)), duty=duty))

# The wave oscillator sounds an octave below the pulses. Let the kick fall
# through two octaves before handing the channel back to the bass line.
for frame, harmonics in enumerate([(1, .36, .24, .16), (1, .12), (1, .23, .1)]):
    wave = [sum(a * sin(2*pi*x*n/32) for n, a in enumerate(harmonics, 1))
            for x in range(32)]
    song.set_wave(0, frame, [round(7.5 + 7.5*y/max(wave)) for y in wave])
song.set_table(0, [(0, t, "-", 0, "-", 0) for t in (26, 14, 7, 3, 1)])
song.set_instrument(6, "DRIVE", wave_instrument())
song.set_instrument(7, "KICK", wave_instrument(frame=1, table=0))
song.set_instrument(8, "ROUND", wave_instrument(frame=2))
for i, (name, level, speed) in enumerate([
    ("SNAP", 15, 1), ("TICK", 5, 1), ("OPEN", 7, 2),
    ("CRASH", 10, 4), ("GHOST", 7, 1), ("THUD", 11, 1),
], 9):
    song.set_instrument(i, name, noise_instrument(envelope((level, speed))))

phrases = {}
chains = {}


def phrase(steps, transpose=0):
    key = tuple((s.note, s.instrument, s.command, s.value) for s in steps)
    if key not in phrases:
        phrases[key] = len(phrases)
        song.set_phrase(phrases[key], steps)
    return phrases[key], transpose


def chain(bars):
    key = tuple(bars)
    if key not in chains:
        chains[key] = len(chains)
        song.set_chain(chains[key], bars)
    return chains[key]


# D minor, with raised leading tones on A7. Lowercase = upper octave;
# A tilde echoes the last pitch; A is a delayed D5 across the bar line.
scale = dict(zip("1234567abcdefgxz", map(note,
    "D4 E4 F4 G4 A4 Bb4 C5 D5 E5 F5 G5 A5 Bb5 C6 C#5 C#6".split())))
melodies = {
    "signal": "a... ..~. 5..7 ..~. | .... 3... 2.1. .... | 7... ..~. 5..3 ..~. | 2... .... 4.3. 2...",
    "run": "1.1. .5.. 3..2 1.3. | .4.3 ..1. .... 3.4. | 5... 3.5. .7.. 5..3 | 4..2 ..4. 7... 4.2.",
    "turn": "1..3 .5.. a..7 5.3. | 4.3. 1..3 ..4. 6... | 5..7 .a.. c.b. a.5. | 4... 2..4 .5.7 .2..",
    "lift": "3... .4.5 ..6. 5.3. | 4... .5.7 ..b. a.7. | a..5 ..a. c..b ..a. | 5... 4.2. x..b .x..",
    "climb": "a..6 .a.. c.a. 6.5. | 7..4 .7.. b.7. 4.5. | 6.5. 6.a. b.a. b.c. | b.b. .x.x .5.. 5xab",
    "hook": "c..a .a.. e..d c.a. | ..A. 6..a .c.. d.c. | b..7 .7.. d..c b.7. | a... .5.7 a..b ..a.",
    "answer": "c..a .a.. e..d c.a. | f... e.d. c..a ..6. | 7..b .d.. g.f. e.d. | c... b..7 .a.. 5.7.",
    "resolve": "c..a .a.. e..d c.a. | f..e ..d. c..a .6.. | b..d .b.. 7.4. 7.b. | a... .... ..A. 5xab",
    "race": "5a5b 5c5a 5e.. c.ba | 6a6b 6c6a 6d.. c.a6 | 474a 4b47 4d.. b.a7 | 3537 3a35 3c.. b.a5",
    "race2": "5a5b 5c5a 5e.. c.ba | 6a6b 6c6a 6f.. e.dc | d.b7 d.b7 e.cb e.cb | x.5x b.5b x.bx 54.2",
    "air": "5... .... ..~. 3... | 6... .... ..~. .5.. | 4... ..~. 2... ..~. | 3... .... .... 2.1.",
    "drift": "3... ..5. 7... .a.. | 6... .5.. 3... .1.. | 2... ..4. 7... ..b. | a... .... ..A. ....",
    "reply": "a... .7.5 ..3. 5... | 6.5. 3..1 .3.. 4... | 5.7. .a.. 7.5. 3... | 2..4 .7.. b..a .7..",
    "bridge": "6..a ..6. 5.3. .1.. | 4..7 ..4. 2.4. .7.. | 5..a .5.. 3..5 .a.. | x... b.x. 5... ....",
    "peak": "e..c .a.. e..f e.c. | d..c .a.. f..e d.c. | g..d .b.. g..f e.d. | e... c..b .a.. 5.7.",
    "home": "c..a .a.. e..d c.a. | f... e.d. c..a ..6. | b..d .b.. 7.4. 7.b. | a... .... .... ....",
    "end": "a... .5.3 1... .... | ..A. .... 5... .... | 1..3 .5.. a... .5.. | a... .... .... ....",
}


def lead(bar, voice):
    steps = []
    notes = bar.replace(" ", "")
    for i, symbol in enumerate(notes):
        if symbol == ".":
            steps.append(Step())
        elif symbol == "~":
            steps.append(Step(pitch, 3))
        else:
            pitch = scale[symbol.lower()]
            step = Step(pitch, 3 if symbol.isupper() else voice)
            if notes[i+1:i+5] == "...." and voice < 2:
                step.command, step.value = "V", 0x42
            steps.append(step)
    return phrase(steps)


# Each voicing is relative to the bass root, with a colour tone on top.
chords = {
    "d": ("D3", 3, 10), "B": ("Bb3", 4, 14), "F": ("F3", 4, 14),
    "C": ("C3", 4, 14), "g": ("G3", 3, 10), "A": ("A3", 4, 10),
}
figures = {
    "mist": "0... 2..1 ..3. 2...", "skip": "..1. .2.0 ..1. .3.2",
    "roll": "0121 3202 1202 3212", "rise": "0.12 .123 0123 2123",
    "chop": "..2. ..1. ..3. ..1.", "fall": "3.21 .02. 1.20 .12.",
    "last": "1... .... .... ....",
}


def harmony(chord, figure):
    root, third, colour = chords[chord]
    pitches = [note("C4") + n for n in (0, third, 7, colour)]
    shift = note(root) - note("C3")
    if shift >= 7:
        shift -= 12
    voice = 5 if figure in ("mist", "last", "chop") else 4
    return phrase([Step() if n == "." else Step(pitches[int(n)], voice)
                   for n in figures[figure].replace(" ", "")], shift)


def bass(chord, pattern):
    root = note(chords[chord][0])
    if pattern in ("sub", "last"):
        return phrase([Step(note("C3"), 8)] + [Step()]*11 +
                      [Step(command="K")] + [Step()]*3, root - note("C3"))
    line = {
        "drive": "kro! kr.r kro! kr.f", "break": "kro! r.ok .ro! r.or",
        "push": "kro! kr.r kro! k.kk", "half": "kr.. ..ok r... ..f.",
        "stop": "kro! kr.r k.!. ....",
        "build": "kr.o kr.o k.k. kkkk", "rest": "!... .... .... ....",
    }[pattern]
    sounds = {"k": Step(note("C3"), 7), "r": Step(root, 6), "o": Step(root+12, 6),
              "f": Step(root+7, 6), "!": Step(command="K"),
              ".": Step()}
    return phrase([sounds[c] for c in line.replace(" ", "")])


def drums(pattern):
    hits = {"s": (38, 9), "t": (52, 10), "h": (49, 11), "c": (47, 12),
            "g": (40, 13), "k": (25, 14)}
    return phrase([Step(*hits[c]) if c != "." else Step()
                   for c in pattern.replace(" ", "")])


beats = {
    "drive": ("k.ht s.th k.ht s.th", "k.ht s.th kght s.th"),
    "break": ("k.th s.tk .htk s.th", "k.ht s.gk th.k s.gt"),
    "half": ("k..t ..hk s..t ..h.", "k..t ..hk s..g ..ht"),
    "sub": (".... ..t. .... ..t.", ".... ..t. .... .tt."),
    "rest": (".... .... .... ....",)*2,
    "last": ("c... .... .... ....",)*2,
}
fills = {"roll": "k.ht s.th k.ss ggss", "stop": "k.ht s.th s... ....",
         "build": "s.ts s.ts ssss ssss", "flip": "k.th sgtk .gtk sgsh"}

# Four bars per SONG row. The kick and snare fills share the same turnarounds.
score = """
dBFC signal 2 mist rest -
dBFC signal 2 fall half flip
BCgA climb 1 rise drive stop
dBFC run 1 skip break -
dBFC turn 1 fall break flip
dBFC run 0 chop drive -
dBFC reply 0 roll break roll
BCdA lift 0 rise half flip
BCgA climb 0 rise drive build
dBCd hook 0 roll drive -
dBCd answer 0 fall drive flip
dBCd hook 0 rise break -
dBCd resolve 0 roll drive roll
dBCF race 2 chop drive -
dBCA race2 2 skip break flip
dBCF race 1 chop drive -
dBCA race2 1 rise drive stop
FBCd air 2 mist rest -
FBCd drift 2 mist sub -
dBFC signal 2 fall half roll
dBFC reply 1 skip break -
dBFC turn 1 roll break flip
dBFC run 0 fall drive -
dBFC reply 0 rise drive stop
BCdA lift 1 mist half flip
BCgA climb 0 rise drive build
dBCd hook 0 roll drive -
dBCd answer 0 fall drive flip
dBCd peak 1 chop break -
dBCd resolve 0 roll drive roll
BCdA bridge 1 skip half -
BCdA bridge 2 fall break flip
BCdA lift 1 roll drive -
BCdA bridge 0 chop drive stop
BCdA lift 2 mist sub roll
BCgA climb 1 rise drive build
dBCd hook 0 roll drive -
dBCd answer 0 rise drive flip
dBCd peak 1 fall break -
dBCd resolve 0 roll drive roll
dBCd peak 0 rise drive -
dBCd home 0 roll drive stop
dBCF race 2 chop break flip
dBFC signal 1 fall drive roll
dddd end 0 mist half -
"""
for row, line in enumerate(score.strip().splitlines()):
    progression, tune, voice, figure, rhythm, fill = line.split()
    parts = [[], [], [], []]
    for i, (chord, bar) in enumerate(zip(progression, melodies[tune].split("|"), strict=True)):
        beat = beats[rhythm][i % 2]
        pattern = rhythm
        if i == 0 and rhythm not in ("rest", "sub") and row % 2 == 0:
            beat = "c" + beat[1:]
        if i == 3 and fill != "-":
            beat = fills[fill]
            pattern = {"build": "build", "roll": "push", "stop": "stop"}.get(fill, rhythm)
        if tune == "end" and i == 3:
            figure = pattern = "last"
            beat = beats["last"][0]
        parts[0].append(lead(bar, int(voice)))
        parts[1].append(harmony(chord, figure))
        parts[2].append(bass(chord, pattern))
        parts[3].append(drums(beat))
    song.set_row(row, tuple(chain(part) for part in parts))

print(f"{row+1} rows, {len(chains)} chains, {len(phrases)} phrases")
Path("REDLINE.sav").write_bytes(make_sav("REDLINE", song.to_bytes()))
Path("REDLINE.lsdsng").write_bytes(make_lsdsng("REDLINE", song.to_bytes()))
