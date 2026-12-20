package app.todo.android.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGesturesAfterLongPress
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.boundsInRoot
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInRoot
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import app.todo.android.R
import app.todo.android.TodoApp
import app.todo.core.Lists
import app.todo.core.Rec
import kotlin.math.roundToInt

/** Eisenhower matrix: long-press a card and drag it to another quadrant to change its priority. */
@Composable
fun MatrixScreen(app: TodoApp, nav: Nav) {
    val snap by app.repo.snapshot.collectAsState()
    val buckets = Lists.matrix(snap.tasks)
    val bounds = remember { mutableStateMapOf<Int, Rect>() }
    var dragging by remember { mutableStateOf<Rec?>(null) }
    var dragPos by remember { mutableStateOf(Offset.Zero) }
    val density = LocalDensity.current
    val names = listOf(1 to (R.string.q1 to R.string.q1_hint), 2 to (R.string.q2 to R.string.q2_hint), 3 to (R.string.q3 to R.string.q3_hint), 4 to (R.string.q4 to R.string.q4_hint))

    fun drop() {
        val t = dragging ?: return
        val target = bounds.entries.firstOrNull { it.value.contains(dragPos) }?.key
        if (target != null && target.toLong() != t.long("priority")) app.write { updateTask(t.uuid, mapOf("priority" to target.toLong())) }
        dragging = null
    }

    Box(Modifier.fillMaxSize()) {
        Column(Modifier.fillMaxSize()) {
            Bar(stringResource(R.string.tab_matrix))
            for (rowQ in listOf(1 to 2, 3 to 4)) Row(Modifier.weight(1f).fillMaxWidth().padding(horizontal = 8.dp, vertical = 4.dp)) {
                for (q in rowQ.toList()) {
                    val (title, hint) = names[q - 1].second
                    val hot = dragging != null && bounds[q]?.contains(dragPos) == true
                    Column(Modifier.weight(1f).padding(4.dp).fillMaxSize()
                        .onGloballyPositioned { bounds[q] = it.boundsInRoot() }
                        .background(if (hot) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surface, RoundedCornerShape(12.dp))
                        .border(1.dp, if (hot) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(12.dp)).padding(8.dp)) {
                        Text(stringResource(title), style = MaterialTheme.typography.titleMedium, color = extra.priority(q))
                        Text(stringResource(hint), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        LazyColumn {
                            items(buckets[q].orEmpty(), key = { it.uuid }) { t ->
                                var origin by remember { mutableStateOf(Offset.Zero) }
                                Surface(Modifier.fillMaxWidth().padding(top = 4.dp).onGloballyPositioned { origin = it.positionInRoot() }
                                    .clickable { nav.openTask(t.uuid) }
                                    .pointerInput(t.uuid) {
                                        detectDragGesturesAfterLongPress(
                                            onDragStart = { o -> dragging = t; dragPos = origin + o },
                                            onDrag = { change, amount -> change.consume(); dragPos += amount },
                                            onDragEnd = { drop() }, onDragCancel = { dragging = null })
                                    }, shape = RoundedCornerShape(8.dp), color = MaterialTheme.colorScheme.surfaceVariant) {
                                    Text(t.str("title"), Modifier.padding(8.dp), style = MaterialTheme.typography.bodyMedium, maxLines = 2)
                                }
                            }
                        }
                    }
                }
            }
        }
        dragging?.let { t ->
            Surface(Modifier.offset { IntOffset(dragPos.x.roundToInt() - with(density) { 60.dp.roundToPx() }, dragPos.y.roundToInt() - with(density) { 20.dp.roundToPx() }) }.width(120.dp),
                shape = RoundedCornerShape(8.dp), color = MaterialTheme.colorScheme.primary, shadowElevation = 8.dp) {
                Text(t.str("title"), Modifier.padding(8.dp), color = MaterialTheme.colorScheme.onPrimary, maxLines = 2, style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}
