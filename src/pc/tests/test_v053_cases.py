# -*- coding: utf-8 -*-
"""vr0.1.0.053 (f82) 추천 모아서 개선 + 테스트 케이스 보완 · 추가 (f81 N1 · N2)
  D1 재생 제어 (ctl_playback 71 %): 대기열 우선 · 한 곡 반복 · 목록 끝(오류/자동) · 이전 = 처음으로 · 파일 없음 ·
     CUE 위치/길이 · A-B 반복 · CUE 끝 한 번 · 창 숨김 때 위치 신호 줄임 · 세션 복원(start_folder · m3u · 이어 재생)
  D2 메뉴 동작 (win_actions 50 %): 파일 · 폴더 · 목록 열기/저장 · .lrc 저장 실패 · 라이브러리 폴더 · 곡 없음 안내 ·
     슬립 직접 입력 · 3단 가사 · 기록 지우기 확인
  D3 가사 대화상자 (lyrics_dialogs 46 %): 편집기 찍기 · ±0.1초 · 지우기 · 저장(.lrc 같이 · 실패) / 다른 가사 찾기 결과 · 늦은 결과 무시 · 미리보기 · 사용
  D4 작업 표시줄 (N1): STA 에서 0x80004002 = 다시 시도 안 함 + 안내(INFO) · 그 밖 오류 = WARNING"""
import os
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PC))
sys.path.insert(0, str(Path(__file__).resolve().parent))


@pytest.fixture(scope="module")
def app():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class FakeEngine:
    """재생 엔진 대신 (위치 · 길이 · 상태를 테스트가 정함)"""

    def __init__(self):
        self.pos, self.dur, self.playing, self.vol, self.muted = 0, 200_000, True, 70, False
        self.calls = []

    def position(self):
        return self.pos

    def duration(self):
        return self.dur

    def is_playing(self):
        return self.playing

    def __getattr__(self, name):                     # seek · stop · play · toggle · load · set_* … 기록만
        if name.startswith("_"):
            raise AttributeError(name)

        def f(*a):
            self.calls.append((name, a))
            if name == "seek":
                self.pos = a[0]
            if name == "set_volume":
                self.vol = a[0]
        return f

    def volume(self):
        return self.vol

    def names(self):
        return [c[0] for c in self.calls]


@pytest.fixture
def ctrl(app, tmp_path):
    os.environ["YAMP_HOME"] = str(tmp_path)
    from conftest import write_wav
    from yamp.app.controller import Controller
    from yamp.core.config import Config
    c = Controller(Config(tmp_path))
    files = []
    for i in range(3):
        p = tmp_path / f"s{i}.wav"
        write_wav(p, sec=0.2)
        files.append(str(p))
    c.add_paths(files)
    real = c.engine
    c.engine = FakeEngine()
    c.msgs = []
    c.message.connect(c.msgs.append)
    yield c
    c.engine = real
    c.shutdown()


# ---------------------------------------------------------------- D1 재생 제어
def test_next_queue_first_and_repeat_one(ctrl):
    ctrl.play_index(0)
    ctrl.enqueue([2])
    ctrl.next()                                              # 대기열 먼저
    assert ctrl.pl.current == 2 and ctrl.queue == []
    ctrl.enqueue([0])
    ctrl.cfg["repeat"] = "one"
    ctrl.next(manual=False)                                  # 한 곡 반복 + 자동 = 대기열 무시, 같은 곡
    assert ctrl.pl.current == 2 and len(ctrl.queue) == 1
    ctrl.next(manual=True)                                   # 직접 누르면 대기열
    assert ctrl.pl.current == 0 and ctrl.queue == []


