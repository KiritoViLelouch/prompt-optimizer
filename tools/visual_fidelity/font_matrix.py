"""Rank installed faces using unscaled native glyph samples and a small translation search."""
from pathlib import Path
import json
import struct
import numpy as np
from PIL import Image, ImageDraw
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QFont, QFontDatabase, QImage, QPainter, QTextLayout
from PySide6.QtWidgets import QApplication
from reference import DIR, LINE1, LUMA, STATES


def mask(a):
    coverage=np.clip((a[:,:,:3]@LUMA-55)/175,0,1)
    yy,xx=np.nonzero(coverage>.30)
    return coverage[yy.min():yy.max()+1,xx.min():xx.max()+1]


def version(raw):
    buf=bytes(raw.fontTable("name")); fmt,n,off=struct.unpack_from(">HHH",buf)
    for i in range(n):
        p,enc,lang,key,size,at=struct.unpack_from(">HHHHHH",buf,6+i*12)
        if p==3 and key==5:return buf[off+at:off+at+size].decode("utf-16-be",errors="replace")
    return "unknown"


def main():
    app=QApplication([])
    out=DIR/"font-comparison";out.mkdir(exist_ok=True)
    installed=set(QFontDatabase.families()); data={}
    for mode in STATES:
        capture=DIR/"baseline"; snap=json.loads((capture/"capture.json").read_text(encoding="utf-8"))["states"][mode]
        d=snap["dpr"];s=STATES[mode]; m,n,w,h=snap["shell"];scale=w*d/s["shell"][2]
        for key,sample,families,sizes in (
            ("line1",LINE1,("Microsoft YaHei UI","Microsoft YaHei","DengXian","SimHei","SimSun","Noto Sans CJK SC"),(12,13,14)),
            ("model_text","GPT-6 Luna",("Segoe UI","Segoe UI Variable Text","Arial","Microsoft YaHei UI","Calibri"),(9,10,11))):
            box=s["ink"][key]; x=(box[0]-s["shell"][0])*scale+m*d;y=(box[1]-s["shell"][1])*scale+n*d
            target=mask(np.array(Image.open(capture/(mode+"-target.png")).crop(tuple(map(round,(x,y,x+box[2]*scale,y+box[3]*scale))))))
            variants=[]
            for family in families:
                if family not in installed:continue
                for px in sizes:
                    for weight in (400,500):
                        for spacing in (-.35,0,.25,.5):
                            f=QFont(family);f.setPixelSize(px);f.setWeight(QFont.Weight(weight))
                            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,spacing)
                            f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
                            im=QImage(730,58,QImage.Format.Format_RGB32);im.setDevicePixelRatio(d);im.fill(Qt.GlobalColor.black)
                            t=QTextLayout(sample,f,im);t.beginLayout();line=t.createLine();line.setLineWidth(700);t.endLayout()
                            p=QPainter(im);p.setPen(Qt.GlobalColor.white);t.draw(p,QPointF(1,1));p.end()
                            rgb=im.convertToFormat(QImage.Format.Format_RGB888)
                            a=np.frombuffer(rgb.bits(),np.uint8).reshape(rgb.height(),rgb.bytesPerLine())[:,:rgb.width()*3].reshape(rgb.height(),rgb.width(),3)
                            actual=mask(a)
                            height=max(target.shape[0],actual.shape[0])+4;width=max(target.shape[1],actual.shape[1])+4
                            ref=np.zeros((height,width));ref[2:2+target.shape[0],2:2+target.shape[1]]=target
                            losses=[]
                            for ox in (1,2,3):
                                for oy in (1,2,3):
                                    canvas=np.zeros_like(ref);canvas[oy:oy+actual.shape[0],ox:ox+actual.shape[1]]=actual
                                    losses.append(float(np.abs(canvas-ref).sum()/target.sum()))
                            raw=line.glyphRuns()[0].rawFont()
                            variants.append((dict(family=family,actual=raw.familyName(),version=version(raw),
                                px=px,weight=weight,spacing=spacing,advance=line.naturalTextWidth(),baseline=line.ascent(),
                                height=line.height(),physical_bbox=actual.shape[::-1],error=round(min(losses),4)),actual))
            variants.sort(key=lambda v:v[0]["error"])
            chosen=[];seen=set()
            for item,bitmap in variants:
                if item["family"] in seen:continue
                seen.add(item["family"]);chosen.append((item,bitmap))
            chart=Image.new("RGB",(800,(len(chosen)+1)*39),"#161a38");draw=ImageDraw.Draw(chart)
            for i,(name,bitmap) in enumerate([("Golden Master",target)]+[(c["family"]+" "+str(c["px"])+"px",v) for c,v in chosen]):
                draw.text((4,39*i+11),name,fill="white")
                chart.paste(Image.fromarray(np.uint8(bitmap*245)),(160,39*i+3))
            chart.save(out/(mode+"-"+key+".png"))
            data[mode+"-"+key]={"target_physical_bbox":target.shape[::-1],"available":sorted(seen),
                                "best_per_family":[c for c,_ in chosen],"all":[v for v,_ in variants]}
    (out/"samples.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    for k,v in data.items():print(k,v["all"][0])
if __name__=="__main__":main()
