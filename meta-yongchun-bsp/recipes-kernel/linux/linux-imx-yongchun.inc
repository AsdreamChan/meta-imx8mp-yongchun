# The directory is named, not ${PN}: := expands while bitbake parses this
# .inc, and PN comes from the file being parsed (FILE), which here is the
# .inc, so it reads "defaultpkgname" (ADR-0013).
FILESEXTRAPATHS:prepend := "${THISDIR}/linux-imx:"

# Kernel configuration fragments: a fragment rather than a replacement
# defconfig, because KBUILD_DEFCONFIG points at imx_v8_defconfig inside the
# kernel tree, which NXP maintains. Fragments layer on top of it and keep
# working across vendor kernel updates. The ones for hardware on or around
# this board are here; the ones for features are in meta-yongchun-distro
# (ADR-0013).

# The gs_usb driver, for a candleLight-firmware USB-CAN adapter acting as the
# far end of the bus. The board has one CAN controller (flexcan1, wired to a
# TJA1051T/3 transceiver on header J27), so the other end has to be external.
#
# The adapter plugs into the board's own USB host rather than the development
# machine's, which keeps both interfaces on the same system and avoids
# forwarding a USB device into WSL2.
#
# Separate from can-isotp.cfg, now in meta-yongchun-distro: that one enables
# a protocol, this one a driver for a specific piece of hardware (ADR-0013).
SRC_URI += "file://can-usb.cfg"

# Carried as a patch series against the vendor tree rather than a fork. The
# kernel work tree keeps a vendor branch pinned at lf-6.18.20-2.0.0 and a
# yongchun branch on top; format-patch regenerates this file after a rebase.
SRC_URI += "file://0001-arm64-dts-imx8mp-frdm-drive-the-status-LED-from-the-.patch"
SRC_URI += "file://0002-arm64-dts-imx8mp-frdm-add-an-HD44780-LCD-behind-a-PC.patch"
SRC_URI += "file://0003-arm64-dts-imx8mp-frdm-move-the-HD44780-LCD-to-an-ove.patch"
SRC_URI += "file://0004-arm64-dts-imx8mp-frdm-add-an-external-LED-on-GPIO1_I.patch"
SRC_URI += "file://0005-arm64-dts-imx8mp-frdm-add-an-overlay-for-the-yongchu.patch"

# HD44780 16x2 character LCD behind a PCF8574 I2C backpack, for the
# sprint 6 device tree work. AUXDISPLAY is only the menu gate and adds
# no code, but HD44780 is skipped without it. GPIO_PCF857X is already
# set by the vendor defconfig; it is listed so the dependency survives
# a defconfig change. HD44780_COMMON is selected, so it is not listed.
SRC_URI += "file://hd44780.cfg"

# The BMP280 pressure and temperature sensor on I2C3, through the mainline
# IIO driver, for the sprint 7 IIO work. BMP280 selects both bus front ends,
# BMP280_I2C and BMP280_SPI, so both modules are built.
SRC_URI += "file://iio-bmp280.cfg"

# meta-imx sets LOCALVERSION directly, which kernel.bbclass exports for the
# kernel's own build. KERNEL_LOCALVERSION stays empty, and that is what
# do_shared_workdir saves for make-mod-scripts, whose `make prepare` then
# rewrites kernel.release in kernel-build-artifacts without "-2.0.0".
# Out-of-tree modules, NXP's included, got a vermagic that differs from
# uname -r and loaded only because MODVERSIONS skips the release string.
KERNEL_LOCALVERSION = "${LOCALVERSION}"
