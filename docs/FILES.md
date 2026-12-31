# Where files go, and how to clean up

These rules hold for every agent, tool and session.

1. **The motion kit holds the kit.** Tools, engines, the learned style, references, installed packages. One kit serves
   many videos, so nothing that belongs to a single video is saved in it.
2. **A video's work is saved in that video's own project folder**, in `Motion Graphics`.
3. **Settings and renders never mix.** `Project Files` is small and is kept forever. `Renders` is big and can be
   deleted at any time, because every render can be made again from `Project Files`.
4. **Review notes are disposable.** They live beside the renders and go with them. What a note changed is already in
   the scene. Anything worth remembering goes in the log (`Project Files/README.md`) as one line.

```
<video's project folder>/
  Motion Graphics/
    Project Files/            KEEP
      project.json            marks the folder, names the video
      README.md               log: one line per round and scene
      timeline_audio.json     the edit's sound under the renders, with Audio/
      Style/                  the look this video uses, copied from the kit
      Scenes/<scene>/         one folder per graphic: plan, settings, code, .blend, pictures, fonts, render.json
    Renders/                  DISPOSABLE
      <scene>_r1.mov, _r2 ... deliveries, review cuts, and the notes beside them
      Previews/               quick previews and stills
      _work/                  temporary files of a running render
```

## Working in a video folder

Run these from the kit. Every other tool takes the scene's full path and finds the rest.

| To | Run |
| --- | --- |
| Start a video | `python3 tools/project_files.py new "<video folder>"` |
| Start a graphic | `python3 tools/project_files.py scene "<video folder>" coaching_quote --engine bloodshot` (or `html`, `blender`) |
| Check it | `python3 tools/check_scene.py "<scene folder>"` |
| Quick preview | `python3 tools/bloodshot_render.py "<scene folder>" --preview`. Blender previews come from its `build.py` |
| Deliver a new round | `bloodshot_render.py "<scene folder>"`, `project/ss_render.py "<scene folder>"` or `blender/render_parallel.py "<scene>.blend"`, without an output name |
| Review | `python3 tools/review_server.py --project "<video folder>" --open` (`--publish` after a batch) |
| Read notes | `python3 tools/review_notes.py --project "<video folder>"` |
| Use a changed kit style | `python3 tools/project_files.py style "<video folder>"`, then check the scenes again |
| See where things stand | `python3 tools/project_files.py status "<video folder>"` |
| Render again with the saved settings | `python3 tools/project_files.py render "<video folder>" [scene ...]` |
| Bring deleted renders back | the same with `--missing`. They return under their old names, so the edit finds them |

- **Which folder?** The one the editor names, or the project folder the current video's footage and edit are in. If
  neither is clear, ask once. Never guess, and never fall back to the kit for a client's video.
- **Names.** A scene is named once, in small letters with `_`, for example `coaching_quote`. Its renders are
  `coaching_quote_r1.mov`, `_r2` and so on. The scripts choose the number and never use one twice. Never add
  "final", "new", "v2", a date or a second folder. A change is a new round of the same scene.
- **Everything a scene uses stays with the video.** Copy logos, pictures, fonts and note attachments into the scene
  folder. Footage may stay elsewhere in the same video folder. The checker's FILES rule fails a scene that uses
  something from Renders, from the kit or from another place.
- **Never put** renders, frames, drafts, logs or backups in `Project Files`. Drafts and test frames go in
  `Renders/_work`.
- **The kit's own `project/` folder** is for trying things out and for kits from before this layout. Where another guide
  says `project/<scene>`, `project/blender/<scene>` or `project/renders`, a video uses `Scenes/<scene>` and `Renders`.

## Clean up a video

Do this when the editor says "clean up", "this video is finished" or "free some space".

1. Ask nothing yet. Run `python3 tools/project_files.py status "<video folder>"`, then
   `python3 tools/project_files.py tidy "<video folder>"`. It only lists. By default it keeps `Project Files` and the
   newest version of each render. Older rounds, notes, previews and temporary files go.
2. Check that the edit does not use an older round. Look at the timeline if you can, else ask the editor.
3. Tell the editor in plain words what stays, what goes, how much space it frees, and whether notes are still open.
   Wait for a clear yes.
4. Run the same command with `--apply`. It moves the files to the Trash. The space is free once the editor empties it.
   Never empty the Trash yourself, and never use `rm`.
5. If the editor also wants the newest renders gone, use `--all`, again listing first. Tell them the edit shows
   missing clips until the renders are made again. It keeps any render that could not be made again and says why.
   Fix the reason (usually a fresh check or render) or leave that file.

Never clean up on your own initiative, and never touch anything outside `Motion Graphics`.

## Clean up older work without this layout

Older videos kept scenes, renders and notes together, often inside the kit. `tidy` does not work there, so sort by hand
with the same idea: keep what makes the graphic, remove what the graphic makes.

| Keep | Can go |
| --- | --- |
| `plan.json`, `scene.json`, `bloodshot.json`, `index.html`, `build.py`, `.blend`, `approved_camera.json` | every version of a render except the newest |
| `assets`, fonts, pictures, models, captions, sound and its settings | `*.review.json`, `*.review` folders, `*.script-sync.json`, `*.timeline.json`, `*.words.json`, `.review_cache` |
| logs and notes that explain decisions, scripts that place clips | `_ss*`, `_work`, `.bloodshot`, `frames`, `*_frames`, `_cache`, `previews`, `*.blend1`, render logs |

1. Look only. List the big folders with their sizes and sort them into keep, can go, and not sure.
2. Before listing a render or a review folder as "can go", search the scenes for its path. Copy anything a scene still
   uses into that scene. Check which files the edit uses. Those stay where they are.
3. A render whose scene is gone cannot be made again. It stays.
4. Show the list with sizes, name what you are unsure about, and wait for a yes. Then use `trash`, never `rm`.
5. Leave footage, exports, documents and the editor's project files alone.

Move an old video into this layout only when the editor asks. Moving a render breaks its link in the edit.
