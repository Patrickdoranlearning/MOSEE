#!/usr/bin/env python3
"""
One-time cap-size taxonomy migration (PLAN-universe-coverage Phase 1).

Older on-demand analyses stored `_derive_cap_size`'s legacy outputs
('mid', 'micro'), which match neither the CSV taxonomy nor the web display
maps — those rows land in phantom screener buckets. This script rewrites the
legacy values to the canonical CSV scheme:

    mid   -> medium
    micro -> extra_small

Idempotent by construction (each UPDATE targets only rows still holding a
legacy value). No DDL — `cap_size` is unconstrained TEXT in both stacks.

Usage:
    python scripts/migrate_cap_sizes.py            # dry run: print counts only
    python scripts/migrate_cap_sizes.py --apply    # execute the UPDATEs
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent.parent / "web" / ".env.local")
except ImportError:
    pass

from MOSEE.db_client import MOSEEDatabaseClient  # noqa: E402

LEGACY_MAP = {
    "mid": "medium",
    "micro": "extra_small",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true",
                        help="Execute the UPDATEs (default is dry-run)")
    args = parser.parse_args()

    client = MOSEEDatabaseClient()
    conn = client._get_conn()

    total = 0
    applied = 0
    with conn.cursor() as cur:
        for legacy, canonical in LEGACY_MAP.items():
            cur.execute(
                "SELECT COUNT(*) FROM mosee_stock_analyses WHERE cap_size = %s",
                (legacy,),
            )
            count = cur.fetchone()[0]
            total += count
            action = "UPDATING" if args.apply else "would update"
            print(f"  {action} {count} rows: cap_size '{legacy}' -> '{canonical}'")
            if args.apply and count:
                cur.execute(
                    "UPDATE mosee_stock_analyses SET cap_size = %s WHERE cap_size = %s",
                    (canonical, legacy),
                )
                # rowcount, not the pre-UPDATE SELECT: a concurrent writer could
                # change the count between the two statements
                applied += cur.rowcount
        if args.apply:
            conn.commit()
            print(f"Done — {applied} rows migrated.")
        else:
            conn.rollback()
            print(f"Dry run — {total} legacy rows found. Re-run with --apply to migrate.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
