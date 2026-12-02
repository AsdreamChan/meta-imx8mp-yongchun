# ADR-0015: check-layer gate: a baseline of machine differences, and the class rules on parsed recipes

## Status

Accepted (2026-12-02). Drafted by Claude. Amends decision 3 of ADR-0014
(the verdict, how the gate decides); the rest of ADR-0014 stands. The
three questions below were raised by the bsp-scratch wiki's review of the
2026-12-01 runs and checked on 2026-12-02 on the author's host; the
outputs are in bsp-scratch's `sources/build-logs/cross/2026-12-02-*`. The
choices are the author's (2026-12-02).

## Context

ADR-0014's gate (`scripts/check-layer-gate.py`) lets two tests of
yocto-check-layer fail in set ways. Two parts of it were weaker than they
looked.

**`test_machine_signatures` was judged by recipe name.** A listed recipe
counted as this repository's only if one of the two layers provides or
appends a recipe of that name. A tune-specific recipe that differs between
the two machines because of something in `yongchun.conf`, with no
bbappend of ours, would have been let through. To see whether that
happens now, `scripts/trace-machine-signatures.py` (below) produced the
signatures of both machines the way the test does and ran
`bitbake-diffsigs` on every one of the 333 differing tasks, not only the
39 lines the test prints. Each task's difference ended at one of three
things:

| Where the change is | Tasks |
|---|---|
| `MACHINE` itself, in 20 recipes that are not this repository's (libvirt 66, optee-os-tadevkit 33, libbpf 31, depmodwrapper-cross 27, bpftool-native 12, ...) | 229 |
| A file this repository adds, through `SRC_URI` or a file checksum: swupdate 55, linux-imx 30, udev-extraconf 18 | 103 |
| `packagegroup-core-standalone-sdk-target`: diffsigs finds both signatures and prints no difference | 1 |

None ended at another variable, so nothing in the machine conf leaks into
a tune-specific recipe now. `bitbake-diffsigs` follows one changed
dependency per task, so this is the cause it found, not always the only
one. The run took about an hour, too long for every pull request.

**The two rules of `yocto-check-layer.bbclass` were checked as text.**
`test_world_inherit_class` stops at meta-freescale's `merge-files` before
it reaches this repository's recipes, so the gate searched the layers'
files for `INSANE_SKIP` and `[network]` instead. That misses what an
inherited class or Python code sets, and does not look at the recipes the
layers append. Applying the class's logic to each recipe after parsing
(`scripts/check-own-recipes.py`) found no required QA test in
`INSANE_SKIP` in the 14 recipes (9 provided, 5 appended). Its first version
reported `[network]` tasks in all 14, but every one of them is a task in
`SSTATETASKS`, and `sstate.bbclass` sets `[network]` on all of those so
that they can fetch from sstate mirrors (openembedded-core
`meta/classes-global/sstate.bbclass:158-159`; each task matched against the
class that adds it to `SSTATETASKS`). The script now leaves those out.
`yocto-check-layer.bbclass` does not trip over them, although it has no
exception for them (`meta/classes-global/yocto-check-layer.bbclass:32-57`):
its anonymous function runs before the one in `sstate.bbclass` that sets the
flag (`sstate.bbclass:134-160`). Bitbake runs a recipe's anonymous functions
in the order they were parsed (bitbake `lib/bb/parse/ast.py:486-490`) and
inherits the classes in `INHERIT` in their order (`lib/bb/cookerdata.py:492`);
the `INHERIT=yocto-check-layer` that the tool passes in the environment comes
before the `sstate` that `meta/conf/distro/defaultsetup.conf:18` appends.
Verification 4 checks the result on a recipe.

**`bpftool-native` was the one native recipe on the list.** Its
`do_configure` depends on `MACHINE` through `EXTRA_OEMAKE`, which names
`${STAGING_KERNEL_DIR}` (meta-openembedded
`meta-oe/recipes-kernel/bpftool/bpftool-native_6.16.bb:30`; openembedded-core
`meta/conf/bitbake.conf:490`); `bitbake-dumpsig` shows the chain.
`yongchun-image` does not build it (`bitbake -g yongchun-image`). A patch
for meta-openembedded is a Backlog story; nothing changes here.

## Decision

1. **A baseline of the recipes the test may list.**
   `scripts/check-layer-machine-baseline.txt` lists the 39 recipes the three
   complete GitHub runs listed, grouped by cause, plus
   `packagegroup-core-standalone-sdk-target` marked `optional`, since it is
   listed in some runs and not in others. The gate fails when
   `test_machine_signatures` lists a recipe that is not in the file. The
   check is by name, not by signature: the names were the same on the
   author's host and on GitHub, the signatures of two recipes were not.
   The KNOWN check of ADR-0014 stays: a recipe of this repository's still
   has to be in KNOWN as well.
