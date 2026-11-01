import os,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'apps/api'))
from semantic_extraction import grounded_fields,enhance

class SemanticExtractionTests(unittest.TestCase):
 def test_values_must_be_copied_from_document_not_invented(self):
  fields=grounded_fields({'name':'Someone Else','course':'Python Essentials 2'},'Maya Rao\nPython Essentials 1')
  self.assertEqual(fields,{})
 def test_unicode_and_wrapped_titles_are_grounded(self):
  fields=grounded_fields({'name':'Maya García','course':'Advanced Data Engineering'},'Maya García\nAdvanced\nData Engineering')
  self.assertEqual(fields,{'name':'Maya García','course':'Advanced Data Engineering'})
 def test_model_cannot_drop_title_qualifiers_to_match_another_course(self):
  fields=grounded_fields({'name':'Maya Rao','course':'Networking Basics'},'Maya Rao\nAdvanced Networking Basics')
  self.assertEqual(fields['course'],'Advanced Networking Basics')
 def test_unknown_layout_semantics_replaces_generic_skill_sentence(self):
  read={'engine':'rapidocr','platform':'Credly','extracted_fields':{'name':'Maya Rao','course':'Think algorithmically about programs','raw_text':'Maya Rao\nAwarded for Python Essentials 1\nSkills: Think algorithmically about programs'}}
  with patch('semantic_extraction.available',return_value=True),patch('semantic_extraction.understand',return_value={'grounded':True,'model':'local model','fields':{'name':'Maya Rao','course':'Python Essentials 1'}}) as model:
   result=enhance(read,b'image','irrelevant-filename.png')
  self.assertEqual(result['extracted_fields']['course'],'Python Essentials 1')
  self.assertNotIn('irrelevant-filename',model.call_args.args[0])
 def test_explicit_main_claim_is_preserved_over_badge_thumbnail(self):
  read={'engine':'rapidocr','platform':'Credly','extracted_fields':{'name':'Maya Rao','course':'Cyber Security','raw_text':'Maya Rao\nhas successfully achieved student level credential for completing the Cyber Security course.\nSmall badge: Networking Basics'}}
  with patch('semantic_extraction.understand',side_effect=AssertionError('Must preserve explicit claim')):
   result=enhance(read,b'image','Networking Basics.png')
  self.assertEqual(result['extracted_fields']['course'],'Cyber Security')
 def test_ambiguous_model_result_does_not_fill_from_old_generic_guess(self):
  read={'engine':'rapidocr','platform':'Unknown','extracted_fields':{'name':'Maya Rao','course':'Guessed Course','raw_text':'Maya Rao\nPossible subjects: Cloud Systems or Data Systems'}}
  with patch('semantic_extraction.available',return_value=True),patch('semantic_extraction.understand',return_value={'grounded':True,'fields':{}}):
   result=enhance(read,b'image','upload.png')
  self.assertIsNone(result['extracted_fields']['course'])
 def test_decoded_payload_is_not_evidence_for_printed_roles(self):
  read={'engine':'rapidocr','platform':'Unknown','extracted_fields':{'raw_text':'Payload: {"name":"Someone Else","course":"Expected Course"}\nActual Candidate\nActual Course'}}
  with patch('semantic_extraction.available',return_value=True),patch('semantic_extraction.understand',return_value={'grounded':True,'fields':{}}) as model:
   enhance(read,b'image','upload.png')
  self.assertNotIn('Someone Else',model.call_args.args[0])
  self.assertIn('Actual Candidate',model.call_args.args[0])
 def test_unavailable_model_preserves_existing_ocr(self):
  read={'engine':'rapidocr','platform':'Unknown','extracted_fields':{'name':'Maya Rao','raw_text':'Maya Rao'}}
  with patch('semantic_extraction.available',return_value=False):
   self.assertIs(enhance(read,b'image','upload.png'),read)

if __name__=='__main__':unittest.main()
