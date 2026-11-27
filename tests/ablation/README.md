# 拿掉一項再跑

拿掉 plugin 的一項（例如 `contract/principles.md`）再跑端到端場地，跟沒拿掉的比，看那一項還有沒有用。這是 plugin 自己的開發測試，不在 task 工作流裡，也沒有 skill 會叫用它。

**一律串行跑**：每個場地的 `setup.sh` 會往你真實的 `~/.claude/task-backends/projects.md` 追加一列，`cleanup.sh` 讀改寫整份檔案移除它；兩個同時跑會互相蓋掉。

## 跑法

```bash
tests/ablation/ablate.py baseline --times 3                 # 預設 shop 場地（tests/e2e/large/）
tests/ablation/ablate.py no-principles --times 3
tests/ablation/compare.py tests/ablation/results/runs.tsv --variant no-principles
```

- `ablate.py <變體>`：從 `--commit`（預設 `HEAD`）開一個 git worktree 當 plugin 複本、套用 `variants/<變體>.sh`，再串行跑 `--times` 次：建場地 → 跟 `tests/e2e/run.sh` 相同的 `claude -p`（多 `--output-format stream-json --verbose` 與 `< /dev/null`，`--plugin-dir` 指向複本）→ 把各 result 的文字寫進場地的 `.e2e-run.log`（跟 `run.sh` 的文字輸出一樣，calc 的 `check.py` 從它找彙總）→ `check.py` → 存檔 → `tests/e2e/cleanup.sh`。中途失敗或按 Ctrl-C 也會清場地與複本。
  - `--site calc` 改用 `tests/e2e/` 的小場地，便宜地冒煙測試。
  - `--budget` 是每次的花費上限（美元），預設跟 `run.sh` 一樣 30；shop 建議 60。
  - `--results` 預設 `tests/ablation/results/runs.tsv`，每跑一次追加一列，這個檔要 commit。repo 是公開的，所以 `archive` 欄在家目錄底下時寫成 `~/` 開頭，不露出本機使用者名稱。
  - `--archive-dir` 預設 `~/.cache/jill425-ablation/`：每次一個目錄，放場地快照（`src/`、`tests/`、`tasks/`、`data/`、`pyproject.toml`，取版控內與未忽略的檔）、原始 stream-json、stderr、`check.py` 輸出、session 紀錄（含 subagent）。
  - `--work-dir` 是場地與複本放哪，預設系統暫存目錄；目錄名是隨機的，不帶變體名。
- `compare.py <結果檔> --variant <變體>`：把 `baseline` 與該變體狀態為正常的列依序配對做盲測，再印對照表。`--table-only` 只印表，`--seed` 決定 P／Q 怎麼分。兩邊的列要是同一個 commit、同一個場地，否則拒絕比較：每一批用自己的 `--results`，另一個變體要跟 baseline 比時用 `ablate.py --commit <baseline 那批的 commit>`。

## 變體

`variants/<名稱>.sh <複本目錄>` 對複本做修改。`baseline.sh` 不改任何東西；`no-principles.sh` 把 `contract/principles.md` 換成只有標題（加「（無）」）的中性內容，引用它的地方不動。新變體照這個寫法加一個檔，內容不要寫出會讓 agent 察覺在做實驗的字。

## 每一次的有效性

任一不符，這一次標為「無效」，不列入統計（目前只認 `principles.md`；新變體改別的檔時，`ablate.py` 的 `PRINCIPLES` 與這條檢查要一起改）：
- stream-json 的 init 事件裡，jill425 只有一個、`path` 是複本。
- session 紀錄（主線與 subagent 的工具結果，含 `Bash cat`）至少讀過一次變體版的 `principles.md`，而且變體改過它時，沒有讀到原文的任何一行。

其他狀態：result 事件 `subtype` 是 `error_max_budget_usd` 為「撞預算」，其餘 `is_error` 為「is_error」。

