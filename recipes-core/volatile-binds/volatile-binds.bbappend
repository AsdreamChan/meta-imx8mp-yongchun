# On a read-only root (ADR-0012), systemd-timesyncd's StateDirectory under
# /var/lib cannot be set up until /var/lib is the volatile overlay. Without
# an order between the two, timesyncd starts first, fails with
# 238/STATE_DIRECTORY, and once its restart limit is reached stays down for
# the boot. oe-core's recipe orders systemd-random-seed after the same
# service the same way.
do_compile:append () {
    sed -i -e "/^Before=/s/\$/ systemd-timesyncd.service/" var-volatile-lib.service
}
