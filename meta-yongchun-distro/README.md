# meta-yongchun-distro

The distro layer of this repository: the `yongchun-distro` distro, the
images (`yongchun-image`, and `yongchun-update` for the signed `.swu`), the
read-only root with `/etc` on the data partition, the SWUpdate settings and
the example programs.

It depends on `core`, NXP's `fsl-sdk-release` (meta-imx-sdk) and
meta-swupdate. Its appends take effect only when `DISTRO` is
`yongchun-distro`; the kernel append is parsed only when NXP's
`fsl-bsp-release` is in the build (ADR-0013).

Maintainer, patches and security reports: see the README and SECURITY.md at
the top of the repository.
