"""메인 창 — vr0.1.0.009 단순 배치 (아이콘 버튼 + 마우스를 올리면 설명 팝업)

모듈: mainwindow = 만들기 · 시그널 연결 · 창 상태 / win_events = 컨트롤러 시그널 → 화면 · win_theme = 테마 (v036)
      win_layout = 화면 구성(단순) · win_classic = 클래식 배치
      win_menus = 메뉴 · 단축키 / win_menubar = 제목 줄 · 메뉴 막대 접기 · Alt / win_actions = 사용자 동작 / win_tray = 트레이 · 종료
      win_native = Windows 연동 (작업 표시줄 · 전역 단축키 · 미디어 제어 · 강조색)

┌ 메뉴바 ─────────────────────────────────────── vr0.1.0.009__빌드시각 ┐
│레일│ 화면 (지금 재생 · 목록 · 라이브러리 · 폴더 · 추천 · 사운드)  │ 가사/대기열 │
├────┴─────────────────────────────────────────────────┴───────────┤
│ 표지 제목 ♡ │ ⤨ ⏮ (▶) ⏭ ⟳  ─ 파형 ─ │ 가사 대기열 AB 속도 슬립 🔊━ 미니 ⋯ │
└──────────────────────────────────────────────────────────────────┘
"""
import sys

from PyQt6.QtCore import QByteArray, QEvent, Qt, QTimer
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QApplication, QMainWindow, QSystemTrayIcon

from ..core.version import title_label
from ..ui import metrics, skin as skinmod
from ..ui.iconbutton import install_tip_style
from ..ui.mini_lyrics import MiniLyrics
from ..ui.section import unmax_for_close
from ..audio.waveform import WaveformLoader
from .controller import Controller
from .mediakeys import WinMediaKeys
from .win_menus import MenuMixin
from .win_menubar import MenuBarMixin
from .win_actions import ActionsMixin
from .win_tray import TrayMixin
from .win_layout import LayoutMixin
from .win_now import NowMixin
from .win_native import NativeMixin
from .win_events import EventsMixin
from .win_theme import ThemeMixin
from .win_lyrics_full import LyricsFullMixin

ALARM_CHECK_MS = 30_000


