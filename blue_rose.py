"""
Blue Rose - Aesthetic Reel Edition (9:16)

Live preview :  python blue_rose.py
Render reel  :  python blue_rose.py --record
                (saves frames/ then run the ffmpeg command it prints)
Custom model :  python blue_rose.py --model path/to/your_rose.glb

Needs: pip install -r requirements.txt
The 3D model is NOT included in this repo - see README.md ("Getting a model").
"""
import argparse
import math
import os
import random
import sys

import numpy as np
import pygame
import trimesh

# ------------------------------------------------------------------ config
RW, RH = 720, 1280              # render size (9:16). Upscaled to 1080x1920 by ffmpeg
PREVIEW_SCALE = 0.72            # live preview window size vs render size
FPS = 30
LOOP_SECONDS = 15.0             # one full story: stem grows -> bud -> bloom -> hold -> fade
TAU = math.tau

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_CANDIDATES = [
    os.path.join(BASE_DIR, "rose.glb"),
    os.path.join(BASE_DIR, "models", "rose.glb"),
    os.path.join(BASE_DIR, "rose.glb", "source", "rose.glb"),   # Sketchfab-style download
]


def find_model(cli_path):
    if cli_path:
        return cli_path if os.path.isfile(cli_path) else None
    for p in MODEL_CANDIDATES:
        if os.path.isfile(p):
            return p
    return None

FOV = 930.0
CAM_Z = 14.2
CENTER_Y = 0.53                 # vertical screen center of the rose (fraction)
FORWARD_TILT = 0.42
NUM_SPARKLES = 3600


# ------------------------------------------------------------------ helpers
def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def soft_sprite(radius, color, peak=1.0, power=2.2):
    """Soft round glow sprite for additive blending (fast numpy version)."""
    yy, xx = np.mgrid[-radius:radius + 1, -radius:radius + 1]
    d = np.sqrt(xx ** 2 + yy ** 2) / max(1, radius)
    f = np.clip(1.0 - d, 0.0, 1.0) ** power * peak
    arr = np.zeros((radius * 2 + 1, radius * 2 + 1, 3), np.uint8)
    for c in range(3):
        arr[:, :, c] = np.clip(f * color[c], 0, 255).astype(np.uint8)
    return pygame.surfarray.make_surface(arr.swapaxes(0, 1))


def make_background():
    surf = pygame.Surface((RW, RH))
    surf.fill((0, 0, 0))
    return surf


def make_vignette():
    yy, xx = np.mgrid[0:RH, 0:RW]
    r = np.sqrt(((xx - RW / 2) / (RW / 2)) ** 2 + ((yy - RH / 2) / (RH / 2)) ** 2) / 1.414
    v = np.clip(1.0 - 0.62 * r ** 2.1, 0.0, 1.0)
    gray = (v * 255).astype(np.uint8)
    arr = np.stack([gray, gray, gray], axis=2)
    return pygame.surfarray.make_surface(arr.swapaxes(0, 1))


def make_grain(count=6):
    rng = np.random.default_rng(3)
    out = []
    for _ in range(count):
        n = rng.integers(0, 9, (RW, RH, 3), dtype=np.uint8)
        out.append(pygame.surfarray.make_surface(n))
    return out


