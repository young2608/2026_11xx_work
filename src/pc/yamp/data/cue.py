# -*- coding: utf-8 -*-
"""
CUE 시트 파서 (Qt 비의존). Android data/Cue.kt 와 같은 규칙. 공용 테스트: testdata/cue_sample.cue

지원: FILE / TRACK nn AUDIO / TITLE / PERFORMER / INDEX 01 mm:ss:ff (ff = 1/75초) / REM GENRE·DATE
      REM REPLAYGAIN_ALBUM_GAIN·_PEAK (앨범, 전체) · REM REPLAYGAIN_TRACK_GAIN·_PEAK (트랙 안) — vr0.1.0.010
  - 앨범 TITLE·PERFORMER 는 트랙에 값이 없을 때 사용
  - 트랙 끝 = 같은 FILE 의 다음 트랙 INDEX 01, 마지막 트랙은 끝까지(-1)
  - 글자 인코딩: UTF-8(BOM) → CP949 → latin-1 순서로 시도
"""
from dataclasses import dataclass, field
from pathlib import Path
import re

_INDEX = re.compile(r"(\d+):(\d{1,2}):(\d{1,2})")


@dataclass
class CueTrack:
    number: int
    file: str           # 절대 경로
    title: str
    performer: str
    album: str
    start_ms: int
    end_ms: int         # -1 = 파일 끝까지
    genre: str = ""
    date: str = ""
    # 리플레이게인 (태그와 같은 키: replaygain_track_gain · _track_peak · _album_gain · _album_peak)
    rg: dict = field(default_factory=dict)


def _arg(line: str) -> str:
    rest = line.split(None, 1)[1] if len(line.split(None, 1)) > 1 else ""
    rest = rest.strip()
    if rest.startswith('"'):
        end = rest.find('"', 1)
        return rest[1:end] if end > 0 else rest[1:]
    return rest.split()[0] if rest else ""


def index_ms(text: str) -> int:
    m = _INDEX.search(text)
    if not m:
        return 0
    mm, ss, ff = (int(x) for x in m.groups())
    return mm * 60000 + ss * 1000 + (ff * 1000) // 75


def decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp949", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", "replace")


def parse(text: str, base_dir: str = "") -> list[CueTrack]:
    """v058 (f85 R1): 59줄 → 줄 읽기 (_parse_line) · 곡 만들기 (_build) — 결과 같음"""
    hd = {"album": "", "performer": "", "genre": "", "date": "", "rg": {}}     # 앨범(첫 TRACK 전) 정보
    st = {"file": "", "t": None}                                                 # 지금 FILE · 지금 TRACK
    tracks: list[dict] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip()
        if line:
            _parse_line(line, base_dir, hd, st, tracks)
    return _build(tracks, hd)


def _parse_line(line: str, base_dir: str, hd: dict, st: dict, tracks: list):
    key = line.split()[0].upper()
    t = st["t"]
    if key == "FILE":
        name = _arg(line)
        st["file"] = str(Path(base_dir) / name) if base_dir and not Path(name).is_absolute() else name
    elif key == "TRACK":
        st["t"] = _new_track(line, st["file"], tracks)
    elif key in ("TITLE", "PERFORMER"):
        if t is None:
            hd["album" if key == "TITLE" else "performer"] = _arg(line)
        else:
            t[key.lower()] = _arg(line)
    elif key == "INDEX" and t is not None:
        parts = line.split()
        if len(parts) >= 3 and parts[1] == "01":
            t["start"] = index_ms(parts[2])
    elif key == "REM":
        _rem(line, t, hd)


def _new_track(line: str, cur_file: str, tracks: list) -> dict:
    """TRACK nn AUDIO → 곡 dict (목록에 넣음)
    v058 (f85 B1): AUDIO 아닌 트랙(데이터 트랙)도 버릴 dict 를 돌려줌 — 전에는 None 이라 그 트랙의 TITLE · PERFORMER 가
    앨범 이름 · 앨범 가수를 덮어씀 (혼합 모드 CD 의 CUE). 목록에는 넣지 않음"""
    parts = line.split()
    t = {"number": int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else len(tracks) + 1,
         "file": cur_file, "title": "", "performer": "", "start": None, "rg": {}}
    if not (len(parts) >= 3 and parts[2].upper() != "AUDIO"):
        tracks.append(t)
    return t


def _rem(line: str, t, hd: dict):
    """REM REPLAYGAIN_* (앨범 · 곡) · REM GENRE · REM DATE (앨범 부분에서만)"""
    if len(line.split()) >= 3 and line.split()[1].upper().startswith("REPLAYGAIN_"):
        parts = line.split(None, 2)
        k = parts[1].lower()
        v = parts[2].strip().strip('"')
        if k in ("replaygain_album_gain", "replaygain_album_peak"):
            hd["rg"][k] = v
        elif k in ("replaygain_track_gain", "replaygain_track_peak") and t is not None:
            t["rg"][k] = v
    elif t is None:
        parts = line.split(None, 2)
        if len(parts) >= 3 and parts[1].upper() in ("GENRE", "DATE"):
            hd[parts[1].lower()] = parts[2].strip().strip('"')


def _build(tracks: list, hd: dict) -> list[CueTrack]:
    """INDEX 01 이 있는 곡만 · 끝 = 같은 파일의 다음 곡 시작 (마지막 = -1)"""
    out: list[CueTrack] = []
    valid = [x for x in tracks if x["start"] is not None]
    for i, x in enumerate(valid):
        nxt = valid[i + 1] if i + 1 < len(valid) else None
        end = nxt["start"] if nxt is not None and nxt["file"] == x["file"] else -1
        out.append(CueTrack(x["number"], x["file"], x["title"] or f"Track {x['number']:02d}",
                            x["performer"] or hd["performer"], hd["album"], x["start"], end, hd["genre"], hd["date"],
                            {**hd["rg"], **x["rg"]}))
    return out


def load(path: str) -> list[CueTrack]:
    p = Path(path)
    return parse(decode(p.read_bytes()), str(p.parent))


def merge_track_info(info, t):
    """CUE 트랙 재생 시 파일 태그(TagInfo)를 트랙 기준으로 고침 — Qt 비의존 · 테스트 대상
    (v019 R11: ctl_playback.play_index 에서 옮김, 동작 같음)
      제목 = CUE · 가수/앨범 = CUE 값이 있으면 CUE · 길이 = 트랙 구간 · 내장 가사 = 없음(파일 전체 가사는 트랙과 안 맞음)
      리플레이게인: 파일 태그의 '트랙' 값은 앨범 전체(파일) 값 → 앨범 값으로 보고, CUE 값이 있으면 우선"""
    info.title, info.artist = t.title, t.artist or info.artist
    info.album = t.album or info.album
    file_dur = info.duration
    info.duration = ((t.end_ms if t.end_ms > 0 else file_dur * 1000) - t.start_ms) / 1000
    info.lyrics = ""
    rg = dict(info.rg or {})
    for a, b in (("replaygain_track_gain", "replaygain_album_gain"),
                 ("replaygain_track_peak", "replaygain_album_peak")):
        if a in rg:
            rg.setdefault(b, rg.pop(a))
    rg.update(t.rg or {})
    info.rg = rg
    return info
