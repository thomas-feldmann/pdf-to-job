import XCTest
@testable import Core

final class CoreTests: XCTestCase {
    private func decode<T: Decodable>(_ type: T.Type, _ json: String) throws -> T {
        try JSONDecoder().decode(type, from: Data(json.utf8))
    }

    func testAddress() {
        XCTAssertEqual(cleanAddress(" 192.168.1.5:8080/ "), "http://192.168.1.5:8080")
        XCTAssertEqual(cleanAddress("https://jobs.example.com"), "https://jobs.example.com")
        XCTAssertEqual(cleanAddress("server.local:8080"), "http://server.local:8080")
        for wrong in ["", "http://", "ftp://example.com", "my server", "http://user:pass@example.com", "example.com?a=b"] {
            XCTAssertNil(cleanAddress(wrong), wrong)
        }
    }

    func testOnlyWebPagesAreOpened() {
        XCTAssertNotNil(webPage("https://example.com/jobs/1"))
        for wrong in ["", "tel:123", "javascript:alert(1)", "file:///etc/passwd", "https://"] { XCTAssertNil(webPage(wrong), wrong) }
    }

    func testJobInTheList() throws {
        let job = try decode(Job.self, #"{"id": 7, "title": "Administrator", "company": null, "location": "Köln", "shown_stars": 9, "status": "saved", "closed": 1, "places": 3}"#)
        XCTAssertEqual(job.stars, 5)
        XCTAssertEqual(job.company, "")
        XCTAssertEqual(job.tags, "Saved, 2 more places, Closed")
    }

    func testDetails() throws {
        let d = try decode(Details.self, #"""
            {"id": 1, "title": "Admin", "company": "Example", "location": "Berlin", "remote": 1, "salary_from": 50000, "salary_to": 1250000,
             "currency": "EUR", "posted": "2026-01-02", "url": "https://example.com", "text": "Text", "reasons": "+2 Linux\n\n+1 Python\n",
             "own_stars": null, "shown_stars": 4, "status": "new", "note": null, "others": [{"id": 2, "location": "", "title": "Admin 2"}]}
            """#)
        XCTAssertEqual(d.facts, "Example, Berlin, remote, 50,000 to 1,250,000 EUR, posted 2026-01-02")
        XCTAssertEqual(d.reasons, ["+2 Linux", "+1 Python"])
        XCTAssertNil(d.ownStars)
        XCTAssertEqual(d.others.first?.place, "Admin 2")
    }

    func testChanges() throws {
        func json(_ change: Change) throws -> String { String(decoding: try JSONEncoder().encode(change), as: UTF8.self) }
        XCTAssertEqual(try json(.ownStars(nil)), #"{"own_stars":null}"#)
        XCTAssertEqual(try json(.ownStars(3)), #"{"own_stars":3}"#)
        XCTAssertEqual(try json(.status("applied")), #"{"status":"applied"}"#)
    }

    func testOnlyNewAdsAreReported() throws {
        let jobs = try decode([Job].self, #"""
            [{"id": 5, "title": "a", "shown_stars": 4, "status": "new"}, {"id": 6, "title": "b", "shown_stars": 4, "status": "new"},
             {"id": 7, "title": "c", "shown_stars": 4, "status": "hidden"}]
            """#)
        XCTAssertEqual(adsToReport(jobs, newest: 5).map(\.id), [6])
    }

    /// Runs against a real server: PDFTOJOB_SERVER=http://127.0.0.1:8080 swift test
    func testRealServer() async throws {
        guard let server = ProcessInfo.processInfo.environment["PDFTOJOB_SERVER"] else { throw XCTSkip("No server given") }
        let api = Api(server: server)
        let jobs = try await api.jobs()
        let job = try XCTUnwrap(jobs.first)
        try await api.change(job.id, .note("50 % + ümlaut & more"))
        try await api.change(job.id, .ownStars(2))
        var details = try await api.details(job.id)
        XCTAssertEqual(details.note, "50 % + ümlaut & more")
        XCTAssertEqual(details.ownStars, 2)
        XCTAssertEqual(details.job.stars, 2)
        try await api.change(job.id, .ownStars(nil))
        details = try await api.details(job.id)
        XCTAssertNil(details.ownStars)
        let found = try await api.jobs(search: job.title)
        XCTAssertTrue(found.contains { $0.id == job.id })
        let nothing = try await api.jobs(search: "c++ & nothing like this")
        XCTAssertTrue(nothing.isEmpty)
        do {
            _ = try await api.details(999_999)
            XCTFail("An unknown ad must be an error")
        } catch let error as ApiError {
            XCTAssertFalse(error.message.contains("did not answer like"), error.message)
        }
        _ = try await api.fetchState()
    }
}
