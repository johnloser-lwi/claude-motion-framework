"""mg3d: motion graphics as real 3D scenes in Blender (style-agnostic). READ docs/BLENDER_TECHNICAL.md first.

The idea: every element (character, text, icon) is FIXED in 3D space at its own depth; only the camera moves, so
camera moves produce real parallax. Compose first (where things sit), then animate the camera between framings.
Flat look: emission only, no lights, soft shadows are pre-blurred images. EEVEE, rendered on the GPU.

The LOOK comes from style/blender.json (palette, fonts, depths, camera curves, shadow, safe margins), learned like
the rest of the style pack. This file holds no client values.

Coordinates: design space = the timeline frame in px (W x H, y down). A View is a camera position (x, y, camz) in
world units; at the reference distance D, 1 world unit at depth z = 0 is 100 px. Place elements in PIXELS AS SEEN
FROM A VIEW at a depth z (z > 0 nearer the camera, z < 0 further): world() fixes the position and scales the element
so it reads at exactly that size from that view.

    import sys; sys.path.insert(0, "<framework>/blender"); import mg3d
    s = mg3d.Scene("my_scene", L=180, out_dir=os.path.dirname(os.path.abspath(__file__)))   # the scene's own folder
    V = s.view()
    s.bg()                                                    # style background, fixed to the camera
    s.image("hero", cx=900, cy=900, h_px=1300, z=s.Z["hero"], view=V, color="primary", enter=0)
    s.text(["A quote that rises", "word by word..."], 1750, 650, s.Z["quote"], V, size=88, face="quote",
           mode="words", at=30)
    s.start(V); s.land(); s.move("push", 34, s.view(zoom=1.1)); s.finish()
In a video's own folder (docs/FILES.md) the previews go to its Renders folder and the .blend carries its pictures and
fonts inside. Run: blender -b --python build.py   (preview at style preview_scale; final via render_parallel.py)
"""
import bpy, math, os, json, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STYLE_DIR = os.path.join(ROOT, "style")               # a scene in a video folder switches this to the video's own copy
sys.path.insert(0, os.path.join(ROOT, "tools"))
import project_files
FFMPEG = next((p for p in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg") if os.path.exists(p)), "ffmpeg")

# ---------------------------------------------------------------------------------------------- style
DEFAULT_STYLE = {                    # PLACEHOLDERS only (plain eases, neutral depths): the look is learned into style/blender.json
    "W": 2560, "H": 1440, "fps": 29.97,
    "preview_scale": 0.5, "preview_samples": 16,
    "palette": {"ground": "#2a2a2a", "primary": "#e8e8e8", "accent": "#4aa3ff", "text": "#ffffff", "text-2": "#b8b8b8",
                "shadow": "#000000"},
    "fonts": {},                       # {"label": "Inter-Bold.ttf", "quote": "Inter-BoldItalic.ttf", ...} in style/fonts
    "txt_scale": 1.3,                  # Blender font units per CSS px (measured for Roboto; check with text_w for a new font)
    "depth": {"hero": 0.0, "text": -5.0, "quote": -20.0, "group_back": -1.0, "front": 5.0, "icon": -15.0, "bg": -150.0},
    "safe": 0.10, "title_safe_x": 0.10,
    "image_shadow": [12, 12, 20, 0.5], "icon_shadow": [8, 8, 14, 0.5],
    "text_shadow": [4, 5, 0.5], "soft_text_shadow": True, "shadow_blur": 0.06, "shadow_big": 150,
    "entrance": {"rise_px": 80, "frames": 45, "ease": [0.22, 1.0, 0.36, 1.0]},
    "text_block": {"frames": 30, "rise_px": None},
    "text_words": {"frames": 30, "stagger": 4, "rise_px": 40},
    "curves": {"LANDING": [0.0, 0.0, 0.58, 1.0], "S": [0.65, 0.0, 0.35, 1.0], "PUSH": [0.65, 0.0, 0.35, 1.0],
               "REVEAL": [0.65, 0.0, 0.35, 1.0], "SLIDE": [0.65, 0.0, 0.35, 1.0]},
    "land_zoom": 1.05, "land_min_frames": 0,
    "background": None,                # file in style/ (image or video) shown behind everything, fixed to the camera
}


def places(out_dir):
    """(preview folder, frames folder, cache folder) of a scene, and the style it is built with. In a video folder
    all three are in Renders, so the scene folder only holds what is needed to make the scene again."""
    global STYLE_DIR
    STYLE_DIR = str(project_files.style_dir(out_dir))
    v = project_files.scene_video(out_dir); up = os.path.dirname(out_dir)
    if v:
        return str(v.previews), str(v.work / os.path.basename(os.path.normpath(out_dir)) / "frames"), str(v.work / "_cache")
    return os.path.join(up, "previews"), os.path.join(out_dir, "frames"), os.path.join(up, "_cache")


def preview_file(out_dir, folder, old_name, suffix=".mp4"):
    """the next free <scene>_r<n> in a video's Renders/Previews, else the name used in the kit's own project folder"""
    p = project_files.output(out_dir, suffix=suffix, preview=True)
    return str(p) if p else os.path.join(folder, old_name + suffix)


def save_blend(path):
    """save with absolute paths; in a video folder also pack pictures and fonts, so the file opens anywhere"""
    bpy.ops.file.make_paths_absolute()
    if project_files.scene_video(os.path.dirname(path)):
        bpy.context.preferences.filepaths.save_version = 0             # no .blend1 copies in Project Files
        try:
            bpy.ops.file.pack_all()
        except RuntimeError as e:                                       # clips cannot be packed; the FILES check covers them
            print("MG3D_WARN not everything could be packed:", e)
    bpy.ops.wm.save_as_mainfile(filepath=path, relative_remap=False)


def load_style(path=None):
    st = json.loads(json.dumps(DEFAULT_STYLE))
    p = path or os.path.join(STYLE_DIR, "blender.json")
    if os.path.exists(p):
        user = json.load(open(p))
        for k, v in user.items():
            if k.startswith("_"):
                continue
            if isinstance(v, dict) and isinstance(st.get(k), dict):
                st[k].update(v)
            else:
                st[k] = v
    return st


# ---------------------------------------------------------------------------------------------- eases
expo_out = lambda x: 1.0 if x >= 1 else 1 - 2 ** (-10 * x)
p3_out = lambda x: 1 - (1 - x) ** 3
p1_in = lambda x: x


def bez(x1, y1, x2, y2):
    """CSS cubic-bezier as an ease function"""
    def f(x):
        if x <= 0: return 0.0
        if x >= 1: return 1.0
        lo, hi = 0.0, 1.0
        for _ in range(40):
            u = (lo + hi) / 2
            bx = 3 * x1 * u * (1 - u) ** 2 + 3 * x2 * u ** 2 * (1 - u) + u ** 3
            lo, hi = (u, hi) if bx < x else (lo, u)
        u = (lo + hi) / 2
        return 3 * y1 * u * (1 - u) ** 2 + 3 * y2 * u ** 2 * (1 - u) + u ** 3
    return f


def peak_frac(curve):
    """where (0-1) a bezier curve is fastest"""
    f = bez(*curve); us = np.linspace(0, 1, 401); v = np.array([f(u) for u in us])
    return float(us[int(np.argmax(np.diff(v)))])


def peak_speed(curve):
    """peak speed as a multiple of the average speed (a soft ease under ~2.5x reads as linear)"""
    f = bez(*curve); us = np.linspace(0, 1, 401); v = np.array([f(u) for u in us])
    return float(np.max(np.diff(v)) * 400)


def hex_lin(h, a=1.0):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple((v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c) + (a,)


def _fcurves(ob):
    """fcurves of an object's action (Blender 4.4+/5.x slotted actions, or older)"""
    ad = ob.animation_data; act = ad.action
    try:
        from bpy_extras.anim_utils import action_get_channelbag_for_slot
        cb = action_get_channelbag_for_slot(act, ad.action_slot)
        if cb is not None:
            return list(cb.fcurves)
    except Exception:
        pass
    return list(getattr(act, "fcurves", []))


def _blur(a, sigma):
    """fast gaussian (3 box passes)"""
    r = max(1, int(round(sigma * math.sqrt(3))))
    for _ in range(3):
        for ax in (0, 1):
            c = np.cumsum(np.pad(a, [(r + 1, r) if i == ax else (0, 0) for i in (0, 1)]), axis=ax)
            a = (np.take(c, range(2 * r + 1, c.shape[ax]), axis=ax) - np.take(c, range(0, c.shape[ax] - 2 * r - 1), axis=ax)) / (2 * r + 1)
    return a


def gpu_only(scene=None):
    """HARD RULE: when a GPU exists, nothing renders or denoises on the CPU. Returns the enabled devices."""
    sc = scene or bpy.context.scene
    try:
        p = bpy.context.preferences.addons["cycles"].preferences
    except KeyError:
        return []
    for t in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            p.compute_device_type = t; p.get_devices()
            if any(d.type != "CPU" for d in p.devices):
                break
        except TypeError:
            continue
    for d in p.devices:
        d.use = d.type != "CPU"
    gpus = [d.name for d in p.devices if d.use]
    if gpus:
        sc.cycles.device = "GPU"
        try:
            sc.cycles.denoising_use_gpu = True
        except AttributeError:
            pass
    return gpus


# ---------------------------------------------------------------------------------------------- scene
class Scene:
    def __init__(s, key, L, out_dir, preview_dir=None, style=None, at=None, audio=None):
        # at: the scene's first frame on the edit timeline (marker frame) -> its sound is put under the preview
        # (tools/timeline_audio.py; audio=False leaves it silent, None = the project default)
        s.at, s.audio = at, audio
        previews, s.frames, s.cache = places(out_dir)
        s.st = style if isinstance(style, dict) else load_style(style)
        s.W, s.H = s.st["W"], s.st["H"]
        s.D = s.W / 100.0 / 1.5               # 24 mm lens, 36 mm sensor: W/100 units wide at distance D
        s.Z = s.st["depth"]; s.CURVE = s.st["curves"]; s.TXT = s.st["txt_scale"]
        s.key, s.L, s.out = key, L, out_dir
        s.prev = preview_dir or previews
        for d in (out_dir, s.frames, s.prev, s.cache):
            os.makedirs(d, exist_ok=True)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sc = s.sc = bpy.context.scene
        for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            try:
                sc.render.engine = eng; break
            except TypeError:
                pass
        sc.eevee.taa_render_samples = s.st["preview_samples"]
        sc.view_settings.view_transform = "Standard"
        ps = s.st["preview_scale"]
        sc.render.resolution_x, sc.render.resolution_y = round(s.W * ps), round(s.H * ps)
        sc.render.resolution_percentage = 100
        fps = float(s.st["fps"])
        sc.render.fps, sc.render.fps_base = (round(fps), 1.0) if abs(fps - round(fps)) < 1e-3 else (round(fps), round(fps) / fps)
        sc.frame_start, sc.frame_end = 0, L - 1
        sc.render.image_settings.file_format = "PNG"
        sc.render.filepath = os.path.join(s.frames, "f_")
        s.font = {}; s.safe_items = []; s.moves = []; s.rig = None; s.warn = []; s.bg_obj = None; s.entrances = []
        s.HIDE = s._mat("HIDDEN", color=(0, 0, 0, 1))[0]
        s.HIDE.node_tree.nodes["opacity"].outputs[0].default_value = 0.0

    # ------------------------------------------------------------------ colour / views
    def col(s, c, a=1.0):
        """palette token ("accent") or hex ("#ffcc00") -> linear RGBA"""
        if isinstance(c, (tuple, list)):
            return tuple(c) if len(c) == 4 else tuple(c) + (a,)
        return hex_lin(s.st["palette"].get(c, c), a)

    def view(s, x=0.0, y=0.0, zoom=1.0):
        """camera position: x, y in world units, zoom = how big the z=0 plane looks (1 = reference)"""
        return np.array([float(x), float(y), s.D / zoom])

    @staticmethod
    def px2u(px):
        return px / 100.0

    def ppu(s, z, camz):
        """px per world unit at depth z seen from camera distance camz"""
        return 100 * s.D / (camz - z)

    def world(s, px, py, z, view):
        k = 1 / s.ppu(z, view[2])
        return np.array([view[0] + (px - s.W / 2) * k, view[1] + (s.H / 2 - py) * k, float(z)])

    def scale(s, z, view):
        """world units per px for something at depth z composed in `view`"""
        return 1 / s.ppu(z, view[2])

    def frame_view(s, px, py, z, view, zoom=1.0):
        """a view that puts the point seen at (px, py) from `view` at depth z in the frame centre, at `zoom`"""
        p = s.world(px, py, z, view)
        return np.array([p[0], p[1], z + s.D / zoom])

    def onscreen(s, z, view, at_view):
        """how much bigger something placed at depth z from `view` looks from `at_view`. To hit a target size at the
        SETTLED framing: size = target / s.onscreen(z, view, settled_view)"""
        return s.ppu(z, at_view[2]) / s.ppu(z, view[2])

    # ------------------------------------------------------------------ materials / primitives
    def _mat(s, name, color=None, img=None, opaque=False):
        m = bpy.data.materials.new(name); m.use_nodes = True
        nt = m.node_tree; N = nt.nodes; Lk = nt.links; N.clear()
        out = N.new("ShaderNodeOutputMaterial"); em = N.new("ShaderNodeEmission")
        tex = None
        if img is not None:
            tex = N.new("ShaderNodeTexImage"); tex.image = img; tex.extension = "CLIP"
        if color is not None:
            em.inputs["Color"].default_value = color
        else:
            Lk.new(tex.outputs["Color"], em.inputs["Color"])
        if opaque:
            Lk.new(em.outputs[0], out.inputs["Surface"]); return m, None
        m.surface_render_method = "BLENDED"
        tr = N.new("ShaderNodeBsdfTransparent"); mix = N.new("ShaderNodeMixShader")
        op = N.new("ShaderNodeValue"); op.name = "opacity"; op.outputs[0].default_value = 1.0
        if tex is not None:
            mul = N.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
            Lk.new(tex.outputs["Alpha"], mul.inputs[0]); Lk.new(op.outputs[0], mul.inputs[1]); fac = mul.outputs[0]
        else:
            fac = op.outputs[0]
        Lk.new(fac, mix.inputs[0]); Lk.new(tr.outputs[0], mix.inputs[1]); Lk.new(em.outputs[0], mix.inputs[2])
        Lk.new(mix.outputs[0], out.inputs["Surface"])
        return m, op

    def _plane(s, name, w, h, loc, mat, flip=False):
        me = bpy.data.meshes.new(name)
        me.from_pydata([(-.5, -.5, 0), (.5, -.5, 0), (.5, .5, 0), (-.5, .5, 0)], [], [(0, 1, 2, 3)])
        uv = me.uv_layers.new()
        for li, c in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
            uv.data[li].uv = c
        me.materials.append(mat)
        o = bpy.data.objects.new(name, me); s.sc.collection.objects.link(o)
        o.location = tuple(loc); o.scale = (-w if flip else w, h, 1)
        return o

    def _img(s, name):
        """an image by absolute path, or by name from style/ or references/assets/ (png)"""
        if os.path.isabs(name):
            p = name
        else:
            cands = [os.path.join(s.out, "assets", name), os.path.join(s.out, "assets", name + ".png"),
                     os.path.join(STYLE_DIR, name), os.path.join(STYLE_DIR, name + ".png"),
                     os.path.join(ROOT, "references", "assets", name), os.path.join(ROOT, "references", "assets", name + ".png")]
            p = next((c for c in cands if os.path.exists(c)), cands[1])
            if os.path.exists(p):
                p = project_files.keep_asset(s.out, p)
        return bpy.data.images.load(p, check_existing=True)

    def _shadow_img(s, img, sigma_px, alpha):
        """pre-blurred drop shadow of an image's alpha, padded; cached on disk"""
        iw, ih = img.size
        tag = "%s_%d_%d.png" % (os.path.splitext(os.path.basename(img.filepath))[0], round(sigma_px), round(alpha * 100))
        cp = os.path.join(s.cache, tag); pad = int(3 * sigma_px)
        if not os.path.exists(cp):
            px = np.array(img.pixels[:], dtype=np.float32).reshape(ih, iw, 4)
            a = _blur(np.pad(px[:, :, 3], pad), sigma_px) * alpha
            sh = np.zeros(a.shape + (4,), np.float32); sh[:, :, 3] = a
            im = bpy.data.images.new("sh_" + tag, a.shape[1], a.shape[0], alpha=True); im.pixels[:] = sh.ravel()
            im.filepath_raw = cp; im.file_format = "PNG"; im.save()
        return bpy.data.images.load(cp, check_existing=True), pad

    # ------------------------------------------------------------------ animation helpers
    def _anim(s, setter, fn):
        """key setter(value, frame) wherever fn changes (plus both ends); LINEAR between per-frame keys"""
        prev = None
        for t in range(s.L):
            v = fn(t)
            if t in (0, s.L - 1) or prev is None or abs(v - prev) > 1e-5 or abs(fn(t + 1) - v) > 1e-5 or abs(fn(t - 1) - v) > 1e-5:
                setter(v, t)
            prev = v

    def _key_op(s, op, fn):
        def st(v, t):
            op.outputs[0].default_value = v; op.outputs[0].keyframe_insert("default_value", frame=t)
        s._anim(st, fn)

    @staticmethod
    def tween(start, dur, ease):
        return lambda t: ease(min(max((t - start) / max(dur, 1e-6), 0), 1))

    def _vis(s, at, n, ease, out, outn):
        inn = (lambda t: 1.0) if at is None else s.tween(at, n, ease)
        o = (lambda t: 0.0) if out is None else s.tween(out, outn, p1_in)
        return lambda t: inn(t) * (1 - o(t)), inn

    # ------------------------------------------------------------------ elements (all FIXED in space)
    def bg(s, name=None, z=None, margin=1.05):
        """the style background (image or video), behind everything; finish() fixes it to the camera"""
        name = name or s.st.get("background")
        z = s.Z["bg"] if z is None else z
        k = (s.D - z) / s.D
        if name:
            img = s._img(name)
            if os.path.splitext(img.filepath)[1].lower() in (".mp4", ".mov", ".m4v", ".webm"):
                img.source = "MOVIE"
            img.colorspace_settings.name = "sRGB"
            m, _ = s._mat("BG", img=img, opaque=True)
            if img.source == "MOVIE":
                tn = [n for n in m.node_tree.nodes if n.type == "TEX_IMAGE"][0]
                tn.image_user.frame_duration = s.L; tn.image_user.frame_start = 0; tn.image_user.use_auto_refresh = True
        else:
            m, _ = s._mat("BG", color=s.col("ground"), opaque=True)
        s.bg_obj = s._plane("BG", s.W / 100 * k * margin, s.H / 100 * k * margin, (0, 0, z), m); s.bg_z = z
        return s.bg_obj

    def image(s, name, cx, cy, z, view, w_px=None, h_px=None, color=None, flip=False, at=None, n=45, ease=None, dy=0,
              out=None, outn=10, shadow="image", label="IMG", safe=False, enter=None):
        """a PNG (silhouette recoloured with `color`, or full colour if None) centred at (cx, cy) px, w x h px as seen
        from `view`, depth z. Give w_px or h_px (the other follows the image). at=None: there from frame 0.
        enter=frame: the style's character entrance (rise + fade). Elements never move after their entrance."""
        img = s._img(name); iw, ih = img.size
        if w_px is None and h_px is None:
            raise ValueError("give w_px or h_px")
        w_px = w_px or h_px * iw / ih; h_px = h_px or w_px * ih / iw
        if enter is not None:
            e = s.st["entrance"]; at, n, dy, ease = enter, e["frames"], e["rise_px"], bez(*e["ease"])
        k = s.scale(z, view); p = s.world(cx, cy, z, view)
        m, op = s._mat(f"{label}_{name}", color=s.col(color) if color else None, img=img)
        root = bpy.data.objects.new(f"{label}_{name}_rig", None); s.sc.collection.objects.link(root); root.location = tuple(p)
        o = s._plane(f"{label}_{name}", w_px * k, h_px * k, (0, 0, 0), m, flip); o.parent = root
        ops = [op]
        sh = s.st.get(shadow + "_shadow") if isinstance(shadow, str) else shadow
        if sh:
            ox, oy, blur, al = sh
            spx = w_px / iw                                       # screen px per image px
            simg, pad = s._shadow_img(img, blur / 2 / spx, al)
            sm, sop = s._mat(f"{label}_{name}_sh", color=s.col("shadow"), img=simg)
            so = s._plane(f"{label}_{name}_sh", simg.size[0] * spx * k, simg.size[1] * spx * k,
                          (ox * k * (-1 if flip else 1), -oy * k, -0.02), sm, flip); so.parent = root
            ops.append(sop)
        vis, inn = s._vis(at, n, ease or p3_out, out, outn)
        if at is not None:
            s.entrances.append({"el": f"{label}_{name}", "role": label.lower(), "start": at, "frames": n, "mode": "block"})
        for opx in ops:
            s._key_op(opx, vis)
        if dy and at is not None:
            def st(v, t):
                root.location = (p[0], p[1] - dy * k * (1 - v), p[2]); root.keyframe_insert("location", frame=t)
            s._anim(st, inn)
        if safe:
            s.safe_items.append((o, vis))
        return root

    def icon(s, name, cx, cy, size, z, view, color="accent", **kw):
        """same-kind assets get the same BOX size (size = the longer side), not normalised by visible content"""
        img = s._img(name); iw, ih = img.size; f = size / max(iw, ih)
        kw.setdefault("shadow", "icon")
        return s.image(name, cx, cy, z, view, w_px=iw * f, h_px=ih * f, color=color, label="ICON", safe=True, **kw)

    def disc(s, cx, cy, d_px, z, view, color="accent", at=None, n=30, out=None, label="DOT", dy=0):
        """a dot (bullet). dy = rise in px with the text-block ease: a bullet dot moves WITH its text (one object)"""
        k = s.scale(z, view); p = s.world(cx, cy, z, view)
        r = d_px / 2 * k; seg = 48
        me = bpy.data.meshes.new(label)
        me.from_pydata([(r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), 0) for i in range(seg)],
                       [], [list(range(seg))])
        o = bpy.data.objects.new(label, me); s.sc.collection.objects.link(o); o.location = tuple(p)
        m, op = s._mat(label, color=s.col(color)); o.data.materials.append(m)
        vis, inn = s._vis(at, n, expo_out, out, 10); s._key_op(op, vis)
        if dy and at is not None:
            def st(v, t):
                o.location = (p[0], p[1] - dy * k * (1 - v), p[2]); o.keyframe_insert("location", frame=t)
            s._anim(st, inn)
        return o

    # ------------------------------------------------------------------ text
    def _font(s, face):
        if face not in s.font:
            f = s.st["fonts"].get(face, face)
            p = f if os.path.isabs(f) else os.path.join(STYLE_DIR, "fonts", f)
            if os.path.exists(p):
                s.font[face] = bpy.data.fonts.load(p)
            else:
                anyf = sorted(x for x in os.listdir(os.path.join(STYLE_DIR, "fonts")) if x.lower().endswith((".ttf", ".otf"))) \
                    if os.path.isdir(os.path.join(STYLE_DIR, "fonts")) else []
                if anyf:
                    s.font[face] = bpy.data.fonts.load(os.path.join(STYLE_DIR, "fonts", anyf[0]))
                else:
                    s.font[face] = bpy.data.fonts.get("Bfont Regular") or bpy.data.fonts.load("<builtin>")
                s.warn.append(f"font '{face}' not in style/blender.json fonts: used {s.font[face].name} (PLACEHOLDER)")
        return s.font[face]

    def _fontobj(s, name, body, face, size_px, k, align="CENTER"):
        cu = bpy.data.curves.new(name, "FONT"); cu.body = body; cu.font = s._font(face)
        cu.size = size_px * s.TXT * k; cu.align_x = align; cu.align_y = "CENTER"
        o = bpy.data.objects.new(name, cu); s.sc.collection.objects.link(o)
        o["px"] = float(size_px); o["k"] = float(k)
        return o

    def text_w(s, line, size=100, face="label"):
        """on-screen width in px of one line (real font metrics, via a throwaway object)"""
        o = s._fontobj("_measure", line, face, size, 0.01, "LEFT"); bpy.context.view_layer.update()
        w = o.dimensions.x / 0.01; cu = o.data; bpy.data.objects.remove(o); bpy.data.curves.remove(cu); return w

    def fit(s, text, max_w, max_size, face="label"):
        """largest size <= max_size at which `text` is at most max_w px wide"""
        return min(max_size, max_size * max_w / s.text_w(text, max_size, face))

    def text(s, lines, x, cy, z, view, size=72, face="label", color="text", anchor="c", at=None, mode="block",
             out=None, outn=10, dy=None, lh=1.2, shadow="style", label="TXT", stagger=None):
        """text at (x, cy) px from `view`, depth z (scaled so it reads at `size` px from that view).
        anchor c/l/r = x is the centre / left / right edge.
        mode 'block' = the whole block fades up together (labels, bullets, titles); 'words' = words rise one by one
        (quotes). at = first frame (None = there from frame 0); out = fade-out start frame."""
        if isinstance(lines, str):
            lines = lines.split("\n")
        k = s.scale(z, view); al = {"c": "CENTER", "l": "LEFT", "r": "RIGHT"}[anchor]
        c = s.col(color); LH = size * lh
        shadow = s.st["text_shadow"] if shadow == "style" else shadow
        tb, tw = s.st["text_block"], s.st["text_words"]
        stagger = tw["stagger"] if stagger is None else stagger
        objs = []; wi = 0
        if at is not None:
            s.entrances.append({"el": label, "role": face, "start": at, "mode": mode,
                                "frames": tb["frames"] if mode == "block" else tw["frames"]})
        for li, line in enumerate(lines):
            p = s.world(x, cy + (li - (len(lines) - 1) / 2) * LH, z, view)
            units = [line] if mode == "block" else line.split(" ")
            spans = []; c0 = 0
            for u in units:
                spans.append((c0, c0 + len(u))); c0 += len(u) + 1
            for ui, (a0, a1) in enumerate(spans):
                start = None if at is None else (at if mode == "block" else at + stagger * wi)
                n = tb["frames"] if mode == "block" else tw["frames"]
                vis, inn = s._vis(start, n, expo_out, out, outn)
                if mode == "block":
                    rise = dy if dy is not None else (tb["rise_px"] if tb["rise_px"] is not None else max(30, size // 2))
                else:
                    rise = tw["rise_px"]
                for kind in (("sh",) if shadow else ()) + ("fg",):
                    nm = f"{label}_{li}_{ui}_{kind}"
                    o = s._fontobj(nm, line, face, size, k, al)
                    if kind == "fg":
                        m, op = s._mat(nm, color=c); alpha = 1.0; off = (0, 0, 0)
                    else:
                        m, op = s._mat(nm, color=(0, 0, 0, 1)); alpha = shadow[2]
                        off = (shadow[0] * k, -shadow[1] * k, -0.01)
                    o.data.materials.append(m); o.data.materials.append(s.HIDE)
                    for ci in range(len(line)):
                        o.data.body_format[ci].material_index = 0 if a0 <= ci < a1 else 1
                    base = p + np.array(off)
                    s._key_op(op, (lambda v, a: (lambda t: v(t) * a))(vis, alpha))
                    if start is not None:
                        def st(v, t, o=o, base=base, rise=rise):
                            o.location = (base[0], base[1] - rise * k * (1 - v), base[2]); o.keyframe_insert("location", frame=t)
                        s._anim(st, inn)
                    else:
                        o.location = tuple(base)
                    if kind == "fg":
                        objs.append(o); s.safe_items.append((o, vis))
                wi += 1
        return objs

    def bullets(s, items, x, y, z, view, size=70, gap=None, face="body", dot="accent", label="BUL", out=None, dy=36):
        """dot + text bullets, text left edge at x, first line centre y; each bullet = ONE object (dot and text same
        frame, same rise, same ease). items = [(text, at_frame)]. Keep each bullet one line."""
        gap = gap if gap is not None else size * 2.2
        yy = y
        for i, (t, a) in enumerate(items):
            lines = t.split("\n")
            s.disc(x - size * 0.62 + size * 0.13, yy, size * 0.26, z, view, color=dot, at=a, out=out, label=f"{label}{i}_dot", dy=dy)
            s.text(lines, x, yy + (len(lines) - 1) * size * 0.6, z, view, size=size, face=face, anchor="l", at=a,
                   mode="block", dy=dy, out=out, label=f"{label}{i}")
            yy += gap + (len(lines) - 1) * size * 1.2

    # ------------------------------------------------------------------ camera rig
    def start(s, view):
        """the camera's first (composed) framing. Every move() after this adds one child empty."""
        s.v = np.array(view, float); s.v0 = s.v.copy()
        s.rig = bpy.data.objects.new("CAM_00_base", None); s.sc.collection.objects.link(s.rig)
        s.rig.location = tuple(s.v); s.last = s.rig; s.nmove = 0
        cd = bpy.data.cameras.new("CAM"); cd.lens = 24; cd.sensor_width = 36; cd.sensor_fit = "HORIZONTAL"; cd.clip_end = 1000
        s.cam = bpy.data.objects.new("CAM", cd); s.sc.collection.objects.link(s.cam); s.sc.camera = s.cam

    def land(s, zoom0=None, n=None):
        """optional opening move (keeps frame 0 alive): from zoom0 x closer to the composed view over n = max(L,
        land_min_frames) with the LANDING curve. Whether a style opens like this, and how much, is learned. Compose
        every element at the landed view."""
        zoom0 = zoom0 or s.st["land_zoom"]; n = n or max(s.L, s.st["land_min_frames"])
        a = s.v0.copy(); a[2] = s.v0[2] / zoom0
        s._bake(s.rig, 0, n, a, s.v0.copy(), s.CURVE["LANDING"])
        s.moves.append(("land", 0, 0, n))

    def move(s, name, peak, to_view, n=105, curve="S"):
        """an event move to `to_view` whose FASTEST frame is `peak` (put it on, or 0-3 f after, a real on-screen event).
        Chained from wherever the previous move left the camera. Moves may overlap."""
        assert 60 <= n <= 400, "moves are 60-400 f"
        cv = s.CURVE[curve] if isinstance(curve, str) else curve
        s.nmove += 1
        e = bpy.data.objects.new("CAM_%02d_%s" % (s.nmove, name), None); s.sc.collection.objects.link(e)
        e.parent = s.last; s.last = e
        delta = np.array(to_view, float) - s.v
        f0 = peak - round(peak_frac(cv) * n); f1 = f0 + n
        if f0 < 0:
            s.warn.append(f"move {name} starts at {f0} < 0")
        s._bake(e, f0, f1, np.zeros(3), delta, cv)
        s.v = np.array(to_view, float); s.moves.append((name, peak, f0, f1))
        return e

    def slide(s, obj, peak, dx_px, dy_px, z, view, n=72, curve="SLIDE"):
        """the rare content move (an element sliding aside): own parent empty, so its entrance keys stay; fastest on `peak`"""
        k = s.scale(z, view)
        cv = s.CURVE[curve] if isinstance(curve, str) else curve
        pe = bpy.data.objects.new(f"SLIDE_{obj.name}", None); s.sc.collection.objects.link(pe)
        pe.parent = obj.parent; obj.parent = pe
        f0 = peak - round(peak_frac(cv) * n)
        s._bake(pe, f0, f0 + n, np.zeros(3), np.array([dx_px * k, -dy_px * k, 0]), cv)
        s.moves.append((f"slide_{obj.name}", peak, f0, f0 + n))
        return pe

    def _bake(s, e, f0, f1, a, b, curve):
        """per-frame LINEAR keys of the bezier: Blender would flatten handles this steep"""
        ease = bez(*curve); a = np.array(a, float); b = np.array(b, float)
        for f in range(int(math.floor(f0)), int(math.ceil(f1)) + 1):
            u = min(max((f - f0) / max(f1 - f0, 1e-6), 0.0), 1.0)
            e.location = tuple(a + (b - a) * ease(u)); e.keyframe_insert("location", frame=f)
        for fc in _fcurves(e):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"

    def measure_motion(s):
        """per-frame camera motion (each rig empty + the camera) with central-difference speed, the frames where
        nothing at all changes (every keyed value of every object, material and node tree is evaluated), and the
        camera's world position per frame (the fingerprint used to keep an approved camera untouched)"""
        rig = [o for o in bpy.data.objects if o.name.startswith(("CAM_", "SLIDE_"))] + [s.cam]
        P = {o.name: [] for o in rig}; world = []
        for t in range(s.L):
            s.sc.frame_set(t)
            for o in rig:
                P[o.name].append(np.array(o.location if o is not s.cam else o.matrix_world.translation, float))
            world.append([round(float(v), 6) for v in s.cam.matrix_world.translation])
        s.sc.frame_set(0)
        def peak(ps):
            sp = [float(np.linalg.norm(ps[min(i + 1, len(ps) - 1)] - ps[max(i - 1, 0)])) for i in range(len(ps))]
            return (int(np.argmax(sp)) if sp and max(sp) > 1e-7 else None), sp
        peaks = {nm: peak(ps)[0] for nm, ps in P.items()}
        fcs = []
        for act in bpy.data.actions:
            fcs += list(getattr(act, "fcurves", []) or [])
            for l in getattr(act, "layers", []):
                for st in l.strips:
                    for cb in st.channelbags:
                        fcs += list(cb.fcurves)
        change = []
        for t in range(s.L - 1):
            mx = max([abs(fc.evaluate(t + 1) - fc.evaluate(t)) for fc in fcs] or [0.0])
            change.append(float(mx))
        return peaks, change, world

    # ------------------------------------------------------------------ checks + output
    def check_safe(s, step=2):
        """every visible text/icon inside title safe on every `step` frames. Returns [(name, frame, x0, x1, y0, y1)]"""
        from bpy_extras.object_utils import world_to_camera_view
        bad = []; SAFE = s.st["safe"]; TX = s.st["title_safe_x"]
        for t in range(0, s.L, step):
            s.sc.frame_set(t)
            dg = bpy.context.evaluated_depsgraph_get()
            for o, vis in s.safe_items:
                if vis(t) < 0.05:
                    continue
                oe = o.evaluated_get(dg)
                try:
                    me = oe.to_mesh()
                except Exception:
                    continue
                mw = oe.matrix_world; xs, ys = [], []
                for v in me.vertices:
                    c = world_to_camera_view(s.sc, s.cam, mw @ v.co); xs.append(c.x); ys.append(c.y)
                oe.to_mesh_clear()
                if not xs:
                    continue
                mx = TX if o.name.startswith("TITLE") else SAFE
                if min(xs) < mx or max(xs) > 1 - mx or min(ys) < SAFE or max(ys) > 1 - SAFE:
                    bad.append((o.name, t, round(min(xs), 3), round(max(xs), 3), round(min(ys), 3), round(max(ys), 3)))
        s.sc.frame_set(0)
        return bad

    def soften_text_shadows(s):
        """turn every black text shadow into a REAL blurred drop shadow: the glyphs are rasterised, Gaussian-blurred and
        shown on an image plane (child of the shadow object, same opacity animation). Blur = shadow_blur x font size
        (4.5 % from shadow_big px up); big text also gets an offset that grows with its size, so huge numbers get a
        soft drop shadow, not a halo. Stacked hard copies look like a stepped outline: never use them."""
        if getattr(s, "_soft_done", False):
            return
        s._soft_done = True
        blur, big = s.st["shadow_blur"], s.st["shadow_big"]
        dg = bpy.context.evaluated_depsgraph_get()
        for o in [o for o in bpy.data.objects if o.type == "FONT"]:
            m = o.data.materials[0] if o.data.materials else None
            if m is None or not m.use_nodes:
                continue
            em = [x for x in m.node_tree.nodes if x.type == "EMISSION"]
            mix = [x for x in m.node_tree.nodes if x.type == "MIX_SHADER"]
            if not em or not mix or any(c > 0.01 for c in em[0].inputs["Color"].default_value[:3]) or em[0].inputs["Color"].is_linked:
                continue
            if not mix[0].inputs[0].is_linked:
                continue
            F = o.data.size / s.TXT
            px = o.get("px"); k = o.get("k")
            sig_w = F * (0.045 if (px or 0) >= big else blur)
            ex = ey = 0.0
            if px and k and px >= big:
                ex = max(0.0, 0.03 * px - 6) * k; ey = max(0.0, 0.04 * px - 8) * k
            ev = o.evaluated_get(dg); me = ev.to_mesh(); me.calc_loop_triangles()
            V = np.array([v.co[:2] for v in me.vertices], np.float64)
            T = np.array([t.vertices[:] for t in me.loop_triangles if t.material_index == 0], np.int64).reshape(-1, 3)
            ev.to_mesh_clear()
            if len(T) == 0:
                o.hide_render = True; continue
            R = 160.0 / F
            sr = sig_w * R; pad = int(3 * sr) + 2
            lo = V[T].reshape(-1, 2).min(0); hi = V[T].reshape(-1, 2).max(0)
            W = int(math.ceil((hi[0] - lo[0]) * R)) + 2 * pad; H = int(math.ceil((hi[1] - lo[1]) * R)) + 2 * pad
            P = (V - lo) * R + pad
            A = np.zeros((H, W), np.float32)
            for tri in T:
                (x0, y0), (x1, y1), (x2, y2) = P[tri]
                d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
                if abs(d) < 1e-9:
                    continue
                xa, xb = int(max(0, math.floor(min(x0, x1, x2)))), int(min(W - 1, math.ceil(max(x0, x1, x2))))
                ya, yb = int(max(0, math.floor(min(y0, y1, y2)))), int(min(H - 1, math.ceil(max(y0, y1, y2))))
                gx, gy = np.meshgrid(np.arange(xa, xb + 1) + 0.5, np.arange(ya, yb + 1) + 0.5)
                l1 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / d
                l2 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / d
                A[ya:yb + 1, xa:xb + 1][(l1 >= 0) & (l2 >= 0) & (l1 + l2 <= 1)] = 1.0
            A = np.clip(_blur(A, sr), 0, 1)
            img = bpy.data.images.new(o.name + "_shadow", W, H, alpha=True)
            px4 = np.zeros((H, W, 4), np.float32); px4[:, :, 3] = A
            img.pixels[:] = px4.ravel(); img.pack()
            mc = m.copy(); mc.name = m.name + "_soft"
            nt = mc.node_tree; fin = [x for x in nt.nodes if x.type == "MIX_SHADER"][0].inputs[0]
            src = fin.links[0].from_socket
            tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img; tex.extension = "CLIP"
            mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
            nt.links.new(src, mul.inputs[0]); nt.links.new(tex.outputs["Alpha"], mul.inputs[1]); nt.links.new(mul.outputs[0], fin)
            ad = m.node_tree.animation_data
            if ad and ad.action:
                nad = nt.animation_data_create(); nad.action = ad.action
                try:
                    nad.action_slot = ad.action_slot
                except Exception:
                    pass
            w_w, h_w = W / R, H / R
            cx = lo[0] - pad / R + w_w / 2; cy = lo[1] - pad / R + h_w / 2
            me2 = bpy.data.meshes.new(o.name + "_soft0")
            me2.from_pydata([(-w_w / 2, -h_w / 2, 0), (w_w / 2, -h_w / 2, 0), (w_w / 2, h_w / 2, 0), (-w_w / 2, h_w / 2, 0)], [], [(0, 1, 2, 3)])
            uv = me2.uv_layers.new()
            for li, c in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
                uv.data[li].uv = c
            me2.materials.append(mc)
            pl = bpy.data.objects.new(o.name + "_soft0", me2)
            for colx in o.users_collection:
                colx.objects.link(pl)
            pl.parent = o; pl.matrix_parent_inverse.identity()
            pl.location = (cx + ex, cy - ey, -0.001)
            o.hide_render = True

    def finish(s, render=True, version="b1"):
        """save <key>.blend (absolute paths), check title safe, render the preview, encode it with Rec.709 tags,
        write <key>_strip.jpg and report.json. Final full-res renders come from the saved .blend (render_parallel.py)."""
        if s.st.get("soft_text_shadow", True):
            s.soften_text_shadows()
        s.cam.parent = s.last
        if s.bg_obj is not None:                       # the background never moves: fix it to the camera
            s.bg_obj.parent = s.cam; s.bg_obj.matrix_parent_inverse.identity()
            s.bg_obj.location = (0, 0, -(s.D - s.bg_z)); s.bg_obj.rotation_euler = (0, 0, 0)
        for o in bpy.data.objects:
            if o.animation_data and o.animation_data.action and not o.name.startswith("CAM_"):
                for fc in _fcurves(o):
                    for kp in fc.keyframe_points:
                        if kp.interpolation == "BEZIER":
                            kp.interpolation = "LINEAR"
        save_blend(os.path.join(s.out, f"{s.key}.blend"))
        bad = s.check_safe()
        peaks, change, world = s.measure_motion()
        ev = [m for m in s.moves if m[0] != "land"]
        rep = {"key": s.key, "L": s.L, "at": s.at, "moves": s.moves, "n_event_moves": len(ev), "warnings": s.warn,
               "measured_peaks": peaks, "still_frames": [i + 1 for i, c in enumerate(change) if c < 1e-6],
               "entrances": s.entrances, "camera_world": world,
               "safe_violations": bad[:40], "n_safe_violations": len(bad)}
        if render:
            gpu_only(s.sc)
            fr = s.frames
            for f in os.listdir(fr):
                if f.endswith(".png"):
                    os.remove(os.path.join(fr, f))
            bpy.ops.render.render(animation=True)
            ps = s.st["preview_scale"]
            mp4 = preview_file(s.out, s.prev, f"{s.key}_{version}_{round(s.H * ps)}p")
            fps = s.st["fps"]
            subprocess.run([FFMPEG, "-v", "error", "-y", "-framerate", str(fps), "-start_number", "0", "-i",
                            os.path.join(fr, "f_%04d.png"), "-frames:v", str(s.L), "-vf", ENC_H264] + h264_encoder()
                           + [mp4], check=True)
            try:
                import timeline_audio
                rep["audio"] = timeline_audio.apply(mp4, s.out, want=s.audio, at=s.at, log=lambda m: None)
            except Exception as e:                      # the preview itself is fine; say why it is silent
                rep["audio"] = f"audio: none ({e})"
            sel = "+".join("eq(n\\,%d)" % f for f in np.linspace(0, s.L - 1, 6).astype(int))
            subprocess.run([FFMPEG, "-v", "error", "-y", "-i", mp4, "-vf", f"select='{sel}',scale=640:-1,tile=3x2",
                            "-frames:v", "1", os.path.join(os.path.dirname(fr), f"{s.key}_strip.jpg")], check=True)
            rep["mp4"] = mp4
        json.dump(rep, open(os.path.join(s.out, "report.json"), "w"), indent=1, default=str)
        print("MG3D_REPORT", json.dumps(rep, default=str))
        return rep


def h264_encoder():
    """GPU (VideoToolbox) H.264 when this ffmpeg has it; the CPU encoder only where there is no GPU encoder."""
    enc = subprocess.run([FFMPEG, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    if "h264_videotoolbox" in enc:
        return ["-c:v", "h264_videotoolbox", "-b:v", "16M", "-tag:v", "avc1"]
    return ["-c:v", "libx264", "-crf", "18"]


# NEVER encode without the Rec.709 tags: untagged files play with a colour shift (green tint) in many players
ENC_H264 = ("scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,"
            "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv")
