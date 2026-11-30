# Everything this layer changes in udev-extraconf is in udev-extraconf-yongchun.inc, and
# applies only when MACHINE is yongchun: added to a build for another
# machine, this layer changes nothing (ADR-0013). An empty require is
# allowed: bitbake's include takes zero or more file names.
require ${@'udev-extraconf-yongchun.inc' if 'yongchun' in (d.getVar('MACHINEOVERRIDES') or '').split(':') else ''}
