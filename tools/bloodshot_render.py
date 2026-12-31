"""Render a checked Bloodshot scene to a new MP4 preview or a Rec.709 MOV.

A scene in a video's own folder (docs/FILES.md) needs no output name: it goes to that video's Renders folder as
<scene>_r1.mov, _r2 ... or with --preview to Renders/Previews as .mp4.
"""
import argparse
import copy
from fractions import Fraction
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import bloodshot_scene as bs
import check_scene
import project_files
import timeline_audio


def scale_document(doc, factor):
    def scale(obj, fields):
        for key in fields:
            if key not in obj:
                continue
            if isinstance(obj[key], list):
                for point in obj[key]:
                    point["value"] *= factor
            else:
                obj[key] *= factor
    result = copy.deepcopy(doc)
    result["size"] = [i*factor for i in result["size"]]
    for src in result["media"].values():
        if isinstance(src, dict):
            scale(src, ["size","radius","stroke_width"])
            if "viewbox" in src:
                src["viewbox"] = result["size"]
                src["commands"] = [[c[0],*(v*factor for v in c[1:])] for c in src["commands"]]
    for clip in result["clips"]:
        if "rect" in clip:
            clip["rect"] = [i*factor for i in clip["rect"]]
        scale(clip.get("transform", {}), ["tx","ty"])
        for effect in clip.get("effects", []):
            scale(effect, ["radius","dx","dy","border_width","shadow_dx","shadow_dy","shadow_softness"])
    return result


def verify(path, doc, length, audio=False, delivery=False, alpha=False):
    info = json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_frames",
        "-show_entries","frame=media_type,best_effort_timestamp_time:stream=codec_type,width,height,avg_frame_rate,color_transfer,color_space,color_primaries,pix_fmt,codec_name,duration",
        "-of","json",path]))
    video = next(s for s in info["streams"] if s["codec_type"]=="video")
    frames = [float(f["best_effort_timestamp_time"]) for f in info["frames"] if f["media_type"]=="video"]
    fps = Fraction(doc["rate"])
    if ([video["width"],video["height"]] != doc["size"] or Fraction(video["avg_frame_rate"]) != fps
            or len(frames) != length or any(abs(t-float(i/fps)) > .0001 for i,t in enumerate(frames))):
        raise ValueError("Wrong frame coverage, rate or size")
    if audio and not any(s["codec_type"]=="audio" and abs(float(s["duration"])-float(length/fps)) < .05 for s in info["streams"]):
        raise ValueError("Missing or truncated timeline audio")
    if delivery and (video["codec_name"] != "prores" or any(video[k] != "bt709" for k in ("color_transfer","color_space","color_primaries"))
                     or (alpha and not video["pix_fmt"].startswith("yuva"))):
        raise ValueError("Invalid ProRes delivery")
    return video


def convert(src, dest, alpha):
    # Keep the design's own colour values and only tag them Rec.709, like the HTML and Blender renders (blender/
    # render_parallel.py VF). ffmpeg's colorspace filter re-curves sRGB to Rec.709 and darkens colours by up to 17/255.
    vf = ("setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv,"
          "scale=in_color_matrix=bt709:out_color_matrix=bt709:in_range=tv:out_range=tv,format=yuv444p10le")
    if alpha:
        vf = "split[c][a];[a]alphaextract,format=gray[mask];[c]"+vf+"[rgb];[rgb][mask]alphamerge,format=yuva444p10le"
    # see-through files: 8-bit alpha (what the HTML renders carry) and a fixed quantiser. The defaults spend the file on
    # Bloodshot's fine dither: 1.56 GB instead of ~0.43 GB for 8 s of 4K, with no measurable gain in the picture
    lean = ["-alpha_bits","8","-qscale:v","4"] if alpha else []
    subprocess.run(["ffmpeg","-nostdin","-v","error","-n","-i",src,"-vf",vf,"-c:v","prores_ks",*lean,
                    "-profile:v","4" if alpha else "3","-pix_fmt","yuva444p10le" if alpha else "yuv422p10le",
                    "-color_primaries","bt709","-colorspace","bt709","-color_trc","bt709",dest],check=True)


def smoke():
    subprocess.run(["hb-shape","--version"],check=True,stdout=subprocess.DEVNULL)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = dict(version=1,rate="30",size=[320,180],media=dict(dot=dict(type="solid",color="#ffffff")),
                   clips=[{"id":"a","src":"dot","at":0,"in":0,"track":0,"duration":4,"audio":False,"rect":[80,40,100,100]}])
        path = root/"test.json"
        path.write_text(json.dumps(doc))
        bs.cli(path,"validate","--preflight")
        bs.cli(path,"render","--engine","metal","--transparent","--codec","prores","--no-audio","-o","raw.mov")
        convert(root/"raw.mov", root/"out.mov", True)
        verify(root/"out.mov", doc, 4, delivery=True, alpha=True)
        data = subprocess.check_output(["ffmpeg","-v","error","-i",root/"out.mov","-vf","alphaextract","-pix_fmt","gray","-f","rawvideo","-"])
        if min(data)>5 or max(data)<250:
            raise ValueError("Alpha smoke failed")
        colors(root)
        print("Bloodshot Metal, Rec.709 alpha and exact colors verified")


