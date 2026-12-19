@file:OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)

package io.github.thomas_feldmann.pdftojob

import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private val Statuses = listOf("new", "saved", "applied", "interview", "offer", "rejected", "hidden")

@Composable
fun ServerScreen(current: String, first: Boolean, cancel: () -> Unit, withoutServer: () -> Unit, save: (String) -> Unit) {
    var input by rememberSaveable { mutableStateOf(current) }
    var message by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val focus = LocalFocusManager.current
    fun connect() {
        focus.clearFocus() // Closes the keyboard, which would cover the message below.
        val address = cleanAddress(input)
        if (address == null) {
            message = "This is not a valid address."
            return
        }
        busy = true
        message = "Connecting…"
        scope.launch {
            try {
                Api(address).fetchState()
                save(address)
            } catch (e: ApiError) {
                message = e.message ?: ""
            }
            busy = false
        }
    }
    Scaffold(topBar = { TopAppBar(title = { Text("PDF-to-Job") }) }) { inner ->
        Column(
            Modifier.padding(inner).imePadding().verticalScroll(rememberScrollState()).padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Text(if (first) "Connect to your server" else "Server", style = MaterialTheme.typography.headlineSmall)
            Text("This app shows the ads from your own PDF-to-Job server. Start it on your computer or home server so that your home network can reach it:")
            Text("python3 -m pdftojob serve --host 0.0.0.0", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.primary)
            OutlinedTextField(
                input, { input = it }, Modifier.fillMaxWidth(), label = { Text("Address of the server") },
                placeholder = { Text("192.168.1.5:8080") }, singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Go),
                keyboardActions = KeyboardActions(onGo = { if (!busy) connect() }),
            )
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(::connect, enabled = !busy && input.isNotBlank()) { Text("Connect") }
                TextButton(cancel) { Text("Cancel") }
            }
            if (message.isNotEmpty()) Text(message)
            if (!first) Messages(local = false)
            Text("PDF-to-Job has no login. Use it only in a network you trust.", color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (!first) OutlinedButton(withoutServer) { Text("Use your CV without a server") }
        }
    }
}

/** Choose from how many stars on a new ad causes a notification. */
@Composable
fun Messages(local: Boolean) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var stars by remember { mutableIntStateOf(settings(context).getInt("stars", 0)) }
    var message by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var asked by rememberSaveable { mutableIntStateOf(0) }
    fun choose(value: Int) {
        scope.launch {
            message = try {
                Notify.choose(context.applicationContext, value)
                stars = value
                if (value == 0) "Notifications are off." else "Saved. New ads are reported from now on."
            } catch (e: ApiError) {
                "Not saved. ${e.message}"
            }
        }
    }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) choose(asked) else message = "Android does not allow notifications for this app. You can change this in the Android settings."
    }
    Text("Notifications", Modifier.padding(top = 8.dp).semantics { heading() }, style = MaterialTheme.typography.headlineSmall)
    Text(if (local) "The app searches by itself about twice a day and reports new ads. Android decides the exact moment."
    else "The app asks your server every three hours for new ads, as long as it can reach it. The server itself must read the job boards regularly.")
    Choice(if (stars == 0) "Off" else "New ads: $stars stars and up", listOf(0 to "Off", 3 to "3 stars and up", 4 to "4 stars and up", 5 to "5 stars")) {
        asked = it
        if (it == 0 || Notify.allowed(context)) choose(it)
        else if (Build.VERSION.SDK_INT >= 33) permission.launch(Manifest.permission.POST_NOTIFICATIONS)
        else message = "Notifications for this app are turned off in the Android settings."
    }
    if (stars > 0) OutlinedButton({
        scope.launch {
            busy = true
            message = if (local) "Searching…" else ""
            message = try {
                val count = Notify.check(context.applicationContext)
                if (!Notify.allowed(context)) "Android does not allow notifications for this app."
                else if (count == 0) "No new ads." else "Reported: $count"
            } catch (e: ApiError) {
                e.message ?: ""
            }
            busy = false
        }
    }, enabled = !busy) { Text("Check now") }
    if (message.isNotEmpty()) Text(message)
}

