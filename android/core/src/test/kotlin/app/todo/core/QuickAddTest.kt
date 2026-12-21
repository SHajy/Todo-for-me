package app.todo.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.LocalTime

/** Port of apps/tasks/tests/test_parser.py (the Python tests are the spec). */
class QuickAddTest {
    private val today = LocalDate.of(2026, 3, 4) // Wednesday
    private fun p(t: String) = QuickAdd.parse(t, today)
    private fun d(y: Int, m: Int, dd: Int) = LocalDate.of(y, m, dd)
    private fun t(h: Int, m: Int) = LocalTime.of(h, m)

    @Test fun fullExample() {
        val r = p("yarın 10:00 müşteriyi ara #satış !1 @ahmet")
        assertEquals("müşteriyi ara", r.title)
        assertEquals(d(2026, 3, 5), r.dueDate); assertEquals(t(10, 0), r.dueTime)
        assertEquals("satış", r.project); assertEquals(1, r.priority); assertEquals(listOf("ahmet"), r.labels)
    }

    @Test fun plainTitle() {
        val r = p("süt al")
        assertEquals("süt al", r.title); assertNull(r.dueDate); assertNull(r.dueTime)
        assertEquals(4, r.priority); assertTrue(r.labels.isEmpty()); assertNull(r.project)
    }

    @Test fun bugun() = assertEquals(today, p("rapor yaz bugün").dueDate)
    @Test fun yarinDotlessI() { val r = p("YARIN doktor"); assertEquals(d(2026, 3, 5), r.dueDate); assertEquals("doktor", r.title) }
    @Test fun yarinAscii() = assertEquals(d(2026, 3, 5), p("yarin doktor").dueDate)
    @Test fun odurGun() = assertEquals(d(2026, 3, 6), p("öbür gün toplantı").dueDate)
    @Test fun haftaya() { val r = p("haftaya rapor"); assertEquals(d(2026, 3, 11), r.dueDate); assertEquals("rapor", r.title) }
    @Test fun haftayaWeekday() = assertEquals(d(2026, 3, 13), p("haftaya cuma rapor").dueDate)
    @Test fun weekdayNext() = assertEquals(d(2026, 3, 9), p("pazartesi toplantı").dueDate)
    @Test fun weekdaySameDayNextWeek() = assertEquals(d(2026, 3, 11), p("çarşamba spor").dueDate)
    @Test fun weekdayAscii() = assertEquals(d(2026, 3, 11), p("carsamba spor").dueDate)
    @Test fun pazarVsPazartesi() { assertEquals(d(2026, 3, 8), p("pazar gezi").dueDate); assertEquals(d(2026, 3, 9), p("pazartesi gezi").dueDate) }
    @Test fun buCuma() { val r = p("bu cuma rapor"); assertEquals(d(2026, 3, 6), r.dueDate); assertEquals("rapor", r.title) }
    @Test fun dayMonthTr() { val r = p("15 kasım fatura öde"); assertEquals(d(2026, 11, 15), r.dueDate); assertEquals("fatura öde", r.title) }
    @Test fun pastRollsToNextYear() = assertEquals(d(2027, 2, 1), p("1 şubat vergi").dueDate)
    @Test fun monthAscii() = assertEquals(d(2027, 2, 10), p("10 subat vergi").dueDate)
    @Test fun dayMonthYear() = assertEquals(d(2027, 3, 3), p("3 mart 2027 sınav").dueDate)
    @Test fun invalidDateNotConsumed() { val r = p("31 şubat toplantı"); assertNull(r.dueDate); assertTrue("31" in r.title) }
    @Test fun timeSaat() { val r = p("saat 14 toplantı"); assertEquals(t(14, 0), r.dueTime); assertEquals("toplantı", r.title); assertEquals(today, r.dueDate) }
    @Test fun timeSaatSuffix() { val r = p("yarın saat 9'da koşu"); assertEquals(t(9, 0), r.dueTime); assertEquals("koşu", r.title) }
    @Test fun timeColon() { val r = p("toplantı 14:30"); assertEquals(t(14, 30), r.dueTime); assertEquals("toplantı", r.title) }
    @Test fun bareNumberNotTime() { val r = p("3 elma al"); assertEquals("3 elma al", r.title); assertNull(r.dueTime); assertNull(r.dueDate) }
    @Test fun bareNumberWithDate() { val r = p("yarın 3 elma al"); assertEquals("3 elma al", r.title); assertNull(r.dueTime) }
    @Test fun invalidTimeIgnored() = assertNull(p("saat 25 gel").dueTime)
    @Test fun priorityBang() { val r = p("rapor !2"); assertEquals(2, r.priority); assertEquals("rapor", r.title) }
    @Test fun priorityP() = assertEquals(1, p("p1 rapor").priority)
    @Test fun priorityInsideWordIgnored() = assertEquals(4, p("ap1 test").priority)
    @Test fun multipleLabels() { val r = p("rapor @iş @acil"); assertEquals(listOf("iş", "acil"), r.labels); assertEquals("rapor", r.title) }
    @Test fun labelDedup() = assertEquals(listOf("iş"), p("x @iş @İş").labels)
    @Test fun projectQuoted() { val r = p("rapor #\"Ana Proje\" yarın"); assertEquals("Ana Proje", r.project); assertEquals("rapor", r.title) }
    @Test fun projectSimple() = assertEquals("ev", p("rapor #ev").project)
    @Test fun emailAtNotLabel() { val r = p("mail ahmet@x.com"); assertTrue(r.labels.isEmpty()); assertTrue("ahmet@x.com" in r.title) }
    @Test fun hashInsideWord() = assertNull(p("c#sharp öğren").project)

