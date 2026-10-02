import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bibliography_display import display_identity
from education_selection import acquisition_plan


class BibliographyDisplayTests(unittest.TestCase):
    def identity(self, **values):
        return {'title': 'Source book', 'authors': 'Scholar', 'edition': '2', 'isbn': '', 'key': 'raw-source-key'} | values

    def test_structured_title_is_displayed_without_changing_citation_identity(self):
        material = {'resource_title': 'Signals, Systems and Inference'}
        original = self.identity(title='Signals, Systems and Inference / Oppenheim / ISBN 9780133943283')
        saved = copy.deepcopy(original)
        display = display_identity(material, original)
        self.assertEqual(display['title'], 'Signals, Systems and Inference')
        self.assertEqual(original, saved)
        self.assertEqual(display['key'], original['key'])

    def test_library_control_tag_and_duplicate_name_are_display_only(self):
        original = self.identity(authors='Sedra, Adel S [author]$$QSedra, Adel S')
        self.assertEqual(display_identity({}, original)['authors'], 'Sedra, Adel S')
        self.assertIn('$$Q', original['authors'])

    def test_unknown_edition_marker_is_not_presented_as_an_edition(self):
        original = self.identity(edition='NA')
        self.assertEqual(display_identity({}, original)['edition'], '')
        self.assertEqual(original['edition'], 'NA')

    def test_supplementary_reading_does_not_become_a_purchase_requirement(self):
        course = {'course': {'id': 'course:robotics'}, 'selection_role': 'must-have', 'prerequisites': 'Not mapped',
                  'program_core_or_elective': 'Not mapped', 'materials_evidence': [{'status': 'found', 'materials': [
                      {'material_type': 'book', 'title': 'Motor Reference', 'assignment_role': 'supplementary'}]}]}
        result = acquisition_plan([course], [])[0][0]
        self.assertEqual(result['topclass_priority'], 'supplemental')
        self.assertEqual(result['assignments'][0]['evidence']['assignment_role'], 'supplementary')

    def test_citation_alias_is_removed_only_when_original_citation_binds_it(self):
        original = self.identity(authors='FPE] = Franklin, Gene, J. David Powell, and Abbas Emami–Naeini')
        self.assertEqual(display_identity({}, original)['authors'], original['authors'])
        material = {'citation': '[FPE] = Franklin, Gene, J. David Powell, and Abbas Emami–Naeini. Feedback Control.'}
        self.assertEqual(display_identity(material, original)['authors'], 'Franklin, Gene, J. David Powell, and Abbas Emami–Naeini')

    def test_acquisition_preserves_original_evidence_and_unknown_edition(self):
        material = {'resource_type': 'book', 'resource_title': 'Signals, Systems and Inference',
                    'source_title_or_citation': 'Signals, Systems and Inference / Oppenheim / ISBN 9780133943283',
                    'author': 'Oppenheim', 'isbn': '9780133943283'}
        course = {'course': {'id': 'course:signals'}, 'selection_role': 'supplemental', 'prerequisites': 'Not mapped',
                  'program_core_or_elective': 'Not mapped', 'materials_evidence': [{'status': 'found', 'materials': [material]}]}
        result = acquisition_plan([course], [])[0][0]
        self.assertEqual(result['display_identity']['title'], material['resource_title'])
        self.assertEqual(result['identity_candidate']['title'], material['source_title_or_citation'])
        self.assertEqual(result['assignments'][0]['evidence'], material)
        self.assertEqual(result['display_identity']['edition'], '')
        self.assertTrue(result['verify_before_deduplicating'])
