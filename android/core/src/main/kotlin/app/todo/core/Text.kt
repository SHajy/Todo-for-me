package app.todo.core

/** Turkish-aware accent-free lowercase used for search and matching (same table as apps/core/text.py). */
object Text {
    private val map = mapOf(
        'İ' to 'i', 'I' to 'i', 'ı' to 'i', 'ş' to 's', 'Ş' to 's', 'ğ' to 'g', 'Ğ' to 'g',
        'ü' to 'u', 'Ü' to 'u', 'ö' to 'o', 'Ö' to 'o', 'ç' to 'c', 'Ç' to 'c',
    )

    fun fold(s: String?): String {
        val sb = StringBuilder((s ?: "").length)
        for (c in s ?: "") sb.append(map[c] ?: c)
        return sb.toString().lowercase()
    }

    /** Like fold but also maps the typographic apostrophe; one output char per input char (Python `normalize`). */
    fun normalize(s: String): String {
        val sb = StringBuilder(s.length)
        for (c in s) sb.append(if (c == '’') '\'' else (map[c] ?: c.lowercaseChar()))
        return sb.toString()
    }
}
