# Productization

What it takes to turn the BSP from a development board image into something a
product could ship. Each section is written when its story is done.

## Boot time

U-Boot now hands over to the kernel 5.9 s sooner (9.1 s → 3.2 s from the SPL
banner). In Linux, the kernel's random number generator is ready 1.7 s sooner;
the serial login moved by less than the spread between boots.

### How it is measured

The boot is measured in two parts, each with the clock that sees it.

| Part | From → to | Clock | Tool |
|---|---|---|---|
| Firmware | `U-Boot SPL` banner → `Starting kernel ...` | host, stamping each serial line | `tests/boot_timeline.py` |
| Linux | kernel start → `serial-getty@ttymxc1.service` active | board (`CLOCK_MONOTONIC`, same as dmesg) | `systemctl show -p ActiveEnterTimestampMonotonic` |

- The Linux part ends at the serial getty, not at `multi-user.target`, which
  also waits for dbus, avahi and ofono and is not when a user can log in.
- `boot_timeline.py` runs on Windows. Under WSL the host clock ran about 6 %
  slow against both the board and an HTTP `Date` header, with either
  clocksource; Windows matched the board.
- The host-side time to `login:` is not used. Starting the getty sends
  terminal queries (`ESC[6n`, XTGETTCAP) to the console, which nothing on the
  host answers, and the login banner follows about 2 s later; the result
  varies by more than 1 s between boots. systemd 259.5 sends the `ESC[6n`
  queries and waits up to 333 ms for each reply (`CONSOLE_REPLY_WAIT_USEC`,
  `src/basic/terminal-util.c:48`). Where the XTGETTCAP query comes from, and
  how the 2 s divides among the queries, was not traced.
- The two parts are not added into one boot time. They were measured on
  different builds (the Linux part on 2026-10-15, the firmware part on
  2026-10-16) with different clocks, and U-Boot prints `Starting kernel` about
  0.3 s before the kernel's clock starts at 0, a gap estimated from a fit, not
  measured.
- Kernel configuration: the layer's `debug.cfg` (dynamic debug, ftrace) is on.
  These numbers are not comparable with the Sprint 5 baseline.
- Every figure is the median of three boots of the same image.

### Results

Firmware, SPL banner → `Starting kernel` (s):

| Stage | Before | After |
|---|---|---|
| SPL → `Hit any key to stop autoboot` | 1.63 | 1.68 |
| autoboot countdown | 4.92 | 0.92 |
| `bootflow scan` → `Starting kernel` | 2.56 | 0.58 |
| **Total** | **9.12** | **3.18** |

Linux, kernel start → (s):

| Configuration | serial getty | `crng init done` |
|---|---|---|
| Before | 10.43 | 8.93 |
| Wi-Fi driver left out, `caam_jr` loaded early | 10.20 | 7.20 |

`Run /sbin/init` came at 4.34–4.39 s in all six boots, before and after.

### What changed

| Change | Commit | Effect |
|---|---|---|
| Leave the NXP Wi-Fi driver (moal) and its firmware out of the image; load `caam_jr` from `modules-load.d` | `6d22c1c` `meta-yongchun-bsp/conf/machine/yongchun.conf` | `crng init done` 1.6–1.7 s earlier in every boot. Serial getty 0.23 s earlier, which is inside the 0.3 s spread between boots |
| U-Boot: autoboot delay 5 s → 1 s; scan the SD card first; `bootmeths=extlinux` | `2e40266` (ADR-0008) | 5.94 s off the firmware part |

**Wi-Fi and the CRNG.** The board is headless and uses Ethernet. With moal,
`systemd-modules-load` took about 1.5 s. Without moal, `crng init done` came
only at 10.4 s, and dbus and avahi became active right after it, later than
with moal. The CAAM hardware RNG (`rng-caam`) registered only at 11.4 s,
because udev loaded `caam_jr` late; loaded from `modules-load.d`, it registers
at about 7.3 s and `crng init done` follows. Loading `caam_jr` early alone left
the getty where it was. What these show is timing, not mechanism: that moal's
interrupts fed the CRNG, that dbus and avahi blocked on it, and how much
`rng-caam` contributes have not been traced in the kernel or systemd source.

