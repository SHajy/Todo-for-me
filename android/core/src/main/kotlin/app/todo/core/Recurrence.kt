package app.todo.core

import java.time.DayOfWeek
import java.time.LocalDate
import java.time.YearMonth

fun interface HolidayCalendar { fun isHoliday(d: LocalDate): Boolean }

/** Pure recurrence engine; port of apps/tasks/recurrence.py. Rules are JSON-shaped maps. */
object Recurrence {
    val FREQS = listOf("daily", "weekly", "monthly", "yearly")
    private const val MAX_ITER = 6000

    private fun int(v: Any?): Int? = (v as? Number)?.takeIf { it.toDouble() == Math.floor(it.toDouble()) }?.toInt()

    fun validateRule(rule: Map<String, Any?>?): Map<String, Any?> {
        require(rule != null && rule["freq"] in FREQS) { "freq must be one of " + FREQS.joinToString(", ") }
        val out = LinkedHashMap(rule)
        val iv = if (rule.containsKey("interval")) int(rule["interval"]) else 1
        require(iv != null && iv in 1..1000) { "interval must be an integer 1..1000" }
        out["interval"] = iv
        rule["weekdays"]?.let { w ->
            val l = (w as? List<*>)?.map { int(it) }
            require(l != null && l.isNotEmpty() && l.all { it != null && it in 0..6 }) { "weekdays must be a list of 0..6 (Mon=0)" }
            out["weekdays"] = l!!.filterNotNull().toSortedSet().toList()
        }
        rule["monthday"]?.let { m ->
            val v = int(m)
            require(v != null && v != 0 && v in -1..31) { "monthday must be 1..31 or -1" }
        }
        rule["nth_weekday"]?.let { nw ->
            val mp = nw as? Map<*, *>
            val n = int(mp?.get("n")); val wd = int(mp?.get("weekday"))
            require(n != null && n in listOf(-1, 1, 2, 3, 4, 5) && wd != null && wd in 0..6) { "nth_weekday needs n in -1,1..5 and weekday 0..6" }
        }
        rule["business_day"]?.let { b ->
            val v = int(b)
            require(v != null && v != 0 && v in -1..23) { "business_day must be -1 or 1..23" }
        }
        return out
    }

    private fun isBusiness(d: LocalDate, cal: HolidayCalendar?) =
        d.dayOfWeek.value <= 5 && !(cal != null && cal.isHoliday(d))

    private fun wd(d: LocalDate) = d.dayOfWeek.value - 1
    private fun days(y: Int, m: Int) = YearMonth.of(y, m).lengthOfMonth()

    private fun ym(base: LocalDate, k: Int): Pair<Int, Int> {
        val idx = base.year * 12 + base.monthValue - 1 + k
        return Math.floorDiv(idx, 12) to Math.floorMod(idx, 12) + 1
    }

    private fun nthWeekday(y: Int, m: Int, n: Int, w: Int): LocalDate {
        val last = days(y, m)
        if (n == -1 || n == 5) {
            var d = LocalDate.of(y, m, last)
            d = d.minusDays(Math.floorMod(wd(d) - w, 7).toLong())
            if (n == 5 && d.dayOfMonth <= 28) {
                d = LocalDate.of(y, m, last)
                d = d.minusDays(Math.floorMod(wd(d) - w, 7).toLong())
            }
            return d
        }
        val first = LocalDate.of(y, m, 1)
        return first.plusDays((Math.floorMod(w - wd(first), 7) + 7 * (n - 1)).toLong())
    }

    private fun businessDay(y: Int, m: Int, n: Int, cal: HolidayCalendar?): LocalDate {
        val ds = (1..days(y, m)).map { LocalDate.of(y, m, it) }.filter { isBusiness(it, cal) }
        if (ds.isEmpty()) return LocalDate.of(y, m, days(y, m))
        return if (n == -1) ds.last() else ds[minOf(n, ds.size) - 1]
    }

    private fun daily(iv: Int, anchor: LocalDate, floor: LocalDate) = sequence {
        var k = maxOf(1L, Math.floorDiv(floor.toEpochDay() - anchor.toEpochDay(), iv.toLong()) - 1)
        while (true) { yield(anchor.plusDays(k * iv)); k++ }
    }

    private fun weekly(rule: Map<String, Any?>, iv: Int, anchor: LocalDate, floor: LocalDate) = sequence {
        @Suppress("UNCHECKED_CAST")
        val wds = (rule["weekdays"] as? List<Any?>)?.map { (it as Number).toInt() } ?: listOf(wd(anchor))
        val monday = anchor.minusDays(wd(anchor).toLong())
        var k = maxOf(0L, Math.floorDiv(floor.toEpochDay() - monday.toEpochDay(), 7L * iv) - 1)
        while (true) {
            val week = monday.plusWeeks(k * iv)
            for (w in wds) { val d = week.plusDays(w.toLong()); if (d > anchor) yield(d) }
            k++
        }
    }

    private fun monthly(rule: Map<String, Any?>, iv: Int, anchor: LocalDate, floor: LocalDate, cal: HolidayCalendar?) = sequence {
        var k = maxOf(0, Math.floorDiv((floor.year - anchor.year) * 12 + floor.monthValue - anchor.monthValue, iv) - 1)
        while (true) {
            val (y, m) = ym(anchor, k * iv)
            val d = when {
                rule["nth_weekday"] != null -> {
                    val nw = rule["nth_weekday"] as Map<*, *>
                    nthWeekday(y, m, (nw["n"] as Number).toInt(), (nw["weekday"] as Number).toInt())
                }
                (rule["business_day"] as? Number)?.toInt()?.let { it != 0 } == true ->
                    businessDay(y, m, (rule["business_day"] as Number).toInt(), cal)
                else -> {
                    val md = (rule["monthday"] as? Number)?.toInt()?.takeIf { it != 0 } ?: anchor.dayOfMonth
                    val last = days(y, m)
                    LocalDate.of(y, m, if (md == -1) last else minOf(md, last))
                }
            }
            if (d > anchor) yield(d)
            k++
        }
    }

    private fun yearly(iv: Int, anchor: LocalDate) = sequence {
        var k = 1
        while (true) {
            val d = try { LocalDate.of(anchor.year + k * iv, anchor.monthValue, anchor.dayOfMonth) } catch (e: java.time.DateTimeException) { null }
            if (d != null) yield(d)
            k++
        }
    }

    /** First rhythm date after [prevDue] that is not before [today]; throws IllegalArgumentException on a bad rule. */
    fun nextDue(rule: Map<String, Any?>, prevDue: LocalDate, today: LocalDate, cal: HolidayCalendar? = null): LocalDate {
        val r = validateRule(rule)
        val fromCompletion = r["from_completion"] == true
        val anchor = if (fromCompletion) today else prevDue
        val iv = (r["interval"] as Number).toInt()
        val seq = when (r["freq"]) {
            "daily" -> daily(iv, anchor, today)
            "weekly" -> weekly(r, iv, anchor, today)
            "monthly" -> monthly(r, iv, anchor, today, cal)
            else -> yearly(iv, anchor)
        }
        for ((i, d) in seq.withIndex()) {
            if (i > MAX_ITER) break
            if (!fromCompletion && d < today) continue
            if (r["skip_holidays"] == true && cal != null && cal.isHoliday(d)) continue
            return d
        }
        throw IllegalArgumentException("could not compute next date")
    }
}
