package io.github.thomas_feldmann.pdftojob

import org.junit.Assert.assertEquals
import org.junit.Test

class MarksTest {
    private val reasons = listOf("+2.5 title: Linux", "+0.5 text: C++", "+0.5 close by: Sampleton", "+0.5 remote", "-2 title: senior", "too far away: at most 3 stars")

    @Test fun reasons() = assertEquals(
        listOf(
            Reason("+2.5", "Linux", "in the title"), Reason("+0.5", "C++", "in the ad"), Reason("+0.5", "Sampleton", "is close by"),
            Reason("+0.5", "", "remote"), Reason("-2", "senior", "in the title"), Reason("", "", "too far away: at most 3 stars"),
        ),
        reasons.map(::reason),
    )

    @Test fun hits() = assertEquals(listOf("Linux", "C++"), hits(reasons))

    @Test fun tidy() = assertEquals("One\nTwo\n  three", tidy(" One\n\u00A0Two\n  three"))

    @Test fun marks() {
        val text = "LINUX, Linuxer and C++. Arch Linux"
        assertEquals(listOf("LINUX", "C++", "Arch Linux"), marks(text, listOf("Linux", "C++", "Arch Linux")).map { text.substring(it) })
        assertEquals(emptyList<IntRange>(), marks(text, emptyList()))
    }
}
