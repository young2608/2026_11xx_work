# -*- coding: utf-8 -*-
"""vr0.1.0.044 (f76 팀 수행) — 빌드 산출물 검사
  R1 exe 자체 검사: build.sh 가 PyInstaller 직후 `exe --selftest 결과.json` → 모든 모듈 import · 버전 · 빌드 시각
  R2 apk 검사: 압축 CRC · dex · versionName · 서명 블록"""
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

PC = Path(__file__).resolve().parents[1]
ROOT = PC.parents[1]
sys.path.insert(0, str(PC))


def _heredoc(fn: str) -> str:
    """build.sh 의 함수 fn 안 <<'PYEOF' … PYEOF 파이썬 코드"""
    sh = (ROOT / "build.sh").read_text(encoding="utf-8")
    body = sh[sh.index(fn + "() {"):]
    m = re.search(r"<<'PYEOF'[^\n]*\n(.*?)\nPYEOF\n", body, re.S)
    return m.group(1)


def test_selftest_collect_and_main(tmp_path):
    from yamp.app import selftest
    from yamp import version as V
    d = selftest.collect()
    assert d["ok"], d["failed"]
    assert d["version"] == V.VERSION and d["modules"] >= 100 and d["frozen"] is False
    out = tmp_path / "st.json"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", YAMP_SELFTEST_LIB_N="1000")   # v064 (f89 R1): 테스트는 1천 곡 (exe = 2만)
    r = subprocess.run([sys.executable, str(PC / "main.py"), "--selftest", str(out)], cwd=str(PC), env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    j = json.loads(out.read_text(encoding="utf-8"))
    assert j["ok"] and j["version"] == V.VERSION and j["build_time"] == "dev"
    assert set(j["vis_ms"]) == {"chart", "wave"} and "vis_error" not in j            # v064 (f89 R1): 참고 값도 실제 실행 길에서 확인
    assert j["lib_ms"]["tracks"] == 1000 and "lib_error" not in j
    assert {"stats_ms", "home_ms", "radio_ms", "tag_read_ms", "tag_cache_ms"} <= set(j["lib_ms"])


def test_selftest_reports_failure(tmp_path, monkeypatch):
    from yamp.app import selftest
    monkeypatch.setattr(selftest, "EXTRA", selftest.EXTRA + ("no_such_module_xyz",))
    out = tmp_path / "st.json"
    assert selftest.run(str(out)) == 1
    d = json.loads(out.read_text(encoding="utf-8"))
    assert not d["ok"] and "no_such_module_xyz" in d["failed"]


def _check_json(tmp_path, d, ver="vr0.1.0.044", bt="2026-11-26 22:00"):
    p = tmp_path / "s.json"
    p.write_text(json.dumps(d), encoding="utf-8")
    return subprocess.run([sys.executable, "-c", _heredoc("exe_selftest"), str(p), ver, bt], capture_output=True, text=True)


def test_build_sh_exe_selftest_judge(tmp_path):
    good = {"ok": True, "version": "vr0.1.0.044", "build_time": "2026-11-26 22:00", "modules": 130, "failed": {}, "python": "3.14", "frozen": True}
    r = _check_json(tmp_path, good)
    assert r.returncode == 0 and "OK" in r.stdout
    assert _check_json(tmp_path, dict(good, version="vr0.1.0.043")).returncode == 1
    assert _check_json(tmp_path, dict(good, build_time="dev")).returncode == 1
    r = _check_json(tmp_path, dict(good, ok=False, failed={"yamp.x": "ImportError"}))
    assert r.returncode == 1 and "yamp.x" in r.stdout


def _fake_apk(path, ver, sig=True, dex=True):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("AndroidManifest.xml", b"\x00\x01" + ver.encode("utf-16-le") + b"\x00")
        if dex:
            z.writestr("classes.dex", b"dex\n035")
    if sig:
        with open(path, "ab") as f:
            f.write(b"APK Sig Block 42")


def test_build_sh_apk_check(tmp_path):
    code = _heredoc("apk_check")
    a = tmp_path / "a.apk"
    _fake_apk(a, "vr0.1.0.044")
    r = subprocess.run([sys.executable, "-c", code, str(a), "vr0.1.0.044"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert subprocess.run([sys.executable, "-c", code, str(a), "vr0.1.0.043"], capture_output=True).returncode == 1
    b = tmp_path / "b.apk"
    _fake_apk(b, "vr0.1.0.044", sig=False)
    assert subprocess.run([sys.executable, "-c", code, str(b), "vr0.1.0.044"], capture_output=True).returncode == 1
    c = tmp_path / "c.apk"
    _fake_apk(c, "vr0.1.0.044", dex=False)
    assert subprocess.run([sys.executable, "-c", code, str(c), "vr0.1.0.044"], capture_output=True).returncode == 1


def test_build_sh_calls_checks():
    from conftest import bash_syntax_ok
    sh = (ROOT / "build.sh").read_text(encoding="utf-8")
    assert sh.count('exe_selftest "$DIST/$BASE') == 2                      # onedir · onefile 둘 다
    assert 'apk_check "$DIST/${BASE}${suffix}.apk" || return 1' in sh
    assert bash_syntax_ok(ROOT / "build.sh")                               # v061 (f87 R1): Windows = MSYS2 bash 전체 경로 (WSL bash 아님)


# ---------------------------------------------------------------- R3 테스트 실행기 (파일마다 · 비정상 종료만 한 번 다시)
def test_run_tests_counts_and_crash_rule():
    sys.path.insert(0, str(PC / "tools"))
    import run_tests as R
    assert R.counts("x\n===== 12 passed, 1 skipped in 3.20s =====\n") == {"passed": 12, "skipped": 1}
    assert R.counts("== 1 failed, 2 passed, 1 error in 1s ==") == {"failed": 1, "passed": 2, "errors": 1}
    assert R.counts("no summary") == {}
    assert R.slowest([(1.0, "a"), (9.0, "b"), (3.0, "c")], 2) == [(9.0, "b"), (3.0, "c")]      # v047 R7
    assert [R.is_crash(x) for x in (0, 1, 5, 139, -11, 3221225477)] == [False, False, False, True, True, True]


def _fake_tests(d: Path, body: str):
    t = d / "tests"
    t.mkdir()
    (t / "test_a.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    (t / "test_b.py").write_text(body, encoding="utf-8")
    return t


def _run(t: Path):
    r = subprocess.run([sys.executable, str(PC / "tools" / "run_tests.py"), str(t)], capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout


CRASH_ONCE = """import os, signal, sys
from pathlib import Path
M = Path(__file__).with_suffix('.mark')
def test_crash_once():
    if not M.exists():
        M.write_text('1')
        os.kill(os.getpid(), signal.SIGSEGV) if sys.platform != 'win32' else os._exit(-1073741819)
    assert True
"""


def test_run_tests_retries_crash_once(tmp_path):
    rc, out = _run(_fake_tests(tmp_path, CRASH_ONCE))
    assert rc == 0, out[-1500:]
    assert "비정상 종료" in out and "2 passed, 0 skipped, 0 failed" in out and "다시 돌린 파일 1개" in out
    assert "느린 파일 5개:" in out and "test_a.py" in out


def test_run_tests_real_failure_not_retried(tmp_path):
    rc, out = _run(_fake_tests(tmp_path, "def test_bad():\n    assert 1 == 2\n"))
    assert rc == 1 and "비정상 종료" not in out and "1 failed" in out and "test_b.py (rc=1)" in out


def test_run_tests_crash_twice_fails(tmp_path):
    body = "import os, signal\ndef test_c():\n    os.kill(os.getpid(), signal.SIGSEGV)\n"
    if sys.platform == "win32":
        body = "import os\ndef test_c():\n    os._exit(-1073741819)\n"
    rc, out = _run(_fake_tests(tmp_path, body))
    assert rc == 1 and out.count("비정상 종료") == 1 and "test_b.py" in out.split("실패한 파일:")[-1]
