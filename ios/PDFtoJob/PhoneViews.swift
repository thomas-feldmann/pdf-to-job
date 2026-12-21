import SwiftUI

/// The app without a server: it finds and keeps the ads on this phone.
enum Phone {
    static let jobs = LocalJobs(file: URL.applicationSupportDirectory.appending(path: "jobs.json"))
    static let privacy = "Your CV stays on this phone and is not stored. The app has no server. It sends only the job title and the country, directly to Himalayas, Jobicy and, for Sweden and all countries, Arbetsförmedlingen. From the other job sites (Remote OK, Working Nomads, GermanTechJobs, Berlin Startup Jobs, SwissDevJobs, DevITjobs and Feina Activa) it only fetches their newest ads, without any of your data. If you add companies, it also asks their job boards."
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
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                VStack(alignment: .leading, spacing: 16) {
                    Text("Choose your CV.\nSee the jobs that fit.").font(.groteskHeavy(34, .largeTitle)).tracking(-1).accessibilityAddTraits(.isHeader)
                    Text("The app reads your job title and skills from the PDF, finds job ads and rates them with up to five stars. You need no account and no server.")
                    NavigationLink("Use your CV") { WishesView() }.buttonStyle(InkButton())
                }
                .padding(.horizontal, 20).padding(.vertical, 28).readable()
                Example()
                VStack(alignment: .leading, spacing: 18) {
                    Text(Phone.privacy).small()
                    Text("Do you run PDF-to-Job on a computer at home? Then the app can show the ads from there.")
                    NavigationLink("Connect to your own server") { ServerView() }.buttonStyle(EdgeButton())
                    PrivacyLink().underline()
                }
                .padding(.horizontal, 20).padding(.vertical, 28).readable()
            }
        }
        .background(Color.paper)
        .navigationTitle("PDF-to-Job").navigationBarTitleDisplayMode(.inline)
        .toolbar { ToolbarItem(placement: .principal) { Brand() } }
    }
}

/// An ad as a sheet of paper on a yellow desk. Paper is white in the dark, too.
private struct Example: View {
    private let words = ["Linux", "backup", "Docker"]
    private let yellow = Color(UIColor(rgb: 0xFFE53B))

    var body: some View {
        VStack(alignment: .leading, spacing: 28) {
            VStack(alignment: .leading, spacing: 7) {
                Text("★★★★★").tracking(1).accessibilityLabel("5 of 5 stars")
                Text(marked("Linux System Administrator", words, marker: yellow)).font(.groteskHeavy(21))
                Text("Northwind Hosting, Exampleville")
                Text(marked("You run our Debian servers, look after backup and help colleagues with Docker.", words, marker: yellow))
            }
            .padding(20).frame(maxWidth: 420, alignment: .leading).background(.white)
            .overlay(alignment: .top) { Color.onMarker.frame(height: 6) }
            .shadow(color: .black.opacity(0.22), radius: 9, y: 5).rotationEffect(.degrees(-2)).frame(maxWidth: .infinity)
            Text("Example with invented data").font(.grotesk(14, .footnote))
        }
        .readable()
        .foregroundStyle(Color.onMarker).padding(.horizontal, 24).padding(.top, 34).padding(.bottom, 14)
        .frame(maxWidth: .infinity, alignment: .leading).background(Color.marker)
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
        List {
            Section {
                Button("Choose PDF") { choosing = true }.buttonStyle(InkButton()).disabled(busy)
                if !message.isEmpty { Text(message) }
            } footer: {
                Text(Phone.privacy + " You can also fill in the fields yourself.").small()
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
                Text("Optional. Ads from other places get at most 3 stars, except remote jobs.").small()
            }
            Section {
                Button("Find jobs", action: find).buttonStyle(InkButton()).disabled(busy || wishes.title.count < 3)
            } footer: {
                Text("The app asks job sites: Himalayas, Jobicy, Remote OK and Working Nomads (remote jobs worldwide), GermanTechJobs and Berlin Startup Jobs (Germany), SwissDevJobs (Switzerland), DevITjobs (UK, USA, France, Netherlands), Arbetsförmedlingen (Sweden) and Feina Activa (Catalonia).").small()
            }
        }
        .desk().navigationTitle("Your CV").navigationBarTitleDisplayMode(.inline)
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
        List {
            Section {
                NavigationLink("Change your CV data") { WishesView() }
            } footer: {
                Text("Ads that you have saved, rated or given a note stay in the list.").small()
            }
            Section {
                NavigationLink("Companies") { CompaniesView() }
            } footer: {
                Text("The app can also read the job boards of companies that you choose.").small()
            }
            NotificationSection(explanation: "The app looks for new ads about twice a day. iOS decides the exact time and may wait much longer if you rarely open the app.")
            Section {
                NavigationLink("Connect to your own server") { ServerView() }
            }
            Section {
                Button("Delete everything", role: .destructive) { asking = true }
                if !message.isEmpty { Text(message) }
            } footer: {
                Text("Deletes your CV data, all ads and your notes from this phone.").small()
            }
            Section { PrivacyLink() }
        }
        .desk().navigationTitle("Settings").navigationBarTitleDisplayMode(.inline)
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
