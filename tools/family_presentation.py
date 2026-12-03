"""Public card fields and a build-time, branch-based drawing for tree-01."""
import json
import subprocess
from pathlib import Path

# These are the family-card fields approved for this release. The original
# publication policy continues to govern notes, evidence, scans and claims.
CARD_FIELDS = ('preferred_label', 'names_as_written', 'normalized_name_variants',
               'birth_estimate', 'death_estimate', 'living_status')
SURNAME_FIELDS = ('married_surname', 'maiden_surname')


def public_card_fields(person, annotations):
    result = {key: person[key] for key in CARD_FIELDS}
    result.update({key: value for key, value in annotations.get(person['person_id'], {}).items()
                   if key in SURNAME_FIELDS and value})
    return result


def present(data, export):
    source = {person['person_id']: person for person in export['people']}
    annotations = export['family_review']['history']['name_annotations']
    assert set(source) == {p['person_id'] for p in data['people']}
    for card in data['people']:
        if card.get('_public_redacted'):
            card.update(public_card_fields(source[card['person_id']], annotations))
            card['_public_redacted'] = False
            card['_card_fields_only'] = True
            card.pop('notes', None)
            card.pop('merge_or_split_rationale', None)
    meta = data['meta']
    meta['public_export'] = {'named_people': len(source), 'anonymised_people': 0}
    meta['warnings'] = ['Рабочие группы ревизии 399 сохраняют раздельные чтения источников.']
    layout = data['working']['layout']
    geometry = {'groups': [{k: v for k, v in group.items() if k != 'nodes'} for group in layout['groups']],
                'edges': [{k: row[k] for k in ('relationship_id', 'relationship_type', 'person_a_id', 'person_b_id')}
                          for row in data['working']['edges']]}
    build = subprocess.run(['node', str(Path(__file__).with_name('branch_layout.cjs'))],
                           input=json.dumps(geometry), capture_output=True, text=True, check=True)
    layout['branches'] = json.loads(build.stdout)
