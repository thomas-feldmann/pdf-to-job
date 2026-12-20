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
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                if let d = details { content(d) } else { Text(message) }
            }
            .frame(maxWidth: 700, alignment: .leading).padding(20).frame(maxWidth: .infinity)
        }
        .background(Color.paper)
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
        let applied = !["new", "saved", "hidden"].contains(d.job.status), words = hits(d.reasons)
        VStack(alignment: .leading, spacing: 8) {
            Text(marked(d.job.title, words)).font(.groteskHeavy(28)).accessibilityAddTraits(.isHeader)
            Text(d.facts).foregroundStyle(Color.faded)
        }
        if asked && !applied {
            Text("Did you send your application?")
            Button("Yes, mark as applied") { save(.status("applied")) }.buttonStyle(InkButton())
        }
        ViewThatFits(in: .horizontal) {
            HStack(spacing: 10) { actions(d, applied) }
            VStack(alignment: .leading, spacing: 10) { actions(d, applied) }
        }
        if !d.job.site.isEmpty, !d.url.isEmpty {
            Button { open(d.url) } label: { Text("Source: \(d.job.site)").underline().foregroundStyle(Color.webLink) }
        }
        InkLine()
        heading("Why this rating?")
        Stars(count: d.job.stars)
        if d.reasons.isEmpty { Text("No rule matched.") }
        Grid(alignment: .leadingFirstTextBaseline, horizontalSpacing: 12, verticalSpacing: 7) {
            ForEach(d.reasons, id: \.self) { line in
                let reason = Reason(line: line)
                GridRow {
                    if reason.points.isEmpty {
                        Text(reason.rest).gridCellColumns(2)
                    } else {
                        Text(reason.points).font(.groteskBold(17))
                        Text(marked((reason.word + " " + reason.rest).stripped, reason.good ? [reason.word] : []))
                    }
                }
                .accessibilityElement(children: .combine)
            }
        }
        InkLine()
        Text(marked(d.text.isEmpty ? "No text stored." : tidy(d.text), words)).lineSpacing(4).textSelection(.enabled)
        InkLine()
        heading("Your notes")
        ViewThatFits(in: .horizontal) {
            HStack(spacing: 10) { choices(d) }
            VStack(alignment: .leading, spacing: 10) { choices(d) }
        }
        TextField("Your note", text: $note, axis: .vertical).lineLimit(3...).padding(12)
            .overlay(RoundedRectangle(cornerRadius: 3).strokeBorder(Color.faded))
        if note != d.note { Button("Save note") { save(.note(note)) }.buttonStyle(InkButton()) }
        if !d.others.isEmpty {
            heading("Same job in other places")
            ForEach(d.others) { other in
                NavigationLink(value: other.id) { Text(other.place).underline() }
            }
        }
    }

    private func heading(_ text: String) -> some View {
        Text(text).font(.groteskBold(19, .headline)).accessibilityAddTraits(.isHeader)
    }

    @ViewBuilder
    private func actions(_ d: Details, _ applied: Bool) -> some View {
        if !d.url.isEmpty {
            if applied {
                Button("Open the ad") { open(d.url) }.buttonStyle(EdgeButton())
            } else if asked {
                Button("Open the page again") { open(d.url) }.buttonStyle(EdgeButton())
            } else {
                Button("Apply") { if open(d.url) { asked = true } }.buttonStyle(InkButton())
            }
        }
        if let page = api.cvPage(d.job.id) { Button("CV for this job") { open(page) }.buttonStyle(EdgeButton()) }
    }

    @ViewBuilder
    private func choices(_ d: Details) -> some View {
        Choice(label: "Status: \(d.job.status)", value: Binding(get: { d.job.status }, set: { save(.status($0)) }), options: statuses.map { ($0, $0) })
        Choice(label: "Your rating: \(d.ownStars.map(String.init) ?? "automatic")", value: Binding(get: { d.ownStars }, set: { save(.ownStars($0)) }),
               options: [(nil, "automatic")] + (0..<6).map { ($0, String($0)) })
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
