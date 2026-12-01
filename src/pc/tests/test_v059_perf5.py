# -*- coding: utf-8 -*-
"""vr0.1.0.059 (f86) 성능 5차 — 전 구현과 결과 비교
  L1 library.stats() 필요한 열 · 튜플 행   L2 최근 기록 조회 INDEXED BY plays_time   L3 all_tracks() 튜플 + zip
  R1~R3 추천 (정규화 · 점수 한 번, 장르 판정 메모, similar 기준 곡 값 한 번)
  T1 재생 목록 태그 캐시 (파일 수정 시각 · 크기)   T2 CUE 트랙 태그 읽지 않음   U2 빠른 찾기 글자 미리 만들기"""
import dataclasses
import math
import os
import random
import sqlite3
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from yamp.data.library import Library  # noqa: E402
from yamp.domain import recommend as R  # noqa: E402

NOW = 1_800_000_000
GENRES = ["Pop", "Rock", "Jazz", "Ballad", "Hip Hop", "K-Pop", " classical ", "", "Lo-Fi", "발라드", "EDM", None]


# ---------------------------------------------------------------- 전 구현 (v058) — 비교 기준
def _old_norm(s):
    return (s or "").strip().lower()


def _old_top(tracks, k=5):
    sa, sg = {}, {}
    for t in tracks:
        s = R.score(t)
        if s <= 0:
            continue
        if _old_norm(t.artist):
            sa[_old_norm(t.artist)] = sa.get(_old_norm(t.artist), 0.0) + s
        if _old_norm(t.genre):
            sg[_old_norm(t.genre)] = sg.get(_old_norm(t.genre), 0.0) + s
    return ([a for a, _ in sorted(sa.items(), key=lambda x: (-x[1], x[0]))[:k]],
            [g for g, _ in sorted(sg.items(), key=lambda x: (-x[1], x[0]))[:k]])


def _old_daily(tracks, now, n=R.N_DEFAULT, rng=None):
    by = {t.key: t for t in tracks}
    fav = [t for t in tracks if R.score(t) > 0 and R._days_since(t, now) >= 3]
    fav.sort(key=lambda t: (-R.score(t), t.key))
    red = [by[k] for k in R.rediscover(tracks, now, n=10 ** 9)]
    ta, tg = _old_top(tracks)
    new = [t for t in tracks if t.completed == 0 and t.skipped == 0 and (_old_norm(t.artist) in ta or _old_norm(t.genre) in tg)]
    new.sort(key=lambda t: (-t.added_at, t.key))
    if rng is not None:
        for g in (fav, red, new):
            rng.shuffle(g)
    out, seen = [], set()
    for group, q in ((fav, round(n * 0.5)), (red, round(n * 0.3)), (new, n)):
        cnt = 0
        for t in group:
            if len(out) >= n or cnt >= q:
                break
            if t.key not in seen:
                out.append(t.key)
                seen.add(t.key)
                cnt += 1
    for t in fav + sorted(tracks, key=lambda t: (-R.score(t), t.key)):
        if len(out) >= n:
            break
        if t.key not in seen:
            out.append(t.key)
            seen.add(t.key)
    return R.diversify(out, lambda k: by[k].artist)


def _old_similar(tracks, seed_key, co=None, recent=(), n=R.N_DEFAULT, rng=None):
    co = co or {}
    by = {t.key: t for t in tracks}
    seed = by.get(seed_key)
    if seed is None:
        return []
    recent = set(recent)
    cand = [(R.similarity(seed, t, co), R.score(t), t.key) for t in tracks if t.key != seed_key and t.key not in recent]
    cand = [c for c in cand if c[0] > 0]
    cand.sort(key=lambda x: (-x[0], -x[1], x[2]))
    top = cand[:50]
    if rng is None:
        keys = [k for _, _, k in top[:n]]
    else:
        pool, keys = list(top), []
        while pool and len(keys) < n:
            i = rng.choices(range(len(pool)), weights=[max(0.1, s) for s, _, _ in pool])[0]
            keys.append(pool.pop(i)[2])
    return [seed_key] + R.diversify(keys, lambda k: by[k].artist)


def _old_mood(tracks, name, n=R.N_DEFAULT, rng=None):
    label, genres = R.MOODS.get(name, (name, ()))
    tagged = [t for t in tracks if name in t.tags or label in t.tags]
    pool = tagged or [t for t in tracks if any(g in _old_norm(t.genre) for g in genres)]
    pool = sorted(pool, key=lambda t: (-R.score(t), t.key))
    if rng is not None:
        rng.shuffle(pool)
    by = {t.key: t for t in tracks}
    return R.diversify([t.key for t in pool[:n]], lambda k: by[k].artist)


