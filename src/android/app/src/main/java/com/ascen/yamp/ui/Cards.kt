package com.ascen.yamp.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ascen.yamp.data.Store

/** 카드 접기/펼치기 상태 저장소 (SharedPreferences "fold_<id>") — MainScreen 이 vm.store 를 넣음 */
val LocalFoldStore = staticCompositionLocalOf<Store?> { null }

/**
 * v042 (f71 B): 카드 크기 3단계 — 최소(제목 줄만 = 접기) · 중간(기본) · 최대(그 카드만 화면 가득, 같은 화면의 다른 카드 숨김)
 *   maxId = 지금 최대인 카드 id (빈 값 = 없음) · set = 바꾸기 (저장은 부르는 쪽). 이 값을 준 화면(재생 화면)에서만 ⤢ 버튼이 보임
 *   같은 화면 = id 앞부분('play_')이 같은 카드
 */
class CardSizeCtl(val maxId: String, val set: (String) -> Unit)

val LocalCardSize = staticCompositionLocalOf<CardSizeCtl?> { null }

/** 지금 이 카드가 최대인지 — 카드 안 내용이 더 크게 그릴 때 읽음 */
val LocalCardMaxed = staticCompositionLocalOf { false }

/** 같은 화면의 다른 카드가 최대면 이 카드는 숨김 */
fun cardHidden(id: String, maxId: String): Boolean =
    maxId.isNotEmpty() && maxId != id && maxId.substringBefore('_') == id.substringBefore('_')

val SIZE_NAMES = listOf("min" to "최소 (제목만)", "mid" to "중간 (기본)", "max" to "최대 (화면 가득)")

val CardShape = RoundedCornerShape(22.dp)

/** 네온 카드 바탕: 둥근 22dp + 1dp 테두리 */
fun Modifier.neonCard(s: Skin): Modifier = this
    .fillMaxWidth()
    .clip(CardShape)
    .background(s.surface)
    .border(1.dp, s.line, CardShape)

