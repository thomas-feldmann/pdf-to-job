import XCTest
@testable import Core

final class MarksTests: XCTestCase {
    let reasons = ["+2.5 title: Linux", "+0.5 text: C++", "+0.5 close by: Sampleton", "+0.5 remote", "-2 title: senior", "too far away: at most 3 stars"]

    func testReasons() {
        XCTAssertEqual(reasons.map(Reason.init(line:)), [
            Reason(points: "+2.5", word: "Linux", rest: "in the title"), Reason(points: "+0.5", word: "C++", rest: "in the ad"),
            Reason(points: "+0.5", word: "Sampleton", rest: "is close by"), Reason(points: "+0.5", rest: "remote"),
            Reason(points: "-2", word: "senior", rest: "in the title"), Reason(rest: "too far away: at most 3 stars"),
        ])
        XCTAssertEqual(hits(reasons), ["Linux", "C++"])
    }

    func testLostSpaces() { XCTAssertEqual(tidy(" One\n\u{A0}Two\n  three"), "One\nTwo\n  three") }

    func testMarks() {
        let text = "LINUX, Linuxer and C++. Arch Linux"
        XCTAssertEqual(marks(in: text, words: ["Linux", "C++", "Arch Linux"]).map { String(text[$0]) }, ["LINUX", "C++", "Arch Linux"])
        XCTAssertTrue(marks(in: text, words: []).isEmpty)
    }
}
