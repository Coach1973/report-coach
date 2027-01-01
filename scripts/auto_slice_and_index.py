#!/usr/bin/env python3
"""《報告教練》自動切 6 格 ＋ 自動更新 episodes.json 腳本。

流程：
1. 掃描 incoming/ 裡的整集原圖（檔名格式：ep<集數>_<標題>.png|.jpg|.jpeg|.webp，例如 ep8_開會先講結論.png）
   - 自動轉存為 images/ep<集數>.webp
   - 自動把集數與標題寫入 episodes.json（依集數由小到大排序）
   - 強制切出 6 張獨立高清單格圖 images/panels/ep<集數>-1.webp ～ ep<集數>-6.webp
   - 處理完自動移出 incoming/ 裡的原圖，避免重複觸發
2. 掃描 images/ep<集數>.webp：
   - 只要缺少任一張單格圖，就自動補切
   - 只要 episodes.json 漏了該集，就自動補上預設標題並排序
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
INCOMING_DIR = REPO_ROOT / "incoming"
IMAGES_DIR = REPO_ROOT / "images"
PANELS_DIR = IMAGES_DIR / "panels"
EPISODES_JSON = REPO_ROOT / "episodes.json"

IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
EP_FILE_RE = re.compile(r"^ep(\d+)(?:[_\-\s]+(.+))?$", re.IGNORECASE)


def _find_gutter(profile: list[float], start: int, end: int, default: int) -> int:
    """Find the brightest (whitest / lightest) row or column index in [start, end]."""
    start = max(0, min(len(profile) - 1, start))
    end = max(start, min(len(profile) - 1, end))
    if start >= end:
        return default
    # Score each line by brightness + small preference near default
    best_i = default
    best_score = -1.0
    span = max(1, end - start)
    for i in range(start, end + 1):
        # Smooth with neighbors to avoid single-pixel noise
        lo = max(0, i - 1)
        hi = min(len(profile) - 1, i + 1)
        val = sum(profile[lo : hi + 1]) / (hi - lo + 1)
        dist_penalty = abs(i - default) / span * 8.0
        score = val - dist_penalty
        if score > best_score:
            best_score = score
            best_i = i
    return best_i


def detect_grid_2x3(im: Image.Image) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Detect 2 columns x 3 rows panel bounding intervals on a 2x3 comic page."""
    gray = im.convert("L")
    w, h = gray.size
    px = gray.load()

    # Row brightness profile (average luminance across middle 80% width)
    x0, x1 = int(w * 0.10), int(w * 0.90)
    row_prof = [
        sum(px[x, y] for x in range(x0, x1, 2)) / max(1, len(range(x0, x1, 2)))
        for y in range(h)
    ]

    # Header ends around 11%..20% of image height (default ~14.6% for 900x1600)
    top_default = int(h * 0.146)
    y_top = _find_gutter(row_prof, int(h * 0.09), int(h * 0.21), top_default)

    # Bottom margin: trim pure white/near-white footer margin (up to 4%)
    y_bot = h - 4
    for y in range(h - 1, int(h * 0.94), -1):
        if row_prof[y] < 245:
            y_bot = min(h, y + 4)
            break

    body_h = max(100, y_bot - y_top)
    y_r1 = _find_gutter(
        row_prof,
        y_top + int(body_h * 0.28),
        y_top + int(body_h * 0.39),
        y_top + int(body_h / 3),
    )
    y_r2 = _find_gutter(
        row_prof,
        y_top + int(body_h * 0.61),
        y_top + int(body_h * 0.72),
        y_top + int(body_h * 2 / 3),
    )

    # Column brightness profile (average luminance across body height)
    col_prof = [
        sum(px[x, y] for y in range(y_top, y_bot, 4)) / max(1, len(range(y_top, y_bot, 4)))
        for x in range(w)
    ]
    x_mid = _find_gutter(col_prof, int(w * 0.44), int(w * 0.56), w // 2)

    # Outer left/right trim (small margin)
    x_left = 4
    for x in range(0, int(w * 0.04)):
        if col_prof[x] < 245:
            x_left = max(0, x - 2)
            break
    x_right = w - 4
    for x in range(w - 1, int(w * 0.96), -1):
        if col_prof[x] < 245:
            x_right = min(w, x + 2)
            break

    pad_x = max(2, int(w * 0.004))
    pad_y = max(2, int(h * 0.003))

    cols = [
        (x_left, max(x_left + 10, x_mid - pad_x)),
        (min(x_right - 10, x_mid + pad_x), x_right),
    ]
    rows = [
        (y_top, max(y_top + 10, y_r1 - pad_y)),
        (min(y_r2 - 10, y_r1 + pad_y), max(y_r1 + 10, y_r2 - pad_y)),
        (min(y_bot - 10, y_r2 + pad_y), y_bot),
    ]
    return cols, rows


def slice_episode(ep_num: int, src_path: Path, out_dir: Path = PANELS_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    im = Image.open(src_path).convert("RGB")
    cols, rows = detect_grid_2x3(im)
    written: list[Path] = []
    idx = 1
    for ry0, ry1 in rows:
        for cx0, cx1 in cols:
            crop = im.crop((cx0, ry0, cx1, ry1))
            out_path = out_dir / f"ep{ep_num}-{idx}.webp"
            crop.save(out_path, "WEBP", quality=90, method=6)
            written.append(out_path)
            idx += 1
    return written


def load_episodes() -> dict[int, str]:
    if not EPISODES_JSON.is_file():
        return {}
    data = json.loads(EPISODES_JSON.read_text(encoding="utf-8"))
    return {int(item["n"]): str(item["t"]).strip() for item in data if "n" in item}


def save_episodes(ep_map: dict[int, str]) -> None:
    ordered = [{"n": n, "t": ep_map[n]} for n in sorted(ep_map.keys())]
    EPISODES_JSON.write_text(
        json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Auto slice 2x3 comic episodes and update episodes.json")
    ap.add_argument("--force", action="store_true", help="Re-slice all existing episodes")
    ap.add_argument("--dry-run", action="store_true", help="Preview changes without modifying files")
    args = ap.parse_args()

    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    PANELS_DIR.mkdir(parents=True, exist_ok=True)

    ep_map = load_episodes()
    changed = False
    forced_eps: set[int] = set()

    # 1. Process incoming/ dropzone
    if INCOMING_DIR.is_dir():
        for f in sorted(INCOMING_DIR.iterdir()):
            if not f.is_file() or f.suffix.lower() not in IMG_EXTS:
                continue
            m = EP_FILE_RE.match(f.stem.strip())
            if not m:
                print(f"[SKIP] Unrecognized incoming filename (expected epN_標題.ext): {f.name}", file=sys.stderr)
                continue
            ep_num = int(m.group(1))
            title = (m.group(2) or "").strip()
            target_webp = IMAGES_DIR / f"ep{ep_num}.webp"
            print(f"[INCOMING] ep{ep_num} ({title or '保留原標題/預設'}) <- {f.name}")
            if not args.dry_run:
                im = Image.open(f).convert("RGB")
                im.save(target_webp, "WEBP", quality=92, method=6)
                f.unlink()
            if title:
                ep_map[ep_num] = title
            elif ep_num not in ep_map:
                ep_map[ep_num] = f"第 {ep_num} 集"
            forced_eps.add(ep_num)
            changed = True

    # 2. Check all images/ep*.webp for missing panels or missing episodes.json entries
    for f in sorted(IMAGES_DIR.glob("ep*.webp")):
        m = re.match(r"^ep(\d+)$", f.stem)
        if not m:
            continue
        ep_num = int(m.group(1))
        if ep_num not in ep_map:
            ep_map[ep_num] = f"第 {ep_num} 集"
            changed = True

        panels_exist = all((PANELS_DIR / f"ep{ep_num}-{p}.webp").is_file() for p in range(1, 7))
        if args.force or ep_num in forced_eps or not panels_exist:
            print(f"[SLICE] ep{ep_num} -> 6 panels")
            if not args.dry_run:
                slice_episode(ep_num, f)
            changed = True

    if changed and not args.dry_run:
        save_episodes(ep_map)
        print(f"[OK] Updated episodes.json ({len(ep_map)} episodes)")
    else:
        print(f"[OK] Already up to date ({len(ep_map)} episodes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
