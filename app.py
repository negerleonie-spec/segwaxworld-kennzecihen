import os
import re
import uuid
import subprocess
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GENERATED_DIR = os.path.join(BASE_DIR, "generated")
os.makedirs(GENERATED_DIR, exist_ok=True)

app = Flask(__name__, static_folder=BASE_DIR, static_url_path="")
CORS(app)


def sanitize_text(text: str) -> str:
    return re.sub(r"[^A-Z0-9 ]", "", (text or "").upper()).strip()


@app.route("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/api/generate", methods=["POST"])
def generate_stl():
    data = request.get_json(silent=True) or {}

    discord = (data.get("discord") or "").strip()
    top_text = sanitize_text(data.get("topText", ""))
    bottom_text = sanitize_text(data.get("bottomText", ""))
    variant = data.get("variant", "Standard")

    if not discord or not top_text or not bottom_text:
        return jsonify({"error": "Bitte Discord-Namen und Kennzeichen ausfüllen."}), 400

    base_stl_name = "Unterteil_GDV.stl" if variant == "GDV" else "Unterteil.stl"
    base_stl_path = os.path.join(BASE_DIR, base_stl_name)
    if not os.path.isfile(base_stl_path):
        return jsonify({"error": f"Original-Datei {base_stl_name} fehlt auf dem Server."}), 500

    safe_discord = re.sub(r"[^a-zA-Z0-9_-]", "", discord)[:20] or "kunde"
    safe_top = re.sub(r"[^A-Z0-9]", "", top_text) or "000"
    safe_bottom = re.sub(r"[^A-Z0-9]", "", bottom_text) or "XXX"
    safe_variant = "GDV" if variant == "GDV" else "Standard"

    file_id = f"{safe_discord}_{safe_top}_{safe_bottom}_{safe_variant}_{uuid.uuid4().hex[:5]}"
    scad_path = os.path.join(GENERATED_DIR, f"{file_id}.scad")
    out_stl_name = f"{file_id}.stl"
    out_stl_path = os.path.join(GENERATED_DIR, out_stl_name)

    scad_code = f"""
Z_HOEHE = 2.0;
TEXT_DICKE = 1.6;

union() {{
    import("{base_stl_path.replace(os.sep, "/")}");

    translate([0, 9, Z_HOEHE])
        linear_extrude(height = TEXT_DICKE)
            text("{top_text}", size = 14, font = "Liberation Sans:style=Bold", halign = "center", valign = "center");

    translate([0, -10, Z_HOEHE])
        linear_extrude(height = TEXT_DICKE)
            text("{bottom_text}", size = 14, font = "Liberation Sans:style=Bold", halign = "center", valign = "center");
}}
"""
    with open(scad_path, "w", encoding="utf-8") as f:
        f.write(scad_code)

    try:
        result = subprocess.run(
            ["openscad", "-o", out_stl_path, scad_path],
            capture_output=True,
            text=True,
            timeout=90,
        )
    finally:
        if os.path.exists(scad_path):
            os.remove(scad_path)

    if result.returncode != 0 or not os.path.isfile(out_stl_path):
        return jsonify({
            "error": "Fehler beim Erstellen der 3D-Datei.",
            "details": result.stderr[-500:],
        }), 500

    base_url = request.host_url.rstrip("/")
    download_url = f"{base_url}/download/{out_stl_name}"
    return jsonify({"downloadUrl": download_url, "fileName": out_stl_name})


@app.route("/download/<filename>")
def download_file(filename):
    safe_name = os.path.basename(filename)
    file_path = os.path.join(GENERATED_DIR, safe_name)
    if not os.path.isfile(file_path):
        return jsonify({"error": "Datei nicht gefunden (evtl. Render-Neustart)."}), 404
    return send_from_directory(GENERATED_DIR, safe_name, as_attachment=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
