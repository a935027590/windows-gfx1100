# PP2xTP2 (hugypufy's two-stage pipeline)

- Upstream: hugypufy/radiance, branch `pp2xtp2`, https://codeberg.org/hugypufy/radiance (Apache-2.0, a
  fork of radiance).
- Base: `78b84570` (on Radiance v2.6.0). Ported for Brilliance 0.4.2, keeping hugypufy's authorship on the
  port's commits; Brilliance added the Flash-Next stages afterwards.
- Newest upstream seen (2026-12-12): `5872a10f` on Radiance v2.9.0, with keptn42's two core patches
  (`PipeTokens::kDraft` 8 to 16 with the serial-drafter relay; `Config::pipe_remote_drafter`) and a
  stock-path fix (`layer_hi = -1`); not merged.
- Update steps: win/PLUGINS.md section 7 (and 2.4).
- User docs: REFERENCE.md (`tools\serve-pipe.ps1`) and win/SUPPORT.md (the pipeline profiles).

## Why this folder holds no code

PP2xTP2 is an engine fork, not a plugin: it changes the engine, the scheduler and the device layer,
which no Radiance plugin type can carry. Its code stays at hugypufy's own paths, so each update is a
three-way merge of the files below. This folder holds only this record.

## Finding the code: `PP2XTP2` tags

Every block of the port in a shared file carries a `PP2XTP2` tag, so one grep finds them:

    git grep -n PP2XTP2 -- core arch abi win/device

- `// PP2XTP2: hugypufy` or `// PP2XTP2: Brilliance` at the end of the block's first code line, or
  `/* PP2XTP2 (<origin>): ... */` inside a comment already on that line. Origin: hugypufy for lines from
  hugypufy's port, Brilliance for the Windows changes and later fixes.
- Whole files carry `PP2XTP2 (<origin>), whole file` in their first comment line.
- The tags only ever end a line or sit inside a comment: no line was added, so `__LINE__` and every
  line number are unchanged. Tags were placed from `git blame` of the port's commits (2026-12-12); a
  block rewritten since by other work, or one with no safe line, may lack one.

## Three-way merge list

| File | Origin | Tags |
|---|---|---|
| `core/engine.cpp`, `core/engine.h`, `core/engine_bringup.cpp` | hugypufy (relay, mirror, sibling steps, `pipe_role`) and Brilliance (watch, refusals, states) | 22, 5, 2 |
| `core/pipe_tokens.h` | hugypufy, whole file | 1 |
| `core/sched/scheduler.cpp`, `scheduler.h`, `batch.h`, `mem_iface.h` | hugypufy (the batch split); Brilliance (draft chains) | 47, 7, 2, 2 |
| `core/mem/prefix.cpp`, `prefix.h` | hugypufy | 2, 1 |
| `core/runtime/issue.cpp` | hugypufy | 3 |
| `core/server/bridges.h` (upstream's `core/server/adapters.h`, split by Radiance 2.8) | hugypufy (park and unpark), Brilliance (prep) | 7 |
| `arch/common/rad_pipe_relay.h` | hugypufy, whole file, at upstream's path | 1 |
| `arch/qwen4exp_fp8/qwen4exp_fp8.cpp` | hugypufy (stages, row hand-off), Brilliance | 17 |
| `arch/common/rad_pipe_link.h` | Brilliance, whole file (named sections, ABORT word, doorbells, bounded waits) | 1 |
| `core/pipe_link.cpp`, `arch/qwen4exp_fp8/pipe_link_impl.cpp` | Brilliance (each the OS half of rad_pipe_link.h) | 1, 1 |
| `abi/rad_device.h` (`rad_dev_map_shared`), `core/device/device.h`, `core/device/dispatch.cpp`, `win/device/hipnative.cpp` | Brilliance (the rows section registered with HIP) | 1, 1, 1, 2 |
| `arch/qwen4exp_fp8/CMakeLists.txt` | Brilliance (pipe_link_impl.cpp) | none (CMake) |
| `tests/pipe_link_test.cpp`, `tests/sched_test.cpp` (pipeline cases), `tests/arch_fakes.h` | Brilliance and hugypufy | none (tests) |
| `win/tools/serve-pipe.ps1`, `win/tools/pipe_proxy.py`, `win/tests/pipe_proxy_test.py` | Brilliance (launcher, proxy) | none |
| `win/profiles/experimental/*pp2tp2*.yaml` | Brilliance | none |

## Windows changes, in short

- Named pagefile-backed sections (`Local\Brilliance-pipe-<job>-{ctl,rows,tok}`) in place of `/dev/shm`.
- The rows section is registered with HIP through the additive export `rad_dev_map_shared`.
- A short spin, then auto-reset doorbells, in place of 30 µs sleeps.
- An ABORT word, process and heartbeat checks, and bounded mirror waits (`RADIANCE_PIPE_WAIT_S`).
- Refusals before anything loads: PPC-1, `--chunk-slices`, a stage count other than 2, a pipeline
  profile without a stage.
- The proxy and launcher (`tools\pipe_proxy.py`, `tools\serve-pipe.ps1` in the package).