/**
 * 접을 수 있는 카드 (vr0.1.0.006 — 모든 블록 공통).
 *   머리줄(제목 · 오른쪽 동작 · 꺾쇠) 을 누르면 몸통이 접히고/펼쳐짐. 상태는 id 별로 기억 (앱을 다시 열어도 유지).
 *   peek: 접혔을 때 머리줄 아래에 보일 짧은 내용 (예: 재생 버튼) — 없으면 머리줄만
 */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun CollapsibleCard(
    id: String,
    title: String,
    modifier: Modifier = Modifier,
    subtitle: String = "",
    contentPadding: PaddingValues = PaddingValues(start = 14.dp, end = 14.dp, bottom = 14.dp),
    actions: @Composable RowScope.() -> Unit = {},
    peek: (@Composable ColumnScope.() -> Unit)? = null,
    extraMenu: List<Pair<String, () -> Unit>> = emptyList(),
    content: @Composable ColumnScope.() -> Unit,
) {
    val s = LocalSkin.current
    val fold = LocalFoldStore.current
    val size = LocalCardSize.current
    var expanded by rememberSaveable(id) { mutableStateOf(fold?.folded(id) != true) }
    if (size != null && cardHidden(id, size.maxId)) return
    val maxed = size != null && size.maxId == id
    var menu by remember { mutableStateOf(false) }
    fun setSize(m: String) {
        when (m) {
            "max" -> { expanded = true; fold?.setFolded(id, false); size?.set(id) }
            "min" -> { if (maxed) size?.set(""); expanded = false; fold?.setFolded(id, true) }
            else -> { if (maxed) size?.set(""); expanded = true; fold?.setFolded(id, false) }
        }
    }
    Column(modifier.neonCard(s)) {
        Row(
            Modifier.fillMaxWidth()
                .combinedClickable(
                    onClick = { setSize(if (expanded && !maxed) "min" else "mid") },
                    onLongClick = { if (size != null || extraMenu.isNotEmpty()) menu = true },
                )
                .padding(start = 14.dp, end = 8.dp, top = 8.dp, bottom = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(Modifier.weight(1f)) {
                Text(title, color = s.dim, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                if (subtitle.isNotEmpty()) Text(subtitle, color = s.dim.copy(alpha = 0.8f), fontSize = 11.sp, maxLines = 1,
                    overflow = TextOverflow.Ellipsis)
            }
            actions()
            if (size != null) IconAction(if (maxed) YIcons.restore else YIcons.maximize, if (maxed) "card_restore" else "card_max",
                { setSize(if (maxed) "mid" else "max") }, size = 30.dp, iconSize = 16.dp, active = maxed,
                tint = if (maxed) s.accentText else s.dim)
            Box {
                Icon(if (expanded) YIcons.chevronUp else YIcons.chevronDown, if (expanded) "접기" else "펼치기",
                    tint = s.dim, modifier = Modifier.padding(start = 4.dp).size(20.dp))
                DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                    val cur = if (maxed) "max" else if (expanded) "mid" else "min"
                    if (size != null) for ((m, name) in SIZE_NAMES) DropdownMenuItem(
                        text = { Text((if (m == cur) "✓ " else "    ") + name, color = s.text) },
                        onClick = { menu = false; setSize(m) })
                    for ((name, fn) in extraMenu) DropdownMenuItem(text = { Text(name, color = s.text) },
                        onClick = { menu = false; fn() })
                }
            }
        }
        if (!expanded && peek != null) Column(Modifier.padding(contentPadding)) { peek() }
        if (maxed) {
            // 최대: 남는 높이 전체 (부르는 쪽이 이 카드에 weight(1f) 를 줌) · 내용은 LocalCardMaxed 로 크게 그림
            CompositionLocalProvider(LocalCardMaxed provides true) {
                Column(Modifier.fillMaxWidth().weight(1f).padding(contentPadding)) { content() }
            }
        } else AnimatedVisibility(visible = expanded, enter = expandVertically() + fadeIn(), exit = shrinkVertically() + fadeOut()) {
            Column(Modifier.fillMaxWidth().padding(contentPadding)) { content() }
        }
    }
}

/** 알약 버튼 (시안 .pill / .pill.on) */
@Composable
fun Pill(
    text: String,
    on: Boolean = false,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    icon: ImageVector? = null,
    small: Boolean = false,
) {
    val s = LocalSkin.current
    val shape = RoundedCornerShape(50)
    // 선택 = 채움(fill1) + 채움 위 글자색(onFill) — 시안 '가사' 탭 알약
    val fg = if (on) s.onFill else s.text
    Row(
        modifier
            .clip(shape)
            .background(if (on) s.fill1 else s.surface2)
            .border(1.dp, if (on) s.fill1 else s.line, shape)
            .clickable(onClick = onClick)
            .padding(horizontal = if (small) 10.dp else 14.dp, vertical = if (small) 4.dp else 7.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (icon != null) {
            Icon(icon, null, tint = fg, modifier = Modifier.size(if (small) 14.dp else 16.dp))
            if (text.isNotEmpty()) Spacer(Modifier.width(5.dp))
        }
        if (text.isNotEmpty()) Text(text, color = fg, fontSize = if (small) 11.sp else 13.sp, maxLines = 1)
    }
}

/** 큰 재생 버튼: fill1 → fill2 그라데이션 (써니 = 노랑 → 주황) + 빛, 아이콘 = onFill */
@Composable
fun BigPlayButton(playing: Boolean, onClick: () -> Unit, modifier: Modifier = Modifier, size: Dp = 70.dp) {
    val s = LocalSkin.current
    val glow = s.fill2
    // vr0.1.0.009: 길게 누르기 / 마우스 올리기 = 설명 팝업
    TipBox(if (playing) "pause" else "play", modifier) { Box(
        Modifier
            .shadow(18.dp, CircleShape, ambientColor = glow, spotColor = glow)
            .size(size)
            .clip(CircleShape)
            .background(Brush.radialGradient(listOf(s.fill1, s.fill2)))
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Icon(if (playing) YIcons.pause else YIcons.play, Tips.of(if (playing) "pause" else "play").name,
            tint = s.onFill, modifier = Modifier.size(size * 0.4f))
    } }
}

/** 화면 머리줄: 굵은 제목 + 오른쪽 동작 */
@Composable
fun ScreenHeader(title: String, actions: @Composable RowScope.() -> Unit = {}) {
    val s = LocalSkin.current
    Row(Modifier.fillMaxWidth().padding(start = 4.dp, end = 2.dp, top = 2.dp, bottom = 10.dp), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(title, color = s.text, fontSize = 19.sp, fontWeight = FontWeight.Bold, maxLines = 1, modifier = Modifier.weight(1f))
        actions()
    }
}
