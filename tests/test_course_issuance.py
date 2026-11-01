"""Course cohort validation, personal documents, owner scope and resumable issuing."""
import io
import json
import os
import secrets
import sys
import tempfile
import unittest
import zipfile
from datetime import date, timedelta
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit, urlunsplit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'apps/api'))
os.environ.setdefault('CHAIN_DIR',tempfile.mkdtemp(prefix='artportal-course-tests-'))
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from gridfs import GridFS
import deps
import routes_certificate
from main import app
from settings import settings
from auth import generate_token
from course_issuance import TEMPLATE, personalize, template_tokens


def headers(owner='course-college',role='institution'):
    return {'Authorization':'Bearer '+generate_token({'user_id':owner,'name':'Registrar','institution_name':'Course Test University','role':role,'email':owner+'@test.edu'})}

class CourseIssuanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        name='artportal_course_tests_'+secrets.token_hex(5)
        cls.connection=MongoClient(urlunsplit(urlsplit(settings.mongo_uri)._replace(path='/'+name)),serverSelectionTimeoutMS=2000)
        try:cls.connection.admin.command('ping')
        except PyMongoError:raise unittest.SkipTest('MongoDB required')
        cls.db=cls.connection.get_default_database();cls.client=TestClient(app)
        app.dependency_overrides[deps.get_db]=lambda:cls.db
        cls.addClassCleanup(app.dependency_overrides.pop,deps.get_db)
        cls.addClassCleanup(cls.connection.close);cls.addClassCleanup(cls.connection.drop_database,name)
        cls.db.certificates.create_index('issued_document_hash',unique=True,partialFilterExpression={'issued_document_hash':{'$type':'string'}})
    def setUp(self):
        for collection in self.db.list_collection_names():self.db[collection].delete_many({})
        self.payload={'request_id':secrets.token_hex(12),'course_name':'Advanced laboratory practice','course_code':'LAB-201','department':'Applied Sciences','cohort':'2026 Semester 2','course_start':str(date.today()-timedelta(days=30)),'completion_date':str(date.today()-timedelta(days=1)),'issue_date':str(date.today()),'duration':'30 hours','signatory_name':'Dr Test Registrar','signatory_title':'Controller of Examinations','roster':'student_name,student_id,student_email,grade\nAsha Rao,SCI001,asha@test.edu,A\nDev Shah,SCI002,,B\n'}
    def post(self,preview=False,template=None,auth=None):
        files={'template':('custom.docx',template)} if template else None
        return self.client.post('/api/certificate/issue-course',headers=auth or headers(),data={'payload':json.dumps(self.payload),'preview':str(preview).lower()},files=files)
    def test_preview_validates_without_issuing(self):
        res=self.post(True);self.assertEqual(res.status_code,200,res.text)
        self.assertEqual(res.json()['total'],2);self.assertEqual(self.db.certificates.count_documents({}),0)
        self.assertEqual(self.db.institution_course_batches.count_documents({}),0)
    def test_issue_personalizes_each_student_and_verifies_original(self):
        res=self.post();self.assertEqual(res.status_code,200,res.text);batch=res.json();self.assertEqual(batch['issued_count'],2)
        self.assertEqual(self.db.certificates.count_documents({}),2)
        for row in batch['students']:
            cert=self.db.certificates.find_one({'cert_id':row['cert_id']});self.assertEqual(cert['course_code'],'LAB-201')
            self.assertEqual(cert['university_id'],'course-college')
            content=GridFS(self.db,collection='uploaded_files').get(cert['issued_document_id']).read()
            self.assertFalse(template_tokens(content))
            with zipfile.ZipFile(io.BytesIO(content)) as doc:
                xml=doc.read('word/document.xml').decode()
            self.assertIn(row['student_name'],xml);self.assertIn(self.payload['course_name'],xml);self.assertIn(row['cert_id'],xml)
            self.assertNotIn('Dev Shah' if row['student_name']=='Asha Rao' else 'Asha Rao',xml)
            checked=self.client.post('/api/verify/evaluate',files={'file':('issued.docx',content)})
            self.assertEqual(checked.json()['verdict'],'VERIFIED',checked.text)
    def test_retry_does_not_issue_duplicates_and_changed_request_rejected(self):
        first=self.post();again=self.post();self.assertEqual(first.status_code,200,first.text)
        self.assertEqual(again.json()['batch_id'],first.json()['batch_id'])
        self.assertEqual(self.db.certificates.count_documents({}),2)
        self.payload['course_name']='Different course'
        self.assertEqual(self.post().status_code,409)
    def test_invalid_roster_and_dates_create_no_records(self):
        original=self.payload['roster'];self.payload['roster']=original+'Another Student,SCI001,,\n'
        self.assertEqual(self.post().status_code,422)
        self.payload['roster']='student_name,student_id\n"Broken name,001'
        self.assertEqual(self.post().status_code,422)
        self.payload['roster']=original;self.payload['completion_date']=str(date.today()+timedelta(days=2))
        self.assertEqual(self.post().status_code,422)
        self.assertEqual(self.db.certificates.count_documents({}),0)
    def test_templates_require_personal_identifiers_and_replace_split_runs(self):
        original=TEMPLATE.read_bytes();out=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(original)) as source,zipfile.ZipFile(out,'w') as dest:
            for name in source.namelist():
                value=source.read(name)
                if name=='word/document.xml':value=value.replace(b'{{student_name}}',b'{{student_</w:t></w:r><w:r><w:t>name}}')
                dest.writestr(name,value)
        custom=out.getvalue()
        self.assertIn('student_name',template_tokens(custom))
        rendered=personalize(custom,{'student_name':'A & B'})
        with zipfile.ZipFile(io.BytesIO(rendered)) as doc:self.assertIn(b'A &amp; B',doc.read('word/document.xml'))
        bad=personalize(original,{'student_name':'Fixed Person'})
        self.assertEqual(self.post(template=bad).status_code,422)
        self.assertEqual(self.db.certificates.count_documents({}),0)
    def test_partial_failure_resumes_without_reissuing_success(self):
        original=routes_certificate.issue_first_party;calls=[]
        def fail_second(**kwargs):
            calls.append(kwargs)
            if len(calls)==2:raise RuntimeError('temporary test chain outage')
            return original(**kwargs)
        with mock.patch('routes_certificate.issue_first_party',side_effect=fail_second):first=self.post()
        self.assertEqual(first.status_code,200,first.text);self.assertEqual(first.json()['status'],'Partial')
        self.assertEqual(first.json()['issued_count'],1)
        again=self.client.post('/api/certificate/course-batches/'+first.json()['batch_id']+'/resume',headers=headers());self.assertEqual(again.json()['issued_count'],2,again.text)
        self.assertEqual(self.db.certificates.count_documents({}),2)
        self.assertEqual(first.json()['students'][0]['cert_id'],again.json()['students'][0]['cert_id'])
    def test_zip_owner_scope_and_auth(self):
        self.assertEqual(self.post(auth=headers(role='student')).status_code,403)
        batch=self.post().json();url='/api/certificate/course-batches/'+batch['batch_id']+'/documents'
        self.assertEqual(self.client.get(url).status_code,401)
        self.assertEqual(self.client.get(url,headers=headers('different-college')).status_code,404)
        archive=self.client.get(url,headers=headers());self.assertEqual(archive.status_code,200)
        with zipfile.ZipFile(io.BytesIO(archive.content)) as contents:
            self.assertEqual(len(contents.namelist()),3);self.assertIn('issuance-results.csv',contents.namelist())
        self.assertEqual(self.client.get('/api/certificate/course-batches',headers=headers('different-college')).json()['batches'],[])
    def test_template_download_is_word_document(self):
        response=self.client.get('/api/certificate/course-template')
        self.assertEqual(response.status_code,200);self.assertTrue(zipfile.is_zipfile(io.BytesIO(response.content)))
