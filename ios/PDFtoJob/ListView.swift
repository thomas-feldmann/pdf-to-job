import SwiftUI

let statuses = ["new", "saved", "applied", "interview", "offer", "rejected", "hidden"]

struct ListView: View {
    let api: any JobSource
    let changes: Int
    @State private var search = ""
    @State private var stars = 0
    @State private var status = ""
    @State private var jobs: [Job]?
    @State private var problem = ""
    @State private var progress = ""
    @State private var fetching = false

    private struct Filter: Equatable {
        let search: String, stars: Int, status: String, changes: Int
    }

    var body: some View {
        List {
            Section {
                HStack {
                    Picker("Rating", selection: $stars) {
                        Text("Any rating").tag(0)
                        ForEach(1..<6) { Text($0 == 5 ? "5 stars" : "\($0) stars and up").tag($0) }
                    }
                    Spacer()
                    Picker("Status", selection: $status) {
                        Text("Any status").tag("")
                        ForEach(statuses, id: \.self) { Text($0).tag($0) }
                    }
                }
                .labelsHidden().pickerStyle(.menu).buttonStyle(.borderless)
                if !progress.isEmpty { Text(progress) }
                if !problem.isEmpty { Text(problem).foregroundStyle(.red) }
            }
            Section(count) {
                ForEach(jobs ?? []) { job in
                    NavigationLink(value: job.id) { JobRow(job: job) }
                }
            }
        }
        .navigationTitle("PDF-to-Job")
        .searchable(text: $search, placement: .navigationBarDrawer(displayMode: .always), prompt: "Search title, company, text")
        .autocorrectionDisabled()
        .refreshable { await load() }
        .toolbar {
            ToolbarItem(placement: .topBarLeading) {
                Button("Settings", systemImage: "gearshape") { Navigation.shared.showSettings = true }
            }
            ToolbarItem(placement: .topBarTrailing) {
                Button("Look for new ads", systemImage: "arrow.triangle.2.circlepath", action: startFetch).disabled(fetching)
            }
        }
        .task(id: Filter(search: search, stars: stars, status: status, changes: changes)) {
            if jobs != nil { try? await Task.sleep(for: .milliseconds(250)) } // Wait until the typing stops.
            if !Task.isCancelled { await load() }
        }
        .task(id: fetching) {
            if !fetching, let state = try? await api.fetchState(), state.running { fetching = true }
            await followFetch()
        }
    }

    private var count: String {
        guard let jobs else { return problem.isEmpty ? "Loading…" : "" }
        return jobs.count == 1 ? "1 ad" : "\(jobs.count) ads"
    }

    private func load() async {
        do {
            jobs = try await api.jobs(search: search.trimmingCharacters(in: .whitespaces), stars: stars, status: status)
            problem = ""
        } catch is CancellationError {
        } catch {
            problem = error.localizedDescription
        }
    }

    private func startFetch() {
        Task {
            do {
                _ = try await api.startFetch()
                fetching = true
            } catch {
                progress = error.localizedDescription
            }
        }
    }

    private func followFetch() async {
        while fetching, !Task.isCancelled {
            do {
                let state = try await api.fetchState()
                await load()
                if state.running {
                    progress = "Reading job boards… \(state.done + state.errors.count) of \(state.total) done."
                    try await Task.sleep(for: .seconds(2))
                } else {
                    progress = "Finished: \(state.done) of \(state.total) sources read."
                        + (state.errors.isEmpty ? "" : " Problems: " + state.errors.joined(separator: "; "))
                    Notifier.searched()
                    fetching = false
                }
            } catch is CancellationError { // An ad was opened. Goes on when the list is back.
                return
            } catch {
                progress = error.localizedDescription
                fetching = false
            }
        }
    }
}

private struct JobRow: View {
    let job: Job

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(job.title).font(.headline).lineLimit(3)
            Text([job.company, job.location].filter { !$0.isEmpty }.joined(separator: ", ")).foregroundStyle(.secondary).lineLimit(2)
            HStack(spacing: 12) {
                Stars(count: job.stars)
                if !job.tags.isEmpty { Text(job.tags).font(.subheadline.weight(.medium)).foregroundStyle(Color.accentColor) }
            }
        }
        .padding(.vertical, 2)
    }
}

struct Stars: View {
    let count: Int

    var body: some View {
        Text(String(repeating: "★", count: count) + String(repeating: "☆", count: 5 - count))
            .foregroundStyle(.orange).accessibilityLabel("\(count) of 5 stars")
    }
}
