package app.todo.android.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ChevronLeft
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import app.todo.android.R
import app.todo.android.TodoApp
import app.todo.core.Clock
import app.todo.core.Lists
import java.time.DayOfWeek
import java.time.LocalDate
import java.time.YearMonth
import java.time.ZoneId
import java.time.format.TextStyle
import java.util.Locale

/** Month / week calendar (Monday first): dots mark days with tasks, tap a day to list its tasks and meetings. */
@Composable
fun CalendarScreen(app: TodoApp, nav: Nav) {
    val snap by app.repo.snapshot.collectAsState()
    val today = LocalDate.now()
    var anchor by remember { mutableStateOf(today) }
    var selected by remember { mutableStateOf(today) }
    var week by remember { mutableStateOf(false) }
    val locale = Locale.getDefault()

    val days: List<List<LocalDate>> = if (week) {
        val start = anchor.minusDays((anchor.dayOfWeek.value - 1).toLong())
        listOf((0..6).map { start.plusDays(it.toLong()) })
    } else {
        val first = YearMonth.from(anchor).atDay(1)
        val start = first.minusDays((first.dayOfWeek.value - 1).toLong())
        val weeks = ((first.lengthOfMonth() + first.dayOfWeek.value - 1) + 6) / 7
        (0 until weeks).map { w -> (0..6).map { start.plusDays((w * 7 + it).toLong()) } }
    }
    val byDay = snap.tasks.filter { Lists.isOpen(it) }.groupBy { Lists.due(it) }
    val meetingsByDay = snap.meetings.mapNotNull { m -> m.strOrNull("starts_at")?.let { Clock.parse(it).atZone(ZoneId.systemDefault()).toLocalDate() to m } }.groupBy({ it.first }, { it.second })
    val step = { dir: Long -> anchor = if (week) anchor.plusWeeks(dir) else anchor.plusMonths(dir) }

    Column(Modifier.fillMaxSize()) {
        Bar(stringResource(R.string.tab_calendar))
        Row(Modifier.padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton({ step(-1) }) { Icon(Icons.Filled.ChevronLeft, stringResource(R.string.back)) }
            Text(anchor.month.getDisplayName(TextStyle.FULL_STANDALONE, locale) + " " + anchor.year, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
            FilterChip(!week, { week = false }, { Text(stringResource(R.string.month)) })
            Box(Modifier.size(6.dp))
            FilterChip(week, { week = true }, { Text(stringResource(R.string.week)) })
            IconButton({ step(1) }) { Icon(Icons.Filled.ChevronRight, stringResource(R.string.next)) }
        }
        Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp)) {
            for (i in 1..7) Text(DayOfWeek.of(i).getDisplayName(TextStyle.SHORT_STANDALONE, locale), Modifier.weight(1f), style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        }
        days.forEach { w ->
            Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp)) {
                w.forEach { d ->
                    val n = byDay[d]?.size ?: 0
                    val other = !week && d.month != anchor.month
                    Column(Modifier.weight(1f).aspectRatio(if (week) 0.8f else 1.1f).padding(2.dp)
                        .background(if (d == selected) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surface, RoundedCornerShape(10.dp))
                        .clickable { selected = d }, horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
                        Text(d.dayOfMonth.toString(), style = MaterialTheme.typography.bodyMedium,
                            color = if (d == today) MaterialTheme.colorScheme.primary else if (other) MaterialTheme.colorScheme.outline else MaterialTheme.colorScheme.onSurface)
                        if (n > 0 || meetingsByDay.containsKey(d)) Box(Modifier.padding(top = 3.dp).size(6.dp).background(if (n > 0) MaterialTheme.colorScheme.primary else extra.warn, CircleShape))
                    }
                }
            }
        }
        val dayTasks = Lists.onDay(snap.tasks, selected)
        val dayMeetings = meetingsByDay[selected].orEmpty()
        if (dayTasks.isEmpty() && dayMeetings.isEmpty()) Empty(stringResource(R.string.empty_day))
        else androidx.compose.foundation.lazy.LazyColumn(Modifier.fillMaxSize()) {
            items(count = dayMeetings.size) { i ->
                val m = dayMeetings[i]
                ListItem(headlineContent = { Text(m.str("title")) }, overlineContent = { Text(stringResource(R.string.meetings)) }, modifier = Modifier.clickable { nav.go("meeting/${m.uuid}") })
            }
            items(count = dayTasks.size, key = { dayTasks[it].uuid }) { i ->
                val t = dayTasks[i]
                TaskRow(t, snap, today, { nav.openTask(t.uuid) }, { app.write { complete(t.uuid) } }, { app.write { snooze(t.uuid, today.plusDays(1)) } })
            }
        }
    }
}
