# -*- coding: utf-8 -*-
"""vr0.1.0.060 (f87) 테스트 케이스 보완 · 추가 — v059 커버리지 낮은 곳 + f86 에서 바뀐 경로
  G1 곡 우클릭 · 스마트 목록 메뉴 (track_menu 52 %)      G2 라이브러리 컨트롤 (ctl_library 74 %): 추천 홈 · 스마트 · 정리 · 스캔 결과 · 태그 편집 · 폴더 재생
  G3 라디오 (ctl_queue 83~98줄)                           G4 NetEase 공급자 (68 %) — 가짜 _get
  G5 대기열 탭 (queue_view 70 %)                         G6 추천 홈 탭 (home_view 73 %)
  G7 태그 작업 전체 흐름 (f86 T1): 진행 신호 · 목록 바뀌면 중단 · DB 오류 → 파일에서 읽기
  G8 PC 절전 · 종료 (power 40 %) — 가짜 subprocess · WinDLL (실제 종료 안 함)   G9 폴더 스캔 (scan 76 %)"""
import ctypes
import logging
import os
import sys
import time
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


class FakeEngine:
    def __init__(self):
        self.pos, self.dur, self.playing, self.vol = 0, 200_000, True, 70
        self.calls = []

    def position(self):
        return self.pos

    def duration(self):
        return self.dur

    def is_playing(self):
        return self.playing

    def volume(self):
        return self.vol

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        def f(*a):
            self.calls.append((name, a))
        return f


def _wait(app, cond, timeout=5.0):
    t0 = time.monotonic()
    while not cond() and time.monotonic() - t0 < timeout:
        app.processEvents()
        time.sleep(0.01)
    return cond()


@pytest.fixture
def ctrl(app, tmp_path):
    os.environ["YAMP_HOME"] = str(tmp_path)
    from yamp.app.controller import Controller
    from yamp.core.config import Config
    c = Controller(Config(tmp_path))
    files = []
    for i in range(4):
        p = tmp_path / f"{i:02d}. 가수{i % 2} - 노래{i}.wav"
        write_wav(p, sec=0.2)
        files.append(str(p))
    c.add_paths(files)
    c._pool.waitForDone(3000)
    real = c.engine
    c.engine = FakeEngine()
    c.msgs = []
    c.message.connect(c.msgs.append)
    c.files = files
    yield c
    c.engine = real
    c.shutdown()


def _keys(c):
    return [c._lib_upsert(t) for t in c.pl.items]


# ---------------------------------------------------------------- G1 곡 우클릭 · 스마트 목록 메뉴
class _FakeCtrl:
    def __init__(self, lib=None):
        self.calls = []
        self.library = lib

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a: self.calls.append((name, a))


class _Lib:
    def __init__(self, tags=()):
        self.tags = set(tags)

    def tags_of(self, _k):
        return list(self.tags)

    def add_tag(self, _k, t):
        self.tags.add(t)

    def remove_tag(self, _k, t):
        self.tags.discard(t)


def _actions(menu):
    return {a.text(): a for a in menu.actions() if a.text()}


def test_track_menu_actions_and_tags(app):
    from PyQt6.QtWidgets import QWidget
    from yamp.ui.track_menu import track_menu
    from yamp.domain.recommend import MOODS
    w, lib = QWidget(), _Lib({"study"})
    c = _FakeCtrl(lib)
    m = track_menu(w, c, lambda: ["k1", "k2"])                       # 여러 곡: 재생 · 다음에 · 끝에 만
    assert list(_actions(m)) == ["재생", "다음에 재생", "대기열 끝에 추가"]
    for a in _actions(m).values():
        a.trigger()
    assert c.calls == [("play_mix", (["k1", "k2"], "선택")), ("play_next", (["k1", "k2"],)), ("enqueue", (["k1", "k2"],))]
    c.calls.clear()
    m = track_menu(w, c, lambda: ["k1"], "k1")                       # 한 곡: 라디오 · 좋아요 · 별점 · 상황 태그
    acts = _actions(m)
    acts["이 곡으로 라디오"].trigger()
    acts["좋아요 ♥ 켜기/끄기"].trigger()
    stars = _actions(acts["별점"].menu())
    assert list(stars) == ["☆ 없음", "★", "★★", "★★★", "★★★★", "★★★★★"]
    stars["★★★"].trigger()
    assert c.calls == [("radio", ("k1",)), ("toggle_like", ("k1",)), ("set_rating", ("k1", 3))]
    tags = _actions(acts["상황 태그"].menu())
    assert list(tags) == [label for label, _ in MOODS.values()]
    assert tags[MOODS["study"][0]].isChecked() and not tags[MOODS["drive"][0]].isChecked()
    tags[MOODS["drive"][0]].trigger()                                  # 켜기 → add_tag
    tags[MOODS["study"][0]].trigger()                                  # 끄기 → remove_tag
    assert lib.tags == {"drive"}


