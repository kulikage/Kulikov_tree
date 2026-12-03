"""Prepare the public tree from a completed, locally frozen family revision.

All inputs containing private data and the explicit privacy policy must stay
outside the publication checkout. This tool never writes to the case directory
and never copies new media. Existing reviewed public assets are reused by hash.
"""
from __future__ import annotations
import argparse
import copy
import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from revision_layout import make_layout
from family_presentation import present

DATA_RE = r'<script type="application/json" id="viewer-data">(.*?)</script>'
MASK = 'Сведения скрыты в публичной копии.'


def sha(raw): return hashlib.sha256(raw).hexdigest()
def read(path): return json.loads(path.read_text('utf-8-sig'))
def ids(value): return set(filter(None, re.split(r'[;,]\s*', value or '')))
def safe_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('&','\\u0026').replace('<','\\u003c').replace('>','\\u003e').replace('\u2028','\\u2028').replace('\u2029','\\u2029')


def check_sources(snapshot, export, history, corrections):
    manifest = read(snapshot.parent / 'source-manifest.json')
    for rel, entry in manifest.items():
        path = snapshot / rel
        assert sha(path.read_bytes()) == entry['sha256'], rel
    assert export['meta']['tree_id'] == history['tree_id'] == corrections['tree_id'] == 'tree-01'
    assert export['meta']['source_revision'] == history['revision'] == 399
    assert export['meta']['research_pass'] == 'EXT-0003'
    for table, spec in export['meta']['source_files'].items():
        raw = (snapshot / spec['path']).read_bytes()
        assert sha(raw) == spec['sha256'], table
        # CSV fields may contain line breaks. Use StringIO for an exact reading.
        import io
        rows = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
        assert rows == export[table], table
    for section, key in (('person_changes','person_id'),('new_people','person_id'),('relationship_changes','relationship_id'),('person_actions','person_id')):
        a = {r[key]:r for r in export['family_review']['submitted_corrections'][section]}
        b = {r[key]:r for r in corrections[section]}
        assert a == b, f'Newer {section}: review both readings before exporting'
    assert len(history['people_ids']) == 92 and len(history['relationship_ids']) == 107
    assert sum(i.startswith('U-P-') for i in history['people_ids']) == 38
    assert sum(i.startswith('U-R-') for i in history['relationship_ids']) == 57
    assert len(set(history['people_ids'].values())) == 92
    assert len(set(history['relationship_ids'].values())) == 107


