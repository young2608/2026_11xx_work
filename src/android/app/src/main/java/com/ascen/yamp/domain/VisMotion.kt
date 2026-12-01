package com.ascen.yamp.domain

import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow

/**
 * 비주얼라이저 움직임 강화 (vr0.1.0.042, f71 · f72) — PC yamp/domain/vis_motion.py 와 같은 계산 (testdata/vis_motion_cases.txt)
 *   원인: 레벨 차트 바닥 -60 dB 고정(음악은 높이 77~90 % 에 몰림) · 파형 = 구간 최대 / 곡 최대(압축 음원 = 벽돌) ·
 *         스펙트럼 고정 기준 · 느린 내림 → 비주얼라이저 블럭의 그래프가 거의 안 움직여 보였음
 *   M1 레벨 적응 범위 · M2 파형 대비(분위수 + 감마) · M3 밴드 강조(장기 평균 빼기) + 자동 이득 + 빠른 반응
 *   움직임 강도: normal(예전과 비슷) · strong · max(기본 — "최대한 보이게")
 */
object VisMotion {
    val MOTIONS = listOf("normal", "strong", "max")
    const val DEFAULT = "max"
    val MOTION_NAMES = mapOf("normal" to "보통", "strong" to "강하게", "max" to "최대")

    class Params(val emph: Double, val agc: Boolean, val attack: Double, val release: Double, val gravity: Double,
                 val minSpanDb: Double, val gamma: Double)

    private val TABLE = mapOf(
        "normal" to Params(0.0, false, 0.05, 0.35, 2.5, 30.0, 1.0),
        "strong" to Params(0.60, true, 0.03, 0.15, 4.0, 12.0, 1.6),
        "max" to Params(0.85, true, 0.02, 0.10, 6.0, 8.0, 2.0),
    )
    // v043 (f74 · f75): '움직임' = 크기만, 시간은 '속도' (PC vis_motion._SPEED 와 같음)
    val SPEEDS = listOf("slow", "normal", "fast")
    const val DEFAULT_SPEED = "normal"
    val SPEED_NAMES = mapOf("slow" to "조금 느림", "normal" to "보통", "fast" to "빠름")

    /** 오름 τ · 내림 τ · 꼭대기 머묾 · 중력 · 레벨 다듬기 τ · 시크바 맥동 다듬기 τ · 자동 이득 내려가는 τ */
    class SpeedParams(val attack: Double, val release: Double, val hold: Double, val gravity: Double,
                      val levelTau: Double, val pulseTau: Double, val agcDecay: Double)

    private val SPEED_TABLE = mapOf(
        "slow" to SpeedParams(0.08, 0.50, 0.7, 1.8, 0.20, 0.25, 5.0),
        "normal" to SpeedParams(0.04, 0.25, 0.5, 3.0, 0.08, 0.12, 3.0),
        "fast" to SpeedParams(0.02, 0.10, 0.4, 6.0, 0.0, 0.0, 2.0),
    )

    fun parseSpeed(s: String?): String = if (s != null && s in SPEEDS) s else DEFAULT_SPEED
    fun speedParams(s: String?): SpeedParams = SPEED_TABLE.getValue(parseSpeed(s))
    fun speedHint(s: String?): String {
        val p = speedParams(s)
        fun g(x: Double) = if (x == x.toLong().toDouble()) x.toLong().toString() else x.toString()
        return "속도 ${SPEED_NAMES[parseSpeed(s)]} — 오를 때 ${g(p.attack)}초 · 내려올 때 ${g(p.release)}초"
    }

    const val ENH_MEAN_S = 4.0
    const val AGC_DECAY_S = 3.0
    const val AGC_TOP = 0.92
    const val AGC_MIN_REF = 0.08
    const val RANGE_UP_S = 0.3
    const val RANGE_DOWN_S = 2.0
    const val DB_FLOOR = -60.0

    fun parse(m: String?): String = if (m != null && m in MOTIONS) m else DEFAULT
    fun params(m: String?): Params = TABLE.getValue(parse(m))

    fun k(dt: Double, tau: Double): Double = if (tau > 0) 1.0 - exp(-max(0.0, dt) / tau) else 1.0

    /** 정렬 후 위치 round(q × (n-1)) (PC 와 같은 단순 분위수, .5 → 올림) */
    fun percentile(vals: DoubleArray, n: Int = vals.size, q: Double): Double {
        if (n <= 0) return 0.0
        val s = vals.copyOf(n)
        s.sort()
        return s[floor(q * (n - 1) + 0.5).toInt()]
    }

