"""Pase de "mapa" de la caja seca para el shader del configurador.

Se renderiza la escena completa con un material de anulación (view layer material override):
  * MAP_PROXY (3 caras sobre el panel de la caja) emite (u, v, cara+1) en float;
  * todo lo demás (cabina, chasis, herrajes de la caja, escenario) emite negro => ocluye la caja igual que
    en el beauty (la cabina tapa la caja donde la tapa).
Cycles con 1 muestra, filtro de píxel caja de 0.01 px (sin anti-aliasing), 0 rebotes, sin denoise, salida
EXR float 32; luego encode() cuantiza exacto en Python (no depende del view transform ni de dithering):

  U12 = round(u*4095);  V = cara*1365 + round(v*1364) + 1   (V=0 => nada)
  R = U12 >> 4;  G = ((U12 & 15) << 4) | (V >> 8);  B = V & 255
que es exactamente lo que decodifica dec() en el shader de configurador/index.html:
  V = (G mod 16)*256 + B;  U12 = R*16 + floor(G/16);  cara = floor((V-1)/1365);  v = ((V-1) mod 1365)/1364
Caras: 0 = costado x- (visible en j=0 y j=63), 1 = costado x+ (j=27), 2 = puertas traseras (j=45).
u crece de izquierda a derecha visto desde fuera, v de abajo (0) hacia arriba (1).
"""
import os
import numpy as np
import bpy

import common as C

_saved = {}


def _override_material():
    m = bpy.data.materials.get('MAP_OVERRIDE') or bpy.data.materials.new('MAP_OVERRIDE')
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    uv = nt.nodes.new('ShaderNodeAttribute'); uv.attribute_type = 'GEOMETRY'; uv.attribute_name = 'mapuv'
    fa = nt.nodes.new('ShaderNodeAttribute'); fa.attribute_type = 'GEOMETRY'; fa.attribute_name = 'mapface'
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    comb = nt.nodes.new('ShaderNodeCombineXYZ')
    front = nt.nodes.new('ShaderNodeMath'); front.operation = 'SUBTRACT'; front.inputs[0].default_value = 1.0
    mul = nt.nodes.new('ShaderNodeVectorMath'); mul.operation = 'SCALE'
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value = 1.0
    L = nt.links
    L.new(uv.outputs['Vector'], sep.inputs[0])
    L.new(sep.outputs['X'], comb.inputs['X'])
    L.new(sep.outputs['Y'], comb.inputs['Y'])
    L.new(fa.outputs['Fac'], comb.inputs['Z'])
    L.new(geo.outputs['Backfacing'], front.inputs[1])
    L.new(comb.outputs[0], mul.inputs[0])
    L.new(front.outputs[0], mul.inputs['Scale'])
    L.new(mul.outputs[0], em.inputs['Color'])
    L.new(em.outputs[0], out.inputs['Surface'])
    return m


def _black_world():
    w = bpy.data.worlds.get('MAP_WORLD') or bpy.data.worlds.new('MAP_WORLD')
    w.use_nodes = True
    bg = w.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0, 0, 0, 1)
    bg.inputs['Strength'].default_value = 0.0
    return w


def enter_map_mode(scene, res=None):
    """Convierte la escena al pase de mapa (llamar después del beauty)."""
    vl = bpy.context.view_layer
    _saved['override'] = vl.material_override
    vl.material_override = _override_material()
    scene.world = _black_world()
    proxy = bpy.data.objects.get(C.PROXY)
    if proxy is None:
        raise SystemExit('El .blend no tiene MAP_PROXY (córrelo por prep.py)')
    proxy.hide_render = False
    panel = bpy.data.objects.get(C.PANEL)
    if panel:
        panel.hide_render = True
    for o in scene.objects:
        if o.type == 'LIGHT':
            o.hide_render = True
        if o.get('no_map'):
            o.hide_render = True
    c = scene.cycles
    c.samples = 1
    c.use_adaptive_sampling = False
    c.use_denoising = False
    try:
        c.pixel_filter_type = 'BOX'
    except Exception:
        pass
    c.filter_width = 0.01
    c.max_bounces = 0
    c.diffuse_bounces = c.glossy_bounces = c.transmission_bounces = c.volume_bounces = 0
    c.transparent_max_bounces = 0
    c.seed = 0
    try:
        c.film_exposure = 1.0
    except Exception:
        pass
    scene.render.film_transparent = False
    scene.render.dither_intensity = 0.0
    C.raw_color(scene)
    if res:
        scene.render.resolution_x, scene.render.resolution_y = res
    C.out_exr(scene, '')


def render_map_exr(scene, exr_path):
    """Sólo renderiza el EXR. No cargar imágenes en bpy entre renders: agregar un Image a Main reinicia
    los datos persistentes de Cycles (re-sincroniza toda la escena en cada cuadro)."""
    C.out_exr(scene, exr_path)
    bpy.ops.render.render(write_still=True)


def exr_to_png(exr_path, png_path, remove=True):
    rgb = encode(read_exr(exr_path))
    from PIL import Image
    Image.fromarray(rgb, 'RGB').save(png_path, optimize=False, compress_level=6)
    if remove:
        try:
            os.remove(exr_path)
        except OSError:
            pass
    return rgb


def read_exr(path):
    img = bpy.data.images.load(path, check_existing=False)
    try:
        w, h = img.size
        a = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(a)
    finally:
        bpy.data.images.remove(img)
    return a.reshape(h, w, 4)[::-1]   # Blender: origen abajo-izquierda


def encode(px):
    u = px[..., 0]
    v = px[..., 1]
    f = np.rint(px[..., 2]).astype(np.int32) - 1      # mapface guarda cara+1
    ok = (f >= 0) & (f <= 2)
    U12 = np.clip(np.rint(np.clip(u, 0, 1) * 4095), 0, 4095).astype(np.int32)
    V = f * 1365 + np.rint(np.clip(v, 0, 1) * 1364).astype(np.int32) + 1
    V = np.where(ok, V, 0)
    U12 = np.where(ok, U12, 0)
    out = np.zeros(px.shape[:2] + (3,), np.uint8)
    out[..., 0] = (U12 >> 4).astype(np.uint8)
    out[..., 1] = (((U12 & 15) << 4) | (V >> 8)).astype(np.uint8)
    out[..., 2] = (V & 255).astype(np.uint8)
    return out


def decode(rgb):
    """Inversa (igual que dec() del shader); útil para verificar."""
    c = rgb.astype(np.int32)
    V = (c[..., 1] % 16) * 256 + c[..., 2]
    U12 = c[..., 0] * 16 + c[..., 1] // 16
    face = np.where(V > 0, (V - 1) // 1365, -1)
    v = np.where(V > 0, ((V - 1) % 1365) / 1364.0, 0)
    return face, U12 / 4095.0, v
