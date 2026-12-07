# Peon Ping TUI plan

## Goal and scope

Build a small keyboard-driven TUI for browsing Peon Ping sound packs, finding sounds, installing or removing packs, and choosing a default pack.

**Terminology:** Peon Ping installs and activates *packs*, not individual sound files. The TUI will list sounds within a selected pack, but Install, Uninstall, and Set active operate on the whole pack. Per-sound enable/disable is a possible later feature, not part of this MVP.

## User experience

- One main screen lists registry packs together with locally installed packs (including custom packs absent from the registry). Show name, display name, language, sound count, installed state, and a distinct **default** marker.
- `/` searches pack name, display name, description, and tags; offer an Installed-only toggle and a language filter. Filtering happens locally, without a network request on every keystroke.
- Selecting a pack opens a detail pane with description, author, size/trust metadata when available, and sounds grouped by event category. Search sounds by filename or label and filter by category. Read the local manifest for installed packs; fetch a remote pack's manifest *on demand* for a full sound list. If the remote manifest cannot be fetched, show the registry's preview filenames/count rather than implying the list is complete.
- Actions: `i` install a registry pack, `u` uninstall an installed pack (after a confirmation naming it), `a` set an installed pack as the default, `r` refresh the registry/local state, `q` quit. Show a spinner and a result/error message for operations; never freeze the interface during a download.
- Show the scope of "active" accurately: `peon packs use` sets `default_pack`, but rotation, session overrides, and path/IDE bindings can select a different pack at playback time. Display a notice when these settings are in effect; do not silently change them.

## Integration and design

Use Python 3.11+ and [Textual](https://textual.textualize.io/) for the TUI. Keep the application separate from Peon Ping itself:

1. **Catalog reader:** Fetch structured JSON from `https://peonping.github.io/registry/index.json` (fields include `name`, `display_name`, `description`, `language`, `tags`, `sound_count`, `source_repo`, `source_ref`, and `source_path`). Set a network timeout and cache the last good response under the user's cache directory; mark cached results as stale while offline. Validate pack IDs and source coordinates before using them to build read-only manifest URLs.
2. **Local reader:** Discover the same Peon Ping data directory that the `peon` executable uses (including `CLAUDE_PEON_DIR` and its normal install fallbacks), with an explicit `--peon-dir` override for unusual installations. Inspect `packs/<id>/openpeon.json` or legacy `manifest.json` and the effective `config.json` **read-only**. Respect Peon Ping's project-local config override when running from a project; make the effective config path/scope visible. Reconcile local and registry entries by exact pack ID. Label incomplete downloads when referenced audio files are missing, and drafts when marked as unapproved.
3. **Command adapter:** Use `peon packs install <id>`, `peon packs remove <id>`, and `peon packs use <id>` for all changes. Pass arguments as an array, never through a shell; propagate the selected Peon Ping directory and working directory to the subprocess. Validate an action against the current catalog and local state first. Handle the CLI's own removal prompt by providing confirmation on stdin **only after** the TUI confirmation. Never remove the active/default or final installed pack.
4. **UI state:** Run registry fetches and CLI calls in background workers; disable conflicting actions while one runs. Re-read local state after each action and report the actual result. In particular, the Peon Ping downloader can return success even when a pack is partial or unavailable, so verify the manifest and referenced files rather than trusting exit status alone. Do not write to Peon Ping config or delete pack directories from this app.

Suggested layout:

```text
pyproject.toml
src/peonping_manager/{__main__.py,app.py,catalog.py,local.py,peon_cli.py,models.py}
tests/{test_catalog.py,test_local.py,test_peon_cli.py,test_app.py}
README.md
```

## Implementation progress

- [x] **Scaffold and preflight:** Installable `peonping-manager` CLI, Textual dependency, startup checks, and discovery/config-scope tests.
- [x] **Initial inventory:** Registry fetch and offline cache, local pack and default detection, local manifest sound listing, catalog merge, and partial/draft markers. Tests cover custom packs, malformed manifests, offline cache, and missing sound files.
- [ ] **Browse:** The read-only list/detail screen, keyboard navigation, pack text search, background refresh, and local sound listing are implemented. Still needed: installed-only and language filters, sound/category search, on-demand remote manifests and preview fallback, and additional detail metadata.
- [ ] **Manage:** Add install, uninstall, and set-default actions through the CLI adapter with confirmations, background progress, state refresh, and actionable error messages.
- [ ] **Validate and document:** Initial inventory and Textual browser tests and basic README instructions exist. Still needed: mocked CLI tests and broader network coverage, a manual smoke test against an isolated Peon Ping directory, and documentation for the management actions.

The current application is **read-only**. The notice about playback overrides is preliminary and needs verification against Peon Ping's full rotation, session, path, and IDE binding behavior.

## Acceptance criteria

- From a terminal, users can search the registry and installed/custom packs; inspect a selected pack's sounds; and filter both packs and sounds without mutating Peon Ping state.
- Installing a pack updates the list after verification; failed/partial downloads are clearly reported and never presented as complete.
- Uninstall requires explicit confirmation, protects the default and last pack, and leaves unrelated packs/config untouched.
- Setting an installed pack as default calls `peon packs use` and refreshes the marker; rotation/binding caveats are visible.
- The UI remains responsive during network/CLI operations, works for installed packs when offline, and displays useful errors for unavailable registry, missing CLI, and read-only config.

## Not in the first version

Per-sound installation/removal (not supported by the Peon Ping CLI), per-sound enable/disable, audio playback/preview, rotation or binding management, bulk operations, and authoring new packs.
