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

private enum Kind { case top, experience, skills, other }

private let headingPatterns: [(Kind, String)] = [
    (.experience, #"(?:work |professional |relevant )?experience|employment(?: history)?|career(?: history)?|work history|berufserfahrung(?:en)?|(?:beruflicher )?werdegang|berufspraxis|berufliche stationen"#),
    (.other, #"education(?: and training)?|(?:schul- und )?(?:berufs)?ausbildung|bildungsweg|bildung|studium|schulbildung"#),
    (.other, #"(?:own |personal |eigene |private )?(?:projects|projekte?)"#),
    (.skills, #"(?:technical |key |core |it |professional )?skills|(?:it-|edv-|fach)?kenntnisse|f[äa]higkeiten|kompetenzen|technologies|kenntnisse und f[äa]higkeiten"#),
    (.other, #"languages?|sprach(?:en|kenntnisse)"#),
    (.other, #"(?:hobbies|interests)(?: (?:and|&) (?:hobbies|interests))?|hobbys?|interessen|hobbys und interessen"#),
    (.other, #"summary|(?:about me|profile|profil)|(?:ü|u)ber mich|kurzprofil|personal statement"#),
    (.other, #"contact(?: details)?|kontakt(?:daten)?|pers(?:ö|o)nliche daten|personal details"#),
    (.other, #"certifi(?:cates|cations)|courses|zertifikate|weiterbildung(?:en)?"#),
]
private let headings: [(Kind, Pattern)] = headingPatterns.map { kind, names in (kind, Pattern(#"\A(?:"# + names + #")\z"#)) }

private let month = #"(?:\d{1,2}[./]|(?:jan|feb|m[aä]r|apr|ma[iy]|jun|jul|aug|sep|o[ck]t|nov|de[cz])[a-zä]*\.?\s+)"#
private let day = #"(?:\d{1,2}\.)?"# + month + #"?(?:19|20)\d\d"#
private let now = "today|present|now|current|heute|jetzt|aktuell|laufend"
private let period = Pattern(#"(?i)(?<![\w.])(?:(?:since|seit|ab)\s+"# + day + "|" + day + #"\s*(?:[-–—]|to|bis|until)\s*(?:"# + day + "|" + now
    + #")|(?<!\d\.)"# + month + #"?(?:19|20)\d\d)(?!\w)"#)
private let ongoing = Pattern(#"(?i)\b(?:since|seit|"# + now + #")\b"#)
private let bullet = Pattern(#"^\s*[-•*▪●‣–·›»]\s+"#)
private let noJob = Pattern(#"(?i)\b(?:projekte?|projects?|elternzeit|parental leave|arbeitssuchend|job search|sabbatical|auszeit)\b"#)
private let gender = Pattern(#"(?i)\s*[(\[](?:[a-z*]{1,3}\s*[/|]\s*){1,3}[a-z*]{1,3}[)\]]"#)
private let personName = Pattern(#"\A(?:[^\W\d_][\w.'’-]*\s+){1,3}[^\W\d_][\w'’-]+\z"#)
private let cvWord = Pattern("(?i)lebenslauf|curriculum|vitae|resume")
private let threeDigits = Pattern(#"\d{3}"#)
private let emptyBrackets = Pattern(#"\(\s*\)"#)
private let listName = Pattern(#"^[^,:(]{2,40}:\s+"#)
private let listSeparator = Pattern(#"[,;•|·●▪](?![^(]*\))"#)
private let lastBrackets = Pattern(#"\s*\([^()]*\)\s*$"#)
private let afterTitle = Pattern(#"\s+(?:at|bei|@)\s+|\s*[|,]\s*|\s+[–—-]\s+"#)
private let femaleEnding = Pattern(#"/(?:-?in|frau|r)\b"#)

private func isShort(_ line: String) -> Bool { !line.isEmpty && line.count <= 90 && !bullet.found(in: line) }

/// Returns a draft that the user checks.
func readCv(_ text: String) -> Wishes {
    let sections = splitSections(text)
    let top = sections.filter { $0.kind == .top }.flatMap(\.lines).flatMap { $0.components(separatedBy: " | ") }.filter { !$0.isEmpty }
    let name = top.prefix(12).firstIndex { personName.matchesAll(of: $0) && !cvWord.found(in: $0) }
    let after = name.map { top[($0 + 1)...] } ?? top[...]
    let headline = after.prefix(2).first { isShort($0) && !$0.contains("@") && !threeDigits.found(in: $0) } ?? ""

    let jobs = sections.filter { $0.kind == .experience }.flatMap { entries($0.lines).prefix(60) }
    let titles = jobs.map { cleanTitle($0.title) }.filter { !$0.isEmpty }.unique.filter { !noJob.found(in: $0) }
    let current = jobs.first { ongoing.found(in: $0.period) && !noJob.found(in: $0.title) }.map { cleanTitle($0.title) } ?? ""
    return Wishes(title: current.isEmpty ? titles.first ?? cleanTitle(headline) : current, titles: Array(titles.prefix(20)),
                  skills: sections.filter { $0.kind == .skills }.flatMap { items($0.lines) })
}

private func splitSections(_ text: String) -> [(kind: Kind, lines: [String])] {
    var parts: [(kind: Kind, lines: [String])] = [(.top, [])]
    let marked = text.replacingOccurrences(of: "\n\u{0C}\n", with: "\n\0\n")
    for raw in marked.split(omittingEmptySubsequences: false, whereSeparator: \.isNewline) {
        if raw == "\0" { // Another column
            parts.append((.top, []))
            continue
        }
        let line = raw.split(whereSeparator: \.isWhitespace).joined(separator: " ")
        let bare = line.strip(" :•|").lowercased()
        if let kind = headings.first(where: { $0.1.found(in: bare) })?.0 {
            parts.append((kind, []))
        } else {
            parts[parts.count - 1].lines.append(line)
        }
    }
    return parts
}

/// Splits a section into entries. Each one is recognised by its period, such as "2019 - 2021".
private func entries(_ lines: [String]) -> [(title: String, period: String)] {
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
        let body = [entry.rest] + lines[entry.head..<entry.at] + below
        return (String((body.first { !$0.isEmpty } ?? "").prefix(300)), entry.period)
    }
}

/// Splits lists such as "Systems: Linux (Debian, Ubuntu), Windows" into their items.
private func items(_ lines: [String]) -> [String] {
    var found: [String] = [], known = Set<String>()
    for line in lines {
        for part in listSeparator.split(listName.replace(in: bullet.replace(in: line, with: ""), with: "")).map({ $0.strip(" .-–") })
        where (2...60).contains(part.count) && part.words.count <= 7 && known.insert(part.lowercased()).inserted {
            found.append(part)
        }
    }
    return Array(found.prefix(80))
}

private func cleanTitle(_ title: String) -> String {
    let short = afterTitle.split(lastBrackets.replace(in: gender.replace(in: title, with: ""), with: ""))[0]
    return String(femaleEnding.replace(in: short, with: "").stripped.prefix(100))
}
