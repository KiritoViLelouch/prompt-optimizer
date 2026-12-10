"""Visual comparison against the Design Kit reference renders.

Usage:
  python visual_diff.py REFERENCE.png CANDIDATE.png [--out DIR] [--tol 8] [--mask x,y,w,h ...] [--budget 0.001]
  python visual_diff.py --pairs pairs.json [--out DIR]          # batch: [{"ref": ..., "cand": ..., "mask": [[x,y,w,h]], "budget": 0.001}]

For each pair it reports:
  size_match       the images must have the same pixel size (layout or scale drift otherwise)
  mismatch_ratio   share of unmasked pixels whose max channel delta exceeds --tol (0–255)
  max_delta        largest channel delta found
  regions          bounding boxes of mismatching areas (grid-clustered), largest first
  verdict          PASS if size_match and mismatch_ratio <= budget, else FAIL
It writes <name>-diff.png: the reference dimmed, with mismatching pixels in magenta and region boxes outlined.

A self-test (--selftest) checks that the tool catches a 1-pixel shift and a clipped label. Run it in CI, so a
broken comparator can't report a green result.

Never pass screenshots that contain real user text, secrets or clipboard contents. Use the kit's sample data.
Requires Pillow.
"""
import argparse
import json
import os
import sys

from PIL import Image, ImageChops, ImageDraw


def _load(path):
    im = Image.open(path)
    return im.convert("RGBA")


def compare(ref_path, cand_path, out_dir=None, tol=8, masks=(), budget=0.001, cell=16):
    ref, cand = _load(ref_path), _load(cand_path)
    name = os.path.splitext(os.path.basename(cand_path))[0]
    result = {"ref": ref_path, "cand": cand_path, "size_ref": ref.size, "size_cand": cand.size,
              "size_match": ref.size == cand.size}
    if not result["size_match"]:
        result.update(verdict="FAIL", reason="size mismatch", mismatch_ratio=None, max_delta=None, regions=[])
        return result
    w, h = ref.size
    diff = ImageChops.difference(ref.convert("RGB"), cand.convert("RGB"))
    # max channel delta per pixel
    r, g, b = diff.split()
    delta = ImageChops.lighter(ImageChops.lighter(r, g), b)
    mask_img = Image.new("L", (w, h), 255)
    md = ImageDraw.Draw(mask_img)
    for (x, y, mw, mh) in masks:
        md.rectangle([x, y, x + mw - 1, y + mh - 1], fill=0)
    over = delta.point(lambda v: 255 if v > tol else 0)
    over = ImageChops.multiply(over, mask_img)
    total = mask_img.histogram()[255]
    bad = over.histogram()[255]
    max_delta = ImageChops.multiply(delta, mask_img).getextrema()[1]
    # cluster mismatches on a coarse grid (box-reduce: any mismatching pixel marks its cell)
    small = over.reduce(cell) if min(w, h) >= cell else over
    sw, sh = small.size
    spx = small.load()
    cells = {(x, y) for y in range(sh) for x in range(sw) if spx[x, y]}
    regions = _cluster(cells, cell, w, h)
    ratio = bad / total if total else 0.0
    result.update(mismatch_ratio=round(ratio, 6), mismatching_px=bad, max_delta=max_delta,
                  regions=regions[:20], budget=budget,
                  verdict="PASS" if ratio <= budget else "FAIL")
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        base = Image.blend(ref.convert("RGB"), Image.new("RGB", ref.size, (0, 0, 0)), 0.6)
        base.paste((255, 0, 255), mask=over)
        d = ImageDraw.Draw(base)
        for (x, y, rw, rh) in masks:
            d.rectangle([x, y, x + rw - 1, y + rh - 1], outline=(90, 90, 90))
        for reg in regions[:20]:
            x, y, rw, rh = reg["box"]
            d.rectangle([x, y, x + rw - 1, y + rh - 1], outline=(255, 220, 0), width=2)
        p = os.path.join(out_dir, name + "-diff.png")
        base.save(p)
        result["diff_image"] = p
    return result


def _cluster(cells, cell, w, h):
    seen, out = set(), []
    for c in cells:
        if c in seen:
            continue
        stack, comp = [c], []
        seen.add(c)
        while stack:
            cx, cy = stack.pop()
            comp.append((cx, cy))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (cx + dx, cy + dy)
                    if n in cells and n not in seen:
                        seen.add(n)
                        stack.append(n)
        xs, ys = [p[0] for p in comp], [p[1] for p in comp]
        x0, y0 = min(xs) * cell, min(ys) * cell
        x1, y1 = min((max(xs) + 1) * cell, w), min((max(ys) + 1) * cell, h)
        out.append({"box": [x0, y0, x1 - x0, y1 - y0], "cells": len(comp)})
    out.sort(key=lambda r: -r["cells"])
    return out


def selftest(tmp):
    """The comparator must catch a 1 px shift and a clipped label; identical images must pass."""
    from PIL import ImageFont
    os.makedirs(tmp, exist_ok=True)
    font = ImageFont.load_default()

    def card(shift=0, clip=False):
        im = Image.new("RGBA", (240, 80), (14, 21, 56, 255))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([20 + shift, 20, 200 + shift, 56], radius=8, fill=(124, 92, 255, 255))
        d.text((34 + shift, 32), "Quick adjust", fill=(255, 255, 255, 255), font=font)
        if clip:
            d.rectangle([84, 22, 198, 54], fill=(124, 92, 255, 255))   # label cut off like F-4
        return im
    paths = {}
    for k, im in {"ref": card(), "same": card(), "shift": card(shift=1), "clip": card(clip=True)}.items():
        paths[k] = os.path.join(tmp, k + ".png")
        im.save(paths[k])
    same = compare(paths["ref"], paths["same"])
    shift = compare(paths["ref"], paths["shift"])
    clip = compare(paths["ref"], paths["clip"])
    ok = same["verdict"] == "PASS" and shift["verdict"] == "FAIL" and clip["verdict"] == "FAIL"
    print(json.dumps({"identical": same["verdict"], "shift_1px": shift["verdict"], "clipped_label": clip["verdict"],
                      "selftest": "PASS" if ok else "FAIL"}))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ref", nargs="?")
    ap.add_argument("cand", nargs="?")
    ap.add_argument("--pairs")
    ap.add_argument("--out", default="visual-diff")
    ap.add_argument("--tol", type=int, default=8)
    ap.add_argument("--budget", type=float, default=0.001)
    ap.add_argument("--mask", action="append", default=[], help="x,y,w,h (repeatable)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest(os.path.join(a.out, "selftest"))
    pairs = []
    if a.pairs:
        with open(a.pairs, encoding="utf-8") as f:
            pairs = json.load(f)
    elif a.ref and a.cand:
        pairs = [{"ref": a.ref, "cand": a.cand, "mask": [list(map(int, m.split(","))) for m in a.mask]}]
    else:
        ap.error("give REF CAND, --pairs or --selftest")
    results = [compare(p["ref"], p["cand"], a.out, p.get("tol", a.tol), p.get("mask", []), p.get("budget", a.budget))
               for p in pairs]
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    fails = [r for r in results if r["verdict"] != "PASS"]
    for r in results:
        print(f'{r["verdict"]}  {os.path.basename(r["cand"])}  mismatch={r.get("mismatch_ratio")}  max_delta={r.get("max_delta")}')
    print(f"{len(results) - len(fails)}/{len(results)} PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
