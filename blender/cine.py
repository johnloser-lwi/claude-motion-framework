"""cine: helpers for CINEMATIC Blender shots (Cycles, lit, depth of field): the build side of the cinema-shot skill
(.claude/skills/cinema-shot). Style-agnostic: colours are palette tokens or hex, fonts are style roles or paths.

    import sys; sys.path.insert(0, "<framework>/blender"); import cine
    sh = cine.Shot("desk_reveal", L=150, out_dir=os.path.dirname(os.path.abspath(__file__)))   # the shot's own folder
    sh.world("ground", 0.15)
    paper = sh.mat("paper", "#f4f1ea", rough=0.8, noise_bump=0.05)
    sh.box("page", (2, 2.8, 0.004), (0, 0, 0.002), paper)
    sh.area_light("key", (-3, -2, 4), (0.6, 0, -0.9), 3, 600)
    sh.camera((0, -6, 3), (0, 0, 0.3), lens=50, fstop=2.8)
    sh.push("in", peak=40, delta=(0, 1.2, -0.4))          # fastest on frame 40 (an event in plan.json)
    sh.orbit("turn", peak=100, degrees=20)
    sh.finish(still_frame=60)                              # .blend + report.json + a preview still

Camera rig: one empty per move, chained under the camera (CAM_01_in > CAM_02_turn > CAM), like a stack of
transform nodes; the camera looks at CAM_TARGET (also its focus). Every move is a CSS-bezier baked per frame whose
fastest frame is the `peak` you give. Elements: pop(), exit(), show_from(), draw_on(), bake().
Previews render at style preview_scale with 16 samples + GPU denoise; finals: blender/render_parallel.py --procs 1-2.
"""
import bpy, math, os, random, json, subprocess
from mathutils import Vector
import numpy as np
import mg3d
from mg3d import bez, peak_frac, hex_lin, gpu_only, ENC_H264, FFMPEG



