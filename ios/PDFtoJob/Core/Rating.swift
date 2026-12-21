// Rates an ad from 0 to 5 stars and says why. Same rules as pdftojob/rating.py and rules() in pdftojob/cvimport.py.
import Foundation

struct Rating: Sendable {
    private struct Rule: Sendable {
        let words: [Word]
        let points: Double
    }

    /// Finds a word that stands on its own.
    private struct Word: Sendable {
        let text: String
        let pattern: Pattern
        init(_ text: String) {
            self.text = text
            pattern = Pattern(#"(?i)(?<!\w)"# + NSRegularExpression.escapedPattern(for: text) + #"(?!\w)"#)
        }
    }

    private let title, text: [Rule]
    private let near: [Word]

    init(_ wishes: Wishes) {
        let (exact, loose) = Self.spellings(wishes.title)
        var title = [Rule(words: exact.map(Word.init), points: 3)]
        if let loose { title.append(Rule(words: [Word(loose)], points: 2)) }
        let others = wishes.titles.filter { !$0.isEmpty && $0 != wishes.title }
        if !others.isEmpty { title.append(Rule(words: others.map(Word.init), points: 1)) }
        self.title = title

        var order: [String] = [], skills: [String: [String]] = [:]
        for skill in wishes.skills { // "Linux (Debian, Ubuntu)" counts once, for any of its names.
            let names = Pattern("[(),;/]").split(skill).map(\.stripped).filter { $0.count > 1 }
            guard let first = names.first?.lowercased() else { continue }
            if skills.updateValue(names, forKey: first) == nil { order.append(first) }
        }
        text = order.map { Rule(words: skills[$0]!.map(Word.init), points: 0.25) }
        near = wishes.near.map(Word.init)
    }

    /// Spellings of the whole title, and its last words as a weaker sign.
    private static func spellings(_ title: String) -> ([String], String?) {
        let english = englishTitle(title)
        let exact = ([title, title.replacingOccurrences(of: "-", with: " "), Pattern(#"(?i)\bIT (?=\w)"#).replace(in: title, with: "IT-")]
            + (english.isEmpty ? [] : [english])).unique
        let parts = Pattern(#"[\s-]+"#).split(title)
        let loose = parts.count > 1 && parts[parts.count - 1].count >= 12 ? parts[parts.count - 1]
            : parts.count > 2 ? parts.suffix(2).joined(separator: " ") : ""
        return (exact, loose.isEmpty || exact.contains(loose) ? nil : loose)
    }

    private static func find(_ words: [Word], _ text: String) -> String? { words.first { $0.pattern.found(in: text) }?.text }

    /// Could an ad with this title fit? Only then its full text is read.
    func wants(_ title: String) -> Bool { self.title.contains { Self.find($0.words, title) != nil } }

    func rate(title: String, text: String, location: String, remote: Bool) -> (stars: Int, reasons: [String]) {
        var points = 0.0, reasons: [String] = []
        for (place, rules, value) in [("title", self.title, title), ("text", self.text, title + " " + text)] {
            for rule in rules {
                guard let word = Self.find(rule.words, value) else { continue }
                points += rule.points
                reasons.append("+\(short(rule.points)) \(place): \(word)")
            }
        }
        guard wants(title) else { return (0, ["no wanted word in the title"]) }

        var limit = 5
        if let place = Self.find(near, location) {
            points += 0.5
            reasons.append("+0.5 close by: \(place)")
        } else if remote {
            points += 0.5
            reasons.append("+0.5 remote")
        } else if !near.isEmpty {
            limit = 3
            reasons.append("too far away: at most 3 stars")
        }
        return (min(limit, Int(points + 0.5)), reasons)
    }
}

private func short(_ number: Double) -> String { number == number.rounded() ? String(Int(number)) : String(number) }
