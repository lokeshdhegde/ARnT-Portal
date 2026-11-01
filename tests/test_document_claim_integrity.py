"""General completion-layout parsing and field comparisons; no private certificate fixtures."""
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import pymupdf
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'apps/api'))
os.environ.setdefault('CHAIN_DIR',tempfile.mkdtemp(prefix='artportal-integrity-tests-'))
from platform_layouts import parse_layout
from cross_verifier import PlatformCrossVerifier, compare_courses, compare_names
from ocr_engine import OCRExtractionEngine
from official_records import record

class DocumentClaimIntegrityTests(unittest.TestCase):
    def verify(self, **fields):
        official=record('FOUND','https://www.credly.com/badges/example','Credly','Asha Rao','Routing Fundamentals',detail='Issuer record')
        with mock.patch('cross_verifier.fetch_official_record',return_value=official):
            return PlatformCrossVerifier.verify('Credly','example',fields)

    def test_completion_layout_is_not_tied_to_one_candidate_or_course(self):
        for name,course in [('Asha Rao','Routing Fundamentals'),('Miguel García','Cloud Services'),('Ravi Kumar','Secure\nNetwork Operations'),('Lina Chen','Course Design Fundamentals')]:
            text=f'Certificate of Course Completion\n{name}\nhas successfully achieved student level credential for completing the {course}\ncourse.\nThe student was able to proficiently:\nExplain other subjects.\nDirector, Training Academy'
            for platform in ('Cisco','Credly','Unknown'):
                with self.subTest(platform=platform,name=name):
                    fields=parse_layout(platform,text)
                    self.assertEqual(fields['name'],name)
                    self.assertEqual(fields['course'],course.replace('\n',' '))

    def test_native_pdf_reads_main_claim_not_thumbnail_or_skills(self):
        with pymupdf.open() as document:
            page=document.new_page()
            page.insert_text((40,70),'Certificate of Course Completion\nAsha Rao\nhas successfully achieved student level credential for completing the Cloud\nServices course.\nThe student was able to proficiently:\nExplain routing and network communication.')
            page.insert_text((40,550),'Routing Fundamentals')
            data=document.tobytes()
        fields=OCRExtractionEngine.process_certificate(data,'credential.pdf')['extracted_fields']
        self.assertEqual(fields['name'],'Asha Rao')
        self.assertEqual(fields['course'],'Cloud Services')

    def test_presented_to_then_completing_title(self):
        fields=parse_layout('Credly','Presented to:\nAsha Rao\nfor completing LFC102: Inclusive Open Source Community Orientation')
        self.assertEqual(fields,{'name':'Asha Rao','course':'LFC102: Inclusive Open Source Community Orientation'})
        cisco=parse_layout('Cisco','Presented to:\nRavi Kumar\nfor successfully completing the Cisco Networking Academy Routing Fundamentals course')
        self.assertEqual(cisco['course'],'Routing Fundamentals')

    def test_existing_name_elsewhere_cannot_override_changed_recipient(self):
        result=self.verify(name='Another Person',course='Routing Fundamentals',raw_text='Asha Rao Routing Fundamentals')
        self.assertEqual(result['verdict'],'FORGED')
        self.assertFalse(result['comparison']['candidate_name']['match'])

    def test_thumbnail_and_skill_text_cannot_override_changed_title(self):
        result=self.verify(name='Asha Rao',course='Cyber Security',raw_text='Asha Rao Cyber Security\nRouting Fundamentals')
        self.assertEqual((result['verdict'],result['rule']),('SUSPICIOUS','platform.course_mismatch'))
        self.assertFalse(result['comparison']['course_title']['match'])

    def test_missing_fields_never_verify_a_document(self):
        for fields,rule in [({'course':'Routing Fundamentals'},'platform.owner_unread'),({'name':'Asha Rao'},'platform.course_unread')]:
            result=self.verify(**fields,raw_text='Asha Rao Routing Fundamentals')
            self.assertEqual((result['verdict'],result['rule']),('UNVERIFIED',rule))

    def test_related_but_different_titles_are_not_matches(self):
        for a,b in [('Networking Basics','Cyber Security'),('Introduction to Java','Introduction to Python'),('Programming in Java','Programming in JavaScript'),('Networking Basics','Advanced Networking Basics'),('Python 3 Foundations','Python 2 Foundations'),('Programming in C++','Programming in C#'),('Release 3.0','Release 30')]:
            with self.subTest(a=a,b=b):
                self.assertFalse(compare_courses(a,None,b)[0])

    def test_case_punctuation_spaces_and_small_ocr_slips_are_allowed(self):
        for a,b in [('RoutingFundamentals','Routing Fundamentals'),('Cyber security','Cybersecurity'),('FRONTEND - HTML, CSS & JavaScript','Frontend HTML CSS JavaScript'),('Networkeng Basics','Networking Basics')]:
            with self.subTest(a=a,b=b):
                self.assertTrue(compare_courses(a,None,b)[0])

    def test_matching_document_is_still_verified(self):
        result=self.verify(name='Asha Rao',course='RoutingFundamentals')
        self.assertEqual(result['verdict'],'VERIFIED')
