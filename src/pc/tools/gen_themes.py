# -*- coding: utf-8 -*-
"""테마 가족 만들기 (vr0.1.0.037, f65) — 라이트 주황 · 파랑 · 초록 / 다크 검정 · 회색 · 남색 × 5단계 = 30 테마

    python src/pc/tools/gen_themes.py            만들기 (아래 3 파일)
    python src/pc/tools/gen_themes.py --check    만든 파일이 지금 규칙과 같은지만 (다르면 1)

만드는 것 (손으로 고치지 않음 — 이 파일을 고치고 다시 실행):
    src/pc/yamp/ui/themes_family.py                                 PC 테마 표 (themes.py 가 SKINS 에 이어 붙임)
    src/testdata/themes.txt                                         공용 표 (PC · Android · iOS 테스트가 같은지 확인)
    src/android/app/src/main/java/com/ascen/yamp/ui/ThemeFamilies.kt Android 테마 표 (ThemeTable.THEMES 에 이어 붙임)
    (iOS ThemeTable.swift 는 gen_ios.py 가 themes.txt 에서)

만드는 규칙:
    라이트 n단계 = 기존 '라이트 n단계'(무채색 사다리, + 마다 덜 눈부시게) 바탕 · 칸 · 선에 가족 색을 조금 섞음
                   + 강조(채움 · 강조 글자 · 스펙트럼 · EQ 막대) = 가족 색 (주황 = 써니 · 파랑 = 클린 블루 · 초록 = 민트)
    다크 n단계   = 기존 '다크 n단계'(+ 마다 더 어둡게, 5 = OLED 검정) 를 검정 / 회색 / 남색 쪽으로 섞음
                   + 강조 = 검정 → 주황(나이트 써니) · 회색 → 초록 · 남색 → 하늘(다크 블루)
    그다음 대비 규칙(testdata/theme_contrast.txt)을 모두 맞을 때까지 글자 쪽 색을 조금씩 진하게(라이트) / 밝게(다크)
"""
import sys
from pathlib import Path

PC = Path(__file__).resolve().parents[1]
SRC = PC.parent
sys.path.insert(0, str(PC))

OUT_PY = PC / "yamp" / "ui" / "themes_family.py"
OUT_TXT = SRC / "testdata" / "themes.txt"
OUT_KT = SRC / "android" / "app" / "src" / "main" / "java" / "com" / "ascen" / "yamp" / "ui" / "ThemeFamilies.kt"
RULES = SRC / "testdata" / "theme_contrast.txt"

SURFACE_TOKENS = ("bg", "surface", "surface2", "nav", "line", "lcd_bg", "knob", "knob_rim", "wave_rest",
                  "graph_bg", "graph_grid", "tooltip_bg")
ACCENT_TOKENS = ("fill1", "fill2", "accent_text", "on_fill", "lcd_fg", "wave_played", "spectrum_lo", "spectrum_hi", "peak")

# 라이트: 섞는 양 (토큰 → 가족 색 비율)
LIGHT_MIX = {"bg": 0.05, "surface": 0.03, "surface2": 0.10, "nav": 0.07, "line": 0.18, "lcd_bg": 0.10, "knob": 0.10,
             "knob_rim": 0.22, "wave_rest": 0.18, "graph_bg": 0.03, "graph_grid": 0.16, "tooltip_bg": 0.02}

# 가족: (키, 이름, 어두운가, 바탕 사다리, 섞을 색, 섞는 양(다크), 강조 · EQ 막대를 가져올 테마)
FAMILIES = (
    ("light_orange", "라이트 주황", False, "light", "#FF8A00", None, "sunny"),
    ("light_blue", "라이트 파랑", False, "light", "#2F6FEB", None, "clean_blue"),
    ("light_green", "라이트 초록", False, "light", "#15965A", None, "mint"),
    ("dark_black", "다크 검정", True, "dark", "#000000", 0.40, "night_sunny"),
    ("dark_gray", "다크 회색", True, "dark", "#4A4D53", 0.30, None),
    ("dark_navy", "다크 남색", True, "dark", "#0E1C44", 0.45, "dark"),
)
# 다크 회색 강조 (초록) — 기존 테마에 어두운 초록이 없어 여기서 정함
GRAY_ACCENT = {"fill1": "#3DDC84", "fill2": "#22B36B", "accent_text": "#6EE7A8", "on_fill": "#0B0C10", "lcd_fg": "#6EE7A8",
               "wave_played": "#3DDC84", "spectrum_lo": "#22B36B", "spectrum_hi": "#A7F3C9", "peak": "#FFFFFF"}
