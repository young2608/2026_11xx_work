package com.ascen.yamp.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ascen.yamp.app.AppViewModel
import com.ascen.yamp.domain.AdaptiveRange
import com.ascen.yamp.domain.LevelHistory
import com.ascen.yamp.domain.LevelSmoother
import com.ascen.yamp.domain.VisMath
import com.ascen.yamp.domain.VisMotion
import com.ascen.yamp.playback.Fx
import kotlinx.coroutines.delay

/**
 * 비주얼라이저 블럭 (vr0.1.0.014, f26 §3.3 · D8 → v026 f51 재구성): 스펙트럼 · 웨이브 · 원형 · 스펙트로그램 · 레벨. 제목 줄 오른쪽 아이콘으로 모드
 *   v027 (f53): 원형 · 스펙트로그램 · 막대 모양 4가지
 *   v042 (f71 · f72): ① 형태 줄 (블럭 안) — 지금 형태 이름 + 세부 모양 칩 + 움직임 보통 · 강하게 · 최대
 *        ('스펙트럼을 한 번 더 누르면 막대 모양' 숨은 동작 · 토스트 없앰) ② 형태를 바꾸면 설명 한 줄 1.5초
 *        ③ 움직임 강화: 스펙트럼 계열 = 강조 + 자동 이득 + 빠른 반응 (BandEnhancer) · 레벨 = 적응 범위 (AdaptiveRange) ·
 *          웨이브(파일 기준) = 대비 + ±1.5초 ④ 스펙트럼 꺼져 있으면 [스펙트럼 켜기] 버튼 (설정 화면으로 안 가도 됨)
 *        ⑤ 카드 최대(f71 B)면 그림이 남는 높이 전체
 *   데이터: 스펙트럼(Visualizer) 켬 = 실제 소리, 끔 = 파일 파형 + 재생 위치 ("파일 파형 기준")
 *   그리기: 화면이 보이고 재생 중일 때만, 최대 30fps (장시간 운용 규칙). 접으면 내용이 빠져 루프도 멈춤
 */
@Composable
fun VisCard(vm: AppViewModel, onSpectrum: (Boolean) -> Unit = {}, modifier: Modifier = Modifier) {
    val s = LocalSkin.current
    val mode = vm.visMode
    CollapsibleCard("play_vis", "비주얼라이저", modifier = modifier, contentPadding = PaddingValues(start = 10.dp, end = 10.dp, bottom = 10.dp),
        actions = {
            IconAction(YIcons.visBars, "vis_bars", { vm.setVisMode(VisMath.MODE_BARS) }, size = 30.dp, iconSize = 16.dp,
                active = mode == VisMath.MODE_BARS, tint = if (mode == VisMath.MODE_BARS) s.accentText else s.dim)
            IconAction(YIcons.visWave, "vis_wave", { vm.setVisMode(VisMath.MODE_WAVE) }, size = 30.dp, iconSize = 16.dp,
                active = mode == VisMath.MODE_WAVE, tint = if (mode == VisMath.MODE_WAVE) s.accentText else s.dim)
            IconAction(YIcons.visRadial, "vis_radial", { vm.setVisMode(VisMath.MODE_RADIAL) }, size = 30.dp, iconSize = 16.dp,
                active = mode == VisMath.MODE_RADIAL, tint = if (mode == VisMath.MODE_RADIAL) s.accentText else s.dim)
            IconAction(YIcons.visGram, "vis_gram", { vm.setVisMode(VisMath.MODE_GRAM) }, size = 30.dp, iconSize = 16.dp,
                active = mode == VisMath.MODE_GRAM, tint = if (mode == VisMath.MODE_GRAM) s.accentText else s.dim)
            IconAction(YIcons.visChart, "vis_chart", { vm.setVisMode(VisMath.MODE_CHART) }, size = 30.dp, iconSize = 16.dp,
                active = mode == VisMath.MODE_CHART, tint = if (mode == VisMath.MODE_CHART) s.accentText else s.dim)
        }) {
        VisFormRow(vm, mode)
        val maxed = LocalCardMaxed.current
        VisGraph(vm, mode, onSpectrum, Modifier.fillMaxWidth().padding(top = 6.dp).let { if (maxed) it.weight(1f) else it.height(VIS_H) })
    }
}

