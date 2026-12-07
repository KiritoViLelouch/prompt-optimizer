"""Locked measurements in original image coordinates. XYWH rectangles have exclusive far edges."""
from pathlib import Path
import hashlib
import json

import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
DIR=ROOT/"design/overlay-fidelity"
GOLD=ROOT/"design/reference/02-Compact-Overlay.png"
SHA="28e613d32e115d93f9fd9fe9961260f01d1d5d453b9d7f800f1f06f0e42ee921"
LINE1="帮我检查当前项目，找出可以改进的地方，并给出清晰、"
LINE2="可执行的优化建议。"
# Search windows for connected ink, separate from measured ink boxes.
STATES={
 "R0":dict(shell=[39,179,748,286],crop=[17,157,792,330],width=352,header_end=253,radius=27,
  shape=dict(model=[239,199,183,40], regen=[404,380,80,61],pencil=[504,380,80,61],replace=[605,380,158,61]),
  ink=dict(star=[73,196,45,45], title=[130,201,64,38],divider=[211,204,7,32],
    model_icon=[255,202,32,33],model_text=[291,202,122,32],pin=[670,201,30,34],close=[735,202,29,34],
    line1=[76,274,678,42],line2=[76,316,300,44],regen_icon=[427,391,36,37],pencil_icon=[525,392,38,36],
    replace_icon=[631,393,40,36],replace_text=[677,393,62,38]),
  roi=dict(header=[445,208,140,31],body=[110,365,225,57],tool=[412,397,12,25],primary=[613,395,12,32]),
  sections=dict(top=[400,179,0,1],bottom=[399,464,0,-1],left=[39,317,1,0],right=[786,312,-1,0])),
 "R1":dict(shell=[836,178,759,448],crop=[815,157,801,490],width=374,header_end=252,radius=28,
  shape=dict(model=[1037,198,183,41],feedback=[861,361,710,90],natural=[862,464,114,43],
    concise=[996,464,113,43],detailed=[1129,464,113,43],steps=[1262,464,134,43],
    depth=[862,540,227,61],regen=[1208,540,174,61],replace=[1404,539,167,62]),
  ink=dict(star=[870,193,46,48],title=[925,200,67,40],divider=[1009,203,8,33],
    model_icon=[1052,201,33,34],model_text=[1089,202,125,32],pin=[1470,200,35,35],close=[1535,201,27,34],
    line1=[873,261,687,40],line2=[873,304,310,37],placeholder=[876,380,560,32],count=[1488,414,70,29],
    layers=[880,550,37,38],depth_text=[928,551,96,35],chevron=[1044,551,30,32],
    regen_icon=[1234,551,38,37],regen_text=[1281,553,82,34],replace_icon=[1433,551,42,38],replace_text=[1487,551,68,38]),
  roi=dict(header=[1250,206,145,33],body=[1150,311,232,37],feedback=[950,418,355,20],
   chip=[866,482,10,13],depth=[871,556,9,25],tool=[1216,555,13,28],primary=[1413,554,12,32]),
  sections=dict(top=[1190,178,0,1],bottom=[1100,625,0,-1],left=[836,383,1,0],right=[1594,420,-1,0]))}
LUMA=np.array([.2126,.7152,.0722])


def read_gold():
    if hashlib.sha256(GOLD.read_bytes()).hexdigest()!=SHA: raise ValueError("Unexpected Golden Master")
    im=Image.open(GOLD)
    assert im.size==(2046,768) and im.mode=="RGB"
    return im


def xyxy(box):
    x,y,w,h=map(int,box)
    return x,y,x+w,y+h


def detect_ink(a,box,kind):
    x,y,w,h=box
    rgb=a[y:y+h,x:x+w,:3].astype(float)
    lum=rgb@LUMA
    # Low-contrast divider and coloured star use separate frozen thresholds.
    mask=lum>(58 if kind=="divider" else 80 if kind in ("star","count","placeholder") else 135)
    if kind=="star": mask=(rgb[:,:,2]>148)&((rgb[:,:,2]-rgb[:,:,0]>25)|(lum>150))
    if not mask.any():return None
    yy,xx=np.nonzero(mask)
    return [x+int(xx.min()),y+int(yy.min()),int(np.ptp(xx))+1,int(np.ptp(yy))+1]


def main():
    im=read_gold(); a=np.array(im); dest=DIR/"reference";dest.mkdir(exist_ok=True,parents=True)
    spec=dict(original_sha256=SHA,original_size=im.size,original_mode=im.mode,metadata=list(im.info),
              color_space_assumption="sRGB numeric. Original PNG has no ICC, sRGB or gAMA chunk.",
              lock=dict(geometry_max_dip=1,ink_position_max_dip=1,color_deltaE00_median=2,
                 color_deltaE00_p95=4,peak_position_and_fwhm_max_dip=1,wrap=[LINE1,LINE2]),
              convention="XYWH physical pixels, exclusive far edge. Shell is centre of rim (scanline extrema); shapes are transitions at mid-edge. Raw shells ±1px, low contrast button edges ±2px, ink thresholds ±1px. Crop includes ~one native 10-DIP shadow margin. Long-range baked backdrop cannot be unmixed.",
              mask="Full unmasked images included. Summary color error on exposed reference shell only (rounded corners excluded). Outside matte is unknown. No inner/control/text masks in global metric.",
              states={})
    for name,s in STATES.items():
        out=dest/(name+"-crop.png"); im.crop(xyxy(s["crop"])).save(out)
        scale=s["width"]/s["shell"][2]
        ink={k:detect_ink(a,b,k) for k,b in s["ink"].items()}
        boxes={**s["shape"],**ink}
        logical={k:[round((r[0]-s["shell"][0])*scale,3),round((r[1]-s["shell"][1])*scale,3),
                    round(r[2]*scale,3),round(r[3]*scale,3)] for k,r in boxes.items() if r}
        profiles={k:[a[y+j*dy,x+j*dx].tolist() for j in range(-15,26)]
                  for k,(x,y,dx,dy) in s["sections"].items()}
        samples={}
        for k,(x,y,w,h) in s["roi"].items():
            # RGB median across a narrow strip, every source row retained.
            samples[k]=np.median(a[y:y+h,x:x+w],axis=1).round().astype(int).tolist()
        spec["states"][name]={**s,"ink_bbox":ink,"reference_dip_relative_to_shell":logical,
            "source_to_dip":scale,"crop_sha256":hashlib.sha256(out.read_bytes()).hexdigest(),
            "ink_row_advance_px":ink["line2"][1]-ink["line1"][1],"material_scanlines":samples,
            "edge_rgb_offsets_minus15_to_plus25":profiles}
    (DIR/"overlay-spec.json").write_text(json.dumps(spec,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")

if __name__=="__main__":main()
