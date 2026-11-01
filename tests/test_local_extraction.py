import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'apps/api'))
from infosys import credential_fields, compare_claims
from platform_layouts import parse_layout
from extraction import ENGINES, extract_document, ExtractionError

class LocalExtractionTests(unittest.TestCase):
    def test_cloud_engines_rejected(self):
        self.assertEqual(ENGINES, ('rapidocr','tesseract'))
        with self.assertRaises(ExtractionError):
            extract_document('unsupported', b'')

    def test_infosys_wrapped_course(self):
        fields = parse_layout('Infosys', 'Infosys\nCOURSE COMPLETION CERTIFICATE\nThe certificate is awarded to\nAsha Rao\nfor successfully completing the course\nIntroduction to\nDeep Learning\non Thursday, October 27th 2022\nInfosys | Springboard')
        self.assertEqual(fields, {'name':'Asha Rao','course':'Introduction to Deep Learning'})

    def test_infosys_inline(self):
        fields = parse_layout('Infosys', 'The certificate is awarded to Asha Rao for successfully completing the course Python Basics on Thursday, October 27th 2022')
        self.assertEqual(fields['name'],'Asha Rao')
        self.assertEqual(fields['course'],'Python Basics')

    def test_structured_qr(self):
        data={'@context':['https://verify.onwingspan.com/certificate-context.json'],'credentialSubject':{'issuedTo':'Asha Rao','event':'Springboard Summit'}}
        fields=credential_fields(json.dumps(data))
        self.assertEqual(fields,{'name':'Asha Rao','course':'Springboard Summit'})
        self.assertEqual(compare_claims({'name':'Someone Else'},fields),['name'])

    def test_unrecognized_and_malformed_qr(self):
        for payload in ('broken', '[]', '{"credentialSubject":{"name":"Fake"}}'):
            self.assertEqual(credential_fields(payload),{})
