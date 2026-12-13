# PP2xTP2 (hugypufy's two-stage pipeline)

- Upstream: hugypufy/radiance, branch `pp2xtp2`, https://codeberg.org/hugypufy/radiance (Apache-2.0, a
  fork of radiance).
- Base: `78b84570` (on Radiance v2.6.0). Ported for Brilliance 0.4.2, keeping hugypufy's authorship on the
  port's commits; Brilliance added the Flash-Next stages afterwards.
- Picks on top of the base (2026-12-12, v2026.12.x lane A1), keptn42's two core patches as they
  reached hugypufy's branch, ported by hand (the branch moved to v2.9.0 and our files had diverged, so
  neither applied as a patch); the new lines carry `PP2XTP2: hugypufy`:
  - `c91e71c1` "raise PipeTokens::kDraft to 16 and relay serial drafters". Taken: `kDraft` 16,
    `Header::draft` and its layout check (`core/pipe_tokens.h`), `Engine::pipe_is_first_stage()`, and
    stage 0 skipping local draft coupling, block/traversal verify and adaptive depth
    (`declare_sampler`, `build_ctx`, `step_state_init`, `depth_rule_setup`). Not taken, already
    covered: the serial-drafter relay in `Engine::pipe_draft_step`. Brilliance's own `b2a6caa41`
    relays whatever chain the scheduler published (`Scheduler::copy_draft_chain`), serial or block,
    and refuses a chain longer than `kDraft` just as upstream's new check does. The `arch_fakes.h`
    stubs were already ours. Upstream's `sched_test` case (a POSIX file path) is
    `pipe_link_test`'s `the_token_relay_carries_15_block_drafts_...` on the Windows section.
  - `f66eebb3` "keep batch split enabled on stage 0 with stage-1 draft head". Taken whole:
    `Config::pipe_remote_drafter`, the probe in `Engine::serve`, the scheduler's lookup gate and
    `pipelining_`, with its `sched_test` case. In Brilliance it is a no-op for the shipped profiles:
    `qwen4exp_fp8` declares the drafter on both stages, so stage 0's program has a draft depth and
    the probe never runs. It matters for an architecture that leaves the drafter to the last stage,
    as upstream's prototype does.
  - Skipped: `6c6d8187` (`layer_hi = -1` read literally as "no layer"). Brilliance's own fix of the
    same bug has been in `arch/qwen4exp_fp8/qwen4exp_fp8.cpp` since the port (the owned-layer loop
    reads `layer_hi < 0` as the whole model). `342259a` (the v2.9.0 merge) and `5872a10f` (TODO.md)
    carry nothing for us: our engine is already on v2.9.0.
  - What the layout change means on Windows: `PipeTokens::Out` grows from 44 to 76 bytes, so the
    token section (`Local\Brilliance-pipe-<job>-tok`) grows from about 0.72 to 1.25 MB. It is sized
    from `sizeof(Header)`, `sizeof(Rec)` and `sizeof(Plan)`. No constant or `static_assert`
    depends on it, and the proxy and launcher never read it. Both stages must run the same build, as
    before: `serve-pipe.ps1` starts both from one `radiance.exe`, and a stage built before this pick
    is refused at open ("holds another layout"). That refusal works one way only: an old build
    reading a new section checks just magic, ring and max.
- Newest upstream seen (2026-12-12): `5872a10f`. Everything on the branch up to it is either taken
  or covered.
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
| `core/engine.cpp`, `core/engine.h`, `core/engine_bringup.cpp`, `core/engine_draft.cpp` | hugypufy (relay, mirror, sibling steps, `pipe_role`, keptn42's `pipe_is_first_stage` and stage-0 draft skips, `pipe_remote_drafter` probe) and Brilliance (watch, refusals, states) | 26, 6, 3, 2 |
| `core/pipe_tokens.h` | hugypufy, whole file (keptn42's `kDraft` 16 and `Header::draft` from `c91e71c1`) | 1 |
| `core/sched/scheduler.cpp`, `scheduler.h`, `batch.h`, `mem_iface.h`, `core/rad_core.h` (`Config::pipe_remote_drafter`) | hugypufy (the batch split, keptn42's remote-drafter gate); Brilliance (draft chains) | 48, 7, 2, 2, 1 |
| `core/mem/prefix.cpp`, `prefix.h` | hugypufy | 2, 1 |
| `core/runtime/issue.cpp` | hugypufy | 3 |
| `core/server/bridges.h` (upstream's `core/server/adapters.h`, split by Radiance 2.8) | hugypufy (park and unpark), Brilliance (prep) | 7 |
| `arch/common/rad_pipe_relay.h` | hugypufy, whole file, at upstream's path | 1 |
| `arch/qwen4exp_fp8/qwen4exp_fp8.cpp` | hugypufy (stages, row hand-off), Brilliance | 17 |
| `arch/common/rad_pipe_link.h` | Brilliance, whole file (named sections, ABORT word, doorbells, bounded waits) | 1 |
| `core/pipe_link.cpp`, `arch/qwen4exp_fp8/pipe_link_impl.cpp` | Brilliance (each the OS half of rad_pipe_link.h) | 1, 1 |
| `abi/rad_device.h` (`rad_dev_map_shared`), `core/device/device.h`, `core/device/dispatch.cpp`, `win/device/hipnative.cpp` | Brilliance (the rows section registered with HIP) | 1, 1, 1, 2 |
| `arch/qwen4exp_fp8/CMakeLists.txt` | Brilliance (pipe_link_impl.cpp) | none (CMake) |
| `tests/pipe_link_test.cpp`, `tests/sched_test.cpp` (pipeline cases), `tests/arch_fakes.h` | Brilliance and hugypufy (keptn42's 16-draft and remote-drafter cases) | none (tests) |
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