def apply_bloom(surf):
    """Real glow: bright-pass -> heavy blur -> add back."""
    w, h = surf.get_size()
    small = pygame.transform.smoothscale(surf, (w // 4, h // 4))
    small.fill((70, 70, 70), special_flags=pygame.BLEND_SUB)   # bright pass
    wide = pygame.transform.smoothscale(small, (w // 16, h // 16))
    wide = pygame.transform.smoothscale(wide, (w, h))
    wide.fill((235, 235, 235), special_flags=pygame.BLEND_MULT)
    tight = pygame.transform.smoothscale(small, (w // 7, h // 7))
    tight = pygame.transform.smoothscale(tight, (w, h))
    tight.fill((105, 105, 105), special_flags=pygame.BLEND_MULT)
    surf.blit(wide, (0, 0), special_flags=pygame.BLEND_ADD)
    surf.blit(tight, (0, 0), special_flags=pygame.BLEND_ADD)


# ------------------------------------------------------------------ mesh
def load_rose(path):
    loaded = trimesh.load(path, force="scene")
    geoms = list(loaded.dump()) if isinstance(loaded, trimesh.Scene) else [loaded]
    V, F, LUM = [], [], []
    off = 0
    for g in geoms:
        if len(g.faces) == 0:
            continue
        try:
            col = np.array(g.visual.to_color().vertex_colors, dtype=np.float32)[:, :3]
            lum = col.mean(axis=1) / 255.0
        except Exception:
            lum = np.full(len(g.vertices), 0.5, np.float32)
        V.append(np.array(g.vertices, np.float32))
        F.append(np.array(g.faces, np.int32) + off)
        LUM.append(lum.astype(np.float32))
        off += len(g.vertices)
    verts = np.concatenate(V)
    faces = np.concatenate(F)
    vlum = np.concatenate(LUM)

    mn, mx = verts.min(axis=0), verts.max(axis=0)
    verts = ((verts - (mn + mx) * 0.5) * (13.4 / float((mx - mn).max()))).astype(np.float32)

    mesh = trimesh.Trimesh(vertices=verts, faces=faces, process=False)
    fn = np.array(mesh.face_normals, np.float32)
    area = np.array(mesh.area_faces, np.float32)

    # smooth normals welded by position, then blended with face normals to keep petal folds
    key = np.round(verts * 1e4).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    acc = np.zeros((inv.max() + 1, 3), np.float32)
    for k in range(3):
        np.add.at(acc, inv[faces[:, k]], fn * area[:, None])
    vn = acc[inv]
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-6)
    sm = vn[faces].mean(axis=1)
    fnb = 0.55 * sm + 0.45 * fn
    fnb /= np.maximum(np.linalg.norm(fnb, axis=1, keepdims=True), 1e-6)
    flum = vlum[faces].mean(axis=1)

    pts, f_idx = trimesh.sample.sample_surface(mesh, NUM_SPARKLES)
    pts = np.array(pts, dtype=np.float32)
    return verts, faces, fnb.astype(np.float32), flum, pts, fnb[f_idx].astype(np.float32)


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", action="store_true", help="render a seamless loop to frames/")
    ap.add_argument("--model", default=None, help="path to a rose .glb file")
    args = ap.parse_args()

    random.seed(7)
    np.random.seed(7)

    pygame.init()
    win_size = (int(RW * PREVIEW_SCALE), int(RH * PREVIEW_SCALE))
    window = pygame.display.set_mode(win_size)
    pygame.display.set_caption("Blue Rose - Aesthetic Reel")
    clock = pygame.time.Clock()

    # ---- sprites
    sp_cyan = [soft_sprite(3, (210, 250, 255), 0.25 + 0.2 * i, 2.0) for i in range(4)]
    sp_blue = [soft_sprite(3, (120, 190, 255), 0.18 + 0.16 * i, 2.0) for i in range(4)]
    sp_green = [soft_sprite(3, (130, 255, 185), 0.22 + 0.2 * i, 2.0) for i in range(4)]
    sp_mote = soft_sprite(7, (210, 255, 235), 0.95, 2.4)
    sp_mote_g = soft_sprite(5, (110, 255, 170), 0.8, 2.2)
    dots = [soft_sprite(2, (175, 215, 255), p, 3.0) for p in (0.25, 0.5, 0.8, 1.0)]
    dots_g = [soft_sprite(2, (150, 255, 200), p, 3.0) for p in (0.25, 0.5, 0.8, 1.0)]

    bg = make_background()
    vignette = make_vignette()
    grains = make_grain()

    # ---- model
    model_path = find_model(args.model)
    if model_path is None:
        print("Could not find a rose model (.glb).")
        print("Put one next to this script as rose.glb, or run:")
        print("    python blue_rose.py --model path/to/your_rose.glb")
        print("See README.md > 'Getting a model'.")
        sys.exit(1)
    print("Using model:", model_path)
    verts, faces, fnorm, flum, pts, pnorm = load_rose(model_path)
    print(f"Loaded rose: {len(verts)} vertices, {len(faces)} triangles")

    min_y, max_y = float(verts[:, 1].min()), float(verts[:, 1].max())
    span = max(1e-3, max_y - min_y)
    thr = min_y + span * 0.56
    bm = verts[:, 1] >= thr
    cx = float(verts[bm, 0].mean())
    cz = float(verts[bm, 2].mean())

    def weights(c):
        isb = c[:, 1] >= thr
        bh = np.clip((c[:, 1] - thr) / max(1e-3, max_y - thr), 0.0, 1.0)
        rad = np.hypot(c[:, 0] - cx, c[:, 2] - cz)
        mr = max(1e-3, float(rad[isb].max())) if isb.any() else 1.0
        return isb, bh, np.clip(rad / mr, 0.0, 1.0)

    v_isb, v_bh, v_rad = weights(verts)
    p_isb, p_bh, p_rad = weights(pts)
    f_isb, f_bh, f_rad = weights(verts[faces].mean(axis=1))
    dm = flum / max(1e-3, float(flum.mean()))
    f_detail = np.clip(1.0 + 1.6 * (dm - 1.0), 0.45, 1.7).astype(np.float32)

    cos_ft, sin_ft = math.cos(FORWARD_TILT), math.sin(FORWARD_TILT)
    reveal_y = max_y + 1.0

    def pose_points(P, isb, bh, ease, cs, ss, bud=1.0, rad=None):
        v = P.copy()
        delay = (1.0 - rad) * 0.45                              # inner petals open later
        o = np.clip((bud - delay) / 0.55, 0.0, 1.0)
        o = o * o * (3.0 - 2.0 * o)                             # per-vertex openness
        bs = 1.0 - (1.0 - o) * 0.68 * (0.5 + 0.5 * bh)          # petals wrap inward when closed
        ex = np.where(isb, (1.02 + ease * (0.05 + 0.22 * bh ** 1.25)) * bs, 1.0)
        v[:, 0] = cx + (v[:, 0] - cx) * ex
        v[:, 2] = cz + (v[:, 2] - cz) * ex
        v[:, 1] -= np.where(isb, ease * 0.22 * bh ** 1.4, 0.0)
        v[:, 1] = np.where(isb, thr + (v[:, 1] - thr) * (0.78 + 0.22 * o), v[:, 1])
        dy = v[:, 1] - thr
        ty = np.where(isb, thr + dy * cos_ft - v[:, 2] * sin_ft, v[:, 1])
        tz = np.where(isb, dy * sin_ft + v[:, 2] * cos_ft, v[:, 2])
        x = v[:, 0] * cs + tz * ss
        z = -v[:, 0] * ss + tz * cs
        return np.stack([x, ty, z], axis=1)

    def pose_normals(N, isb, cs, ss):
        ny = np.where(isb, N[:, 1] * cos_ft - N[:, 2] * sin_ft, N[:, 1])
        nz = np.where(isb, N[:, 1] * sin_ft + N[:, 2] * cos_ft, N[:, 2])
        nx = N[:, 0] * cs + nz * ss
        nz2 = -N[:, 0] * ss + nz * cs
        return np.stack([nx, ny, nz2], axis=1)

    # ---- lighting
    L = np.array([-0.45, 0.65, 0.75], np.float32)
    L /= np.linalg.norm(L)
    Hh = L + np.array([0, 0, 1], np.float32)
    Hh /= np.linalg.norm(Hh)

    C = lambda r, g, b: np.array([r, g, b], np.float32)
    deep, mid, tip = C(5, 18, 88), C(22, 88, 214), C(70, 150, 235)

    def shade(nrm, isb, bh, rad, detail, bud=1.0):
        nrm = nrm * np.where(nrm[:, 2:3] < 0, -1.0, 1.0)          # two-sided petals
        nz = np.clip(nrm[:, 2], 0, 1)
        fres = ((1.0 - nz) ** 2.4)[:, None]
        wrap = (np.clip((nrm @ L) * 0.5 + 0.5, 0, 1) ** 1.6)[:, None]
        spec = (np.clip(nrm @ Hh, 0, 1) ** 24)[:, None]
        det = detail[:, None]

        tone = np.clip(0.15 + 0.60 * smooth(0.15, 0.95, rad) + 0.22 * bh, 0, 1)[:, None]
        base = deep + (mid - deep) * tone
        base = base + (tip - base) * tone ** 3
        ao = (0.28 + 0.72 * smooth(0.05, 0.80, rad))[:, None]
        col_b = base * ao * (0.25 + 1.0 * wrap) * det * (0.55 + 0.45 * bud)
        col_b += (fres * C(60, 150, 255) * 0.50 + spec * C(190, 235, 255) * 0.22) * (0.35 + 0.65 * bud)
        col_b += (smooth(0.72, 1.0, rad)[:, None] * (0.2 + fres)) * C(110, 60, 230) * 0.4

        col_l = C(7, 58, 36) * (0.25 + 1.0 * wrap) * det
        col_l = col_l + fres * C(35, 185, 105) * 0.55 + spec * C(120, 255, 170) * 0.15
        return np.clip(np.where(isb[:, None], col_b, col_l), 0, 255)

    # ---- ambient particles (periodic so the loop is seamless)
    dust = []
    for _ in range(190):
        dust.append({
            "x": random.uniform(-7.5, 7.5),
            "y": random.uniform(-9.0, 9.0),
            "z": random.uniform(-7.0, 3.0),
            "n": random.choice((1, 1, 2)),
            "ph": random.uniform(0, TAU),
            "g": random.random() < 0.3,
        })
    DUST_SPAN = 18.0

    def project(x, y, z):
        s = FOV / max(0.5, CAM_Z - z)
        return RW * 0.5 + x * s, RH * CENTER_Y - y * s, s

    scene = pygame.Surface((RW, RH))

    def draw_motes(t, front):
        n = 64
        for i in range(n):
            u = i / n
            v = (u + t / LOOP_SECONDS) % 1.0                 # travels up the stem, loops
            ang = TAU * (u * 2.3 + t / LOOP_SECONDS)
            r = 1.05 + 0.45 * math.sin(TAU * (u * 3 + t / LOOP_SECONDS))
            x = math.sin(ang) * r
            z = math.cos(ang) * r * 0.8
            y = -6.0 + v * 9.5
            if y > reveal_y - 0.3:
                continue
            if (z >= 0) != front:
                continue
            fade = math.sin(math.pi * v) ** 1.3
            if fade < 0.08:
                continue
            sx, sy, s = project(x, y, z)
            spr = sp_mote if fade > 0.6 else sp_mote_g
            scene.blit(spr, (int(sx - spr.get_width() / 2), int(sy - spr.get_height() / 2)),
                       special_flags=pygame.BLEND_ADD)

    def draw_dust(t, front):
        for d in dust:
            y = ((d["y"] + 9.0 + t * d["n"] * DUST_SPAN / LOOP_SECONDS) % DUST_SPAN) - 9.0
            x = d["x"] + math.sin(TAU * d["n"] * t / LOOP_SECONDS + d["ph"]) * 0.25
            z = d["z"]
            if (z >= 0.5) != front:
                continue
            sx, sy, s = project(x, y, z)
            tw = 0.5 + 0.5 * math.sin(TAU * 2 * t / LOOP_SECONDS * d["n"] + d["ph"])
            depth = 0.55 + 0.45 * (z + 7.0) / 10.0            # far dots are dimmer
            lvl = min(3, int(tw * depth * 4.2))
            spr = (dots_g if d["g"] else dots)[lvl]
            scene.blit(spr, (int(sx - 2), int(sy - 2)), special_flags=pygame.BLEND_ADD)

    twinkle_phase = np.random.uniform(0, TAU, NUM_SPARKLES).astype(np.float32)
    spark_keep = np.random.rand(NUM_SPARKLES).astype(np.float32)

    # ---- frame loop
    total_frames = int(LOOP_SECONDS * FPS)
    frame = 0
    t = 0.0
    if args.record:
        os.makedirs(os.path.join(BASE_DIR, "frames"), exist_ok=True)

    running = True
    while running:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                running = False
        if not running:
            break

        if args.record:
            t = frame / FPS
        else:
            t += clock.tick(FPS) / 1000.0
        phase = (t % LOOP_SECONDS) / LOOP_SECONDS

        tt = t % LOOP_SECONDS
        grow = float(smooth(0.6, 6.0, tt))                       # stem rises, bud follows
        bud = float(smooth(6.0, 12.4, tt))                       # bud opens into the rose
        breath = 0.5 - 0.5 * math.cos(TAU * phase * 2)
        ease = bud * (0.85 + 0.15 * breath)
        reveal_y = min_y + (max_y - min_y) * grow * 1.02
        tilt = FORWARD_TILT * (0.12 + 0.88 * bud)
        cos_ft, sin_ft = math.cos(tilt), math.sin(tilt)
        fade = float(smooth(0.0, 0.8, tt) * (1.0 - smooth(14.1, 15.0, tt)))
        sway = math.sin(TAU * phase) * 0.12
        cs, ss = math.cos(sway), math.sin(sway)

        scene.blit(bg, (0, 0))
        draw_dust(t, front=False)
        draw_motes(t, front=False)

        # ---- pose + shade mesh
        v = pose_points(verts, v_isb, v_bh, ease, cs, ss, bud, v_rad)
        nrm = pose_normals(fnorm, f_isb, cs, ss)
        fcol = shade(nrm, f_isb, f_bh, f_rad, f_detail, bud).astype(np.int32)

        s = FOV / np.maximum(0.5, CAM_Z - v[:, 2])
        sx = (RW * 0.5 + v[:, 0] * s).astype(np.int32)
        sy = (RH * CENTER_Y - v[:, 1] * s).astype(np.int32)

        x0, x1, x2 = sx[faces[:, 0]], sx[faces[:, 1]], sx[faces[:, 2]]
        y0, y1, y2 = sy[faces[:, 0]], sy[faces[:, 1]], sy[faces[:, 2]]
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)

        order = np.argsort(v[faces, 2].mean(axis=1))              # painter's algorithm
        face_vis = (verts[faces][:, :, 1].mean(axis=1) <= reveal_y)
        order = order[(area[order] != 0) & face_vis[order]]

        coords = np.stack([x0, y0, x1, y1, x2, y2], axis=1)[order].tolist()
        colors = np.minimum(fcol[order], 255).tolist()
        poly = pygame.draw.polygon
        for c, k in zip(coords, colors):
            poly(scene, k, ((c[0], c[1]), (c[2], c[3]), (c[4], c[5])))

        # ---- twinkling surface sparkles (only camera-facing points)
        p = pose_points(pts, p_isb, p_bh, ease, cs, ss, bud, p_rad)
        pn = pose_normals(pnorm, p_isb, cs, ss)
        front = (p[:, 2] > -0.35) & (pn[:, 2] > 0.12) & (pts[:, 1] <= reveal_y) \
                & (spark_keep < np.where(p_isb, float(smooth(0.25, 0.9, bud)), 1.0))
        idxs = np.nonzero(front)[0]
        ps = FOV / np.maximum(0.5, CAM_Z - p[idxs, 2])
        psx = (RW * 0.5 + p[idxs, 0] * ps).astype(np.int32).tolist()
        psy = (RH * CENTER_Y - p[idxs, 1] * ps).astype(np.int32).tolist()
        tw = 0.5 + 0.5 * np.sin(TAU * 3 * phase + twinkle_phase[idxs])
        lvl = np.minimum((tw * 3.99).astype(int), 3).tolist()
        isb_l = p_isb[idxs].tolist()
        rad_l = p_rad[idxs].tolist()
        for i in range(len(idxs)):
            if lvl[i] < 2:
                continue
            if isb_l[i]:
                spr = sp_cyan[lvl[i]] if rad_l[i] > 0.55 else sp_blue[lvl[i]]
            else:
                spr = sp_green[lvl[i]]
            scene.blit(spr, (psx[i] - 3, psy[i] - 3), special_flags=pygame.BLEND_ADD)

        draw_motes(t, front=True)
        draw_dust(t, front=True)

        # ---- post: bloom, vignette, grain
        apply_bloom(scene)
        scene.blit(vignette, (0, 0), special_flags=pygame.BLEND_MULT)
        scene.blit(grains[frame % len(grains)], (0, 0), special_flags=pygame.BLEND_ADD)
        kf = int(255 * fade)
        scene.fill((kf, kf, kf), special_flags=pygame.BLEND_MULT)

        if args.record:
            pygame.image.save(scene, os.path.join(BASE_DIR, "frames", f"f_{frame:04d}.png"))
            pygame.display.set_caption(f"Recording {frame + 1}/{total_frames}")
        window.blit(pygame.transform.smoothscale(scene, win_size), (0, 0))
        pygame.display.flip()

        frame += 1
        if args.record and frame >= total_frames:
            running = False

    pygame.quit()
    if args.record:
        print("\nDone. Now run this in the same folder:\n")
        print('ffmpeg -framerate 30 -i frames/f_%04d.png -vf "scale=1080:1920:flags=lanczos" '
              '-c:v libx264 -pix_fmt yuv420p -crf 14 -preset slow blue_rose_loop.mp4')
        print('\nTo make it ~36 s (3 loops):\n')
        print("ffmpeg -stream_loop 2 -i blue_rose_loop.mp4 -c copy blue_rose_reel.mp4")
    sys.exit()


if __name__ == "__main__":
    main()
