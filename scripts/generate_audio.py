#!/usr/bin/env python3
"""Generate Hindi character voiceovers (edge-tts), cheerful BGM, and SFX mixed to exact 60s."""

import asyncio
import json
import os
import subprocess
import wave
from pathlib import Path

import edge_tts
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, filtfilt

ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = ROOT / "story_script.json"
AUDIO_DIR = ROOT / "audio"
LINES_DIR = AUDIO_DIR / "lines"

SAMPLE_RATE = 48000


def run_ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def read_wav_stereo(path: Path) -> np.ndarray:
    sr, data = wavfile.read(str(path))
    if data.dtype == np.int16:
        arr = data.astype(np.float32) / 32768.0
    elif data.dtype == np.int32:
        arr = data.astype(np.float32) / 2147483648.0
    else:
        arr = data.astype(np.float32)
    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=1)
    elif arr.shape[1] == 1:
        arr = np.repeat(arr, 2, axis=1)
    assert sr == SAMPLE_RATE, f"Expected {SAMPLE_RATE}Hz, got {sr}Hz"
    return arr


def write_wav_stereo(path: Path, data: np.ndarray) -> None:
    clipped = np.clip(data, -0.98, 0.98)
    pcm = (clipped * 32767.0).astype(np.int16)
    wavfile.write(str(path), SAMPLE_RATE, pcm)


def trim_silence(audio: np.ndarray, threshold: float = 0.008) -> np.ndarray:
    mag = np.max(np.abs(audio), axis=1)
    idx = np.where(mag > threshold)[0]
    if len(idx) == 0:
        return audio
    pad = int(0.04 * SAMPLE_RATE)
    start = max(0, int(idx[0]) - pad)
    end = min(len(audio), int(idx[-1]) + pad)
    return audio[start:end]


async def synth_tts_line(text: str, voice: str, rate: str, pitch: str, out_mp3: Path) -> None:
    for attempt in range(3):
        try:
            communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
            await communicate.save(str(out_mp3))
            if out_mp3.exists() and out_mp3.stat().st_size > 500:
                return
        except Exception as exc:
            if attempt == 2:
                raise
            print(f"  Retry {attempt + 1} for TTS due to: {exc}")
            await asyncio.sleep(1.5)


def env_ad(n: int, attack_s: float = 0.015, decay_rate: float = 3.5) -> np.ndarray:
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
    att = np.clip(t / max(attack_s, 1e-4), 0.0, 1.0)
    dec = np.exp(-decay_rate * t)
    return att * dec


