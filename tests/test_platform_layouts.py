"""Layout parsers (platform_layouts.py) on OCR text of real certificate layouts, holder names replaced. Pure."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "apps", "api")))
os.environ.setdefault("CHAIN_DIR", tempfile.mkdtemp(prefix="artportal-test-chain-"))  # tests never touch the app's own chain

from platform_layouts import parse_layout, parse_pdf_layout

# NPTEL 2022: no cover letter; the roll number is printed in the certificate's footer, below the name
NPTEL_FOOTER_ROLL_NUMBER = """Certificate Verification URL: https://nptel.ac.in/noc/E_Certificate/NPTEL22CS123S6467004910048064
Elite
NPTEL Online Certification
(Funded by the MoE, Govt. of India)
This certificate is awarded to
ASHA VERMA
for successfully completing the course
Discrete Mathematics
with a consolidated score of
77
%
Indian Institute of Technology Madras
Roll No: NPTEL22CS123S64670049
To validate the certificate
No. of credits recommended: 3 or 4"""

# NPTEL with a cover letter above the certificate
NPTEL_COVER_LETTER = """Roll No: NPTEL21CS56S23222378
To
RAVI KUMAR
12 MG Road
Bengaluru
This certificate is awarded to
RAVI KUMAR
for successfully completing the course
The Joy of Computing using Python
with a consolidated score of 65 %"""

# Coursera course certificate, OCR of an image: the fixed phrase and the logo sit between the name and the course
COURSERA_COURSE = """May 17, 2021
ASHA VERMA
has successfully completed
DataStructures
coursera
an online course authorized by University of California San Diego and offered through Coursera
Verify at:
https://coursera.org/verify/Y5R47MRHPBF2"""


class TestPlatformLayouts(unittest.TestCase):
    def test_nptel_without_cover_letter_takes_the_certificate_name(self):
        fields = parse_layout("nptel", NPTEL_FOOTER_ROLL_NUMBER)
        self.assertEqual(fields["name"], "ASHA VERMA")
        self.assertNotIn("certificate_name", fields)
        self.assertEqual((fields["course"], fields["score"]), ("Discrete Mathematics", "77%"))

    def test_nptel_cover_letter_and_certificate_are_two_copies(self):
        fields = parse_layout("nptel", NPTEL_COVER_LETTER)
        self.assertEqual((fields["name"], fields["certificate_name"]), ("RAVI KUMAR", "RAVI KUMAR"))
        self.assertEqual(fields["score"], "65%")

    def test_coursera_course_skips_the_fixed_phrase_and_logo(self):
        fields = parse_layout("coursera", COURSERA_COURSE)
        self.assertEqual((fields["name"], fields["course"]), ("ASHA VERMA", "DataStructures"))
        self.assertEqual(fields["cert_id"], "Y5R47MRHPBF2")

    def test_coursera_pdf_name_is_the_line_above_in_the_same_column(self):
        # An edited Specialization PDF: the new name is stored last; the signer's column sits beside it
        lines = [
            (60, 80, 140, 95, "5 Courses"),
            (900, 150, 1080, 170, "Charles Severance"),
            (900, 172, 1080, 190, "Clinical Associate"),
            (60, 140, 220, 160, "May 4, 2019"),
            (60, 215, 640, 235, "has successfully completed the online Specialization"),
            (60, 245, 400, 270, "Python for Everybody"),
            (70, 175, 300, 205, "Arjun Mehta"),
        ]
        self.assertEqual(parse_pdf_layout("coursera", lines), {"name": "Arjun Mehta"})
        self.assertEqual(parse_pdf_layout("udemy", lines), {})


if __name__ == "__main__":
    unittest.main()
