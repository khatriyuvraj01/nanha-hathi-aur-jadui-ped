#!/usr/bin/env python3
"""Generate a complete HyperFrames HTML/CSS/GSAP 1080p 60s video project using Whisper word-level Hindi captions."""

import html
import json
import math
import random
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = ROOT / "story_script.json"
WHISPER_PATH = ROOT / "audio" / "whisper_words.json"
MASTER_AUDIO = ROOT / "audio" / "master_audio.wav"
APP_DIR = ROOT / "hyperframes_app"
ASSETS_DIR = APP_DIR / "assets"
FONTS_DIR = APP_DIR / "fonts"
VENDOR_DIR = APP_DIR / "vendor"


def ensure_local_assets(script: dict) -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    FONTS_DIR.mkdir(parents=True, exist_ok=True)
    VENDOR_DIR.mkdir(parents=True, exist_ok=True)

    # Copy scene images & master audio inside hyperframes_app/assets
    for scene in script["scenes"]:
        src = ROOT / scene["image"]
        dst = ASSETS_DIR / src.name
        if src.exists():
            shutil.copy2(src, dst)

    if MASTER_AUDIO.exists():
        shutil.copy2(MASTER_AUDIO, ASSETS_DIR / "master_audio.wav")

    # Copy Noto Sans Devanagari fonts locally for deterministic headless Chrome rendering
    font_map = {
        "NotoSansDevanagari-Regular.ttf": [
            "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
            "/usr/share/fonts/truetype/noto/NotoSansDevanagariUI-Regular.ttf",
        ],
        "NotoSansDevanagari-Bold.ttf": [
            "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSansDevanagariUI-Bold.ttf",
        ],
    }
    for out_name, candidates in font_map.items():
        dst = FONTS_DIR / out_name
        if not dst.exists():
            for c in candidates:
                if Path(c).exists():
                    shutil.copy2(c, dst)
                    break

    # Bundle GSAP 3 locally so HyperFrames renders work even offline in CI
    gsap_path = VENDOR_DIR / "gsap.min.js"
    if not gsap_path.exists() or gsap_path.stat().st_size < 10_000:
        url = "https://cdn.jsdelivr.net/npm/gsap@3.12.7/dist/gsap.min.js"
        try:
            urllib.request.urlretrieve(url, str(gsap_path))
            print(f"Downloaded GSAP 3 -> {gsap_path}")
        except Exception as exc:
            print(f"Warning: could not download GSAP ({exc}); falling back to CDN script tag")


def rgb_css(col: list[int]) -> str:
    return f"rgb({col[0]}, {col[1]}, {col[2]})"


def camera_keyframes(cam: str) -> tuple[dict, dict]:
    """Return GSAP (from_vars, to_vars) for silky GPU-composited Ken Burns movement."""
    if cam == "tilt_down_zoom_in":
        return ({"scale": 1.12, "x": 0, "y": 48}, {"scale": 1.18, "x": -12, "y": -34})
    if cam == "pan_right_push_in":
        return ({"scale": 1.10, "x": 46, "y": 8}, {"scale": 1.20, "x": -52, "y": -14})
    if cam == "tender_zoom_in":
        return ({"scale": 1.06, "x": 14, "y": -6}, {"scale": 1.21, "x": -34, "y": -28})
    if cam == "lift_up_zoom_in":
        return ({"scale": 1.10, "x": 10, "y": -36}, {"scale": 1.20, "x": -30, "y": 38})
    if cam == "magic_push_in":
        return ({"scale": 1.05, "x": 0, "y": 0}, {"scale": 1.22, "x": -16, "y": 14})
    if cam == "pull_out_family":
        return ({"scale": 1.20, "x": -10, "y": 14}, {"scale": 1.03, "x": 0, "y": 0})
    return ({"scale": 1.04, "x": 0, "y": 0}, {"scale": 1.14, "x": 0, "y": 0})


