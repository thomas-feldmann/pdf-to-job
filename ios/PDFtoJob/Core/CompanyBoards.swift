// Reads the job boards of single companies, like pdftojob/boards.py and the readers in pdftojob/sources.py.
import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
#if canImport(FoundationXML)
import FoundationXML
#endif

/// A company whose job board is read. type and board are the same as in the configuration of the Python program.
struct Company: Codable, Hashable, Sendable {
    var type, board, name: String
    /// All ads of this board have keys that start like this.
    var prefix: String { "\(type):\(board):" }
}

/// What a board answered: the name of the company if the board knows it, the number of its ads, and those with a wanted title.
struct BoardAds: Sendable {
    var name = "", total = 0, ads: [FoundAd] = []
    /// How many ads fit the job title, if a quick read could count them without reading them all.
    var fitting: Int?
}

/// Sends a JSON text to an address and returns the answer.
typealias Poster = @Sendable (_ url: String, _ body: Data) async throws -> Data
/// Reads a web page. Returns its last address and its text.
typealias PageReader = @Sendable (_ url: String) async throws -> (address: String, text: String)

private let notACompany: Set = ["www", "api", "app", "apply", "careers", "jobs", "help", "docs", "resources", "support", "blog",
                                "assets", "static", "cdn", "embed", "oneclick-ui", "v1", "j", "robots.txt", "favicon.ico"]

