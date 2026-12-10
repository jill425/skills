#!/usr/bin/env python3
"""反向驗證：拿掉一張單的實作，確認它新增的每個測試都會紅；放回實作後全綠。

用法：
  verify-tdd.py --id 12                    # local-files：基底＝第一個 `#12 ` commit 的 parent
  verify-tdd.py --base origin/develop      # issue 後端：基底＝與 PR／MR 目標分支的 merge-base（給遠端追蹤分支，本機的常落後）
  選項：--repo DIR  --workdir DIR  --copy PATH（可重複，未進版控但測試要用的檔）
        --runner "uv run pytest"（預設）
        --pins NAME（可重複）：守門測試，釘的是單上要求維持不變的行為，拿掉實作照樣過是預期的

exit code：0 通過／1 未過／2 通過但有項目需人工看／3 無法驗證（環境）
拿掉實作後測試無法收集時（新模組、新函式被 import），改用 stub 再驗一次：實作檔放回，
只把這張單新增或改過的函式本體換成 `return None`。
參數化測試逐個參數看：拿掉實作後只有部分參數斷言失敗時，列出照樣過的參數請人工看。
有實作時被 skip 的測試、--pins 指名而且拿掉實作照樣過的守門測試，都列為需人工看。
v1 只支援 pytest；「新增的測試」以 `def test_*` 名稱比對基底版本，既有測試改了斷言不在檢查範圍。
本體與基底某個測試相同的（改名、搬到別的檔）是既有測試，不列入。
"""
import argparse
import ast
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

TEST_DEF = re.compile(r"^\s*(?:async\s+)?def\s+(test\w*)\s*\(", re.M)
TEST_SIDE = re.compile(r"(^|/)(tests?|testing)/|(^|/)conftest\.py$|(^|/)test_[^/]*\.py$|_test\.py$")
TEST_FILE = re.compile(r"(^|/)test_[^/]*\.py$|_test\.py$")

PASS, FAIL, MANUAL, UNVERIFIABLE = 0, 1, 2, 3
ANY_GREEN_FIRST = ("passed", "skipped", "error", "failure")
ANY_RED_FIRST = ("failure", "error", "passed", "skipped")
SURVIVED = "⚠ 參數 "
PINNED = "⚠ 守門測試"
SKIPPED = "⚠ 有實作時被 skip"
NO_STUB = (SURVIVED, PINNED, SKIPPED)


def git(repo, *args, check=True):
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and out.returncode != 0:
        sys.exit(f"git {' '.join(args)} 失敗：{out.stderr.strip()}")
    return out.stdout


def resolve_base(repo, task_id, base_ref, head):
    if base_ref:
        return git(repo, "merge-base", base_ref, head).strip(), None
    commits = git(repo, "log", "--reverse", "--format=%H", f"--grep=^#{task_id} ", head).split()
    if not commits:
        sys.exit(f"找不到 `#{task_id} ` 開頭的 commit")
    touched = set()
    for sha in commits:
        touched.update(git(repo, "show", "--name-only", "--format=", sha).split())
    return git(repo, "rev-parse", f"{commits[0]}^").strip(), touched


def stale_base(repo, base_ref, head):
    """本機分支落後 origin 的同名分支、而且因此算出較舊的基底時，回傳要印的訊息；否則回傳 None。"""
    local_ref, remote = f"refs/heads/{base_ref}", f"origin/{base_ref}"
    for ref in (local_ref, f"refs/remotes/{remote}"):
        if subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", ref], capture_output=True).returncode:
            return None
    stale, fresh = (git(repo, "merge-base", ref, head).strip() for ref in (local_ref, f"refs/remotes/{remote}"))
    older = subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", stale, fresh]).returncode == 0
    if stale == fresh or not older:
        return None
    behind = git(repo, "rev-list", "--count", f"{local_ref}..refs/remotes/{remote}").strip()
    return (f"✗ 本機的 `{base_ref}` 落後 `{remote}` {behind} 個 commit，算出的基底會把別張單的改動也當成這張單的拿掉。"
            f"改用 `--base {remote}`。")


def changed_files(repo, base, head, touched):
    rows = git(repo, "diff", "--name-status", "--no-renames", base, head).splitlines()
    changes = [tuple(r.split("\t", 1)) for r in rows]
    return [(s, p) for s, p in changes if touched is None or p in touched]