def build_particles_html_and_js(scene: dict, scene_start: float, scene_dur: float) -> tuple[str, str]:
    rng = random.Random(2026 + scene["id"] * 31)
    mode = scene["particles"]
    count = {
        "sunbeams_butterflies": 22,
        "magic_gold": 38,
        "gentle_dust": 18,
        "happy_sparkles": 34,
        "golden_swirl": 42,
        "celebration_petals": 36,
    }.get(mode, 22)

    els = []
    tweens = []
    for i in range(count):
        pid = f"p_{scene['id']}_{i}"
        x = rng.uniform(5, 95)
        y = rng.uniform(8, 88)
        size = rng.uniform(7, 18) if mode == "celebration_petals" else rng.uniform(6, 16)
        dx = rng.uniform(-70, 70)
        dy = rng.uniform(-110, -25) if mode in ("magic_gold", "happy_sparkles", "golden_swirl") else rng.uniform(-35, 55)
        base_delay = rng.uniform(0.0, 2.2)
        dur = max(3.5, scene_dur - base_delay)
        is_star = mode in ("magic_gold", "happy_sparkles", "golden_swirl") and (i % 3 == 0)
        is_petal = mode == "celebration_petals" and (i % 2 == 0)

        if is_petal:
            color = rng.choice(["#ffb8d2", "#ffe28a", "#ff8fbf", "#fff2d0"])
            els.append(
                f'<div id="{pid}" class="particle petal" style="left:{x:.1f}%;top:{y:.1f}%;width:{size*1.4:.1f}px;height:{size*0.85:.1f}px;background:{color};"></div>'
            )
        elif is_star:
            color = rng.choice(["#fff4b8", "#ffd452", "#ffe896"])
            els.append(
                f'<svg id="{pid}" class="particle star" style="left:{x:.1f}%;top:{y:.1f}%;width:{size*1.5:.1f}px;height:{size*1.5:.1f}px;" viewBox="0 0 24 24">'
                f'<path d="M12 0 L14.5 9.5 L24 12 L14.5 14.5 L12 24 L9.5 14.5 L0 12 L9.5 9.5 Z" fill="{color}"/></svg>'
            )
        else:
            color = rng.choice(["#ffe88d", "#ffd25a", "#fff5c8"])
            els.append(
                f'<div id="{pid}" class="particle orb" style="left:{x:.1f}%;top:{y:.1f}%;width:{size*0.85:.1f}px;height:{size*0.85:.1f}px;background:{color};"></div>'
            )

        t0 = round(scene_start + base_delay * 0.6, 2)
        d1 = round(dur * 0.48, 2)
        d2 = round(dur * 0.52, 2)
        t1 = round(t0 + d1 + 0.01, 2)
        max_op = 0.92 if (is_star or mode in ("magic_gold", "golden_swirl")) else 0.72
        rot = rng.uniform(-160, 160) if (is_petal or is_star) else 0
        tweens.append(
            f'tl.fromTo("#{pid}", {{opacity:0, scale:0.4, x:0, y:0, rotation:0}}, '
            f'{{opacity:{max_op:.2f}, scale:1.2, x:{dx*0.5:.1f}, y:{dy*0.5:.1f}, rotation:{rot*0.5:.1f}, duration:{d1:.2f}, ease:"sine.inOut"}}, {t0:.2f});'
            f'tl.to("#{pid}", {{opacity:0, scale:0.5, x:{dx:.1f}, y:{dy:.1f}, rotation:{rot:.1f}, duration:{d2:.2f}, ease:"sine.inOut"}}, {t1:.2f});'
        )

    return "\n      ".join(els), "\n    ".join(tweens)


