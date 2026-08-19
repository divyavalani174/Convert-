# PDF → Tally XML Converter (free, self-hosted)

A small Flask app that extracts transactions from a bank-statement PDF and
generates a Tally (ERP9 / Prime) import-ready XML file — no subscription,
no third-party site, runs on your own machine or server.

## 1. Run it locally

```bash
cd tally-converter
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open **http://localhost:5000** in your browser.

## 2. How it works

1. Upload a bank statement PDF and pick the bank + ledger names.
2. `parsers/pdf_extractor.py` reads the PDF's tables with `pdfplumber` and
   detects the Date / Narration / Debit / Credit / Balance columns by
   matching common header wording (works across most Indian banks without
   a hard-coded per-bank template).
3. `parsers/tally_xml.py` turns each row into a **Payment** voucher (debit)
   or **Receipt** voucher (credit), with the bank ledger on one leg and a
   configurable counter ledger (default `Suspense`) on the other.
4. You preview the extracted rows, then download `tally_import.xml`.
5. In Tally: **Gateway of Tally → Import Data → Vouchers**, select the XML.

## 3. Import into Tally

- Vouchers land against your **Suspense** ledger by default (or whatever
  counter ledger you set) — you'll still want to re-classify each entry to
  its real ledger (rent, salary, a customer, etc.) inside Tally, either
  manually or with Tally's own rules. Automatic party/ledger
  classification from narration text is a further step you can add later
  (e.g. keyword → ledger mapping table) if you want it fully automated.
- Only **text-based** PDFs work out of the box (statements downloaded
  from netbanking). Scanned/photographed statements would need OCR added
  (`pytesseract` + `pdf2image`) — not included here to keep it lightweight.

## 4. Calibrating for a specific bank

Bank statement layouts differ and change over time. If a statement from a
particular bank doesn't extract cleanly:

- Add/adjust date formats in `BANK_CONFIGS` in `parsers/pdf_extractor.py`.
- Add wording variants to `HEADER_ALIASES` if that bank labels columns
  differently (e.g. "Value Dt" instead of "Date").
- Send me a sample statement (with sensitive info removed) and I can tune
  the parser precisely to it.

## 5. Hosting it for others (still free)

If you want a public URL instead of running it on your own laptop, any of
these have a free tier sufficient for this app:

- **Render.com** — free web service tier, deploys straight from a Git repo.
- **Railway.app** — free trial credits, simple Flask deploy.
- **PythonAnywhere** — free tier for small Flask apps.

All three: push this folder to GitHub, connect the repo, set the start
command to `python app.py` (or `gunicorn app:app`), done.

## 6. Project structure

```
tally-converter/
├── app.py                   Flask routes (upload, convert, download)
├── parsers/
│   ├── pdf_extractor.py     PDF table → transaction rows
│   └── tally_xml.py         transaction rows → Tally XML
├── templates/index.html     upload UI
└── requirements.txt
```