## 結果檔欄位

| 欄位 | 來源 |
|---|---|
| `variant`、`run`、`commit`、`site`、`claude_version`、`archive` | 參數、`git rev-parse`、`claude --version`、存檔路徑 |
| `main_model`、`models` | init 事件的 `model`；最後一個 result 事件 `modelUsage` 的鍵（含 subagent） |
| `status` | 正常／撞預算／is_error／無效 |
| `check_pass`、`check_total` | `check.py` 輸出的 `PASS` 行數與 `PASS`＋`FAIL` 行數 |
| `cost_usd` | 最後一個 result 事件的 `total_cost_usd`（累計，含 subagent） |
| `num_turns` | 各 result 事件 `num_turns` 的總和：有背景 subagent 時 `-p` 每輪印一個 result，每個只算那一輪 |
| `duration_s` | session 紀錄（含 subagent）第一筆到最後一筆 `timestamp` 的秒數；result 的 `duration_ms` 不含等背景 subagent 的時間 |
| `verify_rounds` | 各單檔 `### 第 N 輪` 的節數總和 |
| `lines` | `src/` 與 `tests/` 下 `*.py` 的非空行 |

## 盲測

- P／Q 各含 `src/`、`tests/`、`data/`、`pyproject.toml` 與各單的標題和原始四段（背景、目標、做法、Test 方法，checkbox 恢復未勾）；不含快取。變體名、場地、複本與存檔路徑出現在 P／Q 任何地方時拒絕審查。
- 審查者是 `claude -p --model opus --tools Read,Glob,Grep --disable-slash-commands --no-session-persistence --setting-sources ""`，工作目錄是 repo 外的暫存目錄，只放 P、Q 與 `criteria.md`。`--setting-sources ""` 實測不載入使用者設定、CLAUDE.md 與已安裝的 plugin；`--bare` 只認 `ANTHROPIC_API_KEY`，用 OAuth 登入時不能用。
- 兩份標準各審一次：中立標準（需求、可讀性、測試是否測行為、加新需求要改幾處）與 principles 標準（baseline commit 的 `principles.md`〈設計〉〈測試〉）。每份標準兩種順序（P／Q 對調）各審一次，兩次判同一邊才算勝負，否則算相當。
- 審查完才揭曉對照：審查者的原始輸出（每個面向的判定與 `檔案:行` 證據、整體偏好、自認猜不猜得出哪份條件改過）連同 P／Q 對照、揭曉後的勝方與花費，追加到結果檔旁的 `<結果檔名>.reviews.jsonl`。每次執行 `compare.py` 都重審全部配對；同一對審過不只一次時，彙總以最後一次為準。

## 對照表

只用狀態為正常的列，每個變體每個數字印中位數、範圍與次數；其他狀態的列另外列出。兩邊 `check.py` 都只差 1 項以內時，註明這欄沒有鑑別力。盲測依兩份標準各彙總成拿掉版的「勝／敗／相當」。

## 花費與時間

2026-11-16 用 calc 場地冒煙各跑 1 次（claude 2.1.311，主線 sonnet，`--budget 30`）：

| 變體 | 花費（`total_cost_usd`） | 耗時 |
|---|---|---|
| baseline | $3.31 | 555 秒 |
| no-principles | $3.22 | 497 秒 |

calc 一次約 $3.3、10 分鐘。shop 場地有 4 張較大的單，這個工具還沒跑過；`tests/e2e/README.md` 給它的上限是 $60、執行者要 15–40 分鐘，跑 N 次就是 N 倍，全部串行。盲測每一對叫 4 次 opus（兩份標準 × 兩種順序）。

## 自動測試

```bash
uv run --with pytest pytest tests/ablation -q
```

不叫 `claude`：指令跟 `run.sh` 的比對用假的 `claude`，收集用存在 `fixtures/` 的真實 stream-json 樣本，盲測用寫死輸出的假審查者。
