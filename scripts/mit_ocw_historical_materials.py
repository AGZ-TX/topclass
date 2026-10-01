#!/usr/bin/env python3
"""Build a historical, source-scoped MIT OCW material ledger for 21L.017."""
from __future__ import annotations

import hashlib
import json
import lzma
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/expansion/mit-cmu-materials-2026-27/mit-ocw-21l017-spring-2008"
COURSE_KEY = "mit:d3e471c54175"
CODE = "21L.017"
CATALOG_TITLE = "The Art of the Probable"
SYLLABUS_URL = "https://ocw.mit.edu/courses/21l-017-the-art-of-the-probable-literature-and-probability-spring-2008/pages/syllabus/"
READINGS_URL = "https://ocw.mit.edu/courses/21l-017-the-art-of-the-probable-literature-and-probability-spring-2008/pages/readings/"
CURRENT_LISTING_URL = "https://student.mit.edu/catalog/m21La.html"
CHECKED_ON = "2026-09-28"

# Work keys intentionally collapse repeated citations to the same work within
# this historical source while `occurrences` preserves each page and role.
PURCHASED = [
    ("sophocles-oedipus-rex", "Oedipus Rex (in The Three Theben Plays)", "Sophocles",
     "Introduction by Bernard Knox; translated by Robert Fagles. Penguin Classics, 2000.", "9780140444254"),
    ("shakespeare-hamlet", "Hamlet", "William Shakespeare",
     "Penguin Classics, 2005.", "9788589533386"),
    ("pope-essay-on-man", "Essay on Man and Other Poems", "Alexander Pope",
     "Dover Publications, 1994.", "9780486280530"),
    ("voltaire-candide", "Candide", "Voltaire",
     "Translated by John Butt. Penguin Classics, 1950.", "9780140440041"),
    ("sterne-sentimental-journey", "A Sentimental Journey", "Lawrence Sterne",
     "Penguin Classics, 2002.", "9780140437799"),
    ("dostoevsky-notes-underground", "Notes From Underground (in Notes from Underground, The Double and Other Stories)", "Fyodor Dostoevsky",
     "Edited by D. A. Martinsen; translated by C. Garnett. Barnes Noble Classics, 2003.", "9781593080372"),
    ("wells-island-moreau", "The Island of Dr. Moreau", "H. G. Wells",
     "Signet Classics, 2005.", "9780451529893"),
    ("pynchon-crying-lot-49", "The Crying of Lot 49", "Thomas Pynchon",
     "Harper Perennial, 2006.", "9780060913076"),
    ("stoppard-rosencrantz", "Rosencrantz and Guildenstern are Dead", "Tom Stoppard",
     "Grove Press, 1994.", "9780802132758"),
]

