"""Build a static signed feed. Keep PRYVE_SIGNING_KEY off disk outside Actions."""
from pathlib import Path
from subprocess import check_output
import hashlib, os, time, base64, json, tempfile
now=int(time.time())*1000
out=Path('_site')
media=out/'media'
media.mkdir(parents=True,exist_ok=True)
items=[]
for kind in ['news','updates','events','dashvideo']:
    movie=kind in ('events','dashvideo')
    for path in Path(kind).glob('*.mp4' if movie else '*.txt'):
        if not path.is_file() or path.is_symlink(): continue
        stamp=int(check_output(['git','log','-1','--format=%ct','--',str(path)]))*1000
        if not now-172800000<stamp<=now: continue
        text=path.stem.replace('_',' ') if movie else ' '.join(path.read_text(encoding='utf-8-sig').split())
        if not text or len(text.encode('utf-16-le'))>360: raise ValueError(str(path))
        row=dict(kind=kind,text=text,start=stamp,end=stamp+172800000)
        if movie:
            if not 0<path.stat().st_size<=16*1024*1024: raise ValueError(str(path))
            video=path.read_bytes()
            row['sha256']=hashlib.sha256(video).hexdigest()
            (media/(row['sha256']+'.mp4')).write_bytes(video)
        items.append(row)
items.sort(key=lambda r:r['start'],reverse=True)
if len(items)>32 or sum('sha256' in r for r in items)>4: raise ValueError("Maximum 32 entries and 4 videos during 48 hours")
payload=json.dumps(dict(issued=now,items=items),ensure_ascii=False,separators=(',',':')).encode()
with tempfile.TemporaryDirectory() as d:
    key=Path(d)/'private.pem'
    key.write_text(os.environ.pop('PRYVE_SIGNING_KEY').strip()+'\n')
    sig=check_output(['openssl','dgst','-sha256','-sign',str(key)],input=payload)
def enc(b): return base64.b64encode(b).decode()
(out/'feed.json').write_text(json.dumps(dict(data=enc(payload),signature=enc(sig))))
(out/'index.html').write_text('<title>PRYVE Official</title>PRYVE Official')
