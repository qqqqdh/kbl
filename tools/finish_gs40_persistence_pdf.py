"""Refresh report PDF and record text checks; visual review is separate."""
import json
from pathlib import Path
from pypdf import PdfReader
import analyze_gs40_persistence as p
import convert_md_reports_to_pdf as pdf

def main():
    r=json.loads((p.OUT/'results.json').read_text(encoding='utf-8'))
    p.report(r)
    for key in ('h1','h2','h3'):pdf.styles[key].keepWithNext=True
    original=pdf.Spacer
    def spacer(*args):
        s=original(*args);s.keepWithNext=True;return s
    pdf.Spacer=spacer
    doc=pdf.convert(p.OUT/'GS40_기록별변화_지속성검증.md')
    reader=PdfReader(doc)
    text='\n'.join(page.extract_text() or '' for page in reader.pages)
    assert len(reader.pages)==3 and '\ufffd' not in text and '\u25a0' not in text
    assert '739' in text and '3.615' in text and '0.119' in text
    manifest=json.loads((p.OUT/'manifest.json').read_text(encoding='utf-8'))
    manifest['artifacts']['GS40_기록별변화_지속성검증.md']=p.sha(p.OUT/'GS40_기록별변화_지속성검증.md')
    manifest['report_generator_sha256']=p.sha(Path(p.__file__))
    manifest['pdf']=dict(sha256=p.sha(doc),pages=len(reader.pages),text_checks=True)
    p.save('manifest.json',manifest)
    print('PDF text and key numerical checks passed: 3 pages.')

if __name__=='__main__':main()
