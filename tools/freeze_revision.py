"""Copy a completed tree-01 revision outside the case and public Git checkout."""
import argparse
import hashlib
import json
import stat
from pathlib import Path


FILES = ['tree.json','viewer-config.json','person-register.csv','relationship-register.csv',
         'claims-register.csv','artifact-register.csv','intake/review-queue.csv',
         'exports/tree-01-private-export-rev399-EXT-0003.json',
         'research/EXT-0003/revision-399-history.json','reports/EXT-0003.html',
         'viewer/index.html','viewer/build-manifest.json']


def sha(raw): return hashlib.sha256(raw).hexdigest()


def ordinary(path):
    for p in [path,*path.parents]:
        s=p.lstat()
        assert not stat.S_ISLNK(s.st_mode) and not getattr(s,'st_file_attributes',0)&1024,p
    assert path.is_file() and path.stat().st_nlink==1,path


def freeze(case, corrections, out):
    case, corrections, out=case.absolute(),corrections.absolute(),out.absolute()
    assert json.loads((case/'tree.json').read_text('utf-8-sig'))['tree_id']=='tree-01'
    assert not out.resolve().is_relative_to(case.resolve())
    assert not out.exists(), 'Use a fresh snapshot directory'
    for p in [out,*out.parents]:
        assert not (p/'.git').exists(), 'Private snapshots must stay outside Git checkouts'
    sources={rel:case/rel for rel in FILES};sources['user-layout-corrections.json']=corrections
    before={}
    for rel,p in sources.items():ordinary(p);before[rel]=sha(p.read_bytes())
    destination=out/'private-source';destination.mkdir(parents=True)
    manifest={}
    for rel,p in sources.items():
        raw=p.read_bytes();assert sha(raw)==before[rel], 'Source changed during freeze'
        target=destination/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        assert sha(target.read_bytes())==before[rel]
        manifest[rel]={'sha256':before[rel],'bytes':len(raw)}
    for rel,p in sources.items():assert sha(p.read_bytes())==before[rel], 'Source changed during freeze'
    (out/'source-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'tree_id':'tree-01','files':len(manifest),'byte_hashes_verified':True}))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--case-dir',type=Path,required=True)
    ap.add_argument('--corrections',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();freeze(a.case_dir,a.corrections,a.out)
