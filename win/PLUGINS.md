# Brilliance's plugin projects

How Brilliance keeps the plugin projects it takes from other repositories, how the engine finds and
chooses plugins, and how to update a project from its upstream. Section 6 is the short guide for users;
the package carries it as SUPPORT.md's "Plugins" section.

**The rule:** keep each plugin project's plugins as separate plugins, with the upstream's names and
layout, so a new upstream release can be taken in as a near drop-in. Shared libraries (libr4d,
libgeneric, libref, libavx, core, abi) change only where a plugin truly needs it, and each such change is
listed with its reason in the project's `UPSTREAM.md`.

**Brilliance has five plugin projects:**

| # | Project | Upstream | What Brilliance has | In the source |
|---|---|---|---|---|
| 1 | radiance-ktq (keptn42) | https://codeberg.org/keptn42/radiance-ktq | the `ktqi` kernels and the `qwen4_ktq` and `bailing_ktq` architecture plugins | `plugin/ktq` |
| 2 | RadianceErnie55 (Code000) | https://github.com/Code000-211/RadianceErnie55 | ERNIE-5.5's kernel library, `libr4d_ernie55`, in a plugin home of its own | `plugin/ernie55` |
| 3 | Radiance-Looper (adamczhang) | https://github.com/adamczhang/Radiance-Looper | the Looper's plugin home, `share\radiance-looper` | `plugin/looper` |
| 4 | PP2xTP2 (hugypufy) | https://codeberg.org/hugypufy/radiance, branch `pp2xtp2` | the experimental two-stage pipeline, in the engine at upstream's paths | `plugin/pp2xtp2` (the record) |
| 5 | GPU-RAID0 (adamczhang) | https://github.com/adamczhang/GPU-RAID0 | nothing shipped: a record of the project | `plugin/gpu-raid0` (the record) |

Everything else Brilliance took from forks and pull requests (Hy4-Flash, DeepSeek-V4.1, GLM, SpecHub and
upstream fixes) is part of the base engine and tracks upstream Radiance (section 3).

## 1. How Radiance finds plugins

