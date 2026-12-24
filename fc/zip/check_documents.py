"""Run only in the CI profile worker, after collecting startup modules."""
import io
import sys

from graphon.nodes.document_extractor import node
from services.annotation_import_service import parse_annotation_csv

for name in ("pandas", "pypdf", "odfdo"):
    assert name not in sys.modules, f"unexpected eager import: {name}"

records = parse_annotation_csv(io.BytesIO(b"question,answer\nNA,yes\n"), min_records=1, max_records=5)
assert records == [{"question": "NA", "answer": "yes"}]

from openpyxl import Workbook

data = io.BytesIO()
wb = Workbook()
wb.active.append(["example"])
wb.active.append(["sample text"])
wb.save(data)
assert "sample text" in node._extract_text_from_excel(data.getvalue())

from pypdf import PdfWriter

pdf = io.BytesIO()
writer = PdfWriter()
writer.add_blank_page(width=72, height=72)
writer.write(pdf)
assert node._read_pdf_text_with_pypdf(pdf.getvalue()) == ""
print("Verified lazy document imports and CSV/XLSX/PDF parsing", flush=True)
