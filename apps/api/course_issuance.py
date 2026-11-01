"""Issue an institution's course cohort using personalized Word certificates."""
import csv
import hashlib
import io
import json
import logging
import re
import threading
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import quoteattr

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from gridfs import GridFS
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from deps import get_db, require_roles
from issued_documents import MAX_DOCUMENT_BYTES, validate_document
from settings import settings

router = APIRouter()
TEMPLATE = Path(__file__).parent / 'templates/university-course-template.docx'
LOCK = threading.Lock()
NS = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
TOKENS = {'institution_name','department','student_name','student_id','course_name','course_code','cohort','course_start','completion_date','duration','grade','signatory_name','signatory_title','issue_date','cert_id','verification_url'}
REQUIRED = {'student_name', 'student_id', 'course_name', 'institution_name', 'cert_id', 'verification_url'}

class CourseRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    request_id: str = Field(pattern=r'^[a-zA-Z0-9-]{16,64}$')
    course_name: str = Field(min_length=1, max_length=200)
    course_code: str = Field(min_length=1, max_length=60)
    department: str = Field(min_length=1, max_length=120)
    cohort: str = Field(min_length=1, max_length=100)
    course_start: date
    completion_date: date
    issue_date: date
    duration: str = Field(min_length=1, max_length=60)
    signatory_name: str = Field(min_length=1, max_length=100)
    signatory_title: str = Field(min_length=1, max_length=100)
    roster: str = Field(min_length=1, max_length=100000)

    @field_validator('issue_date')
    @classmethod
    def valid_issue_date(cls, value):
        if value > date.today():
            raise ValueError('Issue date cannot be in the future.')
        return value


def parse_roster(text, course):
    from routes_certificate import IssueRequest
    reader = csv.DictReader(io.StringIO(text.lstrip('\ufeff')), strict=True)
    headers = reader.fieldnames or []
    if len(headers) != len(set(headers)) or not {'student_name','student_id'}.issubset(headers) or set(headers) - {'student_name','student_id','student_email','grade'}:
        raise HTTPException(422, 'CSV headers must be student_name,student_id,student_email,grade. Name and ID are required; email and grade are optional.')
    students, seen = [], set()
    try:
        parsed_rows = list(reader)
    except csv.Error:
        raise HTTPException(422, 'The CSV has malformed quotes or columns.') from None
    for line, row in enumerate(parsed_rows, 2):
        if not any(row.values()): continue
        if None in row or any(value is None for value in row.values()):
            raise HTTPException(422, f'CSV row {line}: check the number of columns and quote names containing commas.')
        try:
            student = IssueRequest(student_name=row.get('student_name',''), student_id=row.get('student_id',''),
                student_email=row.get('student_email',''), grade=row.get('grade',''), course_name=course.course_name,
                issue_date=course.issue_date.isoformat())
        except ValidationError as error:
            raise HTTPException(422, f'CSV row {line}: ' + '; '.join(item['msg'] for item in error.errors())) from None
        key = student.student_id.casefold()
        if key in seen: raise HTTPException(422, f'CSV row {line}: duplicate student ID {student.student_id}.')
        seen.add(key); students.append(student)
        if len(students) > 200: raise HTTPException(422, 'Issue up to 200 students per course batch.')
    if not students: raise HTTPException(422, 'Add at least one completing student.')
    return students


def template_tokens(content):
    found = set()
    with zipfile.ZipFile(io.BytesIO(content)) as source:
        for name in source.namelist():
            if re.fullmatch(r'word/(document|header\d+|footer\d+)\.xml', name):
                tree = ET.fromstring(source.read(name))
                for paragraph in tree.iter(NS+'p'):
                    text = ''.join(node.text or '' for node in paragraph.iter(NS+'t'))
                    found.update(re.findall(r'{{([a-z_]+)}}', text))
    return found


