"""Vector drawings for the offline page. Coordinates are in the local ground plane."""
from math import sin,cos,pi
from html import escape
from pathlib import Path
P=Path(__file__).resolve().parent

def n(x):return f'{x:.2f}'.rstrip('0').rstrip('.')
def xy(x,y):return n(x)+','+n(y)
def pt(u,v,z=0):return xy(u-v,(u+v)*.455-z)
def tag(name,attrs,body=None):
    return '<'+name+' '+attrs+('/>' if body is None else '>'+body+'</'+name+'>')
def group(s,attrs=''):return tag('g',attrs,s)
def path(d,fill='none',w=1.2,stroke='currentColor',attrs=''):
    return tag('path',f'd="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{w}" '+attrs)
def curve(*p,**kw):return path('M'+' L'.join(pt(*q) for q in p),**kw)
def poly(c,*p,w=1):return curve(*p,p[0],fill=c,w=w)
def ellipse(u,v,z,r,fill,stroke='currentColor',w=1):
    return tag('ellipse',f'cx="{n(u-v)}" cy="{n((u+v)*.455-z)}" rx="{n(r)}" ry="{n(.4*r)}" fill="{fill}" stroke="{stroke}" stroke-width="{w}"')
white='#fbfdff';ink='#2d5480';ice='#e4f2ff';side='#accae7';lt='#f0f6f9'
def box(u,v,z,a,b,h,top=white,right=side,left=ice,w=1):
    x=u+a;y=v+b;k=z+h
    return (poly(left,(u,y,z),(x,y,z),(x,y,k),(u,y,k),w=w)+
            poly(right,(x,v,z),(x,y,z),(x,y,k),(x,v,k),w=w)+
            poly(top,(u,v,k),(x,v,k),(x,y,k),(u,y,k),w=w))
def cylinder(u,v,z,r,h,fill='url(#steel)',top=white,bands=(),w=1.15):
    x=u-v;y=(u+v)*.455-z;a=r*.4
    s=path(f'M{xy(x-r,y-h)} V{n(y)} a{xy(r,a)} 0 0 0 {xy(2*r,0)} V{n(y-h)}',fill,w)
    for j in bands:s+=path(f'M{xy(x-r,y-j)} a{xy(r,a)} 0 0 0 {xy(r*2,0)}','none',.8)
    return s+ellipse(u,v,z+h,r,top,w=w)
def tank(u,v,h,r,color):
    s=cylinder(u,v,1,r,h,bands=[3,h-3])
    s+=cylinder(u,v,1+h,r-2,1,color,color,w=.9)
    s+=ellipse(u,v,h+2,r-5,'none','white',.8)
    s+=curve((u-r*.55,v-r*.55,h+3),(u+r*.55,v+r*.55,h+3),w=2.5,stroke=white)
    s+=curve((u,v,h+3),(u,v,h+9),w=1.3)+ellipse(u,v,h+9,2,white,w=.7)
    x=u-v-r*.48;y=(u+v)*.455+r*.35
    for a in [0,4]:s+=path(f'M{xy(x+a,y-1)} v-{h+3}',w=1)
    for b in range(3,h+1,3):s+=path(f'M{xy(x,y-b)} h4',w=.65)
    return s
def plinth(size=1):
    s=box(-41,-34,-8,82,68,3,'#d3e6ef','#d3e6ef','#d3e6ef',0)
    s+=box(-41,-34,-5,82,68,5,'#f7fbfd','#a1bdda','#d7e6f5',1.15)
    for u in range(-34,40,10):
        s+=curve((u,-32,.2),(u,32,.2),stroke='#d2e2ec',w=.7)
    for v in range(-27,32,10):
        s+=curve((-39,v,.2),(39,v,.2),stroke='#d2e2ec',w=.7)
    return s
def linepipe(*pts,r=5):
    return ''.join(curve(*pts,w=w,stroke=color) for w,color in ((r+2,'currentColor'),(r,'#cfe0ec'),(r*.36,'white')))
def tower(u,v,r,h):
    x=u-v;y=(u+v)*.455-6
    def p(a,b):return xy(x+r*a,y-h*b)
    s=cylinder(u,v,1,r+1,6,'#688fae',side,bands=[1])
    for i in range(10):
        a=(i+.5)/10*pi
        s+=path(f'M{xy(x+(r+.5)*cos(a),y+.4*r*sin(a))} v4',w=.65,stroke=ice)
    s+=path(f'M{p(-1,0)} Q{p(-.45,.55)} {p(-.73,1)} L{p(.73,1)} Q{p(.45,.55)} {p(1,0)} a{xy(r,.4*r)} 0 0 1 {xy(-r*2,0)}Z','url(#steel)')
    for j in range(1,10):
        a=j/10*pi;f=cos(a)
        s+=path(f'M{p(f,-sin(a)*r*.4/h)} Q{p(f*.45,.55-sin(a)*r*.22/h)} {p(f*.73,1-sin(a)*r*.3/h)}',w=.7,stroke='#6592b6')
    s+=cylinder(u,v,h+4,r*.76,3,side,'#739cc0')
    s+=ellipse(u,v,h+7,r*.58,'#336591','#dfeeff',1.2)
    return s
