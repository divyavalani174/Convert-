import os
import uuid
import json
from flask import Flask, request, render_template, jsonify, send_file, abort

from parsers.pdf_extractor import extract_transactions, BANK_CONFIGS
from parsers.tally_xml import build_tally_xml

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
DOWNLOAD_DIR = os.path.join(BASE_DIR, "downloads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024  # 20 MB


@app.route("/")
def index():
    banks = sorted(BANK_CONFIGS.keys())
    return render_template("index.html", banks=banks)


@app.route("/convert", methods=["POST"])
def convert():
    if "pdf" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["pdf"]
    if not file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Please upload a PDF file"}), 400

    bank = request.form.get("bank", "generic")
    company_name = request.form.get("company_name", "My Company").strip() or "My Company"
    bank_ledger = request.form.get("bank_ledger", "Bank Account").strip() or "Bank Account"
    suspense_ledger = request.form.get("suspense_ledger", "Suspense").strip() or "Suspense"

    job_id = uuid.uuid4().hex
    pdf_path = os.path.join(UPLOAD_DIR, f"{job_id}.pdf")
    file.save(pdf_path)

    try:
        transactions, warnings = extract_transactions(pdf_path, bank=bank)
    except Exception as e:
        return jsonify({"error": f"Could not read PDF: {e}"}), 400
    finally:
        try:
            os.remove(pdf_path)
        except OSError:
            pass

    if not transactions:
        return jsonify({"error": "No transactions found", "warnings": warnings}), 200

    xml_str = build_tally_xml(transactions, company_name, bank_ledger, suspense_ledger)
    xml_path = os.path.join(DOWNLOAD_DIR, f"{job_id}.xml")
    with open(xml_path, "w", encoding="utf-8") as f:
        f.write(xml_str)

    return jsonify({
        "job_id": job_id,
        "count": len(transactions),
        "preview": transactions[:15],
        "warnings": warnings,
    })


@app.route("/download/<job_id>")
def download(job_id):
    # keep it simple: job_id must look like a hex uuid
    if not all(c in "0123456789abcdef" for c in job_id) or len(job_id) != 32:
        abort(400)
    xml_path = os.path.join(DOWNLOAD_DIR, f"{job_id}.xml")
    if not os.path.exists(xml_path):
        abort(404)
    return send_file(xml_path, as_attachment=True, download_name="tally_import.xml", mimetype="text/xml")


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