GRAY_BANDS = ("#C8F0D8", "#A8E6C2", "#88DCAC", "#68D096", "#4BC282", "#3DDC84", "#33B26F", "#22B36B", "#1B9A5C", "#15804D", "#10663E")

# 어두운 모드 따라가기 짝 (라이트 가족 n → 다크 가족 n)
NIGHT_PAIRS = {"light_orange": "dark_black", "light_blue": "dark_navy", "light_green": "dark_gray"}


# ---------------------------------------------------------------- 색 계산 (Qt 없음)
def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(c):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(v)))) for v in c)


def mix(a, b, t):
    """a 와 b 를 t (0 = a, 1 = b) 만큼 섞음"""
    ca, cb = _rgb(a), _rgb(b)
    return _hex(tuple(x + (y - x) * t for x, y in zip(ca, cb)))


def lum(h):
    def ch(v):
        c = v / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = _rgb(h)
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b):
    x, y = lum(a), lum(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


def rules():
    out = []
    for ln in RULES.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if ln and not ln.startswith("#"):
            a, b, m = ln.split("|")
            out.append((a, b, float(m)))
    return out


def fix_contrast(tok: dict, dark: bool, rs) -> dict:
    """규칙마다 앞 토큰(글자 쪽)을 조금씩 진하게/밝게 — 모두 맞을 때까지 (on_fill 은 채움색 반대쪽으로)"""
    for _ in range(60):
        bad = [(a, b, m) for a, b, m in rs if contrast(tok[a], tok[b]) < m]
        if not bad:
            return tok
        for a, b, _m in bad:
            target = "#FFFFFF" if lum(tok[b]) < 0.18 else "#000000"
            if a not in ("on_fill",):
                target = "#FFFFFF" if dark else "#000000"
            tok[a] = mix(tok[a], target, 0.12)
    raise SystemExit(f"대비 규칙을 맞추지 못함: {bad}")


# ---------------------------------------------------------------- 가족 만들기
def build():
    from yamp.ui.themes import SKINS as BASE, TOKENS
    rs = rules()
    fam = {}
    for key, label, dark, ladder, color, dmix, src in FAMILIES:
        for n in range(1, 6):
            b0 = BASE[f"{ladder}{n}"]
            base = {t: getattr(b0, t) for t in TOKENS}
            tok = dict(base)
            if dark:
                for t in SURFACE_TOKENS:
                    tok[t] = mix(base[t], color, dmix)
            else:
                for t in SURFACE_TOKENS:
                    tok[t] = mix(base[t], color, LIGHT_MIX[t])
            acc = GRAY_ACCENT if src is None else {t: getattr(BASE[src], t) for t in ACCENT_TOKENS}
            tok.update(acc)
            tok["fill1_soft"] = mix(tok["surface"], tok["fill1"], 0.16 if dark else 0.18)
            tok["lcd_fg"] = tok["accent_text"]
            bands = list(GRAY_BANDS if src is None else BASE[src].bands)
            tok = fix_contrast(tok, dark, rs)
            name = f"{key}{n}"
            fam[name] = (label + "+" * (n - 1), dark, tok, bands)
    return fam


# ---------------------------------------------------------------- 파일 쓰기
def _py(fam) -> str:
    from yamp.ui.themes import TOKENS
    lines = ['# -*- coding: utf-8 -*-',
             '"""자동 생성 — 손으로 고치지 마세요 (src/pc/tools/gen_themes.py). v037 (f65) 테마 가족 30개',
             '라이트 주황 · 파랑 · 초록 / 다크 검정 · 회색 · 남색 × 5단계 (+ = 라이트는 덜 눈부시게 · 다크는 더 어둡게)"""',
             "",
             "FAMILIES = (" + ", ".join(f'("{k}", "{lab}", {int(d)})' for k, lab, d, *_ in FAMILIES) + ")",
             "NIGHT_PAIRS = {" + ", ".join(f'"{a}": "{b}"' for a, b in NIGHT_PAIRS.items()) + "}",
             "",
             "# 이름: (메뉴 이름, 어두운가, 토큰 → 색, EQ 막대 11색)",
             "FAMILY_SKINS = {"]
    for name, (label, dark, tok, bands) in fam.items():
        lines.append(f'    "{name}": ("{label}", {int(dark)}, {{')
        items = [f'"{t}": "{tok[t]}"' for t in TOKENS]
        for i in range(0, len(items), 6):
            lines.append("        " + ", ".join(items[i:i + 6]) + ",")
        lines.append(f'    }}, ({", ".join(chr(34) + b + chr(34) for b in bands)})),')
    lines.append("}")
    return "\n".join(lines) + "\n"


def _txt(all_skins: list) -> str:
    head = [ln for ln in OUT_TXT.read_text(encoding="utf-8").splitlines() if ln.startswith("#")]
    out = list(head)
    for name, label, dark, tok, bands in all_skins:
        out.append(f"{name}|label|{label}")
        out.append(f"{name}|dark|{1 if dark else 0}")
        out += [f"{name}|{t}|{v}" for t, v in tok.items()]
        out.append(f"{name}|bands|{','.join(bands)}")
    return "\n".join(out) + "\n"


def _kt(fam) -> str:
    from yamp.ui.themes import TOKENS
    L = ["package com.ascen.yamp.ui", "",
         "// 자동 생성 — 손으로 고치지 마세요 (src/pc/tools/gen_themes.py ← PC 테마 표). v037 (f65) 테마 가족 30개",
         "// 라이트 주황 · 파랑 · 초록 / 다크 검정 · 회색 · 남색 × 5단계 — ThemeTable.THEMES 뒤에 붙음 (ThemeTableTest 가 themes.txt 와 비교)",
         "object ThemeFamilies {",
         "    /** (키, 메뉴 이름, 어두운가) — 설정 화면 묶음 순서 */",
         "    val FAMILIES: List<Triple<String, String, Boolean>> = listOf(",
         *[f'        Triple("{k}", "{lab}", {"true" if d else "false"}),' for k, lab, d, *_ in FAMILIES],
         "    )", "",
         "    /** 어두운 모드 따라가기 짝 (라이트 가족 n → 다크 가족 n) */",
         "    val NIGHT_PAIRS: Map<String, String> = mapOf(" + ", ".join(f'"{a}" to "{b}"' for a, b in NIGHT_PAIRS.items()) + ")", "",
         "    val LIST: List<ThemeDef> = listOf("]
    for name, (label, dark, tok, bands) in fam.items():
        L.append(f'        ThemeDef("{name}", "{label}", {"true" if dark else "false"}, mapOf(')
        items = [f'"{t}" to "{tok[t]}"' for t in TOKENS]
        for i in range(0, len(items), 5):
            L.append("            " + ", ".join(items[i:i + 5]) + ",")
        L.append("        ), listOf(" + ", ".join(f'"{b}"' for b in bands) + ")),")
    L += ["    )", "}"]
    return "\n".join(L) + "\n"


def outputs():
    fam = build()
    from yamp.ui.themes import SKINS, TOKENS
    base = [(n, s.label, s.dark, {t: getattr(s, t) for t in TOKENS}, list(s.bands)) for n, s in SKINS.items() if n not in fam]
    allsk = base + [(n, lab, d, tok, b) for n, (lab, d, tok, b) in fam.items()]
    return {OUT_PY: _py(fam), OUT_TXT: _txt(allsk), OUT_KT: _kt(fam)}


def main(argv):
    outs = outputs()
    if "--check" in argv:
        stale = [p for p, text in outs.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
        for p in stale:
            print("오래됨:", p.relative_to(SRC.parent))
        return 1 if stale else 0
    for p, text in outs.items():
        if not p.exists() or p.read_text(encoding="utf-8") != text:
            p.write_text(text, encoding="utf-8", newline="\n")
            print("만듦:", p.relative_to(SRC.parent))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
