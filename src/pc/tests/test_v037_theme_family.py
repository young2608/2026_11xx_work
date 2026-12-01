# -*- coding: utf-8 -*-
"""vr0.1.0.037 (f65) 테마 가족: 기본(써니) + 라이트 주황 · 파랑 · 초록 / 다크 검정 · 회색 · 남색 × 5단계"""
import re
import subprocess
import sys
from pathlib import Path

import pytest

PC = Path(__file__).resolve().parents[1]
SRC = PC.parent
FAM = {"light_orange": ("라이트 주황", False), "light_blue": ("라이트 파랑", False), "light_green": ("라이트 초록", False),
       "dark_black": ("다크 검정", True), "dark_gray": ("다크 회색", True), "dark_navy": ("다크 남색", True)}


def _lum(h):
    def ch(v):
        c = v / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def _hue(h):
    import colorsys
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hsv(r, g, b)


@pytest.fixture(scope="module")
def app():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_thirty_family_themes_names_labels():
    from yamp.ui import skin
    assert skin.DEFAULT == "sunny" and "sunny" in skin.SKINS                  # 기본 = 써니 그대로
    assert len(skin.SKINS) == 48 and list(skin.SKINS)[18:] == [f"{k}{i}" for k in FAM for i in range(1, 6)]
    for k, (lab, dark) in FAM.items():
        assert [skin.SKINS[f"{k}{i}"].label for i in range(1, 6)] == [lab + "+" * n for n in range(5)]
        assert all(skin.SKINS[f"{k}{i}"].dark is dark for i in range(1, 6))


def test_each_step_further():
    """라이트: + 마다 배경 덜 밝게 · 다크: + 마다 더 어둡게 (5단계 = 가장 어두움)"""
    from yamp.ui import skin
    for k in FAM:
        lums = [_lum(skin.SKINS[f"{k}{i}"].bg) for i in range(1, 6)]
        assert all(a > b for a, b in zip(lums, lums[1:])), k


def test_family_colors_look_like_their_name():
    from yamp.ui import skin
    h = {k: _hue(skin.SKINS[f"{k}3"].fill1) for k in FAM}
    assert 0.02 < h["light_orange"][0] < 0.15                                 # 주황 ~ 노랑 (써니 강조)
    assert 0.55 < h["light_blue"][0] < 0.70                                   # 파랑
    assert 0.35 < h["light_green"][0] < 0.48                                  # 초록
    navy = _hue(skin.SKINS["dark_navy3"].bg)
    gray = _hue(skin.SKINS["dark_gray3"].bg)
    assert 0.55 < navy[0] < 0.72 and navy[1] > 0.25                           # 남색 = 파란 쪽 · 채도 있음
    assert gray[1] < 0.15                                                      # 회색 = 거의 무채색
    assert _lum(skin.SKINS["dark_black1"].bg) < _lum(skin.SKINS["dark1"].bg)   # 검정 = 기본 다크보다 어둡게
    assert skin.SKINS["dark_black5"].bg == "#000000"                           # OLED 검정


def test_contrast_rules_hold_for_every_family_theme():
    from yamp.ui import skin
    rules = [ln.split("|") for ln in (SRC / "testdata/theme_contrast.txt").read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.startswith("#")]

    def cr(a, b):
        x, y = _lum(a), _lum(b)
        return (max(x, y) + 0.05) / (min(x, y) + 0.05)
    bad = [(n, a, b) for n in skin.SKINS for a, b, m in rules
           if cr(getattr(skin.SKINS[n], a), getattr(skin.SKINS[n], b)) < float(m)]
    assert not bad, bad


def test_night_pairs_and_step_ladder():
    from yamp.ui.skin import follow_dark, step_theme
    assert follow_dark("light_orange2", True, False) == "dark_black2"
    assert follow_dark("light_blue4", True, False) == "dark_navy4"
    assert follow_dark("light_green5", True, False) == "dark_gray5"
    assert follow_dark("dark_navy3", True, False) == "dark_navy3"             # 이미 어두우면 그대로
    assert step_theme("light_orange1", 1) == "light_orange2" and step_theme("light_orange5", 1) == "dark_black1"
    assert step_theme("dark_black1", -1) == "light_orange5" and step_theme("dark_navy5", 1) == "dark_navy5"
    assert step_theme("light_green1", -1) == "light_green1" and step_theme("dark_gray2", -1) == "dark_gray1"
    assert step_theme("light1", 1) == "light2" and step_theme("sunny", 1) == "light1"   # 예전 사다리 그대로


def test_config_choices_include_families(tmp_path):
    from yamp.core.config import Config
    from yamp.core.config_schema import CHOICES, DEFAULT_CONFIG_TEXT
    from yamp.ui import skin
    assert set(CHOICES["theme"]) == set(skin.SKINS) | {"light"}
    (tmp_path / "config.txt").write_text(DEFAULT_CONFIG_TEXT.replace("theme            = sunny", "theme            = dark_navy2"),
                                         encoding="utf-8")
    assert Config(tmp_path)["theme"] == "dark_navy2"


def test_generated_files_up_to_date():
    r = subprocess.run([sys.executable, str(PC / "tools/gen_themes.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_android_family_table_matches_pc():
    from yamp.ui import skin
    kt = (SRC / "android/app/src/main/java/com/ascen/yamp/ui/ThemeFamilies.kt").read_text(encoding="utf-8")
    names = re.findall(r'ThemeDef\("(\w+)"', kt)
    assert names == list(skin.SKINS)[18:]
    tt = (SRC / "android/app/src/main/java/com/ascen/yamp/ui/ThemeTable.kt").read_text(encoding="utf-8")
    assert "ThemeFamilies.LIST" in tt and "ThemeFamilies.NIGHT_PAIRS" in tt


def test_menu_has_family_submenus(app, tmp_path):
    import os
    os.environ["YAMP_HOME"] = str(tmp_path)
    from yamp.core.config import Config
    from yamp.app.mainwindow import MainWindow
    from yamp.ui import skin
    cfg = Config(tmp_path)
    cfg["topbar_ticker"] = False
    w = MainWindow(cfg)
    try:
        tm = w.menu_view.actions()[0].menu()
        subs = [a.menu() for a in tm.actions() if a.menu()]
        assert [m.title() for m in subs] == [lab + " 5단계" for lab, _d in FAM.values()]
        assert all(len(m.actions()) == 5 for m in subs)
        w.theme_actions["dark_gray3"].trigger()
        assert cfg["theme"] == "dark_gray3" and skin.current().name == "dark_gray3"
        assert w.theme_actions["dark_gray3"].isChecked() and not w.theme_actions["sunny"].isChecked()
        # v038 (f66 재검): 지금 가족 하위 메뉴만 ● 표시 · 견본 다시 칠함
        marked = [m.title() for m in subs if m.title().endswith("●")]
        assert marked == ["다크 회색 5단계  ●"], marked
        w.apply_skin("light_blue1")
        assert [m.title() for m in subs if m.title().endswith("●")] == ["라이트 파랑 5단계  ●"]
        assert all(not m.icon().isNull() for m in subs)
    finally:
        w.apply_skin("sunny")
        w.ctrl.shutdown()
        w.close()