- **Plugin homes.** The engine reads a radiance-home path: `RADIANCE_HOME` or `--radiance-home`, several
  homes separated by `;` on Windows (`core/build/startup.cpp`, `rad_home_dirs`). Each home may have
  `kernels\`, `architectures\` and `quantizers\`. The package's own home is `share\radiance`.
- **Shadowing.** A plugin file name an earlier home already supplied is shadowed: the earlier one is
  loaded and the later one is not (`core/plugin/loader.cpp`, `load_dirs`; the log line "plugin X is
  shadowed by Y, which comes first on the search path"). The name compared is the file's stem without
  `lib` and `.dll`.
- **Kernel ranking.** `--kernels`, `RADIANCE_KERNELS` or a profile's `server.kernels:` line ranks the
  kernel libraries; a library on the path that the list doesn't name is left out (logged). With no list,
  libraries load in file-name order, and the first one with a row for an op serves it.
- **Architecture choice.** An architecture plugin is chosen by its claim, `(arch_id, quant)`. A claim with
  `RAD_ARCH_CLAIM_NO_IMPORTS` serves only containers already written for it.
- **ABI.** A plugin must report exactly `RAD_ABI_VERSION` (50, `abi/rad_abi.h`) or it is refused. The
  layout table is checked too, so two layouts under one number are refused.
- **One set a process.** The plugin set loads once, before the first engine starts, and every model in
  the process shares it.
- **Windows.** A plugin is a `.dll` that imports the host ABI from `brilliance_host.dll`, bound to the
  running executable by a delay-load hook (`win/cmake/rad_delayload_hook.cpp`). A Linux `.so` never loads.
- **Collectives live in libr4d.** Core looks up `libr4d.dll` by name for the all-reduce gates, the host
  mailbox and its fault records (`core/engine_ppc.cpp`, `win/device/coll_trace.cpp`,
  `win/device/hipnative.cpp`, `core/engine_bringup.cpp`). A plugin's all-reduce rows therefore stay out
  of its Windows build, and libr4d serves the collectives for every model.

**A plugin home of its own.** A plugin whose file name matches a stock plugin (the Looper's
`qwen4exp_fp8.dll`), or a kernel library that would otherwise load for every model, ships in its own home,
`share\radiance-<project>`. `serve.ps1` puts that home first on the radiance-home path only for a profile
that asks for it, so every other server loads exactly the stock plugins.

## 2. The five plugin projects

### 2.1 radiance-ktq (keptn42)

- **What it is.** An out-of-tree plugin pack for stock Radiance on gfx1201: KTQ (Knapsack Trellis Quant,
  the successor of EXL3-V3) kernels, a quantiser importer, architecture plugins, and "delta" kernel
  libraries that add only ops stock libr4d lacks. Apache-2.0, plus exllamav3's MIT for the trellis decode.
- **Upstream's layout:** `plugins/<name>/` for each plugin; `common/ktqimport/` (wire format and C99
  reference decoder), `common/ktq_arch/` (shared architecture blocks), `common/tests/`,
  `common/r4d_chain.h`; a root `CMakeLists.txt`; `radiance-target.json` (the Radiance version and ABI).
  Upstream's releases are Linux builds, so Brilliance builds from source.
- **Brilliance's layout:** `plugin/ktq/` mirrors upstream's tree one to one: `plugins/ktqi/`,
  `plugins/qwen4_ktq/`, `plugins/bailing_ktq/`, `common/ktqimport/`, `common/ktq_arch/` and
  `common/tests/`. Brilliance's `plugin/ktq/CMakeLists.txt` stands in for upstream's root
  `CMakeLists.txt`. The packaged names are upstream's: `share\radiance\kernels\ktqi.dll`,
  `architectures\qwen4_ktq.dll` and `bailing_ktq.dll`.
- **Taken and not taken.** `ktqi`, `qwen4_ktq` and `bailing_ktq` are taken. Upstream's other architecture
  plugins, its quantiser and its delta kernel libraries are not taken; `plugin/ktq/UPSTREAM.md` records what
  was left out and why. keptn's PP2xTP2 relay (`common/ktq_arch/rad_pipe_relay.h`, POSIX shared memory) is
  built off on Windows (`KTQ_ENABLE_PP2XTP2=OFF`), so the KTQ plugins refuse `RADIANCE_PIPE_STAGE` there.
- **Shared code, with reasons:**
  - `arch/common/rad_block_moe_q.h` serves KTQ routed experts in Brilliance's own architectures. It
    includes `plugin/ktq/common/ktqimport/include/ktqi_moe_abi.h` and
    `plugin/ktq/common/ktq_arch/ktqi_moe_bank.h`. Reason: the in-tree `arch/hyv4flash` serves keptn's
    Hy4-flash EXL3 containers itself, without upstream's `hyv4flash_ktq`, which is named `hyv4flash` and
    would shadow the stock Hy4 plugin for every Hy4 model in the process.
  - Nothing of radiance-ktq is in libr4d, libgeneric, libref, libavx, core or abi.

### 2.2 RadianceErnie55 (Code000)

- **What it is.** A fork of the whole engine, branched from Radiance 2.9.0's tree (ABI 50), with Code000's
  ERNIE-5.5 work and Pearcenator's pull requests: fused HCA and DSA kernels, WMMA prefill forms, a faster
  router, the coupled DSpark walk, a pipelined prefill, a per-layer scratch arena and
  `--draft-expert-placement vram`. Its one plugin is the kernel library `libr4d_ernie55`, which the fork
  builds from its own copy of libr4d with a row table of its own.
- **The base** (`plugin/ernie55/UPSTREAM.md`, "Upstream"): the fork's `main` at `872fcbaf` with the heads of
  pull requests #8, #10, #11 and #13 merged in that order. That merge is not a commit on GitHub; the file
  says how to recreate it. Pull requests #7, #9 and #12 are not taken.
- **Brilliance's layout** (`plugin/ernie55/`, the fork's own layout):
  - `libr4d/`: the ten fork files that differ from Brilliance's libr4d, as overrides (the HCA, DSA, MLA
    and DSpark-walk kernels, the latent attention WMMA header and the int8 GEMM);
  - `libr4d_ernie55/CMakeLists.txt`: at configure time it copies Brilliance's `libr4d/` into the build
    folder and lays `plugin/ernie55/libr4d/` over it, so every unit and include resolves as in the fork's
    single folder; it builds 23 of the fork's 33 units, leaving out the all-reduce and gather units;
  - `libr4d_ernie55/r4d_ernie55_rows.cpp`: the fork's row table with its 41 all-reduce rows blanked (line
    numbers kept);
  - `UPSTREAM.md`, with the file map and every change and its reason, and `merge_upstream.py`, which
    three-way merges a newer fork commit (section 7).
  - Brilliance's own `libr4d/` is unchanged by the port. The architecture (`arch/ernie55`) and the other
    shared files the fork changed stay at the fork's paths, each a three-way merge listed in the file map.
- **What ships:** the library builds into `<build>/radiance_home_ernie55` and ships as
  `share\radiance-ernie55\kernels\libr4d_ernie55.dll`, a plugin home of its own (the Looper's pattern,
  section 1). The ERNIE-5.5 profiles name it first (`kernels: libr4d_ernie55,libr4d`; the u21 profile adds
  `spechub`), and `serve.ps1` puts that home first only for a profile whose `kernels:` line names
  `libr4d_ernie55`. Stock `libr4d.dll` still serves ERNIE's collectives, because core finds them by that
  DLL's name; no other model loads the ERNIE library. Because a plugin set is one a process, the ERNIE
  profiles run as their own server, not in the Sandbox.
- **Deviations from the fork, with reasons:**
  - the all-reduce units and rows are left out of `libr4d_ernie55` (section 1, collectives);
  - the fork's wire-changing all-reduce codecs are not ported: they write peers directly and bypass
    Brilliance's acknowledged resend exchange over the host mailbox;
  - the next-layer expert prefetch stream is not ported: Windows' HIP backend has no stream for it;
  - the pipelined prefill (`RADIANCE_ERNIE_PIPE=1`) and the WMMA form of `mla_project`
    (`RADIANCE_MLA_PROJECT_WMMA=1`) are opt-ins, since they change bits;
  - the fork's speed edits to shared libr4d kernels are not taken, so other models' kernels stay as they
    were;
  - a fix of Brilliance's own keeps a multi-pass MoE layer's input live under the per-layer arena.
  The full list is in `UPSTREAM.md` and in `win/SUPPORT.md`, "ERNIE-5.5: the RadianceErnie55 port".

### 2.3 Radiance-Looper (adamczhang)

- **What it is.** A Radiance 2.9 fork (ABI 51) with two looper modes: alesha-pro's recurrent two-pass
  adapter on Qwen3.8-Flash-Next and 0xBakeer's HC-Cascade v4.0 on Qwen4-35B-A3B (`docs/LOOP.md`,
  `docs/HC-CASCADE.md`).
- **Upstream's layout:** `plugin/loopk/` (kernels), `arch/qwen4exp_fp8/loop/` (the loop code, included by
  `qwen4exp_fp8.cpp`), `arch/common/rad_loop_hook.h`, and hook sites in the shared MoE, attention and
  Gated DeltaNet blocks.
- **Brilliance's layout:** a separate plugin home, built by `plugin/looper/CMakeLists.txt` into
  `radiance_home_looper` and packaged as `share\radiance-looper`:
  - `architectures\qwen4exp_fp8.dll`: the stock source built with `RAD_QWEN4EXP_LOOP=1 RAD_LOOP_HOOKS=1`.
    Its file name shadows the stock `qwen4exp_fp8.dll`.
  - `kernels\loopk.dll`: `plugin/looper/loopk` (upstream's `plugin/loopk`).
  - `win/serve.ps1` puts the Looper home first for a profile with any `looper-*` option, and refuses such
    a profile if the home is missing.
- **Deviations from the fork, with reasons:**
  - ABI stays 50. The fork's ABI 51 `RadBatch` field became two additive host functions,
    `abi/rad_reasoning_rows.h`. Reason: the stock plugins and the ABI layout table stay unchanged.
  - The hooks compile to nothing outside the Looper build (`RAD_LOOP(...)` macros, and two guarded
    includes on lines that were blank). Reason: the stock plugin stays byte for byte the stock source;
    the tests `loop_stock_source`, `loop_graph_fingerprint` and `loop_stock_home` hold it there.
  - `arch/qwen4exp_fp8/loop/` and `rad_loop_hook.h` stay at the fork's paths, since the stock
    `qwen4exp_fp8.cpp` includes them on every build.

### 2.4 PP2xTP2 (hugypufy)

- **What it is.** A two-stage pipeline: two TP2 processes on two card pairs, one copy of the weights,
  rows handed forward through shared memory, tokens back, and a proxy in front. It is an engine fork, not
  a plugin: it changes the engine, the scheduler and the device layer, which no Radiance plugin type can
  carry.
- **In Brilliance.** The code stays at hugypufy's own paths in core and arch, and every block of it in a
  shared file carries a `PP2XTP2` comment tag (`git grep -n PP2XTP2 -- core arch abi win/device`).
  `plugin/pp2xtp2/UPSTREAM.md` holds the base commit, the three-way merge list and the Windows changes.
  The launcher and proxy ship as `tools\serve-pipe.ps1` and `tools\pipe_proxy.py`.
- keptn42's radiance-ktq also carries the pipeline in its architecture plugins
  (`common/ktq_arch/rad_pipe_relay.h`); it still needs hugypufy's core for live serving.

### 2.5 GPU-RAID0 (adamczhang)

- **What it is.** A Python router that serves a single-card (TP1) Radiance model as side-by-side replicas
  behind one OpenAI-compatible API. Its README calls it "an out-of-tree companion to Radiance, not a
  Radiance engine plugin". Apache-2.0. Its CLI is Linux-only (systemd user services, `/sys/class/kfd`).
- **In Brilliance:** nothing is vendored, built, packaged or launched. `plugin/gpu-raid0/UPSTREAM.md`
  records the project; the folder has no `CMakeLists.txt`, so CMake and `tests/oot_plugins.sh` don't see
  it. The only other mention is `docs/HC-CASCADE.md`, where the Looper's benchmark used GPU-RAID0
  replicas on Linux.

## 3. Base engine, not plugins

These came from forks or upstream pull requests and now track upstream Radiance:

- **Hy4-Flash.** First ported from Code000's RadianceHy4Flash; upstream Radiance took Hy4-Flash in-tree at
  v2.7.0 (`arch/hyv4flash`, libr4d), and Brilliance follows upstream's. It serves keptn's Hy4-flash EXL3
  containers through the KTQ expert path (section 2.1).
- **DeepSeek-V4.1.** Upstream's own `arch/deepseek41`.
- **GLM and SpecHub** (`plugin/glm`, `plugin/spechub`) are upstream Radiance's own in-tree plugins and
  stay at upstream's paths, beside the five project folders.
- **Upstream pull requests** that later landed in upstream tags are upstream's own files now.
- **Brilliance's own work in shared code:** libr4d's host-mailbox collectives (the acknowledged resend
  exchange, mailboxes for one process a card, fault records), process per card (`core/ppc/`,
  `core/engine_ppc.cpp`), the n-gram prefetch (`libavx/avx_ngram_pf.h`) and Mistral Medium 3.5
  (`arch/mistral3`).

## 4. The folder layout

One folder per plugin project under `plugin/`, each keeping the upstream's internal names and layout, each
with an `UPSTREAM.md`:

```
plugin/
  glm/            upstream Radiance's own
  spechub/        upstream Radiance's own
  ktq/            radiance-ktq, keptn42's layout
    CMakeLists.txt  stands in for keptn42's root CMakeLists.txt
    UPSTREAM.md
    LICENSE  NOTICE  LICENSES/
    plugins/ktqi/  plugins/qwen4_ktq/  plugins/bailing_ktq/
    common/ktqimport/  common/ktq_arch/  common/tests/
  ernie55/        RadianceErnie55's kernel library
    UPSTREAM.md  merge_upstream.py
    libr4d/          the ten fork files that differ from libr4d (overrides)
    libr4d_ernie55/  CMakeLists.txt (the overlay build)  r4d_ernie55_rows.cpp
  looper/         Radiance-Looper's plugin home
    CMakeLists.txt
    UPSTREAM.md
    loopk/
  pp2xtp2/        PP2xTP2: the record and merge list; the code is in core and arch, tagged PP2XTP2
    UPSTREAM.md
  gpu-raid0/      GPU-RAID0: the record only
    UPSTREAM.md
