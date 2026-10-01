from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from bs4 import BeautifulSoup

try:
    from .stanford_public_readings import atomic_json, exclusive_json, fresh_outputs
    from .reading_enrichment import checked_record, checked_material, plain
except ImportError:
    from stanford_public_readings import atomic_json, exclusive_json, fresh_outputs
    from reading_enrichment import checked_record, checked_material, plain


BASE = 'https://continuingstudies.stanford.edu'
CHECKED = '2026-10-01'
LIST_URL = BASE + '/courses/courses-by-course-code'
INVENTORY = 'stanford-continuing-courses-2026-10-01'


def digest(value):
    return hashlib.sha256(value).hexdigest()


def clean(value):
    return ' '.join(value.split())


def validate_url(url):
    parts = urlsplit(url)
    if parts.scheme != 'https' or parts.hostname != 'continuingstudies.stanford.edu' or parts.username or parts.password or parts.port not in {None, 443} or parts.query or parts.fragment:
        raise ValueError('Only public native Continuing Studies HTTPS metadata URLs are allowed')
    if parts.path not in {'/sitemap.xml', '/robots.txt', '/courses/courses-by-course-code'} and not re.fullmatch(r'/courses/(?:detail|(?:liberal-arts-and-sciences|creative-writing|professional-and-personal-development)/[a-z0-9-]+)/\d{5}_[A-Z]+-[A-Za-z0-9-]+', parts.path):
        raise ValueError('Only the public discovery list, sitemap, and course metadata routes are allowed')
    return url


def validate_paths(output, courses, cache):
    paths = [output, courses, cache]
    for path in paths:
        if any(part.is_symlink() for part in [path, *path.parents]):
            raise ValueError('Collection paths must not traverse symlinks')
    for first in paths:
        for second in paths:
            if first is not second and (first.resolve() == second.resolve() or first.resolve() in second.resolve().parents):
                raise ValueError('Collection paths must not overlap')
    for path in [output, courses]:
        if path.exists() and (not path.is_dir() or any(path.iterdir())):
            raise ValueError('Snapshot output must be new or empty')


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        validate_url(new_url)
        return super().redirect_request(request, response, code, message, headers, new_url)


class PublicClient:
    def __init__(self, cache, offline=False):
        if any(part.is_symlink() for part in [cache, *cache.parents]):
            raise ValueError('Private cache must not traverse symlinks')
        cache.mkdir(parents=True, exist_ok=True)
        self.cache, self.offline, self.requests = cache, offline, 0
        self.opener = build_opener(SafeRedirect())

    def fetch(self, url):
        validate_url(url)
        path = self.cache / (digest(url.encode()) + '.json')
        if path.is_symlink():
            raise ValueError('Cache entry must not be a symlink')
        if path.exists():
            result = json.loads(path.read_text())
            if result['url'] != url or digest(result['body'].encode()) != result['body_sha256']:
                raise ValueError('Cached metadata integrity failure')
            return result
        if (self.cache / 'stop.json').exists():
            raise ValueError('Stopped on an earlier access denial')
        if self.offline:
            raise ValueError('Offline cache entry is missing')
        time.sleep(0.3)
        self.requests += 1
        result = {'url': url, 'status': None, 'body': '', 'checked_on': CHECKED}
        try:
            with self.opener.open(Request(url, headers={'User-Agent': 'Topclass public course reading metadata research'}), timeout=25) as response:
                validate_url(response.url)
                if response.headers.get_content_type() not in {'text/html', 'application/xhtml+xml', 'application/xml', 'text/xml', 'text/plain'}:
                    raise ValueError('Unsupported metadata content type')
                raw = response.read(3_000_001)
                if len(raw) > 3_000_000:
                    raise ValueError('Metadata response exceeds size limit')
                result.update(status=response.status, final_url=response.url, body=raw.decode(response.headers.get_content_charset() or 'utf-8', errors='replace'))
        except HTTPError as error:
            result['status'] = error.code
        except (OSError, ValueError) as error:
            result['error'] = str(error)
        result['body_sha256'] = digest(result['body'].encode())
        if result['status'] in {401, 403, 429} or re.search(r'<title>\s*(?:Request Rejected|Access Denied)', result['body'], re.I):
            result['access_denied'] = True
            atomic_json(self.cache / 'stop.json', {'url': url, 'status': result['status'], 'reason': 'Access denied or rate limited'})
        atomic_json(path, result)
        return result


