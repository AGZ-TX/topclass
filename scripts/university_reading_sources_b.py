from __future__ import annotations

import argparse
import hashlib
import html
import json
import lzma
import re
import time
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener, urlopen

try:
    from .materials_ledger import canonical_isbn
    from .reading_enrichment import positive_role_evidence
except ImportError:
    from materials_ledger import canonical_isbn
    from reading_enrichment import positive_role_evidence


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'data/expansion/bulk-reading-sources-b-2026-10-01'
CHECKED_ON = '2026-10-01'
HARVARD_SEARCH = 'https://hollis.harvard.edu/primaws/rest/pub/pnxs'
HARVARD_VIEW = '01HVD_INST:HVD2'
HARVARD_SCHOOLS = {'Faculty of Arts and Sciences': 'FAS', 'Harvard Divinity School': 'HDS',
                   'Harvard Law School': 'HLS', 'Harvard Kennedy School': 'HKS',
                   'Harvard Graduate School of Education': 'HGSE',
                   'Harvard Graduate School of Design': 'GSD', 'Harvard Medical School': 'HMS',
                   'Harvard School of Dental Medicine': 'HSDM', 'Harvard T.H. Chan School of Public Health': 'HSPH'}


class BibliographyHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.titles = []
        self.active = None

    def handle_starttag(self, tag, attrs):
        if tag in {'br', 'p', 'li'}:
            self.parts.append('\n')
        if tag in {'i', 'em'}:
            self.active = []

    def handle_data(self, data):
        self.parts.append(data)
        if self.active is not None:
            self.active.append(data)

    def handle_endtag(self, tag):
        if tag in {'p', 'li'}:
            self.parts.append('\n')
        if tag in {'i', 'em'} and self.active is not None:
            self.titles.append(''.join(self.active).strip().rstrip('.,'))
            self.active = None


def clean(value):
    return ' '.join(html.unescape(value).split())


def parse_bibliography(raw):
    parser = BibliographyHTML()
    parser.feed(raw)
    text = ''.join(parser.parts).replace('\\n', '\n')
    text = re.sub(r'\\+u([0-9a-fA-F]{4})', lambda match: chr(int(match.group(1), 16)), text)
    rows = []
    for line in re.split(r'\n+', text):
        line = clean(line).lstrip('•▪\uf0a7 ')
        if not line or re.search(r'\b(?:varies by section|no specific textbook|no required|translated by|commentary by|edited by|editied|journal|research paper|proceedings)\b', line, re.I):
            continue
        if re.search(r'\b\d+\s*(?:\(\d{4}\))?\s*:\s*\d+\s*[-–]\s*\d+\b', line):
            continue
        book_context = re.search(r'\b(?:ISBN|textbook|edition|ed|Press|Books|Publisher|Publishing|Norton|Wiley|Bloomsbury|Routledge|Cambridge|Oxford|Harvard|Princeton|Columbia|Chicago|Hackett|Yale)\b', line, re.I)
        titles = [(title, None) for title in parser.titles if title and title in line and book_context]
        labeled = re.search(r'\b(?:Textbook\s+)?Title:\s*(.+?)(?=\s+(?:Authors?|Publisher|ISBN|Price)\s*[:(]|\s+https?://|$)', line, re.I)
        if not titles and labeled:
            titles = [(labeled.group(1).strip(), None)]
        if not titles:
            quoted = re.findall(r'["“]([^"”]{4,180})["”]', line)
            for value in quoted:
                book_context = re.search(r'\b(?:ISBN|textbook|edition|ed)\b', line, re.I)
                if book_context and not re.search(r'\b(?:please|canvas|isbn|readings|assignments)\b', value, re.I) and not value.isupper():
                    titles.append((value, None))
        if not titles:
            by_author = re.match(r'^(.{4,190}?)\s+by\s+[A-Z]', line, re.I)
            if by_author:
                titles = [(by_author.group(1).strip().rstrip('.,'), None)]
        if not titles:
            match = re.match(r'^([A-Z][\w\s.,&’\x27-]{2,110}?)\s*(?:\((?:18|19|20)\d{2}\)\.?|\.\s*(?:18|19|20)\d{2}\.)\s*([A-Z][^.]{3,220})\.', line)
            if match:
                author = match.group(1).strip().rstrip('.')
                title = re.split(r'\s+[A-Z][a-z]+,\s*[A-Z]{2}:', match.group(2))[0].strip()
                if not re.search(r'\b(?:edition|Methods|by)\b', author, re.I) and not re.search(r'\b(?:Press|Publisher)\b|\$', title, re.I):
                    titles = [(title, author)]
        for title, authors in titles:
            title = re.sub(r',?\s+(?:\d+(?:st|nd|rd|th)|First|Second|Third|Fourth|Fifth|Sixth|Seventh|Eighth|Ninth|Tenth)\s+(?:ed\.?|edition)\b.*$', '', title, flags=re.I).strip().rstrip('.,:}')
            if re.search(r'\b(?:required|recommended|optional|readings|textbooks|laptop|keyboard|controller|canvas|please|ISBN|publisher|translated|commentary|varies)\b|https?://|^\d+\w*\s+edition|\\', title, re.I):
                continue
            isbn_match = re.search(r'\bISBN(?:-1[03])?\s*:?\s*([\dXx -]{10,24})', line)
            isbn = None
            if isbn_match and len(titles) == 1:
                literal = isbn_match.group(1).strip()
                if canonical_isbn(literal):
                    isbn = literal
            row = {'title': title, 'authors': authors, 'edition': None, 'isbn': isbn,
                   'assignment_role': 'not-stated', 'citation': line, 'role_evidence': None}
            if re.search(r'\bSupplement for Math\b', title):
                row['resource_type'] = 'course notes'
            role = re.search(r'\b(required textbook|optional textbook|recommended textbook)\b', line, re.I)
            if role and len(titles) == 1 and positive_role_evidence(role.group(1).split()[0].lower(), role.group(1), [line]):
                row['assignment_role'] = role.group(1).split()[0].lower()
                row['role_evidence'] = role.group(1)
            if row not in rows:
                rows.append(row)
    return rows


