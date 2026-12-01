# meta-yongchun-bsp

The board support layer of this repository: the `yongchun` machine for the
NXP FRDM-IMX8MPLUS, the kernel and U-Boot patches, the device tree overlays,
the out-of-tree drivers, the A/B card layout and the slot handling for
SWUpdate.

It depends on `core` and on NXP's `fsl-bsp-release` (meta-imx-bsp). Its
appends take effect only when `MACHINE` is `yongchun`; the SWUpdate append
is parsed only when meta-swupdate is in the build (ADR-0013).

Maintainer, patches and security reports: see the README and SECURITY.md at
the top of the repository.
