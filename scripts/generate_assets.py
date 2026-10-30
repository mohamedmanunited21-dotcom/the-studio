"""Produce original algorithmic textures: no samples from third-party recordings.

Usage: python scripts/generate_assets.py
The audio is deliberately simple and is not marketed as professional music.
"""
from pathlib import Path
import math
import random
import struct
import wave

RATE = 24000
DURATION = 9
OUT = Path(__file__).resolve().parent.parent / "backend" / "assets"
OUT.mkdir(parents=True, exist_ok=True)


def save(name, samples):
    destination = OUT / name
    with wave.open(str(destination), "wb") as wav:
        wav.setnchannels(1)
        wav.setframerate(RATE)
        wav.setsampwidth(2)
        # fades avoid discontinuity when looping
        data = []
        for i, sample in enumerate(samples):
            fade = min(1, i/(RATE*.25), (len(samples)-i-1)/(RATE*.25))
            scaled = int(max(-.99, min(.99, sample * max(0, fade))) * 32000)
            data.append(struct.pack("<h", scaled))
        wav.writeframes(b"".join(data))
    print(name, destination.stat().st_size)


def music(kind):
    # Warm low-register cinematic pad chords that sit cleanly below the human vocal range
    presets = {
        "ambient": ([[110.00, 164.81, 220.00, 261.63], [98.00, 146.83, 196.00, 246.94], [87.31, 130.81, 174.61, 220.00]], 0.28, 0.35),
        "hope": ([[130.81, 164.81, 196.00, 261.63], [146.83, 185.00, 220.00, 293.66], [164.81, 196.00, 246.94, 329.63]], 0.28, 0.35),
        "documentary": ([[73.42, 110.00, 146.83, 220.00], [65.41, 98.00, 130.81, 196.00], [82.41, 123.47, 164.81, 246.94]], 0.26, 0.25),
        "story": ([[146.83, 174.61, 220.00, 261.63], [130.81, 164.81, 196.00, 246.94], [110.00, 146.83, 174.61, 220.00]], 0.26, 0.40),
        "news": ([[110.00, 164.81, 220.00], [110.00, 146.83, 220.00], [110.00, 164.81, 246.94]], 0.24, 0.80),
        "mystery": ([[69.30, 103.83, 138.59, 207.65], [65.41, 98.00, 130.81, 207.65], [61.74, 92.50, 138.59, 185.00]], 0.25, 0.20),
        "emotional": ([[110.00, 130.81, 164.81, 220.00], [87.31, 110.00, 130.81, 174.61], [98.00, 123.47, 146.83, 196.00]], 0.27, 0.30),
        "epic": ([[65.41, 98.00, 130.81, 196.00], [73.42, 110.00, 146.83, 220.00], [82.41, 123.47, 164.81, 246.94]], 0.30, 0.65),
        "spiritual": ([[108.00, 162.00, 216.00], [96.00, 144.00, 192.00], [108.00, 144.00, 216.00]], 0.25, 0.18),
        "corporate": ([[130.81, 196.00, 246.94, 293.66], [110.00, 164.81, 220.00, 261.63], [146.83, 220.00, 261.63, 329.63]], 0.26, 0.60),
    }
    chords, gain, pulse = presets[kind]
    result = []
    for i in range(RATE * DURATION):
        t = i / RATE
        chord = chords[int(t / 3) % len(chords)]
        envelope = 0.65 + 0.35 * math.sin(2 * math.pi * (t % 3) / 3 - math.pi / 2)
        if kind in ("news", "epic", "corporate"):
            beat = 0.75 + 0.25 * (math.sin(2 * math.pi * (2.0 if kind == "news" else 1.5) * t) ** 2)
            envelope *= beat
        signal = sum(
            0.75 * math.sin(2 * math.pi * note * t + 0.08 * math.sin(pulse * t))
            + 0.20 * math.sin(2 * math.pi * (note * 0.5) * t)
            + 0.05 * math.sin(2 * math.pi * (note * 2.0) * t)
            for note in chord
        ) / len(chord)
        result.append(signal * gain * envelope)
    return result


