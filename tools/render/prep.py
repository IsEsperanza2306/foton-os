"""Prepara los .blend base del configurador a partir de los modelos fuente.

  python3 tools/render/prep.py --kind b12 --src /home/user/work/src/Foton_Aumark_S12.blend --out /home/user/work/src/b12.blend
  python3 tools/render/prep.py --kind b6  --src /home/user/work/src/AumarkS3_Euro5.blend \
          --box-src /home/user/work/src/Foton_Aumark_S12.blend --out /home/user/work/src/b6.blend

Qué hace (idempotente sobre un modelo fuente; vuelve a correrlo si cambia el modelo, p. ej. el facelift):
  * Quita escenario del fuente (pisos, domos, soles, cámaras, mundo HDRI, respaldos, diagramas) y purga
    datos huérfanos (texturas empaquetadas de 12k, diagramas de ficha técnica, etc.).
  * Aligera: aplica los modificadores Remesh con vóxel más grande (el deflector del S3 pasaba de 175k a
    1.47M vértices) y quita Decimate.
  * Pinta la carrocería de blanco Foton (material "HEAVY FLAKES METALLIC CARPAINT - FOTON WHITE").
  * Caja seca (colección CAJA, tomada del Foton_Aumark_S12.blend) escalada a las medidas exteriores de
    ficha (A largo, B ancho, C alto) y montada detrás de la cabina sobre el chasis (con bastidor si hace
    falta librar las llantas). b12: además alarga el chasis (distancia entre ejes y voladizo) para que la
    caja de 7.62 m quede bien soportada.
  * Crea MAP_PROXY: 3 caras planas sobre el panel de la caja (0 = costado x-, 1 = costado x+, 2 = puertas)
    con UV 'mapuv' y atributo de cara 'mapface' (cara+1) para el pase de mapa.
  * Crea/convierte PLATE_TEXT: plano con la textura de la placa del modelo (insignias oficiales).
  * Oculta/borra la placa "HUM3D" del S12.
"""
import os
import sys
import math
import argparse
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import mathutils  # noqa: E402
import numpy as np  # noqa: E402

import common as C  # noqa: E402
import plates  # noqa: E402

# Caja de referencia dentro del Foton_Aumark_S12.blend (box_detal3 = marco exterior)
SRC_BOX_OBJ = 'box_detal3'
SRC_PANEL_OBJ = 'box_detal1'
WHITE = 'HEAVY FLAKES METALLIC CARPAINT - FOTON WHITE'

KINDS = {
    # medidas exteriores de la caja en m (A largo, B ancho, C alto)
    'b6': dict(A=4.270, B=2.210, C=2.060, model='s6', gap=0.06,
               # chasis S3: largueros arriba en z~0.73, llantas traseras hasta z~0.79 => bastidor
               rail_top=0.73, rail_x=0.47, box_bottom=0.95,
               cab_coll='Aumark S3_Cabine'),
    'b12': dict(A=7.620, B=2.600, C=2.450, model='s12', gap=None,
                # chasis S12: la caja original se apoya en z=1.0057 directamente sobre los largueros
                rail_top=1.0057, rail_x=0.38, box_bottom=1.0057,
                # alargar chasis: distancia entre ejes 4.58 -> 5.15 m (ficha) y voladizo hasta la caja
                stretch=[(0.70, 0.57)], stretch_rear_cut=2.60,
                cab_coll=None),
}


def obj_bbox(o):
    bpy.context.view_layer.update()
    return C.world_bbox([o])


def remove_obj(o):
    bpy.data.objects.remove(o, do_unlink=True)


def strip_scene(scene):
    rm = []
    for o in list(bpy.data.objects):
        n = o.name.lower()
        if o.type == 'CAMERA':
            rm.append(o)
        elif o.type == 'LIGHT' and o.data.type in ('SUN', 'AREA') and o.parent is None:
            rm.append(o)
        elif o.type == 'LIGHT_PROBE':
            rm.append(o)
        elif n in ('piso', 'dome', 'sphere') or n.startswith('licplatehum3d'):
            rm.append(o)
        elif o.type == 'EMPTY' and o.empty_display_type == 'IMAGE':
            rm.append(o)
    for cn in ('BACK UP OBJ', 'Diagramas'):
        c = bpy.data.collections.get(cn)
        if c:
            rm += [o for o in c.all_objects]
    for name in sorted({o.name for o in rm}):
        o = bpy.data.objects.get(name)
        if o is None:
            continue
        C.log('quitar', o.type, name)
        remove_obj(o)
    scene.world = None


