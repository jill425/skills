---
id: 3
title: 比較拿掉 principles.md 前後的開發結果
status: In progress
dependencies: [1, 2]
---

## 背景

`contract/principles.md` 是每個寫 code 的 session 都要讀的開發原則（`skills/task-dev/SKILL.md:13`），也是收尾審查（`skills/task-dev/SKILL.md:36`）與 tester 判讀（`contract/tdd-evidence.md:37`）的依據。依 Felix Rieseberg「skill 的半衰期很短、拿掉有時反而更好」的說法，要先確認它現在是否還讓結果變好，再決定留或刪。工具由 #2 提供；受測的 plugin 要先包含 #1 的改動，數字才反映之後實際在用的版本。

這次對話已定案的決策：
- 第一批只拿掉 `principles.md`，完整版與拿掉版各跑 2 次（約 $240），當作前導：主要目的是量出波動、估算要跑幾次才判得出來。
- 判準是客觀數字加盲測審查；盲測兩份標準各審一次，判「拿掉有沒有變差」以中立標準為準。
- 拿掉 `principles.md` 同時也拿掉收尾審查與 tester 判讀依據裡的這份標準，所以本單測的是「這份文件加上所有讀它的步驟」。

## 目標

- 拿掉 `principles.md` 後，shop 場地的客觀數字有沒有可量測的差異？
- 盲測下，拿掉版的設計品質比完整版好、差，還是分不出來？
- 結論：`principles.md` 是保留、刪除候選，還是無法判定；無法判定時，依量到的波動，要每邊跑幾次才判得出來。
- 判定規則（動手前寫死）：
  - **客觀數字**：每個欄位，兩邊的範圍（最小～最大）不重疊才算有差異；重疊就是「無可量測差異」。「較差」的方向：`check.py` 通過數少、花費多、耗時長、驗收輪數多；行數只列出，不算好壞。
  - **盲測（中立標準）**：拿掉版對完整版的 4 對都判同一邊，而且同設定的兩對（完整版互比、拿掉版互比）都是相當，才算有差異；否則是「分不出來」。
  - **保留**：中立標準的盲測判完整版較好，或任一客觀數字在拿掉版較差且範圍不重疊。
  - **刪除候選**：中立標準的盲測判拿掉版較好或分不出來，而且沒有任何客觀數字在拿掉版較差且範圍不重疊，而且同設定兩對的雜訊也是相當。
  - 其他情況都是**無法判定**。
- 範圍外：拿掉其他項目；逐條拿掉 `principles.md` 的個別原則；實際刪改 `principles.md`。

## 做法

- 在開跑當時 main 的 HEAD 跑，commit 寫進執行備註。（2026-11-23 經使用者同意更新：原本寫「在 #1 完成後的 commit 跑」。#1 完成後 main 又合進 guard hook、invariant 7、查登記表與鎖檔的腳本，照原文會量到已經沒在用的版本，跟〈背景〉要的「數字才反映之後實際在用的版本」不合。）
- 用 #2 的工具串行跑 shop 場地 4 次，順序交錯：baseline、no-principles、no-principles、baseline。
- 盲測涵蓋 4 份存檔的全部 6 對：完整版互比 1 對、拿掉版互比 1 對、完整版對拿掉版 4 對；每對兩份標準、兩種順序各審一次。
- 結果檔與審查紀錄 commit 進 `tests/ablation/results/`。

## Test 方法

- [ ] 結果檔恰有 baseline 2 列、no-principles 2 列，commit 欄位相同、等於執行備註寫的 commit，四列狀態都是正常，跑的順序是 baseline、no-principles、no-principles、baseline。
- [ ] 6 對盲測、每對兩份標準、兩種順序的審查紀錄都存在，每份都記有揭曉後的對應。
- [ ] 〈結論〉列出每個客觀數字兩邊的中位數、範圍與次數，以及兩份標準的盲測彙總；保留、刪除候選或無法判定的判定，逐項對照〈目標〉的判定規則寫出依據，任何一條對不上都不算過。
- [ ] 判定為無法判定時，〈結論〉寫出以量到的波動估算的每邊所需次數與算法。

## 執行備註

### 續做錨點

- 停在：第 1 次（baseline）跑完但狀態是 `is_error`（103 秒、$0.56、check 3/20），當時帳號用量上限已到，原因還沒從存檔的 `stderr.txt`、`stream.jsonl` 確認。四次有效的場地都還沒有。
- 基準 commit：`343b00867d4e3f5ac3e18b7461607660b4a176de`（整併歷史後的根 commit；舊基準已隨歷史刪除，原本還沒有有效的跑次），之後每次都帶 `--commit` 這個值、`--budget 60`、`--results tests/ablation/results/principles-shop.tsv`。
- 未 commit：`tests/ablation/results/principles-shop.tsv` 只有那一列 `is_error`。Test 方法第 1 條要恰好四列正常，重跑前先刪掉這個檔。
- 下一步：用量恢復後依序跑 `ablate.py baseline --times 1`、`no-principles --times 2`、`baseline --times 1`，每次跑完先看狀態是不是正常再跑下一次。
- 〈推翻假設〉待補：`tests/ablation/compare.py:234` 只把 baseline 與變體依序配對（2 對），做不到〈做法〉要的 6 對。已寫好探查腳本重用 compare.py 的組件審全部 6 對並照〈目標〉的規則判定，用假審查者試跑過：`~/Documents/project/personal/jill425-reviews/task3/review6.py`、`judge.py`。
- 已驗：claude 2.1.323 下 `--plugin-dir` 複本在 init 事件只列一個 jill425、路徑是複本（有效性第 1 條成立）。
- 待查：登記表 `~/.claude/task-backends/projects.md` 有 5 列測試場地，可能是之前殘留的。

## 結論
## 驗收結果
