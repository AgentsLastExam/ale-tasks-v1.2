"""Deterministic handoff checks. Prose is not compared to a reference paragraph."""

from collections import Counter
import re


def rendered(text):
    text = re.sub(r'\[([^\[\]\n]+)\]\([^\n)]*\)', r'\1', text.casefold())
    text = re.sub(r'\\([$_*/])', r'\1', text)
    return re.sub(r'`+|\*+|(?<!\w)_+|_+(?!\w)', '', text)


def flat(text):
    return ' '.join(text.split())


COUNT_LABELS = {
    'records_received': r'records received|incoming (?:marc )?records|input records',
    'active_records': r'active(?: records)?|surviving records|survivors|remain active',
    'duplicate_suppressions': r'duplicate suppressions|suppress duplicate|(?:weaker |suppressed )?(?:vendor |oclc )?duplicates?',
    'update_instance_actions': r'(?:instance )?updates?|update instance(?: actions)?|overlays?|instances updated|'
                               r'records? matched an existing (?:folio )?instance',
    'create_instance_actions': r'creates?|instance creations?|create instance(?: actions)?|new instances?|instances created',
    'authority_replacements': r'authority(?: control| crosswalk field)? (?:replacements?|applications?|updates?)',
    'rda_conversions': r'rda conversions?|records? (?:(?:was|were) )?converted to rda',
    'holdings_payloads': r'holdings(?: payloads)?',
    'item_payloads': r'items?|item payloads',
}
COUNT_VERBS = {'records_received': 'received', 'active_records': 'retained',
               'duplicate_suppressions': 'suppress(?:ed|ing)', 'update_instance_actions': 'updated',
               'create_instance_actions': 'created'}


def active_total(text, claim):
    """Require evidence that a number counts the whole active record population."""
    before = text[max(0, claim.start() - 64):claim.start()].rstrip()
    after = text[claim.end():claim.end() + 64].lstrip()
    if re.fullmatch(r'\d+ active', claim[0]) and re.match(r'[\w$]', after):
        # A following noun or MARC tag supplies a different unit (e.g. fields).
        if not re.match(r'(?:in total|overall|after deduplication|and |remain\b)', after):
            return False
    if re.search(r'\b(?:of which|subset of|including|among|for|within|online|print)\s*$', before):
        return False
    if (re.search(r'\b(?:total(?: of)?|all|retained|remaining|kept|yielded|left|there (?:are|were))$', before)
            or re.match(r'(?:in total|overall|after deduplication|remain\b)', after)):
        return True
    # "N active records [predicate]" describes a subset unless explicitly totalled.
    return not after or after[0] in '.,;:|)–—' or bool(re.match(r'(?:and |in source order\b)', after))


def count_error(text, qa, rows):
    text = text.replace('_', ' ').replace('authority-control', 'authority control')
    totals = dict(qa)
    actions = Counter(row['action'] for row in rows)
    totals.update(records_received=len(rows), active_records=len(rows) - actions['suppress_duplicate'],
                  duplicate_suppressions=actions['suppress_duplicate'],
                  update_instance_actions=actions['update_instance'], create_instance_actions=actions['create_instance'])
    for key, label in COUNT_LABELS.items():
        patterns = [rf'\b(?:{label})(?: after deduplication)?\s*[:=|]\s*(\d+)\b(?!\$)',
                    rf'(?<![\w$/])([0-9]+)\s+(?:{label})\b(?!\s*[:=|]\s*\d)']
        if key == 'active_records':
            patterns.append(r'\bactive records (?:total(?:ed|led)?|count(?: is| was)?|numbered)\s*[:=]?\s*(\d+)\b')
        if key in COUNT_VERBS:
            patterns.append(rf'\b(?:{COUNT_VERBS[key]}) (0|[1-9]\d*)\b(?= (?:incoming |marc |existing |new )?'
                            r'(?:records?|instances?|duplicates?)\b|[.;,]|$)')
        if key == 'rda_conversions':
            patterns.append(r'\bconverted (\d+) (?:active )?records? to rda\b')
        for index, pattern in enumerate(patterns):
            for claim in re.finditer(pattern, text):
                if key == 'active_records' and index == 1 and not active_total(text, claim):
                    continue
                count = claim[1]
                if re.match(r'\s+(?:per|for each|for every)\b', text[claim.end():claim.end()+32]):
                    continue
                if (count.lstrip('0') or '0') != str(totals[key]):
                    return f'memo contradicts {key}'
    keys = Counter(row['match_key'] for row in rows)
    matches = re.findall(r'\b(oclc|isbn|lccn|no match)(?: matches)?\s*[:=]\s*([0-9]{1,3})\b(?!\$)', text)
    matches.extend((key, count) for count, key in re.findall(
        r'\b([0-9]{1,3}) (oclc|isbn|lccn) match(?:es)?\b', text))
    for key, count in matches:
        if int(count) != keys[key.replace(' ', '_')]:
            return 'memo contradicts match-key counts'
    return None


