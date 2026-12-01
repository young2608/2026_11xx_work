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
 * 재생 위치를 읽는 작은 부품들 (vr0.1.0.007).
 * 위치(positionMs)는 화면을 보는 중 초당 20번 바뀜 → 위치를 읽는 곳을 여기 작은 컴포저블 / 그리기 단계로만 모아
 * 카드 전체(앨범아트 · 제목 · 버튼)가 매번 다시 구성되지 않게 함.
 */

/** 위치 글자 (경과 시간) — 이 Text 만 다시 구성됨 */
@Composable
fun PosText(vm: AppViewModel, color: Color, fontSize: TextUnit, prefix: String = "") {
    Text(prefix + fmtTime(vm.positionMs), color = color, fontSize = fontSize)
}

/** LCD 시간 (탭 → 경과/남은 시간) */
@Composable
fun LcdClock(vm: AppViewModel, remaining: Boolean, onToggle: () -> Unit, modifier: Modifier = Modifier) {
    val s = LocalSkin.current
    val pos = vm.positionMs
    val dur = vm.durationMs
    val txt = if (remaining && dur > 0) "-" + fmtTime(max(0L, dur - pos)) else fmtTime(pos)
    // 빛(그림자)은 어두운 테마만 — 밝은 바탕에서는 번져 보임
    Text(txt, color = s.lcdFg, fontFamily = FontFamily.Monospace, fontSize = 28.sp, fontWeight = FontWeight.Bold,
        style = if (s.dark) TextStyle(shadow = Shadow(s.lcdFg, Offset.Zero, 18f)) else TextStyle(),
        modifier = modifier.clickable(onClick = onToggle))
}

/**
 * 파형 시크바: 재생된 부분 wavePlayed, 나머지 waveRest, A-B 구간 fill1Soft. 탭/끌기 = 이동.
 * wave == null (끄기 · 계산 전 · 실패) → 일반 막대 모양.
 * posMs 는 그리기 단계에서만 읽음 (vr0.1.0.007) → 위치가 바뀌어도 다시 그리기만, 재구성 없음
 */
@Composable
fun WaveSeekBar(wave: FloatArray?, posMs: () -> Long, durMs: Long, abA: Long, abB: Long, onSeek: (Long) -> Unit, modifier: Modifier = Modifier,
                loud: FloatArray? = null, motion: String = "normal", live: () -> Float = { 0f }, speed: String = "normal") {
    val s = LocalSkin.current
    // v043 (f75): 맥동 다듬기 (속도 τ, 빠름 = 원값) — 그릴 때마다 지난 시간으로 한 단계
    val liveSm = remember { com.ascen.yamp.domain.LevelSmoother() }
    val liveT = remember { longArrayOf(-1L) }
    val pulseTau = com.ascen.yamp.domain.VisMotion.speedParams(speed).pulseTau
    // v042 (f71 M2): 진한 층 = 칸 평균(없으면 피크) → 곡 안 분위수 대비 + 감마 (움직임 강도) · 보통 = 예전 그림
    val gamma = com.ascen.yamp.domain.VisMotion.params(motion).gamma
    val layer = remember(wave, loud, gamma) {
        val src = loud ?: wave
        if (src == null || gamma <= 1.0) null else com.ascen.yamp.domain.VisMotion.waveContrast(src, gamma)
    }
    var drag by remember { mutableFloatStateOf(-1f) }
    val seek by rememberUpdatedState(onSeek)
    val dur by rememberUpdatedState(durMs)
    Canvas(
        modifier
            .pointerInput(Unit) {
                detectTapGestures { o -> if (dur > 0) seek(((o.x / size.width).coerceIn(0f, 1f) * dur).toLong()) }
            }
            .pointerInput(Unit) {
                detectHorizontalDragGestures(
                    onDragStart = { o -> drag = (o.x / size.width).coerceIn(0f, 1f) },
                    onDragEnd = { if (dur > 0 && drag >= 0f) seek((drag * dur).toLong()); drag = -1f },
                    onDragCancel = { drag = -1f },
                ) { ch, _ ->
                    ch.consume()
                    drag = (ch.position.x / size.width).coerceIn(0f, 1f)
                }
            },
    ) {
        val frac = if (drag >= 0f) drag else if (durMs > 0) (posMs().toFloat() / durMs).coerceIn(0f, 1f) else 0f
        val w = size.width
        val h = size.height
        if (durMs > 0 && abA >= 0) {
            val a = (abA.toFloat() / durMs).coerceIn(0f, 1f) * w
            val b = if (abB > abA) (abB.toFloat() / durMs).coerceIn(0f, 1f) * w else a + 3f
            drawRect(s.fill1Soft, Offset(a, 0f), Size(max(3f, b - a), h))
        }
        if (wave != null && wave.isNotEmpty()) {
            val n = wave.size
            val step = w / n
            val bw = max(1.5f, step * 0.6f)
            val cut = (frac * n).toInt()
            val now = System.nanoTime()
            val dtl = if (liveT[0] < 0) 0.05 else ((now - liveT[0]) / 1e9).coerceIn(0.0, 0.5)
            liveT[0] = now
            val lv = if (layer != null) liveSm.step(live().coerceIn(0f, 1f).toDouble(), dtl, pulseTau).toFloat() else 0f
            for (i in 0 until n) {
                val bh = max(3f, wave[i] * (h - 4f))
                val x = i * step + (step - bw) / 2
                val played = (i + 0.5f) / n <= frac
                val c = if (played) s.wavePlayed else s.waveRest
                if (layer == null || i >= layer.size) {
                    drawRoundRect(c, Offset(x, (h - bh) / 2), Size(bw, bh), CornerRadius(bw / 2, bw / 2))
                    continue
                }
                // 옅은 피크 층 + 진한 평균 층 + 재생 위치 ±PULSE 맥동 (지금 소리 크기)
                drawRoundRect(c, Offset(x, (h - bh) / 2), Size(bw, bh), CornerRadius(bw / 2, bw / 2), alpha = 0.3f)
                val d = kotlin.math.abs(i - cut)
                var lh = layer[i]
                if (d <= PULSE) lh = max(lh, lv * (1f - d / (PULSE + 1f)))
                val hh = max(3f, minOf(1f, lh) * (h - 4f))
                drawRoundRect(if (d <= PULSE && lv > 0.02f) s.accentText else c, Offset(x, (h - hh) / 2), Size(bw, hh),
                    CornerRadius(bw / 2, bw / 2))
            }
        } else {
            val y = h / 2
            drawLine(s.waveRest, Offset(4f, y), Offset(w - 4f, y), strokeWidth = 6f, cap = StrokeCap.Round)
            drawLine(s.fill1, Offset(4f, y), Offset(4f + (w - 8f) * frac, y), strokeWidth = 6f, cap = StrokeCap.Round)
        }
        // 현재 위치 손잡이
        val px = if (w >= 4f) (frac * w).coerceIn(2f, w - 2f) else (frac * w).coerceIn(0f, w.coerceAtLeast(0f))   // v013: 아주 좁을 때 예외 방지
        drawLine(s.text, Offset(px, 2f), Offset(px, h - 2f), strokeWidth = 2.5f, cap = StrokeCap.Round)
    }
}