def build_dartmouth(inventory, fields):
    by_key = {row['course_key']: row for row in inventory}
    evidence = []
    outcomes = []
    for field in fields:
        key = field['course_key']
        raw = field.get('evidence_excerpt', '')
        raw = raw if field.get('materials') is None or field.get('materials') else ''
        materials = parse_bibliography(raw)
        course = by_key.get(key)
        valid = course and course['code'] == field.get('course_code') and course['title'] == field.get('course_title')
        status = 'bibliography-found' if materials else ('unparsed-public-field' if raw else 'empty-public-field')
        if materials and not valid:
            status = 'identity-unresolved'
        outcomes.append({'course_key': key, 'source_url': field.get('source_url'), 'status': status,
                         'bibliographic_mentions': len(materials), 'original_checked_on': field.get('checked_on'),
                         'field_sha256': hashlib.sha256(raw.encode()).hexdigest()})
        if not materials or not valid:
            continue
        identity = course['code'] + ' ' + course['title']
        if len(identity.split()) > 25:
            outcomes[-1]['status'] = 'identity-excerpt-over-limit'
            continue
        evidence.append({'evidence_id': 'bulk-dartmouth-' + hashlib.sha256(key.encode()).hexdigest()[:16],
                         'institution': 'Dartmouth College', 'source_url': field['source_url'],
                         'source_title': 'Courses@Dartmouth Required Materials — ' + course['code'],
                         'source_course_code': course['code'], 'source_course_title': course['title'],
                         'source_year': '2026', 'source_course_year': 'Fall 2026', 'source_course_identity_excerpt': identity,
                         'source_kind': 'public-timetable-required-materials',
                         'evidence_excerpt': 'Required Materials', 'evidence_location': 'Public course details > Required Materials',
                         'matches': [{'inventory': 'dartmouth-fall-2026', 'course_key': key,
                                      'code': course['code'], 'title': course['title'], 'match_basis': 'exact-code-and-title'}],
                         'materials': materials, 'gaps': ['The field heading does not establish each item’s required or recommended role.',
                                                         'Saved source acquisition is dated 2026-09-27; this offline extraction is not a fresh live adoption verification.'],
                         'acquisition_provenance': {'method': 'preserved-official-public-api-response',
                                                    'checked_on': field.get('checked_on'), 'live_content_verified': False,
                                                    'source_record': 'data/expansion/dartmouth-fall-2026/materials-ledger.json.xz'}})
    return evidence, outcomes


