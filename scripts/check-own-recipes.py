#!/usr/bin/env python3
"""Apply yocto-check-layer.bbclass's two rules to this repository's recipes
(ADR-0015).

test_world_inherit_class cannot reach this repository's recipes: parsing
stops at a recipe of meta-freescale's first (ADR-0014). This script parses
each recipe the two layers provide, and each recipe they append, with the
image's configuration, and checks the parsed result, so that what classes
add counts too:

- no package skips a QA test in CHECKLAYER_REQUIRED_TESTS through
  INSANE_SKIP;
- no task between do_fetch and do_build has [network] set, except the
  tasks in SSTATETASKS: sstate.bbclass sets [network] on every one of them,
  for fetching from sstate mirrors
  (openembedded-core meta/classes-global/sstate.bbclass:158-159).

Same logic as openembedded-core
meta/classes-global/yocto-check-layer.bbclass:17-57, plus the SSTATETASKS
exception. That class needs none: its anonymous function runs before the
one in sstate.bbclass that sets the flag, while this script reads the
recipe after parsing has finished. Checked on the author's host
(ADR-0015, Verification 4): with INHERIT=yocto-check-layer, can-demo
parses with no finding, and a recipe with do_compile[network] = "1" gets
"task do_compile has network enabled".

Run inside a kas shell with kas/yongchun.yml:
    python3 scripts/check-own-recipes.py <meta-imx8mp-yongchun>
Exits 1 when a recipe breaks a rule. Drafted by Claude, 2026-12-02.
"""
import os
import re
import shutil
import sys

bitbake = os.path.realpath(shutil.which("bitbake"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(bitbake)), "lib"))
import bb.tinfoil  # noqa: E402
import bb.utils  # noqa: E402

repo = os.path.realpath(sys.argv[1])
provided, appended = [], set()
for layer in ("meta-yongchun-bsp", "meta-yongchun-distro"):
    for root, _, files in os.walk(os.path.join(repo, layer)):
        for f in sorted(files):
            if f.endswith(".bb"):
                provided.append(os.path.join(root, f))
            elif f.endswith(".bbappend"):
                appended.add(re.split(r"[_.]", f, maxsplit=1)[0])


def check(d):
    required = set((d.getVar("CHECKLAYER_REQUIRED_TESTS") or "").split())
    skips = []
    for pkg in (d.getVar("PACKAGES") or "").split():
        skip = set((d.getVar("INSANE_SKIP") or "").split() +
                   (d.getVar("INSANE_SKIP:" + pkg) or "").split())
        if skip & required:
            skips.append(f"{pkg}: {' '.join(sorted(skip & required))}")
    sstate = set()
    for t in (d.getVar("SSTATETASKS") or "").split():
        sstate |= {t, t + "_setscene"}
    network, seen, stack = [], set(), {"do_build"}
    while stack:
        task = stack.pop()
        if task == "do_fetch":
            continue
        seen.add(task)
        stack |= {t for t in (d.getVarFlag(task, "deps") or []) if t not in seen}
        if bb.utils.to_boolean(d.getVarFlag(task, "network")) and task not in sstate:
            network.append(task)
    return len(required), skips, sorted(network), sorted(seen), len(sstate & seen)


with bb.tinfoil.Tinfoil() as tinfoil:
    tinfoil.prepare(quiet=2)
    targets = [(os.path.relpath(fn, repo), "provided", fn) for fn in provided]
    bad = 0
    for pn in sorted(appended):
        try:
            targets.append((pn, "appended", tinfoil.get_recipe_file(pn)))
        except Exception as e:  # noqa: BLE001
            print(f"{pn}: appended, not resolved: {e}")
            bad += 1
    for name, kind, fn in targets:
        d = tinfoil.parse_recipe_file(fn)
        nreq, skips, network, seen, nsstate = check(d)
        print(f"\n{name} ({kind}; {fn})")
        print(f"  CHECKLAYER_REQUIRED_TESTS: {nreq} tests; tasks walked from do_build: "
              f"{len(seen)}, of which in SSTATETASKS: {nsstate}")
        if not nreq:
            print("  CHECKLAYER_REQUIRED_TESTS is empty: nothing was checked")
            bad += 1
        print(f"  required tests in INSANE_SKIP: {skips or 'none'}")
        print(f"  tasks with [network], outside SSTATETASKS: {network or 'none'}")
        bad += bool(skips or network)
    print(f"\n{len(targets)} recipes checked, {bad} with a finding")
    sys.exit(1 if bad or not targets else 0)
