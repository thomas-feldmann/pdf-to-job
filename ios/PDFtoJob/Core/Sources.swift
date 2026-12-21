// Reads public ads directly from job sites. Same requests as in pdftojob/sources.py.
import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
#if canImport(FoundationXML)
import FoundationXML
#endif

struct FoundAd: Codable, Equatable, Sendable {
    var key, company, title, location, url, posted, text: String
    var remote: Int
}

/// Reads one address. The tests use their own.
typealias Getter = @Sendable (_ url: String) async throws -> Data

/// The job sites. The raw value is the name in the configuration of the Python program.
enum Source: String, CaseIterable, Sendable {
    case himalayas, jobicy, remoteok, workingnomads, arbetsformedlingen, germantechjobs, berlinstartupjobs, swissdevjobs
    case devitjobsUK = "devitjobs-uk", devitjobsUS = "devitjobs-us", devitjobsFR = "devitjobs-fr", devitjobsNL = "devitjobs-nl", feinaactiva

    /// The name that must be shown with every ad of the site.
    var name: String {
        switch self {
        case .himalayas: "Himalayas"
        case .jobicy: "Jobicy"
        case .remoteok: "Remote OK"
        case .workingnomads: "Working Nomads"
        case .arbetsformedlingen: "Arbetsförmedlingen"
        case .germantechjobs: "GermanTechJobs"
        case .berlinstartupjobs: "Berlin Startup Jobs"
        case .swissdevjobs: "SwissDevJobs"
        case .devitjobsUK: "DevITjobs UK"
        case .devitjobsUS: "DevITjobs US"
        case .devitjobsFR: "DevITjobs FR"
        case .devitjobsNL: "DevITjobs NL"
        case .feinaactiva: "Feina Activa"
        }
    }

    var prefix: String { rawValue + ":" }

    /// What this site gets to search for: Himalayas and Jobicy only know English titles. "" for sites that get nothing.
    func query(for title: String) -> String {
        switch self {
        case .himalayas, .jobicy: englishTitle(title).isEmpty ? title : englishTitle(title)
        case .arbetsformedlingen: title
        default: ""
        }
    }

    private var onlyIn: String? {
        switch self {
        case .arbetsformedlingen: "SE"
        case .germantechjobs, .berlinstartupjobs: "DE"
        case .swissdevjobs: "CH"
        case .devitjobsUK: "GB"
        case .devitjobsUS: "US"
        case .devitjobsFR: "FR"
        case .devitjobsNL: "NL"
        case .feinaactiva: "ES"
        default: nil
        }
    }

    /// The sites that have jobs for a country. Without a country these are all.
    static func all(for country: String) -> [Source] { allCases.filter { country.isEmpty || $0.onlyIn == nil || $0.onlyIn == country } }

    static func of(_ key: String) -> Source? { allCases.first { key.hasPrefix($0.prefix) } }

    /// The ads with a wanted title. pause: seconds between two requests.
    func ads(title: String, country: String, wanted: (String) -> Bool, pause: Double = 0.5, get: Getter) async throws -> [FoundAd] {
        switch self {
        case .himalayas: try await Self.readHimalayas(query(for: title), country, wanted, pause, get)
        case .jobicy: try await Self.readJobicy(query(for: title), country, wanted, get)
        case .remoteok: try await newest("https://remoteok.com/api", "position", "company", "date", country, wanted, get)
        case .workingnomads: try await newest("https://www.workingnomads.com/api/exposed_jobs/", "title", "company_name", "pub_date", country, wanted, get)
        case .arbetsformedlingen: try await Self.readArbetsformedlingen(title, wanted, get)
        case .germantechjobs: try await readTechJobs("germantechjobs.de", "Germany", wanted, get)
        case .swissdevjobs: try await readTechJobs("swissdevjobs.ch", "Switzerland", wanted, get)
        case .devitjobsUK: try await readTechJobs("devitjobs.uk", "United Kingdom", wanted, get)
        case .devitjobsUS: try await readTechJobs("devitjobs.com", "United States", wanted, get)
        case .devitjobsFR: try await readTechJobs("devitjobs.fr", "France", wanted, get)
        case .devitjobsNL: try await readTechJobs("devitjobs.nl", "Netherlands", wanted, get)
        case .feinaactiva: try await Self.readFeinaActiva(wanted, get)
        case .berlinstartupjobs: try await Self.readBerlinStartupJobs(wanted, pause, get)
        }
    }