def personalize(content, values):
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(content)) as source, zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if re.fullmatch(r'word/(document|header\d+|footer\d+)\.xml', item.filename):
                namespaces = {}
                for _, pair in ET.iterparse(io.BytesIO(data), events=['start-ns']):
                    prefix, uri = pair
                    namespaces[prefix] = uri
                    if not re.fullmatch(r'ns\d+', prefix): ET.register_namespace(prefix, uri)
                tree = ET.fromstring(data)
                for paragraph in tree.iter(NS+'p'):
                    nodes = list(paragraph.iter(NS+'t'))
                    text = ''.join(node.text or '' for node in nodes)
                    for match in reversed(list(re.finditer(r'{{([a-z_]+)}}', text))):
                        replacement = str(values.get(match[1], ''))
                        offset = 0
                        first = True
                        for node in nodes:
                            original = node.text or ''
                            left, right = max(0, match.start()-offset), min(len(original), match.end()-offset)
                            if left < right:
                                node.text = original[:left] + (replacement if first else '') + original[right:]
                                node.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
                                first = False
                            offset += len(original)
                data = ET.tostring(tree, encoding='utf-8', xml_declaration=True)
                # Word's compatibility attributes can reference otherwise unused prefixes.
                root_tag = re.search(rb'<(?!\?)[^>]+>', data)
                if root_tag:
                    missing = []
                    for prefix, uri in namespaces.items():
                        attribute = 'xmlns'+(':'+prefix if prefix else '')
                        if not re.search(rb'\s'+re.escape(attribute.encode())+rb'=',root_tag[0]):
                            missing.append(' '+attribute+'='+quoteattr(uri))
                    if missing:
                        position = root_tag.end()-1
                        data = data[:position]+''.join(missing).encode()+data[position:]

            target.writestr(item, data)
    return output.getvalue()


def owned_batch(db, batch_id, user):
    batch = db.institution_course_batches.find_one({'_id':batch_id})
    if not batch or (user['role'] != 'admin' and batch['institution_id'] != user['user_id']):
        raise HTTPException(404, 'Course batch not found.')
    return batch


def public_batch(batch):
    return {key:value for key,value in batch.items() if key not in {'_id','fingerprint','request_id'}}


@router.get('/course-template')
def download_template():
    return Response(TEMPLATE.read_bytes(), media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        headers={'Content-Disposition':'attachment; filename="university-course-template.docx"'})


@router.get('/course-batches')
def list_batches(user=Depends(require_roles('institution','admin')), db=Depends(get_db)):
    query = {} if user['role']=='admin' else {'institution_id':user['user_id']}
    return {'batches': [public_batch(batch) for batch in db.institution_course_batches.find(query).sort('created_at',-1).limit(10)]}


@router.get('/course-batches/{batch_id}/documents')
def download_batch(batch_id: str, user=Depends(require_roles('institution','admin')), db=Depends(get_db)):
    batch = owned_batch(db, batch_id, user)
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        for student in batch['students']:
            if student.get('status') != 'Issued': continue
            cert = db.certificates.find_one({'cert_id':student['cert_id'], 'university_id':batch['institution_id']})
            if not cert or not cert.get('issued_document_id'): continue
            safe = re.sub(r'[^\w .-]', '_', student['student_name'])[:80]
            archive.writestr(f"{student['cert_id']}-{safe}.docx", GridFS(db,collection='uploaded_files').get(cert['issued_document_id']).read())
        manifest = io.StringIO(); writer = csv.writer(manifest)
        writer.writerow(['student_name','student_id','status','cert_id','error'])
        for student in batch['students']:
            writer.writerow([student['student_name'],student['student_id'],student['status'],student.get('cert_id',''),student.get('error','')])
        archive.writestr('issuance-results.csv',manifest.getvalue())
    return Response(output.getvalue(), media_type='application/zip',headers={'Content-Disposition':f'attachment; filename="course-{batch_id}.zip"'})


