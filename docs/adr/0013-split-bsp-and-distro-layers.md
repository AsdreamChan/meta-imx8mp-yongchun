# ADR-0013: Split the layer into a BSP layer and a distro layer

## Status

Accepted (2026-11-30). Drafted by Claude from the layer at `e1a510b` and from
source read at the versions `kas/yongchun.yml` pins; the author decided the
open questions the same day (see Decision). Checks 1–3 under Verification
passed on the board the same day; check 4 is part of the CI story and has not
been run.

## Context

Week 12 adds CI that runs `yocto-check-layer` on pull requests. At oe-core
`42fa856`, that script does not test this layer at all:

- A layer with configuration files in both `conf/machine/` and `conf/distro/`
  is reported as `Can't be DISTRO and BSP type at the same time` and dropped
  from the list; with nothing left, the script exits with an error
  (`scripts/lib/checklayer/__init__.py:116–117`,
  `scripts/yocto-check-layer:129–133`).
- The layer under test must not already be in `BBLAYERS`
  (`scripts/yocto-check-layer:179–182`), so CI needs a kas configuration
  without it.

NXP keeps the two apart: in the layers `kas/yongchun.yml` pins, `meta-imx-bsp`
and `meta-freescale` have machine files only, `meta-imx-sdk` and
`meta-freescale-distro` distro files only. This layer's distro requires
`fsl-imx-xwayland-minimal.conf` from `meta-imx-sdk`.

Source for all of the above: bsp-scratch
`sources/build-logs/cross/2026-11-28-yocto-check-layer-bsp-and-distro.md`
§3, §4, §9.

### What has to change besides moving files

Splitting only gets the layers past the first check. `test_signatures`
compares task signatures before and after the layer is added, with the same
`MACHINE` and `DISTRO`, and skips only software layers
(`scripts/lib/checklayer/cases/common.py:132–141`): a BSP layer and a distro
layer must both change nothing until their machine or distro is selected.
Today every append in this layer applies to every machine and distro:

| Append | What it adds |
|---|---|
| `u-boot-imx_%.bbappend` | five patches, `fw_env.config`, `UBOOT_INITIAL_ENV` |
| `linux-imx_%.bbappend` | five device tree patches, eight config fragments, `KERNEL_LOCALVERSION` |
| `udev-extraconf_%.bbappend` | the SD card automount ignore list |
| `volatile-binds.bbappend` | timesyncd ordering |
| `swupdate_%.bbappend` | configuration, the slot device names, public key, `PACKAGE_ARCH = "${MACHINE_ARCH}"` |

The machine file also carries settings that belong to the update and
read-only-root design, not to the board: the `OVERLAYFS_ETC_*` variables and
`ro init=/sbin/preinit` in `UBOOT_EXTLINUX_KERNEL_ARGS`.

### Overrides on the board today

Read with `bitbake -e yongchun-image` on 2026-11-30:

- `MACHINEOVERRIDES` ends with `imx8mp-lpddr4-frdm:yongchun`: a `:yongchun`
  override selects the machine.
- `DISTROOVERRIDES="fsl"`. `meta-imx-sdk`'s `fsl-imx-base.inc` sets it
  outright (line 4, at `52516b92a7`), replacing oe-core's default of
  `${DISTRO}` (`meta/conf/bitbake.conf:804`). Every NXP distro carries the same
  `fsl`, so there is no override that selects this distro and no other.

## Options for the split

| | Layers | For | Against |
|---|---|---|---|
| A | Two layers in this repository: `meta-yongchun-bsp`, `meta-yongchun-distro` | Same shape as `meta-imx`; one repo, one PR, kas lists both | The repo root stops being a layer; every path in the docs moves |
| B | Two repositories | Each layer versioned on its own | Two PRs for one change; nothing here needs separate versions |
| C | Three layers: BSP, distro, and software (`can-demo`, `uds-server`) | Closest to the tool's three types | A third `layer.conf` for two recipes |
| D | One layer, `yocto-check-layer` not run | No work | Rejected on 2026-11-29 |

## Decision

**A: two layers in this repository.** The decisions below were taken by the
author on 2026-11-30.