def colors(root):
    """Render flat swatches and see-through color on a card. Both must keep the values of the design."""
    flat = ["#112C40","#38DDE2","#0A7D74","#F2B705","#C0392B","#808080"]
    card, wash, opacity = "#102B3F", "#38DDE2", .14
    fill, fade = bs.glaze(wash, opacity, card)
    media = {f"s{i}": dict(type="solid",color=c) for i,c in enumerate([*flat,card,fill])}
    clips = [{"id":k,"src":k,"at":0,"in":0,"track":i,"duration":2,"audio":False,"rect":[40*min(i,6),0,40,40]}
             for i,k in enumerate(media)]
    clips[-1]["transform"] = dict(opacity=fade(opacity))
    path = root/"colors.json"
    path.write_text(json.dumps(dict(version=1,rate="30",size=[280,40],media=media,clips=clips)))
    bs.cli(path,"validate","--preflight")
    bs.cli(path,"render","--engine","metal","--codec","prores","--no-audio","-o","colors_raw.mov")
    convert(root/"colors_raw.mov", root/"colors.mov", False)
    data = subprocess.check_output(["ffmpeg","-v","error","-i",root/"colors.mov","-frames:v","1",
        "-vf","scale=in_color_matrix=bt709:in_range=tv,format=gbrp16le","-f","rawvideo","-"])
    plane = 280*40
    value = lambda c,n: int.from_bytes(data[2*(plane*(2,0,1)[c]+n):][:2],"little")/257
    expected = [[255*v for v in bs.rgb(c)] for c in flat]
    expected.append([255*(a*(1-opacity)+b*opacity) for a,b in zip(bs.rgb(card),bs.rgb(wash))])
    for i, want in enumerate(expected):
        got = [sum(value(c,280*y+40*i+x) for y in range(14,26) for x in range(14,26))/144 for c in range(3)]
        if max(abs(a-b) for a,b in zip(got,want)) > 1.5:
            raise ValueError(f"Color changed in the render: wanted {want}, got {got}")


def render(d, output, factor, alpha, silent):
    d, output = d.resolve(), output.absolute()
    delivery = output.suffix == ".mov"
    if output.exists() or (not delivery and (alpha or output.suffix != ".mp4")) or factor < 1:
        raise ValueError("Choose a fresh .mp4 or .mov, positive integer scale and MOV for alpha")
    ok, msg = check_scene.gate(d)
    if not ok or check_scene.kind_of(d) != "bloodshot":
        raise ValueError(msg)
    snapshot = bs.inputs(d)
    scene = bs.Scene(d)
    if scene.doc != json.loads((d/"bloodshot.json").read_text()):
        raise ValueError("Rebuild and recheck")
    doc = scale_document(scene.doc, factor)
    plan = json.loads((d/"plan.json").read_text())
    at = plan.get("at")
    cfg = timeline_audio.settings(d)
    audio = not silent and at is not None and (cfg or {}).get("default", True)
    if audio and (not cfg or not Path(cfg["path"]).is_file() or abs(float(Fraction(doc["rate"]))-cfg["fps"]) > .001):
        raise ValueError("Missing timeline mix or rate mismatch")
    job = project_files.work_dir(d, d/".bloodshot")
    for key, src in doc["media"].items():
        if isinstance(src,str):
            doc["media"][key] = str((d/src).resolve())
        elif "font" in src:
            src["font"] = str((d/src["font"]).resolve())
    native = job/"project.json"
    native.write_text(json.dumps(doc))
    bs.cli(native,"validate","--preflight")
    dest = job/("output"+output.suffix)
    if delivery:
        raw = job/"native.mov"
        flags = ["--transparent"] if alpha else []
        bs.cli(native,"render","--engine","metal","--codec","prores",*flags,"--no-audio","-o",raw.name)
        convert(raw,dest,alpha)
    else:
        bs.cli(native,"render","--engine","metal","--quality","12","--no-audio","-o",dest.name)
    if audio:
        timeline_audio.mux(str(dest),cfg["path"],(at-cfg.get("file_starts_at",0))/float(Fraction(doc["rate"])))
    verify(dest,doc,scene.n,audio,delivery,alpha)
    if snapshot != bs.inputs(d) or not check_scene.gate(d)[0]:
        raise ValueError("Inputs changed during render")
    output.parent.mkdir(parents=True,exist_ok=True)
    os.link(dest,output)
    shutil.rmtree(job)                      # a failed render keeps its job for a look
    print("Verified",output)


if __name__ == "__main__":
    if sys.argv[1:] == ["--verify"]:
        smoke()
        sys.exit(0)
    parser = argparse.ArgumentParser(description=__doc__, epilog="Run with --verify alone to test the renderer.")
    parser.add_argument("scene",type=Path)
    parser.add_argument("output",type=Path,nargs="?",help="only for a scene outside a video folder")
    parser.add_argument("--preview",action="store_true",help="quick .mp4 for review (scene in a video folder)")
    parser.add_argument("--scale",type=int,default=1)
    parser.add_argument("--alpha",action="store_true")
    parser.add_argument("--no-audio",action="store_true")
    args = parser.parse_args()
    video = project_files.scene_video(args.scene)
    if args.preview and not video:
        parser.error("Give an .mp4 output for a scene outside a video folder")
    try:
        output = project_files.output(args.scene,args.output,".mp4" if args.preview else ".mov",args.preview) or args.output
    except ValueError as exc:
        parser.error(str(exc))
    if not output:
        parser.error("Give an output file")
    render(args.scene,output,args.scale,args.alpha,args.no_audio)
    if not args.preview:
        project_files.record(args.scene,output,"tools/bloodshot_render.py",
                             ["--scale",args.scale]+["--alpha"]*args.alpha+["--no-audio"]*args.no_audio)