/// The job board that an address belongs to, or nil. The name is still missing.
func detectBoard(_ address: String) -> Company? {
    let text = address.stripped
    guard let scheme = Pattern("^(?i)https?://").first(in: text) else { return nil }
    let rest = text[scheme.upperBound...].prefix { $0 != "#" }
    let halves = rest.split(separator: "?", maxSplits: 1, omittingEmptySubsequences: false).map(String.init)
    let query = halves.count > 1 ? halves[1] : ""
    let end = halves[0].firstIndex(of: "/") ?? halves[0].endIndex
    let server = halves[0][..<end].split(separator: "@").last ?? ""
    let host = (server.split(separator: ":", omittingEmptySubsequences: false).first ?? "").lowercased()
    let rawPath = String(halves[0][end...])
    var path = (rawPath.removingPercentEncoding ?? rawPath).split(separator: "/").map(String.init)
    let first = path.first ?? "", sub = host.components(separatedBy: ".")[0]
    let type: String, board: String
    if host.hasSuffix("greenhouse.io") {
        let wanted = query.split(separator: "&").first { $0.hasPrefix("for=") && $0.count > 4 }.map { String($0.dropFirst(4)) }
        (type, board) = ("greenhouse", wanted.map { $0.removingPercentEncoding ?? $0 } ?? (host.hasPrefix("boards-api.") && path.count > 2 ? path[2] : first))
    } else if host == "jobs.lever.co" {
        (type, board) = ("lever", first)
    } else if host == "jobs.eu.lever.co" {
        (type, board) = ("lever-eu", first)
    } else if host == "jobs.ashbyhq.com" {
        (type, board) = ("ashby", first)
    } else if host == "careers.smartrecruiters.com" || host == "jobs.smartrecruiters.com" {
        (type, board) = ("smartrecruiters", path.count > 2 && path[0] == "oneclick-ui" && path[1] == "company" ? path[2] : first)
    } else if host == "apply.workable.com" {
        (type, board) = ("workable", first)
    } else if host.hasSuffix(".workable.com") {
        (type, board) = ("workable", sub)
    } else if host.hasSuffix(".recruitee.com") {
        (type, board) = ("recruitee", sub)
    } else if Pattern(#"^[^.]+\.jobs\.personio\.(de|com)$"#).found(in: host) {
        (type, board) = ("personio", sub)
    } else if Pattern(#"^[^.]+\.wd[0-9]+\.myworkdayjobs\.com$"#).found(in: host) {
        if path.count > 1, path[0] == "wday", path[1] == "cxs" { path = Array(path.dropFirst(3)) }
        else if Pattern("^[a-z]{2}-[A-Z]{2}$").found(in: first) { path.removeFirst() }
        (type, board) = ("workday", host.replacingOccurrences(of: ".myworkdayjobs.com", with: "") + "/" + (path.first ?? ""))
    } else {
        return nil
    }
    // The name becomes part of an address, so allow only harmless characters.
    let name = Pattern(type == "workday" ? #"^[A-Za-z0-9_-]+\.wd[0-9]+/[A-Za-z0-9._-]+\z"# : #"^[A-Za-z0-9._-]+\z"#)
    guard name.found(in: board), !board.contains(".."), !notACompany.contains(board.lowercased()), sub != "www" else { return nil }
    return Company(type: type, board: board, name: board)
}

/// The board that a careers page links to most often, or nil.
func detectInPage(_ page: String) -> Company? {
    let text = unescape(page).replacingOccurrences(of: "\\/", with: "/")
    var order: [Company] = [], hits: [Company: Int] = [:]
    for range in Pattern(#"(?:https?:)?//[^\s"'<>\\]+"#).all(in: text) {
        let link = String(text[range])
        guard let found = detectBoard(link.hasPrefix("http") ? link : "https:" + link) else { continue }
        if hits[found] == nil { order.append(found) }
        hits[found, default: 0] += 1
    }
    let most = hits.values.max()
    return order.first { hits[$0] == most }
}

/// Finds the board for the address of a careers page and tries it out. Throws an ApiError that the user can read.
/// fitting counts the ads whose title is wanted; it is nil when only a full read could tell.
func lookUp(_ address: String, get: @escaping Getter, post: @escaping Poster, page: PageReader,
            wanted: @escaping @Sendable (String) -> Bool = { _ in false }) async throws -> (company: Company, ads: Int, fitting: Int?) {
    var url = address.stripped
    if url.lowercased().hasPrefix("http://") { url = "https" + url.dropFirst(4) }
    else if !Pattern("^(?i)[a-z][a-z0-9+.-]*://").found(in: url) { url = "https://" + url }
    guard url.lowercased().hasPrefix("https://"), url.contains(".") else {
        throw ApiError(message: "Please enter the address of a careers page, for example jobs.lever.co/company.")
    }
    var found = detectBoard(url)
    if found == nil {
        do {
            let (last, text) = try await page(url)
            found = detectBoard(last) ?? detectInPage(text)
        } catch {
            throw ApiError(message: "This page could not be read. Please check the address.")
        }
    }
    guard var company = found else {
        throw ApiError(message: "No supported job board was found on this page. Open one of the company's ads and use its address.")
    }
    do {
        let first = try await readBoard(company, search: "", pause: 0, get: get, post: post, quick: true, wanted: wanted)
        if !first.name.stripped.isEmpty { company.name = first.name }
        // The other boards send all ads in the first answer, so their quick read already holds the fitting ones.
        let fitting = first.fitting ?? (["smartrecruiters", "workday"].contains(company.type) ? nil : first.ads.count)
        return (company, first.total, fitting)
    } catch {
        throw ApiError(message: "The job board of \(company.board) did not answer.")
    }
}

/// Reads the ads of one company. With quick, only the first request is sent, to learn the name and the number of ads.
func readBoard(_ company: Company, search: String, pause: Double = 0.5, get: @escaping Getter, post: @escaping Poster, quick: Bool = false,
               wanted: @escaping @Sendable (String) -> Bool) async throws -> BoardAds {
    let reader = BoardReader(company: company, pause: pause, get: get, post: post, quick: quick, wanted: wanted)
    switch company.type {
    case "greenhouse": return try await reader.greenhouse()
    case "lever": return try await reader.lever("api.lever.co")
    case "lever-eu": return try await reader.lever("api.eu.lever.co")
    case "ashby": return try await reader.ashby()
    case "smartrecruiters": return try await reader.smartrecruiters()
    case "personio": return try await reader.personio()
    case "recruitee": return try await reader.recruitee()
    case "workable": return try await reader.workable()
    case "workday": return try await reader.workday(search)
    default: throw URLError(.unsupportedURL)
    }
}

private let workdayMax = 1000

private struct BoardReader: Sendable {
    let company: Company
    let pause: Double
    let get: Getter
    let post: Poster
    let quick: Bool
    let wanted: @Sendable (String) -> Bool

    private var board: String { company.board }

    private func wait() async throws { try await Task.sleep(for: .seconds(pause)) }

    private func ad(_ number: String, _ title: String, _ location: String, _ url: String, _ posted: String, _ text: String, _ remote: Bool) -> FoundAd {
        let name = plain(title)
        return FoundAd(key: company.prefix + number, company: company.name, title: name.isEmpty ? "Untitled" : name, location: location, url: url,
                       posted: String(posted.prefix(10)), text: text, remote: remote ? 1 : 0)
    }

    private func fits(_ job: Fields, _ key: String = "title") -> Bool { wanted(plain(job[key])) }

    /// The list that every answer of a board must contain.
    private func need(_ data: Fields, _ key: String) throws -> [Fields] {
        guard data.values[key] is [Any] else { throw URLError(.cannotParseResponse) }
        return data.list(key)
    }

    func greenhouse() async throws -> BoardAds {
        let jobs = try need(Fields(await get("https://boards-api.greenhouse.io/v1/boards/\(board)/jobs?content=true")), "jobs")
        return BoardAds(name: jobs.first?["company_name"] ?? "", total: jobs.count, ads: jobs.filter { fits($0) }.map { j in
            let location = j.part("location")["name"]
            return ad(j["id"], j["title"], location, j["absolute_url"], j["updated_at"], plain(j["content"]), isRemote(j["title"] + " " + location))
        })
    }

    func lever(_ host: String) async throws -> BoardAds {
        let jobs = try Fields.array(await get("https://\(host)/v0/postings/\(board)?mode=json"))
        return BoardAds(total: jobs.count, ads: jobs.filter { fits($0, "text") }.map { j in
            let location = j.part("categories")["location"]
            let parts = [j["descriptionPlain"]] + j.list("lists").map { $0["text"] + "\n" + plain($0["content"]) } + [j["additionalPlain"]]
            let day = Double(j["createdAt"]).map { dayOf(Date(timeIntervalSince1970: $0 / 1000), .current) } ?? ""
            return ad(j["id"], j["text"], location, j["hostedUrl"], day, join(parts), j["workplaceType"] == "remote" || isRemote(j["text"] + " " + location))
        })
    }

    func ashby() async throws -> BoardAds {
        let jobs = try need(Fields(await get("https://api.ashbyhq.com/posting-api/job-board/\(board)")), "jobs")
        return BoardAds(total: jobs.count, ads: jobs.filter { fits($0) }.map { j in
            let text = j["descriptionPlain"].isEmpty ? plain(j["descriptionHtml"]) : j["descriptionPlain"].stripped
            return ad(j["id"], j["title"], j["location"], j["jobUrl"], j["publishedAt"], text, j.isTrue("isRemote") || isRemote(j["title"] + " " + j["location"]))
        })
    }

    func smartrecruiters() async throws -> BoardAds {
        let base = "https://api.smartrecruiters.com/v1/companies/\(board)/postings"
        var ads: [FoundAd] = [], offset = 0
        while true {
            let page = try Fields(await get("\(base)?limit=100&offset=\(offset)")), jobs = try need(page, "content"), total = Int(page["totalFound"]) ?? 0
            if quick {
                return BoardAds(name: jobs.first?.part("company")["name"] ?? "", total: total,
                                fitting: total <= jobs.count ? jobs.filter { fits($0, "name") }.count : nil)
            }
            for j in jobs where fits(j, "name") { // The full text costs one request per ad.
                try await wait()
                let sections = try Fields(await get("\(base)/\(j["id"])")).part("jobAd").part("sections"), place = j.part("location")
                // The order inside a JSON object is lost, so use the one of the website.
                let text = ["companyDescription", "jobDescription", "qualifications", "additionalInformation"].map { plain(sections.part($0)["text"]) }
                ads.append(ad(j["id"], j["name"], [place["city"], place["country"].uppercased()].filter { !$0.isEmpty }.joined(separator: ", "),
                              "https://jobs.smartrecruiters.com/\(board)/\(j["id"])", j["releasedDate"], join(text), place.isTrue("remote") || isRemote(j["name"])))
            }
            offset += jobs.count
            if jobs.isEmpty || offset >= total { return BoardAds(total: total, ads: ads) }
            try await wait()
        }
    }

    func personio() async throws -> BoardAds {
        let url = "https://\(board).jobs.personio.de/xml"
        var all = try Node.read(await get(url)).children("position")
        func texts(_ p: Node) -> [Node] { p.child("jobDescriptions")?.children("jobDescription") ?? [] }
        let total = all.count, name = all.first?.value("subcompany") ?? ""
        // Ads written only in English have no text in the default feed.
        if !quick, all.contains(where: { texts($0).isEmpty }) {
            try await wait()
            let english = try Node.read(await get(url + "?language=en")).children("position")
            all = all.map { p in texts(p).isEmpty ? english.last { $0.value("id") == p.value("id") } ?? p : p }
        }
        return BoardAds(name: name, total: total, ads: all.filter { wanted(plain($0.value("name"))) }.map { p in
            let offices = [p.value("office")] + (p.child("additionalOffices")?.children("office").map(\.text.stripped) ?? [])
            let location = offices.filter { !$0.isEmpty }.unique.joined(separator: "; ")
            let text = texts(p).map { plain($0.value("name")) + "\n" + plain($0.value("value")) }.joined(separator: "\n\n")
            return ad(p.value("id"), p.value("name"), location, "https://\(board).jobs.personio.de/job/\(p.value("id"))", p.value("createdAt"), text,
                      isRemote(p.value("name") + " " + location))
        })
    }

    func recruitee() async throws -> BoardAds {
        let jobs = try need(Fields(await get("https://\(board).recruitee.com/api/offers/")), "offers")
        return BoardAds(name: jobs.first?["company_name"] ?? "", total: jobs.count, ads: jobs.filter { fits($0) }.map { j in
            let places = j.list("locations").map(place).filter { !$0.isEmpty }.unique.joined(separator: "; ")
            let location = places.isEmpty ? j["location"] : places
            return ad(j["id"], j["title"], location, j["careers_url"], j["published_at"], join([plain(j["description"]), plain(j["requirements"])]),
                      j.isTrue("remote") || isRemote(j["title"] + " " + location))
        })
    }

    func workable() async throws -> BoardAds {
        let data = try Fields(await get("https://apply.workable.com/api/v1/widget/accounts/\(board)?details=true")), all = try need(data, "jobs")
        let same = Dictionary(grouping: all) { $0["shortcode"] } // A job in several cities comes several times.
        let order = all.map { $0["shortcode"] }.unique
        return BoardAds(name: data["name"], total: order.count, ads: order.compactMap { number in
            guard let jobs = same[number], let j = jobs.first, fits(j) else { return nil }
            let location = jobs.map(place).filter { !$0.isEmpty }.unique.joined(separator: "; ")
            return ad(number, j["title"], location, j["url"], j["published_on"], plain(j["description"]), j.isTrue("telecommuting") || isRemote(j["title"] + " " + location))
        })
    }

    /// Workday boards can be very large, so only ads for the job title are asked for.
    func workday(_ search: String) async throws -> BoardAds {
        let names = board.components(separatedBy: "/"), tenant = names[0].components(separatedBy: ".")[0]
        let web = "https://\(names[0]).myworkdayjobs.com", base = "\(web)/wday/cxs/\(tenant)/\(names[1])"
        var ads: [FoundAd] = [], offset = 0, total: Int?
        while true {
            let body: [String: Any] = ["appliedFacets": [String: String](), "limit": 20, "offset": offset, "searchText": search]
            let page = try Fields(await post(base + "/jobs", JSONSerialization.data(withJSONObject: body))), jobs = try need(page, "jobPostings")
            let all = total ?? Int(page["total"]) ?? 0 // Later pages say 0.
            total = all
            if quick { return BoardAds(name: tenant, total: all, fitting: all <= jobs.count ? jobs.filter { fits($0) }.count : nil) }
            for j in jobs where !j["externalPath"].isEmpty && fits(j) {
                try await wait()
                let path = j["externalPath"], info = try Fields(await get(base + path)).part("jobPostingInfo")
                let places = ([info["location"]] + (info.values["additionalLocations"] as? [String] ?? [])).filter { !$0.isEmpty }.joined(separator: "; ")
                let location = places.isEmpty ? j["locationsText"] : places
                let number = path.components(separatedBy: "/").last?.components(separatedBy: "_").last ?? path
                let kind = info["remoteType"].isEmpty ? j["remoteType"] : info["remoteType"]
                ads.append(ad(number, j["title"], location, "\(web)/\(names[1])\(path)", info["startDate"], plain(info["jobDescription"]),
                              isRemote(j["title"] + " " + location + " " + kind)))
            }
            offset += jobs.count
            if jobs.isEmpty || offset >= min(all, workdayMax) { return BoardAds(name: tenant, total: all, ads: ads) }
            try await wait()
        }
    }
}

private func isRemote(_ text: String) -> Bool { Source.isRemote(text) }

private func place(_ job: Fields) -> String { [job["city"].stripped, job["country"].stripped].filter { !$0.isEmpty }.unique.joined(separator: ", ") }

private func join(_ parts: [String]) -> String { parts.map(\.stripped).filter { !$0.isEmpty }.joined(separator: "\n\n") }

/// An element of an XML file.
private final class Node {
    let name: String
    var text = "", nodes: [Node] = []

    init(_ name: String) { self.name = name }

    func children(_ name: String) -> [Node] { nodes.filter { $0.name == name } }
    func child(_ name: String) -> Node? { nodes.first { $0.name == name } }
    func value(_ name: String) -> String { child(name)?.text.stripped ?? "" }

    static func read(_ data: Data) throws -> Node {
        let builder = Builder(), parser = XMLParser(data: data)
        parser.delegate = builder
        guard parser.parse(), let root = builder.root else { throw URLError(.cannotParseResponse) }
        return root
    }

    private final class Builder: NSObject, XMLParserDelegate {
        var root: Node?, open: [Node] = []

        func parser(_ parser: XMLParser, didStartElement name: String, namespaceURI: String?, qualifiedName: String?, attributes: [String: String] = [:]) {
            let node = Node(name)
            open.last?.nodes.append(node)
            if root == nil { root = node }
            open.append(node)
        }

        func parser(_ parser: XMLParser, foundCharacters text: String) { open.last?.text += text }

        func parser(_ parser: XMLParser, foundCDATA data: Data) { open.last?.text += String(decoding: data, as: UTF8.self) }

        func parser(_ parser: XMLParser, didEndElement name: String, namespaceURI: String?, qualifiedName: String?) { open.removeLast() }
    }
}

/// Sends a JSON text, as the career pages of Workday do.
let sendJson: Poster = { url, body in try await load(url, accept: "application/json", body: body).data }

/// Reads a careers page. Its address can change on the way.
let readPage: PageReader = { url in
    let (data, address) = try await load(url, accept: "text/html")
    return (address, String(decoding: data.prefix(5_000_000), as: UTF8.self))
}
