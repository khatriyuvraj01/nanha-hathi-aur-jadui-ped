#!/usr/bin/env python3
"""Use faster-whisper to produce word-level Hindi timestamps, SRT, VTT, and HyperFrames caption JSON."""

import json
import subprocess
from pathlib import Path

from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = ROOT / "audio"
LINES_DIR = AUDIO_DIR / "lines"
TIMINGS_PATH = AUDIO_DIR / "timings.json"
OUT_JSON = AUDIO_DIR / "whisper_words.json"
OUT_SRT = AUDIO_DIR / "captions.srt"
OUT_VTT = AUDIO_DIR / "captions.vtt"


def fmt_srt_time(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_vtt_time(sec: float) -> str:
    return fmt_srt_time(sec).replace(",", ".")


def map_script_words_to_whisper(script_text: str, whisper_words: list[dict], line_start: float, line_end: float) -> list[dict]:
    """Align clean Hindi script words with Whisper word-level timestamps so spellings stay 100% faithful."""
    target_words = script_text.split()
    if not target_words:
        return []
    if not whisper_words:
        # Even fallback distribution if Whisper returns no words
        dur = max(0.2, line_end - line_start)
        step = dur / len(target_words)
        return [
            {
                "word": w,
                "start": round(line_start + i * step, 3),
                "end": round(line_start + (i + 1) * step, 3),
            }
            for i, w in enumerate(target_words)
        ]

    # When counts match closely, use proportional span mapping across Whisper's speech anchors
    w_start = whisper_words[0]["start"]
    w_end = whisper_words[-1]["end"]
    if len(whisper_words) == len(target_words):
        return [
            {
                "word": target_words[i],
                "start": round(line_start + whisper_words[i]["start"], 3),
                "end": round(line_start + max(whisper_words[i]["end"], whisper_words[i]["start"] + 0.08), 3),
                "whisper_word": whisper_words[i]["word"],
            }
            for i in range(len(target_words))
        ]

    # Smooth monotonic interpolation across Whisper detected word boundaries
    n_t = len(target_words)
    n_w = len(whisper_words)
    out = []
    for i, tw in enumerate(target_words):
        f0 = (i / n_t) * (n_w - 1)
        f1 = ((i + 1) / n_t) * (n_w - 1)
        i0 = min(n_w - 1, int(f0))
        i1 = min(n_w - 1, max(i0, int(round(f1))))
        if i == 0:
            s = line_start + max(0.0, w_start)
        else:
            frac = i / n_t
            s = line_start + w_start + frac * max(0.1, w_end - w_start)
            # Pull gently toward nearest Whisper onset
            s = 0.55 * s + 0.45 * (line_start + whisper_words[i0]["start"])
        if i == n_t - 1:
            e = min(line_end, line_start + max(w_end, whisper_words[i1]["end"]))
        else:
            frac_e = (i + 1) / n_t
            e = line_start + w_start + frac_e * max(0.1, w_end - w_start)
            e = 0.55 * e + 0.45 * (line_start + whisper_words[i1]["end"])
        if out and s < out[-1]["end"]:
            s = out[-1]["end"]
        e = max(s + 0.08, e)
        out.append({"word": tw, "start": round(s, 3), "end": round(min(line_end + 0.05, e), 3)})
    return out


def find_wav_for_line(scene_id: int, line_idx_in_scene: int, speaker: str) -> Path:
    base = LINES_DIR / f"s{scene_id}_l{line_idx_in_scene}_{speaker}"
    fast = base.with_name(base.name + "_fast.wav")
    return fast if fast.exists() else base.with_suffix(".wav")


def main() -> None:
    timings = json.loads(TIMINGS_PATH.read_text(encoding="utf-8"))
    print("Loading faster-whisper model (base) for Hindi word-level alignment...")
    model = WhisperModel("base", device="cpu", compute_type="int8")

    # Track per-scene line indices matching generate_audio.py filenames
    scene_counts: dict[int, int] = {}
    enriched_lines: list[dict] = []

    for item in timings:
        sid = item["scene_id"]
        scene_counts[sid] = scene_counts.get(sid, 0) + 1
        l_idx = scene_counts[sid]
        wav_path = find_wav_for_line(sid, l_idx, item["speaker"])

        # Convert to 16kHz mono temp WAV for Whisper and load as float32 numpy array
        # (bypasses PyAV metadata_errors incompatibility across av versions)
        tmp_wav = LINES_DIR / f"_whisper_{sid}_{l_idx}.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav_path), "-ar", "16000", "-ac", "1", str(tmp_wav)],
            check=True,
        )
        from scipy.io import wavfile
        import numpy as np

        _sr, raw_pcm = wavfile.read(str(tmp_wav))
        audio_np = raw_pcm.astype(np.float32) / 32768.0

        segments, _info = model.transcribe(
            audio_np,
            language="hi",
            word_timestamps=True,
            initial_prompt=item["text"],
            beam_size=3,
            vad_filter=False,
        )

        whisper_words = []
        raw_transcript_parts = []
        for seg in segments:
            raw_transcript_parts.append(seg.text.strip())
            if seg.words:
                for w in seg.words:
                    wt = w.word.strip()
                    if wt:
                        whisper_words.append({"word": wt, "start": float(w.start), "end": float(w.end)})

        aligned = map_script_words_to_whisper(
            item["text"],
            whisper_words,
            float(item["start"]),
            float(item["end"]),
        )
        print(f"  [S{sid} L{l_idx} {item['speaker']}] Whisper saw {len(whisper_words)} words -> aligned {len(aligned)} script words")
        print(f"       Whisper transcript: {' '.join(raw_transcript_parts)}")

        enriched_lines.append({
            **item,
            "whisper_transcript": " ".join(raw_transcript_parts),
            "words": aligned,
        })
        tmp_wav.unlink(missing_ok=True)

    OUT_JSON.write_text(json.dumps(enriched_lines, ensure_ascii=False, indent=2), encoding="utf-8")

    # Export standard SRT & WebVTT subtitle files
    srt_blocks = []
    vtt_blocks = ["WEBVTT", ""]
    for idx, line in enumerate(enriched_lines, start=1):
        txt = f"{line['label']}: {line['text']}"
        srt_blocks.append(f"{idx}\n{fmt_srt_time(line['start'])} --> {fmt_srt_time(line['end'])}\n{txt}\n")
        vtt_blocks.append(f"{fmt_vtt_time(line['start'])} --> {fmt_vtt_time(line['end'])}\n{txt}\n")

    OUT_SRT.write_text("\n".join(srt_blocks), encoding="utf-8")
    OUT_VTT.write_text("\n".join(vtt_blocks), encoding="utf-8")
    print(f"SUCCESS! Wrote:\n  - {OUT_JSON}\n  - {OUT_SRT}\n  - {OUT_VTT}")


if __name__ == "__main__":
    main()
