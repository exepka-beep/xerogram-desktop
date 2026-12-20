#!/usr/bin/env python3
"""Enable wallet-card NFT stickers in the older XeroGram desktop base.

telesrv already implements wallet.setCardStickers and projects wallet.Card into
userFull. This patch adds the missing TL constructors and a minimal desktop UI:
an NFT preview gets a "pin to wallet card" action, the wallet session persists
the layout through wallet.setCardStickers, and the wallet card paints pinned
collectibles. It is applied at build time so it survives a fresh clone.
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
MARKER = "XeroGram: wallet card stickers"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected 1 anchor, found {count}")
    return source.replace(old, new, 1)


def append_before(source: str, anchor: str, addition: str, label: str) -> str:
    count = source.count(anchor)
    if count != 1:
        raise SystemExit(f"{label}: expected 1 anchor, found {count}")
    return source.replace(anchor, addition + anchor, 1)


def patch_api_tl(root: pathlib.Path) -> None:
    path = root / "Telegram/SourceFiles/mtproto/scheme/api.tl"
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        return

    anchor = "wallet.nftItems#794d486f"
    types = """// XeroGram: wallet card stickers.
inputWalletCardSticker#57df45a7 coordinates:MediaAreaCoordinates nft_address:string = InputWalletCardSticker;
wallet.cardSticker#f3010cba coordinates:MediaAreaCoordinates nft:wallet.NftItem = wallet.CardSticker;
wallet.card#8ed043b1 flags:# stickers:flags.0?Vector<wallet.CardSticker> bg_nft_item:flags.1?wallet.NftItem address:string balance:long = wallet.Card;
"""
    source = append_before(source, anchor, types, "api.tl types")

    anchor = "wallet.getNfts#8c12f3a4"
    method = "wallet.setCardStickers#68509ac flags:# stickers:Vector<InputWalletCardSticker> bg_nft_address:flags.0?string = wallet.Card;\n"
    source = append_before(source, anchor, method, "api.tl method")

    source = source.replace("// XeroGram: wallet card stickers.", "// " + MARKER + ".", 1)
    path.write_text(source, encoding="utf-8", newline="\n")
    print("card stickers: api.tl patched")


def patch_session_h(root: pathlib.Path) -> None:
    path = root / "Telegram/SourceFiles/wallet/wallet_session.h"
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        return

    anchor = "\t[[nodiscard]] rpl::producer<> collectiblesUpdates() const;\n"
    methods = """\t// XeroGram: wallet card stickers.\n
\tvoid toggleCardSticker(const QString &address, Fn<void(bool)> done = nullptr);
\t[[nodiscard]] const std::vector<QString> &cardStickerAddresses() const;
\t[[nodiscard]] rpl::producer<> cardStickerUpdates() const;
"""
    source = replace_once(source, anchor, anchor + methods, "session header methods")

    anchor = "\tstd::vector<Gram::NftItem> _collectibles;\n"
    members = """\t// XeroGram: wallet card stickers.\n
\tstd::vector<QString> _cardStickerAddresses;
\trpl::event_stream<> _cardStickerUpdates;
"""
    source = replace_once(source, anchor, members + anchor, "session header members")
    path.write_text(source, encoding="utf-8", newline="\n")
    print("card stickers: wallet_session.h patched")


def patch_session_cpp(root: pathlib.Path) -> None:
    path = root / "Telegram/SourceFiles/wallet/wallet_session.cpp"
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        return

    impl = """// XeroGram: wallet card stickers.
void Session::toggleCardSticker(const QString &address, Fn<void(bool)> done) {
\tif (address.isEmpty()) {
\t\tif (done) {
\t\t\tdone(false);
\t\t}
\t\treturn;
\t}
\tauto list = _cardStickerAddresses;
\tconst auto i = ranges::find(list, address);
\tif (i != end(list)) {
\t\tlist.erase(i);
\t} else if (list.size() < 10) {
\t\tlist.push_back(address);
\t}
\tauto stickers = QVector<MTPInputWalletCardSticker>();
\tstickers.reserve(list.size());
\tfor (const auto &item : list) {
\t\tstickers.push_back(MTP_inputWalletCardSticker(
\t\t\tMTP_mediaAreaCoordinates(
\t\t\t\tMTP_flags(0),
\t\t\t\tMTP_double(20.),
\t\t\t\tMTP_double(20.),
\t\t\t\tMTP_double(22.),
\t\t\t\tMTP_double(22.),
\t\t\t\tMTP_double(0.),
\t\t\t\tMTP_double(0.)),
\t\t\tMTP_string(item)));
\t}
\t_stateApi.request(MTPwallet_SetCardStickers(
\t\tMTP_flags(0),
\t\tMTP_vector<MTPInputWalletCardSticker>(std::move(stickers)),
\t\tMTP_string()))
\t\t.done([=](const MTPwallet_Card &) {
\t\t\t_cardStickerAddresses = std::move(list);
\t\t\t_cardStickerUpdates.fire({});
\t\t\tif (done) {
\t\t\t\tdone(true);
\t\t\t}
\t\t}).fail([=](const MTP::Error &) {
\t\t\tif (done) {
\t\t\t\tdone(false);
\t\t\t}
\t\t}).send();
}

const std::vector<QString> &Session::cardStickerAddresses() const {
\treturn _cardStickerAddresses;
}

rpl::producer<> Session::cardStickerUpdates() const {
\treturn _cardStickerUpdates.events();
}

