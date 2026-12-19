import BackgroundTasks
import SwiftUI
import UserNotifications

/// Asks the server for new ads from time to time. There is no push service and no other company involved.
enum Notifier {
    static let task = "io.github.thomas-feldmann.pdftojob.newads"
    private static var store: UserDefaults { .standard }

    static var stars: Int { store.integer(forKey: "stars") }

    static func allowed() async -> Bool {
        let status = await UNUserNotificationCenter.current().notificationSettings().authorizationStatus
        return status == .authorized || status == .provisional
    }

    /// Asks the user the first time. Later iOS answers on its own.
    static func askPermission() async -> Bool {
        (try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound])) ?? false
    }

    /// stars 0 turns the messages off. Ads that are already there cause no message.
    static func choose(_ stars: Int) async throws {
        if stars > 0 { store.set(try await newest(stars), forKey: "newest") }
        store.set(stars, forKey: "stars")
        planNextCheck()
    }

    /// Another server counts its ads differently, so start again from what is there.
    static func serverChanged() async throws { try await choose(stars) }

    private static func newest(_ stars: Int) async throws -> Int {
        guard let server = store.string(forKey: "server") else { return 0 }
        return try await Api(server: server).jobs(stars: stars).map(\.id).max() ?? 0
    }

    /// iOS decides when the check really happens. Three hours is the earliest time.
    static func planNextCheck() {
        BGTaskScheduler.shared.cancel(taskRequestWithIdentifier: task)
        guard stars > 0 else { return }
        let request = BGAppRefreshTaskRequest(identifier: task)
        request.earliestBeginDate = Date(timeIntervalSinceNow: 3 * 3600)
        try? BGTaskScheduler.shared.submit(request)
    }

    /// Reports new ads and returns their number.
    static func check() async throws -> Int {
        guard stars > 0, let server = store.string(forKey: "server") else { return 0 }
        let found = adsToReport(try await Api(server: server).jobs(stars: stars), newest: store.integer(forKey: "newest"))
        guard let first = found.first, await allowed() else { return 0 }
        let content = UNMutableNotificationContent()
        content.sound = .default
        if found.count == 1 {
            content.title = first.title
            content.body = [String(repeating: "★", count: first.stars), [first.company, first.location].filter { !$0.isEmpty }.joined(separator: ", ")].joined(separator: " ")
            content.userInfo = ["job": first.id]
        } else {
            content.title = "\(found.count) new ads"
            content.body = found.prefix(6).map { "\(String(repeating: "★", count: $0.stars)) \($0.title), \($0.company)" }.joined(separator: "\n")
        }
        try await UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: "ads-\(first.id)", content: content, trigger: nil))
        store.set(found.map(\.id).max() ?? 0, forKey: "newest")
        return found.count
    }
}

final class AppDelegate: NSObject, UIApplicationDelegate, UNUserNotificationCenterDelegate {
    func application(_ application: UIApplication, didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]? = nil) -> Bool {
        UNUserNotificationCenter.current().delegate = self
        return true
    }

    /// Show the message even while the app is open, for example after "Check now".
    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification) async -> UNNotificationPresentationOptions {
        [.banner, .list, .sound]
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse) async {
        let job = response.notification.request.content.userInfo["job"] as? Int
        await MainActor.run {
            Navigation.shared.showSettings = false
            Navigation.shared.path = job.map { [$0] } ?? []
        }
    }
}
