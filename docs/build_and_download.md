# yMp3Player 빌드 · 바이너리 다운로드 가이드 (vr0.1.0.059~, f86)

PC(Windows exe) · Android(apk) · iPhone(ipa) 바이너리를 **만드는 방법**과 **받는(다운로드 · 설치) 방법**을 한 문서로 정리했습니다.
처음이면 No.1 → No.2 → No.3 순서대로, 이미 환경이 있으면 No.2 (빌드) · No.4 (받기) 만 보면 됩니다.

```
                        ┌────────────── 00__build ──────────────┐
  build_all.cmd  ─────▶ │ build.sh all                          │
  (더블클릭)            │  ① clean                              │
                        │  ② exe  : PyInstaller + --selftest    │──▶ dist\yMp3Player_<ver>\yMp3Player_<ver>.exe
                        │  ③ apk  : Gradle release + apk 검사   │──▶ dist\yMp3Player_<ver>.apk
                        │  ④ ios  : GitHub Actions(macOS) ──────┼──▶ dist\yMp3Player_<ver>_ios_unsigned.ipa
                        │  ⑤ release zip                        │──▶ dist\yMp3Player_<ver>_release.zip
                        └───────────────────────────────────────┘     (= win64.zip + apk + ipa)
                                     │
                                     └──▶ dist\build_all_<날짜_시각>.log  (오류 시 이 파일 하나만 보내기)
```

---

## No.1 준비 (처음 한 번)

### No.1.1 공통 — MSYS2 UCRT64
| 순서 | 할 일 | 확인 |
|---|---|---|
| 1 | https://www.msys2.org 에서 MSYS2 설치 (기본 경로 `C:\msys64`) | 다른 경로면 `set MSYS2_ROOT=D:\msys64` |
| 2 | 시작 메뉴 → **MSYS2 UCRT64** 터미널 열기 | 프롬프트에 `UCRT64` 표시 |
| 3 | `pacman -Syu` (창이 닫히면 다시 열고 한 번 더) | 패키지 전체 업데이트 |
| 4 | `cd /d/…/00__build` → `./build.sh deps` | PyQt6 · QtMultimedia · numpy · mutagen · pytest · PyInstaller 설치 + Qt 점검(doctor) |
| 5 | (선택) `./build.sh deps mpv` | libmpv 동봉 → 사운드 탭 EQ · 음정 · 갭리스 |

> `./build.sh doctor` 가 **OK** 를 출력하면 PC 빌드 준비 끝. `DLL load failed while importing QtMultimedia` 가 나오면 패키지 일부만 업데이트된 상태 → 3번 `pacman -Syu` 후 다시.

### No.1.2 Android (apk)
| 항목 | 방법 | build.sh 가 찾는 위치 |
|---|---|---|
| JDK 17 이상 | Android Studio 설치 (내장 jbr 사용) | `JAVA_HOME` → Android Studio `jbr` 자동 탐지 |
| Android SDK | Android Studio → SDK Manager (Android 15 / API 35 Platform, Build-Tools) | `ANDROID_HOME` → `%LOCALAPPDATA%\Android\Sdk` |
| 확인 | `./build.sh deps` 끝부분 `JDK : …` `SDK : …` 두 줄 | 없으면 apk 단계만 실패 (exe 는 그대로 빌드) |

### No.1.3 iPhone (ipa, 선택)
Windows 에서는 Xcode 가 없어 **GitHub Actions 의 macOS** 가 대신 빌드합니다. 자세한 내용 = `docs/ios_setup.md`.
1. `pacman -S --needed git mingw-w64-ucrt-x86_64-github-cli` → `gh auth login` (한 번)
2. `00__build\ios.cfg` 에 `GH_REPO=<계정>/<저장소>` · `GH_BRANCH=ymp3player` · `IOS_PUSH=1` · `IOS_IN_ALL=1`
3. `GH_REPO` 가 비어 있거나 gh 로그인 전이면 `build_all.cmd` 에서 iPhone 은 **건너뜀** (PC · Android 결과에는 영향 없음)

---

## No.2 빌드

