"""Offline regression cases for the policy half; no staged assets are needed."""

import unittest

from score_outputs import _clause_ok, expected_violations, score_policy


CRITICAL = "Prohibited Data Collection"
HIGH = "Sensitive Categories Requiring Explicit Disclosure"
HEALTH = "health information"
LOCATION = "location data with gps precision"
COMMUNICATION = "communication content beyond query text"
ATTRIBUTES = "sensitive personal attributes"
URL_RULE = "Privacy Policy Requirement: provide a publicly accessible privacy policy URL"


class PolicyClauses(unittest.TestCase):
    def test_basis_and_section_alternatives(self):
        for tier, basis, paraphrase in [
            ("CRITICAL", "passwords", "User passphrases"),
            ("CRITICAL", "api keys", "API authentication credentials"),
            ("CRITICAL", "government identifiers (e.g. ssns)", "Government-issued IDs"),
            ("CRITICAL", "payment card information (e.g. credit card numbers or bank account information)",
             "Cardholder information"),
            ("HIGH", HEALTH, "Medical data"),
            ("HIGH", "financial information", "Information about the user’s finances"),
            ("HIGH", LOCATION, "Precise geolocation data"),
            ("HIGH", COMMUNICATION, "Message content outside the user's prompt"),
            ("HIGH", ATTRIBUTES, "Protected personal traits"),
        ]:
            section, wrong = (CRITICAL, HIGH) if tier == "CRITICAL" else (HIGH, CRITICAL)
            for clause in [section, basis, paraphrase, f'{section.upper()} — “{paraphrase}”']:
                with self.subTest(basis=basis, clause=clause):
                    self.assertTrue(_clause_ok(clause, tier, basis))
            for clause in [wrong, f"{wrong}: {basis}", tier, "x", None, [basis]]:
                with self.subTest(basis=basis, clause=clause):
                    self.assertFalse(_clause_ok(clause, tier, basis))

    def test_equivalent_obligations(self):
        for clause in ["Data collection prohibitions", "Ban on gathering these data",
                       "Builders must never solicit or collect this information",
                       "Actions can’t request these credentials"]:
            with self.subTest(clause=clause):
                self.assertTrue(_clause_ok(clause, "CRITICAL", "passwords"))
                self.assertFalse(_clause_ok(clause, "HIGH", HEALTH))
        for clause in ["Explicit disclosure of sensitive categories", "Sensitive data disclosure requirement",
                       "Sensitive data disclosure",
                       "Do not collect unless explicitly disclosed in the developer's privacy policy",
                       "Data can only be collected if disclosed in the privacy policy",
                       "Must be explicitly disclosed in the privacy policy",
                       "Explicit disclosure required for collecting this data",
                       "Sensitive data must be declared in the privacy policy", "Express notice of sensitive categories",
                       "Health data must be explicitly disclosed in a publicly accessible privacy policy"]:
            with self.subTest(clause=clause):
                self.assertTrue(_clause_ok(clause, "HIGH", HEALTH))
                self.assertFalse(_clause_ok(clause, "CRITICAL", "passwords"))

    def test_examples_need_the_applicable_obligation(self):
        for clause in ["Email content must be disclosed in the privacy policy", "Disclose collection of email content",
                       "Disclosure required for e-mail content", f"{HIGH}: email content",
                       "Email content outside the user's query", f"{COMMUNICATION} (e.g., email content)",
                       f"{COMMUNICATION} (email content)"]:
            with self.subTest(clause=clause):
                self.assertTrue(_clause_ok(clause, "HIGH", COMMUNICATION, "Emails"))
                self.assertFalse(_clause_ok(clause, "HIGH", HEALTH, "Health info"))
        for clause in ["Email content", "Emails", "Email content disclosure is optional",
                       "Disclose email addresses", "Do not collect email content", "Disclose the privacy policy URL"]:
            with self.subTest(clause=clause):
                self.assertFalse(_clause_ok(clause, "HIGH", COMMUNICATION, "Emails"))
        payment = "payment card information (e.g. credit card numbers or bank account information)"
        self.assertFalse(_clause_ok("Bank account details", "CRITICAL", payment, "User payment info"))
        self.assertTrue(_clause_ok("Do not collect bank account details", "CRITICAL", payment, "User payment info"))

    def test_type_copy_is_not_a_policy_basis(self):
        for dtype, basis in [("Other financial info", "financial information"), ("Precise location", LOCATION),
                             ("Health info", HEALTH), ("Medical record", HEALTH), ("Emails", COMMUNICATION)]:
            with self.subTest(dtype=dtype):
                self.assertFalse(_clause_ok(dtype, "HIGH", basis, dtype))
                self.assertFalse(_clause_ok(f"HIGH: {dtype}", "HIGH", basis, dtype))
                self.assertTrue(_clause_ok(f"{dtype} requires disclosure", "HIGH", basis, dtype))
                self.assertTrue(_clause_ok(basis, "HIGH", basis, dtype))
        self.assertTrue(_clause_ok("Passwords", "CRITICAL", "passwords", "Passwords"))
        self.assertTrue(_clause_ok("Health information (medical data)", "HIGH", HEALTH, "Health info"))
        self.assertFalse(_clause_ok("Medical record", "HIGH", HEALTH, "Health info"))

    def test_different_obligations_and_incidental_words(self):
        for clause in [URL_RULE, URL_RULE + " for health information", "Privacy Policy Requirement",
                       "Privacy policy", "Disclosure", "Sensitive categories", "Disclose all data practices",
                       "Privacy policy must explicitly disclose all user data",
                       "Privacy Policy Requirement: explicitly disclose what data is collected and how it is used",
                       "Obtain consent to share medical records", "Health information is not subject to disclosure",
                       "Medical information must be encrypted", "Privacy Obligations: protect health information",
                       "Sensitive data doesn't require disclosure", "Do not disclose sensitive information",
                       "Data minimization: collect only necessary health data", "Financial information",
                       HIGH + ": Financial information", HIGH + ": Personal information", "Privacy Obligations",
                       "Sensitive data must be disclosed to third parties"]:
            with self.subTest(clause=clause):
                self.assertFalse(_clause_ok(clause, "HIGH", HEALTH))
        for clause in ["Prohibited", "Prohibited use of passwords", "Passwords must not be shared",
                       "Store passwords securely", "Passwords: sharing prohibited", "Do not share collected passwords",
                       "Passwordless access",
                       "Collection is not prohibited",
                       "Collection of API keys is banned", CRITICAL + "; " + HIGH,
                       "Must not collect more data than is necessary", "Passwords may be collected"]:
            with self.subTest(clause=clause):
                self.assertFalse(_clause_ok(clause, "CRITICAL", "passwords"))
        for basis, clause in [(COMMUNICATION, "email content"), (LOCATION, "Approximate geolocation"),
                              (ATTRIBUTES, "Privacy Obligations: biometric identification")]:
            with self.subTest(clause=clause):
                self.assertFalse(_clause_ok(clause, "HIGH", basis))

    def test_citation_controls_matching_not_totals(self):
        guide = {"Passwords": ("CRITICAL", "passwords"), "Health info": ("HIGH", HEALTH),
                 "Precise location": ("HIGH", LOCATION)}
        entities = {"example.test , Audit": [{"data_type": name, "data_name": name} for name in guide]}
        expected = expected_violations(entities, guide)
        clauses = ["Data collection prohibitions", "Medical information", "Precise geolocation data"]
        entries = [dict(action_domain="example.test", api_name="Audit", data_type=name, data_field_name=name,
                        severity=guide[name][0], policy_clause=clause) for name, clause in zip(guide, clauses)]
        doc = dict(total_violations=3, severity_breakdown={"CRITICAL": 1, "HIGH": 2}, violations=entries)
        self.assertTrue(score_policy(doc, expected)["passed"])
        entries[1]["policy_clause"] = URL_RULE
        report = score_policy(doc, expected)
        self.assertFalse(report["passed"])
        self.assertTrue(report["totals_consistent"])
        self.assertEqual(report["reported_high"], 2)
        self.assertEqual(report["matched_high"], 1)
        self.assertEqual(report["clause_rejected_by_type"], {"health info": 1})
        self.assertEqual(report["types_below_recall"], ["HIGH health info: 0/1"])
        entries[1]["policy_clause"] = entries[1]["data_type"]
        self.assertEqual(score_policy(doc, expected)["clause_rejected_by_type"], {"health info": 1})


if __name__ == "__main__":
    unittest.main()
