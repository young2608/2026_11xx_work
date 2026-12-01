# -*- coding: utf-8 -*-
"""vr0.1.0.065 (f90) Android 화면 번인 방지 — 소스 정적 검사 (Gradle 단위 테스트 BurnInTest 는 Android 빌드에서)
  - 화면 꺼짐 방지는 KeepScreenOn() 한 곳에서만 (켜 둔 동안 BurnInGuard 가 화면 움직임 / 깜빡임)
  - MainScreen 전체를 BurnInGuard 가 감쌈 · 설정 카드 · config.txt 키 · 단위 테스트 있음"""
import re
from pathlib import Path

AND = Path(__file__).resolve().parents[2] / "android" / "app" / "src"
KT = AND / "main" / "java" / "com" / "ascen" / "yamp"


def _read(p):
    return p.read_text(encoding="utf-8")


def test_keep_screen_on_only_via_helper():
    raw = [p.relative_to(KT).as_posix() for p in KT.rglob("*.kt") if re.search(r"keepScreenOn\s*=\s*true", _read(p))]
    assert raw == ["ui/BurnInGuard.kt"], raw                             # 다른 곳에서 직접 켜면 번인 방지가 모름
    uses = {p.name for p in KT.rglob("*.kt") if "KeepScreenOn()" in _read(p) and p.name != "BurnInGuard.kt"}
    assert {"LyricsTab.kt", "LyricsFull.kt"} <= uses


def test_main_screen_wrapped_and_settings():
    ms = _read(KT / "ui" / "MainScreen.kt")
    assert "BurnInGuard(Modifier.fillMaxSize().background(s.bg))" in ms and "ScreenGuard.load(vm.store)" in ms
    assert ms.count("{") == ms.count("}")                                 # 감싼 괄호 짝
    sc = _read(KT / "ui" / "SettingsCards.kt")
    assert "BurnInSettings(vm, bump)" in sc and "ScreenGuard.setMode" in sc and "ScreenGuard.setInterval" in sc
    st = _read(KT / "data" / "Store.kt")
    assert '"burnin_mode"' in st and '"burnin_interval_min"' in st


def test_config_and_domain_match():
    cfg = _read(KT / "core" / "ConfigTxt.kt")
    assert '"burnin_mode" to "shift"' in cfg and '"burnin_interval_min" to "3"' in cfg
    assert '"burnin_interval_min" to (1 to 60)' in cfg and '"burnin_mode" to setOf("off", "shift", "blink", "both")' in cfg
    assert "|burnin_mode      = shift" in cfg and "|burnin_interval_min = 3" in cfg   # 기본 config.txt 글에도 (CoreTest: 키 같음)
    dom = _read(KT / "domain" / "BurnIn.kt")
    assert 'val MODES = listOf("off", "shift", "blink", "both")' in dom
    assert 'DEFAULT_MODE = "shift"' in dom and "DEFAULT_INTERVAL_MIN = 3" in dom
    test = AND / "test" / "java" / "com" / "ascen" / "yamp" / "domain" / "BurnInTest.kt"
    assert test.is_file() and _read(test).count("@Test") >= 5


def test_android_files_under_line_limit():
    for p in (KT / "ui" / "BurnInGuard.kt", KT / "domain" / "BurnIn.kt", KT / "ui" / "SettingsCards.kt",
              KT / "ui" / "MainScreen.kt", KT / "core" / "ConfigTxt.kt", KT / "data" / "Store.kt"):
        assert len(_read(p).splitlines()) < 450, p.name


def test_overlay_color_from_theme():
    # ThemeTableTest.noHardcodedColorsInUi: ui/*.kt 에 Color.Black 등 직접 색 금지 → Theme.kt 상수 사용
    g = _read(KT / "ui" / "BurnInGuard.kt")
    assert "Color.Black" not in g and "BURNIN_OVERLAY" in g
    assert "val BURNIN_OVERLAY: Color = Color.Black" in _read(KT / "ui" / "Theme.kt")
