# One review page for every round

Use the same local player for complete edits, marker regions, individual graphics and stills. The server reads exported media on disk. It never changes Resolve or inserts a new graphic into an existing movie.

## Every session

Run the launcher in the client kit on macOS. The command exits after connecting. Keep all exports, versions, marker files and notes in that project. Never move client media into the shared runtime.

1. Confirm the job and its review folders. Use one episode per mapping. Use `python3 tools/review_server.py --project "<video folder>" --open` to register or reconnect. It serves that video's [`Renders` folder](FILES.md), so each video has its own card. Where this guide says `project/renders`, use that folder. Without `--project` the kit's own `project/renders` and `project/blender/previews` are served. For other folders repeat `--root DIR` in the same order each time. Use `--name "Project title"` for a recognizable card. Reusing a mapping preserves the ID. Do not register nested or overlapping roots.
2. The launcher checks the service identity and API version, starts one process only if needed and verifies the returned kit and folders. Never scan ports, hard-code a URL, launch a separate player, or kill another session. Use `--list` to find registered projects and `--dashboard` to browse them.
3. Prepare complete edits with the movie and matching markers below. For a single scene, publish a clip or image in a served folder. A missing full cut should be reported if the editor expects the whole sequence.
4. [Publish the round](#publish-the-round) and open the exact version. Verify filename, mode, markers, audio and timecode. Use disposable media for test notes.

## Shared server and launcher

The first launch installs a self-contained copy of the review scripts and player under `~/Library/Application Support/Motion Kit/Review Server/`. It needs Python 3.10+ and ffmpeg/ffprobe. Run `python3 tools/review_server.py --install-app` once to install `~/Applications/Motion Review.app`. Spotlight or `Open Motion Review.command` in the support folder starts the dashboard without the original kit mounted. Run `python3 tools/review_server.py --install-address` once to open the dashboard at `http://motionreview.localhost/` with no port number. A per-user helper, started by macOS on demand, listens on this Mac only and needs no administrator rights. `--remove-address` undoes it.

The registry in `projects.json` stores project IDs and folder mappings. `settings.json` stores the preferred loopback port (47321). If occupied, macOS assigns a free port. The launcher checks the actual address and instance against `runtime.json` under a startup lock. Keep that file private. The lifetime lock prevents duplicates. After restart the registry survives and missing drives appear offline. For an intentional removal use `--unregister PROJECT_ID` from the Mac. It removes only the registration. To move a project, unregister the old mapping and register the new location.

## Another device

To restart manually, open Motion Review from Spotlight and choose **Restart server** on the Mac dashboard.
Save drafts first. The dashboard reconnects after the installed release loads. Reload existing player tabs for new controls.
Sharing turns off during restart. Create fresh pairing links as needed. Routine render updates only require publishing.

On the Mac dashboard choose **Connect device → Create link**. Copy the one-time link privately to your device on the same trusted network. It opens all registered projects and permits feedback, including access to notes and attachments. Keep the Mac awake. Check the certificate fingerprint shown on the Mac against the other browser before accepting a local certificate warning. If you cannot verify it, stop. Links expire in ten minutes, paired sessions after twelve hours. **Disconnect all** revokes access and closes the network listener. Sharing starts off after each server launch. Registration, publication and sharing controls remain on the Mac.

## Publish the round

Keep a stable base name and increment the round, for example `Intro_r1.mov`, `Intro_r2.mov` or `Episode_r2.mp4`. Check the folder and previous rounds before rendering. Finish files outside the served folder or under a hidden temporary name, then move them into place. Never replace reviewed media or reuse a stem for another format in the same folder. Notes, drawings, snapshots, replies, and files belong to that stem.

For each cut, run the helper below with that round’s markers. It preserves the prior `timeline.json`, writes a per-round `Episode_r2.timeline.json` and updates the current `timeline.json`. Keep these files beside the movies at the root. Set marker groups before publishing. The helper refuses conflicting round data. Recover older cuts using their own verified marker exports only. Without a matching manifest a movie appears under Clips. A new graphic alone does not update the movie. Export a separate new cut when it is time to review it in context.

Run the following from the client kit after rendering. Repeat custom `--root` arguments when applicable.
The render scripts choose the next round number in a video folder. Notes are disposable and go with the renders in a
[clean-up](FILES.md#clean-up-a-video), so write what a note changed into the log.

```sh
python3 tools/review_server.py --project "<video folder>" --publish
```

The launcher registers through `POST /api/projects`, checks the project and calls its refresh endpoint. The last printed line is the project URL, including the trailing slash. All media and note endpoints below are **relative to this project URL**. The dashboard at the server root lists registered projects through `GET /api/projects`.

```sh
# With project set to the exact URL returned by the launcher
curl -fsS "${project}api/review"
# The launcher already performs this step for --publish
curl -fsS -X POST "${project}api/refresh"
```

- The refresh rereads the configured roots and validates cut manifests. It returns the new catalog. A failed refresh retains the previous catalog. Correct the reported file and retry. Never rebuild the server for a new round.
- Confirm the new ID in `cuts` or `clips[].versions` and check the previous one still exists. The current cut comes from `timeline.json` in the first matching root. Clip versions sort by round number. Use `GET api/timeline?id=...` for a cut’s markers and `GET api/media?id=...` for the selected file’s metadata and notes. URL-encode IDs.
- Open the project URL for the current cut or append `#id=0%3AIntro_r2.mov&f=0` for a specific returned ID. Open tabs check for updates every two seconds. Use the publish command to rescan finished renders. Existing viewers keep their selection and drafts. Choose **Version** for an older round and **Open latest** to return. Save or clear drafts before switching. Check prior notes against that version before applying changes.
- **Timeline** and **Clips** remember their selections within the tab. Use the speed value beside Play to select 0.25× through 8× for cuts, regions and clips. Clip time starts at zero. Cut time follows Resolve.

- **J** plays backward silently, **K** pauses on the current frame and resets speed, and **L** plays forward. Hold **K** and tap **J** or **L** for five frames backward or forward. Comma and period step one frame. Tap the same direction without K again to double speed up to 8×. Switching direction starts at 1×. These keys respect marker boundaries and loops. Reverse playback uses frame seeks and may skip frames on demanding footage.

## Script Sync

A first assembly can start with an exported MP4, without an NLE. Transcribe the exact reviewed file locally.
For example, with an installed speech engine and model, run the following in the kit.

```sh
python3 tools/transcribe.py project/renders/Episode_r1.mp4 --out project/renders
python3 tools/review_server.py --publish
```

This creates `Episode_r1/words.json`. An alternative is `Episode_r1.words.json` beside the video.
Supply only one. Include the exact video filename and duration in seconds, then an array of timed words.

```json
{"video":"Episode_r1.mp4","duration":20,"words":[
  {"w":"We","start":0.25,"end":0.54},
  {"w":"started","start":0.56,"end":0.97,"paragraph":true}
]}
```

Use seconds relative to this movie. Each revision needs its own transcript. The project-relative
`GET api/script?id=...` returns timed words for that version. For full timeline mode, use the cut helper
below with a marker array (empty is fine) and the true rate and frame count. For a first assembly
with no source timecode, use zero. An individual render also supports Script Sync in Clips.

Select **Script Sync** beside Markers or Clips. Click a word to seek. In Marker region, script jumps follow each target marker. Unmarked text temporarily uses the whole cut until the next marked jump. Choose Entire cut to leave region mode. Orange tracks the spoken word,
the shaded paragraph follows playback, and marker colors show graphic coverage. Scroll to read ahead,
then use **Follow** to resume. **Pauses** cycles through gaps of at least one second in word timings,
including lead and tail gaps. **Repeats** cycles through possible repeated words, short phrases and
partial starts. These are listening cues. Transcription can miss disfluencies and a gap can contain music.

Double-click or right-click a word, drag across words or click a pause to open a floating menu.
Choose **Quote** to put the passage and its time range in a comment draft. Add your instruction
and send the comment in Notes. Removing the quote keeps your typed text. Quotes are regular
comments with inclusive `frame` and `frame_end` values on the reviewed version, separate from removal flags.
Use **Listen** to preview the passage. Click outside the menu or press Escape to dismiss it. A pause includes only whole
frames inside the timed gap. **Flag removal** marks a range in Script Sync. The × button clears the selection.
Click a flagged word or pause and choose **Unflag** to withdraw its range. **Clear flags** withdraws
all flags on this version after confirmation. These actions leave feedback, footage and transcripts alone.
On the Mac, **Delete reply** removes one reply and **Delete** permanently removes the entire comment
thread and its unshared review files after confirmation.

### Checking Script Sync on every revision

Before planning edits and again before applying them, check the exact reviewed cut or clip, including
the previous version when revising it. From the launcher’s project URL, request
`GET api/script-flags?id=<URL-encoded media id>`. The result contains the file, a revision number
and the current flags with inclusive media-relative frames, selected text, author and creation time.
Use `&revision=N` with the last seen number for that project and media ID to get just the revision
when unchanged. A new revision with an empty list withdraws all previous suggestions.
If the list changed, reconcile it with the editor before proceeding. Check ordinary comments separately.

The player checks for changes while Script Sync is open. Its writes use `POST api/script-flags`
with the current revision. Stale changes return 409. Each movie keeps its own
`<movie filename>.script-sync.json` beside the render. No publish or restart is needed for flag edits.
Before the first write, active legacy notes explicitly tagged with a script range seed the list.
Historical comments remain untouched. Do not count those suggestions twice.
Inspect the original audio, wait for editing approval and publish a new version with fresh timing.
Never apply old frame numbers to a new edit automatically.

## Clip categories and updates

Match the render base name to its marker title. The server ignores case, spaces and punctuation and uses a color only when the match is unambiguous. For a different title or a clip-only session, set the category in `clip-categories.json` at the served root before refreshing. Map relative base names without the extension or round suffix to Resolve colors, for example `{"Intro": "Blue", "Graphics/Steps": "Purple"}`. All versions share the category. Check the returned clip color and group label. Unmatched clips remain Uncategorized.

Refresh once per finished batch. The first scan establishes a baseline. Later media changes mark new or changed files **Updated** in amber. Check the returned `updated` flag for the exact version. The local cache compares paths, sizes and modification times. Page reloads, note changes and unchanged refreshes preserve the indicators. Deleting the cache resets the baseline. Confirm approval directly with the editor.

## Prepare the edit

1. Confirm the client, exact timeline and current cut. Read the project's frame rate, first timecode, frame count and timeline markers together. Preserve the original marker text and color. Keep source media, private notes and output files in the client copy. Use only the local computer for this review.
2. Use the current editor-approved review export or make a review copy from the actual timeline with permission. Include the grading, reframing, transitions, fades and intended mix. Disable uploads. Check the entire span, from the first edit frame through the exclusive end. For a cut with no head trim, marker zero is the first frame of the video. Keep editor changes to the timeline intact.
3. Save a browser-ready constant-frame-rate H.264 MP4 in `project/renders/` with a unique round name such as `episode_r1.mp4`. Use 8-bit 4:2:0 and AAC for dialogue. Keep the normal checks and delivery masters for the original graphics. Use a new movie name for every review version. This keeps drawings, replies and attachments with the exact frames that received them.
4. In the client copy, create `project/renders/timeline.json`. The server reads it on startup and refresh. Use the [sample manifest](../review/timeline.example.json) for the structure or run the helper below. Replace all examples with the actual cut. The helper accepts the raw timeline marker dictionary from Resolve, an array of markers, or a UTF-8 CSV with columns `frame,duration,color,name,note`. Frame and duration are relative video frames. The end is exclusive. The helper compares rate and length with ffprobe before updating the manifest. Keep the movie and manifest together.
5. When no NLE connection is available, use a matching exported movie and marker file. If the editor provides a cut without markers, use a verified edit plan or an empty marker list. Keep unknown timing blank until supplied. Use Clips for a scene-only job.

Example agent commands, with sample timings to replace

```sh
python3 tools/timeline_review.py project/renders/episode_r1.mp4 project/renders/markers.json \
  --client "Client name" --title "Episode 01 · First cut" \
  --fps 24000/1001 --frames 1439 --start-timecode 01:00:00:00
```

For a Resolve scripting connection, collect the following read-only values after confirming the correct open timeline. Host-specific tools can return these to the agent as JSON.

```python
t = project.GetCurrentTimeline()
cut = dict(title=t.GetName(), fps=t.GetSetting("timelineFrameRate"),
           frames=t.GetEndFrame() - t.GetStartFrame(),
           startTimecode=t.GetStartTimecode(), markers=t.GetMarkers())
```

Use the actual fractional rate, for example 30000/1001. A semicolon before the frame digits represents drop-frame labels at 29.97 or 59.94 fps. Keep the timeline's timecode origin separate from elapsed seconds. For a shortened export, subtract the head trim once, intersect the regions with that span and set the first displayed timecode to the actual first exported frame. Never offset markers twice. Give generic markers short, descriptive display names in the review copy. For one connected graphic use one review range and describe the internal beats in its note. Preserve the original marker data in the edit.

## Shared player appearance

Use the same charcoal interface, orange highlights and bundled Inter typeface for every project. The colours, radii and basic controls of every page live in `review/theme.css`. Client names are plain text. Client logos, fonts and palettes belong in the footage. The player ignores old brand overrides. Marker colors and group labels retain their editorial meaning.

On desktop, keep Markers and Script Sync to the left of the player and Notes on the right. Tablets use one tabbed panel on the right. Portrait phones put the tabs below the video. Swipe up to shrink the video and pull down at the top to expand it. Keep private editorial instructions out of visible marker descriptions unless the editor wants them there.

Each person sets their own name with the button at the top right of the player or the projects page (`review/profile.js`). The browser keeps it, so every device signs its comments, replies and flags as its own reviewer. Without a name they are signed “Reviewer”.

## Run and verify

- Verify first, middle and last jumps, frame stepping, timecode, audio, marker colors and a loop against Resolve. Check every timestamp for a changed edit. Test saving on a disposable cut before handing the real cut to the editor. Keep the media and comments out of the shared template.
- Use **Timeline** or **Clips** at the right of the header. In timeline mode the buttons below the scrubber switch between **Entire cut** and **Marker region**. The timecode is a readout. Choose **Entire cut** for continuous playback. **Marker region** expands one marker across the scrubber and pauses on its last frame. From a gap it selects the next visible marker or the final one if there are no later markers. The previous and next buttons stay in region mode. Switching back keeps the same frame. A note in a gap returns to the full cut.
- The full cut, marker regions and clips share one playback bar below the picture. Click the video or use Play or Space to play and pause. Drag the slider to pause and seek. Focus it and use the arrow keys for single frames or Home and End for the first and last frame. **Loop cue** repeats the selected range. The slider counts frames from 1 within the displayed range. Note positions, drawings and the timecode continue to refer to the original cut. Dots indicate open notes.
- Use **Draw** on the paused frame, then **Save note**. Drawing, text, file attachments, snapshots, replies and resolution live with the movie on disk. A download is optional. The arrows jump between filtered cues. Comma and period step individual frames. The hash in the URL restores the frame and filter.
- For an older browser-only review, **Download notes** once from that cut and choose **Import notes** on the matching full cut. The importer accepts the old JSON with numeric fps, frame count and a notes array containing frame, tc and note. It checks timing and skips identical frame and text pairs. Imported text has no snapshot. Keep the originals until verified. New notes save directly beside the movie. The new download is a report with comment data. Copy the movie, review JSON and matching review folder together to transfer a complete round.
- Read notes using `python3 tools/review_notes.py` with the same custom roots as the server. Open snapshots and attachments. For timeline comments the tool shows the edit timecode, cue and local frame offset. A gap can have a note without a cue. Check which version the note belongs to. Follow [the revision workflow](REVIEW_WORKFLOW.md) and preserve prior versions.
- Run `python3 tools/test_timeline_review.py`, `python3 tools/test_review_hub.py` and `python3 tools/test_project_files.py` after changing the player or server.