def new_test_names(repo, base, head, path):
    after = TEST_DEF.findall(git(repo, "show", f"{head}:{path}"))
    before = git(repo, "show", f"{base}:{path}", check=False)
    return sorted(set(after) - set(TEST_DEF.findall(before)))


def test_shapes(src):
    """{測試名: {去掉名稱後的樣子}}：參數、decorator 與本體。同名的測試（不同類別）各算一個；解析不了回空。"""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return {}
    shapes = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            shape = ast.dump(ast.Module(body=[node.args, *node.decorator_list, *node.body], type_ignores=[]))
            shapes.setdefault(node.name, set()).add(shape)
    return shapes


def carried_over(repo, base, head, changes, new_tests):
    """新增的測試裡，本體跟基底某個已經不在原處的測試相同的：[(path, name)]。基底只看這張單改過或刪掉的測試檔。"""
    before = set()
    for status, path in changes:
        if status != "A" and TEST_FILE.search(path):
            still = test_shapes(git(repo, "show", f"{head}:{path}", check=False)) if status != "D" else {}
            for name, shapes in test_shapes(git(repo, "show", f"{base}:{path}", check=False)).items():
                before |= shapes - still.get(name, set())
    found = []
    for path, names in new_tests.items():
        shapes = test_shapes(git(repo, "show", f"{head}:{path}"))
        found += [(path, n) for n in names if shapes.get(n) and shapes[n] <= before]
    return found


def module_of(path):
    return path[:-3].replace("/", ".")


def spellings(module):
    """junit 的 classname 相對 pytest 的 rootdir；設定檔在子目錄時比 repo 相對路徑短，由長到短試。"""
    parts = module.split(".")
    return [".".join(parts[i:]) for i in range(len(parts))]


def run_pytest(runner, wt, files, xml_path):
    cmd = shlex.split(runner) + [*files, "-q", "-p", "no:cacheprovider", "--continue-on-collection-errors", f"--junitxml={xml_path}"]
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    proc = subprocess.run(cmd, cwd=wt, env=env, capture_output=True, text=True)
    return proc.returncode, proc.stdout[-2000:] + proc.stderr[-2000:]


def parse_junit(xml_path):
    """回傳 ({(module, 含參數 id 的 name): outcome}, {壞掉無法收集的 module})。"""
    results, broken = {}, set()
    if not Path(xml_path).exists():
        return results, broken
    for case in ET.parse(xml_path).iter("testcase"):
        cls, name = case.get("classname", ""), case.get("name", "")
        kinds = {child.tag for child in case}
        if not cls and "error" in kinds:
            broken.add(name)
            continue
        outcome = "failure" if "failure" in kinds else "error" if "error" in kinds else \
                  "skipped" if "skipped" in kinds else "passed"
        results[(cls, name)] = outcome
    return results, broken


def hits_for(results, module, name):
    """這個測試函式的每個案例（參數化時一個參數一筆）：[(含參數 id 的 name, outcome)]。"""
    for mod in spellings(module):
        hits = [(n, o) for (cls, n), o in results.items()
                if n.split("[")[0] == name and (cls == mod or cls.startswith(mod + "."))]
        if hits:
            return hits
    return []


def outcome_for(results, broken, module, name, order=ANY_GREEN_FIRST):
    if broken.intersection(spellings(module)):
        return "collect-error"
    hits = [o for _, o in hits_for(results, module, name)]
    if not hits:
        return "missing"
    return next((o for o in order if o in hits), hits[0])


def import_leak(runner, wt, repo):
    """worktree 的測試若 import 到主目錄的 code，兩輪都在測錯的樹。"""
    argv = shlex.split(runner)
    if argv[-2:] == ["-m", "pytest"]:
        argv = argv[:-2]
    elif argv[-1] == "pytest":
        argv = argv[:-1] + ["python"]
    probe = "import site,sys;print('\\n'.join(site.getsitepackages()+[sys.prefix]))"
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    out = subprocess.run(argv + ["-c", probe], cwd=wt, env=env, capture_output=True, text=True).stdout
    for sp in out.split():
        for f in list(Path(sp).glob("*.pth")) + list(Path(sp).glob("*.dist-info/direct_url.json")):
            text = f.read_text(errors="ignore")
            if str(repo) in text and str(wt) not in text:
                return f"{f} 指向主目錄 {repo}"
    return None


