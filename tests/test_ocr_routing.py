"""Legacy Coursera layout, rotated PDF coordinates, and automatic local OCR retry."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import pymupdf
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'apps/api'))
from extraction import extract_document
from ocr_engine import OCRExtractionEngine
from platform_layouts import parse_layout

class LocalOcrRoutingTests(unittest.TestCase):
    def test_legacy_numeric_date_course_layout(self):
        fields = parse_layout('Coursera', '01/19/2015\nSevil Sonmez\nModel Thinking\na 10 week online non-credit course authorized by University of Michigan\nhas successfully completed\nVerify at coursera.org/verify/5WMSWF7UU9')
        self.assertEqual((fields['name'],fields['course']),('Sevil Sonmez','Model Thinking'))

    def test_ocr_damaged_old_coursera_description(self):
        fields=parse_layout('Coursera', '01/19/2015\nSevil Sonmez\nhas successfully completed\nModel Thinking\ncoursera\na 1o week onlinenon-credit course authorized by University of Michigan\nthrough Coursera')
        self.assertEqual((fields['name'],fields['course']),('Sevil Sonmez','Model Thinking'))

    def test_rotated_line_positions(self):
        with pymupdf.open() as doc:
            page=doc.new_page(width=612,height=792)
            page.insert_text((370,80),'Asha Rao',rotate=270)
            page.insert_text((345,80),'has successfully completed',rotate=270)
            page.set_rotation(270)
            data=doc.tobytes()
        lines=OCRExtractionEngine.pdf_lines(data)
        name=next(line for line in lines if line[4]=='Asha Rao')
        anchor=next(line for line in lines if line[4]=='has successfully completed')
        self.assertLess(name[1],anchor[1])

    def test_incomplete_primary_retries_other_local_reader(self):
        def process(data, filename, reader):
            return {'has_raw_text':True,'platform':'Coursera','extracted_fields':{'name':'Asha Rao' if reader=='tesseract' else None,'course':'Model Thinking','cert_id':'ABC12345'}}
        with patch('extraction.engine_available',return_value=True), patch.object(OCRExtractionEngine,'process_certificate',side_effect=process) as mock:
            result=extract_document('rapidocr',b'image','certificate.png')
        self.assertEqual(result['engine'],'tesseract')
        self.assertEqual(result['readers_used'],['rapidocr','tesseract'])
        self.assertEqual(mock.call_count,2)

    def test_complete_reading_does_not_replace_fields(self):
        reading={'has_raw_text':True,'platform':'Coursera','extracted_fields':{'name':'Asha Rao','course':'Model Thinking','cert_id':'ABC12345'}}
        with patch('extraction.engine_available',return_value=True),patch.object(OCRExtractionEngine,'process_certificate',return_value=reading) as mock:
            result=extract_document('rapidocr',b'image','certificate.png')
        self.assertEqual(result['extracted_fields']['name'],'Asha Rao')
        self.assertEqual(mock.call_count,1)
