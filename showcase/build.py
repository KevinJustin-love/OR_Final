"""Generate a portable academic page from allowlisted records. No network calls."""
from pathlib import Path
import base64,csv,hashlib,html,io,json,re,zipfile
import art,diagnostics

ROOT=Path(__file__).resolve().parent
P=ROOT.parent/'project'
SITE=ROOT.parent/'docs'
E=P/'benchmark'/'legacy'
def source(n):return (ROOT/n).read_text(encoding='utf-8-sig')
def read(p):return json.loads(p.read_bytes())
def data(n):return read(E/(n+'.json'))
def b64(v):return base64.b64encode(v).decode('ascii')
def compact(obj):return json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
def bi(m):
    en,zh=[html.escape(s,quote=True) for s in m.groups()]
    return f'<span data-en="{en}" data-zh="{zh}">{en}</span>'
icons={
'X':'M6 6l12 12M18 6L6 18',
'SLIDERS':'M3 6h3 M12 6h9 M6 6a3 3 0 1 1 6 0 3 3 0 0 1-6 0 M3 18h9 M18 18h3 M12 18a3 3 0 1 1 6 0 3 3 0 0 1-6 0',
'FILE':'M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z M14 3v6h6 M8 13h8 M8 17h6',
'PLAY':'M8 4a1 1 0 0 0-1.5.87v14.26A1 1 0 0 0 8 20l12-7.14a1 1 0 0 0 0-1.72Z',
'PAUSE':'M7 4h3v16H7z M15 4h3v16h-3z',
'STACK':'M3 6c0-4 18-4 18 0s-18 4-18 0v12c0 4 18 4 18 0V6 M3 12c0 4 18 4 18 0',
'CODE':'M6 6l-5 6 5 6 M18 6l5 6-5 6 M15 3L9 21',
'CHEV':'M6 9l6 6 6-6',
'LOCK':'M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 15v2',
'EXTERNAL':'M6 18 18 6 M7 6h11v11',
'RESET':'M3 4v6h6 M3.5 10a8.6 8.6 0 1 1 1 7',
'DOWNLOAD':'M12 2v14 M6 10l6 6 6-6 M3 16v5h18v-5',
'MENU':'M2 5h20M2 12h20M2 19h20'
}
def inject_icons(s):
    for k,d in icons.items():
        fill='currentColor' if k in ['PAUSE','PLAY'] else 'none'
        s=s.replace('@@'+k+'@@',f'<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="{fill}" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round"><path d="{d}"/></svg>')
    return s
def fonts():
    face=''
    for name,f,style,w in [('Inter','inter','normal','100 900'),('Source Serif','serif-normal','normal','200 900'),('Source Serif','serif-italic','italic','200 900'),('IBM Plex Mono','mono','normal','500')]:
        face+=f'@font-face{{font-family:"{name}";font-style:{style};font-weight:{w};font-display:swap;src:url(data:font/woff2;base64,'+b64((ROOT/'type'/(f+'.woff2')).read_bytes())+') format("woff2")}\n'
    return face

def verify_safe(s):
    assert not re.search(r'(?i)\bPB[0-9]{6,}|学号|hf_[a-z0-9]{15,}|sk-[A-Za-z0-9_-]{16,}|[A-Z]:[\\/]+Users[\\/]|Authorization: Bearer',s)
def build():
    SITE.mkdir(exist_ok=True)
    diagnostics.grid(ROOT)
    import shutil
    files={}
    for k,f,g in [('code',E/'ReWater-replay.zip','ReWater-replay.zip'),('csv',E/'results.csv','ReWater-results.csv')]:
        files[k]=b64(f.read_bytes())
        shutil.copyfile(f,SITE/g)
    data=read(ROOT/'results.json')
    assert data['tests']==list(csv.DictReader((E/'results.csv').read_text(encoding='utf8').splitlines()))
    tests=data['tests']
    (SITE/'.nojekyll').touch()
    doc=inject_icons(re.sub(r'\[\[([^|\n]*?)\|([^\]\n]*?)\]\]',bi,source('page.html')))
    js=source('simplex.js').strip()+'\n'+inject_icons(source('app.js')).strip()
    assert '</script' not in js
    payload=compact(dict(**data,demo=read(ROOT/"demo.json"),files=files))
    mark=art.icon_svg()
    def arch(filename):
        return source(filename).replace('<svg ','<svg data-label="Course workflow and verification loop|课程工作流与验算反馈回路" ',1)
    licenses='\n'.join(source(f.relative_to(ROOT)) for f in sorted((ROOT/'type').glob('LICENSE*')))
    tokens=dict(STYLE=fonts()+source('style.css'),LICENSES=licenses,MARK=mark,
        FAV=b64(mark.replace('<svg ','<svg xmlns="http://www.w3.org/2000/svg" ').encode()),
        CONTOURS=art.contours(),NETWORK=art.diagram(),ARCH=arch('method.svg'),ARCHM=arch('method-mobile.svg'),
        DATA=payload,JS=js,DIGEST=b64(hashlib.sha256(js.encode()).digest()))
    for name,path in [('SUPPLY','allocation_network'),('OUTAGES','lane_outages'),('FAIR','fairness_frontier')]:
        tokens[name]='data:image/png;base64,'+b64((ROOT/'figures'/(path+'.png')).read_bytes())
    for k,v in tokens.items():
        assert '@@'+k+'@@' in doc
        doc=doc.replace('@@'+k+'@@',v)
    assert not re.search(r'@@[A-Z]+@@|\[\[[A-Z]',doc)
    verify_safe(doc)
    (SITE/'index.html').write_text(doc,encoding='utf8',newline='\n')
    print(f"Built offline page ({len(doc.encode()):,} bytes). {len(tests)} paired trials. No inbound dependencies.")
if __name__=='__main__':build()

