"""Convert the project's authored Markdown reports to readable Korean PDFs."""
from pathlib import Path
from datetime import date
import re, hashlib, json
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Preformatted
from reportlab.pdfgen import canvas

ROOT=Path(__file__).resolve().parents[1]
PDFDIR=ROOT/'output/pdf';PDFDIR.mkdir(parents=True,exist_ok=True)
MD_FILES=[
 ROOT/'output/검토_결과_안내.md',
 ROOT/'output/audit/원자료_정합성_검사_결과.md',
 ROOT/'output/game_score_research/Game_Score_필드매핑_및_산출결과.md',
 ROOT/'output/game_score_research/reliability/Game_Score_측정_일관성_결과.md',
 ROOT/'output/rcr/RCR_설계_보완안_v3.md',
 ROOT/'output/rcr/exploratory_error_check/RCR_민감도_확인.md',
]
pdfmetrics.registerFont(TTFont('KR','C:/Windows/Fonts/malgun.ttf'))
pdfmetrics.registerFont(TTFont('KRB','C:/Windows/Fonts/malgunbd.ttf'))
pdfmetrics.registerFontFamily('KR',normal='KR',bold='KRB',italic='KR',boldItalic='KRB')
W,H=A4;CW=W-96
NAVY=colors.HexColor('#172D43');TEAL=colors.HexColor('#007F87');GRAY=colors.HexColor('#526477');LIGHT=colors.HexColor('#F0F5F8');LINE=colors.HexColor('#D7E0E8')
def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
styles={
 'body':ParagraphStyle('body',fontName='KR',fontSize=9.6,leading=14.8,textColor=NAVY,wordWrap='CJK',spaceAfter=8),
 'small':ParagraphStyle('small',fontName='KR',fontSize=8,leading=11.5,textColor=GRAY,wordWrap='CJK',spaceAfter=5),
 'h1':ParagraphStyle('h1',fontName='KRB',fontSize=22,leading=30,textColor=NAVY,spaceBefore=9,spaceAfter=13,wordWrap='CJK',keepWithNext=1),
 'h2':ParagraphStyle('h2',fontName='KRB',fontSize=14,leading=21,textColor=TEAL,spaceBefore=12,spaceAfter=7,wordWrap='CJK',keepWithNext=1),
 'h3':ParagraphStyle('h3',fontName='KRB',fontSize=11,leading=16,textColor=NAVY,spaceBefore=9,spaceAfter=5,wordWrap='CJK',keepWithNext=1),
 'cell':ParagraphStyle('cell',fontName='KR',fontSize=8.1,leading=11.5,textColor=NAVY,wordWrap='CJK'),
 'head':ParagraphStyle('head',fontName='KRB',fontSize=8.1,leading=11.5,textColor=colors.white,wordWrap='CJK'),
}
def inline(s):
    # Preserve the explicit line-break tags that the paragraph parser adds.
    # Escaping the whole string first would print ``<br/>`` literally in the PDF.
    br_token='\x00BR\x00'
    s=s.replace('<br/>',br_token).replace('<br>',br_token)
    s=escape(s)
    s=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',r'<link href="\2" color="#007F87">\1</link>',s)
    s=re.sub(r'\*\*([^*]+)\*\*',r'<b>\1</b>',s)
    # Courier in the original converter has no Korean glyphs, so formulas
    # containing Korean labels were rendered as black replacement squares.
    # Use the registered Korean font for all inline code spans; ASCII field
    # names remain legible and mixed Korean/Latin formulas render correctly.
    s=re.sub(r'`([^`]+)`',r'<font name="KR" color="#485A6C">\1</font>',s)
    return s.replace(br_token,'<br/>')
def make_table(lines):
    parsed=[]
    for line in lines:
        cells=[x.strip() for x in line.strip().strip('|').split('|')]
        if all(re.fullmatch(r':?-{3,}:?',x) for x in cells):continue
        parsed.append(cells)
    if not parsed:return None
    n=max(len(x) for x in parsed); parsed=[x+['']*(n-len(x)) for x in parsed]
    # Keep tables legible by using equal columns; long cells wrap in Korean.
    widths=[CW/n]*n
    data=[[Paragraph(inline(v),styles['head' if i==0 else 'cell']) for v in row] for i,row in enumerate(parsed)]
    t=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,LIGHT]),('LINEBELOW',(0,-1),(-1,-1),.4,LINE)]))
    return t