def wind(intense=False):
    r = random.Random(2026 if not intense else 2099)
    slow = 0
    result = []
    for i in range(RATE*DURATION):
        t = i / RATE
        slow = slow*(.992 if intense else .995) + r.uniform(-1,1)*(.008 if intense else .005)
        mod = (.42 + .28*math.sin(1.4*t) + .12*math.sin(3.1*t)) if intense else (.32 + .22*math.sin(.8*t))
        result.append(slow * mod)
    return result


def rain(heavy=False):
    r = random.Random(19 if not heavy else 91)
    result = []
    prev = 0
    lp = 0
    for i in range(RATE*DURATION):
        x = r.uniform(-1,1)
        diff = x - prev * 0.45
        lp = lp * (0.5 if heavy else 0.6) + diff * (0.5 if heavy else 0.4)
        base = 0.16 if heavy else 0.09
        result.append(lp * (base + .03 * math.sin(i / RATE * 2.2)))
        prev = x
    return result


def thunder():
    r = random.Random(404)
    result = []
    low = 0
    for i in range(RATE * DURATION):
        t = i / RATE
        noise = r.uniform(-1, 1)
        low = low * 0.992 + noise * 0.008
        strike1 = math.exp(-max(0, t - 1.2) * 1.8) if t >= 1.2 else 0
        strike2 = 0.8 * math.exp(-max(0, t - 5.0) * 1.4) if t >= 5.0 else 0
        rumble = (low * 2.8 + 0.15 * math.sin(2 * math.pi * 48 * t)) * (strike1 + strike2)
        result.append(rumble + low * 0.15)
    return result


def ocean_waves():
    r = random.Random(303)
    result = []
    lp = 0
    for i in range(RATE * DURATION):
        t = i / RATE
        lp = lp * 0.985 + r.uniform(-1, 1) * 0.015
        wave_env = 0.12 + 0.28 * (0.5 + 0.5 * math.sin(2 * math.pi * t / 4.5 - math.pi / 2)) ** 2
        result.append(lp * wave_env * 1.8)
    return result


def river_stream():
    r = random.Random(505)
    result = []
    bp = 0
    for i in range(RATE * DURATION):
        t = i / RATE
        bp = bp * 0.88 + r.uniform(-1, 1) * 0.12
        bubble = 0.04 * math.sin(2 * math.pi * (420 + 180 * math.sin(7.3 * t)) * t) * (0.5 + 0.5 * math.sin(11 * t))
        result.append(bp * 0.22 + bubble)
    return result


def birds():
    r = random.Random(77)
    chirps = [
        (0.9, 0.14, 2400, 650), (1.12, 0.16, 2650, -450),
        (2.5, 0.15, 2300, 700), (2.72, 0.18, 2800, 500),
        (4.4, 0.14, 2500, -500), (4.62, 0.16, 2750, 600),
        (6.3, 0.15, 2350, 650), (7.6, 0.17, 2600, -400),
    ]
    result = []
    for i in range(RATE*DURATION):
        t = i/RATE
        s = .003*r.uniform(-1,1)
        for start, dur, freq, sweep in chirps:
            u = t-start
            if 0 <= u < dur:
                envelope = math.sin(math.pi*u/dur)**2
                phase = 2 * math.pi * (freq * u + 0.5 * sweep * u * u / dur)
                s += .14 * envelope * (math.sin(phase) + 0.25 * math.sin(2 * phase))
        result.append(s)
    return result


def night_crickets():
    r = random.Random(88)
    result = []
    for i in range(RATE * DURATION):
        t = i / RATE
        pulse = max(0, math.sin(2 * math.pi * 3.2 * t)) * (0.5 + 0.5 * math.sin(2 * math.pi * 28 * t))
        carrier = math.sin(2 * math.pi * 3850 * t)
        result.append(0.06 * pulse * carrier + 0.004 * r.uniform(-1, 1))
    return result


