"""Compile a scene-local scene.json and plan.json to a native Bloodshot project."""
import argparse
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess

import project_files
import timeline_audio

ROOT = Path(__file__).resolve().parents[1]
HELPER = Path.home() / "Library/Application Support/Motion Kit/Bloodshot/project_render"


def runtime():
    helper = Path(os.environ.get("BLOODSHOT_PROJECT_RENDER") or HELPER).expanduser().resolve()
    if not helper.is_file() or not os.access(helper, os.X_OK):
        raise RuntimeError("Missing project_render. See docs/BLOODSHOT.md")
    env = dict(os.environ, BLOODSHOT_PROJECT_RENDER=str(helper))
    env.pop("BLOODSHOT_WRAPPER", None)
    return env


def cli(path, action, *args):
    subprocess.run(["bloodshot", "project", action, path.name, *args],
                   cwd=path.parent, env=runtime(), check=True)


def inputs(d):
    d = Path(d)
    files = [d / f for f in ("plan.json", "scene.json", "bloodshot.json", "approved_camera.json", "build.py")]
    files += [project_files.style_dir(d) / f for f in ("bloodshot.json", "checks.json")]
    files += [ROOT / "tools" / f for f in ("bloodshot_scene.py", "bloodshot_render.py", "check_scene.py", "timeline_audio.py")]
    files.append(Path(os.environ.get("BLOODSHOT_PROJECT_RENDER") or HELPER).expanduser())
    files.extend(Path(shutil.which(c)) for c in ("bloodshot", "hb-shape") if shutil.which(c))
    try:
        doc = json.loads((d / "bloodshot.json").read_text())
        for src in doc["media"].values():
            if isinstance(src, str):
                files.append(d / src)
            elif "font" in src:
                files.append(d / src["font"])
    except (ValueError, KeyError, TypeError, OSError, AttributeError):
        pass
    cfg = timeline_audio.settings(d)
    if cfg:
        files.extend([Path(cfg["config"]), Path(cfg["path"])])
    return {str(p.resolve()): p.stat().st_mtime_ns / 1e9 for p in files if p.is_file()}


def ease(t, curve):
    t = min(1, max(0, t))
    if t in (0, 1) or curve == "linear":
        return t
    if curve == "expo":
        return 1 - 2**(-10*t)
    if curve == "out":
        return 1 - (1-t)**2
    if curve in ("smooth", "cubic"):
        v = (2*min(t, 1-t))**(2 if curve == "smooth" else 3)/2
        return v if t < .5 else 1-v
    a, b, c, d = curve
    def bez(u, x, y):
        return 3*u*(1-u)**2*x + 3*u*u*(1-u)*y + u**3
    lo, hi = 0, 1
    for _ in range(32):
        u = (lo+hi)/2
        if bez(u, a, c) < t:
            lo = u
        else:
            hi = u
    return bez(u, b, d)


def keys(n, fn, start=0):
    return [dict(at=i+start, value=round(fn(i), 8)) for i in range(n+1)]


def shadow(dx, dy, radius, opacity):
    return dict(type="drop_shadow", dx=dx, dy=dy, radius=radius, tint=[0, 0, 0, opacity])


def light(v):
    return v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4


def screen(v):
    return 12.92*v if v <= .0031308 else 1.055*v**(1/2.4)-.055


def rgb(color):
    return [v/255 for v in bytes.fromhex(color.lstrip("#"))]


def dye(color):
    return dict(type="drop_shadow", dx=0, dy=0, radius=0, shadow_only=True, tint=[light(v) for v in rgb(color)]+[1])


def glaze(color, opacity, over):
    """Match see-through color to how web pages, Resolve and design tools show it on the surfaces listed in over.

    They mix screen values. Bloodshot mixes light, so the same color and opacity comes out different and opacity
    alone corrects only one channel. Returns the fill to use and a function from design opacity (0 to opacity)
    to Bloodshot opacity, for fades.
    """
    fg, grounds = rgb(color), [rgb(c) for c in ([over] if isinstance(over, str) else over)]
    if not grounds or not 0 < opacity <= 1:
        raise ValueError("Color matching needs a surface color and an opacity above 0, up to 1")
    def mixed(g, c, a):
        return light(g[c]*(1-a)+fg[c]*a)
    def mean(a):
        return [sum(mixed(g, c, a) for g in grounds)/len(grounds) for c in range(3)]
    base, target = mean(0), mean(opacity)
    # How strongly the surface still shows through, fitted across its shades. One flat color gets a small spread.
    spread = grounds if len(grounds) > 1 else [[min(1, max(0, v+d)) for v in grounds[0]] for d in (-.02, .02)]
    num = den = 0
    for c in range(3):
        x, y = [light(g[c]) for g in spread], [mixed(g, c, opacity) for g in spread]
        mx, my = sum(x)/len(x), sum(y)/len(y)
        num += sum((i-mx)*(j-my) for i, j in zip(x, y))
        den += sum((i-mx)**2 for i in x)
    # Enough opacity to keep every channel of the fill between black and full brightness.
    alpha = max([1-num/den if den else opacity]
                + [(t-b)/(1-b) for b, t in zip(base, target) if t > b]
                + [(b-t)/b for b, t in zip(base, target) if t < b])
    alpha = min(1, max(alpha, 1e-4))
    fill = [min(1, max(0, b+(t-b)/alpha)) for b, t in zip(base, target)]
    reach = sum((f-b)**2 for f, b in zip(fill, base))
    def fade(a):
        if a <= 0 or not reach:
            return max(0, a)*alpha/opacity
        return min(alpha, max(0, sum((m-b)*(f-b) for m, b, f in zip(mean(a), base, fill))/reach))
    return "#%02X%02X%02X" % tuple(round(255*screen(f)) for f in fill), fade