# Each record is an individually listed reading item, not a claim that the
# resource was downloaded. `kind` describes the unit actually listed.
READINGS: list[dict[str, Any]] = [
    {"week":"Week 1", "key":"sophocles-oedipus-rex", "title":"Oedipus Rex (in The Three Theben Plays)", "author":"Sophocles", "kind":"book", "isbn":"9780140444254", "citation":"Sophocles, Oedipus Rex, in The Three Theben Plays; Penguin Classics, 2000.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 1", "key":"aristotle-physics", "title":"Aristotle’s Physics, Book II, chapters 1–9", "author":"Aristotle", "kind":"chapter/excerpt", "citation":"Extracts from Book II, chapters 1–9; translated by R. P. Hardie and R. K. Gaye; adapted, revised, and edited by Prof. A. C. Kibel; PDF linked by OCW.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 2", "key":"shakespeare-hamlet", "title":"Hamlet", "author":"William Shakespeare", "kind":"book", "isbn":"9788589533386", "citation":"Shakespeare, Hamlet; Penguin Classics, 2005.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 2", "key":"cardano-gambling-scholar", "title":"Book on Games and Chances selections (in Cardano, The Gambling Scholar)", "author":"Gerolamo Cardano", "kind":"chapter/excerpt", "citation":"Sections 11, 14, 15, and 20 from Book on Games and Chances, in Oystein Ore, Cardano, The Gambling Scholar; translated by Sydney Henry Gould; pp. 194–196, 202–203, and 215–219.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 2", "key":"pascal-provincial-letters", "title":"Penseés and The Provincial Letters selections", "author":"Blaise Pascal", "kind":"chapter/excerpt", "citation":"Translated by Thomas M’Crie; The Modern Library, 1941; pp. 380–383 and 388–393, Provincial Letters 5 and 6 (excerpts); PDF linked by OCW.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 2", "key":"pascal-fermat-source-book-math", "title":"Pascal–Fermat correspondence on the Problem of Points (in A Source Book in Mathematics)", "author":"Blaise Pascal and Pierre Fermat", "kind":"correspondence/chapter", "isbn":"9780486646909", "citation":"Letters of July 29, August 24, and August 29, in A Source Book in Mathematics; translated by Vera Stanford; edited by D. E. Smith; Dover, 1984.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 2", "key":"pascal-fermat-games-gods-gambling", "title":"Pascal–Fermat correspondence (in Games, Gods and Gambling)", "author":"Blaise Pascal and Pierre Fermat", "kind":"correspondence/chapter", "isbn":"9780486400235", "citation":"Letters of September 25 and October 27, in Games, Gods and Gambling; translated by Maxine Merrington; edited by F. N. David; Dover, 1998.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 2", "key":"pascal-pensees-other-writings", "title":"“Discourse Concerning the Machine” (in Penseés and Other Writings)", "author":"Blaise Pascal", "kind":"chapter/excerpt", "isbn":"9780192829900", "citation":"Chapter XLV in Penseés and Other Writings; Oxford University Press, 1995; pp. 153–158.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 3", "key":"newton-natural-philosophy-opticks", "title":"Newton selections on natural philosophy, letters, and Opticks", "author":"Isaac Newton", "kind":"course PDF/excerpt", "citation":"Selections from “The Method of Natural Philosophy,” “Collected Letters,” and “The Third Book of Opticks, Part I”; PDF linked by OCW.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 3", "key":"leibniz-selections", "title":"“Preface to the General Sciences” (in Leibniz: Selections)", "author":"Gottfried Wilhelm Leibniz", "kind":"chapter/excerpt", "isbn":"9780684125510", "citation":"Edited by Philip P. Wiener; Charles Scribner’s Sons, 1951; pp. 12–16.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 3", "key":"leibniz-theodicy-abridgement", "title":"“Abridgement of the Argument” (in Theodicy)", "author":"Gottfried Wilhelm Leibniz", "kind":"chapter/excerpt", "citation":"Translated by G. M. Duncan, 1890; adapted and emended by Prof. A. C. Kibel; PDF linked by OCW.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 3", "key":"pope-essay-on-man", "title":"Essay on Man excerpts", "author":"Alexander Pope", "kind":"poem/excerpt", "citation":"Excerpts from An Essay on Man, 1734; PDF linked by OCW.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 3", "key":"art-of-conjecturing", "title":"“Preface to Franciscus van Schooten” (in The Art of Conjecturing)", "author":"Christiaan Huygens", "kind":"chapter/excerpt", "isbn":"9780801882357", "citation":"In Jacob Bernoulli, The Art of Conjecturing, Together with Letter to a Friend on Sets in Court Tennis; translated by Edith Dudley Sylla; Johns Hopkins University Press, 2005; pp. 131–134.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 3", "key":"de-moivre-doctrine-chances", "title":"The Doctrine of Chances selections", "author":"Abraham de Moivre", "kind":"book excerpt", "citation":"Excerpt from The Doctrine of Chances: or, A Method of Calculating the Probabilities of Events in Play, 3rd edition, 1756; PDF linked by OCW.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 4", "key":"port-royal-logic", "title":"Logic, or The Art of Thinking (Port-Royal Logic) selections", "author":"Pierre Nicole and Antoine Arnauld", "kind":"book chapter/excerpt", "isbn":"9780521483940", "citation":"Translated by Jill Vance Buroker; Cambridge University Press, 1996; pp. 262–265 and 272–275, part four, chapters 13, 15, and 16.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 4", "key":"leibniz-selections", "title":"Leibniz: Selections excerpts", "author":"Gottfried Wilhelm Leibniz", "kind":"book excerpt", "isbn":"9780684125510", "citation":"Edited by Philip P. Wiener; Charles Scribner’s Sons, 1951; pp. 82–83, 85–87, and 94–96.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 4", "key":"leibniz-philosophical-writings", "title":"“Necessary and Contingent Truths” (in Leibniz: Philosophical Writings)", "author":"Gottfried Wilhelm Leibniz", "kind":"book chapter/excerpt", "isbn":"9780460119054", "citation":"Edited by G. H. R. Parkinson; Dent, Rowman and Littlefield, 1983; pp. 96–105.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 4", "key":"voltaire-candide", "title":"Candide", "author":"Voltaire", "kind":"book", "isbn":"9780140440041", "citation":"Translated by John Butt; Penguin Classics, 1950.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 4", "key":"voltaire-philosophical-dictionary", "title":"Selected entries from Philosophical Dictionary", "author":"Voltaire", "kind":"book chapter/excerpt", "isbn":"9780140442571", "citation":"Entries “Bien (tout est): All is good,” “Certain, certitude: Certain, certainty,” and “Nécessaire: Necessary”; edited and translated by Theodore Besterman; Penguin, 1984; pp. 68–74, 105–107, and 323–325.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 5–6", "key":"hume-enquiries", "title":"“Of Probability” (in Enquiries Concerning Human Understanding and Concerning the Principles of Morals)", "author":"David Hume", "kind":"book section", "isbn":"9780198245360", "citation":"3rd edition; edited by L. A. Selby-Bigge and P. H. Nidditch; Oxford University Press, 1975; pp. 56–59, section VI.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 5–6", "key":"hume-treatise-human-nature", "title":"A Treatise of Human Nature selections", "author":"David Hume", "kind":"book sections", "isbn":"9780198245889", "citation":"2nd edition; edited by L. A. Selby-Bigge and P. H. Nidditch; Oxford University Press, 1978; pp. 74–107 and 124–141, book I, part III, sections II–XIII and XI–XII.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 5–6", "key":"sterne-sentimental-journey", "title":"A Sentimental Journey", "author":"Lawrence Sterne", "kind":"book", "isbn":"9780140437799", "citation":"Penguin Classics, 2002.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 5–6", "key":"hume-basic-outline", "title":"Hume: Basic Outline", "author":"Not stated", "kind":"course handout/PDF", "citation":"Listed for Prof. Kibel’s students; PDF linked by OCW.", "role":"section-specific reading for Prof. Kibel’s students"},
    {"week":"Weeks 5–6", "key":"hume-treatise-human-nature", "title":"“Of Personal Identity” (in A Treatise of Human Nature)", "author":"David Hume", "kind":"book section", "isbn":"9780198245889", "citation":"For Prof. Raman’s students; 2nd edition; edited by L. A. Selby-Bigge and P. H. Nidditch; Oxford University Press, 1978; book 1, part IV, section VI, pp. 251–262.", "role":"section-specific reading for Prof. Raman’s students"},
    {"week":"Weeks 6–7", "key":"wordsworth-major-works", "title":"“The Thorn” (in William Wordsworth: The Major Works)", "author":"William Wordsworth", "kind":"poem/chapter", "isbn":"9780199536863", "citation":"Edited by Stephen Gill; Oxford University Press, 2008; pp. 59–66.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 6–7", "key":"coleridge-rime", "title":"“The Rime of the Ancient Mariner” (in The Rime of the Ancient Mariner and Other Poems)", "author":"Samuel Taylor Coleridge", "kind":"poem/book selection", "isbn":"9780486272665", "citation":"Dover Publications, 1992; a Project Gutenberg version is linked by OCW.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 6–7", "key":"byron-don-juan", "title":"Don Juan, Canto II, stanzas 1–108 (in Lord Byron: The Major Works)", "author":"Lord Byron", "kind":"poem/book selection", "isbn":"9780199537334", "citation":"Edited by Jerome J. McGann; Oxford University Press, 2008; a Project Gutenberg version is linked by OCW.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 6–7", "key":"hartley-observations-on-man", "title":"“To Explain the Nature of Assent and Dissent…” (in Observations on Man)", "author":"David Hartley", "kind":"book chapter/excerpt", "citation":"Chapter III, section II, proposition 86; Scholarly Facsimiles, 1966 reproduction of 1749 edition; pp. 324–334.", "role":"optional reading"},
    {"week":"Weeks 6–7", "key":"wordsworth-tintern-abbey", "title":"“Lines, Composed a Few Miles above Tintern Abbey…”", "author":"William Wordsworth", "kind":"poem/course PDF", "citation":"For Prof. Kibel’s students; dated July 13, 1798; PDF linked by OCW.", "role":"section-specific reading for Prof. Kibel’s students"},
    {"week":"Week 8", "key":"art-of-conjecturing", "title":"“The Use and Application of the Preceding Doctrine…” (in The Art of Conjecturing)", "author":"Jacob Bernoulli", "kind":"book chapter/excerpt", "isbn":"9780801882357", "citation":"Part Four; translated by Edith Dudley Sylla; Johns Hopkins University Press, 2005; pp. 315–339.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 8", "key":"bayes-essay", "title":"“An Essay towards solving a Problem in the Doctrine of Chances” with Prof. Raman’s notes", "author":"Thomas Bayes; notes by Prof. Raman", "kind":"primary-source essay/course PDF", "citation":"Essay with Prof. Raman’s notes; PDF linked by OCW.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 8–9", "key":"quetelet-treatise-man", "title":"A Treatise on Man and the Development of His Faculties selections", "author":"M. A. Quetelet", "kind":"book excerpt/course PDF", "citation":"William and Robert Chambers, 1842; pp. iii–x, 98–101, 103–105; preface, book four chapter I.2–I.3 and chapter II; PDF linked by OCW.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 8–9", "key":"bernoulli-measurement-risk", "title":"“Exposition of a New Theory on the Measurement of Risk”", "author":"Daniel Bernoulli", "kind":"journal article", "citation":"Translated by Dr. Louise Sommer; Econometrica 22, no. 1 (January 1954): 23–36.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 8–9", "key":"dostoevsky-notes-underground", "title":"“Notes From Underground” (in Notes from Underground, The Double and Other Stories)", "author":"Fyodor Dostoevsky", "kind":"book chapter", "isbn":"9781593080372", "citation":"Edited by D. A. Martinsen; translated by C. Garnett; Barnes Noble Classics, 2003; public-domain PDF version linked by OCW.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 8–9", "key":"hooper-credibility-testimony", "title":"“A Calculation of the Credibility of Human Testimony”", "author":"George Hooper", "kind":"primary-source essay/PDF", "citation":"1699; PDF linked by OCW.", "role":"optional reading"},
    {"week":"Weeks 8–9", "key":"bentham-mill-excerpts", "title":"Bentham, An Introduction to the Principles of Morals and Legislation, and Mill, Utilitarianism (excerpts)", "author":"Jeremy Bentham and John Stuart Mill", "kind":"book excerpts/course PDF", "citation":"Excerpts from Bentham (1789) and Mill (1861); PDF linked by OCW.", "role":"optional reading"},
    {"week":"Weeks 9–10", "key":"darwin-origin-species", "title":"The Origin of Species selections", "author":"Charles Darwin", "kind":"book excerpt/course PDF", "citation":"Excerpts from the 6th edition, 1872, modified slightly for continuity; PDF linked by OCW.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 9–10", "key":"darwin-descent-man", "title":"Descent of Man, chapter XXI excerpt", "author":"Charles Darwin", "kind":"book excerpt/course PDF", "citation":"Chapter XXI, “General Summary and Conclusion,” abridged and elided for continuity, 1871; PDF linked by OCW.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 9–10", "key":"wells-island-moreau", "title":"The Island of Dr. Moreau", "author":"H. G. Wells", "kind":"book", "isbn":"9780451529893", "citation":"Signet Classics, 2005.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Weeks 9–10", "key":"arbuthnot-divine-providence", "title":"“An Argument for Divine Providence…”", "author":"John Arbuthnot", "kind":"journal article/primary source", "citation":"“An Argument for Divine Providence, taken from the constant Regularity observ’d in the Births of both Sexes.” Philosophical Transactions of the Royal Society of London 27 (1710): 186–190; PDF linked by OCW; typeset version courtesy of Peter M. Lee, used with permission.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 11", "key":"borges-labyrinths", "title":"Selected stories (in Labyrinths: Selected Stories & Other Writings)", "author":"Jorge Luis Borges", "kind":"book stories", "isbn":"9780811216999", "citation":"“The Garden of Forking Paths,” “The Lottery in Babylon,” “Pierre Menard, Author of the Quixote,” and “The Library of Babel”; edited by D. A. Yates and J. E. Irby; New Directions, 2007.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 11", "key":"mallarme-collected-poems", "title":"“Preface” and “A Throw of the Dice” (in Collected Poems)", "author":"Stéphane Mallarmé", "kind":"poems/book selection", "isbn":"9780520207110", "citation":"“Un Coup De Dés” (1914); translated by Henry Weinfield; University of California Press, 1996; pp. 121–144.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 11", "key":"peirce-doctrine-necessity", "title":"“The Doctrine of Necessity Examined”", "author":"Charles Peirce", "kind":"journal article", "citation":"The Monist 2, no. 3 (April 1892): 321–337; linked by OCW to the Charles S. Peirce Society exhibition.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 12", "key":"pynchon-crying-lot-49", "title":"The Crying of Lot 49", "author":"Thomas Pynchon", "kind":"book", "isbn":"9780060913076", "citation":"Harper Perennial, 2006.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 12", "key":"maxwell-heat-statistical-mechanics", "title":"Maxwell letters to Peter Guthrie Tait (in Maxwell on Heat and Statistical Mechanics)", "author":"James Clerk Maxwell", "kind":"letters/book chapter", "isbn":"9780934223348", "citation":"Letters dated December 11, 1867 and undated (“Catechism on Demons”); edited by Elizabeth Garber et al.; Lehigh University Press, 1995; pp. 176–180.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 13", "key":"bohr-einstein-dialogue", "title":"“The Bohr-Einstein Dialogue” (in Neils Bohr: A Centenary Volume)", "author":"A. P. French and P. J. Kennedy, editors", "kind":"book chapter", "isbn":"9780674624153", "citation":"Harvard University Press, 1985; pp. 121–140.", "role":"scheduled reading; section-specific details may vary"},
    {"week":"Week 13", "key":"stoppard-rosencrantz", "title":"Rosencrantz and Guildenstern are Dead", "author":"Tom Stoppard", "kind":"book/play", "isbn":"9780802132758", "citation":"Grove Press, 1994.", "role":"scheduled reading; section-specific details may vary"},
]


