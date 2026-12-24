"""Apply narrow import moves to the pinned FC image, failing on upstream drift."""
from pathlib import Path
import sys


def move(path: Path, statement: str, anchors: list[str], *, typing_only=False):
    source = path.read_text()
    old = statement + "\n"
    if source.count(old) != 1:
        raise ValueError(f"Unexpected import in {path.name}: {statement}")
    replacement = "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    " + old if typing_only else ""
    source = source.replace(old, replacement)
    for line in anchors:
        if source.count(line) != 1:
            raise ValueError(f"Unexpected use in {path.name}: {line.strip()}")
        indent = line[:len(line) - len(line.lstrip())]
        source = source.replace(line, indent + statement + "\n\n" + line)
    path.write_text(source)


work = Path(sys.argv[1])
api = work / "api"
extractors = api / "core/rag/extractor"
node = work / "libs/site/graphon/nodes/document_extractor/node.py"
pandas = "import pandas as pd"
move(extractors / "csv_extractor.py", pandas, ["            # load csv file into pandas dataframe"])
move(extractors / "excel_extractor.py", pandas, ["            excel_file = pd.ExcelFile("])
move(api / "services/annotation_import_service.py", pandas, ["        dataframe = pd.read_csv("])
move(node, pandas, [
    "        excel_file = pd.ExcelFile(",
    "    if not isinstance(df, pd.DataFrame):",
    "    df = df.map(",
], typing_only=True)
move(node, "import pypdf", ["    pdf_reader = pypdf.PdfReader("])
move(node, "from odfdo import Document as OdfDocument", ["            return OdfDocument(file)"])
