"""Orquestador de producción de renders del configurador Foton Aumark 360°.

  python3 tools/render/prod.py --blend /home/user/work/src/b12.blend --base b12 --out /tmp/prod_b12 \
      --views 0-71 --samples 256 --threads 4 [--env studio | --env showroom.blend/Variante] [--pack DST]

Escribe en OUT/raw/: beauty/NN.png, map/NN.png, p/{modelo}_NN.png, meta.json y tiempos (timing.json).
Con --pack DST corre pack.py al final (DST = configurador/m/b12, o una carpeta de prueba).
Cámara: ver rig.py (--fit auto|preset, --radius, --height, --target-z, --lens, --scale).
"""
import os
import sys
import json
import time
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402

import common as C  # noqa: E402
import rig  # noqa: E402
import stage  # noqa: E402
import plates  # noqa: E402
import mapgen  # noqa: E402


def parse():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--blend', required=True, help='.blend preparado por prep.py (b6.blend / b12.blend)')
    ap.add_argument('--base', required=True, choices=['b6', 'b12'])
    ap.add_argument('--out', required=True)
    ap.add_argument('--views', default='0-71')
    ap.add_argument('--samples', type=int, default=256)
    ap.add_argument('--threads', type=int, default=1)
    ap.add_argument('--res', default='1920x1080', help='resolución del beauty (16:9)')
    ap.add_argument('--map-res', default=None, help='resolución del mapa (default = --res)')
    ap.add_argument('--env', default='studio', help="'studio' o ruta.blend[/Variante] con colección Showroom")
    ap.add_argument('--fit', default='auto', choices=['auto', 'preset'])
    ap.add_argument('--radius', type=float)
    ap.add_argument('--height', type=float)
    ap.add_argument('--target-z', type=float)
    ap.add_argument('--lens', type=float)
    ap.add_argument('--scale', type=float, default=1.0, help='multiplica el radio (encuadre más abierto >1)')
    ap.add_argument('--exposure', type=float, default=0.0)
    ap.add_argument('--no-beauty', action='store_true')
    ap.add_argument('--no-map', action='store_true')
    ap.add_argument('--no-patches', action='store_true')
    ap.add_argument('--no-denoise', action='store_true')
    ap.add_argument('--patches-only', action='store_true', help='sólo parches de placa (sin beauty ni mapa)')
    ap.add_argument('--pack', default=None, help='carpeta destino para pack.py (lo/hi/map/maplo/p/info.json)')
    ap.add_argument('--fill-missing', action='store_true', help='(pack, sólo pruebas) rellena vistas faltantes')
    ap.add_argument('--save-scene', default=None, help='guarda el .blend ya montado (escenario+cámara) para revisar')
    return ap.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else None)


def save_meta(raw, a, res, mres, meta_in, rp, patches):
    """Escribe meta.json mezclando los parches nuevos con los ya guardados (se llama tras cada vista,
    así una corrida interrumpida no pierde los rectángulos de placa)."""
    mp = os.path.join(raw, 'meta.json')
    old = json.load(open(mp)) if os.path.exists(mp) else {}
    old_p = old.get('patches', {})
    for m, d in patches.items():
        old_p.setdefault(m, {}).update(d)
    meta = dict(base=a.base, res=list(res), map_res=list(mres), box=meta_in['box'], rig=rp, env=a.env,
                samples=a.samples, threads=a.threads, patches=old_p, blend=os.path.abspath(a.blend),
                spec_mm=meta_in.get('spec_mm'))
    json.dump(meta, open(mp + '.tmp', 'w'), indent=1)
    os.replace(mp + '.tmp', mp)


def wh(s):
    w, h = s.lower().split('x')
    return int(w), int(h)


