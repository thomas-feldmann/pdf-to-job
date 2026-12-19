# Changelog

## 0.4.0 (2026-12-19)

- Android app for your own server: list, search, filters, status, rating, note, "Apply" and "Look for new ads". The APK is attached to the release.
- CV editor: eight designs to choose from, each previewed with your own CV right after the upload. Five new layouts.
- README: the CV upload comes first.

## 0.3.0 (2026-12-19)

- CV editor with live preview on real pages, two layouts, colour, font, photo and an adapted version for each ad. The browser saves it as a PDF.
- Upload a CV as a PDF: job titles, skills and jobs are read from it, and after a check the rating rules and the search follow the CV.
- New sources: job search of the German Federal Employment Agency (by job title) and Arbeitnow.
- "Look for new ads" on the web page reads the job boards in the background.
- "Apply" opens the application page with one click and then asks whether the application was sent.
- README: German sources.

## 0.2.0 (2026-12-19)

- New sources: Personio, Recruitee, Workable and Workday.
- Add a company by the address of its careers page, on the settings page or with `jobscout add`.
- Settings page for companies, rating rules, places and salary.
- A job in several places is shown once. Hiding it hides all places.
- Messages about good new ads to Discord or by email, with `jobscout test-message` to try them.
- The database is now stored in `~/.local/share/job-scout`. An existing `jobs.db` in the current folder is still used, and older databases are upgraded.
- Ads of companies that were removed from the configuration are closed.
- The web page answers only to `localhost`, IP addresses and names given with `--hostname`.
- README: choice of TOML, how the crawler works, NFS shares, comparison with other tools, what is missing, ideas for more sources with game studios.

## 0.1.0 (2026-12-19)

- First public version, written anew from a private tool.
- Sources: Greenhouse, Lever, Ashby and SmartRecruiters.
- Rating with rules from a configuration file, including the reasons for each rating.
- Web page with search, filters, application status, notes and own ratings.
- Demo mode with invented data.
