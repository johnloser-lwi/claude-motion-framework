# Final render of a SAVED, approved .blend at full resolution. GPU ONLY (hard rule: GPU available = never the CPU).
# usage: blender -b <scene.blend> -P rf.py -- <out_prefix> [--scale 2] [--frame N] [--eevee 4] [--cycles 8]
#   --scale  multiplies resolution_percentage (preview built at 50 % of the timeline size -> 2 = full size)
#   --frame  render one still (a check frame) instead of the animation
# Pixel-sized compositor values (Blur sizes, Translate X/Y, keyed or not) are multiplied by --scale too, otherwise
# blurs look weaker at full size.
import bpy, sys, time
a = sys.argv[sys.argv.index("--") + 1:]
out = a[0]
opt = dict(zip(a[1::2], a[2::2]))
F = float(opt.get("--scale", 2)); one = int(opt["--frame"]) if "--frame" in opt else None
sc = bpy.context.scene; r = sc.render
r.resolution_percentage = int(round(r.resolution_percentage * F))

ng = getattr(sc, "compositing_node_group", None) or getattr(sc, "node_tree", None)
nscaled = 0
if ng is not None:
    pix = {n.name for n in ng.nodes if n.bl_idname in ("CompositorNodeBlur", "CompositorNodeTranslate")}
    for n in ng.nodes:
        if n.name not in pix:
            continue
        for attr in ("size_x", "size_y"):                         # older Blur node properties
            if hasattr(n, attr):
                setattr(n, attr, int(round(getattr(n, attr) * F)))
        for i in n.inputs:
            if i.name in ("Size", "Size X", "Size Y", "X", "Y") and not i.is_linked and hasattr(i, "default_value"):
                try:
                    v = i.default_value
                    i.default_value = type(v)(x * F for x in v) if hasattr(v, "__len__") else v * F
                except TypeError:
                    pass
    ad = ng.animation_data
    if ad and ad.action:
        fcs = list(getattr(ad.action, "fcurves", []) or [])
        for l in getattr(ad.action, "layers", []):
            for st in l.strips:
                for cb in st.channelbags:
                    fcs += list(cb.fcurves)
        for fc in fcs:
            if any(fc.data_path.startswith('nodes["%s"]' % nm) for nm in pix):
                for kp in fc.keyframe_points:
                    kp.co[1] *= F; kp.handle_left[1] *= F; kp.handle_right[1] *= F
                nscaled += 1

# GPU only
p = bpy.context.preferences.addons["cycles"].preferences
for t in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
    try:
        p.compute_device_type = t; p.get_devices()
        if any(d.type != "CPU" for d in p.devices):
            break
    except TypeError:
        continue
for d in p.devices:
    d.use = (d.type != "CPU")
gpus = [d.name for d in p.devices if d.use]
if r.engine == "CYCLES":
    c = sc.cycles
    assert gpus, "no GPU device: refusing to render Cycles on the CPU"
    c.device = "GPU"; c.samples = int(opt.get("--cycles", 8)); c.use_denoising = True; c.denoising_use_gpu = True
    r.use_persistent_data = True
    assert c.device == "GPU" and not any(d.use for d in p.devices if d.type == "CPU")
else:
    sc.eevee.taa_render_samples = int(opt.get("--eevee", 4))         # EEVEE always runs on the GPU
r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGB"; r.image_settings.color_depth = "8"
r.image_settings.compression = 15; r.use_file_extension = True
W = r.resolution_x * r.resolution_percentage // 100; H = r.resolution_y * r.resolution_percentage // 100
print("RF", r.engine, W, H, "samples", sc.cycles.samples if r.engine == "CYCLES" else sc.eevee.taa_render_samples,
      "scaled_fcurves", nscaled, "gpus", gpus, "frames", sc.frame_start, sc.frame_end, flush=True)
t = time.time()
if one is not None:
    sc.frame_set(one); r.filepath = out; bpy.ops.render.render(write_still=True)
    print("RFDONE still", round(time.time() - t, 2), flush=True)
else:
    r.filepath = out; bpy.ops.render.render(animation=True)
    n = sc.frame_end - sc.frame_start + 1
    print("RFDONE anim", n, "frames", round((time.time() - t) / n, 3), "s/frame", flush=True)