def identifier_error(text, allowed):
    pattern = (r'\b(?:hrid|instance(?: hrid)?|source record|survivor|record id|retained record|'
               r'duplicate of (?:incoming )?record)\b\s*[:=#]?\s*'
               r'([a-z][a-z0-9_-]*[0-9][a-z0-9_-]*|[0-9]{5,})\b')
    for value in re.findall(pattern, text):
        if value not in allowed:
            return 'identifier does not belong to the cited record(s)'
    return None


def attribution_error(text, rows):
    matches = {row['matched_instance_hrid'].casefold(): row['match_key'] for row in rows
               if row['matched_instance_hrid']}
    patterns = [r'\b(oclc|isbn|lccn)(?: number)? (?:identifies|matched|matches) (?:instance )?([\w-]+)',
                r'\binstance ([\w-]+) (?:on|by|via|using) (?:normalized )?(oclc|isbn|lccn)\b']
    claims = re.findall(patterns[0], text)
    claims.extend((key, instance) for instance, key in re.findall(patterns[1], text))
    if any(instance in matches and key != matches[instance] for key, instance in claims):
        return 'incorrect instance match key'
    for key in re.findall(r'\ball (?:\d+ )?(?:updates|overlays|matches) (?:were |are )?'
                          r'(?:matched |made |resolved )?(?:on|by|via|used|use) (?:normalized )?'
                          r'(oclc|isbn|lccn)\b(?!\s*(?:,|/|or|and))', text):
        if any(actual != key for actual in matches.values()):
            return 'incorrect batch match key'
    return None


TOPIC = (r'\b(?:match\w*|duplicat\w*|overlay\w*|updat\w*|creat\w*|suppress\w*|'
         r'normaliz\w*|normalis\w*|identifier\w*|oclc|isbn|lccn|rda|carrier\w*|authorit\w*|'
         r'heading\w*|holding\w*|inventory|catalog\w*|location\w*|marc|records?|copies|'
         r'instances?|snapshot|items?|titles?|online|vendor|print|fields?|[0-9]{3})\b')
LABELS = set('job match action folio release profile profiles decisions assumptions unresolved '
             'oclc lccn isbn rda marc authority holdings catalog records items instance instances '
             'matching remediation overlay todo tbd pending placeholder done complete '
             'the and used are these following as listed above below'.split())
ASSUMPTION = (r'\b(?:assum\w*|confirm\w*|verif\w*|review\w*|current|valid|accurate|complete|'
              r'reliab\w*|trust\w*|map\w*|crosswalk\w*|tie\w*|first|earlier|order|unknown|'
              r'missing|unresolved|exceptions?|remain\w*|none|load\w*|import\w*|tenant|policy|'
              r'unique|local|provisional|may|might|should|must|no|not|if|unless)\b')


