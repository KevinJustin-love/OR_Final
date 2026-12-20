"""Package the reviewable submission, excluding environments, caches and compiler intermediates."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import json,hashlib
ROOT=Path(__file__).resolve().parents[1]

def main():
    excluded={'.venv','__pycache__','.mpl-cache','.git','.DS_Store'}
    suffixes={'.aux','.fdb_latexmk','.fls','.log','.out','.toc','.pyc','.xdv'}
    paths=[p for p in ROOT.rglob('*') if p.is_file() and not any(x in excluded for x in p.relative_to(ROOT).parts)
           and p.suffix not in suffixes and p.name not in ('.env','llm_config.json','MANIFEST.sha256.json') and not p.name.startswith('dev_')]
    manifest={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
    (ROOT/'MANIFEST.sha256.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    target=ROOT.parent/'工业再生水分配_完成版.zip'
    with ZipFile(target,'w',ZIP_DEFLATED,compresslevel=6) as z:
        for p in paths+[ROOT/'MANIFEST.sha256.json']:z.write(p,'工业再生水分配/'+p.relative_to(ROOT).as_posix())
    print(target, f'{target.stat().st_size/1024/1024:.2f} MB',f'{len(paths)+1} files')
if __name__=='__main__':main()