def main() -> None:
    script = json.loads(SCRIPT_PATH.read_text(encoding="utf-8"))
    whisper_lines = json.loads(WHISPER_PATH.read_text(encoding="utf-8"))
    ensure_local_assets(script)

    width = int(script["width"])
    height = int(script["height"])
    scene_dur = float(script["scene_duration"])
    trans_dur = float(script["transition_duration"])
    half_t = trans_dur / 2.0
    scenes = script["scenes"]
    total_dur = scene_dur * len(scenes)
    title_start = total_dur - 2.9

    use_local_gsap = (VENDOR_DIR / "gsap.min.js").exists() and (VENDOR_DIR / "gsap.min.js").stat().st_size > 10_000
    gsap_src = "./vendor/gsap.min.js" if use_local_gsap else "https://cdn.jsdelivr.net/npm/gsap@3.12.7/dist/gsap.min.js"

    scene_html_parts = []
    chapter_html_parts = []
    timeline_js = []

    for idx, scene in enumerate(scenes):
        sid = scene["id"]
        slot_start = idx * scene_dur
        clip_start = 0.0 if idx == 0 else slot_start - half_t
        clip_end = total_dur if idx == len(scenes) - 1 else (idx + 1) * scene_dur + half_t
        clip_dur = clip_end - clip_start
        img_name = Path(scene["image"]).name

        # Subtle magical ambient glow overlay for Scenes 2, 4, 5, 6
        aura_html = ""
        if sid in (2, 5):
            aura_html = f'<div id="aura_{sid}" class="magic-aura"></div>'
            timeline_js.append(
                f'tl.fromTo("#aura_{sid}", {{opacity:0.15, scale:0.9}}, {{opacity:0.48, scale:1.15, duration:4.5, ease:"sine.inOut"}}, {slot_start + 0.2:.2f});'
                f'tl.to("#aura_{sid}", {{opacity:0.18, scale:0.95, duration:4.5, ease:"sine.inOut"}}, {slot_start + 4.7:.2f});'
            )

        particles_html, particles_js = build_particles_html_and_js(scene, slot_start, scene_dur)
        timeline_js.append(particles_js)

        scene_html_parts.append(f"""
    <div id="scene_{sid}" class="clip scene-layer" data-start="{clip_start:.2f}" data-duration="{clip_dur:.2f}" data-track-index="1" style="z-index:{10 + idx}; opacity:{1 if idx == 0 else 0};">
      <img id="img_{sid}" class="scene-img" src="./assets/{img_name}" alt="{html.escape(scene['title'])}" />
      <div class="vignette"></div>
      {aura_html}
      <div class="particles-layer">
        {particles_html}
      </div>
    </div>""")

        cam_from, cam_to = camera_keyframes(scene["camera"])
        timeline_js.append(
            f'tl.fromTo("#img_{sid}", {json.dumps(cam_from)}, {json.dumps({**cam_to, "duration": round(clip_dur, 2), "ease": "sine.inOut"})}, {clip_start:.2f});'
        )

        # Crossfade transitions
        if idx == 0:
            timeline_js.append(f'tl.fromTo("#scene_{sid}", {{opacity:0}}, {{opacity:1, duration:0.55, ease:"power2.out"}}, 0);')
        else:
            timeline_js.append(f'tl.fromTo("#scene_{sid}", {{opacity:0}}, {{opacity:1, duration:{trans_dur:.2f}, ease:"sine.inOut"}}, {clip_start:.2f});')

        # Chapter badge pill at top-left
        chapter_html_parts.append(f"""
    <div id="chapter_{sid}" class="clip chapter-badge" data-start="{slot_start:.2f}" data-duration="3.1" data-track-index="2" style="z-index:40;">
      <span class="chapter-dot"></span>
      दृश्य {sid} • {html.escape(scene['title'])}
    </div>""")
        timeline_js.append(
            f'tl.fromTo("#chapter_{sid}", {{opacity:0, x:-32}}, {{opacity:1, x:0, duration:0.42, ease:"power2.out"}}, {slot_start + 0.15:.2f});'
            f'tl.to("#chapter_{sid}", {{opacity:0, x:-18, duration:0.45, ease:"power2.in"}}, {slot_start + 2.55:.2f});'
        )

    # Build kinetic word-by-word highlighted Hindi captions powered by Whisper timestamps
    captions_html_parts = []
    for l_idx, line in enumerate(whisper_lines):
        sid = line["scene_id"]
        cid = f"cap_{l_idx}"
        bc = rgb_css(line["badge_color"])
        s_start = float(line["start"])
        s_end = float(line["end"])
        is_last_line = l_idx == len(whisper_lines) - 1
        eff_end = min(s_end, title_start - 0.10) if is_last_line else s_end
        dur = max(0.5, (eff_end + 0.35) - (s_start - 0.15))

        word_spans = []
        for w_idx, w in enumerate(line.get("words", [])):
            wid = f"w_{l_idx}_{w_idx}"
            wt = html.escape(w["word"])
            ws = float(w["start"])
            we = float(w["end"])
            word_spans.append(f'<span id="{wid}" class="kword">{wt}</span>')
            if ws < eff_end + 0.05:
                # Highlight active word in glowing warm gold as spoken (Whisper timing!)
                scale_end = max(we, ws + 0.12)
                timeline_js.append(
                    f'tl.fromTo("#{wid}", {{opacity:0.78, scale:1.0}}, {{opacity:1.0, scale:1.09, duration:0.10, ease:"power2.out"}}, {ws:.3f});'
                    f'tl.set("#{wid}", {{color:"#ffe875", textShadow:"0 0 18px rgba(255,214,80,0.85), 0 3px 8px rgba(0,0,0,0.95)"}}, {ws:.3f});'
                    f'tl.to("#{wid}", {{scale:1.0, duration:0.14, ease:"power2.out"}}, {min(scale_end, eff_end + 0.12):.3f});'
                )

        captions_html_parts.append(f"""
    <div id="{cid}" class="clip caption-wrap" data-track-kind="captions" data-start="{max(0, s_start - 0.15):.3f}" data-duration="{dur:.3f}" data-track-index="3" style="z-index:50;">
      <div class="caption-pill" style="border-color:{bc}; box-shadow: 0 14px 40px rgba(0,0,0,0.55), 0 0 24px rgba(0,0,0,0.28);">
        <div class="speaker-badge" style="background:{bc};">{html.escape(line['label'])}</div>
        <div class="caption-text">{' '.join(word_spans)}</div>
      </div>
    </div>""")

        timeline_js.append(
            f'tl.fromTo("#{cid}", {{opacity:0, y:24}}, {{opacity:1, y:0, duration:0.25, ease:"power2.out"}}, {max(0, s_start - 0.15):.3f});'
            f'tl.to("#{cid}", {{opacity:0, y:12, duration:0.24, ease:"power2.in"}}, {eff_end + 0.08:.3f});'
        )

    # Golden animated Ending Title Card
    title_html = f"""
    <div id="ending_card" class="clip ending-overlay" data-start="{title_start:.2f}" data-duration="{total_dur - title_start:.2f}" data-track-index="4" style="z-index:70;">
      <div id="ending_panel" class="ending-panel">
        <div class="ending-ornament">✦ ✦ ✦</div>
        <h1 class="ending-title">{html.escape(script['title'])}</h1>
        <p class="ending-subtitle">{html.escape(script['subtitle'])}</p>
        <div class="ending-fin">✦ समाप्त ✦</div>
      </div>
    </div>"""
    timeline_js.append(
        f'tl.fromTo("#ending_card", {{opacity:0}}, {{opacity:1, duration:0.65, ease:"power2.out"}}, {title_start:.2f});'
        f'tl.fromTo("#ending_panel", {{scale:0.90, y:24}}, {{scale:1.0, y:0, duration:0.75, ease:"back.out(1.4)"}}, {title_start:.2f});'
    )

    # Thin golden story progress bar across the very top edge
    timeline_js.append(
        f'tl.fromTo("#progress_fill", {{scaleX:0}}, {{scaleX:1, duration:{total_dur:.2f}, ease:"none"}}, 0);'
    )

    html_doc = f"""<!doctype html>
<html lang="hi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width={width}, height={height}, initial-scale=1.0" />
  <title>{html.escape(script['title'])} — HyperFrames</title>
  <style>
    @font-face {{
      font-family: "NotoDevanagari";
      src: url("./fonts/NotoSansDevanagari-Regular.ttf") format("truetype");
      font-weight: 400;
      font-style: normal;
      font-display: block;
    }}
    @font-face {{
      font-family: "NotoDevanagari";
      src: url("./fonts/NotoSansDevanagari-Bold.ttf") format("truetype");
      font-weight: 700;
      font-style: normal;
      font-display: block;
    }}

    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }}

    html, body {{
      width: {width}px;
      height: {height}px;
      overflow: hidden;
      background: #0b1019;
      font-family: "NotoDevanagari", sans-serif;
    }}

    #root {{
      position: relative;
      width: {width}px;
      height: {height}px;
      overflow: hidden;
      background: #0b1019;
    }}

    .clip {{
      position: absolute;
      inset: 0;
      pointer-events: none;
    }}

    .scene-layer {{
      width: {width}px;
      height: {height}px;
      overflow: hidden;
    }}

    .scene-img {{
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      object-fit: cover;
      transform-origin: center center;
      will-change: transform;
    }}

    .vignette {{
      position: absolute;
      inset: 0;
      background: radial-gradient(ellipse at center, rgba(0,0,0,0) 56%, rgba(8,12,20,0.42) 100%);
    }}

    .magic-aura {{
      position: absolute;
      left: 38%;
      top: 14%;
      width: 560px;
      height: 560px;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(255,220,100,0.34) 0%, rgba(255,190,60,0.12) 42%, rgba(255,190,60,0) 72%);
      mix-blend-mode: screen;
    }}

    .particles-layer {{
      position: absolute;
      inset: 0;
      overflow: hidden;
    }}

    .particle {{
      position: absolute;
      border-radius: 50%;
      will-change: transform, opacity;
    }}

    .particle.star {{
      border-radius: 0;
    }}

    .particle.petal {{
      border-radius: 60% 40% 60% 40%;
      opacity: 0.85;
    }}

    .progress-track {{
      position: absolute;
      top: 0;
      left: 0;
      width: 100%;
      height: 6px;
      background: rgba(255,255,255,0.15);
      z-index: 90;
    }}

    #progress_fill {{
      width: 100%;
      height: 100%;
      transform-origin: left center;
      background: linear-gradient(90deg, #ffd452, #ff99c8, #60b2ff, #ffd452);
      box-shadow: 0 0 12px rgba(255,212,82,0.8);
    }}

    .chapter-badge {{
      inset: auto;
      top: 34px;
      left: 42px;
      display: inline-flex;
      align-items: center;
      gap: 14px;
      padding: 12px 28px;
      border-radius: 999px;
      background: rgba(14, 20, 34, 0.88);
      border: 2px solid rgba(255, 214, 102, 0.82);
      color: #fff4d2;
      font-size: 28px;
      font-weight: 700;
      box-shadow: 0 8px 28px rgba(0,0,0,0.45);
      opacity: 0;
    }}

    .chapter-dot {{
      width: 12px;
      height: 12px;
      border-radius: 50%;
      background: #ffd452;
      box-shadow: 0 0 12px #ffd452;
    }}

    .caption-wrap {{
      inset: auto;
      left: 0;
      right: 0;
      bottom: 48px;
      display: flex;
      justify-content: center;
      padding: 0 80px;
      opacity: 0;
    }}

    .caption-pill {{
      position: relative;
      display: inline-flex;
      flex-direction: column;
      align-items: center;
      min-width: 480px;
      max-width: 1620px;
      padding: 30px 48px 24px 48px;
      border-radius: 30px;
      background: rgba(12, 17, 29, 0.90);
      border: 3px solid #ffd452;
    }}

    .speaker-badge {{
      position: absolute;
      top: -26px;
      left: 34px;
      padding: 6px 26px;
      border-radius: 999px;
      color: #101521;
      font-size: 28px;
      font-weight: 700;
      line-height: 1.2;
      box-shadow: 0 4px 14px rgba(0,0,0,0.4);
    }}

    .caption-text {{
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      gap: 0 13px;
      font-size: 42px;
      font-weight: 700;
      line-height: 1.42;
      color: #ffffff;
      text-align: center;
      text-shadow: 0 3px 10px rgba(0,0,0,0.92);
    }}

    .kword {{
      display: inline-block;
      color: #f4f7fb;
      transform-origin: center center;
    }}

    .ending-overlay {{
      display: flex;
      align-items: center;
      justify-content: center;
      background: rgba(10, 14, 24, 0.62);
      opacity: 0;
    }}

    .ending-panel {{
      text-align: center;
      padding: 56px 96px 50px;
      border-radius: 44px;
      background: rgba(16, 22, 36, 0.84);
      border: 5px solid rgba(255, 212, 92, 0.94);
      box-shadow: 0 28px 80px rgba(0,0,0,0.65), 0 0 60px rgba(255,204,70,0.28);
    }}

    .ending-ornament {{
      color: #ffd452;
      font-size: 30px;
      letter-spacing: 14px;
      margin-bottom: 18px;
      text-shadow: 0 0 18px rgba(255,212,82,0.8);
    }}

    .ending-title {{
      font-size: 92px;
      font-weight: 700;
      line-height: 1.25;
      color: #ffe875;
      text-shadow: 0 0 28px rgba(255,196,46,0.65), 0 6px 18px rgba(0,0,0,0.85);
      margin-bottom: 22px;
    }}

    .ending-subtitle {{
      font-size: 38px;
      font-weight: 700;
      color: #fff8e7;
      text-shadow: 0 3px 12px rgba(0,0,0,0.85);
      margin-bottom: 28px;
    }}

    .ending-fin {{
      display: inline-block;
      padding: 10px 36px;
      border-radius: 999px;
      border: 2px solid rgba(255,196,112,0.65);
      color: #ffcf87;
      font-size: 30px;
      font-weight: 700;
      background: rgba(255,196,112,0.12);
    }}
  </style>
</head>
<body>
  <div id="root" data-composition-id="root" data-width="{width}" data-height="{height}" data-duration="{total_dur:.2f}">
    <audio id="master_audio" src="./assets/master_audio.wav" data-start="0" data-duration="{total_dur:.2f}" data-volume="1.0"></audio>

    <div class="progress-track">
      <div id="progress_fill"></div>
    </div>
{''.join(scene_html_parts)}
{''.join(chapter_html_parts)}
{''.join(captions_html_parts)}
{title_html}
  </div>

  <script src="{gsap_src}"></script>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    {chr(10) + '    '.join(timeline_js)}
    window.__timelines = window.__timelines || {{}};
    window.__timelines["root"] = tl;
  </script>
</body>
</html>
"""

    out_html = APP_DIR / "index.html"
    out_html.write_text(html_doc, encoding="utf-8")
    print(f"Generated HyperFrames project -> {out_html}")


if __name__ == "__main__":
    main()
