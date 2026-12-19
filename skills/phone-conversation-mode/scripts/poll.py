#!/usr/bin/env python3
"""Poll a himalaya INBOX for question mails and write the new ones to a file.

Read-only on IMAP (`message read --preview` never sets the Seen flag).
State = processed envelope ids, so a question is answered exactly once.

The heartbeat calls this with --no-commit: it writes the fresh questions but
leaves seen.json alone, so a question is only marked as seen after the answer
file really exists (ack after durable side-effect).

Account choice is per conversation: the heartbeat passes the account selected
for this conversation (config default, or an override file — see hartslag.sh).
Envelope ids are only unique per account/folder, so each question carries a
composite id `<account>:<mail-id>` plus `account`, `to` (the account's own
address, when an address map is configured) and `draft_folder` (derived from
the \\Drafts folder attribute, so no language-specific folder name is guessed).
Legacy seen ids without a prefix belong to the single-account era and always
came from the configured default account; they are normalised to that account.

Nothing here is personal: account, folder, prefix and paths are arguments.
"""

import argparse
import json
import os
import subprocess

HIMALAYA = os.path.expanduser(os.environ.get("PHONE_MODE_HIMALAYA", "~/.local/bin/himalaya"))
DEFAULT_DIR = os.path.expanduser("~/scratch/phone-conversation-mode")


def himalaya(args):
    result = subprocess.run(
        [HIMALAYA] + args, capture_output=True, text=True, check=True
    )
    return result.stdout


def normalize_id(raw_id, legacy_account):
    """Legacy ids (no ':') came from the configured default account."""
    raw_id = str(raw_id)
    return raw_id if ":" in raw_id else "{}:{}".format(legacy_account, raw_id)


def own_address(account):
    """Own address per account from an optional JSON map (account -> address)."""
    path = os.environ.get("PHONE_MODE_ACCOUNT_ADDRESSES", "")
    if not path:
        return ""
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as handle:
            return json.load(handle).get(account, "")
    except (OSError, ValueError):
        return ""


def draft_folder(account):
    """Drafts folder from the \\Drafts attribute; [Gmail]/Drafts as fallback."""
    try:
        folders = json.loads(himalaya(["folder", "list", "-a", account, "-o", "json"]))
        for folder in folders:
            if "\\Drafts" in (folder.get("desc") or ""):
                return folder["name"]
    except (subprocess.CalledProcessError, ValueError, KeyError):
        pass
    return "[Gmail]/Drafts"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--account", default=os.environ.get("PHONE_MODE_ACCOUNT", "default"))
    parser.add_argument(
        "--legacy-account",
        default=os.environ.get("PHONE_MODE_ACCOUNT", "default"),
        help="account that pre-namespacing seen ids belong to (the config default)",
    )
    parser.add_argument("--folder", default="INBOX")
    parser.add_argument("--prefix", default=os.environ.get("PHONE_MODE_PREFIX", "MACCHA. "))
    parser.add_argument("--state", default=os.path.join(DEFAULT_DIR, "seen.json"))
    parser.add_argument("--out", default=os.path.join(DEFAULT_DIR, "pending.json"))
    parser.add_argument("--limit", type=int, default=4)
    parser.add_argument(
        "--no-commit",
        action="store_true",
        help="write the fresh questions without updating seen.json (the heartbeat "
             "commits only after the prompt has been posted to the session)",
    )
    args = parser.parse_args()

    os.makedirs(os.path.dirname(args.state), exist_ok=True)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)

    seen = set()
    if os.path.exists(args.state):
        try:
            with open(args.state, encoding="utf-8") as handle:
                seen = {normalize_id(x, args.legacy_account) for x in json.load(handle)}
        except (OSError, ValueError):
            seen = set()

    raw = himalaya(
        [
            "envelope", "list",
            "-a", args.account,
            "-f", args.folder,
            "-o", "json",
            "subject", args.prefix,
            "order by date desc",
        ]
    )
    envelopes = json.loads(raw.strip() or "[]")
    fresh = [
        e for e in envelopes
        if "{}:{}".format(args.account, e.get("id")) not in seen
    ]

    questions = []
    to_address = own_address(args.account)
    drafts_folder = draft_folder(args.account) if fresh else ""
    for envelope in fresh[: args.limit]:
        body = himalaya(
            [
                "message", "read", "--preview", "--no-headers",
                "-a", args.account,
                "-f", args.folder,
                str(envelope["id"]),
            ]
        ).strip()
        questions.append(
            {
                "id": "{}:{}".format(args.account, envelope.get("id", "")),
                "mail_id": str(envelope.get("id", "")),
                "account": args.account,
                "to": to_address,
                "draft_folder": drafts_folder,
                "subject": envelope.get("subject", ""),
                "from": (envelope.get("from") or {}).get("addr", ""),
                "date": envelope.get("date", ""),
                "body": body[:8000],
            }
        )

    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(questions, handle, ensure_ascii=False, indent=2)

    if not args.no_commit:
        seen.update(question["id"] for question in questions)
        with open(args.state, "w", encoding="utf-8") as handle:
            json.dump(sorted(seen), handle)

    print(json.dumps({
        "new": len(questions),
        "ids": [q["id"] for q in questions],
        "committed": not args.no_commit,
    }))


if __name__ == "__main__":
    main()