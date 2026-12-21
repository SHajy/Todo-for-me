package app.todo.android.ui

import android.text.format.DateUtils
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import app.todo.android.R
import app.todo.android.TodoApp
import app.todo.android.sync.Discovered
import app.todo.android.sync.Discovery
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import kotlinx.coroutines.launch

/** Pair with a PC (QR or typed `todopair1.` code), see peers and their last sync state, sync now. */
@Composable
fun SyncScreen(app: TodoApp, nav: Nav) {
    val peers by app.repo.peers.collectAsState()
    val status by app.sync.status.collectAsState()
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var code by remember { mutableStateOf("") }
    var message by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var nearby by remember { mutableStateOf<List<Discovered>?>(null) }
    val failPair = stringResource(R.string.pair_failed)
    val okPair = stringResource(R.string.pair_ok)

    fun pair(raw: String) {
        busy = true; message = null
        scope.launch {
            message = try { app.sync.pair(raw.trim()); code = ""; okPair }
            catch (e: IllegalArgumentException) { ctx.getString(R.string.pair_bad_code) }
            catch (e: Exception) { "$failPair (${e.message ?: e.javaClass.simpleName})" }
            busy = false
        }
    }

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        Bar(stringResource(R.string.sync), onBack = nav::back)
        SectionLabel(stringResource(R.string.peers))
        if (peers.isEmpty()) Text(stringResource(R.string.sync_none_help), Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
        peers.forEach { p ->
            ListItem(headlineContent = { Text(p.name) },
                supportingContent = {
                    Column {
                        Text(p.baseUrl.ifBlank { stringResource(R.string.peer_no_address) }, style = MaterialTheme.typography.bodySmall)
                        Text(if (p.lastSyncAt > 0) stringResource(R.string.last_sync) + ": " + DateUtils.getRelativeTimeSpanString(p.lastSyncAt) else stringResource(R.string.never_synced), style = MaterialTheme.typography.bodySmall)
                        if (p.lastError.isNotBlank()) Text(p.lastError, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
                    }
                },
                trailingContent = { IconButton({ app.sync.unpair(p.deviceId) }) { Icon(Icons.Filled.Delete, stringResource(R.string.unpair)) } })
        }
        Button(onClick = { app.sync.syncSoon() }, Modifier.padding(horizontal = 16.dp, vertical = 8.dp), enabled = peers.isNotEmpty() && !status.running) {
            Text(stringResource(if (status.running) R.string.syncing else R.string.sync_now))
        }
        SectionLabel(stringResource(R.string.pair_title))
        Text(stringResource(R.string.pair_help), Modifier.padding(horizontal = 16.dp), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        OutlinedTextField(code, { code = it }, Modifier.fillMaxWidth().padding(16.dp), label = { Text(stringResource(R.string.pair_code)) }, placeholder = { Text("todopair1.…") }, maxLines = 4)
        ButtonRow {
            Button(onClick = { pair(code) }, enabled = code.isNotBlank() && !busy) { Text(stringResource(R.string.pair)) }
            OutlinedButton(onClick = {
                GmsBarcodeScanning.getClient(ctx).startScan().addOnSuccessListener { b -> b.rawValue?.let { code = it; pair(it) } }
                    .addOnFailureListener { message = ctx.getString(R.string.scan_unavailable) }
            }) { Icon(Icons.Filled.QrCodeScanner, null); Text(stringResource(R.string.scan_qr)) }
        }
        message?.let { Text(it, Modifier.padding(16.dp), color = MaterialTheme.colorScheme.primary) }
        SectionLabel(stringResource(R.string.nearby))
        OutlinedButton(onClick = { scope.launch { nearby = Discovery.scan() } }, Modifier.padding(horizontal = 16.dp)) { Text(stringResource(R.string.scan_network)) }
        nearby?.let { list ->
            if (list.isEmpty()) Text(stringResource(R.string.nearby_none), Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
            list.forEach { d -> ListItem(headlineContent = { Text(d.name.ifBlank { d.deviceId.take(8) }) }, supportingContent = { Text(d.url + " — " + stringResource(R.string.nearby_hint)) }) }
        }
    }
}
