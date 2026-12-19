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
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color

private val Light = lightColorScheme(
    primary = Color(0xFF1F6B4F), onPrimary = Color.White, tertiary = Color(0xFFA86500),
    background = Color(0xFFF5F6F4), surface = Color(0xFFF5F6F4), surfaceContainerLow = Color.White,
    onBackground = Color(0xFF1D2521), onSurface = Color(0xFF1D2521), onSurfaceVariant = Color(0xFF5C6762),
    outline = Color(0xFF8A958F), outlineVariant = Color(0xFFD9DED9),
    secondaryContainer = Color(0xFFD5E8DE), onSecondaryContainer = Color(0xFF12402F),
)
private val Dark = darkColorScheme(
    primary = Color(0xFF7FCFAE), onPrimary = Color(0xFF0B2A1E), tertiary = Color(0xFFF0B14A),
    background = Color(0xFF151A18), surface = Color(0xFF151A18), surfaceContainerLow = Color(0xFF1E2522),
    onBackground = Color(0xFFE8ECE9), onSurface = Color(0xFFE8ECE9), onSurfaceVariant = Color(0xFFA0ABA5),
    outline = Color(0xFF6F7B75), outlineVariant = Color(0xFF35403B),
    secondaryContainer = Color(0xFF28493B), onSecondaryContainer = Color(0xFFCDEBDD),
)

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
        val store = settings(this)
        if (store.contains("local")) { // Version 1.1 searched by itself. Remove the job wishes and ads it stored.
            java.io.File(noBackupFilesDir, "jobs.json").delete()
            store.edit().remove("local").apply()
        }
        setContent {
            MaterialTheme(colorScheme = if (isSystemInDarkTheme()) Dark else Light) {
                Surface {
                    var server by remember { mutableStateOf(store.getString("server", null)) }
                    var editing by rememberSaveable { mutableStateOf(server == null) }
                    val address = server
                    LaunchedEffect(wanted) { if (wanted != 0L && server != null) editing = false }
                    if (editing || address == null) {
                        BackHandler(enabled = address != null) { editing = false }
                        ServerScreen(address ?: "", cancel = if (address == null) null else ({ editing = false })) {
                            store.edit().putString("server", it).apply()
                            server = it
                            editing = false
                        }
                    } else {
                        Pages(address, wanted, { wanted = 0 }) { editing = true }
                    }
                }
            }
        }
    }
}

@Composable
private fun Pages(server: String, wanted: Long, done: () -> Unit, changeServer: () -> Unit) {
    val api = remember(server) { Api(server) }
    val holder = rememberSaveableStateHolder()
    var open by rememberSaveable(server) { mutableLongStateOf(0) }
    var changes by rememberSaveable { mutableIntStateOf(0) }
    LaunchedEffect(wanted) {
        if (wanted != 0L) {
            open = wanted.coerceAtLeast(0)
            done()
        }
    }
    if (open == 0L) {
        // Keeps search, filters and the scroll position while an ad is open.
        holder.SaveableStateProvider("list $server") { ListScreen(api, changes, changeServer) { open = it } }
    } else {
        BackHandler { open = 0 }
        DetailScreen(api, server, open, close = { open = 0 }, show = { open = it }, changed = { changes++ })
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