def test_list_end_error_vs_auto(ctrl, monkeypatch):
    ctrl.cfg["repeat"] = "off"
    ctrl.play_index(2)
    ends = []
    monkeypatch.setattr(ctrl, "on_list_end", lambda: ends.append(1))
    ctrl.next(manual=False, from_error=True)                 # 오류로 끝에 닿음 = 목록 끝 동작 안 함
    assert ends == [] and "재생 오류로 목록 끝" in ctrl.msgs[-1] and "stop" in ctrl.engine.names()
    ctrl.next(manual=False)
    assert ends == [1]
    ctrl.next(manual=True)                                   # 직접 누르면 반복 끔이어도 처음 곡으로 (목록 끝 동작 없음)
    assert ends == [1] and ctrl.pl.current == 0


def test_prev_rewinds_after_3s(ctrl):
    ctrl.play_index(1)
    ctrl.engine.pos = 5000
    ctrl.prev()
    assert ctrl.pl.current == 1 and ctrl.engine.pos == 0     # 3초 넘음 = 처음으로
    ctrl.prev()
    assert ctrl.pl.current == 0


def test_play_missing_file(ctrl, tmp_path):
    os.remove(ctrl.pl.items[1].path)
    errs = []
    ctrl._on_error = errs.append
    ctrl.play_index(1)
    assert ctrl.msgs[-1].startswith("파일 없음:") and errs == ["missing"]
    ctrl.play_index(99)                                      # 범위 밖 = 무시
    assert len(errs) == 1


def test_cue_relative_pos_dur_and_end_once(ctrl, monkeypatch):
    from yamp.data.track import Track
    t = ctrl.pl.items[0]
    ctrl.pl.items[0] = Track(t.path, "트랙 2", cue_no=2, start_ms=60_000, end_ms=90_000)
    ctrl.pl.current = 0
    e = ctrl.engine
    e.pos = 75_000
    assert ctrl.rel_pos() == 15_000 and ctrl.rel_dur() == 30_000
    ctrl.seek(5000)
    assert e.pos == 65_000                                   # 곡 기준 → 파일 위치
    ctrl.pl.items[0].end_ms = -1                             # 끝 없음 = 파일 끝까지
    assert ctrl.rel_dur() == e.dur - 60_000
    ctrl.pl.items[0].end_ms = 90_000
    ended = []
    monkeypatch.setattr(ctrl, "_on_ended", lambda: ended.append(1))
    ctrl._cue_end_fired = False
    e.pos = 90_500
    ctrl._on_tick()
    ctrl._on_tick()                                          # 두 번째 틱에도 한 번만
    from PyQt6.QtWidgets import QApplication
    QApplication.processEvents()
    assert ended == [1]


def test_ab_loop_and_hidden_ui_throttle(ctrl):
    from yamp.app import ctl_playback as P
    ctrl.play_index(0)
    pos = []
    ctrl.positionChanged.connect(lambda p, d: pos.append(p))
    ctrl.ab = (10_000, 20_000)
    ctrl.engine.pos = 20_100
    ctrl._on_tick()
    assert ctrl.engine.pos == 10_000 and pos[-1] == 10_000   # B 를 넘으면 A 로
    ctrl.ab = None
    ctrl.set_ui_active(False)
    n = len(pos)
    for _ in range(P.HIDDEN_UI_EVERY * 3):
        ctrl._on_tick()
    assert len(pos) - n == 3                                 # 숨김 = 10틱에 한 번
    lyr = []
    ctrl.lyricPosition.connect(lyr.append)
    ctrl._on_tick()
    assert lyr                                               # 미니 가사창용 위치는 숨김이어도 매번
    ctrl.set_ui_active(True)


def test_toggle_and_play_start_first_track(ctrl):
    ctrl.pl.current = -1
    ctrl.toggle()
    assert ctrl.pl.current == 0
    ctrl.toggle()
    assert ctrl.engine.names()[-1] == "toggle"
    ctrl.pl.current = -1
    ctrl.play()
    assert ctrl.pl.current == 0