@lru_cache(maxsize=4096)
def advance(font, size, text):
    raw = subprocess.check_output(["hb-shape", font, "--font-size=2048", "-O", "json", "--text="+text])
    glyphs = json.loads(raw)
    if any(g["g"] == ".notdef" for g in glyphs):
        raise ValueError("Missing glyph in "+text)
    return sum(g["ax"] for g in glyphs)*size/2048


def resolve(obj, tokens):
    if isinstance(obj, str) and obj.startswith("$"):
        return tokens[obj[1:]]
    if isinstance(obj, dict):
        return {k: resolve(v, tokens) for k, v in obj.items()}
    if isinstance(obj, list):
        return [resolve(v, tokens) for v in obj]
    return obj


class Scene:
    def __init__(self, d):
        self.d = Path(d).resolve()
        plan = json.loads((self.d / "plan.json").read_text())
        style = project_files.style_dir(self.d) / "bloodshot.json"
        spec = json.loads((self.d / "scene.json").read_text())
        tokens = json.loads(style.read_text()) if style.exists() else {}
        tokens.update(spec.get("tokens", {}))
        tokens.update(plan["events"])
        spec = resolve(spec, tokens)
        if plan.get("engine") != "bloodshot":
            raise ValueError("Set engine to bloodshot in the plan")
        self.n = plan["length"]
        self.w, self.h = spec["size"]
        self.doc = dict(version=1, size=spec["size"], rate=str(spec["rate"]), markers=plan["events"],
                        shutter_deg=spec["shutter_deg"], shutter_samples=spec["shutter_samples"],
                        media=spec.get("media", {}), clips=[], groups={})
        self.peaks, self.tracks, self.entrances = {}, {}, []
        self.bleed = set(spec.get("decorative", []))
        distance = spec["distance"]
        camera = [spec["initial"]]*(self.n+1)
        for m in spec["moves"]:
            if m["name"] in self.peaks or m["duration"] <= 0:
                raise ValueError("Duplicate or invalid camera move")
            delta = [m["delta"]*ease((i-m["start"])/m["duration"], m["curve"]) for i in range(self.n+1)]
            speeds = [abs(b-a) for a, b in zip(delta, delta[1:])]
            self.peaks[m["name"]] = speeds.index(max(speeds)) if max(speeds) else None
            camera = [a+b for a, b in zip(camera, delta)]
        for name, z in spec["depths"].items():
            if min(distance, min(camera)) <= z:
                raise ValueError("Camera crosses depth "+name)
            track = keys(self.n, lambda f: (distance-z)/(camera[f]-z))
            self.tracks[name] = [k["value"] for k in track]
            self.doc["groups"][name] = dict(transform=dict(scale_x=track, scale_y=track))
        for layer in spec["layers"]:
            kind = layer.pop("kind", "layer")
            {"layer": self.layer, "grid": self.grid, "graph": self.graph,
             "quote": self.quote, "defocus": self.defocus}[kind](**layer)

    def layer(self, id, src, at=0, end=None, tint=None, shade=None, entrance=None, over=None, **kw):
        if isinstance(src, dict):
            if id in self.doc["media"]:
                raise ValueError("Media ID already used: "+id)
            self.doc["media"][id] = src
            src = id
        if tint or shade:
            kw["effects"] = ([dye(tint)] if tint else []) + ([shadow(*shade)] if shade else [])
        if entrance:
            frames, rise, curve, role, mode = entrance
            if at+frames > self.n:
                raise ValueError("Entrance extends beyond cut: "+id)
            tr = kw.setdefault("transform", {})
            y, full = tr.get("ty", 0), tr.get("opacity", 1) if over else 1
            if isinstance(full, list):
                raise ValueError("Use an entrance or opacity keys, not both: "+id)
            tr.update(ty=keys(frames, lambda f: y+rise*(1-ease(f/frames, curve))),
                      opacity=keys(frames, lambda f: full*ease(f/frames, curve)))
            self.entrances.append(dict(el=id, role=role, mode=mode, frames=frames))
        if over:
            self.match(id, src, tint, over, kw)
        if at < 0 or at >= self.n or (end is not None and not at < end <= self.n):
            raise ValueError("Layer outside cut: "+id)
        clips = self.doc["clips"]
        clips.append(dict(id=id, src=src, at=at, duration=(self.n if end is None else end)-at,
                          track=len(clips), audio=False, **{"in": 0}, **kw))

    def match(self, id, src, tint, over, kw):
        """Restate a layer's color and opacity so it looks as designed on the surface it is drawn over."""
        media = self.doc["media"][src]
        slots = [k for k in ("color", "fill", "stroke") if isinstance(media, dict) and k in media]
        if not tint and len(slots) != 1:
            raise ValueError("Color matching needs a tint or one flat color: "+id)
        tr = kw.setdefault("transform", {})
        value = tr.get("opacity", 1)
        fill, fade = glaze(tint or media[slots[0]], max(k["value"] for k in value) if isinstance(value, list) else value, over)
        if tint:
            kw["effects"][0] = dye(fill)
        else:
            media[slots[0]] = fill
        tr["opacity"] = [dict(k, value=round(fade(k["value"]), 8)) for k in value] if isinstance(value, list) else fade(value)

    def grid(self, id, src, parent, origin, step, count, size, scale, at, stagger, tint, shade, entrance, change=None):
        w, h = size
        for row in range(count[1]):
            for col in range(count[0]):
                x, y = origin[0]+step[0]*col, origin[1]+step[1]*row
                name = f"{id}_{row}_{col}"
                rect = [int(x//2)*2-w//2, int(y//2)*2-h//2, w, h]
                tr = dict(tx=x-rect[0]-w/2, ty=y-rect[1]-h/2, scale_x=scale, scale_y=scale)
                self.layer(name, src, at+col*stagger[0]+row*stagger[1], parent=parent, rect=rect,
                           transform=tr.copy(), tint=tint, shade=shade, entrance=entrance)
                if change and col >= change["column"]:
                    start = change["at"]+(col-change["column"])*change["step"][0]+row*change["step"][1]
                    self.layer(name+"_change", src, start, parent=parent, rect=rect, transform=tr,
                               tint=change["color"], entrance=[change["frames"], 0, change["curve"], "change", "block"])

    def defocus(self, id, parent, at, frames, opacity, radius, curve):
        group = self.doc["groups"][parent]
        group["isolate"] = True
        group["transform"]["opacity"] = keys(frames, lambda f: 1+(opacity-1)*ease(f/frames, curve), at)
        self.layer(id, dict(type="adjustment"), at, effects=[dict(type="blur", radius=keys(
            frames, lambda f: radius*ease(f/frames, curve)))])

    def graph(self, id, parent, points, width, color, at, frames, curve, shade=None, dots=()):
        lengths = [math.dist(a,b) for a,b in zip(points, points[1:])]
        if not lengths or min(lengths) <= 0:
            raise ValueError("Graph requires distinct consecutive points")
        progress = [ease(f/frames, curve) for f in range(frames+1)]
        size = [self.w, self.h]
        self.layer(id, dict(type="path", viewbox=size, stroke=color, stroke_width=width,
                            commands=[["L" if i else "M", *p] for i,p in enumerate(points)],
                            trim_end=keys(frames, lambda f: 100*progress[f])), at,
                   parent=parent, rect=[0,0,*size], shade=shade)
        def head(t):
            q = t*sum(lengths)
            for a,b,length in zip(points, points[1:], lengths):
                if q <= length:
                    return [x+(y-x)*q/length for x,y in zip(a,b)]
                q -= length
            return points[-1]
        positions = [head(t) for t in progress]
        for i, (diameter, fill, effect) in enumerate(dots):
            tr = dict(tx=keys(frames, lambda f: positions[f][0]-self.w/2),
                      ty=keys(frames, lambda f: positions[f][1]-self.h/2),
                      scale_x=diameter/40, scale_y=diameter/40,
                      opacity=[dict(at=0,value=0,ease="hold"),dict(at=1,value=1)])
            self.layer(id+f"_dot{i}", dict(type="solid", color=fill, radius=20), at, parent=parent,
                       rect=[self.w//2-20,self.h//2-20,40,40], transform=tr, shade=effect)

    def quote(self, id, parent, text, font, size, center, width, leading, color, at, stride, entrance, shade=None, over=None):
        measure = lambda word: advance(self.d/font, size, word)
        gap = measure(" ")
        lines = [[]]
        used = 0
        for word in text.split():
            w = measure(word)
            if w > width:
                raise ValueError("Word too wide: "+word)
            if used and used+gap+w > width:
                lines.append([])
                used = 0
            lines[-1].append((word,w))
            used += w+(gap if used else 0)
        i = 0
        for row,line in enumerate(lines):
            x = center[0]-(sum(w for _,w in line)+gap*(len(line)-1))/2
            y = center[1]+(row-(len(lines)-1)/2)*leading
            for word,w in line:
                rw, rh = 4*math.ceil(w), 4*size
                self.layer(f"{id}_{i}", dict(type="text", font=font, size=size*2, text=word,
                           color=color, align="center", valign="center"), at+i*stride, parent=parent,
                           rect=[self.w//2-rw//2,self.h//2-rh//2,rw,rh], shade=shade, entrance=entrance, over=over,
                           transform=dict(tx=x+w/2-self.w/2, ty=y-self.h/2, scale_x=.5, scale_y=.5))
                i += 1
                x += w+gap

    def measure(self, safe):
        native = self.d/"bloodshot.json"
        if self.doc != json.loads(native.read_text()):
            raise ValueError("Stale native project. Rebuild with tools/bloodshot_scene.py")
        if max(c["at"]+c["duration"] for c in self.doc["clips"]) != self.n:
            raise ValueError("Scene ends before the cut")
        cli(native, "validate", "--preflight")
        unsafe, moving = [], set()
        def sample(v, f):
            if not isinstance(v, list):
                return v
            for k in reversed(v):
                if k["at"] <= f:
                    return k["value"]
            return v[0]["value"]
        for cl in self.doc["clips"]:
            src = self.doc["media"][cl["src"]]
            if "rect" not in cl:
                if src != {"type":"adjustment"}:
                    raise ValueError("Missing rect")
                continue
            track = self.tracks.get(cl.get("parent"), [1]*(self.n+1))
            x,y,w,h = cl["rect"]
            cx,cy = x+w/2,y+h/2
            shift = 0                                   # ink offset of left/right text, grows with a keyed scale
            tr = cl.get("transform", {})
            if set(tr)-{"tx","ty","scale_x","scale_y","opacity"}:
                raise ValueError("Unsupported layout transform")
            if isinstance(src, dict) and src["type"] == "text":
                width = advance(self.d/src["font"], src["size"], src["text"])
                if width > w or src["size"] > h:
                    raise ValueError("Text clipped: "+cl["id"])
                shift = (w-width)/2*{"left":-1,"center":0,"right":1}[src["align"]]
                w,h = width,src["size"]
            elif isinstance(src, dict) and src["type"] == "path":
                flat = [v for p in src["commands"] for v in p[1:]]        # M, L, C and a closing Z
                xs,ys = flat[::2],flat[1::2]
                cx,cy = (min(xs)+max(xs))/2,(min(ys)+max(ys))/2
                stroke = src.get("stroke_width",0)
                w,h = max(xs)-min(xs)+stroke, max(ys)-min(ys)+stroke
            for i in range(cl["duration"]):
                f = cl["at"]+i
                if sample(tr.get("opacity",1),i) <= 0:
                    continue
                if i and track[f] != track[f-1]:
                    moving.add(f)
                if cl["id"] in self.bleed:
                    continue
                for axis, center, extent, total in (("x",cx,w,self.w),("y",cy,h,self.h)):
                    ink = shift*sample(tr.get("scale_x",1),i) if axis == "x" else 0
                    offset = abs(center+ink+sample(tr.get("t"+axis,0),i)-total/2)
                    radius = extent*abs(sample(tr.get("scale_"+axis,1),i))/2
                    if (offset+radius)*track[f] > total*(.5-safe):
                        unsafe.append(dict(el=cl["id"],frame=f))
                        break
        return sorted(set(range(1,self.n))-moving), unsafe


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    args = parser.parse_args()
    scene = Scene(args.scene)
    path = scene.d/"bloodshot.json"
    stamp = scene.d/".bloodshot-generated"
    if path.exists() and (not stamp.exists() or stamp.read_text() != hashlib.sha256(path.read_bytes()).hexdigest()):
        raise SystemExit("Preserve existing native file. Build in a fresh folder.")
    path.write_text(json.dumps(scene.doc, indent=1, allow_nan=False)+"\n")
    stamp.write_text(hashlib.sha256(path.read_bytes()).hexdigest())
    cli(path, "validate", "--preflight")