def load_saved(folder, filename):
    manifest = json.loads((folder / 'manifest.json').read_text())
    entry = next(row for row in manifest['files'] if row['file'] == filename)
    data = (folder / filename).read_bytes()
    if hashlib.sha256(data).hexdigest() != entry['compressed_sha256']:
        raise ValueError('Saved source hash mismatch: ' + filename)
    payload = json.loads(lzma.decompress(data))
    rows = payload['courses']
    if len(rows) != entry['records']:
        raise ValueError('Saved source count mismatch: ' + filename)
    return rows


def normalized_code(value):
    return re.sub(r'[\s-]', '', value).casefold()


def normalized_title(value):
    return ' '.join(re.findall(r'\w+', value.casefold()))


def parse_harvard_record(doc, targets):
    pnx = doc.get('pnx', {})
    display = pnx.get('display', {})
    if display.get('type') not in (['books'], ['book']):
        return [], []
    titles = display.get('title', [])
    if not titles or not isinstance(titles[0], str):
        return [], []
    recordid = pnx.get('control', {}).get('recordid', [''])[0]
    if not recordid:
        return [], []
    bibliography = {key: display[key] for key in ['title', 'creator', 'edition', 'identifier'] if key in display}
    isbn_values = pnx.get('addata', {}).get('isbn', [])
    if isbn_values:
        bibliography['isbn'] = isbn_values
    if any(not isinstance(values, list) or any(not isinstance(value, str) for value in values) for values in bibliography.values()):
        return [], []
    citation = json.dumps(bibliography, ensure_ascii=False)
    material = {'title': titles[0], 'authors': None, 'edition': None, 'isbn': None,
                'assignment_role': 'not-stated', 'role_evidence': None, 'citation': citation}
    if len(display.get('creator', [])) == 1:
        material['authors'] = display['creator'][0]
    if len(display.get('edition', [])) == 1:
        material['edition'] = display['edition'][0]
    canonical_values = [canonical_isbn(value) for value in isbn_values]
    if canonical_values and all(canonical_values) and len(set(canonical_values)) == 1:
        material['isbn'] = next((value for value in isbn_values if len(re.sub(r'[\s-]', '', value)) == 13), isbn_values[0])
    linked = []
    unlinked = []
    for info in display.get('crsinfo', []):
        if not isinstance(info, str):
            continue
        eid = hashlib.sha256((recordid + '\0' + info).encode()).hexdigest()[:20]
        source_url = 'https://hollis.harvard.edu/discovery/fulldisplay?' + urlencode({'docid': recordid, 'vid': HARVARD_VIEW})
        discovery = {'discovery_id': 'bulk-harvard-' + eid, 'unparsed': True, 'record_id': recordid,
                     'source_url': source_url, 'source_course_information': info,
                     'book_title': titles[0], 'bibliographic_metadata': bibliography,
                     'reason': 'Course-reserve metadata does not expose a supported explicit course code and nonempty title.'}
        if '$$M' not in info:
            unlinked.append(discovery)
            continue
        header = info.split('$$M', 1)[1].strip()
        match = re.match(r'^(.+?)\.\s*(.+)$', header)
        if not match:
            unlinked.append(discovery)
            continue
        source_code = match.group(1).strip()
        source_title = re.split(r'\s*\((?:(?:Fall|Spring|Summer|Winter|J-Term)\s+)?\d{4}\b', match.group(2), maxsplit=1, flags=re.I)[0].strip()
        known_code = normalized_code(source_code) in targets if isinstance(targets, dict) else any(normalized_code(row['code']) == normalized_code(source_code) for row in targets)
        if not source_title or not (known_code or re.fullmatch(r'[A-Z][A-Z&-]{1,20}\s+[A-Z]*\d+[A-Za-z0-9.-]*', source_code)):
            unlinked.append(discovery)
            continue
        identity = source_code + '. ' + source_title
        year = re.search(r'\((?:(?:Fall|Spring|Summer|Winter|J-Term)\s+)?(\d{4})\b', header, re.I)
        schools = {school for name, school in HARVARD_SCHOOLS.items() if name in info}
        candidates = targets.get(normalized_code(source_code), []) if isinstance(targets, dict) else targets
        matches = [row for row in candidates if normalized_code(row['code']) == normalized_code(source_code)
                   and row.get('school_code') != 'NONH' and (not schools or row.get('school_code') in schools)]
        unique = {(row['code'], row['title'], row.get('school_code')) for row in matches}
        supported = bool(matches) and len(unique) == 1 and len(identity.split()) <= 25 and all(normalized_title(source_title) == normalized_title(row['title']) for row in matches)
        record = {'evidence_id': 'bulk-harvard-' + eid, 'institution': 'Harvard University',
                  'source_url': source_url,
                  'source_title': 'HOLLIS Course Reserves: ' + titles[0], 'source_course_code': source_code,
                  'source_course_title': source_title, 'source_year': year.group(1) if year else 'undated',
                  'source_course_identity_excerpt': identity, 'source_kind': 'official-library-course-reserve-metadata',
                  'evidence_excerpt': 'Course Information', 'evidence_location': 'Book bibliographic record > Course Information (crsinfo)',
                  'source_course_information': info, 'materials': [dict(material)], 'matches': [],
                  'bibliographic_metadata': bibliography,
                  'gaps': ['Library reserves establish a course-reading association, not an item’s required or recommended role.',
                           'Library bibliographic ISBNs and editions identify a library-held record, not an instructor-selected edition or course-adoption ISBN.',
                           'Library-linked reserves cover participating courses only; completeness and current adoption are not verified.'],
                  'acquisition_provenance': {'method': 'live-unauthenticated-official-public-ui-api',
                                             'checked_on': CHECKED_ON, 'live_content_verified': True,
                                             'api_route': HARVARD_SEARCH, 'record_id': recordid}}
        if supported:
            for target in matches:
                binding = {'inventory': 'harvard-offerings-2026-27', 'course_key': target['course_key'],
                           'code': target['code'], 'title': target['title'],
                           'match_basis': 'exact-code-and-title'}
                record['matches'].append(binding)
            linked.append(record)
        else:
            record['gaps'].append('No unique registered code, school, and exact normalized title identity, or the course identity excerpt exceeds 25 words; no title-only or code-only join is made.')
            unlinked.append(record)
    return linked, unlinked