def test_smart_menu_counts_and_disabled(app, monkeypatch):
    from PyQt6.QtWidgets import QPushButton
    from yamp.ui import track_menu as TM
    from yamp.domain.smart import RULES
    shown = []
    monkeypatch.setattr(TM, "exec_menu", lambda m, pos: shown.append(m))
    c = _FakeCtrl()
    lists = {"liked": ["a", "b"], "top": ["c"]}
    c.smart_lists = lambda rules: (c.calls.append(("smart_lists", tuple(rules))), lists)[1]
    c.request_smart_lists = None                     # v062 (f88 N1): 비동기 함수 없음 = 바로 계산하는 길 (비동기 길은 test_v062)
    btn = QPushButton()
    TM.show_smart_menu(btn, c, btn)
    m = shown[0]
    acts = [a for a in m.actions() if a.text()]
    assert len(acts) == len(RULES) and c.calls[0] == ("smart_lists", tuple(RULES))     # 통계는 한 번 (v019)
    by = {a.text().rsplit("  (", 1)[0]: a for a in acts}
    assert by[RULES["liked"][0]].text().endswith("(2)") and by[RULES["liked"][0]].isEnabled()
    assert not by[RULES["never"][0]].isEnabled() and by[RULES["never"][0]].toolTip() == RULES["never"][1]
    by[RULES["liked"][0]].trigger()
    assert c.calls[-1] == ("play_mix", (["a", "b"], RULES["liked"][0]))


# ---------------------------------------------------------------- G2 라이브러리 컨트롤
def test_request_home_and_job_results(app, ctrl):
    got = []
    ctrl.homeReady.connect(got.append)
    keys = _keys(ctrl)
    for k in keys[:2]:
        ctrl.library.record_play(k, int(time.time()) - 40 * 86400, 200000, 200000, 1, 0, 1)
    ctrl.library.set_liked(keys[0], True)
    ctrl.request_home()
    assert _wait(app, lambda: got)
    ids = [c[0] for c in got[0]]
    assert "favorites" in ids and all(c[2] for c in got[0])              # 비어 있는 카드는 없음
    changed = []
    ctrl.libraryChanged.connect(lambda: changed.append(1))
    ctrl._on_job_done(("scan", (3, 1)))
    ctrl._on_job_done(("scan", (0, 0)))
    ctrl._on_job_done(None)
    assert ctrl.msgs[-1] == "라이브러리: 3곡 추가, 1곡 정리" and len(changed) == 2


def test_smart_lists_and_maintenance(app, ctrl, caplog):
    keys = _keys(ctrl)
    ctrl.library.set_liked(keys[1], True)
    assert ctrl.smart_list("liked") == [keys[1]]
    ls = ctrl.smart_lists(["liked", "never", "없는규칙"])
    assert ls["liked"] == [keys[1]] and set(ls["never"]) == set(keys) and ls["없는규칙"] == []
    with caplog.at_level(logging.INFO, logger="yamp.ctrl"):
        ctrl.maintenance()
        ctrl._jobs.waitForDone(5000)
        assert _wait(app, lambda: "maintenance:" in caplog.text)
    ctrl.clear_history()
    assert ctrl.msgs[-1] == "재생 기록을 지웠습니다"


