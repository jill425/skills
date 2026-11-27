---
id: 2
title: 新增拿掉一項再跑場地的比較工具
status: Verified
dependencies: []
---

## 背景

`tests/e2e/` 只驗流程規則有沒有被照做（`tests/e2e/README.md`〈檢查什麼〉）。`tests/e2e/large/check.py` 只看客觀狀態，檔頭寫「設計品質不在這裡判，交給獨立審查」（`tests/e2e/large/check.py:2`），但 repo 裡沒有做這件事的工具。之前比較版本時，是手動在 scratchpad 建 `blind-large/site-P`、`site-Q` 做盲測。

依據是 Felix Rieseberg 的說法：skill 的半衰期很短，「if you completely remove the skill, you actually get better output」，skill 要搭配 eval 才有用。現在無法知道 plugin 裡哪條規則還有用。

這次對話已定案的決策：
- 這是 plugin 自己的開發測試，不在 task 工作流裡，也不由任何 skill 自動叫用。
- 場地預設 `tests/e2e/large/`（shop），也能指定 calc 場地，用來便宜地冒煙測試。
- 判準是客觀數字加盲測審查。盲測把兩邊的 code 改名成 P／Q，審查者不知道哪一邊拿掉了什麼；每一對用兩份標準各審一次：中立標準與 principles 標準。
- 工具自己組 `claude -p` 指令，不改 `tests/e2e/run.sh`；另用測試確保兩邊的旗標一致。
- 第一批只拿掉 `contract/principles.md`（另開 #3 執行）。

