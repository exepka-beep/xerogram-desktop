#!/usr/bin/env python3
"""Make the desktop gift export action move the gift into our wallet.

Upstream Telegram Desktop only knows how to open a Fragment URL for a unique
gift (payments.getStarGiftWithdrawalUrl). Self-hosted telesrv implements the
native payments.withdrawStarGift instead: it re-owns the collectible in the
in-app wallet after the 2FA check. Add the missing TL declaration, then use it
from the existing export dialog so the same button performs the wallet move.
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
SCHEME = pathlib.Path("Telegram/SourceFiles/mtproto/scheme/api.tl")
BOX = pathlib.Path("Telegram/SourceFiles/boxes/transfer_gift_box.cpp")

SCHEME_ANCHOR = "payments.getStarGiftWithdrawalUrl#d06e93a8 stargift:InputSavedStarGift password:InputCheckPasswordSRP = payments.StarGiftWithdrawalUrl;\n"
SCHEME_LINE = "payments.withdrawStarGift#ec2030ae flags:# keep_on_profile:flags.0?true stargift:InputSavedStarGift tmp_password:bytes = Bool;\n"

INCLUDE_ANCHOR = '#include "apiwrap.h"\n'
INCLUDE_NEW = '#include "apiwrap.h"\n#include "mtproto/details/mtproto_serialized_request.h"\n'

# The server declares tmp_password as bytes, while the cloud-password result is
# an MTPInputCheckPasswordSRP object. Serialize the TL object into those bytes.
SRP_BYTES = """MTP_bytes([&] {
\t\t\t\t\t\t\tconst auto serialized = MTP::details::SerializedRequest::Serialize(result.result);
\t\t\t\t\t\t\tconstexpr auto offset = MTP::details::SerializedRequest::kMessageBodyPosition;
\t\t\t\t\t\t\tconst auto count = serialized->size() - offset;
\t\t\t\t\t\t\tQByteArray passwordBytes;
\t\t\t\t\t\t\tpasswordBytes.append(
\t\t\t\t\t\t\t\treinterpret_cast<const char*>(serialized->constData() + offset),
\t\t\t\t\t\t\t\tint(count * sizeof(mtpPrime)));
\t\t\t\t\t\t\treturn passwordBytes;
\t\t\t\t\t\t}())"""

FIRST_OLD = """\tsession->api().request(
\t\tMTPpayments_GetStarGiftWithdrawalUrl(
\t\t\tApi::InputSavedStarGiftId(giftId),
\t\t\tMTP_inputCheckPasswordEmpty())
\t).fail([=](const MTP::Error &error) {
"""
FIRST_NEW = """\t// XeroGram: ask the server to move the gift into the in-app wallet.
\t// An empty tmp_password makes it issue the cloud-password challenge.
\tsession->api().request(
\t\tMTPpayments_WithdrawStarGift(
\t\t\tMTP_flags(MTPpayments_WithdrawStarGift::Flag::f_keep_on_profile),
\t\t\tApi::InputSavedStarGiftId(giftId),
\t\t\tMTP_bytes())
\t).fail([=](const MTP::Error &error) {
"""

SECOND_OLD = """\t\t\t\tusing ExportUrl = MTPpayments_StarGiftWithdrawalUrl;
\t\t\t\tsession->api().request(
\t\t\t\t\tMTPpayments_GetStarGiftWithdrawalUrl(
\t\t\t\t\t\tApi::InputSavedStarGiftId(giftId),
\t\t\t\t\t\tresult.result)
\t\t\t\t).done([=](const ExportUrl &result) {
\t\t\t\t\tUrlClickHandler::Open(qs(result.data().vurl()));
\t\t\t\t\twentToUrl();
\t\t\t\t\tif (box) {
\t\t\t\t\t\tbox->closeBox();
\t\t\t\t\t}
\t\t\t\t}).fail([=](const MTP::Error &error) {
"""
SECOND_NEW = """\t\t\t\tsession->api().request(
\t\t\t\t\tMTPpayments_WithdrawStarGift(
\t\t\t\t\t\tMTP_flags(MTPpayments_WithdrawStarGift::Flag::f_keep_on_profile),
\t\t\t\t\t\tApi::InputSavedStarGiftId(giftId),
\t\t\t\t\t\t""" + SRP_BYTES + """)
\t\t\t\t).done([=] {
\t\t\t\t\tshow->showToast(QString::fromUtf8("Gift moved to Wallet"));
\t\t\t\t\twentToUrl();
\t\t\t\t\tif (box) {
\t\t\t\t\t\tbox->closeBox();
\t\t\t\t\t}
\t\t\t\t}).fail([=](const MTP::Error &error) {
"""

LABEL_OLD = "return tr::lng_gift_transfer_via_blockchain(tr::now);"
LABEL_NEW = 'return QString::fromUtf8("Move to My Wallet");'


def replace_once(source: str, old: str, new: str, name: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit("expected one %s block, found %d" % (name, count))
    return source.replace(old, new, 1)


def main() -> None:
    if ROOT is None or not ROOT.is_dir():
        raise SystemExit("usage: patch_gift_wallet.py <source-dir>")

    scheme_path = ROOT / SCHEME
    scheme = scheme_path.read_text(encoding="utf-8")
    if SCHEME_LINE not in scheme:
        scheme = replace_once(scheme, SCHEME_ANCHOR, SCHEME_ANCHOR + SCHEME_LINE, "scheme anchor")
        scheme_path.write_text(scheme, encoding="utf-8", newline="\n")
    print("gift wallet: TL declaration added")

    box_path = ROOT / BOX
    source = box_path.read_text(encoding="utf-8")
    if "MTPpayments_WithdrawStarGift" in source:
        print("gift wallet: dialog already patched")
        return
    source = replace_once(source, INCLUDE_ANCHOR, INCLUDE_NEW, "serialized request include")
    source = replace_once(source, FIRST_OLD, FIRST_NEW, "password probe")
    source = replace_once(source, SECOND_OLD, SECOND_NEW, "password submit")
    source = replace_once(source, LABEL_OLD, LABEL_NEW, "row label")
    box_path.write_text(source, encoding="utf-8", newline="\n")
    print("gift wallet: export dialog patched")


if __name__ == "__main__":
    main()
