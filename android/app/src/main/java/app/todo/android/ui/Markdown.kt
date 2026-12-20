package app.todo.android.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp

/** Tiny markdown subset for notes and meeting minutes: # headings, - bullets, - [ ] / - [x] tasks, **bold**, `code`. */
@Composable
fun MarkdownText(src: String, modifier: Modifier = Modifier) {
    Column(modifier) {
        for (raw in src.lines()) {
            val line = raw.trimEnd()
            when {
                line.isBlank() -> Text(" ", style = MaterialTheme.typography.bodySmall)
                line.startsWith("### ") -> Text(inline(line.drop(4)), style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(top = 6.dp))
                line.startsWith("## ") -> Text(inline(line.drop(3)), style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(top = 8.dp))
                line.startsWith("# ") -> Text(inline(line.drop(2)), style = MaterialTheme.typography.titleLarge, modifier = Modifier.padding(top = 8.dp))
                line.startsWith("- [ ] ") -> Text(inline("\u2610 " + line.drop(6)), style = MaterialTheme.typography.bodyLarge)
                line.startsWith("- [x] ") || line.startsWith("- [X] ") -> Text(inline("\u2611 " + line.drop(6)), style = MaterialTheme.typography.bodyLarge)
                line.startsWith("- ") || line.startsWith("* ") -> Text(inline("\u2022 " + line.drop(2)), style = MaterialTheme.typography.bodyLarge, modifier = Modifier.padding(start = 8.dp))
                else -> Text(inline(line), style = MaterialTheme.typography.bodyLarge)
            }
        }
    }
}

private fun inline(s: String): AnnotatedString = buildAnnotatedString {
    var i = 0
    while (i < s.length) {
        when {
            s.startsWith("**", i) && s.indexOf("**", i + 2) > 0 -> {
                val end = s.indexOf("**", i + 2)
                withStyle(SpanStyle(fontWeight = FontWeight.Bold)) { append(s.substring(i + 2, end)) }
                i = end + 2
            }
            s[i] == '`' && s.indexOf('`', i + 1) > 0 -> {
                val end = s.indexOf('`', i + 1)
                withStyle(SpanStyle(fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace)) { append(s.substring(i + 1, end)) }
                i = end + 1
            }
            else -> { append(s[i]); i++ }
        }
    }
}
