# -*- coding: utf-8 -*-
"""vr0.1.0.063 (f89) 테스트 케이스 보완 · 추가 — v062 커버리지 낮은 곳
  H1 곡 파형 (waveform 68 %): 실제 WAV 디코드 → 캐시 → 다음은 캐시 · 없는 파일 · 디코드 오류 · 캐시 손상 · 정리 · 쓰기 실패
  H2 Windows 연동 시작/정리 (win_native 71 %): 가짜 win32 + 가짜 작업 표시줄 · 단축키 · SMTC (실제 API 안 부름)
  H3 메뉴 막대 잠깐 보기 · 시세 (win_menubar 69 %)       H4 LRCLIB 공급자 (78 %) — 가짜 _get / urlopen
  H5 가사 진단 (diag 76 %)                               H6 미니 가사창 · 미니 플레이어 (76 · 77 %)
  H7 HiDPI 도우미 (hidpi 79 %)"""
import io
import logging
import os
import sys
import time
import urllib.error
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import write_wav  # noqa: E402


@pytest.fixture(scope="module")
def app():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _wait(app, cond, timeout=10.0):
    t0 = time.monotonic()
    while not cond() and time.monotonic() - t0 < timeout:
        app.processEvents()
        time.sleep(0.01)
    return cond()


# ---------------------------------------------------------------- H1 곡 파형
def test_waveform_decode_cache_and_missing(app, tmp_path):
    from yamp.audio.waveform import WaveformLoader
    wav = tmp_path / "a.wav"
    write_wav(wav, sec=1.2, sr=22050, amp=0.5)
    ld = WaveformLoader(tmp_path / "wf")
    ld.delay_ms = 0
    got, loud = [], []
    ld.ready.connect(lambda uid, bars: got.append((uid, bars)))
    ld.loud.connect(lambda uid, bars: loud.append((uid, bars)))
    ld.request("u1", "")
    ld.request("u2", str(tmp_path / "없음.wav"))
    assert got == [("u1", []), ("u2", [])]                               # 없는 파일 = 빈 막대 (바로)
    got.clear()
    ld.request("u3", str(wav))
    if not _wait(app, lambda: got):
        pytest.skip("이 환경에서 QAudioDecoder 결과가 오지 않음")
    uid, bars = got[0]
    if not bars:
        pytest.skip("이 환경의 QtMultimedia 가 WAV 를 디코드하지 못함")
    assert uid == "u3" and max(bars) > 0.3 and loud and loud[0][0] == "u3"
    assert ld.dec is None and ld._job is None                            # 끝나면 디코더 정리
    files = list((tmp_path / "wf").glob("*.txt"))
    assert len(files) == 1                                               # 캐시 저장
    got.clear()
    ld.request("u4", str(wav))
    assert got and got[0][0] == "u4" and got[0][1] == bars              # 두 번째 = 캐시에서 바로 (디코드 없음)
    ld.request("u5", str(wav), 0, 500)                                   # CUE 처럼 구간만
    assert got[-1][0] == "u5" and len(got[-1][1]) > 0