    private static func readHimalayas(_ search: String, _ country: String, _ wanted: (String) -> Bool, _ pause: Double, _ get: Getter) async throws -> [FoundAd] {
        var found: [FoundAd] = []
        for page in 1...3 {
            if page > 1 { try await Task.sleep(for: .seconds(pause)) }
            let query = "q=\(encode(search))\(country.isEmpty ? "" : "&country=\(country)")&page=\(page)"
            let data = try Fields(await get("https://himalayas.app/jobs/api/search?\(query)")), jobs = data.list("jobs")
            for j in jobs where wanted(j["title"]) && !isOver(j.day("expiryDate")) {
                let places = j.values["locationRestrictions"] as? [String] ?? []
                let number = j["guid"].components(separatedBy: "/companies/").last ?? ""
                found.append(Self.himalayas.remoteAd(number, j["title"], plain(j["companyName"]), places.count < 7 ? places.joined(separator: ", ") : "\(places.count) countries",
                                                     j["applicationLink"], j.day("pubDate"), j["description"]))
            }
            if jobs.isEmpty || page * 20 >= Int(data["totalCount"]) ?? 0 { break }
        }
        return found
    }

    private static func readJobicy(_ search: String, _ country: String, _ wanted: (String) -> Bool, _ get: Getter) async throws -> [FoundAd] {
        let place = countries.first { $0.code == country }?.jobicy ?? ""
        let area = country.isEmpty ? "" : "&geo=\(place.isEmpty ? "anywhere" : place)"
        return try Fields(await get("https://jobicy.com/api/jobs?count=100&tag=\(encode(search))\(area)")).list("jobs").compactMap { j in
            let title = plain(j["jobTitle"])
            guard wanted(title), !isOver(j["expiryDate"]) else { return nil }
            let places = j["jobGeo"].split(separator: ",").map { String($0).stripped }.filter { !$0.isEmpty }.unique.joined(separator: ", ")
            return Self.jobicy.remoteAd(j["id"], title, plain(j["companyName"]), places, j["url"], j["pubDate"], j["jobDescription"])
        }
    }

    /// Remote OK and Working Nomads give their newest ads for all countries. Jobs for other countries do not count as remote.
    private func newest(_ address: String, _ titleKey: String, _ companyKey: String, _ dayKey: String, _ country: String, _ wanted: (String) -> Bool,
                        _ get: Getter) async throws -> [FoundAd] {
        try Fields.array(await get(address)).compactMap { j in
            let title = plain(j[titleKey]), location = plain(j["location"])
            guard !title.isEmpty, wanted(title) else { return nil } // The first entry of Remote OK contains only the terms.
            let number = j["id"].isEmpty ? lastPart(j["url"]) : j["id"]
            return remoteAd(number, title, plain(j[companyKey]), location, j["url"], j[dayKey], j["description"], remote: isOpen(location, in: country))
        }
    }

    private static func readArbetsformedlingen(_ search: String, _ wanted: (String) -> Bool, _ get: Getter) async throws -> [FoundAd] {
        try Fields(await get("https://jobsearch.api.jobtechdev.se/search?q=\(encode(search))&limit=100")).list("hits").compactMap { j in
            let title = plain(j["headline"]), address = j.part("workplace_address")
            guard wanted(title) else { return nil }
            let places = [address["municipality"], address["country"].isEmpty ? "Sverige" : address["country"]].filter { !$0.isEmpty }.unique
            return Self.arbetsformedlingen.ad(j["id"], title, j.part("employer")["name"], places.joined(separator: ", "), j["webpage_url"], String(j["publication_date"].prefix(10)),
                                              j.part("description")["text"], remote: isRemote(title))
        }
    }

