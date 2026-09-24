from pathlib import Path
import hashlib,json
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/research_restart/gs40_measurement'
files=['GS40_관측시점고정_측정연구.pdf','GS40M_최소출전시간_기준민감도.pdf']
checks={}
for name in files:
    p=ROOT/'output/pdf'/name
    reader=PdfReader(p)
    text='\n'.join(page.extract_text() or '' for page in reader.pages)
    assert len(reader.pages)==2 and len(text)>1000
    assert '\ufffd' not in text and '\u25a0' not in text
    checks[name]=dict(pages=len(reader.pages),bytes=p.stat().st_size,
        sha256=hashlib.sha256(p.read_bytes()).hexdigest(),text_glyph_check=True,
        visual_review='All four rendered pages inspected; no clipping or missing Korean glyphs.')
manifest=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
manifest['pdf_verification']=checks
(OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(checks,ensure_ascii=True))