@Composable
fun ListScreen(api: Backend, changes: Int, openSettings: () -> Unit, open: (Long) -> Unit) {
    var search by rememberSaveable { mutableStateOf("") }
    var stars by rememberSaveable { mutableIntStateOf(0) }
    var status by rememberSaveable { mutableStateOf("") }
    var jobs by remember { mutableStateOf<List<Job>?>(null) }
    var error by remember { mutableStateOf("") }
    var progress by rememberSaveable { mutableStateOf("") }
    var fetching by rememberSaveable { mutableStateOf(false) }
    var refreshing by remember { mutableStateOf(false) }
    var reload by remember { mutableIntStateOf(0) }
    val scope = rememberCoroutineScope()

    LaunchedEffect(search, stars, status, changes, reload) {
        if (jobs != null && !refreshing) delay(250) // Wait until the typing stops.
        try {
            jobs = api.jobs(search.trim(), stars, status)
            error = ""
        } catch (e: ApiError) {
            error = e.message ?: ""
        }
        refreshing = false
    }
    // "Find jobs" started a search. It may be over already, for example without a network.
    LaunchedEffect(Unit) { if (api.local && api.fetchState().total > 0) fetching = true }
    LaunchedEffect(fetching) {
        try {
            while (fetching) {
                val s = api.fetchState()
                progress = if (s.total == 0 && api.local) "" // The app was closed during the search.
                else if (s.running) "Reading job boards… ${s.done + s.errors.size} of ${s.total} done."
                else "Finished: ${s.done} of ${s.total} sources read." + if (s.errors.isEmpty()) "" else " Problems: ${s.errors.joinToString("; ")}"
                reload++
                if (s.running) delay(2_000) else fetching = false
            }
        } catch (e: ApiError) {
            progress = e.message ?: ""
            fetching = false
        }
    }

    Scaffold(topBar = {
        TopAppBar(title = { Text("PDF-to-Job") }, actions = {
            TextButton(enabled = !fetching, onClick = {
                scope.launch {
                    try {
                        api.startFetch()
                        fetching = true
                    } catch (e: ApiError) {
                        progress = e.message ?: ""
                    }
                }
            }) { Text("Look for new ads") }
            TextButton(openSettings) { Text("Settings") }
        })
    }) { inner ->
        PullToRefreshBox(refreshing, { refreshing = true; reload++ }, Modifier.padding(top = inner.calculateTopPadding()).fillMaxSize()) {
            LazyColumn(
                Modifier.fillMaxSize().imePadding(), verticalArrangement = Arrangement.spacedBy(8.dp),
                contentPadding = PaddingValues(16.dp, 4.dp, 16.dp, 16.dp + inner.calculateBottomPadding()),
            ) {
                item("filter") {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedTextField(search, { search = it }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Search title, company, text") })
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Choice(if (stars == 0) "Any rating" else "$stars stars and up", (0..5).map { it to if (it == 0) "Any rating" else "$it stars and up" }) { stars = it }
                            Choice(status.ifEmpty { "Any status" }, (listOf("") + Statuses).map { it to it.ifEmpty { "Any status" } }) { status = it }
                        }
                        if (progress.isNotEmpty()) Text(progress)
                        val count = jobs?.size
                        Text(
                            error.ifEmpty { if (count == null) "Loading…" else if (count == 1) "1 ad" else "$count ads" },
                            color = if (error.isEmpty()) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.error,
                        )
                        if (api.local && count == 0 && !fetching && error.isEmpty() && search.isEmpty() && stars == 0 && status.isEmpty())
                            Text("Tap \"Look for new ads\" to search again, or change your job title in the settings.")
                    }
                }
                items(jobs.orEmpty(), key = { it.id }) { job -> JobCard(job) { open(job.id) } }
            }
        }
    }
}

@Composable
private fun JobCard(job: Job, open: () -> Unit) {
    Card(
        open, Modifier.fillMaxWidth(), border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        colors = CardDefaults.cardColors(MaterialTheme.colorScheme.surfaceContainerLow),
    ) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text(job.title, style = MaterialTheme.typography.titleMedium, maxLines = 3, overflow = TextOverflow.Ellipsis)
            Text(listOf(job.company, job.location).filter { it.isNotBlank() }.joinToString(", "), color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                Stars(job.stars)
                val tags = listOfNotNull(job.status.takeIf { it != "new" }, "+${job.places - 1} more".takeIf { job.places > 1 }, "closed".takeIf { job.closed }, job.site.ifEmpty { null })
                if (tags.isNotEmpty()) Text(tags.joinToString(" · "), style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
            }
        }
    }
}

@Composable
private fun Stars(count: Int) {
    Text(
        "★".repeat(count) + "☆".repeat(5 - count), color = MaterialTheme.colorScheme.tertiary,
        modifier = Modifier.clearAndSetSemantics { contentDescription = "$count of 5 stars" },
    )
}

