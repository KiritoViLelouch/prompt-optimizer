"""Derive decoration-only nine-slice rims from measurements of unoccupied outer edge pixels."""
import json
import numpy as np
from PIL import Image, ImageFilter
from reference import ROOT, STATES, read_gold

DEST=ROOT/"src/ui/qt/assets"
PADDING=20
INSIDE=15


def fit(name,s,source,field):
    x,y,w,h=s["shell"];radius=s["radius"]
    yy,xx=np.mgrid[-PADDING:h+PADDING,-PADDING:w+PADDING]
    qx=abs(xx+.5-w/2)-(w/2-radius);qy=abs(yy+.5-h/2)-(h/2-radius)
    outside=np.hypot(np.maximum(qx,0),np.maximum(qy,0))
    distance=outside+np.minimum(np.maximum(qx,qy),0)-radius
    # Pixels with any text, glyph, control or header divider are outside the asset.
    keep=(distance > -INSIDE)&(distance < PADDING)
    for k,box in {**s["shape"],**s["ink"]}.items():
        a,b,bw,bh=box
        overlaps=keep[b-y+PADDING:b-y+PADDING+bh,a-x+PADDING:a-x+PADDING+bw]
        if overlaps.any():raise ValueError(f"{name}: content inside optical rim: {k}")
    dy,dx=np.gradient(distance)
    far=np.maximum(0,PADDING-distance)
    bx=np.rint(x+xx+far*dx).astype(int);by=np.rint(y+yy+far*dy).astype(int)
    bg=source[by,bx].astype(float)
    rgb=source[yy+y,xx+x].astype(float)
    # Inside the rim remove the already-rendered glass instead of painting the
    # original baked dark background over a bright desktop a second time.
    bg=np.where((distance<=.5)[:,:,None],field[np.clip(yy,0,h-1),np.clip(xx,0,w-1)],bg)
    diff=rgb-bg
    need=np.max(np.where(diff>=0,diff/np.maximum(1,255-bg),-diff/np.maximum(1,bg)),axis=-1)
    # Assume the outside matte changes slowly across a 20 px normal. Invert locally;
    # only the exterior residual is extracted. It does not identify the original alpha.
    outer=np.clip(need+.012,0,1)
    reconstructed=np.clip(bg+diff/np.maximum(outer[:,:,None],.001),0,255)
    interior=np.clip((distance+INSIDE)/6,0,1)
    alpha=outer*np.where(distance<=.5,interior,np.clip((PADDING-distance)/5,0,1))
    pixels=np.zeros((*keep.shape,4),np.uint8)
    pixels[:,:,:3]=reconstructed.round().astype(np.uint8)
    pixels[:,:,3]=np.where(keep,np.rint(255*alpha),0).astype(np.uint8)
    pixels[~keep]=0
    DEST.mkdir(exist_ok=True)
    ring=Image.fromarray(pixels)
    # The low-energy exterior scatter must remain smooth when the matte is white.
    blur=ring.convert("RGBa").filter(ImageFilter.GaussianBlur(1.35)).convert("RGBA")
    exterior=Image.fromarray(np.uint8(np.clip((distance-2)/4,0,1)*255))
    Image.composite(blur,ring,exterior).save(DEST/("overlay-rim-"+name+".png"),optimize=True)


if __name__=="__main__":
    raw=np.asarray(read_gold())
    tiles=[]
    for name,state in STATES.items():
        x,y,w,h=state["shell"]
        split=state["header_end"]
        layers=[]
        for rect in ([x,y,w,split-y],[x,split,w,y+h-split]):
            # Low-frequency colour field only. Exclude every measured foreground
            # search window (including punctuation) and an additional 4 px guard.
            a,b,tw,th=rect
            yy,xx=np.mgrid[b:b+th,a:a+tw]
            mask=(xx>x+15)&(xx<x+w-16)&(yy>y+14)&(yy<y+h-16)
            for left,top,bw,bh in [*state["shape"].values(),*state["ink"].values()]:
                mask &= ~((xx>=left-4)&(xx<left+bw+4)&(yy>=top-4)&(yy<top+bh+4))
            sy,sx=np.nonzero(mask[::3,::3])
            sx=a+sx*3;sy=b+sy*3
            tile=np.zeros((13,27,3),np.uint8)
            for j,fy in enumerate(np.linspace(b,b+th-1,13)):
                for i,fx in enumerate(np.linspace(a,a+tw-1,27)):
                    distance=(sx-fx)**2+(sy-fy)**2
                    near=np.argpartition(distance,31)[:32]
                    tile[j,i]=np.median(raw[sy[near],sx[near]],axis=0).round()
            # Fit the tint for real translucency on the declared comparison matte.
            opacity=.82 if b==y else .74
            layers.append(np.asarray(Image.fromarray(tile).resize((tw,th),Image.Resampling.BILINEAR)))
            tint=(tile.astype(float)-(1-opacity)*np.array([25,25,48]))/opacity
            tiles.append(np.uint8(np.clip(tint,0,255).round()))
        fit(name,state,raw,np.vstack(layers))
    Image.fromarray(np.vstack(tiles)).save(DEST/"overlay-fields.png")
    for name,state in STATES.items():
        x,y,w,h=state["shape"]["replace"]
        yy,xx=np.mgrid[y:y+h,x:x+w]
        mask=(xx>x+4)&(xx<x+w-5)&(yy>y+2)&(yy<y+h-3)
        mask &= ~(((xx<x+13)|(xx>x+w-14))&((yy<y+10)|(yy>y+h-11)))
        for key in ("replace_icon","replace_text"):
            a,b,bw,bh=state["ink"][key]
            mask &= ~((xx>=a-3)&(xx<a+bw+3)&(yy>=b-3)&(yy<b+bh+3))
        sy,sx=np.nonzero(mask)
        sy+=y;sx+=x
        tile=np.zeros((11,17,3),np.uint8)
        for j,fy in enumerate(np.linspace(y,y+h-1,11)):
            for i,fx in enumerate(np.linspace(x,x+w-1,17)):
                near=np.argpartition((sx-fx)**2+(sy-fy)**2,17)[:18]
                tile[j,i]=np.median(raw[sy[near],sx[near]],axis=0).round()
        Image.fromarray(tile).save(DEST/("overlay-primary-"+name+".png"))