def checked_public_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname != 'hollis.harvard.edu' or parsed.path != '/primaws/rest/pub/pnxs' or parsed.username or parsed.password or parsed.port not in {None, 443}:
        raise ValueError('Public Harvard metadata route changed')


class MetadataRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, newurl):
        checked_public_url(newurl)
        return super().redirect_request(request, response, code, message, headers, newurl)


def download_harvard_json(url, *, max_bytes=16_000_000):
    checked_public_url(url)
    with build_opener(MetadataRedirects()).open(url, timeout=30) as response:
        checked_public_url(response.geturl())
        media_type = response.headers.get_content_type()
        if media_type != 'application/json':
            raise ValueError('Public metadata response is not JSON')
        data = response.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError('Public metadata response exceeds byte bound')
        payload = json.loads(data)
    docs = []
    for doc in payload.get('docs', []):
        pnx = doc.get('pnx', {})
        display = pnx.get('display', {})
        docs.append({'pnx': {'control': {'recordid': pnx.get('control', {}).get('recordid', [])},
                             'display': {key: display[key] for key in ['type', 'title', 'creator', 'edition', 'identifier', 'crsinfo'] if key in display},
                             'addata': {'isbn': pnx.get('addata', {}).get('isbn', [])}}})
    return {'info': payload.get('info'), 'docs': docs}


