# Version Management

This private repository follows GLOCWarning's date-plus-daily-sequence
convention. `VERSION` is the source of the release name, for example
`20261029-v1`; dates use Asia/Shanghai and each new day starts at v1.

## Development And Release

1. Develop changes on a `codex/<description>` branch. Keep source changes,
   tests, `VERSION`, `CHANGELOG.md`, and matching release notes together.
2. Run the relevant contracts, native tests, and ESP32 build. Record hardware
   tests separately; a successful build is not a board validation result.
3. Review the diff and staged files, open a pull request, then merge to main.
4. Tag the final main commit with the exact VERSION string, without an extra
   v prefix. Published tags are immutable; fixes require a new version.
5. Create a GitHub prerelease from that tag with the matching Markdown notes.
   Attach the newly built application firmware, SHA256, and a build manifest.
   A source update alone does not update an already flashed board.

## Firmware And Privacy

- Git tracks source, tests, electrical netlists/BOM, and Markdown handoffs.
- Compiled firmware is a Release attachment, not a Git-tracked binary.
- Never upload full device flash/NVS dumps, credentials, private keys,
  personal measurements, runtime captures, local caches, or serial logs.
- The application binary is for the layout specified in its manifest. Do
  not assume another mainboard has the same partition table or target port.
- Identify USB by serial number, not a remembered port name. C8/MAX and
  80/ECG are separate targets; do not operate the other board incidentally.
- The official ADI datasheet can be obtained from
  https://www.analog.com/media/en/technical-documentation/data-sheets/max86140-max86141.pdf
  and is not copied into this repository.

## Reading History And Rolling Back

Use GitHub Releases for version notes and downloadable firmware, Compare
for version differences, and pull requests for review/verification history.
The initial import commit preserves the pre-fix source baseline.

This documents the review process, not a claim that server-enforced branch
protection has been configured. CI results must still be inspected before merging.

Use `git revert` for an intentional rollback and assign a new version after
verification. Do not use force-push or move a published tag to conceal a
previous version.

The firmware currently has no runtime version/hash command. A status/help
response identifies the test workflow, not the exact flashed binary; use
the build manifest and a verified readback when exact identity is required.