    /** M1: 레벨 차트 목표 범위 (lo, hi) dB */
    fun rangeTarget(rmsDbs: DoubleArray, rn: Int, peakDbs: DoubleArray, pn: Int, minSpan: Double): DoubleArray {
        if (rn <= 0) return doubleArrayOf(DB_FLOOR, 0.0)
        var hi = 0.0
        if (pn > 0) {
            var m = peakDbs[0]
            for (i in 1 until pn) m = max(m, peakDbs[i])
            hi = min(0.0, m + 1.0)
        }
        var lo = percentile(rmsDbs, rn, 0.05) - 1.0
        lo = min(lo, hi - minSpan)
        lo = max(DB_FLOOR, lo)
        if (hi - lo < minSpan) {
            hi = min(0.0, lo + minSpan)
            lo = max(DB_FLOOR, hi - minSpan)
        }
        return doubleArrayOf(lo, hi)
    }

    fun rangeFrac(db: Double, lo: Double, hi: Double): Double = ((db - lo) / max(1e-6, hi - lo)).coerceIn(0.0, 1.0)

    /** 적응 범위 안 눈금 dB (위 → 아래): 폭 ≤ 15 → 3 dB, ≤ 30 → 6, 그 밖 12 */
    fun rangeGrid(lo: Double, hi: Double): IntArray {
        val span = hi - lo
        val step = if (span <= 15) 3 else if (span <= 30) 6 else 12
        val out = ArrayList<Int>()
        var d = floor(hi / step).toInt() * step
        while (d > lo + 0.5) {
            if (d < hi - 0.5) out.add(d)
            d -= step
        }
        return out.toIntArray()
    }

    /** M2: 곡 파형 대비 — p10 → floor, p99 → 1, 감마. 0(무음)은 0 그대로 · 분위수에서 뺌 */
    fun waveContrast(vals: FloatArray, gamma: Double, floorV: Double = 0.12): FloatArray {
        val n = vals.size
        if (n == 0) return FloatArray(0)
        val pos = DoubleArray(n)
        var pn = 0
        for (x in vals) if (x > 0f) pos[pn++] = x.toDouble()
        if (pn == 0) return FloatArray(n)
        val lo = percentile(pos, pn, 0.10)
        val hi = percentile(pos, pn, 0.99)
        if (hi - lo < 1e-4) return FloatArray(n) { if (vals[it] <= 0f) 0f else 0.6f }
        return FloatArray(n) { i ->
            val x = max(0.0, vals[i].toDouble())
            if (x <= 0.0) 0f else {
                val t = ((x - lo) / (hi - lo)).coerceIn(0.0, 1.0)
                (floorV + (1.0 - floorV) * t.pow(gamma)).toFloat()
            }
        }
    }

    /** M5 움직임 지표: 연속 프레임 사이 평균 절대 변화 */
    fun motionScore(frames: List<FloatArray>): Double {
        if (frames.size < 2) return 0.0
        var tot = 0.0
        var cnt = 0
        for (f in 1 until frames.size) {
            val a = frames[f - 1]
            val b = frames[f]
            for (i in 0 until min(a.size, b.size)) { tot += kotlin.math.abs(b[i].toDouble() - a[i].toDouble()); cnt++ }
        }
        return if (cnt > 0) tot / cnt else 0.0
    }

    // ---- V1 (f72): 비주얼라이저 블럭 형태 줄 — 모드별 세부 모양 (첫 값 = 기본)
    val SUB_STYLES = mapOf(
        VisMath.MODE_BARS to listOf("round", "led", "mirror", "reflex"),
        VisMath.MODE_WAVE to listOf("fill", "curve"),
        VisMath.MODE_RADIAL to listOf("bars", "line"),
        VisMath.MODE_GRAM to listOf("theme", "fire"),
        VisMath.MODE_CHART to listOf("area", "line"),
    )
    val SUB_NAMES = mapOf("round" to "둥근", "led" to "LED", "mirror" to "미러", "reflex" to "반사", "curve" to "곡선",
        "fill" to "채움", "bars" to "막대", "line" to "선", "fire" to "불꽃", "theme" to "테마색", "area" to "면")
    val MODE_NAMES = mapOf(VisMath.MODE_BARS to "스펙트럼", VisMath.MODE_WAVE to "웨이브", VisMath.MODE_RADIAL to "원형",
        VisMath.MODE_GRAM to "스펙트로그램", VisMath.MODE_CHART to "레벨")
    val MODE_HINTS = mapOf(
        VisMath.MODE_BARS to "스펙트럼 — 낮은 소리 ← → 높은 소리",
        VisMath.MODE_WAVE to "웨이브 — 스펙트럼을 위아래 대칭 곡선으로",
        VisMath.MODE_RADIAL to "원형 — 12시 = 낮은 소리, 둘레를 따라 높은 소리",
        VisMath.MODE_GRAM to "스펙트로그램 — 오른쪽 = 지금, 위 = 높은 소리, 밝을수록 큼",
        VisMath.MODE_CHART to "레벨 — 최근 10초 소리 크기 (화면 범위 자동)",
    )
    private val SUB_MODES = listOf(VisMath.MODE_WAVE, VisMath.MODE_RADIAL, VisMath.MODE_GRAM, VisMath.MODE_CHART)

