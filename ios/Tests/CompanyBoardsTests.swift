import XCTest
@testable import Core

/// Compares the app with the Python program, see tests/make_board_cases.py.
final class CompanyBoardsTests: XCTestCase {
    private struct Cases: Decodable {
        struct Found: Decodable { let type, board: String }
        struct Address: Decodable { let address: String; let found: Found? }
        struct Page: Decodable { let page: String; let found: Found? }
        struct Board: Decodable { let type, board, name: String; let ads: [FoundAd] }
        let addresses: [Address], pages: [Page], title: String, wanted: [String], boards: [Board]
    }

    private static let data = try! Data(contentsOf: URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent().appendingPathComponent("tests/shared/board_cases.json"))
    private let cases = try! JSONDecoder().decode(Cases.self, from: data)
    private static let answers: [String: Data] = {
        let all = try! JSONSerialization.jsonObject(with: data) as! [String: Any]
        return (all["answers"] as! [String: Any]).mapValues { ($0 as? String).map { Data($0.utf8) } ?? (try! JSONSerialization.data(withJSONObject: $0)) }
    }()
    private static let get: Getter = { url in
        guard let answer = answers[url] else { throw URLError(.badServerResponse) }
        return answer
    }
    private static let post: Poster = { url, body in
        let sent = try JSONSerialization.jsonObject(with: body) as! [String: Any]
        XCTAssertEqual(Set(sent.keys), ["appliedFacets", "limit", "offset", "searchText"])
        return try await get("\(url) \(sent["offset"] as! Int)")
    }

    func testAddressesAndPages() {
        for c in cases.addresses {
            let found = detectBoard(c.address)
            XCTAssertEqual([found?.type, found?.board], [c.found?.type, c.found?.board], c.address)
        }
        for c in cases.pages {
            let found = detectInPage(c.page)
            XCTAssertEqual([found?.type, found?.board], [c.found?.type, c.found?.board], c.page)
        }
    }

    func testBoards() async throws {
        let words = cases.wanted
        for b in cases.boards {
            let company = Company(type: b.type, board: b.board, name: b.name)
            let found = try await readBoard(company, search: cases.title, pause: 0, get: Self.get, post: Self.post) { title in
                words.contains { title.range(of: $0, options: .caseInsensitive) != nil }
            }
            XCTAssertEqual(found.ads, b.ads, b.type)
            let quick = try await readBoard(company, search: cases.title, pause: 0, get: Self.get, post: Self.post, quick: true) { _ in false }
            XCTAssertEqual(quick.name.isEmpty ? b.board : quick.name, b.name, b.type)
            XCTAssertGreaterThan(quick.total, 0, b.type)
        }
    }

    /// Greenhouse and SmartRecruiters name the company in each ad; the board id is only the fallback.
    func testRealCompanyNames() async throws {
        let answers = [
            "https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true": #"{"jobs": [{"id": 1, "title": "Cook", "company_name": "Acme Foods"}]}"#,
            "https://api.smartrecruiters.com/v1/companies/Acme1/postings?limit=100&offset=0": #"{"totalFound": 1, "content": [{"id": "1", "name": "Cook", "company": {"name": "Acme One"}}]}"#,
        ]
        let get: Getter = { url in
            guard let answer = answers[url] else { throw URLError(.badServerResponse) }
            return Data(answer.utf8)
        }
        for (type, board, name) in [("greenhouse", "acme", "Acme Foods"), ("smartrecruiters", "Acme1", "Acme One")] {
            let quick = try await readBoard(Company(type: type, board: board, name: board), search: "", pause: 0, get: get, post: Self.post, quick: true) { $0 == "Cook" }
            XCTAssertEqual(quick.name, name, type)
            XCTAssertEqual(quick.total, 1, type)
        }
    }

    func testCompaniesOnThePhone() async throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: folder) }
        let file = folder.appendingPathComponent("jobs.json")
        let page: PageReader = { url in
            guard url == "https://example.com/careers" else { throw URLError(.badServerResponse) }
            return (url, "<a href='https://jobs.ashbyhq.com/Acme/b-1'>Job</a>")
        }
        let phone = LocalJobs(file: file, pause: 0, post: Self.post, page: page, get: Self.get)
        try await phone.use(Wishes(title: cases.title, skills: ["Docker"], country: "DE"))
        let added = try await phone.addCompany(" http://apply.workable.com/acme/ ")
        XCTAssertEqual(added.company.name, "Acme Ltd")
        XCTAssertEqual(added.ads, 2)
        XCTAssertEqual(added.fitting, cases.boards.first { $0.type == "workable" }?.ads.count)
        _ = try await phone.addCompany("example.com/careers")
        for bad in ["", "nonsense", "ftp://example.com", "example.com/nothing", "https://jobs.lever.co/unknown", "https://example.com/careers"] {
            do {
                _ = try await phone.addCompany(bad)
                XCTFail(bad)
            } catch { XCTAssertTrue(error is ApiError, bad) }
        }

        // Another start of the app. The job sites do not answer here, the two companies do.
        let again = LocalJobs(file: file, pause: 0, post: Self.post, page: page, get: Self.get)
        let types = await again.companies.map(\.type)
        XCTAssertEqual(types, ["workable", "ashby"])
        let state = try await again.fetchAndWait()
        XCTAssertEqual(state.done, 2)
        XCTAssertEqual(state.total, state.errors.count + 2)
        var jobs = try await again.jobs()
        XCTAssertEqual(jobs.count, 4)
        XCTAssertEqual(Set(jobs.map(\.site)), [""])
        let noted = jobs.first { $0.company == "Acme" }!.id
        try await again.change(noted, .note("Call"))

        // Ads of a board that does not answer stay.
        let offline = LocalJobs(file: file, pause: 0, post: Self.post, page: page) { _ in throw URLError(.notConnectedToInternet) }
        _ = try await offline.fetchAndWait()
        jobs = try await offline.jobs()
        XCTAssertEqual(jobs.count, 4)
        for company in await offline.companies { try await offline.removeCompany(company) }
        jobs = try await offline.jobs()
        XCTAssertEqual(jobs.map(\.id), [noted])
    }
}