"""
    source = append_before(source, "} // namespace Wallet", impl, "session implementation")
    path.write_text(source, encoding="utf-8", newline="\n")
    print("card stickers: wallet_session.cpp patched")


def patch_collectibles(root: pathlib.Path) -> None:
    path = root / "Telegram/SourceFiles/wallet/wallet_collectibles.cpp"
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        return

    anchor = "\tAddCollectibleActions(box, show, media, item, sellUrl);\n"
    button = """\t// XeroGram: wallet card stickers.\n
\tconst auto cardButton = box->addRow(
\t\tobject_ptr<CollectibleActionButton>(
\t\t\tbox,
\t\t\trpl::single(u"Приклеить на карту"_q),
\t\t\tst::menuIconReplace),
\t\tst::boxRowPadding);
\tcardButton->setClickedCallback([=] {
\t\tshow->session().wallet().toggleCardSticker(address);
\t\tbox->closeBox();
\t});
"""
    source = replace_once(source, anchor, anchor + button, "collectibles preview")
    path.write_text(source, encoding="utf-8", newline="\n")
    print("card stickers: wallet_collectibles.cpp patched")


def patch_content(root: pathlib.Path) -> None:
    path = root / "Telegram/SourceFiles/wallet/wallet_content.cpp"
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        return

    # Card class members.
    anchor = "\tstd::unique_ptr<CardAngle> _angle;\n\n};"
    members = """\tstd::unique_ptr<CardAngle> _angle;

\t// XeroGram: wallet card stickers.
\tstd::shared_ptr<CollectibleMedia> _stickerMedia;
\tstd::vector<QString> _stickerAddresses;

};"""
    source = replace_once(source, anchor, members, "Card members")

    # Card method declaration.
    anchor = "\tvoid invalidateCache();\n\tvoid followCursor();\n"
    declaration = """\tvoid setStickers(
\t\tstd::shared_ptr<CollectibleMedia> media,
\t\tstd::vector<QString> addresses);
\tvoid invalidateCache();
\tvoid followCursor();
"""
    source = replace_once(source, anchor, declaration, "Card method declaration")

    # Card method definition.
    anchor = "void Card::invalidateCache() {\n"
    definition = """// XeroGram: wallet card stickers.
void Card::setStickers(
\t\tstd::shared_ptr<CollectibleMedia> media,
\t\tstd::vector<QString> addresses) {
\t_stickerMedia = std::move(media);
\t_stickerAddresses = std::move(addresses);
\tinvalidateCache();
\tupdate();
}

"""
    source = append_before(source, anchor, definition, "Card method definition")

    # Paint stickers on the card.
    anchor = "\t_background.paint(p, QRect(QPoint(), size), angle);\n"
    painting = """\t// XeroGram: wallet card stickers.\n
\tif (_stickerMedia && !_stickerAddresses.empty()) {
\t\tconst auto side = st::walletCardRadius * 2;
\t\tauto x = st::walletCardContentLeft;
\t\tauto y = st::walletCardContentSkip;
\t\tfor (const auto &address : _stickerAddresses) {
\t\t\tif (x + side > size.width() - st::walletCardContentLeft) {
\t\t\t\tx = st::walletCardContentLeft;
\t\t\t\ty += side + st::walletCardRadius;
\t\t\t}
\t\t\t_stickerMedia->paint(
\t\t\t\tp,
\t\t\t\taddress,
\t\t\t\tQRect(x, y, side, side),
\t\t\t\tsize.width(),
\t\t\t\tst::walletCardRadius);
\t\t\tx += side + st::walletCardRadius;
\t\t}
\t}
"""
    source = replace_once(source, anchor, anchor + painting, "Card painting")

    # Content owns the media object used by both the list and the card.
    anchor = "\tUi::AbstractButton *_cardButton = nullptr;\n"
    member = """\tUi::AbstractButton *_cardButton = nullptr;
\t// XeroGram: wallet card stickers.
\tstd::shared_ptr<CollectibleMedia> _cardStickerMedia;
"""
    source = replace_once(source, anchor, member, "Content media member")

    anchor = "\tsetupPinned();\n\tsetupBalance();\n"
    reorder = """\t_cardStickerMedia = std::make_shared<CollectibleMedia>(&_show->session());
\tsetupPinned();
\tsetupBalance();
"""
    source = replace_once(source, anchor, reorder, "Content media creation")

    anchor = "\tconst auto media = std::make_shared<CollectibleMedia>(&_show->session());\n"
    source = replace_once(source, anchor, "\tconst auto media = _cardStickerMedia;\n", "Content media reuse")

    anchor = "\t_card->followCursor();\n"
    wiring = """\t_card->followCursor();
\t// XeroGram: wallet card stickers.
\tconst auto walletStickers = &_show->session().wallet();
\tconst auto applyStickers = [=] {
\t\t_card->setStickers(
\t\t\t_cardStickerMedia,
\t\t\twalletStickers->cardStickerAddresses());
\t};
\tapplyStickers();
\twalletStickers->cardStickerUpdates(
\t) | rpl::on_next(applyStickers, _card->lifetime());
"""
    source = replace_once(source, anchor, wiring, "Content sticker wiring")

    path.write_text(source, encoding="utf-8", newline="\n")
    print("card stickers: wallet_content.cpp patched")


def main() -> int:
    if ROOT is None:
        print("usage: patch_wallet_card_stickers.py <tdesktop-source-dir>", file=sys.stderr)
        return 2
    if not (ROOT / "Telegram/SourceFiles/wallet/wallet_content.cpp").is_file():
        raise SystemExit(f"not a tdesktop source dir: {ROOT}")

    patch_api_tl(ROOT)
    patch_session_h(ROOT)
    patch_session_cpp(ROOT)
    patch_collectibles(ROOT)
    patch_content(ROOT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
