package app.todo.core

import app.todo.core.Scanner.Companion.re

internal object QuickAddRecur {
    private const val B0 = "(?<![\\w])"
    private const val B1 = "(?![\\w])"
    private val WD = Lex.WD
    private val UNIT = mapOf("gun" to "daily", "hafta" to "weekly", "ay" to "monthly", "yil" to "yearly",
        "day" to "daily", "week" to "weekly", "month" to "monthly", "year" to "yearly")

    private fun r(freq: String, vararg kv: Pair<String, Any?>): MutableMap<String, Any?> =
        linkedMapOf<String, Any?>("freq" to freq, "interval" to 1).also { m -> kv.forEach { m[it.first] = it.second } }

    private class Spec(val re: Regex, val build: (MatchResult) -> MutableMap<String, Any?>)
    private fun s(p: String, b: (MatchResult) -> MutableMap<String, Any?>) = Spec(re(p), b)
    private fun wdOf(m: MatchResult) = Lex.WEEKDAYS.getValue(m.groupValues[1])

    private val specs = listOf(
        s("${B0}her ayin son is gunu$B1") { r("monthly", "business_day" to -1) },
        s("${B0}her ayin ilk is gunu$B1") { r("monthly", "business_day" to 1) },
        s("${B0}her ayin son ($WD)(?:si|i)?$B1") { r("monthly", "nth_weekday" to linkedMapOf("n" to -1, "weekday" to wdOf(it))) },
        s("${B0}her ayin (\\d{1,2})\\.?$B1") { r("monthly", "monthday" to it.groupValues[1].toInt()) },
        s("${B0}her ayin son gunu$B1") { r("monthly", "monthday" to -1) },
        s("${B0}every last ($WD)$B1") { r("monthly", "nth_weekday" to linkedMapOf("n" to -1, "weekday" to wdOf(it))) },
        s("${B0}every last (?:business|work) ?day$B1") { r("monthly", "business_day" to -1) },
        s("${B0}her (\\d+) (gun|hafta|ay|yil)(?:de|da|ta|te)? bir$B1") { r(UNIT.getValue(it.groupValues[2]), "interval" to it.groupValues[1].toInt()) },
        s("${B0}every (\\d+) (day|week|month|year)s?$B1") { r(UNIT.getValue(it.groupValues[2]), "interval" to it.groupValues[1].toInt()) },
        s("${B0}every other (day|week|month|year)$B1") { r(UNIT.getValue(it.groupValues[1]), "interval" to 2) },
        s("$B0(?:her is gunu|hafta ici her gun|every (?:week ?day|business day))$B1") { r("weekly", "weekdays" to listOf(0, 1, 2, 3, 4)) },
        s("$B0(?:her|every) ($WD)$B1") { r("weekly", "weekdays" to listOf(wdOf(it))) },
        s("$B0(?:her gun|every ?day|daily)$B1") { r("daily") },
        s("$B0(?:her hafta|every ?week|weekly)$B1") { r("weekly") },
        s("$B0(?:her ay|every ?month|monthly)$B1") { r("monthly") },
        s("$B0(?:her yil|every ?year|yearly|annually)$B1") { r("yearly") },
    )
    private val SKIP = re("$B0(?:tatilleri atla|skip holidays|tatiller haric)$B1")
    private val COMPLETION = re("$B0(?:tamamlandiktan sonra|after completion)$B1")

    /** Consumes recurrence phrases. Returns (rule or null, recurrence_text). */
    fun extract(sc: Scanner): Pair<MutableMap<String, Any?>?, String> {
        var rule: MutableMap<String, Any?>? = null
        val texts = ArrayList<String>()
        for (spec in specs) {
            if (rule != null) break
            val m = sc.find(spec.re) ?: continue
            rule = spec.build(m)
            texts.add(sc.take(m))
        }
        sc.find(SKIP)?.let { texts.add(sc.take(it)); rule?.set("skip_holidays", true) }
        sc.find(COMPLETION)?.let { texts.add(sc.take(it)); rule?.set("from_completion", true) }
        val text = texts.joinToString(" ") { t -> if (t.any { it.isLetter() } && t == t.uppercase()) t.lowercase() else t }.trim()
        return rule to text
    }
}