def synth_music_box_note(freq: float, dur_s: float, vol: float = 0.25) -> np.ndarray:
    n = int(dur_s * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
    sig = (
        np.sin(2 * np.pi * freq * t)
        + 0.35 * np.sin(2 * np.pi * 2 * freq * t) * np.exp(-5.0 * t)
        + 0.12 * np.sin(2 * np.pi * 3 * freq * t) * np.exp(-8.5 * t)
    )
    env = env_ad(n, attack_s=0.008, decay_rate=3.0)
    return (sig * env * vol).astype(np.float32)


def synth_warm_pad_chord(freqs: list[float], dur_s: float, vol: float = 0.08) -> np.ndarray:
    n = int(dur_s * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
    sig = np.zeros(n, dtype=np.float32)
    for f in freqs:
        # Slight warm detuned chorus
        sig += 0.5 * np.sin(2 * np.pi * f * t)
        sig += 0.25 * np.sin(2 * np.pi * (f * 1.003) * t)
        sig += 0.25 * np.sin(2 * np.pi * (f * 0.997) * t)
    sig /= max(len(freqs), 1)
    # Soft fade in & out
    fade = min(int(0.45 * SAMPLE_RATE), n // 3)
    win = np.ones(n, dtype=np.float32)
    if fade > 0:
        win[:fade] = np.linspace(0.0, 1.0, fade)
        win[-fade:] = np.linspace(1.0, 0.0, fade)
    return (sig * win * vol).astype(np.float32)


def synth_pluck(freq: float, dur_s: float, vol: float = 0.12) -> np.ndarray:
    n = int(dur_s * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
    sig = np.sin(2 * np.pi * freq * t) + 0.4 * np.sin(2 * np.pi * 2 * freq * t) * np.exp(-7 * t)
    return (sig * env_ad(n, 0.005, 6.2) * vol).astype(np.float32)


def place_stereo(buf: np.ndarray, mono_or_stereo: np.ndarray, start_s: float, pan: float = 0.0) -> None:
    start = int(start_s * SAMPLE_RATE)
    if start >= len(buf) or start < 0:
        return
    n = min(len(mono_or_stereo), len(buf) - start)
    if mono_or_stereo.ndim == 2:
        buf[start : start + n] += mono_or_stereo[:n]
    else:
        left = np.sqrt(0.5 * (1.0 - pan))
        right = np.sqrt(0.5 * (1.0 + pan))
        buf[start : start + n, 0] += mono_or_stereo[:n] * left
        buf[start : start + n, 1] += mono_or_stereo[:n] * right


def build_cheerful_bgm(total_s: float) -> np.ndarray:
    n = int(total_s * SAMPLE_RATE)
    bgm = np.zeros((n, 2), dtype=np.float32)

    # Note frequencies (Hz)
    N = {
        "C3": 130.81, "D3": 146.83, "E3": 164.81, "F3": 174.61, "G3": 196.00, "A3": 220.00, "B3": 246.94,
        "C4": 261.63, "D4": 293.66, "E4": 329.63, "F4": 349.23, "G4": 392.00, "A4": 440.00, "B4": 493.88,
        "C5": 523.25, "D5": 587.33, "E5": 659.25, "F5": 698.46, "G5": 783.99, "A5": 880.00, "B5": 987.77,
        "C6": 1046.50,
    }

    # Warm fairytale chord progression (each bar = 2.5 seconds -> 24 bars = 60s)
    chords = [
        (["C3", "E3", "G3", "C4"], ["C5", "E5", "G5", "E5", "D5"]),  # Scene 1
        (["A3", "C4", "E4"],       ["C5", "D5", "E5", "G5", "E5"]),
        (["F3", "A3", "C4", "F4"], ["A5", "G5", "F5", "E5", "D5"]),
        (["G3", "B3", "D4", "G4"], ["G5", "F5", "E5", "D5", "C5"]),

        (["C3", "E3", "G3", "C4"], ["E5", "G5", "C6", "B5", "G5"]),  # Scene 2 (magic wonder)
        (["E3", "G3", "B3", "E4"], ["G5", "A5", "B5", "G5", "E5"]),
        (["F3", "A3", "C4", "F4"], ["A5", "C6", "A5", "G5", "F5"]),
        (["G3", "B3", "D4", "G4"], ["B5", "A5", "G5", "F5", "E5"]),

        (["A3", "C4", "E4"],       ["E5", "C5", "D5", "E5", "C5"]),  # Scene 3 (tender)
        (["D3", "F3", "A3", "D4"], ["F5", "E5", "D5", "C5", "A4"]),
        (["F3", "A3", "C4"],       ["A4", "C5", "F5", "E5", "D5"]),
        (["G3", "B3", "D4"],       ["D5", "E5", "F5", "G5", "F5"]),

        (["C3", "E3", "G3", "C4"], ["E5", "G5", "A5", "G5", "C6"]),  # Scene 4 (helping joy)
        (["F3", "A3", "C4", "F4"], ["A5", "G5", "F5", "G5", "A5"]),
        (["G3", "B3", "D4", "G4"], ["B5", "G5", "A5", "B5", "D5"]),
        (["C3", "E3", "G3", "C4"], ["E5", "F5", "G5", "C6", "G5"]),

        (["F3", "A3", "C4", "F4"], ["C6", "A5", "F5", "A5", "C6"]),  # Scene 5 (golden reward)
        (["G3", "B3", "D4", "G4"], ["B5", "D5", "G5", "B5", "G5"]),
        (["A3", "C4", "E4"],       ["C6", "B5", "A5", "G5", "E5"]),
        (["F3", "A3", "C4", "F4"], ["F5", "G5", "A5", "C6", "G5"]),

        (["C3", "E3", "G3", "C4"], ["E5", "G5", "C6", "G5", "E5"]),  # Scene 6 (happy ending)
        (["F3", "A3", "C4", "F4"], ["A5", "G5", "F5", "E5", "F5"]),
        (["G3", "B3", "D4", "G4"], ["G5", "A5", "B5", "C6", "G5"]),
        (["C3", "E3", "G3", "C4", "E4"], ["C6", "E5", "G5", "C6"]),
    ]

    bar_len = 2.5
    for idx, (pad_notes, mel_notes) in enumerate(chords):
        bar_start = idx * bar_len
        if bar_start >= total_s:
            break
        is_last = idx == len(chords) - 1
        pad_dur = bar_len + (0.0 if is_last else 0.5)
        pad_vol = 0.095 if idx >= 20 else 0.075
        place_stereo(bgm, synth_warm_pad_chord([N[x] for x in pad_notes], pad_dur, vol=pad_vol), bar_start)

        # Gentle bouncy bass/ukulele arpeggio plucks
        for step in range(4):
            t_off = bar_start + step * (bar_len / 4.0)
            note_name = pad_notes[step % len(pad_notes)]
            place_stereo(bgm, synth_pluck(N[note_name] * 2.0, 0.55, vol=0.06), t_off, pan=-0.25 if step % 2 == 0 else 0.25)

        # Playful music-box melody
        step_dur = bar_len / len(mel_notes)
        for m_idx, mn in enumerate(mel_notes):
            if is_last and m_idx == len(mel_notes) - 1:
                place_stereo(bgm, synth_music_box_note(N[mn], 2.2, vol=0.14), bar_start + m_idx * step_dur, pan=0.15)
            else:
                place_stereo(
                    bgm,
                    synth_music_box_note(N[mn], 1.15, vol=0.095),
                    bar_start + m_idx * step_dur,
                    pan=-0.2 + 0.1 * m_idx,
                )

    # Gentle low-pass to keep BGM warm & never harsh behind voices
    b, a = butter(2, 3400.0 / (SAMPLE_RATE / 2.0), btype="low")
    bgm[:, 0] = filtfilt(b, a, bgm[:, 0])
    bgm[:, 1] = filtfilt(b, a, bgm[:, 1])

    # Fade in (1.2s) and fade out (1.8s)
    fi = int(1.2 * SAMPLE_RATE)
    fo = int(1.8 * SAMPLE_RATE)
    bgm[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    bgm[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]
    return bgm


def synth_bird_chirp(f_start: float, f_end: float, dur_s: float = 0.16, vol: float = 0.16) -> np.ndarray:
    n = int(dur_s * SAMPLE_RATE)
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
    freq = np.linspace(f_start, f_end, n) + 140.0 * np.sin(2 * np.pi * 24.0 * t)
    phase = 2 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    sig = np.sin(phase) * np.sin(np.pi * np.arange(n) / n) ** 0.7
    return (sig * vol).astype(np.float32)


def synth_sparkle_chime(freqs: list[float], step_s: float = 0.085, vol: float = 0.14) -> np.ndarray:
    total_s = len(freqs) * step_s + 1.4
    out = np.zeros((int(total_s * SAMPLE_RATE), 2), dtype=np.float32)
    for i, f in enumerate(freqs):
        tone = synth_music_box_note(f, 1.35, vol=vol)
        pan = -0.55 + (i / max(len(freqs) - 1, 1)) * 1.1
        place_stereo(out, tone, i * step_s, pan=pan)
    return out


def add_scene_sfx(sfx_bus: np.ndarray, sfx_type: str, scene_start: float) -> None:
    if sfx_type == "forest_birds":
        # Cheerful morning jungle birds
        for off, f1, f2, pan in [
            (0.4, 2100, 3200, -0.5), (0.62, 2600, 3600, -0.45),
            (2.4, 2400, 3500, 0.55), (2.62, 3200, 2500, 0.55),
            (6.2, 2000, 3100, -0.35), (6.45, 2500, 3400, -0.35),
            (8.0, 2800, 3900, 0.4),
        ]:
            place_stereo(sfx_bus, synth_bird_chirp(f1, f2, 0.16, vol=0.10), scene_start + off, pan=pan)

    elif sfx_type == "magic_sparkle":
        # Magical awakening sparkle glissando
        freqs = [523.25, 659.25, 783.99, 1046.50, 1318.51, 1567.98, 2093.00]
        place_stereo(sfx_bus, synth_sparkle_chime(freqs, 0.09, vol=0.12), scene_start + 0.15)
        place_stereo(sfx_bus, synth_sparkle_chime([1046.5, 1318.5, 1568.0, 2093.0], 0.11, vol=0.08), scene_start + 3.5)

    elif sfx_type == "sad_chirp":
        # Gentle soft worried chirp
        place_stereo(sfx_bus, synth_bird_chirp(2800, 1950, 0.24, vol=0.10), scene_start + 0.25, pan=0.35)
        place_stereo(sfx_bus, synth_bird_chirp(2500, 1750, 0.28, vol=0.09), scene_start + 0.58, pan=0.35)

    elif sfx_type == "happy_bells":
        # Joyful celebration bells ("खुशी की घंटियाँ")
        freqs = [783.99, 987.77, 1174.66, 1567.98, 1318.51, 1567.98, 1975.53]
        place_stereo(sfx_bus, synth_sparkle_chime(freqs, 0.11, vol=0.13), scene_start + 0.7)
        place_stereo(sfx_bus, synth_bird_chirp(2600, 3900, 0.15, vol=0.10), scene_start + 1.9, pan=0.3)
        place_stereo(sfx_bus, synth_bird_chirp(2800, 4100, 0.15, vol=0.10), scene_start + 2.1, pan=0.3)
        place_stereo(sfx_bus, synth_sparkle_chime([1046.5, 1318.5, 1568.0, 2093.0], 0.09, vol=0.10), scene_start + 6.4)

    elif sfx_type == "golden_reward":
        # Radiant golden gift shimmer
        freqs = [587.33, 739.99, 880.00, 1174.66, 1479.98, 1760.00, 2349.32]
        place_stereo(sfx_bus, synth_sparkle_chime(freqs, 0.095, vol=0.13), scene_start + 0.15)
        place_stereo(sfx_bus, synth_sparkle_chime([1318.5, 1568.0, 2093.0, 2637.0], 0.08, vol=0.10), scene_start + 5.1)

    elif sfx_type == "ending_chime":
        # Happy celebratory flourish into title card
        place_stereo(sfx_bus, synth_bird_chirp(2500, 3600, 0.14, vol=0.09), scene_start + 3.4, pan=0.25)
        place_stereo(sfx_bus, synth_bird_chirp(2900, 4100, 0.16, vol=0.09), scene_start + 3.6, pan=0.25)
        freqs = [523.25, 659.25, 783.99, 1046.50, 1318.51, 1567.98, 2093.00]
        place_stereo(sfx_bus, synth_sparkle_chime(freqs, 0.10, vol=0.14), scene_start + 7.2)


async def main() -> None:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    LINES_DIR.mkdir(parents=True, exist_ok=True)

    script = json.loads(SCRIPT_PATH.read_text(encoding="utf-8"))
    scene_dur = float(script["scene_duration"])
    total_s = scene_dur * len(script["scenes"])
    voices = script["voices"]

    print(f"Generating Hindi TTS voices & 60s master audio ({total_s:.1f}s)...")
    voice_bus = np.zeros((int(total_s * SAMPLE_RATE), 2), dtype=np.float32)
    sfx_bus = np.zeros((int(total_s * SAMPLE_RATE), 2), dtype=np.float32)
    duck_mask = np.zeros(int(total_s * SAMPLE_RATE), dtype=np.float32)

    timings: list[dict] = []

    for scene_idx, scene in enumerate(script["scenes"]):
        scene_start = scene_idx * scene_dur
        add_scene_sfx(sfx_bus, scene["sfx"], scene_start)
        prev_end = scene_start + 0.35

        # Leave breathing room in Scene 6 for the ending title card
        max_scene_end = scene_start + (7.5 if scene_idx == len(script["scenes"]) - 1 else 9.45)

        for line_idx, line in enumerate(scene["lines"]):
            sp = line["speaker"]
            vcfg = voices[sp]
            text = line["text"]
            tag = f"s{scene['id']}_l{line_idx + 1}_{sp}"
            mp3_path = LINES_DIR / f"{tag}.mp3"
            wav_path = LINES_DIR / f"{tag}.wav"

            print(f"  [{tag}] {vcfg['label']}: {text}")
            await synth_tts_line(text, vcfg["voice"], vcfg["rate"], vcfg["pitch"], mp3_path)
            run_ffmpeg(["-i", str(mp3_path), "-ar", str(SAMPLE_RATE), "-ac", "2", str(wav_path)])

            clip = trim_silence(read_wav_stereo(wav_path))
            # Soft fade edges to prevent clicks
            fade_n = min(int(0.025 * SAMPLE_RATE), len(clip) // 4)
            if fade_n > 0:
                clip[:fade_n] *= np.linspace(0.0, 1.0, fade_n)[:, None]
                clip[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)[:, None]

            clip_dur = len(clip) / SAMPLE_RATE
            desired_start = scene_start + float(line["start_offset"])
            actual_start = max(desired_start, prev_end + 0.30 if line_idx > 0 else desired_start)

            # If clip pushes past max_scene_end, speed up slightly with ffmpeg atempo
            if actual_start + clip_dur > max_scene_end:
                avail = max(1.0, max_scene_end - actual_start)
                if clip_dur > avail:
                    tempo = min(1.22, clip_dur / avail)
                    sped_wav = LINES_DIR / f"{tag}_fast.wav"
                    run_ffmpeg([
                        "-i", str(wav_path),
                        "-filter:a", f"atempo={tempo:.3f}",
                        "-ar", str(SAMPLE_RATE), "-ac", "2", str(sped_wav),
                    ])
                    clip = trim_silence(read_wav_stereo(sped_wav))
                    clip_dur = len(clip) / SAMPLE_RATE
                if actual_start + clip_dur > max_scene_end:
                    actual_start = max(prev_end + 0.15, max_scene_end - clip_dur)

            # Normalize each voice clip to consistent loudness
            peak = float(np.max(np.abs(clip))) or 1.0
            clip = clip * (0.86 / peak)

            place_stereo(voice_bus, clip, actual_start)

            s_i = int(actual_start * SAMPLE_RATE)
            e_i = min(len(duck_mask), s_i + len(clip))
            duck_mask[max(0, s_i - int(0.15 * SAMPLE_RATE)) : min(len(duck_mask), e_i + int(0.2 * SAMPLE_RATE))] = 1.0

            timings.append({
                "scene_id": scene["id"],
                "speaker": sp,
                "label": vcfg["label"],
                "badge_color": vcfg["badge_color"],
                "text": text,
                "start": round(actual_start, 3),
                "end": round(actual_start + clip_dur, 3),
                "duration": round(clip_dur, 3),
            })
            prev_end = actual_start + clip_dur
            print(f"       -> placed {actual_start:.2f}s - {actual_start + clip_dur:.2f}s ({clip_dur:.2f}s)")

    # Smooth ducking envelope for BGM (full 1.0 when silent, 0.34 during speech)
    win_n = int(0.28 * SAMPLE_RATE)
    kernel = np.hanning(win_n)
    kernel /= kernel.sum()
    smooth_duck = np.convolve(duck_mask, kernel, mode="same")
    bgm_gain = 1.0 - 0.66 * np.clip(smooth_duck, 0.0, 1.0)

    print("Synthesizing cheerful children's background music...")
    bgm = build_cheerful_bgm(total_s) * bgm_gain[:, None]

    mix = voice_bus * 1.0 + sfx_bus * 0.85 + bgm * 0.72
    peak = float(np.max(np.abs(mix))) or 1.0
    if peak > 0.94:
        mix = mix * (0.94 / peak)
    else:
        mix = mix * (0.90 / peak)

    raw_master = AUDIO_DIR / "master_raw.wav"
    master_wav = AUDIO_DIR / "master_audio.wav"
    write_wav_stereo(raw_master, mix)

    # Gentle loudnorm polish for crisp mobile & YouTube playback
    run_ffmpeg([
        "-i", str(raw_master),
        "-af", "loudnorm=I=-15:TP=-1.5:LRA=9",
        "-ar", str(SAMPLE_RATE), "-ac", "2",
        str(master_wav),
    ])

    timings_path = AUDIO_DIR / "timings.json"
    timings_path.write_text(json.dumps(timings, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Done! Master audio: {master_wav} | Timings: {timings_path}")


if __name__ == "__main__":
    asyncio.run(main())
