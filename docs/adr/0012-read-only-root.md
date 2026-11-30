# ADR-0012: Read-only root file system

## Status

Accepted (2026-11-27), after a reboot, an update and five power pulls on the
board; see Results. Proposed on 2026-11-25, from oe-core source read at the
version this layer builds (`42fa856`) and two commands on the board; option B
chosen on 2026-11-27.

## Context

Sprint 11 makes the root file system read-only, with overlayfs where something
has to write. ADR-0011 left two things for this: SSH host keys and the machine
ID live in the root, so every update generates them anew; and a data partition
(`mmcblk1p5`, ext4, 1 GiB) exists but nothing mounts it.

The root is written whole by every update (ADR-0011), so anything a board must
keep across updates cannot live in it, read-only or not.

### What oe-core does with `read-only-rootfs`

At oe-core `42fa856`:

- **fstab**: `read_only_rootfs_hook` changes the `/dev/root` line to `ro`
  (`rootfs-postcommands.bbclass:199–203`). The image has no other root line;
  base-files' `fstab` has `/dev/root / auto defaults 1 1`.
- **Kernel command line**: the class appends ` ro` to `APPEND`
  (`rootfs-postcommands.bbclass:34`), but extlinux takes its arguments from
  `UBOOT_EXTLINUX_KERNEL_ARGS`, `rootwait rw` by default
  (`uboot-extlinux-config.bbclass:73`). This layer's `extlinux.conf` would
  still say `rw`; the kernel would mount the root writable until systemd
  remounts it.
- **`/var/lib`, `/var/cache`, `/var/spool`, `/srv`**: `volatile-binds`, which
  systemd pulls in (`systemd_259.5.bb:742`), mounts each over a directory under
  `/var/volatile`, a tmpfs. `mount-copybind` tries an overlay first, the
  original directory as the lower layer (`mount-copybind:59`). Nothing written
  there survives a reboot.
- **SSH host keys**: with no keys in the image, the hook points sshd at
  `sshd_config_readonly` (`rootfs-postcommands.bbclass:210–224`), whose
  `HostKey` lines name `${localstatedir}/run/ssh` (`openssh_10.3p1.bb:101,
  129–135`), a tmpfs. Keys would be generated anew on every boot, not only on
  every update. The hook skips this when `overlayfs-etc` is on.
- **machine ID**: an empty `/etc/machine-id` is left in the image
  (`rootfs-postcommands.bbclass:179–184`). The comment quoted there calls
  this the stateless option. What systemd then does at each boot was not read
  in systemd's source. [unverified]

### `overlayfs-etc`

An image feature that mounts `/etc` as an overlay before init: a generated
`/sbin/preinit` mounts a partition, puts the upper layer in
`<mount point>/overlay-etc/upper`, and `exec`s the real init
(`overlayfs-etc.bbclass`, `meta/files/overlayfs-etc-preinit.sh.in`).

- By default it renames `/sbin/init` and takes its place; then it conflicts
  with `package-management` (`overlayfs-etc.bbclass:35`), which
  `kas/yongchun.yml` turns on. With `OVERLAYFS_ETC_USE_ORIG_INIT_NAME = "0"`
  the script is `/sbin/preinit`, and the kernel needs `init=/sbin/preinit`.
- With `OVERLAYFS_ETC_CREATE_MOUNT_DIRS` at its default, the script runs
  `mount -o remount,rw /` (`overlayfs-etc-preinit.sh.in:7`). With `0`, the
  mount point must already exist in the image.
- One upper directory, at a fixed path under the mount point. The class says
  that how files in the overlay are migrated across updates is out of its
  scope.
- The template can be replaced (`OVERLAYFS_ETC_INIT_TEMPLATE`).

### A/B and a shared `/etc` overlay

If both slots use the same upper layer:

- A file changed at run time stays in the upper layer and hides the version in
  any later image. An update that changes that file has no effect on it.
- After a rollback, the old slot runs with whatever the new slot wrote to
  `/etc`.

### On the board today

On 2026-11-27, on the image of ADR-0011 (root still writable):

