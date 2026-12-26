"""Typeset the full-size proof. The three illustrations are placed intact, with no retouching."""
from pathlib import Path
from dataclasses import dataclass
import subprocess

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "output/pdf/人像摆姿速查卡-试印样张.pdf"
PNG = ROOT / "output/png/人像摆姿速查卡-试印样张"
TMP = ROOT / "tmp/pdfs"
for folder in [PDF.parent, PNG.parent, TMP]:
    folder.mkdir(exist_ok=True,parents=True)

for key, name, index in (
    ("Song","Supplemental/Songti.ttc",0), ("Hei","STHeiti Medium.ttc",1),
    ("Body","STHeiti Light.ttc",1), ("Num","Avenir Next.ttc",0),
    ("Eng","Avenir Next.ttc",2), ("Roman","Avenir Next.ttc",5)):
    pdfmetrics.registerFont(TTFont(key, '/System/Library/Fonts/'+name, subfontIndex=index))

W,H=A4
ink='#20252D'
body='#262E35'
secondary='#46525E'
light='#BEC4C9'
rose='#9C3C50'
ocean='#355E87'
green='#1B6C63'
white='#FFFFFF'
MARGIN=9
PITCH=65
CARD_W=62
CARD_H=65

@dataclass
class Pose:
    code: str
    group: str
    color: str
    title: str
    actions: tuple
    eyes: str
    camera: str
    # Visual extents on the original 1024 x 1536 sheet, used for optical centering.
    box: tuple

poses = [
    Pose('A01','站姿',rose,'交叉点地',('右手插兜','右脚跨到左脚前','脚尖点地'),'看镜头浅笑','正面腰高平拍',(259,15,691,1503)),
    Pose('B01','坐姿',ocean,'侧坐伸腿',('坐在凳沿','左脚前伸','双手叠在膝上'),'低头看手背','斜前方45°平拍',(93,42,941,1455)),
    Pose('C05','其他',green,'行走回眸',('往前走两步','向左转肩','回头笑一下'),'越肩看镜头','左后方跟拍',(146,22,767,1496)),
]
c=Canvas(str(PDF),pagesize=A4, pageCompression=1, initialFontName='Body')
c.setTitle('人像摆姿速查卡 | A4 试印样张')
c.setAuthor('人像摆姿')
c.setSubject('站姿、坐姿、行走回眸 • 三张全身插画与两组原尺寸排版')
c.setViewerPreference('PrintScaling','None')

def X(x): return x*mm
def Y(y): return H-y*mm
def line(x,y,x2,y2,color=light,width=.5):
    c.setLineWidth(width)
    c.setStrokeColor(HexColor(color))
    c.line(X(x),Y(y),X(x2),Y(y2))

def label(x,y,s,font='Body',size=9,color=ink,align='l',spacing=0,maxwidth=None):
    face=pdfmetrics.getFont(font).face
    for ch in s:
        assert ord(ch) in face.charToGlyph,(ch,font)
    width=(pdfmetrics.stringWidth(s,font,size)+(len(s)-1)*spacing)/mm
    if maxwidth is not None: assert width <= maxwidth, (s,width,maxwidth)
    x -= {'c':.5,'r':1,'l':0}[align]*width
    assert x>=7.99 and x+width<=202.01,(s,x,width)
    t=c.beginText(X(x),Y(y))
    t.setFillColor(HexColor(color))
    t.setFont(font,size)
    t.setCharSpace(spacing)
    t.textOut(s)
    t.setCharSpace(0)
    c.drawText(t)
    return width

def art(p,center_x,center_y,width,height):
    l,t,r,b=p.box
    scale=min(width/(r-l),height/(b-t))
    xx=center_x-(l+r)/2*scale
    yy=center_y-(t+b)/2*scale
    c.saveState()
    # Clip only empty paper, so the illustration never overwrites the surrounding type.
    path=c.beginPath()
    path.rect(X(center_x-width*.5-.6),Y(center_y+height*.5+1.05),X(width+1.2),X(height+2.1))
    c.clipPath(path,stroke=0)
    c.drawImage(str(ROOT / ('assets/poses/'+p.code+'.png')),X(xx),Y(yy+1536*scale),X(1024*scale),X(1536*scale))
    c.restoreState()

def icon(x,y,kind,color,w=4.05):
    c.saveState()
    c.translate(X(x),Y(y))
    c.scale(w*mm/24,w*mm/24)
    c.setLineWidth(1.75)
    c.setLineJoin(1)
    c.setLineCap(1)
    c.setStrokeColor(HexColor(color))
    c.setFillColor(HexColor(color))
    path=c.beginPath()
    if kind=='eyes':
        path.moveTo(1,0)
        path.curveTo(6.8,9.4,17.2,9.4,23,0)
        path.curveTo(17.2,-9.4,6.8,-9.4,1,0)
        path.close()
        c.drawPath(path)
        c.circle(12,0,3.15,stroke=0,fill=1)
    elif kind=='camera':
        path.moveTo(3.5,5.5)
        path.lineTo(7,5.5)
        path.lineTo(9,8.7)
        path.lineTo(15,8.7)
        path.lineTo(17,5.5)
        path.lineTo(20.5,5.5)
        path.curveTo(22,5.5,22.7,4.8,22.7,3.3)
        path.lineTo(22.7,-6.2)
        path.curveTo(22.7,-7.7,22,-8.4,20.5,-8.4)
        path.lineTo(3.5,-8.4)
        path.curveTo(2,-8.4,1.3,-7.7,1.3,-6.2)
        path.lineTo(1.3,3.3)
        path.curveTo(1.3,4.8,2,5.5,3.5,5.5)
        path.close()
        c.drawPath(path)
        c.circle(12,-1.4,4.05)
    c.restoreState()

