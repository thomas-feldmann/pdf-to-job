@file:OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)

package io.github.thomas_feldmann.pdftojob

import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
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
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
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
    Scaffold(topBar = { Bar("PDF-to-Job") }) { inner ->
        Column(
            Modifier.padding(inner).imePadding().verticalScroll(rememberScrollState()).readable().padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Text(if (first) "Connect to your server" else "Server", style = MaterialTheme.typography.headlineSmall)
            Text("This app shows the ads from your own PDF-to-Job server. Start it on your computer or home server so that your home network can reach it:")
            Text("python3 -m pdftojob serve --host 0.0.0.0", style = MaterialTheme.typography.bodyMedium, fontFamily = FontFamily.Monospace)
            OutlinedTextField(
                input, { input = it }, Modifier.fillMaxWidth(), label = { Text("Address of the server") },
                placeholder = { Text("192.168.1.5:8080") }, singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Go),
                keyboardActions = KeyboardActions(onGo = { if (!busy) connect() }),
            )
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                InkButton(::connect, enabled = !busy && input.isNotBlank()) { Text("Connect") }
                LinkButton(cancel) { Text("Cancel") }
            }
            if (message.isNotEmpty()) Text(message)
            if (!first) Messages(local = false)
            Text("PDF-to-Job has no login. Use it only in a network you trust.", color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (!first) EdgeButton(withoutServer) { Text("Use your CV without a server") }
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
    var testing by rememberSaveable { mutableStateOf(false) } // The permission was asked for the test message.
    fun test() {
        message = if (Notify.test(context.applicationContext)) "The test notification was sent."
        else "Android does not allow notifications for this app. You can change this in the Android settings."
    }
    fun choose(value: Int) {
        scope.launch {
            message = try {
                Notify.choose(context.applicationContext, value)
                stars = value
                if (value == 0) "Notifications are off." else "Saved. New ads are reported from now on."
            } catch (e: ApiError) {
                "Not saved." + " ${e.message}"
            }
        }
    }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (testing) {
            testing = false
            test()
        } else if (granted) choose(asked)
        else message = "Android does not allow notifications for this app. You can change this in the Android settings."
    }
    Text("Notifications", Modifier.padding(top = 8.dp).semantics { heading() }, style = MaterialTheme.typography.headlineSmall)
    Text(if (local) "The app searches by itself about twice a day and reports new ads. Android decides the exact moment."
    else "The app asks your server every three hours for new ads, as long as it can reach it. The server itself must read the job boards regularly.")
    val off = "Off"
    Choice(if (stars == 0) off else "New ads: " + ratingName(stars), listOf(0 to off) + (3..5).map { it to ratingName(it) }) {
        asked = it
        if (it == 0 || Notify.allowed(context)) choose(it)
        else if (Build.VERSION.SDK_INT >= 33) permission.launch(Manifest.permission.POST_NOTIFICATIONS)
        else message = "Notifications for this app are turned off in the Android settings."
    }
    if (stars > 0) EdgeButton({
        scope.launch {
            busy = true
            message = if (local) "Searching…" else ""
            message = try {
                val count = Notify.check(context.applicationContext)
                if (!Notify.allowed(context)) "Android does not allow notifications for this app."
                else if (count == 0) "No new ads." else "Reported: " + count
            } catch (e: ApiError) {
                e.message ?: ""
            }
            busy = false
        }
    }, enabled = !busy) { Text("Check now") }
    EdgeButton({
        if (Notify.allowed(context)) test()
        else if (Build.VERSION.SDK_INT >= 33) {
            testing = true
            permission.launch(Manifest.permission.POST_NOTIFICATIONS)
        } else message = "Notifications for this app are turned off in the Android settings."
    }) { Text("Send a test notification") }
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
                else if (s.running) "Reading job sites… ${s.done + s.errors.size} of ${s.total} done."
                else "Finished: ${s.done} of ${s.total} sources read." +
                    if (s.errors.isEmpty()) "" else " Problems: " + s.errors.joinToString("; ")
                reload++
                if (s.running) delay(2_000) else fetching = false
            }
        } catch (e: ApiError) {
            progress = e.message ?: ""
            fetching = false
        }
    }

    fun fetch() {
        scope.launch {
            try {
                api.startFetch()
                fetching = true
            } catch (e: ApiError) {
                progress = e.message ?: ""
            }
        }
    }

    Scaffold(topBar = { Bar("PDF-to-Job") { LinkButton(openSettings) { Text("Settings") } } }, containerColor = MaterialTheme.colorScheme.surfaceContainerLow) { inner ->
        PullToRefreshBox(refreshing, { refreshing = true; reload++ }, Modifier.padding(top = inner.calculateTopPadding()).fillMaxSize()) {
            LazyColumn(
                Modifier.fillMaxSize().imePadding(), contentPadding = PaddingValues(bottom = inner.calculateBottomPadding()),
            ) {
                if (progress.isNotEmpty()) item("progress") {
                    Text(progress, Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.secondaryContainer).padding(16.dp, 10.dp), color = MaterialTheme.colorScheme.onSecondaryContainer)
                }
                item("filter") {
                    Column(Modifier.readable().padding(16.dp, 14.dp, 16.dp, 12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        val paper = MaterialTheme.colorScheme.surface
                        OutlinedTextField(
                            search, { search = it }, Modifier.fillMaxWidth(), singleLine = true, placeholder = { Text("Search title, company, text") },
                            colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = paper, unfocusedContainerColor = paper),
                        )
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                            Choice(ratingName(stars), (0..5).map { it to ratingName(it) }) { stars = it }
                            val any = "Any status"
                            Choice(if (status.isEmpty()) any else status, (listOf("") + Statuses).map { it to it.ifEmpty { any } }) { status = it }
                        }
                        val shown = jobs?.size
                        Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                error.ifEmpty { if (shown == null) "Loading…" else count(shown, "ad", "ads") }, Modifier.weight(1f),
                                color = if (error.isEmpty()) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.error,
                            )
                            InkButton(::fetch, enabled = !fetching) { Text("Look for new ads") }
                        }
                        val filtered = search.isNotEmpty() || stars > 0 || status.isNotEmpty()
                        if (api.local && shown == 0 && !fetching && error.isEmpty() && !filtered)
                            Text("Tap \"Look for new ads\" to search again, or change your job title in the settings.")
                        if (shown == 0 && error.isEmpty() && filtered) {
                            Text(emptyFilter(search.trim(), stars, status))
                            EdgeButton({ search = ""; stars = 0; status = "" }) { Text("Reset filter") }
                        }
                    }
                }
                items(jobs.orEmpty(), key = { it.id }) { job -> JobRow(job) { open(job.id) } }
            }
        }
    }
}

