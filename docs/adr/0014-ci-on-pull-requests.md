# ADR-0014: CI on pull requests: parse and yocto-check-layer

## Status

Accepted (2026-12-01). Drafted by Claude from oe-core and meta-freescale
source at the versions `kas/yongchun.yml` pins and from kas 5.5. Run six
times locally and three times on GitHub (pull request #10), with the
results under Consequences; the checks under Verification are done.
How the gate decides (the verdict under decision 3) is amended by ADR-0015.

## Context

The Sprint 12 CI story asks for two things on every pull request:
`yocto-check-layer` on the layers, and `bitbake -p` from a clean checkout.
Week 10 left "anyone can rebuild it from a clean host" unproven (ADR-0009);
a parse on a fresh runner is the cheapest part of that.

What CI cannot do here:

- **Build the image** on GitHub's free runner. A build with nothing shared
  took 490 min on the author's host and left 120 GB in `build/tmp`, 12 GB of
  downloads and 7.8 GB of shared state (week 10, README). GitHub stops a job
  after 6 hours (its limits page, read 2026-12-01), and that alone rules the
  build out. Disk is less clear than first written: GitHub's runner page
  lists 14 GB of SSD for the standard runner, but the runners of the first
  and third runs reported a 145 GB root file system with 88 and 85 GB free,
  107 and 104 GB after the workflow removes preinstalled tools. That is
  still short of the 140 GB above; whether `rm_work` would bring the build
  under it was not tried. The second and third runs' runners printed 4 CPUs
  (an Intel Xeon 6975P-C, then an AMD EPYC 9V74; 2 threads per core) and
  15 GiB of memory with 3 GiB of swap, as GitHub's page says. A
  self-hosted runner or a paid larger runner would lift the limits;
  not considered here.
- **Anything on the board.** `tests/` (pytest over SSH, the serial console)
  needs the FRDM-IMX8MPLUS. Decided 2026-11-15: these are not part of the
  story's completion conditions; the task to wire them in stays open.

What `yocto-check-layer` requires, at oe-core `42fa856`:

- The layer under test must not be in `BBLAYERS`; it is reported as skipped
  otherwise (`scripts/yocto-check-layer:179–182`). The tool adds it, and the
  layers it depends on, to `BBLAYERS` itself.
- Those dependencies are found only among the directories passed with
  `--dependency` (`scripts/lib/checklayer/__init__.py:185–242`). Without
  `--no-auto-dependency` they are also added to the list of layers to test.
- `MACHINE` and `DISTRO` must parse without the layers under test, so they
  cannot be `yongchun` or `yongchun-distro`.
- Every layer needs a non-empty README; one that mentions another README
  skips the maintainer, patch and e-mail checks
  (`scripts/lib/checklayer/cases/common.py:14–52`). A `SECURITY` file must
  exist in the layer or at the top of the repository (`common.py:72–84`).
- Patches need a well-formed `Upstream-Status` (`common.py:118–130`); all ten
  pass `oe.qa.check_upstream_status` at `42fa856` (checked by Claude in the
  cloud, outside bitbake).
- Tasks are never run: the tests parse, dump the environment and compute
  signatures (`bitbake -S lockedsigs world`, as the run logs show).

meta-freescale checks `ACCEPT_FSL_EULA` inside `do_unpack`
(`classes/fsl-eula-unpack.bbclass:147–156` at `3949624`), so neither parsing
nor signatures need the EULA accepted. oe-core refuses to run when
unprivileged user namespaces do not work
(`meta/classes-global/sanity.bbclass:489–511`); the error it gives points to
Ubuntu 24.04's AppArmor restriction on them. Whether GitHub's runner image
has that restriction on was not checked; the workflow turns it off either way.

## Decision

1. **GitHub-hosted runner** (`ubuntu-24.04`), on `pull_request` and by hand
   (`workflow_dispatch`); one job, `.github/workflows/ci.yml`.
2. **Parse first**: `kas checkout kas/yongchun.yml`, then `bitbake -p` with
   the image's own configuration. It is the shorter step and fails on most
   mistakes.
3. **Then `yocto-check-layer`**, through `kas/check-layer.yml` and
   `scripts/check-layer.sh`:
   - `kas/check-layer.yml` includes `kas/yongchun.yml`, marks both layers of
     this repository `disabled` (kas `repos.py:372–384`), and sets
     `MACHINE = imx8mp-lpddr4-frdm` and `DISTRO = fsl-imx-xwayland-minimal`,
     what `yongchun` and `yongchun-distro` are built on.
   - `scripts/check-layer.sh` passes every repository kas checked out with
     `--dependency`, and `--no-auto-dependency` so that NXP's layers are not
     tested as well. `--machines yongchun imx8mp-lpddr4-frdm` turns on the
     BSP layer's two machine tests. The same command runs locally from a kas
     shell.
   - The verdict is `scripts/check-layer-gate.py`'s, read from the log, not
     yocto-check-layer's exit status. Every test has to pass or be skipped,
     except two that cannot pass with NXP's layers (see Consequences):
     `test_world_inherit_class` may fail only on recipes outside this
     repository, and `test_machine_signatures` only on recipes this
     repository neither provides nor appends, or ones listed in the gate's
     `KNOWN` with the place their fix is planned. The two rules
     `test_world_inherit_class` would have applied to this repository's
     recipes (no `INSANE_SKIP` of a required QA test, no task with
     `[network]`) are checked on the files instead; the gate fails on any
     `INSANE_SKIP` or `[network]` at all. Chosen by the author on
     2026-12-01 over making the two tests pass by masking NXP's recipes in
     `kas/check-layer.yml`, which would take one run per recipe found.
   - The log is kept as a workflow artifact.
4. **No EULA in CI**: `kas/accept-fsl-eula.yml` stays out of both steps.
5. **README per layer, SECURITY.md at the top**: each layer's README says
   what the layer holds and refers to the top-level README, which gains a
   Maintainer section; SECURITY.md asks for private reports through GitHub.
6. **No caches** to begin with: neither step downloads sources or writes
   shared state worth keeping.

## Consequences

- A pull request shows whether the layers parse on a host that has never
  seen them, and what `yocto-check-layer` says about each layer.
- The board tests are still run by hand; CI says nothing about whether the
  image boots.
- Host packages are the list from the Yocto Project reference manual for
  Ubuntu as Claude remembers it; not checked against the wrynose manual.
- The first local run stopped before any test: bitbake's own test data has
  layers named `core`, `openembedded-layer`, `networking-layer` and
  `meta-python`, and passing the bitbake repository with `--dependency` made
  each collection appear twice. `scripts/check-layer.sh` leaves bitbake out.
- The second run stopped at the first `bitbake -e`: kas writes layers as
  `${TOPDIR}/../<repo>` and yocto-check-layer compares them unresolved with
  the paths it resolved itself, so it added `meta-freescale` again
  (`Found duplicated BBFILE_COLLECTIONS 'freescale-layer'`). The script
  resolves the paths in `bblayers.conf` first. The comparison in
  `scripts/lib/checklayer/__init__.py:244–260` could resolve both sides
  instead; a patch to oe-core is possible but not part of this story.
- The third run reached the tests and failed both layers at "Generating
  world signatures", before anything of theirs was compared: `imx-ele-app`
  from meta-nxp-demo-experience needs `imx-secure-enclave`, which is not
  compatible with `imx8mp-lpddr4-frdm`, so `bitbake -S lockedsigs world`
  cannot schedule world. `kas/check-layer.yml` takes `imx-ele-app` out of
  world (`EXCLUDE_FROM_WORLD`). More NXP recipes may fail the same way; each
  one is excluded the same way and listed there.
- `test_world` and `test_machine_world` compute signatures for world over
  every layer in the build, NXP's included; a recipe there that cannot be
  scheduled fails the test whatever this repository does (the third run).
- The fourth run, after that exclusion, ran every test. The BSP layer
  passed all of them but `test_world_inherit_class`; its two machine tests
  were skipped, since no `--machines` was given. The distro layer failed
  `test_parse`, `test_signatures` and `test_world` on one error of its own:
  `yongchun-image contains conflicting IMAGE_FEATURES overlayfs-etc
  package-management`. `OVERLAYFS_ETC_USE_ORIG_INIT_NAME = "0"`, which
  avoids that conflict, was in `yongchun-distro.conf`, so it did not hold
  under the distro check-layer uses, and `kas/yongchun.yml` turns
  `package-management` on for every distro. `image.bbclass` stops the whole
  parse on the conflict, so the layer broke parsing for any other distro
  with `package-management`. The setting moved to `yongchun-image.bb`,
  beside the feature that needs it.
- `test_world_inherit_class` failed for both layers on a recipe of
  meta-freescale's: it parses every recipe in the build with
  `yocto-check-layer.bbclass`, which fails a recipe that skips a QA test
  the Yocto Project requires, and `merge-files` skips `debug-files`
  (`recipes-extended/merge-files/merge-files_1.0.bb:21` at `3949624`).
  Parsing stops at the first such recipe, so the test said nothing about
  this repository's recipes. From the recipes in the layers Claude could
  read in the cloud, more would follow: `gputop` (meta-imx-sdk) and
  `imx-nxp-ara2` (meta-imx-ml) skip required tests, and meta-imx-ml,
  meta-freescale-ml and meta-oe have recipes with `[network]` on
  `do_configure` or `do_compile`. That is from reading the recipes, not
  from a run. This is why the gate allows this test to fail.
- The fifth run, with fix 4 and `--machines`, passed every test of the
  distro layer but `test_world_inherit_class`. The BSP layer passed
  `test_machine_world`; `test_machine_signatures` failed on 39 recipes of
  the `armv8a`, `armv8a-mx8mp` and `x86-64` tunes, with 293 more tasks not
  listed. Two of the recipes are this repository's doing: the BSP layer's
  bbappends add yongchun's files to `swupdate` (`09-yongchun-slot`) and
  `udev-extraconf` (`sd-card.ignorelist`), which are built once per tune,
  so the two machines build them differently. `rescuegui`, `swupdate-gui`
  and `swupdategui-rs` build against `swupdate` (`DEPENDS`) and follow
  from it. Most of the rest build against the kernel, which is not the
  same on the two machines; the one the test explained, `bpftool-native`,
  differs only in `MACHINE`. Not every recipe on the list was explained:
  that needs `bitbake-diffsigs` on each. The fix for the two recipes, a
  `MACHINE_ARCH` recipe that installs the two files, is in the Backlog, not
  scheduled; until then the gate lists them in `KNOWN`.
- The sixth run, with fixes 4 and 5, ran `scripts/check-layer.sh` to the
  end and the gate passed it (2026-12-01; the BSP layer's tests took
  2466 s, the distro layer's 812 s). yocto-check-layer itself exited with
  2, on the two tests above. `test_machine_signatures` listed 40 recipes,
  not 39: `packagegroup-core-standalone-sdk-target` was new, and why was
  not looked into. The task shown for a recipe also changed
  (`udev-extraconf:do_fetch`, was `do_recipe_qa`), and so did the count of
  tasks not listed (289, was 293): the test prints one task per recipe, in
  a task order it works out at run time (`cases/bsp.py:104–186`), so the
  printed task is not a stable name for the difference. The gate uses only
  the recipe names.
- `bitbake-diffsigs` on each of the sixth run's 40 lines, from the vendor
  machine's signature to yongchun's, followed the difference down to one
  variable. 5 recipes come from this repository's bbappends: `swupdate`'s
  `SRC_URI` gains `09-yongchun-slot` (`swupdate`, and `rescuegui`,
  `swupdate-gui`, `swupdategui-rs` through it), `udev-extraconf`'s gains
  `sd-card.ignorelist`. 5 go through `linux-imx`, whose `SRC_URI` gains
  this repository's patches and fragments (`imx-nxp-ara2`, `kvmtool`,
  `nnshark`, `packagegroup-fsl-ml`, `packagegroup-imx-ml`): a BSP changing
  its kernel is expected; these recipes are per tune but build against the
  machine's kernel. 29 end at `MACHINE` itself, in the recipe or a
  dependency, and would differ between any two machines. For
  `packagegroup-core-standalone-sdk-target` diffsigs found both signatures
  and printed no difference. Where several dependencies changed, diffsigs
  follows one, so the variable it ends at is not always the only cause.
- The first run on GitHub (pull request #10, 2026-12-01, the merge of
  `e1897af` into `main`) passed the gate. The job took 58 min 35 s:
  removing preinstalled tools 1 min 24 s, host packages 2 min 55 s (2 min
  37 s of it fetching 927 kB from the Ubuntu mirror), `kas checkout` 14 s,
  `bitbake -p` 2 min 38 s, `scripts/check-layer.sh` 51 min 11 s, of which
  the BSP layer's tests took 1684 s and the distro layer's 691 s, against
  2466 s and 812 s locally. Free disk at the end was not recorded; the
  workflow now prints it. Every test had the same result as in the sixth
  local run. `test_machine_signatures` listed 39 recipes, without
  `packagegroup-core-standalone-sdk-target`, and 293 tasks not listed, as
  in the fifth run: that recipe comes and goes between runs. Of the 29
  lines that name the same task in both runs, 27 have the same two
  signatures as the sixth local run, on a different host;
  `example-container-bundle` and `multilayer-container-bundle` do not, and
  why was not looked into. Nine recipes were shown at
  `do_package_write_deb` where the local run showed `do_package_qa`, and
  `udev-extraconf` at `do_recipe_qa` where it showed `do_fetch`.
- The second run on GitHub (2026-12-01, the merge of `9dadcf0`) failed in
  the host packages step, before kas: the Ubuntu mirror dropped the
  connection for `python3-subunit` (`Connection failed`), after 3 min 32 s
  fetching 859 kB. Nothing of this repository's; the first run's mirror was
  slow too (927 kB in 2 min 37 s). apt now retries each download three
  times (`Acquire::Retries`).
- The third run on GitHub (2026-12-01, the merge of `4532564`) passed the
  gate in 61 min 59 s: host packages 12 s this time, `bitbake -p` 2 min
  47 s, `scripts/check-layer.sh` 57 min 35 s (the BSP layer's tests 1904 s,
  the distro layer's 782 s). Free disk went from 104 GB after the cleanup
  to 90 GB at the end, so the job used about 14 GB. Every test had the same
  result as before, and `test_machine_signatures` listed the same 39 lines
  as the first GitHub run, task and signatures alike. The third run's
  runner had an AMD EPYC 9V74; the first run's CPU was not recorded, so
  whether the two ran on different CPUs is not known. The two runs were on
  commits of this repository that differ only in the workflow and this ADR
  (`e1897af`, `4532564`). The fifth and sixth local runs had the same
  signatures on the 38 lines both listed, and differed in which lines were
  listed (`packagegroup-core-standalone-sdk-target` only in the sixth, and
  the task shown for `udev-extraconf`). The two container bundles'
  signatures differ between the author's host and GitHub in every run
  compared. None of these comparisons held everything else fixed: the
  commit, the paths and the host changed together.
- Private vulnerability reporting has to be switched on in the repository's
  settings for SECURITY.md to be true.

## Verification

1. Locally, from the existing kas work directory: `scripts/check-layer.sh`
   through `kas/check-layer.yml`; record each test's result for both layers.
2. On a pull request: both steps run to the end; record the runner's free
   disk before and after, and how long each step took.
3. Compare 1 and 2. A test that fails in both is the layer's or NXP's; one
   that fails only on the runner is the runner's.

Done 2026-12-01: 1 is the sixth local run, 2 the third GitHub run, and the
two had the same result for every test; none failed only on the runner.

## References

- bsp-scratch `sources/build-logs/cross/2026-11-28-yocto-check-layer-bsp-and-distro.md`
- oe-core `42fa856`: `scripts/yocto-check-layer`, `scripts/lib/checklayer/`,
  `meta/classes-global/sanity.bbclass`
- meta-freescale `3949624`: `classes/fsl-eula-unpack.bbclass`
- kas 5.5: `kas/repos.py`, `kas/includehandler.py`
- ADR-0009 (kas), ADR-0010 (shared state), ADR-0013 (the layer split)
