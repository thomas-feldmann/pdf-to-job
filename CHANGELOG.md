# Changelog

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