**U-Boot.** The countdown was this layer's own setting (5 s, raised from NXP's
2 s for a reason that was never measured). `bootflow scan` ran the global
`efi_mgr` bootmeth and brought up USB, finding nothing on either, before
reaching the SD card. See ADR-0008.

### Where the time goes now

Each row from its own measurement (see above); they are not a single boot.

| Part | s |
|---|---|
| SPL → `Starting kernel` (host) | 3.2 |
| `Starting kernel` → kernel clock 0 (estimated) | about 0.3 |
| kernel start → `Run /sbin/init` (dmesg) | 4.4 |
| `/sbin/init` → serial getty (board) | 5.8 |

Not looked at yet:

- The kernel's 4.4 s. `initcall_debug` has not been run.
- The 2 s of unanswered terminal queries before the serial login banner.
- `debug.cfg`: what a production kernel config would save.

### Reproducing

```
# Firmware part, from Windows (the board must accept ssh without a prompt)
uv run --no-project --with pyserial python tests\boot_timeline.py --port COM8 --reboot root@<board> --out boot.log

# Linux part, on the board after it boots
systemctl show -p ActiveEnterTimestampMonotonic --value serial-getty@ttymxc1.service
dmesg | grep 'crng init done'
```

### References

- ADR-0008: U-Boot boot path
- ADR-0007: why the board boots through extlinux
- bsp-scratch `sources/build-logs/imx8mp/2026-10-15-boot-time-crng-moal-caam.md`
- bsp-scratch `sources/build-logs/imx8mp/2026-10-16-boot-time-uboot-timeline.md`

## OTA updates

The board updates itself from a signed `.swu` file and comes back to the old
system when the new one does not finish booting. Each update writes a full
boot partition and root file system into a second copy of the system (A/B);
U-Boot boots the new copy, counts the attempts, and switches back after three
that never report success. Tried on the board on 2026-11-18: one update kept,
one rolled back, two bad files refused. The design and the alternatives are in
ADR-0011.

### How it works

| Part | What it does | Where |
|---|---|---|
| SD card | GPT: bootA, rootA, bootB, rootB, data; imx-boot raw at 32 KiB; two copies of the U-Boot environment at 7 MiB | `meta-yongchun-bsp/files/wic/yongchun-ab.wks.in` |
| U-Boot | `bootslot` (`dualA` or `dualB`) picks the boot partition; `sysboot` reads that slot's `extlinux.conf`, whose `root=` comes from the environment. Boot counting with `bootlimit=3` and `altbootcmd` | `meta-yongchun-bsp/recipes-bsp/u-boot/u-boot-imx/0005-*.patch`, `fw_env.config` |
| `.swu` | `sw-description` and its signature, a FAT image of the boot partition, the ext4 root, both gzipped with a sha256 each | `meta-yongchun-distro/recipes-core/images/yongchun-update.bb`, `meta-yongchun-distro/recipes-bsp/yongchun-bootfs/` |
| SWUpdate | Checks the signature, writes both images into the slot that is not running, then sets `bootslot` to it, `upgrade_available=1`, `bootcount=0`. Does not reboot | `meta-yongchun-distro/recipes-support/swupdate/` (signature); `meta-yongchun-bsp/dynamic-layers/swupdate/recipes-support/swupdate/` (slot) |
| `yongchun-mark-good` | Late in boot, clears `upgrade_available` and `bootcount`: the slot is kept | `meta-yongchun-distro/recipes-support/yongchun-mark-good/` |

- **Which slot to write** comes from the device mounted at `/`
  (`/dev/mmcblk1p2` is A), not from `bootslot`: `bootslot` is the slot U-Boot
  starts next, which an update has already changed.
- **U-Boot saves the environment only during a trial.** While
  `upgrade_available` is set, each boot stores the incremented `bootcount`; when
  it exceeds `bootlimit`, U-Boot runs `altbootcmd`, which switches `bootslot`
  back, clears both variables and saves. A normal boot writes nothing.
- **The boot partition image** is built from the same `IMAGE_BOOT_FILES` list
  wic uses for bootA; its files are identical to bootA's (`diff -r`).
- **Signing**: RSA PKCS#1.5, 4096-bit key. The private key, its passphrase file
  and the public key stay on the build host; `kas/local.yml` gives their paths
  (`kas/local.yml.example` shows how to make them). Only the public key goes
  into the image, as `/etc/swu_public.pem`. A build without the key stops.

