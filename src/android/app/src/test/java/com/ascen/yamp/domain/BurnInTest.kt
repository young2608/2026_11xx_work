package com.ascen.yamp.domain

import com.ascen.yamp.core.ConfigTxt
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** vr0.1.0.065 (f90) 화면 번인 방지 — 움직임 자리 · 깜빡임 덮개 · 다음 갱신 · 설정 값 */
class BurnInTest {
    private val iv = BurnIn.intervalMs(3)

    @Test fun modesAndIntervals() {
        assertEquals("shift", BurnIn.parseMode(null))
        assertEquals("both", BurnIn.parseMode(" BOTH "))
        assertEquals("shift", BurnIn.parseMode("이상한값"))
        assertEquals(180_000L, iv)
        assertEquals(60_000L, BurnIn.intervalMs(0))          // 최소 1분
        assertEquals(3_600_000L, BurnIn.intervalMs(999))     // 최대 60분
        assertTrue(BurnIn.shifts("shift") && BurnIn.shifts("both") && !BurnIn.shifts("blink") && !BurnIn.shifts("off"))
        assertTrue(BurnIn.blinks("blink") && BurnIn.blinks("both") && !BurnIn.blinks("shift") && !BurnIn.blinks("off"))
        assertEquals(BurnIn.MODES.toSet(), BurnIn.MODE_LABELS.keys)
    }

    @Test fun shiftCyclesNinePlacesAroundCenter() {
        assertEquals(0 to 0, BurnIn.shiftAt(0))
        assertEquals(0, BurnIn.step(iv - 1, iv).toInt())
        assertEquals(1, BurnIn.step(iv, iv).toInt())
        val seen = (0L until 9L).map { BurnIn.shiftAt(it) }
        assertEquals(9, seen.toSet().size)                    // 9 자리 모두 다름
        assertEquals(0, seen.sumOf { it.first })              // 평균 = 가운데 (한쪽으로 쏠리지 않음)
        assertEquals(0, seen.sumOf { it.second })
        assertTrue(seen.all { kotlin.math.abs(it.first) <= BurnIn.SHIFT_DP && kotlin.math.abs(it.second) <= BurnIn.SHIFT_DP })
        assertEquals(BurnIn.shiftAt(2), BurnIn.shiftAt(11))   // 순환
        assertEquals(BurnIn.shiftAt(8), BurnIn.shiftAt(-1))   // 음수도 안전
        assertEquals(0L, BurnIn.step(-5, iv))
    }

    @Test fun blinkAlphaShape() {
        assertEquals(0f, BurnIn.blinkAlpha(0, iv), 0f)            // 화면을 켠 순간은 깜빡이지 않음
        assertEquals(0f, BurnIn.blinkAlpha(iv - 1, iv), 0f)
        assertEquals(0f, BurnIn.blinkAlpha(iv, iv), 0f)           // 구간 시작 = 어두워지기 시작
        assertEquals(BurnIn.BLINK_ALPHA / 2, BurnIn.blinkAlpha(iv + 150, iv), 1e-4f)
        assertEquals(BurnIn.BLINK_ALPHA, BurnIn.blinkAlpha(iv + 600, iv), 0f)
        assertEquals(BurnIn.BLINK_ALPHA / 2, BurnIn.blinkAlpha(iv + 1050, iv), 1e-4f)
        assertEquals(0f, BurnIn.blinkAlpha(iv + BurnIn.BLINK_MS, iv), 0f)
        assertEquals(0f, BurnIn.blinkAlpha(iv + 5_000, iv), 0f)
        assertEquals(BurnIn.BLINK_ALPHA, BurnIn.blinkAlpha(5 * iv + 700, iv), 0f)   // 다음 구간도
        assertEquals(0f, BurnIn.blinkAlpha(5_000, 1_000), 0f)     // 간격이 깜빡임보다 짧으면 안 함
        for (t in 0L..2 * iv step 37) assertTrue(BurnIn.blinkAlpha(t, iv) in 0f..BurnIn.BLINK_ALPHA)
    }

    @Test fun nextDelaySleepsUntilNextStep() {
        assertEquals(iv, BurnIn.nextDelayMs(0, iv, blink = true))                 // 처음 = 첫 구간 끝까지 그냥 잠
        assertEquals(1_000L, BurnIn.nextDelayMs(iv - 1_000, iv, blink = false))
        assertEquals(BurnIn.TICK_MS, BurnIn.nextDelayMs(iv + 100, iv, blink = true))   // 깜빡이는 동안만 촘촘히
        assertEquals(iv - 100, BurnIn.nextDelayMs(iv + 100, iv, blink = false))       // 움직임만 = 다음 구간까지
        assertEquals(iv - 2_000, BurnIn.nextDelayMs(iv + 2_000, iv, blink = true))
        assertEquals(BurnIn.TICK_MS, BurnIn.nextDelayMs(2 * iv - 1, iv, blink = false))   // 최소 TICK_MS
        assertFalse(BurnIn.nextDelayMs(0, 0, true) <= 0)
    }

    @Test fun configKeys() {
        assertEquals("shift", ConfigTxt.DEFAULTS["burnin_mode"])
        assertEquals("3", ConfigTxt.DEFAULTS["burnin_interval_min"])
        assertEquals("blink", ConfigTxt.norm("burnin_mode", "Blink"))
        assertEquals(null, ConfigTxt.norm("burnin_mode", "flash"))
        assertEquals("60", ConfigTxt.norm("burnin_interval_min", "500"))
        assertEquals("1", ConfigTxt.norm("burnin_interval_min", "0"))
        val (v, w) = ConfigTxt.parse(ConfigTxt.DEFAULT_TEXT)
        assertTrue(w.isEmpty())
        assertEquals("shift", v["burnin_mode"])
        assertEquals("3", v["burnin_interval_min"])
    }
}
