package io.github.thomas_feldmann.pdftojob

import android.Manifest
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.content.pm.PackageManager
import android.os.Build
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.util.concurrent.TimeUnit

private const val CHANNEL = "new-ads"
private const val WORK = "new-ads"
const val EXTRA_JOB = "job"
const val SHOW_LIST = -1L

fun settings(context: Context): SharedPreferences = context.getSharedPreferences("settings", Context.MODE_PRIVATE)

/**
 * Looks for new ads: asks the own server every three hours, or searches without a server every twelve hours.
 * There is no push service and no other company involved.
 */
object Notify {
    fun allowed(context: Context): Boolean =
        context.getSystemService(NotificationManager::class.java).areNotificationsEnabled() && (Build.VERSION.SDK_INT < 33 ||
            context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED)

    /** stars 0 turns the messages off. Ads that are already there cause no message. */
    suspend fun choose(context: Context, stars: Int) {
        val work = WorkManager.getInstance(context)
        if (stars == 0) {
            work.cancelUniqueWork(WORK)
            settings(context).edit().putInt("stars", 0).apply()
            return
        }
        val newest = newest(context, stars)
        settings(context).edit().putInt("stars", stars).putLong("newest", newest).apply()
        val hours = if (backend(context)?.local == true) 12L else 3L // The public job sites are asked less often.
        val request = PeriodicWorkRequestBuilder<NewAdsWorker>(hours, TimeUnit.HOURS).setInitialDelay(hours, TimeUnit.HOURS)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()).build()
        work.enqueueUniquePeriodicWork(WORK, ExistingPeriodicWorkPolicy.UPDATE, request)
    }

    /** Another server or this phone counts its ads differently, so start again from what is there. */
    suspend fun sourceChanged(context: Context) = choose(context, settings(context).getInt("stars", 0))

    private suspend fun newest(context: Context, stars: Int): Long {
        val ads = backend(context) ?: return 0
        if (ads is LocalJobs) ads.markSeen() // It keeps the number itself.
        return ads.jobs("", stars, "").maxOfOrNull { it.id } ?: 0
    }

    /** Stops the messages and forgets all settings. */
    fun forget(context: Context) {
        WorkManager.getInstance(context).cancelUniqueWork(WORK)
        context.getSystemService(NotificationManager::class.java).cancelAll()
        settings(context).edit().clear().apply()
    }

    /** Reports new ads and returns their number. */
    suspend fun check(context: Context): Int {
        val store = settings(context)
        val ads = backend(context) ?: return 0
        val stars = store.getInt("stars", 0)
        if (stars == 0) return 0
        val last = store.getLong("newest", 0)
        val found = if (ads is LocalJobs) {
            val errors = ads.search()
            ads.unseen(stars).also { if (it.isEmpty() && errors.isNotEmpty()) throw ApiError(errors.joinToString("; ") + ". Is the phone online?") }
        } else {
            ads.jobs("", stars, "").filter { it.id > last && it.status == "new" }
        }
        if (found.isEmpty() || !allowed(context)) return 0
        show(context, found)
        if (ads is LocalJobs) ads.markSeen() else store.edit().putLong("newest", found.maxOf { it.id }).apply()
        return found.size
    }

    /** Shows an invented ad at once, so that the user sees how a message looks. Returns false if Android does not allow it. */
    fun test(context: Context): Boolean {
        if (!allowed(context)) return false
        show(context, listOf(Job(0, "Linux System Administrator (example)", "Northwind Hosting", "Exampleville", 5, "new", false, 1)), test = true)
        return true
    }

    @SuppressLint("MissingPermission") // check() and test() ask allowed() first.
    private fun show(context: Context, jobs: List<Job>, test: Boolean = false) {
        val manager = context.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL, "New ads", NotificationManager.IMPORTANCE_DEFAULT))
        val first = jobs.first()
        val one = jobs.size == 1
        // The number makes the intents different. Otherwise Android would reuse the ad of an older message.
        val number = if (test) Int.MAX_VALUE else first.id.toInt()
        val intent = Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            .putExtra(EXTRA_JOB, if (one && !test) first.id else SHOW_LIST)
        val lines = Notification.InboxStyle()
        jobs.take(6).forEach { lines.addLine("${"★".repeat(it.stars)} ${it.title}, ${it.company}") }
        val message = Notification.Builder(context, CHANNEL).setSmallIcon(R.drawable.icon_line).setAutoCancel(true)
            .setContentTitle(if (one) first.title else "${jobs.size} new ads")
            .setContentText(if (one) "${"★".repeat(first.stars)} ${first.company}, ${first.location}" else jobs.joinToString(", ") { it.title })
            .setContentIntent(PendingIntent.getActivity(context, number, intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
        if (!one) message.setStyle(lines)
        manager.notify(number, message.build())
    }
}

class NewAdsWorker(context: Context, parameters: WorkerParameters) : CoroutineWorker(context, parameters) {
    override suspend fun doWork(): Result {
        try {
            Notify.check(applicationContext)
        } catch (e: ApiError) {
            // No network, not at home, or the server is off. The next run will find the same ads.
        }
        return Result.success()
    }
}