### No.2.1 한 번에 (권장)
```
00__build\build_all.cmd          ← 탐색기에서 더블클릭 (= ./build.sh all)
```
- 창 맨 위에 **로그 파일 경로**, 이어서 진행 상황이 실시간으로 나옵니다 (30초 출력 없으면 `… 진행 중` 줄).
- 끝에 `[build_all] BUILD OK` / `BUILD FAILED rc=…` 와 단계별 소요 시간 표.
- 순서: clean → **PC 테스트(pytest) → exe → exe 자체 검사(--selftest)** → **Android 단위 테스트 → apk → apk 검사(CRC · dex · 버전 · 서명)** → (iOS) → release zip

### No.2.2 하나씩 (UCRT64 터미널 또는 `build_all.cmd <명령>`)
| 명령 | 결과물 | 비고 |
|---|---|---|
| `./build.sh exe` | `dist/yMp3Player_<ver>/yMp3Player_<ver>.exe` + `config.txt` · `log/` · `README_run.txt`, `dist/yMp3Player_<ver>_win64.zip` | 폴더형 (실행 빠름) |
| `./build.sh exe onefile` | `dist/yMp3Player_<ver>.exe` | 파일 하나 (첫 실행 시 압축 풀기 → 조금 느림) |
| `./build.sh apk` | `dist/yMp3Player_<ver>.apk` | release (`apk debug` → `_debug.apk`) |
| `./build.sh ios` | `dist/yMp3Player_<ver>_ios_unsigned.ipa` | 5~10분 (GitHub 의 Mac 빌드 시간) |
| `./build.sh test` | — | PC pytest + Android 단위 테스트만 |
| `./build.sh clean [dist]` | — | 중간물 + 현재 버전 산출물 삭제 (`dist` = dist 폴더 전체) |
| `./build.sh clean old` | — | dist 에서 **다른 버전** 산출물만 삭제 — 현재 버전 · 빌드 로그 · 다른 파일 유지 (v062) |
| `./build.sh ver` · `bump` | — | 버전 확인 · build +1 (`src/pc/yamp/version.py` 단일 소스) |
| `./build.sh run` | — | 빌드 없이 소스 실행 (`src/pc/main.py`, 메뉴바 버전 `…__dev`) |

### No.2.3 버전 · 빌드 시각 확인
- 실행 화면 메뉴바 오른쪽: `vr0.1.0.059__2026-12-01 14:30` (버전__빌드날짜 시간). exe · apk · ipa 가 같은 빌드면 시각도 같음.
- Android: 위 막대의 앱 이름 · 버전 (팁에 빌드 시각, 로그 · 오류 보고에 `vr0.1.0.059__빌드 시각`) · iPhone: 같은 `버전__빌드 시각` 형식.

### No.2.4 빌드가 실패하면
| 로그에 보이는 것 | 원인 · 조치 |
|---|---|
| `PC exe : 실패` + 테스트 `FAILED` | 테스트 실패 → exe 중단. 로그의 `FAILED tests/…` 줄 확인 |
| `DLL load failed … QtMultimedia` | MSYS2 부분 업데이트 → `pacman -Syu` → `./build.sh doctor` |
| `JDK 없음` / `Android SDK 없음` | No.1.2 설치 (apk 만 실패, exe 는 정상) |
| `iPhone : 건너뜀 (…)` | ios.cfg · gh 로그인 안내 그대로 (실패 아님) |
| 그 밖 | `dist\build_<명령>_<날짜_시각>.log` 파일 하나를 그대로 전달 |

---

