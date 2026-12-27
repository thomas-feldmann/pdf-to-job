# Changelog

## 1.7 (2026-12-27)

- The Android app now adds the broad search of the public server to its own on-device search, so a CV outside of remote tech finds many German, non-remote jobs (through Adzuna). The Adzuna key stays on the server and never reaches the phone. The app sends the server only the job title and the country, not the skills, places or earlier titles of the CV, and its privacy text says so. Ads from Adzuna are marked with their source.

## 1.6 (2026-12-23)

- New: a broad job search on **Adzuna** (all industries, Germany and many other countries, by title and country). A CV outside of tech, such as a doctor's or a teacher's, now finds many jobs instead of only remote tech roles. The public test page and the self-hosted tool need ADZUNA_APP_ID and ADZUNA_APP_KEY in their environment.
- New company career feeds, all without a login or a key: **BambooHR** (`<board>.bamboohr.com`), **softgarden** (`<board>.career.softgarden.de`) and **Teamtailor** (`<board>.teamtailor.com`).

- Fill in application forms: the CV page has a bookmark "Fill in with PDF-to-Job". On the application page of a company it fills in name, e-mail, phone, address, profile links and the current job and employer from your CV, marks the fields in green and never sends the form. Tested with forms of Greenhouse, Lever and with German forms without labels. The page after "Apply" points to it.
- Public test page: prepared uploads can no longer keep it busy. Slow uploads do not block other visitors, every CV is read in a process of its own with limits for time and memory, and bodies with millions of parts and searches with thousands of words are cut short.
- Fixed: a text with extremely long words, or a PDF page of an absurd width, could keep the import busy for minutes.

## 1.5 (2026-12-21)

- Skills keep their groups. A CV that lists them as "Storage" with "RAID | LVM" below it, as "Storage: RAID, LVM", in a table or in rows, no longer turns the group names into skills. The check after the upload shows one line per group, the editor shows each group with its items, and the designs show the group names above the items. Same in both phone apps, which only use the skills themselves.
- Languages keep their level, such as "German (native speaker)". "Attachments" and letter-spaced headings such as "C o n t a c t" are recognised, a quote from a reference letter no longer ends up among the interests, and words split at the end of a line are joined again.
- Fixed: a year at the end of a line and the word below it, such as "2025" and "Adresse", were taken for a postal code and a town.
- Fixed: skills in the same line as their heading, such as "Kenntnisse: Linux, Debian", were not read. This works for all headings now, also over several lines, while such a line inside a job entry stays part of the entry. Same in both phone apps.
- Fixed: the privacy text of the phone apps did not say that the app also loads the newest ads of Remote OK, Working Nomads, GermanTechJobs, Berlin Startup Jobs, SwissDevJobs, DevITjobs and Feina Activa, without any of your data.
- The place you live in (the town of your address, else the place of your current job) is suggested as a place nearby. You can change or delete it.
- German job titles also fit ads in English, for example "Systemadministratorin" fits "System Administrator". Himalayas and Jobicy are asked with the English words.
- Company job boards on Greenhouse and SmartRecruiters show the real name of the company.
- Fixed: some company names from Himalayas showed a code like "&amp;#x9;".
- Phone apps: when you add a company job board, the app says how many ads it has and how many of them fit your job title, with a hint if none does.
- Phone apps: a filter that hides every ad says so and has a button to reset it.
- Phone apps: on tablets and in landscape, the text stays at a readable width in the middle.
- Phone apps: "Send a test notification" shows at once what a notification about new ads looks like.
- The iPhone app can be installed with TestFlight, without a computer: https://testflight.apple.com/join/9763a12a

## 1.4 (2026-12-20)

- New look for the web pages: white paper, black ink and a text marker. Words that fit your CV are marked in the title and the text of an ad, with the points next to them.
- New start page for the upload. A PDF can also be dropped anywhere on the page.
- The list and the ad scroll separately. On a phone, an ad takes the whole page and "Back to the list" leads back to where you were.
- Both phone apps have the new look, too, with a new icon. The text of an ad now comes right after the reasons for its rating, and status, rating and note stand below it.
- Own typeface, Schibsted Grotesk (SIL Open Font License), delivered with the program and the apps. Nothing is loaded from other sites.
- The CV page says at once when a version for an ad exists.
- Public test page: optional count of CVs and searches per day (`--counts`), without any other data.

## 1.3 (2026-12-20)

