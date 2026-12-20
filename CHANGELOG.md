# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project aims to follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) once it leaves alpha.

## [Unreleased]

## [0.1.1] - 2026-12-21

First release that carries the virtual lab (the Qibolab driver, `qcss.client`, and the Qibocal technician path). The
`v0.1.0` tag predates all of it, so `qcss_qibolab` could not import `qcss.client` against that tag
(Quark-Quantum/quark-QCSS#12). The driver and dashboard now require `qcss>=0.1.1`.

QCSS becomes a virtual lab: Quark reaches it exactly as it reaches a lab, through Qibolab, and
cannot tell it is a simulator.

### Added

* A ZCU111 QICK board, experimental: profiles `qick_zcu111_4q` and `qick_zcu111_5q`, firmware descriptions
  `zcu111_v1_5q` and `zcu111_v2_5q`. No number in them has been checked against a real ZCU111 bitstream.
* QCSS Explorer (`integrations/qcss_dashboard`): an operator dashboard that explains, visualizes and configures
  every layer (profile, device, calibration, job, chassis), with an embedded virtual lab, a sandbox that runs jobs
  through QCSS's own pipeline, admin and lab-bench views, and a registry that documents every config field.
  See `integrations/qcss_dashboard/README.md`.
* `qcss-qibolab`: a Qibolab `Controller` for QCSS instruments, and the platform `qcss_qblox_5q`.
* A Qibosoq-compatible board face (`qcss serve --board-listen`) and the platform `qcss_rfsoc_5q`,
  which uses Qibolab's own unmodified RFSoC driver. Only the board address differs from a lab's platform.
* The virtual technician, `qcss technician run|request`. It runs the real Qibocal on a schedule and on
  request, and installs each calibration atomically. The runcards are `quick`, `full` and `cz`.
* The admin channel, `qcss admin ...`, on its own address and token. It covers:
  * scenarios: kill or revive a qubit, drift step, TLS collision, burst, freeze;
  * modes: time scale, deterministic, physics tier;
  * the chip's true state, and job inspection;
  * instrument faults: hang, drop, reboot, slow upload.
* The chip's state persists across chassis restarts (`--state-dir`, plain JSON), and downtime
  counts as lab time.
* Wall-clock pacing (`--time-scale`): the chip drifts while idle, and jobs take instrument time.
* Client-resolved sweep points (`Job.program_points`). `ChannelInfo.lo_frequency_hz`. Readout-frame
  frequencies set each point's probe frequency.
* A native QICK face (`qcss serve --qick-ns host:port`, extra `qick`): a `QickSoc` stand-in served over
  Pyro4 as `qick.pyro.start_server` serves a real board. Unmodified `qick` programs run against the chip
  (tProc v1 averager and v2 asm, firmware `zcu216_v2_5q` or `zcu216_v1_5q`), with generators, readouts,
  decimated acquisition, feedback and optional loopback cables (`--qick-loopback GEN:RO`).
* `qick_zcu216_5q` profile.
* Acceptance harness standing in for Quark's Qibolab adapter, and an indistinguishability scan.
* Acceptance checks through Qibolab, ported from the `quark_qcss` conformance run: x reads 1, idle
  reads 0, sx·sx reads 1 and sx·rz(π)·sx reads 0, simultaneous x on two qubits, non-native gates
  refused, a stable calibration set, a killed qubit collapsing its outcomes, and a reboot failing one
  call before the next job runs.

### Changed

* **Breaking:** `qcss serve` now behaves like a lab chassis by default:
  * entropy seeds (`--seed` is optional), and `random_seed` is honoured only with `--deterministic`;
  * the operator picks the tier (`--tier`, default auto);
  * no tier or fidelity in `JobStatus`, and no reflection unless `--debug-reflection`;
  * a generic message for internal failures (the details are on the admin channel).
* `qblox_cluster_5q` is wired as a lab wires a cluster: one drive and flux line and sequencer per
  qubit, and five readout sequencers on one feedline.
* AUTO routing prefers exact T1B up to 26 qubits. T1A (Pauli-twirled) is used only for scale, or
  on request.
* `transmon_5q` sits at a realistic T_eff of 60 mK (1.7 % residual excitation).

### Fixed

* The capture-memory guard priced every acquisition at the readout's 6000-shot calibration batch, so a long trace of
  a played tone was refused even for one shot. A played tone is now priced by the job's own shots.
* The Explorer bridge's GET `/api/views/chip` and `/api/views/readout` skipped the bounds their POST twins apply
  (`hours=1e9` simulated a billion hours of drift). They now share the POST handlers, so out-of-range values are a 400.
  The sandbox counts a sweep's points before planning, so a million-point sweep is refused without being compiled.
* The Explorer refuses requests for unknown `Host` names (DNS rebinding) and cross-origin mutations and WebSocket
  upgrades, bounds request sizes, answers 503 when the sandbox is busy, merges calibration edits over the qubit's full
  calibration (QCSS replaces a written qubit wholesale), and keeps the running chassis if a restart fails.
* `qcss serve` validates its flags (`--qick-loopback`, `--qick-ns`, the bind addresses) before checking that Pyro4 is
  installed, so a typo is no longer reported as "install Pyro4".
* CI installs the `qick` extra and the `qick==0.2.370` client, so the QICK face's tests run there instead of
  skipping; the GitHub actions moved to v7 and Dependabot watches the Explorer's npm packages.
* The board face could be made to buffer an unbounded request or to build an unbounded sweep, and
  a client that stalled mid-request held its connection forever. It now refuses requests over 16 MiB
  unread, drops a client that takes more than 30 s to send, and refuses sweeps beyond 2^18
  points x elements, answering with the board's own resource error.
* Two clients could race a calibration upload against a job. The Qibolab driver now pins each job
  to the settings its own `play` uploaded (`expected_calibration_epoch`).
* A chassis now runs one job at a time, as one chip does.
* The chip state is guarded by a lock: concurrent readers advance it once, and admin scenarios first
  bring the chip to the current lab time, so an injected burst hits now.
* Overlapping pulses are judged only on qubits that are driven or flux-tuned, so parallel circuits on
  five qubits are no longer refused.
* Routing refusals on the lab link name no tier or engine class (`INSTRUMENT_RESOURCES`).
* The technician's shift no longer blocks on a malformed or failing request (it moves to `failed/`),
  runs every requested scope, and backs off a failing runcard.
* An admin channel beside a tokened lab link must have its own, different token.
* The acceptance harness evaluates OpenQASM angle expressions (`pi`, `tau`, `-pi/2`, ...).
* Gate tiers lifted overlapping pulses separately, so a flux shift under a drive was ignored. Such
  jobs now run at pulse level, or are refused.
* Gate tiers dropped leakage, so CZ chevrons were invisible. Leaky jobs now run at T2.
* T1B ignored temperature. It now uses generalized amplitude damping and a thermal start.
* A stale calibration epoch at execution start now ends the job `REJECTED` (`CALIBRATION_EPOCH`).
* Every chunk of a job now uses the calibration uploaded at its start.
* The lab clock now advances between jobs.
* The planning dry run no longer simulates readout.
* Repeated flux pulses are lifted once per chunk, with an exact frame shift.
* The technician installs a calibration set whole: if a file cannot be replaced (on Windows, a reader
  holding it open is enough), the files already replaced are rolled back. It also refuses fits that no
  instrument could play (amplitude beyond full scale, non-positive duration or frequency).
* A dropped board connection is now a TCP reset (`ConnectionResetError` in the qibosoq client), as a
  rebooting board gives, not an empty reply.
* `qcss serve --board-listen` refuses anything but TCP `host:port` before starting, since the qibosoq
  client connects over TCP only.
* A job whose simulation runs slower than real time no longer winds the lab clock back: the chip ages
  by the wall time that passed.
* T1B thermalises a warm qubit exactly once it has idled 20 T1, so a killed qubit (very short T1) no
  longer costs a step per T1/10 of idle.
* CI type-checks against the lab stack (Qibolab, Qibocal) and runs the virtual-lab tests in their own
  job; `cryptography` is a dev dependency, so the TLS tests run and pyright is clean.
* Every CZ through Qibolab was refused, and so was a same-tick `rz` on two coupled qubits or on one qubit
  twice. A virtual Z counted as an NCO update on the generators of cross-resonance channels the program
  never played, and same-tick virtual Zs of one frame were two updates. Both are fixed: the validator
  charges only cross-resonance channels in use, and the Qibolab driver merges same-tick virtual Zs
  (quark-QCSS #7).
* The platforms ship a `calibration.json` with an entry per qubit and pair: frequencies and the flux
  coefficients the CZ chevron starts from. `scripts/make_platform_parameters.py --calibration-only` writes
  it. Before this, Qibocal dropped T1, T2, RB and spectroscopy results, and the CZ runcard crashed on its
  first pair (quark-QCSS #8, #10).
* `cz.yml` measures each qubit's flux response before the chevron, and the CZ fidelity after it
  (2Q RB with interleaved CZ) (quark-QCSS #10).
* The technician counts a run that changed nothing as failed, and does not install it (quark-QCSS #9).
  It refuses a run that turns a number into null (Qibolab's JSON for a failed fit's NaN). It used to
  install a CZ with a null amplitude and duration (quark-QCSS #15).
* `qcss technician run --timeout` sets how long one runcard may run. It was fixed at 3600 s, so the CZ
  runcard always failed (quark-QCSS #13).
* A refusal with hundreds of violations reached the client as `RESOURCE_EXHAUSTED: Stream removed`. The
  server now keeps the details under gRPC's 8 KiB metadata limit and ends them with a count of the rest,
  and the client falls back to the status code and message if the details cannot be decoded (quark-QCSS #11).
* The `qibocal` extra keeps qibo below 0.3.7, which moved a module Qibocal 0.2.6 imports.
* A requested T0 is refused when a pulse cannot be lifted to a gate.
* `serve()` and `serve_admin()` refuse a network bind without TLS and a token, as the CLI already did
  (`insecure=True`, or `ChassisConfig.insecure`, allows it).
* `qcss serve --seed` refuses a negative number. Long waveforms are no longer kept in the lifter's cache.
* The Explorer sends `Content-Security-Policy` (no framing), `nosniff` and `no-referrer` headers.

### Known limitations

* The Qibolab driver pins protobuf 5.x (`grpcio-tools` 1.71). Installed into an environment with
  protobuf 7, as Quark's is, it downgrades protobuf. Install it in its own environment (quark-QCSS #14).

### Deprecated

* `integrations/quark_qcss`, the Quark-side gRPC driver. Quark reaches QCSS through Qibolab now. It
  will be removed in the next release.

## [0.1.0] - 2026-10-19

First public release.

### Added

* `qcss.v1` gRPC contract (`SubmitJob`, `GetJobStatus`, `CancelJob`, `StreamResults`,
  `GetCalibration`, `UpdateCalibration`, `DescribeDevice`) with rich error details, health checking
  and server reflection.
* Compiler and hardware-rule validator driven by sourced vendor profiles (Qblox, Zurich Instruments,
  QICK, and a noise-free test profile); every violation is reported with its proto field path.
* Integer-tick discrete-event shot executor with feedback latency, time of flight and equal-duration
  branch rules.
* Four physics tiers behind one engine protocol: T0 surrogate, T1a Stim (Pauli-twirled), T1b exact
  amplitude-damping statevector, T2 multi-qutrit Lindblad. Automatic routing that refuses rather than
  downgrades.
* Stateful signal chain (IQ mixer impairments, LO leakage, flux-line response and predistortion) and
  physical dispersive readout with discriminators.
* Slow device dynamics on a virtual lab clock: T1 drift, TLS defects, 1/f flux noise, cosmic-ray bursts.
* Epoch-versioned calibration store with compare-and-swap updates.
* Seeded, worker-count-independent reproducibility (fixed 1024-shot chunks, keyed random streams).
* `qcss` command line: `validate`, `run`, `serve`, `profile`, `device`.
* Test suite of 172 tests: unit, analytic physics oracles, cross-tier agreement and gRPC integration.
* Continuous integration for Linux and Windows on Python 3.12 and 3.13.

### Known limitations

* No T3 (quantum trajectories) engine; T2 is limited to 4 qutrits.
* Vendor adapters (Qibolab, Qblox face, QCoDeS) are not built.
* The gRPC server has no authentication or TLS.

[Unreleased]: https://github.com/PratulDeshpande/qcss/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/PratulDeshpande/qcss/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/PratulDeshpande/qcss/releases/tag/v0.1.0
