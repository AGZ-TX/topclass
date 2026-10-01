from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import os
import re
import tempfile
import time
from collections import Counter
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from bs4 import BeautifulSoup

try:
    from .materials_ledger import canonical_isbn
    from .reading_enrichment import checked_material, checked_record, code_supported, plain, supported
except ImportError:
    from materials_ledger import canonical_isbn
    from reading_enrichment import checked_material, checked_record, code_supported, plain, supported


ROOT = Path(__file__).resolve().parents[1]
CHECKED = '2026-10-01'
SUBJECTS = ['CS', 'EE', 'MATH', 'STATS', 'PHYSICS', 'ECON', 'ME', 'CHEM', 'CHEMENG', 'PSYCH', 'PHIL', 'LINGUIST', 'MS&E', 'CEE', 'AA', 'ENGR']


def clean(value):
    return ' '.join(value.split()).strip()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def atomic_json(path, payload):
    descriptor, temporary = tempfile.mkstemp(prefix='.checkpoint-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w') as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write('\n')
        os.replace(temporary, path)
    finally:
        if Path(temporary).exists():
            Path(temporary).unlink()


def fresh_outputs(*paths):
    for path in paths:
        if any(part.is_symlink() for part in [path, *path.parents]) or path.exists() and (not path.is_dir() or any(path.iterdir())):
            raise ValueError('Snapshot output must remain a new or empty regular directory')
    for path in paths:
        path.mkdir(parents=True, exist_ok=True)


def exclusive_json(path, payload):
    if any(part.is_symlink() for part in [path, *path.parents]):
        raise ValueError('Snapshot output must not traverse symbolic links')
    with path.open('x', encoding='utf-8') as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write('\n')


def validate_url(url):
    parts = urlsplit(url)
    host = parts.hostname or ''
    if parts.scheme != 'https' or parts.username or parts.password or parts.port not in {None, 443} or not (host == 'stanford.edu' or host.endswith('.stanford.edu')):
        raise ValueError('Only native Stanford HTTPS URLs are allowed')
    if host in {'canvas.stanford.edu', 'login.stanford.edu', 'webauth.stanford.edu'} or re.search(r'\.(?:pdf|epub|zip|gz|mp4|pptx?|docx?)$', parts.path, re.I):
        raise ValueError('Only public HTML metadata pages are allowed')
    return url


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        validate_url(new_url)
        return super().redirect_request(request, response, code, message, headers, new_url)


class PublicClient:
    def __init__(self, cache, offline=False):
        self.cache = cache
        self.offline = offline
        if cache.is_symlink():
            raise ValueError('Cache must not be a symlink')
        cache.mkdir(parents=True, exist_ok=True)
        self.opener = build_opener(SafeRedirect())
        self.requests = 0

    def fetch(self, url):
        validate_url(url)
        checkpoint = self.cache / (digest(url.encode()) + '.json')
        if checkpoint.is_symlink():
            raise ValueError('Checkpoint must not be a symlink')
        if checkpoint.exists():
            result = json.loads(checkpoint.read_text())
            if result['url'] != url or digest(result['body'].encode()) != result['body_sha256']:
                raise ValueError('Checkpoint integrity failure')
            return result
        if (self.cache / 'stop.json').exists():
            raise ValueError('Collection stopped on an earlier access denial or rate limit')
        if self.offline:
            raise ValueError('Offline checkpoint missing')
        time.sleep(0.3)
        self.requests += 1
        result = {'url': url, 'status': None, 'body': '', 'checked_on': CHECKED}
        try:
            request = Request(url, headers={'User-Agent': 'Topclass public reading metadata research', 'Accept': 'text/html'})
            with self.opener.open(request, timeout=15) as response:
                validate_url(response.url)
                content_type = response.headers.get_content_type()
                if content_type not in {'text/html', 'application/xhtml+xml', 'text/plain'}:
                    raise ValueError('Non-HTML source skipped')
                raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise ValueError('Source exceeds bounded response size')
                result.update(status=response.status, final_url=response.url, body=raw.decode(response.headers.get_content_charset() or 'utf-8', errors='replace'))
        except HTTPError as error:
            result['status'] = error.code
            if error.code in {401, 403, 429}:
                atomic_json(self.cache / 'stop.json', {'url': url, 'status': error.code})
        except (OSError, ValueError) as error:
            result['error'] = str(error)
        result['body_sha256'] = digest(result['body'].encode())
        atomic_json(checkpoint, result)
        return result


