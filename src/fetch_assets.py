#!/usr/bin/env python3
"""Fetch openly licensed food photos (and optional music) for Plate in Minutes.

Sources (no API keys, no accounts):
  - Photos: Openverse (https://api.openverse.org), which indexes CC-licensed and
    public-domain images from Flickr, StockSnap, Nappy and others.
  - Music:  Openverse audio (Jamendo / FreeSound), CC licensed.

Every downloaded asset is recorded in assets/credits.json and SOURCES.md so the
license and attribution travel with the project. Only licenses that allow
commercial use and modification are accepted (CC0, PDM, CC-BY, CC-BY-SA).

Usage:
  python src/fetch_assets.py --all            # photos for every recipe
  python src/fetch_assets.py --index 0        # photos for one recipe
  python src/fetch_assets.py --music          # one CC music track -> assets/music.mp3
  python src/fetch_assets.py --font           # Poppins (OFL) -> assets/fonts/
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECIPES = os.path.join(ROOT, "data", "recipes.json")
ASSETS = os.path.join(ROOT, "assets")
CREDITS = os.path.join(ASSETS, "credits.json")
SOURCES_MD = os.path.join(ROOT, "SOURCES.md")

OV_IMAGES = "https://api.openverse.org/v1/images/"
OV_AUDIO = "https://api.openverse.org/v1/audio/"
UA = {"User-Agent": "plate-in-minutes/2.0 (personal cooking-video project)"}

FONT_FILES = {
    # Calligraphic display font for titles (animated writing reveal), a
    # fallback display face, and the body font. All SIL Open Font License
    # 1.1, from the google/fonts repo.
    "ArefRuqaa-Bold.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/arefruqaa/ArefRuqaa-Bold.ttf",
    "ArefRuqaa-Regular.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/arefruqaa/ArefRuqaa-Regular.ttf",
    "Jomhuria-Regular.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/jomhuria/Jomhuria-Regular.ttf",
    "Tajawal-Bold.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/tajawal/Tajawal-Bold.ttf",
}


def recipe_slug(recipe):
    if recipe.get("slug"):
        return recipe["slug"]
    return slug(recipe["title"])


def slug(title):
    return "".join(c.lower() if c.isalnum() else "-" for c in title).strip("-")


def http_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def commons_thumb(url, width=1920):
    """Rewrite a Wikimedia Commons original URL to its scaled thumbnail URL.

    Wikimedia rate-limits original-file downloads; the thumb service is the
    documented way to fetch images at a given width.
    """
    marker = "/wikipedia/commons/"
    if marker not in url or "/thumb/" in url:
        return url
    base, rest = url.split(marker, 1)  # rest = <h1>/<h2>/<filename>
    fn = urllib.parse.unquote(rest.rsplit("/", 1)[1])
    low = fn.lower()
    if not low.endswith((".jpg", ".jpeg", ".png", ".gif")):
        return None  # thumb naming differs for tiff/svg/webp; skip these
    return "%s%sthumb/%s/%dpx-%s" % (base, marker, rest, width, urllib.parse.quote(fn))


def http_get(url, dest, min_bytes=20000):
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            if len(data) < min_bytes:
                raise ValueError("suspiciously small download (%d bytes)" % len(data))
            with open(dest, "wb") as f:
                f.write(data)
            time.sleep(1.2)  # be polite to free CDNs
            return len(data)
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 429:
                time.sleep(12 * (attempt + 1))
                continue
            raise
    raise last


def load_credits():
    if os.path.exists(CREDITS):
        with open(CREDITS, encoding="utf-8") as f:
            return json.load(f)
    return []


def save_credits(credits):
    os.makedirs(ASSETS, exist_ok=True)
    with open(CREDITS, "w", encoding="utf-8") as f:
        json.dump(credits, f, indent=2, ensure_ascii=False)
    lines = [
        "# Asset sources and licenses",
        "",
        "Every photo and audio file under `assets/` was downloaded from an openly",
        "licensed source. The videos this project builds are derivatives of these",
        "assets, so keep this attribution with anything you publish (for example in",
        "the YouTube description; `src/build_video.py` writes a ready-made",
        "description file including these credits).",
        "",
        "| File | Title | Creator | License | Source page |",
        "| ---- | ----- | ------- | ------- | ----------- |",
    ]
    for c in credits:
        lines.append("| %s | %s | %s | [%s](%s) | %s |" % (
            c.get("file", ""), (c.get("title") or "Untitled").replace("|", "-"),
            (c.get("creator") or "Unknown").replace("|", "-"),
            c.get("license", "").upper(), c.get("license_url", ""),
            c.get("source_page", "")))
    lines.append("")
    lines.append("Fonts: Aref Ruqaa by Khaled Hosny (titles), Jomhuria by")
    lines.append("Boubkar Aarab (fallback titles), Tajawal by Boutros (body).")
    lines.append("All SIL Open Font License 1.1, via")
    lines.append("https://github.com/google/fonts (ofl/arefruqaa, ofl/jomhuria, ofl/tajawal)")
    lines.append("")
    with open(SOURCES_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def search_photos(query, tall_first=True):
    """Return candidate photo dicts for a query, best license/size first."""
    found = []
    aspects = ["tall", "square", "wide"] if tall_first else ["square", "wide", "tall"]
    for aspect in aspects:
        params = {
            "q": query,
            "license_type": "commercial",  # CC0, PDM, CC-BY, CC-BY-SA (no ND/NC)
            "source": "wikimedia",  # full-resolution originals; other providers
                                    # serve previews too small for a 9:16 crop
            "aspect_ratio": aspect,
            "per_page": "20",
            "page": "1",
        }
        url = OV_IMAGES + "?" + urllib.parse.urlencode(params)
        try:
            data = http_json(url)
        except Exception as e:
            print("  search failed (%s): %s" % (aspect, e))
            continue
        for r in data.get("results", []):
            w = r.get("width") or 0
            h = r.get("height") or 0
            if w and h and (w < 1100 or h < 1100):
                continue
            if not r.get("url"):
                continue
            found.append(r)
        if len(found) >= 4:
            break
    # biggest first so Ken Burns zoom stays sharp
    found.sort(key=lambda r: (r.get("width") or 0) * (r.get("height") or 0), reverse=True)
    return found


def photo_ok(path, min_crop_w=1000):
    """True if the 9:16 crop out of this image stays reasonably sharp.

    Uses PIL when available; without it the check is skipped.
    """
    try:
        from PIL import Image
    except ImportError:
        return True
    try:
        with Image.open(path) as im:
            w, h = im.size
    except Exception:
        return False
    crop_w = min(w, h * 9.0 / 16.0)
    return crop_w >= min_crop_w


def fetch_recipe_photos(recipe, count=6):
    folder = os.path.join(ASSETS, recipe_slug(recipe))
    os.makedirs(folder, exist_ok=True)
    credits = load_credits()
    have = {c["file"] for c in credits}
    got = 0
    used_urls = set()
    for query in recipe["photo_queries"]:
        if got >= count:
            break
        for r in search_photos(query):
            if got >= count:
                break
            if r["url"] in used_urls:
                continue
            dl_url = commons_thumb(r["url"])
            if dl_url is None:
                continue  # unsupported commons format
            dest = os.path.join(folder, "photo-%d.jpg" % (got + 1))
            rel = os.path.relpath(dest, ROOT)
            if rel in have and os.path.exists(dest):
                got += 1
                continue
            try:
                http_get(dl_url, dest)
            except Exception as e:
                print("  download failed: %s" % e)
                continue
            if not photo_ok(dest):
                os.remove(dest)
                print("  skipped (too small for a sharp 9:16 crop)")
                continue
            used_urls.add(r["url"])
            credits = [c for c in credits if c.get("file") != rel]
            credits.append({
                "file": rel,
                "kind": "photo",
                "title": r.get("title") or "Untitled",
                "creator": r.get("creator") or "Unknown",
                "license": r.get("license", ""),
                "license_url": r.get("license_url", ""),
                "source_page": r.get("foreign_landing_url") or r.get("url", ""),
                "provider": r.get("provider", ""),
                "query": query,
            })
            have.add(rel)
            got += 1
            print("  photo-%d <- %s (%s, %s)" % (got, r.get("foreign_landing_url") or r["url"],
                                                 r.get("license", "?"), r.get("creator") or "?"))
    save_credits(credits)
    print("%s: %d photos in %s" % (recipe["title"], got, folder))
    return got


def fetch_music(query="upbeat acoustic"):
    params = {"q": query, "license_type": "commercial", "per_page": "10"}
    data = http_json(OV_AUDIO + "?" + urllib.parse.urlencode(params))
    dest = os.path.join(ASSETS, "music.mp3")
    for r in data.get("results", []):
        url = r.get("url") or ""
        if not (url.endswith(".mp3") or url.endswith(".ogg")):
            continue
        try:
            http_get(url, dest, min_bytes=50000)
        except Exception as e:
            print("  music download failed: %s" % e)
            continue
        credits = [c for c in load_credits() if c.get("kind") != "music"]
        credits.append({
            "file": os.path.relpath(dest, ROOT),
            "kind": "music",
            "title": r.get("title") or "Untitled",
            "creator": r.get("creator") or "Unknown",
            "license": r.get("license", ""),
            "license_url": r.get("license_url", ""),
            "source_page": r.get("foreign_landing_url") or url,
            "provider": r.get("provider", ""),
            "query": query,
        })
        save_credits(credits)
        print("music <- %s (%s, %s)" % (r.get("foreign_landing_url") or url,
                                        r.get("license", "?"), r.get("creator") or "?"))
        return dest
    print("no usable music found")
    return None


def fetch_fonts():
    folder = os.path.join(ASSETS, "fonts")
    os.makedirs(folder, exist_ok=True)
    for name, url in FONT_FILES.items():
        dest = os.path.join(folder, name)
        if os.path.exists(dest) and os.path.getsize(dest) > 50000:
            continue
        http_get(url, dest, min_bytes=50000)
        print("font %s <- %s" % (name, url))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--index", type=int)
    ap.add_argument("--music", action="store_true")
    ap.add_argument("--font", action="store_true")
    ap.add_argument("--count", type=int, default=6)
    args = ap.parse_args()

    if args.font:
        fetch_fonts()
    if args.music:
        fetch_music()
    if args.all or args.index is not None:
        with open(RECIPES, encoding="utf-8") as f:
            recipes = json.load(f)
        todo = recipes if args.all else [recipes[args.index]]
        for r in todo:
            fetch_recipe_photos(r, args.count)


if __name__ == "__main__":
    main()