/** v042 (f71 M2): 재생 위치 앞뒤 맥동 막대 수 (PC wave_seek.PULSE 와 같음) */
private const val PULSE = 7

// ------------------------------------------------------------ 다른 탭 아래 미니 플레이어
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun MiniPlayer(vm: AppViewModel, onOpen: () -> Unit, modifier: Modifier = Modifier) {
    val s = LocalSkin.current
    val t = vm.currentTrack ?: return
    Column(modifier.neonCard(s)) {
        Row(Modifier.fillMaxWidth().clickable(onClick = onOpen).padding(start = 14.dp, end = 6.dp, top = 6.dp, bottom = 4.dp),
            verticalAlignment = Alignment.CenterVertically) {
            // 제목 부분 길게 누르기 = '재생 화면' 설명 (누르면 재생 화면으로)
            TipBox("mini_open", Modifier.weight(1f), anchorModifier = Modifier.fillMaxWidth(), contentAlignment = Alignment.CenterStart) {
                Column(Modifier.fillMaxWidth()) {
                    Text(t.display, color = s.text, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Clip,
                        modifier = Modifier.basicMarquee(iterations = Int.MAX_VALUE))
                    MiniLine(vm)
                }
            }
            IconAction(YIcons.prev, "prev", vm::prev, size = 40.dp, iconSize = 20.dp)
            IconAction(if (vm.isPlaying) YIcons.pause else YIcons.play, if (vm.isPlaying) "pause" else "play", vm::toggle,
                size = 44.dp, iconSize = 26.dp, tint = s.accentText)
            IconAction(YIcons.next, "next", vm::next, size = 40.dp, iconSize = 20.dp)
        }
        // 진행 막대: 위치는 그리기 단계에서만 읽음
        val accent = s.fill2
        Box(Modifier.fillMaxWidth().padding(horizontal = 14.dp).padding(bottom = 6.dp).height(2.dp).background(s.waveRest)
            .drawBehind {
                val dur = vm.durationMs.coerceAtLeast(1)
                val f = (vm.positionMs.toFloat() / dur).coerceIn(0f, 1f)
                drawRect(accent, Offset.Zero, Size(size.width * f, size.height))
            })
    }
}

/** 미니 플레이어 둘째 줄: 현재 가사 줄 (싱크 가사가 없으면 위치 / 길이) */
@Composable
private fun MiniLine(vm: AppViewModel) {
    val s = LocalSkin.current
    val ly = vm.lyrics
    val line = if (ly != null && ly.synced) ly.blocks.getOrNull(vm.lyricIndex)?.lines?.firstOrNull().orEmpty() else ""
    Text(line.ifEmpty { "${fmtTime(vm.positionMs)} / ${fmtTime(vm.durationMs)}" }, color = s.accentText,
        fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
}
