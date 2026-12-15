# Changelog

## Unreleased

- Add a main-menu command to pause or resume Peon Ping and show its status in the bottom bar.

## 0.4.0

- Support dragging the global volume slider.
- Add a Global volume slider to the main menu.
- Move the bottom-bar shortcut list to Help in the main menu, also available with `?` or `F1`.
- Enable queuing activation or uninstall from the pack menu during installation.
- Add a `curl | bash` installer for the latest stable GitHub release.
- Allow activation to be queued during installation or after another activation.
- Highlight the active pack in yellow in the pack list.

## 0.3.0

- Add a searchable tag filter, normalizing registry and local tags to lowercase kebab-case.
- Add `c` to clear the tag filter.
- Add a right-click menu for pack actions.
- Install available packs on double-click.

## 0.2.0

- Show the application version in the bottom-right corner.
- Extend notifications to the right edge of the window.
- Fix pack inventory, activation, and remote sound previews.
- Update GitHub Actions to Node 24 versions.

## 0.1.2

- Fix crashes when background updates finish while a dialog is open.
- Fall back to the cached registry when an HTTP response is interrupted.
- Prevent stale refreshes from overwriting pack operations and keep pack details
  in sync with the selected row.
- Add an application screenshot and links to the Peon Ping website.
- **Compatibility change:** Require Textual 1.0.0 or later (but below 2.0);
  Textual 0.89.x is no longer supported.

## 0.1.1

- Initial release of the terminal interface for browsing, installing,
  uninstalling, and activating Peon Ping sound packs.
