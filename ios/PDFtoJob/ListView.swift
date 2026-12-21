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
            if !progress.isEmpty {
                Text(progress).foregroundStyle(Color.onMarker).listRowBackground(Color.marker).listRowSeparator(.hidden)
            }
            VStack(alignment: .leading, spacing: 10) {
                ViewThatFits(in: .horizontal) {
                    HStack(spacing: 10) { filters }
                    VStack(alignment: .leading, spacing: 10) { filters }
                }
                if !problem.isEmpty { Text(problem).foregroundStyle(Color.warning) }
                HStack {
                    Text(count).foregroundStyle(Color.faded)
                    Spacer()
                    Button("Look for new ads", action: startFetch).buttonStyle(InkButton()).disabled(fetching)
                }
            }
            .padding(.vertical, 5).listRowBackground(Color.desk).listRowSeparator(.hidden, edges: .top)
            .alignmentGuide(.listRowSeparatorLeading) { _ in -20 }
            if let jobs, jobs.isEmpty, problem.isEmpty, isFiltered {
                VStack(alignment: .leading, spacing: 10) {
                    Text("No ad fits this filter.")
                    Button("Reset the filter", action: resetFilter).buttonStyle(EdgeButton())
                }
                .padding(.vertical, 8).listRowBackground(Color.desk).listRowSeparator(.hidden)
            }
            ForEach(jobs ?? []) { job in
                Button { Navigation.shared.path.append(job.id) } label: { JobRow(job: job) }
                    .listRowBackground(Color.desk).alignmentGuide(.listRowSeparatorLeading) { _ in -20 }
            }
        }
        .listStyle(.plain).scrollContentBackground(.hidden).readable().background(Color.desk)
        .listRowSeparatorTint(.hairline)
        .navigationTitle("PDF-to-Job").navigationBarTitleDisplayMode(.inline)
        .searchable(text: $search, placement: .navigationBarDrawer(displayMode: .always), prompt: "Search title, company, text")
        .autocorrectionDisabled()
        .refreshable { await load() }
        .toolbar {
            ToolbarItem(placement: .principal) { Brand() }
            ToolbarItem(placement: .topBarTrailing) {
                Button { Navigation.shared.showSettings = true } label: { Text("Settings").font(.groteskBold(17)) }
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

    @ViewBuilder
    private var filters: some View {
        let ratings = [(0, "Any rating")] + (1..<6).map { ($0, $0 == 5 ? "5 stars" : "\($0) star\($0 == 1 ? "" : "s") and up") }
        Choice(label: ratings[stars].1, value: $stars, options: ratings)
        Choice(label: status.isEmpty ? "Any status" : status, value: $status, options: [("", "Any status")] + statuses.map { ($0, $0) })
    }

    private var count: String {
        guard let jobs else { return problem.isEmpty ? "Loading…" : "" }
        return jobs.count == 1 ? "1 ad" : "\(jobs.count) ads"
    }

    private var isFiltered: Bool { !search.trimmingCharacters(in: .whitespaces).isEmpty || stars > 0 || !status.isEmpty }

    private func resetFilter() {
        search = ""
        stars = 0
        status = ""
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
            HStack(alignment: .firstTextBaseline, spacing: 14) {
                Text(job.title).font(.groteskBold(18)).lineLimit(3).frame(maxWidth: .infinity, alignment: .leading)
                Stars(count: job.stars)
            }
            Text([job.company, job.location].filter { !$0.isEmpty }.joined(separator: ", ")).lineLimit(2)
            if !job.tags.isEmpty { Text(job.tags).font(.grotesk(15, .subheadline)).foregroundStyle(Color.faded) }
        }
        .multilineTextAlignment(.leading).foregroundStyle(Color.ink).padding(.vertical, 4).contentShape(.rect)
    }
}
