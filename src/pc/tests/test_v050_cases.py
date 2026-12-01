# -*- coding: utf-8 -*-
"""vr0.1.0.050 (f81) 테스트 케이스 보완 · 추가 — 커버리지가 낮던 동작 (전 PC 전체 83 %)
  C1 가사 싱크 보정 · .lrc 저장 · 가사 상태 글 (ctl_lyrics 50 %)
  C2 대기열 · 다음에 재생 · 믹스 (ctl_queue 69 %) · 대기열 탭 (queue_view 64 %)
  C3 태그 작업 세대 · CUE · 일괄 커밋 (jobs 43 %)
  C4 가사 뷰 휠 · Ctrl+휠 · 더블클릭 · 3단 (lyrics_view 74 %)
  C5 재생 목록 뷰 키 · 끌어 놓기 · 거르기 (playlist_view 65 %)
  C6 version.py 명령 (bump 넘김 · 잘못된 값 · set) — 파일을 복사해서 (version 41 %)
  C7 f79 · f80 경계 (stroke_runs 빈 목록 · StaWorker 시간 초과 · 시작 전 멈춤)"""
import os
import subprocess
import sys
import threading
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


@pytest.fixture
def ctrl(app, tmp_path):
    os.environ["YAMP_HOME"] = str(tmp_path)
    from conftest import write_wav
    from yamp.app.controller import Controller
    from yamp.core.config import Config
    c = Controller(Config(tmp_path))
    files = []
    for i in range(4):
        p = tmp_path / f"t{i}.wav"
        write_wav(p, sec=0.2)
        files.append(str(p))
    c.add_paths(files)
    c.msgs = []
    c.message.connect(c.msgs.append)
    yield c
    c.shutdown()


# ---------------------------------------------------------------- C1 가사
def test_offset_accumulate_reset_and_global(ctrl):
    ctrl.pl.current = 0
    ctrl.cfg["lyrics_offset_ms"] = 100
    assert ctrl.lyrics_offset() == 100
    ctrl.adjust_offset(500)
    ctrl.adjust_offset(250)
    assert ctrl.lyrics_offset() == 850 and "+0.8초" in ctrl.msgs[-1]
    ctrl.adjust_offset(-750)                                   # 0 이 되면 항목 지움
    assert ctrl.track_offset_key() not in (ctrl.cfg["lyrics_offsets"] or {})
    ctrl.adjust_offset(300)
    ctrl.adjust_offset(None)                                   # 초기화
    assert ctrl.lyrics_offset() == 100 and not (ctrl.cfg["lyrics_offsets"] or {})
    ctrl.pl.current = 1                                        # 곡마다 따로
    ctrl.adjust_offset(-200)
    assert ctrl.lyrics_offset() == -100
    ctrl.pl.current = 0
    assert ctrl.lyrics_offset() == 100


def test_offset_without_track_is_noop(app, tmp_path):
    os.environ["YAMP_HOME"] = str(tmp_path)
    from yamp.app.controller import Controller
    from yamp.core.config import Config
    c = Controller(Config(tmp_path))
    try:
        c.adjust_offset(500)
        assert c.track_offset_key() == "" and not (c.cfg["lyrics_offsets"] or {})
        assert c.save_lyrics_lrc() is None
    finally:
        c.shutdown()


def test_save_lrc_and_status_texts(ctrl):
    from yamp.lyrics.lrc import Block, Lyrics
    ctrl.pl.current = 2
    st = []
    ctrl.lyricsStatus.connect(st.append)
    assert ctrl.save_lyrics_lrc() is None                     # 가사 없음
    ctrl._on_lyrics(None)
    assert st[-1] == "가사 없음" and ctrl.cur_lyrics is None
    ly = Lyrics([Block(1000, ["첫 줄"]), Block(3500, ["둘째 줄"])], synced=True, source="alsong")
    ctrl._on_lyrics(ly)
    assert st[-1] == "가사: 알송"
    ctrl._on_lyrics(Lyrics([Block(0, ["그냥 글"])], synced=False, source="user"))
    assert st[-1] == "가사: 직접 편집 (싱크 없음)"
    ctrl._on_lyrics(ly)
    p = ctrl.save_lyrics_lrc()
    assert p and p.endswith("t2.lrc") and Path(p).parent == Path(ctrl.pl.items[2].path).parent
    txt = Path(p).read_text(encoding="utf-8")
    assert "[00:01.00]첫 줄" in txt and "[00:03.50]둘째 줄" in txt


