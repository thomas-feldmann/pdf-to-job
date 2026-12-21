// Finds job titles and skills in the text of a CV. Same rules as pdftojob/cvimport.py, both are tested with the same cases.
import Foundation

/// A piece of text and its place on the page, measured from the top left corner.
struct TextLine: Codable, Equatable, Sendable {
    var left, top, right, bottom: Double
    var text: String
}

struct TextPage: Codable, Sendable {
    let width, height: Double
    let lines: [TextLine]
}

/// What the app looks for. The user can change everything.
struct Wishes: Codable, Equatable, Sendable {
    var title = "", titles: [String] = [], skills: [String] = [], near: [String] = []
    var country: String? // A code such as DE. Without it, all countries. Version 1.1 did not store one.
}

/// Joins the words of a page to lines. A wide gap starts a new piece, because it may be another column.
func joinWords(_ words: [TextLine]) -> [TextLine] {
    var lines: [TextLine] = []
    for word in words {
        let height = word.bottom - word.top, middle = (word.top + word.bottom) / 2
        if let last = lines.last, last.top < middle, middle < last.bottom, word.left - last.right < height, word.left > last.left {
            lines[lines.count - 1].text += " " + word.text
            lines[lines.count - 1].right = max(last.right, word.right)
            lines[lines.count - 1].top = min(last.top, word.top)
            lines[lines.count - 1].bottom = max(last.bottom, word.bottom)
        } else {
            lines.append(word)
        }
    }
    return lines
}

/// Puts the lines in reading order. Many CVs have a sidebar, which is read on its own.
func readColumns(_ pages: [TextPage]) -> String {
    var main: [String] = [], side: [String] = []
    for page in pages {
        guard let gutter = findGutter(page.lines, page.width) else {
            main += rows(page.lines)
            continue
        }
        let left = page.lines.filter { $0.left < gutter }, right = page.lines.filter { $0.left >= gutter }
        let leftIsWide = gutter > page.width / 2
        main += rows(leftIsWide ? left : right)
        side += rows(leftIsWide ? right : left)
    }
    return main.joined(separator: "\n") + (side.isEmpty ? "" : "\n\u{0C}\n" + side.joined(separator: "\n"))
}

/// The x position of the empty strip between two columns.
private func findGutter(_ lines: [TextLine], _ width: Double) -> Double? {
    let steps = Int(width * 0.2)..<Int(width * 0.8)
    guard let last = steps.last else { return nil }
    var best = (size: 0.0, at: 0.0), start: Int?
    for x in steps.map(Optional.some) + [nil] {
        if let x, lines.filter({ $0.left < Double(x) && Double(x) < $0.right }).count <= lines.count / 40 {
            start = start ?? x
        } else if let from = start {
            let end = (x ?? last) - 1
            if Double(end - from) > best.size { best = (Double(end - from), Double(from + end) / 2) }
            start = nil
        }
    }
    guard best.size >= 5 else { return nil }
    for side in [lines.filter { $0.left < best.at }, lines.filter { $0.left >= best.at }] {
        // A column of dates belongs to the jobs beside it and must not be read on its own.
        let dates = side.filter { period.found(in: $0.text) && $0.text.count < 30 }.count
        if side.count < 6 || Double(dates) > Double(side.count) * 0.3 { return nil }
    }
    return best.at
}

/// Joins what stands side by side, such as a job title on the left and its period on the right.
private func rows(_ lines: [TextLine]) -> [String] {
    var found: [[TextLine]] = []
    let sorted = lines.enumerated().sorted { ($0.element.top + $0.element.bottom, $0.offset) < ($1.element.top + $1.element.bottom, $1.offset) }
    for line in sorted.map(\.element) {
        let middle = (line.top + line.bottom) / 2
        if let row = found.last, row[0].top < middle, middle < row[0].bottom, row.allSatisfy({ line.left >= $0.right || line.right <= $0.left }) {
            found[found.count - 1].append(line)
        } else {
            found.append([line])
        }
    }
    return found.map { $0.sorted { $0.left < $1.left }.map(\.text).joined(separator: " | ") }
}

