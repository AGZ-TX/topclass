import shutil
import subprocess
import unittest
from pathlib import Path


TEMPLATE = Path(__file__).resolve().parents[2] / 'docs/templates/bubble-map.html'


@unittest.skipUnless(shutil.which('node'), 'Node is required for interactive map regressions')
class BubbleMapHtmlTests(unittest.TestCase):
    def test_course_names_are_primary_complete_and_sorted_before_codes(self):
        script = r'''
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync(process.argv[1], 'utf8');
const source = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const nodes = new Map();
function node(tag) {
  return {tagName: tag, children: [], style: {}, attributes: {}, events: new Map(),
    append(...items) {this.children.push(...items)},
    replaceChildren(...items) {this.children = items},
    setAttribute(name, value) {this.attributes[name] = value},
    addEventListener(type, callback) {this.events.set(type, callback)}, focus() {}};
}
const context = vm.createContext({URL, Intl, console, MutationObserver: class {observe() {}},
  document: {createElement: node, getElementById(id) {
    if (!nodes.has(id)) nodes.set(id, node('div'));
    return nodes.get(id);
  }}, window: {addEventListener() {}}, location: new URL('https://preview.example/'),
  fetch: () => new Promise(() => {}), setTimeout() {}, clearTimeout() {}
});
vm.runInContext(source, context);
const title = 'Listening Closely to Bob Marley and the Wailers: Race, Religion and Radicalism in the Seventies';
const bubble = context.courseBubbleMap([{label: title, code: 'HISTORY 271B', count: 3}], () => {});
const card = bubble.children[0].children[0];
assert.equal(card.children[0].textContent, title);
assert.equal(card.children[0].className, 'course-bubble-name');
assert.equal(card.children[0].style.fontSize, '18px');
assert.equal(card.children[1].textContent, 'HISTORY 271B');
assert.equal(card.children[1].className, 'course-bubble-code');
assert.equal(card.attributes['aria-label'], title + ', HISTORY 271B, 3 documented books');
card.getBoundingClientRect = () => ({left: 0, right: 200, top: 0, bottom: 200, width: 200, height: 200});
card.querySelector = () => card.children[0];
card.children[0].style.fontSize = '22px';
card.children[0].getBoundingClientRect = () => {
  const size = parseFloat(card.children[0].style.fontSize);
  return {left: 100-size*4, right: 100+size*4, top: 80-size*2, bottom: 80+size*2};
};
card.children[1].getBoundingClientRect = () => ({left: 80, right: 120, top: 130, bottom: 140});
card.children[2].getBoundingClientRect = () => ({left: 80, right: 120, top: 150, bottom: 160});
nodes.get('content').querySelectorAll = () => [card];
context.fitCourseTitles();
assert.equal(card.children[0].style.fontSize, '17px');
assert.equal(context.displayField({id: 'needs-review', label: 'Needs classification review'}).label,
  'Unclassified courses');
const review = node('div');
context.appendReviewLabels(review, {review_needed: true, field_ids: ['needs-review']});
assert.equal(review.children[0].textContent, 'No supported discovery field yet');
assert.equal(context.classificationDetails({}), null);
const provenance = context.classificationDetails({classification: {
  methods: ['jev-source-metadata-candidate'], models: ['jev-1.13.0'],
  confidence_min: .95, confidence_max: .99, identity_warning: true,
  review_reasons: ['registrar_unverified'], human_reviewed: false
}});
function text(node) {return [node.textContent || '', ...node.children.map(text)].join(' ')}
const provenanceText = text(provenance);
assert(provenanceText.includes('jev-1.13.0'));
assert(provenanceText.includes('95% – 99%'));
assert(provenanceText.includes('Not human-reviewed'));
assert(provenanceText.includes('Course identity is not independently verified'));
assert(provenanceText.includes('Saved review reason: registrar unverified'));
assert(provenanceText.includes('not measured classification accuracy'));
const warning = node('div');
context.appendReviewLabels(warning, {review_needed: false, field_ids: ['computing'],
  classification: {identity_warning: true}});
assert.equal(warning.children[0].textContent, 'Course identity remains unverified');
const specialtyCourse = {code: 'CS1', title: 'Algorithm Design', books: [],
  expertise_tags: [{id: 'robotics', label: 'Robotics', basis: 'jev-source-metadata-candidate',
    confidence: .98, human_reviewed: false}], primary_expertise_ids: ['robotics']};
assert.equal(context.courseMatches(specialtyCourse, 'robotics'), true);
const specialty = node('div');
context.appendSpecialtyLabels(specialty, specialtyCourse);
assert(text(specialty).includes('Primary candidate · Robotics'));
assert(text(specialty).includes('98%'));
assert(text(specialty).includes('not source quotations'));
assert(text(specialty).includes('Not human-reviewed'));
const multiFieldCourse = {code: 'CS1', title: 'Algorithm Design', books: [],
  field_ids: ['computing', 'engineering'], review_needed: true,
  discovery_academic_areas: [{id: 'computing', label: 'Computing', basis: 'source-supported-multiple-fields'},
    {id: 'engineering', label: 'Engineering', basis: 'accepted-specialty-parent'}],
  classification: {primary_review_reasons: ['ambiguous-primary'], source_review_reasons: []}};
const fieldWarnings = node('div');
context.appendReviewLabels(fieldWarnings, multiFieldCourse);
assert.equal(fieldWarnings.children.length, 0);
assert.equal(context.courseMatches(multiFieldCourse, 'engineering'), true);
const fieldDetails = node('div');
context.appendDiscoveryFieldDetails(fieldDetails, multiFieldCourse);
assert(text(fieldDetails).includes('Computing'));
assert(text(fieldDetails).includes('Engineering'));
assert(text(fieldDetails).includes('unique primary field is not required'));
assert(text(fieldDetails).includes('not learned knowledge or task-fit guarantees'));
const sourceContext = node('div');
context.appendDiscoveryFieldDetails(sourceContext, {discovery_academic_areas: [{
  label: 'Humanities', basis: 'public-source-subject-evidence-candidate',
  source_status: 'public-secondary-course-metadata', edition_status: 'Unresolved edition conflict',
  anchor_candidates: [{quote: 'Literary criticism', source_urls: ['https://school.edu/course'],
    bibliographic_source_url: 'https://openlibrary.org/books/OL123M', bibliographic_candidate_isbn: '9780593511695'}]
}]});
assert(text(sourceContext).includes('Secondary public course metadata; not an official course source'));
assert(text(sourceContext).includes('Literary criticism'));
assert(text(sourceContext).includes('Unresolved edition conflict'));
assert(text(sourceContext).includes('Bibliographic ISBN candidate (not course-assigned): 9780593511695'));
const sourceAnchors = sourceContext.children[0].children.filter(item => item.tagName === 'a');
assert.equal(sourceAnchors.length, 2);
assert.equal(sourceAnchors[0].href, 'https://school.edu/course');
assert.equal(sourceAnchors[1].href, 'https://openlibrary.org/books/OL123M');
assert.equal(sourceAnchors[1].textContent, 'Open public catalog subject context ↗');
const audit = text(context.classificationDetails(multiFieldCourse));
assert(audit.includes('Raw primary-label uncertainty: ambiguous-primary'));
const sourceWarnings = node('div');
context.appendReviewLabels(sourceWarnings, {...multiFieldCourse,
  classification: {source_review_reasons: ['citation-parser-warning']}});
assert.equal(sourceWarnings.children[0].textContent, '1 saved source-record warnings');
vm.runInContext(`state.university = {id: 'test', name: 'Test University'};
state.field = null; state.search = '';
detail = async () => ({courses: [
 {code: 'A1', title: 'Zoology', field_ids: [], books: []},
 {code: 'Z1', title: 'Artificial Intelligence', field_ids: [], books: []}
]});`, context);
context.getCourses().then(courses => {
  assert.equal(courses[0].title, 'Artificial Intelligence');
  assert.equal(courses[1].title, 'Zoology');
}).catch(error => {console.error(error); process.exitCode = 1});
'''
        result = subprocess.run(['node', '-e', script, str(TEMPLATE)], text=True,
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_evidence_links_and_navigation_cancel_pending_search(self):
        script = r'''
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync(process.argv[1], 'utf8');
const source = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const nodes = new Map();
const timers = new Map();
let sequence = 0;
function node(tag) {
  return {tagName: tag, value: '', events: new Map(), append() {}, replaceChildren() {},
    addEventListener(type, callback) {this.events.set(type, callback)}, focus() {}};
}
const context = vm.createContext({URL, Intl, console, MutationObserver: class {observe() {}},
  document: {createElement: node, getElementById(id) {
    if (!nodes.has(id)) nodes.set(id, node('div'));
    return nodes.get(id);
  }}, window: {addEventListener() {}}, location: new URL('https://preview.example/'),
  fetch: () => new Promise(() => {}),
  setTimeout(callback) {timers.set(++sequence, callback); return sequence},
  clearTimeout(id) {timers.delete(id)}
});
vm.runInContext(source, context);
const original = 'http://eduapps.mit.edu/textbook/books.html?course=15.269';
assert.equal(context.safeLink(original, 'Source').tagName, 'a');
assert.equal(context.safeLink(original, 'Source').href, original);
assert.equal(context.safeLink('https://example.edu/readings', 'Source').tagName, 'a');
for (const url of ['javascript:alert(1)', 'https://user:secret@example.edu/',
  'https://example.edu/?token=secret', 'https://example.edu/?X-Amz-Signature=secret',
  'https://example.edu/?X-Goog-Credential=secret']) {
  assert.equal(context.safeLink(url, 'Source').tagName, 'span');
}
vm.runInContext('render = () => {}', context);
nodes.get('search').value = 'pending query';
nodes.get('search').events.get('input')();
assert.equal(timers.size, 1);
context.navigate({course: {id: 'course:1'}});
assert.equal(timers.size, 0);
nodes.get('search').value = 'pending query';
nodes.get('search').events.get('input')();
assert.equal(timers.size, 1);
nodes.get('back').events.get('click')();
assert.equal(timers.size, 0);
'''
        result = subprocess.run(['node', '-e', script, str(TEMPLATE)], text=True,
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
