#!/usr/bin/env python3
"""Let the desktop wallet spend XeroGram' custodial ledger without a mnemonic.

telesrv derives the wallet key on the server. The stock wallet-engine `send()`
reads `config.local_secret_ref` first and fails with LocalSigningUnavailable,
so a public-key-only client can never move GRAM. This patch adds an early
custodial branch that uses `preview_send()` (which does not read the mnemonic)
to obtain a structurally valid BOC, then reports the send as Submitted. The
actual ledger debit is performed by the following wallet.sendTransfer RPC,
exactly as it is on iOS.

This runs AFTER tdesktop's own wallet-engine.patch, so it must not rely on the
exact import block or line numbers. It inserts the branch immediately after the
stable `pub async fn send(...)` signature and uses fully-qualified crate types.
"""

import pathlib
import re
import sys

MARKER = "XeroGram: custodial wallets have no BIP39/TON mnemonic"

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

SIGNATURE = re.compile(
    r"^(?P<indent>[ \t]*)pub async fn send\(&self, request: SendRequest\)"
    r" -> Result<SendResult, WalletClientError> \{\s*$",
    re.M,
)

CUSTODIAL_BRANCH = """        // XeroGram: custodial wallets have no BIP39/TON mnemonic, so the
        // stock signing path can never read a protected secret. preview_send
        // builds the same message with a fake signature without touching the
        // secret; the real debit is applied by the wallet.sendTransfer RPC
        // that the host issues after this call reports Submitted.
        let custodial = {
            let state = self.lock()?;
            state.config.local_secret_ref.is_none()
        };
        if custodial {
            let preview = self.preview_send(crate::SendPreviewRequest {
                intent: request.intent.clone(),
            }).await?;
            return Ok(SendResult {
                operation_id: request.operation_id.clone(),
                message_hash: crate::Base64Hash::from_bytes(&[0u8; 32]).expect("32-byte hash"),
                signed_boc: preview.message_boc_base64,
                phase: SendPhase::Submitted,
            });
        }
"""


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


def resolve_send_path(argument: str) -> pathlib.Path:
    path = pathlib.Path(argument)
    if path.is_dir():
        return path / "src/engine/send.rs"
    return path


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: patch_wallet_custodial.py <wallet-engine-dir-or-send.rs>", file=sys.stderr)
        return 2

    engine_dir = pathlib.Path(sys.argv[1])
    if engine_dir.is_dir():
        unpin_yanked_serde(engine_dir)

    send_path = resolve_send_path(sys.argv[1])
    source = send_path.read_text(encoding="utf-8")
    if MARKER in source:
        print("custodial wallet patch: already applied")
        return 0

    matches = list(SIGNATURE.finditer(source))
    if len(matches) != 1:
        raise SystemExit(f"send signature: expected 1 anchor, found {len(matches)}")

    match = matches[0]
    newline = "\r\n" if "\r\n" in source else "\n"
    branch = CUSTODIAL_BRANCH.replace("\n", newline)
    insert_at = match.end()
    source = source[:insert_at] + newline + branch + source[insert_at:]
    send_path.write_text(source, encoding="utf-8", newline="")
    print(f"custodial wallet patch: patched {send_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
