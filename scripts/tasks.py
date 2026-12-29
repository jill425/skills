#!/usr/bin/env python3
"""單的狀態與收尾：照 adapter §4 的規則推導每張單現在的狀態，列出合併或關閉之後可以清的東西。

單放在哪看主目錄 CLAUDE.md 的〈Task 單〉一節（契約〈Task 後端〉）；在 worktree 裡跑也是讀主目錄那一份。

用法（在專案目錄或它的 worktree 裡跑）：
  tasks.py list [--all]          每張單的狀態、能不能開工、相依、鎖與標記；預設不列沒有標記的完成單。
                                 還沒開工卻有續做錨點的單標「卡住」，不列為可開工
                                 帶 proposal 標籤的 issue 標「提案單」，不列為可開工：先用 jill425:proposal-review 審
  tasks.py cleanup [--decisions] 已關閉的單留下的鎖檔、worktree、本機分支，各附清掉的指令；只列不刪
  tasks.py prune-decisions [--dry-run]  刪掉決策紀錄裡已關閉的單的列（回顧跑完才清，契約〈生命週期〉）

「已關閉」：local-files 是 status Verified，github-issues 與 gitlab-issues 是 issue 不在 open 清單裡。
exit code：0 正常／1 CLAUDE.md 沒有合法的〈Task 單〉宣告／3 查不到單：gh 或 glab 失敗（不輸出半套結果）。
三種後端都支援：github-issues 用 gh 取資料，gitlab-issues 用 glab。
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

FETCH_FAILED = 3
LOCAL_STATUS = {"Not started": "待辦", "In progress": "執行中", "In review": "待測", "Done": "待測",
                "Failed": "修正重做", "Verified": "完成", "Passed": "完成"}
SECTION_END = re.compile(r"^\*\*(單上沒要求的 code|部署後確認|⚠ 缺漏)", re.M)
VERSION = re.compile(r"驗收(?:版本|的 commit)\**[:：]?\s*`?([0-9a-f]{7,40})")
POST_DEPLOY = re.compile(r"〔部署後〕|〔部署前，人工〕")
BACKENDS = ("github-issues", "gitlab-issues", "local-files")
PROPOSAL_LABEL = "proposal"


def run(args, cwd, check=True):
    done = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if check and done.returncode != 0:
        sys.exit(f"{' '.join(args)} 失敗：{done.stderr.strip()}")
    return done.stdout


def backend_of(main):
    """主目錄 CLAUDE.md 的〈Task 單〉一節宣告的後端；沒有這一節、或宣告不合法就停。"""
    claude = main / "CLAUDE.md"
    choices = "、".join(f"`{b}`" for b in BACKENDS)
    text = claude.read_text(encoding="utf-8", errors="replace") if claude.is_file() else ""
    section = re.search(r"^## Task 單[ \t]*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not section:
        sys.exit(f"{claude} 沒有 `## Task 單` 這一節。加上這一節，值從 {choices} 選一個：\n\n## Task 單\n\n- 後端：`local-files`")
    lines = re.findall(r"^- 後端：.*$", section.group(1), re.M)
    backend = {f"- 後端：`{b}`": b for b in BACKENDS}.get(lines[0].rstrip()) if len(lines) == 1 else None
    if not backend:
        sys.exit(f"{claude} 的〈Task 單〉一節要剛好有一行 `- 後端：` 加反引號包住的值，值從 {choices} 選一個。")
    return backend


def lock_of(common, ticket):
    """有效的鎖回它的內容，過期的回「過期」，沒有回空字串。"""
    lock = common / "jill425" / f"task-{ticket}.lock"
    if not lock.exists():
        return ""
    if time.time() - lock.stat().st_mtime > 120 * 60:
        return "過期"
    return "鎖住：" + " ".join(lock.read_text().split()[:2])


def parse_verdict(body):
    """一筆驗收結果的判定與驗收版本：('完成'｜'未過'｜'需人工確認', sha 或 None)。只看判定那一段的 checkbox。"""
    judged = SECTION_END.split(body, maxsplit=1)[0]
    version = VERSION.search(body)
    sha = version.group(1) if version else None
    if "驗收標準需人工確認" in judged:
        return "需人工確認", sha
    if re.search(r"^\s*- \[ \]", judged, re.M):
        return "未過", sha
    return ("完成" if re.search(r"^\s*- \[[xX]\]", judged, re.M) else "需人工確認"), sha


def same_commit(a, b):
    return bool(a and b) and (a.startswith(b) or b.startswith(a))


def derive_state(has_branch, has_request, verdict, version, head):
    """adapter §4 的推導：回 (狀態, [標記])。verdict 是最新一筆驗收結果的判定，沒有驗收結果時是 None。"""
    if verdict == "完成":
        moved = version and head and not same_commit(version, head)
        return "完成", ["完成後分支又有 commit"] if moved else []
    flags = ["驗收標準需人工確認"] if verdict == "需人工確認" else []
    if verdict == "未過" and (not version or not head or same_commit(version, head)):
        return "修正重做", flags
    if has_request:
        return "待測", flags
    return ("執行中" if has_branch else "待辦"), flags


def stuck_flags(state, has_anchor):
    """還沒開工卻有續做錨點：有人判定它卡住，原因寫在錨點裡（契約〈生命週期〉的卡住）。"""
    return ["卡住（見續做錨點）"] if state == "待辦" and has_anchor else []


def depends_on(body):
    line = re.search(r"^Depends on (.+)$", body or "", re.M)
    return re.findall(r"#(\d+)", line.group(1)) if line else []


def waits_for_deploy(body):
    """Test 方法有〔部署後〕或〔部署前，人工〕條件：這張單要等部署後確認（契約〈生命週期〉）。"""
    criteria = re.search(r"^## Test 方法\n(.*?)(?=^## |\Z)", body or "", re.M | re.S)
    return bool(criteria and POST_DEPLOY.search(criteria.group(1)))


def parse_task_file(text):
    """local-files 的單檔：frontmatter 的欄位，加上有沒有待做的部署後確認。"""
    front = re.match(r"---\n(.*?)\n---\n", text, re.S)
    fields = dict(re.findall(r"^(\w+):\s*(.*)$", front.group(1), re.M)) if front else {}
    fields["dependencies"] = re.findall(r"\d+", fields.get("dependencies", ""))
    fields["post_deploy"] = waits_for_deploy(text) and "### 部署後確認" not in text
    fields["anchor"] = bool(re.search(r"^### 續做錨點", text, re.M))
    return fields


def local_tickets(repo, common):
    tickets = []
    for file in sorted((repo / "tasks").glob("task-*.md"), key=lambda f: int(re.search(r"task-(\d+)", f.name).group(1))):
        f = parse_task_file(file.read_text())
        state = LOCAL_STATUS.get(f.get("status", ""), f.get("status", "?"))
        goal = f.get("kind") == "goal"
        flags = (["目標單"] if goal else []) + (["待部署後確認"] if state == "完成" and f["post_deploy"] else [])
        flags += stuck_flags(state, f["anchor"])
        tickets.append({"id": f.get("id", "?"), "title": f.get("title", ""), "state": state, "deps": f["dependencies"],
                        "flags": flags, "goal": goal, "proposal": False, "lock": lock_of(common, f.get("id", "?")),
                        "closed": state == "完成"})
    return tickets


def api(cli, service, repo, path):
    """`<cli> api` 的 GET，自動翻頁；失敗就停，不回半套結果，也不讀失敗時的 stdout。"""
    items, page = [], 1
    while True:
        sep = "&" if "?" in path else "?"
        done = subprocess.run([cli, "api", f"{path}{sep}per_page=100&page={page}"], cwd=repo, capture_output=True, text=True)
        if done.returncode != 0:
            print(f"查 {service} 失敗（{path}）：{done.stderr.strip()}", file=sys.stderr)
            sys.exit(FETCH_FAILED)
        batch = json.loads(done.stdout)
        items += batch
        if len(batch) < 100:
            return items
        page += 1


def glab(repo, path):
    return api("glab", "GitLab", repo, path)


def gh(repo, path):
    """path 用 repos/{owner}/{repo}/… 的佔位寫法，由 gh 從專案的 remote 解析。"""
    return api("gh", "GitHub", repo, path)


def branch_heads(repo):
    """{分支名: sha}，本機優先；origin 的只在本機沒有時用。"""
    heads = {}
    for line in run(["git", "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/remotes/origin", "refs/heads"], repo).splitlines():
        name, sha = line.split()
        heads.setdefault(name.removeprefix("origin/"), sha)  # for-each-ref 照 refname 排：refs/heads 在 refs/remotes 前面
    return heads


class GitLab:
    """gitlab-issues 的資料：用 glab 取，轉成 issue 後端共用的形狀。"""
    request = "MR"

    def __init__(self, repo):
        self.repo = repo

    def issues(self):
        """開著的 issue：[{id, title, body, proposal}]。"""
        return [{"id": str(i["iid"]), "title": i["title"], "body": i.get("description"),
                 "proposal": PROPOSAL_LABEL in (i.get("labels") or [])}
                for i in glab(self.repo, "projects/:id/issues?state=opened")]

    def request_branches(self):
        """有開著的 MR 的分支名。"""
        return {m["source_branch"] for m in glab(self.repo, "projects/:id/merge_requests?state=opened")}

    def comments(self, ticket):
        """一張單的留言本文，新的在前；不含系統留言。"""
        return [n["body"] for n in glab(self.repo, f"projects/:id/issues/{ticket}/notes?sort=desc") if not n["system"]]

    def merged_request(self, branch):
        """這條分支已合併的 MR：(稱呼, 它的 sha)；沒有就回 None。"""
        merged = glab(self.repo, f"projects/:id/merge_requests?state=merged&source_branch={urllib.parse.quote(branch, safe='')}")
        return (f"MR !{merged[0]['iid']}", merged[0].get("sha")) if merged else None


class GitHub:
    """github-issues 的資料：用 gh 取，轉成 issue 後端共用的形狀。"""
    request = "PR"

    def __init__(self, repo):
        self.repo = repo

    def issues(self):
        """開著的 issue：[{id, title, body, proposal}]。這個端點會混入 PR，帶 pull_request 欄位的不算。"""
        return [{"id": str(i["number"]), "title": i["title"], "body": i.get("body"),
                 "proposal": any(label["name"] == PROPOSAL_LABEL for label in i.get("labels") or [])}
                for i in gh(self.repo, "repos/{owner}/{repo}/issues?state=open") if "pull_request" not in i]

    def request_branches(self):
        """有開著的 PR 的分支名。"""
        return {p["head"]["ref"] for p in gh(self.repo, "repos/{owner}/{repo}/pulls?state=open")}

    def comments(self, ticket):
        """一張單的留言本文，新的在前（API 回的是舊的在前）。"""
        return [c["body"] or "" for c in reversed(gh(self.repo, f"repos/{{owner}}/{{repo}}/issues/{ticket}/comments"))]

    def merged_request(self, branch):
        """這條分支最新合併的 PR：(稱呼, 它的 sha)；沒有就回 None。head= 不帶 {owner}: 的話 GitHub 會忽略這個條件。"""
        closed = gh(self.repo, f"repos/{{owner}}/{{repo}}/pulls?state=closed&head={{owner}}:{urllib.parse.quote(branch, safe='')}")
        merged = max((p for p in closed if p["merged_at"]), key=lambda p: p["merged_at"], default=None)
        return (f"PR #{merged['number']}", merged["head"]["sha"]) if merged else None


REMOTES = {"gitlab-issues": GitLab, "github-issues": GitHub, "local-files": None}  # 每種後端都要列：漏列的不能被當成 local-files


def issue_tickets(remote, repo, common):
    """issue 後端的單：資料從 remote 取，狀態照 adapter §4 推導。"""
    heads = branch_heads(repo)
    requests = remote.request_branches()
    tickets = []
    for issue in remote.issues():
        iid = issue["id"]
        goal = issue["title"].startswith("目標：")
        branch = next((b for b in heads if b.startswith(iid + "-")), None)
        notes = [body.lstrip() for body in remote.comments(iid)]
        result = next((b for b in notes if b.startswith("## 驗收結果")), None)
        verdict, version = parse_verdict(result) if result else (None, None)
        state, flags = derive_state(bool(branch), branch in requests, verdict, version, heads.get(branch))
        flags += stuck_flags(state, any(b.startswith("## 執行備註：續做錨點") for b in notes))
        if goal:
            state, flags = "待辦", ["目標單"]
        elif issue["proposal"]:
            state, flags = "待辦", ["提案單"]
        elif state == "完成" and waits_for_deploy(issue["body"]) and not any(b.startswith("## 部署後確認") for b in notes):
            flags.append("待部署後確認")
        tickets.append({"id": iid, "title": issue["title"], "state": state, "deps": depends_on(issue["body"]),
                        "flags": flags, "goal": goal, "proposal": issue["proposal"], "lock": lock_of(common, iid), "closed": False})
    return sorted(tickets, key=lambda t: int(t["id"]))


def with_startable(tickets, closed):
    """可開工：待辦或修正重做、不是目標單也不是提案單、相依的單都已完成或已關閉。closed(id) 回答清單外的單。"""
    state = {t["id"]: t["state"] for t in tickets}
    for t in tickets:
        waiting = [d for d in t["deps"] if state.get(d, "完成" if closed(d) else "?") != "完成"]
        stuck = any(f.startswith("卡住") for f in t["flags"])
        t["startable"] = t["state"] in ("待辦", "修正重做") and not t["goal"] and not t["proposal"] and not waiting and not stuck
        t["waiting"] = waiting
    return tickets


def setting(repo):
    """(git 的共用目錄, 主目錄, remote)；remote 是 issue 後端的資料來源，local-files 是 None。"""
    common = (repo / run(["git", "rev-parse", "--git-common-dir"], repo).strip()).resolve()
    main = common.parent if common.name == ".git" else repo
    backend = backend_of(main)
    remote = REMOTES[backend]
    return common, main, remote and remote(repo)


def open_tickets(main, common, remote):
    """還沒關閉的單號。"""
    if not remote:
        return {t["id"] for t in local_tickets(main, common) if not t["closed"]}
    return {i["id"] for i in remote.issues()}


def cmd_list(repo, args):
    common, main, remote = setting(repo)
    if not remote:
        tickets = with_startable(local_tickets(main, common), lambda _id: False)
    else:
        tickets = with_startable(issue_tickets(remote, repo, common), lambda _id: True)
    print("| 單號 | 狀態 | 可開工 | 相依 | 鎖 | 標記 | 標題 |\n|---|---|---|---|---|---|---|")
    for t in tickets:
        if t["closed"] and not t["flags"] and not args.all:
            continue
        deps = "、".join(f"#{d}" + ("（未完成）" if d in t["waiting"] else "") for d in t["deps"])
        print(f"| #{t['id']} | {t['state']} | {'是' if t['startable'] else ''} | {deps} | {t['lock']} | {'、'.join(t['flags'])} | {t['title']} |")


def worktrees(repo):
    """主目錄以外的 worktree：[(路徑, 分支名或空字串)]。"""
    found, path = [], None
    for line in run(["git", "worktree", "list", "--porcelain"], repo).splitlines() + [""]:
        if line.startswith("worktree "):
            path, branch = line[9:], ""
        elif line.startswith("branch "):
            branch = line.split("/", 2)[-1]
        elif not line and path:
            found.append((path, branch))
            path = None
    return found[1:]


def ticket_of(name):
    match = re.match(r"(\d+)-", name)
    return match.group(1) if match else None


def cmd_cleanup(repo, args):
    common, main, remote = setting(repo)
    open_ids = open_tickets(main, common, remote)
    temp = [d.rstrip("/") + "/" for d in ("/tmp", "/private/tmp", os.path.realpath(tempfile.gettempdir()))]
    lines = []
    for lock in sorted((common / "jill425").glob("task-*.lock")):
        ticket = re.search(r"task-(.+)\.lock", lock.name).group(1)
        expired = lock_of(common, ticket) == "過期"
        if expired or ticket not in open_ids:
            lines.append(f"鎖檔 #{ticket}（{'過期' if expired else '單已關閉'}）：`rm {lock}`")
    for path, branch in worktrees(repo):
        ticket = ticket_of(branch or Path(path).name)
        if not Path(path).exists():
            lines.append(f"worktree {path}（目錄已不在）：`git worktree prune`")
        elif any(path.startswith(t) for t in temp):
            lines.append(f"暫存 worktree {path}（先確認沒有 session 還在用）：`git worktree remove --force {path}`")
        elif remote and ticket and ticket not in open_ids:
            dirty = "；⚠ 有沒 commit 的改動，先看過" if run(["git", "status", "--porcelain"], path, check=False).strip() else ""
            lines.append(f"worktree {path}（#{ticket} 已關閉{dirty}）：`git worktree remove {path}`")
    if remote:
        for branch, tip in branch_heads(repo).items():
            ticket = ticket_of(branch)
            local = run(["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], repo, check=False).strip()
            if not ticket or ticket in open_ids or not local:
                continue
            merged = remote.merged_request(branch)
            if merged and same_commit(merged[1], tip):
                note = f"{merged[0]} 已合併，本機與它相同"
            elif merged:
                note = f"⚠ {merged[0]} 已合併，但本機的 commit 跟它不同，先看過"
            else:
                note = f"⚠ 找不到已合併的 {remote.request}，先看過"
            lines.append(f"本機分支 {branch}（#{ticket} 已關閉；{note}）：`git branch -D {branch}`")
    log = common / "jill425" / "decisions.tsv"
    if args.decisions and log.exists():
        stale = len(log.read_text().splitlines()) - 1 - len(kept_rows(log, open_ids))
        if stale:
            lines.append(f"決策紀錄 {stale} 列屬於已關閉的單：`{Path(__file__)} prune-decisions`")
    print("\n".join(f"- {l}" for l in lines) if lines else "沒有可以清的。")
    if lines:
        print("\n以上只列不刪。刪分支照契約 invariant 4 先問人。")


def ticket_ids(row):
    cells = row.split("\t")
    return re.findall(r"\d+", cells[1]) if len(cells) > 1 else []


def kept_rows(log, open_ids):
    """決策紀錄裡要留的列：單號是 - 的，或單號欄裡任一張還沒關閉的。"""
    return [r for r in log.read_text().splitlines()[1:] if not ticket_ids(r) or set(ticket_ids(r)) & open_ids]


def cmd_prune(repo, args):
    common, main, remote = setting(repo)
    log = common / "jill425" / "decisions.tsv"
    if not log.exists():
        print(f"沒有決策紀錄：{log}")
        return
    rows = log.read_text().splitlines()
    kept = kept_rows(log, open_tickets(main, common, remote))
    gone = sorted({i for r in rows[1:] if r not in kept for i in ticket_ids(r)}, key=int)
    print(f"{'會刪' if args.dry_run else '刪掉'} {len(rows) - 1 - len(kept)} 列（單 {'、'.join('#' + i for i in gone) or '無'}），留 {len(kept)} 列：{log}")
    if not args.dry_run and len(kept) < len(rows) - 1:
        swap = log.with_suffix(".tsv.new")
        swap.write_text("\n".join([rows[0], *kept]) + "\n")
        swap.replace(log)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("list").add_argument("--all", action="store_true")
    sub.add_parser("cleanup").add_argument("--decisions", action="store_true")
    sub.add_parser("prune-decisions").add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    repo = Path(run(["git", "-C", args.repo, "rev-parse", "--show-toplevel"], ".").strip())
    {"list": cmd_list, "cleanup": cmd_cleanup, "prune-decisions": cmd_prune}[args.command](repo, args)


if __name__ == "__main__":
    main()