class NumCanvas(canvas.Canvas):
    def __init__(self,*a,**kw):canvas.Canvas.__init__(self,*a,**kw);self.saved=[]
    def showPage(self):self.saved.append(dict(self.__dict__));self._startPage()
    def save(self):
        total=len(self.saved)
        for state in self.saved:
            self.__dict__.update(state);self.setFillColor(TEAL);self.rect(0,H-8,W,8,fill=1,stroke=0);self.setFont('KR',7.5);self.setFillColor(GRAY)
            self.drawString(48,H-29,'KBL  |  연구 보고서 PDF 변환본');self.drawRightString(W-48,H-29,'Markdown source preserved')
            self.setStrokeColor(LINE);self.line(48,40,W-48,40);self.drawString(48,25,'작성된 Markdown의 내용과 범위를 유지한 PDF');self.drawRightString(W-48,25,f'{self._pageNumber:02d} / {total:02d}');canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)
def convert(md):
    relative=md.relative_to(ROOT).with_suffix('')
    out=PDFDIR/(str(relative).replace('\\','_').replace('/','_')+'.pdf')
    # Stable, readable names rather than directory flattening collisions.
    mapping={
      'output_검토_결과_안내':'검토_결과_안내',
      'output_audit_원자료_정합성_검사_결과':'원자료_정합성_검사_결과',
      'output_game_score_research_Game_Score_필드매핑_및_산출결과':'Game_Score_필드매핑_및_산출결과',
      'output_game_score_research_reliability_Game_Score_측정_일관성_결과':'Game_Score_측정_일관성_결과',
      'output_rcr_RCR_설계_보완안_v3':'RCR_설계_보완안_v3',
      'output_rcr_exploratory_error_check_RCR_민감도_확인':'RCR_민감도_확인',
    }
    out=PDFDIR/(mapping.get(str(relative).replace('\\','_').replace('/','_'),md.stem)+'.pdf')
    lines=md.read_text(encoding='utf-8').splitlines();story=[];i=0;code=False;buf=[]
    while i<len(lines):
        line=lines[i]
        if line.strip().startswith('```'):
            if code:
                if buf:story.append(Preformatted('\n'.join(buf),ParagraphStyle('pre',fontName='Courier',fontSize=7.8,leading=11,textColor=NAVY,leftIndent=8,rightIndent=8)));story.append(Spacer(1,8))
                buf=[];code=False
            else:code=True
            i+=1;continue
        if code:buf.append(line);i+=1;continue
        if not line.strip():story.append(Spacer(1,4));i+=1;continue
        if line.startswith('|') and i+1<len(lines) and lines[i+1].lstrip().startswith('|'):
            block=[line];i+=1
            while i<len(lines) and lines[i].strip().startswith('|'):block.append(lines[i]);i+=1
            t=make_table(block)
            if t:story.append(t);story.append(Spacer(1,8))
            continue
        m=re.match(r'^(#{1,3})\s+(.*)$',line)
        if m:
            level=len(m.group(1));title=m.group(2).replace('<br>','<br/>')
            story.append(Paragraph(inline(title),styles[f'h{level}']));i+=1;continue
        if re.match(r'^[-*]\s+',line):
            text=re.sub(r'^[-*]\s+','',line);story.append(Paragraph('• '+inline(text),styles['body']));i+=1;continue
        if re.match(r'^\d+[.)]\s+',line):
            story.append(Paragraph(inline(line),styles['body']));i+=1;continue
        # Join consecutive ordinary lines into paragraphs, preserving explicit Markdown breaks.
        para_lines=[line];i+=1
        while i<len(lines) and lines[i].strip() and not lines[i].startswith('#') and not lines[i].strip().startswith('|') and not lines[i].strip().startswith('```') and not re.match(r'^[-*]\s+',lines[i]):
            para_lines.append(lines[i]);i+=1
        text='<br/>'.join(x.strip() for x in para_lines)
        story.append(Paragraph(inline(text),styles['body']))
    story.insert(0,Paragraph(f'<b>원본 Markdown:</b> {escape(str(md.relative_to(ROOT)))}<br/><font color="#526477">PDF 변환일 {date.today().isoformat()} | 원문 내용과 수치 보존</font>',styles['small']))
    doc=SimpleDocTemplate(str(out),pagesize=A4,rightMargin=48,leftMargin=48,topMargin=53,bottomMargin=53,title=md.stem,author='Codex')
    doc.build(story,canvasmaker=NumCanvas)
    return out
if __name__ == '__main__':
    outs=[convert(p) for p in MD_FILES]
    manifest={'files':[{'source':str(p.relative_to(ROOT)),'source_sha256':sha256(p),'pdf':str(o.relative_to(ROOT)),'pdf_sha256':sha256(o)} for p,o in zip(MD_FILES,outs)]}
    (ROOT/'tmp/pdfs/markdown_conversion_manifest.json').parent.mkdir(parents=True,exist_ok=True)
    (ROOT/'tmp/pdfs/markdown_conversion_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(manifest,ensure_ascii=False,indent=2))
