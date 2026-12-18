"""Utilidades compartidas de la línea de render del configurador (Blender 5.x vía `import bpy`).

Convenciones de escena (ver README.md):
  * El vehículo mira hacia -Y (frente en Y negativo), Z arriba, piso en z=0.
  * La caja seca vive en la colección "CAJA"; su proxy de mapa es el objeto "MAP_PROXY".
  * La placa frontal con el modelo es el objeto "PLATE_TEXT" (plano con textura generada).
"""
import os
import sys
import json
import math

import bpy
import mathutils

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
BADGES = os.path.join(REPO, 'configurador', 'ui', 'badges')

# Nombres reservados dentro de los .blend preparados (prep.py)
COLL_BOX = 'CAJA'
COLL_STAGE = 'STAGE'          # estudio gris generado por stage.py
COLL_SHOWROOM = 'Showroom'    # entorno que se importa desde otro .blend
PROXY = 'MAP_PROXY'
PLATE = 'PLATE_TEXT'
PANEL = 'BOX_PANEL'           # panel liso de la caja (se oculta en el pase de mapa)


def log(*a):
    print('[render]', *a, flush=True)


def open_blend(path):
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(path), load_ui=False)
    return bpy.context.scene


def set_threads(scene, threads):
    r = scene.render
    if threads and threads > 0:
        r.threads_mode = 'FIXED'
        r.threads = int(threads)
    else:
        r.threads_mode = 'AUTO'


def setup_cycles(scene, samples=128, res=(1920, 1080), threads=1, denoise=True, persistent=True):
    """Cycles en CPU, sin compositor (los .blend originales traen bloom/ruido en el compositor)."""
    scene.render.engine = 'CYCLES'
    c = scene.cycles
    c.device = 'CPU'
    c.samples = int(samples)
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.01
    c.use_denoising = bool(denoise)
    try:
        c.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    c.max_bounces = 8
    c.glossy_bounces = 4
    c.transmission_bounces = 8
    c.transparent_max_bounces = 8
    c.diffuse_bounces = 3
    c.sample_clamp_indirect = 10.0
    c.filter_width = 1.5
    r = scene.render
    r.resolution_x, r.resolution_y = int(res[0]), int(res[1])
    r.resolution_percentage = 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1
    r.use_border = False
    r.use_crop_to_border = False
    r.film_transparent = False
    r.use_compositing = False
    r.use_sequencer = False
    r.dither_intensity = 0.0
    r.use_persistent_data = bool(persistent)
    try:
        r.use_motion_blur = False
    except Exception:
        pass
    set_threads(scene, threads)


def beauty_color(scene, view='AgX', look='AgX - Medium High Contrast', exposure=0.0):
    vs = scene.view_settings
    scene.display_settings.display_device = 'sRGB'
    vs.view_transform = view
    try:
        vs.look = look
    except TypeError:
        vs.look = 'None'
    vs.exposure = exposure
    vs.gamma = 1.0
    vs.use_curve_mapping = False


def raw_color(scene):
    vs = scene.view_settings
    scene.display_settings.display_device = 'sRGB'
    vs.view_transform = 'Raw'
    vs.look = 'None'
    vs.exposure = 0.0
    vs.gamma = 1.0
    vs.use_curve_mapping = False


def out_png(scene, path, rgba=False):
    s = scene.render.image_settings
    s.media_type = 'IMAGE'
    s.file_format = 'PNG'
    s.color_mode = 'RGBA' if rgba else 'RGB'
    s.color_depth = '8'
    s.compression = 15
    scene.render.filepath = path


def out_exr(scene, path):
    s = scene.render.image_settings
    s.media_type = 'IMAGE'
    s.file_format = 'OPEN_EXR'
    s.color_mode = 'RGBA'
    s.color_depth = '32'
    s.exr_codec = 'ZIP'
    scene.render.filepath = path


def render_still(scene, path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def world_bbox(objs):
    mn = [1e9] * 3
    mx = [-1e9] * 3
    for o in objs:
        if o.type not in ('MESH', 'CURVE', 'FONT', 'SURFACE'):
            continue
        for c in o.bound_box:
            w = o.matrix_world @ mathutils.Vector(c)
            for i in range(3):
                mn[i] = min(mn[i], w[i])
                mx[i] = max(mx[i], w[i])
    return mn, mx


def vehicle_objects(scene):
    """Objetos renderizables que forman el vehículo (excluye escenario/proxy)."""
    skip = set()
    for cn in (COLL_STAGE, COLL_SHOWROOM):
        c = bpy.data.collections.get(cn)
        if c:
            skip.update(o.name for o in c.all_objects)
    out = []
    vl = bpy.context.view_layer.objects
    for o in scene.objects:
        if o.name in skip or o.name == PROXY or o.hide_render or o.name not in vl:
            continue
        if o.type == 'MESH':   # (las curvas de emblemas de librería traen bbox falsos en el origen)
            out.append(o)
    return out


def get_meta(scene):
    """Metadatos que prep.py guarda en la escena (dimensiones de la caja, base, etc.)."""
    raw = scene.get('foton_meta')
    return json.loads(raw) if raw else {}


def set_meta(scene, d):
    scene['foton_meta'] = json.dumps(d)


def parse_views(spec, n=72):
    out = []
    for part in str(spec).split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            a, b = part.split('-')
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return [v for v in out if 0 <= v < n]


def ensure_dir(p):
    os.makedirs(p, exist_ok=True)
    return p
