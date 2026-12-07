"""Compare untouched native desktop PNGs with a single isotropic resample of the master."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from reference import DIR, LUMA, STATES, detect_ink, read_gold


def lab(rgb):
    rgb=rgb.astype(float)/255
    linear=np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
    xyz=(linear@np.array([[.4124564,.2126729,.0193339],[.3575761,.7151522,.1191920],
                          [.1804375,.0721750,.9503041]]))/np.array([.95047,1,1.08883])
    t=6/29
    f=np.where(xyz>t**3,np.cbrt(xyz),xyz/(3*t*t)+4/29)
    return np.stack((116*f[...,1]-16,500*(f[...,0]-f[...,1]),200*(f[...,1]-f[...,2])),axis=-1)


def de00(a,b):
    l1,a1,b1=np.moveaxis(a,-1,0);l2,a2,b2=np.moveaxis(b,-1,0)
    c=(np.hypot(a1,b1)+np.hypot(a2,b2))/2
    g=.5*(1-np.sqrt(c**7/(c**7+25**7)))
    u1,u2=a1*(1+g),a2*(1+g)
    c1,c2=np.hypot(u1,b1),np.hypot(u2,b2)
    h1,h2=np.arctan2(b1,u1)%(2*np.pi),np.arctan2(b2,u2)%(2*np.pi)
    dh=h2-h1
    zero=c1*c2==0
    dh=np.where(zero,0,(dh+np.pi)%(2*np.pi)-np.pi)
    H=np.where(zero,h1+h2,(h1+h2)/2+np.where(abs(h1-h2)>np.pi,np.where(h1+h2<2*np.pi,np.pi,-np.pi),0))
    L=(l1+l2)/2; C=(c1+c2)/2
    T=1-.17*np.cos(H-np.pi/6)+.24*np.cos(2*H)+.32*np.cos(3*H+np.pi/30)-.20*np.cos(4*H-np.deg2rad(63))
    dL=(l2-l1)/(1+.015*(L-50)**2/np.sqrt(20+(L-50)**2))
    dC=(c2-c1)/(1+.045*C)
    dH=2*np.sqrt(c1*c2)*np.sin(dh/2)/(1+.015*C*T)
    rt=-2*np.sqrt(C**7/(C**7+25**7))*np.sin(np.deg2rad(60)*np.exp(-((np.rad2deg(H)-275)/25)**2))
    return np.sqrt(np.maximum(0,dL*dL+dC*dC+dH*dH+rt*dC*dH))


def quant(v):
    return {k:round(float(x),3) for k,x in zip(("median","p95"),np.percentile(v,[50,95]))}


def compare(folder,name,s,state,im,spec,expected_dpr):
    d=state["dpr"]
    if not np.isclose(d,expected_dpr): raise ValueError("DPR differs from requested comparison")
    x,y,sw,sh=s["shell"]; m,n,w,h=state["shell"]; scale=w*d/sw
    actual=Image.open(folder/(name+"-desktop.png")).convert("RGB")
    nominal=(actual.width,round(2*n*d+sh*scale))
    # An isotropic inverse map. Only the design is resampled. Keep both native extents.
    bounds=(x-m*d/scale,y-n*d/scale,x+(nominal[0]-m*d)/scale,y+(nominal[1]-n*d)/scale)
    target=im.transform(nominal,Image.Transform.EXTENT,bounds,Image.Resampling.BICUBIC)
    target.save(folder/(name+"-target.png"))
    native_bounds=(bounds[0],bounds[1],x+(actual.width-m*d)/scale,y+(actual.height-n*d)/scale)
    native_target=im.transform(actual.size,Image.Transform.EXTENT,native_bounds,Image.Resampling.BICUBIC)
    native_target.save(folder/(name+"-target-native.png"))
    size=(max(target.width,actual.width),max(target.height,actual.height))
    def canvas(img):
        c=Image.new("RGB",size,(25,25,48));c.paste(img);return c
    ref,real=canvas(target),canvas(actual)
    pair=Image.new("RGB",(size[0]*2,size[1]));pair.paste(ref);pair.paste(real,(size[0],0))
    pair.save(folder/(name+"-pair.png"))
    Image.blend(native_target,actual,.5).save(folder/(name+"-overlay.png"))
    a,b=np.array(ref),np.array(real)
    delta=np.abs(a.astype(float)-b.astype(float))
    native_delta=np.abs(np.asarray(native_target,dtype=int)-np.asarray(actual,dtype=int))
    Image.fromarray(native_delta.astype("uint8")).save(folder/(name+"-diff.png"))
    edges=[np.array(v.convert("L").filter(ImageFilter.FIND_EDGES)).astype(int) for v in (ref,real)]
    edge=np.abs(edges[0]-edges[1])
    native_edges=[np.array(v.convert("L").filter(ImageFilter.FIND_EDGES)).astype(int) for v in (native_target,actual)]
    Image.fromarray(np.abs(native_edges[0]-native_edges[1]).astype("uint8")).save(folder/(name+"-edges.png"))
    mask=Image.new("L",size); draw=ImageDraw.Draw(mask)
    draw.rounded_rectangle((round(m*d),round(n*d),round(m*d+w*d)-1,round(n*d+sh*scale)-1),
                           radius=round(s["radius"]*scale),fill=255)
    valid=np.array(mask)!=0
    roi={}
    def transform(r):
        return [(r[0]-x)*scale+m*d,(r[1]-y)*scale+n*d,r[2]*scale,r[3]*scale]
    geom={}
    for k,r in s["shape"].items():
        native=state["controls"].get(k)
        ref_dip=np.array(transform(r))/d
        geom[k]=dict(reference_dip=ref_dip.round(2).tolist(),actual_dip=native,
                     delta_dip=(np.array(native)-ref_dip).round(2).tolist() if native else None)
    for k,r in s["roi"].items():
        px,py,pw,ph=map(round,transform(r))
        cut=np.s_[py:py+max(1,ph),px:px+max(1,pw)]
        v=de00(lab(a[cut]),lab(b[cut]))
        roi[k]={**quant(v),"native_median_rgb":np.median(b[cut],axis=(0,1)).tolist(),
                "target_median_rgb":np.median(a[cut],axis=(0,1)).tolist()}
    def profile(data,px,py,dx,dy):
        offsets=np.arange(-8,13); vs=data[py+offsets*dy,px+offsets*dx]@LUMA
        # Local peak around the rim; half-prominence between median far ends.
        i=4+int(np.argmax(vs[4:13])); level=(vs[i]+np.median(np.r_[vs[:3],vs[-3:]]))/2
        lo=hi=i
        while lo>0 and vs[lo-1]>=level:lo-=1
        while hi<len(vs)-1 and vs[hi+1]>=level:hi+=1
        return dict(offset_px=int(offsets[i]),fwhm_px=hi-lo+1,peak_luma=round(vs[i],2),luma=np.round(vs,1).tolist())
    profiles={}
    graph=Image.new("RGB",(480,72*4),"#161828");pen=ImageDraw.Draw(graph)
    for j,(k,(sx,sy,dx,dy)) in enumerate(s["sections"].items()):
        px,py,*_=map(round,transform((sx,sy,0,0)))
        # A global height error is separately reported; sample material at each real edge.
        own_y=py+round((h*d-sh*scale)) if k=="bottom" else py
        profiles[k]={"target":profile(a,px,py,dx,dy),"actual":profile(b,px,own_y,dx,dy)}
        for key,col in (("target","#92d9ff"),("actual","#f3a3ee")):
            list_y=profiles[k][key]["luma"]
            pen.line([(60+i*18,j*72+65-v*.235) for i,v in enumerate(list_y)],fill=col,width=2)
        pen.text((3,j*72+12),k,fill="white")
    graph.save(folder/(name+"-profiles.png"))
    inks={}
    for k,r in spec["ink_bbox"].items():
        if not r:continue
        bb=transform(r);px,py,pw,ph=map(round,bb)
        # Search margin fixed a priori; line extents use actual document control, avoiding other lines.
        search=[max(0,px-5),max(0,py-5),pw+10,ph+10]
        if k in ("line1","line2"):
            bx,by,bw,bh=state["controls"]["body"]
            # The glyph's nominal height is not typographic leading. Split actual visible
            # ink at the measured blank scanlines inside the live result control.
            ix,iy,iw,ih=[round(t*d) for t in (bx,by,bw,bh)]
            body=b[iy:iy+ih,ix:ix+iw]
            rows=np.flatnonzero((body@LUMA>135).any(axis=1))
            runs=[g for g in np.split(rows,np.where(np.diff(rows)>2)[0]+1) if len(g)>2]
            idx=int(k[-1])-1
            if len(runs)>idx:
                group=runs[idx]
                search=[ix,iy+int(group[0]),iw,int(group[-1]-group[0])+1]
        if k=="placeholder":
            fx,fy,fw,fh=state["controls"]["feedback"]
            # Include the full placeholder width; exclude border, glint tip and counter.
            search=[round((fx+8)*d),round((fy+9)*d),round((fw-15)*d),round(17*d)]
        found=detect_ink(b,search,k)
        inks[k]=dict(search_px=search,actual_ink_px=found,target_ink_px=np.round(bb,2).tolist(),
                     delta_dip=np.round((np.array(found)-bb)/d,2).tolist() if found else None)
    return dict(native_size=actual.size,target_size=target.size,shell_height_error_dip=round(h-sh*scale/d,2),
      analysis_mask_pct=round(100*valid.mean(),2),mae=round(delta[valid].mean(),3),
      rmse=round(np.sqrt((delta[valid]**2).mean()),3),edge_mae=round(edge[valid].mean(),3),
      global_de00=quant(de00(lab(a[valid]),lab(b[valid]))),stable_deltaE00=roi,geometry=geom,ink=inks,
      profiles=profiles,lines=[l["text"] for l in state["lines"]],
      sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob(name+"-*.png"))})


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--capture",required=True,type=Path)
    p.add_argument("--dpr",required=True,type=float);args=p.parse_args()
    assert abs(float(de00(np.array([50.,2.6772,-79.7751]),np.array([50.,0.,-82.7485])))-2.0425)<.0001
    folder=args.capture; capture=json.loads((folder/"capture.json").read_text(encoding="utf-8"))
    spec=json.loads((DIR/"overlay-spec.json").read_text(encoding="utf-8"))
    stats={name:compare(folder,name,s,capture["states"][name],read_gold(),spec["states"][name],args.dpr)
           for name,s in STATES.items()}
    (folder/"metrics.json").write_text(json.dumps(stats,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    rows=["| 状态 | MAE | RMSE | 边缘 MAE | 首行 |","|---|---:|---:|---:|---|"]
    for k,v in stats.items(): rows.append(f"| {k} | {v['mae']} | {v['rmse']} | {v['edge_mae']} | {v['lines'][0]} |")
    (folder/"metrics.md").write_text("\n".join(rows)+"\n",encoding="utf-8")
    print([(k,v["mae"],v["rmse"],v["edge_mae"]) for k,v in stats.items()])

if __name__=="__main__":main()
