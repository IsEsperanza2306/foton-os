"""Empaqueta los cuadros crudos de prod.py al formato que consume configurador/index.html.

  python3 tools/render/pack.py --raw OUT/raw --dst configurador/m/b12 [--fill-missing]

Entrada (OUT/raw, escrita por prod.py):
  beauty/NN.png   render final (cualquier resolución 16:9; se lleva a 1920x1080 y 960x540)
  map/NN.png      mapa codificado (misma resolución que el beauty o 1920x1080)
  p/{m}_NN.png    parches de placa, con su rectángulo en meta.json (en píxeles del beauty)
  meta.json       {"res":[w,h], "box":{Lx,Ly,Lz}, "patches":{"s3":{"NN":[x,y,w,h]}}, ...}
Salida (DST):
  lo/NN.webp 960x540 (q80) · hi/NN.webp 1920x1080 (q82) · map/NN.webp 1920x1080 sin pérdida ·
  maplo/NN.webp 960x540 sin pérdida (vecino más cercano: nunca promediar el mapa) ·
  p/{m}_NN.webp · info.json {"n":72,"box":{...},"ref":...,"patches":{...}}
ref = mediana de la luminancia Rec.709 (sobre valores sRGB 0..1) de los píxeles de la caja en el beauty,
igual que la que usa el shader para modular el logo (l/uRef).
"""
import os
import sys
import json
import glob
import argparse

import numpy as np
from PIL import Image

NJ = 72
HI = (1920, 1080)
LO = (960, 540)


def _views(d, pat='NN.png'):
    out = {}
    for p in glob.glob(os.path.join(d, '*.png')):
        n = os.path.basename(p)[:-4]
        if n.isdigit():
            out[int(n)] = p
    return out


def nearest_resize(a, size):
    h, w = a.shape[:2]
    W, H = size
    ys = np.clip(((np.arange(H) + 0.5) * h / H).astype(int), 0, h - 1)
    xs = np.clip(((np.arange(W) + 0.5) * w / W).astype(int), 0, w - 1)
    return a[ys][:, xs]


def run(raw, dst, fill_missing=False, q_hi=82, q_lo=80, q_patch=92):
    meta = json.load(open(os.path.join(raw, 'meta.json')))
    for sub in ('lo', 'hi', 'map', 'maplo', 'p'):
        os.makedirs(os.path.join(dst, sub), exist_ok=True)
    beauty = _views(os.path.join(raw, 'beauty'))
    maps = _views(os.path.join(raw, 'map'))
    lum = []
    done = []
    for j, bp in sorted(beauty.items()):
        im = Image.open(bp).convert('RGB')
        sc = HI[0] / im.width
        hi = im if im.size == HI else im.resize(HI, Image.LANCZOS)
        hi.save(os.path.join(dst, 'hi', f'{j:02d}.webp'), quality=q_hi, method=6)
        hi.resize(LO, Image.LANCZOS).save(os.path.join(dst, 'lo', f'{j:02d}.webp'), quality=q_lo, method=6)
        if j in maps:
            m = np.array(Image.open(maps[j]).convert('RGB'))
            mh = m if (m.shape[1], m.shape[0]) == HI else nearest_resize(m, HI)
            Image.fromarray(mh).save(os.path.join(dst, 'map', f'{j:02d}.webp'), lossless=True, quality=100, method=6)
            Image.fromarray(nearest_resize(mh, LO)).save(os.path.join(dst, 'maplo', f'{j:02d}.webp'), lossless=True, quality=100, method=6)
            box = ((mh[..., 1].astype(int) % 16) * 256 + mh[..., 2]) > 0
            if box.any():
                px = np.asarray(hi, np.float32)[box] / 255.0
                lum.append(px @ np.array([0.2126, 0.7152, 0.0722], np.float32))
        done.append(j)
    # parches de placa
    patches_out = {}
    for model, rects in meta.get('patches', {}).items():
        po = patches_out.setdefault(model, {})
        for nn, r in sorted(rects.items()):
            src = os.path.join(raw, 'p', f'{model}_{nn}.png')
            if not os.path.exists(src):
                continue
            sc = HI[0] / meta['res'][0]
            x, y, w, h = r
            R = [int(round(x * sc)), int(round(y * sc)), int(round(w * sc)), int(round(h * sc))]
            im = Image.open(src).convert('RGB')
            if im.size != (R[2], R[3]):
                im = im.resize((R[2], R[3]), Image.LANCZOS)
            im.save(os.path.join(dst, 'p', f'{model}_{nn}.webp'), quality=q_patch, method=6)
            po[nn] = R
    if fill_missing and done:
        # SOLO PARA PRUEBAS: rellena las vistas no renderizadas con la vista renderizada más cercana
        import shutil
        for j in range(NJ):
            if j in done:
                continue
            k = min(done, key=lambda d: min(abs(d - j), NJ - abs(d - j)))
            for sub in ('lo', 'hi', 'map', 'maplo'):
                s = os.path.join(dst, sub, f'{k:02d}.webp')
                if os.path.exists(s):
                    shutil.copyfile(s, os.path.join(dst, sub, f'{j:02d}.webp'))
    ref = float(np.median(np.concatenate(lum))) if lum else 0.9
    info = {'n': NJ, 'box': meta['box'], 'ref': round(ref, 4), 'patches': patches_out}
    json.dump(info, open(os.path.join(dst, 'info.json'), 'w'))
    print('[pack]', dst, 'vistas', len(done), 'ref', round(ref, 4), 'parches', {k: len(v) for k, v in patches_out.items()})
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--raw', required=True)
    ap.add_argument('--dst', required=True)
    ap.add_argument('--fill-missing', action='store_true', help='sólo pruebas: rellena vistas faltantes')
    a = ap.parse_args()
    run(a.raw, a.dst, a.fill_missing)


if __name__ == '__main__':
    main()
