# -*- coding: utf-8 -*-
"""PC 테스트 실행기 (vr0.1.0.044, f76 R3 · v047 f78 R7 느린 파일 5개) — build.sh pc_test 가 부름
  테스트 파일마다 따로 pytest 프로세스로 실행 → 합계.
  비정상 종료(Windows 'access violation' 0xC0000005 · 시그널)한 파일만 **한 번** 다시 돌림 — 보통 실패(assert)는 다시 돌리지 않음.
  (전: 한 프로세스에서 400개 → Windows · Py3.14 에서 앞 테스트들이 만들고 지운 창의 잔재로 GUI 테스트 하나가 가끔
   접근 위반 → pytest 전체가 죽고 exe 빌드 중단. 11-26 13:31 test_v035 · 16:21 test_v035 · 21:58 test_v025 — 매번 다른 테스트)
  사용: python tools/run_tests.py [tests 폴더]     반환: 0 = 실패 없음"""
import re
import subprocess
import sys
import time
from pathlib import Path

PC = Path(__file__).resolve().parents[1]
WIN_CRASH = {3221225477, -1073741819, 3221225501, 3221226505}     # 0xC0000005 접근 위반 · 0xC000001D · 0xC0000409


def is_crash(rc: int) -> bool:
    """pytest 가 정상 끝나면 0~5. 그 밖(음수 = 시그널, 128 이상 = 셸이 알린 시그널 · Windows 예외 코드)은 비정상 종료"""
    return rc < 0 or rc > 5 or rc in WIN_CRASH


_COUNT = re.compile(r"(\d+) (passed|failed|skipped|errors?|xfailed|xpassed|deselected)")


def counts(text: str) -> dict:
    """pytest 마지막 요약 줄 '== 12 passed, 1 skipped in 3.2s ==' → {'passed': 12, 'skipped': 1}"""
    out = {}
    for ln in reversed(text.splitlines()):
        if ln.startswith("=") and (" in " in ln) and _COUNT.search(ln):
            for n, k in _COUNT.findall(ln):
                out["errors" if k.startswith("error") else k] = int(n)
            break
    return out


def slowest(took: list, n: int = 5) -> list:
    """[(초, 파일)] → 오래 걸린 순 n개 (v047, f78 R7 — 파일마다 실행으로 늘어난 시간이 어디서 나는지 로그에서 바로 보기)"""
    return sorted(took, reverse=True)[:n]


def run_file(f: Path, cwd: Path):
    cmd = [sys.executable, "-m", "pytest", "-v", "-rs", "-p", "no:cacheprovider", "--durations=3", "-o", "faulthandler_timeout=120",
           "-o", "console_output_style=classic", str(f)]
    p = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace")
    buf = []
    for ln in p.stdout:
        print(ln, end="", flush=True)
        buf.append(ln)
    return p.wait(), "".join(buf)


def main(tests_dir=None) -> int:
    tdir = Path(tests_dir) if tests_dir else PC / "tests"
    files = sorted(tdir.glob("test_*.py"))
    tot = {"passed": 0, "skipped": 0, "failed": 0, "errors": 0}
    failed, retried, took = [], [], []
    t0 = time.time()
    for f in files:
        t1 = time.time()
        rc, text = run_file(f, tdir.parent)
        if is_crash(rc):
            print(f"!! {f.name}: 비정상 종료 (rc={rc}) — 이 파일만 한 번 다시", flush=True)
            retried.append(f.name)
            rc, text = run_file(f, tdir.parent)
        c = counts(text)
        for k in tot:
            tot[k] += c.get(k, 0)
        if rc not in (0, 5):                      # 5 = 테스트 없음
            failed.append(f"{f.name} (rc={rc})")
        took.append((time.time() - t1, f.name))
    sec = time.time() - t0
    print(f"======== PC 테스트 합계: {tot['passed']} passed, {tot['skipped']} skipped, {tot['failed']} failed, "
          f"{tot['errors']} errors in {sec:.0f}s — 파일 {len(files)}개 · 다시 돌린 파일 {len(retried)}개 {retried} ========")
    print("느린 파일 5개:", " · ".join(f"{n} {t:.0f}s" for t, n in slowest(took)))     # v047 (f78 R7)
    if failed:
        print("실패한 파일:", ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
