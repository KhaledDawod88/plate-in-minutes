#!/usr/bin/env python3
"""Build a vertical Arabic cooking-channel short video (1080x1920 MP4).

Input:  data/recipes.json + openly licensed photos in assets/<slug>/ (see
        src/fetch_assets.py) + optional assets/music.mp3.
Output: out/<slug>.mp4          the video (H.264 + AAC)
        out/<slug>-poster.jpg   a thumbnail frame
        out/<slug>-youtube-description.txt   ready Arabic description + credits

Design: real food photography with slow Ken Burns motion (alternating pan
direction), text rendered with Pillow (proper Arabic shaping and RTL via
libraqm), Aref Ruqaa calligraphic font for titles with an animated
right-to-left "live writing" wipe (the fully shaped title is masked, never
cut per character, so letters always stay joined), Tajawal for body,
crossfades between scenes and a CC music bed. No personal byline anywhere.

Needs: Python 3 + Pillow (with raqm, which is standard) + ffmpeg on PATH.
No accounts, no API keys.

Usage:
  python src/build_video.py --index 0
"""
import argparse
import json
import os
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, FPS = 1080, 1920, 30
XFADE = 0.6

# scene durations in seconds: hook, ingredients, each step, outro
D_HOOK, D_INGR, D_STEP, D_OUTRO = 4.5, 6.0, 6.0, 5.0