| Question | Decided | Options not taken |
|---|---|---|
| Read-only root and update settings | **By who knows it.** The board's facts stay in the machine file: `OVERLAYFS_ETC_DEVICE`, `SWUPDATE_HW_REVISION`, console, root, device tree. The policy goes to the distro file: `UBOOT_EXTLINUX_KERNEL_ARGS` (`rootwait ro init=/sbin/preinit`) and the other `OVERLAYFS_ETC_*`. No variable is set in both | All in the distro file (device names in the distro); all in the machine file (passes the tool, but another board with this distro loses the read-only root) |
| A/B card layout | **BSP.** The raw imx-boot offset and the environment offsets are the SoC's and U-Boot's, and U-Boot patch 0005 is in the BSP layer. `09-yongchun-slot`, which names `mmcblk1pN`, moves to a BSP append of swupdate with a machine override; signing stays in the distro layer | Distro |
| Kernel fragments | **Split now.** `can-usb`, `hd44780`, `iio-bmp280` in the BSP append; `overlayfs`, `can-isotp`, `can-vcan`, `vivid`, `debug` in a second `linux-imx` append in the distro layer. Testing a later move back and forth costs more than doing it once | All in the BSP append |
| Board drivers in the image | **`MACHINE_EXTRA_RRECOMMENDS`** in the machine file brings in `yongchun-tpg` and `yongchun-bh1750`, and also `kernel-module-gs-usb` (its fragment is the BSP's) and `u-boot-imx-env` (the board's `fw_env.config`). The image names no board package, and the distro layer does not depend on the BSP layer. `can-demo` and `uds-server` stay in the image | The image lists them; the distro layer depends on the BSP layer |
| Machine and distro with one name | **Rename the distro to `yongchun-distro`**. A full rebuild happens once; leaving two things with one name invites the next collision; NXP's distros have names of their own | Keep both names and add a token |

### What renaming the distro does not do

A new `DISTRO` name does not give an override by itself: `fsl-imx-base.inc`
still sets `DISTROOVERRIDES="fsl"`. The new distro file also has to add its
name, for example `DISTROOVERRIDES .= ":${DISTRO}"` after the `require`. Then
the distro layer's appends use `:yongchun-distro`, and `:yongchun` stays the
machine's.

### Layout

| `meta-yongchun-bsp` | `meta-yongchun-distro` |
|---|---|
| `conf/machine/yongchun.conf` | `conf/distro/yongchun-distro.conf` |
| `recipes-bsp/u-boot/` (appends with `:yongchun`) | `recipes-core/images/` (image, update, `sw-description`) |
| `recipes-kernel/linux/` (patches, hardware fragments; `:yongchun`) | `recipes-kernel/linux/` (feature fragments; `:yongchun-distro`) |
| `recipes-bsp/yongchun-overlays/` | `recipes-support/swupdate/` (signing; `:yongchun-distro`), `recipes-support/yongchun-mark-good/` |
| `recipes-kernel/yongchun-tpg/`, `recipes-kernel/yongchun-bh1750/` | `recipes-bsp/yongchun-bootfs/` (only the `.swu` uses it) |
| `files/wic/yongchun-ab.wks.in` | `recipes-core/volatile-binds/` (`:yongchun-distro`) |
| `recipes-core/udev/` (the ignore list names `mmcblk1p`; `:yongchun`) | |
| `recipes-support/swupdate/` (`09-yongchun-slot`; `:yongchun`) | `recipes-examples/` |

Layer collections become `yongchun-bsp` and `yongchun-distro`; the
`LAYERDEPENDS` of each lists only what it uses: `core fsl-bsp-release` for the
BSP, `core fsl-sdk-release swupdate` for the distro. An append for a layer the
other does not depend on goes under `dynamic-layers/` and is parsed only when
that layer is present (`BBFILES_DYNAMIC`): the BSP's swupdate append, the
distro's `linux-imx` append.

### How an append is made conditional

Each append is one line that requires an `.inc` next to it only when the
machine (or the distro) is selected, for example:

```
require ${@'linux-imx-yongchun.inc' if 'yongchun' in (d.getVar('MACHINEOVERRIDES') or '').split(':') else ''}
```

The `.inc` holds what the append held before, unchanged, so it also works for
what an override suffix cannot reach (`do_install[file-checksums]`, a varflag).
An empty `require` is allowed: bitbake's `include` takes zero or more file
names (`lib/bb/parse/parse_py/ConfHandler.py:59–71` at `a2dd9be`). Inside the
`.inc`, `THISDIR` is the `.inc`'s directory: bitbake sets `FILE` to the file
being included (`BBHandler.py:141–153`).

