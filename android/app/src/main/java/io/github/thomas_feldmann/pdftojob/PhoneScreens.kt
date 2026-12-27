@file:OptIn(ExperimentalMaterial3Api::class)

package io.github.thomas_feldmann.pdftojob

import android.content.ActivityNotFoundException
import android.content.Context
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private const val PRIVACY = "Your CV stays on this phone. The app sends only the job title and the country: directly to Himalayas, Jobicy and, for Sweden and all countries, Arbetsförmedlingen, and for the search on Adzuna to the PDF-to-Job server at feldmann-thomas.de, which passes them on to Adzuna and stores neither. From the other job sites (Remote OK, Working Nomads, GermanTechJobs, Berlin Startup Jobs, SwissDevJobs, DevITjobs and Feina Activa) it only fetches their newest ads, without any of your data. If you add companies, it also asks their job boards."
private const val ALL = "All countries"
private const val SOURCES = "The ads come from job sites: Adzuna (all kinds of jobs in many countries, Jobs by Adzuna), Himalayas, Jobicy, Remote OK and Working Nomads (remote jobs worldwide), GermanTechJobs and Berlin Startup Jobs (Germany), SwissDevJobs (Switzerland), DevITjobs (UK, USA, France, Netherlands), Arbetsförmedlingen (Sweden) and Feina Activa (Catalonia)."

/** A screen with a title bar and text that scrolls. */
@Composable
internal fun Sheet(title: String, back: (() -> Unit)?, content: @Composable ColumnScope.() -> Unit) {
    Scaffold(topBar = { Bar(title, back) }) { inner ->
        Column(
            Modifier.padding(inner).imePadding().verticalScroll(rememberScrollState()).readable().padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp), content = content,
        )
    }
}

@Composable
internal fun Title(text: String) = Text(text, Modifier.semantics { heading() }, style = MaterialTheme.typography.headlineSmall)

@Composable
internal fun Small(text: String) = Text(text, color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)

