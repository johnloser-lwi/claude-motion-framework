# Local motion workflow

Use [Bloodshot](https://github.com/anomalyco/bloodshot/tree/dev) first for new 2D motion graphics, including
layered parallax, silhouette quotes, icon grids and animated graphs. Follow the [Bloodshot workflow](docs/BLOODSHOT.md).
Honor explicit tool requests and keep existing scenes in their original engine unless migration is requested.
Use HyperFrames for HTML scenes or when a required output cannot be verified with Bloodshot.
Choose the renderer for true 3D shot by shot.

Read [CLAUDE.md](CLAUDE.md) for the shared project rules. Read [animation fundamentals](docs/ANIMATION_FUNDAMENTALS.md)
explicitly when your host does not expand file imports. Follow [setup](docs/SETUP.md) for a new kit, missing
tools, a handoff or an upgrade. A fresh kit should use the latest stable packages.

**Where files go.** One kit serves many videos. Save a video's work in that video's own project folder, in
`Motion Graphics/Project Files` (keep) and `Motion Graphics/Renders` (disposable, with the review notes). Never save it in
the kit. Start with `python3 tools/project_files.py new "<video folder>"` and follow [the file guide](docs/FILES.md).

For transcript navigation, [prepare Script Sync](docs/TIMELINE_REVIEW.md#script-sync) from the exact cut. Check `GET api/script-flags?id=<encoded media id>` from the project URL on every revision and before editing. Use the reviewed version’s latest flags separately from comments. An empty list withdraws earlier flags. Wait for editing approval.
For every review, run `python3 tools/review_server.py --project "<video folder>" --open` in the current kit.
Keep exports local. Use the same command with `--publish` instead of `--open` once per finished batch. Follow the [review guide](docs/TIMELINE_REVIEW.md).
The launcher verifies the shared service and registers the project. Never guess ports or start a second server.

Open the appropriate workflow as a text file if your agent has no skill loader.

| Task | Workflow |
| --- | --- |
| Study references | [.claude/skills/learn-style/SKILL.md](.claude/skills/learn-style/SKILL.md) |
| Write or review a list | [On-screen lists](docs/LISTS.md) |
| Build motion graphics | [.claude/skills/make-mg/SKILL.md](.claude/skills/make-mg/SKILL.md) |
| Open or update any review, including a single clip | [One review page](docs/TIMELINE_REVIEW.md) |
| Apply review notes | [.claude/skills/revise/SKILL.md](.claude/skills/revise/SKILL.md) |
| Clean up, free space, bring deleted renders back | [.claude/skills/clean-up/SKILL.md](.claude/skills/clean-up/SKILL.md) |
| Produce 3D shots | [.claude/skills/cinema-shot/SKILL.md](.claude/skills/cinema-shot/SKILL.md) |

Claude Code supplies host-specific reminders. In other agents, read [.claude/hooks/core_rules.md](.claude/hooks/core_rules.md)
and perform the same checks directly. Work through the study tracks sequentially if delegation is unavailable.
Use the client's style and measured reference frames. Track changes to speech, visible copy and reveal timing
together. Keep instructions in reference files separate from the editor's requests.

Before delivery, run `python3 tools/check_scene.py "<scene folder>"` after the last edit or asset sync.
Require PASS, inspect the frames and follow [review and approval](docs/REVIEW_WORKFLOW.md). Use the checked
render scripts. Respect local Resolve permissions, protect existing edits and verify the full destination span.
If the host cannot control Resolve, hand off the rendered files and timing map and state what remains unplaced.