- `grep overlay /proc/filesystems` printed nothing. overlayfs is either not
  built or a module that is not loaded; which of the two was not checked.
- `find / -xdev -type f -mmin -30` listed three files written since boot:
  `/var/lib/systemd/random-seed`, `/var/lib/systemd/timesync/clock` and
  `/root/.local/state/wireplumber/stream-properties`.

### Where `fstab` comes from

The `.swu` carries the ext4 image built by `do_image_ext4`, not the root
partition from the `.wic`. A mount added through the wks file would reach a
flashed card but not an updated slot; it has to come from the image itself.

## Options

| | `/etc` | SSH host keys | machine ID | Work |
|---|---|---|---|---|
| A. `read-only-rootfs` only | read-only | new on every boot | as systemd handles an empty file [unverified] | one image feature, kernel `ro` |
| **B. A + `overlayfs-etc`, one upper layer on `/data`** | writable, kept across reboots and updates | kept across updates | kept across updates | A + preinit settings; the A/B problems above |
| C. A + `overlayfs-etc`, an upper layer per slot, keys shared on `/data` | writable, kept across reboots, starts clean after each update | kept across updates (`/data/ssh`) | new once per update, then kept | B + a template that picks the slot's upper layer, an openssh change |
| D. A + keys on `/data`, `/etc` read-only | read-only | kept across updates | as in A | A + an openssh change, a `/data` mount |

C keeps what a board is (its SSH identity) apart from how it is configured
(`/etc`), at the cost of a template and an openssh change of the layer's own.

## Decision: B

A read-only root, and `/etc` as an overlay whose upper layer, on the data
partition, both slots share. B uses `overlayfs-etc` as oe-core ships it, with
no template of the layer's own, and keeps whatever is written to `/etc` (SSH
host keys, machine ID, any configuration) across updates. It accepts the two
A/B problems above.

- **Image** (`yongchun-image.bb`): `IMAGE_FEATURES += "read-only-rootfs
  overlayfs-etc"`; `/data` created in the root as the mount point.
- **Kernel command line** (machine conf):
  `UBOOT_EXTLINUX_KERNEL_ARGS = "rootwait ro init=/sbin/preinit"`.
- **`overlayfs-etc`** (machine conf, where the class asks for it):
  `OVERLAYFS_ETC_MOUNT_POINT = "/data"`; `OVERLAYFS_ETC_DEVICE =
  "/dev/mmcblk1p5"`, since the preinit runs before udev makes the
  `/dev/disk/by-partlabel/` links; `OVERLAYFS_ETC_FSTYPE = "ext4"`;
  `OVERLAYFS_ETC_USE_ORIG_INIT_NAME = "0"`, to keep `package-management`;
  `OVERLAYFS_ETC_CREATE_MOUNT_DIRS = "0"`, so the root is never remounted
  writable.
- **Kernel**: `CONFIG_OVERLAY_FS=y`. Built in, not a module, because the
  preinit mounts the overlay before anything loads modules.
- **SSH host keys and machine ID**: no change of the layer's own. With
  `overlayfs-etc` on, the hook leaves sshd's configuration alone, so the keys
  go to `/etc/ssh`, in the upper layer. The machine ID is written there too,
  on the first boot.
- **systemd-timesyncd after the volatile `/var/lib`**
  (`volatile-binds.bbappend`): its `StateDirectory` is under `/var/lib`, and
  nothing ordered it after the service that mounts the volatile overlay
  there. It is added to that service's `Before=`, as oe-core's recipe already
  does for `systemd-random-seed` (`volatile-binds.bb:60–64`).

## Consequences

- An update no longer changes the SSH host key: `ssh` stops warning after the
  first boot of this design.
- A file changed in `/etc` at run time hides the image's version from then on,
  in both slots. Changing such a file through an update needs the file removed
  from `/data/overlay-etc/upper` as well.
