# -*- coding: utf-8 -*-
"""vr0.1.0.046 (f78 R6) — state.json 의 타입이 틀린 값은 버리고 기본값
  전: state.json 을 손으로 고쳐 'lyrics_full_pt': "abc" 이면 가사 전체 화면(Ctrl+Alt+L)에서 int() 예외 → 동작 안 함
  후: 읽을 때 기본값과 같은 종류인지 확인 (숫자 기본값은 정수 · 실수 모두 허용, NaN · inf 는 버림)"""
import json
import os

import pytest

from conftest import settle_qt


def test_state_type_ok_rules():
    from yamp.core.config import state_type_ok as ok
    assert ok(5, 0) and ok(5.5, 0) and ok(1.0, 1.0) and ok(3, 1.0)
    assert not ok("5", 0) and not ok(True, 0) and not ok(float("nan"), 0) and not ok(float("inf"), 1.0) and not ok(None, 0)
    assert ok(False, False) and not ok(0, False) and not ok("1", False)
    assert ok("x", "") and not ok(3, "") and ok({}, {}) and not ok([], {}) and ok([1], []) and not ok("a", [])


def test_bad_state_values_fall_back_to_defaults(tmp_path):
    from yamp.core.config import Config
    from yamp.core.config_schema import STATE_DEFAULTS as S
    cfg = Config(tmp_path)
    good = {"volume": 42, "lyrics_full_pt": 22, "vis_mode": "bars", "folds": {"a": 1}, "speed": 1.25, "muted": True}
    bad = {"lyrics_full_pt": "abc", "volume": "loud", "folds": [1, 2], "speed": "fast", "muted": "yes",
           "grid_size": float("inf"), "block_max": 7, "now_split": "x"}
    cfg.state_path.write_text(json.dumps({**good, "unknown_key": 1}), encoding="utf-8")
    c1 = Config(tmp_path)
    assert all(c1[k] == v for k, v in good.items())                       # 맞는 값은 그대로
    cfg.state_path.write_text(json.dumps(bad), encoding="utf-8")
    c2 = Config(tmp_path)
    assert all(c2[k] == S[k] for k in bad), {k: c2[k] for k in bad}       # 틀린 값은 기본값


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    os.environ["YAMP_HOME"] = str(tmp_path_factory.mktemp("home"))
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_lyrics_full_works_with_bad_state(app, tmp_path):
    settle_qt()
    os.environ["YAMP_HOME"] = str(tmp_path)
    from yamp.core.config import Config
    from yamp.app.mainwindow import MainWindow
    c = Config(tmp_path)
    c.state_path.write_text(json.dumps({"lyrics_full_pt": "abc", "help_overlay_shown": True}), encoding="utf-8")
    cfg = Config(tmp_path)
    cfg["resume_on_start"] = False
    w = MainWindow(cfg)
    w.show()
    app.processEvents()
    try:
        w.set_lyrics_full(True)                                             # 전: ValueError
        assert w.is_lyrics_full()
        w.set_lyrics_full(False)
    finally:
        w.ctrl.shutdown()
        w.close()
        w.deleteLater()
        settle_qt()