def test_edit_tags_and_scan_library(app, ctrl, monkeypatch, tmp_path):
    from yamp.app import ctl_library as CL
    from yamp.data.tags import TagInfo
    wrote = []
    monkeypatch.setattr(CL, "write_tags", lambda p, f: wrote.append((p, f)))
    monkeypatch.setattr(CL, "read_tags", lambda p, **k: TagInfo(title="새 제목", artist="새 가수", album="앨범"))
    ctrl.edit_tags(1, {"title": "새 제목"})
    t = ctrl.pl.items[1]
    assert wrote == [(t.path, {"title": "새 제목"})] and (t.title, t.artist) == ("새 제목", "새 가수")
    d = ctrl.library.track(ctrl._lib_upsert(t))
    assert d["title"] == "새 제목" and d["fmtime"] == 0                 # 태그 편집 저장 = 캐시 지움 (f86 T1)
    lib_dir = tmp_path / "lib"
    lib_dir.mkdir()
    write_wav(lib_dir / "x.wav", sec=0.1)
    ctrl.cfg["library_folders"] = str(lib_dir)
    msgs = []
    ctrl.libraryChanged.connect(lambda: msgs.append(1))
    ctrl.scan_library()
    ctrl._scan_jobs.waitForDone(5000)
    assert _wait(app, lambda: msgs) and any(m.startswith("라이브러리: 1곡 추가") for m in ctrl.msgs)


def test_play_folder_empty_start_shuffle(app, ctrl, tmp_path, monkeypatch):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert ctrl.play_folder(str(empty)) == 0 and ctrl.msgs[-1] == "이 폴더에 재생할 수 있는 곡이 없습니다"
    ts = ctrl.folder_tracks(str(tmp_path), include_sub=False)
    assert len(ts) == 4
    n = ctrl.play_folder(str(tmp_path), include_sub=False, start=ts[2], tracks=ts)
    assert n == 4 and ctrl.pl.current == 2 and ctrl.cfg["last_folder"] == str(tmp_path)
    assert str(tmp_path) in ctrl.library.db.execute("SELECT path FROM folders").fetchone()[0]
    monkeypatch.setattr("random.shuffle", lambda lst: lst.reverse())
    ctrl.play_folder(str(tmp_path), include_sub=False, shuffle=True)
    assert ctrl.msgs[-1].endswith("(셔플)") and ctrl.pl.items[0].path == ts[-1].path


# ---------------------------------------------------------------- G3 라디오
def _radio(app, ctrl, *a):
    """v062 (f88 N1): 라디오 계산은 작업 줄 → 끝날 때까지 기다리고 결과 신호 처리"""
    ctrl.radio(*a)
    ctrl._jobs.waitForDone(5000)
    app.processEvents()


def test_radio_current_other_and_none(app, ctrl):
    keys = _keys(ctrl)
    ctrl.play_index(0)
    _radio(app, ctrl)                                                       # 지금 곡 = 기준 → 대기열에 비슷한 곡 (같은 폴더)
    assert ctrl.msgs[-1].startswith("라디오: 비슷한 곡") and len(ctrl.queue) == 3
    _radio(app, ctrl, keys[1])                                                # 다른 곡 = 믹스로 재생
    assert ctrl.msgs[-1].startswith("라디오 재생") and ctrl.pl.items[ctrl.pl.current].path == ctrl.files[1]
    ctrl.library.db.execute("UPDATE tracks SET folder = path, artist = key, album = key, genre = ''")
    _radio(app, ctrl, keys[2])
    assert ctrl.msgs[-1] == "비슷한 곡이 없습니다 (라이브러리 폴더를 추가해 보세요)"
    ctrl.pl.current = -1
    n = len(ctrl.msgs)
    _radio(app, ctrl)                                                       # 곡 없음 = 아무것도 안 함
    assert len(ctrl.msgs) == n


# ---------------------------------------------------------------- G4 NetEase
def _ne(responses, **kw):
    from yamp.lyrics.providers import netease as N
    p = N.NeteaseProvider(**kw)
    calls = []

    def fake(url, params):
        calls.append((url.rsplit("/", 1)[-1], params))
        r = responses(url, params)
        if isinstance(r, Exception):
            raise r
        return r
    p._get = fake
    return p, calls


def _song(i, name, artist, ms=200000):
    return {"id": i, "name": name, "artists": [{"name": artist}], "album": {"name": "앨범"}, "duration": ms}


