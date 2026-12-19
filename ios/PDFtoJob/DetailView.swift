import SwiftUI

struct DetailView: View {
    let api: any JobSource
    let id: Int
    let changed: () -> Void
    @Environment(\.openURL) private var openURL
    @State private var details: Details?
    @State private var message = "Loading…"
    @State private var note = ""
    @State private var asked = false
    @State private var problem: String?

    var body: some View {
        Form {
            if let d = details {
                content(d)
            } else {
                Text(message)
            }
        }
        .navigationTitle("Ad").navigationBarTitleDisplayMode(.inline)
        .scrollDismissesKeyboard(.interactively)
        .task { await load() }
        .alert("Something went wrong", isPresented: Binding(get: { problem != nil }, set: { if !$0 { problem = nil } })) {
            Button("OK") {}
        } message: {
            Text(problem ?? "")
        }
    }

    @ViewBuilder
    private func content(_ d: Details) -> some View {
        let applied = !["new", "saved", "hidden"].contains(d.job.status)
        Section {
            VStack(alignment: .leading, spacing: 6) {
                Text(d.job.title).font(.title2.bold()).accessibilityAddTraits(.isHeader)
                Text(d.facts).foregroundStyle(.secondary)
                if !d.job.site.isEmpty, !d.url.isEmpty { Button("Source: \(d.job.site)") { open(d.url) }.buttonStyle(.borderless) }
                Stars(count: d.job.stars)
            }
            if asked && !applied {
                Text("Did you send your application?")
                Button("Yes, mark as applied") { save(.status("applied")) }.bold()
            }
            if !d.url.isEmpty {
                if applied {
                    Button("Open the ad") { open(d.url) }
                } else {
                    Button(asked ? "Open the page again" : "Apply") { if open(d.url) { asked = true } }.bold(!asked)
                }
            }
            if let page = api.cvPage(d.job.id) { Button("CV for this job") { open(page) } }
        }
        Section {
            Picker("Status", selection: Binding(get: { d.job.status }, set: { save(.status($0)) })) {
                ForEach(statuses, id: \.self) { Text($0).tag($0) }
            }
            Picker("Your rating", selection: Binding(get: { d.ownStars }, set: { save(.ownStars($0)) })) {
                Text("automatic").tag(Int?.none)
                ForEach(0..<6) { Text("\($0)").tag(Int?.some($0)) }
            }
        }
        if !d.others.isEmpty {
            Section("Same job in other places") {
                ForEach(d.others) { NavigationLink($0.place, value: $0.id) }
            }
        }
        Section("Note") {
            TextField("Your note", text: $note, axis: .vertical).lineLimit(2...)
            if note != d.note { Button("Save note") { save(.note(note)) } }
        }
        Section("Why this rating?") {
            Text(d.reasons.isEmpty ? "No rule matched." : d.reasons.joined(separator: "\n"))
        }
        Section("Ad") {
            Text(d.text.isEmpty ? "No text stored." : d.text).textSelection(.enabled)
        }
    }

    private func load() async {
        do {
            let new = try await api.details(id)
            if details == nil || note == details?.note { note = new.note } // Keep a note that is being written.
            details = new
        } catch is CancellationError {
        } catch {
            message = error.localizedDescription
            if details != nil { problem = message }
        }
    }

    private func save(_ change: Change) {
        Task {
            do {
                try await api.change(id, change)
                changed()
                await load()
            } catch {
                problem = "Not saved. \(error.localizedDescription)"
            }
        }
    }

    @discardableResult
    private func open(_ address: String) -> Bool {
        guard let url = webPage(address) else {
            problem = "This address cannot be opened."
            return false
        }
        openURL(url)
        return true
    }
}