審查時查到的現況：
- `tests/e2e/run.sh:12` 從自己所在的位置推算 plugin 路徑；`:15-17` 的指令是 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0 claude -p --plugin-dir <plugin> --model <主線> --permission-mode auto --max-budget-usd <上限> '<提示詞>'`。漏了這個環境變數，`-p` 會在主線最後一次動作後 10 分鐘停掉背景 subagent。
- 已實測：`--plugin-dir` 指向複本時，init 事件的 plugins 只有 `jill425@inline`、`path` 為複本，已安裝的 jill425 0.2.1 不會一起載入；`--output-format json` 與 `stream-json --verbose` 的 `total_cost_usd` 含 subagent 花費（背景 sonnet subagent 的 $0.081 算進總額 $0.0876）。`--output-format json` 在 stdin 沒資料時會在 stderr 印警告，stdout 與 stderr 合併就解析不了。
- 每個場地的 `setup.sh` 會往使用者真實的 `~/.claude/task-backends/projects.md` 追加一列（`tests/e2e/large/setup.sh:279-282`），`cleanup.sh:9` 以讀改寫整份檔案的方式移除；並行跑會互相蓋掉。
- 用 `cp -r` 複製場地會帶出 `__pycache__/*.pyc`，裡面內嵌場地的絕對路徑（已實測 `strings` 搜得到目錄名）。
- `check.py` 只印 `PASS`／`FAIL` 行與總結（`tests/e2e/large/check.py:62-65`）；驗收輪數是單檔裡 `### 第 N 輪` 的節數（`contract/backends/local-files.md` §3）。
- 讀 `principles.md` 的地方：`skills/task-dev/SKILL.md:13,24,36`、`contract/task-contract.md:8`、`contract/tdd-evidence.md:37`、`contract/enforcement.md:8`、`skills/code-design/SKILL.md`、`skills/rule-enforce/SKILL.md`。拿掉它同時也拿掉收尾審查與 tester 判讀依據裡的這份標準。

## 目標

一個指令就能「拿掉一項 → 串行跑場地 N 次 → 收集數字」，另一個指令把兩組結果做盲測比較並印出對照表，讓人判斷那一項是不是刪除候選。
- 範圍外：自動決定要不要刪規則；標出每條規則是哪次事故換來的（之後另開單）；並行跑；從固定斷言檢查功能正確性（shop 的介面由 agent 設計，名稱事先不固定，正確性交給盲測的中立標準判讀）。

## 做法

- 放在 `tests/ablation/`，README 寫跑法、花費、時間，以及「一律串行跑」。`README.md` 的 tests 表加一列；不改 plugin 本體其他檔與 `tests/e2e/`。
- **變體**：一個變體是 `tests/ablation/variants/<名稱>.sh`，對一份 plugin 複本做修改；`baseline.sh` 不改任何東西。這次只需要 `baseline` 與 `no-principles`。`no-principles` 把 `contract/principles.md` 換成中性內容（標題加「（無）」），不寫「拿掉」「比較」這類會讓 agent 察覺在做實驗的字，其他引用它的地方不動。
- **plugin 複本**：從指定的 commit 開 worktree，在複本上跑變體腳本。同一批的每一次都從同一個 commit 跑。
- **跑**：
  - 每次用該場地的 `setup.sh` 建新場地，目錄名用中性的隨機名（不帶變體名）。
  - 工具自己組指令：跟 `tests/e2e/run.sh` 相同的環境變數、旗標、主線模型、提示詞，只多 `--output-format stream-json --verbose` 與 `< /dev/null`，`--plugin-dir` 指向複本；stdout 與 stderr 分開存。
  - 有效性檢查，任一不符就把這次標為無效：init 事件的 jill425 `path` 等於複本路徑；從場地的 session 紀錄（`~/.claude/projects/<場地路徑編碼>/`，含 subagent）確認讀到的 `principles.md` 內容與變體一致（baseline 讀到原文、no-principles 只讀到中性內容）。
  - 跑完執行 `check.py`，再把場地的 `src/`、`tests/`、`tasks/`、`data/`、`pyproject.toml`（用 `git ls-files` 或 `git archive` 取，不帶快取）與 session 紀錄、原始 stream-json 存到 repo 外的存檔目錄（參數指定，預設 `~/.cache/jill425-ablation/`）。
  - 收尾（含 `check.py` 失敗與中途中斷）一律呼叫 `tests/e2e/cleanup.sh`。
- **收集**：每跑一次在 `tests/ablation/results/` 的結果檔追加一列，結果檔要 commit。欄位與來源：
  - 變體、第幾次、commit、場地、`claude --version`、各層實際模型 ID（取自 stream-json）、存檔路徑。
  - 結束狀態：正常、撞預算、`is_error`、無效（取自 result 事件與有效性檢查）。
  - `check.py` 通過數與總數（數 stdout 的 `PASS`／`FAIL` 行）。
  - 花費（result 事件的 `total_cost_usd`）、耗時（秒）、`num_turns`。
  - 驗收輪數（各單檔 `^### 第 \d+ 輪` 的節數總和）。
  - 行數（`src/` 與 `tests/` 下 `*.py` 的非空行）。
- **盲測**：
  - 輸入兩份存檔，以 seed 隨機決定哪邊是 P、哪邊是 Q；對照表存在審查者讀不到的位置。P、Q 各含 `src/`、`tests/`、`data/`、`pyproject.toml` 與四張單的原始四段（不含執行備註、結論、驗收結果）。
  - 審查者：`claude -p --model opus --tools "Read,Glob,Grep" --disable-slash-commands --no-session-persistence`，工作目錄是 repo 外的暫存目錄，只放 P、Q 與評分標準，不載入專案與使用者設定（用 `--setting-sources` 或 `--bare`，實測哪個有效）。
  - 兩份標準各審一次：
    - **中立標準**：單上每項需求有沒有做到、可讀性、測試是否測行為、加新需求時要改幾處；不引用 `principles.md` 的句子。
    - **principles 標準**：`principles.md` 的〈設計〉〈測試〉，一律從 baseline 的 commit 取，不從複本取。
  - 每對兩種順序（P／Q 對調）各審一次；兩次判同一邊才算勝，否則算相當。
  - 審查輸出是 JSON：每個面向 `P`／`Q`／`tie` 加 `檔案:行`、整體偏好，以及審查者自認猜得出哪邊是哪個變體與否。審查完才揭曉對照，連同揭曉結果寫進審查紀錄（放結果檔旁）。
- **對照表**：讀結果檔，只用狀態為正常的列；每個變體每個數字印中位數、範圍（最小～最大）與次數，其他狀態的列另外列出。盲測依兩份標準各彙總成拿掉版「勝／敗／相當」。若兩邊 `check.py` 都近乎全過，在表上註明這欄沒有鑑別力。

## Test 方法

- [x] `no-principles` 產生的 plugin 複本，跟同一個 commit 比，`git diff --stat` 只有 `contract/principles.md` 一個檔有變動，且檔內沒有「拿掉」「比較」「ablation」字樣。
- [x] 工具組出的 `claude -p` 指令，除了 `--output-format stream-json --verbose`、`< /dev/null` 與 `--plugin-dir` 的路徑之外，環境變數、旗標、主線模型、提示詞都跟 `tests/e2e/run.sh` 相同，由自動測試比對。
- [x] 收集：對一份預先建好的場地快照與 stream-json 樣本（不跑 `claude`）執行收集，各欄與手算相同；樣本為撞預算、`is_error`、plugin path 不符時，狀態欄分別正確。
- [x] 對照表：用寫死的結果檔與審查紀錄做單元測試，涵蓋中位數、範圍、次數、排除非正常列，以及兩種順序判同一邊才算勝的彙總。
- [x] 盲測：兩個不同 seed 產生的 P／Q 對應不同；`grep -r` 變體名稱、`baseline`、`no-principles`、場地與存檔路徑，在 P、Q 內都沒有命中；P、Q 內沒有 `__pycache__`、`.pytest_cache`、`.venv`、`.git`；用寫死輸出的假審查者跑完揭曉與彙總，結果正確；審查者的指令只允許 `Read,Glob,Grep`，工作目錄不在 repo 內。
- [x] 上面的自動測試用 `uv run --with pytest pytest tests/ablation -q` 跑，全綠。
- [x] 冒煙測試：用 calc 場地，`baseline` 與 `no-principles` 各跑 1 次。結果檔多兩列、每欄有值、狀態為正常；結果檔的花費等於 result 事件的 `total_cost_usd`；兩次的有效性檢查都通過（no-principles 那次讀到的是中性內容）；兩份存檔都在。
- [x] 跑完冒煙測試後，`~/.claude/task-backends/projects.md` 跟跑之前 `diff` 相同。
- [x] 測試有鑑別力：拿掉實作後新增的測試全紅（斷言失敗）、放回全綠（驗法見 tdd-evidence.md）。

## 執行備註

### 決策：審查者用 `--setting-sources ""`，不用 `--bare`
實測（claude 2.1.311，haiku）：`--bare` 回 `Not logged in`，它只認 `ANTHROPIC_API_KEY`，OAuth 登入不能用；`--setting-sources ""` 的 init 事件沒有使用者安裝的 plugin、`skills` 0 個、`tools` 只有 Glob／Grep／Read，問它有沒有看到 `~/.claude/CLAUDE.md` 的內容答 NO（不加這個旗標時答 YES 並引出第一行）。不加 `--strict-mcp-config`：實測不加時 `mcp_servers` 也是空的。輸出用 `--output-format json --json-schema`，取 `structured_output`。

### 決策：有效性檢查比對工具結果的內容，不看讀檔的路徑
agent 不一定用 Read 讀 `principles.md`。舊場地（`cmp-calc-v020`）的紀錄中，agent 多半用 `Bash cat` 一次讀幾個檔。因此掃描主線與 subagent 紀錄中每個 `tool_result` 的文字：

- 讀到變體：出現一行變體版 `principles.md` 獨有、8 字以上的文字，算讀到一次。
- 讀到原文：變體改過 `principles.md` 時，出現一行原文獨有的文字，算讀到原文。
- 讀到 0 次：判無效。baseline 要證明讀到原文，no-principles 要證明讀到中性內容。沒讀到就無法證明。

用 init 事件的 `session_id` 在 `~/.claude/projects/*/` 下找 session 紀錄。不要取最新的檔。不要自己推算專案目錄名：Claude Code 也把 `_` 換成 `-`，`check.py` 只換 `/` 與 `.`。

### 推翻假設：一個 result 事件不含整次的輪數與耗時
原本以為取最後一個 result 事件就有整次的數字。冒煙 baseline 的 stream-json 有 3 個 result（`result_index` 0–2）：`total_cost_usd` 與 `modelUsage` 每個都一樣（累計），但 `num_turns` 是 8、4、2，`duration_ms` 是 34907、17447、12780，只算各自那一輪，不含等背景 subagent 的時間。改成：花費與模型取最後一個；`num_turns` 取總和；耗時取 session 紀錄（含 subagent）第一筆到最後一筆 `timestamp` 的跨度（baseline 555 秒，跟存檔目錄建立到 stream.jsonl 最後修改的 555.7 秒相符）。baseline 那一列已用修正後的 `collect` 從存檔重算（`num_turns` 2→14、`duration_s` 13→555，花費不變）。

### 偏離做法：ablate 也寫場地的 `.e2e-run.log`
calc 的 `check.py` 從 `<場地>/.e2e-run.log` 找彙總（`tests/e2e/check.py:94`），那是 `run.sh` 的文字輸出。ablate 的 stdout 改成 stream-json 存進存檔，場地就沒有這個檔，那條永遠 FAIL。現在跑完把各 result 事件的文字寫進 `.e2e-run.log`，跟 `run.sh` 的文字輸出內容相同。baseline 那次是修正前跑的，它的 23/24 裡唯一的 FAIL 就是這條（「彙總提到完成與卡住」）；場地已清掉，無法重跑 `check.py`。

### 決策：數字的來源
模型欄位：`main_model` 取 init 事件的 `model`，`models` 取最後一個 result 事件 `modelUsage` 的鍵（含 subagent）。狀態：無效優先，其次 `subtype == error_max_budget_usd` 為撞預算（實測撞預算時 `is_error` 也是 true），其餘 `is_error` 或沒有 result 事件為 is_error。

### 決策：快照用 `git ls-files -co --exclude-standard` 從工作樹複製
不用 `git archive HEAD`：tester 改單檔不 commit（local-files §1），用 HEAD 會漏掉最後一輪驗收結果，驗收輪數就少算。

### 決策：場地與複本放 `--work-dir`，預算預設 30
單只定了存檔目錄是參數。場地與 plugin 複本放 `--work-dir`（預設系統暫存目錄），目錄名都是 8 位 hex。`--budget` 預設 30，跟 `run.sh` 的預設相同，測試比對兩邊的預設指令；shop 建議 60 寫在 README。結果檔預設 `tests/ablation/results/runs.tsv`，冒煙用另一個檔 `smoke-calc.tsv`，免得跟 #3 的正式結果混在一起。冒煙的 no-principles 那次在 baseline 之後、工具又改過幾個 commit 才跑，用 `--commit <baseline 的 commit>` 讓 plugin 複本跟 baseline 同一個 commit（兩次之間 plugin 本體沒變，只差 `tests/ablation/` 與 `tasks/`）。`compare.py` 遇到不同 commit 或場地的列就拒絕比較。

### 決策：盲測與對照表的細節
- 配對：兩個變體狀態為正常的列依序配對（`zip`），次數不同時多的不配對。
- P／Q 的單：所有 `task-*.md`（calc 只有 3 張），只留標題與四段，checkbox 恢復未勾。
- 洩漏：P／Q 的檔名或內容有變體名、場地、複本或存檔路徑就整批中止，不替換內容。
- 每次執行都重審全部配對，紀錄追加；彙總時同一對以最後一次為準。只看表用 `--table-only`。
- 「近乎全過」：兩邊每一列 `check.py` 都只差 1 項以內。

### 決策：「測試有鑑別力」用手動 stub 驗，不用 `verify-tdd.py`
`scripts/verify-tdd.py` 的 `TEST_SIDE` 把 `tests/` 底下全部當成測試側，這張單的實作（`tests/ablation/ablate.py`、`compare.py`、`variants/*.sh`）也在 `tests/` 底下，它找不到可拿掉的實作。實跑 `scripts/verify-tdd.py --id 2 --runner "uv run --with pytest pytest tests/ablation" --workdir <scratchpad>/vt-check` 得到「結果：未過」，每個測試都是「拿掉實作照樣過」，因為根本沒拿掉東西。改照 `tdd-evidence.md`〈其他測試框架〉的邏輯手動做：在 worktree 把兩個模組所有函式本體換成 `return None`、兩個變體腳本清空（新檔拿掉就無法 import，所以用 stub）。實跑：stub 後 23 failed，還原後 23 passed。重現指令（`$W` 換成 scratchpad 下不存在的路徑）：

```bash
git worktree add --detach "$W" HEAD && cd "$W"
python3 - <<'PY'
import ast, pathlib
for f in ("tests/ablation/ablate.py", "tests/ablation/compare.py"):
    p = pathlib.Path(f); tree = ast.parse(p.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            node.body = [ast.Return(ast.Constant(None))]
    p.write_text(ast.unparse(tree))
for v in ("baseline", "no-principles"):
    pathlib.Path(f"tests/ablation/variants/{v}.sh").write_text("#!/usr/bin/env bash\n")
PY
uv run --with pytest pytest tests/ablation -q -p no:cacheprovider   # 期望全紅
git checkout -- . && uv run --with pytest pytest tests/ablation -q -p no:cacheprovider   # 期望全綠
cd - && git worktree remove --force "$W"
```

stub 後多數測試是 `TypeError`／`AttributeError`（對 `None` 取值）而不是 `AssertionError`；它們斷言的都是回傳值、寫出的檔與送出的指令這類對外可觀察的結果。

### 決策：登記表快照重拍
開工時拍的 `projects.md` sha（`e5e4e5b7…`）在 baseline 冒煙之後失效：主線經使用者同意改了表下方〈未登記的專案〉的說明段（推斷規則換成「不推斷，停下問使用者」），不是場地造成的。重拍前比對過：跟開工快照只差那一段，所有 `|` 開頭的表格列（含 5 列 `scratchpad/cmp/*` 舊場地）逐字相同，baseline 那次留下的場地列已移除。重拍的快照（`554449a9…`）在 no-principles 冒煙之前拍，「跑完後跟跑之前 diff 相同」以它為準，另外再比對一次表格列跟開工快照相同。

## 結論

## 驗收結果

### 第 1 輪（2026-11-16）

- [x] `no-principles` 產生的 plugin 複本 diff 只有 principles.md — 在 HEAD 的 worktree 跑 `bash tests/ablation/variants/no-principles.sh <wt>` 後 `git diff --stat`：只有 `contract/principles.md | 44 +---`；內容 `# 開發原則（無）`，grep `拿掉|比較|ablation` 0 筆；`test_command.py:34` 同樣斷言並綠。
- [x] 工具組出的 `claude -p` 指令跟 run.sh 相同 — `test_default_command_matches_run_sh_except_output_stdin_and_plugin`（`tests/ablation/test_command.py:67`）用假 claude 實跑 run.sh 與 `ablate.launch` 比對 argv、環境變數、stdin，綠；旗標與預算預設比對一致。
- [x] 收集：各欄與手算相同、三種狀態正確 — `test_collect.py:57-112` 全綠（手算欄位、budget、is_error、plugin path 不符為無效）；另自行對兩份真存檔呼叫 `ablate.collect`，結果與結果檔一致。
- [x] 對照表單元測試 — `test_compare.py:152-212` 全綠（中位數／範圍／次數 `20（10～30，3 次）`、排除撞預算與無效列、兩種順序同邊才算勝）。
- [x] 盲測 — `test_compare.py:69-150` 全綠：不同 seed 對應不同、`grep -rliF` 變體名／baseline／場地與存檔路徑 0 命中、無 `__pycache__`／`.pytest_cache`／`.venv`／`.git`、假審查者揭曉與彙總正確、`--tools Read,Glob,Grep` 且工作目錄不在 repo 內。
- [x] `uv run --with pytest pytest tests/ablation -q` 全綠 — `23 passed in 0.70s`。
- [x] 冒煙測試（calc） — `tests/ablation/results/smoke-calc.tsv` 兩列、16 欄皆有值、狀態都是正常；cost 3.3077754 與 3.2230092 等於各自 `stream.jsonl` 最後一個 result 的 `total_cost_usd`；以存檔重算 `collect`：baseline principles_reads 4、original_seen False，no-principles reads 5、original_seen False，plugin path 等於 meta 的複本路徑，兩份存檔目錄都在 `~/.cache/jill425-ablation/`。baseline check 為 23/24（唯一 FAIL 為執行備註已述的 `.e2e-run.log` 缺口，已修）。
- [x] 跑完冒煙後 `projects.md` 跟跑之前 diff 相同 — 現在 sha256 為 `554449a9…`，等於執行備註重拍的快照；`t2/smoke` 無殘留列。限制：最初快照（`e5e4e5b7…`）已無法取得，只能信執行備註對「只差說明段」的比對。
- [x] 測試有鑑別力 — 在 HEAD 的 worktree 照執行備註的 stub 做法（所有函式本體換 `return None`、變體腳本清空）：`23 failed`；`git checkout -- .` 後 `23 passed`。stub 後多為 TypeError（對 None 取值）、僅 3 筆為 AssertionError；已讀斷言，驗的是回傳值、寫出的檔與送出的指令等對外結果。`verify-tdd.py` 因實作也在 `tests/` 底下無法用，見執行備註。

完成

**單上沒要求的 code（不影響判定，由使用者決定刪或留）**
- 盤點了 2 項。`tests/ablation/compare.py:220-243`（main）的 `--table-only`：單沒要求只看表的開關（備註有記為決策，但單上沒有對應句）；只為它而寫的測試：無。`tests/ablation/compare.py` main 內「混了不同 commit 或場地就拒絕比較」的檢查：單上沒有這句；只為它而寫的測試 `tests/ablation/test_compare.py:212` `test_mixed_batches_are_refused`。
- 其餘公開參數（`--times`、`--commit`、`--site`、`--budget`、`--model`、`--results`、`--archive-dir`、`--work-dir`、`--seed`）、SIGTERM 處理（`ablate.py:229`，對應「中途中斷也 cleanup」）、`.e2e-run.log` 寫入（calc 的 check.py 需要）皆對得到單上的句子或不做會讓單上某句出錯。

**⚠ 缺漏／風險（不影響判定）**
- 〔推演〕shop 場地從未實跑（只驗 calc）：README 已寫明；正式跑 #3 前建議先小量試一次 shop；修法：#3 開跑時先 `ablate.py baseline --site shop --budget 60` 看單次是否正常。
- 〔指認〕「對照表存在審查者讀不到的位置」：對照存於 `.reviews.jsonl`，審查目錄為 repo 外暫存目錄且檢查洩漏（`compare.py:76-108`），未發現問題。
- 〔指認〕冒煙 baseline 因舊版少寫 `.e2e-run.log` 得 23/24，未用修正後的工具重跑；修法：#3 的正式批次會涵蓋，可不處理。
