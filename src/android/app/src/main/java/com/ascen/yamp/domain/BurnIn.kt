package com.ascen.yamp.domain

/**
 * 화면 번인(잔상) 방지 계산 (vr0.1.0.065, f90 — 순수 Kotlin · JVM 테스트 대상)
 *
 * 가사 탭(화면 꺼짐 방지 켬) · 가사 전체 화면은 재생하는 동안 화면을 계속 켜 둠 → 같은 글자 · 버튼 · 막대가
 * 몇 시간씩 같은 자리에 있으면 OLED 화면에 자국이 남을 수 있음. 화면이 켜져 있는 동안만:
 *   - shift (화면 움직임)  : 설정 시간마다 화면 전체를 몇 dp 옮김 (9 자리를 돌아가며, 1.5초에 걸쳐 부드럽게)
 *   - blink (깜빡임)       : 설정 시간마다 화면을 잠깐(1.2초) 검게 — 켜진 픽셀을 쉬게 함 (터치는 그대로 통과)
 *   - both                 : 둘 다 · off = 끔
 * 기본 = shift · 3분 (눈에 거의 띄지 않음). 깜빡임은 눈에 보이므로 사용자가 고를 때만.
 */
object BurnIn {
    val MODES = listOf("off", "shift", "blink", "both")
    val MODE_LABELS = mapOf("off" to "끔", "shift" to "화면 움직임", "blink" to "깜빡임", "both" to "움직임 + 깜빡임")
    val INTERVALS_MIN = listOf(1, 3, 5, 10, 30)
    const val DEFAULT_MODE = "shift"
    const val DEFAULT_INTERVAL_MIN = 3
    const val SHIFT_DP = 4                 // 최대 이동 (가로 · 세로 각각 ±4dp)
    const val SHIFT_ANIM_MS = 1500         // 옮길 때 걸리는 시간 (갑자기 튀지 않게)
    const val BLINK_MS = 1200L             // 깜빡임 길이 (어두워짐 300 · 유지 600 · 밝아짐 300)
    const val FADE_MS = 300L
    const val BLINK_ALPHA = 0.92f          // 검은 덮개 최대 진하기
    const val TICK_MS = 40L                // 깜빡이는 동안 갱신 간격 (25 fps)

    /** 단위 칸 (중앙에서 시작해 시계 방향 8 자리) × SHIFT_DP */
    private val PATTERN = listOf(0 to 0, 1 to 0, 1 to 1, 0 to 1, -1 to 1, -1 to 0, -1 to -1, 0 to -1, 1 to -1)

    fun parseMode(s: String?): String = s?.trim()?.lowercase()?.takeIf { it in MODES } ?: DEFAULT_MODE
    fun parseInterval(min: Int): Int = min.coerceIn(1, 60)
    fun intervalMs(min: Int): Long = parseInterval(min) * 60_000L
    fun shifts(mode: String): Boolean = mode == "shift" || mode == "both"
    fun blinks(mode: String): Boolean = mode == "blink" || mode == "both"

    /** 지난 시간 → 몇 번째 구간 (0 = 처음 구간, 아직 안 움직임) */
    fun step(elapsedMs: Long, intervalMs: Long): Long = if (elapsedMs <= 0 || intervalMs <= 0) 0 else elapsedMs / intervalMs

    /** 구간 번호 → (dx, dy) dp. 9 자리를 돌아감 — 평균 위치 = 가운데 (한쪽으로 쏠리지 않음) */
    fun shiftAt(step: Long, maxDp: Int = SHIFT_DP): Pair<Int, Int> {
        val (x, y) = PATTERN[(((step % PATTERN.size) + PATTERN.size) % PATTERN.size).toInt()]
        return x * maxDp to y * maxDp
    }

    /** 깜빡임 덮개 진하기 0..BLINK_ALPHA — 각 구간이 시작될 때 BLINK_MS 동안 (처음 구간 시작 = 화면을 켠 순간은 깜빡이지 않음) */
    fun blinkAlpha(elapsedMs: Long, intervalMs: Long, maxAlpha: Float = BLINK_ALPHA): Float {
        if (intervalMs <= BLINK_MS || elapsedMs < intervalMs) return 0f
        val t = elapsedMs % intervalMs
        return when {
            t < FADE_MS -> maxAlpha * t / FADE_MS
            t < BLINK_MS - FADE_MS -> maxAlpha
            t < BLINK_MS -> maxAlpha * (BLINK_MS - t) / FADE_MS
            else -> 0f
        }
    }

    /** 다음 갱신까지 기다릴 시간 — 깜빡이는 동안만 TICK_MS, 그 밖에는 다음 구간 시작까지 (배터리 · CPU 거의 0) */
    fun nextDelayMs(elapsedMs: Long, intervalMs: Long, blink: Boolean): Long {
        if (intervalMs <= 0) return 60_000L
        val t = elapsedMs.coerceAtLeast(0) % intervalMs
        if (blink && elapsedMs >= intervalMs && t < BLINK_MS) return TICK_MS
        return (intervalMs - t).coerceAtLeast(TICK_MS)
    }
}
