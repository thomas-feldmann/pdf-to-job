package io.github.thomas_feldmann.pdftojob

import android.content.Context

/** What the screens need. The ads come from a server (Api) or from this phone (LocalJobs). */
interface Backend {
    /** True if this phone searches by itself. */
    val local: Boolean
    suspend fun jobs(search: String, stars: Int, status: String): List<Job>
    suspend fun details(id: Long): Details
    suspend fun change(id: Long, field: String, value: Any?)
    suspend fun startFetch(): FetchState
    suspend fun fetchState(): FetchState

    /** The page with the CV for an ad. Only a server has one. */
    fun cvPage(id: Long): String?
}

private var phone: LocalJobs? = null

/** The ads on this phone. There is only one object, because the screens and the notifications use the same file. */
@Synchronized
fun localJobs(context: Context): LocalJobs =
    phone ?: LocalJobs(java.io.File(context.applicationContext.noBackupFilesDir, "jobs.json")).also { phone = it }

/** What the user chose, or null if nothing is set up yet. */
fun backend(context: Context): Backend? {
    val store = settings(context)
    return if (store.getBoolean("local", false)) localJobs(context) else store.getString("server", null)?.let(::Api)
}
