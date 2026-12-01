#!/bin/sh
# Run yocto-check-layer on the two layers of this repository (ADR-0014).
#
# Call it from a kas shell set up with kas/check-layer.yml, which leaves
# both layers out of BBLAYERS. yocto-check-layer finds the layers each one
# depends on (LAYERDEPENDS) only among the directories passed with
# --dependency, so every repository kas checked out next to the build
# directory is passed. --no-auto-dependency keeps those dependencies out of
# the test list: they are already in BBLAYERS and would only be reported as
# skipped.
#
# bitbake is not passed: its own tests carry layers named core,
# openembedded-layer, networking-layer and meta-python
# (lib/layerindexlib/tests/testdata/), and yocto-check-layer stops with
# "Collection ... found multiple times" when it finds those next to the real
# ones.
#
# kas writes each layer into bblayers.conf as ${TOPDIR}/../<repo>/<layer>
# (kas 5.5, libcmds.py:490-512). yocto-check-layer resolves the layers it
# finds with realpath (scripts/lib/checklayer/__init__.py:133) but decides
# whether one is already in BBLAYERS by comparing that with the unresolved
# path bitbake-layers prints (__init__.py:244-260), so it added
# meta-freescale a second time and bitbake stopped with "Found duplicated
# BBFILE_COLLECTIONS". The paths are resolved below before the tool runs;
# kas writes the file again the next time it starts.
#
# --machines gives the BSP layer's two machine tests something to compare:
# yongchun and the vendor machine it is derived from share a tune, so the
# tasks they share must have the same signatures (test_machine_signatures),
# and world must schedule with either (test_machine_world). Without it both
# tests are skipped.
#
# The log goes to $BUILDDIR/check-layer.log. yocto-check-layer's own exit
# status is not the verdict: two of its tests cannot pass with NXP's layers,
# and check-layer-gate.py decides from the log which failures are this
# repository's.
#
# Drafted by Claude.

set -eu

: "${BUILDDIR:?run this from a kas shell}"

layer_repo=$(cd "$(dirname "$0")/.." && pwd)
work_dir=$(cd "$BUILDDIR/.." && pwd)

deps=""
for d in "$work_dir"/*/; do
    d=${d%/}
    [ -e "$d/.git" ] || continue
    [ "$d" = "$layer_repo" ] && continue
    [ "${d##*/}" = bitbake ] && continue
    deps="$deps $d"
done

python3 - "$BUILDDIR/conf/bblayers.conf" <<'EOF'
import os, re, sys
path = sys.argv[1]
top = os.environ["BUILDDIR"]
with open(path) as f:
    text = f.read()
text = re.sub(r"\$\{TOPDIR\}/(\S+)",
              lambda m: os.path.realpath(os.path.join(top, m.group(1))), text)
with open(path, "w") as f:
    f.write(text)
EOF

# logging.FileHandler appends, and the gate reads the last run in the file:
# start empty, so a run that stops before its tests cannot pass on an older
# run's results.
rm -f "$BUILDDIR/check-layer.log"

status=0
# shellcheck disable=SC2086
yocto-check-layer \
    --no-auto-dependency \
    --output-log "$BUILDDIR/check-layer.log" \
    --machines yongchun imx8mp-lpddr4-frdm \
    --dependency $deps \
    -- "$layer_repo/meta-yongchun-bsp" "$layer_repo/meta-yongchun-distro" \
    || status=$?
echo "yocto-check-layer exited with $status; the gate decides:"

exec python3 "$layer_repo/scripts/check-layer-gate.py" \
    "$BUILDDIR/check-layer.log" "$layer_repo"