class HarvardPublicClient:
    def __init__(self, cache, *, download=download_harvard_json, offline=False):
        self.cache = cache
        if self.cache.is_symlink() or any(parent.is_symlink() for parent in self.cache.parents):
            raise ValueError('Public metadata cache must not use symlinks')
        self.download = download
        self.offline = offline
        self.cache.mkdir(parents=True, exist_ok=True)
        self.stop_file = self.cache / 'public-access-stop.json'
        if self.stop_file.is_symlink():
            raise ValueError('Public access marker must not be a symlink')
        self.stopped = self.stop_file.exists()
        self.network_requests = 0
        self.cached_requests = 0

    def fetch(self, url):
        checked_public_url(url)
        path = self.cache / (hashlib.sha256(url.encode()).hexdigest() + '.json')
        if path.is_symlink():
            raise ValueError('Public metadata checkpoint must not be a symlink')
        if path.exists():
            checkpoint = json.loads(path.read_text())
            encoded = json.dumps(checkpoint['payload'], sort_keys=True, ensure_ascii=False).encode()
            if checkpoint['request_url'] != url or hashlib.sha256(encoded).hexdigest() != checkpoint['payload_sha256']:
                raise ValueError('Public metadata checkpoint failed verification')
            self.cached_requests += 1
            return checkpoint['payload']
        if self.offline:
            raise PermissionError('Offline mode forbids public network requests')
        if self.stopped or self.stop_file.exists():
            raise PermissionError('Public access denial persists; no further network requests')
        self.network_requests += 1
        try:
            payload = self.download(url)
        except HTTPError as exc:
            if exc.code in {401, 403, 429}:
                self.stopped = True
                self.stop_file.write_text(json.dumps({'checked_on': CHECKED_ON, 'request_url': url,
                                                     'http_status': exc.code, 'status': 'global-public-access-stop'}, indent=2) + '\n')
            raise
        except ValueError as exc:
            self.stopped = True
            self.stop_file.write_text(json.dumps({'checked_on': CHECKED_ON, 'request_url': url,
                                                 'status': 'global-metadata-integrity-stop', 'failure': str(exc)}, indent=2) + '\n')
            raise
        encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
        checkpoint = {'request_url': url, 'checked_on': CHECKED_ON, 'payload_sha256': hashlib.sha256(encoded).hexdigest(),
                      'payload': payload}
        temporary = path.with_suffix('.tmp')
        temporary.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2) + '\n')
        temporary.replace(path)
        return payload


def fetch_harvard_subject(subject, client):
    docs = []
    outcome = {'subject': subject, 'status': 'complete', 'requests': 0, 'reported_total': None,
               'metadata_records_received': 0, 'search_field': 'course_name'}
    for offset in range(0, 500, 50):
        params = {'vid': HARVARD_VIEW, 'tab': 'CourseReserves', 'scope': 'CourseReserves',
                  'q': 'course_name,contains,' + subject, 'lang': 'eng', 'offset': str(offset),
                  'limit': '50', 'sort': 'rank', 'inst': '01HVD_INST', 'skipDelivery': 'true'}
        url = HARVARD_SEARCH + '?' + urlencode(params)
        try:
            data = client.fetch(url)
            batch = data.get('docs')
            total = data.get('info', {}).get('total')
            if not isinstance(batch, list) or not isinstance(total, int):
                raise ValueError('Unexpected public search result schema')
            if outcome['reported_total'] is not None and outcome['reported_total'] != total:
                raise ValueError('Public result total changed during pagination')
            if not batch and offset < total:
                raise ValueError('Empty page before advertised result total')
        except Exception as exc:
            outcome['status'] = 'not-requested-global-stop' if isinstance(exc, PermissionError) else 'source-unavailable'
            outcome['failure'] = type(exc).__name__ + ': ' + str(exc)
            break
        outcome['requests'] += 1
        outcome['reported_total'] = total
        docs.extend(batch)
        if len(batch) < 50 or offset + len(batch) >= total:
            break
        time.sleep(0.1)
    outcome['metadata_records_received'] = len(docs)
    if outcome['status'] == 'complete' and outcome['reported_total'] is not None and len(docs) < outcome['reported_total']:
        outcome['status'] = 'public-pagination-cap'
    return docs, outcome