    /** 'wave:curve,radial:line' → {모드: 모양} (스펙트럼 제외 — vis_bar_style 따로) */
    fun parseSubStyles(s: String?): Map<String, String> {
        val out = LinkedHashMap<String, String>()
        for (m in SUB_MODES) out[m] = SUB_STYLES.getValue(m)[0]
        for (part in (s ?: "").split(",")) {
            val i = part.indexOf(':')
            if (i < 0) continue
            val m = part.substring(0, i).trim()
            val v = part.substring(i + 1).trim()
            if (m in out && v in SUB_STYLES.getValue(m)) out[m] = v
        }
        return out
    }

    fun formatSubStyles(d: Map<String, String>): String = SUB_MODES.filter { it in d }.joinToString(",") { "$it:${d[it]}" }
}

/** M3: 밴드 0..1 → 변화가 잘 보이게 (장기 평균 빼기 + 자동 이득). 결과는 out 에 (메모리 재사용) */
class BandEnhancer(val n: Int) {
    val mean = DoubleArray(n)
    var ref = VisMotion.AGC_MIN_REF
        private set
    private var first = true
    private val tmp = DoubleArray(n)

    fun process(lv: FloatArray, dt: Double, motion: String?, out: FloatArray = FloatArray(n),
                speed: String? = VisMotion.DEFAULT_SPEED): FloatArray {
        val p = VisMotion.params(motion)
        val km = if (first) 1.0 else VisMotion.k(dt, VisMotion.ENH_MEAN_S)
        first = false
        var top = 0.0
        for (i in 0 until n) {
            val v = if (i < lv.size) lv[i].toDouble() else 0.0
            mean[i] += (v - mean[i]) * km
            tmp[i] = max(0.0, v - p.emph * mean[i])
            if (tmp[i] > top) top = tmp[i]
        }
        if (!p.agc) {
            for (i in 0 until n) out[i] = min(1.0, tmp[i]).toFloat()
            return out
        }
        ref = if (top > ref) top else max(VisMotion.AGC_MIN_REF, ref + (top - ref) * VisMotion.k(dt, VisMotion.speedParams(speed).agcDecay))
        val g = VisMotion.AGC_TOP / ref
        for (i in 0 until n) out[i] = min(1.0, tmp[i] * g).toFloat()
        return out
    }

    fun reset() {
        mean.fill(0.0); ref = VisMotion.AGC_MIN_REF; first = true
    }
}

/** v043 (f75): 값 다듬기 (지수 평균, τ = 0 이면 원값) — 레벨 차트 · 시크바 맥동 (PC LevelSmoother 와 같음) */
class LevelSmoother {
    var v = 0.0
        private set
    private var first = true

    fun step(x: Double, dt: Double, tau: Double): Double {
        if (first || tau <= 0) { v = x; first = false } else v += (x - v) * VisMotion.k(dt, tau)
        return v
    }

    fun reset() { v = 0.0; first = true }
}

/** M1: 레벨 차트 화면 범위 — 넓어질 땐 빠르게(0.3 s), 좁아질 땐 천천히(2 s) */
class AdaptiveRange {
    var lo = VisMotion.DB_FLOOR
        private set
    var hi = 0.0
        private set
    private var first = true

    fun update(rmsDbs: DoubleArray, rn: Int, peakDbs: DoubleArray, pn: Int, dt: Double, motion: String?) {
        val t = VisMotion.rangeTarget(rmsDbs, rn, peakDbs, pn, VisMotion.params(motion).minSpanDb)
        if (first) { lo = t[0]; hi = t[1]; first = false; return }
        hi += (t[1] - hi) * VisMotion.k(dt, if (t[1] > hi) VisMotion.RANGE_UP_S else VisMotion.RANGE_DOWN_S)
        lo += (t[0] - lo) * VisMotion.k(dt, if (t[0] < lo) VisMotion.RANGE_UP_S else VisMotion.RANGE_DOWN_S)
    }

    fun frac(db: Double): Float = VisMotion.rangeFrac(db, lo, hi).toFloat()
    fun reset() { lo = VisMotion.DB_FLOOR; hi = 0.0; first = true }
}
