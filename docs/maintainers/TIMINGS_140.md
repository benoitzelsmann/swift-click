# 1.4.0 gesture timing qualification

Five editable millisecond values replace the static paragraph in General:
double window, Long threshold, Hold threshold, volume repeat and video repeat.
Validation accepts only bounded integer values and requires Hold ≥ Long + 100 ms.
Missing timing settings receive the previous defaults without altering mappings.

The router snapshots all timing values with the mappings at press start, including
the pending double window and repeat interval. Edits do not affect an active press.
Saving uses the existing configuration transaction and changes no connections.
Reset fills the form; Save confirms it. A custom spin editor keeps values visible
when Qt styles the embedded no-button numeric field.

153 automated tests cover old-format defaults, range/type rejection, threshold
ordering, persistence, custom Long/Hold boundaries, custom double timing, snapshots,
repeat snapshots, UI saving/reset, and numeric-editor geometry. All existing
Bluetooth/OAD/window/mouse checks remain in the suite.

The controller illustration uses the owner's explicitly prepared configuration,
captured from its saved snapshot and rendered in the real English UI. The owner
explicitly retained the unassigned enabled Long gesture on +. Other illustrations
continue to use isolated examples. No personal connection metadata is exported.
