# Plate In Minutes: short cooking videos from a recipe list

Plate in Minutes turns a JSON list of quick healthy recipes into **vertical
short videos (1080x1920 MP4)** ready for a cooking channel: real food
photography with slow Ken Burns motion, bold typography, scene-by-scene text
(hook, ingredients, numbered steps, outro), crossfades and an openly licensed
music bed.

Free tools only: Python 3 standard library + ffmpeg. No accounts, no API keys,
nothing to pay for. Photos come from Openverse (Wikimedia Commons, Flickr,
rawpixel) and music from Openverse audio, all under licenses that allow
commercial use and modification (CC0 / CC-BY / CC-BY-SA). Every asset used is
listed with its creator and license in [SOURCES.md](SOURCES.md) and in the
YouTube description file the builder writes next to each video.

## What a video looks like

Each recipe becomes a ~30 second short:

1. **Hook** - the dish name, prep time and calories over the strongest photo
2. **Ingredients** - the full list over a second photo
3. **Steps** - one scene per step, numbered, each on its own photo
4. **Outro** - a follow prompt, no personal branding baked in

Photos large enough for a full-bleed crop get a slow pan; smaller photos get
the blur-fill style common in shorts (blurred full-frame background, sharp
photo centered), so nothing ever looks pixelated.

## Quick start

```bash
git clone https://github.com/KhaledDawod88/plate-in-minutes
cd plate-in-minutes
python src/fetch_assets.py --font --music   # Poppins font + one CC music track
python src/fetch_assets.py --index 0        # photos for the first recipe
python src/build_video.py --index 0         # -> out/greek-yogurt-berry-bowl.mp4
```

Outputs land in `out/`: the MP4, a poster JPG, and a ready-made YouTube
description including the media credits.

## Add your own content

Append an object to `data/recipes.json` with the same keys as the existing
recipes. `photo_queries` drives the photo search, most specific first, so
keep 6-8 queries per recipe. Eyeball the downloaded photos in
`assets/<recipe-slug>/` before building; swap any you dislike by deleting the
file and re-running the fetch.

## Notes

- Calories are rough estimates for one serving, not nutrition advice.
- Wikimedia rate-limits image downloads; the fetcher uses their thumbnailing
  service with polite delays. If you see HTTP 429, wait a minute and re-run -
  finished recipes are not re-downloaded.
- Videos and downloaded photos stay local (gitignored); the repo carries the
  code, the recipe data and the credits list.

## Repo layout

- `src/fetch_assets.py`: finds and downloads openly licensed photos/music/fonts,
  writes `assets/credits.json` and `SOURCES.md`
- `src/build_video.py`: renders the MP4, poster and YouTube description
- `data/recipes.json`: the recipes
- `.github/workflows/build.yml`: weekly automated build (artifact upload)

## License

Code is free to use and adapt, with no warranty. Each photo and track keeps
its own license; see SOURCES.md and keep the attribution when you publish.
