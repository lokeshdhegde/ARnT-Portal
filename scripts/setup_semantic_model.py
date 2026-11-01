"""Install the optional local semantic reader on Apple Silicon; downloads weights, never documents."""
from pathlib import Path
import platform,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
MODEL='Qwen/Qwen3-1.7B-MLX-4bit'
REVISION='21457c6f51ed54a7c16e988c0844db973815c137'
if platform.system()!='Darwin' or platform.machine()!='arm64':
 raise SystemExit('This local model runtime requires Apple Silicon. RapidOCR/Tesseract remain available.')
python=ROOT/'apps/api/.semantic-venv/bin/python'
if not python.exists():subprocess.run(['uv','venv',str(python.parents[1]),'--python','3.12'],check=True)
subprocess.run(['uv','pip','install','--python',str(python),'mlx-lm==0.32.2'],check=True)
subprocess.run([str(python),'-c','from huggingface_hub import snapshot_download; import sys; snapshot_download(sys.argv[1],revision=sys.argv[2],local_dir=sys.argv[3],allow_patterns=["*.json","*.safetensors","*.jinja","*.txt"])',MODEL,REVISION,str(ROOT/'var/models/certificate-extractor')],check=True)
print('Local semantic extraction installed. Restart the API to use it.')
