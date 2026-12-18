"""Placa frontal con el modelo (S3/S5/S6/S8/S12).

1) make_plate_image(): genera la textura de la placa (acero cepillado + insignia oficial del modelo,
   tomada de configurador/ui/badges/{modelo}.png, en negro) con la proporción de la placa del .blend.
2) set_plate(): cambia la textura del objeto PLATE_TEXT de la escena.
3) plate_rect(): detecta la caja de píxeles de la placa en una vista (proyecta las 4 esquinas del
   objeto con la cámara; descarta vistas donde la placa queda de canto o de espaldas) + margen.
4) render_patches(): por cada vista con placa visible, re-renderiza sólo ese recuadro (render region
   recortada) con la textura de otro modelo => parches nítidos con la misma luz que el beauty.
"""
import os
import json
import math

HERE = os.path.dirname(os.path.abspath(__file__))
BADGES = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'configurador', 'ui', 'badges')

# Texto que lleva la placa de cada base en el render beauty y los parches que se generan
BASE_PLATES = {
    'b6': {'base': 's6', 'patches': ['s3', 's5']},
    'b12': {'base': 's12', 'patches': ['s8']},
}


def make_plate_image(model, out, w=1476, h=313, text_h=0.56):
    """Textura PNG de la placa. model = 's3' | 's5' | 's6' | 's8' | 's12'."""
    from PIL import Image, ImageDraw, ImageFilter
    import numpy as np
    # acero cepillado: degradado gris con brillos diagonales suaves + rayado horizontal fino
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = (xx / w) + 0.35 * (yy / h)
    base = 0.74 + 0.06 * np.cos(t * 2 * math.pi * 1.0)
    for c, s in ((0.30, 0.050), (0.62, 0.035), (0.83, 0.060)):
        base += 0.17 * np.exp(-((t - c) / s) ** 2)
    rng = np.random.default_rng(7)
    streak = rng.normal(0, 1, (h, 1)).astype(np.float32)
    streak = np.repeat(streak, w, 1)
    streak = np.array(Image.fromarray(((streak * 0.5 + 0.5).clip(0, 1) * 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(1))) / 255.0
    base += (streak - 0.5) * 0.025
    rgb = (base.clip(0, 1) * 255).astype(np.uint8)
    im = Image.fromarray(np.dstack([rgb, rgb, (rgb.astype(np.int16) + 3).clip(0, 255).astype(np.uint8)]), 'RGB').convert('RGBA')
    # borde fino oscuro
    d = ImageDraw.Draw(im)
    bw = max(2, h // 90)
    d.rectangle([0, 0, w - 1, h - 1], outline=(70, 72, 76, 255), width=bw)
    # insignia oficial del modelo, en negro, centrada
    badge = Image.open(os.path.join(BADGES, f'{model}.png')).convert('RGBA')
    bh = int(h * text_h)
    bwid = int(badge.width * bh / badge.height)
    if bwid > w * 0.8:
        bwid = int(w * 0.8); bh = int(badge.height * bwid / badge.width)
    a = badge.split()[3].resize((bwid, bh), Image.LANCZOS)
    ink = Image.new('RGBA', (bwid, bh), (16, 16, 18, 255))
    ink.putalpha(a)
    im.alpha_composite(ink, ((w - bwid) // 2, (h - bh) // 2))
    im.convert('RGB').save(out)
    return out


# ------------------------------------------------------------------------------------------ bpy
def plate_image_node():
    import bpy
    ob = bpy.data.objects.get('PLATE_TEXT')
    if not ob:
        return None, None
    mat = ob.material_slots[0].material
    return ob, mat.node_tree.nodes.get('PLATE_IMG')


def set_plate(model, tmpdir):
    """Pone la textura del modelo en PLATE_TEXT. Devuelve True si existe la placa."""
    import bpy
    ob, node = plate_image_node()
    if not node:
        return False
    w, h = node.image.size[:] if node.image and node.image.size[0] else (1476, 313)
    name = f'PLATE_{model.upper()}'
    img = bpy.data.images.get(name)
    if img is None:
        p = make_plate_image(model, os.path.join(tmpdir, f'plate_{model}.png'), w, h)
        img = bpy.data.images.load(p)
        img.name = name
        img.pack()
    node.image = img
    return True


def plate_rect(scene, cam, W=1920, H=1080, margin=16, min_cos=0.10):
    """[x,y,w,h] en píxeles de una imagen WxH (origen arriba-izquierda) o None si no se ve el frente."""
    import bpy
    import mathutils
    from bpy_extras.object_utils import world_to_camera_view
    ob = bpy.data.objects.get('PLATE_TEXT')
    if not ob:
        return None
    mw = ob.matrix_world
    pts = [mw @ v.co for v in ob.data.vertices]
    c = sum(pts, mathutils.Vector()) / len(pts)
    # normal del plano de la placa (hacia el frente del vehículo, -Y)
    n = (mw.to_3x3() @ ob.data.polygons[0].normal).normalized() if ob.data.polygons else mathutils.Vector((0, -1, 0))
    if n.y > 0:
        n = -n
    v = (cam.matrix_world.translation - c).normalized()
    if n.dot(v) < min_cos:
        return None
    xs, ys = [], []
    for p in pts:
        q = world_to_camera_view(scene, cam, p)
        xs.append(q.x * W)
        ys.append((1 - q.y) * H)
    x0, x1 = math.floor(min(xs)) - margin, math.ceil(max(xs)) + margin
    y0, y1 = math.floor(min(ys)) - margin, math.ceil(max(ys)) + margin
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(W, x1), min(H, y1)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    return [int(x0), int(y0), int(x1 - x0), int(y1 - y0)]


def render_patch(scene, rect, path):
    """Render recortado a rect=[x,y,w,h] (en píxeles de la resolución actual de la escena)."""
    import bpy
    r = scene.render
    W, H = r.resolution_x, r.resolution_y
    x, y, w, h = rect
    r.use_border = True
    r.use_crop_to_border = True
    r.border_min_x = x / W
    r.border_max_x = (x + w) / W
    # border en Blender: origen abajo-izquierda
    r.border_min_y = 1 - (y + h) / H
    r.border_max_y = 1 - y / H
    r.filepath = path
    try:
        bpy.ops.render.render(write_still=True)
    finally:
        r.use_border = False
        r.use_crop_to_border = False


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description='Genera texturas de placa de prueba')
    ap.add_argument('--out', default='/tmp/plates')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for m in ('s3', 's5', 's6', 's8', 's12'):
        print(make_plate_image(m, os.path.join(a.out, f'plate_{m}.png')))
