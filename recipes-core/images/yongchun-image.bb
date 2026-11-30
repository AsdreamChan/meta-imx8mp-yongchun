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

# The test pattern generator for the V4L2 driver work. The device tree
# nodes come from the default imx8mp-frdm-tpg.dtb, and udev loads the
# module by modalias at boot. The recipe name, not kernel-module-yongchun-tpg:
# that name only exists after packaging, and at parse time bitbake resolves
# kernel-module-* to the kernel recipe through its PACKAGES_DYNAMIC.
IMAGE_INSTALL += "yongchun-tpg"
IMAGE_INSTALL += "yongchun-bh1750"

# SocketCAN tools and examples for the sprint 8 CAN work. can-utils
# (candump, cansend) currently arrives with the vendor base image; it is
# listed so the tools survive a change there. can-demo is the C raw socket
# example and can-demo-python the Python one. vcan and gs_usb are listed
# for the same reason as vivid: they come from this layer's kernel config
# fragments (can-vcan.cfg, can-usb.cfg), and a recommendation alone can be
# dropped.
IMAGE_INSTALL += "can-utils can-demo can-demo-python"
IMAGE_INSTALL += "kernel-module-vcan kernel-module-gs-usb"

# UDS over ISO-TP for the sprint 9 diagnostics work. can-utils packages
# the ISO-TP tools (isotpsend, isotprecv) separately, in can-utils-isotp,
# so they are listed on their own.
IMAGE_INSTALL += "uds-server can-utils-isotp"

# fw_printenv and fw_setenv, for the OTA boot counter in U-Boot's
# environment (ADR-0011). u-boot-imx-env carries /etc/fw_env.config and
# the default environment.
IMAGE_INSTALL += "libubootenv-bin u-boot-imx-env"

# SWUpdate for A/B updates (ADR-0011): the daemon, and swupdate-client to
# hand it a .swu from the shell. yongchun-update packs the root file
# system as ext4.gz.
IMAGE_INSTALL += "swupdate swupdate-client"

# Clears upgrade_available late in boot, so U-Boot keeps an updated slot
# that boots (ADR-0011).
IMAGE_INSTALL += "yongchun-mark-good"

# A read-only root, with /etc as an overlay whose upper layer is on the data
# partition, shared by both slots (ADR-0012). The overlayfs-etc settings are
# in the machine conf. /data is the mount point the preinit uses; it has to
# exist in the image, because the preinit is told not to remount the root
# writable to create it (OVERLAYFS_ETC_CREATE_MOUNT_DIRS = "0").
IMAGE_FEATURES += "read-only-rootfs overlayfs-etc"
ROOTFS_POSTPROCESS_COMMAND += "yongchun_data_mount_point"
yongchun_data_mount_point () {
    install -d -m 0755 ${IMAGE_ROOTFS}/data
}
IMAGE_FSTYPES += "ext4.gz"

# The boot partition takes the overlays from yongchun-overlays' deploy
# directory (IMAGE_BOOT_FILES in the machine conf).
do_image_wic[depends] += "yongchun-overlays:do_deploy"

export IMAGE_BASENAME = "yongchun-image"