def bibliography_sections(soup):
    sections = []
    for node in soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'li', 'dt', 'b', 'strong']):
        label = clean(node.get_text(' ', strip=True))
        if not re.search(r'\b(?:textbooks?|required books|course texts|reference books)\b', label, re.I):
            continue
        if len(label) > 300 and not label.lower().startswith(('textbook', 'required books', 'course texts')):
            continue
        if node.name in {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'} or len(label) < 65:
            parts = []
            for sibling in node.next_siblings:
                if getattr(sibling, 'name', None) in {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}:
                    break
                parts.append(str(sibling))
                if len(''.join(parts)) > 12000:
                    break
            sections.append((label, BeautifulSoup(''.join(parts), 'html.parser')))
        else:
            sections.append((label[:100], node))
    return sections


def parse_books(body):
    soup = BeautifulSoup(body, 'html.parser')
    result = []
    for label, section in bibliography_sections(soup):
        blocks = section.find_all(['p', 'li']) if hasattr(section, 'find_all') else []
        if not blocks or getattr(section, 'name', None) in {'p', 'li'}:
            blocks = [section]
        for block in blocks:
            citation = clean(block.get_text(' ', strip=True))
            if not citation or len(citation) > 1500:
                continue
            titles = [clean(tag.get_text(' ', strip=True)).strip(' .,:"') for tag in block.find_all(['i', 'em'])]
            if not titles:
                titles = re.findall(r'["“]([^"”]{4,180})["”]', citation)
            if not titles:
                match = re.search(r'(?:Textbook\s*:\s*)?([A-Z][^.;]{3,140}?)\s+by\s+[A-Z]', citation)
                if match:
                    titles = [match[1]]
            for title in titles:
                if len(title) < 4 or len(title) > 200 or re.search(r'\b(?:textbooks?|optional|required|recommended|lecture notes|assignments|syllabus|papers?|chapter|course reader|click here|download|reference books)\b|https?://', title, re.I):
                    continue
                if title.lower() in {'pdf', 'here', 'website', 'solution manual', 'lecture notes', 'course notes'}:
                    continue
                authors = None
                author = re.search(re.escape(title) + r',?\s+by\s+(.+?)(?=\s*\(|,\s*(?:\d|Cambridge|Oxford|Pearson|Wiley|Springer|Prentice)|\.(?:\s|$)|$)', citation)
                if author:
                    authors = author[1].strip(' .,')
                edition = re.search(r'\b(?:\d+(?:st|nd|rd|th)|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+(?:edition|ed\.?)(?!\w)', citation, re.I)
                isbn_match = re.search(r'\bISBN(?:-1[03])?\s*:?\s*([\dXx -]{10,24})', citation)
                isbn = isbn_match[1].strip() if isbn_match and len(titles) == 1 and canonical_isbn(isbn_match[1].strip()) else None
                book = {'title': title, 'authors': authors, 'edition': edition[0] if edition and len(titles) == 1 else None, 'isbn': isbn,
                        'assignment_role': 'not-stated', 'role_evidence': None, 'citation': citation}
                if book not in result:
                    result.append(book)
    return result


def build_record(url, body, targets):
    soup = BeautifulSoup(body, 'html.parser')
    headers = [clean(node.get_text(' ', strip=True)) for node in soup.find_all(['title', 'h1', 'h2', 'h3'])]
    header = ' | '.join(headers[:8])
    matched = [row for row in targets if code_supported(row['code'], header) and supported(row['title'], header)]
    if not matched or len({(row['code'], row['title']) for row in matched}) != 1:
        return None
    materials = parse_books(body)
    if not materials:
        return None
    target = matched[0]
    identity = next((value for value in headers if code_supported(target['code'], value) and supported(target['title'], value)), header)
    year_match = re.search(r'\b(?:Fall|Spring|Winter|Summer|Autumn)\s+((?:19|20)\d{2})\b', clean(soup.get_text(' ', strip=True))[:6000], re.I)
    return {'evidence_id': 'stanford-public-' + digest(url.encode())[:20], 'institution': 'Stanford University',
            'source_url': url, 'source_title': headers[0] if headers else identity,
            'source_course_code': target['code'], 'source_course_title': target['title'],
            'source_year': year_match[1] if year_match else 'undated', 'source_course_identity_excerpt': identity,
            'source_kind': 'official-public-course-reading-list', 'evidence_excerpt': 'Textbook bibliography on the public course page.',
            'evidence_location': 'Public course page > textbook or course text heading',
            'matches': [{'inventory': 'course-inventory-2026-27', 'course_key': row['course_key'], 'code': row['code'], 'title': row['title'], 'match_basis': 'exact-code-and-title'} for row in matched],
            'materials': materials, 'gaps': ['Reading roles are not inferred from navigation or nearby headings.', 'Historical or undated source metadata does not establish current adoption or complete reading lists.'],
            'acquisition_provenance': {'method': 'public-native-course-html', 'checked_on': CHECKED, 'body_sha256': digest(body.encode())}}


def candidate_urls(targets, per_subject):
    by_subject = {subject: [] for subject in SUBJECTS}
    for row in targets:
        subject = re.sub(r'\d.*$', '', row['code'])
        if subject in by_subject and row['code'] not in by_subject[subject]:
            by_subject[subject].append(row['code'])
    result = []
    for subject in SUBJECTS:
        codes = sorted(by_subject[subject], key=lambda value: (bool(re.search(r'(?:SI|N|S)$', value)), not (100 <= int(re.search(r'\d+', value)[0]) < 400), int(re.search(r'\d+', value)[0]), value))
        for value in codes[:per_subject]:
            slug = value.lower().replace('&', '')
            result.append('https://web.stanford.edu/class/' + slug + '/')
    return result


def build_indexed(observations, targets, archive_inventory='stanford-public-course-archives-2026-10-01'):
    if not isinstance(archive_inventory, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', archive_inventory):
        raise ValueError('Archive inventory must be a lowercase directory identifier')
    if not isinstance(observations, dict) or not isinstance(observations.get('sources'), list) or len(observations['sources']) > 500:
        raise ValueError('Indexed observations require a bounded source list')
    records, archives = [], []
    for source in observations['sources']:
        if not isinstance(source.get('books'), list) or not source['books']:
            raise ValueError('Indexed reading evidence requires at least one literal book citation')
        identity = source['identity']
        if not code_supported(source['code'], identity) or not supported(source['title'], identity):
            raise ValueError('Indexed source identity must support literal code and title')
        school_fields = {field: source[field] for field in ['school', 'college'] if field in source}
        for value in school_fields.values():
            if not isinstance(value, str) or not value.strip() or not supported(value, identity):
                raise ValueError('Indexed school metadata must occur in the saved identity excerpt')
        if source['year'] != 'undated' and source['year'] not in identity:
            raise ValueError('A historical course year must occur in its saved identity excerpt')
        parts = urlsplit(source['url'])
        if parts.scheme != 'https' or not (parts.hostname or '').endswith('.stanford.edu'):
            raise ValueError('Indexed source must have an official Stanford HTTPS URL')
        matching = [row for row in targets if row['code'].casefold() == source['code'].casefold() and plain(row['title']) == plain(source['title']) and all(plain(row.get(field) or '') == plain(value) for field, value in school_fields.items())]
        if matching:
            matches = [{'inventory': 'course-inventory-2026-27', 'course_key': row['course_key'], 'code': row['code'], 'title': row['title'], 'match_basis': 'exact-code-and-title'} for row in matching]
        elif source['year'] != 'undated' or archive_inventory != 'stanford-public-course-archives-2026-10-01':
            identity_key = source['code'] + '\0' + plain(source['title']) + '\0' + source['year'] + '\0' + source['url']
            if school_fields:
                identity_key += '\0' + json.dumps(school_fields, sort_keys=True)
            key = 'stanford:public-archive:' + digest(identity_key.encode())[:20]
            course = {'institution': 'Stanford University', 'course_key': key, 'course_record_id': key,
                      'code': source['code'], 'title': source['title'], 'description': '',
                      'subject_code': re.sub(r'\d.*$', '', source['code']), 'catalog_department': None,
                      'catalog_year': source['year'], 'source_year': source['year'], 'catalog_snapshot_date': CHECKED,
                      'source_url': source['url'], 'source_urls': [source['url']], 'knowledge_processed': False,
                      'offering_status': 'historical-official-course-archive',
                      'materials_research_status': 'Indexed-only explicit course bibliography metadata; live page not verified.',
                      'source_scope': 'Historical official course page identity from indexed metadata; not current catalog adoption.',
                      'source_course_identity_excerpt': identity, 'source_verification_status': 'indexed-only; live page not verified'}
            course.update(school_fields)
            if source['year'] == 'undated':
                course.update(offering_status='not-established', source_scope='Undated official indexed course identity; not a dated archive or established current offering or adoption.')
            archives.append(course)
            matches = [{'inventory': archive_inventory, 'course_key': key, 'code': source['code'], 'title': source['title'], 'match_basis': 'exact-code-and-title'}]
        else:
            continue
        materials = []
        for item in source['books']:
            role = item.get('role', 'not-stated')
            material = {'title': item['title'], 'authors': item.get('authors'), 'edition': item.get('edition'),
                        'isbn': item.get('isbn'), 'assignment_role': role, 'citation': item['citation'],
                        'role_evidence': role if role != 'not-stated' else None}
            for field in ['title', 'authors', 'edition', 'isbn']:
                if material.get(field) and not supported(material[field], item['citation']):
                    raise ValueError('Indexed bibliographic field absent from exact citation: ' + field)
            if 'citation_source_url' in item:
                material['citation_source_url'] = item['citation_source_url']
            materials.append(material)
        record = {'evidence_id': 'stanford-indexed-' + digest(('\0'.join([source['url'], source['code'], source['title'], source['year']])).encode())[:20], 'institution': 'Stanford University',
                  'source_url': source['url'], 'source_title': source['code'] + ': ' + source['title'],
                  'source_course_code': source['code'], 'source_course_title': source['title'], 'source_year': source['year'],
                  'source_course_identity_excerpt': identity, 'source_kind': 'official-indexed-course-reading-metadata',
                  'source_verification_status': 'indexed-only; live page not verified',
                  'evidence_excerpt': ' '.join(materials[0]['citation'].split()[:25]),
                  'evidence_location': 'Indexed official course source > explicit textbook or reference citation',
                  'matches': matches, 'materials': materials,
                  'gaps': ['Indexed-only official source excerpts; the native live page was not verified.', 'Native Stanford collection stopped on an access denial; no login or alternate access route was used.', 'Historical source years identify reading-list versions, not current adoption; complete reading lists are not established.'],
                  'acquisition_provenance': {'method': 'public-search-indexed-official-source-excerpt', 'checked_on': CHECKED, 'live_content_verified': False,
                                             'observation_sha256': digest(json.dumps(source, ensure_ascii=False, sort_keys=True).encode())}}
        checked_record(record)
        for material in materials:
            checked_material(material, record | {'checked_on': CHECKED, 'evidence_file': 'indexed-observations.json'}, matches[0])
        if any(row['evidence_id'] == record['evidence_id'] for row in records):
            raise ValueError('Indexed observations contain duplicate source identities')
        records.append(record)
    return records, archives


def collect(targets, urls, client):
    evidence, outcomes, candidates = [], [], []
    seen = set()
    pending = list(urls)
    while pending:
        url = pending.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            response = client.fetch(url)
        except ValueError as error:
            outcomes.append({'source_url': url, 'outcome': str(error)})
            break
        outcome = {'source_url': url, 'status': response['status'], 'body_sha256': response['body_sha256']}
        body = response['body']
        if response['status'] == 200:
            record = build_record(url, body, targets)
            books = parse_books(body)
            if record:
                evidence.append(record)
                outcome.update(outcome='supported-reading-source', course_code=record['source_course_code'], books=len(record['materials']))
            elif books:
                soup = BeautifulSoup(body, 'html.parser')
                candidates.append({'source_url': url, 'headers': [clean(node.get_text(' ', strip=True)) for node in soup.find_all(['title', 'h1', 'h2'])][:8], 'materials': books, 'body_sha256': response['body_sha256'], 'reason': 'Exact source course code/title join not established.'})
                outcome['outcome'] = 'unlinked-bibliography-candidate'
            else:
                outcome['outcome'] = 'no-supported-bibliography-parser-result'
            soup = BeautifulSoup(body, 'html.parser')
            for anchor in soup.find_all('a', href=True):
                label = clean(anchor.get_text(' ', strip=True))
                if not re.fullmatch(r'(?:course\s+)?(?:info(?:rmation)?|syllabus|textbooks?(?:\s+and\s+(?:recommended\s+)?readings?)?|texts|reading list|books)', label, re.I):
                    continue
                child = urljoin(response.get('final_url', url), anchor['href'])
                try:
                    validate_url(child)
                except ValueError:
                    continue
                if child.startswith(url) and child not in seen and child not in pending:
                    pending.append(child)
        else:
            outcome['outcome'] = 'source-unavailable'
        outcomes.append(outcome)
        if response['status'] in {401, 403, 429}:
            break
        if len(outcomes) % 25 == 0:
            print(json.dumps({'pages': len(outcomes), 'sources': len(evidence), 'books': sum(len(row['materials']) for row in evidence)}), flush=True)
    return evidence, outcomes, candidates


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--per-subject', type=int, default=40)
    parser.add_argument('--urls', type=Path)
    parser.add_argument('--indexed-observations', type=Path)
    parser.add_argument('--archive-output', type=Path)
    parser.add_argument('--archive-inventory', default='stanford-public-course-archives-2026-10-01')
    args = parser.parse_args()
    output = args.output
    owned_paths = [output, args.cache] + ([args.archive_output] if args.archive_output else [])
    for path in owned_paths:
        if any(parent.is_symlink() for parent in [path, *path.parents]):
            raise ValueError('Collection paths must not traverse symbolic links')
    for first in owned_paths:
        for second in owned_paths:
            if first is not second and (first.resolve() == second.resolve() or first.resolve() in second.resolve().parents):
                raise ValueError('Collection output, cache, and archive paths must not overlap')
    if output.is_symlink() or output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError('Output must be a new or empty regular directory')
    if args.cache.resolve() == output.resolve() or output.resolve() in args.cache.resolve().parents:
        raise ValueError('Private checkpoints must be outside public output')
    if args.per_subject < 1 or args.per_subject > 100:
        raise ValueError('Subject page limit must be 1 through 100')
    raw = (ROOT / 'data/expansion/course-inventory-2026-27/stanford-university.json.xz').read_bytes()
    targets = json.loads(lzma.decompress(raw))['courses']
    if args.indexed_observations:
        observations = json.loads(args.indexed_observations.read_text())
        if args.archive_inventory == 'stanford-public-course-archives-2026-10-01':
            records, archives = build_indexed(observations, targets)
        else:
            records, archives = build_indexed(observations, targets, archive_inventory=args.archive_inventory)
        if not args.archive_output or args.archive_output.is_symlink() or args.archive_output.exists() and any(args.archive_output.iterdir()):
            raise ValueError('A new or empty archive-output directory is required')
        fresh_outputs(output, args.archive_output)
        exclusive_json(output / 'evidence.json', {'format': 'topclass-reading-evidence-v1', 'checked_on': CHECKED, 'evidence': records})
        archive_payload = json.dumps({'institution': 'Stanford University', 'courses': archives}, ensure_ascii=False, indent=2).encode() + b'\n'
        archive_bytes = lzma.compress(archive_payload)
        with (args.archive_output / 'courses.json.xz').open('xb') as handle:
            handle.write(archive_bytes)
        archive_scope = 'Explicitly dated historical official course identities from indexed source excerpts; not current offerings or adoptions.'
        if args.archive_inventory != 'stanford-public-course-archives-2026-10-01':
            archive_scope = 'Dated historical and undated official indexed course identities; undated identities establish no offering date. Not current offerings or adoptions.'
        exclusive_json(args.archive_output / 'manifest.json', {'checked_on': CHECKED, 'institution': 'Stanford University', 'scope': archive_scope, 'source_years': sorted({row['source_year'] for row in archives}), 'files': [{'file': 'courses.json.xz', 'institution': 'Stanford University', 'collection': 'courses', 'records': len(archives), 'sha256': digest(archive_bytes), 'compressed_sha256': digest(archive_bytes), 'compressed_bytes': len(archive_bytes)}]})
        reading_manifest = {'checked_on': CHECKED, 'scope': 'Manually transcribed explicit indexed official course bibliography metadata; native live collection remains stopped.', 'source_records': len(records), 'book_mentions': sum(len(row['materials']) for row in records), 'course_keys': len({match['course_key'] for row in records for match in row['matches']}), 'historical_archive_course_rows': len(archives), 'indexed_only': True, 'files': [{'file': 'evidence.json', 'sha256': digest((output / 'evidence.json').read_bytes())}], 'observations_sha256': digest(args.indexed_observations.read_bytes())}
        if args.archive_inventory != 'stanford-public-course-archives-2026-10-01':
            reading_manifest.update(archive_inventory=args.archive_inventory, historical_archive_course_rows=sum(row['source_year'] != 'undated' for row in archives), undated_registered_course_rows=sum(row['source_year'] == 'undated' for row in archives), registered_archive_course_rows=len(archives))
        exclusive_json(output / 'manifest.json', reading_manifest)
        print(json.dumps({'sources': len(records), 'archive_rows': len(archives), 'books': sum(len(row['materials']) for row in records)}))
        return
    urls = json.loads(args.urls.read_text()) if args.urls else candidate_urls(targets, args.per_subject)
    client = PublicClient(args.cache, args.offline)
    evidence, outcomes, candidates = collect(targets, urls, client)
    fresh_outputs(output)
    exclusive_json(output / 'evidence.json', {'format': 'topclass-reading-evidence-v1', 'checked_on': CHECKED, 'evidence': evidence})
    exclusive_json(output / 'candidates.json', candidates)
    exclusive_json(output / 'outcomes.json', outcomes)
    manifest = {'format': 'topclass-public-course-reading-collection-v1', 'institution': 'Stanford University', 'checked_on': CHECKED,
                'scope': 'Selected registered subject course HTML routes and explicitly linked same-course bibliography metadata HTML pages; not all Stanford courses.',
                'inventory_sha256': digest(raw), 'initial_page_candidates': len(urls), 'pages_inspected': len(outcomes), 'network_requests_this_run': client.requests,
                'source_records': len(evidence), 'course_keys': len({match['course_key'] for row in evidence for match in row['matches']}),
                'book_mentions': sum(len(row['materials']) for row in evidence), 'unlinked_candidates': len(candidates),
                'outcome_counts': dict(Counter(row['outcome'] for row in outcomes)), 'stop': json.loads((args.cache / 'stop.json').read_text()) if (args.cache / 'stop.json').exists() else None,
                'files': [{'file': name, 'sha256': digest((output / name).read_bytes())} for name in ['evidence.json', 'candidates.json', 'outcomes.json']],
                'boundaries': ['Public HTML metadata only; no books, PDFs, authentication, model calls, or class schedules collected.', 'No parser result is not evidence that a course needs no books.', 'Checkpoints are private, hash-verified, and resumable; access denials and rate limits globally stop collection.']}
    exclusive_json(output / 'manifest.json', manifest)
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
