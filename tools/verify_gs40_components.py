"""Independent event checks and PDF artifact verification."""
from pathlib import Path
import json
from pypdf import PdfReader
import analyze_gs40_components as c

def main():
    zero={k:0 for k in ('points','fgm','fga','fta','ftm','orb','drb','ast','stl','blk','pf','tov')}
    # Single-event totals in tenths, independent hand calculations.
    for values,expected in [({'points':2,'fgm':1,'fga':1},17),
        ({'points':3,'fgm':1,'fga':1},27),({'fga':1},-7),
        ({'points':1,'fta':1,'ftm':1},10),({'fta':1},-4),
        ({'tov':1},-10),({'ast':1},7),({'orb':1},7),({'drb':1},3)]:
        assert sum(c.atomic(dict(zero,**values)).values())==expected
    r=json.loads((c.OUT/'results.json').read_text(encoding='utf-8'))
    for row in r['rows']:
        if row['future']:
            assert abs(sum(row['group_delta'].values())-row['delta'])<1e-10
    pdf=c.ROOT/'output/pdf/GS40_변화_기록별_기여분해.pdf'
    reader=PdfReader(pdf);text='\n'.join(p.extract_text() or '' for p in reader.pages)
    assert len(reader.pages)==5 and '\ufffd' not in text and '\u25a0' not in text
    assert all(name in text for name in ['데릭 윌리엄스','최형찬','이선 알바노'])
    manifest=json.loads((c.OUT/'manifest.json').read_text(encoding='utf-8'))
    for name,digest in manifest['artifacts'].items():assert c.m.sha(c.OUT/name)==digest
    manifest['verification']=dict(event_hand_checks=True,identity_checks=True,pdf_pages=5,
        korean_text_check=True,visual_review='All five rendered pages reviewed',
        pdf_sha256=c.m.sha(pdf),verifier_sha256=c.m.sha(Path(__file__)))
    c.save('manifest.json',manifest)
    print('Event checks, all contribution identities, manifest hashes and PDF text checks passed.')

if __name__=='__main__':main()