    @Test fun herGun() {
        val r = p("her gün su iç")
        assertEquals("daily", r.recurrence!!["freq"]); assertEquals(today, r.dueDate)
        assertEquals("su iç", r.title); assertEquals("her gün", r.recurrenceText)
    }
    @Test fun herHafta() = assertEquals("weekly", p("her hafta rapor").recurrence!!["freq"])
    @Test fun herPazartesi() {
        val r = p("her pazartesi toplantı")
        assertTrue(Json.same(mapOf("freq" to "weekly", "interval" to 1, "weekdays" to listOf(0)), r.recurrence))
        assertEquals(d(2026, 3, 9), r.dueDate); assertEquals("toplantı", r.title)
    }
    @Test fun herAy() = assertEquals("monthly", p("her ay kira").recurrence!!["freq"])
    @Test fun herIsGunu() { val r = p("her iş günü rapor"); assertEquals(listOf(0, 1, 2, 3, 4), r.recurrence!!["weekdays"]); assertEquals("rapor", r.title) }
    @Test fun her3Gunde() {
        val r = p("her 3 günde bir ilaç")
        assertEquals("daily", r.recurrence!!["freq"]); assertEquals(3, r.recurrence!!["interval"]); assertEquals("ilaç", r.title)
    }
    @Test fun herAyinSonCumasi() {
        val r = p("her ayın son cuması rapor")
        assertTrue(Json.same(mapOf("n" to -1, "weekday" to 4), r.recurrence!!["nth_weekday"])); assertEquals(d(2026, 3, 27), r.dueDate)
    }
    @Test fun herAyinSonIsGunu() { val r = p("her ayın son iş günü fatura"); assertEquals(-1, r.recurrence!!["business_day"]); assertEquals(d(2026, 3, 31), r.dueDate) }
    @Test fun tatilleriAtla() { val r = p("her gün spor tatilleri atla"); assertEquals(true, r.recurrence!!["skip_holidays"]); assertEquals("spor", r.title) }
    @Test fun recurrenceExplicitDate() { val r = p("her hafta rapor yarın"); assertEquals("weekly", r.recurrence!!["freq"]); assertEquals(d(2026, 3, 5), r.dueDate) }
    @Test fun recurrenceWithTime() { val r = p("her gün 08:00 ilaç"); assertEquals(t(8, 0), r.dueTime); assertEquals("daily", r.recurrence!!["freq"]) }

    @Test fun enTomorrow() { val r = p("call mom tomorrow"); assertEquals(d(2026, 3, 5), r.dueDate); assertEquals("call mom", r.title) }
    @Test fun enTodayAt() { val r = p("lunch today at 12:30"); assertEquals(today, r.dueDate); assertEquals(t(12, 30), r.dueTime); assertEquals("lunch", r.title) }
    @Test fun enPm() = assertEquals(t(18, 0), p("gym tomorrow 6pm").dueTime)
    @Test fun enWeekday() = assertEquals(d(2026, 3, 6), p("review friday").dueDate)
    @Test fun enMonthDay() = assertEquals(d(2026, 3, 20), p("tax march 20").dueDate)
    @Test fun enNextWeek() = assertEquals(d(2026, 3, 11), p("plan next week").dueDate)
    @Test fun enEveryDay() { val r = p("every day stretch"); assertEquals("daily", r.recurrence!!["freq"]); assertEquals("stretch", r.title) }
    @Test fun enEveryWeekday() = assertEquals(listOf(0, 1, 2, 3, 4), p("every weekday standup").recurrence!!["weekdays"])
    @Test fun enEveryLastFriday() = assertTrue(Json.same(mapOf("n" to -1, "weekday" to 4), p("every last friday report").recurrence!!["nth_weekday"]))
    @Test fun enEveryMonday() = assertEquals(listOf(0), p("every monday sync").recurrence!!["weekdays"])
    @Test fun enEvery2Weeks() { val r = p("every 2 weeks clean"); assertEquals("weekly", r.recurrence!!["freq"]); assertEquals(2, r.recurrence!!["interval"]) }
    @Test fun inNDays() = assertEquals(d(2026, 3, 7), p("in 3 days renew").dueDate)
    @Test fun nGunSonra() = assertEquals(d(2026, 3, 9), p("5 gün sonra ara").dueDate)
    @Test fun emptyAndOnlyTokens() { assertEquals("", p("").title); assertEquals("", p("yarın !1 @x").title) }
    @Test fun whitespaceCollapsed() = assertEquals("rapor yaz", p("  rapor   yaz  ").title)
    @Test fun titlePreservesCase() = assertEquals("İSTANBUL Çay", p("İSTANBUL Çay yarın").title)

    @Test fun caseInsensitive() {
        assertEquals(d(2026, 3, 5), p("YARIN ARA").dueDate); assertEquals(today, p("Bugün ARA").dueDate)
        assertEquals(d(2026, 3, 10), p("SALI ara").dueDate); assertEquals(d(2026, 3, 5), p("PERŞEMBE ara").dueDate)
    }
}
