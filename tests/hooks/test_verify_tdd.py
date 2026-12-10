"""scripts/verify-tdd.py 的回歸案例：參數化測試的判定，以及 `--base` 給了落後的本機分支時要停下。"""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts/verify-tdd.py"
spec = importlib.util.spec_from_file_location("verify_tdd", SCRIPT)
vt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vt)

MOD = "tests.test_calc"
PATH = "tests/test_calc.py"


def junit(tmp_path, name, cases):
    body = "".join(
        f'<testcase classname="{MOD}" name="{n}">{"<failure/>" if o == "failure" else ""}</testcase>' for n, o in cases
    )
    file = tmp_path / name
    file.write_text(f"<testsuites><testsuite>{body}</testsuite></testsuites>")
    return vt.parse_junit(file)


def judge(tmp_path, head, reverted):
    return vt.judge({PATH: ["test_status"]}, junit(tmp_path, "head.xml", head), junit(tmp_path, "reverted.xml", reverted))


def test_parse_junit_keeps_every_parameter(tmp_path):
    results, _ = junit(tmp_path, "a.xml", [("test_status[200]", "passed"), ("test_status[400]", "failure")])
    assert results == {(MOD, "test_status[200]"): "passed", (MOD, "test_status[400]"): "failure"}


@pytest.mark.parametrize("order", [("test_status[200]", "test_status[400]"), ("test_status[400]", "test_status[200]")])
def test_some_parameters_surviving_the_revert_need_a_human(tmp_path, order):
    outcome = {"test_status[200]": "passed", "test_status[400]": "failure"}
    rows, code = judge(tmp_path, [(n, "passed") for n in order], [(n, outcome[n]) for n in order])
    assert code == vt.MANUAL
    assert rows[0][4].startswith("⚠ 參數 test_status[200] 拿掉實作照樣過")


def test_all_parameters_failing_after_the_revert_pass(tmp_path):
    names = ["test_status[200]", "test_status[400]"]
    _, code = judge(tmp_path, [(n, "passed") for n in names], [(n, "failure") for n in names])
    assert code == vt.PASS


def test_one_parameter_red_with_the_implementation_fails(tmp_path):
    head = [("test_status[200]", "passed"), ("test_status[400]", "failure")]
    rows, code = judge(tmp_path, head, [(n, "failure") for n, _ in head])
    assert code == vt.FAIL
    assert rows[0][4].startswith("✗ 有實作卻沒綠")


def test_a_skipped_parameter_with_the_implementation_is_not_red(tmp_path):
    head = [("test_status[200]", "skipped"), ("test_status[400]", "passed")]
    _, code = judge(tmp_path, head, [("test_status[400]", "failure")])
    assert code == vt.PASS


def test_plain_test_surviving_the_revert_still_fails(tmp_path):
    rows, code = judge(tmp_path, [("test_status", "passed")], [("test_status", "passed")])
    assert code == vt.FAIL
    assert rows[0][4].startswith("✗ 拿掉實作照樣過")


def test_stub_round_leaves_surviving_parameters_for_a_human(tmp_path):
    names = ["test_status[200]", "test_status[400]"]
    rows, _ = judge(tmp_path, [(n, "passed") for n in names], [(names[0], "passed"), (names[1], "failure")])
    stubbed = junit(tmp_path, "stub.xml", [(n, "failure") for n in names])
    out, code = vt.judge_stubbed(rows, stubbed)
    assert code == vt.MANUAL
    assert out[0][4] == rows[0][4]


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(repo, name, text, message):
    file = repo / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null", "commit", "-qm", message)


@pytest.fixture
def stale_clone(tmp_path):
    """本機 main 停在第一個 commit，origin/main 多一個別張單的 commit，feat 從 origin/main 切出。"""
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    git(upstream, "init", "-q", "-b", "main")
    commit(upstream, "a.txt", "a", "first")
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(upstream), str(clone))
    commit(upstream, "other.txt", "other ticket", "second")
    git(clone, "fetch", "-q", "origin")
    git(clone, "switch", "-q", "-c", "feat", "origin/main")
    commit(clone, "b.txt", "b", "third")
    return clone


def test_local_base_behind_its_remote_is_reported(stale_clone):
    head = git(stale_clone, "rev-parse", "HEAD")
    message = vt.stale_base(stale_clone, "main", head)
    assert "origin/main" in message


def test_remote_base_and_up_to_date_local_base_are_accepted(stale_clone):
    head = git(stale_clone, "rev-parse", "HEAD")
    assert vt.stale_base(stale_clone, "origin/main", head) is None
    git(stale_clone, "branch", "-f", "main", "origin/main")
    assert vt.stale_base(stale_clone, "main", head) is None


def test_script_stops_on_a_stale_local_base(stale_clone, tmp_path):
    run = subprocess.run(
        [sys.executable, str(SCRIPT), "--base", "main", "--repo", str(stale_clone), "--workdir", str(tmp_path / "w")],
        capture_output=True, text=True,
    )
    assert run.returncode == vt.UNVERIFIABLE
    assert "--base origin/main" in run.stdout