def test_netease_candidates_fetch_and_errors():
    from yamp.lyrics.providers import netease as N
    from yamp.lyrics.providers.base import NetError, Query
    q = Query("", "좋은 날", "아이유", "", 200.0)
    lyr = {"lrc": {"lyric": "[00:01.00]어쩜 이렇게\n[00:02.00]하늘은"}, "tlyric": {"lyric": "[00:01.00]How can"}}

    def ok(url, params):
        if url == N.SEARCH:
            return {"result": {"songs": [_song(1, "다른 노래", "누구", 90000), _song(2, "좋은 날", "아이유")]}}
        return lyr if params["id"] == 2 else {"lrc": {"lyric": ""}}
    p, calls = _ne(ok)
    cands = p.candidates(q)
    assert calls[0][0] == "web" and calls[1][1]["id"] == 2              # 점수 높은 곡 가사부터
    best = max(cands, key=lambda c: c["score"])
    assert best["id"] == 2 and best["synced"] and "[00:01.00]How can" in best["lyric"] and best["source"] == "netease"
    assert len([c for c in calls if c[0] == "web"]) == 1                # 충분한 점수 → 다음 검색어 안 함
    assert p.fetch(q) == best["lyric"]
    p2, _ = _ne(lambda u, a: NetError("down"))
    with pytest.raises(NetError):
        p2.candidates(q)
    assert p2.fetch(q) is None
    p3, _ = _ne(lambda u, a: {"result": {"songs": [_song(5, "전혀 다름", "x", 10000)]}} if u == N.SEARCH else lyr)
    assert p3.fetch(q) is None                                         # 점수 모자람
    p4, c4 = _ne(ok)
    p4.deadline = time.monotonic() - 1                                 # 제한 시간 넘김 → 호출 없음
    assert p4.candidates(q) == [] and c4 == []
    p5, _ = _ne(lambda u, a: {"result": {"songs": [_song(2, "좋은 날", "아이유")]}} if u == N.SEARCH else NetError("x"))
    with pytest.raises(NetError):                                      # 가사 호출만 실패 + 후보 없음 → 오류
        p5.candidates(q)


def test_netease_get_and_search_candidates(monkeypatch):
    import urllib.error
    from yamp.lyrics.providers import netease as N
    from yamp.lyrics.providers.base import NetError
    logs = []
    p = N.NeteaseProvider(log_fn=logs.append)

    class R:
        def __init__(self, b):
            self.b = b

        def read(self):
            return self.b

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    seen = []
    monkeypatch.setattr(N.urllib.request, "urlopen", lambda req, timeout: (seen.append(req), R(b'{"a": 1}'))[1])
    assert p._get(N.SEARCH, {"s": "좋은 날"}) == {"a": 1}
    assert seen[0].get_header("Referer") == "https://music.163.com/" and "s=%EC%A2%8B" in seen[0].full_url
    assert logs[-1].startswith("NetEase web: 8 바이트")

    def http(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 403, "x", {}, None)
    monkeypatch.setattr(N.urllib.request, "urlopen", http)
    with pytest.raises(NetError):
        p._get(N.SEARCH, {})
    assert logs[-1] == "NetEase: HTTP 403"
    monkeypatch.setattr(N.urllib.request, "urlopen", lambda req, timeout: (_ for _ in ()).throw(OSError("dns")))
    with pytest.raises(NetError):
        p._get(N.SEARCH, {})
    assert logs[-1].startswith("NetEase: 연결 실패")
    assert N.search_candidates("좋은 날", "아이유", timeout=0.1) == []     # 연결 실패 → 빈 목록


# ---------------------------------------------------------------- G5 대기열 탭
def test_queue_view_reload_dbl_delete_menu(app, ctrl, monkeypatch):
    from PyQt6.QtCore import QEvent, QPoint, Qt
    from PyQt6.QtGui import QKeyEvent
    from yamp.ui import queue_view as QV
    v = QV.QueueView(ctrl)
    assert v.title.text().startswith("대기열이 비어 있습니다")
    ctrl.enqueue([1, 2, 3])
    assert v.list.count() == 3 and v.title.text() == "다음 재생 3곡"
    v._dbl(v.list.item(1))                                             # 두 번째 곡 재생 + 대기열에서 빠짐
    assert ctrl.pl.items[ctrl.pl.current].path == ctrl.files[2] and v.list.count() == 2
    v.list.setCurrentRow(0)
    v.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Delete, Qt.KeyboardModifier.NoModifier))
    assert [t.path for t in ctrl.queue] == [ctrl.files[3]]
    shown = []
    monkeypatch.setattr(QV, "exec_menu", lambda m, pos: shown.append(m))
    v.resize(300, 200)
    v.show()
    app.processEvents()
    v._menu(v.list.visualItemRect(v.list.item(0)).center())
    acts = _actions(shown[0])
    assert list(acts) == ["대기열에서 빼기", "비우기"]
    acts["대기열에서 빼기"].trigger()
    assert ctrl.queue == [] and v.list.count() == 0
    v._menu(QPoint(5, 190))                                            # 빈 곳 = 메뉴 없음
    assert len(shown) == 1
    v.close()


