# How to use this kit

Use [Bloodshot](https://github.com/anomalyco/bloodshot/tree/dev) first for new 2D motion graphics, including
layered parallax, silhouette quotes, icon grids and animated graphs. Follow the [Bloodshot workflow](docs/BLOODSHOT.md).
Honor explicit tool requests and keep existing scenes in their original engine unless migration is requested.
Use HyperFrames for HTML scenes or when a required output cannot be verified with Bloodshot.
Choose the renderer for true 3D shot by shot.

This kit lets Claude make motion graphics in **any style you show it**. You show it examples, it learns the look,
and then it makes new animations in that look.

You only do three things: **put examples in folders**, **type a few sentences to Claude**, and **give notes**.
Claude handles everything else, including setting itself up.

---

## 1. Make a copy for your style

Keep this folder as a clean master. Every time you want a new style:

1. Right-click this folder and choose **Duplicate**.
2. Rename the copy with the client or style name, for example **Motion Kit - Jane Doe**.
3. Use the copy from now on.

## 2. Open the copy in your coding agent

1. Open the **Claude** app and click the **Code** tab.
2. Start a new session and choose **your copy** as the folder.

You can also open the same folder in Codex or another local coding agent. If the agent needs directions, say
“Read AGENTS.md and set up this motion kit.” The examples below use Claude. The same requests work in other
agents with file and command access.

The first setup fetches the latest stable tools for this kit, tests a short animation on your computer and
records the working versions. Keep those version files with the kit when you hand it to another editor. For a
handoff, say “Restore this kit with its saved versions.” The agent can follow the [setup guide](docs/SETUP.md).
No video service account is required.

---

## 3. Put your examples in the folders

**The easy way:** drag **one to three finished videos** in the style (whole videos, as they were published) into the
**videos** folder. Claude learns the whole edit from them, not only the graphics:

- **the look**: colours, lettering, shapes, layout;
- **the motion**: how graphics and the camera move;
- **the text**: every kind of on-screen text, how it looks and how it appears with the words;
- **the patterns**: what the editor shows when the speaker says what (a number, a list, a story...);
- **the pacing**: how often it cuts away from the talking head, how long things stay, how cuts land on words;
- **the sound**: music under the voice and where sound effects go.

It finds every cut, writes down every word, and measures the timing with tools, then several Claude helpers study
the parts at the same time. You can skip the screenshots below.

The rest of this section is optional extra help.

Open the **references** folder inside your copy. It has five folders. Put your files in like this:

### 📁 stills: pictures of the style (optional if you gave whole videos)

Put **screenshots** of finished animations in the style here. More is better: **5 to 15** is ideal.

- Pick moments where the animation has **finished appearing**, not halfway through fading in.
- Pick **different kinds** of screens: a quote, a list of icons, a chart, a character, a title.
- Give the pictures simple names, like **quote card**, **icon list**, **chart**, so you can mention them later.

**How to take the screenshot:**
- **In DaVinci Resolve:** stop on the frame you want, then go to the top menu **File → Export → Current Frame as
  Still**. Save it into the **stills** folder.
- **Anywhere else** (a video player, YouTube, a website):
  1. Make the video **full screen** and pause it.
  2. Press **Command + Shift + 4**, then press the **Space bar**, then click on the video.
  3. The picture appears on your Desktop. Drag it into the **stills** folder.

### 📁 videos: the style moving (recommended)

Put **2 to 5 short video clips** of finished animations in the style here, a few seconds each. With these, Claude
copies how things **move**, not just how they look.

- If you have the original video files, just drag them in.
- **In DaVinci Resolve:** mark the start and end of the animation, then export that part from the **Deliver** page
  into the **videos** folder.
- **No file?** Press **Command + Shift + 5**, choose **Record Selected Portion**, drag the box over the playing video,
  and record it. Drag the recording into the **videos** folder.

### 📁 fonts: the lettering (if you have it)

If you know which font the style uses:

1. Open the **Font Book** app and find the font.
2. Right-click it and choose **Show in Finder**.
3. Drag those files into the **fonts** folder. Include every version used, for example Bold and Italic.

Don't know the font? Leave the folder empty. Claude will show you a few close options to pick from.

### 📁 assets: characters, icons and logos (if the style has them)

Put the **pictures with no background** (PNG files) here:

- **Characters:** one file per pose, with a simple name like **agent happy** or **agent shrug**.
- **Icons:** all saved at the **same size**, with simple names like **icon calendar** or **icon phone**.
- **Logo**, and any **background video** the style always sits on.

### 📁 templates: project files (optional)

If the style was made from template or project files (Fusion, After Effects and so on), drag them in. Claude can
read the exact settings from them.

### 📝 Notes (optional, but very helpful)

Just tell Claude in the chat anything you know, for example:

> The videos are 1440p at 29.97. Gold is only for highlights. Quotes are always white italic. I add a texture
> layer on top in my edit, so don't add one.

**Always tell Claude the video size and frame rate** of the project the animations are for.

---

## 4. Ask Claude to learn the style

Type:

> **Learn the style in references.**

Claude looks at everything and asks a few questions, for example "Is this font Montserrat?" or "Which colour is the
highlight?". Answer them.

It then makes a **test animation** and shows it **next to one of your pictures**, so you can compare. With whole
videos it also does an **edit test**: it plans a few minutes of one of your videos from the words alone and shows
how close that plan is to what the editor really did.

## 5. Fix the test until it matches

Tell Claude what looks different, in plain words:

- "The gold is too yellow. Use the one in the icon list picture."
- "The text is too big."
- "Things move in faster than that in the reference."

The best way to give a note is on the **review page** (see step 9): pause on the frame, draw on it, type a
sentence. A screenshot with red marks dragged into the chat works too.

Claude repeats your notes back to you and **doesn't change anything until you say "go ahead"**.

## 6. Approve the style

When it looks right, type:

> **The style is approved.**

The style is now learned. Next time you open this copy, Claude already knows it.

---

## 7. Ask for an animation

First tell Claude **which project folder the video is in** (drag the folder into the chat). Everything for that video is
saved there, not in the kit, so one kit can serve many videos.

Then tell Claude four things:

1. **What is being said** at that moment in the video.
2. **How long** the animation is, and **when the important words are said**.
3. **What you picture** on screen: one or two sentences, or a rough sketch.
4. **A name** for it.

Example:

> Make an animation called **coaching quote**, 4 seconds long. The voice says "I've tried coaching before and it
> didn't help." The word "coaching" is said at about 1 second. Show the shrugging character on the left and the
> quote on the right.

If Claude is connected to DaVinci Resolve, you can just say:

> **Make the animation for the yellow marker at 01:02:15.**

For bullet points, the kit [checks each row against the full passage](docs/LISTS.md) so a shorter list still carries the speaker’s main ideas.

## 8. Get the finished video

When it's ready, Claude tells you. The finished animation is in your video's project folder, in
**Motion Graphics → Renders**.

That folder has two parts:

- **Project Files**: small. Everything needed to make the animations again. **Keep it.**
- **Renders**: big. The finished animations and your review notes. You can delete these when the video is done.

Drag it into your edit. Or, if Claude is connected to DaVinci Resolve, say **"Put it on the timeline."**

## 9. Give notes

Ask your agent to **open the review page** in your project. Motion Review has one dark dashboard for every kit on this Mac. Search by project or client, filter to **Updated**, or sort by name. **All projects** opens the dashboard without closing a review.

For quick access, install the Mac launcher once with `python3 tools/review_server.py --install-app`.
Search Spotlight for **Motion Review**. To review on another device, open **Connect device** on the Mac dashboard and create a private link. [See pairing and project access](docs/TIMELINE_REVIEW.md#another-device).

- **Full timeline** plays the current cut. Select a marker, then **Marker region** to scrub or loop just that passage. Choose **Speed** to slow down a reveal or speed through a section. Return to **Full timeline** at the same frame.
- **Clips** opens individual renders. Filter by marker color or **Updated** to see the most recent batch of new or changed media. Search for a scene and choose a row. Switch back to the timeline to resume the cut. With only individual renders, the same page starts in Clips.
- **J** plays backward silently, **K** pauses on the current frame and resets speed, and **L** plays forward. Hold **K** and tap **J** or **L** for five frames backward or forward. Comma and period step one frame. Tap the same direction without K again to double speed up to 8×. Switching direction starts at 1×. These keys respect marker boundaries and loops. Reverse playback uses frame seeks and may skip frames on demanding footage.
- **Script Sync** follows each paragraph and word. Jump by clicking text, listen to pauses or repeats and flag selections for removal. [Prepare a timed transcript](docs/TIMELINE_REVIEW.md#script-sync) for each version.
- **Version** reopens an earlier round with its own notes. **Open latest** returns to the current round. New exports appear after the agent [refreshes the review](docs/TIMELINE_REVIEW.md). Your selection stays put.
- Pause and step with comma or period. Use **Draw**, **Attach files** or paste an image, then **Save note**. Reply or resolve notes. Save drafts before switching. Feedback stays beside the reviewed file.

Then:

1. Tell Claude **"I left notes on the review page."** (Or skip the page: send screenshots with red marks in the chat.)
2. Claude repeats each note back but **waits**.
3. When you're done, type **"go ahead"**. Claude fixes everything and puts the new version on the review page
   next to the old one (r2, r3 ...), and answers each note there.
4. If you only want something **added** ("add a small zoom out at the end"), say so. Claude won't redo the parts you
   already liked.

---

## 10. Clean up when the video is done

Type:

> **Clean up this video.**

Claude lists what stays and what goes, and waits for your yes. **Project Files** and the newest version of each
animation stay. Older versions, notes and temporary files go to the Trash. If you want even more space, say **"remove
the renders too"**. Later, **"bring the renders back"** makes them again from the project files, with the same names.

---

## Things you can say

| You want | Type |
|---|---|
| Teach it a new style | "Learn the style in references." |
| Learn how an editor edits (patterns, pacing, sound), not only the graphics | "Study how this editor edits." (whole videos in videos) |
| Lock in the look | "The style is approved." |
| A new animation | "Make an animation called ... " (see step 7) |
| Review videos and pictures, draw on frames, leave notes | "Open the review page." |
| Have Claude read your notes from the page | "I left notes on the review page." |
| Show Claude the logo, icons, font or picture you want used | Attach the files to a note on the review page (📎 Attach, drag, or paste) |
| A render without the edit's sound under it (it has it by default) | "Render it without sound." |
| Apply your notes | "go ahead" |
| Lock in an animation you like | "This one is approved." |
| Change the look everywhere | "Make all the gold a bit darker." (or any look change) |
| Redo all the videos after a change | "Re-render all the animations." |
| Free up space after a video is done | "Clean up this video." |
| Get deleted animations back | "Bring the renders back." |
| Make it in real 3D, where the camera moves through the scene | "Make it in 3D." (Claude may ask to install Blender, a free 3D app) |
| A filmed-looking 3D shot (lit scene, depth of field, haze): b-roll, a desk, a widget, a map | "Make a cinematic shot of ..." (attach a reference picture if you have one) |
| Copy the timing of a clip you like (how fast things enter, how the camera moves) | "Make it move like this clip." (Claude measures the clip frame by frame) |

## If something goes wrong

Just tell Claude what happened in your own words, for example "the video won't open" or "the font looks wrong".
Claude will fix it, or tell you exactly what to click.
