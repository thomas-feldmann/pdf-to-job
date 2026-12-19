import SwiftUI

@main
struct PDFtoJobApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @Environment(\.scenePhase) private var phase

    var body: some Scene {
        WindowGroup {
            RootView()
                .task { // Version 1.1 searched by itself. Remove the job wishes and ads it stored.
                    try? FileManager.default.removeItem(at: URL.applicationSupportDirectory.appending(path: "jobs.json"))
                    UserDefaults.standard.removeObject(forKey: "phone")
                }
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
}

struct RootView: View {
    @AppStorage("server") private var server = ""
    @ObservedObject private var navigation = Navigation.shared
    @State private var changes = 0

    var body: some View {
        Group {
            if server.isEmpty {
                NavigationStack { ServerView() }
            } else {
                NavigationStack(path: $navigation.path) {
                    ListView(api: Api(server: server), changes: changes)
                        .navigationDestination(for: Int.self) { id in
                            DetailView(api: Api(server: server), id: id) { changes += 1 }
                        }
                }
                .id(server) // Another server: start with a fresh list.
                .sheet(isPresented: $navigation.showSettings) {
                    NavigationStack { ServerView() }
                }
            }
        }
        .tint(.accentColor)
    }
}
