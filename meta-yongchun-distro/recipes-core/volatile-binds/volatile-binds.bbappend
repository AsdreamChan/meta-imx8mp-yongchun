# Everything this layer changes in volatile-binds is in volatile-binds-yongchun-distro.inc, and
# applies only when DISTRO is yongchun-distro: added to a build with another
# distro, this layer changes nothing (ADR-0013). An empty require is
# allowed: bitbake's include takes zero or more file names.
require ${@'volatile-binds-yongchun-distro.inc' if 'yongchun-distro' in (d.getVar('DISTROOVERRIDES') or '').split(':') else ''}
