import logging
logger = logging.getLogger(__name__)

def extract_text_and_ncs(file_path: str, ext: str, filename: str) -> tuple:
    ext = ext.lower().strip(".")
    text = ""
    try:
        if ext == "pdf":
            text = _read_pdf(file_path)
        elif ext in ("xlsx", "xls"):
            text = _read_excel(file_path)
        elif ext == "csv":
            text = _read_csv(file_path)
        else:
            text = _read_plain(file_path)
    except Exception as e:
        logger.warning(f"Extraction {filename}: {e}")
        text = f"[Impossible de lire {filename}: {e}]"
    return text, []

def _read_pdf(path: str) -> str:
    lines = []
    try:
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t: lines.append(t)
        if lines: return "\n".join(lines)
    except Exception: pass
    try:
        import fitz
        doc = fitz.open(path)
        for page in doc: lines.append(page.get_text())
        doc.close()
        if lines: return "\n".join(lines)
    except Exception: pass
    try:
        with open(path, "rb") as f: raw = f.read()
        import re
        texts = re.findall(rb'\(([^)]*)\)\s*Tj', raw)
        result = []
        for t in texts:
            try: result.append(t.decode("latin-1"))
            except: pass
        if result: return " ".join(result)
    except Exception: pass
    return f"[PDF non lisible: {path}]"

def _read_excel(path: str) -> str:
    try:
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        rows = []
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                cells = [str(c) for c in row if c is not None]
                if cells: rows.append(" | ".join(cells))
        return "\n".join(rows)
    except Exception as e:
        return f"[Excel non lisible: {e}]"

def _read_csv(path: str) -> str:
    try:
        import csv
        rows = []
        for enc in ("utf-8", "latin-1", "utf-8-sig"):
            try:
                with open(path, newline="", encoding=enc) as f:
                    for row in csv.reader(f): rows.append(" | ".join(row))
                return "\n".join(rows)
            except UnicodeDecodeError: continue
        return "\n".join(rows)
    except Exception as e:
        return f"[CSV non lisible: {e}]"

def _read_plain(path: str) -> str:
    for enc in ("utf-8", "latin-1", "utf-8-sig"):
        try:
            with open(path, "r", encoding=enc) as f: return f.read()
        except UnicodeDecodeError: continue
    return "[Fichier non lisible]"
