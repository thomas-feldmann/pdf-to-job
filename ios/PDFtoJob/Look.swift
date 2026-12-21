import SwiftUI

// White paper, black ink and one text marker, like the web page. Yellow always means: this fits your CV, or look here.

extension UIColor {
    convenience init(rgb: Int) {
        self.init(red: CGFloat(rgb >> 16 & 255) / 255, green: CGFloat(rgb >> 8 & 255) / 255, blue: CGFloat(rgb & 255) / 255, alpha: 1)
    }

    static func pair(_ light: Int, _ dark: Int) -> UIColor {
        UIColor { UIColor(rgb: $0.userInterfaceStyle == .dark ? dark : light) }
    }

    static let ink = pair(0x141414, 0xF1F1F1)
    static let paper = pair(0xFFFFFF, 0x1F1F1F)
}

extension Color {
    static let ink = Color(UIColor.ink)
    static let paper = Color(UIColor.paper)
    static let desk = Color(UIColor.pair(0xECECEC, 0x121212))
    static let faded = Color(UIColor.pair(0x595959, 0xB0B0B0))
    static let faint = Color(UIColor.pair(0xC2C2C2, 0x5C5C5C))
    static let hairline = Color(UIColor.pair(0xD4D4D4, 0x3B3B3B))
    static let marker = Color(UIColor.pair(0xFFE53B, 0xF0D629))
    static let warning = Color(UIColor.pair(0xA32A00, 0xFFAB8A))
    static let webLink = Color(UIColor.pair(0x1A3FC4, 0xA5B8FF))
    static let onMarker = Color(UIColor(rgb: 0x141414))
}

extension Font {
    static func grotesk(_ size: CGFloat, _ style: TextStyle = .body) -> Font { .custom("SchibstedGrotesk-Regular", size: size, relativeTo: style) }
    static func groteskBold(_ size: CGFloat, _ style: TextStyle = .body) -> Font { .custom("SchibstedGrotesk-SemiBold", size: size, relativeTo: style) }
    static func groteskHeavy(_ size: CGFloat, _ style: TextStyle = .title) -> Font { .custom("SchibstedGrotesk-ExtraBold", size: size, relativeTo: style) }
}

/// The bars at the top belong to UIKit.
@MainActor
func setUpBars() {
    func font(_ name: String, _ size: CGFloat) -> UIFont { UIFont(name: "SchibstedGrotesk-" + name, size: size) ?? .systemFont(ofSize: size) }
    let bar = UINavigationBarAppearance()
    bar.configureWithOpaqueBackground()
    bar.backgroundColor = .paper
    bar.shadowColor = .ink
    bar.titleTextAttributes = [.font: font("ExtraBold", 18), .foregroundColor: UIColor.ink]
    for buttons in [bar.buttonAppearance, bar.backButtonAppearance] { buttons.normal.titleTextAttributes = [.font: font("SemiBold", 17)] }
    bar.doneButtonAppearance.normal.titleTextAttributes = [.font: font("SemiBold", 17)]
    let proxy = UINavigationBar.appearance()
    proxy.tintColor = .ink
    proxy.standardAppearance = bar
    proxy.scrollEdgeAppearance = bar
    proxy.compactAppearance = bar
}

/// The most important button of a screen.
struct InkButton: ButtonStyle {
    @Environment(\.isEnabled) private var enabled
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(.groteskBold(17)).foregroundStyle(Color.paper).padding(.horizontal, 20).padding(.vertical, 13)
            .background(Color.ink, in: .rect(cornerRadius: 3)).opacity(!enabled ? 0.4 : configuration.isPressed ? 0.7 : 1)
    }
}

/// Also the frame of menus.
struct Edge: ViewModifier {
    func body(content: Content) -> some View {
        content.font(.groteskBold(17)).foregroundStyle(Color.ink).padding(.horizontal, 15).padding(.vertical, 12)
            .background(Color.paper, in: .rect(cornerRadius: 3)).overlay(RoundedRectangle(cornerRadius: 3).strokeBorder(Color.ink))
            .contentShape(.rect)
    }
}

struct EdgeButton: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.modifier(Edge()).opacity(configuration.isPressed ? 0.6 : 1)
    }
}

/// A menu that shows what is chosen.
struct Choice<Value: Hashable>: View {
    let label: String
    @Binding var value: Value
    let options: [(Value, String)]

    var body: some View {
        Menu {
            Picker(label, selection: $value) {
                ForEach(options, id: \.0) { Text($0.1).tag($0.0) }
            }
        } label: {
            HStack(spacing: 8) {
                Text(label)
                Image(systemName: "chevron.down").imageScale(.small).accessibilityHidden(true)
            }
            .modifier(Edge())
        }
    }
}

struct Stars: View {
    let count: Int

    var body: some View {
        (Text(String(repeating: "★", count: count)).foregroundColor(.ink) + Text(String(repeating: "★", count: 5 - count)).foregroundColor(.faint))
            .tracking(1).lineLimit(1).fixedSize().accessibilityLabel("\(count) of 5 stars")
    }
}

/// The text with the marker over these words.
func marked(_ text: String, _ words: [String], marker: Color = .marker) -> AttributedString {
    var result = AttributedString(), start = text.startIndex
    for range in marks(in: text, words: words) {
        result += AttributedString(text[start..<range.lowerBound])
        var word = AttributedString(text[range])
        word.backgroundColor = marker
        word.foregroundColor = .onMarker
        result += word
        start = range.upperBound
    }
    return result + AttributedString(text[start...])
}

struct InkLine: View {
    var body: some View { Rectangle().fill(Color.ink).frame(height: 1).accessibilityHidden(true) }
}

/// The small sheet of paper next to the name of the app.
struct Brand: View {
    var body: some View {
        HStack(spacing: 8) {
            Image("Sheet").resizable().scaledToFit().frame(height: 25).accessibilityHidden(true)
            Text("PDF-to-Job").font(.groteskHeavy(19)).foregroundStyle(Color.ink)
        }
        .fixedSize()
    }
}

extension View {
    /// Settings look like strips of paper on a desk.
    func desk() -> some View {
        listStyle(.grouped).scrollContentBackground(.hidden).readable().background(Color.desk).textCase(nil)
            .font(.grotesk(17)).foregroundStyle(Color.ink).tint(.ink)
    }

    /// Lines stay readable on an iPad or a phone held sideways: at most 720 points wide, in the middle.
    func readable() -> some View { frame(maxWidth: 720).frame(maxWidth: .infinity) }

    func small() -> some View { font(.grotesk(15, .subheadline)).foregroundStyle(Color.faded) }
}
