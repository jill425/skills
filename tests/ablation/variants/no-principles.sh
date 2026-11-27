#!/usr/bin/env bash
# 把 contract/principles.md 換成只有標題的中性內容；引用它的地方都不動。
# 用法：no-principles.sh <plugin 複本目錄>
set -euo pipefail
copy=${1:?用法：no-principles.sh <plugin 複本目錄>}
printf '# 開發原則（無）\n' > "$copy/contract/principles.md"