TITLE_FONTS = [
    os.path.join("assets", "fonts", "ArefRuqaa-Bold.ttf"),
    os.path.join("assets", "fonts", "ArefRuqaa-Regular.ttf"),
    os.path.join("assets", "fonts", "Jomhuria-Regular.ttf"),
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
BODY_FONTS = [
    os.path.join("assets", "fonts", "Tajawal-Bold.ttf"),
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]

AR = {"direction": "rtl", "language": "ar"}
ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"


def find_font(candidates):
    for f in candidates:
        p = f if os.path.isabs(f) else os.path.join(ROOT, f)
        if os.path.exists(p):
            return p
    return None


def load_pil():
    try:
        from PIL import Image, ImageDraw, ImageFont
        return Image, ImageDraw, ImageFont
    except ImportError:
        raise SystemExit("Pillow is required for Arabic text rendering: "
                         "pip install Pillow")


def text_width(font, text):
    return font.getlength(text, **AR)


def wrap_ar(text, font, max_w):
    words = text.split()
    lines, cur = [], ""
    for word in words:
        trial = (cur + " " + word).strip()
        if text_width(font, trial) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_rtl_center(draw, cx, y, text, font, fill, stroke=0):
    draw.text((cx, y), text, font=font, fill=fill, anchor="ma",
              stroke_width=stroke, stroke_fill=(0, 0, 0, 210), **AR)


def draw_rtl_lines_center(draw, cx, y, lines, font, fill, line_h, stroke=0):
    for i, line in enumerate(lines):
        draw_rtl_center(draw, cx, y + i * line_h, line, font, fill, stroke)


def draw_badge(draw, cx, y, text, font, pad_x=34, pad_y=14):
    tw = text_width(font, text)
    th = font.size * 1.3
    x0, y0 = cx - tw / 2 - pad_x, y - pad_y
    x1, y1 = cx + tw / 2 + pad_x, y + th + pad_y
    draw.rounded_rectangle([x0, y0, x1, y1], radius=(y1 - y0) / 2,
                           fill=(255, 255, 255, 235))
    draw.text((cx, y), text, font=font, fill=(20, 20, 20, 255), anchor="ma", **AR)
    return y1


def gradient_overlay():
    """Full-frame RGBA: slight overall dim plus a dark ramp at the bottom,
    so centered text stays readable over busy photos."""
    Image, _, _ = load_pil()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    px = img.load()
    for y in range(H):
        t = y / (H - 1.0)
        a = 45 + (0 if t < 0.35 else int(193 * (((t - 0.35) / 0.65) ** 1.4)))
        for x in range(W):
            px[x, y] = (0, 0, 0, a)
    return img


SAFE_BOTTOM = int(H * 0.85)   # block bottoms stay above the Shorts UI


def render_scene_layers(kind, recipe, step_i, fonts):
    """Returns (static_img, text_img) for a scene.

    static_img: gradient + panels (fades in/out with the scene).
    text_img:   ALL on-screen text, fully shaped, for the live-writing
                reveal (masked as one layer, never cut per character).
    Every block is anchored to the bottom area, above the Shorts UI rail.
    """
    Image, ImageDraw, ImageFont = load_pil()
    title_font_path, body_font_path = fonts
    static_img = gradient_overlay()
    sd = ImageDraw.Draw(static_img)
    text_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(text_img)
    cx = W // 2
    white = (255, 255, 255, 255)

    if kind == "hook":
        f_hook = ImageFont.truetype(body_font_path, 48)
        f_badge = ImageFont.truetype(body_font_path, 46)
        f_title = ImageFont.truetype(title_font_path, 160)
        lines = wrap_ar(recipe["title"], f_title, 960)
        hook_h = int(48 * 1.5)
        badge_h = int(46 * 1.3 + 28)
        title_h = len(lines) * 172
        total = hook_h + 22 + badge_h + 36 + title_h
        y = SAFE_BOTTOM - total
        draw_rtl_center(td, cx, y, recipe["hook"], f_hook, white, 3)
        badge = "%s  •  %s" % (recipe["time"], recipe["kcal"])
        draw_badge(td, cx, y + hook_h + 22, badge, f_badge)
        draw_rtl_lines_center(td, cx, y + hook_h + 22 + badge_h + 36,
                              lines, f_title, white, 172, 5)

    elif kind == "ingredients":
        f_head = ImageFont.truetype(title_font_path, 100)
        f_item = ImageFont.truetype(body_font_path, 56)
        n = len(recipe["ingredients"])
        head_h = int(100 * 1.35)
        panel_h = 94 * n + 48
        panel_bottom = SAFE_BOTTOM
        panel_top = panel_bottom - panel_h
        y_head = panel_top - 28 - head_h
        sd.rounded_rectangle([int(W * 0.055), panel_top, int(W * 0.945),
                              panel_bottom], radius=42, fill=(0, 0, 0, 190))
        draw_rtl_center(td, cx, y_head, "المقادير", f_head, white, 4)
        y = panel_top + 42
        for item in recipe["ingredients"]:
            td.text((int(W * 0.90), y), "• " + item, font=f_item, fill=white,
                    anchor="ra", stroke_width=2,
                    stroke_fill=(0, 0, 0, 220), **AR)
            y += 94

    elif kind == "step":
        f_chip = ImageFont.truetype(body_font_path, 46)
        f_step = ImageFont.truetype(body_font_path, 68)
        label = "خطوة " + "".join(ARABIC_DIGITS[int(d)] for d in str(step_i))
        lines = wrap_ar(recipe["steps"][step_i - 1], f_step, 880)
        badge_h = int(46 * 1.3 + 28)
        block = badge_h + 34 + len(lines) * 92
        y_badge = int(H * 0.83) - block
        draw_badge(td, int(W * 0.72), y_badge, label, f_chip)
        draw_rtl_lines_center(td, cx, y_badge + badge_h + 34, lines,
                              f_step, white, 92, 4)

    elif kind == "outro":
        f_big = ImageFont.truetype(title_font_path, 104)
        f_chip = ImageFont.truetype(body_font_path, 46)
        big_h = int(104 * 1.35)
        badge_h = int(46 * 1.3 + 28)
        block = big_h + 32 + badge_h
        y_big = SAFE_BOTTOM - block
        draw_rtl_center(td, cx, y_big, "وصفة جديدة كل يوم", f_big, white, 4)
        draw_badge(td, cx, y_big + big_h + 32, "تابعنا لوصفة بكرة", f_chip)

    return static_img, text_img


def render_reveal_frames(layer_full, tmp, name, dur, start=0.35, reveal=1.8,
                         fade_out=0.45):
    """Pre-render the 'live writing' wipe of a full-frame text layer as a
    PNG sequence.

    Right-to-left wipe with a feathered edge and a soft glow dot at the
    writing front, then a fade-out at the scene end. Returns
    (glob_pattern, x, y) or None.
    """
    Image, ImageDraw, _ = load_pil()
    bbox = layer_full.getbbox()
    if not bbox:
        return None
    pad = 16
    x0 = max(0, bbox[0] - pad)
    y0 = max(0, bbox[1] - pad)
    x1 = min(W, bbox[2] + pad)
    y1 = min(H, bbox[3] + pad)
    layer = layer_full.crop((x0, y0, x1, y1))
    w2, h2 = layer.size
    base_alpha = layer.split()[3]
    n = int(round(dur * FPS))
    s0 = int(round(start * FPS))
    s1 = min(n - 1, int(round((start + reveal) * FPS)))
    f_out = n - int(round(fade_out * FPS))
    mid_y = h2 // 2
    pattern = os.path.join(tmp, "%s-%%04d.png" % name)
    transparent = Image.new("RGBA", (w2, h2), (0, 0, 0, 0))
    black = Image.new("L", (w2, h2), 0)
    for f in range(n):
        if f < s0:
            transparent.save(pattern % f)
            continue
        if f < s1:
            p = (f - s0) / float(max(1, s1 - s0))
            front = int(w2 * p)
            mask = Image.new("L", (w2, h2), 0)
            md = ImageDraw.Draw(mask)
            if front > 0:
                md.rectangle([w2 - front, 0, w2, h2], fill=255)
            feather = 22
            fx = w2 - front
            for i in range(feather):
                a = int(255 * (1 - (i + 1) / (feather + 1)))
                md.line([(fx - 1 - i, 0), (fx - 1 - i, h2)], fill=a)
            frame = layer.copy()
            frame.putalpha(Image.composite(base_alpha, black, mask))
            fd = ImageDraw.Draw(frame)
            cx_dot = max(6, fx - 4)
            fd.ellipse([cx_dot - 18, mid_y - 18, cx_dot + 18, mid_y + 18],
                       fill=(255, 255, 235, 55))
            fd.ellipse([cx_dot - 7, mid_y - 7, cx_dot + 7, mid_y + 7],
                       fill=(255, 255, 240, 200))
        else:
            frame = layer
        if f >= f_out:
            k = 1 - (f - f_out) / float(max(1, n - 1 - f_out))
            frame = frame.copy()
            frame.putalpha(frame.split()[3].point(lambda v: int(v * k)))
        frame.save(pattern % f)
    return pattern, x0, y0

def crop_width(photo):
    try:
        from PIL import Image
        with Image.open(photo) as im:
            w, h = im.size
        return min(w, h * 9.0 / 16.0)
    except Exception:
        return 1e9


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        tail = "\n".join((p.stderr or "").splitlines()[-12:])
        raise RuntimeError("ffmpeg failed:\n" + tail)


def make_segment(photo, overlay_png, dur, zoom_in, out_path, reveal=None):
    """Photo with a slow diagonal drift; the PIL overlay fades in and out.

    `reveal` is an optional (glob_pattern, x, y) PNG sequence overlaid as-is
    (the animated title writing reveal).
    """
    frames = int(dur * FPS)
    if zoom_in:
        x_expr = "(in_w-%d)*n/%d" % (W, frames)
    else:
        x_expr = "(in_w-%d)*(1-n/%d)" % (W, frames)
    y_expr = "(in_h-%d)/2" % H
    if crop_width(photo) >= 950:
        base = ("[0:v]scale=%d:%d:force_original_aspect_ratio=increase:force_divisible_by=2,"
                "crop=%d:%d:x='%s':y='%s',"
                "eq=saturation=1.12:contrast=1.03,vignette=angle=PI/5[zp]"
                % (int(W * 1.15), int(H * 1.15), W, H, x_expr, y_expr))
    else:
        base = ("[0:v]split[pa][pb];"
                "[pa]scale=%d:%d:force_original_aspect_ratio=increase:force_divisible_by=2,"
                "crop=%d:%d:x='%s':y='%s',boxblur=22:2,"
                "eq=brightness=-0.07:saturation=1.15[bg];"
                "[pb]scale=%d:-2[fg];"
                "[bg][fg]overlay=(W-w)/2:(H-h)/2,"
                "eq=saturation=1.08:contrast=1.02,vignette=angle=PI/5[zp]"
                % (int(W * 1.15), int(H * 1.15), W, H, x_expr, y_expr, W - 80))
    fc = [base,
          "[1:v]format=rgba,fade=t=in:st=0:d=0.4:alpha=1,"
          "fade=t=out:st=%.2f:d=0.4:alpha=1[ovr]" % (dur - 0.4),
          "[zp][ovr]overlay=0:0:format=auto[v1]"]
    cmd = ["ffmpeg", "-y",
           "-loop", "1", "-framerate", str(FPS), "-i", photo,
           "-loop", "1", "-framerate", str(FPS), "-i", overlay_png]
    last = "v1"
    if reveal:
        pattern, rx, ry = reveal
        cmd += ["-framerate", str(FPS), "-i", pattern]
        fc.append("[2:v]format=rgba[rv]")
        fc.append("[%s][rv]overlay=%d:%d:format=auto[v]" % (last, rx, ry))
        last = "v"
    cmd += ["-filter_complex", ";".join(fc),
            "-map", "[%s]" % last, "-t", str(dur), "-r", str(FPS),
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18",
            "-pix_fmt", "yuv420p", out_path]
    run(cmd)


def build(recipe, out_dir):
    slug_src = recipe.get("slug") or recipe["title"]
    slug = "".join(c.lower() if c.isalnum() else "-" for c in slug_src).strip("-")
    folder = os.path.join(ROOT, "assets", slug)
    photos = sorted(os.path.join(folder, f) for f in os.listdir(folder)
                    if f.startswith("photo-")) if os.path.isdir(folder) else []
    if len(photos) < 6:
        raise SystemExit("need 6 photos in %s (run: python src/fetch_assets.py "
                         "--index N) - found %d" % (folder, len(photos)))
    title_font = find_font(TITLE_FONTS)
    body_font = find_font(BODY_FONTS)
    if not title_font or not body_font:
        raise SystemExit("no Arabic font found; run: python src/fetch_assets.py --font")
    os.makedirs(out_dir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="plate-")

    n_steps = len(recipe["steps"])
    durs = [D_HOOK, D_INGR] + [D_STEP] * n_steps + [D_OUTRO]
    kinds = ["hook", "ingredients"] + ["step"] * n_steps + ["outro"]
    segments = []
    for i, (kind, dur) in enumerate(zip(kinds, durs)):
        ov = os.path.join(tmp, "overlay-%d.png" % i)
        static_img, text_img = render_scene_layers(
            kind, recipe, i - 1 if kind == "step" else 0,
            (title_font, body_font))
        static_img.save(ov)
        reveal = render_reveal_frames(
            text_img, tmp, "reveal-%d" % i, dur,
            reveal=2.0 if kind == "hook" else 1.6)
        seg = os.path.join(tmp, "seg-%d.mp4" % i)
        make_segment(photos[i % len(photos)], ov, dur, zoom_in=(i % 2 == 0),
                     out_path=seg, reveal=reveal)
        segments.append(seg)

    total = sum(durs) - XFADE * (len(segments) - 1)
    cmd = ["ffmpeg", "-y"]
    for s in segments:
        cmd += ["-i", s]
    music = os.path.join(ROOT, "assets", "music.mp3")
    have_music = os.path.exists(music)
    if have_music:
        cmd += ["-i", music]
    parts, prev = [], "0:v"
    offset = durs[0] - XFADE
    for k in range(1, len(segments)):
        label = "x%d" % k
        parts.append("[%s][%d:v]xfade=transition=fade:duration=%.2f:offset=%.2f[%s]"
                     % (prev, k, XFADE, offset, label))
        prev = label
        offset += durs[k] - XFADE
    if have_music:
        mi = len(segments)
        parts.append("[%d:a]atrim=0:%.2f,volume=0.85,loudnorm=I=-16:TP=-1.5:LRA=11,"
                     "afade=t=in:st=0:d=1,afade=t=out:st=%.2f:d=1.5[a]"
                     % (mi, total, total - 1.5))
    cmd += ["-filter_complex", ";".join(parts), "-map", "[%s]" % prev]
    if have_music:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
    out_mp4 = os.path.join(out_dir, slug + ".mp4")
    cmd += ["-t", "%.2f" % total, "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "18", "-pix_fmt", "yuv420p", out_mp4]
    run(cmd)

    poster = os.path.join(out_dir, slug + "-poster.jpg")
    run(["ffmpeg", "-y", "-ss", "2", "-i", out_mp4, "-frames:v", "1", "-q:v", "2", poster])
    write_description(recipe, os.path.join(out_dir, slug + "-youtube-description.txt"))
    print("video: %s (%.1fs)" % (out_mp4, total))
    return out_mp4


def write_description(recipe, path):
    credits = []
    cpath = os.path.join(ROOT, "assets", "credits.json")
    if os.path.exists(cpath):
        with open(cpath, encoding="utf-8") as f:
            credits = json.load(f)
    lines = [
        "%s في %s. %s." % (recipe["title"], recipe["time"], recipe["hook"]),
        "",
        "المقادير:",
    ]
    lines += ["- " + i for i in recipe["ingredients"]]
    lines += ["", "الخطوات:"]
    ar_nums = "٠١٢٣٤٥٦٧٨٩"
    lines += ["%s. %s" % ("".join(ar_nums[int(d)] for d in str(n)), s)
              for n, s in enumerate(recipe["steps"], 1)]
    lines += ["", "السعرات الحرارية تقديرية للحصة الواحدة وليست نصيحة طبية.",
              "", "الوسائط المستخدمة في الفيديو (مرخّصة برخص مفتوحة):"]
    for c in credits:
        if c.get("kind") == "music":
            lines.append("الموسيقى: \"%s\" - %s (%s %s)" % (
                c.get("title"), c.get("creator"), (c.get("license") or "").upper(),
                c.get("license_url") or ""))
    photo_creators = sorted({(c.get("creator") or "Unknown") for c in credits
                             if c.get("kind") == "photo"})
    if photo_creators:
        lines.append("الصور: " + "، ".join(photo_creators)
                     + " (الروابط والتراخيص بالتفصيل في ملف SOURCES.md)")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", type=int, required=True)
    ap.add_argument("--out", default=os.path.join(ROOT, "out"))
    args = ap.parse_args()
    with open(os.path.join(ROOT, "data", "recipes.json"), encoding="utf-8") as f:
        recipes = json.load(f)
    build(recipes[args.index], args.out)


if __name__ == "__main__":
    main()
