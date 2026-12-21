package app.todo.android.ui

import androidx.appcompat.app.AppCompatDelegate
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.FilterChip
import androidx.compose.material3.ListItem
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.core.os.LocaleListCompat
import app.todo.android.BuildConfig
import app.todo.android.R
import app.todo.android.TodoApp

@Composable
fun SettingsScreen(app: TodoApp, nav: Nav) {
    val theme by app.themeFlow.collectAsState()
    var name by remember { mutableStateOf(app.deviceName) }
    val current = AppCompatDelegate.getApplicationLocales().toLanguageTags().substringBefore('-').ifBlank { "tr" }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        Bar(stringResource(R.string.settings), onBack = nav::back)
        SectionLabel(stringResource(R.string.language))
        ButtonRow {
            for ((tag, label) in listOf("tr" to "Türkçe", "en" to "English", "ru" to "Русский"))
                FilterChip(current == tag, { AppCompatDelegate.setApplicationLocales(LocaleListCompat.forLanguageTags(tag)) }, { Text(label) })
        }
        SectionLabel(stringResource(R.string.theme))
        ButtonRow {
            for ((mode, label) in listOf("system" to R.string.theme_system, "light" to R.string.theme_light, "dark" to R.string.theme_dark))
                FilterChip(theme == mode, { app.setTheme(mode) }, { Text(stringResource(label)) })
        }
        SectionLabel(stringResource(R.string.sync))
        OutlinedTextField(name, { name = it; app.deviceName = it }, Modifier.fillMaxWidth().padding(horizontal = 16.dp), label = { Text(stringResource(R.string.device_name)) }, singleLine = true)
        ListItem(headlineContent = { Text(stringResource(R.string.sync)) }, supportingContent = { Text(stringResource(R.string.sync_settings_hint)) }, modifier = Modifier.clickable { nav.go("sync") })
        SectionLabel(stringResource(R.string.about))
        ListItem(headlineContent = { Text(stringResource(R.string.app_name) + " " + BuildConfig.VERSION_NAME) }, supportingContent = { Text(stringResource(R.string.about_text)) })
    }
}
