"""threads-auto-post の note_drafts/ にあるファイル名だけを数えて data/status.json を作る。

記事の中身やタイトルは一切読まない（GitHub のファイル一覧 API でファイル名だけ取得）。
使い方:
  SOURCE_TOKEN=... python scripts/update_status.py            # GitHub から取得
  python scripts/update_status.py --local /path/to/threads-auto-post  # 手元のコピーから（テスト用）
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

REPO = os.environ.get("SOURCE_REPO", "oyusuke0603/threads-auto-post")
OUT = Path(__file__).resolve().parent.parent / "data" / "status.json"
JST = dt.timezone(dt.timedelta(hours=9))
KINDS = {"有料": "paid", "無料": "free"}
STATES = {"投稿前": "pending", "投稿済み": "posted"}
DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})_.*\.md$")


def list_paths_remote():
    token = os.environ["SOURCE_TOKEN"]
    url = f"https://api.github.com/repos/{REPO}/git/trees/HEAD?recursive=1"
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "note-draft-status",
    })
    with urllib.request.urlopen(req) as r:
        data = json.load(r)
    if data.get("truncated"):
        sys.exit("ファイル一覧が多すぎて途中で切れました")
    return [t["path"] for t in data["tree"] if t["type"] == "blob"]


def list_paths_local(root):
    root = Path(root)
    return [p.relative_to(root).as_posix() for p in (root / "note_drafts").rglob("*") if p.is_file()]


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--local":
        paths = list_paths_local(sys.argv[2])
    else:
        paths = list_paths_remote()

    total = {k: {"pending": 0, "posted": 0} for k in KINDS.values()}
    by_day = {}
    for p in paths:
        parts = p.split("/")
        # note_drafts/<有料|無料>/<投稿前|投稿済み>/YYYY-MM-DD_xx.md だけを数える
        if len(parts) != 4 or parts[0] != "note_drafts":
            continue
        kind, state = KINDS.get(parts[1]), STATES.get(parts[2])
        m = DATE_RE.match(parts[3])
        if not (kind and state and m):
            continue
        total[kind][state] += 1
        day = by_day.setdefault(m.group(1), {k: {"pending": 0, "posted": 0} for k in KINDS.values()})
        day[kind][state] += 1

    days = []
    if by_day:
        d = dt.date.fromisoformat(min(by_day))
        end = dt.date.fromisoformat(max(by_day))
        while d <= end:
            key = d.isoformat()
            days.append({"date": key, **by_day.get(key, {k: {"pending": 0, "posted": 0} for k in KINDS.values()})})
            d += dt.timedelta(days=1)

    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    new = {"asof": "", "total": total, "days": days, "rules": old.get("rules", {})}
    # 件数に変化がなければ更新しない（無駄なコミットを防ぐ）
    if old and {**old, "asof": ""} == new:
        print("変化なし")
        return
    new["asof"] = dt.datetime.now(JST).strftime("%Y-%m-%d %H:%M")
    OUT.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("更新:", new["asof"], total)


if __name__ == "__main__":
    main()