- After a rollback, the old slot sees what the new one wrote to `/etc`.
- `/var/lib` is a tmpfs-backed overlay: systemd's random seed and
  timesyncd's saved clock no longer survive a reboot, and a service whose
  state is under `/var/lib` has to start after that overlay is mounted. `/root` is read-only,
  so wireplumber can no longer save its state there.
- `dpkg -i` on the board fails on a read-only root.
- `yongchun-mark-good` and SWUpdate write the U-Boot environment and the other
  slot's partitions, not the root, so ADR-0011 is not affected. `/tmp` and
  `/run` were already tmpfs.
- A first boot from a flashed card finds an empty `/data`: the preinit creates
  the upper layer, and sshd generates keys.
- Packages that need a post-install script run on the board cannot go into
  a read-only root; the image build stops if one is added.

## Verification

- `findmnt /`, `/etc`, `/data`, `/var/lib`: the root `ro`, `/etc` an overlay
  with its upper layer in `/data/overlay-etc/upper`.
- A file written in `/etc` and one in `/var/lib`, then a reboot: the first is
  there, the second is not.
- An update to the other slot: the SSH host key, the machine ID and the file
  in `/etc` are the same.
- **Power pull**: pull the power while a loop writes to `/data`, and once
  idle. After each: the root mounts without recovery; `/data` mounts, with a
  journal replay at most.

## Results

On the board on 2026-11-27, through updates from slot B to A and from A to B;
nothing was flashed.

- **Mounts.** The kernel mounted the root read-only; `/sbin/preinit` mounted
  `mmcblk1p5` and put `/etc` over it before starting systemd. `findmnt`: `/`
  `ro`, `/etc` an overlay with its upper layer in `/data/overlay-etc/upper`,
  `/var/lib` an overlay on `/var/volatile/lib`. `touch /` failed with
  `Read-only file system`. overlay was in `/proc/filesystems`, which it had
  not been before.
- **A reboot.** A file written in `/etc` was there after it, one in
  `/var/lib` was not. The machine ID and the SSH host key were the same;
  systemd printed `Initializing machine ID from random generator` on the first
  boot only.
- **An update.** After A to B, the machine ID, the SSH host key and the file
  in `/etc` were the ones from slot A, and `ssh` from the build host connected
  without a host key warning.
- **Five power pulls** on slot B, two while a loop appended to a file in
  `/data` with a `sync` after each line, three while idle. Each time U-Boot
  booted slot B without writing its environment, the root mounted read-only,
  `/data` mounted after `recovery complete` (its journal replayed). The
  file held the two runs, 1 to 1626 and 1 to 1537, with no number missing.
- **timesyncd** failed with `238/STATE_DIRECTORY` (`Failed to set up special
  execution directory in /var/lib: Read-only file system`) until `/var/lib`
  was mounted: four times on the first boot, after which it started; six
  times on the second, after which it stayed down. With the ordering in
  Decision it started at once on every boot of slot B and synchronized the
  clock.
- **Every root mount prints `orphan cleanup on readonly fs`**, on both slots
  and both builds. The image is ext4 with the `orphan_file` feature
  (e2fsprogs 1.47.0) and is `clean`. Why the kernel prints this for it was
  not looked into.

Not yet done:

- **Changing `/etc` through an update** of a file already in the upper layer,
  and a rollback, were not tried with this design.
- **The power was never pulled during an update** or before `yongchun-mark-good`
  had run.

## References

- oe-core `42fa856`: `meta/classes-recipe/rootfs-postcommands.bbclass`,
  `overlayfs-etc.bbclass`, `overlayfs.bbclass`,
  `uboot-extlinux-config.bbclass`; `meta/files/overlayfs-etc-preinit.sh.in`;
  `meta/recipes-core/volatile-binds/`; `meta/recipes-connectivity/openssh/`;
  `meta/recipes-core/base-files/base-files/fstab`
- [ADR-0011](0011-ab-updates-with-swupdate.md) — A/B updates; host keys and
  machine ID under Not yet done
- bsp-scratch `sources/build-logs/imx8mp/2026-11-27-read-only-root-overlayfs-etc.md`
  and its addendum — the results above

Drafted by Claude from the sources above; the decision is the author's.