@Composable
internal fun <T> Choice(label: String, options: List<Pair<T, String>>, choose: (T) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    Box {
        OutlinedButton({ expanded = true }) { Text("$label ▾") }
        DropdownMenu(expanded, { expanded = false }) {
            options.forEach { (value, text) -> DropdownMenuItem({ Text(text) }, { expanded = false; choose(value) }) }
        }
    }
}

@Composable
fun DetailScreen(api: Backend, id: Long, close: () -> Unit, show: (Long) -> Unit, changed: () -> Unit) {
    var details by remember(id) { mutableStateOf<Details?>(null) }
    var message by remember(id) { mutableStateOf("Loading…") }
    val scope = rememberCoroutineScope()
    val hints = remember { SnackbarHostState() } // Visible at any scroll position
    fun hint(text: String) {
        scope.launch {
            hints.currentSnackbarData?.dismiss()
            hints.showSnackbar(text)
        }
    }
    suspend fun load() {
        try {
            details = api.details(id)
            message = ""
        } catch (e: ApiError) {
            message = e.message ?: ""
        }
    }
    fun save(field: String, value: Any?, done: String = "") {
        scope.launch {
            try {
                api.change(id, field, value)
                changed()
                load()
                if (done.isNotEmpty()) hint(done)
            } catch (e: ApiError) {
                hint("Not saved. ${e.message}")
            }
        }
    }
    LaunchedEffect(id) { load() }
    Scaffold(topBar = { TopAppBar(title = { Text("Ad") }, navigationIcon = { TextButton(close) { Text("Back") } }) },
        snackbarHost = { SnackbarHost(hints, Modifier.imePadding()) }) { inner ->
        androidx.compose.runtime.key(id) {
            Column(
                Modifier.padding(inner).imePadding().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp).padding(bottom = 24.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                if (message.isNotEmpty()) Text(message)
                details?.let { AdPage(it, api.cvPage(id), show, ::save, ::hint) }
            }
        }
    }
}

@Composable
private fun ColumnScope.AdPage(d: Details, cvPage: String?, show: (Long) -> Unit, save: (String, Any?, String) -> Unit, say: (String) -> Unit) {
    val context = LocalContext.current
    var asked by rememberSaveable { mutableStateOf(false) }
    var note by rememberSaveable(d.note) { mutableStateOf(d.note) }
    fun page(url: String) = openPage(context, url).also { if (!it) say("This address cannot be opened.") }

    Text(d.job.title, Modifier.semantics { heading() }, style = MaterialTheme.typography.headlineSmall)
    Text(d.facts, color = MaterialTheme.colorScheme.onSurfaceVariant)
    if (d.job.site.isNotEmpty() && d.url.isNotEmpty()) TextButton({ page(d.url) }, contentPadding = PaddingValues(0.dp)) { Text("Source: ${d.job.site}") }
    Stars(d.job.stars)
    val applied = d.job.status !in listOf("new", "saved", "hidden")
    if (asked && !applied) {
        Text("Did you send your application?")
        Button({ save("status", "applied", "") }) { Text("Yes, mark as applied") }
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        if (d.url.isNotEmpty()) {
            if (applied) OutlinedButton({ page(d.url) }) { Text("Open the ad") }
            else if (!asked) Button({ if (page(d.url)) asked = true }) { Text("Apply") }
            else OutlinedButton({ page(d.url) }) { Text("Open the page again") }
        }
        if (cvPage != null) OutlinedButton({ page(cvPage) }) { Text("CV for this job") }
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Choice("Status: ${d.job.status}", Statuses.map { it to it }) { save("status", it, "") }
        Choice("Your rating: ${d.ownStars ?: "automatic"}", (listOf<Int?>(null) + (0..5)).map { it to (it?.toString() ?: "automatic") }) { save("own_stars", it, "") }
    }
    if (d.others.isNotEmpty()) {
        Heading("Same job in other places")
        FlowRow { d.others.forEach { (id, place) -> TextButton({ show(id) }) { Text(place) } } }
    }
    Heading("Note")
    OutlinedTextField(note, { note = it }, Modifier.fillMaxWidth(), label = { Text("Your note") }, minLines = 2)
    if (note != d.note) Button({ save("note", note, "Note saved.") }) { Text("Save note") }
    Heading("Why this rating?")
    Column { if (d.reasons.isEmpty()) Text("No rule matched.") else d.reasons.forEach { Text(it) } }
    Heading("Ad")
    SelectionContainer { Text(d.text.ifEmpty { "No text stored." }) }
}

@Composable
private fun Heading(text: String) {
    Text(text, Modifier.padding(top = 8.dp).semantics { heading() }, style = MaterialTheme.typography.titleMedium)
}