private enum Kind { case top, experience, skills, contact, other }

private let headingPatterns: [(Kind, String)] = [
    (.experience, #"(?:work |professional |relevant )?experience|employment(?: history)?|career(?: history)?|work history|berufserfahrung(?:en)?|(?:beruflicher )?werdegang|berufspraxis|berufliche stationen"#),
    (.other, #"education(?: and training)?|(?:schul- und )?(?:berufs)?ausbildung|bildungsweg|bildung|studium|schulbildung"#),
    (.other, #"(?:own |personal |eigene |private )?(?:projects|projekte?)"#),
    (.skills, #"(?:technical |key |core |it |professional )?skills|(?:it-|edv-|fach)?kenntnisse|f[äa]higkeiten|kompetenzen|technologies|kenntnisse und f[äa]higkeiten"#),
    (.other, #"languages?|sprach(?:en|kenntnisse)"#),
    (.other, #"(?:hobbies|interests)(?: (?:and|&) (?:hobbies|interests))?|hobbys?|interessen|hobbys und interessen"#),
    (.other, #"summary|(?:about me|profile|profil)|(?:ü|u)ber mich|kurzprofil|personal statement"#),
    (.contact, #"contact(?: details)?|kontakt(?:daten)?|pers(?:ö|o)nliche daten|personal details"#),
    (.other, #"certifi(?:cates|cations)|courses|zertifikate|weiterbildung(?:en)?"#),
    (.other, #"anlagen?|anh(?:ä|a)nge?|attachments?|enclosures?"#),
]
private let headings: [(Kind, Pattern)] = headingPatterns.map { kind, names in (kind, Pattern(#"\A(?:"# + names + #")\z"#)) }

private let month = #"(?:\d{1,2}[./]|(?:jan|feb|m[aä]r|apr|ma[iy]|jun|jul|aug|sep|o[ck]t|nov|de[cz])[a-zä]*\.?\s+)"#
private let day = #"(?:\d{1,2}\.)?"# + month + #"?(?:19|20)\d\d"#
private let now = "today|present|now|current|heute|jetzt|aktuell|laufend"
private let period = Pattern(#"(?i)(?<![\w.])(?:(?:since|seit|ab)\s+"# + day + "|" + day + #"\s*(?:[-–—]|to|bis|until)\s*(?:"# + day + "|" + now
    + #")|(?<!\d\.)"# + month + #"?(?:19|20)\d\d)(?!\w)"#)
private let ongoing = Pattern(#"(?i)\b(?:since|seit|"# + now + #")\b"#)
private let bullet = Pattern(#"^\s*[-+•*▪●‣–·›»]\s+"#)
private let noJob = Pattern(#"(?i)\b(?:projekte?|projects?|elternzeit|parental leave|arbeitssuchend|job search|sabbatical|auszeit)\b"#)
private let gender = Pattern(#"(?i)\s*[(\[](?:[a-z*]{1,3}\s*[/|]\s*){1,3}[a-z*]{1,3}[)\]]"#)
private let personName = Pattern(#"\A(?:[^\W\d_][\w.'’-]*\s+){1,3}[^\W\d_][\w'’-]+\z"#)
private let cvWord = Pattern("(?i)lebenslauf|curriculum|vitae|resume")
private let threeDigits = Pattern(#"\d{3}"#)
private let emptyBrackets = Pattern(#"\(\s*\)"#)
private let groupLabel = Pattern(#"\A([^\W\d_][^:•|,;()]{1,38}?)\s*:(?:\s+(.*))?\z"#)
private let anySeparator = Pattern("[,;•|·●▪]")
private let level = Pattern(#"(?i)\A(?:muttersprache|native(?: speaker)?|mother tongue|flie(?:ß|ss)end|fluent|business fluent|verhandlungssicher"#
    + #"|sehr gut|gut|good|grundkenntnisse|basic|basics|[abc][12](?:\s*[-/]\s*[abc][12])?)(?:\s*\(.*\))?\z"#)
/// Words that name a group of skills. A row such as "Storage | RAID | LVM" starts with a group only if it is one of these.
private let category = Pattern(#"(?i)\A(?:\w*(?:systeme?|systems?)|betriebssysteme|operating systems|storage|speicher|server\w*|netzw\w*|network\w*"#
    + #"|support|cloud|devops|virtuali[sz]\w*|datenbank\w*|databases?|programmier\w*|programming|(?:programming )?languages"#
    + #"|sprachen|frameworks?|tools?|werkzeuge|software|hardware|security|sicherheit|it-sicherheit|office|methoden|methods"#
    + #"|monitoring|automati[sz]\w*|web|frontend|backend|mobile|testing|tests?|design|management|soft skills|sonstiges|other"#
    + #"|weitere|more|(?:aus |from )?(?:eigenen |own |private |privaten )?projekten?|(?:from )?(?:own |personal )?projects)\z"#)
private let tableCell = Pattern(#"\A([^,;|()]{2,40}?)\s+\|\s+([^|]*[,;][^|]*)\z"#)
private let brokenWord = Pattern(#"[^\W\d_]-\z"#)
private let listSeparator = Pattern(#"[,;•|·●▪](?![^(]*\))"#)
private let lastBrackets = Pattern(#"\s*\([^()]*\)\s*$"#)
private let afterTitle = Pattern(#"\s+(?:at|bei|@)\s+|\s*[|,]\s*|\s+[–—-]\s+"#)
private let femaleEnding = Pattern(#"/(?:-?in|frau|r)\b"#)
private let town = Pattern(#"(?<![\d-])\d{4,5}[ \t]+([A-ZÄÖÜ][a-zäöüß]+(?:[ -][A-ZÄÖÜ][a-zäöüß]+)?)(?![\w-])"#)
private let place = Pattern(#"\A[A-ZÄÖÜ][a-zäöüß]+(?:[ -](?:am |an der |im |bei )?[A-ZÄÖÜ][a-zäöüß]+){0,2}\z"#)
private let company = Pattern(#"(?i)\b(?:gmbh|ag|inc|ltd|llc|kg|se|corp|group|remote|home ?office|hosting|software|systems?|solutions?)\b"#)
private let placeSeparator = Pattern(#"\s*[,|]\s*"#)

private func isShort(_ line: String) -> Bool { !line.isEmpty && line.count <= 90 && !bullet.found(in: line) }

/// Returns a draft that the user checks.
func readCv(_ text: String) -> Wishes {
    let sections = splitSections(text)
    let top = sections.filter { $0.kind == .top }.flatMap(\.lines).flatMap { $0.components(separatedBy: " | ") }.filter { !$0.isEmpty }
    let name = top.prefix(12).firstIndex { personName.matchesAll(of: $0) && !cvWord.found(in: $0) }
    let after = name.map { top[($0 + 1)...] } ?? top[...]
    let headline = after.prefix(2).first { isShort($0) && !$0.contains("@") && !threeDigits.found(in: $0) } ?? ""

    let about = (top + sections.filter { $0.kind == .contact }.flatMap(\.lines)).joined(separator: "\n")

    let jobs = sections.filter { $0.kind == .experience }.flatMap { entries($0.lines).prefix(60) }
    let titles = jobs.map { cleanTitle($0.title) }.filter { !$0.isEmpty }.unique.filter { !noJob.found(in: $0) }
    let currentJob = jobs.first { ongoing.found(in: $0.period) && !noJob.found(in: $0.title) }
    let current = currentJob.map { cleanTitle($0.title) } ?? ""
    return Wishes(title: current.isEmpty ? titles.first ?? cleanTitle(headline) : current, titles: Array(titles.prefix(20)),
                  skills: sections.filter { $0.kind == .skills }.flatMap { items(beforeQuote($0.lines)) },
                  near: nearPlace(about, currentJob ?? jobs.first))
}

/// A place the person can reach: the town of the address, else the place of the current job. A draft to check.
private func nearPlace(_ about: String, _ job: (title: String, place: String, period: String)?) -> [String] {
    if let found = town.groups(in: about) { return [found[1]] }
    guard let job else { return [] }
    // "Admin, Example Ltd, Berlin" names the place in the title line, else it stands in the line below.
    for parts in [Array(placeSeparator.split(job.title).dropFirst(2)), placeSeparator.split(job.place)] {
        let last = parts.last ?? ""
        if place.found(in: last) && !company.found(in: last) { return [last] }
    }
    return []
}

private let englishPhrases = [
    "fachinformatiker für systemintegration": "System Administrator",
    "fachinformatiker für anwendungsentwicklung": "Software Developer",
]

private let englishWords = [
    "systemadministrator": "System Administrator", "netzwerkadministrator": "Network Administrator",
    "datenbankadministrator": "Database Administrator", "softwareentwickler": "Software Developer",
    "webentwickler": "Web Developer", "anwendungsentwickler": "Application Developer", "entwickler": "Developer",
    "systemingenieur": "Systems Engineer", "softwareingenieur": "Software Engineer", "ingenieur": "Engineer",
    "netzwerktechniker": "Network Technician", "servicetechniker": "Service Technician",
    "systemtechniker": "Systems Technician", "techniker": "Technician", "berater": "Consultant",
    "projektleiter": "Project Manager", "teamleiter": "Team Lead", "systemarchitekt": "Systems Architect",
    "architekt": "Architect", "datenanalyst": "Data Analyst", "supportmitarbeiter": "Support Specialist",
    "kundenberater": "Customer Advisor", "fachinformatiker": "IT Specialist", "informatiker": "Computer Scientist",
    "buchhalter": "Accountant", "verkäufer": "Sales Assistant", "koch": "Cook", "lehrer": "Teacher",
    "elektriker": "Electrician", "mechaniker": "Mechanic", "krankenpfleger": "Nurse", "pflegefachkraft": "Nurse",
    "grafiker": "Graphic Designer", "sachbearbeiter": "Clerk",
]

/// The English words for a German job title, such as "Linux System Administrator", or "" if there are none.
func englishTitle(_ title: String) -> String {
    if let phrase = englishPhrases[title.lowercased()] { return phrase }
    var changed = false
    let words = title.words.map { word -> String in
        let lower = word.lowercased()
        let isIT = lower.hasPrefix("it-"), base = isIT ? String(lower.dropFirst(3)) : lower
        guard let english = englishWords[base] ?? (base.hasSuffix("in") ? englishWords[String(base.dropLast(2))] : nil) else { return word }
        changed = true
        return (isIT ? "IT " : "") + english
    }
    return changed ? words.joined(separator: " ") : ""
}

private func splitSections(_ text: String) -> [(kind: Kind, lines: [String])] {
    var parts: [(kind: Kind, lines: [String])] = [(.top, [])]
    var blank = true // Was the line before empty?
    var inline = false // Did the current section start with "Heading: text"?
    let marked = text.replacingOccurrences(of: "\n\u{0C}\n", with: "\n\0\n")
    for raw in marked.split(omittingEmptySubsequences: false, whereSeparator: \.isNewline) {
        if raw == "\0" { // Another column
            parts.append((.top, []))
            blank = true
            inline = false
            continue
        }
        let line = raw.split(whereSeparator: \.isWhitespace).joined(separator: " ")
        var bare = line.strip(" :•|#").lowercased()
        if bare.words.count >= 4 && bare.words.allSatisfy({ $0.count <= 3 }) { bare = bare.replacingOccurrences(of: " ", with: "") } // "A t t a c h m e n t s"
        // "Kenntnisse: Linux, Debian" is a heading with its first line. Inside an entry such a line stays text,
        // so it only counts after an empty line, at the top or after another such line.
        if let kind = headings.first(where: { $0.1.found(in: bare) })?.0 {
            parts.append((kind, []))
            inline = false
        } else if blank || inline || parts[parts.count - 1].kind == .top,
                  let colon = line.firstIndex(of: ":"),
                  let label = inlineLabel(String(line[..<colon]), rest: String(line[line.index(after: colon)...])),
                  let kind = headings.first(where: { $0.1.found(in: label.name.lowercased()) })?.0 {
            parts.append((kind, [label.rest]))
            inline = true
        } else {
            parts[parts.count - 1].lines.append(line)
        }
        blank = line.isEmpty
    }
    return parts
}

/// The name before the colon of "Kenntnisse: Linux, Debian" and the text after it, if the line looks like that.
private func inlineLabel(_ name: String, rest: String) -> (name: String, rest: String)? {
    let name = name.hasSuffix(" ") ? String(name.dropLast()) : name
    guard rest.hasPrefix(" "), let first = name.first, first.isLetter, (2...39).contains(name.count),
          !name.contains("•"), !name.contains("|") else { return nil }
    let text = rest.drop { $0 == " " }
    return text.isEmpty ? nil : (name, String(text))
}

/// Splits a section into entries. Each one is recognised by its period, such as "2019 - 2021".
private func entries(_ lines: [String]) -> [(title: String, place: String, period: String)] {
    let starts = lines.enumerated().compactMap { index, line -> (Int, Range<String.Index>)? in
        // A year inside a sentence is no period: what is left beside it must be short.
        guard let hit = period.first(in: line), !bullet.found(in: line), line.count - line[hit].count <= 60 else { return nil }
        return (index, hit)
    }
    let first = lines.first { !$0.isEmpty } ?? ""
    let titleAbove = !starts.isEmpty && !period.found(in: first)
    var begin: [(head: Int, period: String, at: Int, rest: String)] = []
    for (index, hit) in starts {
        let line = lines[index]
        let rest = emptyBrackets.replace(in: line[..<hit.lowerBound] + " " + line[hit.upperBound...], with: "").strip(" |,;:–—-")
        var head = index
        if rest.isEmpty && titleAbove {
            while head > 0, index - head < 2, isShort(lines[head - 1]), begin.isEmpty || head - 1 > begin[begin.count - 1].at { head -= 1 }
        }
        begin.append((head, String(line[hit]), index, rest))
    }
    return begin.enumerated().map { number, entry in
        let end = number + 1 < begin.count ? begin[number + 1].head : lines.count
        let below = entry.at + 1 < end ? Array(lines[(entry.at + 1)..<end]) : []
        let body = ([entry.rest] + lines[entry.head..<entry.at] + below).filter { !$0.isEmpty }
        let next = body.dropFirst().first ?? ""
        let place = isShort(next) && !next.hasSuffix(".") ? next : ""
        return (String((body.first ?? "").prefix(300)), String(place.prefix(300)), entry.period)
    }
}

/// Joins words that were split at the end of a line, such as "Linux-" and "Distributionen".
private func joinBroken(_ lines: [String]) -> [String] {
    var found: [String] = []
    for line in lines {
        if let last = found.last, brokenWord.found(in: last), let first = line.first, first.isLetter {
            found[found.count - 1] = String(last.dropLast()) + (first.isUppercase ? "-" : "") + line
        } else {
            found.append(line)
        }
    }
    return found
}

/// Pairs of group and line. Groups are "Systems: Linux, Windows" or a short line above a line with several items. As grouped() in cvimport.py.
private func grouped(_ raw: [String]) -> [(group: String, line: String)] {
    let lines = joinBroken(raw.filter { !$0.stripped.isEmpty }).map { bullet.replace(in: $0, with: "").stripped }
    // A table with the group in the first cell: "Storage | RAID, LVM, iSCSI"
    if lines.filter({ tableCell.found(in: $0) }).count >= 2 {
        var found: [(group: String, line: String)] = []
        for line in lines {
            let hit = tableCell.groups(in: line)
            let head = String(line.split(separator: ",", omittingEmptySubsequences: false).first ?? "")
            let first = head.words
            if let hit, hit[1].words.count <= 4 {
                found.append((hit[1].stripped, hit[2]))
            } else if hit == nil, !line.contains("|"), first.count >= 3 { // The cells ran together: "Own projects nginx, Git"
                found.append((first.dropLast().joined(separator: " "), first.last! + String(line.dropFirst(head.count))))
            } else {
                found.append((found.last?.group ?? "", line))
            }
        }
        return found
    }
    // Rows of single cells: "Storage | RAID / mdadm | LVM", the first cell naming the group.
    let rows = lines.map { $0.components(separatedBy: " | ") }
    let named = rows.filter { $0.count >= 3 && category.found(in: $0[0].stripped) }.count
    let aboveList = lines.indices.dropLast().contains { !anySeparator.found(in: lines[$0]) && anySeparator.found(in: lines[$0 + 1]) }
    if named >= 2 && !aboveList {
        var found: [(group: String, line: String)] = [], group = ""
        for whole in rows {
            var row = whole
            let first = row[0].words
            if category.found(in: row[0].stripped) && row.count >= 2 {
                group = row[0].stripped
                row.removeFirst()
            } else if first.count >= 2 && category.found(in: first.dropLast().joined(separator: " ")) { // "Own projects nginx | Git"
                group = first.dropLast().joined(separator: " ")
                row = [first.last!] + row.dropFirst()
            }
            found += row.map { (group, $0) }
        }
        return found
    }
    // One short line above a list can be an item that stands alone. Only a pattern that repeats shows groups.
    var alone = Set(lines.indices.dropLast().filter {
        !anySeparator.found(in: lines[$0]) && lines[$0].words.count <= 4 && !level.found(in: lines[$0])
            && anySeparator.found(in: lines[$0 + 1]) && !groupLabel.found(in: lines[$0 + 1])
    })
    if alone.count < 2 { alone = [] }
    var found: [(group: String, line: String)] = [], group = ""
    for (i, line) in lines.enumerated() {
        let cells = line.components(separatedBy: " | ")
        if cells.count >= 2 && cells.allSatisfy({ category.found(in: $0.stripped) }) { continue } // Headings of a grid with several columns
        if let label = groupLabel.groups(in: line) {
            group = label[1].stripped
            if !label[2].isEmpty { found.append((group, label[2])) }
        } else if alone.contains(i) {
            group = line
        } else {
            found.append((group, line))
        }
    }
    return found
}

/// Splits lists such as "Systems: Linux (Debian, Ubuntu), Windows" into their items.
private func items(_ lines: [String]) -> [String] {
    var found: [String] = [], known = Set<String>()
    for (_, line) in grouped(lines) {
        for part in listSeparator.split(line).map({ $0.strip(" .-–") })
        where (2...60).contains(part.count) && part.words.count <= 7 && known.insert(part.lowercased()).inserted {
            found.append(part)
        }
    }
    return Array(found.prefix(80))
}

/// A quote from a reference letter ends a short list.
private func beforeQuote(_ lines: [String]) -> [String] {
    guard let end = lines.firstIndex(where: { line in line.first.map { "„“\"'»«".contains($0) } ?? false }) else { return lines }
    return Array(lines[..<end])
}

private func cleanTitle(_ title: String) -> String {
    let short = afterTitle.split(lastBrackets.replace(in: gender.replace(in: title, with: ""), with: ""))[0]
    return String(femaleEnding.replace(in: short, with: "").stripped.prefix(100))
}
