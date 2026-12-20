package app.todo.core

internal object Lex {
    val WEEKDAYS = mapOf(
        "pazartesi" to 0, "sali" to 1, "carsamba" to 2, "persembe" to 3, "cuma" to 4, "cumartesi" to 5, "pazar" to 6,
        "monday" to 0, "tuesday" to 1, "wednesday" to 2, "thursday" to 3, "friday" to 4, "saturday" to 5, "sunday" to 6,
        "mon" to 0, "tue" to 1, "tues" to 1, "wed" to 2, "thu" to 3, "thur" to 3, "thurs" to 3, "fri" to 4, "sat" to 5, "sun" to 6,
    )
    val MONTHS = mapOf(
        "ocak" to 1, "subat" to 2, "mart" to 3, "nisan" to 4, "mayis" to 5, "haziran" to 6, "temmuz" to 7,
        "agustos" to 8, "eylul" to 9, "ekim" to 10, "kasim" to 11, "aralik" to 12,
        "january" to 1, "february" to 2, "march" to 3, "april" to 4, "may" to 5, "june" to 6, "july" to 7,
        "august" to 8, "september" to 9, "october" to 10, "november" to 11, "december" to 12,
        "jan" to 1, "feb" to 2, "mar" to 3, "apr" to 4, "jun" to 6, "jul" to 7, "aug" to 8, "sep" to 9, "sept" to 9,
        "oct" to 10, "nov" to 11, "dec" to 12,
    )

    /** Regex alternation, longest first so 'pazartesi' wins over 'pazar'. */
    private fun alt(words: Collection<String>) = "(?:" + words.sortedByDescending { it.length }.joinToString("|") + ")"

    val WD = alt(WEEKDAYS.keys)
    val MO = alt(MONTHS.keys)
}
