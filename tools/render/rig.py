"""Cámara orbital de 72 vistas para el configurador.

Vista j (0..71) => ángulo de órbita phi = 315° + 5°·j (mod 360), medido desde el frente del vehículo:
  phi=0   (j=9)  frente            phi=90  (j=27) costado derecho del vehículo (cara 1 del mapa)
  phi=180 (j=45) puertas traseras  phi=270 (j=63) costado izquierdo de la imagen (cara 0 del mapa)
  j=0 => 315° = 3/4 frontal con la cabina a la derecha de la imagen.
Con el vehículo mirando a -Y:  cam = centro + (R·sin(phi), -R·cos(phi), H), mirando a (cx, cy, tz).

Los valores de PRESETS se midieron ajustando (mínimos cuadrados, `python3 rig.py fit`) los mapas
actuales de configurador/m/{b6,b12}/map contra la geometría de la caja anterior: error RMS < 0.3 px.
  b12: R=18.72 m, H=3.058 m, tz=1.448 m, lente 50 mm (sensor 36 mm horizontal), centro = (0,0)
       del Foton_Aumark_S12.blend, cuyo vehículo medía 8.31 m de largo (centro del largo = 0).
  b6:  R=13.85 m, H=2.889 m, tz=1.414 m, lente 50 mm; vehículo de ~6.10 m.
Con fit='auto' el radio se escala con el largo actual del vehículo para que ocupe el mismo tamaño en
pantalla que en los renders actuales (y la altura conserva el mismo ángulo de elevación).
"""
import math
import argparse

NJ = 72
PRESETS = {
    'b12': dict(R=18.72, H=3.058, tz=1.448, lens=50.0, Lref=8.31),
    'b6': dict(R=13.85, H=2.889, tz=1.414, lens=50.0, Lref=6.10),
}


def view_angle(j):
    return (315.0 + 5.0 * j) % 360.0


def orbit_params(base, vehicle_bbox=None, fit='auto', radius=None, height=None, target_z=None,
                 lens=None, center=None, scale=1.0):
    """Devuelve dict(R,H,tz,lens,cx,cy). vehicle_bbox=(mn,mx) en metros (para centrar/escalar)."""
    p = dict(PRESETS.get(base, PRESETS['b12']))
    cx, cy = 0.0, 0.0
    L = p['Lref']
    if vehicle_bbox:
        mn, mx = vehicle_bbox
        cx = 0.0  # el vehículo es simétrico en X
        cy = 0.5 * (mn[1] + mx[1])
        L = mx[1] - mn[1]
    R, H, tz = p['R'], p['H'], p['tz']
    if fit == 'auto' and vehicle_bbox:
        k = L / p['Lref']
        R = p['R'] * k
        H = tz + (p['H'] - p['tz']) * k
    R *= scale
    if radius is not None:
        R = radius
    if target_z is not None:
        tz = target_z
    if height is not None:
        H = height
    if center is not None:
        cx, cy = center
    return dict(R=R, H=H, tz=tz, lens=lens or p['lens'], cx=cx, cy=cy, L=L)


def cam_pose(j, rp):
    """(location, look_at) para la vista j."""
    phi = math.radians(view_angle(j))
    loc = (rp['cx'] + rp['R'] * math.sin(phi), rp['cy'] - rp['R'] * math.cos(phi), rp['H'])
    return loc, (rp['cx'], rp['cy'], rp['tz'])


def ensure_camera(scene, name='RIG_CAM'):
    import bpy
    cam = bpy.data.objects.get(name)
    if cam is None:
        cd = bpy.data.cameras.new(name)
        cam = bpy.data.objects.new(name, cd)
        scene.collection.objects.link(cam)
    scene.camera = cam
    return cam


def place_camera(scene, j, rp, cam=None):
    import mathutils
    cam = cam or ensure_camera(scene)
    loc, at = cam_pose(j, rp)
    cam.location = loc
    d = mathutils.Vector(at) - mathutils.Vector(loc)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cd = cam.data
    cd.type = 'PERSP'
    cd.lens = rp['lens']
    cd.sensor_width = 36.0
    cd.sensor_fit = 'HORIZONTAL'
    cd.shift_x = cd.shift_y = 0.0
    cd.clip_start = 0.1
    cd.clip_end = 500.0
    cd.dof.use_dof = False
    return cam


