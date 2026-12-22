#!/usr/bin/env python3
"""測試用的假 glab／gh：只認 `api <path>`，照 $FAKE_API 那個 JSON 檔回固定的資料，一頁 100 筆。

JSON 檔是 {去掉分頁參數的 path: [項目]}。沒列在檔裡的 path 回結束碼 1，測試才不會默默打到沒準備的端點。
"""
import json
import os
import re
import sys

command, path = sys.argv[1:3]
paging = re.search(r"[?&]per_page=100&page=(\d+)$", path)
with open(os.environ["FAKE_API"], encoding="utf-8") as file:
    answers = json.load(file)
key = path[:paging.start()] if paging else path
if command != "api" or not paging or key not in answers:
    sys.exit(f"fake api: unexpected call {sys.argv[1:]}")
page = int(paging.group(1))
print(json.dumps(answers[key][(page - 1) * 100:page * 100]))