```

## 5. Rules for a new port

1. **One folder per plugin project:** `plugin/<project>/`, named for the project. Inside, the upstream's
   own paths and file names, unchanged.
2. **Plugin names are the upstream's.** The DLL stem decides shadowing and the `kernels:` list, so never
   rename one. A plugin whose name matches a stock plugin shadows it: ship it only in a home of its own
   (`share\radiance-<project>`), as the Looper does.
3. **`UPSTREAM.md` in every project folder:**
   - the URL, branch or tag, the full base commit, and its Radiance version and ABI;
   - the file map (upstream path -> path here);
   - files taken unchanged;
   - files Brilliance changed, one line each with the reason;
   - files not taken, and why;
   - the three-way merge list (every shared file the port touched);
   - the licence files kept (LICENSE, NOTICE, third-party texts).
4. **Own copies of shared files the fork changed.** Keep the fork's copy inside the plugin folder at its
   path and list it in `UPSTREAM.md`; don't edit the shared one to match. When a shared file must change
   (a hook, an additive export), keep it additive, guard it so the stock build compiles to the old text
   (the Looper's `RAD_LOOP` pattern), tag each hunk with the project's comment tag, and add a test that
   proves the stock build unchanged.
5. **Collectives stay in libr4d** (section 1). Peer-to-peer-only and AQL-chained paths are noted as inert
   on Windows.
6. **ABI.** Build against this tree's `abi/` at `RAD_ABI_VERSION` (50). A fork on another ABI is adapted
   with additive host functions (`abi/rad_reasoning_rows.h` is the pattern), never by changing the layout
   table. `abi_layout_test`, the loader's version check and the plugin's own claim tests must pass.
7. **Both RDNA4 chips.** Build device code for gfx1201 and gfx1200 (`rad_plugin_gpu_targets(<VAR>
   "^gfx12")` and `rad_add_plugin(... GPU_TARGETS ...)`, as `plugin/glm` and `plugin/looper/loopk` do).
   Host reference rows use `-ffp-contract=off`.
8. **Windows source fixes** go in `UPSTREAM.md`'s changed-file list: `long` to `long long` where Windows'
   LLP64 model needs it (`win/tools/llp64_sweep.py`), POSIX shims, enum narrowing.
9. **Packaging and checks.** The plugin lands in `share\radiance\<kind>\` or in its own home;
   `win/package.ps1` copies a separate home and `serve.ps1` knows when to put it first; device kernel
   libraries are audited by `win/tools/package_audit.py`; `tests/oot_plugins.sh` builds each CMake
   plugin out of tree; `shipped_plugins_test` covers it; `NOTICE` and `win/licenses/` carry its credits
   and licences.

## 6. Swapping plugins, for users

- **Plugins are chosen when the server starts.** To use a different plugin, stop the server and start it
  again. Nothing is swapped while it runs.
- **A plugin must match your Brilliance.** It must be a Windows `.dll` built for this Brilliance's plugin
  ABI (50) and for your card (gfx1201 or gfx1200). Linux `.so` files from other projects' releases don't
  work. The server refuses a plugin built for another ABI and names it.
- **One set of plugins per server.** Every model a server process loads uses the same plugins. Two models
  that need different builds of the same plugin need two servers. That is why the Looper's and ERNIE-5.5's
  profiles run as their own server and are left out of the Sandbox.
- **Where Brilliance looks.** It searches the plugin homes in `RADIANCE_HOME`, separated by `;`, in order.
  The package's own home is `share\radiance`. When two homes have a plugin with the same file name, the
  first one wins and the other is skipped (the log says which). The Looper's profiles put
  `share\radiance-looper` first, so its `qwen4exp_fp8.dll` is used in place of the stock one, and the
  ERNIE-5.5 profiles put `share\radiance-ernie55` first; `serve.ps1` does this for you.
- **Which kernel libraries are used.** A profile's `server.kernels:` line lists them in order (for example
  `kernels: libr4d,libref`). A library not on the list isn't loaded. With no line, all are loaded, in
  file-name order.
- **Checking what loaded.** Set `server.log: debug` in the profile (or start `radiance.exe` with `-v`).
  The log then has one line per plugin: `plugin <n>: <name> <version> (<path>) -- <kernels> kernels,
  <schemas> schemas, ..., <target>`. At the normal level it also says which plugins were shadowed, which
  declined this machine and which the `kernels:` list left out.

## 7. Updating a plugin from upstream

Each plugin project is updated from its own upstream, alongside an upstream Radiance update:

1. **Survey.** Fetch the upstream read-only. Note the new tag or head, its Radiance version and ABI
   (`radiance-target.json` for radiance-ktq), and diff it against `UPSTREAM.md`'s base commit, limited to
   the paths in the file map. List new and removed plugins.
2. **ABI check.** An upstream on ABI 50 merges directly. On another ABI, plan the additive adaptation first
   (section 5, rule 6).
3. **Take the files.** For each file taken unchanged, copy the upstream's new bytes over ours. For each
   file Brilliance changed, three-way merge with the old upstream file as the base:

   ```sh
   git merge-file ours.cpp base.cpp theirs.cpp
   ```

   For C++ that needed the LLP64 fixes, run `win/tools/llp64_sweep.py` over the old and new upstream
   files first, so the merge sees only real changes. For a project mirrored one to one (`plugin/ktq`'s
   `plugins` and `common`), `git diff old..new -- plugins common` applied with
   `git apply --directory=plugin/ktq -3` does the same. `plugin/ernie55/merge_upstream.py` does it for
   RadianceErnie55.
4. **Shared files** on the merge list (hooks, core, arch): merge as an upstream Radiance merge would,
   keeping the project's comment tags.
5. **Update `UPSTREAM.md`:** the base commit, the map, the changed-file list and the merge list.
6. **Build and test:** the plugin's own tests, `oot_plugins`, `shipped_plugins_test`, the stock-unchanged
   tests (`loop_*` for the Looper), and a device-code comparison for the libraries that should not have
   changed (`win/tools/devcode_compare.py`).
7. **Check on the cards:** load each profile the project serves and send a short prompt.
