# Set up a local motion kit

Use these instructions from Claude Code, Codex or another local agent with shell and file access.
Run the commands for the editor from the kit root. The supported environment is macOS with Bash.
The HTML, GSAP timelines, source assets and version files travel with the kit.

Run `python3 tools/setup.py --bloodshot` for a standalone [Bloodshot readiness check](BLOODSHOT.md).
The standard setup also tests Bloodshot and warns on failure so existing HTML kits remain usable.
The npm dependencies below support the HTML workflow.

## Choose the right operation

| Situation | Command |
| --- | --- |
| New client copy of the clean master | `python3 tools/setup.py` |
| Existing client kit on a new computer | `python3 tools/setup.py --restore` |
| Check an installed kit without changing its packages | `python3 tools/setup.py --verify` |

Keep the master free of client files. When creating a new copy omit generated environments, scenes,
render caches and the previous client's Python lock. Preserve both package manifests. For a handoff,
include the client's `tools/requirements.lock.txt`, `project/package.json` and `project/package-lock.json`.
Rebuild the environments on the destination machine. Use the same Python minor version and architecture
where possible. Check font availability and the media paths after moving the kit.

## Before first setup or an upgrade

1. Check installed versions of Node, npm, Python, FFmpeg, FFprobe and rsync. On a Homebrew Mac use
   `brew outdated --formula` and inspect the relevant entries, accounting for versioned formula names.
   Compare other installations with their publishers' current stable versions. Use a current supported Node
   LTS that satisfies the package engine requirements. Use a Python with compatible binary wheels.
   Report any missing or outdated system tools and get permission before system changes. Recheck after updates.
2. The default setup queries npm's latest stable tags for direct dependencies, currently HyperFrames and GSAP.
   It installs exact versions in an isolated test folder, lets the CLI locate its compatible Chrome, and
   checks a small moving test with the real scene checker and delivery script. FFprobe verifies the size,
   rate, duration, ProRes profile and alpha format. FFmpeg checks for repeated frames.
3. It updates pip inside the new virtual environment and installs the latest compatible stable Pillow, NumPy
   and headless OpenCV wheels. It checks dependencies and imports, then records working versions. Keep the
   generated locks with this client. After success, use the installed CLI in `project/node_modules/.bin/`.
   Reopening a working kit does not require a new install.
4. For an existing production kit, test new versions in a separate clean copy using the default setup.
   Compare a representative scene against its approved render at actual frame size and frame rate. Check
   first and final frames, cut points, text wrapping, animation peaks, alpha and audio sync. Preserve the
   original kit until the editor accepts the update. Store the tested package manifests together.
5. If a registry is unavailable, report that current versions are unverified. A restore can use saved locks
   and cached packages. If the test fails, keep the known working kit, inspect the first failing command
   and retry in a fresh copy. A localhost error calls for permission to run the local browser check.
   Report unresolved version or platform issues rather than claiming an upgrade.

## Optional capabilities

- Agent plugins have separate update channels. If a local HyperFrames plugin is present, check for updates
  with the host's plugin manager and reload the skill if necessary. Avoid duplicate standalone installs.
  Use its authoring, GSAP or registry guidance when useful. Prefer the project's current CLI help for flags.
  The local scripts work without a plugin, hosted account, uploads or cloud credits.
- For timing and style matching, use the local tools in [style learning](STYLE_LEARNING.md). Match by
  spoken cue, evidence frame and measured motion. Reuse a client-approved component when available.
  Verify layout and animation against the reference even if a plugin supplies a component.
- For speech transcription, check the latest compatible engine only when needed. Get approval before
  installing the optional speech dependencies or downloading a model. Use a compatible local environment
  via `WHISPER_PYTHON` if needed. For 3D work check Blender separately as described in
  [the Blender guide](BLENDER_TECHNICAL.md). Check Resolve's installed API before timeline work.
- Keep external application updates separate from kit packages. Ask before upgrading an editor's workstation,
  authorizing any hosted service, downloading stock or uploading client material.

See the upstream [agent quickstart](https://github.com/heygen-com/hyperframes/blob/main/docs/quickstart.mdx)
and [plugin guide](https://github.com/heygen-com/hyperframes/blob/main/docs/guides/plugins.mdx) for host options.
