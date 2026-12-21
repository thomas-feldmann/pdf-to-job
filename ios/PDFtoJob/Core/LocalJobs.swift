import Foundation

/// Where the ads come from: a server, or the phone itself.
protocol JobSource: Sendable {
    func jobs(search: String, stars: Int, status: String) async throws -> [Job]
    func details(_ id: Int) async throws -> Details
    func change(_ id: Int, _ change: Change) async throws
    func startFetch() async throws -> FetchState
    func fetchState() async throws -> FetchState
    /// The page with the CV for one ad. Only a server has it.
    func cvPage(_ id: Int) -> String?
}

extension Api: JobSource {
    func cvPage(_ id: Int) -> String? { "\(server)/cv?job=\(id)" }
}

/// Finds and keeps the ads on the phone, without a server. The CV itself is never stored.
actor LocalJobs: JobSource {
    /// An ad and what the user said about it. The names are those of the server, so Job and Details can read it.
    private struct Ad: Codable {
        var id: Int
        var key, company, title, location, url, posted, text, reasons: String
        var remote, stars: Int
        var shown_stars: Int
        var own_stars: Int?
        var site: String?
        var status = "new", note = ""

        var isTouched: Bool { status != "new" || !note.isEmpty || own_stars != nil }
    }

    private struct Memory: Codable {
        var wishes = Wishes()
        var ads: [Ad] = []
        var next = 1
        var searched: Date?
        var companies: [Company]? // Files of older versions do not have it.
    }

    /// A job site or a company. The keys of its ads start with the prefix.
    private struct Origin: Sendable {
        let name, prefix: String
        let site: String? // Job sites want to be named with their ads.
    }

    private let file: URL
    private let get: Getter
    private let post: Poster
    private let page: PageReader
    private let pause: Double
    private var memory: Memory
    private var isUnreadable: Bool // Then nothing is written, so that nothing gets lost.
    private var state = FetchState(running: false, done: 0, total: 0, errors: [])
    private var search: Task<Void, Never>?

    init(file: URL, pause: Double = 0.5, post: @escaping Poster = sendJson, page: @escaping PageReader = readPage, get: @escaping Getter = readAddress) {
        self.file = file
        self.pause = pause
        self.get = get
        self.post = post
        self.page = page
        let stored = try? JSONDecoder().decode(Memory.self, from: Data(contentsOf: file))
        memory = stored ?? Memory()
        isUnreadable = stored == nil && FileManager.default.fileExists(atPath: file.path)
    }

    var wishes: Wishes { memory.wishes }
    var lastSearch: Date? { memory.searched }
    var companies: [Company] { memory.companies ?? [] }

    /// Adds the company with this careers page. Returns it, the number of its ads and how many of them fit the job titles,
    /// if that is known without reading them all. The next search reads them.
    func addCompany(_ address: String) async throws -> (company: Company, ads: Int, fitting: Int?) {
        let rating = Rating(memory.wishes)
        let found = try await lookUp(address, get: get, post: post, page: page) { rating.wants($0) }
        await stop()
        if companies.contains(where: { $0.prefix == found.company.prefix }) { throw ApiError(message: "\(found.company.name) is already in your list.") }
        if companies.count >= 50 { throw ApiError(message: "The app can read at most 50 companies.") }
        memory.companies = companies + [found.company]
        try save()
        return found
    }

    /// Ads with a status, a note or an own rating stay.
    func removeCompany(_ company: Company) async throws {
        await stop()
        memory.companies = companies.filter { $0 != company }
        memory.ads.removeAll { $0.key.hasPrefix(company.prefix) && !$0.isTouched }
        try save()
    }

    /// Starts again for other wishes. Ads with a status, a note or an own rating stay.
    func use(_ wishes: Wishes) async throws {
        await stop()
        memory.wishes = wishes
        memory.ads.removeAll { !$0.isTouched }
        memory.searched = nil
        rateAll()
        try save()
    }

    func deleteEverything() async throws {
        await stop()
        memory = Memory()
        isUnreadable = false
        if FileManager.default.fileExists(atPath: file.path) { try FileManager.default.removeItem(at: file) }
    }

    private func stop() async {
        search?.cancel()
        await search?.value
        search = nil
        state = FetchState(running: false, done: 0, total: 0, errors: [])
    }

    nonisolated func cvPage(_ id: Int) -> String? { nil }

    func jobs(search: String = "", stars: Int = 0, status: String = "") async throws -> [Job] {
        let words = search.lowercased().words
        let found = memory.ads.filter { ad in
            let all = "\(ad.title) \(ad.company) \(ad.location) \(ad.text)".lowercased()
            return ad.shown_stars >= stars && (status.isEmpty ? ad.status != "hidden" : ad.status == status) && words.allSatisfy(all.contains)
        }
        return try convert(found.sorted { ($0.shown_stars, $0.posted, $0.id) > ($1.shown_stars, $1.posted, $1.id) })
    }

    func details(_ id: Int) async throws -> Details { try convert(memory.ads[index(id)]) }

    func change(_ id: Int, _ change: Change) async throws {
        let at = try index(id)
        switch change {
        case .status(let value): memory.ads[at].status = value
        case .note(let value): memory.ads[at].note = value
        case .ownStars(let value):
            memory.ads[at].own_stars = value
            memory.ads[at].shown_stars = value ?? memory.ads[at].stars
        }
        try save()
    }

    func startFetch() async throws -> FetchState {
        if !state.running {
            state = FetchState(running: true, done: 0, total: Source.all(for: memory.wishes.country ?? "").count + companies.count, errors: [])
            search = Task { await findAds() }
        }
        return state
    }

    func fetchState() async throws -> FetchState { state }

    /// Waits for the end of the search, for the check in the background.
    func fetchAndWait() async throws -> FetchState {
        _ = try await startFetch()
        await withTaskCancellationHandler { await search?.value } onCancel: { Task { await self.search?.cancel() } }
        return state
    }

    private func findAds() async {
        let rating = Rating(memory.wishes), title = memory.wishes.title, country = memory.wishes.country ?? ""
        let companies = companies
        // Version 1.1 asked other sites.
        memory.ads.removeAll { ad in Source.of(ad.key) == nil && !companies.contains { ad.key.hasPrefix($0.prefix) } && !ad.isTouched }
        await withTaskGroup(of: (Origin, [FoundAd]?).self) { group in
            for source in Source.all(for: country) {
                group.addTask { [get, pause] in
                    (Origin(name: source.name, prefix: source.prefix, site: source.name),
                     try? await source.ads(title: title, country: country, wanted: rating.wants, pause: pause, get: get))
                }
            }
            for company in companies {
                group.addTask { [get, post, pause] in
                    (Origin(name: company.name, prefix: company.prefix, site: nil),
                     try? await readBoard(company, search: title, pause: pause, get: get, post: post) { rating.wants($0) }.ads)
                }
            }
            for await (source, found) in group where !Task.isCancelled {
                if let found { merge(found, from: source, rating) }
                state = FetchState(running: true, done: state.done + (found == nil ? 0 : 1), total: state.total,
                                   errors: state.errors + (found == nil ? ["\(source.name) did not answer"] : []))
            }
        }
        var errors = state.errors
        if !Task.isCancelled {
            if state.done > 0 { memory.searched = Date() }
            do { try save() } catch { errors.append("the ads could not be saved") }
        }
        state = FetchState(running: false, done: state.done, total: state.total, errors: errors)
    }

    /// Keeps what the user said about known ads. Untouched ads that were not found again go away.
    private func merge(_ found: [FoundAd], from source: Origin, _ rating: Rating) {
        var old = Dictionary(memory.ads.filter { $0.key.hasPrefix(source.prefix) }.map { ($0.key, $0) }, uniquingKeysWith: { first, _ in first })
        var merged: [Ad] = []
        for ad in found {
            let before = old.removeValue(forKey: ad.key)
            let text = ad.text.isEmpty ? before?.text ?? "" : ad.text
            let (stars, reasons) = rating.rate(title: ad.title, text: text, location: ad.location, remote: ad.remote == 1)
            guard stars > 0 || before?.isTouched == true, !merged.contains(where: { $0.key == ad.key }) else { continue }
            merged.append(Ad(id: before?.id ?? memory.next, key: ad.key, company: ad.company, title: ad.title, location: ad.location, url: ad.url,
                             posted: ad.posted, text: text, reasons: reasons.joined(separator: "\n"), remote: ad.remote, stars: stars,
                             shown_stars: before?.own_stars ?? stars, own_stars: before?.own_stars, site: source.site, status: before?.status ?? "new", note: before?.note ?? ""))
            if before == nil { memory.next += 1 }
        }
        memory.ads = memory.ads.filter { !$0.key.hasPrefix(source.prefix) } + merged + old.values.filter(\.isTouched)
    }

    private func rateAll() {
        let rating = Rating(memory.wishes)
        for at in memory.ads.indices {
            let ad = memory.ads[at], (stars, reasons) = rating.rate(title: ad.title, text: ad.text, location: ad.location, remote: ad.remote == 1)
            memory.ads[at].stars = stars
            memory.ads[at].shown_stars = ad.own_stars ?? stars
            memory.ads[at].reasons = reasons.joined(separator: "\n")
        }
    }

    private func index(_ id: Int) throws -> Int {
        guard let at = memory.ads.firstIndex(where: { $0.id == id }) else { throw ApiError(message: "This ad is no longer there.") }
        return at
    }

    private func convert<T: Decodable>(_ value: some Encodable) throws -> T { try JSONDecoder().decode(T.self, from: JSONEncoder().encode(value)) }

    private func save() throws {
        if isUnreadable { throw ApiError(message: "The stored ads cannot be read. Please restart the app.") }
        try FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        #if os(iOS)
        // Readable for the check in the background, but not before the phone was unlocked once.
        try JSONEncoder().encode(memory).write(to: file, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
        var place = file, values = URLResourceValues()
        values.isExcludedFromBackup = true
        try place.setResourceValues(values)
        #else
        try JSONEncoder().encode(memory).write(to: file, options: .atomic)
        #endif
    }
}
