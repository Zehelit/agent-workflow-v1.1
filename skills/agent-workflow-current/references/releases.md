# Publish an approved release

Build the candidate, verify it, and preserve the accepted build receipt outside the package. Run `route.py publish --package PACKAGE --receipt ACCEPTED_RECEIPT` to install a copy beneath the manifest hash in the Codex home release store and atomically select it for new runs. `publish` leaves existing packages and run bindings in place. Repeating publication of the same verified package is safe. An interrupted publication can leave an unselected installed copy. Inspect any existing `publish.lock` and verify its owner before recovering an interrupted publication.

For an installed pre-router package, use `route.py register-existing --package ORIGINAL_PACKAGE --receipt ORIGINAL_ACCEPTED_RECEIPT`. It records the original paths and does not replace them or select them for new runs. Keep those paths readable for as long as runs depend on them. Register only the matching original mapping. For a source run that used a manifest outside the package, also supply `--manifest ORIGINAL_MANIFEST`.

To select a previous approved build for future runs, publish that build again using its original accepted receipt. Existing runs select their bound build in either direction. Versioned copies are runtime dependencies. Garbage collection requires independent evidence that no retained run, worker or checkpoint depends on the copy or its manifest path.
