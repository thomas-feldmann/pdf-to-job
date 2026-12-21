import XCTest
@testable import Core

/// Compares the app with the Python program, see tests/make_phone_cases.py.
final class PhoneTests: XCTestCase {
    private struct Cases: Decodable {
        struct Cv: Decodable { let name, text, title: String; let titles, skills, near: [String] }
        struct Layout: Decodable { let name, text: String; let pages: [TextPage] }
        struct Html: Decodable { let html, text: String }
        struct Rated: Decodable {
            struct Ad: Decodable { let title, text, location: String; let remote: Int }
            let wish: Wishes, job: Ad, stars: Int, reasons: [String]
        }
        struct Search: Decodable { let title, country: String; let wanted: [String]; let found: [String: [FoundAd]] }
        struct Place: Decodable { let location, country: String; let open: Bool }
        let cvs: [Cv], layouts: [Layout], html: [Html], ratings: [Rated], search: Search, places: [Place], sites: [String: [String]]
        let queries: [String: [String: String]] // What each job site gets to search for a title; "" for nothing.
    }

    private static let data = try! Data(contentsOf: URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent().appendingPathComponent("tests/shared/phone_cases.json"))
    private let cases = try! JSONDecoder().decode(Cases.self, from: data)
    private static let answers: [String: Data] = {
        let all = try! JSONSerialization.jsonObject(with: data) as! [String: Any]
        return ((all["search"] as! [String: Any])["answers"] as! [String: Any]).mapValues { ($0 as? String).map { Data($0.utf8) } ?? (try! JSONSerialization.data(withJSONObject: $0)) }
    }()
    private static let fake: Getter = { url in
        guard let answer = answers[url] else { throw URLError(.badServerResponse) }
        return answer
    }

    func testCvs() {
        for c in cases.cvs { XCTAssertEqual(readCv(c.text), Wishes(title: c.title, titles: c.titles, skills: c.skills, near: c.near), c.name) }
    }

    func testQueries() {
        XCTAssertFalse(cases.queries.isEmpty)
        for (title, sites) in cases.queries {
            for source in Source.allCases { XCTAssertEqual(source.query(for: title), sites[source.rawValue] ?? "", "\(title) \(source.name)") }
        }
    }

    func testLayouts() {
        for c in cases.layouts { XCTAssertEqual(readColumns(c.pages), c.text, c.name) }
    }

    func testHtml() {
        for c in cases.html { XCTAssertEqual(plain(c.html), c.text) }
    }

    func testRatings() {
        for c in cases.ratings {
            let (stars, reasons) = Rating(c.wish).rate(title: c.job.title, text: c.job.text, location: c.job.location, remote: c.job.remote == 1)
            XCTAssertEqual(stars, c.stars, c.job.title)
            XCTAssertEqual(reasons, c.reasons, c.job.title)
        }
    }

    func testSources() async throws {
        let wanted: (String) -> Bool = { title in self.cases.search.wanted.contains { title.range(of: $0, options: .caseInsensitive) != nil } }
        for source in Source.allCases {
            let ads = try await source.ads(title: cases.search.title, country: cases.search.country, wanted: wanted, pause: 0, get: Self.fake)
            XCTAssertEqual(ads, cases.search.found[source.rawValue], source.name)
        }
        for (code, names) in cases.sites { XCTAssertEqual(Source.all(for: code).map(\.rawValue), names) }
        for c in cases.places { XCTAssertEqual(isOpen(c.location, in: c.country), c.open, "\(c)") }
    }

    func testWordsBecomeLines() {
        func word(_ left: Double, _ top: Double, _ text: String) -> TextLine { TextLine(left: left, top: top, right: left + 30, bottom: top + 10, text: text) }
        let lines = joinWords([word(10, 10, "Linux"), word(43, 10, "Admin"), word(300, 10, "2020"), word(10, 25, "Next")])
        XCTAssertEqual(lines.map(\.text), ["Linux Admin", "2020", "Next"])
        XCTAssertEqual(lines[0].right, 73)
    }

    func testPhoneWithoutServer() async throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: folder) }
        let file = folder.appendingPathComponent("jobs.json")
        let wishes = Wishes(title: cases.search.title, titles: ["Linux Administrator"], skills: ["Docker"], near: ["Köln"], country: cases.search.country)
        let phone = LocalJobs(file: file, pause: 0, get: Self.fake)
        try await phone.use(wishes)
        var state = try await phone.fetchAndWait()
        XCTAssertEqual(state, FetchState(running: false, done: 6, total: 6, errors: []))
        var jobs = try await phone.jobs()
        XCTAssertEqual(jobs.count, 9)
        XCTAssertEqual(Set(jobs.map(\.site)).count, 6)
        XCTAssertEqual(jobs.map(\.stars), jobs.map(\.stars).sorted(by: >))

        let id = jobs[0].id
        try await phone.change(id, .status("applied"))
        try await phone.change(id, .note("Call on Monday"))
        try await phone.change(id, .ownStars(5))
        let hidden = jobs[1].id
        try await phone.change(hidden, .status("hidden"))

        // Another start of the app, and another search: nothing is lost, nothing comes twice.
        let again = LocalJobs(file: file, pause: 0, get: Self.fake)
        _ = try await again.fetchAndWait()
        jobs = try await again.jobs()
        XCTAssertEqual(jobs.count, 8)
        let details = try await again.details(id)
        XCTAssertEqual([details.job.status, details.note], ["applied", "Call on Monday"])
        XCTAssertEqual(details.ownStars, 5)
        let found = try await again.jobs(search: "docker", stars: 1, status: "applied")
        XCTAssertLessThanOrEqual(found.count, 1)

        // Without a connection everything stays.
        let offline = LocalJobs(file: file, pause: 0) { _ in throw URLError(.notConnectedToInternet) }
        state = try await offline.fetchAndWait()
        XCTAssertEqual(state.errors.count, 6)
        jobs = try await offline.jobs()
        XCTAssertEqual(jobs.count, 8)

        // Other wishes: only ads the user has touched stay.
        try await offline.use(Wishes(title: "Cook"))
        jobs = try await offline.jobs()
        XCTAssertEqual(jobs.map(\.id), [id])

        try await offline.deleteEverything()
        XCTAssertFalse(FileManager.default.fileExists(atPath: file.path))
        let empty = try await LocalJobs(file: file).jobs()
        XCTAssertTrue(empty.isEmpty)
    }
}