def campfire():
    r = random.Random(606)
    result = []
    warm = 0
    crackle_env = 0
    for i in range(RATE * DURATION):
        x = r.uniform(-1, 1)
        warm = warm * 0.99 + x * 0.01
        if r.random() < 0.0018:
            crackle_env = r.uniform(0.25, 0.55)
        crackle_env *= 0.96
        result.append(warm * 0.25 + crackle_env * x * 0.45)
    return result


def cafe_ambience():
    r = random.Random(707)
    result = []
    murmur1 = 0
    murmur2 = 0
    for i in range(RATE * DURATION):
        t = i / RATE
        x = r.uniform(-1, 1)
        murmur1 = murmur1 * 0.975 + x * 0.025
        murmur2 = murmur2 * 0.94 + murmur1 * 0.06
        mod = 0.6 + 0.4 * math.sin(2.1 * t) * math.cos(3.7 * t)
        clink = 0.08 * math.exp(-((t - 3.2) * 35)) * math.sin(2 * math.pi * 2950 * t) if 3.2 <= t <= 3.45 else 0
        result.append(murmur2 * 0.35 * mod + clink)
    return result


def city_traffic():
    r = random.Random(808)
    result = []
    low = 0
    for i in range(RATE * DURATION):
        t = i / RATE
        low = low * 0.993 + r.uniform(-1, 1) * 0.007
        passby = 0.35 + 0.25 * math.sin(2 * math.pi * t / 4.5)
        hum = 0.03 * math.sin(2 * math.pi * (85 + 15 * math.sin(0.7 * t)) * t)
        result.append(low * passby + hum)
    return result


def office_typing():
    r = random.Random(909)
    clicks = sorted([r.uniform(0.3, DURATION - 0.3) for _ in range(42)])
    result = [0.003 * r.uniform(-1, 1) for _ in range(RATE * DURATION)]
    for c in clicks:
        start = int(c * RATE)
        tone = r.uniform(1100, 1750)
        for j in range(int(0.018 * RATE)):
            if start + j < len(result):
                u = j / RATE
                result[start + j] += 0.22 * math.exp(-u * 220) * (math.sin(2 * math.pi * tone * u) + 0.5 * r.uniform(-1, 1))
    return result


def footsteps():
    r = random.Random(111)
    steps = [0.6 + k * 0.62 for k in range(13)]
    result = [0.002 * r.uniform(-1, 1) for _ in range(RATE * DURATION)]
    for st in steps:
        start = int(st * RATE)
        for j in range(int(0.09 * RATE)):
            if start + j < len(result):
                u = j / RATE
                thud = 0.28 * math.exp(-u * 45) * math.sin(2 * math.pi * 115 * u)
                grit = 0.16 * math.exp(-u * 35) * r.uniform(-1, 1)
                result[start + j] += thud + grit
    return result


def horse_gallop():
    r = random.Random(222)
    beats = []
    t0 = 0.4
    while t0 < DURATION - 0.5:
        beats.extend([t0, t0 + 0.13, t0 + 0.27])
        t0 += 0.65
    result = [0.002 * r.uniform(-1, 1) for _ in range(RATE * DURATION)]
    for b in beats:
        start = int(b * RATE)
        freq = r.uniform(160, 210)
        for j in range(int(0.06 * RATE)):
            if start + j < len(result):
                u = j / RATE
                result[start + j] += 0.26 * math.exp(-u * 65) * (math.sin(2 * math.pi * freq * u) + 0.35 * r.uniform(-1, 1))
    return result


def whoosh():
    r = random.Random(333)
    result = []
    lp = 0
    for i in range(RATE * DURATION):
        t = i / RATE
        cycle = t % 3.0
        env = math.exp(-((cycle - 1.2) ** 2) / 0.08)
        alpha = 0.75 + 0.22 * (1 - env)
        lp = lp * alpha + r.uniform(-1, 1) * (1 - alpha)
        tonal = 0.15 * math.sin(2 * math.pi * (120 + 280 * env) * t)
        result.append((lp * 0.65 + tonal) * env)
    return result


