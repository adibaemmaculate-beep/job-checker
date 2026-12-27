import unittest
from unittest.mock import patch

import checker


def job(title, location="New York, NY", type="", posting="", id="1"):
    return {"id": id, "title": title, "url": "https://example.com/1", "location": location,
            "type": type, "posted": "2026-12-20", "posting": posting}


class Filters(unittest.TestCase):
    def test_keeps(self):
        for j in [
            job("Software Engineering Intern (Summer 2027)", "San Francisco, CA"),
            job("Campus Quantitative Researcher, UG/MS (Intern)", "Chicago; New York"),
            job("Data Science Intern (2027 Start)", "San Francisco, California"),
            job("2027 Summer Internship – Software Engineer"),
            job("Data Engineer", "New York, New York, United States", type="Summer Internship"),
            job("Software Engineer, Intern (Summer or Winter)", "SF, London; Seattle, WA"),
            job("Machine Learning Research Intern (Summer 2027)", "London, UK; New York, NY"),
            job("Software Engineer Intern", "Remote"),
        ]:
            self.assertIsNone(checker.rejection(j), j["title"])

    def test_rejects(self):
        for j, why in [
            (job("Paid Growth Lead, International"), "not an internship"),
            (job("Internal Tools Engineer"), "not an internship"),
            (job("Software Engineering Intern (Summer 2027)", "Doha, Qatar"), "outside the US"),
            (job("Software Engineer Intern", "Toronto, ON, CA"), "outside the US"),
            (job("Software Engineer Intern", "Bangalore, IN"), "outside the US"),
            (job("Software Engineer Intern (Summer 2026)"), "different term"),
            (job("Software Engineer Intern (Winter 2027)"), "different term"),
            (job("Software Engineer Intern", posting="Join us for Summer 2026."), "different term"),
            (job("PhD Intern, Data Science (2027)"), "graduate students only"),
            (job("2027 Summer Internship - MS/PhD Data Scientist"), "graduate students only"),
            (job("Quantitative Trading Internship - Master's: Summer 2027"), "graduate students only"),
            (job("Growth Marketing Intern (Summer 2027)"), "different kind of role"),
        ]:
            self.assertEqual(checker.rejection(j), why, j["title"])

    def test_tags(self):
        self.assertEqual(checker.role_tag("Machine Learning Engineer Intern"), "AI/ML")
        self.assertEqual(checker.role_tag("Quantitative Trader Intern"), "Quant")
        self.assertEqual(checker.role_tag("Data Engineer Intern"), "Data")
        self.assertEqual(checker.role_tag("Platform Engineer Intern"), "SWE")


class Feeds(unittest.TestCase):
    def test_greenhouse(self):
        feed = {"jobs": [{"id": 5, "title": "Data Engineer ", "absolute_url": "https://x.co/5",
                          "location": {"name": "New York"}, "first_published": "2026-12-01T10:00:00-05:00",
                          "metadata": [{"name": "Employment Type", "value": ["Summer Internship"]}],
                          "content": "&lt;p&gt;Build &amp;amp; ship&lt;/p&gt;&lt;p&gt;Learn&lt;/p&gt;"}]}
        with patch.object(checker, "get_json", return_value=feed):
            got = list(checker.greenhouse("x"))[0]
        self.assertEqual((got["posted"], got["posting"]), ("2026-12-01", "Build & ship\nLearn"))
        self.assertIsNone(checker.rejection(got))

    def test_ashby(self):
        base = {"jobUrl": "https://x.co/a", "employmentType": "Intern", "location": "London",
                "secondaryLocations": [{"location": "New York, NY"}], "publishedAt": "2026-12-02T00:00:00Z"}
        feed = {"jobs": [{**base, "id": "a", "title": "Software Engineer", "isListed": True},
                         {**base, "id": "b", "title": "Hidden Engineer", "isListed": False}]}
        with patch.object(checker, "get_json", return_value=feed):
            got = list(checker.ashby("x"))
        self.assertEqual([j["id"] for j in got], ["a"])
        self.assertIsNone(checker.rejection(got[0]))


class Runs(unittest.TestCase):
    company = [{"name": "X", "source": "s", "board": "x", "tags": ["Startup"]}]

    def run_with(self, known, feed, day):
        return checker.check(self.company, known, day, {"s": feed})

    def test_new_once_then_closed_then_kept_on_failure(self):
        a, b = job("Software Engineer Intern", id="1"), job("Data Intern", id="2")
        known = {}
        self.assertEqual(self.run_with(known, lambda _: [a, b], "d1")[0], ["s-x-1", "s-x-2"])
        self.assertEqual(known["s-x-1"]["tags"], ["Startup", "SWE"])
        self.assertEqual(self.run_with(known, lambda _: [a, b], "d2")[0], [])
        self.assertEqual(known["s-x-1"]["found"], "d1")
        self.run_with(known, lambda _: [a], "d3")
        self.assertFalse(known["s-x-2"]["open"])

        def broken(_):
            raise OSError("down")
        for feed in (broken, lambda _: []):
            self.assertEqual(len(self.run_with(known, feed, "d4")[1]), 1)
            self.assertTrue(known["s-x-1"]["open"])


if __name__ == "__main__":
    unittest.main()