@router.post('/issue-course')
def issue_course(payload: str = Form(...), template: UploadFile = File(None), preview: bool = Form(False),
                 user=Depends(require_roles('institution','admin')), db=Depends(get_db)):
    from routes_certificate import create_issued_certificate, new_cert_id
    try:
        course = CourseRequest.model_validate_json(payload)
    except ValidationError as error:
        raise HTTPException(422, '; '.join('.'.join(map(str,item['loc']))+': '+item['msg'] for item in error.errors())) from None
    if not course.course_start <= course.completion_date <= course.issue_date:
        raise HTTPException(422,'Course start must be on or before completion, and completion on or before the issue date.')
    students = parse_roster(course.roster,course)
    content = template.file.read(MAX_DOCUMENT_BYTES+1) if template else TEMPLATE.read_bytes()
    filename = template.filename if template else TEMPLATE.name
    if not filename.lower().endswith('.docx'):
        raise HTTPException(422,'For course-group issuing, upload a Word DOCX template. Open a DOC file in Word and save it as DOCX first. Individual PDF/DOC originals remain available under single-student issuing.')
    validate_document(content, filename)
    if len(content)*len(students) > 100*1024*1024: raise HTTPException(413,'Reduce the template size or student count; combined documents must be under 100 MB.')
    tokens = template_tokens(content)
    if REQUIRED - tokens: raise HTTPException(422,'Template is missing placeholders: '+', '.join('{{'+key+'}}' for key in sorted(REQUIRED-tokens)))
    if tokens - TOKENS: raise HTTPException(422,'Unknown template placeholders: '+', '.join(sorted(tokens-TOKENS)))
    data = course.model_dump(mode='json'); data.pop('roster'); data.pop('request_id')
    rows = [student.model_dump() for student in students]
    if preview: return {'course':data,'students':rows,'total':len(rows),'template_filename':filename}
    fingerprint = hashlib.sha256(json.dumps({'course':data,'students':rows,'template':hashlib.sha256(content).hexdigest()},sort_keys=True).encode()).hexdigest()
    batch_id = hashlib.sha256((user['user_id']+':'+course.request_id).encode()).hexdigest()[:24]
    if not LOCK.acquire(blocking=False): raise HTTPException(409,'A course group is currently issuing. Wait for it to finish, then retry.')
    try:
        batch = db.institution_course_batches.find_one({'_id':batch_id})
        if batch and batch['fingerprint'] != fingerprint: raise HTTPException(409,'This request has different course details. Start a new course batch.')
        if not batch:
            batch = {'_id':batch_id,'batch_id':batch_id,'request_id':course.request_id,'institution_id':user['user_id'], 'institution_name':user.get('institution_name') or user.get('name'),
                'course':data,'fingerprint':fingerprint,'template_filename':filename,'created_at':datetime.now(timezone.utc),
                'students':[{**row,'status':'Pending'} for row in rows]}
            db.institution_course_batches.insert_one(batch)
        # Original template is retained once for this course, independently of personalized certificates.
        files = GridFS(db,collection='uploaded_files')
        if not files.exists('course-template:'+batch_id): files.put(content,_id='course-template:'+batch_id,filename=filename)
        for index, student in enumerate(students):
            row = batch['students'][index]
            existing = db.certificates.find_one({'course_batch_id':batch_id,'student_id':student.student_id})
            if existing:
                row.update(status='Issued',cert_id=existing['cert_id'],verification_url=f"{settings.verify_base_url}/verify/{existing['cert_id']}")
            elif row.get('status') != 'Issued':
                cert_id = row.get('cert_id') or new_cert_id(db,str(course.issue_date.year))
                row.update(cert_id=cert_id,status='Issuing'); row.pop('error',None)
                db.institution_course_batches.update_one({'_id':batch_id},{'$set':{'students':batch['students']}})
                try:
                    values = {**data,**student.model_dump(),'institution_name':batch['institution_name'],'cert_id':cert_id,'verification_url':f'{settings.verify_base_url}/verify/{cert_id}'}
                    values['grade'] = student.grade or 'Completed'
                    personalized = personalize(content,values)
                    metadata = validate_document(personalized,cert_id+'.docx')
                    result = create_issued_certificate(student,user,db,personalized,metadata,cert_id=cert_id,
                        extra_fields={'course_batch_id':batch_id, **{key:data[key] for key in ('course_code','department','cohort','course_start','completion_date','duration','signatory_name','signatory_title')}})
                    row.update(status='Issued',verification_url=result['verification_url']);row.pop('error',None)
                except Exception as error:
                    logging.getLogger(__name__).exception('Course certificate failed for batch %s row %s',batch_id,index)
                    row.update(status='Failed',error=error.detail if isinstance(error,HTTPException) else 'Issuing failed. Retry this course batch to resume.')
            db.institution_course_batches.update_one({'_id':batch_id},{'$set':{'students':batch['students']}})
        batch['issued_count'] = sum(row['status']=='Issued' for row in batch['students'])
        batch['status'] = 'Issued' if batch['issued_count']==len(students) else 'Partial'
        db.institution_course_batches.update_one({'_id':batch_id},{'$set':{'issued_count':batch['issued_count'],'status':batch['status']}})
        return public_batch(batch)
    finally:
        LOCK.release()


@router.post('/course-batches/{batch_id}/resume')
def resume_batch(batch_id: str, user=Depends(require_roles('institution','admin')), db=Depends(get_db)):
    batch = owned_batch(db,batch_id,user)
    # A batch retains its issuer identity even when an administrator resumes it.
    owner = {**user,'user_id':batch['institution_id'],'institution_name':batch['institution_name']}
    roster = io.StringIO(); writer = csv.writer(roster)
    writer.writerow(['student_name','student_id','student_email','grade'])
    for row in batch['students']:
        writer.writerow([row['student_name'],row['student_id'],row.get('student_email',''),row.get('grade','')])
    content = GridFS(db,collection='uploaded_files').get('course-template:'+batch_id).read()
    template = UploadFile(io.BytesIO(content),filename=batch['template_filename'])
    return issue_course(json.dumps({**batch['course'],'request_id':batch['request_id'],'roster':roster.getvalue()}),
                        template=template,preview=False,user=owner,db=db)