def factory(u,v,a,b,h,col):
    s=box(u,v,1,a,b,h,white,col,'#edf6fc')
    k=h+1
    for i in range(4):
        x=u+i*a/4
        s+=poly(col,(x,v+b,k),(x+a/4,v+b,k+7),(x+a/4,v+b,k))
        s+=poly(white,(x,v,k),(x+a/4,v,k+7),(x+a/4,v+b,k+7),(x,v+b,k))
    for delta in [0,8]:
        for i in range(0,a-6,7):
            x=u+i+3;y=v+b
            s+=poly('#719ebf',(x,y,k-8-delta),(x+4,y,k-8-delta),(x+4,y,k-4-delta),(x,y,k-4-delta),w=.7)
    for j in range(4):s+=curve((u+a,v+j*4+3,k-6),(u+a,v+j*4+3,3),w=.9)
    return s
def tree(u,v):
    return (ellipse(u,v,.7,5,'#d1e9de','none')+curve((u,v,0),(u,v,9),stroke='#41686d',w=1.5)+
        path(f'M{pt(u,v,5)} c-8,-1 -4,-14 0,-16 c4,1 8,15 0,16Z','#93d6c1',1,'#357d77')+
        curve((u,v,6),(u,v,13),stroke='#387d75',w=.7))
def pool(u,v,a,b):
    s=box(u,v,0,a,b,8)
    s+=poly('#5bc5cc',(u+2,v+2,8),(u+a-2,v+2,8),(u+a-2,v+b-2,8),(u+2,v+b-2,8))
    for i in range(3,a-3,5):
        s+=curve((u+i,v+3,8),(u+i,v+b-3,8),w=.7,stroke='white')
    return s
def platform(name):
    s=plinth()
    if name=='east':
        s+=box(-36,-25,0,36,22,20,white,'#96b8d9')
        s+=box(-37,-26,20,38,24,2,ice,'#407ab9','#538dcb')
        s+=box(-32,-20,22,13,7,5)
        for i in range(5):s+=box(-33+6*i,-3,9,3,1,7,'#538aca','#538aca','#538aca',.6)
        s+=linepipe((-29,2,2),(-29,20,2),(-10,20,2),(-10,20,12))
        s+=tank(14,-16,22,18,'#4596e5')+tank(5,14,22,22,'#5cacec')
        s+=linepipe((28,-7,10),(32,-7,10),(32,-7,4),(32,8,4),(40,8,4),r=3)
        s+=tree(-35,12)+tree(-26,27)
    if name=='west':
        s+=box(-36,-24,0,39,43,10,'#cdeeea','#9ed8dc','#daf6f2')
        for i in range(2):
            for j in range(2):s+=cylinder(-25+17*i,-15+18*j,11,10,14,'url(#mint)','#70caba',bands=[4,11])
        s+=linepipe((-29,24,6),(20,24,6),(20,24,11),(27,24,11),r=4)
        s+=pool(10,-25,24,33)+pool(10,10,24,12)
        s+=tree(28,29)+tree(-35,27)
    if name=='cool':
        s+=box(-33,-19,0,23,27,13,white,side)
        s+=linepipe((-35,19,6),(-17,19,6),(-17,10,6),(26,10,6),r=4)
        s+=tower(4,-16,19,48)+tower(-4,14,22,52)
        s+=box(20,-6,0,14,21,14,ice)
        for i in range(3):s+=curve((21,15,6+i*2),(32,15,6+i*2),stroke='#608cb4',w=1)
        s+=tree(30,24)+tree(-30,25)
    if name=='wash':
        s+=cylinder(-24,-21,1,6,39,bands=[30,32,35])
        s+=cylinder(-10,-23,1,6,48,bands=[39,41,44])
        s+=factory(-30,-5,44,24,23,'#9fbee2')
        s+=pool(16,-19,19,34)
        s+=linepipe((-21,23,6),(16,23,6),(16,20,6),(16,20,12),(24,20,12),r=4)
        s+=tree(32,27)+tree(-32,26)
    if name=='emergency':
        s+=tank(-13,-9,25,21,'#f4ad62')
        s+=tank(19,6,20,17,'#ffca80')
        s+=linepipe((-13,11,8),(-13,23,8),(24,23,8),(24,23,2),r=4)
        s+=tree(-30,18)
    return s
