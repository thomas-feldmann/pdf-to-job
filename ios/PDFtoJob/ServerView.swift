import SwiftUI

/// Connects to a server. Later these are the settings.
struct ServerView: View {
    var isSettings = false
    @Environment(\.dismiss) private var dismiss
    @AppStorage("server") private var server = ""
    @AppStorage("phone") private var phone = false
    @State private var input = ""
    @State private var message = ""
    @State private var busy = false
    @FocusState private var typing: Bool

    var body: some View {
        List {
            Section {
                Text("The app can show the ads from your own PDF-to-Job server. Start it on your computer or home server so that your home network can reach it:")
                Text("python3 -m pdftojob serve --host 0.0.0.0").font(.callout.monospaced()).textSelection(.enabled)
            }
            Section("Address of the server") {
                TextField("192.168.1.5:8080", text: $input)
                    .keyboardType(.URL).textInputAutocapitalization(.never).autocorrectionDisabled()
                    .submitLabel(.go).focused($typing).onSubmit(connect)
                    .accessibilityIdentifier("address")
                Button("Connect", action: connect).buttonStyle(InkButton()).disabled(busy || input.isEmpty)
                if !message.isEmpty { Text(message) }
            }
            if isSettings {
                NotificationSection(explanation: "The app asks your server for new ads every few hours, as long as it can reach it. iOS decides the exact time and may wait much longer if you rarely open the app. The server itself must read the job boards regularly.")
                Section { NavigationLink("Use your CV without a server") { WishesView() } }
                Section { PrivacyLink() }
            }
            Section {
                Text("PDF-to-Job has no login. Use it only in a network you trust.").foregroundStyle(Color.faded)
            }
        }
        .desk().navigationTitle(isSettings ? "Settings" : "Your own server").navigationBarTitleDisplayMode(.inline)
        .toolbar {
            if isSettings { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
        }
        .onAppear { if input.isEmpty { input = server } }
    }

    private func connect() {
        guard !busy else { return }
        typing = false
        guard let address = cleanAddress(input) else {
            message = "This is not a valid address."
            return
        }
        busy = true
        message = "Connecting…"
        Task {
            do {
                _ = try await Api(server: address).fetchState()
                let changed = phone || address != server
                message = "Connected."
                server = address
                phone = false
                if changed { try await Notifier.serverChanged() }
                Navigation.shared.startAgain()
            } catch {
                message = error.localizedDescription
            }
            busy = false
        }
    }
}

/// Choose from how many stars on a new ad causes a notification.
struct NotificationSection: View {
    let explanation: String
    @AppStorage("stars") private var stars = 0
    @State private var message = ""
    @State private var checking = false

    var body: some View {
        Section {
            Picker("New ads", selection: Binding(get: { stars }, set: choose)) {
                Text("Off").tag(0)
                Text("3 stars and up").tag(3)
                Text("4 stars and up").tag(4)
                Text("5 stars").tag(5)
            }
            if stars > 0 { Button("Check now", action: check).disabled(checking) }
            Button("Send a test notification", action: test)
            if !message.isEmpty { Text(message) }
        } header: {
            Text("Notifications")
        } footer: {
            Text(explanation).small()
        }
    }

    private func choose(_ value: Int) {
        Task {
            if value > 0, !(await Notifier.askPermission()) {
                message = "iOS does not allow notifications for this app. You can change this in the iOS settings."
                return
            }
            do {
                try await Notifier.choose(value)
                message = value == 0 ? "Notifications are off." : "Saved. New ads are reported from now on."
            } catch {
                message = "Not saved. \(error.localizedDescription)"
            }
        }
    }

    private func check() {
        checking = true
        message = "Looking for new ads…"
        Task {
            defer { checking = false }
            do {
                let count = try await Notifier.check()
                if !(await Notifier.allowed()) {
                    message = "iOS does not allow notifications for this app."
                } else {
                    message = count == 0 ? "No new ads." : "Reported: \(count)"
                }
            } catch {
                message = error.localizedDescription
            }
        }
    }

    /// Shows how a message looks, so that the user can check the settings of iOS.
    private func test() {
        Task {
            guard await Notifier.askPermission() else {
                message = "iOS does not allow notifications for this app. You can change this in the iOS settings."
                return
            }
            do {
                try await Notifier.sendTest()
                message = "Sent. It should appear in a moment."
            } catch {
                message = error.localizedDescription
            }
        }
    }
}
