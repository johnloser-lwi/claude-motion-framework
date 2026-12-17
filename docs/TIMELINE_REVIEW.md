# Full timeline review

Use the full cut by default when an editor is reviewing a complete sequence. The same local server also runs the individual clip library. An editor can simply ask to open the review. Prepare the files, check the result and open the link for them.

## Prepare the edit

1. Confirm the client, exact timeline and current cut. Read the project's frame rate, first timecode, frame count and timeline markers together. Preserve the original marker text and color. Keep source media, private notes and output files in the client copy. Use only the local computer for this review.
2. Use the current editor-approved review export or make a review copy from the actual timeline with permission. Include the grading, reframing, transitions, fades and intended mix. Disable uploads. Check the entire span, from the first edit frame through the exclusive end. For a cut with no head trim, marker zero is the first frame of the video. Keep editor changes to the timeline intact.
3. Save a browser-ready constant-frame-rate H.264 MP4 in `project/renders/` with a unique round name such as `episode_r1.mp4`. Use 8-bit 4:2:0 and AAC for dialogue. Keep the normal checks and delivery masters for the original graphics. Use a new movie name for every review version. This keeps drawings, replies and attachments with the exact frames that received them.
4. In the client copy, create `project/renders/timeline.json`. The server reads it when it starts. Use the [sample manifest](../review/timeline.example.json) for the structure or run the helper below. Replace all examples with the actual cut. The helper accepts the raw timeline marker dictionary from Resolve, an array of markers, or a UTF-8 CSV with columns `frame,duration,color,name,note`. Frame and duration are relative video frames. The end is exclusive. The helper compares rate and length with ffprobe before updating the manifest. Keep the movie and manifest together.
5. When no NLE connection is available, use a matching exported movie and marker file. If the editor provides a cut without markers, use a verified edit plan or an empty marker list. Keep unknown timing blank until supplied. A scene-only job can use the regular clip library.

Example agent commands, with sample timings to replace

```sh
python3 tools/timeline_review.py project/renders/episode_r1.mp4 project/renders/markers.json \
  --client "Client name" --title "Episode 01 · First cut" \
  --fps 24000/1001 --frames 1439 --start-timecode 01:00:00:00
python3 tools/review_server.py
```

For a Resolve scripting connection, collect the following read-only values after confirming the correct open timeline. Host-specific tools can return these to the agent as JSON.

```python
t = project.GetCurrentTimeline()
cut = dict(title=t.GetName(), fps=t.GetSetting("timelineFrameRate"),
           frames=t.GetEndFrame() - t.GetStartFrame(),
           startTimecode=t.GetStartTimecode(), markers=t.GetMarkers())
```

Use the actual fractional rate, for example 30000/1001. A semicolon before the frame digits represents drop-frame labels at 29.97 or 59.94 fps. Keep the timeline's timecode origin separate from elapsed seconds. For a shortened export, subtract the head trim once, intersect the regions with that span and set the first displayed timecode to the actual first exported frame. Never offset markers twice. Give generic markers short, descriptive display names in the review copy. For one connected graphic use one review range and describe the internal beats in its note. Preserve the original marker data in the edit.

## Match the client

Use the client's own approved style. The player reads local font faces from `style/fonts/` and six-digit hex colors from the root variables in `style/style.css`. It follows simple variable aliases. The background uses paper or ground, text uses ink or text, and the accents use accent and primary. If text contrast is poor, the page keeps the neutral readable pair. Check legibility and long labels on both desktop and narrow screens. Keep the actual video unmodified.

For another font family or a separate interface palette, add a brand block to the manifest. Include only fonts available for that client. The filenames below illustrate the format.

```json
{
  "brand": {
    "paper": "#FAF8F3",
    "ink": "#252632",
    "accent": "#CE8548",
    "secondary": "#994533",
    "fonts": {"400": "Body-Regular.woff2", "600": "Body-Semibold.woff2"}
  },
  "groups": {"Green": "Chapters", "Purple": "Lists", "Yellow": "Charts"}
}
```

Keep the widescreen player on the left, filtered chronological markers on the right, and notes directly below the frame. Show client and episode at the top. Use restrained typography, thin rules and generous spacing. Reserve marker dots for editorial meaning. Use short action labels and keep every color identifiable by text. The layout stacks on small screens. Keep private editorial instructions out of visible marker descriptions unless the editor wants them there.

## Run and verify

- Launch one instance per kit. The default URL is [local review](http://127.0.0.1:8765/). Check the title, media and roots before reusing a running server. For a busy port, pass `--port 0` and open the printed address. Never stop another client's server. Use `--root <review-directory>` for a separate episode folder. Use only the specific media folder. The server serves eligible files in each configured root.
- A timeline manifest in the first matching root selects the full cut. The clip library is available at `/library`. Use `--timeline <manifest>` to choose a manifest for a movie in the served roots or `--library-only` for the original library. Restart the server for that client after updating the manifest, once active reviewers have saved notes. Use the new version link.
- Verify first, middle and last jumps, frame stepping, timecode, audio, marker colors and a loop against Resolve. Check every timestamp for a changed edit. Test saving on a disposable cut before handing the real cut to the editor. Keep the media and comments out of the shared template.
- Keep **Full timeline** for continuous playback. **Marker region** expands one marker across the scrubber and pauses on its last frame. From a gap it selects the next visible marker or the final one if there are no later markers. The previous and next buttons stay in region mode. Switching back keeps the same frame. A note in a gap returns to the full cut.
- Drag the marker slider to pause and seek. Focus it and use the arrow keys for single frames or Home and End for the first and last frame. **Loop cue** repeats the selected range. The counter starts at 1 within the region. Note positions, drawings and the timecode continue to refer to the original cut. Dots indicate open notes.
- Use **Draw** on the paused frame, then **Save note**. Drawing, text, file attachments, snapshots, replies and resolution live with the movie on disk. A download is optional. The arrows jump between filtered cues. Comma and period step individual frames. The hash in the URL restores the frame and filter.
- For an older browser-only review, **Download notes** once from that cut and choose **Import notes** on the matching full cut. The importer accepts the old JSON with numeric fps, frame count and a notes array containing frame, tc and note. It checks timing and skips identical frame and text pairs. Imported text has no snapshot. Keep the originals until verified. New notes save directly beside the movie. The new download is a report with comment data. Copy the movie, review JSON and matching review folder together to transfer a complete round.
- Read notes using `python3 tools/review_notes.py` with the same custom roots as the server. Open snapshots and attachments. For timeline comments the tool shows the edit timecode, cue and local frame offset. A gap can have a note without a cue. Check which version the note belongs to. Follow [the revision workflow](REVIEW_WORKFLOW.md) and preserve prior versions.
- Run `python3 tools/test_timeline_review.py` after changing timecode, marker parsing or theme handling.