    /// IT job sites of one family with the same feed.
    private func readTechJobs(_ host: String, _ country: String, _ wanted: (String) -> Bool, _ get: Getter) async throws -> [FoundAd] {
        try Feed.read(await get("https://\(host)/rss")).compactMap { item in
            // Like "Linux Engineer (m/w/d) @ Example GmbH [50.000 - 80.000 €]"
            let both = item.title.stripped
            guard both.hasSuffix("]"), let end = both.range(of: " [", options: .backwards), let middle = Pattern(#"\s+@ "#).first(in: both),
                  middle.upperBound < end.lowerBound else { return nil }
            let title = plain(String(both[..<middle.lowerBound]))
            guard wanted(title) else { return nil }
            return ad(lastPart(item.link.components(separatedBy: "?")[0]), title, plain(String(both[middle.upperBound..<end.lowerBound])), country,
                      item.link, feedDay(item.day), item.text, remote: Self.isRemote(title))
        }
    }

    private static func readFeinaActiva(_ wanted: (String) -> Bool, _ get: Getter) async throws -> [FoundAd] {
        try Feed.read(await get("https://feinaactiva.gencat.cat/api/offers/offers-xml"), entry: "ad").compactMap { item in
            let title = plain(item.title)
            guard wanted(title) else { return nil }
            let text = ["content", "experience", "requirements", "studies", "contract", "workingHours"].map { plain(item[$0]) }.filter { !$0.isEmpty }
            let places = [item["city"].lowercased().capitalized, "Catalonia, Spain"].filter { !$0.isEmpty }
            var ad = Self.feinaactiva.ad(item["id"], title, plain(item["company"]), places.joined(separator: ", "), item["url"],
                                         item["date"].components(separatedBy: "/").reversed().joined(separator: "-"), "", remote: isRemote(title))
            ad.text = text.joined(separator: "\n\n")
            return ad
        }
    }

    private static func readBerlinStartupJobs(_ wanted: (String) -> Bool, _ pause: Double, _ get: Getter) async throws -> [FoundAd] {
        var found: [FoundAd] = []
        for page in 1...3 {
            if page > 1 { try await Task.sleep(for: .seconds(pause)) }
            for item in try Feed.read(await get("https://berlinstartupjobs.com/feed/" + (page > 1 ? "?paged=\(page)" : ""))) {
                let both = plain(item.title)
                guard let middle = both.range(of: " // ", options: .backwards), wanted(String(both[..<middle.lowerBound])) else { continue }
                let title = String(both[..<middle.lowerBound])
                found.append(Self.berlinstartupjobs.ad(lastPart(item.link), title, String(both[middle.upperBound...]), "Berlin", item.link, feedDay(item.day), item.text,
                                                       remote: isRemote(title)))
            }
        }
        return found
    }

    private func ad(_ number: String, _ title: String, _ company: String, _ location: String, _ url: String, _ posted: String, _ html: String, remote: Bool) -> FoundAd {
        let name = plain(title)
        return FoundAd(key: "\(prefix)online:\(number)", company: company.isEmpty ? "Unknown employer" : company, title: name.isEmpty ? "Untitled" : name,
                       location: location, url: url, posted: posted, text: plain(html), remote: remote ? 1 : 0)
    }

    private func remoteAd(_ number: String, _ title: String, _ company: String, _ location: String, _ url: String, _ posted: String, _ html: String, remote: Bool = true) -> FoundAd {
        ad(number, title, company, "Remote: \(location.isEmpty ? "Worldwide" : location)", url, String(posted.prefix(10)), html, remote: remote)
    }

    static func isRemote(_ text: String) -> Bool { Pattern(#"(?i)\b(remote|home ?office)\b"#).found(in: text) }

    private static func isOver(_ day: String) -> Bool { !day.isEmpty && day.prefix(10) < dayOf(Date(), .current) }

    private static func encode(_ text: String) -> String {
        let allowed = CharacterSet(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~ ")
        return (text.addingPercentEncoding(withAllowedCharacters: allowed) ?? "").replacingOccurrences(of: " ", with: "+")
    }
}

/// Can somebody in this country take a remote job with this location? The same rules as is_open() in pdftojob/countries.py.
func isOpen(_ location: String, in code: String) -> Bool {
    guard let country = countries.first(where: { $0.code == code }), !location.stripped.isEmpty else { return true }
    func has(_ words: [String], _ text: String) -> Bool {
        words.contains { Pattern(#"(?<!\w)"# + NSRegularExpression.escapedPattern(for: $0) + #"(?!\w)"#).found(in: text) }
    }
    if let without = Pattern(#"\((?:excluding|except|not) [^)]*\)"#).first(in: location), has([country.name], String(location[without])) { return false }
    let names = [country.name, country.region] + (moreNames[code] ?? []) + (moreRegions[country.region] ?? []) + (euCountries.contains(code) ? ["EU", "European Union"] : [])
    return has(names, location) || (!location.contains("Anywhere in") && has(["Worldwide", "Anywhere", "Global"], location))
}

func dayOf(_ date: Date, _ zone: TimeZone) -> String {
    var calendar = Calendar(identifier: .gregorian)
    calendar.timeZone = zone
    let day = calendar.dateComponents([.year, .month, .day], from: date)
    return String(format: "%04d-%02d-%02d", day.year ?? 0, day.month ?? 0, day.day ?? 0)
}

private func lastPart(_ address: String) -> String { address.split(separator: "/").last.map(String.init) ?? "" }

/// The day of "Sat, 19 Dec 2026 18:44:27 GMT".
private func feedDay(_ text: String) -> String {
    let months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    guard let place = Pattern("[0-9]{1,2} [A-Z][a-z]{2} [0-9]{4}").first(in: text) else { return "" }
    let parts = text[place].split(separator: " ")
    guard let month = months.firstIndex(of: String(parts[1])), let day = Int(parts[0]) else { return "" }
    return "\(parts[2])-" + String(format: "%02d-%02d", month + 1, day)
}

/// A JSON object whose fields may be missing, null, a text or a number.
struct Fields {
    let values: [String: Any]

    init(values: [String: Any]) { self.values = values }

    init(_ data: Data) throws {
        guard let found = try JSONSerialization.jsonObject(with: data) as? [String: Any] else { throw URLError(.cannotParseResponse) }
        values = found
    }

    static func array(_ data: Data) throws -> [Fields] {
        guard let found = try JSONSerialization.jsonObject(with: data) as? [[String: Any]] else { throw URLError(.cannotParseResponse) }
        return found.map { Fields(values: $0) }
    }

    subscript(_ key: String) -> String { values[key] as? String ?? (values[key] as? NSNumber)?.stringValue ?? "" }

    func list(_ key: String) -> [Fields] { (values[key] as? [[String: Any]] ?? []).map { Fields(values: $0) } }

    func isTrue(_ key: String) -> Bool { values[key] as? Bool == true }

    func part(_ key: String) -> Fields { Fields(values: values[key] as? [String: Any] ?? [:]) }

    /// The day of a number of seconds since 1970.
    func day(_ key: String) -> String { Double(self[key]).map { dayOf(Date(timeIntervalSince1970: $0), TimeZone(secondsFromGMT: 0)!) } ?? "" }
}

/// The entries of an RSS feed.
private final class Feed: NSObject, XMLParserDelegate {
    struct Item {
        var fields: [String: String] = [:]
        subscript(_ name: String) -> String { (fields[name] ?? "").stripped }
        var title: String { fields["title"] ?? "" }
        var link: String { self["link"] }
        var day: String { self["pubDate"] }
        var text: String { self["description"] }
    }

    private let entry: String
    private var items: [Item] = [], item: Item?, field = "", value = ""

    private init(_ entry: String) { self.entry = entry }

    /// The entries of an RSS feed or of a similar XML file.
    static func read(_ data: Data, entry: String = "item") throws -> [Item] {
        let feed = Feed(entry), parser = XMLParser(data: data)
        parser.delegate = feed
        guard parser.parse() else { throw URLError(.cannotParseResponse) }
        return feed.items
    }

    func parser(_ parser: XMLParser, didStartElement name: String, namespaceURI: String?, qualifiedName: String?, attributes: [String: String] = [:]) {
        if name == entry { item = Item() }
        (field, value) = (name, "")
    }

    private var isWanted: Bool { item != nil && field != "" }

    func parser(_ parser: XMLParser, foundCharacters text: String) { if isWanted { value += text } }

    func parser(_ parser: XMLParser, foundCDATA data: Data) { if isWanted { value += String(decoding: data, as: UTF8.self) } }

    func parser(_ parser: XMLParser, didEndElement name: String, namespaceURI: String?, qualifiedName: String?) {
        if name == field { item?.fields[name] = value }
        field = ""
        if name == entry, let done = item {
            items.append(done)
            item = nil
        }
    }
}

/// Reads one address from the internet.
let readAddress: Getter = { url in try await load(url, accept: "application/json, text/xml;q=0.9, */*;q=0.1").data }

/// With a body, the request is a POST. Returns the answer and the last address.
func load(_ url: String, accept: String, body: Data? = nil) async throws -> (data: Data, address: String) {
    guard let address = URL(string: url) else { throw ApiError(message: "This is not a valid address.") }
    var request = URLRequest(url: address, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 30)
    request.setValue("pdf-to-job (personal job search tool)", forHTTPHeaderField: "User-Agent")
    request.setValue(accept, forHTTPHeaderField: "Accept")
    if let body {
        request.httpMethod = "POST"
        request.httpBody = body
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
    }
    let (data, response) = try await URLSession.shared.data(for: request)
    guard let status = (response as? HTTPURLResponse)?.statusCode, status < 400 else { throw URLError(.badServerResponse) }
    return (data, response.url?.absoluteString ?? url)
}

/// HTML, also double-escaped, to readable plain text.
func plain(_ html: String) -> String {
    var text = unescape(html)
    for (pattern, new) in htmlRules { text = pattern.replace(in: text, with: new) }
    text = unescape(text).replacingOccurrences(of: "\u{A0}", with: " ")
    text = manySpaces.replace(in: text, with: " ")
    return manyLines.replace(in: text, with: "\n\n").stripped
}

private let htmlRules = [
    (Pattern(#"(?is)<(script|style)\b.*?</\1>"#), " "), (Pattern("(?i)<li[^>]*>"), "\n- "),
    (Pattern(#"(?i)<(br|/p|/div|/h\d|/ul|/ol)\b[^>]*>"#), "\n"), (Pattern("<[^>]+>"), " "),
]
private let manySpaces = Pattern(#"[ \t\r\f\x0B]+"#)
private let manyLines = Pattern(#" ?\n(?:\s*\n)+"#)
private let entity = try! NSRegularExpression(pattern: "&(#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z]+[0-9]{0,2});")

func unescape(_ text: String) -> String {
    guard text.contains("&") else { return text }
    var result = "", start = text.startIndex
    for match in entity.matches(in: text, range: NSRange(text.startIndex..., in: text)) {
        guard let whole = Range(match.range, in: text), let inner = Range(match.range(at: 1), in: text) else { continue }
        let name = text[inner]
        let code: UInt32? = name.hasPrefix("#x") || name.hasPrefix("#X") ? UInt32(name.dropFirst(2), radix: 16)
            : name.hasPrefix("#") ? UInt32(name.dropFirst()) : entities[String(name)]
        guard let scalar = code.flatMap(Unicode.Scalar.init) else { continue }
        result += text[start..<whole.lowerBound]
        result.unicodeScalars.append(scalar)
        start = whole.upperBound
    }
    return result + text[start...]
}

/// The names that occur in job ads: basic signs, all of Latin-1, and typographic signs.
private let entities: [String: UInt32] = {
    let latin = """
        nbsp iexcl cent pound curren yen brvbar sect uml copy ordf laquo not shy reg macr deg plusmn sup2 sup3 acute micro para middot cedil sup1 \
        ordm raquo frac14 frac12 frac34 iquest Agrave Aacute Acirc Atilde Auml Aring AElig Ccedil Egrave Eacute Ecirc Euml Igrave Iacute Icirc Iuml \
        ETH Ntilde Ograve Oacute Ocirc Otilde Ouml times Oslash Ugrave Uacute Ucirc Uuml Yacute THORN szlig agrave aacute acirc atilde auml aring \
        aelig ccedil egrave eacute ecirc euml igrave iacute icirc iuml eth ntilde ograve oacute ocirc otilde ouml divide oslash ugrave uacute ucirc \
        uuml yacute thorn yuml
        """.split(separator: " ")
    var names: [String: UInt32] = [
        "amp": 38, "lt": 60, "gt": 62, "quot": 34, "apos": 39, "ndash": 8211, "mdash": 8212, "lsquo": 8216, "rsquo": 8217, "sbquo": 8218,
        "ldquo": 8220, "rdquo": 8221, "bdquo": 8222, "bull": 8226, "hellip": 8230, "euro": 8364, "trade": 8482, "rarr": 8594, "ensp": 8194,
        "emsp": 8195, "thinsp": 8201, "zwnj": 8204, "lsaquo": 8249, "rsaquo": 8250, "check": 10003,
    ]
    for (offset, name) in latin.enumerated() { names[String(name)] = 160 + UInt32(offset) }
    return names
}()
