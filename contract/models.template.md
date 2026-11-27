# jill425 模型分配

複製到 `~/.claude/jill425-models.md` 再改。只寫要改的場景，沒寫的照 `dispatch.md`〈模型分配〉的預設。

格式：`場景: 模型 [effort]`，一行一個。
- 模型：`opus`、`sonnet`、`haiku`、`fable`，或 `inherit`（不指定，跟派它的一方同一個）。
- effort（可省）：`low`、`medium`、`high`、`xhigh`、`max`。

場景名稱：`執行（一般）`、`執行（困難）`、`執行（文件）`、`收尾審查`、`驗收`、`開子單`、`攻擊者 A`、`攻擊者 B`、`設計者 A`、`設計者 B`、`how 探索者`、`how 解說者`、`why 調查者`、`why 彙整者`、`reflect 審視者`、`reflect 彙整者`。

`收尾審查`、`驗收` 改了之後，只要跟這張單的執行者不是同一個模型就用它；同一個時退回預設規則，挑不同的模型。這兩個場景寫 `inherit` 也算同一個，因為派它們的就是執行者。`攻擊者 A`、`攻擊者 B` 設成同一個模型時，B 退回預設。

範例：

```
執行（一般）: opus high
執行（困難）: fable xhigh
驗收: sonnet high
```
