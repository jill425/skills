"""變體複本與 claude 指令：跟 tests/e2e/run.sh 實際執行的指令比對，不另抄一份常數。"""
import json
import os
import subprocess
import sys
from pathlib import Path

import ablate

REPO = Path(__file__).resolve().parents[2]
FORBIDDEN = ("拿掉", "比較", "ablation")

# 假的 claude：把收到的 argv、環境變數與 stdin 是不是 /dev/null 寫進 $FAKE_OUT。
FAKE = f"""#!{sys.executable}
import json, os, stat, sys
st, null = os.fstat(0), os.stat("/dev/null")
devnull = stat.S_ISCHR(st.st_mode) and st.st_rdev == null.st_rdev
with open(os.environ["FAKE_OUT"], "w") as f:
    json.dump({{"argv": sys.argv[1:], "env": dict(os.environ), "stdin_devnull": devnull}}, f)
"""


def make_copy(tmp_path, variant):
    dest = tmp_path / "copy"
    ablate.make_copy(REPO, "HEAD", variant, dest)
    return dest


def changed(dest):
    out = subprocess.run(["git", "-C", dest, "diff", "--name-only", "HEAD"], capture_output=True, text=True, check=True)
    return out.stdout.split()


def test_no_principles_changes_only_principles_with_neutral_text(tmp_path):
    dest = make_copy(tmp_path, "no-principles")
    try:
        assert changed(dest) == ["contract/principles.md"]
        text = (dest / "contract/principles.md").read_text()
        assert "（無）" in text.splitlines()[0]
        assert not [w for w in FORBIDDEN if w in text.lower()]
    finally:
        ablate.remove_copy(REPO, dest)
    assert not dest.exists()


def test_baseline_changes_nothing(tmp_path):
    dest = make_copy(tmp_path, "baseline")
    try:
        assert changed(dest) == []
    finally:
        ablate.remove_copy(REPO, dest)


def fake_env(tmp_path, out):
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    (bindir / "claude").write_text(FAKE)
    (bindir / "claude").chmod(0o755)
    return {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "FAKE_OUT": str(out)}


def added_env(seen, base):
    shell_vars = {"PWD", "OLDPWD", "SHLVL", "_", "FAKE_OUT", "PATH"}
    return {k: v for k, v in seen.items() if base.get(k) != v and k not in shell_vars}


def test_default_command_matches_run_sh_except_output_stdin_and_plugin(tmp_path, monkeypatch):
    site = tmp_path / "site"
    site.mkdir()
    env = fake_env(tmp_path, tmp_path / "run_sh.json")
    subprocess.run([REPO / "tests/e2e/run.sh", site], env=env, stdin=subprocess.PIPE, check=True, capture_output=True)
    want = json.loads((tmp_path / "run_sh.json").read_text())

    for k, v in fake_env(tmp_path, tmp_path / "tool.json").items():
        monkeypatch.setenv(k, v)
    ablate.launch(site, Path("/elsewhere/copy"), ablate.DEFAULT_BUDGET, ablate.DEFAULT_MODEL, tmp_path / "out.jsonl", tmp_path / "err.txt")
    got = json.loads((tmp_path / "tool.json").read_text())

    extra = ["--output-format", "stream-json", "--verbose"]
    argv = got["argv"]
    i = argv.index(extra[0])
    assert argv[i:i + 3] == extra
    argv = argv[:i] + argv[i + 3:]
    plugin_at = want["argv"].index("--plugin-dir") + 1
    assert argv[plugin_at] == "/elsewhere/copy"
    argv[plugin_at] = want["argv"][plugin_at]
    assert argv == want["argv"]
    got_env = added_env(got["env"], os.environ)
    assert got_env.pop("JILL425_STOP_CHECK") == "off"
    assert got_env.pop("JILL425_STAGE_CHECK") == "off"
    assert got_env == added_env(want["env"], os.environ)
    assert got_env == {"CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": "0", "JILL425_GUARD": "deny"}
    assert got["stdin_devnull"] and not want["stdin_devnull"]
