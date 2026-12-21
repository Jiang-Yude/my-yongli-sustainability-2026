#!/usr/bin/env bash
# 發內容不順便發程式（2026-12-22，三家架構檢查後加的）。
#   pin-code.sh pin      自動發布用：伺服器程式改用最近一次核可的版本，內容照用最新的
#   pin-code.sh approve  手動發布（force）成功後用：把這次的程式記成核可版本
# 核可版本＝名稱最後面的標籤 code-approved-年月日時分秒。只管伺服器程式，不管網頁版型。
# 退回：手動在舊的 commit 打一個時間較新的 code-approved- 標籤，下一輪自動發布就會用那版。
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
PATHS=(cloudflare v7/api package.json package-lock.json ':!v7/api/_knowledge.js')
case "${1:-}" in
  pin)
    tag=$(git tag -l 'code-approved-*' --sort=-refname | head -1)
    [ -n "$tag" ] || { echo "::error::找不到核可的程式版本，停下來不部署（先手動 force 發布一次）"; exit 1; }
    if git diff --quiet "$tag" HEAD -- "${PATHS[@]}"; then echo "程式跟 $tag 一樣"; exit 0; fi
    echo "::warning::main 上有還沒核可的程式改動，這次只發內容，程式沿用 $tag"
    git diff --name-only "$tag" HEAD -- "${PATHS[@]}"
    git restore --source="$tag" --staged --worktree -- "${PATHS[@]}"
    { git diff --quiet "$tag" -- "${PATHS[@]}" && git diff --cached --quiet "$tag" -- "${PATHS[@]}"; } || { echo "::error::程式沒有換回核可版本"; exit 1; }
    ;;
  approve)
    tag="code-approved-$(date -u +%Y%m%d%H%M%S)"
    git tag "$tag" HEAD && git push -q origin "refs/tags/$tag" && echo "程式核可版本：$tag"
    ;;
  *) echo "用法：pin-code.sh pin|approve"; exit 2;;
esac