private fun ratingName(stars: Int) = when (stars) {
    0 -> "Any rating"
    1 -> "1 star and up"
    5 -> "5 stars"
    else -> "$stars stars and up"
}

/** Why the list is empty, such as "No ad with 5 stars. Loosen the filter?" */
private fun emptyFilter(search: String, stars: Int, status: String): String {
    val parts = listOfNotNull(
        when (stars) { 0 -> null; 5 -> "with 5 stars"; 1 -> "with 1 star or more"; else -> "with $stars stars or more" },
        status.takeIf { it.isNotEmpty() }?.let { "with status \"$it\"" },
        search.takeIf { it.isNotEmpty() }?.let { "containing \"$it\"" },
    )
    return "No ad " + parts.joinToString(" and ") + ". Loosen the filter?"
}

@Composable
private fun JobRow(job: Job, open: () -> Unit) {
    val grey = MaterialTheme.colorScheme.onSurfaceVariant
    Column(Modifier.readable().clickable(role = Role.Button, onClick = open)) {
        HorizontalDivider()
        Column(Modifier.padding(16.dp, 13.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                Text(job.title, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium, maxLines = 3, overflow = TextOverflow.Ellipsis)
                Stars(job.stars)
            }
            Text(listOf(job.company, job.location).filter { it.isNotBlank() }.joinToString(", "), maxLines = 2, overflow = TextOverflow.Ellipsis)
            val more = listOfNotNull(
                job.status.takeIf { it != "new" }?.let { it.replaceFirstChar { c -> c.uppercase() } },
                count(job.places - 1, "more place", "more places").takeIf { job.places > 1 },
                "Closed".takeIf { job.closed }, "From ${job.site}".takeIf { job.site.isNotEmpty() },
            )
            if (more.isNotEmpty()) Text(more.joinToString(", "), style = MaterialTheme.typography.bodySmall, color = grey)
        }
    }
}

