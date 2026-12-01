# -*- coding: utf-8 -*-
"""
추천 엔진 (Qt·DB 비의존 — 순수 함수). Android domain/Recommend.kt 와 **같은 규칙**,
공용 테스트 벡터: 00__build/src/testdata/recommend_cases.txt (양쪽 테스트가 같은 파일을 읽음)

모든 데이터는 기기 안의 재생 기록에서 나옴 (외부 서버·AI 없음).

선호 점수   score = 3·liked + rating + ln(1+completed) − 1.5·ln(1+skipped)
믹스
  favorites   좋아요 또는 최근 30일 완청 곡 — score + 2·ln(1+completed_recent) 순
  rediscover  완청 3회 이상 & 30일 이상 안 들은 곡 — score 순
  daily       오늘의 믹스 = 선호(3일 안 들은 곡) 50% + 다시 발견 30% + 새 곡(좋아하는 가수·장르, 미청취) 20%
  similar     기준 곡과 비슷한 곡 (같은 가수 3, 같은 앨범 2, 같은 장르 2, 같은 폴더 1, 같이 들은 곡 최대 3)
  mood        상황 믹스 (사용자 태그 우선, 없으면 장르 매핑)
정렬 동점은 key 오름차순 (플랫폼 간 결과 일치). rng 를 주면 그룹 안에서 섞음 (테스트는 rng=None).
"""
from dataclasses import dataclass, field
import math

DAY = 86400
N_DEFAULT = 25

MOODS = {
    "study": ("공부·집중", ("classical", "ambient", "piano", "lo-fi", "lofi", "jazz", "instrumental", "ost")),
    "workout": ("운동", ("dance", "edm", "electronic", "hip hop", "hip-hop", "rap", "rock", "k-pop", "kpop")),
    "drive": ("드라이브", ("pop", "rock", "k-pop", "kpop", "r&b", "indie")),
    "sleep": ("수면·휴식", ("classical", "ambient", "jazz", "ballad", "발라드", "new age", "piano")),
}
MIX_TITLES = {"daily": "오늘의 믹스", "favorites": "자주 듣는 곡 · 좋아요", "rediscover": "다시 발견",
              "recent": "최근 추가"}


@dataclass
class TrackStat:
    key: str
    artist: str = ""
    album: str = ""
    genre: str = ""
    folder: str = ""
    liked: bool = False
    rating: int = 0
    completed: int = 0
    skipped: int = 0
    last_played: int = 0          # epoch 초, 0 = 안 들음
    added_at: int = 0
    completed_recent: int = 0     # 최근 30일 완청 수
    tags: tuple = field(default_factory=tuple)


def score(t: TrackStat) -> float:
    return 3.0 * (1 if t.liked else 0) + t.rating + math.log(1 + t.completed) - 1.5 * math.log(1 + t.skipped)


def _days_since(t: TrackStat, now: int) -> float:
    return (now - t.last_played) / DAY if t.last_played > 0 else 1e9


def _norm(s: str) -> str:
    return (s or "").strip().lower()


def _normer():
    """v059 (f86 R1): _norm 을 같은 글자는 한 번만 (가수 · 앨범 · 장르는 곡 수보다 종류가 훨씬 적음) — 값은 _norm 그대로"""
    memo = {}

    def norm(s):
        r = memo.get(s)
        if r is None:
            r = memo[s] = _norm(s)
        return r
    return norm


def _scores(tracks) -> dict:
    """v059 (f86 R2): 곡마다 선호 점수 한 번 (같은 호출 안에서 거르기 · 정렬 · 채우기가 여러 번 쓰던 값, 같은 식)"""
    return {t.key: score(t) for t in tracks}


def favorites(tracks, n=N_DEFAULT, sc=None):
    pool = [t for t in tracks if t.liked or t.completed_recent > 0]
    sf = score if sc is None else (lambda t: sc[t.key])
    pool.sort(key=lambda t: (-(sf(t) + 2.0 * math.log(1 + t.completed_recent)), t.key))
    return [t.key for t in pool[:n]]


def rediscover(tracks, now, n=N_DEFAULT, sc=None):
    pool = [t for t in tracks if t.completed >= 3 and _days_since(t, now) >= 30]
    pool.sort(key=(lambda t: (-score(t), t.key)) if sc is None else (lambda t: (-sc[t.key], t.key)))
    return [t.key for t in pool[:n]]