def lighten(scene, voxel=0.006, mode='drop'):
    """mode='drop': quita Remesh/Decimate y conserva la malla base (+ suavizado);
    mode='voxel': aplica Remesh con vóxel >= voxel."""
    for o in list(scene.objects):
        if o.type != 'MESH':
            continue
        heavy = [m for m in o.modifiers if m.type in ('REMESH', 'DECIMATE')]
        if not heavy:
            continue
        for m in list(o.modifiers):
            if m.type == 'REMESH' and m.mode == 'VOXEL' and mode == 'voxel':
                m.voxel_size = max(m.voxel_size, voxel)
            elif m.type in ('REMESH', 'DECIMATE'):
                o.modifiers.remove(m)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = o.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
        old = o.data
        o.modifiers.clear()
        o.data = me
        if old.users == 0:
            bpy.data.meshes.remove(old)
        C.log('aligerado', o.name, len(me.vertices), 'vértices')


def paint_white(white):
    for o in bpy.data.objects:
        for s in o.material_slots:
            m = s.material
            if m and m is not white and 'CARPAINT' in m.name.upper():
                s.material = white


def box_white_material():
    m = bpy.data.materials.get('BOX_WHITE') or bpy.data.materials.new('BOX_WHITE')
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    b = nt.nodes.new('ShaderNodeBsdfPrincipled')
    b.inputs['Base Color'].default_value = (0.86, 0.86, 0.86, 1)
    b.inputs['Roughness'].default_value = 0.32
    b.inputs['Coat Weight'].default_value = 0.25
    b.inputs['Coat Roughness'].default_value = 0.08
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def single_user(o):
    if o.data and o.data.users > 1:
        o.data = o.data.copy()


def stretch_y(objs, cut, d, skip=()):
    """Alarga el vehículo: todo lo que está detrás de y=cut se recorre +d (vértices o el objeto entero)."""
    for o in objs:
        if o.name in skip or o.parent is not None:
            continue
        mn, mx = C.world_bbox([o]) if o.type in ('MESH', 'CURVE', 'FONT') else ([o.location.y] * 3, [o.location.y] * 3)
        if o.type not in ('MESH', 'CURVE', 'FONT'):
            if o.matrix_world.translation.y > cut:
                o.location.y += d
            continue
        if mn[1] >= cut:
            o.location.y += d
        elif mx[1] > cut and o.type == 'MESH':
            single_user(o)
            me = o.data
            n = len(me.vertices)
            co = np.empty(n * 3, np.float32)
            me.vertices.foreach_get('co', co)
            co = co.reshape(-1, 3)
            M = np.array(o.matrix_world)
            Mi = np.linalg.inv(M)
            w = co @ M[:3, :3].T + M[:3, 3]
            sel = w[:, 1] > cut
            w[sel, 1] += d
            co2 = w @ Mi[:3, :3].T + Mi[:3, 3]
            me.vertices.foreach_set('co', co2.astype(np.float32).ravel())
            me.update()


def bake_transform(o, M):
    """Aplica M (mundo) a la malla y deja el objeto en identidad."""
    single_user(o)
    o.data.transform(M @ o.matrix_world)
    o.matrix_world = mathutils.Matrix.Identity(4)
    o.data.update()


