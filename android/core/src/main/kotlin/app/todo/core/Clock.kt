package app.todo.core

import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter

/** Wire timestamps: fixed-width UTC `YYYY-MM-DDTHH:MM:SS.ffffffZ` (string order == time order). */
object Clock {
    private val fmt = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss.SSSSSS'Z'").withZone(ZoneOffset.UTC)

    /** The single seam tests replace. */
    @Volatile var source: () -> Instant = { Instant.now() }

    fun ts(i: Instant): String = fmt.format(i)
    fun nowTs(): String = ts(source())
    fun parse(ts: String): Instant = Instant.from(fmt.parse(ts))
}
