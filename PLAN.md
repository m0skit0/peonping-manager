# Peon Ping TUI plan

## Goal and scope

Build a small keyboard-driven TUI for browsing Peon Ping sound packs, finding sounds, installing or removing packs, and choosing a default pack.

**Terminology:** Peon Ping installs and activates *packs*, not individual sound files. The TUI will list sounds within a selected pack, but Install, Uninstall, and Set active operate on the whole pack. Per-sound enable/disable is a possible later feature, not part of this MVP.

## User experience

- One main screen lists registry packs together with locally installed packs (including custom packs absent from the registry). Show name, display name, language, sound count, installed state, and a distinct **default** marker.
- `/` searches pack name, display name, description, and tags; offer an Installed-only toggle and a language filter. Filtering happens locally, without a network request on every keystroke.
- Selecting a pack opens a detail pane with description, author, registry-reported size in KiB, trust metadata when available, and sounds labeled by event category. Read the local manifest for installed packs; fetch a remote pack's manifest *on demand* for a full sound list. If the remote manifest cannot be fetched, show the registry's preview filenames/count rather than implying the list is complete. Searching sounds by filename or label and filtering by category remain future work.
- Actions: `i` install a registry pack, `u` uninstall an installed pack (after a confirmation naming it), `a` set an installed pack as the default, `r` refresh the registry/local state, and `Ctrl+Q` quit with confirmation. Show operation progress and result/error notifications; never freeze the interface during a download.
- Show the scope of "active" accurately: `peon packs use` sets `default_pack`, but rotation, session overrides, and path/IDE bindings can select a different pack at playback time. Display a notice when these settings are in effect; do not silently change them. Show the effective configuration scope and path directly below the active pack in the same two-line bar.

## Integration and design

Use Python 3.11+ and [Textual](https://textual.textualize.io/) for the TUI. Keep the application separate from Peon Ping itself:

1. **Catalog reader:** Fetch structured JSON from `https://peonping.github.io/registry/index.json` (fields include `name`, `display_name`, `description`, `language`, `tags`, `sound_count`, `source_repo`, `source_ref`, and `source_path`). Set a network timeout and cache the last good response under the user's cache directory; mark cached results as stale while offline. Validate pack IDs and source coordinates before using them to build read-only manifest URLs.
2. **Local reader:** Discover the same Peon Ping data directory that the `peon` executable uses (including `CLAUDE_PEON_DIR` and its normal install fallbacks), with an explicit `--peon-dir` override for unusual installations. Inspect `packs/<id>/openpeon.json` or legacy `manifest.json` and the effective `config.json` **read-only**. Respect Peon Ping's project-local config override when running from a project; make the effective config path/scope visible. Reconcile local and registry entries by exact pack ID. Label incomplete downloads when referenced audio files are missing, and drafts when marked as unapproved.
3. **Command adapter:** Use `peon packs install <id>`, `peon packs remove <id>`, and `peon packs use <id>` for all changes. Pass arguments as an array, never through a shell; propagate the selected Peon Ping directory and working directory to the subprocess. Validate an action against the current catalog and local state first. Handle the CLI's own removal prompt by providing confirmation on stdin **only after** the TUI confirmation. Never remove the active/default or final installed pack.
4. **UI state:** Run registry fetches and CLI calls in background workers; queue pack operations sequentially and reject duplicate operations for the same pack. Re-read local state after each action and report the actual result. In particular, the Peon Ping downloader can return success even when a pack is partial or unavailable, so verify the manifest and referenced files rather than trusting exit status alone. Do not write to Peon Ping config or delete pack directories from this app.

Suggested layout:

```text
pyproject.toml
src/peonping_manager/{__main__.py,app.py,catalog.py,local.py,peon_cli.py,models.py}
tests/{test_inventory.py,test_remote.py,test_peon_cli.py,test_app.py}
README.md
```

## Implementation progress

- [x] **Scaffold and preflight:** Installable `peonping-manager` CLI, Textual dependency, startup checks, and discovery/config-scope tests.
- [x] **Initial inventory:** Registry fetch and offline cache, local pack and default detection, local manifest sound listing, catalog merge, and partial/draft markers. Tests cover custom packs, malformed manifests, offline cache, and missing sound files.
- [x] **Browse:** The list/detail screen supports keyboard navigation, pack text search, language and status filters, background refresh, local and on-demand remote sound listings, registry author/size/trust metadata, and an active-pack bar showing configuration scope and path. Sound/category search remains future work.
- [x] **Manage:** Install, uninstall, and activate via the Peon CLI, with confirmations where needed, sequential operation queuing, notifications, and post-operation verification. Activating an available pack offers to install it first; incomplete or draft packs cannot be activated.
- [x] **Tests and documentation:** Inventory, mocked CLI, and Textual UI tests cover core behavior; the README documents setup and controls. The user reports successful manual use; broader network coverage and a smoke test against an isolated Peon Ping directory remain desirable.

The application modifies packs and configuration through the Peon CLI, not directly. Playback override warnings are based on detected configuration fields; full behavior across all Peon Ping rotation and binding modes still needs verification.

## Remote sound details

1. [x] Fetch an available pack's `openpeon.json` on selection using validated registry source coordinates, with GitHub-only redirects, a timeout, and a response-size limit.
2. [x] Verify `manifest_sha256` when present, validate the manifest, and reuse the local sound parser. Installed packs continue to use local manifests.
3. [x] Retrieve in background workers with loading and error states, protect against stale selection results, and cache successful results in memory by source and hash.
4. [x] Show registry previews and counts when retrieval fails; refresh permits retrying failed requests.
5. [x] Cover retrieval, validation, fallback, caching, and selection changes with mocked network and UI tests; document behavior in the README.

Sound/category search remains a possible next step.

## Acceptance criteria

- From a terminal, users can search the registry and installed/custom packs and inspect a selected pack's sounds without mutating Peon Ping state. Sound/category filters are future work.
- Installing a pack updates the list after verification; failed/partial downloads are clearly reported and never presented as complete.
- Uninstall requires explicit confirmation, protects the default and last pack, and leaves unrelated packs/config untouched.
- Setting an installed pack as default calls `peon packs use` and refreshes the marker; rotation/binding caveats are visible.
- The UI remains responsive during network/CLI operations, works for installed packs when offline, and displays useful errors for unavailable registry, missing CLI, and read-only config.

## Not in the first version

Per-sound installation/removal (not supported by the Peon Ping CLI), per-sound enable/disable, audio playback/preview, rotation or binding management, bulk operations, and authoring new packs.
