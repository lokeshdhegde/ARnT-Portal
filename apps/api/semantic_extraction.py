"""Grounded, local semantic extraction; never consults issuer data or the filename."""
import atexit,json,os,platform,re,select,subprocess,threading,unicodedata
from pathlib import Path
from settings import ROOT

MODEL_ID='Qwen/Qwen3-1.7B-MLX-4bit'
MODEL_DIR=ROOT/'var/models/certificate-extractor'
PYTHON=ROOT/'apps/api/.semantic-venv/bin/python'
_lock=threading.Lock()
_worker=None

def available():
 return (os.environ.get('CERTIFICATE_SEMANTIC_ENABLED','1')!='0' and platform.system()=='Darwin'
         and PYTHON.exists() and (MODEL_DIR/'model.safetensors').exists())

def normalized(text):
 return ' '.join(unicodedata.normalize('NFKC',text).split()).casefold()

def grounded_fields(fields,text):
 """Reject hallucinated expansions, official-record substitutions and excessive spans."""
 source=normalized(text)
 result={}
 for key in ('name','course'):
  value=fields.get(key)
  if isinstance(value,str):
   value=' '.join(value.split()).strip('" ')
   if 2<=len(value)<=500 and len(value.split())<=60 and normalized(value) in source:
    result[key]=value
 if result.get('course'):
  # Preserve the entire standalone title, including levels/qualifiers the model might omit.
  candidates=[]
  for line in text.splitlines():
   line=' '.join(line.split())
   if normalized(result['course']) not in normalized(line):continue
   title=re.sub(r'^(?:course(?: title)?|program(?: title)?|credential title|qualification|degree)\s*[:=-]\s*','',line,flags=re.I)
   if (len(title)<=500 and not re.search(r'\b(?:has|completed|completing|awarded|conferred|provided|studied|certifies|presented|issued|skills|recommended)\b|https?://',title,re.I)):
    candidates.append(title)
  unique={normalized(title):title for title in candidates}
  if len(unique)==1:result['course']=next(iter(unique.values()))
  elif len(unique)>1:result.pop('course')
 if result.get('name') and normalized(result['name'])==normalized(result.get('course','')):
  result.pop('name')
 return result

def stop_worker():
 global _worker
 if _worker:
  if _worker.poll() is None:
   _worker.terminate()
   try:_worker.wait(timeout=3)
   except subprocess.TimeoutExpired:_worker.kill();_worker.wait()
  for stream in (_worker.stdin,_worker.stdout):
   if stream:stream.close()
  _worker=None

atexit.register(stop_worker)

def understand(text):
 global _worker
 if not available():return {'available':False}
 if len(text)>24000:return {'available':True,'error':'Document exceeds semantic context limit; review required'}
 with _lock:
  try:
   if _worker is None or _worker.poll() is not None:
    stop_worker()
    _worker=subprocess.Popen([str(PYTHON),str(Path(__file__).with_name('semantic_worker.py')),str(MODEL_DIR)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,bufsize=1,env={**os.environ,'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1','TOKENIZERS_PARALLELISM':'false'})
   _worker.stdin.write(json.dumps({'text':text})+'\n');_worker.stdin.flush()
   ready,_,_=select.select([_worker.stdout],[],[],90)
   if not ready:raise TimeoutError('Local model timed out')
   response=json.loads(_worker.stdout.readline())
   if response.get('error'):raise RuntimeError(response['error'])
   fields=grounded_fields(response.get('fields',{}),text)
   return {'available':True,'model':MODEL_ID,'fields':fields,'grounded':True}
  except (OSError,ValueError,RuntimeError,TimeoutError) as error:
   stop_worker()
   return {'available':True,'model':MODEL_ID,'error':str(error)}

def enhance(read,file_bytes,filename):
 """Keep explicit layout claims; use semantics for otherwise unstructured pages."""
 from platform_layouts import parse_layout
 from ocr_engine import OCRExtractionEngine
 fields=read.get('extracted_fields',{})
 source=fields.get('raw_text','')
 if not source.strip():return read
 structured=parse_layout(read.get('platform',''),source)
 if structured.get('name') and structured.get('course'):
  return read
 if not available():return read
 if file_bytes.startswith(b'%PDF') and 'Rendered page OCR:' not in source:
  import pymupdf
  rendered=[]
  with pymupdf.open(stream=file_bytes,filetype='pdf') as document:
   for page in document:
    zoom=min(200/72,3500/max(page.rect.width,page.rect.height))
    rendered.append(OCRExtractionEngine.ocr_image_text(page.get_pixmap(matrix=pymupdf.Matrix(zoom,zoom)).tobytes('png'),read['engine']))
  source+='\nRendered page OCR:\n'+'\n'.join(rendered)
 text=source.split('Rendered page OCR:',1)[-1].strip()
 text='\n'.join(line for line in text.splitlines() if not re.match(r'^\s*(?:Certificate Verification URL|Payload)\s*:',line,re.I))
 result=understand(text)
 fields['semantic_extraction']={key:value for key,value in result.items() if key!='fields'}
 if result.get('grounded'):
  # Missing/ambiguous roles stay empty; the issuer check cannot verify them.
  for key in ('name','course'):fields[key]=structured.get(key) or result['fields'].get(key)
 if result.get('grounded'):
  fields['semantic_extraction']['role_sources']={key:('explicit-layout' if structured.get(key) else 'local-model') for key in ('name','course') if fields.get(key)}
 fields['raw_text']=source
 return read
