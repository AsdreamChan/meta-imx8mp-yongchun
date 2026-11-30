# mount.sh (udev-extraconf-automount) mounts every new partition under
# /run/media unless /etc/fstab names it or a line in
# /etc/udev/mount.ignorelist.d/ matches its device name (mount.sh:31-37).
# Without this, the slot that is not running is mounted read-write at boot.
#
# Written by Claude.
# The directory is named, not ${PN}: := expands while bitbake parses this
# .inc, and PN comes from the file being parsed (FILE), which here is the
# .inc, so it reads "defaultpkgname" (ADR-0013).
FILESEXTRAPATHS:prepend := "${THISDIR}/udev-extraconf:"

SRC_URI += "file://sd-card.ignorelist"

do_install:append() {
    install -m 0644 ${UNPACKDIR}/sd-card.ignorelist \
        ${D}${sysconfdir}/udev/mount.ignorelist.d/sd-card.ignorelist
}

FILES:${PN}-automount += "${sysconfdir}/udev/mount.ignorelist.d/sd-card.ignorelist"