def harvest_harvard(targets, cache, *, offline=False):
    subjects = sorted({row.get('subject_code') or row['code'].split()[0] for row in targets if row.get('school_code') != 'NONH'})
    docs = {}
    outcomes = []
    client = HarvardPublicClient(cache, offline=offline)
    for subject in subjects:
        batch, outcome = fetch_harvard_subject(subject, client)
        outcomes.append(outcome)
        for doc in batch:
            recordids = doc.get('pnx', {}).get('control', {}).get('recordid', [])
            if recordids:
                docs[recordids[0]] = doc
        if len(outcomes) % 25 == 0:
            print(json.dumps({'subject_searches_complete': len(outcomes), 'subjects': len(subjects), 'distinct_bibliographic_records': len(docs)}), flush=True)
    evidence = {}
    quarantine = {}
    unparsed = {}
    target_index = {}
    for target in targets:
        target_index.setdefault(normalized_code(target['code']), []).append(target)
    for doc in docs.values():
        linked, unlinked = parse_harvard_record(doc, target_index)
        for row in linked:
            evidence[row['evidence_id']] = row
        for row in unlinked:
            if row.get('unparsed'):
                unparsed[row['discovery_id']] = row
            else:
                quarantine[row['evidence_id']] = row
    payload = {'format': 'topclass-reading-evidence-v1', 'checked_on': CHECKED_ON,
               'evidence': sorted(evidence.values(), key=lambda row: row['evidence_id']),
               'quarantined_evidence': sorted(quarantine.values(), key=lambda row: row['evidence_id'])}
    manifest = {'checked_on': CHECKED_ON, 'source_url': 'https://hollis.harvard.edu/discovery/search?vid=01HVD_INST:HVD2',
                'public_api_route': HARVARD_SEARCH, 'search_field': 'course_name',
                'query_scope': 'Every registered Harvard subject prefix; non-Harvard cross-registration listings excluded.',
                'subject_queries': len(subjects), 'distinct_bibliographic_records': len(docs),
                'network_requests': client.network_requests, 'cached_requests': client.cached_requests,
                'global_public_access_stop': client.stopped,
                'offline_reproduction': offline,
                'resource_types': dict(Counter(str(doc.get('pnx', {}).get('display', {}).get('type')) for doc in docs.values())),
                'linked_reading_associations': len(evidence), 'quarantined_reading_associations': len(quarantine),
                'unparsed_reading_associations': len(unparsed),
                'linked_course_keys': len({match['course_key'] for row in evidence.values() for match in row['matches']}),
                'book_mentions': sum(len(row['materials']) * len(row['matches']) for row in evidence.values()),
                'query_outcome_totals': dict(Counter(row['status'] for row in outcomes)),
                'empty_query_count': sum(row['reported_total'] == 0 for row in outcomes),
                'source_outcomes': sorted(outcomes, key=lambda row: row['subject']),
                'limits': ['Public anonymous per-query pagination bounded at 500. Truncated searches are not marked complete.',
                           'Only library-linked reserves for participating courses; not a complete institution reading universe.',
                           'No full books, login, private API, paid model call, or term plans.']}
    discoveries = {'checked_on': CHECKED_ON, 'format': 'topclass-unparsed-course-reserve-bindings-v1',
                   'scope': 'Unresolved public book-course discovery metadata, not assignments or verified course codes.',
                   'discoveries': sorted(unparsed.values(), key=lambda row: row['discovery_id'])}
    return payload, manifest, discoveries


