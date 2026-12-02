SUMMARY = "Headless BSP image for the FRDM-IMX8MPLUS"

require recipes-fsl/images/imx-image-core.bb

# Docker pulls containerd in as a runtime dependency; containerd cost 3.161 s
# of boot time in the baseline and a headless BSP has no use for either.
# Overriding the indirection is cleaner than removing the package name, which
# the package manager would reinstall to satisfy docker.
DOCKER:mx8-nxp-bsp = ""

# v4l2-ctl and media-ctl for the sprint 7 V4L2 driver work. media-ctl
# is a separate package of v4l-utils, so both are listed. vivid already
# arrives through kernel-modules in MACHINE_EXTRA_RRECOMMENDS, but a
# recommendation can be dropped when the image is trimmed; listing it
# here makes it a hard dependency.
IMAGE_INSTALL += "v4l-utils media-ctl kernel-module-vivid"

# The board's drivers (yongchun-tpg, yongchun-bh1750), gs_usb and the U-Boot
# environment file come from the machine conf's MACHINE_EXTRA_RRECOMMENDS:
# this image names no board package (ADR-0013).

# SocketCAN tools and examples for the sprint 8 CAN work. can-utils
# (candump, cansend) currently arrives with the vendor base image; it is
# listed so the tools survive a change there. can-demo is the C raw socket
# example and can-demo-python the Python one. vcan is listed for the same
# reason as vivid: it comes from this layer's kernel config fragment
# (can-vcan.cfg), and a recommendation alone can be dropped.
IMAGE_INSTALL += "can-utils can-demo can-demo-python"
IMAGE_INSTALL += "kernel-module-vcan"

# UDS over ISO-TP for the sprint 9 diagnostics work. can-utils packages
# the ISO-TP tools (isotpsend, isotprecv) separately, in can-utils-isotp,
# so they are listed on their own.
IMAGE_INSTALL += "uds-server can-utils-isotp"

# fw_printenv and fw_setenv, for the OTA boot counter in U-Boot's
# environment (ADR-0011). The board's /etc/fw_env.config comes with
# u-boot-imx-env, from the machine conf.
IMAGE_INSTALL += "libubootenv-bin"

# SWUpdate for A/B updates (ADR-0011): the daemon, and swupdate-client to
# hand it a .swu from the shell. yongchun-update packs the root file
# system as ext4.gz.
IMAGE_INSTALL += "swupdate swupdate-client"

# Clears upgrade_available late in boot, so U-Boot keeps an updated slot
# that boots (ADR-0011).
IMAGE_INSTALL += "yongchun-mark-good"

# A read-only root, with /etc as an overlay whose upper layer is on the data
# partition, shared by both slots (ADR-0012). The overlayfs-etc settings are
# in yongchun-distro.conf, the data partition's device in the machine conf. /data is the mount point the preinit uses; it has to
# exist in the image, because the preinit is told not to remount the root
# writable to create it (OVERLAYFS_ETC_CREATE_MOUNT_DIRS = "0").
#
# One setting is here instead: the preinit goes to /sbin/preinit and leaves
# /sbin/init alone. With the class default, overlayfs-etc conflicts with
# package-management (IMAGE_FEATURES_CONFLICTS_overlayfs-etc,
# meta/classes-recipe/overlayfs-etc.bbclass:35 at oe-core 42fa856), and
# image.bbclass stops the whole parse on it, not just this image. Set in the
# distro conf, it held only under yongchun-distro: yocto-check-layer parses
# this layer under another distro, with kas/yongchun.yml's package-management,
# and failed (2026-12-01). The kernel command line that calls /sbin/preinit
# stays in yongchun-distro.conf (UBOOT_EXTLINUX_KERNEL_ARGS).
OVERLAYFS_ETC_USE_ORIG_INIT_NAME = "0"
IMAGE_FEATURES += "read-only-rootfs overlayfs-etc"
ROOTFS_POSTPROCESS_COMMAND += "yongchun_data_mount_point"
yongchun_data_mount_point () {
    install -d -m 0755 ${IMAGE_ROOTFS}/data
}
IMAGE_FSTYPES += "ext4.gz"

export IMAGE_BASENAME = "yongchun-image"