# ---------------------------------------------------------------- C2 대기열
def test_queue_next_enqueue_remove_clear(ctrl):
    ctrl.enqueue([0, 1])
    ctrl.play_next([3])
    assert [t.path for t in ctrl.queue] == [ctrl.pl.items[i].path for i in (3, 0, 1)]
    assert ctrl.msgs[-2:] == ["대기열에 추가: 2곡", "다음에 재생: 1곡"]
    ctrl.remove_queue(9)                                       # 범위 밖 = 그대로
    ctrl.remove_queue(-1)
    assert len(ctrl.queue) == 3
    ctrl.remove_queue(1)
    assert [t.path for t in ctrl.queue] == [ctrl.pl.items[i].path for i in (3, 1)]
    ctrl.clear_queue()
    assert ctrl.queue == []


def test_tracks_from_kinds(ctrl, tmp_path):
    from yamp.data.track import Track
    out = ctrl._tracks_from([0, 99, -1, Track(ctrl.pl.items[1].path), str(tmp_path / "t3.wav"), str(tmp_path / "없음.wav"), None])
    assert [Path(t.path).name for t in out] == ["t0.wav", "t1.wav", "t3.wav"]


def test_ensure_in_playlist(ctrl, tmp_path):
    from conftest import write_wav
    from yamp.data.track import Track
    ctrl.pl.current = 1
    assert ctrl._ensure_in_playlist(ctrl.pl.items[3]) == 3                    # 이미 있음 = 그 자리
    p = tmp_path / "new.wav"
    write_wav(p, sec=0.2)
    n = len(ctrl.pl)
    i = ctrl._ensure_in_playlist(Track(str(p)))
    assert i == 2 and len(ctrl.pl) == n + 1 and ctrl.pl.items[2].path == str(p)    # 지금 곡 바로 뒤
    ctrl.pl.current = -1
    q = tmp_path / "end.wav"
    write_wav(q, sec=0.2)
    assert ctrl._ensure_in_playlist(Track(str(q))) == len(ctrl.pl) - 1           # 지금 곡 없음 = 끝


def test_play_mix_empty_message(ctrl):
    ctrl.queue = ["그대로"]
    ctrl.play_mix([], "믹스")
    assert ctrl.msgs[-1].startswith("재생할 곡 없음") and ctrl.queue == ["그대로"]


def test_queue_view_reload_and_delete(ctrl):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from yamp.ui.queue_view import QueueView
    v = QueueView(ctrl)
    assert v.list.count() == 0 and "비어" in v.title.text()
    ctrl.enqueue([0, 1, 2])
    assert v.list.count() == 3 and v.title.text() == "다음 재생 3곡"
    v.list.setCurrentRow(1)
    QTest.keyClick(v, Qt.Key.Key_Delete)
    assert v.list.count() == 2 and [Path(t.path).name for t in ctrl.queue] == ["t0.wav", "t2.wav"]
    ctrl.clear_queue()
    assert v.list.count() == 0
    v.deleteLater()


# ---------------------------------------------------------------- C3 태그 작업
class _Lib:
    def __init__(self):
        self.ups, self.commits, self.batches = [], 0, 0

    def batch(self):
        lib = self

        class _B:
            def __enter__(self):
                lib.batches += 1

            def __exit__(self, *a):
                return False
        return _B()

    def upsert(self, path, *a, **k):
        if path.endswith("bad.wav"):
            raise RuntimeError("db locked")
        self.ups.append(path)

    def commit(self):
        self.commits += 1


