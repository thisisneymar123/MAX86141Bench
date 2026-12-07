# Local extensions to the vendored MAX86141 driver

Upstream baseline: [MAX86141-Arduino](https://github.com/thisisneymar123/MAX86141-Arduino), commit
`20dae5f36ca0be785b5f72fd16540e117f8d9378` (upstream metadata version 1.0.0).
The original [MIT license](<LICENSE>) is retained without changes.

## 2026-12-07: opt-in shared transport and bounded FIFO service

The local [header](<src/MAX86141.h>) and [implementation](<src/MAX86141.cpp>) add:

- `beginOnSharedBus(bool resetDevice = true)`: identity and optional reset on a
  caller-initialized SPI bus, without `SPI.begin/end` or `pinMode`. The caller
  configures this CS as OUTPUT/HIGH, keeps all other CS inactive, manages power,
  and serializes access. A failed shared re-probe invalidates earlier success.
- `readFIFOLimited(FifoItem *, size_t capacity, FifoReadResult &)`: one counter
  snapshot and at most one burst of `min(available, capacity)` words. Requires a
  non-null destination and capacity 1..128. It preserves unread FIFO words and
  reports overflow/invalid counts without consuming data.

Existing `begin()` keeps ownership-style GPIO/SPI initialization. Existing
`readFIFO()` keeps its all-or-nothing `BufferTooSmall` contract, including its
original empty-FIFO/null/zero-capacity behavior. Common identity/reset and FIFO
byte-decoding code is factored into private helpers; no configuration defaults,
register definitions, optical value/tag decoding, or existing error codes change.
Backward compatibility is source/API behavior, not a claim of byte-identical
firmware binaries.

The upstream metadata version is deliberately retained; consumers must identify
this local extension by provenance and source hashes, not by version 1.0.0 alone.
Do not describe these patched source files as unmodified upstream blobs.

See the [joint-acquisition notes](<../../docs/joint-acquisition.md>) for the
12-07 mainboard/U8/power-map warning and scheduling limitations. The default
MAX86141Bench firmware still targets the old TCA9555 mainboard and must not be
flashed to the new board as a result of adding these library APIs.

The [native driver boundary tests](<../../tests/test_driver_shared_boundary.py>)
compile this implementation against transaction-logging mocks. The original
runner/native/host regressions remain separate; no hardware or medical-safety
validation is implied.
