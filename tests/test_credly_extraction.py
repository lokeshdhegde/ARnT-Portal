import sys,unittest
from pathlib import Path
from unittest.mock import patch,Mock
import pymupdf
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'apps/api'))
from platform_layouts import parse_layout
from ocr_engine import OCRExtractionEngine
from official_records import credly,link_target

class CredlyExtractionTests(unittest.TestCase):
 def test_completion_and_requirements_layouts_with_wrapped_titles(self):
  for anchor in ('Certificate of Completion for','Has successfully satisfied the requirements for:'):
   text='Provider Logo\nMaya García\n'+anchor+'\nCloud Operations\nand Security\nIssued on: May 1, 2026\nIssued by: Example Academy\nhttps://www.credly.com/go/Test1234'
   fields=parse_layout('Credly',text)
   self.assertEqual((fields['name'],fields['course']),('Maya García','Cloud Operations and Security'))
 def test_hours_and_footer_are_not_part_of_course(self):
  fields=parse_layout('Credly','Ravi Kumar\nCertificate of Completion for\nCloud Basics\nCourse hours completed\n20 hours\nIssued on\n03/04/2026\nDigital badge\nhttps://www.credly.com/go/Example12')
  self.assertEqual((fields['name'],fields['course']),('Ravi Kumar','Cloud Basics'))
 def test_no_anchor_does_not_guess_a_recipient_from_logo(self):
  self.assertNotIn('name',parse_layout('Credly','Example Academy\nCloud Basics\nIssued by: A Teacher'))
 def test_partial_text_layer_triggers_rendered_ocr(self):
  with pymupdf.open() as doc:
   doc.new_page().insert_text((50,100),'Maya Rao\nCloud Basics\nhttps://www.credly.com/go/Example12')
   content=doc.tobytes()
  with patch.object(OCRExtractionEngine,'ocr_image_text',return_value='Maya Rao\nCertificate of Completion for\nCloud Basics\nIssued on\nMay 1, 2026') as reader:
   fields=OCRExtractionEngine.process_certificate(content,'mixed.pdf')['extracted_fields']
  self.assertEqual((fields['name'],fields['course']),('Maya Rao','Cloud Basics'))
  self.assertTrue(fields['rendered_page_ocr']);reader.assert_called_once()
  self.assertNotIn('Certificate of Completion for',fields['exact_text'])
 def test_complete_native_layout_does_not_need_rendered_ocr(self):
  with pymupdf.open() as doc:
   doc.new_page().insert_text((50,100),'Maya Rao\nCertificate of Completion for\nCloud Basics\nIssued on\nMay 1, 2026\nhttps://www.credly.com/go/Example12')
   content=doc.tobytes()
  with patch.object(OCRExtractionEngine,'ocr_image_text',side_effect=AssertionError('Unneeded OCR')):
   fields=OCRExtractionEngine.process_certificate(content,'native.pdf')['extracted_fields']
  self.assertEqual(fields['name'],'Maya Rao')
 def test_shortlink_is_recognized_without_network(self):
  self.assertEqual(link_target('https://www.credly.com/go/CaseSensitive9'),('Credly','go/CaseSensitive9'))
  self.assertEqual(link_target('https://credly.com.evil.test/go/CaseSensitive9'),(None,None))
 def test_shortlink_resolves_to_canonical_badge_not_print_id(self):
  uuid='12345678-1234-1234-1234-123456789abc'
  redirect=Mock(status_code=302,headers={'Location':'/badges/'+uuid+'/print'})
  page=Mock(status_code=200,ok=True,text='<meta property="og:title" content="Cloud Basics was issued by Example Academy to Maya Rao.">')
  with patch('official_records.requests.get',side_effect=[redirect,page]) as get:
   result=credly('go/Example12','rapidocr')
  self.assertEqual((result['status'],result['student_name'],result['course_name']),('FOUND','Maya Rao','Cloud Basics'))
  self.assertEqual(result['cert_id'],uuid)
  self.assertFalse(get.call_args_list[0].kwargs['allow_redirects'])
 def test_shortlink_does_not_follow_other_hosts(self):
  redirect=Mock(status_code=302,headers={'Location':'http://127.0.0.1/private'})
  with patch('official_records.requests.get',return_value=redirect) as get:
   result=credly('go/Example12','rapidocr')
  self.assertEqual(result['status'],'UNREACHABLE');self.assertEqual(get.call_count,1)

if __name__=='__main__': unittest.main()
