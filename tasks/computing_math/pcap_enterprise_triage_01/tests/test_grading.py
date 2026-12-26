"""Component regressions for the pinned reference; run with python3 -m unittest test_grading."""

import unittest
from urllib.parse import urlsplit

import verify


def event(milestone, timestamp, **fields):
    return dict(src_ip=verify.REF["victim"], dst_ip=milestone["server"],
                url_or_domain=milestone["host"], timestamp=timestamp,
                step=1, description="Contact", **fields)


def timeline(*transfers):
    rows = [event(item, item["windows"][0]["to_utc"]) for item in verify.REF["milestones"]
            if item != verify.DOWNLOAD]
    return sorted([*rows, *transfers], key=lambda row: verify.instant(row["timestamp"]))


def chain(rows):
    return verify.score_chain({"infection_chain": rows})


class TimelineTests(unittest.TestCase):
    def test_repeated_handshake_is_not_a_download(self):
        for timestamp in ("2024-12-17T02:31:22.409530Z", "2024-12-17T02:31:23.450677Z",
                          "2024-12-17T02:31:23Z", "2024-12-17T02:31:24Z"):
            with self.subTest(timestamp=timestamp):
                score, detail = chain(timeline(event(verify.DOWNLOAD, timestamp)))
                self.assertAlmostEqual(score, 5 / 6)
                self.assertEqual(detail["download_syn_frames"], [])
                self.assertEqual(detail["not_infection_events"], 0)

    def test_either_distinct_transfer_and_both(self):
        early = event(verify.DOWNLOAD, "2024-12-17T02:31:23.992Z")
        late = event(verify.DOWNLOAD, "2024-12-16T18:31:56-08:00")
        for rows, frames in [([early], [302]), ([late], [6045]), ([early, late], [302, 6045])]:
            with self.subTest(frames=frames):
                score, detail = chain(timeline(*rows))
                self.assertEqual(score, 1)
                self.assertEqual(detail["download_syn_frames"], frames)

    def test_tied_times_need_distinct_connections(self):
        rows = timeline()
        contact = next(row for row in rows if row["url_or_domain"] == verify.DOWNLOAD["host"])
        contact.update(timestamp="2024-12-17T02:31:23Z", syn_frame=121)
        download = dict(contact, syn_frame=302)
        rows.insert(rows.index(contact), download)
        self.assertEqual(chain(rows)[0], 1)
        download["syn_frame"] = 302.0
        self.assertEqual(chain(rows)[0], 1)
        for frame in (121, 6045, 2260, 302.5, None):
            download["syn_frame"] = frame
            self.assertAlmostEqual(chain(rows)[0], 5 / 6)
        download["syn_frame"] = contact["syn_frame"] = 302
        self.assertAlmostEqual(chain(rows)[0], 5 / 6)
        del download["syn_frame"]
        del contact["syn_frame"]
        self.assertEqual(chain(rows)[1]["ambiguous_delivery_entries"], 2)

    def test_null_frame_does_not_discard_precise_time(self):
        rows = timeline(event(verify.DOWNLOAD, "2024-12-17T02:31:23.992148Z"))
        expected = chain(rows)
        self.assertEqual(expected[0], 1)
        self.assertEqual(chain([dict(row, syn_frame=None) for row in rows]), expected)

    def test_order_uses_instants_and_allows_near_ties(self):
        rows = timeline(event(verify.DOWNLOAD, "2024-12-16T18:31:56-08:00"))
        rows[-2:] = reversed(rows[-2:])
        self.assertEqual(chain(rows)[0], 1)
        score, detail = chain(rows[::-1])
        self.assertAlmostEqual(score, 6 / 7)
        self.assertEqual(len(detail["matched"]), 6)
        self.assertEqual(detail["not_infection_events"], 0)
        self.assertGreater(detail["out_of_order_entries"], 0)

    def test_teardown_and_idle_gap(self):
        rows = timeline(event(verify.DOWNLOAD, "2024-12-17T02:31:56Z"))
        lookup = next(item for item in verify.REF["milestones"] if item["name"] == "post-install lookup")
        reset = event(verify.DOWNLOAD, "2024-12-17T02:33:43.205670Z")
        close = event(lookup, "2024-12-17T02:33:50.542470Z")
        self.assertEqual(chain([*rows, reset, close])[0], 1)
        idle = dict(reset, timestamp="2024-12-17T02:33:15Z")
        score, detail = chain([*rows, idle, reset, close])
        self.assertAlmostEqual(score, 6 / 7)
        self.assertEqual(detail["not_infection_events"], 1)


class IndicatorTests(unittest.TestCase):
    required = verify.REF["iocs"]["required"]
    observed = urlsplit(required["urls"][0])

    def indicators(self, *urls):
        return verify.score_iocs({"iocs": {"malicious_ips": self.required["ips"],
                                          "malicious_domains": self.required["domains"],
                                          "malicious_urls": urls}})

    def test_explicit_port_defanging_and_optional_encrypted_url(self):
        authority = self.observed.hostname.replace(".", "[.]") + "[:]443"
        defanged = self.observed._replace(scheme="hxxp", netloc=authority).geturl()
        for value in (self.observed.geturl(), defanged):
            score, detail = self.indicators(value, "https://" + verify.DOWNLOAD["host"] + "/")
            self.assertEqual(score, 1)
            self.assertEqual(detail["cleartext_urls_found"], 1)

    def test_wrong_scheme_or_port(self):
        for change in (dict(scheme="https"), dict(netloc=self.observed.hostname + ":80"),
                       dict(netloc=self.observed.hostname + ":bad")):
            score, detail = self.indicators(self.observed._replace(**change).geturl())
            self.assertAlmostEqual(score, 0.64)
            self.assertEqual(detail["required_found"], 4)
            self.assertEqual(detail["not_infection_count"], 1)

    def test_added_false_path_or_query_counts_once(self):
        for change in (dict(path="/not-observed"), dict(query="other")):
            unknown = self.observed._replace(**change).geturl()
            score, detail = self.indicators(self.observed.geturl(), unknown, unknown)
            self.assertAlmostEqual(score, 5 / 6)
            self.assertEqual(detail["required_found"], 5)
            self.assertEqual(detail["not_infection_count"], 1)

    def test_false_url_aliases_count_once_but_distinct_paths_count_separately(self):
        wrong = self.observed._replace(path="/not-observed")
        alias = wrong._replace(scheme="hxxp", netloc=wrong.hostname.replace(".", "[.]") + ":443")
        urls = [self.observed.geturl(), wrong.geturl(), alias.geturl()]
        score, detail = self.indicators(*urls)
        self.assertAlmostEqual(score, 5 / 6)
        self.assertEqual(detail["not_infection_count"], 1)
        score, detail = self.indicators(*urls, wrong._replace(path="/another").geturl())
        self.assertAlmostEqual(score, 5 / 7)
        self.assertEqual(detail["not_infection_count"], 2)


if __name__ == "__main__":
    unittest.main()
