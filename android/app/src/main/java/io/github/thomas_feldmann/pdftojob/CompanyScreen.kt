package io.github.thomas_feldmann.pdftojob

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import kotlinx.coroutines.launch

/** The companies whose job boards this phone reads itself. */
@Composable
fun CompanyScreen(jobs: LocalJobs, back: () -> Unit, search: () -> Unit) = Sheet("Companies", back) {
    val scope = rememberCoroutineScope()
    var companies by remember { mutableStateOf(emptyList<Company>()) }
    var address by rememberSaveable { mutableStateOf("") }
    var message by rememberSaveable { mutableStateOf("") }
    var failed by rememberSaveable { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }

    fun run(action: suspend () -> String) {
        if (busy) return
        busy = true
        message = ""
        scope.launch {
            try {
                message = action()
                failed = false
            } catch (e: ApiError) {
                message = e.message ?: ""
                failed = true
            }
            runCatching { companies = jobs.companies() }
            busy = false
        }
    }
    fun add() = run {
        val (company, ads) = jobs.addCompany(address)
        address = ""
        "${company.name} was added. It has ${if (ads == 1) "1 ad" else "$ads ads"} at the moment."
    }

    LaunchedEffect(jobs) { runCatching { companies = jobs.companies() } }
    Text("Add a company that you would like to work for. The app then reads its job board together with the job sites.")
    OutlinedTextField(
        address, { address = it }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Address of the careers page") },
        supportingText = { Text("For example jobs.lever.co/company, or the page of the company that shows its jobs") },
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Done), keyboardActions = KeyboardActions { if (address.isNotBlank()) add() },
    )
    Button({ add() }, enabled = !busy && address.isNotBlank()) { Text(if (busy) "Please wait…" else "Add company") }
    if (message.isNotEmpty()) Text(message, color = if (failed) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface)
    if (companies.isNotEmpty()) {
        Title("Your companies")
        companies.forEach { company ->
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(company.name, Modifier.weight(1f))
                TextButton({ run { jobs.removeCompany(company); "${company.name} was removed. Ads that you saved, rated or gave a note stay." } }, enabled = !busy) { Text("Remove") }
            }
        }
        Button(search, enabled = !busy) { Text("Find jobs") }
    }
    Small("You see the ads that fit your job titles. It works with the job boards of Greenhouse, Lever, Ashby, SmartRecruiters, Personio, Recruitee, Workable and Workday. " +
        "The phone asks them directly. Only Workday gets your job title, to search for it.")
}