# ---------------------------------------------------------------- G6 추천 홈 탭
def test_home_view_cards_dbl_menu(app, ctrl, monkeypatch):
    from yamp.ui import home_view as HV
    keys = _keys(ctrl)
    v = HV.HomeView(ctrl)
    v.set_cards([])
    assert v.info.text().startswith("아직 추천할 곡이 없습니다")
    v.set_cards([("daily", "오늘의 믹스", [keys[0], "없는키", keys[2]]), ("recent", "최근 추가", [keys[3]])])
    top = v.tree.topLevelItem(0)
    assert top.text(0) == "▶ 오늘의 믹스  (3곡)" and top.childCount() == 2 and top.isExpanded()   # 없는 곡은 빼고 표시
    v._dbl(top, 0)
    assert ctrl.msgs[-1] == "오늘의 믹스 재생 (2곡)"
    v._dbl(top.child(1), 0)                                            # 곡 = 그 곡부터
    assert ctrl.pl.items[ctrl.pl.current].path == ctrl.files[2]
    assert v._card_keys("없음") == ("", [])
    shown = []
    monkeypatch.setattr(HV, "exec_menu", lambda m, pos: shown.append(m))
    v.resize(400, 300)
    v.show()
    app.processEvents()
    v._menu(v.tree.visualItemRect(top).center())
    v._menu(v.tree.visualItemRect(top.child(0)).center())
    assert "이 곡으로 라디오" not in _actions(shown[0]) and "이 곡으로 라디오" in _actions(shown[1])
    called = []
    monkeypatch.setattr(ctrl, "request_home", lambda cb=None: called.append(1))
    v.refresh()
    assert called and v.info.text() == "추천 계산 중…"
    v.close()


# ---------------------------------------------------------------- G7 태그 작업 흐름 (f86 T1)
def test_tagjob_progress_abort_and_db_error(app, tmp_path, monkeypatch):
    from yamp.app import jobs
    from yamp.data.library import Library
    from yamp.data.track import Track
    files = []
    for i in range(5):
        p = tmp_path / f"{i}.wav"
        write_wav(p, sec=0.1)
        files.append(str(p))
    lib = Library(tmp_path / "l.db")

    class Em:
        n = 0

        class progress:  # noqa: N801
            @staticmethod
            def emit():
                Em.n += 1
    monkeypatch.setattr(jobs, "TAG_BATCH", 2)
    try:
        gen = [1]
        ts = [Track(f) for f in files]
        jobs.TagJob(ts, Em, gen, 1, lib).run()
        assert all(t.tagged for t in ts) and Em.n == 3                     # 2곡마다 2번 + 끝 1번
        ts2 = [Track(f) for f in files]
        reads = []
        real = jobs.read_tags

        def bump(p, *a, **k):
            reads.append(p)
            gen[0] += 1                                                    # 첫 곡 읽는 중 목록이 바뀜 → 다음 곡부터 중단
            return real(p, *a, **k)
        monkeypatch.setattr(jobs, "read_tags", bump)
        monkeypatch.setattr(lib, "cached_tags", lambda *a: (_ for _ in ()).throw(RuntimeError("db")))
        Em.n = 0
        jobs.TagJob(ts2, Em, gen, gen[0], lib).run()
        assert reads == [files[0]] and ts2[0].tagged and not ts2[1].tagged and Em.n == 0   # DB 오류 → 파일에서 읽음 · 중단 뒤 신호 없음
        ts3 = [Track(f) for f in files[:2]]
        jobs.TagJob(ts3, Em, [7], 7, None).run()                           # 라이브러리 없음 = 그냥 읽기
        assert all(t.tagged for t in ts3)
    finally:
        lib.close()


