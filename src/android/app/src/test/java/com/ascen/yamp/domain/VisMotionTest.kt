package com.ascen.yamp.domain

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.math.PI
import kotlin.math.sin

/**
 * vr0.1.0.042 (f71 · f72) 비주얼라이저 움직임 강화 — PC tests/test_v042_motion_blocks.py 와 같은 공용 벡터
 * (00__build/src/testdata/vis_motion_cases.txt, pc/tests/gen_vis_motion.py 가 만듦)
 */
class VisMotionTest {
    private fun find(name: String): File {
        System.getProperty("yamp.testdata")?.let { p -> File(p, name).takeIf { it.exists() }?.let { return it } }
        var d: File? = File("").absoluteFile
        while (d != null) {
            val f = File(d, "testdata/$name")
            if (f.exists()) return f
            d = d.parentFile
        }
        error("testdata/$name 를 찾을 수 없음 (cwd=${File("").absolutePath})")
    }

    private fun rows(kind: String): List<List<String>> = find("vis_motion_cases.txt").readLines(Charsets.UTF_8)
        .filter { it.startsWith("$kind ") }.map { it.substring(kind.length + 1).split("|") }

    private fun floats(s: String) = s.split(",").filter { it.isNotEmpty() }.map { it.toDouble() }

    @Test fun enhancer() {
        val r = rows("ENH")
        assertEquals(3, r.size)
        for ((motion, dt, frames, want) in r) {
            val e = BandEnhancer(4)
            var out = FloatArray(4)
            for (f in frames.split(";")) out = e.process(floats(f).map { it.toFloat() }.toFloatArray(), dt.toDouble(), motion)
            val w = floats(want)
            for (i in 0 until 4) assertEquals("$motion $i", w[i], out[i].toDouble(), 1e-5)
        }
    }

    @Test fun rangeGridContrast() {
        for ((span, rms, pk, lo, hi) in rows("RANGE")) {
            val a = floats(rms).toDoubleArray()
            val b = floats(pk).toDoubleArray()
            val t = VisMotion.rangeTarget(a, a.size, b, b.size, span.toDouble())
            assertEquals(lo.toDouble(), t[0], 1e-6)
            assertEquals(hi.toDouble(), t[1], 1e-6)
        }
        for ((lo, hi, want) in rows("GRID")) {
            assertArrayEquals(want.split(",").filter { it.isNotEmpty() }.map { it.toInt() }.toIntArray(),
                VisMotion.rangeGrid(lo.toDouble(), hi.toDouble()))
        }
        for ((g, vals, want) in rows("CONTRAST")) {
            val out = VisMotion.waveContrast(floats(vals).map { it.toFloat() }.toFloatArray(), g.toDouble())
            val w = floats(want)
            for (i in w.indices) assertEquals(w[i], out[i].toDouble(), 1e-5)
        }
    }

    /** v043 (f75): 박자 2 Hz + 잔떨림 11 Hz (PC gen_vis_motion.loud_frames 와 같음) → 강조 → BandSmoother(속도) */
    private fun frames(motion: String, speed: String, n: Int): List<FloatArray> {
        val e = BandEnhancer(8)
        val sm = BandSmoother(8)
        sm.setSpeed(speed)
        val out = ArrayList<FloatArray>()
        for (k in 0 until n) {
            val t = k / 30.0
            val lv = FloatArray(8) { b -> (0.83 + 0.05 * sin(2 * PI * 2.0 * t + b * 0.7) + 0.03 * sin(2 * PI * 11.0 * t + b * 1.3)).toFloat() }
            sm.setTarget(e.process(lv, 1 / 30.0, motion, speed = speed))
            sm.step(1 / 30.0)
            out.add(sm.v.copyOf())
        }
        return out.subList(30, out.size)
    }

    @Test fun pipelineMotionAndSpeed() {
        for ((motion, speed, n, score, swing) in rows("PIPE")) {
            val f = frames(motion, speed, n.toInt())
            assertEquals("$motion $speed", score.toDouble(), VisMotion.motionScore(f), 2e-4)
            val v = f.map { it[0] }
            assertEquals("$motion $speed swing", swing.toDouble(), (v.max() - v.min()).toDouble(), 2e-4)
        }
        val fast = VisMotion.motionScore(frames("max", "fast", 120))
        val norm = VisMotion.motionScore(frames("max", "normal", 120))
        assertTrue(norm <= 0.6 * fast)
    }

    @Test fun speedTableAndSmoother() {
        val r = rows("SPEED")
        assertEquals(VisMotion.SPEEDS, r.map { it[0] })
        for (row in r) {
            val p = VisMotion.speedParams(row[0])
            val got = listOf(p.attack, p.release, p.hold, p.gravity, p.levelTau, p.pulseTau, p.agcDecay)
            for (i in got.indices) assertEquals(row[0], row[i + 1].toDouble(), got[i], 1e-9)
        }
        for ((tau, dt, xs, want) in rows("LSM")) {
            val sm = LevelSmoother()
            val out = floats(xs).map { sm.step(it, dt.toDouble(), tau.toDouble()) }
            val w = floats(want)
            for (i in w.indices) assertEquals(w[i], out[i], 1e-6)
        }
        val b = BandSmoother(2)
        b.setSpeed("slow")
        assertEquals(0.7, b.hold, 0.0)
        assertEquals(0.50, b.release, 0.0)
    }

    @Test fun subStylesAndMotionParams() {
        val d = VisMotion.parseSubStyles("wave:curve,radial:line,gram:zzz,x:y")
        assertEquals(mapOf("wave" to "curve", "radial" to "line", "gram" to "theme", "chart" to "area"), d)
        assertEquals(d, VisMotion.parseSubStyles(VisMotion.formatSubStyles(d)))
        assertEquals("max", VisMotion.parse(null))
        val s = BandSmoother(2)
        assertEquals(0.35, s.release, 0.0)
        s.setMotion("max")
        assertEquals(0.10, s.release, 0.0)
    }

    @Test fun adaptiveRangeSpreadsMusic() {
        val rms = DoubleArray(300) { -9.5 + 1.5 * sin(it / 5.0) }
        val pk = DoubleArray(300) { rms[it] + 6 }
        val r = AdaptiveRange()
        repeat(20) { r.update(rms, 300, pk, 300, 0.2, "max") }
        assertTrue(r.frac(-8.0) - r.frac(-11.0) > 0.25f)
    }
}