# ---------------------------------------------------------------------------------------------
# Ajuste de parámetros contra los mapas actuales (documenta de dónde salen los PRESETS)
# ---------------------------------------------------------------------------------------------
def _fit(map_dir, box, box_min, views, fit_offset, W=1920, Hh=1080):
    import numpy as np
    from PIL import Image

    def pts(j, step=7):
        im = np.array(Image.open(f'{map_dir}/{j:02d}.webp').convert('RGB')).astype(int)
        V = (im[..., 1] % 16) * 256 + im[..., 2]
        U = im[..., 0] * 16 + im[..., 1] // 16
        ys, xs = np.nonzero(V > 0)
        ys, xs = ys[::step], xs[::step]
        Vv = V[ys, xs]
        f = (Vv - 1) // 1365
        v = ((Vv - 1) % 1365) / 1364
        u = U[ys, xs] / 4095
        Lx, Ly, Lz = box
        x0, y0, z0 = box_min
        P = np.zeros((len(xs), 3))
        z = z0 + v * Lz
        m = f == 0; P[m] = np.c_[np.full(m.sum(), x0), y0 + Ly * (1 - u[m]), z[m]]
        m = f == 1; P[m] = np.c_[np.full(m.sum(), x0 + Lx), y0 + Ly * u[m], z[m]]
        m = f == 2; P[m] = np.c_[x0 + Lx * (1 - u[m]), np.full(m.sum(), y0 + Ly), z[m]]
        ok = f <= 2
        return P[ok], np.c_[xs[ok] + .5, ys[ok] + .5]

    def project(p, P, j):
        cx, cy, R, H, tz, f, dphi = p[:7]
        phi = np.radians(315 + 5 * j + dphi)
        C = np.array([cx + R * np.sin(phi), cy - R * np.cos(phi), H])
        fw = np.array([cx, cy, tz]) - C; fw /= np.linalg.norm(fw)
        rt = np.cross(fw, [0, 0, 1]); rt /= np.linalg.norm(rt); up = np.cross(rt, fw)
        d = P - C; zc = d @ fw
        fp = f / 36 * W
        return np.c_[W / 2 + fp * (d @ rt) / zc, Hh / 2 - fp * (d @ up) / zc]

    data = [(j,) + pts(j) for j in views]

    def res(p):
        return np.concatenate([(project(p, P + (p[7:10] if fit_offset else 0), j) - X).ravel() for j, P, X in data])

    p = np.array([0, 0, 18, 1.6, 1.5, 50, 0] + ([0, 0, 0] if fit_offset else []), float)
    lam = 1e-3
    for _ in range(200):
        r = res(p)
        J = np.zeros((len(r), len(p)))
        for k in range(len(p)):
            dp = np.zeros(len(p)); dp[k] = 1e-5 * max(1, abs(p[k]))
            J[:, k] = (res(p + dp) - r) / dp[k]
        A = J.T @ J
        step = np.linalg.solve(A + lam * np.diag(np.diag(A)), -J.T @ r)
        if (res(p + step) ** 2).sum() < (r ** 2).sum():
            p = p + step; lam *= 0.3
        else:
            lam *= 10
        if np.abs(step).max() < 1e-7:
            break
    r = res(p)
    return p, float(np.sqrt((r ** 2).mean()))


def main():
    ap = argparse.ArgumentParser(description='Cámara orbital: tabla de poses o ajuste contra mapas actuales')
    ap.add_argument('cmd', choices=['table', 'fit'])
    ap.add_argument('--base', default='b12')
    ap.add_argument('--map-dir', help='carpeta con map/NN.webp actuales (cmd fit)')
    a = ap.parse_args()
    if a.cmd == 'table':
        rp = orbit_params(a.base)
        for j in range(NJ):
            loc, at = cam_pose(j, rp)
            print(j, view_angle(j), [round(x, 3) for x in loc])
    else:
        # caja anterior: b12 = box_detal1 del Foton_Aumark_S12.blend; b6 = esa caja escalada (posición libre)
        if a.base == 'b12':
            p, rms = _fit(a.map_dir, (2.2592, 6.3483, 2.3247), (-1.1296, -2.2325, 1.1193), [0, 9, 18, 27, 45, 54, 63], False)
        else:
            p, rms = _fit(a.map_dir, (2.13845, 4.15763, 2.07915), (-1.069, 0, 1.0), [0, 9, 18, 27, 45, 54, 63], True)
        print('rms px', rms)
        print('cx cy R H tz lens dphi [offset]', [round(float(x), 4) for x in p])


if __name__ == '__main__':
    main()