def _old_home(tracks, now, co=None, last_key=None, recent=(), rng=None):
    cards = [("daily", R.MIX_TITLES["daily"], _old_daily(tracks, now, rng=rng)),
             ("favorites", R.MIX_TITLES["favorites"], R.favorites(tracks)),
             ("rediscover", R.MIX_TITLES["rediscover"], R.rediscover(tracks, now)),
             ("recent", R.MIX_TITLES["recent"], R.recent_added(tracks))]
    if last_key and last_key in {t.key for t in tracks}:
        cards.insert(1, ("similar", "비슷한 곡 라디오 (마지막 재생 곡)", _old_similar(tracks, last_key, co, recent, rng=rng)))
    for m, (label, _) in R.MOODS.items():
        cards.append((f"mood:{m}", f"상황 믹스 · {label}", _old_mood(tracks, m, rng=rng)))
    return [c for c in cards if c[2]]


def _stats(seed, n):
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        c = rnd.choice([0, 0, 0, 1, 3, 8]) if i < n // 4 else 0
        out.append(R.TrackStat(
            f"k{i:05d}", rnd.choice([f"Artist{i % 40}", f" artist{i % 40} ", "", None]) or "", f"Al{i % 90}",
            rnd.choice(GENRES) or "", f"F{i % 90}", rnd.random() < 0.08, rnd.randint(0, 5) if i < n // 3 else 0, c,
            rnd.choice([0, 0, 1, 2]) if c else 0, NOW - rnd.randint(0, 86400 * 200) if c else 0,
            NOW - rnd.randint(0, 86400 * 300), rnd.choice([0, 1, 2]) if c else 0,
            ("study",) if rnd.random() < 0.02 else (("수면·휴식",) if rnd.random() < 0.01 else ())))
    return out


# ---------------------------------------------------------------- R1~R3 추천 결과 같음
@pytest.mark.parametrize("seed", range(12))
def test_recommend_same_as_v058(seed):
    st = _stats(seed, 200 + seed * 150)
    rnd = random.Random(seed)
    co = {(st[rnd.randrange(len(st))].key, st[rnd.randrange(len(st))].key): rnd.randint(1, 5) for _ in range(60)}
    last = st[rnd.randrange(len(st))].key
    recent = [st[i].key for i in range(0, len(st), 37)]
    for rng_seed in (None, seed, seed + 100):
        mk = (lambda: None) if rng_seed is None else (lambda: random.Random(rng_seed))
        assert R.build_home(st, NOW, co, last, recent, rng=mk()) == _old_home(st, NOW, co, last, recent, rng=mk())
        assert R.daily(st, NOW, rng=mk()) == _old_daily(st, NOW, rng=mk())
        assert R.similar(st, last, co, recent, rng=mk()) == _old_similar(st, last, co, recent, rng=mk())
        for m in list(R.MOODS) + ["없는상황"]:
            assert R.mood(st, m, rng=mk()) == _old_mood(st, m, rng=mk())
    assert R.top_artists_genres(st) == _old_top(st)
    assert R.similar(st, "없는키", co) == []


def test_recommend_helpers():
    st = _stats(99, 50)
    norm = R._normer()
    for t in st:
        assert norm(t.artist) == R._norm(t.artist) and norm(None) == ""
    sc = R._scores(st)
    assert all(sc[t.key] == R.score(t) for t in st)
    assert R.favorites(st, sc=sc) == R.favorites(st) and R.rediscover(st, NOW, sc=sc) == R.rediscover(st, NOW)


