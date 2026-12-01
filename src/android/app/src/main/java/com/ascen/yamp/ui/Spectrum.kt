package com.ascen.yamp.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.basicMarquee
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.Shadow
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.ascen.yamp.app.AppViewModel
import com.ascen.yamp.data.fmtTime
import com.ascen.yamp.domain.BandEnhancer
import com.ascen.yamp.domain.BandSmoother
import com.ascen.yamp.domain.VisMath
import com.ascen.yamp.playback.Fx
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlin.math.max

/*
 * 스펙트럼 그림 (vr0.1.0.058, f85 A1 — PlayerParts.kt 에서 나눔, 그림 · 동작 같음)
 *   VmSpectrum   레벨 구독 (이 컴포저블만 다시 구성)
 *   NeonSpectrum 막대 4모양 · 원형 (막대 · 선) · 웨이브 (면 · 곡선) — 프레임 루프 (일시정지 = 멈춤)
 */

/** 이보다 작은 레벨은 0 으로 봄 (일시정지 중 프레임 루프 멈춤) */
private const val LEVEL_EPS = 0.01f

/** v032 (f60 A3): 스펙트럼 프레임 뒤 쉬는 시간 — 60 Hz 화면 = 그대로 60fps · 90 Hz ≈ 45fps · 120 Hz = 60fps */
private const val SPECTRUM_GAP_MS = 12L

/** 스펙트럼 레벨을 여기서만 구독 (초당 20번 바뀜 → 앨범아트 카드 전체가 다시 구성되지 않게). wave = 웨이브 모양 (v026) */
@Composable
fun VmSpectrum(vm: AppViewModel, on: Boolean, modifier: Modifier = Modifier, shape: String = "round", sub: String = "") {
    val levels by vm.levels.collectAsStateWithLifecycle()
    NeonSpectrum(levels, on, modifier, LocalSkin.current, shape, vm.visMotion, sub, vm.visSpeed)
}

/**
 * 스펙트럼 막대 / 웨이브. on = false 면 그리지 않음.
 * v026 (f51): 움직임 = BandSmoother (오를 때 50 ms · 내릴 때 350 ms 곡선, 꼭대기 0.5초 머문 뒤 낙하) — 전에는 20Hz 로 오는 값을
 *   그대로 올리고 프레임마다 일정하게 깎아 너무 빨리 흔들렸음. 프레임 간격(dt) 기준이라 기기 fps 와 무관.
 *   wave = 가운데 선 위아래 대칭 부드러운 곡선 (낮은 소리 → 높은 소리), 옅은 선 = 꼭대기.
 *   모두 내려앉고 새 레벨이 없으면(일시정지 · 무음) 프레임 루프를 멈추고 새 레벨을 기다림
 */
