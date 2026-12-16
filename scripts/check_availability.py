#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import dotenv_values

from scripts.lib.data_store import DATA_DIR
from scripts.lib.youtube_api import YouTubeClient, to_jst

SONGS_DIR = DATA_DIR / "songs"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="書き込まずに結果のみ表示")
    args = ap.parse_args()

    os.environ.update({k: v for k, v in dotenv_values(".env").items() if v})
    yt = YouTubeClient()

    files = sorted(SONGS_DIR.glob("*.json"))
    all_ids: list[str] = []
    for p in files:
        data = json.loads(p.read_text(encoding="utf-8"))
        all_ids += [v["videoId"] for v in data.get("videos", [])]

    print(f"対象: {len(all_ids)} 本 (API {(len(all_ids) + 49) // 50} units)")
    status = yt.check_availability(all_ids)

    counts = {"public": 0, "unlisted": 0, "unavailable": 0}
    changes: list[str] = []
    dates: list[str] = []

    for p in files:
        data = json.loads(p.read_text(encoding="utf-8"))
        dirty = False
        for v in data.get("videos", []):
            st, started = status.get(v["videoId"], ("public", ""))
            started = started or to_jst(v.get("publishedAt", ""))
            if started and v.get("publishedAt") != started:
                dates.append(f"  {v['videoId']}: {v.get('publishedAt', '')} → {started}")
                v["publishedAt"] = started
                dirty = True
            counts[st] = counts.get(st, 0) + 1
            prev = v.get("videoStatus")
            new = None if st == "public" else st
            if prev != new:
                changes.append(
                    f"  {v['videoId']}: {prev or 'public'} → {new or 'public'}  {v.get('title','')[:40]}"
                )
                if new is None:
                    v.pop("videoStatus", None)
                else:
                    v["videoStatus"] = new
                dirty = True
        if dirty and not args.dry_run:
            p.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )

    print(f"\n公開: {counts['public']} / 限定公開: {counts['unlisted']} / 視聴不可: {counts['unavailable']}")
    if changes:
        print(f"\n変更 {len(changes)} 件:")
        for c in changes:
            print(c)
    else:
        print("\n変更なし")

    print(f"\n日時更新 {len(dates)} 件")
    for c in dates[:20]:
        print(c)

    if args.dry_run:
        print("\n(--dry-run のため書き込みなし)")
    print(f"API 消費: {yt.units_consumed} units")


if __name__ == "__main__":
    main()
