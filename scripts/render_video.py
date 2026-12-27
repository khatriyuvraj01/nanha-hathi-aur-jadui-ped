#!/usr/bin/env python3
"""Render animated 1080p 16:9 Hindi storybook video with Ken Burns, sparkles, Devanagari captions, and FFmpeg xfade."""

import json
import math
import random
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = ROOT / "story_script.json"
TIMINGS_PATH = ROOT / "audio" / "timings.json"
MASTER_AUDIO = ROOT / "audio" / "master_audio.wav"
CLIPS_DIR = ROOT / "output" / "clips"
FINAL_VIDEO = ROOT / "output" / "nanha_hathi_aur_jadui_ped_1080p.mp4"


def find_devanagari_font(bold: bool = True) -> str:
    candidates = (
        [
            "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSansDevanagariUI-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Bold.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
            "/usr/share/fonts/truetype/noto/NotoSansDevanagariUI-Regular.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            return path
    raise FileNotFoundError("No Devanagari font found! Install fonts-noto-core.")


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 0.5 - 0.5 * math.cos(math.pi * t)


def camera_crop_box(cam: str, p: float, img_w: int, img_h: int, out_ratio: float) -> tuple[float, float, float, float]:
    """Return floating-point (left, top, right, bottom) crop box for smooth subpixel Ken Burns motion."""
    e = ease_in_out(p)
    if cam == "tilt_down_zoom_in":
        zoom = 1.0 + 0.14 * e
        cx = 0.50
        cy = 0.43 + 0.09 * e
    elif cam == "pan_right_push_in":
        zoom = 1.06 + 0.10 * e
        cx = 0.46 + 0.08 * e
        cy = 0.50 - 0.02 * e
    elif cam == "tender_zoom_in":
        zoom = 1.02 + 0.15 * e
        cx = 0.50 + 0.03 * e
        cy = 0.50 + 0.04 * e
    elif cam == "lift_up_zoom_in":
        zoom = 1.05 + 0.11 * e
        cx = 0.50 + 0.03 * e
        cy = 0.55 - 0.09 * e
    elif cam == "magic_push_in":
        zoom = 1.03 + 0.16 * e
        cx = 0.51
        cy = 0.48 - 0.02 * e
    elif cam == "pull_out_family":
        zoom = 1.16 - 0.16 * e
        cx = 0.50
        cy = 0.49
    else:
        zoom = 1.0 + 0.10 * e
        cx = 0.50
        cy = 0.50

    crop_h = img_h / zoom
    crop_w = crop_h * out_ratio
    if crop_w > img_w:
        crop_w = img_w
        crop_h = crop_w / out_ratio

    left = cx * img_w - crop_w / 2.0
    top = cy * img_h - crop_h / 2.0
    left = max(0.0, min(img_w - crop_w, left))
    top = max(0.0, min(img_h - crop_h, top))
    return (left, top, left + crop_w, top + crop_h)


def make_particles(mode: str, seed: int, width: int, height: int) -> list[dict]:
    rng = random.Random(seed)
    count = {
        "sunbeams_butterflies": 28,
        "magic_gold": 48,
        "gentle_dust": 24,
        "happy_sparkles": 44,
        "golden_swirl": 58,
        "celebration_petals": 52,
    }.get(mode, 28)

    items = []
    for _ in range(count):
        items.append({
            "x": rng.uniform(0.04, 0.96) * width,
            "y": rng.uniform(0.04, 0.92) * height,
            "vx": rng.uniform(-16.0, 16.0),
            "vy": rng.uniform(-22.0, -5.0) if mode in ("magic_gold", "happy_sparkles", "golden_swirl") else rng.uniform(-8.0, 16.0),
            "r": rng.uniform(2.5, 7.5),
            "phase": rng.uniform(0.0, math.tau),
            "speed": rng.uniform(1.1, 2.8),
            "kind": rng.choice(["star", "glow", "glow"]) if "magic" in mode or "gold" in mode or "happy" in mode else rng.choice(["petal", "glow", "glow"]),
            "color": rng.choice([(255, 232, 130), (255, 200, 80), (255, 248, 210)])
            if mode != "celebration_petals"
            else rng.choice([(255, 195, 220), (255, 230, 130), (255, 150, 190), (255, 246, 215)]),
        })
    return items


def draw_particles(base_rgba: Image.Image, particles: list[dict], t: float, mode: str, width: int, height: int) -> None:
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for pt in particles:
        x = (pt["x"] + pt["vx"] * t + 14.0 * math.sin(t * 0.8 + pt["phase"])) % width
        y = (pt["y"] + pt["vy"] * t + 10.0 * math.cos(t * 0.65 + pt["phase"])) % height
        twinkle = 0.5 + 0.5 * math.sin(t * pt["speed"] * 2.2 + pt["phase"])
        alpha = int((45 + 150 * twinkle) * (0.85 if mode == "gentle_dust" else 1.0))
        r = pt["r"] * (0.75 + 0.5 * twinkle)
        col = pt["color"]

        if pt["kind"] == "star" and twinkle > 0.35:
            # 4-point twinkling star sparkle
            arm = r * 2.4
            draw.polygon([
                (x, y - arm), (x + r * 0.45, y - r * 0.45),
                (x + arm, y), (x + r * 0.45, y + r * 0.45),
                (x, y + arm), (x - r * 0.45, y + r * 0.45),
                (x - arm, y), (x - r * 0.45, y - r * 0.45),
            ], fill=(*col, alpha))
        elif pt["kind"] == "petal" and mode == "celebration_petals":
            draw.ellipse([x - r * 1.4, y - r * 0.7, x + r * 1.4, y + r * 0.7], fill=(*col, min(200, alpha)))
        else:
            draw.ellipse([x - r * 1.7, y - r * 1.7, x + r * 1.7, y + r * 1.7], fill=(*col, alpha // 4))
            draw.ellipse([x - r * 0.75, y - r * 0.75, x + r * 0.75, y + r * 0.75], fill=(255, 252, 232, alpha))

    base_rgba.alpha_composite(overlay)


def render_chapter_badge(text: str, font: ImageFont.FreeTypeFont, width: int, height: int) -> Image.Image:
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 26, 13
    x0, y0 = 44, 38
    x1, y1 = x0 + tw + pad_x * 2, y0 + th + pad_y * 2 + 4
    draw.rounded_rectangle([x0, y0, x1, y1], radius=24, fill=(18, 24, 38, 178), outline=(255, 214, 102, 185), width=2)
    draw.text((x0 + pad_x, y0 + pad_y - bbox[1]), text, font=font, fill=(255, 245, 210, 255))
    return layer


def render_subtitle_card(
    label: str,
    text: str,
    badge_color: list[int],
    label_font: ImageFont.FreeTypeFont,
    text_font: ImageFont.FreeTypeFont,
    width: int,
    height: int,
) -> Image.Image:
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    tb = draw.textbbox((0, 0), text, font=text_font)
    lb = draw.textbbox((0, 0), label, font=label_font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    lw, lh = lb[2] - lb[0], lb[3] - lb[1]

    pad_x, pad_y = 38, 20
    pill_w = max(tw + pad_x * 2, 420)
    pill_h = th + pad_y * 2 + 10
    px0 = (width - pill_w) // 2
    py1 = height - 56
    py0 = py1 - pill_h

    # Soft shadow behind subtitle pill
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    sdraw.rounded_rectangle([px0 + 3, py0 + 6, px0 + pill_w + 3, py1 + 6], radius=28, fill=(0, 0, 0, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(8))
    layer.alpha_composite(shadow)

    # Translucent dark glass pill
    bc = tuple(badge_color)
    draw.rounded_rectangle(
        [px0, py0, px0 + pill_w, py1],
        radius=28,
        fill=(14, 19, 32, 205),
        outline=(*bc, 210),
        width=3,
    )

    # Character speaker pill badge hovering on top-left corner of caption box
    bx0 = px0 + 28
    bw = lw + 36
    bh = lh + 16
    by0 = py0 - bh // 2 - 4
    draw.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=bh // 2, fill=(*bc, 245))
    draw.text((bx0 + 18, by0 + 7 - lb[1]), label, font=label_font, fill=(18, 22, 30, 255))

    # Crisp Hindi dialogue text with soft drop shadow
    tx = (width - tw) // 2
    ty = py0 + pad_y + 3 - tb[1]
    draw.text((tx + 2, ty + 2), text, font=text_font, fill=(0, 0, 0, 190))
    draw.text((tx, ty), text, font=text_font, fill=(255, 255, 255, 255))
    return layer


def render_title_card(
    title: str,
    subtitle: str,
    title_font: ImageFont.FreeTypeFont,
    sub_font: ImageFont.FreeTypeFont,
    end_font: ImageFont.FreeTypeFont,
    width: int,
    height: int,
) -> Image.Image:
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    # Warm cinematic backdrop tint
    bg = Image.new("RGBA", (width, height), (14, 18, 28, 138))
    layer.alpha_composite(bg)

    draw = ImageDraw.Draw(layer)
    tb = draw.textbbox((0, 0), title, font=title_font)
    sb = draw.textbbox((0, 0), subtitle, font=sub_font)
    eb = draw.textbbox((0, 0), "✦ समाप्त ✦", font=end_font)

    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    sw, sh = sb[2] - sb[0], sb[3] - sb[1]
    ew = eb[2] - eb[0]

    # Golden ornamental banner
    cy = height // 2 - 20
    panel_w = max(tw, sw) + 140
    panel_h = th + sh + 165
    x0, y0 = (width - panel_w) // 2, cy - panel_h // 2
    draw.rounded_rectangle(
        [x0, y0, x0 + panel_w, y0 + panel_h],
        radius=42,
        fill=(18, 24, 38, 192),
        outline=(255, 212, 92, 235),
        width=5,
    )

    tx = (width - tw) // 2
    ty = y0 + 54 - tb[1]
    # Soft gold glow shadow
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.text((tx, ty), title, font=title_font, fill=(255, 190, 40, 220))
    glow = glow.filter(ImageFilter.GaussianBlur(10))
    layer.alpha_composite(glow)

    draw = ImageDraw.Draw(layer)
    draw.text((tx + 3, ty + 4), title, font=title_font, fill=(0, 0, 0, 200))
    draw.text((tx, ty), title, font=title_font, fill=(255, 232, 118, 255))

    sx = (width - sw) // 2
    sy = y0 + 68 + th + 18 - sb[1]
    draw.text((sx + 2, sy + 2), subtitle, font=sub_font, fill=(0, 0, 0, 180))
    draw.text((sx, sy), subtitle, font=sub_font, fill=(255, 250, 238, 255))

    ex = (width - ew) // 2
    ey = sy + sh + 34 - eb[1]
    draw.text((ex, ey), "✦ समाप्त ✦", font=end_font, fill=(255, 196, 112, 255))
    return layer


def scale_alpha(img: Image.Image, factor: float) -> Image.Image:
    if factor >= 0.999:
        return img
    if factor <= 0.001:
        return Image.new("RGBA", img.size, (0, 0, 0, 0))
    r, g, b, a = img.split()
    a = a.point(lambda px: int(px * factor))
    return Image.merge("RGBA", (r, g, b, a))


def render_scene_clip(
    scene: dict,
    scene_idx: int,
    num_scenes: int,
    scene_timings: list[dict],
    script: dict,
    fonts: dict,
    out_mp4: Path,
) -> float:
    width = int(script["width"])
    height = int(script["height"])
    fps = int(script["fps"])
    scene_dur = float(script["scene_duration"])
    trans_dur = float(script["transition_duration"])
    half_t = trans_dur / 2.0

    # Global start/end times for this clip so midpoints of 0.8s crossfades fall exactly at 10, 20, 30, 40, 50s
    global_start = 0.0 if scene_idx == 0 else scene_idx * scene_dur - half_t
    global_end = num_scenes * scene_dur if scene_idx == num_scenes - 1 else (scene_idx + 1) * scene_dur + half_t
    clip_dur = global_end - global_start
    total_frames = int(round(clip_dur * fps))

    img_path = ROOT / scene["image"]
    src = Image.open(img_path).convert("RGB")
    # Upscale source once so subpixel crop stays razor-sharp
    src_w = int(width * 1.25)
    src_h = int(height * 1.25)
    src = src.resize((src_w, src_h), Image.Resampling.LANCZOS)
    out_ratio = width / height

    particles = make_particles(scene["particles"], seed=100 + scene["id"] * 17, width=width, height=height)
    chapter_img = render_chapter_badge(f"दृश्य {scene['id']} • {scene['title']}", fonts["chapter"], width, height)

    sub_cards = []
    for item in scene_timings:
        card = render_subtitle_card(
            item["label"],
            item["text"],
            item["badge_color"],
            fonts["label"],
            fonts["subtitle"],
            width,
            height,
        )
        sub_cards.append((item["start"], item["end"], card))

    is_last = scene_idx == num_scenes - 1
    title_card = (
        render_title_card(script["title"], script["subtitle"], fonts["title"], fonts["sub_title"], fonts["end"], width, height)
        if is_last
        else None
    )

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}",
        "-r", str(fps),
        "-i", "-",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "17",
        "-pix_fmt", "yuv420p",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    print(f"Rendering Scene {scene['id']} ({scene['title']}): {clip_dur:.2f}s ({total_frames} frames) -> {out_mp4.name}")
    for f_idx in range(total_frames):
        local_t = f_idx / fps
        global_t = global_start + local_t
        p = local_t / max(clip_dur, 1e-4)

        box = camera_crop_box(scene["camera"], p, src_w, src_h, out_ratio)
        frame_rgb = src.transform((width, height), Image.Transform.EXTENT, box, Image.Resampling.BICUBIC)
        frame = frame_rgb.convert("RGBA")

        # Dynamic magical floating sparkles / petals
        draw_particles(frame, particles, global_t, scene["particles"], width, height)

        # Brief chapter pill at top-left during first 2.8s of scene slot
        slot_t = global_t - scene_idx * scene_dur
        if 0.0 <= slot_t <= 2.9:
            alpha = min(1.0, slot_t / 0.35) if slot_t < 0.35 else (min(1.0, (2.9 - slot_t) / 0.45) if slot_t > 2.45 else 1.0)
            frame.alpha_composite(scale_alpha(chapter_img, alpha))

        title_start_t = num_scenes * scene_dur - 2.6

        # Synced Hindi subtitle card (fade out gracefully before ending title card)
        for s_start, s_end, card in sub_cards:
            if is_last and s_start >= num_scenes * scene_dur - 6.0:
                effective_end = min(s_end, title_start_t - 0.1)
            else:
                effective_end = s_end
            if s_start - 0.15 <= global_t <= effective_end + 0.35:
                if global_t < s_start + 0.08:
                    alpha = (global_t - (s_start - 0.15)) / 0.23
                elif global_t > effective_end + 0.10:
                    alpha = (effective_end + 0.35 - global_t) / 0.25
                else:
                    alpha = 1.0
                if alpha > 0.01:
                    frame.alpha_composite(scale_alpha(card, max(0.0, min(1.0, alpha))))

        # Ending title card overlay for the final 2.6 seconds of Scene 6
        if is_last and title_card is not None and global_t >= title_start_t:
            t_in = global_t - title_start_t
            alpha = ease_in_out(min(1.0, t_in / 0.65))
            frame.alpha_composite(scale_alpha(title_card, alpha))

        # Subtle opening fade-in on Scene 1 (0.5s) and gentle ending fade-out on Scene 6 (0.45s)
        if scene_idx == 0 and local_t < 0.5:
            fade = ease_in_out(local_t / 0.5)
            arr = (np.asarray(frame.convert("RGB"), dtype=np.float32) * fade).astype(np.uint8)
            proc.stdin.write(arr.tobytes())
        else:
            proc.stdin.write(frame.convert("RGB").tobytes())

    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"FFmpeg failed encoding {out_mp4} with exit code {ret}")
    return clip_dur


def main() -> None:
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    FINAL_VIDEO.parent.mkdir(parents=True, exist_ok=True)

    script = json.loads(SCRIPT_PATH.read_text(encoding="utf-8"))
    timings = json.loads(TIMINGS_PATH.read_text(encoding="utf-8"))
    bold_font = find_devanagari_font(bold=True)
    print(f"Using Devanagari font: {bold_font}")

    fonts = {
        "chapter": ImageFont.truetype(bold_font, 28),
        "label": ImageFont.truetype(bold_font, 24),
        "subtitle": ImageFont.truetype(bold_font, 40),
        "title": ImageFont.truetype(bold_font, 86),
        "sub_title": ImageFont.truetype(bold_font, 36),
        "end": ImageFont.truetype(bold_font, 32),
    }

    scenes = script["scenes"]
    trans_dur = float(script["transition_duration"])
    clip_paths = []
    clip_durs = []

    for idx, scene in enumerate(scenes):
        out_mp4 = CLIPS_DIR / f"scene_{scene['id']}.mp4"
        scene_timings = [t for t in timings if t["scene_id"] == scene["id"]]
        dur = render_scene_clip(scene, idx, len(scenes), scene_timings, script, fonts, out_mp4)
        clip_paths.append(out_mp4)
        clip_durs.append(dur)

    # Concatenate all 6 clips with smooth FFmpeg xfade cinematic crossfades
    print("Joining all 6 scenes with cinematic crossfade transitions and mixing 60s master audio...")
    inputs = []
    for cp in clip_paths:
        inputs.extend(["-i", str(cp)])
    inputs.extend(["-i", str(MASTER_AUDIO)])

    filter_parts = []
    cur_label = "[0:v]"
    cumulative = clip_durs[0]
    transitions = ["fade", "fade", "smoothleft", "fade", "fade"]
    for i in range(1, len(clip_paths)):
        offset = cumulative - trans_dur
        out_label = f"[v{i}]"
        trans = transitions[(i - 1) % len(transitions)]
        filter_parts.append(
            f"{cur_label}[{i}:v]xfade=transition={trans}:duration={trans_dur:.2f}:offset={offset:.3f}{out_label}"
        )
        cur_label = out_label
        cumulative = offset + clip_durs[i]

    filter_complex = ";".join(filter_parts)
    audio_idx = len(clip_paths)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        *inputs,
        "-filter_complex", filter_complex,
        "-map", cur_label,
        "-map", f"{audio_idx}:a",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "19",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        str(FINAL_VIDEO),
    ]
    subprocess.run(cmd, check=True)
    size_mb = FINAL_VIDEO.stat().st_size / (1024 * 1024)
    print(f"SUCCESS! Rendered final video: {FINAL_VIDEO} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