@Composable
internal fun <T> Choice(label: String, options: List<Pair<T, String>>, choose: (T) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    Box {
        EdgeButton({ expanded = true }) { Text("$label ▾") }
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
                hint("Not saved." + " ${e.message}")
            }
        }
    }
    LaunchedEffect(id) { load() }
    Scaffold(topBar = { Bar("Ad", close) },
        snackbarHost = { SnackbarHost(hints, Modifier.imePadding()) }) { inner ->
        androidx.compose.runtime.key(id) {
            Column(
                Modifier.padding(inner).imePadding().verticalScroll(rememberScrollState()).readable().padding(20.dp, 22.dp),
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

    val words = hits(d.reasons)
    Text(marked(d.job.title, words), Modifier.semantics { heading() }, style = MaterialTheme.typography.headlineSmall)
    Text(d.facts, color = MaterialTheme.colorScheme.onSurfaceVariant)
    val applied = d.job.status !in listOf("new", "saved", "hidden")
    if (asked && !applied) {
        Text("Did you send your application?")
        InkButton({ save("status", "applied", "") }) { Text("Yes, mark as applied") }
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        if (d.url.isNotEmpty()) {
            if (applied) EdgeButton({ page(d.url) }) { Text("Open the ad") }
            else if (!asked) InkButton({ if (page(d.url)) asked = true }) { Text("Apply") }
            else EdgeButton({ page(d.url) }) { Text("Open the page again") }
        }
        if (cvPage != null) EdgeButton({ page(cvPage) }) { Text("CV for this job") }
    }
    if (d.job.site.isNotEmpty() && d.url.isNotEmpty()) LinkButton({ page(d.url) }, padding = PaddingValues(0.dp)) { Text("Source: " + d.job.site, color = MaterialTheme.colorScheme.tertiary) }
    HorizontalDivider(Modifier.padding(top = 8.dp), color = MaterialTheme.colorScheme.onSurface)
    Heading("Why this rating?")
    Stars(d.job.stars)
    if (d.reasons.isEmpty()) Text("No rule matched.") else Reasons(d.reasons)
    HorizontalDivider(Modifier.padding(top = 8.dp), color = MaterialTheme.colorScheme.onSurface)
    SelectionContainer(Modifier.padding(vertical = 8.dp)) { Text(marked(tidy(d.text).ifEmpty { "No text stored." }, words)) }
    HorizontalDivider(color = MaterialTheme.colorScheme.onSurface)
    Heading("Your notes")
    FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Choice("Status: ${d.job.status}", Statuses.map { it to it }) { save("status", it, "") }
        val automatic = "automatic"
        Choice("Your rating: " + (d.ownStars?.toString() ?: automatic), (listOf<Int?>(null) + (0..5)).map { it to (it?.toString() ?: automatic) }) { save("own_stars", it, "") }
    }
    OutlinedTextField(note, { note = it }, Modifier.fillMaxWidth(), label = { Text("Your note") }, minLines = 2)
    if (note != d.note) InkButton({ save("note", note, "Note saved.") }) { Text("Save note") }
    if (d.others.isNotEmpty()) {
        Heading("Same job in other places")
        FlowRow(horizontalArrangement = Arrangement.spacedBy(16.dp)) { d.others.forEach { (id, place) -> LinkButton({ show(id) }, padding = PaddingValues(0.dp)) { Text(place) } } }
    }
}

/** The points on the left and the words that brought them on the right. */
@Composable
private fun Reasons(lines: List<String>) = Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
    lines.map(::reason).forEach {
        Row(Modifier.semantics(mergeDescendants = true) {}, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            if (it.points.isNotEmpty()) Text(it.points, Modifier.widthIn(min = 44.dp), fontWeight = FontWeight.SemiBold)
            Text(marked("${it.word} ${it.rest}".trim(), if (it.good) listOf(it.word) else emptyList()))
        }
    }
}

@Composable
private fun Heading(text: String) {
    Text(text, Modifier.padding(top = 8.dp).semantics { heading() }, style = MaterialTheme.typography.titleMedium)
}