def test_waveform_error_cancel_and_cache_edges(app, tmp_path, caplog):
    from yamp.audio import waveform as W
    ld = W.WaveformLoader(tmp_path / "wf")
    got = []
    ld.ready.connect(lambda uid, bars: got.append((uid, bars)))
    ld._job = ("e1", str(tmp_path / "x.mp3"), 0, -1)
    with caplog.at_level(logging.INFO, logger="yamp.audio.waveform"):
        ld._on_error()
    assert got == [("e1", [])] and ld._job is None                      # 디코드 오류 = 빈 막대
    ld._on_error()                                                       # 작업 없음 = 아무것도 안 함
    assert len(got) == 1
    ld._on_buffer()                                                      # 디코더 없음 = 무시
    ld._start_decode()                                                   # 작업 없음 = 무시
    wav = tmp_path / "b.wav"
    write_wav(wav, sec=0.3)
    ld.delay_ms = 60_000
    ld.request("c1", str(wav))
    assert ld._job and ld._delay.isActive()
    ld.cancel()
    assert ld._job is None and not ld._delay.isActive()                 # 취소 = 대기 중 디코드도 멈춤
    c = ld.cache
    c.put(str(wav), [0.1, 0.5, 0.25])
    assert c.get(str(wav)) == [0.1, 0.5, 0.25]
    c._file(str(wav)).write_text("1.0,abc", "ascii")
    assert c.get(str(wav)) is None                                       # 손상 = 없음 (다시 디코드)
    assert c.get(str(tmp_path / "없음.wav")) is None
    for i in range(5):
        p = tmp_path / f"t{i}.wav"
        write_wav(p, sec=0.05)
        c.put(str(p), [0.1])
        os.utime(c._file(str(p)), (1000 + i, 1000 + i))
    assert c.trim(max_files=3) == 3 and len(list(c.root.glob("*.txt"))) == 3   # 오래 안 쓴 것부터
    assert W.WaveformCache(tmp_path / "없는폴더").trim() == 0
    blocker = tmp_path / "file_not_dir"
    blocker.write_text("x", encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="yamp.audio.waveform"):
        W.WaveformCache(blocker / "sub").put(str(wav), [0.1])           # 폴더를 만들 수 없음 → 경고만
    assert "waveform cache write" in caplog.text


# ---------------------------------------------------------------- H2 Windows 연동 시작/정리 (가짜)
@pytest.fixture
def win(app, tmp_path):
    os.environ["YAMP_HOME"] = str(tmp_path)
    from yamp.app.mainwindow import MainWindow
    from yamp.core.config import Config
    cfg = Config(tmp_path)
    cfg["topbar_ticker"] = False
    w = MainWindow(cfg)
    yield w
    w.close()


def test_native_start_fake_windows(app, win, monkeypatch, caplog):
    from yamp.app import win_native as N
    from yamp.winplat import win_hotkeys, win_smtc, win_taskbar
    made, closed = {}, []

    class FakeTb:
        def __init__(self, hwnd, prev, toggle, nxt):
            made["tb"] = self
            self.playing = None

        def set_playing(self, on):
            self.playing = on

        def set_progress(self, *a):
            made.setdefault("prog", []).append(a)

        def nativeEventFilter(self, *a):
            return False, 0

        def close(self):
            closed.append("tb")

    class FakeHk:
        def __init__(self, hwnd, bindings, cb):
            made["hk"] = self
            self.failed = ["prev"]
            self.bindings = bindings

        def nativeEventFilter(self, *a):
            return False, 0

        def unregister(self):
            closed.append("hk")

    class FakeSmtc:
        def __init__(self, parent):
            from PyQt6.QtCore import QObject, pyqtSignal

            class S(QObject):
                command = pyqtSignal(str)
            self._s = S()
            self.command = self._s.command
            self.available = True
            made["sm"] = self

        def set_timeline(self, *a):
            pass

        def set_state(self, st):
            made["sm_state"] = st

        def close(self):
            closed.append("sm")
    from PyQt6.QtWidgets import QApplication
    monkeypatch.setattr(N.sys, "platform", "win32")
    monkeypatch.setattr(win_taskbar, "TaskbarControl", FakeTb)
    monkeypatch.setattr(win_hotkeys, "GlobalHotkeys", FakeHk)
    monkeypatch.setattr(win_smtc, "Smtc", FakeSmtc)
    filters = []
    monkeypatch.setattr(QApplication, "installNativeEventFilter", lambda self, f: filters.append(f))
    monkeypatch.setattr(QApplication, "removeNativeEventFilter", lambda self, f: filters.remove(f))
    for k in ("taskbar_buttons", "global_hotkeys", "smtc"):
        win.cfg[k] = True
    msgs = []
    monkeypatch.setattr(win, "_on_message", msgs.append)
    win._native = None
    win.native_start()
    assert set(win._native) == {"taskbar", "hotkeys", "smtc"} and len(filters) == 2
    assert made["tb"].playing is False and any("전역 단축키 사용 중" in m for m in msgs)
    win.native_start()                                                  # 두 번째 = 아무것도 안 함
    assert len(filters) == 2
    win.native_state("stopped")
    assert made["sm_state"] == "stopped" and made["prog"][-1] == (0, 0, "stopped")
    win.native_stop()
    assert sorted(closed) == ["hk", "sm", "tb"] and filters == []
    # 실패 경로: 만들다 오류 → 로그만, 나머지는 계속
    monkeypatch.setattr(win_taskbar, "TaskbarControl", lambda *a: (_ for _ in ()).throw(OSError("com")))
    monkeypatch.setattr(win_hotkeys, "GlobalHotkeys", lambda *a: (_ for _ in ()).throw(OSError("hk")))
    monkeypatch.setattr(win_smtc, "Smtc", lambda *a: (_ for _ in ()).throw(ImportError("winrt")))
    win._native = None
    with caplog.at_level(logging.INFO):
        win.native_start()
    assert win._native == {} and "taskbar: com" in caplog.text and "hotkeys: hk" in caplog.text