class Shot:
    def __init__(s, key, L, out_dir, style=None, samples=16, view="AgX"):
        """view "AgX" (default) rolls highlights off like film; "Standard" keeps palette hexes exact (cut with flat MGs)"""
        s.prev, s.frames, _ = mg3d.places(out_dir)          # in a video folder: its Renders folder (docs/FILES.md)
        s.stills = s.prev if mg3d.project_files.scene_video(out_dir) else os.path.join(out_dir, "stills")
        s.st = style if isinstance(style, dict) else mg3d.load_style(style)
        s.key, s.L, s.out = key, L, out_dir
        os.makedirs(out_dir, exist_ok=True); os.makedirs(s.stills, exist_ok=True); os.makedirs(s.frames, exist_ok=True)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sc = s.sc = bpy.context.scene
        sc.render.engine = "CYCLES"
        ps = s.st["preview_scale"]
        sc.render.resolution_x, sc.render.resolution_y = round(s.st["W"] * ps), round(s.st["H"] * ps)
        sc.render.resolution_percentage = 100
        fps = float(s.st["fps"])
        sc.render.fps, sc.render.fps_base = (round(fps), 1.0) if abs(fps - round(fps)) < 1e-3 else (round(fps), round(fps) / fps)
        sc.frame_start, sc.frame_end = 0, L - 1
        c = sc.cycles
        c.samples = samples; c.use_adaptive_sampling = True; c.use_denoising = True
        c.max_bounces = 8; c.sample_clamp_indirect = 5.0
        sc.render.use_persistent_data = True
        sc.render.image_settings.file_format = "PNG"
        sc.render.filepath = os.path.join(s.frames, "f_")
        sc.view_settings.view_transform = view; sc.view_settings.look = "None"
        s.gpus = gpu_only(sc)
        if not s.gpus:
            print("CINE_WARN no GPU found: Cycles would run on the CPU. Tell the user before any long render.")
        s.moves = []; s.cam = None; s.last = None; s.nmove = 0; s.warn = []

    # ------------------------------------------------------------------ basics
    def col(s, c, a=1.0):
        if isinstance(c, (tuple, list)):
            return tuple(c) if len(c) == 4 else tuple(c) + (a,)
        return hex_lin(s.st["palette"].get(c, c), a)

    def link(s, ob):
        s.sc.collection.objects.link(ob); return ob

    def font(s, role_or_path):
        f = s.st["fonts"].get(role_or_path, role_or_path)
        p = f if os.path.isabs(f) else os.path.join(mg3d.STYLE_DIR, "fonts", f)
        if not os.path.exists(p):
            s.warn.append(f"font '{role_or_path}' not found: Blender's built-in font used (PLACEHOLDER)")
            return bpy.data.fonts.get("Bfont Regular") or bpy.data.fonts.load("<builtin>")
        return bpy.data.fonts.load(p, check_existing=True)

    def world(s, color="ground", strength=0.15):
        w = bpy.data.worlds.new("W"); w.use_nodes = True
        bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = s.col(color); bg.inputs[1].default_value = strength
        s.sc.world = w; return w

    # ------------------------------------------------------------------ materials
    def mat(s, name, color, rough=0.5, metal=0.0, emit=None, emit_str=1.0, alpha=1.0, noise_bump=0.0, noise_scale=40.0, coat=0.0):
        """Principled material; noise_bump > 0 adds surface breakup (bump + roughness variation): flat = fake"""
        m = bpy.data.materials.new(name); m.use_nodes = True
        nt = m.node_tree; b = nt.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = s.col(color)
        b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
        if coat: b.inputs["Coat Weight"].default_value = coat
        if emit:
            b.inputs["Emission Color"].default_value = s.col(emit); b.inputs["Emission Strength"].default_value = emit_str
        if alpha < 1: b.inputs["Alpha"].default_value = alpha
        if noise_bump:
            n = nt.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = noise_scale; n.inputs["Detail"].default_value = 8
            bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = noise_bump
            nt.links.new(n.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = max(0, rough - 0.12); mr.inputs["To Max"].default_value = min(1, rough + 0.12)
            nt.links.new(n.outputs["Fac"], mr.inputs["Value"]); nt.links.new(mr.outputs["Result"], b.inputs["Roughness"])
        return m

    def emit_mat(s, name, color, strength=1.0):
        m = bpy.data.materials.new(name); m.use_nodes = True
        nt = m.node_tree; nt.nodes.clear()
        e = nt.nodes.new("ShaderNodeEmission"); e.inputs[0].default_value = s.col(color); e.inputs[1].default_value = strength
        o = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(e.outputs[0], o.inputs[0]); return m

    def glass_mat(s, name, color="#ffffff", rough=0.05, ior=1.45):
        """glass that lets SHADOW rays through (otherwise whatever sits behind glass renders dark)"""
        m = bpy.data.materials.new(name); m.use_nodes = True
        nt = m.node_tree; nt.nodes.clear()
        g = nt.nodes.new("ShaderNodeBsdfGlass"); g.inputs["Color"].default_value = s.col(color)
        g.inputs["Roughness"].default_value = rough; g.inputs["IOR"].default_value = ior
        t = nt.nodes.new("ShaderNodeBsdfTransparent"); lp = nt.nodes.new("ShaderNodeLightPath")
        mx = nt.nodes.new("ShaderNodeMixShader"); o = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(lp.outputs["Is Shadow Ray"], mx.inputs[0]); nt.links.new(g.outputs[0], mx.inputs[1])
        nt.links.new(t.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], o.inputs[0]); return m

    def haze(s, size=30, density=0.01, color="#ffffff"):
        """thin volume box around the set so light beams read as cones. Start low: too much greys the frame and is slow"""
        m = bpy.data.materials.new("HAZE"); m.use_nodes = True
        nt = m.node_tree; nt.nodes.clear()
        v = nt.nodes.new("ShaderNodeVolumePrincipled"); v.inputs["Density"].default_value = density
        v.inputs["Color"].default_value = s.col(color)
        o = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(v.outputs[0], o.inputs["Volume"])
        return s.box("HAZE", (size, size, size), (0, 0, size / 2 - 1), m)

    # ------------------------------------------------------------------ objects
    def text(s, name, body, font, size, loc, m, rot=(0, 0, 0), align="LEFT", alignY="TOP_BASELINE", extrude=0.0,
             width=None, space_line=1.0, space_char=1.0, safe=True):
        cu = bpy.data.curves.new(name, "FONT"); cu.body = body; cu.font = s.font(font); cu.size = size
        cu.align_x = align; cu.align_y = alignY; cu.extrude = extrude; cu.space_line = space_line; cu.space_character = space_char
        if width: cu.text_boxes[0].width = width
        ob = bpy.data.objects.new(name, cu); ob.location = loc; ob.rotation_euler = rot; cu.materials.append(m)
        if safe: ob["safe"] = True                        # the checker keeps it inside title safe on every frame
        return s.link(ob)

    def box(s, name, size, loc, m, bevel=0.0, segs=3, rot=(0, 0, 0)):
        import bmesh
        me = bpy.data.meshes.new(name); bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0); bm.to_mesh(me); bm.free()
        for v in me.vertices:
            v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
        ob = s.link(bpy.data.objects.new(name, me)); ob.location = loc; ob.rotation_euler = rot
        if bevel:
            md = ob.modifiers.new("bev", "BEVEL"); md.width = bevel; md.segments = segs; md.limit_method = "ANGLE"
        me.materials.append(m); return ob

    def smooth(s, ob):
        for p in ob.data.polygons: p.use_smooth = True
        return ob

    def curve(s, name, pts, m, bevel=0.003, closed=False, res=4, kind="POLY"):
        cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"
        cu.bevel_depth = bevel; cu.bevel_resolution = res; cu.use_fill_caps = True
        sp = cu.splines.new(kind); sp.points.add(len(pts) - 1)
        for p, c in zip(sp.points, pts): p.co = (*c, 1)
        sp.use_cyclic_u = closed
        if kind == "NURBS": sp.order_u = 4; sp.use_endpoint_u = True
        ob = bpy.data.objects.new(name, cu); cu.materials.append(m); return s.link(ob)

    def hand_circle(s, name, center, r, m, seed=0, turns=1.12, bevel=0.0016, z=0.0, squash=0.85, tilt=0.3):
        """hand-drawn loop: slightly wobbly ellipse that overshoots its start like a pen circle (draw it with draw_on)"""
        rnd = random.Random(seed); n = 48; pts = []
        a0 = rnd.uniform(1.6, 2.4); wob = [rnd.uniform(-0.06, 0.06) for _ in range(4)]
        for i in range(max(2, int(n * turns))):
            t = i / n; a = a0 + t * 2 * math.pi
            rr = r * (1 + wob[0] * math.sin(a * 2 + wob[1] * 10) + wob[2] * math.sin(a * 3) + 0.05 * t)
            x = rr * math.cos(a); y = rr * math.sin(a) * squash
            pts.append((center[0] + x * math.cos(tilt) - y * math.sin(tilt), center[1] + x * math.sin(tilt) + y * math.cos(tilt), z))
        return s.curve(name, pts, m, bevel=bevel, kind="NURBS")

    def backdrop(s, m, size=40, wall_y=6.0, floor_z=0.0, radius=None):
        """seamless curved cyc: a floor at floor_z that bends up into a wall starting at y = wall_y (behind the subject),
        so the subject sits in a lit space, not on black. Keep floor_z under any desk / ground plane you build"""
        import bmesh
        R = radius or size * 0.25; me = bpy.data.meshes.new("cyc"); bm = bmesh.new(); rows = []
        prof = [(-size / 2, 0)] + [(wall_y + R * math.sin(i / 40 * math.pi / 2), R * (1 - math.cos(i / 40 * math.pi / 2))) for i in range(41)] + [(wall_y + R, R + size * 0.35)]
        for (y, z) in prof: rows.append([bm.verts.new((x, y, z + floor_z)) for x in (-size, size)])
        for r0, r1 in zip(rows, rows[1:]): bm.faces.new((r0[0], r0[1], r1[1], r1[0]))
        bm.to_mesh(me); bm.free(); me.materials.append(m)
        return s.smooth(s.link(bpy.data.objects.new("BG_Cyc", me)))

    def area_light(s, name, loc, rot, size, power, color="#ffffff", shape="RECTANGLE", size_y=None, spread=None):
        l = bpy.data.lights.new(name, "AREA"); l.energy = power; l.size = size; l.shape = shape
        if size_y: l.size_y = size_y
        l.color = s.col(color)[:3]
        if spread: l.spread = spread
        ob = bpy.data.objects.new(name, l); ob.location = loc; ob.rotation_euler = rot; return s.link(ob)

    # ------------------------------------------------------------------ camera rig
    def camera(s, loc, target, lens=50, fstop=None):
        """camera at loc looking at CAM_TARGET (also the focus distance when fstop is given: shallow focus sells scale)"""
        cd = bpy.data.cameras.new("CAM"); cd.lens = lens; cd.clip_end = 1000
        s.cam = s.link(bpy.data.objects.new("CAM", cd)); s.sc.camera = s.cam
        s.target = s.link(bpy.data.objects.new("CAM_TARGET", None)); s.target.location = target
        c = s.cam.constraints.new("TRACK_TO"); c.target = s.target; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
        if fstop:
            cd.dof.use_dof = True; cd.dof.aperture_fstop = fstop; cd.dof.focus_object = s.target
        s.t0 = Vector(target); s.tmoves = []
        s.base = s.link(bpy.data.objects.new("CAM_00_base", None)); s.base.location = loc
        s.last = s.base; s.cam.parent = s.base; s.cam.location = (0, 0, 0)
        s.moves.append(("base", None, 0, 0))
        return s.cam

    def _chain(s, name):
        s.nmove += 1
        e = s.link(bpy.data.objects.new("CAM_%02d_%s" % (s.nmove, name), None))
        e.parent = s.last; s.last = e; s.cam.parent = e; s.cam.location = (0, 0, 0)
        return e

    def _window(s, peak, n, curve):
        cv = s.st["curves"].get(curve, curve) if isinstance(curve, str) else curve
        f0 = peak - round(peak_frac(cv) * n)
        if f0 < 0: s.warn.append(f"move '{curve}' around f{peak} starts at f{f0}: already under way on frame 0 (fine for a shot)")
        return cv, f0, f0 + n

    def push(s, name, peak, delta, n=120, curve="S", move_target=False):
        """camera travels by delta (world units); fastest on `peak`. Default keeps the aim on CAM_TARGET (a push-in); move_target=True moves the aim with it (a
        truck or crane: the whole view slides)"""
        e = s._chain(name); cv, f0, f1 = s._window(peak, n, curve); ease = bez(*cv); d = Vector(delta)
        u = lambda f: ease(min(max((f - f0) / n, 0.0), 1.0))
        for f in range(max(0, f0), f1 + 1):
            e.location = d * u(f); e.keyframe_insert("location", frame=f)
        s._linear(e)
        if move_target:
            s.tmoves.append((d, u)); s._bake_target()
        s.moves.append((name, peak, f0, f1)); return e

    def orbit(s, name, peak, degrees, n=150, curve="S", axis="Z"):
        """camera swings `degrees` around CAM_TARGET (10-40 is plenty); fastest on `peak`. Put orbits after the pushes
        that move the target, so the pivot sits on the target"""
        cv, f0, f1 = s._window(peak, n, curve); ease = bez(*cv)
        rel = s.t0 - Vector(s.base.location)
        piv = s._chain(name); piv.location = rel
        off = s.link(bpy.data.objects.new("CAM_%02d_%s_off" % (s.nmove, name), None))
        off.parent = piv; off.location = -rel; s.last = off; s.cam.parent = off; s.cam.location = (0, 0, 0)
        idx = "XYZ".index(axis)
        for f in range(max(0, f0), f1 + 1):
            r = [0.0, 0.0, 0.0]; r[idx] = math.radians(degrees) * ease(min(max((f - f0) / n, 0.0), 1.0))
            piv.rotation_euler = r; piv.keyframe_insert("rotation_euler", frame=f)
        s._linear(piv); s.moves.append((name, peak, f0, f1)); return piv

    def _bake_target(s):
        for f in range(0, s.L):
            s.target.location = s.t0 + sum((d * u(f) for d, u in s.tmoves), Vector())
            s.target.keyframe_insert("location", frame=f)
        s._linear(s.target)

    def _linear(s, ob):
        if ob.animation_data and ob.animation_data.action:
            for fc in mg3d._fcurves(ob):
                for kp in fc.keyframe_points: kp.interpolation = "LINEAR"

    # ------------------------------------------------------------------ element animation
    def bake(s, idb, attr, f0, f1, fn):
        """key idb.attr (or idb['prop'] with attr='["prop"]') on every frame f0..f1 with fn(frame): scrubbable"""
        for f in range(int(f0), int(f1) + 1):
            v = fn(f)
            if attr.startswith('["'): idb[attr[2:-2]] = v
            else: setattr(idb, attr, v)
            idb.keyframe_insert(attr, frame=f)

    def pop(s, ob, at, n=15, overshoot=1.08):
        """pop in with a slight overshoot (back-out ease, peaks near `overshoot`, settles at 1 after n frames)"""
        base = Vector(ob.scale); c1 = 1.70158 * (overshoot - 1) / 0.1; c3 = c1 + 1
        def k(f):
            u = min(max((f - at) / n, 0.0), 1.0)
            return 0.0 if u <= 0 else 1 + c3 * (u - 1) ** 3 + c1 * (u - 1) ** 2
        s.bake(ob, "scale", max(0, at - 1), at + n, lambda f: base * max(k(f), 1e-4))

    def exit(s, ob, at, n=8):
        base = Vector(ob.scale)
        s.bake(ob, "scale", at, at + n, lambda f: base * max(1e-4, 1 - ((f - at) / n) ** 2))

    def show_from(s, ob, f, hide_after=None):
        for o in [ob] + list(ob.children_recursive):
            o.hide_render = True; o.keyframe_insert("hide_render", frame=max(0, f - 1))
            o.hide_render = False; o.keyframe_insert("hide_render", frame=f)
            if hide_after is not None:
                o.hide_render = True; o.keyframe_insert("hide_render", frame=hide_after)

    def draw_on(s, curve_ob, at, n=30, curve=(0.25, 0.1, 0.25, 1.0)):
        """a line / circle drawing itself on (bevel end 0 -> 1)"""
        e = bez(*curve); cu = curve_ob.data
        s.bake(cu, "bevel_factor_end", max(0, at - 1), at + n, lambda f: e(min(max((f - at) / n, 0), 1)))

    # ------------------------------------------------------------------ output
    def finish(s, still_frame=None, render_preview=False, version="c1"):
        """save <key>.blend (absolute paths), write report.json (camera peaks, still frames, title safe of text and
        anything with ob['safe']), render a preview still at still_frame and, if asked, the preview animation"""
        mg3d.save_blend(os.path.join(s.out, f"{s.key}.blend"))
        rep = measure(s.sc, s.st)
        rep.update(key=s.key, warnings=s.warn + rep.get("warnings", []), moves=s.moves[1:])
        if still_frame is not None:
            s.sc.frame_set(still_frame); s.sc.render.filepath = mg3d.preview_file(s.out, s.stills, f"{s.key}_{version}_f{still_frame}", ".png")[:-4]
            bpy.ops.render.render(write_still=True); rep["still"] = s.sc.render.filepath + ".png"
        if render_preview:
            fr = s.frames
            for f in os.listdir(fr):
                if f.endswith(".png"): os.remove(os.path.join(fr, f))
            s.sc.render.filepath = os.path.join(fr, "f_"); bpy.ops.render.render(animation=True)
            os.makedirs(s.prev, exist_ok=True)
            mp4 = mg3d.preview_file(s.out, s.prev, f"{s.key}_{version}_{s.sc.render.resolution_y}p")
            subprocess.run([FFMPEG, "-v", "error", "-y", "-framerate", str(s.st["fps"]), "-start_number", "0", "-i",
                            os.path.join(fr, "f_%04d.png"), "-frames:v", str(s.L), "-vf", ENC_H264, "-c:v", "libx264", "-crf", "18", mp4], check=True)
            rep["mp4"] = mp4
        json.dump(rep, open(os.path.join(s.out, "report.json"), "w"), indent=1, default=str)
        print("CINE_REPORT", json.dumps({k: v for k, v in rep.items() if k != "camera_world"}, default=str))
        return rep