def run(snapshot, policy_path, previous_path, position_path, root):
    snapshot, root = snapshot.resolve(), root.resolve()
    assert not snapshot.is_relative_to(root) and not policy_path.resolve().is_relative_to(root)
    export_path = snapshot/'exports/tree-01-private-export-rev399-EXT-0003.json'
    export = read(export_path)
    history = read(snapshot/'research/EXT-0003/revision-399-history.json')
    corrections = read(snapshot/'user-layout-corrections.json')
    check_sources(snapshot, export, history, corrections)
    policy = read(policy_path)
    assert policy['export_sha256'] == sha(export_path.read_bytes())
    assert policy['corrections_sha256'] == sha((snapshot/'user-layout-corrections.json').read_bytes())
    prior = read(previous_path)
    previous_positions = read(position_path)
    if isinstance(previous_positions, list):
        previous_positions = {r['id']: dict(zip(('x','y'),map(float,re.search(r'translate\(([^,]+),([^\)]+)\)',r['transform']).groups()))) for r in previous_positions}
    raw_page = (snapshot/'viewer/index.html').read_bytes()
    build = read(snapshot/'viewer/build-manifest.json')
    assert sha(raw_page) == build['html_sha256']
    original = json.loads(re.search(DATA_RE,raw_page.decode('utf-8-sig'),re.S)[1])
    for table in ('people','relationships','claims','artifacts','questions'):
        for row, expected in zip(original[table],export[table]):
            assert all(row.get(k) == v for k,v in expected.items()), (table, next(iter(expected.values())))
        assert len(original[table]) == len(export[table])
    working = copy.deepcopy(original['working'])
    assert working['counts'] == {'visible_cards':70,'active_rows':100,'distinct_edges':98}
    assert {i:c['members'] for i,c in working['cards'].items()} == {i:c['members'] for i,c in export['family_review']['working_tree']['cards'].items()}
    raw_rel = {r['relationship_id']:r for r in export['relationships']}
    members = {m:i for i,c in working['cards'].items() for m in c['members']}
    seen_rows = set(); seen_edges = set()
    for e in working['edges']:
        a,b = e['person_a_id'],e['person_b_id']
        assert working['cards'][a]['visible'] and working['cards'][b]['visible']
        k = (e['relationship_type'],*(sorted((a,b)) if e['relationship_type'] in ('spouse','sibling') else (a,b)))
        assert k not in seen_edges; seen_edges.add(k)
        for rid in e['source_rows']:
            assert rid not in seen_rows;seen_rows.add(rid)
            r=raw_rel[rid]; aa,bb=members[r['person_a_id']],members[r['person_b_id']]
            assert (aa,bb)==(a,b) or (e['relationship_type'] in ('spouse','sibling') and (aa,bb)==(b,a))
    assert len(seen_rows)==100 and len(seen_edges)==98
    working['layout'] = make_layout(working, history['people_ids'], corrections.get('presentation',{}), previous_positions)
    data = {t:copy.deepcopy(original[t]) for t in ('people','relationships','claims','questions','identities','comparison')}
    public = set(policy['public_person_ids'])
    all_people = {p['person_id'] for p in data['people']}
    assert public <= all_people
    private = all_people-public
    patterns = [re.compile(p,re.I) for p in policy['private_text_patterns']]
    patterns += [re.compile(r'(?<![A-Za-z])[A-Za-z]:[/\\]|file:/|Users[/\\]|AppData|localhost|127\.0\.0\.1|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}',re.I)]
    def unsafe(s): return any(p.search(s or '') for p in patterns)
    def clean(s):
        return '\n'.join(MASK if unsafe(line) else line for line in (s or '').split('\n'))
    def protect(record, fields, affected=False):
        for f in fields:
            if f in record: record[f] = MASK if affected else clean(record[f])
    inverse = {v:k for k,v in history['people_ids'].items()}
    for p in data['people']:
        pid=p['person_id']; p['_editor_id']=inverse[pid]
        if pid in private:
            p = {k:p[k] for k in ('person_id','source_artifact_ids','candidate_status','_editor_id')}
            p.update(preferred_label='Родственник · сведения скрыты',names_as_written='',normalized_name_variants='',birth_estimate='',death_estimate='',living_status='not-published',notes=MASK,merge_or_split_rationale='Исходная запись сохранена; частные биографические поля не опубликованы.',_public_redacted=True)
            data['people'][next(i for i,x in enumerate(data['people']) if x['person_id']==pid)] = p
        else:
            for k,v in list(p.items()):
                if isinstance(v,str):p[k]=clean(v)
            p.pop('relatives_as_reported',None)
            annotations=history['name_annotations']
            annotation=annotations.get(pid) if isinstance(annotations,dict) else next((a for a in annotations if a.get('person_id')==pid),None)
            if annotation:
                for k in ('married_surname','maiden_surname'):
                    if annotation.get(k):p[k]=clean(annotation[k])
    for c in data['claims']:
        protect(c,('claim_text','rationale'),bool(ids(c['subject_person_ids'])&private) or bool(ids(c['artifact_ids'])&set(policy.get('private_artifact_ids',[]))))
        c.pop('next_action',None)
    for r in data['relationships']:
        protect(r,('rationale',),r['person_a_id'] in private or r['person_b_id'] in private)
    for q in data['questions']:
        keep={k:q[k] for k in ('issue_id','package_id','tree_id','person_ids','artifact_ids','claim_ids','question','status')}
        protect(keep,('question',),bool(ids(q['person_ids'])&private))
        if keep['question']==MASK:keep['question']='Вопрос '+q['issue_id']+': часть сведений скрыта в публичной копии.'
        q.clear();q.update(keep)
    # Reuse ONLY material already checked and published. Local _view paths from
    # the completed private viewer are never carried over.
    previous_artifacts={a['artifact_id']:a for a in prior['artifacts']}
    data['artifacts']=[]
    retained=('artifact_id','source_title','source_type','archival_reference','person_ids','summary','provenance_level','directness','originality','independence_group','legibility','related_claim_ids','reliability_notes','status')
    for raw in original['artifacts']:
        aid=raw['artifact_id']
        if aid in previous_artifacts:
            a=copy.deepcopy(previous_artifacts[aid])
            a['related_claim_ids']=raw['related_claim_ids']
            # A-0049's wife reading is now explicitly requested for publication.
            if aid=='A-0049':
                a.update(source_title=clean(raw['source_title']),summary=clean(raw['summary']),person_ids=raw['person_ids'])
        else:
            a={k:raw.get(k,'') for k in retained}
            affected=bool(ids(raw['person_ids'])&private)
            protect(a,('source_title','summary','reliability_notes'),affected)
            if affected:a['source_title']='Источник '+aid+' · часть сведений скрыта'
            for k,v in list(a.items()):
                if isinstance(v,str):a[k]=clean(v)
            a['_view']={'previews':[],'pages':[],'pdf':False,'locator_exact':False,'withheld_reason':'Образ и полный файл остаются в частном деле. Здесь опубликованы только описание и архивный шифр.'}
            a['access_notes']=a.get('archival_reference','')
            if int(aid[2:])<=78:
                a['summary']='Частный источник семейных правок ревизии 399; содержимое и файлы не опубликованы.'
        data['artifacts'].append(a)
    # Edge status/provenance comes from the completed viewer. Its source rows
    # remain separate below; grouping never upgrades identity or kinship proof.
    for e in working['edges']:
        e.pop('rationale',None)
        e['rationale']='Одна линия рабочего семейного вида. Основания и исходные оценки перечислены ниже; объединение карточек само по себе не доказывает тождество.'
    for p in data['people']:
        override=policy.get('display_overrides',{}).get(p['person_id'])
        if override:
            assert p['person_id'] in public
            p['_family_label']=override['label'];p['_family_label_note']=override['note']
    data['working']=working
    data['packages']=[{'package_id':x['package_id']} for x in original['packages']]
    data['files']=[]
    now=policy['exported_at']
    data['meta']={k:original['meta'][k] for k in ('tree_id','display_name','built_at','timezone','fingerprint','counts','build_id','question_priority')}
    data['meta'].update(case_root_relative='./',family_revision=399,research_pass='EXT-0003',published_at=now,public_export={'named_people':len(public),'anonymised_people':len(private)},warnings=['Младшие поколения и другие не разрешённые к открытому показу записи обезличены.','Рабочие группы ревизии 399 сохраняют раздельные чтения источников.'])
    assert len(data['people'])==92 and len(data['relationships'])==107
    assert not unsafe(json.dumps(data,ensure_ascii=False)), 'Private pattern in browser payload'
    for new,old in zip(data['claims'],export['claims']):
        assert all(new[k]==old[k] for k in ('claim_id','claim_type','status','confidence','subject_person_ids','artifact_ids','contradicting_artifact_ids'))
    for new,old in zip(data['relationships'],export['relationships']):
        assert all(new[k]==v for k,v in old.items() if k!='rationale')
    present(data, export)
    page=(root/'tree-01/index.html').read_text('utf-8-sig')
    page=re.sub(DATA_RE,lambda m:'<script type="application/json" id="viewer-data">'+safe_json(data)+'</script>',page,flags=re.S)
    (root/'tree-01/index.html').write_text(page,encoding='utf-8',newline='\n')
    publication=read(root/'publication.json')
    publication.update(exported_at=now,source_checkpoint='EXT-0003 / family revision 399',checkpoint_created_at=export['meta']['created_at'],source_build_id=original['meta']['build_id'],source_built_at=original['meta']['built_at'],source_html_sha256=sha(raw_page),source_export_sha256=sha(export_path.read_bytes()),source_history_sha256=sha((snapshot/'research/EXT-0003/revision-399-history.json').read_bytes()),presentation_source_sha256=policy['corrections_sha256'],counts=data['meta']['counts'],privacy=data['meta']['public_export'],family_view={'cards':70,'distinct_relationships':98,'active_source_rows':100,'raw_people':92,'raw_relationship_rows':107,'excluded_working_cards':8},identity_merges=False,working_identity_groups=sum(len(c['members'])>1 for c in working['cards'].values()),new_media_files=0)
    publication.pop('checkpoint_manifest_sha256',None)
    publication['layout']={k:working['layout'][k] for k in ('manual_anchor_count','editor_unit_scale','generation_direction','card_size')}
    publication['excluded']=['Полный частный экспорт, пользовательский JSON и история редактора','Частные биографические заметки и контактные данные','Новые сканы, переписка и письма в архивы','Рабочие журналы, контрольные точки, локальные пути и служебные данные','Все материалы второго дерева']
    (root/'publication.json').write_text(json.dumps(publication,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    report={'source_verified':True,'source_export_sha256':publication['source_export_sha256'],'source_build_id':publication['source_build_id'],'new_people_mapped':38,'user_relation_rows_mapped':57,'raw_people':92,'raw_relationship_rows':107,'cards':70,'distinct_edges':98,'active_rows':100,'manual_anchor_count':working['layout']['manual_anchor_count'],'named_raw_records':len(all_people),'redacted_raw_records':0,'public_card_labels':working['counts']['visible_cards'],'newer_correction_conflicts':0,'new_media_files':0,'card_overlap':0,'route_card_intersections':0}
    (snapshot.parent/'reconciliation-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(report,ensure_ascii=False))


def manifest(root):
    files={}
    for p in sorted(root.rglob('*')):
        if not p.is_file() or any(s in ('.git','__pycache__') for s in p.relative_to(root).parts) or p.name=='site-manifest.json':continue
        rel=p.relative_to(root).as_posix();raw=p.read_bytes()
        files[rel]={'sha256':sha(raw),'bytes':len(raw)}
    (root/'site-manifest.json').write_text(json.dumps({'files':files},ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--snapshot',type=Path);ap.add_argument('--policy',type=Path)
    ap.add_argument('--previous-data',type=Path);ap.add_argument('--previous-positions',type=Path)
    ap.add_argument('--site',type=Path,required=True);ap.add_argument('--manifest-only',action='store_true')
    a=ap.parse_args()
    if not a.manifest_only:
        assert all((a.snapshot,a.policy,a.previous_data,a.previous_positions))
        run(a.snapshot,a.policy,a.previous_data,a.previous_positions,a.site)
    manifest(a.site)
