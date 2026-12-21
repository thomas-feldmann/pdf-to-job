import SwiftUI

/// The companies whose job boards this phone reads itself.
struct CompaniesView: View {
    @State private var companies: [Company] = []
    @State private var address = ""
    @State private var message = ""
    @State private var busy = false

    var body: some View {
        List {
            Section {
                TextField("Address of the careers page", text: $address)
                    .keyboardType(.URL).textInputAutocapitalization(.never).autocorrectionDisabled()
                    .submitLabel(.done).onSubmit(add).accessibilityIdentifier("company")
                Button(busy ? "Please wait…" : "Add company", action: add).buttonStyle(InkButton()).disabled(busy || address.stripped.isEmpty)
                if !message.isEmpty { Text(message) }
            } footer: {
                Text("For example jobs.lever.co/company, or the page of the company that shows its jobs.").small()
            }
            if !companies.isEmpty {
                Section("Your companies") {
                    ForEach(companies, id: \.self) { company in
                        HStack {
                            Text(company.name)
                            Spacer()
                            Button("Remove", role: .destructive) { remove(company) }
                                .buttonStyle(.borderless).accessibilityLabel("Remove \(company.name)")
                        }
                    }
                }
                Section { Button("Find jobs", action: find).buttonStyle(InkButton()) }
            }
            Section {} footer: {
                Text("You see the ads that fit your job titles. It works with the job boards of Greenhouse, Lever, Ashby, SmartRecruiters, Personio, Recruitee, Workable and Workday. The phone asks them directly. Only Workday gets your job title, to search for it.").small()
            }
        }
        .disabled(busy)
        .desk().navigationTitle("Companies").navigationBarTitleDisplayMode(.inline)
        .task { companies = await Phone.jobs.companies }
    }

    private func add() {
        guard !address.stripped.isEmpty else { return }
        run {
            let (company, ads, fitting) = try await Phone.jobs.addCompany(address)
            address = ""
            return added(company.name, ads, fitting)
        }
    }

    private func remove(_ company: Company) {
        run {
            try await Phone.jobs.removeCompany(company)
            return "\(company.name) was removed. Ads that you saved, rated or gave a note stay."
        }
    }

    private func find() {
        run {
            _ = try await Phone.jobs.startFetch()
            Navigation.shared.startAgain()
            return ""
        }
    }

    /// "Acme was added. 12 ads, 3 of them fit your job title." and a hint if none fits.
    private func added(_ name: String, _ ads: Int, _ fitting: Int?) -> String {
        var text = "\(name) was added."
        if let fitting {
            text += " " + (ads == 1 ? "1 ad, \(fitting) of them fit your job title." : "\(ads) ads, \(fitting) of them fit your job title.")
            if fitting == 0, ads > 0 {
                text += " Ads in another language need your job title in that language, too, for example as an earlier job title."
            }
        } else {
            text += " " + (ads == 1 ? "1 ad" : "\(ads) ads") + "."
        }
        return text
    }

    private func run(_ action: @escaping () async throws -> String) {
        guard !busy else { return }
        busy = true
        message = ""
        Task {
            do { message = try await action() } catch { message = error.localizedDescription }
            companies = await Phone.jobs.companies
            busy = false
        }
    }
}