def make_proxy(panel_mn, panel_mx, coll, eps=0.001):
    x0, y0, z0 = panel_mn
    x1, y1, z1 = panel_mx
    x0 -= eps; x1 += eps; y1 += eps
    verts, faces, uvs, fid = [], [], [], []

    def quad(vs, f):
        b = len(verts)
        verts.extend(vs)
        faces.append((b, b + 1, b + 2, b + 3))
        uvs.extend([(0, 0), (1, 0), (1, 1), (0, 1)])
        fid.append(f + 1)
    quad([(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], 0)   # cara 0: costado x- (u=0 atrás)
    quad([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], 1)   # cara 1: costado x+ (u=0 adelante)
    quad([(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], 2)   # cara 2: puertas (u=0 en x+)
    me = bpy.data.meshes.new(C.PROXY)
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name='mapuv')
    for i, l in enumerate(me.loops):
        uv.data[i].uv = uvs[l.vertex_index]
    a = me.attributes.new('mapface', 'FLOAT', 'FACE')
    a.data.foreach_set('value', fid)
    me.update()
    old = bpy.data.objects.get(C.PROXY)
    if old:
        remove_obj(old)
    ob = bpy.data.objects.new(C.PROXY, me)
    coll.objects.link(ob)
    ob.hide_render = True
    ob.visible_shadow = False
    return ob


def plate_material(img):
    m = bpy.data.materials.get('PLATE_MAT') or bpy.data.materials.new('PLATE_MAT')
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    b = nt.nodes.new('ShaderNodeBsdfPrincipled')
    t = nt.nodes.new('ShaderNodeTexImage')
    t.name = 'PLATE_IMG'
    t.image = img
    t.interpolation = 'Cubic'
    b.inputs['Metallic'].default_value = 0.35
    b.inputs['Roughness'].default_value = 0.28
    nt.links.new(t.outputs['Color'], b.inputs['Base Color'])
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def plate_image(model, w, h, tmp):
    p = plates.make_plate_image(model, os.path.join(tmp, f'plate_{model}.png'), w, h)
    img = bpy.data.images.load(p)
    img.name = f'PLATE_{model.upper()}'
    img.pack()
    return img


def setup_plate_b12(model, tmp):
    o = bpy.data.objects.get('1AUMARK S12') or bpy.data.objects.get(C.PLATE)
    if o is None:
        raise SystemExit('No encuentro la placa "1AUMARK S12" en el modelo')
    o.name = C.PLATE
    img = plate_image(model, 1476, 313, tmp)
    o.data.materials.clear()
    o.data.materials.append(plate_material(img))
    o.hide_render = False


def setup_plate_b6(model, tmp):
    plate = bpy.data.objects.get('Box003')     # placa física bajo la parrilla del S3
    txt = bpy.data.objects.get('Shape5')       # texto en geometría (se reemplaza por textura)
    if plate is None:
        raise SystemExit('No encuentro la placa (Box003) del S3')
    mn, mx = obj_bbox(plate)
    if txt:
        remove_obj(txt)
    w, h = mx[0] - mn[0], mx[2] - mn[2]
    y = mn[1] - 0.0008
    me = bpy.data.meshes.new(C.PLATE)
    me.from_pydata([(mn[0], y, mn[2]), (mx[0], y, mn[2]), (mx[0], y, mx[2]), (mn[0], y, mx[2])], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name='UVMap')
    for i, l in enumerate(me.loops):
        uv.data[i].uv = [(0, 0), (1, 0), (1, 1), (0, 1)][l.vertex_index]
    me.update()
    o = bpy.data.objects.new(C.PLATE, me)
    plate.users_collection[0].objects.link(o)
    px_h = 500
    img = plate_image(model, int(px_h * w / h), px_h, tmp)
    me.materials.append(plate_material(img))


def append_box(box_src):
    with bpy.data.libraries.load(box_src, link=False) as (src, dst):
        cj = []
        dst.collections = ['CAJA']
        dst.materials = [WHITE]
    coll = bpy.data.collections.get('CAJA')
    if coll and coll.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(coll)
    return coll


def subframe(coll, y0, y1, z0, z1, rail_x, mat):
    """Bastidor (largueros + travesaños) entre el chasis y el piso de la caja."""
    import bmesh
    me = bpy.data.meshes.new('SUBFRAME')
    bm = bmesh.new()

    def cube(cx, cy, cz, sx, sy, sz):
        r = bmesh.ops.create_cube(bm, size=1.0)
        for v in r['verts']:
            v.co.x = cx + v.co.x * sx
            v.co.y = cy + v.co.y * sy
            v.co.z = cz + v.co.z * sz
    h = z1 - z0
    for sx in (-1, 1):
        cube(sx * rail_x, (y0 + y1) / 2, z0 + h / 2, 0.09, y1 - y0, h)
    n = max(2, int((y1 - y0) / 0.55))
    for k in range(n + 1):
        y = y0 + 0.06 + (y1 - y0 - 0.12) * k / n
        cube(0, y, z1 - 0.04, 2 * rail_x + 0.5, 0.07, 0.08)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    o = bpy.data.objects.new('SUBFRAME', me)
    coll.objects.link(o)
    return o


def black_metal():
    m = bpy.data.materials.get('SUBFRAME_BLACK') or bpy.data.materials.new('SUBFRAME_BLACK')
    m.use_nodes = True
    b = m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value = (0.02, 0.02, 0.022, 1)
    b.inputs['Roughness'].default_value = 0.45
    b.inputs['Metallic'].default_value = 0.6
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kind', required=True, choices=list(KINDS))
    ap.add_argument('--src', required=True)
    ap.add_argument('--box-src', default='/home/user/work/src/Foton_Aumark_S12.blend',
                    help='blend de donde sale la colección CAJA (b6)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--remesh', default='drop', choices=['drop', 'voxel'], help='qué hacer con Remesh pesados')
    ap.add_argument('--voxel', type=float, default=0.006, help='vóxel mínimo con --remesh voxel')
    a = ap.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else None)
    K = KINDS[a.kind]
    tmp = tempfile.mkdtemp(prefix='prep_')

    scene = C.open_blend(a.src)
    strip_scene(scene)
    lighten(scene, a.voxel, a.remesh)
    for o in scene.objects:   # haces de los faros (manchas de luz en el piso)
        if o.type == 'LIGHT' and o.data.type == 'SPOT':
            o.hide_render = True

    if a.kind == 'b6':
        cab = bpy.data.collections[K['cab_coll']]
        cab_objs = [o for o in cab.all_objects if not o.hide_render and o.type == 'MESH']
        cmn, cmx = C.world_bbox(cab_objs)
        C.log('cabina S3 y:', round(cmn[1], 3), '..', round(cmx[1], 3))
        coll = append_box(a.box_src)
        front_y = cmx[1] + K['gap']
        setup_plate_b6(K['model'], tmp)
    else:
        coll = bpy.data.collections['CAJA']
        # alargar chasis antes de escalar la caja
        skip = {o.name for o in coll.all_objects}
        objs = [o for o in scene.objects]
        rear_old = obj_bbox(bpy.data.objects[SRC_BOX_OBJ])[1][1]
        d1 = sum(d for _, d in K['stretch'])
        for cut, d in K['stretch']:
            stretch_y(objs, cut, d, skip)
        mn0, _ = obj_bbox(bpy.data.objects[SRC_BOX_OBJ])
        rear_new = mn0[1] + K['A']
        d2 = rear_new - rear_old - d1
        if d2 > 0.01:
            stretch_y(objs, K['stretch_rear_cut'] + d1, d2, skip)
        C.log(f'chasis alargado: +{d1:.3f} m entre ejes, +{d2:.3f} m voladizo')
        front_y = mn0[1]
        setup_plate_b12(K['model'], tmp)

    white = bpy.data.materials.get(WHITE)
    paint_white(white)

    # --- caja: escalar a medidas de ficha y montar
    frame = bpy.data.objects[SRC_BOX_OBJ]
    fmn, fmx = obj_bbox(frame)
    sx = K['B'] / (fmx[0] - fmn[0])
    sy = K['A'] / (fmx[1] - fmn[1])
    sz = K['C'] / (fmx[2] - fmn[2])
    old_anchor = mathutils.Vector((0, fmn[1], fmn[2]))
    new_anchor = mathutils.Vector((0, front_y, K['box_bottom']))
    M = (mathutils.Matrix.Translation(new_anchor) @ mathutils.Matrix.Diagonal((sx, sy, sz, 1))
         @ mathutils.Matrix.Translation(-old_anchor))
    for o in coll.all_objects:
        if o.type == 'MESH':
            bake_transform(o, M)
    panel = bpy.data.objects[SRC_PANEL_OBJ]
    panel.name = C.PANEL
    bw = box_white_material()
    for s in panel.material_slots:
        s.material = bw
    pmn, pmx = obj_bbox(panel)
    fmn, fmx = obj_bbox(frame)
    C.log('caja exterior (m):', [round(fmx[i] - fmn[i], 4) for i in range(3)], 'panel:', [round(pmx[i] - pmn[i], 4) for i in range(3)])

    if K['box_bottom'] - K['rail_top'] > 0.02:
        subframe(coll, fmn[1] + 0.05, fmx[1] - 0.15, K['rail_top'], K['box_bottom'], K['rail_x'], black_metal())

    make_proxy(pmn, pmx, coll)

    bpy.context.view_layer.update()
    vb = C.world_bbox(C.vehicle_objects(scene))
    meta = dict(base=a.kind, model=K['model'], spec_mm=dict(A=K['A'] * 1000, B=K['B'] * 1000, C=K['C'] * 1000),
                box=dict(Lx=pmx[0] - pmn[0], Ly=pmx[1] - pmn[1], Lz=pmx[2] - pmn[2]),
                panel_min=list(pmn), panel_max=list(pmx), vehicle_min=vb[0], vehicle_max=vb[1],
                plates=plates.BASE_PLATES[a.kind], src=os.path.basename(a.src))
    C.set_meta(scene, meta)
    C.log('vehículo y:', round(vb[0][1], 3), '..', round(vb[1][1], 3), 'largo', round(vb[1][1] - vb[0][1], 3))

    # escena por defecto razonable
    C.setup_cycles(scene, samples=64, res=(1920, 1080), threads=0)
    C.beauty_color(scene)
    for _ in range(3):
        bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    try:
        bpy.data.use_autopack = False
    except Exception:
        pass
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out), compress=True)
    C.log('guardado', a.out, round(os.path.getsize(a.out) / 1e6, 1), 'MB')


if __name__ == '__main__':
    main()