def discover(body):
    if body.lstrip().startswith('<?xml'):
        if re.search(r'<!DOCTYPE|<!ENTITY', body, re.I):
            raise ValueError('Sitemap entities are not allowed')
        values = [node.text or '' for node in ET.fromstring(body).iter() if node.tag.rsplit('}', 1)[-1] == 'loc']
    else:
        soup = BeautifulSoup(body, 'html.parser')
        values = [urljoin(BASE, node['href']) for node in soup.find_all('a', href=True)]
    found = set()
    for url in values:
        try:
            validate_url(url)
        except ValueError:
            continue
        if re.search(r'/\d{5}_[A-Z]+-[A-Za-z0-9-]+$', url):
            found.add(url)
    return sorted(found)


def parse_course(body, url):
    validate_url(url)
    soup = BeautifulSoup(body, 'html.parser')
    code_node = soup.select_one('h3 span.code')
    if code_node is None:
        raise ValueError('No supported literal course header')
    code = clean(code_node.get_text(' ', strip=True)).rstrip('—- ').strip()
    identity = clean(code_node.parent.get_text(' ', strip=True))
    title = identity[len(clean(code_node.get_text(' ', strip=True))):].strip()
    course_id = urlsplit(url).path.rsplit('/', 1)[1]
    if plain(code) != plain(course_id.split('_', 1)[1]):
        raise ValueError('URL identity does not match literal course code')
    year = course_id[:4]
    key = 'stanford:continuing:' + course_id
    course = {'institution': 'Stanford University', 'course_key': key, 'course_record_id': course_id,
              'code': code.replace(' ', ''), 'title': title, 'description': '', 'school': 'Stanford Continuing Studies',
              'subject_code': code.split(' ', 1)[0], 'catalog_department': None, 'catalog_year': year,
              'source_year': year, 'source_year_basis': 'Public course identifier prefix; not an inferred term schedule',
              'catalog_snapshot_date': CHECKED, 'source_url': url, 'source_urls': [url], 'knowledge_processed': False,
              'source_course_identity_excerpt': identity, 'source_scope': 'Public Continuing Studies nondegree course metadata; distinct from undergraduate and graduate degree catalogs.',
              'offering_status': 'public-continuing-studies-course-listing', 'degree_status': 'nondegree',
              'materials_research_status': 'Public course metadata inspected; complete reading-list coverage not established.'}
    materials, gaps = [], []
    heading = soup.find(lambda tag: tag.name == 'h4' and clean(tag.get_text()).lower() == 'textbooks for this course:')
    if heading is None:
        return course, [], ['Course book metadata not established: no supported textbook section.']
    for block in heading.parent.find_all('div', recursive=False):
        fragments = re.split(r'<br\s*/?>', str(block), flags=re.I)
        for fragment in fragments:
            item = BeautifulSoup(fragment, 'html.parser')
            citation = clean(item.get_text(' ', strip=True))
            if not citation:
                continue
            titles = [clean(node.get_text(' ', strip=True)) for node in item.find_all(['i', 'em'])]
            if len(titles) != 1 or len(citation) > 1200:
                gaps.append('Unparsed textbook entry retained: ' + citation[:1200])
                continue
            book_title = titles[0]
            if re.search(r'^(?:See syllabus|Please read|Students will be assigned|Select (?:one|a)|Choose (?:one|a))\b', book_title, re.I):
                gaps.append('Unparsed textbook entry retained: ' + citation)
                continue
            author_prefix = citation.split(book_title, 1)[0]
            role_match = re.match(r'^\((Required|Optional|Recommended)\)', citation, re.I)
            role = role_match.group(1).lower() if role_match else 'not-stated'
            authors = re.sub(r'^\((Required|Optional|Recommended|Choice)\)\s*', '', author_prefix, flags=re.I).rstrip(' ,') or None
            isbn = re.search(r'\bISBN\s*([0-9Xx][0-9Xx -]{8,24})', citation)
            edition = re.search(r'\b(?:\d+(?:st|nd|rd|th)|[Ff]irst|[Ss]econd|[Tt]hird)\s+[Ee]dition\b', citation)
            materials.append({'title': book_title, 'authors': authors, 'edition': edition.group(0) if edition else None,
                              'isbn': isbn.group(1).strip() if isbn else None, 'assignment_role': role, 'citation': citation,
                              'role_evidence': role_match.group(1) if role_match else None})
    if not materials and not gaps:
        gaps.append('No named book parsed from textbook section; this is not a no-textbook finding.')
    return course, materials, gaps


