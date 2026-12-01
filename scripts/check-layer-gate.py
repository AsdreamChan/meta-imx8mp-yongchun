#!/usr/bin/env python3
"""Decide whether a yocto-check-layer run passes for this repository (ADR-0014).

yocto-check-layer runs over every layer in the build, and two of its tests
cannot pass with NXP's layers whatever this repository does:

- test_world_inherit_class parses every recipe in the build with
  yocto-check-layer.bbclass. meta-freescale's merge-files skips a QA test
  the Yocto Project requires, and parsing stops there, before this
  repository's recipes are reached. It may fail only on recipes outside this
  repository; the two rules it checks are checked here instead, on this
  repository's files (no INSANE_SKIP, no [network] task flag).
- test_machine_signatures compares the tasks yongchun and
  imx8mp-lpddr4-frdm share. Recipes that build against the kernel differ
  between any two machines with different kernels. It may fail only on
  recipes this repository neither provides nor appends, plus the ones in
  KNOWN below.

Every other test has to pass or be skipped.

Usage: check-layer-gate.py <yocto-check-layer output log> <repository>

Drafted by Claude.
"""

import os
import re
import sys

# This repository's own failures that are known and not fixed yet. Each one
# says where the fix is planned; remove it once the fix is in.
KNOWN = {
    "test_machine_signatures": {
        # The BSP layer's bbappends add yongchun's files to these two
        # tune-specific recipes, so their output depends on MACHINE (fifth
        # local run, 2026-12-01). The fix, a MACHINE_ARCH recipe for the
        # two files, is a Backlog story; not scheduled yet.
        "swupdate", "udev-extraconf",
    },
}

ALLOWED_TO_FAIL = {"test_world_inherit_class", "test_machine_signatures"}

TEST = re.compile(r"^INFO: (test_\w+|setUpClass) \(")
RESULT = re.compile(r"^INFO:  \.\.\. (ok|FAIL|ERROR|skipped.*)$")
LAYER = re.compile(r"^INFO: Starting to analyze: (\S+)")
SECTION_END = re.compile(r"^INFO: (=+|Ran \d+ tests)")
ERROR_PATH = re.compile(r"^ERROR: (/\S+?):")
SIG_LINE = re.compile(r"^\s+\S+ ([^\s:]+):(do_\w+): [0-9a-f]+ \(")


def parse(log):
    """Return {layer: {test: (result, [detail lines])}}."""
    results = {}
    layer = test = None
    collecting = False
    for line in log.splitlines():
        m = LAYER.match(line)
        if m:
            layer, test, collecting = m.group(1), None, False
            results[layer] = {}
            continue
        if layer is None:
            continue
        if SECTION_END.match(line):
            collecting = False
            continue
        m = TEST.match(line)
        if m:
            test, collecting = m.group(1), False
            continue
        m = RESULT.match(line)
        if m and test:
            results[layer][test] = (m.group(1), [])
            collecting = True
            continue
        if collecting and test in results[layer]:
            results[layer][test][1].append(line)
    return results


def own_recipes(repo):
    """Recipe names this repository provides or appends."""
    names = set()
    for layer in ("meta-yongchun-bsp", "meta-yongchun-distro"):
        for root, _, files in os.walk(os.path.join(repo, layer)):
            for f in files:
                if f.endswith(".bb") or f.endswith(".bbappend"):
                    names.add(re.split(r"[_.]", f, maxsplit=1)[0])
    return names


def static_check(repo):
    """The two rules of yocto-check-layer.bbclass, on this repository."""
    problems = []
    for layer in ("meta-yongchun-bsp", "meta-yongchun-distro"):
        for root, _, files in os.walk(os.path.join(repo, layer)):
            for f in files:
                if not f.endswith((".bb", ".bbappend", ".inc", ".bbclass", ".conf")):
                    continue
                path = os.path.join(root, f)
                with open(path, encoding="utf-8") as fh:
                    for n, line in enumerate(fh, 1):
                        code = line.split("#", 1)[0]
                        if "INSANE_SKIP" in code or "[network]" in code:
                            problems.append(f"{os.path.relpath(path, repo)}:{n}: {line.strip()}")
    return problems


def judge(test, result, detail, repo, own):
    """Return (passed, note)."""
    if result == "ok" or result.startswith("skipped"):
        return True, ""
    if test not in ALLOWED_TO_FAIL or result != "FAIL":
        return False, "must pass"
    if test == "test_world_inherit_class":
        paths = {m.group(1) for m in map(ERROR_PATH.match, detail) if m}
        if not paths:
            return False, "failed without naming a recipe"
        ours = [p for p in paths if os.path.realpath(p).startswith(repo + os.sep)]
        if ours:
            return False, "this repository: " + ", ".join(sorted(ours))
        return True, "outside this repository: " + ", ".join(
            sorted(os.path.basename(p) for p in paths))
    # test_machine_signatures
    recipes = {m.group(1) for m in map(SIG_LINE.match, detail) if m}
    if not recipes:
        return False, "failed without naming a task"
    ours = recipes & own
    unknown = ours - set(KNOWN.get(test, ()))
    if unknown:
        return False, "this repository: " + ", ".join(sorted(unknown))
    note = f"{len(recipes)} recipes, none of this repository's"
    if ours:
        note = f"{len(recipes)} recipes; known: " + ", ".join(sorted(ours))
    return True, note


def main():
    log_path, repo = sys.argv[1], os.path.realpath(sys.argv[2])
    with open(log_path, encoding="utf-8", errors="replace") as f:
        results = parse(f.read())
    own = own_recipes(repo)
    ok = True

    for layer in ("meta-yongchun-bsp", "meta-yongchun-distro"):
        tests = results.get(layer)
        if not tests:
            print(f"{layer}: no test results in the log")
            ok = False
            continue
        for test, (result, detail) in sorted(tests.items()):
            passed, note = judge(test, result, detail, repo, own)
            ok &= passed
            mark = "pass" if passed else "FAIL"
            print(f"{mark}  {layer}  {test}: {result.split()[0]}" + (f" ({note})" if note else ""))

    problems = static_check(repo)
    for p in problems:
        print(f"FAIL  INSANE_SKIP or [network] in this repository: {p}")
    if not problems:
        print("pass  no INSANE_SKIP or [network] in this repository")
    ok &= not problems

    print("check-layer: " + ("pass" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
