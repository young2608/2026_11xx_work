# -*- coding: utf-8 -*-
"""vr0.1.0.057 (f84 팀 수행 1회차 추천)
  R1 iOS 설정 검사가 Windows(MSYS2, python-yaml 없음)에서 건너뛰어지던 2개 → yaml 없이 글자로 핵심 값 확인 (항상 실행)
  R2 SMTC 실제 로더로 만들고 · 쓰고 · 닫기 — 어느 PC 에서도 예외 없음 (winrt 없으면 꺼진 채로)"""
import os
import re
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PC = Path(__file__).resolve().parents[1]
ROOT = PC.parents[1]
IOS = ROOT / "src" / "ios"
sys.path.insert(0, str(PC))


def _key(text, name):
    """'  name: value' 한 줄의 값 (따옴표 벗김) — 없으면 None"""
    m = re.search(rf"^\s*{re.escape(name)}:\s*(.+?)\s*(#.*)?$", text, re.M)
    return m.group(1).strip().strip('"') if m else None


def test_ios_project_settings_text():
    t = (IOS / "project.yml").read_text(encoding="utf-8")
    from yamp import version as V
    assert _key(t, "iOS") == "16.0" and _key(t, "platform") == "iOS"
    assert _key(t, "PRODUCT_BUNDLE_IDENTIFIER") == "com.ascen.yamp"
    assert _key(t, "UIBackgroundModes") == "[audio]"
    assert _key(t, "UIFileSharingEnabled") == "true" and _key(t, "LSSupportsOpeningDocumentsInPlace") == "true"
    assert _key(t, "UILaunchScreen") == "{}"
    assert _key(t, "MARKETING_VERSION") == f"{V.VER_MAJOR}.{V.VER_MINOR}.{V.VER_PATCH}"
    assert _key(t, "CURRENT_PROJECT_VERSION") == str(V.VERSION_CODE)             # gen_ios.py 가 version.py 로 채움


def test_ios_workflow_text():
    w = (ROOT / ".github/workflows/ios.yml").read_text(encoding="utf-8")
    assert re.search(r"^on:\s*$", w, re.M) and re.search(r"^\s*push:", w, re.M)
    assert _key(w, "branches") == "[ymp3player]"                                  # 이 브랜치에 올리면 자동 빌드
    assert (_key(w, "runs-on") or "").startswith("macos")
    for s in ("gen_ios.py", "swift test", "xcodegen generate", "CODE_SIGNING_ALLOWED=NO", "_ios_unsigned.ipa", "--keep-build-time"):
        assert s in w, s
    assert re.search(r"^\s*name:\s*ipa\s*$", w, re.M)                             # 아티팩트 이름


def test_ios_text_check_matches_yaml_when_available():
    yaml = pytest.importorskip("yaml")                                            # 있으면 글자 검사와 yaml 결과가 같은지
    p = yaml.safe_load((IOS / "project.yml").read_text(encoding="utf-8"))
    t = (IOS / "project.yml").read_text(encoding="utf-8")
    base = p["targets"]["yMp3Player"]["settings"]["base"]
    for k in ("PRODUCT_BUNDLE_IDENTIFIER", "MARKETING_VERSION", "CURRENT_PROJECT_VERSION"):
        assert _key(t, k) == str(base[k]), k


def test_smtc_real_loader_never_raises(caplog):
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from yamp.winplat import win_smtc as W
    caplog.set_level("INFO", logger="yamp.win")
    s = W.Smtc()
    if sys.platform != "win32":
        assert not s.available
    s.set_metadata("제목", "가수", "앨범", b"\x89PNG")
    s.set_state("playing")
    s.set_timeline(1000, 2000)
    s.close()
    assert not s.available and s._cover_path is None