# ---------------------------------------------------------------- G8 PC 절전 · 종료 (실제로 실행하지 않음)
def test_power_non_windows_and_shutdown_args(monkeypatch):
    from yamp.winplat import power as P
    ran = []

    class Res:
        def __init__(self, rc):
            self.returncode = rc
    rc = [0]
    monkeypatch.setattr(P.subprocess, "run", lambda args, **k: (ran.append((args, k)), Res(rc[0]))[1])
    monkeypatch.setattr(P.sys, "platform", "linux")
    assert P.sleep_pc() is False and P.shutdown_pc() is False and P.cancel_shutdown() is False and ran == []
    monkeypatch.setattr(P.sys, "platform", "win32")
    assert P.shutdown_pc(90) is True
    args, kw = ran[-1]
    assert args[1:] == ["/s", "/t", "90", "/c", P.SHUTDOWN_COMMENT] and kw["creationflags"] == P.CREATE_NO_WINDOW
    assert P.shutdown_pc("x") is True and ran[-1][0][3] == "60"           # 잘못된 값 → 60초
    assert P.shutdown_pc(10 ** 12) is True and ran[-1][0][3] == "315360000"
    rc[0] = 1
    assert P.cancel_shutdown() is False and ran[-1][0][1:] == ["/a"]      # 예약 없음 = 실패 코드
    monkeypatch.setattr(P.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError("no exe")))
    assert P.cancel_shutdown() is False                                   # 예외는 밖으로 안 나감
    monkeypatch.setenv("SystemRoot", str(Path(__file__).parent))
    assert P._shutdown_exe() == "shutdown.exe"                            # System32 에 없으면 이름만


def test_power_sleep_fake_windll(monkeypatch):
    from yamp.winplat import power as P
    monkeypatch.setattr(P.sys, "platform", "win32")
    state = {"ret": 1, "args": None}

    class Fn:
        argtypes = restype = None

        def __call__(self, *a):
            state["args"] = a
            return state["ret"]

    class Dll:
        SetSuspendState = Fn()
    monkeypatch.setattr(ctypes, "WinDLL", lambda name, use_last_error=False: Dll(), raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: 5, raising=False)
    try:
        from ctypes import wintypes  # noqa: F401
    except Exception:  # noqa: BLE001 — wintypes 를 못 쓰는 파이썬이면 오류 길만 확인
        assert P.sleep_pc() is False
        return
    assert P.sleep_pc() is True and state["args"] == (False, False, False)   # 최대 절전 아님 · 강제 아님
    state["ret"] = 0
    assert P.sleep_pc() is False
    monkeypatch.setattr(ctypes, "WinDLL", lambda *a, **k: (_ for _ in ()).throw(OSError("no dll")), raising=False)
    assert P.sleep_pc() is False


# ---------------------------------------------------------------- G9 폴더 스캔
def test_scan_dir_cue_sort_summary(tmp_path, monkeypatch):
    from yamp.data import scan as S
    from yamp.data.track import Track
    (tmp_path / "B").mkdir()
    (tmp_path / "a").mkdir()
    for p in ("z.mp3", "A.flac", "note.txt", "a/1.wav", "B/2.ogg"):
        (tmp_path / p).write_bytes(b"\0")
    (tmp_path / "x.cue").write_text("bad", encoding="utf-8")
    top = S.scan_dir(str(tmp_path), recursive=False)
    assert [os.path.basename(p) for p in top] == ["A.flac", "z.mp3"]
    allp = S.scan_dir(str(tmp_path))
    assert [os.path.relpath(p, tmp_path).replace("\\", "/") for p in allp] == ["A.flac", "z.mp3", "a/1.wav", "B/2.ogg"]
    assert S.cue_tracks(str(tmp_path / "없음.cue")) == []
    ts = [Track(str(tmp_path / "z.mp3")), Track(str(tmp_path / "A.flac")), Track(str(tmp_path / "gone.mp3"))]
    os.utime(tmp_path / "A.flac", (1, 2_000_000_000))
    os.utime(tmp_path / "z.mp3", (1, 1_000_000_000))
    added = S.sort_tracks(ts, "added")
    assert [os.path.basename(t.path) for t in added] == ["A.flac", "z.mp3", "gone.mp3"]   # 없는 파일 = 뒤 (시각 0)
    n, c = S.folder_summary(str(tmp_path), recursive=True)
    assert n == 4 and c["CUE"] == 1 and c["MP3"] == 1
    assert S.folder_summary(str(tmp_path), recursive=True, limit=2)[0] == 2
    assert S.folder_summary(str(tmp_path / "없음")) == (0, {})
    monkeypatch.setattr(S.os, "walk", lambda *a, **k: (_ for _ in ()).throw(OSError("denied")))
    assert S.folder_summary(str(tmp_path)) == (0, {})
    assert S.summary_text(c).startswith(("MP3 1", "FLAC 1", "WAV 1", "OGG 1", "CUE 1"))