- Search by job title and country on job sites worldwide: Himalayas, Jobicy, Remote OK, Working Nomads, Arbetsförmedlingen (Sweden), GermanTechJobs and Berlin Startup Jobs (Germany), SwissDevJobs (Switzerland), DevITjobs (UK, USA, France, Netherlands) and Feina Activa (Catalonia). The README says what each site permits.
- After the upload of a CV you choose the country you want to work from, and PDF-to-Job picks the sites that have jobs for it.
- The phone apps work without a server again, and the public test page looks for jobs again, both with the new sites.
- Without a server, the phone apps can also read the job boards of single companies. Add them in the settings by the address of their careers page. This works with the same eight providers as on the server.
- Every ad from a job site names the site and links to it.
- Remote jobs that are only open to other countries do not count as remote.
- Ads of job sites are closed after four days without being seen, because the sites show only a part of their ads.
- Large answers are now read compressed.

## 1.2 (2026-12-19)

- Removed the two job sites Arbeitsagentur (German Federal Employment Agency) and Arbeitnow, because there is no permission for this use. Existing entries in `config.toml` are skipped.
- PDF-to-Job now reads only the job boards of the companies you add.
- The public test page reads your CV and shows the designs. It no longer looks for jobs.
- The phone apps need your own server again. The search on the phone used only these two job sites. The update removes the ads and wishes stored by version 1.1.
- iPhone app: link to the [privacy policy](https://feldmann-thomas.de/pdf-to-job-privacy.html), privacy manifest and a script for the upload to App Store Connect.

## 1.1 (2026-12-19)

- The phone apps work without a server: choose the PDF of your CV on the phone and get rated ads. The CV does not leave the phone.
- New iPhone app. It is not in the App Store: sign and install the finished `PDF-to-Job.ipa` with your own Apple account, or build it with Xcode. It has not been tested on a real iPhone yet.
- Both apps are tested with the same cases as the Python program (`tests/shared`).
- Fixed: a CV with a very narrow gap between two columns could not be read.
- The video about the Android app has a more natural voice.

## 1.0 (2026-12-19)

First version under the new name.

- New name: Job Scout is now called PDF-to-Job. The Python module is `pdftojob`. An existing database in the old folder is still used. The Android app has a new ID, so please remove the old app.
- Public test page (`online`): try it with your own CV. Nothing is stored on the server, and closing the page deletes everything.
- Android app: notifications about new ads from a number of stars you choose, without any push service.
- A video explains the Android app.
- Android app: "Note saved" is now visible at any scroll position, and the keyboard no longer covers the message when the server cannot be reached.

# Earlier versions, called Job Scout

## Job Scout 0.4.0 (2026-12-19)

- Android app for your own server: list, search, filters, status, rating, note, "Apply" and "Look for new ads". The APK is attached to the release.
- CV editor: eight designs to choose from, each previewed with your own CV right after the upload. Five new layouts.
- README: the CV upload comes first.

## Job Scout 0.3.0 (2026-12-19)

- CV editor with live preview on real pages, two layouts, colour, font, photo and an adapted version for each ad. The browser saves it as a PDF.
- Upload a CV as a PDF: job titles, skills and jobs are read from it, and after a check the rating rules and the search follow the CV.
- New sources: job search of the German Federal Employment Agency (by job title) and Arbeitnow.
- "Look for new ads" on the web page reads the job boards in the background.
- "Apply" opens the application page with one click and then asks whether the application was sent.
- README: German sources.

## Job Scout 0.2.0 (2026-12-19)

- New sources: Personio, Recruitee, Workable and Workday.
- Add a company by the address of its careers page, on the settings page or with `jobscout add`.
- Settings page for companies, rating rules, places and salary.
- A job in several places is shown once. Hiding it hides all places.
- Messages about good new ads to Discord or by email, with `jobscout test-message` to try them.
- The database is now stored in `~/.local/share/job-scout`. An existing `jobs.db` in the current folder is still used, and older databases are upgraded.
- Ads of companies that were removed from the configuration are closed.
- The web page answers only to `localhost`, IP addresses and names given with `--hostname`.
- README: choice of TOML, how the crawler works, NFS shares, comparison with other tools, what is missing, ideas for more sources with game studios.

## Job Scout 0.1.0 (2026-12-19)

- First public version, written anew from a private tool.
- Sources: Greenhouse, Lever, Ashby and SmartRecruiters.
- Rating with rules from a configuration file, including the reasons for each rating.
- Web page with search, filters, application status, notes and own ratings.
- Demo mode with invented data.
