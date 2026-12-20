#!/usr/bin/env python3
"""Wire confirmed GRAM transfers into XeroGram's internal wallet API."""
from pathlib import Path
import sys


def patch(s):
    def edit(old, new):
        nonlocal s
        if s.count(old) != 1:
            raise ValueError(f"Expected one wallet anchor: {old[:70]}")
        s = s.replace(old, new, 1)

    edit('#include "wallet/wallet_session.h"', '''#include "wallet/wallet_session.h"
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QCryptographicHash>''')
    # Preserve the preview queue: settlePreview constructs the immutable
    # PreparedSend used by the confirmation dialog and the authorization gate.
    anchor = 'active.stage = PreviewState::Flight::Stage::Previewing;\n\tconst auto client = active.request.client;\n\tconst auto paired = !tonConnect'
    edit(anchor, '''// XeroGram: telesrv debits its internal ledger without a chain fee.
    if (!tonConnect) {
        finishPreview(flight, FeeResult{ .feeNano = 0 });
        return;
    }
    ''' + anchor)
    edit('const auto keyed = isPrivate && auth.valid();', '''if (isPrivate && !transfersCollectible) {
        // The ledger does not support private comments. Never send one as plain text.
        cancelFeeEstimate(owner);
        if (done) done(FeeResult{ .error = SendError::CommentEncryptionUnavailable });
        return;
    }
    const auto keyed = isPrivate && auth.valid();''')
    # XeroGram transfers do not use TON relayer offers.
    pair = "const auto paired = ordinary\n\t\t&& terms.eligible(args.amountNano, args.destination);"
    if s.count(pair) != 2:
        raise ValueError("Unexpected transfer fee gates")
    s = s.replace(pair, "const auto paired = false;")
    edit("""_submission->paired != terms.eligible(
\t\t\t\t\tamount,
\t\t\t\t\tprepared->args.destination)""", "_submission->paired")
    # Only ordinary wallet sends after sendRefusal, ReadAuthorized and durable registration.
    anchor = '\t\t.normalFeeAuthorized = true,\n\t};\n\t_engine->run(['
    edit(anchor, '''        .normalFeeAuthorized = true,
    };
    if (ordinary) {
        _sendState = SendState::Sending;
        if (!current()) return;
        submitTransfer(operationId, prepared, TransferSubmissionData{}, [=, this](TransferSubmissionAnswer answer) {
            if (!current()) return;
            if (answer.outcome == TransferSubmissionOutcome::Uncertain) {
                recordUnknown();
                return;
            }
            const auto accepted = answer.outcome == TransferSubmissionOutcome::Accepted;
            const auto status = accepted ? SendError::None
                : _submission->refusal.value_or(SendError::Rejected);
            retireSubmittedTransferRecord(operationId, identity);
            if (!persistSubmittedTransfers()) {
                LOG(("Wallet Error: could not persist completed ledger operation."));
            }
            finishPending();
            if (!weak) return;
            if (accepted) refreshState();
            if (weak && done) done(status);
        });
        return;
    }
    _engine->run([''')
    random = """auto randomId = base::RandomValue<uint64>();
    while (!randomId) {
        randomId = base::RandomValue<uint64>();
    }"""
    edit(random.replace('    ', '\t')+'\n\tconst auto messageId = prepared->nft', 'const auto messageId = prepared->nft')
    anchor = 'const auto amount = prepared->args.amountNano;\n\tconst auto ordinary = !prepared->tonConnect && !prepared->nft;'
    edit(anchor, anchor + '''
    auto randomId = base::RandomValue<uint64>();
    if (ordinary) randomId &= 0x7FFFFFFFFFFFFFFFULL;
    while (!randomId) {
        randomId = base::RandomValue<uint64>();
        if (ordinary) randomId &= 0x7FFFFFFFFFFFFFFFULL;
    }
    if (ordinary) {
        const auto &args = prepared->args;
        const auto address = FormatFriendly(args.destination, true);
        if (address.isEmpty() || amount <= 0 || _submission->paired
                || (!args.comment.text.isEmpty() && !args.comment.isPublic)) {
            refuse(SendError::InvalidRequest, u"WALLET_TRANSFER_INVALID"_q);
            return;
        }
        QJsonObject envelope;
        envelope.insert(u"version"_q, 2);
        envelope.insert(u"recipient_address"_q, address);
        envelope.insert(u"random_id"_q, qint64(randomId));
        envelope.insert(u"amount_nanoton"_q, qint64(amount));
        if (!args.comment.text.isEmpty()) {
            envelope.insert(u"comment"_q, args.comment.text);
        }
        data.normal = QJsonDocument(envelope).toJson(QJsonDocument::Compact);
        if (data.normal.size() > 4096) {
            refuse(SendError::DataInvalid, u"WALLET_TRANSFER_DATA_INVALID"_q);
            return;
        }
    }''')
    a=s.index('\tDEBUG_LOG(("Wallet Info: wallet.sendTransfer data_normal:')
    b=s.index('\tusing Flag = MTPwallet_SendTransfer::Flag;',a)
    s=s[:a]+'''    const auto ledgerHash = ordinary
        ? QCryptographicHash::hash(data.normal, QCryptographicHash::Sha256).toBase64()
        : QByteArray();
'''+s[b:]
    edit('auto accepted = receipt.has_value();', '''auto accepted = receipt.has_value()
            && (!ordinary || (receipt->messageHash == ledgerHash && sent->vtransaction()));''')
    return s


if __name__ == "__main__":
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    if 'XeroGram: telesrv debits its internal ledger' not in text:
        path.write_text(patch(text), encoding="utf-8")