def frame(x,y,p):
    line(x,y,x+CARD_W,y,p.color,1.1)
    line(x,y+CARD_H,x+CARD_W,y+CARD_H,light,.5)
    line(x,y,x,y+CARD_H,light,.42)
    line(x+CARD_W,y,x+CARD_W,y+CARD_H,light,.42)

def direction(x,y,text,size):
    if '45°' in text:
        prefix,suffix=text.split('45°')
        dx=label(x,y,prefix,'Body',size,body)+.42
        dx+=label(x+dx,y,'45°','Roman',size,body)+.32
        assert dx+label(x+dx,y,suffix,'Body',size,body)<21.8
    else:
        label(x,y,text,'Body',size,body,maxwidth=21)

def portrait(x,y,p):
    frame(x,y,p)
    art(p,x+31,y+22.8,32,41.5)
    label(x+3.1,y+7.6,p.code,'Num',14,p.color)
    label(x+3.5,y+12.4,p.group,'Hei',8.4,p.color,spacing=.55)
    label(x+31,y+49.35,p.title,'Song',12.2,ink,'c',.65)
    label(x+31,y+54.92,'，'.join(p.actions),'Body',9.05,body,'c',maxwidth=57.5)
    # Common optical axes for all three pairs of gaze and camera instructions.
    icon(x+4.2,y+60.16,'eyes',p.color)
    label(x+9.7,y+61.25,p.eyes,'Body',8.4,body,maxwidth=21)
    line(x+31,y+58.63,x+31,y+61.8,light,.48)
    icon(x+34.5,y+60.16,'camera',p.color)
    direction(x+40,y+61.25,p.camera,8.4)

def side(x,y,p):
    frame(x,y,p)
    art(p,x+16.2,y+32.5,28.6,57.8)
    tx=x+33.05
    label(tx,y+9.2,p.code,'Num',14,p.color)
    label(tx+12.9,y+8.88,p.group,'Hei',8.6,p.color,spacing=.48)
    label(tx,y+17.23,p.title,'Song',13.8,ink,spacing=.64)
    for row,wording in enumerate(p.actions):
        label(tx,y+25.1+row*5.45,wording,'Body',9.65,body,maxwidth=27.2)
    line(tx,y+41.6,tx+25.1,y+41.6,'#C6CCD0',.5)
    for row,(kind,wording) in enumerate([('eyes',p.eyes),('camera',p.camera)]):
        y0=y+48.1+row*7.14
        icon(tx,y0,kind,p.color,4.15)
        direction(tx+5.48,y0+1.07,wording,8.75)

def header():
    label(9,16.5,'人像摆姿速查卡','Song',23,ink,spacing=1.24)
    line(72.7,10.3,72.7,16.55,rose,.74)
    label(76.4,15.54,'试印样张','Hei',10.2,rose,spacing=.85)
    label(201,15.9,'左右均以模特自身为准','Body',9.5,secondary,'r',spacing=.16)
    line(9,21,201,21,ink,.85)
    for i,p in enumerate(poses):
        x=MARGIN+PITCH*i+31
        height=79 if i!=1 else 70
        art(p,x,104.8-height/2,55,height)
        label(x-3.25,113.45,p.code,'Num',11.6,p.color,'r')
        line(x-.88,110,x-.88,113.85,light,.62)
        label(x+1.5,113.27,p.group,'Hei',9.6,ink,spacing=.7)

def legend(y,no,description,notes):
    label(9,y,no,'Num',12,ink)
    line(16.45,y-3.28,16.45,y+.38,light,.7)
    label(18.58,y-.12,description,'Hei',10.9,ink,spacing=.4)
    label(201,y-.15,notes,'Body',8.7,secondary,'r',spacing=.12)

def footer():
    label(9,286.25,'A4 竖向打印，请选择「实际大小」或 100% 缩放。','Body',8.9,secondary)
    label(147,286.23,'50 mm','Eng',8.55,secondary,'r')
    line(151,285.0,201,285.0,secondary,.5)
    for k in range(11):
        line(151+k*5,285-(1.07 if k%2==0 else .58),151+k*5,285+(1.07 if k%2==0 else .58),secondary,.57)

header()
legend(124.5,'01','上图下文','成品原尺寸     /     每面 3 列 × 4 行')
legend(202,'02','左图右文','成品原尺寸     /     每面 3 列 × 4 行')
for i,pose in enumerate(poses):
    portrait(MARGIN+i*PITCH,129,pose)
    side(MARGIN+i*PITCH,206.5,pose)
footer()
c.showPage()
c.save()
for out,dpi in ((TMP/'preview',150),(PNG,300)):
    subprocess.run(['pdftoppm','-png','-singlefile','-r',str(dpi),str(PDF),str(out)],check=True)
print(PDF)