### Results

All on the SD card, with `.swu` files copied over `scp` and installed with
`swupdate-client`; nothing was flashed between tests.

| Test | What happened |
|---|---|
| Update A → B | U-Boot saved `bootcount` once and booted dualB; `yongchun-mark-good` ran; the environment read `dualB`, `0`, `0`. The next boot saved nothing |
| Rollback B → A | The service masked in the new rootA before rebooting, so A boots but never reports success. A booted with `bootcount` 1, 2, 3; on the fourth boot U-Boot printed `Boot limit reached on slot dualA, rolling back ...` and booted B, which read `dualB`, `0`, `0` |
| Unsigned `.swu` | Refused before anything was written: the second file was not `sw-description.sig`. The environment did not change |
| `sw-description` changed after signing | Refused: `EVP_DigestVerifyFinal failed`. The environment did not change |
| Signed `.swu`, A → B | `Verified OK`; B booted and was kept |

- **Every reset in these runs was a `reboot`**: each U-Boot start followed the
  kernel's `reboot: Restarting system`, so the boot counts are the tests' own.
  On 2026-11-16 and 11-17 the board reset itself twice; the cause is not known
  (the power supply is suspected, not measured).
- **The first signed `.swu` was installed by a daemon that did not check
  signatures**, the one already on the board. From then on the board refuses
  unsigned ones.

### Not done

- **imx-boot (SPL, ATF, U-Boot) is not updated.** A power cut while writing it
  can leave the board unable to boot; AN13872 advises against it.
- **Power cut during an update** was not tried.
- **The new slot is kept once it reaches multi-user**, not after any check of
  what the product does.
- **SSH host keys and the machine ID** were regenerated after each update
  while they lived in the root file system. Since the read-only root put
  `/etc` on the data partition (next section), they are kept.
- Not tested: a changed image with an unchanged `sw-description`, a `.swu`
  signed with another key, replacing the key on boards already in use, how
  long an update takes.
- Only the SD card: the device and partition numbers are written for it, not
  for eMMC.
- No update server: the `.swu` is copied by hand.

### Reproducing

```
# build host (kas shell)
bitbake yongchun-image yongchun-update
scp tmp/deploy/images/yongchun/yongchun-update-yongchun.rootfs.swu root@<board>:/tmp/yongchun.swu

# board
lsblk -no PARTLABEL $(findmnt -no SOURCE /)      # the running slot
swupdate-client -v /tmp/yongchun.swu
fw_printenv bootslot upgrade_available bootcount
reboot
```

To see a rollback, before that `reboot`, mount the slot just written and mask
the service there:

```
mount /dev/mmcblk1p2 /mnt        # rootA; rootB is /dev/mmcblk1p4
ln -sf /dev/null /mnt/etc/systemd/system/yongchun-mark-good.service
umount /mnt
```

then reboot four times.

### References

- ADR-0011: A/B updates with SWUpdate; ADR-0008: U-Boot boot path;
  ADR-0007: overlays through extlinux
- NXP AN13872, Rev. 5: SWUpdate on i.MX
- bsp-scratch `sources/build-logs/imx8mp/2026-11-17-uboot-ab-slot-bootcount-and-fw-env.md`
- bsp-scratch `sources/build-logs/imx8mp/2026-11-17-ota-step2-gpt-ab-slots.md`
- bsp-scratch `sources/build-logs/imx8mp/2026-11-17-ota-step3-swupdate-rootfs-to-slot-b.md`
- bsp-scratch `sources/build-logs/imx8mp/2026-11-18-ota-step4-boot-partition-in-swu.md`
- bsp-scratch `sources/build-logs/imx8mp/2026-11-18-ota-step6-mark-good-and-rollback.md`
- bsp-scratch `sources/build-logs/imx8mp/2026-11-18-ota-step5-signed-swu.md`

## Read-only root

The root file system is mounted read-only, and what has to be written goes
elsewhere: `/etc` into an overlay on the data partition, kept across reboots
and updates; `/var/lib`, `/var/cache`, `/var/spool` and `/srv` into overlays
on a tmpfs, lost at each reboot. Tried on the board on 2026-11-27: a reboot,
an update from slot A to B, and five power pulls. The design and the
alternatives are in ADR-0012.

### How it works