def test_restore_session_paths(app, tmp_path):
    from conftest import write_wav
    from yamp.app.controller import Controller
    from yamp.core.config import Config
    home = tmp_path / "home"
    music = tmp_path / "music"
    music.mkdir()
    for n in ("a", "b"):
        write_wav(music / f"{n}.wav", sec=0.2)
    os.environ["YAMP_HOME"] = str(home)
    cfg = Config(home)
    cfg["start_folder"] = str(music)
    c = Controller(cfg)
    c.restore_session()                                      # 저장된 목록 없음 = start_folder
    assert len(c.pl) == 2 and c.pl.current == -1
    c.engine = FakeEngine()
    c.play_index(1)
    c.autosave()
    c.shutdown()
    os.remove(music / "a.wav")                               # 그 사이 지워진 곡은 빠짐
    cfg2 = Config(home)
    cfg2["last_index"] = 0
    c2 = Controller(cfg2)
    c2.engine = FakeEngine()
    c2.restore_session()
    assert [Path(t.path).name for t in c2.pl.items] == ["b.wav"] and c2.pl.current == 0
    loads = [a for n, a in c2.engine.calls if n == "load"]
    assert loads and loads[0][1] is False                    # 이어 재생 = 자동 재생 안 함
    c2.shutdown()


# ---------------------------------------------------------------- D2 메뉴 동작
@pytest.fixture
def win(app, tmp_path, monkeypatch):
    os.environ["YAMP_HOME"] = str(tmp_path)
    from yamp.core.config import Config
    from yamp.data import upbit
    from yamp.app.mainwindow import MainWindow
    monkeypatch.setattr(upbit, "fetch", lambda markets, timeout=None: ([], int(time.time() * 1000)))
    c = Config(tmp_path)
    c["help_overlay_shown"] = True
    w = MainWindow(c)
    w.msgs = []
    monkeypatch.setattr(w, "_on_message", w.msgs.append)
    yield w
    w.topbar.shutdown()
    w.ctrl.shutdown()
    w.hide()
    w.deleteLater()


class _Dlg:
    """QFileDialog · QInputDialog · QMessageBox 대신 (정한 값을 돌려줌)"""
    files, folder, open_one, save_one, num, answer = [], "", "", "", (0, False), None
    warned = []

    @classmethod
    def getOpenFileNames(cls, *a):
        return cls.files, ""

    @classmethod
    def getExistingDirectory(cls, *a):
        return cls.folder

    @classmethod
    def getOpenFileName(cls, *a):
        return cls.open_one, ""

    @classmethod
    def getSaveFileName(cls, *a):
        return cls.save_one, ""

    @classmethod
    def getInt(cls, *a):
        return cls.num

    @classmethod
    def warning(cls, *a):
        cls.warned.append(a[-1])

    @classmethod
    def question(cls, *a):
        return cls.answer

    StandardButton = None