def deep_boom():
    r = random.Random(444)
    result = []
    for i in range(RATE * DURATION):
        t = i / RATE
        cycle = t % 4.5
        env = math.exp(-cycle * 1.6)
        freq = 52 + 45 * math.exp(-cycle * 8.0)
        sub = math.sin(2 * math.pi * freq * cycle) + 0.3 * math.sin(2 * math.pi * (freq * 1.5) * cycle)
        result.append(0.38 * env * sub + 0.02 * env * r.uniform(-1, 1))
    return result


def riser():
    r = random.Random(555)
    result = []
    for i in range(RATE * DURATION):
        t = i / RATE
        cycle = (t % 4.5) / 4.5
        env = cycle ** 2.2
        freq = 110 + 520 * (cycle ** 2)
        sig = 0.22 * math.sin(2 * math.pi * freq * t) + 0.08 * r.uniform(-1, 1)
        result.append(sig * env)
    return result


def clock_ticking():
    result = [0.0 for _ in range(RATE * DURATION)]
    for sec in range(DURATION * 2):
        start = int(sec * 0.5 * RATE)
        freq = 1600 if sec % 2 == 0 else 1250
        for j in range(int(0.015 * RATE)):
            if start + j < len(result):
                u = j / RATE
                result[start + j] += 0.28 * math.exp(-u * 260) * math.sin(2 * math.pi * freq * u)
    return result


def heartbeat():
    result = [0.0 for _ in range(RATE * DURATION)]
    for sec in range(DURATION):
        for offset, freq, amp in [(0.15, 58, 0.42), (0.42, 48, 0.30)]:
            start = int((sec + offset) * RATE)
            for j in range(int(0.14 * RATE)):
                if start + j < len(result):
                    u = j / RATE
                    result[start + j] += amp * math.sin(math.pi * u / 0.14) * math.exp(-u * 18) * math.sin(2 * math.pi * freq * u)
    return result


def chime_bell():
    result = [0.0 for _ in range(RATE * DURATION)]
    strikes = [(0.4, 523.25), (3.4, 659.25), (6.4, 783.99)]
    for st, f0 in strikes:
        start = int(st * RATE)
        for j in range(int(2.6 * RATE)):
            if start + j < len(result):
                u = j / RATE
                bell = (
                    0.65 * math.exp(-u * 1.8) * math.sin(2 * math.pi * f0 * u)
                    + 0.25 * math.exp(-u * 3.2) * math.sin(2 * math.pi * (f0 * 2.0) * u)
                    + 0.10 * math.exp(-u * 5.0) * math.sin(2 * math.pi * (f0 * 3.0) * u)
                )
                result[start + j] += 0.30 * bell
    return result


def vinyl_crackle():
    r = random.Random(999)
    result = []
    hiss = 0
    for i in range(RATE * DURATION):
        x = r.uniform(-1, 1)
        hiss = hiss * 0.7 + x * 0.3
        pop = r.uniform(-0.35, 0.35) if r.random() < 0.0025 else 0.0
        result.append(hiss * 0.035 + pop)
    return result


if __name__ == "__main__":
    for m_kind in ("ambient", "hope", "documentary", "story", "news", "mystery", "emotional", "epic", "spiritual", "corporate"):
        save(f"music_{m_kind}.wav", music(m_kind))
    save("wind.wav", wind(False))
    save("desert_wind.wav", wind(True))
    save("rain.wav", rain(False))
    save("heavy_rain.wav", rain(True))
    save("thunder.wav", thunder())
    save("ocean_waves.wav", ocean_waves())
    save("river_stream.wav", river_stream())
    save("birds.wav", birds())
    save("night_crickets.wav", night_crickets())
    save("campfire.wav", campfire())
    save("cafe_ambience.wav", cafe_ambience())
    save("city_traffic.wav", city_traffic())
    save("office_typing.wav", office_typing())
    save("footsteps.wav", footsteps())
    save("horse_gallop.wav", horse_gallop())
    save("whoosh.wav", whoosh())
    save("deep_boom.wav", deep_boom())
    save("riser.wav", riser())
    save("clock_ticking.wav", clock_ticking())
    save("heartbeat.wav", heartbeat())
    save("chime_bell.wav", chime_bell())
    save("vinyl_crackle.wav", vinyl_crackle())