@Composable
fun NeonSpectrum(levels: FloatArray, on: Boolean, modifier: Modifier = Modifier, s: Skin = LocalSkin.current, shape: String = "round",
                 motion: String? = null, sub: String = "", speed: String? = null) {
    val wave = shape == "wave"
    val mirrorIdx = remember { IntArray(Fx.BANDS * 2) }
    val n = Fx.BANDS
    val sm = remember { BandSmoother(n) }
    // v042 (f71 M3): motion 이 있으면 강조(장기 평균 빼기) + 자동 이득 + 빠른 반응 · null = 예전 그대로 (위젯 등)
    val enh = remember { BandEnhancer(n) }
    val enhOut = remember { FloatArray(n) }
    val mot by rememberUpdatedState(motion)
    val spd by rememberUpdatedState(speed)
    // v043 (f75): 시간 = 속도 (null = 예전 값 그대로 — 위젯 등)
    if (speed != null) sm.setSpeed(speed) else sm.setMotion("normal")
    var frame by remember { mutableLongStateOf(0L) }
    val latest by rememberUpdatedState(levels)
    val upper = remember { Path() }
    val lower = remember { Path() }
    if (on) LaunchedEffect(Unit) {
        var seen: FloatArray? = null
        var last = -1L
        var lastLv = -1L
        while (true) {
            if (sm.idle()) {
                val prev = seen
                snapshotFlow { latest }.first { a -> a !== prev && a.any { it > LEVEL_EPS } }
                last = -1L
            }
            withFrameNanos { tm ->
                val cur = latest
                if (cur !== seen) {
                    val m = mot
                    val dl = if (lastLv < 0) 0.05 else ((tm - lastLv) / 1e9).coerceIn(0.0, 0.5)
                    lastLv = tm
                    sm.setTarget(if (m != null) enh.process(cur, dl, m, enhOut, speed = spd) else cur); seen = cur
                }
                sm.step(if (last < 0) 1.0 / 60 else (tm - last) / 1e9)
                last = tm
                frame = tm
            }
            // v032 (f60 A3): 90 · 120 Hz 화면에서 화면 주사율 그대로(초당 90~120번) 다시 그리던 것 → 약 60fps 상한
            //   (값은 20Hz 로 오고 움직임은 지난 시간(dt) 기준이라 모양 · 속도는 같음. 60 Hz 화면은 그대로 60fps)
            delay(SPECTRUM_GAP_MS)
        }
    }
    // 위(peak) → spectrum_hi → 아래(spectrum_lo) — 써니 = 진주황 · 노랑 · 주황, 네온 = 분홍 · 노랑 · 초록
    val brush = remember(s) { Brush.verticalGradient(listOf(s.peak, s.spectrumHi, s.spectrumLo)) }
    val waveBrush = remember(s) { Brush.verticalGradient(listOf(s.spectrumHi, s.spectrumLo, s.spectrumHi)) }
    Canvas(modifier) {
        if (!on || frame < 0L) return@Canvas      // 프레임마다 다시 그리기 (state 읽기)
        val v = sm.v
        val pk = sm.peaks
        if (wave) {
            val mid = size.height / 2
            val amp = mid - 2f
            val curve = sub == "curve"                      // v042 (f72 V1): 곡선 = 옅은 면 + 굵은 선
            bandCurve(upper, v, size.width, mid, -amp, true)
            bandCurve(lower, v, size.width, mid, amp, true)
            drawPath(upper, waveBrush, alpha = if (curve) 0.25f else 0.85f)
            drawPath(lower, waveBrush, alpha = if (curve) 0.25f else 0.85f)
            bandCurve(upper, v, size.width, mid, -amp, false)
            bandCurve(lower, v, size.width, mid, amp, false)
            val sw = (if (curve) 2.6f else 1.6f) * density
            drawPath(upper, s.wavePlayed, style = Stroke(width = sw))
            drawPath(lower, s.wavePlayed, style = Stroke(width = sw))
            bandCurve(upper, pk, size.width, mid, -amp, false)
            bandCurve(lower, pk, size.width, mid, amp, false)
            drawPath(upper, s.peak, alpha = 0.45f, style = Stroke(width = 1f * density))
            drawPath(lower, s.peak, alpha = 0.45f, style = Stroke(width = 1f * density))
            drawLine(s.graphGrid, Offset(0f, mid), Offset(size.width, mid), 1f)
            return@Canvas
        }
        if (shape == "radial") { if (sub == "line") drawRadialLine(v, s, upper) else drawRadial(v, pk, s); return@Canvas }
        // v027 막대 모양: round(둥근) · led(LED 칸) · mirror(가운데 = 낮은 소리) · reflex(바닥 반사)
        val mirror = shape == "mirror"
        if (mirror) VisMath.mirrorOrder(n, mirrorIdx)
        val cnt = if (mirror) n * 2 else n
        val slot = size.width / cnt
        val gap = max(if (mirror) 1.5f else 2f, slot * 0.28f)
        val bw = slot - gap
        val base = if (shape == "reflex") size.height * 0.70f else size.height
        val hmax = base - 4f
        val cell = VisMath.LED_CELL * density
        val cellGap = 2f * density
        val total = max(1, ((hmax + cellGap) / (cell + cellGap)).toInt())
        for (j in 0 until cnt) {
            val i = if (mirror) mirrorIdx[j] else j
            val x = j * slot + gap / 2
            val top = max(v[i], pk[i])
            if (shape == "led") {
                val lit = VisMath.ledCells(v[i], hmax, cell, cellGap)
                val topOn = VisMath.ledCells(top, hmax, cell, cellGap)
                for (c in 0 until total) {
                    val y = size.height - (c + 1) * (cell + cellGap) + cellGap
                    when {
                        c < lit -> drawRect(brush, Offset(x, y), Size(bw, cell))
                        c == topOn - 1 && topOn > lit -> drawRect(s.peak, Offset(x, y), Size(bw, cell))
                        else -> drawRect(s.graphGrid, Offset(x, y), Size(bw, cell))
                    }
                }
                continue
            }
            val bh = (v[i] * hmax).coerceAtLeast(2f)
            drawRect(brush, Offset(x - bw * 0.15f, base - bh), Size(bw * 1.3f, bh), alpha = 0.16f)   // 빛
            drawRoundRect(brush, Offset(x, base - bh), Size(bw, bh), CornerRadius(3f, 3f), alpha = 0.92f)
            if (shape == "reflex") {
                val rh = minOf(size.height - base - 1f, bh * 0.45f)
                if (rh > 0f) drawRect(s.spectrumLo, Offset(x, base + 1f), Size(bw, rh), alpha = 0.25f)        // 반사
            }
            val py = base - top * hmax - 3f * density
            drawRect(s.peak, Offset(x, py), Size(bw, 2f * density))                                           // 꼭대기
        }
        if (shape == "reflex") drawLine(s.graphGrid, Offset(0f, base), Offset(size.width, base), 1f)
    }
}

