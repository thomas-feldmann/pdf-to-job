// Reads public ads directly from two job sites. Same requests as arbeitsagentur() and arbeitnow() in pdftojob/sources.py.
import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

struct FoundAd: Codable, Equatable, Sendable {
    var key, company, title, location, url, posted, text: String
    var remote: Int
}

/// Reads one address. The tests use their own.
typealias Getter = @Sendable (_ url: String, _ headers: [String: String]) async throws -> Data

enum Source: String, CaseIterable, Sendable {
    case agency = "Federal Employment Agency", arbeitnow = "Arbeitnow"

    var prefix: String { self == .agency ? "arbeitsagentur:" : "arbeitnow:" }

    static let maxDetails = 20 // Full texts per search, to be gentle with the job site
    private static let agencyAddress = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc"
    private static let agencyKey = ["X-API-Key": "jobboerse-jobsuche"] // Not a secret: everybody uses this one.

    /// hasText: ads whose full text is known already. pause: seconds between two requests.
    func ads(title: String, wanted: (String) -> Bool, hasText: (String) -> Bool = { _ in false }, pause: Double = 0.5, get: Getter) async throws -> [FoundAd] {
        self == .agency ? try await Self.readAgency(title, wanted, hasText, pause, get) : try await Self.readArbeitnow(wanted, pause, get)
    }

    private struct AgencyList: Decodable {
        struct Ad: Decodable {
            struct Place: Decodable {
                struct Address: Decodable { let ort: String? }
                let adresse: Address?
            }
            let referenznummer: String
            let stellenangebotsTitel, hauptberuf, firma, externeURL, datumErsteVeroeffentlichung: String?
            let stellenlokationen: [Place]?
        }
        let ergebnisliste: [Ad]?
    }
    private struct AgencyDetails: Decodable { let stellenangebotsBeschreibung: String? }

    private static func readAgency(_ search: String, _ wanted: (String) -> Bool, _ hasText: (String) -> Bool, _ pause: Double, _ get: Getter) async throws -> [FoundAd] {
        let query = "was=\(encode(search, spaceAs: "+"))&size=50&page=1&angebotsart=1"
        let list = try JSONDecoder().decode(AgencyList.self, from: await get("\(agencyAddress)/v6/jobs?\(query)", agencyKey)).ergebnisliste ?? []
        var found: [FoundAd] = [], details = 0
        for ad in list {
            let number = ad.referenznummer, title = [ad.stellenangebotsTitel, ad.hauptberuf].compactMap { $0 }.first { !$0.isEmpty } ?? ""
            let key = "arbeitsagentur:online:\(number)"
            var text = ""
            if wanted(title), !hasText(key), details < maxDetails {
                details += 1
                try await Task.sleep(for: .seconds(pause))
                let address = "\(agencyAddress)/v4/jobdetails/\(Data(number.utf8).base64EncodedString())"
                do {
                    text = plain(try JSONDecoder().decode(AgencyDetails.self, from: await get(address, agencyKey)).stellenangebotsBeschreibung ?? "")
                } catch where !Task.isCancelled { // Some ads vanish between list and details. The others are still useful.
                }
            }
            let places = (ad.stellenlokationen ?? []).compactMap { $0.adresse?.ort }.filter { !$0.isEmpty }
            let ownPage = "https://www.arbeitsagentur.de/jobsuche/jobdetail/" + encode(number, also: "/")
            found.append(makeAd(key, company: ad.firma ?? "Unknown employer", title: title, location: places.unique.joined(separator: "; "),
                                url: ad.externeURL.flatMap { $0.isEmpty ? nil : $0 } ?? ownPage,
                                posted: String((ad.datumErsteVeroeffentlichung ?? "").prefix(10)), text: text, remote: isRemote(title)))
        }
        return found
    }

    private struct ArbeitnowPage: Decodable {
        struct Ad: Decodable {
            let slug, title: String
            let company_name, location, url, description: String?
            let remote: Bool?
            let created_at: Double?
        }
        struct Links: Decodable { let next: String? }
        let data: [Ad]
        let links: Links?
    }

    /// The newest ads. Only ads with a wanted title are kept, because the site covers all professions.
    private static func readArbeitnow(_ wanted: (String) -> Bool, _ pause: Double, _ get: Getter) async throws -> [FoundAd] {
        var found: [FoundAd] = []
        for number in 1...4 {
            if number > 1 { try await Task.sleep(for: .seconds(pause)) }
            let page = try JSONDecoder().decode(ArbeitnowPage.self, from: await get("https://www.arbeitnow.com/api/job-board-api?page=\(number)", [:]))
            for ad in page.data where wanted(ad.title) {
                let location = ad.location ?? ""
                found.append(makeAd("arbeitnow:online:\(ad.slug)", company: ad.company_name ?? "", title: ad.title, location: location, url: ad.url ?? "",
                                    posted: ad.created_at.map { dayOf(Date(timeIntervalSince1970: $0)) } ?? "", text: plain(ad.description ?? ""),
                                    remote: ad.remote == true || isRemote(ad.title + " " + location)))
            }
            if (page.links?.next ?? "").isEmpty { break }
        }
        return found
    }

    private static func makeAd(_ key: String, company: String, title: String, location: String, url: String, posted: String, text: String, remote: Bool) -> FoundAd {
        let name = plain(title)
        return FoundAd(key: key, company: company, title: name.isEmpty ? "Untitled" : name, location: location, url: url, posted: posted, text: text, remote: remote ? 1 : 0)
    }

    private static func isRemote(_ text: String) -> Bool { Pattern(#"(?i)\b(remote|home ?office)\b"#).found(in: text) }

    private static func dayOf(_ date: Date) -> String {
        let day = Calendar(identifier: .gregorian).dateComponents([.year, .month, .day], from: date)
        return String(format: "%04d-%02d-%02d", day.year ?? 0, day.month ?? 0, day.day ?? 0)
    }

    private static func encode(_ text: String, also: String = "", spaceAs space: String = "%20") -> String {
        let allowed = CharacterSet(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~ " + also)
        return (text.addingPercentEncoding(withAllowedCharacters: allowed) ?? "").replacingOccurrences(of: " ", with: space)
    }
}

/// Reads one address from the internet.
let readAddress: Getter = { url, headers in
    guard let address = URL(string: url) else { throw ApiError(message: "This is not a valid address.") }
    var request = URLRequest(url: address, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 30)
    request.setValue("pdf-to-job (personal job search tool)", forHTTPHeaderField: "User-Agent")
    request.setValue("application/json", forHTTPHeaderField: "Accept")
    for (name, value) in headers { request.setValue(value, forHTTPHeaderField: name) }
    let (data, response) = try await URLSession.shared.data(for: request)
    guard let status = (response as? HTTPURLResponse)?.statusCode, status < 400 else { throw URLError(.badServerResponse) }
    return data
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

private func unescape(_ text: String) -> String {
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
