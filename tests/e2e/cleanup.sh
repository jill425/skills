#!/usr/bin/env bash
# 刪掉測試場地的目錄。只刪 setup.sh 建的場地：認場地自己 git 設定裡的 jill425.e2e-site 標記，其他目錄不刪。
# 用法：cleanup.sh <場地目錄>
set -euo pipefail
dir=$(cd "${1:?用法：cleanup.sh <場地目錄>}" && pwd)
[[ $(git config --file "$dir/.git/config" --get jill425.e2e-site 2>/dev/null) == true ]] || { echo "$dir 不是測試場地，不刪" >&2; exit 1; }
rm -r -- "$dir"
echo "已移除 $dir"