The same fact breaks `${PN}` there. oe-core derives `PN` from `FILE`
(`meta/conf/bitbake.conf:243`), through bitbake's `vars_from_file()`, which
returns nothing for a file that does not end in `.bb` or `.bbappend`
(`lib/bb/parse/__init__.py:151–153` at `a2dd9be`), so `PN` falls back to
`defaultpkgname`; and
`FILESEXTRAPATHS:prepend := "${THISDIR}/${PN}:"` expands at once, while
`FILE` is the `.inc`. The first parse after the split failed this way: bitbake
looked for the U-Boot patches under `u-boot/defaultpkgname/`. Each `.inc`
names its directory instead (`${THISDIR}/u-boot-imx:` and so on).

The image's `do_image_wic[depends]` on `yongchun-overlays:do_deploy` becomes
`WKS_FILE_DEPENDS:append` in the machine file: `image_types_wic` runs
`do_deploy` of everything the image depends on before `do_image_wic`
(`do_image_wic[recrdeptask] += "do_deploy"`, oe-core
`image_types_wic.bbclass:118`), and meta-freescale's machines add their
M-core demos the same way.

## Consequences

- **Less rebuilt than expected.** The first build after the split ran 233 of
  9249 tasks, in 47 min 46 s; the setscene summary was Wanted 1367, Local
  1192, Missed 175, Current 3778. That build carried the whole change at
  once (the two layers, the distro rename, the packages moved to
  `MACHINE_EXTRA_RRECOMMENDS`, the kernel fragments in another order), so it
  does not measure the rename alone; together they left the signature of
  most tasks unchanged. Which tasks reran, and why, was not checked.
- `/etc/os-release` names the new distro; `kas/yongchun.yml` sets it.
- Every path in `docs/`, the README and the ADRs that points into the layer
  moves under one of the two directories.
- The CI configuration has to leave out the layer it tests.
- Not changed: the machine name, deploy paths (they follow `MACHINE`),
  `hwrevision` (it uses `MACHINE`).

## Verification

1. `bitbake -e` before and after, for `SRC_URI` of `linux-imx`, `u-boot-imx`,
   `swupdate`, `udev-extraconf` and `volatile-binds`, and for `DISTRO`,
   `DISTROOVERRIDES`, `IMAGE_INSTALL`, `MACHINE_EXTRA_RRECOMMENDS`,
   `UBOOT_EXTLINUX_KERNEL_ARGS`, `WKS_FILE` and `OVERLAYFS_ETC_*` of the image.
   **Passed**: every `SRC_URI` holds the same files (the kernel's fragments in
   another order; no symbol is set in two fragments, so the merged
   configuration does not change); `DISTRO` and `DISTROOVERRIDES` carry the
   new name; four packages moved from `IMAGE_INSTALL` to
   `MACHINE_EXTRA_RRECOMMENDS`; the rest is unchanged.
2. `bitbake-layers show-appends` lists every append it did before. **Passed**,
   with one more append each for `linux-imx` and `swupdate`, from the other
   layer.
3. A full build, then on the board. **Passed**: the four packages are in the
   image manifest; an update from the old `yongchun` image to the new one with
   the signed `.swu` switched slots and kept the new one; on that slot and on
   a card written from the `.wic`, `/etc/os-release` reads `yongchun-distro`,
   `/` is read-only, `/etc` is an overlay on `/data` and keeps a file across a
   reboot, the out-of-tree modules load at boot, U-Boot applies both sensor
   overlays from the boot partition, and the layer's `tests/` pass (the
   serial and UDS tests were skipped).
4. `yocto-check-layer` on each layer, from a kas configuration that leaves
   them out; record what each test does, pass or fail. **Not run**: part of
   the CI story.

## References

- bsp-scratch `sources/build-logs/cross/2026-11-28-yocto-check-layer-bsp-and-distro.md`,
  `sources/build-logs/imx8mp/2026-11-30-layer-split-parse-and-before-after.md`
- oe-core `42fa856`: `meta/conf/bitbake.conf`, `scripts/yocto-check-layer`,
  `scripts/lib/checklayer/`
- meta-imx `52516b92a7`: `meta-imx-sdk/conf/distro/include/fsl-imx-base.inc`
- Yocto Project test manual, "Yocto Project Compatible"
- ADR-0011, ADR-0012