def sections(text):
    bodies = {'decisions': [], 'unresolved assumptions': []}
    current, depth = None, 0
    for line in text.splitlines():
        line = line.strip().strip('>').strip()
        heading = re.match(r'^(#{1,6})\s+', line)
        level = len(heading[1]) if heading else 0
        title = line.strip('# ').lstrip('- ').strip()
        label, _, tail = title.partition(':')
        if flat(label) in bodies:
            current, depth = flat(label), level
            bodies[current].append(tail)
        elif heading and (not depth or level <= depth):
            current = None
        elif current and not heading:
            bodies[current].append(line)
    return {key: flat(' '.join(lines)) for key, lines in bodies.items()}


def check_memo(memo, plan, qa, rows, marc):
    text = rendered(memo)
    claims = flat(text)
    profiles = [plan['jobProfileName'], *plan['matchProfiles'], *plan['actionProfiles']]
    for name in profiles:
        pattern = r'(?<!\w)' + r'\s+'.join(map(re.escape, name.casefold().split())) + r'(?!\w)'
        text, found = re.subn(pattern, '', text)
        if not found:
            return f'missing profile: {name}'
    for section, body in sections(text).items():
        body = body.replace(plan['folioRelease'].casefold(), '')
        body = re.sub(r'\b(?:(?:match|job|action|folio) profiles?|folio release)\b', '', body)
        words = set(re.findall(r'[a-z0-9]+', body))
        if not words or words <= LABELS or re.fullmatch(r'[- ]*(?:todo|tbd|pending|to be (?:written|completed)).*', body):
            return f'empty or missing {section} section'
        if section == 'unresolved assumptions' and re.fullmatch(
                r'[- ]*(none|n/a|nothing outstanding|no (?:unresolved )?assumptions)[.! ]*', body):
            continue
        context = TOPIC if section == 'decisions' else TOPIC + '|' + ASSUMPTION
        if len(words) < 2 or not re.search(context, body):
            return f'no substantive {section} content'
    ids = {row[key].casefold() for row in rows for key in ('record_id', 'matched_instance_hrid')}
    ids.update(record['source_record_id'].casefold() for record in plan['records'])
    identifiers = {kind: set() for kind in KEYS.values()}
    for _, values in record_index(plan, marc).values():
        for kind in identifiers:
            identifiers[kind].update(values[kind])
    return (count_error(claims, qa, rows) or identifier_error(claims, ids) or attribution_error(claims, rows)
            or number_error(claims, identifiers) or 'ok')


def normalized(key, value):
    value = value.casefold().strip()
    if key == 'oclc':
        return re.sub(r'\D', '', value).lstrip('0')
    if key == 'isbn':
        return re.sub(r'[^0-9x]', '', value.split('(')[0])
    value = value.split('/')[0].replace(' ', '')
    if '-' in value:
        prefix, serial = value.split('-', 1)
        value = prefix + serial.zfill(6)
    return value


KEYS = {'035': 'oclc', '010': 'lccn', '020': 'isbn'}
NUMBER = re.compile(r'\b(oclc|isbn|lccn)\b(?: number| identifier)?(?: in \d{3}\$a)?'
                    r'[\s:=(#]*((?:ocolc\))?(?:ocn|ocm|on)?\d[\dx-]{3,})\b')
NO_HIT = (r'\b(?:no\b[^;.]{0,70}\b(?:match\w*|hit|found|existing|instance|target)|unmatched|'
          r'not found|not in|not present|not matched|absent|none matched|nothing matched|'
          r'without (?:a )?match|did not match|no counterpart|new to (?:the )?(?:catalog|inventory))\b')


def number_error(text, identifiers):
    for kind, value in NUMBER.findall(text):
        if (kind != 'oclc' and 'ocolc' in value) or normalized(kind, value) not in identifiers[kind]:
            return f'incorrect {kind} value'
    for value in re.findall(r'\(ocolc\)(?:ocm|ocn|on)?(\d+)', text):
        if normalized('oclc', value) not in identifiers['oclc']:
            return 'incorrect oclc value'
    return None