def icon_svg():
    return '''<svg viewBox="0 0 40 36" width="40" height="36" fill="none" aria-hidden="true">
<g stroke-linecap="round" stroke-width="3.5"><path d="M3 14C10 14 12 3 20 3s10 11 17 11" stroke="#1359ad"/><path d="M3 21C10 21 12 10 20 10s10 11 17 11" stroke="#287ed4"/><path d="M3 28C10 28 12 17 20 17s10 11 17 11" stroke="#09998c"/></g></svg>'''
def contours():
    # Two banks of diverging ripples, with central space reserved for the title.
    s=''
    for j in range(2):
        for i in range(38):
            t=i/37
            y=56+183*t
            if j==0:d=f'M-25 {y} C140 {y+161-325*t} 191 {y-18+180*t} 485 {y+85-52*t}'
            else:d=f'M-25 {y+14} C128 {y-148+303*t} 205 {y+23-139*t} 492 {y+25+10*t}'
            s+=path(d,w=.9,stroke='url(#bank)',attrs=('transform="translate(1440,0) scale(-1,1)"' if j else ''))
    return '''<svg class="contours" viewBox="0 0 1440 330" preserveAspectRatio="none" aria-hidden="true"><defs>
<linearGradient id="bank" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="432" y2="0"><stop stop-color="#519ad4" stop-opacity=".45"/><stop offset=".58" stop-color="#60b3c1" stop-opacity=".2"/><stop offset="1" stop-color="#579dea" stop-opacity="0"/></linearGradient></defs>'''+s+'</svg>'
def label(en,zh,x,y,size=14,w=600):
    return f'<text data-en="{escape(en)}" data-zh="{escape(zh)}" x="{x}" y="{y}" font-size="{size}" font-weight="{w}" text-anchor="middle" fill="#1b354e">{escape(en)}</text>'
def diagram():
    s='''<svg class="plant" viewBox="0 0 720 412" role="img" aria-labelledby="plantTitle plantDesc" stroke-linecap="round" stroke-linejoin="round">
<title id="plantTitle" data-en="Optimized water routes" data-zh="最优配水线路">Optimized water routes</title><desc id="plantDesc"></desc>
<defs>
<linearGradient id="steel"><stop stop-color="#b5d4ea"/><stop offset=".35" stop-color="#fff"/><stop offset=".66" stop-color="#deebf7"/><stop offset="1" stop-color="#90accb"/></linearGradient>
<linearGradient id="mint"><stop stop-color="#93d0d0"/><stop offset=".3" stop-color="#fff"/><stop offset="1" stop-color="#6eb5b6"/></linearGradient>
</defs>'''
    paths=[
        ('M140 92 H582',318,92),
        ('M130 113H194Q211 113 223 121L407 240Q419 248 433 248H590',253,141),
        ('M129 249H194Q211 249 223 241L407 122Q419 114 433 114H590',253,221),
        ('M142 270H583',318,270),
        ('M364 332H453Q469 332 469 316V154Q469 133 489 133H543Q551 133 561 128L612 103',469,183),
        ('M358 352H510Q525 352 525 337V306Q525 292 539 292H575',473,352)]
    for j,(d,x,y) in enumerate(paths):
        s+=group(path(d,w=16,stroke='#f8fbff',attrs='class="outline"')+path(d,w=8,stroke='currentColor',attrs='class="base"')+path(d,w=2,stroke='#fff',attrs='class="pulse"'),f'id="p{j}" class="pipe source{j//2}"')
    for j,(d,x,y) in enumerate(paths):
        s+=group(f'<rect x="-28" y="-12" width="56" height="24" fill="#fff" stroke="currentColor" stroke-width="1" rx="6"/><text id="v{j}" x="0" y="5" font-size="13.5" font-weight="600" fill="currentColor" text-anchor="middle"></text>',f'class="flowLabel source{j//2}" transform="translate({x} {y})"')
    for j,(name,en,zh,x,y,c,sc) in enumerate([
        ('east','East plant','东厂',101,98,ink,1.04),('west','West plant','西厂',101,276,'#246577',1.04),
        ('cool','Cooling','冷却车间',618,98,ink,1.04),('wash','Washing','清洗车间',618,276,ink,1.04),
        ('emergency','Emergency water','应急补水',352,343,'#886044',.73)]):
        s+=group(platform(name),f'color="{c}" transform="translate({x},{y}) scale({sc})"')
        ly=y+(54 if j==4 else 63)
        s+=label(en,zh,x,ly,16)
        if j<4:s+=f'<text id="sum{j}" x="{x}" y="{ly+19}" font-size="14" fill="#456077" text-anchor="middle"></text>'
    return s+'</svg>'
if __name__=='__main__':
    for name,draw in [('network',diagram),('contours',contours),('mark',icon_svg)]:
        (P/(name+'.svg')).write_text(draw(),encoding='utf8')