/** v042 (f72 V1): 형태 줄 — [지금 형태] 세부 모양 칩 | 움직임 보통 · 강하게 · 최대 (가로로 밀어 보기) */
@Composable
private fun VisFormRow(vm: AppViewModel, mode: String) {
    val s = LocalSkin.current
    val cur = if (mode == VisMath.MODE_BARS) vm.visBarStyle else vm.visSub[mode].orEmpty()
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(VisMotion.MODE_NAMES[mode].orEmpty(), color = s.text, fontSize = 12.sp, modifier = Modifier.padding(end = 2.dp))
        for (st in VisMotion.SUB_STYLES[mode].orEmpty()) Pill(VisMotion.SUB_NAMES[st] ?: st, on = st == cur, onClick = { vm.setVisSub(st) }, small = true)
        Box(Modifier.padding(horizontal = 4.dp).width(1.dp).height(16.dp).background(s.line))
        Text("움직임", color = s.dim, fontSize = 11.sp)
        for (m in VisMotion.MOTIONS) Pill(VisMotion.MOTION_NAMES[m] ?: m, on = m == vm.visMotion, onClick = { vm.setVisMotion(m) }, small = true)
        // v043 (f75): 속도 = 시간 (움직임 = 크기)
        Box(Modifier.padding(horizontal = 4.dp).width(1.dp).height(16.dp).background(s.line))
        Text("속도", color = s.dim, fontSize = 11.sp)
        for (sp in VisMotion.SPEEDS) Pill(VisMotion.SPEED_NAMES[sp] ?: sp, on = sp == vm.visSpeed, onClick = { vm.setVisSpeed(sp) }, small = true)
    }
}