def reason_error(row, record, identifiers):
    text = flat(rendered(row['reason']))
    action, key = row['action'], row['match_key']
    if not text:
        return 'missing reason'
    if re.search(r'\b(?:todo|tbd|placeholder)\b', text):
        return 'placeholder reason'
    if re.fullmatch(r'(?:update|overlay|create|suppress) (?:the |this |an? )?(?:instance|record|duplicate)[.!]?', text):
        return 'action repeated without explanation'
    if action == 'update_instance':
        if key not in KEYS.values():
            return 'unknown match key'
        positive = []
        for clause in re.split(r'[;,.]|\b(?:but|then|so|after)\b', text):
            if re.search(NO_HIT, clause) or re.search(r'\bcreate (?:a )?new instance', clause):
                failed_keys = set(re.findall(r'\b(?:oclc|isbn|lccn)\b', clause))
                failed_keys.update(KEYS[tag] for tag in re.findall(r'\b(035|010|020)\b', clause))
                if not failed_keys or key in failed_keys:
                    return 'reason contradicts update'
            else:
                positive.append(clause)
        explanation = ' '.join(positive)
        mentioned = set(re.findall(r'\b(?:oclc|isbn|lccn)\b', explanation))
        mentioned.update(KEYS[tag] for tag in re.findall(r'\b(035|010|020)\b', explanation))
        explicit = re.findall(r'\b(?:on|by|via|using) (?:the |normalized |normalised )*(oclc|isbn|lccn)\b', explanation)
        if (mentioned and key not in mentioned) or (explicit and key not in explicit):
            return 'reason cites a different match key'
        if not re.search(r'\b(?:exist\w*|match\w*|found|hit|present|same|shares?|identif\w*|already|'
                         r'coincid\w*|correspond\w*|equal\w*|agree\w*|on file|link\w*|resolv\w*)\b',
                         explanation) and not (mentioned or NUMBER.search(explanation)):
            return 'update not explained'
    elif action == 'create_instance':
        if not re.search(NO_HIT, text):
            return 'absence of match not explained'
        if re.search(r'(?:^|[.;] )(?:matched|found) (?:an? |the )?(?:existing |folio )*instance', text):
            return 'reason contradicts create'
    elif action == 'suppress_duplicate':
        if re.search(r'\bnot (?:a |an? oclc )?duplicate\b', text):
            return 'reason contradicts suppression'
        if not re.search(r'duplicat|same |shared |weaker|less complete|stronger|more complete|inferior|richer', text):
            return 'suppression not explained'
    else:
        return 'unknown action'
    if len(text.split()) < 2 and text.rstrip('.!') != 'unmatched' and not NUMBER.search(text):
        return 'label without explanation'
    ids = {row['record_id'], row['matched_instance_hrid'], record['record_id'], record['source_record_id'],
           record['matched_instance_hrid']}
    return number_error(text, identifiers) or identifier_error(text, {value.casefold() for value in ids})


def record_index(plan, marc):
    records = {}
    for record, (_, _, fields) in zip(plan['records'], marc):
        identifiers = {key: set() for key in KEYS.values()}
        oclc = record['srs']['normalizedOclc']
        identifiers['oclc'].add(normalized('oclc', oclc))
        for tag, _, _, codes in fields:
            if tag in KEYS:
                key = KEYS[tag]
                identifiers[key].update(normalized(key, value) for code, value in codes if code == 'a')
        records[oclc or record['record_id']] = record, identifiers
    return records


def check_reasons(rows, expected_rows, plan, marc):
    records = record_index(plan, marc)
    available = Counter((row['record_id'], row['normalized_oclc'], row['action'] == 'suppress_duplicate')
                        for row in expected_rows)
    errors, correct = Counter(), 0
    for row in rows:
        identity = (row['record_id'], row['normalized_oclc'], row['action'] == 'suppress_duplicate')
        if not available[identity]:
            errors['unexpected decision'] += 1
            continue
        available[identity] -= 1
        error = reason_error(row, *records[row['normalized_oclc'] or row['record_id']])
        if error:
            errors[error] += 1
        else:
            correct += 1
    if sum(available.values()):
        errors['missing decision'] = sum(available.values())
    total = max(len(expected_rows), len(rows))
    return {'correct': correct, 'total': total, 'fraction': correct / total if total else 0, 'errors': dict(errors)}