def preflight_outputs(folder, names, *, replace):
    if folder.is_symlink() or any(parent.is_symlink() for parent in folder.parents):
        raise ValueError('Output directory must not use symlinks')
    if folder.exists() and not folder.is_dir():
        raise ValueError('Output must be a directory')
    previous = {}
    for name in names:
        path = folder / name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError('Output target must be a regular file')
        if path.exists():
            if not replace:
                raise FileExistsError('Output exists; explicit --replace is required: ' + str(path))
            previous[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return previous


def write_outputs(folder, outputs, previous):
    preflight_outputs(folder, list(outputs), replace=True)
    for name in outputs:
        path = folder / name
        actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
        if actual != previous.get(name):
            raise ValueError('Output changed during source acquisition: ' + str(path))
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in outputs.items():
        path = folder / name
        text = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
        if name in previous:
            path.write_text(text)
        else:
            with path.open('x') as handle:
                handle.write(text)


def bind_evidence_manifest(manifest, name, payload):
    raw = (json.dumps(payload, ensure_ascii=False, indent=2) + '\n').encode()
    manifest['files'] = [{'file': name, 'sha256': hashlib.sha256(raw).hexdigest(),
                          'bytes': len(raw), 'linked_evidence_records': len(payload['evidence']),
                          'quarantined_evidence_records': len(payload['quarantined_evidence'])}]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=OUTPUT)
    parser.add_argument('--harvard', action='store_true')
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--replace', action='store_true')
    parser.add_argument('--cache', type=Path)
    args = parser.parse_args()
    names = ['evidence-harvard.json', 'harvard-manifest.json', 'harvard-unparsed-bindings.json'] if args.harvard else ['evidence-dartmouth.json', 'manifest.json']
    previous = preflight_outputs(args.output, names, replace=args.replace)
    if args.harvard:
        source = ROOT / 'data/expansion/harvard-offerings-2026-27'
        cache = args.cache or args.output / 'harvard-cache'
        payload, manifest, discoveries = harvest_harvard(load_saved(source, 'harvard.json.xz'), cache, offline=args.offline)
        receipt = args.output / 'harvard-acquisition.json'
        if receipt.exists():
            if receipt.is_symlink() or not receipt.is_file():
                raise ValueError('Acquisition receipt must be a regular file')
            acquisition = json.loads(receipt.read_text())
            if acquisition.get('checked_on') != CHECKED_ON or acquisition.get('public_api_route') != HARVARD_SEARCH:
                raise ValueError('Acquisition receipt does not match this source snapshot')
            manifest['acquisition_provenance'] = acquisition
        manifest['reproduction_provenance'] = {'offline': args.offline, 'network_requests': manifest['network_requests'],
                                               'cached_requests': manifest['cached_requests']}
        bind_evidence_manifest(manifest, 'evidence-harvard.json', payload)
        raw = (json.dumps(discoveries, ensure_ascii=False, indent=2) + '\n').encode()
        manifest['files'].append({'file': 'harvard-unparsed-bindings.json', 'sha256': hashlib.sha256(raw).hexdigest(),
                                  'bytes': len(raw), 'records': len(discoveries['discoveries'])})
        write_outputs(args.output, {'evidence-harvard.json': payload, 'harvard-manifest.json': manifest,
                                   'harvard-unparsed-bindings.json': discoveries}, previous)
        print(json.dumps({key: value for key, value in manifest.items() if key not in {'source_outcomes', 'limits'}}))
        return
    source = ROOT / 'data/expansion/dartmouth-fall-2026'
    evidence, outcomes = build_dartmouth(load_saved(source, 'dartmouth.json.xz'), load_saved(source, 'materials-ledger.json.xz'))
    payload = {'format': 'topclass-reading-evidence-v1', 'checked_on': CHECKED_ON,
               'evidence': evidence, 'quarantined_evidence': []}
    manifest = {'checked_on': CHECKED_ON, 'scope': 'All saved public Fall 2026 Dartmouth Required Materials fields; dates are source provenance, not term plans.',
                'course_fields_reviewed': len(outcomes), 'linked_source_courses': len(evidence),
                'reading_mentions': sum(len(row['materials']) for row in evidence),
                'book_mentions': sum(material.get('resource_type', 'book') == 'book' for row in evidence for material in row['materials']), 'course_outcomes': outcomes,
                'outcome_totals': dict(Counter(row['status'] for row in outcomes)),
                'limitations': ['Only explicitly emphasized titles and author-year bibliography syntax are parsed; other field text remains unresolved.',
                                'No full books, LMS content, schedules, or model calls are collected.']}
    bind_evidence_manifest(manifest, 'evidence-dartmouth.json', payload)
    write_outputs(args.output, {'evidence-dartmouth.json': payload, 'manifest.json': manifest}, previous)
    print(json.dumps({key: manifest[key] for key in ['course_fields_reviewed', 'linked_source_courses', 'book_mentions']}))


if __name__ == '__main__':
    main()
