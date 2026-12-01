package com.ascen.yamp.ui

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ascen.yamp.app.AppViewModel
import com.ascen.yamp.lyrics.LyricTiers
import kotlin.math.roundToInt

/**
 * 가사 전체 화면 (vr0.1.0.042, f71 L1) — 재생 화면 '가사' 카드를 최대(⤢)로 키우면 이 화면
 *   글자 = 가사 글자 × 1.6 (또는 두 손가락으로 줄이고 키운 값, 저장) · 화면 높이만큼 줄 · 지금 줄은 가운데 · 지난 줄 흐리게
 *   배경 = 앨범아트 흐림 · 줄 누르기 = 그 위치로 · 재생 중 화면 꺼짐 방지 · 뒤로가기 = 돌아가기 (PlayScreen BackHandler)
 */
@Composable
fun LyricsFull(vm: AppViewModel, modifier: Modifier = Modifier) {
    val s = LocalSkin.current
    val ly = vm.lyrics
    val idx = vm.lyricIndex
    val base = fullSp(vm.fontSp, vm.lyricsFullSp)
    var zoom by remember { mutableFloatStateOf(1f) }
    val sp = (base * zoom).coerceIn(12f, 60f)
    val view = LocalView.current
    DisposableEffect(Unit) {
        view.keepScreenOn = true
        onDispose { view.keepScreenOn = false }
    }
    val list = rememberLazyListState()
    LaunchedEffect(idx, ly) {
        if (ly != null && ly.synced && idx >= 0) list.animateScrollToItem((idx - 2).coerceAtLeast(0))
    }
    Box(modifier.clip(RoundedCornerShape(14.dp)).background(s.graphBg)
        .pointerInput(Unit) {
            detectTransformGestures { _, _, z, _ ->
                if (z != 1f) zoom = (zoom * z).coerceIn(0.5f, 2.5f)
            }
        }) {
        vm.cover?.let { bm ->
            val img = remember(bm) { bm.asImageBitmap() }
            Image(img, null, Modifier.fillMaxSize().blur(24.dp), contentScale = ContentScale.Crop, alpha = 0.25f)
        }
        // 손을 떼면 그 크기를 저장 (다음에도)
        LaunchedEffect(zoom) {
            kotlinx.coroutines.delay(600)
            if (zoom != 1f) { vm.setLyricsFullSp((base * zoom).roundToInt()); zoom = 1f }
        }
        if (ly == null || ly.blocks.isEmpty()) {
            Text(vm.lyricsStatus.ifEmpty { "가사 없음" }, color = s.dim, fontSize = 16.sp, modifier = Modifier.align(Alignment.Center))
            return@Box
        }
        LazyColumn(Modifier.fillMaxSize().padding(horizontal = 16.dp), state = list,
            verticalArrangement = Arrangement.spacedBy(10.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            item { Box(Modifier.padding(top = 40.dp)) }
            itemsIndexed(ly.blocks) { k, b ->
                val cur = ly.synced && k == idx
                val past = ly.synced && k < idx
                val vis = LyricTiers.visible(b.lines.ifEmpty { listOf("♪") }, vm.showPron, vm.showTrans)
                val main = vis.firstOrNull { it.second == 0 }?.first ?: "♪"
                val subs = vis.filter { it.second > 0 }.joinToString(" · ") { it.first }
                androidx.compose.foundation.layout.Column(
                    Modifier.fillMaxWidth().clickable(enabled = ly.synced) { vm.seek(b.tMs - vm.offsetMs) },
                    horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(main, color = if (cur) s.accentText else if (past) s.dim.copy(alpha = 0.55f) else s.text,
                        fontSize = (if (cur) sp * 1.12f else sp).sp, fontWeight = if (cur) FontWeight.Bold else FontWeight.Normal,
                        textAlign = TextAlign.Center, lineHeight = (sp * 1.3f).sp)
                    if (subs.isNotEmpty()) Text(subs, color = (if (cur) s.accentText else s.dim).copy(alpha = 0.8f),
                        fontSize = (sp * 0.6f).sp, textAlign = TextAlign.Center)
                }
            }
            item { Box(Modifier.padding(bottom = 200.dp)) }
        }
    }
}

/** 전체 화면 글자 sp — 저장값이 있으면 그것, 없으면 가사 글자 × 1.6 (12~60). PC win_lyrics_full.full_pt 와 같은 규칙 */
fun fullSp(baseSp: Int, saved: Int): Float = (if (saved > 0) saved.toFloat() else baseSp * 1.6f).coerceIn(12f, 60f)
