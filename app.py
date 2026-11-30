import os
import hashlib
import html
import secrets
from pathlib import Path
from werkzeug.utils import secure_filename
from flask import session, flash, redirect, url_for
from flask import Flask, render_template, request, jsonify, abort, Response
from dotenv import load_dotenv
from services.character_service import CharacterService

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-only-change-me")
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
ADMIN_PASSWORD = os.getenv("SHINOBI_ADMIN_PASSWORD", "")
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
db = CharacterService(os.path.join(app.root_path, "data", "characters.csv"))

@app.context_processor
def globals_for_templates():
    return {"site_name": "SHINOBI INDEX"}

@app.route("/")
def home():
    return render_template("index.html", total=len(db.df), ranked=db.ranked()[:6])

@app.route("/characters")
def character_list():
    f = {k: request.args.get(k, "") for k in ["q", "series", "tier", "role", "sort"]}
    return render_template("characters.html", characters=db.filter(**f), filters=f,
        series=db.unique("series_arc"), tiers=db.unique("suggested_power_tier"), roles=db.unique("role"))

@app.route("/character/<slug>")
def character_detail(slug):
    c = db.get(slug)
    if not c: abort(404)
    return render_template("character_detail.html", character=c, related=db.related(c))

@app.route("/compare")
def compare():
    names = request.args.getlist("character")
    selected = [db.get_by_name(n) for n in names[:2] if n]
    return render_template("compare.html", options=db.all(), selected=[x for x in selected if x])

@app.route("/rankings")
def rankings():
    return render_template("rankings.html", characters=db.ranked())

@app.route("/api/characters")
def api_characters():
    q = request.args.get("q", "").strip().lower()
    matches = db.all()
    if q:
        matches = [
            c for c in matches
            if q in " ".join([
                str(c.get("display_name", "")),
                str(c.get("character_name", "")),
                str(c.get("role", "")),
                str(c.get("known_abilities", "")),
            ]).lower()
        ]
    return jsonify([{"name": c["display_name"], "slug": c["slug"]} for c in matches[:20]])

@app.route("/api/character/<slug>")
def api_character(slug):
    c = db.get(slug)
    return (jsonify(c), 200) if c else (jsonify({"error": "Not found"}), 404)

