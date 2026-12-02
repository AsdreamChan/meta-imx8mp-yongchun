#!/usr/bin/env python3
"""For every task whose signature differs between the vendor machine and
yongchun, follow bitbake-diffsigs down to the variable that changed, not
only the one task per recipe test_machine_signatures lists (ADR-0015).

Run by hand, not in CI (about an hour on the author's host): when the gate
reports a recipe that is not in scripts/check-layer-machine-baseline.txt,
when the machine conf changes, and when the pinned commits change. Inside a
kas shell with kas/check-layer.yml:
    python3 scripts/trace-machine-signatures.py <meta-imx8mp-yongchun>
A cause that is neither MACHINE nor a file this repository adds needs a
look before the recipe goes into the baseline.

Steps, as yocto-check-layer's test_machine_signatures does them
(openembedded-core/scripts/lib/checklayer/__init__.py:290-360,
cases/bsp.py:56-186): add meta-yongchun-bsp to bblayers.conf, run
"bitbake -k -S lockedsigs world" once per machine, compare locked-sigs.inc
per tune. Then, for every differing task except do_build, run
bitbake-diffsigs and keep the deepest "Hash for task dependency" and what
changed under it. Ends with a count per (recipe, change) of those leaves.

Changes conf/bblayers.conf; the next kas command writes it again.
Drafted by Claude, 2026-12-02.
"""
import collections
import os
import re
import shutil
import subprocess
import sys
import time

repo = os.path.realpath(sys.argv[1])
builddir = os.environ["BUILDDIR"]
machines = ["imx8mp-lpddr4-frdm", "yongchun"]


def run(cmd, show=True):
    print(f"\n$ {cmd}", flush=True)
    start = time.monotonic()
    r = subprocess.run(cmd, shell=True, cwd=builddir, capture_output=True, text=True)
    out = (r.stdout + r.stderr).rstrip()
    if show:
        print(out, flush=True)
    print(f"# exit {r.returncode}, {time.monotonic() - start:.0f} s", flush=True)
    return r.returncode, out


run(f"bitbake-layers add-layer {repo}/meta-yongchun-bsp")
run("bitbake-layers show-layers | grep -i yongchun")

sig_re = re.compile(r"^(?P<task>[^:]*:[^:]*):(?P<hash>[^:]*) .$")
assign_re = re.compile(r"^\s*(?P<var>\S+)\s*\+?=")
tune_re = re.compile(r"^SIGGEN_LOCKEDSIGS_t-(?P<tune>\S*)$")

tunes = {}  # tune -> task -> machine -> hash
for m in machines:
    sigs_file = os.path.join(builddir, "locked-sigs.inc")
    if os.path.exists(sigs_file):
        os.unlink(sigs_file)
    rc, out = run('BB_ENV_PASSTHROUGH_ADDITIONS="$BB_ENV_PASSTHROUGH_ADDITIONS '
                  'BB_SIGNATURE_HANDLER MACHINE" BB_SIGNATURE_HANDLER="OEBasicHash" '
                  f"MACHINE={m} bitbake -k -S lockedsigs world", show=False)
    print("\n".join(out.splitlines()[-15:]), flush=True)
    keep = os.path.join(builddir, f"locked-sigs-{m}.inc")
    shutil.copy(sigs_file, keep)
    print(f"# kept {keep}", flush=True)
    tune = None
    for line in open(sigs_file):
        line = line.strip()
        a = assign_re.search(line)
        if a:
            t = tune_re.search(a.group("var"))
            tune = t.group("tune") if t else None
            continue
        s = sig_re.match(line) if tune else None
        if s and not s.group("task").startswith("meta-world-pkgdata:"):
            tunes.setdefault(tune, {}).setdefault(s.group("task"), {})[m] = s.group("hash")

differ = []
for tune in sorted(tunes):
    for task, by_m in sorted(tunes[tune].items()):
        if len(by_m) == 2 and len(set(by_m.values())) > 1 and not task.endswith(":do_build"):
            differ.append((tune, task, by_m[machines[0]], by_m[machines[1]]))
print(f"\n# {len(differ)} tasks differ between {machines[0]} and {machines[1]}", flush=True)

dep_re = re.compile(r"^\s*Hash for task dependency (\S+?):(do_\w+) changed")
leaves = collections.Counter()
examples = {}
for i, (tune, task, a, b) in enumerate(differ, 1):
    pn, tn = task.split(":")
    rc, out = run(f"bitbake-diffsigs -t {pn} {tn} -s {a} {b}")
    lines = [l for l in out.splitlines() if not l.startswith("NOTE:")]
    leaf_task = task
    idx = -1
    for j, l in enumerate(lines):
        d = dep_re.match(l)
        if d:
            leaf_task, idx = f"{d.group(1)}:{d.group(2)}", j
    what = [l.strip() for l in lines[idx + 1:]
            if l.strip() and not l.strip().startswith("basehash changed")
            and not l.strip().startswith('"')]
    key = (leaf_task.split(":")[0], " | ".join(what)[:160] or "(no output)")
    leaves[key] += 1
    examples.setdefault(key, f"{tune} {task}")
    print(f"# [{i}/{len(differ)}] {tune} {task} -> {key[0]}: {key[1]}", flush=True)

print("\n# Summary: tasks per (recipe where the change is, what changed)")
for (leaf_pn, what), n in leaves.most_common():
    print(f"{n:5d}  {leaf_pn}: {what}    (e.g. {examples[(leaf_pn, what)]})")
