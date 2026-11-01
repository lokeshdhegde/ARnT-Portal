"""same_person (cross_verifier.py): two readings of a name, one of them by OCR. Pure."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "apps", "api")))
os.environ.setdefault("CHAIN_DIR", tempfile.mkdtemp(prefix="artportal-test-chain-"))  # tests never touch the app's own chain

from cross_verifier import same_person


class TestSamePerson(unittest.TestCase):
    def test_ocr_lookalike_letters(self):
        self.assertTrue(same_person("Ananya Iyer", "Ananya lyer"))   # capital I read as lower-case l
        self.assertTrue(same_person("SAI NIKHIL", "SAI NIKH1L"))
        self.assertTrue(same_person("Rosa Soto", "R0sa 5oto"))

    def test_initials_middle_names_accents_and_joined_words(self):
        self.assertTrue(same_person("N B Vidhyashree", "Vidhyashree"))
        self.assertTrue(same_person("Juan Mastrángelo", "JUAN MASTRANGELO"))
        self.assertTrue(same_person("Mohammed Haseeb Ur Rahman", "MohammedHaseeb Ur Rahman"))

    def test_a_different_person(self):
        self.assertFalse(same_person("Ananya Iyer", "Rohan Iyer"))
        self.assertFalse(same_person("Juan Castellanos", "Arjun Castellanos"))
        self.assertFalse(same_person("Student", "Prajwal Pawar"))


if __name__ == "__main__":
    unittest.main()
