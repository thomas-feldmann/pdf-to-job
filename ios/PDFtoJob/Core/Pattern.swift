import Foundation

/// A small wrapper, so that the rules look like the ones in the Python program.
struct Pattern: @unchecked Sendable { // NSRegularExpression never changes after it was made.
    private let expression: NSRegularExpression

    init(_ pattern: String) { expression = try! NSRegularExpression(pattern: pattern) }

    func first(in text: String) -> Range<String.Index>? {
        expression.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)).flatMap { Range($0.range, in: text) }
    }

    func all(in text: String) -> [Range<String.Index>] {
        expression.matches(in: text, range: NSRange(text.startIndex..., in: text)).compactMap { Range($0.range, in: text) }
    }

    /// The groups of the first match; a group that took no part is empty.
    func groups(in text: String) -> [String]? {
        guard let match = expression.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) else { return nil }
        return (0..<match.numberOfRanges).map { Range(match.range(at: $0), in: text).map { String(text[$0]) } ?? "" }
    }

    func found(in text: String) -> Bool { first(in: text) != nil }

    func matchesAll(of text: String) -> Bool { first(in: text) == text.startIndex..<text.endIndex }

    func replace(in text: String, with new: String) -> String {
        expression.stringByReplacingMatches(in: text, range: NSRange(text.startIndex..., in: text), withTemplate: new)
    }

    func split(_ text: String) -> [String] {
        var parts: [String] = [], start = text.startIndex
        for match in expression.matches(in: text, range: NSRange(text.startIndex..., in: text)) {
            guard let range = Range(match.range, in: text) else { continue }
            parts.append(String(text[start..<range.lowerBound]))
            start = range.upperBound
        }
        return parts + [String(text[start...])]
    }
}

extension String {
    func strip(_ characters: String) -> String { trimmingCharacters(in: CharacterSet(charactersIn: characters)) }
    var stripped: String { trimmingCharacters(in: .whitespacesAndNewlines) }
    var words: [String] { split(whereSeparator: \.isWhitespace).map(String.init) }
}

extension Array where Element: Hashable {
    /// Without repetitions, in the same order.
    var unique: [Element] {
        var seen = Set<Element>()
        return filter { seen.insert($0).inserted }
    }
}
