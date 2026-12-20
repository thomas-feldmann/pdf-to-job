import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

struct ApiError: LocalizedError, Equatable {
    let message: String
    var errorDescription: String? { message }
}

struct Job: Decodable, Identifiable, Equatable, Sendable {
    let id: Int
    let title, company, location, status, site: String
    let stars, places: Int
    let closed: Bool

    enum Key: String, CodingKey {
        case id, title, company, location, status, site, places, closed
        case stars = "shown_stars"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: Key.self)
        id = try c.decode(Int.self, forKey: .id)
        title = try c.text(.title)
        company = try c.text(.company)
        location = try c.text(.location)
        status = try c.text(.status)
        site = try c.text(.site)
        stars = min(max(try c.decode(Int.self, forKey: .stars), 0), 5)
        places = try c.decodeIfPresent(Int.self, forKey: .places) ?? 1
        closed = try c.decodeIfPresent(Int.self, forKey: .closed) == 1
    }

    /// The small line below the company, for example "Saved, 2 more places, Closed".
    var tags: String {
        [status == "new" ? nil : status.capitalized, places > 1 ? "\(places - 1) more place\(places > 2 ? "s" : "")" : nil, closed ? "Closed" : nil, site.isEmpty ? nil : "From \(site)"]
            .compactMap { $0 }.joined(separator: ", ")
    }
}

struct Details: Decodable, Equatable, Sendable {
    struct Other: Decodable, Identifiable, Equatable, Sendable {
        let id: Int
        let place: String

        enum Key: String, CodingKey { case id, location, title }

        init(from decoder: Decoder) throws {
            let c = try decoder.container(keyedBy: Key.self)
            id = try c.decode(Int.self, forKey: .id)
            let location = try c.text(.location)
            place = location.isEmpty ? try c.text(.title) : location
        }
    }

    let job: Job
    let facts, url, text, note: String
    let reasons: [String]
    let ownStars: Int?
    let others: [Other]

    enum Key: String, CodingKey {
        case company, location, remote, currency, posted, url, text, reasons, note, others
        case salaryFrom = "salary_from", salaryTo = "salary_to", ownStars = "own_stars"
    }

    init(from decoder: Decoder) throws {
        job = try Job(from: decoder)
        let c = try decoder.container(keyedBy: Key.self)
        url = try c.text(.url)
        text = try c.text(.text)
        note = try c.text(.note)
        reasons = try c.text(.reasons).split(whereSeparator: \.isNewline).map(String.init)
        ownStars = try c.decodeIfPresent(Int.self, forKey: .ownStars)
        others = try c.decodeIfPresent([Other].self, forKey: .others) ?? []

        var salary: [String] = []
        for key in [Key.salaryFrom, .salaryTo] {
            if let amount = try c.decodeIfPresent(Double.self, forKey: key), amount > 0 {
                let text = thousands(Int(amount))
                if !salary.contains(text) { salary.append(text) }
            }
        }
        let posted = try c.text(.posted)
        let remote = try c.decodeIfPresent(Int.self, forKey: .remote) == 1 && !job.location.lowercased().contains("remote")
        facts = [
            job.company, job.location, remote ? "remote" : "",
            salary.isEmpty ? "" : salary.joined(separator: " to ") + " " + (try c.text(.currency)),
            posted.isEmpty ? "" : "posted \(posted)",
        ].filter { !$0.trimmingCharacters(in: .whitespaces).isEmpty }.joined(separator: ", ")
    }
}

struct FetchState: Decodable, Equatable, Sendable {
    let running: Bool
    let done, total: Int
    let errors: [String]
}

/// What can be changed about an ad.
enum Change: Encodable, Sendable {
    case status(String), note(String), ownStars(Int?)

    enum Key: String, CodingKey { case status, note, ownStars = "own_stars" }

    func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: Key.self)
        switch self {
        case .status(let value): try c.encode(value, forKey: .status)
        case .note(let value): try c.encode(value, forKey: .note)
        case .ownStars(let value): try c.encode(value, forKey: .ownStars) // nil becomes null: back to automatic
        }
    }
}

