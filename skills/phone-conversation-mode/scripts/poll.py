#!/usr/bin/env python3
"""Poll a himalaya INBOX for question mails and write the new ones to a file.

Read-only on IMAP (`message read --preview` never sets the Seen flag).
State = processed envelope ids, so a question is answered exactly once.

The heartbeat calls this with --no-commit: it writes the fresh questions but
leaves seen.json alone, so a question is only marked as seen after the answer
file really exists (ack after durable side-effect).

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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--account", default=os.environ.get("PHONE_MODE_ACCOUNT", "default"))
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
                seen = set(json.load(handle))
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
    fresh = [e for e in envelopes if e.get("id") not in seen]

    questions = []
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
                "id": str(envelope.get("id", "")),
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