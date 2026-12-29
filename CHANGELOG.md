# Changelog

Changes to the `clay` plugin. Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-29

First tagged version. It collects what changed since 0.1.0, the number the plugin carried from 13 October without a tag.

### Added

- Codex support, with its own manifest, and a model mapping per host in `factory/models.json`.
- `/factory-estimate`: hours and complexity by activity, for a developer alone and with AI.
- Lean runs: simple tasks are built and gated by their own checks, and the final review reads them all.
- A final review of the whole plan branch before a plan closes.
- Peer agents: an agent can run through the other vendor's CLI.
- Several tasks of a plan can run in parallel.
- Worktrees for repositories with submodules.
- `/factory-task` writes its own working plan, takes `tier=` and declares its check with `verify=`.
- Plans and specs are found in subfolders, and the backlog shows their last change.

### Changed

- One interface reviewer judges ui and ux.
- The short path covers `light` and `medium` tasks that only the code reviewer would read.
- A third round is built by a fresh builder one tier up.
- Only the reviewers a rework concerns run again, and they read one diff per round with the full commit messages.
- A finished plan closes with the documentation that describes the work.

### Removed

- Inline mode, replaced by lean runs.

### Fixed

- A job cannot land while an approver's concern is pending, and a resumed run recovers it.
- A builder whose Bash command is denied no longer stops the job at the first denial.
- Plans with `Phase`, `Milestone` or `Wave` headings, lists under `Accept` and fenced `Verify` blocks are read correctly, and duplicate task numbers stop the run with an error.
- Reviewers running in parallel no longer overwrite each other's recorded checks.

[Unreleased]: https://github.com/justutils/clay-kit/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/justutils/clay-kit/releases/tag/v0.2.0
