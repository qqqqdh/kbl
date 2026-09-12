"""Convert the current research-restart Markdown artifacts to PDFs."""
from pathlib import Path
import importlib.util

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('md_converter',ROOT/'tools/convert_md_reports_to_pdf.py')
converter=importlib.util.module_from_spec(spec)
spec.loader.exec_module(converter)

REPORTS=sorted((ROOT/'output/research_restart').glob('*.md'))
outputs=[converter.convert(p) for p in REPORTS]
print('\n'.join(str(p) for p in outputs))