def build_ledger() -> dict[str, Any]:
    grouped: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(READINGS, 1):
        row = grouped.setdefault(item["key"], {
            "material_id": "mit-ocw-21l017-" + hashlib.sha256(item["key"].encode()).hexdigest()[:14],
            "recurrence_key": "work:" + item["key"],
            "course_key": COURSE_KEY,
            "institution": "Massachusetts Institute of Technology",
            "course_code": CODE,
            "course_title": CATALOG_TITLE,
            "catalog_year": "2026-27",
            "source_term": "Spring 2008",
            "is_historical": True,
            "applies_to_2026_27_current_adoption": False,
            "recurrence_eligible": True,
            "exact_source_title": item["title"],
            "author_or_editor": item["author"],
            "resource_type": item["kind"],
            "isbn": item.get("isbn"),
            "source_urls": [],
            "occurrences": [],
            "checked_on": CHECKED_ON,
        })
        if item.get("isbn") and row.get("isbn") and row["isbn"] != item["isbn"]:
            raise ValueError(f"Conflicting ISBNs for shared work key {item['key']}")
        if item.get("isbn"):
            row["isbn"] = item["isbn"]
        if item["kind"] not in row["resource_type"].split(" / "):
            row["resource_type"] = "multiple cited units from the same work"
        source_url = SYLLABUS_URL if item.get("role") == "text to be purchased; syllabus strongly prefers the stated edition" else READINGS_URL
        if source_url not in row["source_urls"]:
            row["source_urls"].append(source_url)
        row["occurrences"].append({
            "occurrence_id": f"{item['key']}:{index:02d}",
            "exact_citation": item["citation"],
            "unit_type": item["kind"],
            "isbn_as_printed": item.get("isbn"),
            "assignment_role": item["role"],
            "source_title": "MIT OpenCourseWare – Syllabus" if source_url == SYLLABUS_URL else "MIT OpenCourseWare – Readings",
            "source_url": source_url,
            "evidence_location": item.get("week", "Syllabus / texts to be purchased"),
            "evidence_excerpt": item["citation"][:320],
        })

    # The OCW syllabus explicitly labels nine specified editions as texts to be
    # purchased. Keep those facts as separate occurrences on the same works.
    for index, (key, title, author, citation, isbn) in enumerate(PURCHASED, 1):
        row = grouped.setdefault(key, {
            "material_id": "mit-ocw-21l017-" + hashlib.sha256(key.encode()).hexdigest()[:14],
            "recurrence_key": "work:" + key,
            "course_key": COURSE_KEY,
            "institution": "Massachusetts Institute of Technology",
            "course_code": CODE,
            "course_title": CATALOG_TITLE,
            "catalog_year": "2026-27",
            "source_term": "Spring 2008",
            "is_historical": True,
            "applies_to_2026_27_current_adoption": False,
            "recurrence_eligible": True,
            "exact_source_title": title,
            "author_or_editor": author,
            "resource_type": "book",
            "isbn": isbn,
            "source_urls": [],
            "occurrences": [],
            "checked_on": CHECKED_ON,
        })
        if row.get("isbn") and row["isbn"] != isbn:
            raise ValueError(f"Conflicting purchased-edition ISBN for {key}")
        row["isbn"] = isbn
        if SYLLABUS_URL not in row["source_urls"]:
            row["source_urls"].append(SYLLABUS_URL)
        row["occurrences"].append({
            "occurrence_id": f"{key}:purchased:{index:02d}",
            "exact_citation": f"{author}. {title}. {citation} ISBN {isbn}.",
            "unit_type": "purchased book edition",
            "isbn_as_printed": isbn,
            "assignment_role": "text to be purchased; syllabus strongly prefers the stated edition",
            "source_title": "MIT OpenCourseWare – Syllabus",
            "source_url": SYLLABUS_URL,
            "evidence_location": "Syllabus / texts to be purchased",
            "evidence_excerpt": f"The following texts are to be purchased: {title}; ISBN {isbn}.",
        })

    resources = sorted(grouped.values(), key=lambda row: (row["exact_source_title"].casefold(), row["material_id"]))
    return {
        "institution": "Massachusetts Institute of Technology",
        "catalog_year": "2026-27",
        "source_term": "Spring 2008",
        "historical_only": True,
        "applies_to_2026_27_current_adoption": False,
        "course_scope": "Historical MIT OpenCourseWare materials for course code 21L.017. The separate course offering described by OCW is explicitly Spring 2008; it is not evidence of current Fall 2026/2026-27 adoption.",
        "courses": [{
            "course_key": COURSE_KEY,
            "course_record_id": "MIT:21L.017",
            "institution": "Massachusetts Institute of Technology",
            "course_code": CODE,
            "course_title": CATALOG_TITLE,
            "catalog_year": "2026-27",
            "source_term": "Spring 2008",
            "is_historical": True,
            "applies_to_2026_27_current_adoption": False,
            "status": "found",
            "materials": resources,
            "sources_checked": [
                {"source_title": "MIT OpenCourseWare – Syllabus", "source_url": SYLLABUS_URL,
                 "source_term": "Spring 2008", "scope": "Syllabus purchase-text list and assigned-reading context; explicitly historical."},
                {"source_title": "MIT OpenCourseWare – Readings", "source_url": READINGS_URL,
                 "source_term": "Spring 2008", "scope": "Historical weekly readings list; section instructors may specify further details."},
                {"source_title": "MIT Online Subject Listing – Fall 2026", "source_url": CURRENT_LISTING_URL,
                 "source_term": "Fall 2026", "scope": "Current listing for same exact course code; says textbook information is unavailable, so OCW items are not current adoptions."},
            ],
            "course_scope_notes": [
                "MIT OCW identifies the historical version as taught in Spring 2008.",
                "The OCW syllabus states that students are expected to read lecture and section readings; individual discussion sections vary and the exact reading for a week is further specified by the section instructor.",
                "The current Fall 2026 MIT listing for 21L.017 says 'No textbook information available'; this is an information gap, not a no-textbook claim.",
                "The historical resource rows are never presented as current 2026-27 adoptions.",
            ],
            "checked_on": CHECKED_ON,
        }],
    }