def main():
    a = parse()
    t0 = time.time()
    raw = C.ensure_dir(os.path.join(os.path.abspath(a.out), 'raw'))
    for sub in ('beauty', 'map', 'p', 'tmp'):
        C.ensure_dir(os.path.join(raw, sub))
    views = C.parse_views(a.views)
    res = wh(a.res)
    mres = wh(a.map_res) if a.map_res else res

    scene = C.open_blend(a.blend)
    meta_in = C.get_meta(scene)
    if not meta_in:
        raise SystemExit('Este .blend no viene de prep.py (no tiene foton_meta)')
    t_load = time.time() - t0

    bb = C.world_bbox(C.vehicle_objects(scene))
    rp = rig.orbit_params(a.base, bb, fit=a.fit, radius=a.radius, height=a.height, target_z=a.target_z,
                          lens=a.lens, scale=a.scale)
    C.log('rig', {k: round(v, 3) for k, v in rp.items()})
    stage.setup_env(scene, a.env, cy=rp['cy'], L=rp['L'])
    for o in scene.objects:
        if o.type == 'LIGHT' and o.name.startswith('STUDIO_'):
            o.visible_camera = False

    C.setup_cycles(scene, samples=a.samples, res=res, threads=a.threads, denoise=not a.no_denoise)
    C.beauty_color(scene, exposure=a.exposure)
    cam = rig.ensure_camera(scene)
    pl = plates.BASE_PLATES[a.base]
    tmp = os.path.join(raw, 'tmp')
    for m in pl['patches']:          # pre-carga texturas (cargar imágenes a mitad de corrida reinicia Cycles)
        plates.set_plate(m, tmp)
    has_plate = plates.set_plate(pl['base'], tmp)
    if a.save_scene:
        rig.place_camera(scene, views[0] if views else 0, rp, cam)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.save_scene), copy=True, compress=True)

    timing = {'load_s': round(t_load, 1), 'beauty_s': {}, 'patch_s': {}, 'map_s': {}}
    patches = {m: {} for m in pl['patches']}
    if a.patches_only:
        a.no_map = True
    if not a.no_beauty or a.patches_only:
        for j in views:
            rig.place_camera(scene, j, rp, cam)
            bpy.context.view_layer.update()   # matrix_world de la cámara al día (plate_rect sin render previo)
            C.out_png(scene, '')
            if not a.patches_only:
                t = time.time()
                C.render_still(scene, os.path.join(raw, 'beauty', f'{j:02d}.png'))
                timing['beauty_s'][j] = round(time.time() - t, 1)
                C.log(f'beauty {j:02d} {timing["beauty_s"][j]} s')
            if has_plate and not a.no_patches:
                rect = plates.plate_rect(scene, cam, res[0], res[1], margin=max(6, round(20 * res[0] / 1920)))
                if rect:
                    t = time.time()
                    for m in pl['patches']:
                        plates.set_plate(m, tmp)
                        plates.render_patch(scene, rect, os.path.join(raw, 'p', f'{m}_{j:02d}.png'))
                        patches[m][f'{j:02d}'] = rect
                    plates.set_plate(pl['base'], tmp)
                    timing['patch_s'][j] = round(time.time() - t, 1)
            save_meta(raw, a, res, mres, meta_in, rp, patches)
    if not a.no_map:
        mapgen.enter_map_mode(scene, mres)
        for j in views:
            rig.place_camera(scene, j, rp, cam)
            t = time.time()
            mapgen.render_map_exr(scene, os.path.join(tmp, f'map_{j:02d}.exr'))
            timing['map_s'][j] = round(time.time() - t, 1)
            C.log(f'mapa {j:02d} {timing["map_s"][j]} s')
        for j in views:   # decodificar al final (ver render_map_exr)
            mapgen.exr_to_png(os.path.join(tmp, f'map_{j:02d}.exr'), os.path.join(raw, 'map', f'{j:02d}.png'))

    save_meta(raw, a, res, mres, meta_in, rp, patches)
    timing['total_s'] = round(time.time() - t0, 1)
    json.dump(timing, open(os.path.join(raw, f'timing_{int(t0)}.json'), 'w'), indent=1)
    C.log('listo en', timing['total_s'], 's')
    if a.pack:
        import pack
        pack.run(raw, a.pack, fill_missing=a.fill_missing)


if __name__ == '__main__':
    main()