HEADER = "import pytest\nfrom calc import status\n\n\n"
NEW_TEST = 'def test_bad():\n    assert status(400) == "bad"\n'
OLD_TEST = 'def test_ok():\n    assert status(200) == "ok"\n'


def run_on_ticket(tmp_path, test_source, *extra, base_tests=None, keep_base_tests=False):
    """基底有 status()（base_tests 給了就連同那份測試），這張單加上 400 的分支與 test_source 這份測試；回傳腳本的執行結果。"""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    if base_tests:
        (repo / "test_old.py").write_text(HEADER + base_tests)
    commit(repo, "calc.py", 'def status(code):\n    return "ok" if code == 200 else "other"\n', "base")
    git(repo, "switch", "-q", "-c", "feat")
    if base_tests and keep_base_tests:
        (repo / "test_old.py").write_text(HEADER + base_tests + "\n\ndef test_other():\n    assert status(1) == \"other\"\n")
    elif base_tests:
        (repo / "test_old.py").unlink()
    (repo / "calc.py").write_text(
        'def status(code):\n    if code == 400:\n        return "bad"\n    return "ok" if code == 200 else "other"\n'
    )
    commit(repo, "test_calc.py", "import pytest\nfrom calc import status\n\n\n" + test_source, "feat")
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--base", "main", "--repo", str(repo), "--workdir", str(tmp_path / "w"),
         "--runner", f"{sys.executable} -m pytest", *extra],
        capture_output=True, text=True,
    )


def test_script_fails_a_test_that_does_not_need_the_implementation(tmp_path):
    run = run_on_ticket(tmp_path, 'def test_ok():\n    assert status(200) == "ok"\n')
    assert run.returncode == vt.FAIL, run.stdout + run.stderr
    assert "拿掉實作照樣過" in run.stdout


def test_script_flags_a_partly_surviving_parametrized_test(tmp_path):
    run = run_on_ticket(
        tmp_path,
        '@pytest.mark.parametrize(("code", "want"), [(400, "bad"), (200, "ok")])\n'
        "def test_status(code, want):\n    assert status(code) == want\n",
    )
    assert run.returncode == vt.MANUAL, run.stdout + run.stderr
    assert "⚠ 參數 test_status[200-ok] 拿掉實作照樣過" in run.stdout


def test_results_are_found_when_pytest_runs_from_a_subdirectory(tmp_path):
    """pytest 設定檔在 backend/ 時，junit 的 classname 是 tests.test_calc，不帶 backend。"""
    head = junit(tmp_path, "head.xml", [("test_status", "passed")])
    reverted = junit(tmp_path, "reverted.xml", [("test_status", "failure")])
    rows, code = vt.judge({"backend/" + PATH: ["test_status"]}, head, reverted)
    assert code == vt.PASS, rows


def test_script_leaves_out_an_existing_test_that_was_renamed_and_moved(tmp_path):
    renamed = OLD_TEST.replace("test_ok", "test_ok_status")
    run = run_on_ticket(tmp_path, NEW_TEST + "\n\n" + renamed, base_tests=OLD_TEST)
    assert run.returncode == vt.PASS, run.stdout + run.stderr
    assert "不列入" in run.stdout and "test_ok_status" in run.stdout


def test_script_sends_a_pinned_guard_test_to_a_human(tmp_path):
    run = run_on_ticket(tmp_path, NEW_TEST + "\n\n" + OLD_TEST, "--pins", "test_ok")
    assert run.returncode == vt.MANUAL, run.stdout + run.stderr
    assert "守門" in run.stdout and "stub" not in run.stdout


def test_script_passes_a_pinned_test_that_fails_without_the_implementation(tmp_path):
    run = run_on_ticket(tmp_path, NEW_TEST, "--pins", "test_bad")
    assert run.returncode == vt.PASS, run.stdout + run.stderr


def test_script_sends_a_test_skipped_at_head_to_a_human(tmp_path):
    skipped = '@pytest.mark.skipif(True, reason="needs a service")\ndef test_remote():\n    assert status(400) == "bad"\n'
    run = run_on_ticket(tmp_path, NEW_TEST + "\n\n" + skipped)
    assert run.returncode == vt.MANUAL, run.stdout + run.stderr
    assert "被 skip" in run.stdout and "有實作卻沒綠" not in run.stdout


def test_script_still_fails_a_copy_of_a_test_that_stays_where_it_was(tmp_path):
    copied = OLD_TEST.replace("test_ok", "test_ok_again")
    run = run_on_ticket(tmp_path, NEW_TEST + "\n\n" + copied, base_tests=OLD_TEST, keep_base_tests=True)
    assert run.returncode == vt.FAIL, run.stdout + run.stderr
    assert "不列入" not in run.stdout
