#!/usr/bin/env python3
"""Keep XeroGram' internal ledger balance authoritative on desktop.

The upstream wallet engine refreshes the account from toncenter and writes the
on-chain balance into Session::_balanceNano. XeroGram GRAMs live in telesrv's
ledger, so that chain balance is zero and overwrites wallet.getState. The
engine may still use toncenter for fee preview and emulation; only the balance
shown and checked by the send flow must remain the ledger value.
"""
from pathlib import Path
import sys

OLD = """\t_engineStatus = mapped;
\t_engineRefreshedAt = crl::now();
\t_balanceNano = balance;
}"""

NEW = """\t_engineStatus = mapped;
\t_engineRefreshedAt = crl::now();
\t// XeroGram: wallet.getState is the balance authority. The engine refresh
\t// above reads toncenter, where these internal-ledger addresses have no
\t// on-chain coins, so copying that value here used to replace the real
\t// balance with zero. Keep the ledger value for display and send checks.
\t(void)balance;
}"""


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch_wallet_balance.py <wallet_session.cpp>")
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    if "XeroGram: wallet.getState is the balance authority" in text:
        print("wallet balance patch already applied")
        return
    count = text.count(OLD)
    if count != 1:
        raise SystemExit(f"expected one balance assignment block, found {count}")
    path.write_text(text.replace(OLD, NEW), encoding="utf-8")
    print("patched desktop wallet balance authority")


if __name__ == "__main__":
    main()