@Composable
fun WelcomeScreen(useCv: () -> Unit, useServer: () -> Unit) = Scaffold(topBar = { Bar("PDF-to-Job") }) { inner ->
    Column(Modifier.padding(inner).verticalScroll(rememberScrollState())) {
        Column(Modifier.readable().padding(20.dp, 28.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Text("Choose your CV.\nSee the jobs that fit.", Modifier.semantics { heading() }, style = MaterialTheme.typography.displaySmall)
            Text("The app reads your job title and skills from the PDF, finds job ads and rates them with up to five stars.")
            InkButton(useCv) { Text("Use your CV") }
        }
        Example()
        Column(Modifier.readable().padding(20.dp, 28.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Small(PRIVACY)
            Small(SOURCES)
            Text("Do you run PDF-to-Job on your own computer or home server? Then the app can show the ads from there.", Modifier.padding(top = 14.dp))
            EdgeButton(useServer) { Text("Connect to your own server") }
        }
    }
}

/** An ad as a sheet of paper on a yellow desk. Paper is white in the dark, too. */
@Composable
private fun Example() {
    val words = listOf("Linux", "backup", "Docker")
    Column(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.secondaryContainer).padding(24.dp, 34.dp, 24.dp, 14.dp), verticalArrangement = Arrangement.spacedBy(26.dp)) {
        Surface(Modifier.readable().rotate(-2f), color = Color.White, contentColor = Ink, shadowElevation = 6.dp) {
            Column {
                Box(Modifier.fillMaxWidth().height(6.dp).background(Ink))
                Column(Modifier.padding(20.dp, 16.dp, 20.dp, 20.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("★★★★★", Modifier.clearAndSetSemantics { contentDescription = "5 of 5 stars" })
                    Text(marked("Linux System Administrator", words, Marker), style = MaterialTheme.typography.titleLarge)
                    Text("Northwind Hosting, Exampleville")
                    Text(marked("You run our Debian servers, look after backup and help colleagues with Docker.", words, Marker))
                }
            }
        }
        Text("Example with invented data", Modifier.readable(), color = Ink, style = MaterialTheme.typography.bodySmall)
    }
}

/** Choose a PDF and check what was found in it. With edit, only the fields are shown. */
@Composable
fun CvScreen(current: Wishes?, edit: Boolean, back: () -> Unit, save: (Wishes) -> Unit) {
    val context = LocalContext.current
    var checking by rememberSaveable { mutableStateOf(edit) }
    var file by rememberSaveable { mutableStateOf<String?>(null) }
    var message by rememberSaveable { mutableStateOf("") }
    var title by rememberSaveable { mutableStateOf(current?.title ?: "") }
    var titles by rememberSaveable { mutableStateOf(current?.titles.lines()) }
    var skills by rememberSaveable { mutableStateOf(current?.skills.lines()) }
    var near by rememberSaveable { mutableStateOf(current?.near.lines()) }
    var country by rememberSaveable { mutableStateOf(current?.country ?: java.util.Locale.getDefault().country.takeIf { code -> Countries.any { it.code == code } } ?: "") }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { if (it != null) file = it.toString() }

    // The address of the file is remembered, so that reading starts again if the phone is turned.
    LaunchedEffect(file) {
        val uri = file ?: return@LaunchedEffect
        try {
            val found = readCv(context, Uri.parse(uri))
            title = found.title
            titles = found.titles.lines()
            skills = found.skills.lines()
            if (found.near.isNotEmpty() && near.isBlank()) near = found.near.lines() // A draft from the CV, the user can change it.
            message = if (found.title.isEmpty()) "No job title was found. Please enter it." else ""
        } catch (e: PdfError) {
            message = "${e.message} " + "You can fill in the fields yourself."
        }
        checking = true
        file = null
    }
    fun pick() {
        try {
            picker.launch(arrayOf("application/pdf"))
        } catch (e: ActivityNotFoundException) {
            message = "This phone has no app to choose files. You can fill in the fields yourself."
            checking = true
        }
    }

    if (file != null || !checking) {
        Sheet("PDF-to-Job", back) {
            Title("Use your CV")
            Text("Choose the PDF of your CV. The app looks for your job titles and skills, and you can correct them before the search.")
            InkButton(::pick, enabled = file == null) { Text("Choose PDF") }
            if (file != null) Text("Reading your CV…")
            LinkButton({ checking = true }, enabled = file == null, padding = PaddingValues(0.dp)) { Text("Fill in the fields without a PDF") }
            Small(PRIVACY)
        }
        return
    }
    Sheet("PDF-to-Job", back) {
        Title(if (edit) "Change your wishes" else "Check what was found")
        if (message.isNotEmpty()) Text(message, color = MaterialTheme.colorScheme.error)
        OutlinedTextField(title, { title = it }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Job title") },
            supportingText = { Text("The search uses this title.") })
        Lines("Earlier job titles", "One per line", titles) { titles = it }
        Lines("Skills", "One per line. Every skill named in an ad adds a little to its rating.", skills) { skills = it }
        Lines("Places nearby (optional)", "One per line. Ads from other places get at most 3 stars.", near) { near = it }
        Text("Country you want to work from")
        Choice(Countries.find { it.code == country }?.name ?: ALL,
            listOf("" to ALL) + Countries.map { it.code to it.name }) { country = it }
        InkButton({
            val wishes = Wishes(title.oneLine(), titles.entries(), skills.entries(), near.entries(), country)
            if (wishes.title.size !in 3..100) message = "Please enter a job title with 3 to 100 letters."
            else if (listOf(wishes.titles, wishes.skills, wishes.near).any { it.size > 100 }) message = "Please enter at most 100 lines in each field."
            else save(wishes)
        }) { Text("Find jobs") }
        Small(PRIVACY)
        Small(SOURCES)
    }
}

@Composable
private fun Lines(label: String, help: String, value: String, change: (String) -> Unit) {
    OutlinedTextField(value, change, Modifier.fillMaxWidth(), label = { Text(label) }, supportingText = { Text(help) }, minLines = 2, maxLines = 10)
}

private fun List<String>?.lines() = orEmpty().joinToString("\n")

private fun String.entries() = lines().map { it.oneLine() }.filter { it.isNotEmpty() }.distinct()

private suspend fun readCv(context: Context, uri: Uri): Wishes {
    val data = try {
        withContext(Dispatchers.IO) { context.contentResolver.openInputStream(uri)?.use { readLimited(it, MAX_PDF_BYTES) ?: throw PdfError("The file is larger than 20 MB.") } }
    } catch (e: CancellationException) {
        throw e
    } catch (e: PdfError) {
        throw e
    } catch (e: Exception) { // Other apps deliver the file, and their errors can be of any kind.
        null
    } ?: throw PdfError("The file cannot be opened.")
    val text = pdfText(context, data)
    return withContext(Dispatchers.Default) { parseCv(text) }
}

/** The settings of the mode without a server. */
@Composable
fun PhoneSettings(jobs: LocalJobs, back: () -> Unit, change: () -> Unit, choosePdf: () -> Unit, companies: () -> Unit, useServer: () -> Unit, licences: () -> Unit, deleted: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val wishes by produceState<Wishes?>(null, jobs) { value = try { jobs.wishes() } catch (e: ApiError) { null } }
    var asking by rememberSaveable { mutableStateOf(false) }
    Sheet("Settings", back) {
        Title("Your wishes")
        wishes?.let {
            Text(listOf(it.title, count(it.titles.size, "earlier title", "earlier titles"),
                count(it.skills.size, "skill", "skills"), count(it.near.size, "place", "places"),
                Countries.find { c -> c.code == it.country }?.name ?: ALL).joinToString(", "))
        }
        InkButton(change) { Text("Change your wishes") }
        EdgeButton(choosePdf) { Text("Choose another PDF") }
        Text("Companies", Modifier.padding(top = 8.dp).semantics { heading() }, style = MaterialTheme.typography.headlineSmall)
        Text("The app can also read the job boards of companies that you choose.")
        EdgeButton(companies) { Text("Choose companies") }
        Messages(local = true)
        Text("Server", Modifier.padding(top = 8.dp).semantics { heading() }, style = MaterialTheme.typography.headlineSmall)
        Text("The app can also show the ads from your own PDF-to-Job server. The ads on this phone are kept.")
        EdgeButton(useServer) { Text("Connect to your own server") }
        Text("Your data", Modifier.padding(top = 8.dp).semantics { heading() }, style = MaterialTheme.typography.headlineSmall)
        Text("$PRIVACY " + "The app does not keep the PDF. It stores your wishes and the ads, and no backup contains them.")
        EdgeButton({ asking = true }) { Text("Delete everything") }
        LinkButton(licences, padding = PaddingValues(0.dp)) { Text("Licences") }
    }
    if (asking) AlertDialog(
        { asking = false }, title = { Text("Delete everything?") },
        text = { Text("Your wishes, all ads, status, ratings and notes are deleted from this phone.") },
        confirmButton = {
            LinkButton({
                asking = false
                scope.launch {
                    Notify.forget(context.applicationContext)
                    jobs.deleteAll()
                    deleted()
                }
            }) { Text("Delete", color = MaterialTheme.colorScheme.error) }
        },
        dismissButton = { LinkButton({ asking = false }) { Text("Cancel") } },
    )
}


@Composable
fun LicencesScreen(back: () -> Unit) = Sheet("Licences", back) {
    val context = LocalContext.current
    val text = remember { context.resources.openRawResource(R.raw.licences).use { it.readBytes().decodeToString() } }
    text.split("\n\n").forEach { Text(it, style = MaterialTheme.typography.bodySmall) }
}
