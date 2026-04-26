#!/usr/bin/env python3
"""Submit a miner commitment to Bittensor (SN66 / Tau format: owner/repo@commit_sha).

Matches what tau/src/validate.py expects via _GITHUB_COMMIT_RE:
  ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-fA-F]{7,64}$

Examples:
  python3 commit.py tao-hunter/nova-agent@5f364cd2858c1a0ecb0861b285877edf3709c405
  python3 commit.py --wallet winner --hotkey h6 tao-hunter/nova-agent@5f364cd2858c1a0ecb0861b285877edf3709c405
  BT_WALLET_NAME=winner BT_HOTKEY_NAME=h6 python3 commit.py owner/repo@abc1234

Requires: bittensor, funded coldkey + registered hotkey on the subnet.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

# Import bittensor only after parse_args() — importing it early registers global
# CLI flags and breaks this script's own argparse (--help, etc.).

_COMMITMENT_RE = re.compile(
    r"^(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)@(?P<sha>[0-9a-fA-F]{7,64})$",
)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Set on-chain commitment for subnet 66 (repo@sha).",
    )
    p.add_argument(
        "commitment",
        nargs="?",
        help="owner/repo@commit_sha (7–64 hex chars)",
    )
    p.add_argument(
        "--repo",
        help="GitHub owner/repo (alternative to single commitment string)",
    )
    p.add_argument(
        "--sha",
        help="Git commit SHA, 7–40 hex (use with --repo)",
    )
    p.add_argument(
        "--wallet",
        default=os.environ.get("BT_WALLET_NAME", "default"),
        help="Coldkey wallet name (default: env BT_WALLET_NAME or 'default')",
    )
    p.add_argument(
        "--hotkey",
        default=os.environ.get("BT_HOTKEY_NAME"),
        help="Hotkey name (default: env BT_HOTKEY_NAME)",
    )
    p.add_argument(
        "--wallet-path",
        default=os.environ.get("BT_WALLET_PATH"),
        help="Optional wallet directory (default: env BT_WALLET_PATH, else ~/.bittensor/wallets)",
    )
    p.add_argument(
        "--netuid",
        type=int,
        default=int(os.environ.get("BT_NETUID", "66")),
        help="Subnet netuid (default: 66)",
    )
    p.add_argument(
        "--network",
        default=os.environ.get("BT_NETWORK", "finney"),
        help="Subtensor network name (default: finney)",
    )
    p.add_argument(
        "--no-wait-finalization",
        action="store_true",
        help="Do not wait for finalization (faster return, less certainty)",
    )
    p.add_argument(
        "--raise-error",
        action="store_true",
        help="Raise Python exception on extrinsic failure instead of stderr + exit 1",
    )
    return p.parse_args()


def normalize_commitment(args: argparse.Namespace) -> str:
    if args.commitment:
        raw = args.commitment.strip().rstrip("/")
    elif args.repo and args.sha:
        repo_part = args.repo.strip().strip("/")
        raw = f"{repo_part}@{args.sha.strip()}"
    else:
        print(
            "error: provide either POSITIONAL commitment (owner/repo@sha) or both --repo and --sha",
            file=sys.stderr,
        )
        sys.exit(2)

    m = _COMMITMENT_RE.fullmatch(raw)
    if not m:
        print(
            "error: commitment must match owner/repo@<7-64 hex sha> "
            "(letters, digits, ._- in owner and name only)",
            file=sys.stderr,
        )
        print(f"  got: {raw!r}", file=sys.stderr)
        sys.exit(2)
    repo = m.group("repo")
    sha = m.group("sha").lower()
    return f"{repo}@{sha}"


def main() -> None:
    args = parse_args()
    import bittensor as bt

    if not args.hotkey:
        print(
            "error: hotkey name required (--hotkey or BT_HOTKEY_NAME)",
            file=sys.stderr,
        )
        sys.exit(2)

    data = normalize_commitment(args)

    path_kw = {}
    if args.wallet_path:
        path_kw["path"] = args.wallet_path

    wallet = bt.Wallet(name=args.wallet, hotkey=args.hotkey, **path_kw)
    sub = bt.Subtensor(network=args.network)

    print(f"Network: {args.network}  netuid: {args.netuid}")
    print(f"Wallet: {args.wallet}  hotkey: {args.hotkey}")
    print(f"Commitment: {data}")

    resp = sub.set_commitment(
        wallet=wallet,
        netuid=args.netuid,
        data=data,
        wait_for_finalization=not args.no_wait_finalization,
        raise_error=args.raise_error,
    )

    if not resp.success:
        err = resp.message or (str(resp.error) if resp.error else None) or str(resp)
        print(f"error: extrinsic failed: {err}", file=sys.stderr)
        sys.exit(1)

    receipt = resp.extrinsic_receipt
    if receipt is not None:
        tx = getattr(receipt, "extrinsic_hash", None) or getattr(receipt, "tx_hash", None)
        if tx:
            print(f"extrinsic: {tx}")
    if resp.message:
        print(resp.message)
    print("done.")


if __name__ == "__main__":
    main()