2. **The trace tool is run by hand, on the author's host.**
   `scripts/trace-machine-signatures.py` is the 2026-12-02 investigation as
   a script. It is run when the gate reports a recipe that is not in the
   baseline, when `yongchun.conf` changes, and when the pinned commits
   change; a recipe goes into the baseline with its cause, or the cause is
   fixed. `scripts/check-layer-gate.py --listed <log>` prints what the test
   listed, for updating the file.
3. **The class rules on parsed recipes replace the text search.** CI runs
   `scripts/check-own-recipes.py` with the image's configuration after the
   parse step; it fails on a required QA test in `INSANE_SKIP` or a
   `[network]` task outside `SSTATETASKS`, in any recipe the two layers
   provide or append. The gate no longer searches the files.
4. **The gate's output says "allowed"** for a test that failed in a way it
   may, instead of "pass", so that it is not read as the test passing.

## Consequences

- A new difference between the two machines, whatever causes it, now
  fails CI until someone traces it. The cost is keeping the baseline: it
  changes when the pinned commits change, and when the Backlog story that
  moves swupdate's and udev-extraconf's files into a `MACHINE_ARCH` recipe
  is done (five recipes should then leave the list: swupdate, rescuegui,
  swupdate-gui, swupdategui-rs, udev-extraconf; the gate prints the ones in
  the baseline but not listed).
- If `packagegroup-core-standalone-sdk-target` comes and goes, so might
  another recipe, and the gate would fail on it once; it would then be
  marked `optional` after tracing.
- The trace tool runs on the author's host only, and compares the two
  machines within one run, so differences between hosts do not enter it.
  Its result says which variable changed, not why a recipe reads it.
- The recipe check adds a step that parses with the image's configuration;
  on the runner it took 2 min 31 s, about as long as the parse step before
  it (2 min 36 s). Whether it used that step's cache is not in its output.
- The runner's hardware changes from run to run (an Intel Xeon 6975P-C, an
  AMD EPYC 9V74 and an Intel Xeon Platinum 8573C in three runs; the BSP
  layer's tests took 1904 s and 2364 s on the last two). Neither check
  depends on it: the baseline compares names, and the recipe check reads
  variables. Run times from CI are not comparable with each other or with
  the author's host.

## Verification

1. `scripts/check-own-recipes.py`, as committed, on the author's host:
   `14 recipes checked, 0 with a finding`, exit 0 (2026-12-02). Each
   recipe read 47 required tests; 8 to 12 of the tasks walked from
   `do_build` were in `SSTATETASKS`.
2. The gate on the logs of the sixth local run and of the fourth GitHub
   run: `check-layer: pass`; with a recipe removed from the baseline, it
   fails and names that recipe (checked by Claude in the cloud).
3. The first GitHub run with the new step (2026-12-02, the merge of
   `680af9e`; Intel Xeon 6975P-C, 61 min 17 s): the recipe step printed
   `14 recipes checked, 0 with a finding`; the gate printed `allowed` for
   `test_machine_signatures` (`39 recipes, all in the baseline`) and for
   `test_world_inherit_class` in both layers, `ok` for every other test,
   and `check-layer: pass`. Free disk at the end: 92 GB.
4. The class itself, on the author's host (2026-12-02), in the environment
   the tool gives it (`INHERIT=yocto-check-layer` through
   `BB_ENV_PASSTHROUGH_ADDITIONS`), with `bitbake -e -b`: `can-demo`, whose
   tasks in `SSTATETASKS` have `[network]` once parsing is done, printed no
   QA issue and exited 0; a recipe whose only setting is
   `do_compile[network] = "1"` printed
   `QA Issue: task do_compile has network enabled` and exited 1; a recipe with
   `INSANE_SKIP:${PN} = "debug-files"` printed
   `Package skipcheck is skipping required QA tests. [debug-files]`, stopped
   parsing and exited 1. In the same environment, `can-demo`'s `INHERIT`
   starts with `yocto-check-layer`, and `sstate` comes later.

## References

- ADR-0014: CI on pull requests.
- bsp-scratch `sources/build-logs/cross/2026-12-02-1-bpftool-native-image.log`,
  `2026-12-02-1-bpftool-native-sig.log`, `2026-12-02-2-machine-sigs-all.log`,
  `2026-12-02-3-own-recipes.log` and the scripts beside them;
  `2026-12-02-check-layer-bbclass-vs-sstate-network.log` and
  `2026-12-02-check-layer-anon-order.log` (Verification 4).
