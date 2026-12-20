package app.todo.android.ui

import android.app.Activity
import android.content.Intent
import android.speech.RecognizerIntent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Send
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import app.todo.android.R
import app.todo.android.TodoApp
import app.todo.core.QuickAdd
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

/** Quick-add bottom sheet: the text is parsed live (TR + EN) and shown as chips; voice input via the system recogniser. */
@OptIn(ExperimentalMaterial3Api::class, androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun QuickAddSheet(app: TodoApp, initial: String, onClose: () -> Unit) {
    var text by remember { mutableStateOf(initial) }
    val focus = remember { FocusRequester() }
    val today = LocalDate.now()
    val parsed = remember(text) { QuickAdd.parse(text, today) }
    val voice = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { r ->
        if (r.resultCode == Activity.RESULT_OK) r.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()?.let { text = if (text.isBlank()) it else "$text $it" }
    }
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
    fun submit() {
        if (parsed.title.isBlank()) return
        val t = text
        app.write { quickAdd(t) }
        onClose()
    }
    ModalBottomSheet(onDismissRequest = onClose) {
        androidx.compose.foundation.layout.Column(Modifier.padding(horizontal = 16.dp).navigationBarsPadding().imePadding()) {
            Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                OutlinedTextField(text, { text = it }, Modifier.weight(1f).focusRequester(focus), placeholder = { Text(stringResource(R.string.quick_add_hint)) },
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send), keyboardActions = KeyboardActions(onSend = { submit() }), maxLines = 3)
                IconButton(onClick = {
                    val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                    runCatching { voice.launch(i) }
                }) { Icon(Icons.Filled.Mic, stringResource(R.string.voice)) }
                IconButton(onClick = { submit() }, enabled = parsed.title.isNotBlank()) { Icon(Icons.Filled.Send, stringResource(R.string.add_task)) }
            }
            androidx.compose.foundation.layout.FlowRow(Modifier.fillMaxWidth().padding(vertical = 12.dp), horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                val accent = MaterialTheme.colorScheme.onPrimaryContainer; val bg = MaterialTheme.colorScheme.primaryContainer
                parsed.dueDate?.let { Chip(it.format(DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM)), accent, bg) }
                parsed.dueTime?.let { Chip(it.format(DateTimeFormatter.ofPattern("HH:mm")), accent, bg) }
                if (parsed.priority < 4) Chip("P${parsed.priority}", extra.priority(parsed.priority), bg)
                parsed.project?.let { Chip("#$it", accent, bg) }
                parsed.labels.forEach { Chip("@$it", accent, bg) }
                if (parsed.recurrence != null) Chip(parsed.recurrenceText.ifBlank { stringResource(R.string.repeat) }, accent, bg)
            }
            Text(stringResource(R.string.quick_add_examples), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(bottom = 16.dp))
        }
    }
}
