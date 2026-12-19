"""Build a static signed feed. Keep PRYVE_SIGNING_KEY off disk outside Actions."""
from pathlib import Path
from subprocess import check_output
import hashlib, os, time, base64, json, tempfile
import re
from urllib.parse import urlsplit, parse_qs

def youtube_id(link):
    u=urlsplit(link.strip())
    if u.scheme != 'https' or any(c.isspace() for c in link.strip()):
        raise ValueError("One HTTPS YouTube link per file")
    video=''
    if u.netloc.lower()=='youtu.be':
        video=u.path.strip('/')
    elif u.netloc.lower() in ('youtube.com','www.youtube.com','m.youtube.com','music.youtube.com'):
        if u.path=='/watch':
            video=parse_qs(u.query).get('v',[''])[0]
        elif re.fullmatch(r'/(shorts|embed|live)/[a-zA-Z0-9_-]{11}/?',u.path):
            video=u.path.strip('/').split('/')[-1]
    if not re.fullmatch('[a-zA-Z0-9_-]{11}',video):
        raise ValueError("Invalid YouTube URL")
    return video

now=int(time.time())*1000
out=Path('_site')
media=out/'media'
media.mkdir(parents=True,exist_ok=True)
items=[]
for kind in ['news','updates','events','dashvideo']:
    movie=kind in ('events','dashvideo')
    paths=list(Path(kind).glob('*.mp4' if movie else '*.txt'))
    if kind=='dashvideo': paths.extend(Path(kind).glob('*.txt'))
    for path in sorted(paths):
        if not path.is_file() or path.is_symlink(): continue
        stamp=int(check_output(['git','log','-1','--format=%ct','--',str(path)]))*1000
        ttl=172800000 if movie else 86400000
        if not now-ttl<stamp<=now: continue
        text=path.stem.replace('_',' ') if movie else ' '.join(path.read_text(encoding='utf-8-sig').split())
        if not text or len(text.encode('utf-16-le'))>360: raise ValueError(str(path))
        row=dict(kind=kind,text=text,start=stamp,end=stamp+ttl)
        if kind=='dashvideo' and path.suffix=='.txt':
            row['youtube']=youtube_id(path.read_text(encoding='utf-8-sig'))
        elif movie:
            if not 0<path.stat().st_size<=16*1024*1024: raise ValueError(str(path))
            video=path.read_bytes()
            row['sha256']=hashlib.sha256(video).hexdigest()
            (media/(row['sha256']+'.mp4')).write_bytes(video)
        items.append(row)
moment_paths=sorted(p for folder in Path('.').iterdir() if folder.is_dir() and not folder.is_symlink() and folder.name.lower() in ('moments','moment') for p in folder.iterdir() if p.suffix.lower() in ('.json','.txt'))
if not moment_paths: print("No Moments found. Use moments/launch.json or moments/topic.txt. Files ending .sample are ignored.")
for path in moment_paths:
    if not path.is_file() or path.is_symlink(): continue
    stamp=int(check_output(['git','log','-1','--format=%ct','--',str(path)]))*1000
    raw=path.read_text(encoding='utf-8-sig').strip()
    item=json.loads(raw) if path.suffix.lower()=='.json' or raw.startswith('{') else {'title':raw}
    ttl=int(item.get('minutes',30))*60000
    if not 60000<=ttl<=1800000: raise ValueError('minutes must be 1 to 30')
    if not now-ttl<stamp<=now:
        print(f"Skipped {path}: expired or future timestamp. Commit a new topic.")
        continue
    title=item.get('title',item.get('text','')).strip()
    question=item.get('question','').strip()
    choices=[x.strip() for x in item.get('choices',[])]
    if not 0<len(title.encode())<=160: raise ValueError('Check Moment title')
    if question or choices:
        if not 0<len(question.encode())<=140 or not 2<=len(choices)<=4 or len(set(v.casefold() for v in choices))!=len(choices) or any(not 0<len(x.encode())<=80 for x in choices): raise ValueError('Check poll options')
    items.append(dict(kind='moments',text=title,start=stamp,end=stamp+ttl,question=question,choices=choices))
print("PRYVE active Moments:",sum(r['kind']=='moments' for r in items))
items.sort(key=lambda r:r['start'],reverse=True)
if len(items)>32 or sum('sha256' in r or 'youtube' in r for r in items)>4: raise ValueError("Maximum 32 entries and 4 videos during 48 hours")
payload=json.dumps(dict(issued=now,items=items),ensure_ascii=False,separators=(',',':')).encode()
with tempfile.TemporaryDirectory() as d:
    key=Path(d)/'private.pem'
    key.write_text(os.environ.pop('PRYVE_SIGNING_KEY').strip()+'\n')
    sig=check_output(['openssl','dgst','-sha256','-sign',str(key)],input=payload)
def enc(b): return base64.b64encode(b).decode()
(out/'feed.json').write_text(json.dumps(dict(data=enc(payload),signature=enc(sig))))
(out/'index.html').write_text('<title>PRYVE Official</title>PRYVE Official')
