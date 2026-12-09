# Peon Ping Manager plan

## Code review fixes

- [ ] **P1:** Prevent background updates from crashing the application while a confirmation dialog is open by explicitly targeting the main-screen widgets.
- [ ] **P2:** Align the minimum Textual dependency version with the required click and command-menu APIs, and test the minimum supported version.
- [ ] **P2:** Handle interrupted HTTP responses, including `http.client.IncompleteRead`, so registry loading falls back to the offline cache instead of crashing.
- [ ] **P2:** Prevent stale inventory refresh results from overwriting newer state after pack operations.
- [ ] **P2:** Refresh or clear pack details when installation, removal, or filtering changes the selected row so the details always match the selection.

Add regression coverage alongside each fix.

## Project page

- [ ] Add screenshots to the GitHub project page.
- [ ] Add links to the Peon Ping website in the README.

## Outside the first release

Per-sound installation or removal, per-sound enable/disable, audio playback/preview, rotation or binding management, bulk operations, and pack authoring.

- Right-click context menus for available options.
- Filter and group packs by theme (for example, Overwatch).