def collect(client):
    outcomes, candidates, courses, evidence = [], [], [], []
    discovered = {}
    for url in [LIST_URL, BASE + '/sitemap.xml']:
        response = client.fetch(url)
        outcomes.append({key: value for key, value in response.items() if key != 'body'})
        if response.get('access_denied'):
            return courses, evidence, outcomes, candidates
        if response['status'] == 200:
            for source in discover(response['body']):
                course_id = urlsplit(source).path.rsplit('/', 1)[1]
                discovered.setdefault(course_id, source)
    if len(discovered) > 2000:
        raise ValueError('Discovered course metadata exceeds bounded collection limit')
    for course_id, url in sorted(discovered.items()):
        response = client.fetch(url)
        outcome = {key: value for key, value in response.items() if key != 'body'}
        outcomes.append(outcome)
        if response.get('access_denied'):
            break
        if response['status'] != 200:
            continue
        try:
            course, materials, gaps = parse_course(response['body'], url)
        except ValueError as error:
            outcome['parser_gap'] = str(error)
            continue
        courses.append(course)
        if gaps:
            candidates.append({'course_key': course['course_key'], 'source_url': url, 'gaps': gaps})
        if materials:
            match = {'inventory': INVENTORY, 'course_key': course['course_key'], 'code': course['code'], 'title': course['title'], 'match_basis': 'exact-code-and-title'}
            record = {'evidence_id': 'stanford-continuing-' + digest(course_id.encode())[:20], 'institution': 'Stanford University',
                      'source_url': url, 'source_title': course['source_course_identity_excerpt'], 'source_course_code': course['code'],
                      'source_course_title': course['title'], 'source_course_identity_excerpt': course['source_course_identity_excerpt'],
                      'source_year': course['source_year'], 'source_kind': 'official-course-reading-metadata',
                      'evidence_excerpt': ' '.join(materials[0]['citation'].split()[:25]), 'evidence_location': 'Public course metadata > Textbooks for this course',
                      'matches': [match], 'materials': materials, 'gaps': gaps + ['Continuing Studies nondegree source; not a degree-program course or complete current reading list.'],
                      'acquisition_provenance': {'method': 'public-native-html-course-metadata', 'checked_on': CHECKED, 'body_sha256': response['body_sha256']}}
            checked_record(record)
            for material in materials:
                checked_material(material, record | {'checked_on': CHECKED, 'evidence_file': 'evidence.json'}, match)
            evidence.append(record)
        if len(courses) % 25 == 0:
            print(json.dumps({'courses': len(courses), 'book_sources': len(evidence), 'books': sum(len(row['materials']) for row in evidence)}), flush=True)
    return courses, evidence, outcomes, candidates


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--courses-output', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    validate_paths(args.output, args.courses_output, args.cache)
    client = PublicClient(args.cache, args.offline)
    courses, evidence, outcomes, candidates = collect(client)
    validate_paths(args.output, args.courses_output, args.cache)
    fresh_outputs(args.output, args.courses_output)
    discovery = {'list_url': LIST_URL, 'sitemap_url': BASE + '/sitemap.xml', 'course_urls': [row['source_url'] for row in courses],
                 'source_course_ids': [row['course_record_id'] for row in courses], 'robots_url': BASE + '/robots.txt',
                 'scope': 'Only actual public linked course metadata; excluded notify, wait-list, login, and book routes.'}
    for name, payload in [('evidence.json', {'format': 'topclass-reading-evidence-v1', 'checked_on': CHECKED, 'evidence': evidence}), ('source-outcomes.json', outcomes), ('candidates.json', candidates), ('discovery.json', discovery)]:
        exclusive_json(args.output / name, payload)
    raw = lzma.compress((json.dumps({'institution': 'Stanford University', 'courses': courses}, ensure_ascii=False, indent=2) + '\n').encode())
    with (args.courses_output / 'courses.json.xz').open('xb') as handle:
        handle.write(raw)
    exclusive_json(args.courses_output / 'manifest.json', {'institution': 'Stanford University', 'checked_on': CHECKED,
                   'scope': 'Public Stanford Continuing Studies nondegree course identities, not the degree-program catalog.',
                   'files': [{'file': 'courses.json.xz', 'institution': 'Stanford University', 'collection': 'courses', 'records': len(courses), 'sha256': digest(raw), 'compressed_sha256': digest(raw), 'compressed_bytes': len(raw)}]})
    manifest = {'institution': 'Stanford University', 'checked_on': CHECKED, 'scope': 'Public Continuing Studies course-linked textbook metadata; nondegree scope, no book files or term schedules.',
                'source_records': len(evidence), 'book_mentions': sum(len(row['materials']) for row in evidence), 'courses': len(courses), 'network_requests_this_run': client.requests,
                'stop': json.loads((args.cache / 'stop.json').read_text()) if (args.cache / 'stop.json').exists() else None,
                'parser_sha256': digest(Path(__file__).read_bytes()),
                'files': [{'file': name, 'sha256': digest((args.output / name).read_bytes())} for name in ['evidence.json', 'source-outcomes.json', 'candidates.json', 'discovery.json']]}
    exclusive_json(args.output / 'manifest.json', manifest)
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
