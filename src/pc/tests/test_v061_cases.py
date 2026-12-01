# -*- coding: utf-8 -*-
"""vr0.1.0.061 (f87 팀 수행 1회차 추천) — build.sh 문법 검사용 bash 고르기
  R1 2026-12-01 17:00 Windows 빌드: test_v044 · test_v051 의 subprocess.run(["bash", "-n", …]) 가 WSL bash
     (C:\\Windows\\System32\\bash.exe — CreateProcess 는 PATH 보다 System32 를 먼저 찾음) 로 실행 → rc=127 → exe 빌드 중단.
     → conftest.bash_exe(): Windows 는 python.exe 옆 MSYS2 usr/bin/bash.exe 전체 경로 · System32 는 쓰지 않음"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest  # noqa: E402


def test_bash_exe_windows_prefers_msys2(monkeypatch, tmp_path):
    root = tmp_path / "msys64"
    (root / "ucrt64" / "bin").mkdir(parents=True)
    (root / "usr" / "bin").mkdir(parents=True)
    py = root / "ucrt64" / "bin" / "python.exe"
    py.write_bytes(b"")
    bash = root / "usr" / "bin" / "bash.exe"
    bash.write_bytes(b"")
    wsl = tmp_path / "Windows" / "System32" / "bash.exe"
    wsl.parent.mkdir(parents=True)
    wsl.write_bytes(b"")
    monkeypatch.setattr(conftest.sys, "platform", "win32")
    monkeypatch.setattr(conftest.sys, "executable", str(py))
    monkeypatch.setattr(conftest.shutil, "which", lambda n: str(wsl))
    assert conftest.bash_exe() == str(bash)                               # python.exe 옆 MSYS2 bash
    bash.unlink()
    assert conftest.bash_exe() is None                                    # 남은 건 WSL(System32) 뿐 → 안 씀
    other = tmp_path / "git" / "bin" / "bash.exe"
    other.parent.mkdir(parents=True)
    other.write_bytes(b"")
    monkeypatch.setattr(conftest.shutil, "which", lambda n: str(other))
    assert conftest.bash_exe() == str(other)                              # PATH 의 다른 bash (System32 아님) = 사용


def test_bash_exe_non_windows_and_skip(monkeypatch):
    monkeypatch.setattr(conftest.sys, "platform", "linux")
    monkeypatch.setattr(conftest.shutil, "which", lambda n: "/usr/bin/bash" if n == "bash" else None)
    assert conftest.bash_exe() == "/usr/bin/bash"
    monkeypatch.setattr(conftest.shutil, "which", lambda n: None)
    with pytest.raises(pytest.skip.Exception):
        conftest.bash_syntax_ok("build.sh")                               # bash 없음 = 건너뜀 (실패 아님)


def test_build_sh_syntax_with_real_bash(tmp_path):
    root = Path(__file__).resolve().parents[3]
    assert conftest.bash_syntax_ok(root / "build.sh")
    bad = tmp_path / "bad.sh"
    bad.write_text("if then\n", encoding="utf-8")
    assert not conftest.bash_syntax_ok(bad)                               # 문법 오류는 실제로 잡힘


def test_ios_swift_theme_count_matches_table():
    """R2 (2026-12-01 1회차 iOS 빌드 실패): Swift 테스트가 테마 수 18 을 그대로 두어 v037(48 테마) 뒤 GitHub Actions
    `swift test` 실패 → macOS 없이도 여기서(Windows · VM) 숫자가 ThemeTable.swift · PC 테마 표와 같은지 확인"""
    import re
    from yamp.ui import skin
    ios = Path(__file__).resolve().parents[2] / "ios" / "YampCore"
    table = (ios / "Sources/YampCore/ThemeTable.swift").read_text(encoding="utf-8")
    test = (ios / "Tests/YampCoreTests/VisMathTests.swift").read_text(encoding="utf-8")
    n_table = len(re.findall(r'ThemeDef\(name: "', table))
    m = re.search(r"XCTAssertEqual\(ThemeTable\.all\.count, (\d+)\)", test)
    assert m and int(m.group(1)) == n_table == len(skin.SKINS)
    fill1 = re.search(r"rgb\(\"fill1\"\), 0x([0-9A-Fa-f]{6})\)", test).group(1)
    assert skin.get("sunny").fill1.lstrip("#").upper() == fill1.upper()      # 같은 테스트의 써니 강조색도 PC 표와 같음
