# -*- coding: utf-8 -*-
"""메인 창 — 컨트롤러 시그널을 받아 화면을 바꾸는 곳 (v036 f64 R4: mainwindow.py 에서 나눔 — 440줄 → 창 · 이벤트 · 테마)

  곡 · 위치 · 가사 · 재생 상태 · 목록 · 모드 · 슬립 · A-B · 좋아요 · 알림 · 곡 파형
  MainWindow(EventsMixin, …) 가 상속 — 상태 · 위젯은 MainWindow / LayoutMixin 이 만듦"""
from ..data.playlist import fmt_time
from ..ui.iconbutton import IconButton


class EventsMixin:

    def _on_track(self, t, info):
        fl = getattr(info, "format_label", "")
        parts = [fl or (f"{info.bitrate} kbps" if info.bitrate else ""),
                 "" if fl else (f"{info.samplerate // 1000} kHz" if info.samplerate else ""),
                 {1: "mono", 2: "stereo"}.get(info.channels, f"{info.channels}ch" if info.channels else ""),
                 "Hi-Res" if getattr(info, "hires", False) else "",
                 f"CUE {t.cue_no:02d}" if t.cue_no else ""]
        alb = f"   {info.album}" if info.album and getattr(self, "now_title", None) is None else ""   # 단순 배치는 now_sub 에
        self.info.setText("  ".join(p for p in parts if p) + alb)
        idx = self.ctrl.pl.current + 1
        self.title.set_text(f"{idx}. {t.display} ({fmt_time(info.duration)})")
        if getattr(self, "now_title", None) is not None:      # v014 지금 재생 카드: 큰 제목 + 아티스트 · 앨범
            self.now_title.setText(t.title or t.display)
            sub = " · ".join(x for x in (getattr(t, "artist", "") or getattr(info, "artist", ""),
                                         getattr(info, "album", "")) if x)
            self.now_sub.setText(f"{idx} / {len(self.ctrl.pl)}" + (f"   {sub}" if sub else ""))
            self._info_head()
        self._refresh_now()
        self.load_cover(t, info)                  # v022 (N1): 표지 디코드는 백그라운드 (win_now)
        if self.is_simple():
            self.bar_title.setText(t.display)
            self.bar_sub.setText(" · ".join(x for x in (info.artist or t.artist, fl) if x))
        self.native_track(t, info)
        self.update_title()
        self._wave_uid = t.uid
        self.seek.set_peaks([])
        self.seek.set_ab(None)
        if self.cfg["waveform"]:
            self.wave.request(t.uid, t.path, t.start_ms, t.end_ms)
        r = self.model.row_of(self.ctrl.pl.current)
        if r >= 0:
            self.listv.scrollTo(self.model.index(r))

    def _on_pos(self, pos, dur):
        self.lcd.set_time(pos, dur)
        if self.bar_pos is not None:
            ps, ds = fmt_time(pos / 1000), fmt_time(dur / 1000)
            if ps != self.bar_pos.text():
                self.bar_pos.setText(ps)
            if ds != self.bar_dur.text():
                self.bar_dur.setText(ds)
        self.native_pos(pos, dur)
        if self.seek.maximum() != dur:
            self.seek.setRange(0, max(0, dur))
        self.seek.set_pos(pos)

    def _on_lyrics(self, ly):
        self.lyv.set_lyrics(ly, "가사 찾는 중…" if ly is None else "")
        if self.mini:
            self.mini.set_lyrics(ly)

    def _on_lyrics_status(self, s):
        self.st_lyrics.setText(s)
        if self.ctrl.cur_lyrics is None:
            hint = "F5 다시 찾기 · Ctrl+Shift+F 다른 가사 찾기 · Ctrl+Shift+K 가사 편집기(붙여넣기) · 같은 폴더에 .lrc"
            self.lyv.set_message(s if s.endswith("…") else f"{s}\n\n{hint}")      # vr0.1.0.011 못 찾은 이유 + 방법

    def _on_state(self, st):
        self.lcd.set_paused(st == "paused")
        if self.is_simple():
            self.b_play.set_icon_name("pause" if st == "playing" else "play")
            self.b_play.set_state("재생 중" if st == "playing" else ("일시정지" if st == "paused" else "정지"))
        self.native_state(st)
        if st == "stopped":
            self.spec.set_levels([0.0] * self.spec.n)
            if getattr(self, "vis", None) is not None:
                self.vis.view.clear()
        self._sync_vis()

    def _on_playlist(self):
        self.model.refresh()
        n = len(self.ctrl.pl)
        total = sum(t.duration for t in self.ctrl.pl.items)
        self.st_count.setText(f"{n}곡  {fmt_time(total)}" if n else "파일을 끌어다 놓으세요")
        self._refresh_now()

    def _update_modes(self):
        sh = bool(self.cfg["shuffle"])
        self.b_shuf.setChecked(sh)
        self.b_shuf.set_state("켜짐" if sh else "꺼짐")
        self.a_shuf.setChecked(sh)
        rep = self.cfg["repeat"]
        rep_name = dict(off="끔", all="전체", one="1곡").get(rep, "전체")
        self.b_rep.setText({"off": "➡", "all": "🔁", "one": "🔂"}.get(rep, "🔁"))
        self.b_rep.set_icon_name({"off": "repeatOff", "all": "repeat", "one": "repeat1"}.get(rep, "repeat"))
        self.b_rep.set_active(rep != "off")
        self.b_rep.set_state(f"지금: {rep_name}")
        self.a_rep.setText(f"반복: {rep_name}")
        muted = bool(self.cfg["muted"])
        self.b_mute.setText("🔇" if muted else "🔊")
        self.b_mute.set_icon_name("mute" if muted else "volume")
        self.b_mute.set_state("음소거 중" if muted else None)
        sp = float(self.cfg["speed"] or 1.0)
        st = int(self.cfg["pitch_st"] or 0)
        sp_txt = f"{sp:.2f}".rstrip("0")
        sp_txt = (sp_txt + "0" if sp_txt.endswith(".") else sp_txt) + "x"
        self.b_speed.setText(sp_txt + (f" {st:+d}" if st else ""))
        self.b_speed.set_active(abs(sp - 1.0) > 1e-6 or st != 0)
        self.b_speed.set_state(f"속도 {sp_txt}" + (f" · 음정 {st:+d}" if st else ""))

    def _move(self, i, j):
        self.ctrl.move(i, j)
        r = self.model.row_of(j)
        if r >= 0:
            self.listv.setCurrentIndex(self.model.index(r))

    def _on_sleep(self, txt):
        self.b_sleep.setChecked(bool(txt))
        self.b_sleep.set_state(f"남은 시간: {txt}" if txt else None)
        if txt:
            self._on_message(f"슬립 타이머: {txt}")

    def _on_ab(self, ab):
        self.seek.set_ab(ab)
        self.b_ab.setChecked(ab is not None)
        if ab is None:
            self.b_ab.setText("A-B")
            self.b_ab.set_state(None)
        elif ab[0] == "A":
            self.b_ab.setText("A-…")
            self.b_ab.set_state(f"A = {ab[1] / 1000:.1f}초 — B 를 기다리는 중")
        else:
            self.b_ab.setText("A-B ●")
            self.b_ab.set_state(f"{ab[0] / 1000:.1f}초 ~ {ab[1] / 1000:.1f}초 반복 중")

    def _repeat_line(self, t0, t1):
        off = self.ctrl.lyrics_offset()
        self.ctrl.repeat_range(t0 - off, t1 - off)

    def _set_icon(self, b, name, color=None):
        if isinstance(b, IconButton):
            b.set_icon_name(name)

    def _on_liked(self, v):
        self.b_like.setText("♥" if v else "♡")
        self.b_like.set_icon_name("heart" if v else "heartOutline")
        self.b_like.set_active(bool(v))
        self.b_like.set_state("좋아요 한 곡" if v else None)

    def _on_message(self, s):
        if self.is_simple():
            self.toast.show_msg(s)
        else:
            self.statusBar().showMessage(s, 4000)

    def _on_wave_loud(self, uid, bars):
        if uid == getattr(self, "_wave_uid", None):
            self.seek.set_loud(bars)

    def _on_wave(self, uid, bars):
        if uid == getattr(self, "_wave_uid", None):
            self.seek.set_peaks(bars)
