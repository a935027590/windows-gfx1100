# radiance-ktq

- Upstream: keptn42/radiance-ktq (formerly radiance-exl3-oot), https://codeberg.org/keptn42/radiance-ktq
  (Apache-2.0; exllamav3's trellis decode is MIT).
- Base: tag ktq-2.6.0-r0.6.1, commit 53da394ab78cd1ae3ab0383e3a45cbe5e4981b77 (Radiance v2.6.0, plugin ABI 48).
- Newest upstream release seen (2026-12-12): ktq-2.9.0-r0.6.9, ad610eba (Radiance v2.9.0, ABI 50); not merged.
- Update steps: win/PLUGINS.md section 7.

File map. This folder mirrors keptn's tree one to one (since 0.4.6; before it, plugin/ktqi held it with flattened
names). Upstream path -> path here:

  plugins/ktqi/                  -> plugins/ktqi/
  common/ktqimport/              -> common/ktqimport/
  common/ktq_arch/ktqi_moe_bank.h -> common/ktq_arch/ktqi_moe_bank.h
  (added in 0.4.2, the same tag:)
  plugins/qwen4_ktq/             -> plugins/qwen4_ktq/
  common/ktq_arch/*.h (the rest)  -> common/ktq_arch/
  common/tests/                  -> common/tests/
  (added in 0.4.2 for Ling, the same tag:)
  plugins/bailing_ktq/           -> plugins/bailing_ktq/
  bailing_ktq is the ABI 48 successor to bailing_exl3 at exl3-2.4.1-r3.1,
  09d77fc18ff38d6928e073b4c6503e548e6fc92a. It retains the (bailinghybrid, exl3) claim.
Not taken: plugins/libr4d_qwen4moe (deferred: an LLP64 pass of about 700 `long` sites, a peer-IPC HC
  junction with no Windows path, and gains that are mostly chained launches), and keptn's other
  remaining architecture plugins.
Also taken unchanged: LICENSE, NOTICE, LICENSES/MIT-exllamav3.txt.
Brilliance's own: CMakeLists.txt (stands in for keptn's root CMakeLists.txt), this file.
Outside this folder, Brilliance's tree reads common/ktqimport/include and common/ktq_arch from
  arch/CMakeLists.txt, tests/CMakeLists.txt and arch/common/rad_block_moe_q.h (the KTQ expert bank).
Brilliance changes to the vendored files are listed below, one line each.
  plugins/bailing_ktq/rad_block_bailing_mtp_ktq.h: bound the serial history gather by max_tok, as stock Bailing does.
  plugins/bailing_ktq/tests/bailing_ktq_test.cpp: cover a TP2 serial history pass with 41 rows and a 16-row logits limit.
  plugins/ktqi/tests/ktqi_twopass_host_test.c: amalloc over _aligned_malloc on Windows (the UCRT has no
    posix_memalign), every later free mapped to _aligned_free; as Brilliance's exl3i copy did.
  plugins/ktqi/tests/test_twopass.hip, ktqi_gpu_test.hip: a RAD_* ternary inside a Run{} initialiser cast to
    uint32_t (enums are int on Windows; clang refuses the narrowing).
  common/tests/rad_test.h: cpu_seconds from GetProcessTimes on Windows (the UCRT has no clock_gettime),
    declared as tests/rad_test.h declares it.
  CMakeLists.txt (Brilliance's): ktq_arch_common, ktq_test_headers and ktq_add_claim_test, as keptn's root
    CMakeLists.txt and cmake/KtqOotHelpers.cmake define them; the claim test is skipped on Windows (it
    needs an executable's exported symbols seen by a loaded module).
  plugins/qwen4_ktq/tests/qwen4_ktq_test.cpp (the KTQ_FUSE_* A/B): qsa_work_bkey_tail also marked undeclared,
    since this tree's stock QsaIndexer fuses it itself (Radiance #892/#893) and the env switch reverts only
    the plugin's copy.
  plugins/qwen4_ktq/rad_qsa_ktq.h: no second qsa_work_bkey_tail when the stock QsaIndexer declared one (Radiance
    #892/#893), and no `block_size` parameter (the upstream schema has none; keptn's libr4d_qwen4moe
    schema did), which the loader refused: "no parameter 'block_size' in this op's schema".