# ---------------------------------------------------------------- L1~L3 DB 조회 결과 같음
def _fill_lib(path, n=600, plays=3000, seed=5):
    lib = Library(path)
    rnd = random.Random(seed)
    with lib.batch():
        for i in range(n):
            lib.upsert(f"C:/Music/A{i % 30}/{i:04d}.mp3", f"곡 {i}", rnd.choice([f"가수{i % 30}", "", None]) or "",
                       rnd.choice(["앨범", None]) or "", rnd.choice(GENRES) or "", "2020", rnd.random() * 300,
                       now=NOW - rnd.randint(0, 86400 * 300))
    keys = [r["key"] for r in lib.all_tracks()]
    with lib.batch():
        for j in range(plays):
            lib.record_play(rnd.choice(keys[: n // 3]), NOW - rnd.randint(0, 86400 * 60), 1000, 200000,
                            int(rnd.random() < 0.6), int(rnd.random() < 0.2), j // 9)
        for k in keys[:20]:
            lib.set_liked(k, True)
            lib.add_tag(k, "study")
        for k in keys[10:40]:
            lib.set_rating(k, rnd.randint(1, 5))
        for j in range(15):
            lib.record_play(keys[j], NOW - 60 * j, 1000, 200000, 1, 0, 777)
    return lib, keys


def _old_stats(db, now):
    rec = {r[0]: r[1] for r in db.execute("SELECT key, SUM(completed) FROM plays WHERE started_at>=? GROUP BY key",
                                          (now - 30 * 86400,))}
    tg = {}
    for k, t in db.execute("SELECT key, tag FROM tags"):
        tg.setdefault(k, []).append(t)
    return [R.TrackStat(r["key"], r["artist"] or "", r["album"] or "", r["genre"] or "", r["folder"] or "", bool(r["liked"]),
                        r["rating"] or 0, r["play_count"] or 0, r["skip_count"] or 0, r["last_played"] or 0,
                        r["added_at"] or 0, int(rec.get(r["key"], 0) or 0), tuple(tg.get(r["key"], ())))
            for r in db.execute("SELECT * FROM tracks").fetchall()]


def test_library_queries_same(tmp_path):
    lib, _keys = _fill_lib(tmp_path / "library.db")
    try:
        new = lib.stats(NOW)
        assert [dataclasses.astuple(t) for t in new] == [dataclasses.astuple(t) for t in _old_stats(lib.db, NOW)]
        assert all(type(t.liked) is bool for t in new)
        old_all = [dict(r) for r in lib.db.execute("SELECT * FROM tracks ORDER BY artist, album, title")]
        assert lib.all_tracks() == old_all
        for within in (60, 3600, 86400 * 7, 86400 * 400):
            old = [r[0] for r in lib.db.execute("SELECT DISTINCT key FROM plays WHERE started_at>=?", (NOW - within,))]
            assert sorted(lib.recent_keys(NOW, within)) == sorted(old) and len(set(old)) == len(old)
        assert lib.db.row_factory is sqlite3.Row                 # 연결 설정은 그대로 (튜플은 그 커서만)
        assert isinstance(lib.db.execute("SELECT key FROM tracks LIMIT 1").fetchone(), sqlite3.Row)
        plan = " ".join(str(tuple(r)) for r in lib.db.execute(
            "EXPLAIN QUERY PLAN SELECT DISTINCT key FROM plays INDEXED BY plays_time WHERE started_at>=?", (NOW,)))
        assert "plays_time" in plan
    finally:
        lib.close()


def test_library_old_db_gets_cache_columns(tmp_path):
    p = tmp_path / "old.db"
    db = sqlite3.connect(p)
    db.executescript("CREATE TABLE tracks(key TEXT PRIMARY KEY, path TEXT, title TEXT, artist TEXT, album TEXT, genre TEXT, "
                     "year TEXT, folder TEXT, duration_ms INTEGER DEFAULT 0, added_at INTEGER DEFAULT 0, liked INTEGER DEFAULT 0,"
                     " rating INTEGER DEFAULT 0, play_count INTEGER DEFAULT 0, skip_count INTEGER DEFAULT 0, "
                     "last_played INTEGER DEFAULT 0);")
    db.execute("INSERT INTO tracks(key, path, title) VALUES('k', 'C:/a.mp3', 't')")
    db.commit()
    db.close()
    lib = Library(p)
    try:
        cols = {r[1] for r in lib.db.execute("PRAGMA table_info(tracks)")}
        assert {"fmtime", "fsize", "dur_s"} <= cols
        assert lib.cached_tags("C:/a.mp3", (1, 1)) is None              # 옛 행 = 캐시 없음 → 파일에서 읽음
        assert len(lib.stats(NOW)) == 1
    finally:
        lib.close()


# ---------------------------------------------------------------- T1 · T2 태그 캐시
class _Em:
    class progress:          # noqa: N801  (TagEmitter 흉내)
        @staticmethod
        def emit():
            pass


def _run_tagjob(lib, paths, monkeypatch, cue=None):
    from yamp.app import jobs
    from yamp.data.tags import read_tags as real
    calls = []

    def counting(p, *a, **k):
        calls.append(p)
        return real(p, *a, **k)
    monkeypatch.setattr(jobs, "read_tags", counting)
    from yamp.data.track import Track
    ts = [Track(p) for p in paths]
    if cue:
        ts.append(cue)
    jobs.TagJob(ts, _Em, [1], 1, lib).run()
    return ts, calls


def test_tag_cache_hit_miss(tmp_path, monkeypatch):
    from conftest import write_wav
    from yamp.data.track import Track
    files = []
    for i in range(6):
        f = tmp_path / f"{i:02d}. 가수{i} - 노래{i}.wav"
        write_wav(f, sec=0.2 + 0.05 * i)
        files.append(str(f))
    files.append(str(tmp_path / "없는 파일.mp3"))
    lib = Library(tmp_path / "library.db")
    try:
        cue = Track(files[0], title="CUE 제목", cue_no=2, start_ms=1000)
        t1, c1 = _run_tagjob(lib, files, monkeypatch, cue=cue)
        assert sorted(c1) == sorted(files)                                    # 처음 = 모두 읽음, CUE 트랙은 안 읽음 (T2)
        assert cue.tagged and cue.title == "CUE 제목"
        t2, c2 = _run_tagjob(lib, files, monkeypatch)
        assert c2 == [files[-1]]                                              # 다시 = 없는 파일만 (stat 실패 → 읽기 시도)
        key = lambda ts: [(t.title, t.artist, t.album, t.duration, t.tagged) for t in ts]  # noqa: E731
        assert key(t2) == key(t1[:len(files)])                                # 값 같음 (길이 소수 그대로)
        # 파일이 바뀌면 (크기 · 시각) 그 파일만 다시
        write_wav(files[2], sec=0.9)
        st = os.stat(files[2])
        os.utime(files[2], ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
        t3, c3 = _run_tagjob(lib, files, monkeypatch)
        assert sorted(c3) == sorted([files[2], files[-1]]) and math.isclose(t3[2].duration, 0.9, abs_tol=0.01)
        # 다른 곳의 저장(fstat 없음) → 캐시 지움
        lib.upsert(files[3], "다른 제목", "", "", duration_s=1.0)
        t4, c4 = _run_tagjob(lib, files, monkeypatch)
        assert files[3] in c4 and t4[3].title != "다른 제목"
        _t5, c5 = _run_tagjob(lib, files, monkeypatch)
        assert c5 == [files[-1]]
    finally:
        lib.close()


def test_tag_cache_rules(tmp_path):
    lib = Library(tmp_path / "library.db")
    try:
        p = "C:/Music/x.mp3"
        lib.upsert(p, "제목", "가수", "앨범", duration_s=123.456789, fstat=(111, 222))
        assert lib.cached_tags(p, (111, 222)) == ("제목", "가수", "앨범", 123.456789)
        assert lib.cached_tags(p, (111, 223)) is None and lib.cached_tags(p, (112, 222)) is None
        assert lib.cached_tags("C:/Music/없음.mp3", (111, 222)) is None
        lib.upsert(p, "제목2", "가수", "앨범", duration_s=0.0, fstat=(0, 222))          # 시각 0 = 캐시 안 씀
        assert lib.cached_tags(p, (0, 222)) is None
        lib.upsert(p, "제목3", "", "", duration_s=5.0, fstat=(5, 6))
        lib.upsert(p, "제목3", "", "", duration_s=5.0)                                  # fstat 없음 → 지움
        assert lib.cached_tags(p, (5, 6)) is None
        assert lib.track(lib.upsert(p, "t", duration_s=0.0))["duration_ms"] == 5000     # 길이 0 → 전 값 유지 (전과 같음)
    finally:
        lib.close()


# ---------------------------------------------------------------- U2 빠른 찾기
def test_quick_find_hays_same():
    from yamp.ui import quick_find as Q
    rnd = random.Random(4)
    rows = [{"title": (rnd.choice(["Song", "노래", "ÄBC", ""]) + f" {i}") if i % 7 else None,
             "artist": rnd.choice([None, "IU", "아이유", "Beatles"]), "album": rnd.choice(["", None, "Album X"]),
             "path": f"C:/M/{i}.mp3", "key": str(i)} for i in range(3000)]
    hays = [Q.haystack(r) for r in rows]

    def old(rows, query, limit=Q.MAX_TRACKS):
        out = []
        for r in rows:
            if Q.match(" ".join(str(r.get(k) or "") for k in ("title", "artist", "album", "path")), query):
                out.append(r)
                if len(out) >= limit:
                    break
        return out
    for q in ["", "song 1", "아이유 노래", "zzz", "IU", "ä", "c:/m/19", "  Song   12 ", "İ", "none"]:
        assert Q.search_tracks(rows, q) == old(rows, q) == Q.search_tracks(rows, q, hays=hays)
        assert Q.search_tracks(rows, q, limit=3, hays=hays) == old(rows, q, 3)


# ---------------------------------------------------------------- 속도 (느슨한 상한 — 이 기계에서 전 구현보다 느려지지 않았는지)
def test_recommend_faster_than_v058():
    st = _stats(1, 6000)
    co = {}

    def best(f):
        b = 1e9
        for _ in range(3):
            t = time.perf_counter()
            f()
            b = min(b, time.perf_counter() - t)
        return b
    new = best(lambda: R.build_home(st, NOW, co, st[3].key, [], rng=random.Random(1)))
    old = best(lambda: _old_home(st, NOW, co, st[3].key, [], rng=random.Random(1)))
    assert new < old * 1.05, (new, old)
