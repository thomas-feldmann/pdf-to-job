import PDFKit

/// Reads the text of a PDF in the memory of the phone. Nothing is stored.
enum PdfReader {
    private static let maxBytes = 20_000_000, maxPages = 12

    static func read(_ url: URL) async throws -> String {
        try await Task.detached(priority: .userInitiated) {
            let open = url.startAccessingSecurityScopedResource() // The file may belong to another app.
            defer { if open { url.stopAccessingSecurityScopedResource() } }
            if let size = try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize, size > maxBytes { throw ApiError(message: "This file is larger than 20 MB.") }
            guard let data = try? Data(contentsOf: url), let document = PDFDocument(data: data) else {
                throw ApiError(message: "This PDF cannot be read. Is it damaged?")
            }
            if document.isLocked { throw ApiError(message: "This PDF is protected with a password.") }
            let pages = (0..<min(document.pageCount, maxPages)).compactMap(document.page).map(layout)
            let text = readColumns(pages)
            if text.filter({ $0.isLetter || $0.isNumber }).count < 40 {
                throw ApiError(message: "This PDF contains no text. It is probably a scan. You can fill in the fields yourself.")
            }
            return text
        }.value
    }

    /// The lines of a page with their places, measured from the top left corner.
    private static func layout(_ page: PDFPage) -> TextPage {
        let box = page.bounds(for: .cropBox), text = (page.string ?? "") as NSString
        var words: [TextLine] = []
        let word = try! NSRegularExpression(pattern: #"\S+"#)
        for match in word.matches(in: text as String, range: NSRange(location: 0, length: text.length)) {
            guard let place = page.selection(for: match.range)?.bounds(for: page), !place.isEmpty else { continue }
            words.append(TextLine(left: place.minX - box.minX, top: box.maxY - place.maxY, right: place.maxX - box.minX, bottom: box.maxY - place.minY,
                                  text: text.substring(with: match.range)))
        }
        return TextPage(width: box.width, height: box.height, lines: joinWords(words))
    }
}