def main() -> None:
    payload = build_ledger()
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / "historical-materials.json.xz"
    packed = lzma.compress(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), preset=6)
    target.write_bytes(packed)
    courses = payload["courses"]
    materials = courses[0]["materials"]
    manifest = {
        "institution": "Massachusetts Institute of Technology",
        "collection_scope": "Historical MIT OCW materials only; not current course adoption data.",
        "catalog_year_context": "2026-27 course identity joined to separate historical source term",
        "source_term": "Spring 2008",
        "historical_only": True,
        "applies_to_2026_27_current_adoption": False,
        "checked_on": CHECKED_ON,
        "course_key": COURSE_KEY,
        "course_code": CODE,
        "matching_rule": "Exact course code 21L.017 joins to MIT catalog course_key mit:d3e471c54175; no title-only join.",
        "sources": [
            {"source_title": "MIT OCW Syllabus", "url": SYLLABUS_URL, "historical_term_evidence": "As Taught In: Spring 2008", "scope": "Nine specific editions are under 'The following texts are to be purchased'; OCW says it strongly prefers those editions."},
            {"source_title": "MIT OCW Readings", "url": READINGS_URL, "historical_term_evidence": "As Taught In: Spring 2008", "scope": "Weekly book, excerpt, article, correspondence, and course handout citations; reading details can vary by section."},
            {"source_title": "MIT Online Subject Listing – 21L", "url": CURRENT_LISTING_URL, "current_term": "Fall 2026", "scope": "Same current code; says 'No textbook information available', retained as a current information gap only."},
        ],
        "summary": {
            "course_rows": len(courses),
            "unique_historical_resource_rows": len(materials),
            "occurrence_rows": sum(len(item["occurrences"]) for item in materials),
            "rows_with_isbn": sum(bool(item.get("isbn")) for item in materials),
            "unique_isbn_values": len({item["isbn"] for item in materials if item.get("isbn")}),
            "text_to_be_purchased_occurrences": sum(
                occurrence["assignment_role"].startswith("text to be purchased")
                for item in materials for occurrence in item["occurrences"]),
            "optional_reading_occurrences": sum(
                occurrence["assignment_role"] == "optional reading"
                for item in materials for occurrence in item["occurrences"]),
        },
        "files": [{
            "file": target.name,
            "collection": "materials",
            "records": len(courses),
            "unique_resource_rows": len(materials),
            "compressed_bytes": len(packed),
            "compressed_sha256": hashlib.sha256(packed).hexdigest(),
        }],
        "limitations": [
            "This capture represents the public historical OCW pages; it is not a complete current 2026-27 syllabus or adoption list.",
            "Some PDFs, external full texts, books, and third-party resources are linked by OCW, but their contents were not downloaded or inspected.",
            "Section-specific readings can vary; the source page says instructors further specify exact weekly readings.",
            "The current Fall 2026 Subject Listing states textbook information is unavailable; it does not say no books or readings are used.",
        ],
        "books_downloaded": False,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