/// Talks to the JSON interface of a PDF-to-Job server. Nothing is stored on the phone except its address.
struct Api: Sendable {
    let server: String

    func jobs(search: String = "", stars: Int = 0, status: String = "") async throws -> [Job] {
        var parts = URLComponents()
        parts.queryItems = [.init(name: "q", value: search), .init(name: "stars", value: String(stars)), .init(name: "status", value: status)]
        // URLComponents leaves "+" as it is, but servers read it as a space.
        let query = (parts.percentEncodedQuery ?? "").replacingOccurrences(of: "+", with: "%2B")
        return try await request("/api/jobs?\(query)")
    }

    func details(_ id: Int) async throws -> Details { try await request("/api/jobs/\(id)") }

    func change(_ id: Int, _ change: Change) async throws {
        let _: Ignored = try await request("/api/jobs/\(id)", body: JSONEncoder().encode(change))
    }

    func startFetch() async throws -> FetchState { try await request("/api/fetch", body: Data("{}".utf8)) }

    func fetchState() async throws -> FetchState { try await request("/api/fetch") }

    private struct Ignored: Decodable { init(from decoder: Decoder) {} }
    private struct Problem: Decodable { let error: String }

    private func request<T: Decodable>(_ path: String, body: Data? = nil) async throws -> T {
        guard let url = URL(string: server + path) else { throw ApiError(message: "This is not a valid address.") }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 30)
        if let body {
            request.httpMethod = "POST"
            request.httpBody = body
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let data: Data, response: URLResponse
        do {
            (data, response) = try await URLSession.shared.data(for: request)
        } catch {
            if Task.isCancelled || (error as? URLError)?.code == .cancelled { throw CancellationError() }
            throw ApiError(message: "Cannot reach \(server). Is the server running, is the phone in the same network, and may the app use the local network (iOS settings)?")
        }
        let failed = (response as? HTTPURLResponse).map { $0.statusCode >= 400 } ?? true
        if failed, let problem = try? JSONDecoder().decode(Problem.self, from: data) { throw ApiError(message: problem.error) }
        guard !failed, let answer = try? JSONDecoder().decode(T.self, from: data) else {
            throw ApiError(message: "\(server) did not answer like a PDF-to-Job server.")
        }
        return answer
    }
}

/// Returns a clean address such as http://192.168.1.5:8080, or nil if the input is not an address.
func cleanAddress(_ input: String) -> String? {
    var text = input.trimmingCharacters(in: .whitespacesAndNewlines)
    if !text.contains("://") { text = "http://" + text }
    guard let parts = URLComponents(string: text), ["http", "https"].contains(parts.scheme?.lowercased() ?? ""),
          let host = parts.host, !host.isEmpty, !host.contains(where: { $0.isWhitespace || $0 == "%" }),
          parts.user == nil, parts.password == nil, parts.query == nil, parts.fragment == nil else { return nil }
    while text.hasSuffix("/") { text.removeLast() }
    return text
}

/// Only web pages are opened. Other kinds of addresses from an ad are ignored.
func webPage(_ text: String) -> URL? {
    guard let url = URL(string: text), ["http", "https"].contains(url.scheme?.lowercased() ?? ""), url.host?.isEmpty == false else { return nil }
    return url
}

/// The ads that deserve a message: newer than the last reported one and not handled yet.
func adsToReport(_ jobs: [Job], newest: Int) -> [Job] {
    jobs.filter { $0.id > newest && $0.status == "new" }
}

private func thousands(_ number: Int) -> String {
    var digits = String(number)
    var position = digits.count - 3
    while position > 0 {
        digits.insert(",", at: digits.index(digits.startIndex, offsetBy: position))
        position -= 3
    }
    return digits
}

extension KeyedDecodingContainer {
    /// Missing and null become an empty text.
    fileprivate func text(_ key: Key) throws -> String { try decodeIfPresent(String.self, forKey: key) ?? "" }
}
