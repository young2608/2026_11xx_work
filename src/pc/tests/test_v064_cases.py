# -*- coding: utf-8 -*-
"""vr0.1.0.064 (f89 팀 수행 1회차 추천)
  R1 exe 자체 검사의 라이브러리 시간(f88 N3) 곡 수를 환경 변수로 — 테스트(test_v044 --selftest 실행)가 2만 곡을 만들어
     1회차 Windows 빌드에서 그 테스트가 0.8 → 2.1 s. exe 는 기본 2만 그대로 · 실제 실행 길의 lib_ms · vis_ms 형식도 이제 확인"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_lib_tracks_env(monkeypatch):
    from yamp.app import selftest as S
    monkeypatch.delenv("YAMP_SELFTEST_LIB_N", raising=False)
    assert S.lib_tracks() == 20000                                       # exe 기본
    for v, want in (("1000", 1000), ("5", 100), ("999999999", 200000), ("abc", 20000), ("", 20000)):
        monkeypatch.setenv("YAMP_SELFTEST_LIB_N", v)
        assert S.lib_tracks() == want, v


def test_run_writes_lib_ms_with_env(monkeypatch, tmp_path):
    from yamp.app import selftest as S
    monkeypatch.setenv("YAMP_SELFTEST_LIB_N", "300")
    monkeypatch.setattr(S, "vis_ms", lambda: {"chart": 1.0, "wave": 2.0})
    out = tmp_path / "s.json"
    assert S.run(str(out)) == 0
    j = json.loads(out.read_text(encoding="utf-8"))
    assert j["lib_ms"]["tracks"] == 300 and j["vis_ms"] == {"chart": 1.0, "wave": 2.0}
    monkeypatch.setattr(S, "library_timing", lambda n: (_ for _ in ()).throw(OSError("disk full")))
    assert S.run(str(out)) == 0                                          # 참고 값 실패는 판정에 안 들어감
    j = json.loads(out.read_text(encoding="utf-8"))
    assert "lib_ms" not in j and j["lib_error"].startswith("OSError: disk full")
