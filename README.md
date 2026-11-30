# SHINOBI INDEX

Premium, Apple-inspired Naruto + Boruto character intelligence and power-scaling website built with Flask and Pandas.

## Included
- CSV-powered database with the 84 supplied character records
- Search, filters and sorting
- Character profile pages with source explanations and caveats
- Side-by-side comparison and radar charts
- Editorial power rankings
- Optional `image_url` column with generated local SVG portrait fallback
- Responsive dark interface
- JSON endpoints for characters

## Run locally (Python 3.10+)

```bash
cd SHINOBI-INDEX
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
cp .env.example .env
python app.py
```

Open http://127.0.0.1:5000

## Add portraits
Populate the `image_url` column in `data/characters.csv` with direct image URLs. Leave it blank to use the built-in generated portrait fallback. You can also add image assets under `static/images/characters/` and set values such as `/static/images/characters/boruto.webp`. Use images you own, have permission to use, or are licensed to display.

## Update data
Edit `data/characters.csv` and restart Flask. Keep the original column names. The app preserves the source dataset's editorial descriptions and scores; they are not official canon statistics or objective battle outcomes.

## Routes
- `/` home
- `/characters` database
- `/character/<slug>` character profile
- `/compare` Battle Lab
- `/rankings` power rankings
- `/api/characters?q=boruto` search endpoint
- `/api/character/<slug>` character JSON

For production, set a strong `FLASK_SECRET_KEY`, disable debug mode, and use a WSGI server such as Gunicorn.


## Automatically fetch character portraits

The starter CSV has blank `image_url` values, so the app initially displays generated SVG placeholders. To populate real portraits, run this once from the project root:

```bash
pip install -r requirements.txt
python scripts/fetch_portraits.py
```

The importer searches AniList's public GraphQL API, downloads high-confidence name matches into `static/images/characters/`, and updates the `image_url` column with local paths. Public character searches do not require an API key. It deliberately skips uncertain matches rather than risk assigning the wrong character image. An internet connection is required for this one-time import. The website then serves the downloaded files locally.

To re-check and overwrite existing cached portraits:

```bash
python scripts/fetch_portraits.py --force
```

Some characters may not have a matching image available. Those continue to use the built-in SVG fallback. Check the API's current terms/rate limits and make sure you have permission to use images in any public or commercial deployment.


## SHINOBI INDEX 2.0 — Local Portrait Manager

Character artwork is stored locally in `static/images/characters/`. The portrait manager lets you upload, replace, preview and remove character images without calling Jikan or AniList.

1. Copy `.env.example` to `.env`.
2. Set a strong `SHINOBI_ADMIN_PASSWORD` in `.env`.
3. Restart Flask.
4. Visit `/admin/portraits` and sign in.
5. Upload JPG, PNG or WEBP files (maximum 8 MB). Images are saved locally and `data/characters.csv` is updated automatically.

Back up `data/characters.csv` and `static/images/characters/` before major changes. The admin manager is intended for local development; production deployment needs HTTPS, CSRF protection and persistent writable storage.
