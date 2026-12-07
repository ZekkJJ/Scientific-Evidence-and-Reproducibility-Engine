"""Builders for small synthetic collections, so unit tests never depend on the starter papers."""

from __future__ import annotations

from pathlib import Path


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_text_pdf(path: Path, pages: list[str], padding: int = 0) -> Path:
    """Write a valid PDF with one Helvetica text page per entry (lines split on newlines).

    `padding` appends a comment of that many bytes, to control which PDF is the largest.
    """
    objects: list[bytes] = []
    n_pages = len(pages)
    page_ids = [4 + 2 * i for i in range(n_pages)]
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i, text in enumerate(pages):
        lines = text.split("\n")
        ops = ["BT", "/F1 11 Tf", "14 TL", "72 720 Td"]
        for j, line in enumerate(lines):
            ops.append(("" if j == 0 else "T* ") + f"({_pdf_escape(line)}) Tj")
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1")
        content_id = page_ids[i] + 1
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode()
        )
        objects.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for num, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{num} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    if padding:
        out += b"%" + b"x" * padding + b"\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out))
    return path


def make_workbook(path: Path) -> Path:
    """Sheet 'Data': row 1 blank, title in A2, header row 3, data rows 4-7, footnote legend in A9."""
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["A2"] = "Table S1. Marker concentrations"
    for col, header in enumerate(["sample", "marker_a", "marker_b"], start=1):
        ws.cell(row=3, column=col, value=header)
    rows = [("s1", 1.5, "*0.20"), ("s2", 2.5, "3.1"), ("s3", 3.5, "NA"), ("s4", 4.5, "4,200")]
    for r, row in enumerate(rows, start=4):
        for c, value in enumerate(row, start=1):
            ws.cell(row=r, column=c, value=value)
    ws["A9"] = "* Protein concentration below the limit of detection"
    second = wb.create_sheet("Notes")
    second["A1"] = "free text"
    second["A2"] = "more text"
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def make_rdata(path: Path) -> Path:
    import numpy as np
    import pandas as pd
    import rdata

    alter = pd.DataFrame({
        "Gene": pd.Categorical(["TP53@@7157", "IDH1@@3417", "EGFR@@1956", None, "IDH1@@3417"]),
        "Sample": pd.Categorical(["S1", "S2", "S1", "S3", "S2"]),
        "Count": [1.0, 2.0, 3.0, np.nan, 5.0],
    })
    path.parent.mkdir(parents=True, exist_ok=True)
    rdata.write_rda(path, {"Alter": alter})
    return path


def make_collection(root: Path) -> Path:
    """Two papers under arbitrary folder names, one nested one level deeper, plus a README."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "README.md").write_text("# Collection\nTwo synthetic papers.\n", encoding="utf-8")

    alpha = root / "study_alpha_renamed"
    make_text_pdf(alpha / "article.pdf", [
        "Results\nTable 1 shows marker_a rises from 1.5 to 4.5 across samples.",
        "Discussion\nFig. 2 summarises the comparison of marker_b.",
    ])
    make_text_pdf(alpha / "supplements" / "methods_supplement.pdf", ["Supplementary methods text for the study."])
    make_workbook(alpha / "data" / "measurements.xlsx")
    (alpha / "data" / "table.csv").write_text(
        'id,label,value\n1,plain,0.5\n2,"multi\nline",E2\n3,last,7\n', encoding="utf-8"
    )
    (alpha / "code").mkdir(parents=True, exist_ok=True)
    (alpha / "code" / "analysis.py").write_text("import math\n\nprint(math.sqrt(2))\n", encoding="utf-8")
    make_rdata(alpha / "data" / "frames.rda")

    beta = root / "group_a" / "nested_study"
    make_text_pdf(beta / "manuscript_v2.pdf", ["Abstract\nA nested study with a single page of text."])
    make_text_pdf(beta / "manuscript_v2_supplementary.pdf", ["Supplement"], padding=20000)
    return root
