# The directory is named, not ${PN}: := expands while bitbake parses this
# .inc, and PN comes from the file being parsed (FILE), which here is the
# .inc, so it reads "defaultpkgname" (ADR-0013).
FILESEXTRAPATHS:prepend := "${THISDIR}/linux-imx:"

# Kernel features yongchun-distro needs, as configuration fragments on top of
# NXP's imx_v8_defconfig. The fragments for hardware on or around the board
# are in meta-yongchun-bsp (ADR-0013).

# CAN ISO-TP as a module, for the UDS work in week 9. can-isotp appears in
# none of the 27 layers, so it has to come from kernel configuration.
SRC_URI += "file://can-isotp.cfg"

# Dynamic debug and ftrace, for the sprint 7 driver work. The vendor
# defconfig sets neither. DYNAMIC_DEBUG needs DEBUG_FS or PROC_FS for
# its control file; DEBUG_FS is already set. This changes the kernel
# that boot time is measured on: numbers taken with it are not
# comparable with the sprint 5 baseline.
SRC_URI += "file://debug.cfg"

# vivid, the kernel's virtual capture driver, as a known-good V4L2
# source to compare the sprint 7 driver against. The vendor defconfig
# sets MEDIA_SUPPORT_FILTER, which leaves MEDIA_TEST_SUPPORT off, and
# drivers/media/Kconfig sources test-drivers/Kconfig only under it, so
# both menu gates are listed or VIDEO_VIVID is dropped.
SRC_URI += "file://vivid.cfg"

# vcan, the virtual CAN interface, for the sprint 8 SocketCAN work. The
# vendor defconfig builds the CAN core and FlexCAN as modules, not vcan.
SRC_URI += "file://can-vcan.cfg"

# overlayfs for /etc on a read-only root (ADR-0012). Built in, not a
# module: the overlayfs-etc preinit mounts the overlay as PID 1, before
# anything loads modules. On the image before this, overlay was not in
# /proc/filesystems.
SRC_URI += "file://overlayfs.cfg"
