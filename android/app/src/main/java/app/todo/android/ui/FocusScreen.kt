package app.todo.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import app.todo.android.R
import app.todo.android.TodoApp
import kotlinx.coroutines.delay

/** Pomodoro: 25 min focus / 5 min break. Finished focus sessions are added to the task's `focus_seconds`. */
@Composable
fun FocusScreen(app: TodoApp, nav: Nav) {
    val snap by app.repo.snapshot.collectAsState()
    val taskId = remember { app.prefs.getString("focus_task", null) }
    val task = snap.task(taskId)
    var isBreak by remember { mutableStateOf(false) }
    var running by remember { mutableStateOf(false) }
    var left by remember { mutableIntStateOf(25 * 60) }
    val total = if (isBreak) 5 * 60 else 25 * 60
    LaunchedEffect(running, isBreak) {
        while (running && left > 0) { delay(1000); left-- }
        if (running && left == 0) {
            running = false
            if (!isBreak && taskId != null) app.write { addFocusSeconds(taskId, 25 * 60L) }
            isBreak = !isBreak; left = if (isBreak) 5 * 60 else 25 * 60
        }
    }
    Column(Modifier.fillMaxSize()) {
        Bar(stringResource(R.string.focus), onBack = nav::back)
        Column(Modifier.fillMaxSize().padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(20.dp)) {
            Text(task?.str("title") ?: stringResource(R.string.focus_no_task), style = MaterialTheme.typography.titleMedium)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilterChip(!isBreak, { isBreak = false; running = false; left = 25 * 60 }, { Text(stringResource(R.string.focus_work)) })
                FilterChip(isBreak, { isBreak = true; running = false; left = 5 * 60 }, { Text(stringResource(R.string.focus_break)) })
            }
            androidx.compose.foundation.layout.Box(contentAlignment = Alignment.Center) {
                CircularProgressIndicator(progress = { 1f - left.toFloat() / total }, Modifier.size(220.dp), strokeWidth = 8.dp)
                Text("%02d:%02d".format(left / 60, left % 60), style = MaterialTheme.typography.displayMedium)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Button(onClick = { running = !running }) { Text(stringResource(if (running) R.string.pause else R.string.start)) }
                OutlinedButton(onClick = { running = false; left = total }) { Text(stringResource(R.string.reset)) }
            }
            task?.let { Text("${stringResource(R.string.focus_total)}: ${it.long("focus_seconds") / 60} ${stringResource(R.string.minutes_short)}", color = MaterialTheme.colorScheme.onSurfaceVariant) }
        }
    }
}
