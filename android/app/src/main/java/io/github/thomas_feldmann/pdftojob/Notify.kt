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

/** Asks the server every three hours for new ads. There is no push service and no other company involved. */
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
        val request = PeriodicWorkRequestBuilder<NewAdsWorker>(3, TimeUnit.HOURS).setInitialDelay(3, TimeUnit.HOURS)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()).build()
        work.enqueueUniquePeriodicWork(WORK, ExistingPeriodicWorkPolicy.UPDATE, request)
    }

    /** Another server counts its ads differently, so start again from what is there. */
    suspend fun serverChanged(context: Context) = choose(context, settings(context).getInt("stars", 0))

    private suspend fun newest(context: Context, stars: Int): Long {
        val server = settings(context).getString("server", null) ?: return 0
        return Api(server).jobs("", stars, "").maxOfOrNull { it.id } ?: 0
    }

    /** Reports new ads and returns their number. */
    suspend fun check(context: Context): Int {
        val store = settings(context)
        val server = store.getString("server", null) ?: return 0
        val stars = store.getInt("stars", 0)
        if (stars == 0) return 0
        val last = store.getLong("newest", 0)
        val found = Api(server).jobs("", stars, "").filter { it.id > last && it.status == "new" }
        if (found.isEmpty() || !allowed(context)) return 0
        show(context, found)
        store.edit().putLong("newest", found.maxOf { it.id }).apply()
        return found.size
    }

    @SuppressLint("MissingPermission") // check() asks allowed() first.
    private fun show(context: Context, jobs: List<Job>) {
        val manager = context.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL, "New ads", NotificationManager.IMPORTANCE_DEFAULT))
        val first = jobs.first()
        val one = jobs.size == 1
        // The number makes the intents different. Otherwise Android would reuse the ad of an older message.
        val number = first.id.toInt()
        val intent = Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            .putExtra(EXTRA_JOB, if (one) first.id else SHOW_LIST)
        val lines = Notification.InboxStyle()
        jobs.take(6).forEach { lines.addLine("${"★".repeat(it.stars)} ${it.title}, ${it.company}") }
        val message = Notification.Builder(context, CHANNEL).setSmallIcon(R.drawable.icon).setAutoCancel(true)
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
            // Not at home or the server is off. The next run will find the same ads.
        }
        return Result.success()
    }
}
