# -*- coding: utf-8 -*-
"""
yMp3Player 버전 (단일 소스 — PC / Android 공용)

형식 : v<type><major>.<minor>.<patch>.<build3><upgrade>
  예)  vt0.0.0.001     vr0.1.2.345+
  v       : version
  type    : r=release  d=debug  p=patch  t=test
  major   : 0
  minor   : 1
  patch   : 2
  build   : 345  (minor / bug patch update, 3자리)
  upgrade : ''  / '+'  / '++'   (업그레이드 표시 버젼)

CLI  (00__build/src/pc/yamp 에서, 또는 ./build.sh ver / bump)
  python version.py                  현재 버전            -> vr0.1.0.003
  python version.py --bump build     build +1   (major | minor | patch | build)
  python version.py --type r         type 변경  (r | d | p | t)
  python version.py --upgrade +      업그레이드 표시 ('none' | '+' | '++')
  python version.py --set vr0.1.2.345+
  python version.py --code           Android versionCode 정수
  python version.py --exe            exe/apk 기본 이름  -> yMp3Player_vr0.1.0.003

src/android/app/build.gradle.kts 가 아래 VER_* 6개 값을 정규식으로 읽음 (형식 유지).
"""
import os
import re
import sys

APP_NAME = "yMp3Player"

VER_TYPE = "r"
VER_MAJOR = 0
VER_MINOR = 1
VER_PATCH = 0
VER_BUILD = 64
VER_UPGRADE = ""

VER_TYPES = {"r": "release", "d": "debug", "p": "patch", "t": "test"}
_RE = re.compile(r"^v([rdpt])(\d+)\.(\d+)\.(\d+)\.(\d{1,3})(\+{0,2})$")


def make(t=None, ma=None, mi=None, pa=None, bu=None, up=None) -> str:
    t = VER_TYPE if t is None else t
    ma = VER_MAJOR if ma is None else ma
    mi = VER_MINOR if mi is None else mi
    pa = VER_PATCH if pa is None else pa
    bu = VER_BUILD if bu is None else bu
    up = VER_UPGRADE if up is None else up
    return f"v{t}{ma}.{mi}.{pa}.{bu:03d}{up}"


def parse(s: str):
    """'vr0.1.2.345+' -> ('r', 0, 1, 2, 345, '+')   형식 오류 시 ValueError"""
    m = _RE.match((s or "").strip())
    if not m:
        raise ValueError(f"bad version string: {s!r}")
    t, a, b, c, d, u = m.groups()
    return t, int(a), int(b), int(c), int(d), u


def code(ma=None, mi=None, pa=None, bu=None) -> int:
    """Android versionCode: major*10^7 + minor*10^5 + patch*10^3 + build"""
    ma = VER_MAJOR if ma is None else ma
    mi = VER_MINOR if mi is None else mi
    pa = VER_PATCH if pa is None else pa
    bu = VER_BUILD if bu is None else bu
    return ma * 10_000_000 + mi * 100_000 + pa * 1_000 + bu


VERSION = make()
VERSION_TYPE_NAME = VER_TYPES.get(VER_TYPE, "?")
VERSION_CODE = code()
EXE_BASENAME = f"{APP_NAME}_{VERSION}"


def build_time() -> str:
    """빌드 날짜·시간 'YYYY-MM-DD HH:MM' (build.sh 가 core/build_info.py 에 기록). 소스 실행 = 'dev'"""
    try:
        from .core import build_info
        return build_info.BUILD_TIME or "dev"
    except Exception:  # noqa  (python version.py 로 직접 실행할 때)
        return "dev"


def full() -> str:
    """화면 표시용 (규칙 9): vr0.1.0.003__2026-11-02 21:50"""
    return f"{VERSION}__{build_time()}"


def _rewrite(t, ma, mi, pa, bu, up) -> str:
    path = os.path.abspath(__file__)
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()
    rep = {"VER_TYPE": f'"{t}"', "VER_MAJOR": str(ma), "VER_MINOR": str(mi),
           "VER_PATCH": str(pa), "VER_BUILD": str(bu), "VER_UPGRADE": f'"{up}"'}
    for k, v in rep.items():
        src = re.sub(rf"^{k} = .*$", f"{k} = {v}", src, count=1, flags=re.M)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(src)
    return make(t, ma, mi, pa, bu, up)


def _bump(kind: str, ma: int, mi: int, pa: int, bu: int):
    """--bump major | minor | patch | build(빈 값) → (ma, mi, pa, bu) · 모르는 값 = None (build 999 → patch+1, build 001)"""
    if kind == "major":
        return ma + 1, 0, 0, 1
    if kind == "minor":
        return ma, mi + 1, 0, 1
    if kind == "patch":
        return ma, mi, pa + 1, 1
    if kind in ("build", ""):
        return (ma, mi, pa + 1, 1) if bu + 1 > 999 else (ma, mi, pa, bu + 1)
    return None


def _option(a: str, v: str, cur: tuple):
    """옵션 하나 → ("set", 새 값 6개) · ("err", 안내) · ("out", 출력하고 끝)"""
    t, ma, mi, pa, bu, up = cur
    if a == "--bump":
        n = _bump(v, ma, mi, pa, bu)
        return ("set", (t, *n, up)) if n else ("err", "bump: major | minor | patch | build")
    if a == "--type":
        return ("set", (v, ma, mi, pa, bu, up)) if v in VER_TYPES else ("err", "type: r | d | p | t")
    if a == "--upgrade":
        v = "" if v in ("none", "-", "0") else v
        return ("set", (t, ma, mi, pa, bu, v)) if v in ("", "+", "++") else ("err", "upgrade: none | + | ++")
    if a == "--set":
        try:
            return "set", tuple(parse(v))
        except ValueError as e:
            return "err", str(e)
    if a == "--code":
        return "out", str(VERSION_CODE)
    if a == "--exe":
        return "out", EXE_BASENAME
    return "help", __doc__


def _cli(argv) -> int:
    """v058 (f85 R1): 57줄 → 옵션 하나씩 (_option) · 올리기 규칙 (_bump) — 출력 · 종료 코드 같음"""
    cur = (VER_TYPE, VER_MAJOR, VER_MINOR, VER_PATCH, VER_BUILD, VER_UPGRADE)
    if not argv:
        print(VERSION)
        return 0
    changed = False
    for i in range(0, len(argv), 2):
        kind, val = _option(argv[i], argv[i + 1] if i + 1 < len(argv) else "", cur)
        if kind == "set":
            cur, changed = val, True
        elif kind == "out":
            print(val)
            return 0
        else:
            print(val, file=sys.stderr if kind == "err" else sys.stdout)
            return 2
    print(_rewrite(*cur) if changed else VERSION)
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