# ---------------------------------------------------------------- H3 메뉴 막대 · 시세
def test_menubar_peek_hide_alt_and_ticker(app, win, monkeypatch):
    from PyQt6.QtCore import QEvent, Qt
    from PyQt6.QtGui import QKeyEvent
    from PyQt6.QtWidgets import QInputDialog, QMessageBox
    win.show()
    app.processEvents()
    win.set_menu_bar(False)
    assert not win.menuBar().isVisible() and win.cfg["menu_bar"] is False
    win.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Alt, Qt.KeyboardModifier.AltModifier))
    win.keyReleaseEvent(QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_Alt, Qt.KeyboardModifier.NoModifier))
    assert win.menuBar().isVisible() and win._menu_peek                # Alt 만 = 잠깐 보기
    win._hide_peek(force=True)
    assert not win.menuBar().isVisible() and not win._menu_peek
    win.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.AltModifier))
    win.keyReleaseEvent(QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_Alt, Qt.KeyboardModifier.NoModifier))
    assert not win.menuBar().isVisible()                                # Alt+다른 키 = 안 보임
    win.peek_menu_bar()
    from PyQt6.QtWidgets import QApplication
    assert win._menu_peek and win._peek_timer.isActive()
    win._hide_peek()
    pop = QApplication.activePopupWidget()
    assert win._menu_peek == (pop is not None or win.menuBar().hasFocus())   # 메뉴가 열려 있거나 초점 = 그대로 둠
    if pop is not None:
        pop.close()                                                      # 사용자가 메뉴를 닫음
    win.menuBar().clearFocus()
    win.setFocus()
    win._menu_closed()                                                   # → 150 ms 뒤 다시 접힘
    assert _wait(app, lambda: not win._menu_peek, 3.0) or win.menuBar().hasFocus()
    win.set_menu_bar(True)
    win.peek_menu_bar()                                                  # 펼침 상태 = 아무것도 안 함
    assert win.menuBar().isVisible() and not win._menu_peek
    shown = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda p, t, txt: shown.append(txt)))
    monkeypatch.setattr(win.topbar, "current_quote", lambda: None)
    win.show_ticker_detail()
    assert shown[-1].startswith("아직 시세를 가져오지 못했습니다")
    refreshed = []
    monkeypatch.setattr(win.topbar.svc, "refresh", lambda: refreshed.append(1))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("krw-btc, KRW-XRP", True)))
    win.ask_ticker_market()
    assert win.cfg["ticker_market"] == "KRW-BTC,KRW-XRP" and refreshed == [1]
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("x", False)))
    win.ask_ticker_market()                                              # 취소 = 그대로
    assert win.cfg["ticker_market"] == "KRW-BTC,KRW-XRP"
    win.set_topbar_option("topbar_clock", False)
    assert win.cfg["topbar_clock"] is False
    monkeypatch.setattr(win.topbar, "title_suffix", lambda: "XRP 900")
    win.update_title()
    assert win.windowTitle().endswith("│  XRP 900")


