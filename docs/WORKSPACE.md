# 工作區與磁碟政策（2027-01-02 重整後）

## 現況：只有兩個工作樹

| 路徑 | 角色 |
|---|---|
| `D:/Dick/Project/ChaseLights` | git 主體（唯一 `main` 所在） |
| `F:/ChaseLights/worktrees/cl-pipeline-fix` | 實際工作樹（分支 `fix/pipeline-nowapp`，以 fast-forward 對齊 main） |

`git worktree list` 應該只出現這兩個。**新增第三個之前先問：這一件事能不能在現有工作樹做完？**

## 為什麼重整（2027-01-02 的實測）

| 項目 | 重整前 | 重整後 |
|---|---|---|
| 註冊的 worktree | 163 個（散在 C／D／F） | 2 個 |
| worktree 佔用 | 約 65.6 GB | 已移除 |
| `C:/tmp` | 24 GB | 2.3 GB |
| `D:/tmp` | 19.6 GB（863 個條目） | 0.1 GB |
| `D:/ChaseLightsWorkspace` | 數 GB | 129 MB |
| 磁碟可用（C／D／F） | 296G／556G／529G | 318G／1.3T／612G |

## 規則

1. **一時性的分支操作用同一個工作樹**，靠 `git switch` 切換；不要為每個 ticket 開 worktree。
   需要並行時最多再開一個，用完當天移除。
2. **移除 worktree 前先救援未提交的變更**——分支 ref 留在共用 `.git`，commit 不會消失，只有未提交的編輯會。
   救援寬度：`summary.txt`（diff --stat + name-status + status）永遠寫；完整 `.diff` 只在 <2 MB 時寫；未追蹤檔案 <200 個且 <50 MB 才打包。
   **不要**把 `data/*.json` 這類生成檔的完整 diff 存起來（第一次嘗試存了 4 GB，毫無用處）。
3. **暫存目錄不留在 repo 附近**：一律用 `%LOCALAPPDATA%\hermes\profiles\chaselights_manager\cache\scratch`（Hermes 會在 24 小時後清）。
   `C:/tmp`、`D:/tmp`、`F:/tmp` 不是暫存區，是垃圾場——2027-01-02 之前有 1,000 多個過期條目。
4. 每次大規模重整後重跑盤點，把數字寫回這份文件。

## 工具

```bash
# 盤點（read-only）：產生 docs/worktree-inventory.json / .md
python ops/docs/worktree_inventory.py

# 重整（預設 dry-run，--apply 才實際移除）
python ops/docs/worktree_consolidate.py --apply
```

## 救援檔案在哪

`F:/ChaseLights/archive/`

- `patches/` — 每個被移除 worktree 的 `summary.txt`（改了哪些檔）、小於 2 MB 的 `.diff`、小型未追蹤檔 tar
- `worktree-removal-pass2.json` — 每個 worktree 的處置記錄（分支名、是否移除、救援了什麼）
- `scratch-2027-01-02/` — 被刪除的 `D:/tmp`／`F:/tmp`／`D:/parity`／`D:/tmp_skel2` 檔案清單（manifest，不是內容）
- `F:/ChaseLights/AI-HANDOFF/`、`cloudsea-workshop/` — 保留不動

分支：重整後仍保留 **1,216 個 branch ref**（大多已合併的歷史分支）。要清可以另外做，但風險與收益都比 worktree 小得多。
