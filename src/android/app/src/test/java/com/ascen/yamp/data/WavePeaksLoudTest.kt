package com.ascen.yamp.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** v042 (f71 M2): 파형 칸 평균(loud) · 캐시 v2 [피크 n][평균 n] */
class WavePeaksLoudTest {
    @Test fun loudIsMeanAndCombinedIsTwoN() {
        val w = WavePeaks(2, 2_000_000)                       // 2초, 칸 1초
        // 첫 칸: 큰 피크 1번 + 조용한 소리 / 둘째 칸: 고르게 큰 소리 → 피크는 비슷, 평균은 크게 다름
        val a = ShortArray(100) { if (it == 0) 32000 else 3000 }
        w.add16(a, a.size, 1, 0, 10_000.0)                    // 0 ~ 1초
        val b = ShortArray(100) { 30000 }
        w.add16(b, b.size, 1, 1_000_000, 10_000.0)            // 1 ~ 2초
        val p = w.normalized()
        val l = w.loud()
        assertTrue(p[0] > 0.9f && p[1] > 0.9f)
        assertEquals(1f, l[1], 1e-6f)
        assertTrue(l[0] < 0.2f)
        val c = w.combined()
        assertEquals(4, c.size)
        assertEquals(p[0], c[0], 0f)
        assertEquals(l[0], c[2], 0f)
        assertEquals(4, WavePeaks.decode(WavePeaks.encode(c)).size)
    }
}