# ---------------------------------------------------------------- H4 LRCLIB
def test_lrclib_pick_get_candidates(monkeypatch):
    from yamp.lyrics.providers import lrclib as L
    from yamp.lyrics.providers.base import NetError, Query
    assert L.pick([{"plainLyrics": "a", "duration": 202}, {"syncedLyrics": "[00:01]b", "duration": 204}], 200) == "[00:01]b"  # 싱크 우대 3초
    assert L.pick([{"plainLyrics": "a", "duration": 100}], 200) is None  # 길이 차이 큼
    assert L.pick([{"name": "빈"}], 0) is None and L.to_cand({}) is None
    logs = []
    p = L.LrclibProvider(log_fn=logs.append)

    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    seen = []
    monkeypatch.setattr(L.urllib.request, "urlopen", lambda req, timeout: (seen.append(req), R(b'[{"id": 1}]'))[1])
    assert p._get("search", {"q": "아이유", "x": ""}) == [{"id": 1}]
    assert "x=" not in seen[0].full_url and seen[0].get_header("User-agent").startswith("yMp3Player/")
    for code, want in ((404, None), (500, NetError)):
        monkeypatch.setattr(L.urllib.request, "urlopen",
                            lambda req, timeout, c=code: (_ for _ in ()).throw(urllib.error.HTTPError(req.full_url, c, "x", {}, None)))
        if want is None:
            assert p._get("get", {}) is None                             # 404 = 없음 (오류 아님)
        else:
            with pytest.raises(NetError):
                p._get("get", {})
    q = Query("", "좋은 날", "아이유", "", 200.0)
    lyr = "[00:01.00]어쩜 이렇게 하늘은"
    calls = []

    def fake(path, params):
        calls.append((path, params))
        if path == "get":
            return {"id": 7, "trackName": "좋은 날", "artistName": "아이유", "albumName": "Real", "duration": 200,
                    "syncedLyrics": lyr}
        return [{"id": 7, "trackName": "좋은 날", "artistName": "아이유", "duration": 200, "syncedLyrics": lyr}]
    monkeypatch.setattr(p, "_get", fake)
    c = p.candidates(q)
    assert len(c) == 1 and calls[0][0] == "get" and len(calls) == 1       # 충분한 점수 → 더 안 찾음 · 같은 id 한 번
    assert p.fetch(q) == lyr and p.fetch(Query("", "", "아이유", "", 0)) is None
    monkeypatch.setattr(p, "_get", lambda *a: (_ for _ in ()).throw(NetError("down")))
    with pytest.raises(NetError):
        p.candidates(q)
    assert p.fetch(q) is None
    monkeypatch.setattr(L.LrclibProvider, "candidates", lambda self, *a: (_ for _ in ()).throw(NetError("x")))
    assert L.search_candidates("좋은 날", "아이유") == []


# ---------------------------------------------------------------- H5 가사 진단
def test_lyrics_diag_report_and_save(tmp_path, monkeypatch):
    from yamp.core.config import Config
    from yamp.lyrics import diag as D
    from yamp.lyrics.providers.base import Query

    class Local:
        name, remote = "local", False

        def fetch(self, q):
            return "[00:01.00]줄1\n[00:02.00]줄2"

    class Broken:
        name, remote = "embedded", False

        def fetch(self, q):
            raise RuntimeError("태그 깨짐")

    class Res:
        candidates = [{"score": 88, "source": "lrclib", "artist": "아이유", "title": "좋은 날", "album": "Real",
                       "synced": True, "duration": 233}]
        errors = ["NetEase: 연결 실패"]
        lyrics, source, score, reason = "x", "lrclib", 88, ""
    monkeypatch.setattr(D, "build_providers", lambda cfg, say: [Local(), Broken()])
    monkeypatch.setattr(D, "resolve_full", lambda *a, **k: Res())
    cfg = Config(tmp_path)
    q = Query(str(tmp_path / "a.mp3"), "좋은 날", "아이유", "Real", 233.0)
    text, path = D.run(cfg, q, tmp_path / "log")
    assert "있음 (2줄)" in text and "오류 태그 깨짐" in text and "88점" in text and "---- 오류 ----" in text
    assert "결과: 찾음" in text and path and Path(path).read_text(encoding="utf-8") == text
    Res.candidates, Res.errors, Res.lyrics, Res.reason = [], [], None, "notfound"
    text2, path2 = D.run(cfg, q, None)
    assert "(없음)" in text2 and path2 is None
    blocker = tmp_path / "blk"
    blocker.write_text("x", encoding="utf-8")
    assert D._save("t", blocker / "sub") is None                         # 저장 실패 = None (예외 없음)


