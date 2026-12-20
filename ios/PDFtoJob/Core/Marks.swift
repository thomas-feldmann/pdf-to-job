// Which words of an ad fit the CV. The same rules as in pdftojob/static/app.js and base.js.
import Foundation

/// One line of "Why this rating?": the points, the word that brought them and the text behind it.
struct Reason: Equatable, Sendable {
    var points = "", word = "", rest = ""

    private static let places = ["title: ": "in the title", "text: ": "in the ad", "close by: ": "is close by"]

    init(points: String = "", word: String = "", rest: String = "") {
        self.points = points
        self.word = word
        self.rest = rest
    }

    init(line: String) {
        rest = line
        guard let range = Pattern("^[+-][0-9.]+ ").first(in: line) else { return }
        points = String(line[range]).stripped
        rest = String(line[range.upperBound...])
        for (start, place) in Self.places where rest.hasPrefix(start) {
            word = String(rest.dropFirst(start.count))
            rest = place
            return
        }
    }

    /// Only words that brought points are marked.
    var good: Bool { !word.isEmpty && !points.hasPrefix("-") }
    var isPlace: Bool { rest == Self.places["close by: "] }
}

/// The words that brought points in the title or the text.
func hits(_ reasons: [String]) -> [String] {
    reasons.map(Reason.init(line:)).filter { $0.good && !$0.isPlace }.map(\.word).unique
}

/// Some job sites put a lost space at the start of a line.
func tidy(_ text: String) -> String { Pattern("(?m)^[ \\u00A0](?=\\S)").replace(in: text, with: "") }

/// The places of these words in a text, only as whole words.
func marks(in text: String, words: [String]) -> [Range<String.Index>] {
    if words.isEmpty { return [] }
    let any = words.sorted { $0.count > $1.count }.map(NSRegularExpression.escapedPattern(for:)).joined(separator: "|")
    return Pattern(#"(?i)(?<!\w)(?:"# + any + #")(?!\w)"#).all(in: text)
}
