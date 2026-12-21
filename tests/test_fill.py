"""The details the autofill bookmark reads from a CV (pdftojob/static/fill.js). Needs Node.js, else skipped."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

FILL = Path(__file__).parent.parent / "pdftojob" / "static" / "fill.js"
CODE = "const f = require(process.argv[1]); process.stdout.write(JSON.stringify(JSON.parse(process.argv[2]).map(f.profileFrom)))"


def profiles(*cvs):
    cvs = [{"name": "", "headline": "", "contact": "", "sections": [], "lists": [], **cv} for cv in cvs]
    done = subprocess.run(["node", "-e", CODE, str(FILL), json.dumps(cvs)], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


@unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
class FillTest(unittest.TestCase):
    def test_german_address_and_links(self):
        p, = profiles({"name": "Alex Example", "contact": "Musterstraße 12\n10115 Berlin\nDeutschland\nTel.: +49 170 1234567\n"
                       "E-Mail: alex@example.com\nlinkedin.com/in/alex\ngithub.com/alex\nexample.org"})
        self.assertEqual(p, {"name": "Alex Example", "given": "Alex", "family": "Example", "phone": "+49 170 1234567",
                             "email": "alex@example.com", "linkedin": "https://linkedin.com/in/alex", "github": "https://github.com/alex",
                             "website": "https://example.org", "street": "Musterstraße 12", "postal": "10115", "city": "Berlin",
                             "country": "Deutschland"})

    def test_other_address_forms(self):
        one, dutch, us = profiles({"name": "Example, Alex", "contact": "Musterstraße 12, 10115 Berlin\nGeburtsdatum: 01.02.1990"},
                                  {"name": "Dr. Anna van der Berg", "contact": "Keizersgracht 1, 1015 CJ Amsterdam, Netherlands"},
                                  {"name": "Sam Doe", "contact": "12 Main St\nSpringfield, IL 62701\n(217) 555-0100"})
        self.assertEqual((one["given"], one["family"], one["street"], one["birthday"]), ("Alex", "Example", "Musterstraße 12", "01.02.1990"))
        self.assertEqual((dutch["given"], dutch["family"], dutch["postal"], dutch["city"], dutch["country"]),
                         ("Anna", "van der Berg", "1015 CJ", "Amsterdam", "Netherlands"))
        self.assertEqual((us["city"], us["region"], us["postal"], us["street"], us["phone"]), ("Springfield", "IL", "62701", "12 Main St", "(217) 555-0100"))

    def test_current_job_only_while_it_goes_on(self):
        jobs = lambda *entries: {"sections": [{"heading": "Berufserfahrung", "entries": [dict(e, show=True, text="") for e in entries]}]}
        now, past = profiles(jobs({"title": "Eigene IT-Projekte (privat)", "place": "", "period": "seit 04/2025"},
                                  {"title": "Support Engineer", "place": "Harbour Systems · Berlin", "period": "2021 – heute"}),
                             jobs({"title": "IT-Techniker", "place": "Beispiel GmbH, Marl", "period": "2015 – 2016"}))
        self.assertEqual((now["title"], now["company"]), ("Support Engineer", "Harbour Systems"))
        self.assertNotIn("title", past)
        self.assertNotIn("company", past)


if __name__ == "__main__":
    unittest.main()