/** 그림 칸: 모드별 그림 + 설명 한 줄 (형태를 바꾸면 1.5초) + 스펙트럼 켜기 버튼 */
@Composable
private fun VisGraph(vm: AppViewModel, mode: String, onSpectrum: (Boolean) -> Unit, modifier: Modifier) {
    val s = LocalSkin.current
    var hint by remember { mutableStateOf("") }
    var lastMode by remember { mutableStateOf(mode) }
    var lastSpeed by remember { mutableStateOf(vm.visSpeed) }
    val speed = vm.visSpeed
    LaunchedEffect(mode, speed) {
        val txt = when {
            mode != lastMode -> VisMotion.MODE_HINTS[mode].orEmpty()
            speed != lastSpeed -> VisMotion.speedHint(speed)                // v043 (f75)
            else -> ""
        }
        lastMode = mode
        lastSpeed = speed
        if (txt.isNotEmpty()) {
            hint = txt
            delay(HINT_MS)
            hint = ""
        }
    }
    val sub = vm.visSub[mode].orEmpty()
    Box(modifier.clip(RoundedCornerShape(10.dp)).background(s.graphBg)) {
        val needSpec = mode == VisMath.MODE_BARS || mode == VisMath.MODE_RADIAL || mode == VisMath.MODE_GRAM
        if (needSpec && !vm.spectrumOn) {
            Column(Modifier.align(Alignment.Center).padding(8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Text("이 형태는 실제 소리(스펙트럼)가 필요해요 (마이크 권한 — 녹음은 하지 않음)", color = s.dim, fontSize = 10.sp)
                Pill("스펙트럼 켜기", on = true, onClick = { onSpectrum(true) }, small = true, modifier = Modifier.padding(top = 6.dp))
            }
        } else if (mode == VisMath.MODE_BARS) {
            VmSpectrum(vm, true, Modifier.fillMaxSize().padding(horizontal = 6.dp, vertical = 6.dp), shape = vm.visBarStyle)
        } else if (mode == VisMath.MODE_RADIAL) {
            VmSpectrum(vm, true, Modifier.fillMaxSize().padding(4.dp), shape = "radial", sub = sub)
        } else if (mode == VisMath.MODE_GRAM) {
            GramView(vm, Modifier.fillMaxSize().padding(6.dp), vm.visMotion, sub, vm.visSpeed)
        } else if (mode == VisMath.MODE_WAVE && vm.spectrumOn) {
            VmSpectrum(vm, true, Modifier.fillMaxSize().padding(horizontal = 4.dp, vertical = 6.dp), shape = "wave", sub = sub)
        } else VisLive(vm, mode, sub)
        if (hint.isNotEmpty()) Text(hint, color = s.text, fontSize = 10.sp,
            modifier = Modifier.align(Alignment.BottomStart).padding(start = 8.dp, bottom = 4.dp).background(s.graphBg.copy(alpha = 0.7f)))
    }
}

/** 파동 · 레벨 차트 (프레임 루프 + 그리기). 버퍼 · Path 는 재사용 → 프레임마다 메모리 할당 없음 */
@Composable
private fun VisLive(vm: AppViewModel, mode: String, sub: String) {
    val s = LocalSkin.current
    val density = LocalDensity.current
    val pts = remember { FloatArray(WAVE_POINTS) }
    val hist = remember { LevelHistory(HIST_SIZE) }
    val rng = remember { AdaptiveRange() }                 // v042 (f71 M1): 레벨 차트 화면 범위
    val smR = remember { LevelSmoother() }                 // v043 (f75): 속도 설정의 다듬기
    val smP = remember { LevelSmoother() }
    val rmsDb = remember { DoubleArray(HIST_SIZE) }
    val pkDb = remember { DoubleArray(HIST_SIZE) }
    val linePath = remember { Path() }
    val areaPath = remember { Path() }
    val thin = remember(density) { Stroke(width = with(density) { 1.5.dp.toPx() }, cap = StrokeCap.Round, join = StrokeJoin.Round) }
    val thick = remember(density) { Stroke(width = with(density) { 2.4.dp.toPx() }, cap = StrokeCap.Round, join = StrokeJoin.Round) }
    val dash = remember(density) { with(density) { PathEffect.dashPathEffect(floatArrayOf(4.dp.toPx(), 4.dp.toPx())) } }
    // 위(spectrum_hi) → 아래(spectrum_lo) — 테마 토큰만
    val areaBrush = remember(s) { Brush.verticalGradient(listOf(s.spectrumHi, s.spectrumLo)) }
    var frame by remember { mutableLongStateOf(0L) }
    var fromFile by remember { mutableStateOf(!vm.spectrumOn) }
    var levelNow by remember { mutableFloatStateOf(0f) }
    var clip by remember { mutableStateOf(false) }
    var grid by remember { mutableStateOf(IntArray(0)) }
    // v042 (f71 M2 · M4): 파일 파형 = 평균 층(없으면 피크) → 대비 (곡 · 강도가 같으면 다시 계산 안 함)
    val motion = vm.visMotion
    val src = vm.waveLoud ?: vm.wave
    val fileWave = remember(src, motion) {
        val g = VisMotion.params(motion).gamma
        if (src == null || g <= 1.0) src else VisMotion.waveContrast(src, g)
    }
    val fw by rememberUpdatedState(fileWave)

    // 이 블럭이 보일 때만 Visualizer 파형 복사
    DisposableEffect(Unit) {
        Fx.waveWanted = true
        onDispose { Fx.waveWanted = false }
    }
    val playing = vm.isPlaying
    val visible = vm.uiVisible
    val speed = vm.visSpeed
    LaunchedEffect(playing, visible, mode, motion, speed) {
        val tau = VisMotion.speedParams(speed).levelTau
        if (!playing || !visible) return@LaunchedEffect
        var lastMs = -1L
        var textMs = 0L
        while (true) {
            val nowMs = withFrameNanos { it / 1_000_000 }
            val live = vm.spectrumOn && Fx.running
            if (fromFile == live) fromFile = !live
            var r: Float
            var p: Float
            if (mode == VisMath.MODE_WAVE) {
                // 여기 오는 웨이브 = 스펙트럼 끔 → 파일 파형 앞뒤 1.5초 (v042, 전 3초)
                VisMath.peaksWindow(fw, vm.durationMs, vm.positionMs, WINDOW_HALF_MS, pts)
            }
            if (live) {
                r = Fx.waveRms
                p = Fx.wavePeak
            } else {
                // 파일 파형: 0..1 포락선 — 평균(RMS) 은 사인파 기준 피크 × 0.707 로 어림
                p = VisMath.peakAt(fw, vm.durationMs, vm.positionMs)
                r = p * RMS_OF_PEAK
            }
            // 기록: TICK_MS 마다 1칸 (프레임이 늦으면 빈 칸을 같은 값으로 채움 → 10초 폭 유지)
            val n = if (lastMs < 0) 1 else VisMath.ticks(nowMs - lastMs, TICK_MS, HIST_SIZE)
            // v043 (f75): 속도 다듬기 (빠름 = 원값)
            val dtv = if (lastMs < 0) TICK_MS / 1000.0 else ((nowMs - lastMs).coerceAtLeast(0L)) / 1000.0
            r = smR.step(r.toDouble(), dtv, tau).toFloat()
            p = smP.step(p.toDouble(), dtv, tau).toFloat()
            for (k in 0 until n) hist.push(r, p)
            if (lastMs < 0 || n >= HIST_SIZE) lastMs = nowMs else lastMs += n * TICK_MS
            // dB 글 · 클립 · 적응 범위는 0.2초마다 (글자 재구성 줄이기)
            if (nowMs - textMs >= TEXT_MS) {
                val dt = if (textMs == 0L) TEXT_MS / 1000.0 else (nowMs - textMs) / 1000.0
                textMs = nowMs
                levelNow = r
                val c = live && hist.recentPeak(CLIP_TICKS) >= VisMath.CLIP_PEAK
                if (clip != c) clip = c
                val hn = hist.size
                for (i in 0 until hn) { rmsDb[i] = VisMath.toDb(hist.rmsAt(i)).toDouble(); pkDb[i] = VisMath.toDb(hist.peakAt(i)).toDouble() }
                rng.update(rmsDb, hn, pkDb, hn, dt, motion)
                val g = VisMotion.rangeGrid(rng.lo, rng.hi)
                if (!g.contentEquals(grid)) grid = g
            }
            frame = nowMs
            delay(FRAME_MS)
        }
    }

    BoxWithConstraints(Modifier.fillMaxSize()) {
        val boxH = maxHeight
        Canvas(Modifier.fillMaxSize()) {
            if (frame < 0L) return@Canvas         // 프레임마다 다시 그리기 (state 읽기)
            val w = size.width
            val h = size.height
            if (mode == VisMath.MODE_WAVE) {
                val mid = h / 2
                drawLine(s.graphGrid, Offset(0f, mid), Offset(w, mid), 1f)
                val m = pts.size
                val step = w / (m - 1)
                val curve = sub == "curve"
                // 파일 파형 ±1.5초: 위아래 대칭 포락선, 왼쪽 반(지난 부분) = wave_played, 전체 = wave_rest
                areaPath.reset()
                areaPath.moveTo(0f, mid)
                for (i in 0 until m) areaPath.lineTo(i * step, mid - pts[i] * mid * WAVE_AMP)
                for (i in m - 1 downTo 0) areaPath.lineTo(i * step, mid + pts[i] * mid * WAVE_AMP)
                areaPath.close()
                drawPath(areaPath, s.waveRest, alpha = if (curve) 0.35f else 1f)
                val half = m / 2
                linePath.reset()
                linePath.moveTo(0f, mid)
                for (i in 0..half) linePath.lineTo(i * step, mid - pts[i] * mid * WAVE_AMP)
                for (i in half downTo 0) linePath.lineTo(i * step, mid + pts[i] * mid * WAVE_AMP)
                linePath.close()
                if (curve) drawPath(linePath, s.wavePlayed, style = thick) else drawPath(linePath, s.wavePlayed)
                drawLine(s.accentText, Offset(half * step, 0f), Offset(half * step, h), 2f)
            } else {
                // 레벨 차트: v042 (f71 M1) 적응 범위 눈금 (3 · 6 · 12 dB 간격) + 꼭대기 선 (클립이면 굵게 peak 색)
                val lo = rng.lo
                val hi = rng.hi
                for (db in grid) {
                    val y = h * (1 - VisMotion.rangeFrac(db.toDouble(), lo, hi).toFloat())
                    drawLine(s.graphGrid, Offset(0f, y), Offset(w, y), 1f, pathEffect = dash)
                }
                if (clip) drawLine(s.peak, Offset(0f, 2f), Offset(w, 2f), 4f)
                else drawLine(s.graphGrid, Offset(0f, 1f), Offset(w, 1f), 1f)
                val n = hist.size
                if (n >= 2) {
                    val step = w / (HIST_SIZE - 1)
                    val x0 = w - (n - 1) * step        // 새 값은 오른쪽에서 들어옴
                    fun yOf(v: Float) = h * (1 - VisMotion.rangeFrac(VisMath.toDb(v).toDouble(), lo, hi).toFloat())
                    // RMS 면 (선 모양이면 굵은 선)
                    areaPath.reset()
                    if (sub == "line") {
                        for (i in 0 until n) { val x = x0 + i * step; val y = yOf(hist.rmsAt(i)); if (i == 0) areaPath.moveTo(x, y) else areaPath.lineTo(x, y) }
                        drawPath(areaPath, s.spectrumLo, style = thick)
                    } else {
                        areaPath.moveTo(x0, h)
                        for (i in 0 until n) areaPath.lineTo(x0 + i * step, yOf(hist.rmsAt(i)))
                        areaPath.lineTo(w, h)
                        areaPath.close()
                        drawPath(areaPath, areaBrush, alpha = 0.75f)
                    }
                    // 피크 선
                    linePath.reset()
                    for (i in 0 until n) {
                        val x = x0 + i * step
                        val y = yOf(hist.peakAt(i))
                        if (i == 0) linePath.moveTo(x, y) else linePath.lineTo(x, y)
                    }
                    drawPath(linePath, s.peak, style = thin)
                }
            }
        }
        if (mode == VisMath.MODE_CHART) {
            // 눈금 글자 (선 바로 아래) · 지금 dB · 클립
            for (db in grid) Text("$db", color = s.dim, fontSize = 9.sp,
                modifier = Modifier.align(Alignment.TopStart).padding(start = 4.dp,
                    top = boxH * (1 - VisMotion.rangeFrac(db.toDouble(), rng.lo, rng.hi).toFloat()) + 1.dp))
            Text(VisMath.dbText(levelNow), color = s.text, fontSize = 11.sp,
                modifier = Modifier.align(Alignment.TopEnd).padding(end = 6.dp, top = 4.dp))
            if (clip) Text("클립 0 dB", color = s.peak, fontSize = 10.sp,
                modifier = Modifier.align(Alignment.TopCenter).padding(top = 4.dp))
        }
        if (fromFile || mode == VisMath.MODE_WAVE) Text("파일 파형 기준", color = s.dim, fontSize = 9.sp,
            modifier = Modifier.align(Alignment.BottomEnd).padding(end = 6.dp, bottom = 3.dp))
    }
}

/** 블럭 높이 (중간) — v042: 형태 줄이 생겨 그림 110 → 120dp */
private val VIS_H = 120.dp
/** 파동 점 수 */
private const val WAVE_POINTS = 256
/** 파동 높이 비율 (위아래 여백) */
private const val WAVE_AMP = 0.92f
/** 파일 파형 파동: 지금 위치 앞뒤 1.5초 (v042 f71 M4, 전 3초) */
private const val WINDOW_HALF_MS = 1500L
/** 레벨 차트 기록: 33ms × 300칸 ≈ 10초 */
private const val TICK_MS = 33L
private const val HIST_SIZE = 300
/** 클립 표시: 최근 약 1초 */
private const val CLIP_TICKS = 30
/** 프레임 상한 ≈ 30fps (withFrameNanos 뒤 쉬는 시간) */
private const val FRAME_MS = 25L
/** dB 글 갱신 주기 */
private const val TEXT_MS = 200L
/** 파일 피크 → 평균 어림 (사인파 RMS = 피크 / √2) */
private const val RMS_OF_PEAK = 0.707f
/** 형태 설명 보이는 시간 (f72 V2) */
private const val HINT_MS = 1500L