def recent_added(tracks, n=N_DEFAULT):
    pool = sorted(tracks, key=lambda t: (-t.added_at, t.key))
    return [t.key for t in pool[:n]]


def top_artists_genres(tracks, k=5, sc=None, norm=_norm):
    sa, sg = {}, {}
    for t in tracks:
        s = score(t) if sc is None else sc[t.key]
        if s <= 0:
            continue
        a, g = norm(t.artist), norm(t.genre)          # v059 (f86 R1): 곡마다 4번 → 2번 (더하는 순서 같음)
        if a:
            sa[a] = sa.get(a, 0.0) + s
        if g:
            sg[g] = sg.get(g, 0.0) + s
    ta = [a for a, _ in sorted(sa.items(), key=lambda x: (-x[1], x[0]))[:k]]
    tg = [g for g, _ in sorted(sg.items(), key=lambda x: (-x[1], x[0]))[:k]]
    return ta, tg


def diversify(keys, artist_of, max_run=2):
    """같은 가수가 max_run 곡 넘게 연속되지 않게 (가능한 범위에서 뒤로 미룸, 안정적)"""
    out, pending = [], list(keys)
    while pending:
        picked = None
        for i, k in enumerate(pending):
            a = _norm(artist_of(k))
            run = 0
            for x in reversed(out):
                if a and _norm(artist_of(x)) == a:
                    run += 1
                else:
                    break
            if run < max_run:
                picked = i
                break
        if picked is None:
            picked = 0
        out.append(pending.pop(picked))
    return out


def daily(tracks, now, n=N_DEFAULT, rng=None, sc=None):
    by = {t.key: t for t in tracks}
    sc, norm = sc if sc is not None else _scores(tracks), _normer()             # v059 (f86 R1 · R2): 점수 · 정규화 한 번씩 (결과 같음)
    fav = [t for t in tracks if sc[t.key] > 0 and _days_since(t, now) >= 3]
    fav.sort(key=lambda t: (-sc[t.key], t.key))
    red = [by[k] for k in rediscover(tracks, now, n=10 ** 9, sc=sc)]
    ta, tg = top_artists_genres(tracks, sc=sc, norm=norm)
    ta, tg = set(ta), set(tg)
    new = [t for t in tracks if t.completed == 0 and t.skipped == 0
           and (norm(t.artist) in ta or norm(t.genre) in tg)]
    new.sort(key=lambda t: (-t.added_at, t.key))
    if rng is not None:
        for g in (fav, red, new):
            rng.shuffle(g)
    quota = [("fav", fav, round(n * 0.5)), ("red", red, round(n * 0.3)), ("new", new, n)]
    out, seen = [], set()
    for _, group, q in quota:
        cnt = 0
        for t in group:
            if len(out) >= n or cnt >= q:
                break
            if t.key not in seen:
                out.append(t.key)
                seen.add(t.key)
                cnt += 1
    # 모자라면 선호 → 나머지 점수 순으로 채움
    rest = sorted(tracks, key=lambda t: (-sc[t.key], t.key))
    for t in fav + rest:
        if len(out) >= n:
            break
        if t.key not in seen:
            out.append(t.key)
            seen.add(t.key)
    return diversify(out, lambda k: by[k].artist)


def similarity(seed: TrackStat, t: TrackStat, co: dict) -> int:
    s = 0
    if _norm(seed.artist) and _norm(seed.artist) == _norm(t.artist):
        s += 3
    if _norm(seed.album) and _norm(seed.album) == _norm(t.album) and _norm(seed.artist) == _norm(t.artist):
        s += 2
    if _norm(seed.genre) and _norm(seed.genre) == _norm(t.genre):
        s += 2
    if seed.folder and seed.folder == t.folder:
        s += 1
    c = co.get((seed.key, t.key), 0) + co.get((t.key, seed.key), 0)
    s += min(3, c)
    return s