def _patch_dialogs(monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    from yamp.app import win_actions
    _Dlg.files, _Dlg.folder, _Dlg.open_one, _Dlg.save_one, _Dlg.num, _Dlg.answer = [], "", "", "", (0, False), None
    _Dlg.warned = []
    _Dlg.StandardButton = QMessageBox.StandardButton
    for n in ("QFileDialog", "QInputDialog", "QMessageBox"):
        monkeypatch.setattr(win_actions, n, _Dlg)
    return _Dlg


def test_open_files_folder_playlist_roundtrip(win, tmp_path, monkeypatch):
    from conftest import write_wav
    D = _patch_dialogs(monkeypatch)
    win.open_files()                                         # 취소 = 그대로
    assert len(win.ctrl.pl) == 0
    for n in ("x", "y"):
        write_wav(tmp_path / f"{n}.wav", sec=0.2)
    D.files = [str(tmp_path / "x.wav")]
    win.open_files()
    assert len(win.ctrl.pl) == 1
    sub = tmp_path / "sub"
    sub.mkdir()
    write_wav(sub / "z.wav", sec=0.2)
    D.folder = str(sub)
    win.open_folder()
    assert len(win.ctrl.pl) == 2
    D.save_one = str(tmp_path / "list.m3u8")
    win.save_playlist()
    assert Path(D.save_one).exists() and win.msgs[-1].startswith("저장:")
    D.open_one = D.save_one
    win.open_playlist()                                      # 목록 비우고 다시 읽음
    assert [Path(t.path).name for t in win.ctrl.pl.items] == ["x.wav", "z.wav"]


def test_save_lrc_messages_and_failure(win, monkeypatch):
    D = _patch_dialogs(monkeypatch)
    win.save_lrc()
    assert win.msgs[-1] == "저장할 가사 없음"

    def boom():
        raise OSError("읽기 전용")
    monkeypatch.setattr(win.ctrl, "save_lyrics_lrc", boom)
    win.save_lrc()
    assert D.warned and "읽기 전용" in D.warned[-1]


def test_library_folder_dedupe_and_no_track_messages(win, tmp_path, monkeypatch):
    D = _patch_dialogs(monkeypatch)
    scans = []
    monkeypatch.setattr(win.ctrl, "scan_library", lambda: scans.append(1))
    win.add_library_folder()                                 # 취소
    assert scans == []
    D.folder = str(tmp_path)
    win.add_library_folder()
    win.add_library_folder()                                 # 같은 폴더 두 번 = 하나
    assert win.cfg["library_folders"] == str(tmp_path) and len(scans) == 2 and "1개" in win.msgs[-1]
    for fn in (win.show_lyrics_editor, win.show_lyrics_pick, win.show_lyrics_diag):
        win.msgs.clear()
        fn()
        assert win.msgs == ["재생 중인 곡이 없습니다"]


def test_sleep_custom_three_line_clear_history(win, monkeypatch):
    D = _patch_dialogs(monkeypatch)
    got = []
    monkeypatch.setattr(win.ctrl, "sleep_start", got.append)
    win._sleep_custom()                                      # 취소
    D.num = (25, True)
    win._sleep_custom()
    assert got == [25]
    win._set_three("lyric_show_pron", False)
    assert win.lyv.show_pron is False and win.lyv.show_trans is True
    win._set_three("lyric_show_pron", True)
    cleared = []
    monkeypatch.setattr(win.ctrl, "clear_history", lambda: cleared.append(1))
    D.answer = D.StandardButton.No
    win.clear_history()
    D.answer = D.StandardButton.Yes
    win.clear_history()
    assert cleared == [1]


# ---------------------------------------------------------------- D3 가사 대화상자
class _Lyr:
    def __init__(self):
        self.used, self.last_query = [], None

    def use_text(self, text, src):
        self.used.append((text, src))


class _Ctrl:
    def __init__(self, path=None, ly=None):
        from yamp.core.config import Config
        self.engine = FakeEngine()
        self.lyrics = _Lyr()
        self.cur_lyrics = ly
        self._t = None
        if path:
            from yamp.data.track import Track
            self._t = Track(path)
        self.seeks = []
        self.cfg = None

    def current_track(self):
        return self._t

    def toggle(self):
        pass

    def seek(self, ms):
        self.seeks.append(ms)

    def lyrics_offset(self):
        return 200


def test_editor_stamp_nudge_clear_save(app, tmp_path):
    from yamp.ui.lyrics_dialogs import LyricsEditorDialog
    song = tmp_path / "곡.mp3"
    song.write_bytes(b"\0")
    c = _Ctrl(str(song))
    d = LyricsEditorDialog(c)
    d.text.setPlainText("첫 줄\n둘째 줄\n셋째 줄")
    assert d.list.count() == 3 and d.ed.stamped() == 0
    c.engine.pos = 1500
    d.stamp()
    c.engine.pos = 4200
    d.stamp()
    assert d.ed.stamped() == 2 and d.list.item(0).text().startswith("[00:01.50]")
    d.ed.select(1)
    d._nudge(100)
    assert d.ed.lines[1].t_ms == 4300
    d._seek_line(d.list.item(1))
    assert c.seeks == [4100]                                 # 줄 시각 − 싱크 보정
    d._seek_line(d.list.item(2))                             # 시각 없는 줄 = 이동 안 함
    assert c.seeks == [4100]
    d._update_pos()
    assert "찍은 줄 2/3" in d.pos.text()
    d._save()
    assert c.lyrics.used and c.lyrics.used[0][1] == "user"
    lrc = (tmp_path / "곡.lrc").read_text(encoding="utf-8")
    assert "[00:01.50]첫 줄" in lrc and "[00:04.30]둘째 줄" in lrc
    d._clear()
    assert d.ed.stamped() == 0
    d.deleteLater()


def test_editor_save_lrc_failure_warns(app, tmp_path, monkeypatch):
    from yamp.ui import lyrics_dialogs as L
    warned = []
    monkeypatch.setattr(L.QMessageBox, "warning", staticmethod(lambda *a: warned.append(a[-1])))
    c = _Ctrl(str(tmp_path / "없는폴더" / "곡.mp3"))            # 폴더가 없어 .lrc 쓰기 실패
    d = L.LyricsEditorDialog(c)
    d.text.setPlainText("한 줄")
    d._save()
    assert warned and ".lrc 저장 실패" in warned[0] and c.lyrics.used               # 앱 안 가사는 그대로 저장
    c2 = _Ctrl(None)
    d2 = L.LyricsEditorDialog(c2)                                                  # 곡 없음 = .lrc 안 씀
    d2._save()
    assert len(warned) == 1 and c2.lyrics.used
    d.deleteLater()
    d2.deleteLater()


def test_pick_dialog_results_stale_preview_accept(app):
    from yamp.ui.lyrics_dialogs import LyricsPickDialog
    c = _Ctrl()
    d = LyricsPickDialog(c)                                  # 지난 검색어 없음 = 자동 검색 안 함
    assert d.list.count() == 0
    items = [{"source": "alsong", "synced": True, "score": 92, "artist": "가수", "title": "제목", "album": "앨범",
              "lyric": "[00:01.00]하나\n[00:02.00]둘"},
             {"source": "lrclib", "synced": False, "artist": "가수", "title": "제목2", "lyric": "그냥 가사"}]
    d._req = 2
    d._done(1, items)                                        # 늦게 온 옛 결과 = 무시
    assert d.list.count() == 0
    d._done(2, items)
    assert d.list.count() == 2 and d.status.text() == "2건"
    assert d.list.item(0).text() == "[알송 · 싱크 · 92점] 가수 - 제목  (앨범)"
    assert d.list.item(1).text() == "[LRCLIB] 가수 - 제목2"
    assert d.preview.toPlainText() == "하나\n둘"             # 첫 결과 미리보기
    d.list.setCurrentRow(1)
    d._accept()
    assert c.lyrics.used == [("그냥 가사", "lrclib")]
    d._done(3, [])
    d._req = 3
    d._done(3, [])
    assert "결과 없음" in d.status.text()
    d.deleteLater()


def test_pick_dialog_search_runs_providers(app, tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QApplication
    from yamp.core.config import Config
    from yamp.lyrics.providers import alsong, lrclib, netease
    from yamp.ui.lyrics_dialogs import LyricsPickDialog
    monkeypatch.setattr(alsong, "search_candidates", lambda *a, **k: [{"source": "alsong", "score": 50, "artist": "A", "title": "T", "lyric": "x"}])
    monkeypatch.setattr(lrclib, "search_candidates", lambda *a, **k: [{"source": "lrclib", "score": 80, "synced": True, "artist": "A", "title": "T", "lyric": "y"}])
    monkeypatch.setattr(netease, "search_candidates", lambda *a, **k: [])
    c = _Ctrl()
    c.cfg = Config(tmp_path)
    d = LyricsPickDialog(c)
    d.title.setText("  ")
    d.search()                                               # 빈 제목 = 검색 안 함
    assert d._req == 0
    d.title.setText("T")
    d.search()
    for _ in range(200):
        QApplication.processEvents()
        if d.items:
            break
        time.sleep(0.01)
    assert [x["source"] for x in d.items][:2] == ["lrclib", "alsong"]                 # 점수순
    d._pool.waitForDone(2000)
    d.deleteLater()


# ---------------------------------------------------------------- D4 작업 표시줄 (N1)
def test_taskbar_sta_failure_no_retry_info_log(app, monkeypatch, caplog):
    from test_v049_taskbar_sta import _fake_win
    T, f, main = _fake_win(monkeypatch, direct_ok=False, worker_ok=True)
    monkeypatch.setattr(T, "apartment_name", lambda: "MAINSTA")
    started = []
    monkeypatch.setattr(T.StaWorker, "start_and_wait", lambda self, t: started.append(1) or "")
    caplog.set_level("INFO", logger="yamp.win")
    tb = T.TaskbarControl(77, lambda: None, lambda: None, lambda: None)
    assert not tb.available and started == []                # STA 에서 실패 = 다시 시도 안 함
    recs = [r for r in caplog.records if "작업 표시줄" in r.getMessage()]
    assert recs and recs[-1].levelname == "INFO" and "지원하지 않음" in recs[-1].getMessage()
    tb.close()


def test_taskbar_other_error_still_warning(app, monkeypatch, caplog):
    from test_v049_taskbar_sta import _fake_win
    from yamp.winplat import taskbar_com
    T, f, main = _fake_win(monkeypatch, direct_ok=True)

    def bad():
        raise OSError("ITaskbarList3.HrInit 0x80070005")
    monkeypatch.setattr(taskbar_com, "create_taskbar_list", bad)
    monkeypatch.setattr(T, "apartment_name", lambda: "MAINSTA")
    caplog.set_level("INFO", logger="yamp.win")
    tb = T.TaskbarControl(77, lambda: None, lambda: None, lambda: None)
    recs = [r for r in caplog.records if "작업 표시줄" in r.getMessage()]
    assert not tb.available and recs[-1].levelname == "WARNING" and "0x80070005" in recs[-1].getMessage()
    tb.close()


# ---------------------------------------------------------------- v054 (f82 팀 수행 1회차 R1): Windows 실제 — 지원 안 하는 PC 는 안내(INFO)만
@pytest.mark.skipif(sys.platform != "win32", reason="Windows 전용 (실제 COM)")
def test_win_taskbar_unsupported_logs_info_not_warning(app, caplog):
    """f80 · f81 원격 PC = 0x80004002. 이 PC 에서 만들 수 없으면 로그는 INFO 한 줄 · WARNING 없음 / 만들 수 있으면 사용 가능"""
    from PyQt6.QtWidgets import QWidget
    from yamp.winplat.win_taskbar import TaskbarControl
    caplog.set_level("INFO", logger="yamp.win")
    w = QWidget()
    w.show()
    tb = TaskbarControl(int(w.winId()), lambda: None, lambda: None, lambda: None)
    recs = [r for r in caplog.records if r.name == "yamp.win" and "작업 표시줄" in r.getMessage()]
    try:
        if tb.available:
            assert all(r.levelname == "INFO" for r in recs)
        elif any("0x80004002" in r.getMessage() for r in recs):
            assert [r.levelname for r in recs] == ["INFO"] and "지원하지 않음" in recs[0].getMessage()
            assert tb._worker is None                                  # STA(메인)에서 실패 = STA 스레드 다시 시도 안 함
    finally:
        tb.close()
        w.close()