@app.route("/portrait/<slug>.svg")
def portrait(slug):
    c = db.get(slug)
    if not c: abort(404)
    initials = "".join(word[0] for word in c["character_name"].split()[:2]).upper()
    palettes = [
        ("#5479a8", "#13263c", "#b8d2f3"),
        ("#7962a5", "#261d3c", "#d0b9f4"),
        ("#478b88", "#142e32", "#a9e3dd"),
        ("#a6754e", "#35251c", "#f0c9a7"),
        ("#9b5b73", "#351d2a", "#f0b5c8"),
    ]
    palette_index = int.from_bytes(hashlib.blake2b(slug.encode(), digest_size=2).digest(), "big") % len(palettes)
    accent, shadow, highlight = palettes[palette_index]
    name = html.escape(c["character_name"])
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="640" height="800" viewBox="0 0 640 800" role="img" aria-label="Portrait placeholder for {name}">
    <defs>
      <linearGradient id="background" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{shadow}"/><stop offset="1" stop-color="#080c14"/></linearGradient>
      <radialGradient id="glow"><stop stop-color="{accent}" stop-opacity=".42"/><stop offset="1" stop-color="{accent}" stop-opacity="0"/></radialGradient>
      <linearGradient id="figure" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{accent}" stop-opacity=".55"/><stop offset="1" stop-color="{shadow}"/></linearGradient>
    </defs>
    <rect width="640" height="800" fill="url(#background)"/>
    <circle cx="320" cy="320" r="270" fill="url(#glow)"/>
    <circle cx="320" cy="320" r="225" fill="none" stroke="{accent}" stroke-opacity=".22" stroke-width="1"/>
    <circle cx="320" cy="320" r="180" fill="none" stroke="{accent}" stroke-opacity=".18" stroke-width="1" stroke-dasharray="3 12"/>
    <path d="M-20 440 660 170M-20 520 660 250" stroke="{accent}" stroke-opacity=".08" stroke-width="1"/>
    <circle cx="320" cy="294" r="100" fill="url(#figure)" stroke="{accent}" stroke-opacity=".7" stroke-width="2"/>
    <path d="M110 800c18-185 92-282 210-282s192 97 210 282" fill="url(#figure)" stroke="{accent}" stroke-opacity=".65" stroke-width="2"/>
    <circle cx="320" cy="294" r="122" fill="none" stroke="{accent}" stroke-opacity=".28" stroke-width="1"/>
    <text x="320" y="325" text-anchor="middle" font-family="Arial,sans-serif" font-size="76" font-weight="700" letter-spacing="4" fill="{highlight}">{html.escape(initials)}</text>
    <path d="M250 442h140" stroke="{accent}" stroke-opacity=".65"/>
    <text x="320" y="690" text-anchor="middle" textLength="520" lengthAdjust="spacingAndGlyphs" font-family="Arial,sans-serif" font-size="30" font-weight="700" fill="#e4edf9">{name}</text>
    <text x="320" y="735" text-anchor="middle" font-family="Arial,sans-serif" font-size="12" letter-spacing="5" fill="{highlight}" opacity=".8">PORTRAIT COMING SOON</text>
    <text x="320" y="770" text-anchor="middle" font-family="Arial,sans-serif" font-size="11" letter-spacing="4" fill="#8195b5">SHINOBI INDEX</text></svg>"""
    return Response(svg, mimetype="image/svg+xml")


def admin_required():
    return bool(session.get("shinobi_admin"))

@app.route("/admin", methods=["GET", "POST"])
def admin_login():
    if not ADMIN_PASSWORD:
        return render_template("admin_setup.html"), 503
    if request.method == "POST":
        if secrets.compare_digest(request.form.get("password", ""), ADMIN_PASSWORD):
            session["shinobi_admin"] = True
            return redirect(url_for("portrait_manager"))
        flash("Incorrect admin password.", "error")
    return render_template("admin_login.html")

@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    session.pop("shinobi_admin", None)
    return redirect(url_for("admin_login"))

@app.route("/admin/portraits")
def portrait_manager():
    if not admin_required():
        return redirect(url_for("admin_login"))
    characters = db.portrait_status()
    missing = sum(1 for c in characters if not c["has_custom_portrait"])
    return render_template("portrait_manager.html", characters=characters, missing=missing, total=len(characters))

@app.route("/admin/portraits/<slug>", methods=["POST"])
def portrait_upload(slug):
    if not admin_required():
        abort(403)
    character = db.get(slug)
    if not character:
        abort(404)
    uploaded = request.files.get("portrait")
    if not uploaded or not uploaded.filename:
        flash("Choose an image first.", "error")
        return redirect(url_for("portrait_manager"))
    filename = secure_filename(uploaded.filename)
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        flash("Use JPG, PNG or WEBP images.", "error")
        return redirect(url_for("portrait_manager"))
    header = uploaded.stream.read(16)
    uploaded.stream.seek(0)
    valid = (header.startswith(b"\\xff\\xd8\\xff") or
             header.startswith(b"\\x89PNG\\r\\n\\x1a\\n") or
             (header.startswith(b"RIFF") and header[8:12] == b"WEBP"))
    if not valid:
        flash("The uploaded file is not a valid JPG, PNG or WEBP image.", "error")
        return redirect(url_for("portrait_manager"))
    folder = Path(app.root_path) / "static" / "images" / "characters"
    folder.mkdir(parents=True, exist_ok=True)
    target_name = f"{slug}{ext}"
    uploaded.save(folder / target_name)
    db.update_image(slug, f"/static/images/characters/{target_name}")
    flash(f"Portrait updated for {character['display_name']}.", "success")
    return redirect(url_for("portrait_manager"))

@app.route("/admin/portraits/<slug>/remove", methods=["POST"])
def portrait_remove(slug):
    if not admin_required():
        abort(403)
    character = db.get(slug)
    if not character:
        abort(404)
    old = str(character.get("image_url") or "")
    db.clear_image(slug)
    if old.startswith("/static/images/characters/"):
        target = Path(app.root_path) / old.lstrip("/")
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
    flash(f"Custom portrait removed for {character['display_name']}.", "success")
    return redirect(url_for("portrait_manager"))

@app.errorhandler(413)
def too_large(error):
    return "Image is too large. Maximum upload size is 8 MB.", 413

@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404

if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "1") == "1")
