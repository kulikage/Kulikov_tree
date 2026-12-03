"""Update the public EXT-0003 viewer with reviewed EXT-0004 records.

Run from the repository root with the path of the private EXT-0004 export.
This projection is specific to the reviewed file. Later exports require review.
"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from update_revision import DATA_RE, manifest, safe_json, sha

ROOT = Path(__file__).resolve().parents[1]
REVIEWED = '295731c219159844bd01e29e72f5a534d0894f380af3accf73efa3bccfb84d4a'
NEW_PEOPLE = {'P-0093', 'P-0094', 'P-0095'}
TABLES = {
    'people': ('person_id', ('source_artifact_ids',),
               'preferred_label names_as_written normalized_name_variants birth_estimate death_estimate living_status places occupation_or_status candidate_status source_artifact_ids merge_or_split_rationale'),
    'relationships': ('relationship_id', ('claim_ids', 'supporting_artifact_ids'), ''),
    'claims': ('claim_id', (), 'claim_text subject_person_ids claim_type artifact_ids supporting_independence_groups contradicting_artifact_ids status confidence rationale'),
    'questions': ('issue_id', (), 'package_id tree_id person_ids artifact_ids claim_ids question status'),
    'artifacts': ('artifact_id', ('related_claim_ids',), 'source_title source_type archival_reference person_ids summary provenance_level directness originality independence_group legibility related_claim_ids reliability_notes status')
}


def update(path):
    raw = path.read_bytes()
    assert sha(raw) == REVIEWED, 'Expected the reviewed EXT-0004 export'
    registry = json.loads(raw)
    page_path = ROOT/'tree-01/index.html'
    page = page_path.read_text()
    data = json.loads(re.search(DATA_RE, page, re.S)[1])
    assert data['meta']['research_pass'] in ('EXT-0003', 'EXT-0004')
    assert data['working']['revision'] == registry['meta']['source_revision'] == 399
    source_ids = set(registry['family_review']['history']['people_ids'].values())
    assert {p['person_id'] for p in registry['people']} - source_ids == NEW_PEOPLE
    for kind, (key, changed_fields, permitted) in TABLES.items():
        current = {r[key]: r for r in data[kind]}
        assert current.keys() <= {r[key] for r in registry[kind]}
        for row in registry[kind]:
            id_ = row[key]
            if id_ in current:
                for field in changed_fields:
                    current[id_][field] = row[field]
                continue
            assert permitted and (kind != 'people' or id_ in NEW_PEOPLE)
            item = {field: row[field] for field in (key, *permitted.split())}
            if kind == 'artifacts':
                url = re.search(r'SOURCE_URL=(https://[^;\s]+)', row['access_notes'])[1]
                assert urlsplit(url).hostname in {'obd-memorial.ru','sar-archive.ru','gwar.mil.ru','forum.vgd.ru','nashipredki.com','archivesaratov.ru','tatarica.org'}
                item['_view'] = {'previews': [], 'pages': [], 'pdf': False, 'locator_exact': False,
                                 'public_url': url, 'withheld_reason': 'Источник доступен по внешней ссылке выше.'}
            data[kind].append(item)
        assert len(data[kind]) == len(registry[kind])
    assert not any(NEW_PEOPLE.intersection([r['person_a_id'], r['person_b_id']]) for r in data['relationships'])
    assert data['working']['counts'] == {'visible_cards': 70, 'active_rows': 100, 'distinct_edges': 98}
    if {'package_id': 'PKG-0007'} not in data['packages']:
        data['packages'].append({'package_id': 'PKG-0007'})
    counts = data['meta']['counts']
    counts.update({k:len(data[k]) for k in ('people','claims','artifacts')})
    counts['open_questions'] = sum(not q['status'].startswith(('resolved','closed')) for q in data['questions'])
    date = registry['meta']['created_at']
    data['meta'].update(research_pass='EXT-0004', published_at=date, research_updated_at=date)
    data['meta']['public_export']['named_people'] = len(data['people'])
    page = re.sub(DATA_RE, lambda _: '<script type="application/json" id="viewer-data">'+safe_json(data)+'</script>', page, flags=re.S)
    page_path.write_text(page)
    path = ROOT/'publication.json'
    pub = json.loads(path.read_text())
    pub.update(source_checkpoint='EXT-0004 / family revision 399', exported_at=date, checkpoint_created_at=date,
               source_export_sha256=REVIEWED, counts=counts, privacy=data['meta']['public_export'])
    pub['family_view']['raw_people'] = len(data['people'])
    path.write_text(json.dumps(pub, ensure_ascii=False, indent=2)+'\n')
    manifest(ROOT)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('registry', type=Path)
    update(args.parse_args().registry)