def test_tagjob_generation_cue_and_batches(app, tmp_path, monkeypatch):
    from yamp.app import jobs
    from yamp.data.tags import TagInfo
    from yamp.data.track import Track
    monkeypatch.setattr(jobs, "TAG_BATCH", 2)
    monkeypatch.setattr(jobs, "read_tags", lambda p: TagInfo(title="T-" + Path(p).stem, artist="A", album="B", duration=3.0))
    ts = [Track(str(tmp_path / f"{n}.wav")) for n in ("a", "bad", "c", "d")]
    ts.append(Track(str(tmp_path / "e.wav"), title="CUE 제목", cue_no=2))
    ts[3].tagged = True
    em = jobs.TagEmitter()
    got = []
    em.progress.connect(lambda: got.append(1))
    lib = _Lib()
    jobs.TagJob(ts, em, [7], 7, lib).run()
    assert [t.title for t in ts] == ["T-a", "T-bad", "T-c", "", "CUE 제목"] and all(t.tagged for t in ts)
    assert lib.ups == [ts[0].path, ts[2].path] and lib.batches == 1        # DB 오류 · 이미 읽음 · CUE 는 건너뜀
    assert lib.commits == 1 and len(got) == 2                               # 2번째 곡(k=1)에서 한 번 + 끝 (k=3 은 이미 읽은 곡 → 건너뜀)
    fresh = [Track(str(tmp_path / "z.wav"))]
    gen = [1]
    jobs.TagJob(fresh, em, gen, 0, None).run()                              # 세대가 다름 = 바로 멈춤
    assert not fresh[0].tagged and len(got) == 2


# ---------------------------------------------------------------- C4 가사 뷰
def _lyrics_view(synced=True):
    from yamp.lyrics.lrc import Block, Lyrics
    from yamp.ui import skin
    from yamp.ui.lyrics_view import LyricsView
    v = LyricsView(skin.current(), 13)
    v.resize(320, 300)
    v.set_lyrics(Lyrics([Block(i * 2000, [f"원문 {i}", f"발음 {i}", f"번역 {i}"]) for i in range(30)], synced=synced))
    return v


def _wheel(v, dy, mod=None):
    from PyQt6.QtCore import QPoint, QPointF, Qt
    from PyQt6.QtGui import QWheelEvent
    mod = mod or Qt.KeyboardModifier.NoModifier
    e = QWheelEvent(QPointF(50, 50), QPointF(50, 50), QPoint(0, 0), QPoint(0, dy), Qt.MouseButton.NoButton, mod,
                    Qt.ScrollPhase.NoScrollPhase, False)
    v.wheelEvent(e)


def test_lyrics_wheel_manual_and_zoom(app):
    from PyQt6.QtCore import Qt
    v = _lyrics_view()
    v.set_position(10_000)
    zoom = []
    v.zoomRequested.connect(zoom.append)
    _wheel(v, -240)                                            # 아래로 → 수동 스크롤 · 자동 추적 3초 멈춤
    assert v.scroll_y == v.target_y and v._manual_t.isActive() and not v._anim.isActive()
    for _ in range(200):
        _wheel(v, 1200)                                        # 위로 끝까지 = 0 에서 멈춤
    assert v.scroll_y == 0.0
    for _ in range(400):
        _wheel(v, -1200)
    total = v._layout[-1][0] + v._layout[-1][1]
    assert v.scroll_y == total                                 # 아래 끝 = 전체 높이
    _wheel(v, 120, Qt.KeyboardModifier.ControlModifier)
    _wheel(v, -120, Qt.KeyboardModifier.ControlModifier)
    assert zoom == [1, -1]
    v._end_manual()                                            # 3초 뒤 = 지금 줄로 다시
    y, h = v._layout[v.cur]
    assert v.target_y == y + h / 2 and v._anim.isActive()


