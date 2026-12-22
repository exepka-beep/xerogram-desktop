#!/usr/bin/env python3
"""Keep the upstream wallet engine buildable with published serde versions."""

import pathlib
import re
import sys

# wallet-engine pins serde to an exact version. 1.0.229 was yanked from
# crates.io, and Cargo refuses to resolve a yanked release even when a lock
# file names it. 1.0.230 is the next published release with the same API and
# the same syn 3 dependency chain, so moving the pin is a no-op for the code.
SERDE_YANKED = "=1.0.229"
SERDE_FIXED = "=1.0.230"
SERDE_PACKAGES = {
    "serde": "8437a8b4601ee770ce0c773480d21c760ee62f8fd64acfa662c4ab70a984f7a9",
    "serde_core": "10d1b8f4d9b0d838d1d99669695e4f1624eee663c864b8082bf19e9ee97d9d28",
    "serde_derive": "b0ae7ca74a3d1f19b1f0505dd53c9be96d8f4b54175516764124da7422cfb85e",
}

def unpin_yanked_serde(engine_dir: pathlib.Path) -> None:
    """Move wallet-engine off serde 1.0.229, which crates.io has yanked.

    Cargo rejects a yanked release during resolution even if the lock file
    already names it, so the desktop build fails before compiling anything.
    Both the root lock and the bindgen workspace lock are rewritten together:
    the bindgen step runs with `--locked` and would otherwise fail later.
    """
    manifest = engine_dir / "Cargo.toml"
    if manifest.is_file():
        text = manifest.read_text(encoding="utf-8")
        if SERDE_YANKED in text:
            text = re.sub(
                r'(serde\s*=\s*\{\s*version\s*=\s*")=1\.0\.229(")',
                r"\g<1>=1.0.230\g<2>",
                text,
                count=1,
            )
            manifest.write_text(text, encoding="utf-8", newline="")
            print("serde: pin moved from 1.0.229 to 1.0.230")

    for relative in ("Cargo.lock", "bindgen/cpp/Cargo.lock"):
        lock = engine_dir / relative
        if not lock.is_file():
            continue
        text = lock.read_text(encoding="utf-8")
        original = text
        for name, checksum in SERDE_PACKAGES.items():
            pattern = re.compile(
                r'(\[\[package\]\]\nname = "' + re.escape(name) +
                r'"\nversion = ")1\.0\.229("\nsource = "[^"]+"\nchecksum = ")[0-9a-f]{64}(")'
            )
            text = pattern.sub(
                lambda m: m.group(1) + "1.0.230" + m.group(2) + checksum + m.group(3),
                text,
            )
        if text != original:
            lock.write_text(text, encoding="utf-8", newline="")
            print(f"serde: {relative} updated for 1.0.230")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not pathlib.Path(sys.argv[1]).is_dir():
        raise SystemExit("usage: patch_wallet_custodial.py <wallet-engine-dir>")
    unpin_yanked_serde(pathlib.Path(sys.argv[1]))