| Part | What it does | Where |
|---|---|---|
| Kernel command line | `ro`, so the root is never mounted writable, and `init=/sbin/preinit` | `UBOOT_EXTLINUX_KERNEL_ARGS`, machine conf |
| `/sbin/preinit` | As PID 1: mounts `mmcblk1p5` at `/data`, mounts `/etc` as an overlay with its upper layer in `/data/overlay-etc/upper`, then execs `/sbin/init` | `overlayfs-etc` (oe-core), `OVERLAYFS_ETC_*` in the machine conf |
| volatile-binds | Mounts `/var/lib` and the others as overlays whose upper layer is in `/var/volatile`, a tmpfs | oe-core, with `read-only-rootfs` |
| Kernel | `CONFIG_OVERLAY_FS=y`, built in | `meta-yongchun-distro/dynamic-layers/fsl-bsp-release/recipes-kernel/linux/linux-imx/overlayfs.cfg` |
| Image | `IMAGE_FEATURES += "read-only-rootfs overlayfs-etc"`; `/data` created in the root as the mount point | `meta-yongchun-distro/recipes-core/images/yongchun-image.bb` |

- **Both slots share the upper layer of `/etc`.** SSH host keys, the machine
  ID and any configuration written at run time survive an update. The cost: a
  file changed at run time hides the version in any later image, and after a
  rollback the old slot sees what the new one wrote.
- **`read-only-rootfs` alone did not make the root read-only from the start.**
  The class appends `ro` to `APPEND`, which extlinux does not use; the
  arguments come from `UBOOT_EXTLINUX_KERNEL_ARGS`, `rootwait rw` by default.
- **The preinit is `/sbin/preinit`, not `/sbin/init`.** Replacing `/sbin/init`
  conflicts with `package-management`; it is also told not to remount the root
  writable to create its mount point.
- **overlayfs is built in**, because the preinit mounts it before anything
  loads modules. Before this, `overlay` was not in `/proc/filesystems`.
- **systemd-timesyncd waits for the volatile `/var/lib`**, where its state
  directory is. Without that it failed with `238/STATE_DIRECTORY` until the
  overlay was mounted, and on one boot gave up for the rest of it.
  `volatile-binds.bbappend` adds it to the mounting service's `Before=`, as
  oe-core already does for `systemd-random-seed`.

### Results

| Test | What happened |
|---|---|
| Mounts | `/` `ro`; `/etc` an overlay on `/data/overlay-etc/upper`; `/var/lib` an overlay on `/var/volatile/lib`. `touch /` fails with `Read-only file system` |
| Reboot | A file in `/etc` was kept, one in `/var/lib` was not. The machine ID and the SSH host key were the same; systemd generated the machine ID on the first boot only |
| Update A → B | The machine ID, the SSH host key and the file in `/etc` were the ones from A; `ssh` from the build host connected without a host key warning |
| Power pulls | Five on slot B, two while a loop appended to a file in `/data` with a `sync` after each line, three while idle. Each time the same slot booted, the root mounted read-only, and `/data` mounted after replaying its journal (`recovery complete`). The file held two runs, 1 to 1626 and 1 to 1537, with no number missing (3163 lines) |

- **Every mount of the root prints `orphan cleanup on readonly fs`**, on
  every boot, with or without a power pull. The image is ext4 with the
  `orphan_file` feature and is clean; why the kernel prints this for it was
  not looked into.

### Not done

- **Changing a file through an update** when that file is already in the upper
  layer of `/etc`: the image's version stays hidden. Not tried, and nothing
  handles it.
