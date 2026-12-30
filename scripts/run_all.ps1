# Rebuild the analysis layer from the frozen public data.
# Full re-collection is documented in docs/reproducibility.md.
$ErrorActionPreference = "Stop"
python src\evaluate.py
python src\analyze.py
python src\make_figures.py
python scripts\build_report_docx.py
python tools\validate.py
python tools\write_manifest.py
