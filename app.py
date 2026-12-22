import os
import re
import uuid
import subprocess
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

app = Flask(__name__, static_folder=".", static_url_path="")
CORS(app)

GENERATED_DIR = os.path.join(os.path.dirname(__file__), "generated")
os.makedirs(GENERATED_DIR, exist_ok=True)


def sanitize_text(text: str) -> str:
    # Nur Großbuchstaben, Zahlen und Leerzeichen erlauben
    return re.sub(r"[^A-Z0-9 ]", "", (text or "").upper()).strip()


@app.route("/")
def index():
    return send_from_directory(".", "index.html")


@app.route("/api/generate", methods=["POST"])
def generate_stl():
    data = request.get_json(force=True)

    discord = (data.get("discord") or "").strip()
    top_text = sanitize_text(data.get("topText", ""))
    bottom_text = sanitize_text(data.get("bottomText", ""))
    variant = data.get("variant", "Standard")  # "Standard" oder "GDV"

    if not discord or not top_text or not bottom_text:
        return jsonify({"error": "Bitte Discord-Namen und Kennzeichen ausfüllen."}), 400

    # Original-Datei aus deiner ZIP auswählen
    base_stl = "Unterteil_GDV.stl" if variant == "GDV" else "Unterteil.stl"
    if not os.path.exists(base_stl):
        return jsonify({"error": f"Original-Datei {base_stl} fehlt auf dem Server."}), 500

    # Eindeutigen Dateinamen bauen
    safe_discord = re.sub(r"[^a-zA-Z0-9_-]", "", discord)[:20] or "kunde"
    file_id = f"{safe_discord}_{top_text}_{bottom_text}_{variant}_{uuid.uuid4().hex[:5]}"
    scad_path = os.path.join(GENERATED_DIR, f"{file_id}.scad")
    out_stl_name = f"{file_id}.stl"
    out_stl_path = os.path.join(GENERATED_DIR, out_stl_name)

    # OpenSCAD-Skript: importiert DEIN Original-Unterteil und setzt den Text exakt drauf
    # HINWEIS: Falls der Text im Slicer etwas zu hoch/tief sitzt, einfach Z_HOEHE anpassen!
    scad_code = f"""
Z_HOEHE = 2.0;      // Höhe der Oberfläche deines Unterteils in mm
TEXT_DICKE = 1.6;   // Wie weit die Zahlen/Buchstaben nach oben stehen in mm

union() {{
    // 1. Deine Original-Datei aus der ZIP
    import("{os.path.abspath(base_stl)}");

    // 2. Obere Zeile (z.B. Zahlen)
    translate([0, 9, Z_HOEHE])
        linear_extrude(height = TEXT_DICKE)
            text("{top_text}", size = 14, font = "Liberation Sans:style=Bold", halign = "center", valign = "center");

    // 3. Untere Zeile (z.B. Buchstaben)
    translate([0, -10, Z_HOEHE])
        linear_extrude(height = TEXT_DICKE)
            text("{bottom_text}", size = 14, font = "Liberation Sans:style=Bold", halign = "center", valign = "center");
}}
"""
    with open(scad_path, "w", encoding="utf-8") as f:
        f.write(scad_code)

    # OpenSCAD rendert die fertige, druckbare STL-Datei
    result = subprocess.run(
        ["openscad", "-o", out_stl_path, scad_path],
        capture_output=True,
        text=True,
        timeout=90,
    )

    # Temporäre .scad aufräumen
    if os.path.exists(scad_path):
        os.remove(scad_path)

    if result.returncode != 0 or not os.path.exists(out_stl_path):
        return jsonify({"error": "Fehler beim Erstellen der 3D-Datei.", "details": result.stderr}), 500

    # Öffentlicher Download-Link für DICH in WhatsApp
    download_url = f"{request.host_url.rstrip('/')}/download/{out_stl_name}"
    return jsonify({"downloadUrl": download_url, "fileName": out_stl_name})


@app.route("/download/<filename>")
def download_file(filename):
    safe_name = os.path.basename(filename)
    return send_from_directory(GENERATED_DIR, safe_name, as_attachment=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