/**
 * 원형 스펙트럼 (v027 — foobar2000 Radial · audioMotion radial · Avee): 가운데 원 둘레 2n 막대, 12시 = 낮은 소리, 좌우 대칭, 꼭대기 = 점
 */
private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawRadial(v: FloatArray, pk: FloatArray, s: Skin) {
    val n = v.size
    val cx = size.width / 2
    val cy = size.height / 2
    val side = minOf(size.width, size.height)
    val r0 = side * 0.16f
    val span = side * 0.32f - 4f
    drawCircle(s.fill1Soft, r0 - 2f, Offset(cx, cy))
    drawCircle(s.line, r0 - 2f, Offset(cx, cy), style = Stroke(width = 1f * density))
    val m = 2 * n
    val bw = max(2f, (2 * Math.PI * r0 / m * 0.55).toFloat())
    for (j in 0 until m) {
        val i = if (j < n) j else m - 1 - j
        val a = -Math.PI / 2 + 2 * Math.PI * (j + 0.5) / m
        val ca = kotlin.math.cos(a).toFloat()
        val sa = kotlin.math.sin(a).toFloat()
        val ln = max(2f, v[i] * span)
        val c = androidx.compose.ui.graphics.lerp(s.spectrumLo, s.spectrumHi, v[i].coerceIn(0f, 1f))
        drawLine(c, Offset(cx + ca * r0, cy + sa * r0), Offset(cx + ca * (r0 + ln), cy + sa * (r0 + ln)), bw, cap = StrokeCap.Round)
        val d = r0 + max(v[i], pk[i]) * span + bw
        drawCircle(s.peak, bw * 0.45f, Offset(cx + ca * d, cy + sa * d))
    }
}

/** v042 (f72 V1): 원형 '선' — 둘레 점을 이은 닫힌 모양 (옅은 면 + 굵은 선, PC vis_draw._radial_line 과 같음) */
private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawRadialLine(v: FloatArray, s: Skin, path: Path) {
    val n = v.size
    val cx = size.width / 2
    val cy = size.height / 2
    val side = minOf(size.width, size.height)
    val r0 = side * 0.16f
    val span = side * 0.32f - 4f
    drawCircle(s.fill1Soft, r0 - 2f, Offset(cx, cy))
    val m = 2 * n
    path.reset()
    for (j in 0..m) {
        val jj = j % m
        val i = if (jj < n) jj else m - 1 - jj
        val a = -Math.PI / 2 + 2 * Math.PI * (jj + 0.5) / m
        val d = r0 + max(0.02f, v[i]) * span
        val x = cx + kotlin.math.cos(a).toFloat() * d
        val y = cy + kotlin.math.sin(a).toFloat() * d
        if (j == 0) path.moveTo(x, y) else path.lineTo(x, y)
    }
    path.close()
    drawPath(path, s.spectrumHi, alpha = 0.3f)
    drawPath(path, s.spectrumLo, style = Stroke(width = 2.4f * density, join = androidx.compose.ui.graphics.StrokeJoin.Round))
}

/**
 * 웨이브 곡선 (v026): 밴드 값(0..1)을 Catmull-Rom → 3차 베지어로, 양 끝 0. amp 음수 = 위쪽.
 * fill = true → 가운데 선에서 닫힌 면, false → 곡선만. Path 재사용 (메모리 할당 없음)
 */
private fun bandCurve(path: Path, vals: FloatArray, w: Float, mid: Float, amp: Float, fill: Boolean) {
    val n = vals.size
    val cnt = n + 2
    fun vy(j: Int): Float = if (j <= 0 || j >= cnt - 1) 0f else vals[j - 1]
    fun vx(j: Int): Float = w * j.coerceIn(0, cnt - 1) / (cnt - 1)
    path.reset()
    path.moveTo(0f, mid)
    for (i in 0 until cnt - 1) {
        val c1x = vx(i) + (vx(i + 1) - vx(i - 1)) / 6
        val c1y = max(0f, vy(i) + (vy(i + 1) - vy(i - 1)) / 6)
        val c2x = vx(i + 1) - (vx(i + 2) - vx(i)) / 6
        val c2y = max(0f, vy(i + 1) - (vy(i + 2) - vy(i)) / 6)
        path.cubicTo(c1x, mid + c1y * amp, c2x, mid + c2y * amp, vx(i + 1), mid + vy(i + 1) * amp)
    }
    if (fill) path.close()
}
