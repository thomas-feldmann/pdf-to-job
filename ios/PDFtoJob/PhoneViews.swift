import SwiftUI

/// The app without a server: it finds and keeps the ads on this phone.
enum Phone {
    static let jobs = LocalJobs(file: URL.applicationSupportDirectory.appending(path: "jobs.json"))
    static let privacy = "Your CV stays on this phone and is not stored. The app has no server. It sends only the job title and the country, directly to Himalayas, Jobicy and, for Sweden and all countries, Arbetsförmedlingen. If you add companies, it also asks their job boards."
}

/// Apple wants the privacy policy to be reachable in the app.
struct PrivacyLink: View {
    var body: some View {
        Link("Privacy policy", destination: URL(string: "https://feldmann-thomas.de/pdf-to-job-privacy.html")!)
    }
}

/// First screen: with a CV on this phone, or with a server.
struct StartView: View {
    var body: some View {
        Form {
            Section {
                Text("Choose the PDF of your CV and get job ads that fit. You need no account and no server.")
                NavigationLink("Use your CV") { WishesView() }.bold()
            } footer: {
                Text(Phone.privacy)
            }
            Section {
                NavigationLink("Connect to your own server") { ServerView() }
            } footer: {
                Text("For people who run PDF-to-Job on a computer at home.")
            }
            Section { PrivacyLink() }
        }
        .navigationTitle("PDF-to-Job")
    }
}

/// Reads the CV and lets the user check what the app looks for.
struct WishesView: View {
    @AppStorage("phone") private var phone = false
    @State private var title = ""
    @State private var titles = ""
    @State private var skills = ""
    @State private var near = ""
    @State private var country = ""
    @State private var choosing = false
    @State private var busy = false
    @State private var message = ""
    @State private var loaded = false

    var body: some View {
        Form {
            Section {
                Button("Choose PDF", systemImage: "doc.text") { choosing = true }.disabled(busy)
                if !message.isEmpty { Text(message) }
            } footer: {
                Text(Phone.privacy + " You can also fill in the fields yourself.")
            }
            Section("Job title") {
                TextField("For example Linux Administrator", text: $title).accessibilityIdentifier("title")
            }
            Section {
                Picker("Country you want to work from", selection: $country) {
                    Text("All countries").tag("")
                    ForEach(countries, id: \.code) { Text($0.name).tag($0.code) }
                }.pickerStyle(.navigationLink).accessibilityIdentifier("country")
            }
            list("Earlier job titles, one per line", $titles, "titles")
            list("Skills, one per line", $skills, "skills")
            Section {
                editor($near, "near")
            } header: {
                Text("Places nearby, one per line")
            } footer: {
                Text("Optional. Ads from other places get at most 3 stars, except remote jobs.")
            }
            Section {
                Button("Find jobs", action: find).bold().disabled(busy || wishes.title.count < 3)
            } footer: {
                Text("The app asks job sites: Himalayas, Jobicy, Remote OK and Working Nomads (remote jobs worldwide), GermanTechJobs and Berlin Startup Jobs (Germany), SwissDevJobs (Switzerland), DevITjobs (UK, USA, France, Netherlands), Arbetsförmedlingen (Sweden) and Feina Activa (Catalonia).")
            }
        }
        .navigationTitle("Your CV")
        .autocorrectionDisabled()
        .scrollDismissesKeyboard(.interactively)
        .fileImporter(isPresented: $choosing, allowedContentTypes: [.pdf]) { result in
            if case .success(let url) = result { read(url) }
        }
        .task {
            guard !loaded else { return }
            loaded = true
            let wishes = await Phone.jobs.wishes
            show(wishes)
            let region = Locale.current.region?.identifier ?? ""
            country = wishes.country ?? (wishes.title.isEmpty && countries.contains { $0.code == region } ? region : "")
        }
    }

    private func list(_ name: String, _ text: Binding<String>, _ identifier: String) -> some View {
        Section(name) { editor(text, identifier) }
    }

    private func editor(_ text: Binding<String>, _ identifier: String) -> some View {
        TextEditor(text: text).frame(minHeight: 80).accessibilityIdentifier(identifier)
    }

    private var wishes: Wishes {
        func lines(_ text: String) -> [String] { Array(text.split(whereSeparator: \.isNewline).map { String($0).stripped }.filter { !$0.isEmpty }.unique.prefix(100)) }
        return Wishes(title: String(title.words.joined(separator: " ").prefix(100)), titles: lines(titles), skills: lines(skills), near: lines(near), country: country)
    }

    private func show(_ wishes: Wishes) {
        title = wishes.title
        titles = wishes.titles.joined(separator: "\n")
        skills = wishes.skills.joined(separator: "\n")
        if !wishes.near.isEmpty { near = wishes.near.joined(separator: "\n") }
    }

    private func read(_ url: URL) {
        busy = true
        message = "Reading…"
        Task {
            do {
                let found = readCv(try await PdfReader.read(url))
                show(found)
                message = found.title.isEmpty ? "No job title was found. Please enter one." : "Please check what was found."
            } catch {
                message = error.localizedDescription
            }
            busy = false
        }
    }

    private func find() {
        busy = true
        Task {
            do {
                try await Phone.jobs.use(wishes)
                _ = try await Phone.jobs.startFetch()
                phone = true
                Navigation.shared.startAgain()
            } catch {
                message = "Not saved. \(error.localizedDescription)"
            }
            busy = false
        }
    }
}

/// Settings of the app without a server.
struct PhoneSettings: View {
    @Environment(\.dismiss) private var dismiss
    @AppStorage("phone") private var phone = true
    @State private var asking = false
    @State private var message = ""

    var body: some View {
        Form {
            Section {
                NavigationLink("Change your CV data") { WishesView() }
            } footer: {
                Text("Ads that you have saved, rated or given a note stay in the list.")
            }
            Section {
                NavigationLink("Companies") { CompaniesView() }
            } footer: {
                Text("The app can also read the job boards of companies that you choose.")
            }
            NotificationSection(explanation: "The app looks for new ads about twice a day. iOS decides the exact time and may wait much longer if you rarely open the app.")
            Section {
                NavigationLink("Connect to your own server") { ServerView() }
            }
            Section {
                Button("Delete everything", role: .destructive) { asking = true }
                if !message.isEmpty { Text(message) }
            } footer: {
                Text("Deletes your CV data, all ads and your notes from this phone.")
            }
            Section { PrivacyLink() }
        }
        .navigationTitle("Settings")
        .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
        .confirmationDialog("Delete your CV data, all ads and your notes?", isPresented: $asking, titleVisibility: .visible) {
            Button("Delete everything now", role: .destructive, action: delete)
        }
    }

    private func delete() {
        Task {
            do {
                try await Phone.jobs.deleteEverything()
                Notifier.turnOff()
                phone = false
                Navigation.shared.startAgain()
            } catch {
                message = "Not deleted. \(error.localizedDescription)"
            }
        }
    }
}