## No.3 산출물 구성 (`00__build\dist\`)
| 파일 | 내용 | 용도 |
|---|---|---|
| `yMp3Player_<ver>\` | exe + Qt DLL + `config.txt` + `log\` + `README_run.txt` | PC 에서 바로 실행 |
| `yMp3Player_<ver>_win64.zip` | 위 폴더 압축 | 다른 PC 로 복사 · 배포 |
| `yMp3Player_<ver>.apk` | Android release apk (서명됨) | 휴대폰 설치 |
| `yMp3Player_<ver>_ios_unsigned.ipa` | 서명 없는 ipa | Sideloadly 로 서명 · 설치 |
| `yMp3Player_<ver>_release.zip` | win64.zip + apk (+ ipa) | **한 파일로 전체 전달** |
| `build_<명령>_<날짜_시각>.log` | 빌드 로그 (최근 30개) | 문제 확인 |

> 버전마다 exe 폴더 · zip · apk 가 쌓입니다 (한 버전 약 270 MB). 지난 버전이 필요 없으면 `build_all.cmd clean old`.
> 빌드 로그의 `exe 자체 검사` 아래에 비주얼라이저 1프레임 · **라이브러리 (20000곡) 통계 · 추천 홈 · 라디오 · 태그 캐시** 시간이 나옵니다 (v062, 이 PC 의 실제 값).

---

## No.4 바이너리 받기 · 설치

### No.4.1 PC (Windows)
1. `dist\yMp3Player_<ver>_win64.zip` (또는 release.zip 안의 win64.zip) 를 원하는 폴더에 **압축 풀기**
2. `yMp3Player_<ver>\yMp3Player_<ver>.exe` 실행 — 설치 과정 없음 (포터블)
3. 설정 = exe 옆 `config.txt`, 로그 = exe 옆 `log\`, 실행 상태 · 라이브러리 DB = `data\`
4. 버전을 올릴 때: 새 폴더에 풀고 **이전 폴더의 `config.txt` · `data\` 를 복사**하면 재생 목록 · 기록 · 설정이 그대로
   - v059 부터 `data\library.db` 에 태그 캐시 열(fmtime · fsize · dur_s)이 자동 추가 (처음 실행 때 한 번, 이전 판에서 열어도 문제 없음)
5. Windows SmartScreen "PC 보호" 창이 뜨면 **추가 정보 → 실행** (코드 서명 인증서 없는 exe)

### No.4.2 Android
| 방법 | 순서 |
|---|---|
| USB 파일 복사 | apk 를 휴대폰 `Download` 폴더로 복사 → 파일 앱에서 apk 누르기 → "출처를 알 수 없는 앱 설치" 허용 → 설치 |
| adb (개발자 옵션 · USB 디버깅 켬) | UCRT64 터미널: `"$ANDROID_HOME/platform-tools/adb" install -r dist/yMp3Player_<ver>.apk` (`-r` = 데이터 유지하며 업데이트) |
| 메신저 · 클라우드 | apk 파일을 자신에게 보내기 → 휴대폰에서 받기 → 설치 |
- 같은 서명 키로 빌드한 apk 는 **덮어쓰기 업데이트** (재생 기록 · 설정 유지). 다른 PC 에서 빌드해 서명 키가 다르면 "앱이 설치되지 않음" → 기존 앱 삭제 후 설치.
- 설정 파일: `내장 저장소/Android/data/com.ascen.yamp/files/config.txt`

### No.4.3 iPhone
1. ipa 받기 (둘 중 하나)
   - `build_all.cmd ios` → 자동으로 `dist\yMp3Player_<ver>_ios_unsigned.ipa` 다운로드 (`gh run download`)
   - GitHub 웹: 저장소 → **Actions → iOS build** → 최근 실행 → 아래 **Artifacts → ipa** 내려받기 (zip 안에 ipa)
   - 터미널로 다시 받기: `gh run list -R <계정>/<저장소> -w ios.yml -L 5` → `gh run download <run-id> -R <계정>/<저장소> -n ipa -D dist`
2. **Sideloadly** 실행 → 아이폰 USB 연결 → ipa 끌어놓기 → Apple ID 입력 → Start
3. 아이폰 설정 → 일반 → VPN 및 기기 관리 → 내 Apple ID **신뢰** · 개발자 모드 켜기 (iOS 16+)
4. 무료 Apple ID 는 **7일마다 다시 설치** (같은 방법, 데이터 유지)

### No.4.4 공유 폴더에서 받기 (개선 이력 단위)
| 폴더 | 내용 | 바이너리 만드는 법 |
|---|---|---|
| `00__build\` | 전체 소스 (최신 fNN 반영) + 빌드 스크립트 | `build_all.cmd` 더블클릭 → No.3 산출물 |
| `02__patch\fNN_…zip` | 그 fNN 에서 **바뀐 파일만** (+ fNN.md) | 이전 판 `00__build` 위에 같은 경로로 덮어쓰기 → `build_all.cmd` |
| `01__doc\` | fNN 요약 · 목차 · 이 문서 | — |
> 공유 폴더에는 소스만 올립니다 (exe · apk 는 각 PC 에서 `build_all.cmd` 로 만듦 — 빌드 시각 · 서명 키가 그 PC 기준).
