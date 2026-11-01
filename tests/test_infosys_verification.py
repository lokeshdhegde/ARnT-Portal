"""Real signed public Infosys QR, altered claims, document mismatch and tool failures."""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'apps/api'))
from infosys import verify_credentials
from cross_verifier import PlatformCrossVerifier

PUBLIC = json.loads((Path(__file__).parent/'fixtures/infosys-public-credential.json').read_text())
# Source: official Infosys public participation certificate, retrieved 2026-10-30:
# https://infyspringboard.onwingspan.com/public-assets/infosysheadstart/cert/lex_auth_01413332007911424011/1-444c8997-354a-45e4-8b61-7efd570ed3cb.pdf

class InfosysVerificationTests(unittest.TestCase):
    def check_payload(self, data):
        return verify_credentials([json.dumps(data)])

    def test_real_signature(self):
        self.assertTrue(self.check_payload(PUBLIC)['verified'])

    def test_changed_claims_fail(self):
        for key in ('issuedTo','event'):
            data=copy.deepcopy(PUBLIC);data['credentialSubject'][key]='Changed value'
            self.assertFalse(self.check_payload(data)['verified'])

    def test_changed_signature_fails(self):
        data=copy.deepcopy(PUBLIC);data['proof']['jws']=data['proof']['jws'][:-8]+'AAAAAAAA'
        self.assertFalse(self.check_payload(data)['verified'])

    def test_missing_and_multiple_qr_fail(self):
        self.assertFalse(verify_credentials([])['verified'])
        other=copy.deepcopy(PUBLIC);other['credentialSubject']['issuedTo']='Another person'
        self.assertFalse(verify_credentials([json.dumps(PUBLIC),json.dumps(other)])['verified'])

    def test_unavailable_verifier_fails_closed(self):
        with patch('subprocess.run',side_effect=FileNotFoundError):
            self.assertFalse(self.check_payload(PUBLIC)['verified'])

    def test_untrusted_issuer_and_context(self):
        data=copy.deepcopy(PUBLIC);data['issuer']='did:attacker'
        self.assertFalse(self.check_payload(data)['verified'])
        data=copy.deepcopy(PUBLIC);data['@context'].append('https://attacker.example/context')
        self.assertFalse(self.check_payload(data)['verified'])

    def test_document_matches_signed_qr(self):
        r=PlatformCrossVerifier.verify_infosys({'qr_credentials':[json.dumps(PUBLIC)],'printed_fields':{'name':'DARSHAN S','course':'Infosys Springboard Summit 2024'}})
        self.assertEqual(r['verdict'],'VERIFIED')
        self.assertTrue(r['comparison']['candidate_name']['match'])

    def test_printed_tampering_does_not_use_qr_as_printed_evidence(self):
        for fields, verdict in [({'name':'Another Person','course':'Infosys Springboard Summit 2024'},'FORGED'),({'name':'DARSHAN S','course':'Python Fundamentals'},'SUSPICIOUS'),({},'UNVERIFIED')]:
            r=PlatformCrossVerifier.verify_infosys({'qr_credentials':[json.dumps(PUBLIC)],'printed_fields':fields})
            self.assertEqual(r['verdict'],verdict)

    def test_scan_qr_route(self):
        from routes_verify import verify_qr_payload
        status, result = verify_qr_payload(None, json.dumps(PUBLIC))
        self.assertEqual(status, 200)
        self.assertEqual(result['rule'], 'infosys.qr_verified')
        self.assertEqual(result['scraped_data']['student_name'], 'DARSHAN S')
        altered=copy.deepcopy(PUBLIC);altered['credentialSubject']['issuedTo']='Another person'
        _, result=verify_qr_payload(None, json.dumps(altered))
        self.assertEqual(result['verdict'], 'UNVERIFIED')
