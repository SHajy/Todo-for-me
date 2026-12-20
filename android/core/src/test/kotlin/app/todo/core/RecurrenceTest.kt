package app.todo.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.temporal.ChronoUnit

/** Port of apps/tasks/tests/test_recurrence.py. */
class RecurrenceTest {
    private fun d(y: Int, m: Int, dd: Int) = LocalDate.of(y, m, dd)
    private fun due(rule: Map<String, Any?>, prev: LocalDate, today: LocalDate = prev, cal: HolidayCalendar? = null) =
        Recurrence.nextDue(rule, prev, today, cal)
    private fun cal(vararg days: LocalDate) = HolidayCalendar { it in days }

    @Test fun dailyBasic() = assertEquals(d(2026, 3, 2), due(mapOf("freq" to "daily"), d(2026, 3, 1)))
    @Test fun dailyIntervalLateKeepsRhythm() = assertEquals(d(2026, 3, 10), due(mapOf("freq" to "daily", "interval" to 3), d(2026, 3, 1), d(2026, 3, 8)))
    @Test fun dailyLateOnRhythmDay() = assertEquals(d(2026, 3, 10), due(mapOf("freq" to "daily", "interval" to 3), d(2026, 3, 1), d(2026, 3, 10)))
    @Test fun weeklyDefaultWeekday() = assertEquals(d(2026, 3, 9), due(mapOf("freq" to "weekly"), d(2026, 3, 2)))
    @Test fun weeklyMultiple() {
        val r = mapOf("freq" to "weekly", "weekdays" to listOf(0, 3))
        assertEquals(d(2026, 3, 5), due(r, d(2026, 3, 2))); assertEquals(d(2026, 3, 9), due(r, d(2026, 3, 5)))
    }
    @Test fun weeklyEveryTwo() = assertEquals(d(2026, 3, 16), due(mapOf("freq" to "weekly", "interval" to 2, "weekdays" to listOf(0)), d(2026, 3, 2)))
    @Test fun weekdaysSkipWeekend() = assertEquals(d(2026, 3, 9), due(mapOf("freq" to "weekly", "weekdays" to listOf(0, 1, 2, 3, 4)), d(2026, 3, 6)))
    @Test fun weeklyLateSkips() = assertEquals(d(2026, 3, 23), due(mapOf("freq" to "weekly", "weekdays" to listOf(0)), d(2026, 3, 2), d(2026, 3, 20)))
    @Test fun monthly31() {
        val r = mapOf("freq" to "monthly", "monthday" to 31)
        assertEquals(d(2026, 2, 28), due(r, d(2026, 1, 31))); assertEquals(d(2026, 3, 31), due(r, d(2026, 2, 28)))
        assertEquals(d(2026, 4, 30), due(r, d(2026, 3, 31)))
    }
    @Test fun monthlyDefaultDay() = assertEquals(d(2026, 6, 15), due(mapOf("freq" to "monthly"), d(2026, 5, 15)))
    @Test fun monthlyLeap() {
        val r = mapOf("freq" to "monthly", "monthday" to 29)
        assertEquals(d(2028, 2, 29), due(r, d(2028, 1, 29))); assertEquals(d(2027, 2, 28), due(r, d(2027, 1, 29)))
    }
    @Test fun monthlyIntervalCrossesYear() = assertEquals(d(2027, 2, 10), due(mapOf("freq" to "monthly", "interval" to 3), d(2026, 11, 10)))
    @Test fun monthlyLastDay() = assertEquals(d(2026, 2, 28), due(mapOf("freq" to "monthly", "monthday" to -1), d(2026, 1, 31)))
    @Test fun yearlyFeb29() = assertEquals(d(2028, 2, 29), due(mapOf("freq" to "yearly"), d(2024, 2, 29)))
    @Test fun yearlyRegular() = assertEquals(d(2027, 6, 1), due(mapOf("freq" to "yearly"), d(2026, 6, 1)))
    private val lastFri = mapOf("freq" to "monthly", "nth_weekday" to mapOf("n" to -1, "weekday" to 4))
    @Test fun lastFriday() = assertEquals(d(2026, 2, 27), due(lastFri, d(2026, 1, 30)))
    @Test fun lastFridaySameMonth() = assertEquals(d(2026, 1, 30), due(lastFri, d(2026, 1, 2)))
    @Test fun secondTuesday() = assertEquals(d(2026, 4, 14), due(mapOf("freq" to "monthly", "nth_weekday" to mapOf("n" to 2, "weekday" to 1)), d(2026, 3, 10)))
    @Test fun lastBusinessDay() {
        val r = mapOf("freq" to "monthly", "business_day" to -1)
        assertEquals(d(2026, 2, 27), due(r, d(2026, 1, 30))); assertEquals(d(2026, 3, 31), due(r, d(2026, 2, 27)))
    }
    @Test fun lastBusinessDayCalendar() = assertEquals(d(2026, 2, 26), due(mapOf("freq" to "monthly", "business_day" to -1), d(2026, 1, 30), cal = cal(d(2026, 2, 27))))
    @Test fun firstBusinessDay() {
        val r = mapOf("freq" to "monthly", "business_day" to 1)
        assertEquals(d(2026, 3, 2), due(r, d(2026, 2, 2))); assertEquals(d(2026, 4, 1), due(r, d(2026, 3, 2)))
    }
    @Test fun fromCompletionDaily() = assertEquals(d(2026, 3, 11), due(mapOf("freq" to "daily", "interval" to 3, "from_completion" to true), d(2026, 3, 1), d(2026, 3, 8)))
    @Test fun fromCompletionWeekly() = assertEquals(d(2026, 3, 15), due(mapOf("freq" to "weekly", "from_completion" to true), d(2026, 3, 1), d(2026, 3, 8)))
    @Test fun fromCompletionMonthly() = assertEquals(d(2026, 4, 8), due(mapOf("freq" to "monthly", "from_completion" to true), d(2026, 1, 1), d(2026, 3, 8)))
    @Test fun skipHolidays() = assertEquals(d(2026, 3, 4), due(mapOf("freq" to "daily", "skip_holidays" to true), d(2026, 3, 2), cal = cal(d(2026, 3, 3))))
    @Test fun skipHolidaysNoCalendar() = assertEquals(d(2026, 3, 3), due(mapOf("freq" to "daily", "skip_holidays" to true), d(2026, 3, 2)))
    @Test fun veryLate() {
        val r = mapOf("freq" to "daily", "interval" to 7)
        val n = due(r, d(2000, 1, 1), d(2026, 3, 1))
        assertTrue(n >= d(2026, 3, 1)); assertEquals(0L, ChronoUnit.DAYS.between(d(2000, 1, 1), n) % 7)
    }
    @Test fun farLateMonthly() = assertEquals(d(2026, 4, 15), due(mapOf("freq" to "monthly", "monthday" to 15), d(2020, 1, 15), d(2026, 3, 20)))

    @Test fun invalidRules() {
        listOf(emptyMap(), mapOf("freq" to "x"), mapOf("freq" to "daily", "interval" to 0),
            mapOf("freq" to "weekly", "weekdays" to listOf(7)),
            mapOf("freq" to "monthly", "nth_weekday" to mapOf("n" to 9, "weekday" to 1))).forEach { bad ->
            try { Recurrence.validateRule(bad); throw AssertionError("accepted $bad") } catch (e: IllegalArgumentException) { /* expected */ }
        }
    }
    @Test fun jsonNumbersAreAccepted() { // rules read back from storage carry Long values
        val r = Json.obj("""{"freq":"weekly","interval":1,"weekdays":[0]}""")
        assertEquals(d(2026, 3, 9), due(r, d(2026, 3, 2)))
    }
}