# ---------------------------------------------------------------- H6 미니 가사창 · 미니 플레이어
def test_mini_lyrics_texts_paint_menu_drag(app, monkeypatch):
    from PyQt6.QtCore import QPoint, QPointF, Qt
    from PyQt6.QtGui import QContextMenuEvent, QMouseEvent
    from yamp.lyrics import lrc
    from yamp.ui import mini_lyrics as ML
    m = ML.MiniLyrics(click_through=True)
    assert m.click_through
    assert m._texts() == ("♪", "")
    m.set_lyrics(lrc.parse("그냥 가사\n둘째 줄"))
    assert m._texts()[1] == "(싱크 없는 가사)"
    m.set_lyrics(lrc.parse("[00:01.00]하나\n[00:02.00]둘\n[00:03.00]셋"))
    m.set_position(2100)
    assert m._texts() == ("둘", "셋")
    m.set_position(3500)
    assert m._texts() == ("셋", "")
    m.show()
    m.grab()                                                             # 그리기 (예외 없음)
    shown = []
    monkeypatch.setattr(ML, "exec_menu", lambda menu, pos: shown.append(menu))
    m.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), QPoint(5, 5)))
    acts = {a.text(): a for a in shown[0].actions() if a.text()}
    acts["투명도 50%"].trigger()
    assert m.opacity == 0.5
    m.set_click_through(False)
    acts["잠금 (클릭 통과)"].trigger()
    assert m.click_through
    p0 = m.pos()
    ev = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(m.pos() + QPoint(5, 5)),
                     Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    m.mousePressEvent(ev)
    mv = QMouseEvent(QMouseEvent.Type.MouseMove, QPointF(25, 15), QPointF(m.pos() + QPoint(25, 15)),
                     Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    m.mouseMoveEvent(mv)
    m.mouseReleaseEvent(mv)
    assert m._drag is None and m.pos() != p0                            # 끌어서 옮김
    closed = []
    m.closed.connect(lambda: closed.append(1))
    m.set_skin()
    m.close()
    assert closed == [1]


def test_mini_player_track_pos_lyric_close(app, tmp_path):
    from PyQt6.QtCore import QPointF, Qt
    from PyQt6.QtGui import QColor, QImage, QMouseEvent
    from yamp.app.controller import Controller
    from yamp.core.config import Config
    from yamp.data.tags import TagInfo
    from yamp.data.track import Track
    from yamp.lyrics import lrc
    from yamp.ui.mini_player import MiniPlayer
    os.environ["YAMP_HOME"] = str(tmp_path)
    c = Controller(Config(tmp_path))
    try:
        mp = MiniPlayer(c)
        mp.set_track(Track(str(tmp_path / "가수 - 노래.mp3")), TagInfo(album="앨범"))
        assert "노래" in mp.title.text() and mp.sub.text().startswith("앨범")
        img = QImage(200, 200, QImage.Format.Format_RGB32)
        img.fill(QColor(1, 2, 3))
        mp.set_cover_image(img)
        assert mp.cover.pixmap() is not None and not mp.cover.pixmap().isNull()
        mp.set_cover_image(None)
        mp.set_pos(500, 1000)
        assert mp.prog.value() == 500
        mp.set_pos(1, 0)                                                 # 길이 0 = 그대로
        assert mp.prog.value() == 500
        mp.set_state("playing")
        c.cur_lyrics = None
        mp._lyric(100)
        assert mp.line.text() == ""
        c.cur_lyrics = lrc.parse("[00:01.00]하나\n[00:02.00]둘")
        mp._lyric(2500)
        assert mp.line.text() == "둘"
        restored = []
        mp.restore.connect(lambda: restored.append(1))
        ev = QMouseEvent(QMouseEvent.Type.MouseButtonDblClick, QPointF(3, 3), QPointF(3, 3), Qt.MouseButton.LeftButton,
                         Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        mp.mousePressEvent(ev)
        mp.mouseMoveEvent(ev)
        mp.mouseReleaseEvent(ev)
        mp.mouseDoubleClickEvent(ev)
        assert restored == [1] and mp._drag is None
        assert mp.pos_text() == mp.pos()
        mp.close()
        c.positionChanged.emit(1, 2)                                     # 닫은 뒤 신호 = 연결 끊김 (예외 없음)
    finally:
        c.shutdown()


# ---------------------------------------------------------------- H7 HiDPI
def test_hidpi_dpr_pixmap_snap(app):
    from PyQt6.QtGui import QColor, QImage
    from yamp.ui import hidpi as H

    class Gone:
        def devicePixelRatioF(self):
            raise RuntimeError("C++ 객체 삭제됨")
    assert H.dpr(Gone()) == H.dpr(None) > 0                               # 삭제된 위젯 = 화면 배율
    img = QImage(400, 300, QImage.Format.Format_RGB32)
    img.fill(QColor(9, 9, 9))
    pm = H.hi_pixmap(img, 100, 75, 2.0)
    assert pm.devicePixelRatio() == 2.0 and pm.width() <= 200
    assert H.hi_pixmap(b"not an image", 50).isNull()                     # 잘못된 바이트 = 빈 그림
    from PyQt6.QtGui import QPixmap
    assert H.hi_pixmap(QPixmap(), 50).isNull()
    assert H.snap(10, 1) == 10.5 and H.snap(10, 2) == 10


# ---------------------------------------------------------------- 테스트로 찾은 것 (F1 · F2)
def test_alt_alone_both_modifier_conventions(app, win):
    """F1: Qt6 은 Alt 키 이벤트에서 Alt 비트를 뒤집음 → 플랫폼이 Alt 를 넣어 보내든(→ NoModifier) 안 넣든(→ Alt) Alt 만 = 잠깐 보기"""
    from PyQt6.QtCore import QEvent, Qt
    from PyQt6.QtGui import QKeyEvent
    M = Qt.KeyboardModifier
    for raw, want in ((M.AltModifier, True), (M.NoModifier, True), (M.AltModifier | M.ControlModifier, False),
                      (M.ShiftModifier, False)):
        win.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Alt, raw))
        assert win._alt_alone is want, raw
    win.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_F, M.AltModifier))
    assert win._alt_alone is False


def test_jobs_ignored_after_shutdown(app, tmp_path, caplog):
    """F2: 창을 시작 직후 닫으면 시작 타이머(라이브러리 스캔 300 ms · 추천 800 ms · 정리 8 s)가 닫힌 DB 로 작업 → 오류 로그.
    종료 뒤에는 작업을 시작하지 않음"""
    from yamp.app.controller import Controller
    from yamp.core.config import Config
    os.environ["YAMP_HOME"] = str(tmp_path)
    c = Controller(Config(tmp_path))
    c.cfg["library_folders"] = str(tmp_path)
    c.shutdown()
    with caplog.at_level(logging.ERROR):
        c.scan_library()
        c.request_home()
        c.maintenance()
        c.request_smart_lists(["liked"], lambda r: pytest.fail("종료 뒤 콜백"))
        c.radio()
        for pool in (c._jobs, c._scan_jobs):
            pool.waitForDone(3000)
        app.processEvents()
    assert "closed database" not in caplog.text and "job:" not in caplog.text
