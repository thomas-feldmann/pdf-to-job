package io.github.thomas_feldmann.pdftojob

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private var wanted by mutableLongStateOf(0) // The ad of a notification, or SHOW_LIST

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        wanted = intent.getLongExtra(EXTRA_JOB, 0)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (savedInstanceState == null) wanted = intent.getLongExtra(EXTRA_JOB, 0)
        setContent {
            Look {
                Surface {
                    Main(wanted) { wanted = 0 }
                }
            }
        }
    }
}

/** Shows the screen that the user is at. Without a place, that is the list of ads. */
@Composable
private fun Main(wanted: Long, done: () -> Unit) {
    val context = LocalContext.current.applicationContext
    val store = settings(context)
    val scope = rememberCoroutineScope()
    var ads by remember { mutableStateOf(backend(context)) }
    var place by rememberSaveable { mutableStateOf(if (ads == null) "welcome" else "") }
    val phone = remember { localJobs(context) }
    val server = store.getString("server", null) ?: ""

    fun use(local: Boolean) {
        store.edit().putBoolean("local", local).apply()
        ads = backend(context)
        place = ""
        scope.launch {
            try {
                Notify.sourceChanged(context)
            } catch (e: ApiError) {
                // The list shows the same problem.
            }
        }
    }
    val back = { place = if (ads == null) "welcome" else if (ads is LocalJobs && place != "settings") "settings" else "" }

    LaunchedEffect(wanted) { if (wanted != 0L && ads != null) place = "" }
    BackHandler(enabled = place !in listOf("", "welcome"), onBack = back)
    when (place) {
        "welcome" -> WelcomeScreen({ place = "pdf" }) { place = "server" }
        "pdf", "wishes" -> {
            // The fields start with the saved wishes, so wait for them.
            val saved by produceState<Result<Wishes?>?>(null) { value = runCatching { phone.wishes() } }
            saved?.let { wishes ->
                CvScreen(wishes.getOrNull(), edit = place == "wishes", back) {
                    scope.launch {
                        phone.setWishes(it)
                        phone.startFetch()
                        use(local = true)
                    }
                }
            }
        }
        "settings" -> PhoneSettings(phone, back, { place = "wishes" }, { place = "pdf" }, { place = "companies" }, { place = "server" }, { place = "licences" }) {
            ads = null
            place = "welcome"
        }
        "companies" -> CompanyScreen(phone, back) {
            scope.launch {
                phone.startFetch()
                place = ""
            }
        }
        "licences" -> LicencesScreen(back)
        "server" -> ServerScreen(server, first = ads !is Api, back, {
            scope.launch { if (runCatching { phone.wishes() }.getOrNull() == null) place = "pdf" else use(local = true) }
        }) {
            val same = it == server && ads is Api
            store.edit().putString("server", it).apply()
            if (same) place = "" else use(local = false)
        }
        else -> ads?.let { Pages(it, if (it.local) "phone" else server, wanted, done) { place = if (ads is LocalJobs) "settings" else "server" } }
    }
}

@Composable
private fun Pages(api: Backend, name: String, wanted: Long, done: () -> Unit, openSettings: () -> Unit) {
    val holder = rememberSaveableStateHolder()
    var open by rememberSaveable(name) { mutableLongStateOf(0) }
    var changes by rememberSaveable { mutableIntStateOf(0) }
    LaunchedEffect(wanted) {
        if (wanted != 0L) {
            open = wanted.coerceAtLeast(0)
            done()
        }
    }
    if (open == 0L) {
        // Keeps search, filters and the scroll position while an ad is open.
        holder.SaveableStateProvider("list $name") { ListScreen(api, changes, openSettings) { open = it } }
    } else {
        BackHandler { open = 0 }
        DetailScreen(api, open, close = { open = 0 }, show = { open = it }, changed = { changes++ })
    }
}

/** Opens a web page in the browser. Other kinds of addresses from an ad are never opened. */
fun openPage(context: Context, url: String): Boolean {
    val uri = Uri.parse(url)
    if (uri.scheme?.lowercase() !in listOf("http", "https")) return false
    return try {
        context.startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
        true
    } catch (e: ActivityNotFoundException) {
        false
    }
}
