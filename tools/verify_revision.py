"""Check family projection, evidence preservation, layout and public redaction."""
import argparse
import json
import re
from pathlib import Path
from update_revision import DATA_RE, read, sha, check_sources
from verify_site import verify
from family_presentation import public_card_fields


def check(root, snapshot, policy_path):
    root=root.resolve();snapshot=snapshot.resolve();policy=read(policy_path)
    export=read(snapshot/'exports/tree-01-private-export-rev399-EXT-0003.json')
    history=read(snapshot/'research/EXT-0003/revision-399-history.json')
    check_sources(snapshot,export,history,read(snapshot/'user-layout-corrections.json'))
    verify(root,policy=policy_path)
    page=(root/'tree-01/index.html').read_text('utf-8')
    d=json.loads(re.search(DATA_RE,page,re.S)[1]);working=d['working'];layout=working['layout']
    assert len(d['people'])==92 and len(d['relationships'])==107
    assert len(layout['nodes'])==70 and len(working['edges'])==98
    assert sum(len(e['source_rows']) for e in working['edges'])==100
    assert sum(not c['visible'] for c in working['cards'].values())==8
    for table,key in [('people','person_id'),('relationships','relationship_id'),('claims','claim_id'),('artifacts','artifact_id'),('questions','issue_id')]:
        assert [r[key] for r in d[table]]==[r[key] for r in export[table]],table
    for new,old in zip(d['claims'],export['claims']):
        assert all(new[k]==old[k] for k in ('claim_id','claim_type','subject_person_ids','artifact_ids','contradicting_artifact_ids','status','confidence'))
    for new,old in zip(d['relationships'],export['relationships']):
        assert all(new[k]==v for k,v in old.items() if k!='rationale')
    public=set(policy['public_person_ids'])
    source_people={p['person_id']:p for p in export['people']}
    assert all(not p.get('_public_redacted') for p in d['people'])
    for person in d['people']:
        if person['person_id'] not in public:
            fields=public_card_fields(source_people[person['person_id']],history['name_annotations'])
            assert all(person.get(key)==value for key,value in fields.items())
            assert person.get('_card_fields_only') and not person.get('notes')
    assert all(p['preferred_label'] and p['preferred_label']!='Родственник · сведения скрыты' for p in d['people'])
    assert set(e['relationship_id'] for e in working['edges'])=={
        rid for section in layout['branches']['routes'] for rid in section['relIds']}
    assert not any(k in d for k in ('family_review','private_import','research_snapshot','source_case_directory'))
    assert d['files']==[]
    # New source descriptions are included; new scans and original files are not.
    for a in d['artifacts']:
        if int(a['artifact_id'][2:])>=74:
            assert not a['_view']['previews'] and not a['_view'].get('original')
        assert 'source_url_or_path' not in a and 'sha256' not in a
    nodes=layout['nodes'];edge_keys=set();members={m:i for i,c in working['cards'].items() for m in c['members']}
    rawrels={r['relationship_id']:r for r in d['relationships']}
    for e in working['edges']:
        a,b=e['person_a_id'],e['person_b_id']
        key=(e['relationship_type'],*(sorted((a,b)) if e['relationship_type'] in ('spouse','sibling') else (a,b)))
        assert key not in edge_keys;edge_keys.add(key)
        if e['relationship_type']=='parent-child':assert nodes[a]['y']+nodes[a]['h']<nodes[b]['y']
        for rid in e['source_rows']:
            r=rawrels[rid];aa,bb=members[r['person_a_id']],members[r['person_b_id']]
            assert (aa,bb)==(a,b) or (e['relationship_type'] in ('spouse','sibling') and (aa,bb)==(b,a))
        points=layout['routes'][e['relationship_id']]['points']
        for p,q in zip(points,points[1:]):
            assert p[0]==q[0] or p[1]==q[1]
            for pid,n in nodes.items():
                if pid in (a,b):continue
                l,t,rr,bb=n['x'],n['y'],n['x']+n['w'],n['y']+n['h']
                hit=(l+.01<p[0]<rr-.01 and max(min(p[1],q[1]),t+.01)<min(max(p[1],q[1]),bb-.01)) if p[0]==q[0] else (t+.01<p[1]<bb-.01 and max(min(p[0],q[0]),l+.01)<min(max(p[0],q[0]),rr-.01))
                assert not hit,(e['relationship_id'],pid)
    for i,x in enumerate(nodes.values()):
        for y in list(nodes.values())[i+1:]:assert x['x']+x['w']<=y['x'] or y['x']+y['w']<=x['x'] or x['y']+x['h']<=y['y'] or y['y']+y['h']<=x['y']
    for pid,x in layout['manual_x'].items():assert abs(nodes[pid]['x']-x*layout['editor_unit_scale'])<.001
    cs={c['claim_id']:c for c in d['claims']}
    assert cs['C-0283']['status']=='single-source' and 'Мохровка' in cs['C-0283']['claim_text']
    assert cs['C-0284']['status']=='hypothesis' and 'высокой вероятностью' in cs['C-0284']['claim_text']
    assert '637/2/2451' in cs['C-0285']['claim_text'] and cs['C-0285']['claim_type']=='catalog-lead'
    assert '2841' in cs['C-0286']['claim_text'] and cs['C-0286']['claim_type']=='catalog-lead'
    assert 'Анна Петровна' in cs['C-0124']['claim_text'] and cs['C-0124']['status']=='single-source'
    for rid in ('R-0095','R-0098','R-0099','R-0106'):assert rawrels[rid]['status']=='hypothesis'
    duplicate_groups=[e['source_rows'] for e in working['edges'] if len(e['source_rows'])>1]
    assert duplicate_groups==[['R-0048','R-0100'],['R-0099','R-0106']]
    result={'passed':True,'family_cards':70,'distinct_edges':98,'raw_people':92,'raw_relation_rows':107,'active_relation_rows':100,'manual_horizontal_anchors':len(layout['manual_x']),'all_parent_edges_downward':True,'card_overlaps':0,'routes_through_other_cards':0,'new_media_files':0,'private_fields_checked':True}
    (snapshot.parent/'verification-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--site',type=Path,required=True)
    ap.add_argument('--snapshot',type=Path,required=True);ap.add_argument('--policy',type=Path,required=True)
    a=ap.parse_args();check(a.site,a.snapshot,a.policy)