def test_lyrics_double_click_block_and_three_line(app):
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtTest import QTest
    v = _lyrics_view()
    v.set_position(10_000)
    v.scroll_y = v.target_y
    seeks = []
    v.seekRequested.connect(seeks.append)
    QTest.mouseDClick(v, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(100, v.height() // 2))
    assert seeks == [10_000]                                   # 가운데 = 지금 줄
    assert v._block_at(-10_000) == -1
    h3 = v._layout[-1][0]
    v.set_three_line(False, False)                             # 원문만 → 블록이 낮아짐
    assert v._layout[-1][0] < h3 and len(v._lines(0)) == 1
    v.set_three_line(True, False)
    assert v._lines(0) == ["원문 0", "발음 0"]


def test_lyrics_unsynced_ignores_position_and_double_click(app):
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtTest import QTest
    v = _lyrics_view(synced=False)
    v.set_position(10_000)
    assert v.cur == -1 and v._origin() == 12 - v.scroll_y
    seeks = []
    v.seekRequested.connect(seeks.append)
    QTest.mouseDClick(v, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(100, 30))
    assert seeks == []
    _wheel(v, -240)
    assert not v._manual_t.isActive()                          # 싱크 없음 = 자동 추적 타이머 없음


# ---------------------------------------------------------------- C5 재생 목록 뷰
def _pl_view(ctrl):
    from yamp.ui.playlist_view import PlaylistModel, PlaylistView
    m = PlaylistModel(ctrl.pl)
    v = PlaylistView()
    v.setModel(m)
    v.resize(300, 300)
    return m, v


def test_playlist_keys(ctrl):
    from PyQt6.QtCore import QItemSelectionModel, Qt
    from PyQt6.QtTest import QTest
    m, v = _pl_view(ctrl)
    ev = {"rm": [], "play": [], "mv": []}
    v.removeRequested.connect(ev["rm"].append)
    v.playRequested.connect(ev["play"].append)
    v.moveRequested.connect(lambda a, b: ev["mv"].append((a, b)))
    sm = v.selectionModel()
    sm.select(m.index(2), QItemSelectionModel.SelectionFlag.ClearAndSelect)
    QTest.keyClick(v, Qt.Key.Key_Return)
    QTest.keyClick(v, Qt.Key.Key_Up, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClick(v, Qt.Key.Key_Down, Qt.KeyboardModifier.ControlModifier)
    sm.select(m.index(0), QItemSelectionModel.SelectionFlag.Select)
    QTest.keyClick(v, Qt.Key.Key_Up, Qt.KeyboardModifier.ControlModifier)          # 2곡 선택 = 옮기지 않음
    QTest.keyClick(v, Qt.Key.Key_Delete)
    assert ev["play"] == [2] and ev["mv"] == [(2, 1), (2, 3)] and ev["rm"] == [[0, 2]]
    m.set_filter("t3")                                                              # 거른 상태 = 옮기지 않음
    sm.select(m.index(0), QItemSelectionModel.SelectionFlag.ClearAndSelect)
    QTest.keyClick(v, Qt.Key.Key_Down, Qt.KeyboardModifier.ControlModifier)
    assert ev["mv"] == [(2, 1), (2, 3)] and v.selected_real() == [3]


def test_playlist_model_filter_rows(ctrl):
    from PyQt6.QtCore import Qt
    m, _v = _pl_view(ctrl)
    assert m.rowCount() == 4 and m.real_index(9) == -1 and m.row_of(42) == -1
    m.set_filter("  T2 ")
    assert m.rowCount() == 1 and m.real_index(0) == 2 and m.row_of(2) == 0 and m.row_of(0) == -1
    assert m.data(m.index(0)).startswith("3. ")                                     # 번호 = 실제 위치
    ctrl.pl.current = 2
    assert m.data(m.index(0), Qt.ItemDataRole.FontRole).bold()
    assert m.data(m.index(0), Qt.ItemDataRole.ToolTipRole) == ctrl.pl.items[2].path
    m.set_filter("")
    assert m.rowCount() == 4 and m.data(m.index(0), Qt.ItemDataRole.FontRole) is None


def test_playlist_drop_files(ctrl, tmp_path):
    from PyQt6.QtCore import QMimeData, QPointF, Qt, QUrl
    from PyQt6.QtGui import QDropEvent
    _m, v = _pl_view(ctrl)
    got = []
    v.filesDropped.connect(got.append)
    md = QMimeData()
    md.setUrls([QUrl.fromLocalFile(str(tmp_path / "x.mp3")), QUrl("https://example.com/y.mp3")])
    e = QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    v.dropEvent(e)
    assert got == [[str(tmp_path / "x.mp3").replace("\\", "/")]] or got == [[str(tmp_path / "x.mp3")]]   # 웹 주소는 뺌


# ---------------------------------------------------------------- C6 version.py 명령
def _ver_copy(tmp_path, build=47, patch=0):
    src = (PC / "yamp" / "version.py").read_text(encoding="utf-8")
    import re
    src = re.sub(r"^VER_BUILD = .*$", f"VER_BUILD = {build}", src, count=1, flags=re.M)
    src = re.sub(r"^VER_PATCH = .*$", f"VER_PATCH = {patch}", src, count=1, flags=re.M)
    p = tmp_path / "version.py"
    p.write_text(src, encoding="utf-8")
    return p


def _ver(p, *args):
    r = subprocess.run([sys.executable, str(p), *args], capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


def test_version_cli_bump_rules(tmp_path):
    p = _ver_copy(tmp_path, build=998, patch=0)
    t = _ver(p)[1][:2]                                                              # 지금 type (vr …)
    assert _ver(p, "--bump", "build")[1] == f"{t}0.1.0.999"
    assert _ver(p, "--bump", "build")[1] == f"{t}0.1.1.001"                         # 999 다음 = patch +1, build 1
    assert _ver(p, "--bump", "minor")[1] == f"{t}0.2.0.001"
    assert _ver(p, "--bump", "major")[1] == f"{t}1.0.0.001"
    assert _ver(p, "--type", "t", "--upgrade", "++")[1] == "vt1.0.0.001++"
    assert _ver(p, "--upgrade", "none")[1] == "vt1.0.0.001"
    assert _ver(p, "--code") == (0, "10000001")
    assert _ver(p, "--exe")[1] == "yMp3Player_vt1.0.0.001"


def test_version_cli_bad_args_keep_file(tmp_path):
    p = _ver_copy(tmp_path)
    before = p.read_text(encoding="utf-8")
    for args in (("--bump", "huge"), ("--type", "x"), ("--upgrade", "+++"), ("--set", "v1.2"), ("--what",)):
        assert _ver(p, *args)[0] == 2, args
    assert p.read_text(encoding="utf-8") == before                                  # 잘못된 명령은 파일을 안 바꿈
    assert _ver(p, "--set", "vd2.3.4.567+") == (0, "vd2.3.4.567+")
    assert _ver(p) == (0, "vd2.3.4.567+")


def test_version_parse_make_code():
    from yamp import version as V
    for s in ("vr0.1.0.049", "vt12.34.56.999++", "vd0.0.0.001+"):
        t, a, b, c, d, u = V.parse(s)
        assert V.make(t, a, b, c, d, u) == s
    for bad in ("", "r0.1.0.1", "vx0.1.0.1", "vr0.1.0.1234", "vr0.1.0.1+++", None):
        with pytest.raises(ValueError):
            V.parse(bad)
    assert V.code(0, 1, 0, 49) == 100049 and V.code(0, 1, 1, 1) > V.code(0, 1, 0, 999)   # Android versionCode 는 늘 커짐


# ---------------------------------------------------------------- C7 f79 · f80 경계
def test_stroke_runs_empty_and_single(app):
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QImage, QPainter, QPainterPath, QPen
    from yamp.ui import vis_paths
    img = QImage(40, 40, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    pen = QPen()
    p.setPen(pen)
    vis_paths.stroke_runs(p, [])                                                    # 아무것도 안 그림 · 예외 없음
    path = QPainterPath(QPointF(2, 2))
    path.lineTo(30, 30)
    vis_paths.stroke_runs(p, [path])
    assert p.pen() == pen
    p.end()
    assert img.pixel(16, 16) != 0


def test_sta_worker_timeout_and_stop_before_start():
    from yamp.winplat.com_sta import StaWorker
    gate = threading.Event()

    def factory():
        return 1, {"Slow": lambda ptr: gate.wait(5) and 0, "Release": lambda ptr: None}
    w = StaWorker(factory, lambda: False, lambda: None)
    w.stop()                                                                        # 시작 전 멈춤 = 아무 일 없음
    assert w.start_and_wait(2.0) == ""
    t0 = time.monotonic()
    assert w.call("Slow", timeout=0.2) is None                                      # 시간 초과 = None (멈추지 않음)
    assert time.monotonic() - t0 < 1.5
    gate.set()
    w.stop()
    assert not w.is_alive()
