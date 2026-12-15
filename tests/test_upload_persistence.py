"""Upload all verdicts, reload them, and retry saved originals without polluting the application DB."""
import copy
import hashlib
import io
import json
import os
import secrets
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit, urlunsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'apps/api'))
os.environ.setdefault('CHAIN_DIR', tempfile.mkdtemp(prefix='artportal-upload-test-chain-'))
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.errors import PyMongoError
import qrcode
import deps
from extraction import ExtractionError
from main import app
from official_records import record
from settings import settings

class UploadPersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.name = 'artportal_upload_test_' + secrets.token_hex(6)
        uri = urlunsplit(urlsplit(settings.mongo_uri)._replace(path='/' + cls.name))
        cls.connection = MongoClient(uri, serverSelectionTimeoutMS=2000)
        try:
            cls.connection.admin.command('ping')
        except PyMongoError:
            cls.connection.close()
            raise unittest.SkipTest('MongoDB required')
        cls.db = cls.connection.get_default_database()
        cls.client = TestClient(app)
        cls.client.app.dependency_overrides[deps.get_db] = lambda: cls.db
        cls.addClassCleanup(cls.client.app.dependency_overrides.pop, deps.get_db)
        cls.addClassCleanup(cls.connection.close)
        cls.addClassCleanup(cls.connection.drop_database, cls.name)

    def setUp(self):
        for collection in self.db.list_collection_names():
            self.db[collection].delete_many({})
        patcher = mock.patch('decision_engine.second_look_engines', return_value=[])
        patcher.start()
        self.addCleanup(patcher.stop)

    def reading(self, name='Asha Rao', course='Sample preparation and data analysis', cert_id='ABC12345', platform='Udemy'):
        return {'engine':'rapidocr', 'fallbacks':[], 'platform':platform, 'extracted_fields':{
            'name':name, 'course':course, 'cert_id':cert_id, 'platform':platform}}

    def evaluate(self, content, reading):
        with mock.patch('decision_engine.extract_document', return_value=reading):
            response = self.client.post('/api/verify/evaluate', files={'file':('certificate.png',content,'image/png')})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def official(self, status='FOUND'):
        return mock.patch('cross_verifier.fetch_official_record', return_value=record(
            status, 'https://ude.my/ABC12345', 'Udemy', 'Asha Rao', 'Sample preparation and data analysis', detail='Issuer unavailable' if status!='FOUND' else 'Issuer confirmed'))

    def test_unverified_is_saved_listed_downloadable_and_deduplicated(self):
        content=secrets.token_bytes(32)
        with self.official('UNREACHABLE'):
            first=self.evaluate(content,self.reading())
            again=self.evaluate(content,self.reading())
        self.assertEqual(first['verdict'],'UNVERIFIED')
        self.assertTrue(first['saved_to_db'])
        self.assertEqual(first['record_id'],again['record_id'])
        self.assertEqual(self.db.certificates.count_documents({}),1)
        records=self.client.get('/api/certificates/records').json()
        self.assertEqual(records['total'],1)
        self.assertEqual(records['records'][0]['status'],'UNVERIFIED')
        self.assertEqual(records['records'][0]['course_name'],'Sample preparation and data analysis')
        detail=self.client.get('/api/verify/id/'+first['record_id']).json()
        self.assertEqual(detail['verdict'],'UNVERIFIED')
        self.assertEqual(detail['rule'],first['rule'])
        self.assertEqual(self.db.verification_logs.count_documents({'query_type':'upload'}),2)
        self.assertEqual(detail['persisted_record']['cert_id'],first['record_id'])
        hashed=self.client.post('/api/verify/hash',json={'hash':first['doc_hash']}).json()
        self.assertEqual(hashed['persisted_record']['status'],'UNVERIFIED')
        original=self.client.get('/api/certificates/'+first['record_id']+'/document')
        self.assertEqual(original.content,content)
        self.assertIn('attachment',original.headers['content-disposition'])
        stats=self.client.get('/api/certificates/stats').json()
        self.assertEqual(stats['verified_count'],0)
        self.assertEqual(stats['recent_verifications'][0]['status'],'UNVERIFIED')

    def test_ocr_failure_is_saved_with_original_file(self):
        with mock.patch('decision_engine.extract_document',side_effect=ExtractionError('Unreadable text')):
            result=self.client.post('/api/verify/evaluate',files={'file':('scan.png',b'nonempty unreadable scan')}).json()
        self.assertEqual(result['verdict'],'UNVERIFIED')
        self.assertTrue(result['saved_to_db'])
        self.assertEqual(self.db.certificates.count_documents({}),1)
        self.assertEqual(self.db.upload_documents.find_one()['result']['rule'],'document.unreadable')

    def test_forged_upload_cannot_replace_original_certificate(self):
        with self.official():
            good=self.evaluate(secrets.token_bytes(32),self.reading())
            forged=self.evaluate(secrets.token_bytes(32),self.reading(name='Different Person'))
        self.assertEqual(good['verdict'],'VERIFIED')
        self.assertEqual(forged['verdict'],'FORGED')
        self.assertTrue(forged['saved_to_db'])
        self.assertNotEqual(good['record_id'],forged['record_id'])
        original=self.db.certificates.find_one({'cert_id':'ABC12345'})
        self.assertEqual((original['student_name'],original['status']),('Asha Rao','VERIFIED'))
        self.assertEqual(self.db.certificates.count_documents({}),2)
        self.assertEqual(self.client.get('/api/certificates/records?status=FORGED').json()['total'],1)

    def test_saved_unverified_can_be_rechecked_and_promoted_without_duplicate(self):
        content=secrets.token_bytes(32)
        with self.official('UNREACHABLE'):
            first=self.evaluate(content,self.reading())
        with self.official(),mock.patch('decision_engine.extract_document',return_value=self.reading()) as extractor:
            response=self.client.post('/api/certificates/'+first['record_id']+'/reverify')
        self.assertEqual(response.status_code,200,response.text)
        result=response.json()
        self.assertEqual(result['verdict'],'VERIFIED')
        self.assertEqual(extractor.call_args.args[1],content)
        self.assertEqual(self.db.certificates.count_documents({}),1)
        self.assertEqual(result['record_id'],'ABC12345')
        alias=self.client.get('/api/verify/id/'+first['record_id'])
        self.assertEqual(alias.status_code,200)
        self.assertEqual(alias.json()['verdict'],'VERIFIED')

    def test_retry_replaces_previous_verdict_without_losing_document_or_fields(self):
        content=secrets.token_bytes(32)
        with self.official():
            first=self.evaluate(content,self.reading())
        with mock.patch('decision_engine.extract_document',side_effect=ExtractionError('Reader unavailable')):
            response=self.client.post('/api/certificates/'+first['record_id']+'/reverify')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['verdict'],'UNVERIFIED')
        self.assertEqual(self.db.certificates.count_documents({}),1)
        record=self.db.certificates.find_one()
        self.assertEqual((record['status'],record['student_name']),('UNVERIFIED','Asha Rao'))
        self.assertEqual(self.client.get('/api/verify/id/'+first['record_id']).json()['verdict'],'UNVERIFIED')
        self.assertEqual(self.client.get('/api/certificates/'+first['record_id']+'/document').content,content)

    def test_signed_infosys_upload_is_saved(self):
        payload=(Path(__file__).parent/'fixtures/infosys-public-credential.json').read_text()
        reading=self.reading(name='DARSHAN S',course='Infosys Springboard Summit 2024',cert_id=None,platform='Infosys')
        reading['extracted_fields'].update(qr_credentials=[payload],printed_fields={'name':'DARSHAN S','course':'Infosys Springboard Summit 2024'})
        result=self.evaluate(secrets.token_bytes(32),reading)
        self.assertEqual((result['verdict'],result['rule']),('VERIFIED','infosys.match'))
        self.assertTrue(result['saved_to_db'])
        self.assertEqual(result['persisted_record']['platform'],'Infosys')
        self.assertEqual(self.db.certificates.count_documents({}),1)

    def test_infosys_credentials_do_not_share_the_verification_domain_as_record_id(self):
        ids=[]
        for code,course in [('a','First Course'),('b','Second Course')]:
            reading=self.reading(name='Asha Rao',course=course,cert_id='onwingspan',platform='Infosys')
            reading['extracted_fields']['printed_fields']={'name':'Asha Rao','course':course}
            check={'verified':True,'fields':{'name':'Asha Rao','course':course},'credential_id':code*64,'detail':'Valid signature'}
            with mock.patch('infosys.verify_credentials',return_value=check):
                result=self.evaluate(secrets.token_bytes(32),reading)
            self.assertEqual(result['verdict'],'VERIFIED')
            self.assertEqual(result['record_id'],'INFOSYS-'+code*64)
            ids.append(result['record_id'])
        self.assertNotEqual(*ids)
        self.assertEqual(self.db.certificates.count_documents({}),2)

    def test_old_success_without_course_comparison_is_rechecked_and_corrected(self):
        content=secrets.token_bytes(32)
        self.db.certificates.insert_one({'cert_id':'ABC12345','cert_hash':hashlib.sha256(content).hexdigest(),
            'certificate_type':'ThirdParty','platform':'Udemy','student_name':'Asha Rao',
            'course_name':'Sample preparation and data analysis','status':'VERIFIED','rule':'platform.match',
            'comparison':{'candidate_name':{'match':True},'course_title':{'match':None}}})
        with self.official():
            result=self.evaluate(content,self.reading(course='Cloud Services'))
            again=self.evaluate(content,self.reading(course='Cloud Services'))
        self.assertEqual((result['verdict'],result['rule']),('SUSPICIOUS','platform.course_mismatch'))
        self.assertEqual(again['verdict'],'SUSPICIOUS')
        self.assertEqual(self.db.certificates.count_documents({}),1)
        self.assertEqual(self.client.get('/api/verify/id/ABC12345').json()['verdict'],'SUSPICIOUS')
        self.assertEqual(self.client.post('/api/verify/hash',json={'hash':result['doc_hash']}).json()['verdict'],'SUSPICIOUS')

    def test_genuine_copy_does_not_make_old_altered_file_verified(self):
        altered=secrets.token_bytes(32);genuine=secrets.token_bytes(32)
        self.db.certificates.insert_one({'cert_id':'ABC12345','cert_hash':'0x'+hashlib.sha256(altered).hexdigest(),
            'certificate_type':'ThirdParty','platform':'Udemy','student_name':'Asha Rao','course_name':'Sample preparation and data analysis',
            'status':'VERIFIED','rule':'platform.match'})
        with self.official():
            bad=self.evaluate(altered,self.reading(course='Cloud Services'))
            good=self.evaluate(genuine,self.reading())
            bad_again=self.evaluate(altered,self.reading(course='Cloud Services'))
        self.assertEqual((bad['verdict'],good['verdict'],bad_again['verdict']),('SUSPICIOUS','VERIFIED','SUSPICIOUS'))
        self.assertNotEqual(good['record_id'],bad_again['record_id'])
        self.assertEqual(self.db.certificates.count_documents({}),2)
        for result in (good,bad_again):
            lookup=self.client.post('/api/verify/hash',json={'hash':result['doc_hash']}).json()
            self.assertEqual(lookup['verdict'],result['verdict'])

    def test_scan_qr_compares_uploaded_claims_not_just_badge_link(self):
        url='https://www.credly.com/badges/12345678-1234-1234-1234-123456789012'
        image=qrcode.make(url);content=io.BytesIO();image.save(content,format='PNG')
        reading=self.reading(course='Cyber Security',platform='Credly')
        reading['extracted_fields']['verification_url']=url
        with self.official(),mock.patch('decision_engine.extract_document',return_value=reading):
            response=self.client.post('/api/verify/scan-qr',files={'file':('certificate.png',content.getvalue(),'image/png')})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['verdict'],'SUSPICIOUS')
        self.assertEqual(response.json()['verification_scope'],'document')
        self.assertFalse(response.json()['comparison']['course_title']['match'])

    def test_unrecognized_qr_upload_is_saved(self):
        image=qrcode.make('WIFI:S:test;T:WPA;P:password;;')
        content=io.BytesIO();image.save(content,format='PNG')
        response=self.client.post('/api/verify/scan-qr',files={'file':('qr.png',content.getvalue(),'image/png')})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['verdict'],'UNVERIFIED')
        self.assertTrue(response.json()['saved_to_db'])
        self.assertEqual(self.db.certificates.count_documents({}),1)

    def test_empty_upload_is_rejected(self):
        result=self.client.post('/api/verify/evaluate',files={'file':('empty.png',b'')})
        self.assertEqual(result.status_code,400)
        self.assertEqual(self.db.certificates.count_documents({}),0)

    def test_fresh_upload_repeats_extraction_and_issuer_checks_without_duplicates(self):
        content = secrets.token_bytes(32)
        with self.official():
            first = self.evaluate(content, self.reading())
        self.assertEqual(first['verdict'], 'VERIFIED')
        with mock.patch('decision_engine.extract_document', return_value=self.reading()) as extraction, self.official() as issuer:
            cached = self.client.post('/api/verify/evaluate', files={'file': ('certificate.pdf', content)}, data={'force_recheck': 'false'})
            self.assertEqual(cached.status_code, 200, cached.text)
            self.assertEqual(cached.json()['verdict'], 'VERIFIED')
            extraction.assert_not_called()
            issuer.assert_not_called()
            fresh = self.client.post('/api/verify/evaluate', files={'file': ('certificate.pdf', content)}, data={'force_recheck': 'true'})
            self.assertEqual(fresh.status_code, 200, fresh.text)
            self.assertEqual(fresh.json()['verdict'], 'VERIFIED')
            self.assertTrue(extraction.called)
            self.assertTrue(issuer.called)
        self.assertEqual(self.db.certificates.count_documents({}), 1)
        self.assertEqual(fresh.json()['record_id'], first['record_id'])

    def test_conflicts_flag_different_claims_for_same_issuer_id_only(self):
        with self.official():
            genuine=self.evaluate(secrets.token_bytes(32),self.reading())
            copy=self.evaluate(secrets.token_bytes(32),self.reading())
            forged=self.evaluate(secrets.token_bytes(32),self.reading(name='Different Person'))
        alerts=self.client.get('/api/verify/conflicts').json()['alerts']
        self.assertEqual(len(alerts),1)
        self.assertEqual(alerts[0]['issuer_id'],'abc12345')
        self.assertEqual({d['doc_hash'] for d in alerts[0]['documents']}, {genuine['doc_hash'],copy['doc_hash'],forged['doc_hash']})
        self.assertEqual(self.db.certificates.count_documents({}),2)

    def test_background_job_saves_files_and_retries_only_errors(self):
        import pymupdf
        import verification_jobs
        with pymupdf.open() as pdf:
            pdf.new_page()
            content=pdf.tobytes()
        with mock.patch('verification_jobs.start_worker'):
            response=self.client.post('/api/verify/jobs',files=[('files',('a.pdf',content,'application/pdf')),('files',('b.pdf',content,'application/pdf'))])
        self.assertEqual(response.status_code,202,response.text)
        job=response.json(); self.assertEqual(len(job['files']),2)
        self.assertEqual(self.db.job_files.files.count_documents({}),2)
        failures=[RuntimeError('temporary outage'),{'verdict':'VERIFIED','record_id':'ABC12345','doc_hash':'0x123'}]
        with mock.patch('verification_jobs.VerificationDecisionEngine.evaluate_document',side_effect=failures) as check:
            verification_jobs.run_one(self.db,self.db.verification_jobs.find_one({'_id':job['id']}))
            verification_jobs.run_one(self.db,self.db.verification_jobs.find_one({'_id':job['id']}))
        self.assertEqual(check.call_count,2)
        saved=self.client.get('/api/verify/jobs/'+job['id']).json()
        self.assertEqual([item['status'] for item in saved['files']],['error','done'])
        retry=self.client.post('/api/verify/jobs/'+job['id']+'/retry')
        self.assertEqual(retry.status_code,200,retry.text)
        self.assertEqual([item['status'] for item in retry.json()['files']],['queued','done'])
        cancelled=self.client.post('/api/verify/jobs/'+job['id']+'/cancel').json()
        self.assertEqual([item['status'] for item in cancelled['files']],['cancelled','done'])
