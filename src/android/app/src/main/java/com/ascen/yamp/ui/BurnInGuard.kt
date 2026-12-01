package com.ascen.yamp.ui

import android.os.SystemClock
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.offset
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.dp
import com.ascen.yamp.data.Store
import com.ascen.yamp.domain.BurnIn
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive

/**
 * 화면 번인 방지 (vr0.1.0.065, f90) — 앱이 화면을 켜 두는 동안만 동작
 *
 *   KeepScreenOn()  : 화면 꺼짐 방지 (가사 탭 · 가사 전체 화면). 켜 둔 곳 수를 ScreenGuard.awake 로 셈
 *   BurnInGuard     : 앱 전체(MainScreen)를 감싸 awake > 0 이면 설정 방식(BurnIn)대로 화면 움직임 / 깜빡임
 *   ScreenGuard     : 방식 · 간격 (설정 카드에서 바꾸면 바로 반영 — Store 는 상태가 아니라서 따로 둠)
 */
object ScreenGuard {
    var awake by mutableIntStateOf(0)
    var mode by mutableStateOf(BurnIn.DEFAULT_MODE)
    var intervalMin by mutableIntStateOf(BurnIn.DEFAULT_INTERVAL_MIN)

    fun load(st: Store) {
        mode = BurnIn.parseMode(st.burninMode)
        intervalMin = BurnIn.parseInterval(st.burninIntervalMin)
    }

    fun setMode(st: Store, m: String) { mode = BurnIn.parseMode(m); st.burninMode = mode }
    fun setInterval(st: Store, min: Int) { intervalMin = BurnIn.parseInterval(min); st.burninIntervalMin = intervalMin }
}

/** 화면 꺼짐 방지 — 이 화면이 보이는 동안 (전: 화면마다 DisposableEffect 로 view.keepScreenOn 을 직접) */
@Composable
fun KeepScreenOn() {
    val view = LocalView.current
    DisposableEffect(view) {
        view.keepScreenOn = true
        ScreenGuard.awake += 1
        onDispose {
            ScreenGuard.awake = (ScreenGuard.awake - 1).coerceAtLeast(0)
            if (ScreenGuard.awake == 0) view.keepScreenOn = false
        }
    }
}

/** 앱 화면 전체를 감쌈 — 화면이 켜져 있는 동안만 움직임 · 깜빡임 (그 밖에는 그대로, 타이머도 없음) */
@Composable
fun BurnInGuard(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    val mode = ScreenGuard.mode
    val on = ScreenGuard.awake > 0 && mode != "off"
    var step by remember { mutableLongStateOf(0L) }
    var alpha by remember { mutableFloatStateOf(0f) }
    LaunchedEffect(on, mode, ScreenGuard.intervalMin) {
        step = 0L
        alpha = 0f
        if (!on) return@LaunchedEffect
        val iv = BurnIn.intervalMs(ScreenGuard.intervalMin)
        val blink = BurnIn.blinks(mode)
        val t0 = SystemClock.elapsedRealtime()
        while (isActive) {
            val e = SystemClock.elapsedRealtime() - t0
            step = BurnIn.step(e, iv)
            alpha = if (blink) BurnIn.blinkAlpha(e, iv) else 0f
            delay(BurnIn.nextDelayMs(e, iv, blink))
        }
    }
    val (dx, dy) = if (on && BurnIn.shifts(mode)) BurnIn.shiftAt(step) else 0 to 0
    val ox by animateDpAsState(dx.dp, tween(BurnIn.SHIFT_ANIM_MS), label = "burnin_x")
    val oy by animateDpAsState(dy.dp, tween(BurnIn.SHIFT_ANIM_MS), label = "burnin_y")
    Box(modifier) {
        Box(Modifier.fillMaxSize().offset(ox, oy)) { content() }
        if (alpha > 0f) Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = alpha)))   // 터치는 아래로 통과 (클릭 없음)
    }
}