def similar(tracks, seed_key, co=None, recent=(), n=N_DEFAULT, rng=None, sc=None):
    """co: {(a, b): 같이 들은 횟수}, recent: 최근 1시간 재생 key (제외)"""
    co = co or {}
    by = {t.key: t for t in tracks}
    seed = by.get(seed_key)
    if seed is None:
        return []
    recent = set(recent)
    cand = []
    norm = _normer()                                  # v059 (f86 R3): similarity() 와 같은 규칙, 기준 곡 값은 한 번만
    sa, sal, sg, sf, sk = norm(seed.artist), norm(seed.album), norm(seed.genre), seed.folder, seed.key
    cg = co.get
    for t in tracks:
        k = t.key
        if k == seed_key or k in recent:
            continue
        ta = norm(t.artist)
        s = 0
        if sa and sa == ta:
            s += 3
        if sal and sal == norm(t.album) and sa == ta:
            s += 2
        if sg and sg == norm(t.genre):
            s += 2
        if sf and sf == t.folder:
            s += 1
        s += min(3, cg((sk, k), 0) + cg((k, sk), 0))
        if s > 0:
            cand.append((s, score(t) if sc is None else sc[k], k))
    cand.sort(key=lambda x: (-x[0], -x[1], x[2]))
    top = cand[:50]
    if rng is None:
        keys = [k for _, _, k in top[:n]]
    else:                                   # 유사도 가중 무작위
        pool = list(top)
        keys = []
        while pool and len(keys) < n:
            w = [max(0.1, s) for s, _, _ in pool]
            i = rng.choices(range(len(pool)), weights=w)[0]
            keys.append(pool.pop(i)[2])
    return [seed_key] + diversify(keys, lambda k: by[k].artist)


def mood(tracks, name, n=N_DEFAULT, rng=None, sc=None):
    label, genres = MOODS.get(name, (name, ()))
    tagged = [t for t in tracks if name in t.tags or label in t.tags]
    if tagged:
        pool = tagged
    else:
        hit = {}                                      # v059 (f86 R1): 장르 글자마다 한 번 (전: 곡마다 장르 수만큼 _norm — 2만 곡 × 4 상황 = 75만 번)
        pool = []
        for t in tracks:
            h = hit.get(t.genre)
            if h is None:
                g = _norm(t.genre)
                h = hit[t.genre] = any(x in g for x in genres)
            if h:
                pool.append(t)
    pool = sorted(pool, key=(lambda t: (-score(t), t.key)) if sc is None else (lambda t: (-sc[t.key], t.key)))
    if rng is not None:
        rng.shuffle(pool)
    by = {t.key: t for t in pool[:n]}                 # v059: 고른 곡만 (전: 전체 곡 dict — 가수 찾기는 고른 곡에서만)
    return diversify([t.key for t in pool[:n]], lambda k: by[k].artist)


def build_home(tracks, now, co=None, last_key=None, recent=(), rng=None):
    """추천 홈 카드 목록 [(id, 제목, [keys])] — 비어 있는 카드는 뺌
    v059 (f86 R2): 선호 점수는 여기서 한 번 계산해 카드 9개가 같이 씀 (전: 카드마다 다시 — 2만 곡이면 15만 번). 결과 같음"""
    sc = _scores(tracks)
    cards = [("daily", MIX_TITLES["daily"], daily(tracks, now, rng=rng, sc=sc)),
             ("favorites", MIX_TITLES["favorites"], favorites(tracks, sc=sc)),
             ("rediscover", MIX_TITLES["rediscover"], rediscover(tracks, now, sc=sc)),
             ("recent", MIX_TITLES["recent"], recent_added(tracks))]
    if last_key:
        by = {t.key: t for t in tracks}
        if last_key in by:
            cards.insert(1, ("similar", "비슷한 곡 라디오 (마지막 재생 곡)", similar(tracks, last_key, co, recent, rng=rng, sc=sc)))
    for m, (label, _) in MOODS.items():
        cards.append((f"mood:{m}", f"상황 믹스 · {label}", mood(tracks, m, rng=rng, sc=sc)))
    return [c for c in cards if c[2]]


# ---------------------------------------------------------------- ReplayGain (C1)
def parse_gain(s) -> float | None:
    """'-6.52 dB' / '+1.2' → dB (float). 잘못되면 None"""
    if s is None:
        return None
    txt = str(s).strip().lower().replace("db", "").replace(",", ".").replace("−", "-").strip()
    try:
        return float(txt)
    except ValueError:
        return None


def gain_factor(gain_db, peak=None, preamp_db=0.0) -> float:
    """선형 배율 (1.0 = 그대로). peak 가 있으면 클리핑 방지 (배율 ≤ 1/peak). 범위 0.05 ~ 4.0"""
    if gain_db is None:
        return 1.0
    f = 10 ** ((gain_db + preamp_db) / 20.0)
    if peak and peak > 0:
        f = min(f, 1.0 / peak)
    return max(0.05, min(4.0, f))