def measure(sc, st=None):
    """report for ANY Blender scene (used by Shot.finish and blender/measure_blend.py): measured fastest frame of every
    animated object in the camera's parent chain (and the camera), still frames (every keyed value evaluated + the
    camera matrix), title safe of FONT objects and anything with ob['safe'], camera world path (approval fingerprint)"""
    from bpy_extras.object_utils import world_to_camera_view
    st = st or mg3d.load_style()
    cam = sc.camera; L = sc.frame_end - sc.frame_start + 1; F0 = sc.frame_start
    chain = []; o = cam
    while o is not None:
        chain.append(o); o = o.parent
    tgt = [c.target for c in cam.constraints if getattr(c, "target", None)] if cam else []
    rig = [o for o in chain + tgt if o.animation_data and o.animation_data.action]
    P = {o.name: [] for o in rig}; world = []
    safe_obs = [o for o in sc.objects if (o.type == "FONT" and not o.name.endswith("_sh")) or o.get("safe")]
    margin = st.get("safe", 0.1); unsafe = []
    for i in range(L):
        sc.frame_set(F0 + i)
        for o in rig:
            P[o.name].append(np.array(list(o.location) + list(o.rotation_euler), float))   # own (local) motion only
        world.append([round(float(v), 6) for v in list(cam.matrix_world.translation) + list(cam.matrix_world.to_euler())])
        if i % 2 == 0:
            for ob in safe_obs:
                if ob.hide_render or min(ob.matrix_world.to_scale()) < 1e-3:
                    continue
                pts = [world_to_camera_view(sc, cam, ob.matrix_world @ Vector(c)) for c in ob.bound_box]
                if any(p.z <= 0 for p in pts): continue
                xs = [p.x for p in pts]; ys = [p.y for p in pts]
                if min(xs) < margin or max(xs) > 1 - margin or min(ys) < margin or max(ys) > 1 - margin:
                    unsafe.append((ob.name, F0 + i))
    sc.frame_set(F0)
    def peak(ps):
        sp = [float(np.linalg.norm(ps[min(i + 1, len(ps) - 1)] - ps[max(i - 1, 0)])) for i in range(len(ps))]
        return (F0 + int(np.argmax(sp))) if sp and max(sp) > 1e-7 else None
    peaks = {nm: peak(ps) for nm, ps in P.items()}
    fcs = []
    for act in bpy.data.actions:
        fcs += list(getattr(act, "fcurves", []) or [])
        for l in getattr(act, "layers", []):
            for strip in l.strips:
                for cb in strip.channelbags: fcs += list(cb.fcurves)
    still = []
    for i in range(L - 1):
        mx = max([abs(fc.evaluate(F0 + i + 1) - fc.evaluate(F0 + i)) for fc in fcs] or [0.0])
        cm = max(abs(a - b) for a, b in zip(world[i + 1], world[i]))
        if mx < 1e-6 and cm < 1e-7:
            still.append(F0 + i + 1)
    moves = [[nm, peaks[nm], None, None] for nm in P]
    return {"L": L, "moves": moves, "measured_peaks": peaks, "still_frames": still,
            "safe_violations": [list(u) for u in unsafe], "n_safe_violations": len(unsafe), "entrances": [],
            "camera_world": world, "warnings": []}
