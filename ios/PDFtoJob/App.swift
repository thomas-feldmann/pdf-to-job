import SwiftUI

@main
struct PDFtoJobApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @Environment(\.scenePhase) private var phase

    init() { setUpBars() }

    var body: some Scene {
        WindowGroup {
            RootView()
        }
        .onChange(of: phase) { _, new in
            if new == .background { Notifier.planNextCheck() }
        }
        .backgroundTask(.appRefresh(Notifier.task)) {
            Notifier.planNextCheck() // iOS runs a task only once, so order the next one first.
            _ = try? await Notifier.check()
        }
    }
}

/// Which screen is open. Shared, because a tapped notification opens an ad, too.
@MainActor
final class Navigation: ObservableObject {
    static let shared = Navigation()
    @Published var path: [Int] = []
    @Published var showSettings = false
    @Published private(set) var round = 0

    /// Shows a fresh list, for example after a change of the server or the CV.
    func startAgain() {
        showSettings = false
        path = []
        round += 1
    }
}

/// Where the ads come from at the moment, or nil on the first start.
func currentSource() -> (any JobSource)? {
    let store = UserDefaults.standard
    if store.bool(forKey: "phone") { return Phone.jobs }
    return store.string(forKey: "server").flatMap { $0.isEmpty ? nil : Api(server: $0) }
}

struct RootView: View {
    @AppStorage("server") private var server = ""
    @AppStorage("phone") private var phone = false
    @ObservedObject private var navigation = Navigation.shared
    @State private var changes = 0

    var body: some View {
        Group {
            if let source = phone ? Phone.jobs : server.isEmpty ? nil : Api(server: server) as any JobSource {
                NavigationStack(path: $navigation.path) {
                    ListView(api: source, changes: changes)
                        .navigationDestination(for: Int.self) { id in
                            DetailView(api: source, id: id) { changes += 1 }
                        }
                }
                .id(navigation.round)
                .sheet(isPresented: $navigation.showSettings) {
                    NavigationStack {
                        if phone { PhoneSettings() } else { ServerView(isSettings: true) }
                    }
                }
            } else {
                NavigationStack { StartView() }
            }
        }
        .tint(.ink).font(.grotesk(17)).foregroundStyle(Color.ink)
    }
}