class MainWindow(EventsMixin, ThemeMixin, MenuMixin, MenuBarMixin, ActionsMixin, TrayMixin, NowMixin, LayoutMixin, NativeMixin, LyricsFullMixin,
                 QMainWindow):
    def __init__(self, cfg, ctrl: Controller | None = None):
        """v058 (f85 R1): 56줄 → 상태 (_init_state) · 앱 모양 (_init_look) · 화면 만들기 · 시작 뒤 할 일 (_schedule_startup) — 순서 같음"""
        super().__init__()
        self.cfg = cfg
        self.ctrl = ctrl or Controller(cfg, self)
        self._init_state(cfg)
        self._init_look(cfg)
        self._first_size()
        self.setAcceptDrops(True)
        self._build_ui()
        self._build_menu()
        skinmod.sync_menubar_font(self)                          # v033 (f61 H2): 메뉴 막대도 글자 크기를 따라감
        self._wire_menu()
        self._build_shortcuts()
        self._build_lyrics_full_keys()                           # v042 (f71 L1): Ctrl+Alt+L · F11 · Esc
        self._page_shortcuts()
        self._wire()
        self.apply_skin()
        self._restore_geometry()
        self._update_modes()
        self._toggle_spec(bool(self.cfg["spectrum"]))
        m = self.menuBar().actions()[0].menu()
        m.insertAction(m.actions()[-2], QAction("config.txt 열기", self, triggered=self.open_config))
        m.insertAction(m.actions()[-2], QAction("로그 폴더 열기", self, triggered=self.open_log_dir))
        self.lyv.set_three_line(bool(cfg["lyric_show_pron"]), bool(cfg["lyric_show_trans"]))
        self._build_tray()
        self._schedule_startup()

    def _init_state(self, cfg):
        """테마 옮기기 · 시스템 다크 · 스킨 · 미니 창 · 트레이 자리"""
        self._theme_notice = self._migrate_theme()
        self._sys_light = None
        if cfg["follow_system_dark"]:                 # 첫 화면부터 맞는 테마로 (감시는 native_start 에서)
            from ..winplat.win_theme import system_theme
            self._sys_light = system_theme().get("light")
        self.skin = skinmod.get(self.effective_theme())
        skinmod.set_current(self.skin)
        self.mini: MiniLyrics | None = None
        self.mediakeys = None
        self.tray = None
        self._quitting = False
        self.mini_player = None

    def _init_look(self, cfg):
        """툴팁 · 제목 · 앱 아이콘 · 앱 글꼴 (화면 만들기 전에)"""
        install_tip_style(QApplication.instance(), int(cfg["tooltip_delay_ms"]))
        self.setWindowTitle(title_label())
        from ..ui.app_icon import app_icon                       # v033 (f61 H7): 앱 아이콘 (제목 줄 · 작업 표시줄 · 트레이, 배율마다 벡터)
        QApplication.instance().setWindowIcon(app_icon())
        self.setWindowIcon(app_icon())
        skinmod.apply_app_font(QApplication.instance(), self.effective_font_pt(), str(self.cfg["font_hinting"]))   # v016 G2 · G9
        # v035 (f63 F1): 글꼴 바뀜 알림을 지금 처리 — 안 하면 창이 아직 플랫폼 기본 글꼴(Windows 9pt)인 채로 아래 화면을 만들어
        #   스타일시트 규칙에 글자 크기가 없는 위젯 약 145개(알림 · 상태 막대 글자 · 옆 패널 …)가 9pt 로 굳음
        #   (글자 크기 자동 = 4K 에서 13~16pt 인데 그 위젯들만 9pt. 메뉴에서 글자 크기를 한 번 바꾸면 그제야 맞음)
        QApplication.sendPostedEvents(None, QEvent.Type.ApplicationFontChange.value)

    def _schedule_startup(self):
        """엔진 안내 · 라이브러리 읽기 · 정리 · 홈 · 알람 · 첫 도움말 · 테마 알림"""
        if self.ctrl.backend_message:
            QTimer.singleShot(500, lambda: self._on_message(self.ctrl.backend_message))
        QTimer.singleShot(300, self.ctrl.scan_library)
        QTimer.singleShot(8000, self.ctrl.maintenance)   # 오래된 재생 기록·파형 캐시 정리 (장시간 운용)
        QTimer.singleShot(800, self.home.refresh)
        self._alarm_t = QTimer(self, interval=ALARM_CHECK_MS, timeout=self.ctrl.check_alarm)   # 알람 (W8)
        self._alarm_t.start()
        if not self.cfg["help_overlay_shown"] and self.is_simple():
            QTimer.singleShot(1200, self._first_help)
        if self._theme_notice:
            QTimer.singleShot(1500, lambda: self._on_message(self._theme_notice))

    def _wire(self):
        c = self.ctrl
        c.trackChanged.connect(self._on_track)
        c.positionChanged.connect(self._on_pos)
        c.lyricPosition.connect(self.lyv.set_position)
        c.lyricPosition.connect(lambda ms: self.mini and self.mini.set_position(ms))
        c.lyricsChanged.connect(self._on_lyrics)
        c.lyricsStatus.connect(self._on_lyrics_status)
        c.stateChanged.connect(self._on_state)
        c.playlistChanged.connect(self._on_playlist)
        c.currentChanged.connect(self.model.refresh_rows)
        c.tagsUpdated.connect(self.model.refresh_rows)
        c.modesChanged.connect(self._update_modes)
        c.levels.connect(self.spec.set_levels)
        self._wire_now()                                     # v014 소리 시각화 · 다음 곡 (win_now)
        c.message.connect(self._on_message)
        self.seek.seekRequested.connect(c.seek)
        self.lcd.toggled.connect(lambda v: self.cfg.__setitem__("time_remaining", v))
        self.lyv.seekRequested.connect(c.seek)
        lv = self.listv
        lv.playRequested.connect(c.play_index)
        lv.filesDropped.connect(lambda p: c.add_paths(p))
        lv.removeRequested.connect(c.remove)
        lv.moveRequested.connect(self._move)
        lv.researchLyrics.connect(c.research_lyrics)
        lv.openFolder.connect(self._open_folder_of)
        self.search.textChanged.connect(self.model.request_filter)   # v022 (N4): 큰 목록은 입력이 멈춘 뒤
        c.likedChanged.connect(self._on_liked)
        c.abChanged.connect(self._on_ab)
        c.sleepChanged.connect(self._on_sleep)
        self.lyv.repeatRequested.connect(self._repeat_line)
        self.lyv.editRequested.connect(self.show_lyrics_editor)
        self.lyv.pickRequested.connect(self.show_lyrics_pick)
        self.lyv.zoomRequested.connect(self._lyrics_zoom)
        self.libv.addFolderRequested.connect(self.add_library_folder)
        self.folderv.addFolderRequested.connect(self.add_library_folder)
        self.wave = WaveformLoader(self.cfg.data_dir / "waveform", self)
        self.wave.ready.connect(self._on_wave)
        self.wave.loud.connect(self._on_wave_loud)                  # v042 (f71 M2)
        c.queueChanged.connect(self._on_queue)
        c.modesChanged.connect(self._refresh_now)

    # 이벤트(컨트롤러 시그널 → 화면) = win_events.EventsMixin · 테마 = win_theme.ThemeMixin (v036 f64 R4)

    # ================================================= 창 상태
    def _restore_geometry(self):
        g = self.cfg["geometry"]
        if g:
            self.restoreGeometry(QByteArray.fromBase64(g.encode()))
            metrics.keep_on_screen(self)                      # v023: 없는 모니터 위치 → 주 화면
        s = self.cfg["splitter"]
        if s and not self.is_simple():
            self.split.restoreState(QByteArray.fromBase64(s.encode()))
        elif self.cfg["splitter_simple"]:
            self.split.restoreState(QByteArray.fromBase64(str(self.cfg["splitter_simple"]).encode()))
        if self.cfg["always_on_top"]:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    # ---- v014: 처음 창 크기 · 메뉴 막대 접기 (Alt 로 잠깐)
    def _first_size(self):
        """v023: 10pt 기준 1280×800 × 글자 배율, 큰 화면은 화면의 60 % 까지 (화면 밖으로 넘지 않게)"""
        scr = QApplication.primaryScreen()
        av = scr.availableGeometry() if scr is not None else None
        kk = metrics.k()
        w, h = int(1280 * kk), int(800 * kk)
        if av is not None:
            w, h = max(w, int(av.width() * 0.6)), max(h, int(av.height() * 0.6))
            w, h = min(w, int(av.width() * 0.92)), min(h, int(av.height() * 0.9))
        self.resize(max(900, w), max(600, h))

    def _wire_menu(self):
        """메뉴 막대가 접혀도 단축키가 되도록 모든 메뉴 동작을 창에도 붙임 + 메뉴가 닫히면 다시 접기"""
        def walk(menu):
            for a in menu.actions():
                if a.menu() is not None:
                    a.menu().aboutToHide.connect(self._menu_closed)
                    walk(a.menu())
                elif not a.isSeparator() and not a.shortcut().isEmpty():
                    self.addAction(a)
        walk(self.menuBar())
        self._alt_alone = False
        self.set_menu_bar(bool(self.cfg["menu_bar"]))
        self.update_title()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.WindowStateChange:
            QTimer.singleShot(0, self._sync_active)
        elif e.type() == getattr(QEvent.Type, "DevicePixelRatioChange", None):      # v016 G5 (Qt 6.6+)
            QTimer.singleShot(0, self.on_dpr_changed)

    def hideEvent(self, e):
        super().hideEvent(e)
        self._sync_active()

    def showEvent(self, e):
        super().showEvent(e)
        self._sync_active()
        wh = self.windowHandle()
        if wh is not None and not getattr(self, "_scr_hooked", False):            # v016 G5: 다른 모니터로
            self._scr_hooked = True
            wh.screenChanged.connect(lambda _s: QTimer.singleShot(0, self.on_dpr_changed))
        if self.mediakeys is None and sys.platform == "win32":
            self.mediakeys = WinMediaKeys(int(self.winId()), self._on_mediakey)
            QApplication.instance().installNativeEventFilter(self.mediakeys)
        if self.cfg["mini_lyrics"] and not self.mini:
            QTimer.singleShot(0, self.toggle_mini)
        QTimer.singleShot(0, self.native_start)        # 작업 표시줄 · 전역 단축키 · 미디어 제어 (Windows)
    def _on_mediakey(self, name):
        getattr(self.ctrl, name)()
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.ctrl.add_paths(paths)
    def closeEvent(self, e):
        if self.cfg["close_to_tray"] and self.tray is not None and not self._quitting:
            e.ignore()
            self.hide()
            self.tray.showMessage("yMp3Player", "트레이에서 계속 재생합니다", QSystemTrayIcon.MessageIcon.Information, 2000)
            return
        if self.tray is not None:
            self.tray.hide()
        if self.is_lyrics_full():                 # v045 (f77 R5): 가사 전체 화면은 잠시 보기 — 끄고 닫음 (다음 실행에 '가사 블럭 최대'로 남지 않게)
            self.set_lyrics_full(False)
        unmax_for_close(self)                     # v044 (f76): 최대 블럭을 되돌린 뒤 분할 상태 저장 (block_max 는 유지)
        self.cfg["geometry"] = bytes(self.saveGeometry().toBase64()).decode()
        key = "splitter_simple" if self.is_simple() else "splitter"
        self.cfg[key] = bytes(self.split.saveState().toBase64()).decode()
        if self.mini_player is not None:
            self.mini_player.close()
        self.libv.grid.shutdown()
        self.native_stop()
        if self.mini:
            self.mini.close()
        self.wave.cancel()
        if self.mediakeys:
            self.mediakeys.unregister()
        self.topbar.shutdown()
        self.ctrl.save_session()
        self.ctrl.shutdown()
        try:
            self.cfg.save()
        except OSError:
            pass
        super().closeEvent(e)

    # ================================================= v009: 창 크기 · 도움말
    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "split"):
            self._auto_panel()

    def _first_help(self):
        self.cfg["help_overlay_shown"] = True
        if self.isVisible():
            self.show_help_overlay()

