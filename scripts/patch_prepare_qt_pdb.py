#!/usr/bin/env python3
"""Prepare.py fixes: Qt 6.11 debug info and the custodial wallet-engine patch.

Why the Qt part
---------------
`configure -force-debug-info` turns a Release Qt build into RelWithDebInfo and
makes cl.exe write PDB files. On this toolchain (Qt 6.11.2, MSVC 14.44, Ninja)
`qtmultimedia` dies on

    DeviceDiscoverySupportPrivate_autogen/mocs_compilation_RelWithDebInfo.cpp
    fatal error C1083: Cannot open compiler generated file: ''

An explicit `-D CMAKE_MSVC_DEBUG_INFORMATION_FORMAT=ProgramDatabase` produced a
valid `/Fd...` command line but the same C1083: the path was relative and the
target directory did not exist yet. Debug symbols for Qt are not needed here
(crash reports are disabled), so the flag is simply removed.

Why the custodial patch location matters
----------------------------------------
Upstream `prepare.py` has a very first stage:

    stage('patches', '''
        git clone https://github.com/desktop-app/patches.git
        cd patches
        git checkout <sha>
    ''')

Every stage starts with `if exist <name> rmdir /Q /S <name>`, so on a cold
cache that stage **deletes the whole `Libraries/win64/patches` directory** and
clones upstream into it. Putting our files there before `prepare.py` runs only
works when the `patches` stage happens to be SKIPPING (warm cache) — on a cold
cache they are erased and the run dies at the `wallet-engine` stage with

    [ERROR] Nothing found: patches/wallet-engine-custodial.patch

Therefore our two files live in `TBuild/xerogram-patches/`, a sibling of
`Libraries/` that prepare.py never manages. Dependency patterns are globbed
from `Libraries/win64` and therefore use `../../xerogram-patches/...`; the
applier command runs from `Libraries/win64/wallet-engine` and therefore uses
`../../../xerogram-patches/...`. Using the same prefix in both places is a
bug: the glob silently matches nothing and prepare.py dies on cold cache.

The script is idempotent and also migrates prepare.py files patched by the old
version (which referenced `patches/...`).
"""
import re
import sys

STALE = "-D CMAKE_MSVC_DEBUG_INFORMATION_FORMAT=ProgramDatabase"
FORCE = re.compile(r"^[ \t]*-force-debug-info[ \t]*[\^\\][ \t]*\r?\n", re.M)

DEP_BASE = "depends:patches/wallet-engine.patch"

# `computeCacheKey()` globs dependencies with libsDir as the anchor.
# libsDir == <TBuild>/Libraries/win64, so two parents reach <TBuild>.
DEP_SAFE_DIR = "../../xerogram-patches"
# Stage commands run in libsDir/<stage>; wallet-engine's commands `cd` into
# libsDir/wallet-engine before the applier is called, hence three parents.
CMD_SAFE_DIR = "../../../xerogram-patches"

OLD_DEP_EXPANDED = (
    "depends:patches/wallet-engine.patch\n"
    "depends:patches/wallet-engine-custodial.patch"
)
OLD_DEP_EXPANDED_SCRIPT = (
    "depends:patches/wallet-engine.patch\n"
    "depends:patches/wallet-engine-custodial.patch\n"
    "depends:patches/patch_wallet_custodial.py"
)
NEW_DEP = (
    "depends:patches/wallet-engine.patch\n"
    f"depends:{DEP_SAFE_DIR}/wallet-engine-custodial.patch\n"
    f"depends:{DEP_SAFE_DIR}/patch_wallet_custodial.py"
)

OLD_APPLY = (
    "    git apply ../patches/wallet-engine.patch\n"
    "    git apply ../patches/wallet-engine-custodial.patch\n"
)
OLD_APPLY_SCRIPT = (
    "    git apply ../patches/wallet-engine.patch\n"
    "    python ../patches/patch_wallet_custodial.py .\n"
)
NEW_APPLY = (
    "    git apply ../patches/wallet-engine.patch\n"
    f"    python {CMD_SAFE_DIR}/patch_wallet_custodial.py .\n"
)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: patch_prepare_qt_pdb.py <prepare.py>", file=sys.stderr)
        return 2
    path = sys.argv[1]
    with open(path, encoding="utf-8") as handle:
        text = handle.read()

    changed = False
    if STALE in text:
        text = text.replace(" ^\n        " + STALE, "", 1)
        text = text.replace(STALE, "", 1)
        changed = True
        print("убрана строка ProgramDatabase от прошлого патча")

    text, removed = FORCE.subn("", text)
    if removed:
        changed = True
        print(f"убрано -force-debug-info: {removed}")

    # Migrate a prepare.py produced by the previous version of this script.
    if OLD_DEP_EXPANDED_SCRIPT in text:
        text = text.replace(OLD_DEP_EXPANDED_SCRIPT, NEW_DEP)
        changed = True
        print("пути custodial-патча обновлены на xerogram-patches")
    elif OLD_DEP_EXPANDED in text:
        count = text.count(OLD_DEP_EXPANDED)
        if count != 2:
            raise SystemExit(f"custodial dependency: expected 2 anchors, found {count}")
        text = text.replace(OLD_DEP_EXPANDED, NEW_DEP)
        changed = True
        print("пути custodial-патча обновлены на xerogram-patches")
    elif NEW_DEP in text:
        pass
    else:
        count = text.count(DEP_BASE)
        if count != 2:
            raise SystemExit(f"custodial dependency: expected 2 anchors, found {count}")
        text = text.replace(DEP_BASE, NEW_DEP)
        changed = True
        print("добавлен custodial-патч wallet-engine в prepare.py")

    if OLD_APPLY_SCRIPT in text:
        text = text.replace(OLD_APPLY_SCRIPT, NEW_APPLY, 1)
        changed = True
    elif OLD_APPLY in text:
        text = text.replace(OLD_APPLY, NEW_APPLY, 1)
        changed = True
    elif NEW_APPLY in text:
        pass
    else:
        base = "    git apply ../patches/wallet-engine.patch\n"
        if text.count(base) != 1:
            raise SystemExit("custodial apply: expected 1 anchor")
        text = text.replace(base, NEW_APPLY, 1)
        changed = True

    if NEW_DEP not in text or NEW_APPLY not in text:
        raise SystemExit("custodial patch was not installed correctly")

    if not changed:
        print("already patched")
        return 0

    if "-force-debug-info" in text:
        print(
            "ВНИМАНИЕ: остались вхождения -force-debug-info в других формах",
            file=sys.stderr,
        )

    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    print("patched")
    return 0


if __name__ == "__main__":
    sys.exit(main())
