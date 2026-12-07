"""Summarize the captured geometry, colour, throughput and verified desktop transmissivity."""
import hashlib
import ctypes
import json
import os
from pathlib import Path
import statistics
import numpy as np
from PIL import Image
from reference import DIR, STATES
from PySide6.QtGui import QFontDatabase,QFont,QRawFont
from PySide6.QtWidgets import QApplication
from font_matrix import version


def read(p):return json.loads(p.read_text(encoding="utf-8"))
def dump(p,data):p.write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")


def main():
    out=DIR/"acceptance"; metrics=read(out/"metrics.json");cap=read(out/"capture.json")
    env=cap["environment"].copy();app=QApplication.instance() or QApplication([])
    env["fonts"]=[]
    env["windows_font_smoothing"]={}
    for key,flag in (("enabled",0x004a),("type",0x200a),("contrast",0x200c)):
        value=ctypes.c_uint()
        if ctypes.windll.user32.SystemParametersInfoW(flag,0,ctypes.byref(value),0):
            env["windows_font_smoothing"][key]=value.value
    for family,file in (("Microsoft YaHei UI","msyh.ttc"),("Microsoft YaHei UI","msyhbd.ttc"),
                        ("DengXian","Deng.ttf"),("Segoe UI","segoeui.ttf")):
        f=QFont(family);f.setPixelSize(13);f.setBold("bd" in file)
        raw=QRawFont.fromFont(f);path=Path(os.environ["WINDIR"])/"Fonts"/file
        env["fonts"].append(dict(request=family,resolved=raw.familyName(),file=file,version=version(raw),
                sha256=hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None))
    env.update(renderer="Qt Widgets raster backing store, live QTextDocument glyph runs and QPainter SVG paths",
               color_comparison="8-bit PNG; numerical sRGB assumption. Original untagged. HDR/monitor ICC and panel output not independently measured.",
               alpha_model="Interior field compensated for dark matte RGB(25,25,48); .82 / .74 painter opacity; Win32 per-pixel composition.",
               font_strategy="Overlay family chosen from actual Windows fonts. QFont PreferNoHinting; color fringing and rasterizer provenance cannot uniquely identify the original font. Font binaries not bundled.",
               other_dpi="100,125,150,200% separate Qt offscreen processes. Windows monitor settings unchanged.",
               native_mattes={"dark":[25,25,48],"second":[96,115,107],"light":[235,239,247],"pattern":"light blue / lilac / teal curves, 24 DIP fine grid"})
    dump(DIR/"environment.json",env)
    rows=["# 组件验收数据","","坐标和偏差以逻辑像素计。形状使用 Qt 控件实测包围盒，字形使用真实 RGB 像素。全图文字、图标和玻璃全部参与全壳误差。",""]
    optics={};measured={}
    for name,v in metrics.items():
        state=cap["states"][name];s=STATES[name];d=state["dpr"]
        measured[name]=dict(code=env["source"],dpr=d,parent_window_dip=state["logical"],
          shell_dip=state["shell"],control_boxes_dip=state["controls"],
          control_boxes_native_px={k:[round(t*d,3) for t in r] for k,r in state["controls"].items()},
          rendered_ink_native_px={k:r["actual_ink_px"] for k,r in v["ink"].items()},
          actual_text_lines=state["lines"],reference_spec="../overlay-spec.json",
          evidence=[name+"-qt.png",name+"-desktop.png",name+"-target-native.png",name+"-overlay.png",
                    name+"-diff.png",name+"-edges.png",name+"-profiles.png",name+"-pattern.png"])
        rows += ["## "+name,"","| 控件 | Δx | Δy | Δ宽 | Δ高 | ≤1 DIP |","|---|---:|---:|---:|---:|---|"]
        for kind,rec in {**v["geometry"],**v["ink"]}.items():
            error=rec["delta_dip"]
            rows.append(f"| {kind} | "+(" | ".join(f"{e:.2f}" for e in error)+
                (" | PASS |" if max(map(abs,error))<=1 else " | FAIL |") if error else " | | | | NOT RUN |"))
        rows+=["","| 稳定区域 | ΔE00 中位 | ΔE00 P95 | 结果 |","|---|---:|---:|---|"]
        for key,region in v["stable_deltaE00"].items():
            rows.append(f"| {key} | {region['median']:.3f} | {region['p95']:.3f} | "+
                        ("PASS |" if region["median"]<=2 and region["p95"]<=4 else "FAIL |"))
        rows+=["","| 边缘 | 峰位偏差 DIP | 半峰宽偏差 DIP | 实机／目标亮度（0–255） |",
               "|---|---:|---:|---:|"]
        for key,profile in v["profiles"].items():
            a,b=profile["actual"],profile["target"]
            rows.append(f"| {key} | {(a['offset_px']-b['offset_px'])/d:.2f} | {(a['fwhm_px']-b['fwhm_px'])/d:.2f} | {a['peak_luma']:.1f} / {b['peak_luma']:.1f} |")
        rows+=["",f"全壳掩模覆盖对齐画布 {v['analysis_mask_pct']}%。仅排除外部背景和圆角外侧；原生并排图、叠图与差分均保留完整边缘。",
               "",f"全壳 MAE {v['mae']}，RMSE {v['rmse']}，边缘 MAE {v['edge_mae']}。全壳 ΔE00 中位 {v['global_de00']['median']}、P95 {v['global_de00']['p95']}。",""]
        dark=np.array(Image.open(out/(name+"-desktop.png"))).astype(float)
        light=np.array(Image.open(out/(name+"-light.png"))).astype(float)
        rgba=np.array(Image.open(out/(name+"-qt.png")).convert("RGBA"))
        x,y,sw,_=s["shell"];m,n,w,_=state["shell"];scale=w*d/sw;optics[name]={}
        for key in ("header","body"):
            rx,ry,rw,rh=s["roi"][key]
            i,j=round((rx-x)*scale+m*d),round((ry-y)*scale+n*d)
            roi=np.s_[j:j+round(rh*scale),i:i+round(rw*scale)]
            diff=np.median((light-dark)[roi],axis=(0,1))
            optics[name][key]=dict(qt_median_alpha=float(np.median(rgba[roi][:,:,3])),
                observed_light_minus_dark_rgb=diff.tolist(),
                observed_transmission_fraction=(diff/np.array([210,214,199])).round(4).tolist())
    (out/"components.md").write_text("\n".join(rows).rstrip()+"\n",encoding="utf-8")
    dump(out/"transmission.json",optics)
    dump(out/"overlay-measured.json",measured)
    stats={}
    for variant in ("baseline","candidate"):
        samples=[read(path) for path in sorted((out/"performance").glob(variant+"-*.json"))]
        stats[variant]={}
        for metric in ("first_ms","reopen_ms","stream_ms","idle_cpu_percent","rss_bytes"):
            v=np.array([row[metric] for row in samples]).ravel()
            stats[variant][metric]=dict(n=len(v),median=round(float(np.median(v)),3),
                p95=round(float(np.percentile(v,95)),3))
    dump(out/"performance-summary.json",stats)

if __name__=="__main__":main()
