package app.todo.core

import app.todo.core.Scanner.Companion.re
import java.time.DateTimeException
import java.time.LocalDate
import java.time.LocalTime

internal object QuickAddDates {
    private const val B0 = "(?<![\\w.:/])"
    private const val B1 = "(?![\\w])"
    private val WD = Lex.WD
    private val MO = Lex.MO

    private fun nextWeekday(today: LocalDate, wd: Int): LocalDate =
        today.plusDays((Math.floorMod(wd - (today.dayOfWeek.value - 1) - 1, 7) + 1).toLong())

    private fun mk(y: Int, m: Int, d: Int): LocalDate? = try { LocalDate.of(y, m, d) } catch (e: DateTimeException) { null }

    private fun monthDay(today: LocalDate, d: Int, m: Int, y: Int?): LocalDate? {
        if (y != null) return mk(y, m, d)
        var cand = mk(today.year, m, d)
        if (cand != null && cand < today) cand = mk(today.year + 1, m, d)
        return cand
    }

    private class Pat(val re: Regex, val build: (MatchResult) -> LocalDate?)

    private fun p(pat: String, build: (MatchResult) -> LocalDate?) = Pat(re(pat), build)
    private fun MatchResult.g(i: Int) = groupValues[i]
    private fun MatchResult.gi(i: Int) = groups[i]?.value?.toInt()

    fun extractDate(sc: Scanner, today: LocalDate): LocalDate? {
        val monday = today.minusDays((today.dayOfWeek.value - 1).toLong())
        val pats = listOf(
            p("$B0(?:haftaya|gelecek hafta|next week|ensuing week) ($WD)$B1") { monday.plusDays(7L + Lex.WEEKDAYS.getValue(it.g(1))) },
            p("${B0}next ($WD)$B1") { nextWeekday(today, Lex.WEEKDAYS.getValue(it.g(1))) },
            p("${B0}in (\\d{1,3}) days?$B1") { today.plusDays(it.g(1).toLong()) },
            p("$B0(\\d{1,3}) (?:gun|day)s? (?:sonra|later)$B1") { today.plusDays(it.g(1).toLong()) },
            p("$B0(\\d{1,3}) (?:hafta|weeks?) (?:sonra|later)$B1") { today.plusWeeks(it.g(1).toLong()) },
            p("${B0}in (\\d{1,3}) weeks?$B1") { today.plusWeeks(it.g(1).toLong()) },
            p("$B0(?:obur gun|day after tomorrow)$B1") { today.plusDays(2) },
            p("$B0(?:bugun|today|tonight|bu aksam)$B1") { today },
            p("$B0(?:yarin|tomorrow|tmrw)$B1") { today.plusDays(1) },
            p("$B0(?:haftaya|gelecek hafta|next week)$B1") { today.plusDays(7) },
            p("$B0(?:bu |this )?($WD)$B1") { nextWeekday(today, Lex.WEEKDAYS.getValue(it.g(1))) },
            p("$B0(\\d{1,2})(?:\\.|st|nd|rd|th)? ($MO)(?: (\\d{4}))?$B1") {
                monthDay(today, it.gi(1)!!, Lex.MONTHS.getValue(it.g(2)), it.gi(3))
            },
            p("$B0($MO) (\\d{1,2})(?:st|nd|rd|th)?(?:,? (\\d{4}))?$B1") {
                monthDay(today, it.gi(2)!!, Lex.MONTHS.getValue(it.g(1)), it.gi(3))
            },
            p("$B0(\\d{4})-(\\d{2})-(\\d{2})$B1") { mk(it.gi(1)!!, it.gi(2)!!, it.gi(3)!!) },
            p("$B0(\\d{1,2})[./](\\d{1,2})(?:[./](\\d{4}))?$B1") { monthDay(today, it.gi(1)!!, it.gi(2)!!, it.gi(3)) },
        )
        for (pat in pats) for (m in sc.matches(pat.re)) {
            if (!sc.free(m)) continue
            val d = pat.build(m)
            if (d != null) { sc.take(m); return d }
        }
        return null
    }

    private const val SUF = "(?:['’]?(?:te|ta|de|da))?"

    private fun hm(h: String, mi: String?, ap: String?): LocalTime? {
        var hour = h.toInt(); val minute = mi?.takeIf { it.isNotEmpty() }?.toInt() ?: 0
        if (ap == "pm" && hour < 12) hour += 12 else if (ap == "am" && hour == 12) hour = 0
        return if (hour > 23 || minute > 59) null else LocalTime.of(hour, minute)
    }

    fun extractTime(sc: Scanner): LocalTime? {
        val pats = listOf(
            re("$B0(?:saat|at|@) ?(\\d{1,2})(?::(\\d{2}))? ?(am|pm)?$SUF$B1"),
            re("$B0(\\d{1,2}):(\\d{2})$SUF()()$B1"),
            re("$B0(\\d{1,2})(?::(\\d{2}))? ?(am|pm)$B1"),
        )
        for (pat in pats) for (m in sc.matches(pat)) {
            if (!sc.free(m)) continue
            val t = hm(m.groupValues[1], m.groups[2]?.value, m.groups[3]?.value?.takeIf { it.isNotEmpty() })
            if (t != null) { sc.take(m); return t }
        }
        return null
    }
}
