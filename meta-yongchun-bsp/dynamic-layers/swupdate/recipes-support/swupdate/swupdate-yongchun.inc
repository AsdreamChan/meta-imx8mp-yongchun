# Which A/B slot SWUpdate writes (ADR-0011): 09-yongchun-slot names it
# from the partition mounted at /, so it knows this board's SD card
# partitions. In this layer, and only when meta-swupdate is present
# (BBFILES_DYNAMIC); signing is in meta-yongchun-distro (ADR-0013).
#
# Written by Claude.
# The directory is named, not ${PN}: := expands while bitbake parses this
# .inc, and PN comes from the file being parsed (FILE), which here is the
# .inc, so it reads "defaultpkgname" (ADR-0013).
FILESEXTRAPATHS:prepend := "${THISDIR}/swupdate:"

SRC_URI += "file://09-yongchun-slot"

do_install:append() {
    install -m 0644 ${UNPACKDIR}/09-yongchun-slot ${D}${libdir}/swupdate/conf.d/
}