- **`ld.so.cache` is one such file already.** The image carries no
  `/etc/.updated`, so on its first boot systemd runs `ldconfig.service` and
  `systemd-update-done.service` ("Rebuild Dynamic Linker Cache", "Update is
  Completed" on the console). Both write into the upper layer: `ld.so.cache`,
  and `.updated` with the same timestamp as `/usr` (2011-04-05 on the
  board). Later boots, an update included, skip `ldconfig.service`
  (`ConditionNeedsUpdate=|/etc was not met`), so the cache from that first boot
  keeps hiding the image's. Seen on both cards on 2026-11-30. Nothing breaks
  yet: both caches list the same 404 libraries, one under `/usr/lib` and the
  other under `/lib`. It goes stale once the libraries change. Planned, not
  done: drop the `ldconfig` distro feature, so the cache comes only from the
  build.
- **When the data partition does not mount, the board boots anyway.** The
  preinit prints `PREINIT: Mounting </data> failed!` and starts init; `/etc`
  is then read-only, the machine ID is a transient one, and sshd cannot save
  its host keys (`Saving key "/etc/ssh/ssh_host_ecdsa_key.tmp" failed:
  Read-only file system`), so SSH does not come up and only the serial
  console shows why. Seen on 2026-11-30, when the end of the image had not
  been written to a card and the data partition held no ext4 file system. Nothing
  handles it.
- **A rollback** and **a power cut during an update** were not tried with the
  read-only root.
- `/data` filling up was not tried, and nothing limits what goes there.
- `/root` is read-only, so the state file wireplumber wrote there before can
  no longer be written; what wireplumber does about it was not checked.

### Reproducing

```
# board
cat /proc/cmdline
findmnt /; findmnt /etc; findmnt /data; findmnt /var/lib
touch /yongchun-test                              # Read-only file system
echo test > /etc/yongchun-test; echo test > /var/lib/yongchun-test
reboot
ls -l /etc/yongchun-test /var/lib/yongchun-test   # only the first
```

For a power pull, start a writer and pull the power:

```
( i=0; while true; do i=$((i+1)); echo $i >> /data/pull-test; sync; done ) &
```

then, after the next boot:

```
findmnt /; tail -3 /data/pull-test
dmesg | grep -E "EXT4-fs \(mmcblk1p[245]\)"
```

### References

- ADR-0012: read-only root; ADR-0011: A/B updates
- oe-core: `meta/classes-recipe/overlayfs-etc.bbclass`,
  `meta/classes-recipe/rootfs-postcommands.bbclass`,
  `meta/recipes-core/volatile-binds/`
- bsp-scratch `sources/build-logs/imx8mp/2026-11-27-read-only-root-overlayfs-etc.md`
  and its addendum; `2026-11-30-ld-so-cache-in-etc-overlay.md` and
  `2026-11-30-layer-split-build-and-board.md` (§3) for the two limits above

## Secure boot

Not enabled, and no fuse on this board has been programmed. The i.MX 8M Plus
uses HABv4: the boot ROM checks the SPL against a hash of the signing keys
burnt into fuses (`SRK_HASH`), the SPL checks the FIT image with U-Boot, ATF
and the device tree, and U-Boot can check a kernel. Both the key hash and the
fuse that closes the chip (`SEC_CONFIG[1]`) are one-time: a wrong hash leaves
a chip that does not boot, and a closed chip runs nothing but images signed
with those keys. With one board, none of that is tried.

Read on the board on 2026-11-27, from the U-Boot prompt, with `fuse read`
only:

| What | Read | Meaning |
|---|---|---|
| Bank 1, word 3 | `0x88000000` | bit 25, `SEC_CONFIG[1]`, is 0: the chip is open |
| `SRK_HASH`, banks 6 and 7 | all `0` | no key hash programmed |
| `hab_status` | `Unknown command` | U-Boot is built without `CONFIG_IMX_HAB` |

Beyond the fuses, enabling it would change this layer in four places. None of
it was tried:

- **imx-boot** would be signed with NXP's Code Signing Tool, in its two parts
  (SPL and FIT).
- **The kernel, the device tree and its overlays** are read from the boot
  partition by `extlinux.conf` and checked by nothing. They would go into a
  signed FIT, which replaces the overlay mechanism of ADR-0007.
- **The U-Boot environment** is on the SD card and not signed; `bootslot` and
  `rootpart` decide what boots. On a closed chip it would be limited to the
  variables the A/B update needs.
- **The root file system** is outside HAB. Checking it means dm-verity or the
  like; the read-only root is a precondition, and the `/etc` overlay on the
  data partition would stay outside it.

The signed `.swu` (OTA updates) is a separate key with a separate job: it
guards what an update brings in, not what the board boots.

### References

- NXP U-Boot `doc/imx/habv4/introduction_habv4.txt`,
  `doc/imx/habv4/guides/mx8m_secure_boot.txt`, at `6eeef838da` (the U-Boot on
  the board)
- bsp-scratch `sources/build-logs/imx8mp/2026-11-27-secure-boot-fuse-read.md`
