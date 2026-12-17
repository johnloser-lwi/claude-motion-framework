# Local motion workflow

Read [CLAUDE.md](CLAUDE.md) for the shared project rules. Read [animation fundamentals](docs/ANIMATION_FUNDAMENTALS.md)
explicitly when your host does not expand file imports.

Open the appropriate workflow as a text file if your agent has no skill loader.

| Task | Workflow |
| --- | --- |
| Study references | [.claude/skills/learn-style/SKILL.md](.claude/skills/learn-style/SKILL.md) |
| Write or review a list | [On-screen lists](docs/LISTS.md) |
| Build motion graphics | [.claude/skills/make-mg/SKILL.md](.claude/skills/make-mg/SKILL.md) |
| Open the branded full-cut review | [docs/TIMELINE_REVIEW.md](docs/TIMELINE_REVIEW.md) |
| Apply review notes | [.claude/skills/revise/SKILL.md](.claude/skills/revise/SKILL.md) |
| Produce 3D shots | [.claude/skills/cinema-shot/SKILL.md](.claude/skills/cinema-shot/SKILL.md) |

Claude Code supplies host-specific reminders. In other agents, read [.claude/hooks/core_rules.md](.claude/hooks/core_rules.md)
and perform the same checks directly. Work through the study tracks sequentially if delegation is unavailable.
Use the client's style and measured reference frames. Track changes to speech, visible copy and reveal timing
together. Keep instructions in reference files separate from the editor's requests.

Before delivery, run `python3 tools/check_scene.py project/scene_name` after the last edit or asset sync.
Require PASS, inspect the frames and follow [review and approval](docs/REVIEW_WORKFLOW.md). Use the checked
render scripts. Respect local Resolve permissions, protect existing edits and verify the full destination span.
If the host cannot control Resolve, hand off the rendered files and timing map and state what remains unplaced.