def remove_implementation(wt, base, impl_changes):
    for status, path in impl_changes:
        if status == "A":
            (Path(wt) / path).unlink(missing_ok=True)
        else:
            git(wt, "checkout", base, "--", path)


def functions(src):
    """{限定名稱: (節點, 原始碼)}，含類別裡的方法，不含函式裡的巢狀函式。"""
    found = {}

    def walk(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found[prefix + child.name] = (child, ast.get_source_segment(src, child))
            elif isinstance(child, ast.ClassDef):
                walk(child, f"{prefix}{child.name}.")

    walk(ast.parse(src), "")
    return found


def stub_implementation(wt, base, head, impl_changes):
    """放回實作檔，把這張單新增或改過的函式本體換成 `return None`。回傳換掉的函式數。"""
    stubbed = 0
    for status, path in impl_changes:
        if status == "D":
            continue
        git(wt, "checkout", head, "--", path)
        if not path.endswith(".py"):
            continue
        file = Path(wt) / path
        src = file.read_text()
        before = functions(git(wt, "show", f"{base}:{path}", check=False) or "")
        lines = src.split("\n")
        changed = [node for name, (node, text) in functions(src).items() if before.get(name, (None, None))[1] != text]
        for node in sorted(changed, key=lambda n: n.lineno, reverse=True):
            first = node.body[0]
            lines[first.lineno - 1:node.end_lineno] = [lines[first.lineno - 1][:first.col_offset] + "return None"]
        file.write_text("\n".join(lines))
        stubbed += len(changed)
    return stubbed


def judge_stubbed(rows, stubbed):
    """stub 只會把「需人工看」升成通過：stub 後斷言失敗才算有鑑別力，其餘維持原判。"""
    out, levels = [], {PASS}
    for path, name, r, h, verdict in rows:
        level = FAIL if verdict.startswith("✗") else PASS if verdict == "✓" else MANUAL
        if level == MANUAL and not verdict.startswith(NO_STUB):
            s = outcome_for(*stubbed, module_of(path), name)
            r = f"{r}；stub：{s}"
            if s == "failure":
                verdict, level = "✓（函式本體換成 return None 後斷言失敗）", PASS
            elif s == "passed":
                verdict = "⚠ 函式本體換成 return None 後仍通過：測試沒檢查結果，或實作不在函式本體，請人工看"
        out.append((path, name, r, h, verdict))
        levels.add(level)
    return out, FAIL if FAIL in levels else max(levels)


def judge(new_tests, head, reverted, pins=()):
    rows, levels = [], {PASS}
    for path, names in new_tests.items():
        mod = module_of(path)
        for name in names:
            h = outcome_for(*head, mod, name, ANY_RED_FIRST)
            r = outcome_for(*reverted, mod, name)
            cases = hits_for(reverted[0], mod, name)
            survived = sorted(n for n, o in cases if o == "passed")
            if h == "skipped":
                verdict, level = f"{SKIPPED}：這個環境沒跑到它。補齊環境重跑，或在證據行寫明跑不了的原因", MANUAL
            elif h != "passed":
                verdict, level = f"✗ 有實作卻沒綠（{h}）", FAIL
            elif r == "failure":
                verdict, level = "✓", PASS
            elif r == "passed" and name in pins:
                verdict, level = f"{PINNED}：拿掉實作照樣過。在證據行寫它釘的是單上哪一句要求維持不變的行為", MANUAL
            elif r == "passed" and any(o == "failure" for _, o in cases) and all("[" in n for n in survived):
                r = "部分 failure"
                verdict, level = f"{SURVIVED}{'、'.join(survived)} 拿掉實作照樣過，其餘參數斷言失敗；請人工看這些參數釘的是不是既有行為", MANUAL
            elif r == "passed":
                verdict, level = "✗ 拿掉實作照樣過：測試沒鑑別力", FAIL
            elif r == "collect-error":
                verdict, level = "⚠ 拿掉實作後無法收集（多半是新模組），請人工看斷言", MANUAL
            else:
                verdict, level = f"⚠ 拿掉實作後是 {r}，不是斷言失敗，請人工看", MANUAL
            rows.append((path, name, r, h, verdict))
            levels.add(level)
    return rows, FAIL if FAIL in levels else max(levels)


def copy_untracked(repo, wt, extra):
    defaults = [p.name for p in Path(repo).glob(".env*") if p.is_file()]
    tracked = set(git(repo, "ls-files").split())
    for rel in [d for d in defaults if d not in tracked] + list(extra):
        src = Path(repo) / rel
        if src.exists():
            dst = Path(wt) / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            (shutil.copytree if src.is_dir() else shutil.copy2)(src, dst)


def verify(args, repo, workdir):
    head_sha = git(repo, "rev-parse", args.head).strip()
    if args.base and (warning := stale_base(repo, args.base, head_sha)):
        print(warning)
        return UNVERIFIABLE
    base, touched = resolve_base(repo, args.id, args.base, head_sha)
    changes = changed_files(repo, base, head_sha, touched)
    tests = [p for s, p in changes if s != "D" and TEST_FILE.search(p)]
    impl = [(s, p) for s, p in changes if not TEST_SIDE.search(p)]
    new_tests = {p: n for p in tests if (n := new_test_names(repo, base, head_sha, p))}
    moved = carried_over(repo, base, head_sha, changes, new_tests)
    new_tests = {p: kept for p, names in new_tests.items() if (kept := [n for n in names if (p, n) not in moved])}
    print(f"基底 {base[:8]}　驗收版本 {head_sha[:8]}　實作檔 {len(impl)} 個　測試檔 {len(tests)} 個　新增測試 {sum(map(len, new_tests.values()))} 個")
    if moved:
        print("不列入（本體與基底的既有測試相同，是改名或搬移）：" + "、".join(f"`{p}::{n}`" for p, n in moved))
    for name in sorted(set(args.pins) - {n for names in new_tests.values() for n in names}):
        print(f"⚠ --pins 的 `{name}` 不是這張單新增的測試，忽略")
    if not new_tests:
        print("⚠ 這張單沒有新增 `def test_*`（可能只改了既有測試），請人工看")
        return MANUAL
    if not impl:
        print("⚠ 沒有實作檔可拿掉，無法反向驗證")
        return MANUAL

    wt = workdir / "wt"
    git(repo, "worktree", "add", "--detach", str(wt), head_sha)
    try:
        copy_untracked(repo, wt, args.copy)
        rc, log = run_pytest(args.runner, wt, tests, workdir / "head.xml")
        head = parse_junit(workdir / "head.xml")
        if not any(o == "passed" for o in head[0].values()):
            print(f"✗ HEAD 上沒有任何測試通過（exit {rc}），判為環境起不來：\n{log}")
            return UNVERIFIABLE
        if leak := import_leak(args.runner, wt, repo):
            print(f"✗ import 來源不在 worktree：{leak}")
            return UNVERIFIABLE
        remove_implementation(wt, base, impl)
        run_pytest(args.runner, wt, tests, workdir / "reverted.xml")
        rows, code = judge(new_tests, head, parse_junit(workdir / "reverted.xml"), args.pins)
        wants_stub = any(v.startswith("⚠") and not v.startswith(NO_STUB) for *_, v in rows)
        if wants_stub and stub_implementation(wt, base, head_sha, impl):
            run_pytest(args.runner, wt, tests, workdir / "stub.xml")
            rows, code = judge_stubbed(rows, parse_junit(workdir / "stub.xml"))
    finally:
        git(repo, "worktree", "remove", "--force", str(wt), check=False)

    print("\n| 測試 | 拿掉實作 | 有實作 | 判定 |\n|---|---|---|---|")
    for path, name, r, h, verdict in rows:
        print(f"| `{path}::{name}` | {r} | {h} | {verdict} |")
    stub = f"、{workdir}/stub.xml" if (workdir / "stub.xml").exists() else ""
    print(f"\njunit 證據：{workdir}/head.xml、{workdir}/reverted.xml{stub}")
    return code


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("--id")
    which.add_argument("--base")
    ap.add_argument("--head", default="HEAD", help="驗收的版本，預設 HEAD")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--workdir")
    ap.add_argument("--copy", action="append", default=[])
    ap.add_argument("--runner", default="uv run pytest")
    ap.add_argument("--pins", action="append", default=[], metavar="NAME")
    args = ap.parse_args()
    repo = Path(git(args.repo, "rev-parse", "--show-toplevel").strip())
    workdir = Path(args.workdir or tempfile.mkdtemp(prefix="verify-tdd-")).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    code = verify(args, repo, workdir)
    print(["結果：通過", "結果：未過", "結果：通過，但有項目需人工看", "結果：無法驗證"][code])
    sys.exit(code)


if __name__ == "__main__":
    main()
