#!/usr/bin/env python3
"""Capture Princeton Fall 2026 CS course offerings and public course-material evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CS_SCHEDULE_URL = "https://www.cs.princeton.edu/courses/schedule"
TERM_VALUE = "fall26"
TERM_LABEL = "Fall 2026"
COURSE_ARCHIVE_ROOT = "https://www.cs.princeton.edu/courses/archive/fall26/"
SYLLABUS_LIBRARY_URL = "https://canvas.princeton.edu/news/princetons-new-syllabus-library"
USER_AGENT = "Topclass public course-material research/0.5"
MAX_PAGE_BYTES = 5_000_000


class ScheduleParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.semester = ""
        self.option_value = ""
        self.option_text: list[str] = []
        self.option_selected = False
        self.select_id = ""
        self.row: list[str] | None = None
        self.cell: list[str] | None = None
        self.rows: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "select":
            self.select_id = values.get("id") or values.get("name") or ""
        elif tag == "option" and self.select_id == "edit-semester":
            self.option_value = values.get("value") or ""
            self.option_text = []
            self.option_selected = "selected" in values
        elif tag == "tr":
            self.row = []
        elif tag in {"td", "th"} and self.row is not None:
            self.cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "option" and self.select_id == "edit-semester":
            if self.option_selected:
                self.semester = clean_text(" ".join(self.option_text))
                self.semester_value = self.option_value
            self.option_value = ""
            self.option_text = []
        elif tag in {"td", "th"} and self.cell is not None and self.row is not None:
            self.row.append(clean_text(" ".join(self.cell)))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag == "select":
            self.select_id = ""

    def handle_data(self, data: str) -> None:
        if self.cell is not None:
            self.cell.append(data)
        if self.select_id == "edit-semester" and self.option_value:
            self.option_text.append(data)


class TextAndLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.links: list[dict[str, str]] = []
        self.current_link: dict[str, str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "a" and values.get("href"):
            self.current_link = {"href": values["href"] or "", "text": ""}
        if tag in {"p", "li", "br", "h1", "h2", "h3", "h4", "tr"}:
            self.text.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.current_link is not None:
            self.links.append({"href": self.current_link["href"],
                               "text": clean_text(self.current_link["text"])})
            self.current_link = None

    def handle_data(self, data: str) -> None:
        self.text.append(data)
        if self.current_link is not None:
            self.current_link["text"] += data


def clean_text(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").replace("\u200b", "").split())


def fetch(url: str, *, delay: float = 0) -> tuple[str, int, str]:
    if delay:
        time.sleep(delay)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf,*/*"})
    try:
        with urlopen(request, timeout=30) as response:
            body = response.read(MAX_PAGE_BYTES + 1)
            if len(body) > MAX_PAGE_BYTES:
                raise RuntimeError(f"Princeton course page exceeded {MAX_PAGE_BYTES} bytes: {url}")
            return body.decode("utf-8", "replace"), response.status, response.geturl()
    except HTTPError as exc:
        return "", exc.code, exc.geturl()
    except (URLError, TimeoutError) as exc:
        raise RuntimeError(f"Princeton public course source failed for {url}: {exc}") from exc


def parse_schedule(html: str, *, checked_on: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    parser = ScheduleParser()
    parser.semester_value = ""
    parser.feed(html)
    if parser.semester_value != TERM_VALUE:
        raise ValueError(f"Expected the CS schedule's selected semester to be {TERM_VALUE}, found {parser.semester_value!r}")
    courses = []
    for cells in parser.rows:
        if not cells or cells[0].casefold() in {"course number", "class"} or len(cells) < 4:
            continue
        raw_code, title, instructors, meeting_display = cells[:4]
        match = re.fullmatch(r"([A-Z]+)([0-9][A-Z0-9.]*)", raw_code.replace(" ", ""), re.I)
        if not match or not title:
            continue
        subject, number = match.groups()
        code = f"{subject.upper()} {number.upper()}"
        key = f"princeton:{code.casefold()}"
        slug = (subject + number).casefold()
        courses.append({
            "course_key": key,
            "course_record_id": f"PRINCETON:FALL26:{subject.upper()}{number.upper()}",
            "code": code,
            "title": title,
            "description": "",
            "subject_code": subject.upper(),
            "catalog_department": "Computer Science",
            "college": "Princeton University",
            "course_group_id": code,
            "catalog_year": "2026-27",
            "offering_term": TERM_LABEL,
            "term_code": TERM_VALUE,
            "offering_status": "listed in Princeton Computer Science Fall 2026 schedule",
            "instructors": [clean_text(person) for person in re.split(r"\s*,\s*", instructors) if clean_text(person)],
            "meeting_display": meeting_display,
            "source_url": CS_SCHEDULE_URL,
            "source_course_url": COURSE_ARCHIVE_ROOT + slug + "/",
            "source_urls": [CS_SCHEDULE_URL],
            "degree_role": "Not mapped to a specific degree requirement",
            "materials_research_status": "Not researched",
            "knowledge_processed": False,
            "catalog_snapshot_date": checked_on,
        })
    if not courses:
        raise ValueError("Princeton CS schedule returned no Fall 2026 courses")
    manifest = {
        "institution": "Princeton University",
        "school": "Computer Science Department",
        "catalog_year": "2026-27",
        "term": TERM_LABEL,
        "term_value": parser.semester_value,
        "checked_on": checked_on,
        "source_url": CS_SCHEDULE_URL,
        "source_scope": "Department-level current course schedule only; does not represent Princeton's full University course catalog.",
        "courses": len(courses),
    }
    return courses, manifest


def material(code: str, material_type: str, citation: str, wording: str,
             url: str, excerpt: str, *, location: str,
             material_url: str = "", extra: dict[str, Any] | None = None) -> dict[str, Any]:
    row = {
        "material_id": "PU-F26-" + hashlib.sha256((code + "\0" + url + "\0" + citation).encode()).hexdigest()[:12],
        "type": material_type,
        "source_title_or_citation": citation,
        "assigned_vs_suggested_wording": wording,
        "source_title": f"Princeton {code} Fall 2026 course site",
        "source_url": url,
        "material_url": material_url,
        "evidence_location": location,
        "evidence_excerpt": excerpt,
        "checked_on": "2026-09-27",
    }
    if extra:
        row.update(extra)
    return row


def curated_materials() -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    resources = "https://www.cs.princeton.edu/courses/archive/fall26/cos126/resources/"
    info217 = "https://www.cs.princeton.edu/courses/archive/fall26/cos217/info.php"
    classes217 = "https://www.cs.princeton.edu/courses/archive/fall26/cos217/classes.php"
    lectures226 = "https://www.cs.princeton.edu/courses/archive/fall26/cos226/lectures.php"
    cos302 = "https://www.cs.princeton.edu/courses/archive/fall26/cos302/"
    cos316 = "https://www.cs.princeton.edu/courses/archive/fall26/cos316/"
    cos333 = "https://www.cs.princeton.edu/courses/archive/fall26/cos333/"
    cos396 = "https://www.cs.princeton.edu/courses/archive/fall26/cos396/"
    cos418 = "https://www.cs.princeton.edu/courses/archive/fall26/cos418/"
    cos516 = "https://www.cs.princeton.edu/courses/archive/fall26/cos516/"
    cos597l = "https://www.cs.princeton.edu/courses/archive/fall26/cos597L/"
    cos597y = "https://www.cs.princeton.edu/courses/archive/fall26/cos597Y/"

    out["COS 126"] = [
        material("COS 126", "textbook", "Computer Science: An Interdisciplinary Approach — Robert Sedgewick and Kevin Wayne; Addison–Wesley Professional, 2016; ISBN 978-0134076423.",
                 "The public course page labels this the course textbook and tells students to use it to learn new material and review for exams.", resources,
                 "Textbook. The course textbook is Computer Science: An Interdisciplinary Approach, by Robert Sedgewick and Kevin Wayne. Addison–Wesley Professional, 2016. ISBN 978-0134076423.", location="Resources > Textbook"),
        material("COS 126", "companion website", "COS 126 textbook booksite (code and selected exercise solutions).",
                 "Course companion site; the course page says it includes the book's code and solutions to selected exercises.", resources,
                 "The companion booksite includes the book’s code and solutions to selected exercises. Use the booksite while you are online.", location="Resources > Textbook", material_url="https://introcs.cs.princeton.edu/java/home"),
        material("COS 126", "programming reference", "Java cheatsheet; textbook libraries Javadoc.",
                 "Course references that summarize Java constructs/APIs and document the course's textbook libraries.", resources,
                 "The following references summarize the Java constructs and APIs you will use throughout the course: Java cheatsheet; Textbook libraries Javadoc.", location="Resources > Java documentation", material_url="https://introcs.cs.princeton.edu/java/stdlib/javadoc"),
        material("COS 126", "programming tool", "Java Visualizer.",
                 "Course-linked code visualization tool.", resources,
                 "Visualize your code with the Java Visualizer.", location="Resources > Java visualizer", material_url="https://cscircles.cemc.uwaterloo.ca/java_visualize/"),
    ]

    out["COS 217"] = [
        material("COS 217", "textbook", "C Programming: A Modern Approach (Second Edition) — K. N. King; Norton & Co., 2008.",
                 "Required textbook.", info217,
                 "C Programming: A Modern Approach (Second Edition), K. N. King, Norton & Co. 2008. The book covers the C programming language and advanced C programming.", location="Textbooks and Other Readings > Required Textbooks"),
        material("COS 217", "textbook", "ARM 64-bit Assembly Language — Larry Pyeatt with William Ughetta; Newnes, 2019.",
                 "Required textbook.", info217,
                 "ARM 64-bit Assembly Language, Larry Pyeatt with William Ughetta, Newnes 2019. Available with Princeton login here. The book covers the ARMv8 assembly language.", location="Textbooks and Other Readings > Required Textbooks", material_url="https://learning.oreilly.com/library/view/arm-64-bit-assembly/9780128192221/"),
        material("COS 217", "textbook", "The Practice of Programming — Brian W. Kernighan and Rob Pike; Addison-Wesley, 1999.",
                 "Recommended textbook.", info217,
                 "The Practice of Programming, Brian W. Kernighan and Rob Pike, Addison-Wesley 1999. The book covers program and programming style.", location="Textbooks and Other Readings > Recommended Textbooks", material_url="https://learning.oreilly.com/library/view/the-practice-of/9780133133448/"),
        material("COS 217", "textbook", "Linux Pocket Guide — Daniel J. Barrett; O'Reilly, 2016 (or 2012 or 2004).",
                 "Recommended textbook; the course also assigns selected excerpts as recommended reading.", info217,
                 "Linux Pocket Guide, Daniel J. Barrett, O'Reilly 2016 (or 2012 or 2004). The book covers the most fundamental aspects of the Linux operating system and the Bash shell from the user's point of view.", location="Textbooks and Other Readings > Recommended Textbooks", material_url="https://learning.oreilly.com/library/view/linux-pocket-guide/9781491927557/"),
        material("COS 217", "reference manual", "ARMv8 Instruction Set Overview.",
                 "Reference manual; source says the course uses it for reference only.", info217,
                 "Reference Manuals. The course uses these manuals, for reference only: ARMv8 Instruction Set Overview; ARM Architecture Reference Manual.", location="Textbooks and Other Readings > Reference Manuals"),
        material("COS 217", "reference manual", "ARM Architecture Reference Manual.",
                 "Reference manual; source says the course uses it for reference only.", info217,
                 "Reference Manuals. The course uses these manuals, for reference only: ARMv8 Instruction Set Overview; ARM Architecture Reference Manual.", location="Textbooks and Other Readings > Reference Manuals"),
        material("COS 217", "course reading schedule", "Fall 2026 lectures and precepts reading list.",
                 "Source states: readings marked Rec. are recommended; all others are required. Schedule assigns Unix Tutorial for Beginners, a Wikipedia DFA article, GNU Emacs/GDB/Make tutorials, book chapters, and ARM reference chapters.", classes217,
                 "Readings marked 'Rec.' are recommended, others are required. Example: Unix Tutorial for Beginners; Rec.: GNU Emacs Tutorial; Rec.: Linux Pocket Guide (excerpt: Programming with Shell Scripts). Later entries list King chapters, Wikipedia DFA article, GNU GDB Tutorial, GNU Make Tutorial, K&P chapters, and P&U chapters.", location="Lectures and Precepts > Readings", extra={"assigned_portions": ["King Ch. 1-6, 7.3, 9, 14, 20.1", "P&U Ch. 2-4", "P&U Ch. 5", "P&U Ch. 6", "P&U Ch. 7"], "reading_list_source_url": classes217}),
    ]

    out["COS 226"] = [
        material("COS 226", "textbook", "Algorithms, 4th edition — Robert Sedgewick and Kevin Wayne.",
                 "The course says all listed readings refer to this 4th edition unless otherwise specified; an effective strategy is to read corresponding sections before/after lectures.", lectures226,
                 "Readings. All readings refer to Algorithms, 4th edition by R. Sedgewick and K. Wayne unless otherwise specified. Advice. In general, slides are intended for lecture presentations and do not provide thorough descriptions of the material alone; for reference, read the corresponding sections from Algorithms, 4th edition.", location="Lectures > Readings and Advice"),
        material("COS 226", "companion website", "Algorithms, 4th edition booksite (algs4.cs.princeton.edu).",
                 "Course-linked booksite; lectures page describes it as containing useful programming resources.", lectures226,
                 "Booksite. The booksite contains many useful resources while programming.", location="Lectures > Resources", material_url="https://algs4.cs.princeton.edu"),
    ]

    mml_sections = ["2.0", "2.2", "2.1", "2.3", "2.4", "2.5-2.6", "2.7-2.8", "2.7-2.8", "3.0-3.3", "3.4-3.8", "3.4-3.8", "4.0-4.1", "4.2", "4.6-4.7", "4.5", "6.0-6.2", "6.3", "6.4", "6.5", "6.7", "6.5", "5.0-5.5", "5.6-5.8", "7.0", "7.1", "5.6", "7.2", "7.3"]
    out["COS 302"] = [
        material("COS 302", "textbook", "Mathematics for Machine Learning — Marc Peter Deisenroth, A. Aldo Faisal, Cheng Soon Ong; Cambridge University Press, 2020.",
                 "Required Book; source says it is freely available online. Lecture schedule links the MML sections listed below.", cos302,
                 "Required Book. Marc Peter Deisenroth, A. Aldo Faisal, and Cheng Soon Ong. Mathematics for Machine Learning. Cambridge University Press. 2020. Freely available online.", location="Course site > Books", material_url="https://mml-book.github.io/", extra={"assigned_portions": mml_sections, "assigned_portions_source_url": cos302}),
    ]

    out["COS 316"] = [
        material("COS 316", "textbook status and reading source", "No required textbook; required articles, papers, and blog posts are posted online.",
                 "Explicit source statement: no required textbook; some required articles/papers/blogs are posted online.", cos316,
                 "There is no required textbook in this course, because there is no one book that covers the right material in an up-to-date fashion. Some required articles/papers/blogs/etc. will be posted on-line.", location="Textbook"),
    ]

    out["COS 333"] = [
        material("COS 333", "textbook", "The Practice of Programming — Brian W. Kernighan and Rob Pike; Addison-Wesley, 1999.",
                 "Required textbook.", cos333,
                 "The course uses these textbooks: Required Textbook — The Practice of Programming, Brian W. Kernighan and Rob Pike, Addison-Wesley, 1999.", location="Textbooks > Required Textbook"),
        material("COS 333", "textbook", "Python in a Nutshell, 3rd edition — Alex Martelli, Anna Ravenscroft, and Steve Holden; O'Reilly, 2017.",
                 "Recommended textbook.", cos333,
                 "Python in a Nutshell (Third Edition), Alex Martelli, Anna Ravenscroft, and Steve Holden, O'Reilly, 2017.", location="Textbooks > Recommended Textbooks"),
        material("COS 333", "textbook", "Flask Web Development: Developing Web Applications with Python, 2nd edition — Miguel Grinberg; O'Reilly, 2018.",
                 "Recommended textbook.", cos333,
                 "Flask Web Development: Developing Web Applications with Python (Second Edition), Miguel Ginberg, O'Reilly, 2018.", location="Textbooks > Recommended Textbooks"),
        material("COS 333", "textbook", "JavaScript: The Definitive Guide, 7th edition — David Flanagan; O'Reilly, 2020.",
                 "Recommended textbook.", cos333,
                 "JavaScript: The Definitive Guide (Seventh Edition), David Flanagan, O'Reilly, 2020.", location="Textbooks > Recommended Textbooks"),
        material("COS 333", "textbook", "Beginning Software Engineering — Rod Stephens; Wiley, 2015.",
                 "Recommended textbook.", cos333,
                 "Beginning Software Engineering, Rod Stephens, Wiley, 2015.", location="Textbooks > Recommended Textbooks"),
    ]

    out["COS 396"] = [
        material("COS 396", "course lecture notes", "Scott Aaronson's lecture notes.",
                 "The instructor says the course will most closely follow these lecture notes.", cos396,
                 "This course will most closely follow the lecture notes of Scott Aaronson.", location="Materials and resources", material_url="https://www.scottaaronson.com/qclec.pdf"),
        material("COS 396", "textbook", "Quantum computer science — David Mermin.",
                 "Recommended reference; the course page says it is closest to the course.", cos396,
                 "Quantum computer science, David Mermin; closest to this course.", location="Materials and resources > Textbooks"),
        material("COS 396", "textbook", "Quantum computation and quantum information — Michael Nielsen and Isaac Chuang.",
                 "Recommended comprehensive resource.", cos396,
                 "Quantum computation and quantum information, Michael Nielsen and Isaac Chuang aka 'Mike and Ike'; comprehensive resource, very readable but technical.", location="Materials and resources > Textbooks"),
        material("COS 396", "textbook", "Quantum mechanics: A paradigms approach — David McIntyre.",
                 "Recommended reference for physics-minded readers.", cos396,
                 "Quantum mechanics: A paradigms approach, David McIntyre; may be more amenable for the physics-minded.", location="Materials and resources > Textbooks"),
        material("COS 396", "course notes", "NP-complete Problems and Physical Reality — Scott Aaronson.",
                 "Listed in week 1's References and further reading column.", cos396,
                 "Week 1 references include Aaronson, NP-complete Problems and Physical Reality.", location="Course schedule > Week 1", material_url="https://arxiv.org/abs/quant-ph/0502072"),
        material("COS 396", "lecture", "Simulating Physics with Computers — Richard Feynman.",
                 "Listed in week 1's References and further reading column.", cos396,
                 "Week 1 references include Feynman, Simulating Physics with Computers.", location="Course schedule > Week 1", material_url="https://link.springer.com/article/10.1007/BF02650179"),
        material("COS 396", "article", "The Early Days of Quantum Computation — Peter Shor.",
                 "Listed in week 1's References and further reading column.", cos396,
                 "Week 1 references include Shor, The Early Days of Quantum Computation.", location="Course schedule > Week 1", material_url="https://arxiv.org/abs/2208.09964"),
        material("COS 396", "article", "Read the Fine Print — Scott Aaronson.",
                 "Listed in week 1's References and further reading column.", cos396,
                 "Week 1 references include Aaronson, Read the Fine Print.", location="Course schedule > Week 1", material_url="https://www.scottaaronson.com/papers/qml.pdf"),
        material("COS 396", "research survey", "Quantum Algorithms: A Survey of Applications and End-to-End Complexities — Dalzell et al.",
                 "Listed in week 1's References and further reading column.", cos396,
                 "Week 1 references include Dalzell et al., Quantum Algorithms: A Survey of Applications and End-to-End Complexities.", location="Course schedule > Week 1", material_url="https://arxiv.org/abs/2310.03011"),
        material("COS 396", "recorded lectures", "Ryan O'Donnell's recorded lectures (1) and (2).",
                 "Recommended reference; course page notes the material is computer-science oriented and uses some nonstandard notation.", cos396,
                 "Ryan O'Donnell's recorded lectures (1) and (2); entertaining, computer science-y, note that (1) in particular is a good reference but it has a bit of nonstandard notation.", location="Materials and resources > Courses and lectures", material_url="https://www.youtube.com/playlist?list=PL3EED4C1D684D3ADF"),
        material("COS 396", "lecture notes", "John Preskill's notes and recorded lectures.",
                 "Recommended standard reference.", cos396,
                 "John Preskill's notes and recorded lectures; a standard reference, physics-y.", location="Materials and resources > Courses and lectures", material_url="https://www.preskill.caltech.edu/ph229/"),
        material("COS 396", "recorded lectures", "John Watrous's recorded lectures.",
                 "Recommended reference.", cos396,
                 "John Watrous's recorded lectures; high production value, very clear.", location="Materials and resources > Courses and lectures", material_url="https://www.youtube.com/playlist?list=PLOFEBzvs-VvqKKMXX4vbi4EB1uaErFMSO"),
        material("COS 396", "book / essay", "Quantum computing for the very curious — Andy Matuschak and Michael Nielsen.",
                 "Recommended starter essay.", cos396,
                 "Quantum computing for the very curious, Andy Matuschak and Michael Nielsen; a useful 'starter essay' which contains much of the foundations we’ll be building upon in the course.", location="Materials and resources > Miscellaneous", material_url="https://quantum.country/"),
        material("COS 396", "book", "Quantum computing since Democritus — Scott Aaronson.",
                 "Recommended less-technical book with philosophical discussion.", cos396,
                 "Quantum computing since Democritus, Scott Aaronson; less technical book, contains more philosophical discussions.", location="Materials and resources > Miscellaneous"),
    ]

    out["COS 418"] = [
        material("COS 418", "textbook status statement", "No textbooks for the class; all materials are covered in lecture.",
                 "Explicit source statement; students are strongly recommended to attend lectures.", cos418,
                 "There are no textbooks for this class. All materials will be covered in lecture, which students are strongly recommended to attend.", location="Textbooks"),
        material("COS 418", "textbook", "The Go Programming Language — Alan A. A. Donovan and Brian W. Kernighan.",
                 "Useful optional book, on reserve in the Engineering Library.", cos418,
                 "There are several books that might be useful, however, all of which are on reserve at the Engineering Library: The Go Programming Language. Alan A. A. Donovan and Brian W. Kernighan.", location="Textbooks"),
        material("COS 418", "textbook", "Distributed Systems: Principles and Paradigms — Andrew S. Tanenbaum and Maarten Van Steen.",
                 "Useful optional book, on reserve in the Engineering Library.", cos418,
                 "There are several books that might be useful, however, all of which are on reserve at the Engineering Library: Distributed Systems: Principles and Paradigms. Andrew S. Tanenbaum and Maarten Van Steen.", location="Textbooks"),
        material("COS 418", "textbook", "Guide to Reliable Distributed Systems — Kenneth P. Birman.",
                 "Useful optional book, on reserve in the Engineering Library.", cos418,
                 "There are several books that might be useful, however, all of which are on reserve at the Engineering Library: Guide to Reliable Distributed Systems. Kenneth P. Birman.", location="Textbooks"),
    ]

    out["COS 516"] = [
        material("COS 516", "book chapters", "SAT handbook, Chapters 4 and 26 (course page labels these chapters, linked through Princeton's eBook Central).",
                 "Listed in the course schedule's Readings column; the course page says reading material should be accessible from the Princeton network.", cos516,
                 "Readings list SAT handbook, Chapter 4 and SAT handbook, Chapter 26. Links resolve through Princeton's eBook Central.", location="Schedule > Readings", material_url="https://ebookcentral.proquest.com/lib/princeton/detail.action?docID=448770", extra={"reading_portions": ["Chapter 4", "Chapter 26"], "source_access_note": "Princeton network/library authentication is required for the linked eBook record."}),
        material("COS 516", "research paper", "Graph-Based Algorithms for Boolean Function Manipulation.",
                 "Listed in the course schedule's Readings column.", cos516,
                 "The course schedule lists Graph-Based Algorithms for Boolean Function Manipulation.", location="Schedule > Readings", material_url="https://ieeexplore.ieee.org/stamp/stamp.jsp?tp=&arnumber=1676819"),
        material("COS 516", "research paper", "Satisfiability Modulo Theories: Introduction and Applications.",
                 "Listed in the course schedule's Readings column.", cos516,
                 "The course schedule lists Satisfiability Modulo Theories: Introduction and Applications.", location="Schedule > Readings", material_url="https://dl.acm.org/doi/pdf/10.1145/1995376.1995394"),
        material("COS 516", "research paper", "An axiomatic basis for computer programming.",
                 "Listed in the course schedule's Readings column.", cos516,
                 "The course schedule lists An axiomatic basis for computer programming.", location="Schedule > Readings", material_url="https://dl.acm.org/doi/pdf/10.1145/363235.363259"),
        material("COS 516", "research paper", "Algebraic program analysis.",
                 "Listed in the course schedule's Readings column.", cos516,
                 "The course schedule lists Algebraic program analysis.", location="Schedule > Readings", material_url="https://link.springer.com/content/pdf/10.1007%2F978-3-030-81685-8_3.pdf"),
        material("COS 516", "research paper", "Software Model Checking.",
                 "Listed in the course schedule's Readings column.", cos516,
                 "The course schedule lists Software Model Checking.", location="Schedule > Readings", material_url="https://dl.acm.org/doi/pdf/10.1145/1592434.1592438"),
    ]

    l_papers = [
        ("How to read a paper", "http://ccr.sigcomm.org/online/files/p83-keshavA.pdf"),
        ("End-to-End arguments in system design", "https://dl.acm.org/doi/pdf/10.1145/357401.357402"),
        ("Hints for computer system design", "https://dl.acm.org/doi/pdf/10.1145/773379.806614"),
        ("The UNIX time-sharing system", "https://dl.acm.org/doi/pdf/10.1145/361011.361061"),
        ("The structure of the THE multiprogramming system", "https://dl.acm.org/doi/pdf/10.1145/800001.811672"),
        ("The design and implementation of a log-structured filesystem", "https://dl.acm.org/doi/pdf/10.1145/146941.146943"),
        ("AIFM: High-Performance, Application-Integrated Far Memory", "https://www.usenix.org/system/files/osdi20-ruan.pdf"),
        ("On the duality of operating system structures", "https://dl.acm.org/doi/pdf/10.1145/850657.850658"),
        ("Capriccio: scalable threads for internet services", "https://dl.acm.org/doi/pdf/10.1145/1165389.945471"),
        ("Mach: A New Kernel Foundation for UNIX Development", "https://users.soe.ucsc.edu/~sbrandt/221/Papers/Kernel/accetta-usenix86.pdf"),
        ("The performance of microkernel-based systems", "https://dl.acm.org/doi/pdf/10.1145/268998.266660"),
        ("Exokernel: an operating system architecture for application-level resource management", "https://dl.acm.org/doi/pdf/10.1145/224057.224076"),
        ("Extensibility, Safety, and Performance in the SPIN Operating System", "https://dl.acm.org/doi/pdf/10.1145/224056.224077"),
        ("seL4: formal verification of an OS kernel", "https://dl.acm.org/doi/pdf/10.1145/1743546.1743574"),
        ("Xen and the art of virtualization", "https://dl.acm.org/doi/pdf/10.1145/945445.945462"),
        ("Dune: Safe user-level access to privileged CPU features", "https://www.usenix.org/system/files/conference/osdi12/osdi12-final-117.pdf"),
        ("Multiprogramming a 64kB Computer Safely and Efficiently", "https://dl.acm.org/doi/pdf/10.1145/3132747.3132786"),
        ("Arrakis: the operating system is the control plane", "https://www.usenix.org/system/files/conference/osdi14/osdi14-paper-peter_simon.pdf"),
        ("OpenFlow: enabling innovation in campus networks", "https://dl.acm.org/doi/pdf/10.1145/1355734.1355746"),
        ("Congestion avoidance and control", "https://dl.acm.org/doi/pdf/10.1145/52324.52356"),
        ("Bitcoin", "https://www.ussc.gov/sites/default/files/pdf/training/annual-national-training-seminar/2018/Emerging_Tech_Bitcoin_Crypto.pdf"),
        ("Frenetic: a network programming language", "https://dl.acm.org/doi/pdf/10.1145/2034574.2034812"),
        ("Composing software-defined networks", "https://www.usenix.org/system/files/conference/nsdi13/nsdi13-final232.pdf"),
        ("Fresco: Modular composable security services for software-defined networks", "https://www.ndss-symposium.org/wp-content/uploads/2017/09/07_2_0.pdf"),
        ("Sphinx: detecting security attacks in software-defined networks", "https://www.ndss-symposium.org/wp-content/uploads/2017/09/10_2_2.pdf"),
    ]
    out["COS 597L"] = [material("COS 597L", "research paper", title,
        "Assigned: the course description states students read two papers per week and all students must read and be prepared to discuss all assigned papers.",
        cos597l, title, location="Course calendar / paper list") for title, url in l_papers]
    for item, (title, url) in zip(out["COS 597L"], l_papers):
        item["source_url"] = url
        item["source_title"] = "Princeton COS 597L Fall 2026 course calendar"

    # These course-page lines explicitly separate required and optional research readings.
    y_required = [
        ("Highly accurate protein structure prediction with Alphafold.", "https://www.nature.com/articles/s41586-021-03819-2", "Week 2"),
        ("Auto-Encoding Variational Bayes.", "https://arxiv.org/abs/1312.6114", "Week 3"),
        ("Reconstructing continuous distributions of 3D protein structure from cryo-EM images.", "https://arxiv.org/abs/1909.05215", "Week 3"),
        ("Attention is all you need.", "https://arxiv.org/abs/1706.03762", "Week 4"),
        ("Language Modeling Materializes a World Model of Protein Biology.", "https://www.biorxiv.org/content/10.64898/2026.06.03.729735v1", "Week 4"),
        ("Denoising Diffusion Probabilistic Models.", "https://arxiv.org/abs/2006.11239", "Week 5"),
        ("Illuminating protein space with a programmable generative model.", "https://www.nature.com/articles/s41586-023-06728-8", "Week 5"),
    ]
    y_optional = [
        ("Accurate structure prediction of biomolecular interactions with AlphaFold 3.", "https://www.nature.com/articles/s41586-024-07487-w", "Week 2"),
        ("Highly accurate protein structure prediction for the human proteome.", "https://www.nature.com/articles/s41586-021-03828-1", "Week 2"),
        ("AlphaFold2 @ CASP14: It feels like one's child has left home.", "https://moalquraishi.wordpress.com/2020/12/08/alphafold2-casp14-it-feels-like-ones-child-has-left-home/", "Week 2"),
        ("Scaling Laws for Neural Language Models.", "https://arxiv.org/abs/2001.08361", "Week 4"),
        ("Training Compute-Optimal Large Language Models.", "https://arxiv.org/abs/2203.15556", "Week 4"),
        ("Score-Based Generative Modeling through Stochastic Differential Equations.", "https://arxiv.org/abs/2011.13456", "Week 5"),
        ("Flow Matching for Generative Modeling.", "https://arxiv.org/abs/2210.02747", "Week 5"),
        ("Building Normalizing Flows with Stochastic Interpolants.", "https://arxiv.org/abs/2209.15571", "Week 5"),
        ("Stochastic Interpolants: A Unifying Framework for Flows and Diffusions.", "https://arxiv.org/abs/2303.08797", "Week 5"),
    ]
    out["COS 597Y"] = []
    for title, url, week in y_required:
        out["COS 597Y"].append(material("COS 597Y", "research paper", title,
            f"Required research paper in the course schedule ({week}).", cos597y,
            f"{week} readings list: {title}", location=f"Schedule > {week} > Readings", extra={"week": week}))
        out["COS 597Y"][-1]["source_url"] = url
        out["COS 597Y"][-1]["source_title"] = "Princeton COS 597Y Fall 2026 course schedule"
    for title, url, week in y_optional:
        out["COS 597Y"].append(material("COS 597Y", "research paper or article", title,
            f"Optional reading in the course schedule ({week}).", cos597y,
            f"{week} optional readings list: {title}", location=f"Schedule > {week} > Optional readings", extra={"week": week}))
        out["COS 597Y"][-1]["source_url"] = url
        out["COS 597Y"][-1]["source_title"] = "Princeton COS 597Y Fall 2026 course schedule"

    # COS 330's public resources page provides current course notes/policy documents, not a reading list.
    out["COS 330"] = [
        material("COS 330", "course information", "COS 330 course FAQ, course-policy infosheet, and coaching sheet.",
                 "The public Resources page links these course documents; no book or reading list is shown there.",
                 "https://www.cs.princeton.edu/courses/archive/fall26/cos330/resources.html",
                 "Important Documents: What to expect from this course (FAQ); Course policies (infosheet) with all course policy information; Coaching sheet with instructions on how the 1-on-1 coaching will work.",
                 location="Resources > Important Documents"),
    ]
    return out


def import_schedule_and_materials(*, checked_on: str | None = None, delay: float = 0.1,
                                  workers: int = 6,
                                  cache_dir: Path | None = None) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    checked_on = checked_on or date.today().isoformat()
    html, status, final_url = fetch(CS_SCHEDULE_URL, delay=delay)
    if status != 200:
        raise RuntimeError(f"Princeton CS course schedule returned HTTP {status}: {final_url}")
    courses, manifest = parse_schedule(html, checked_on=checked_on)
    cache_dir = cache_dir or Path("/tmp/topclass-princeton-fall26-cache")
    cache_dir.mkdir(parents=True, exist_ok=True)

    def inspect_course_page(course: dict[str, Any]) -> tuple[str, int, str]:
        url = course["source_course_url"]
        cache_path = cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".json")
        if cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            return cached["url"], cached["status"], cached["final_url"]
        body, http_status, resolved = fetch(url, delay=delay)
        cache_path.write_text(json.dumps({"url": url, "status": http_status,
                                         "final_url": resolved, "bytes": len(body.encode())},
                                        separators=(",", ":")), encoding="utf-8")
        return url, http_status, resolved

    page_statuses: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(inspect_course_page, course): course for course in courses}
        for future in as_completed(futures):
            url, http_status, resolved = future.result()
            course = futures[future]
            page_statuses[course["course_key"]] = {"requested_url": url, "http_status": http_status,
                                                    "resolved_url": resolved}
    material_map = curated_materials()
    ledger_rows = []
    for course in courses:
        status_info = page_statuses[course["course_key"]]
        materials = material_map.get(course["code"], [])
        if materials:
            status_value = "found"
            note = "The listed public course-site materials are evidence for this Fall 2026 offering; the NetID-restricted Syllabus Library may contain more."
        else:
            status_value = "source-access-limited"
            if course["code"] == "COS 326" and status_info["http_status"] == 200:
                note = "The Fall 2026 department schedule lists the course, but the public archive page at the Fall 2026 path identifies itself as Fall 2022; that older material is not attributed to the 2026 offering. The Syllabus Library requires a Princeton NetID."
            elif status_info["http_status"] != 200:
                note = f"The expected public Fall 2026 course-site path returned HTTP {status_info['http_status']}; the university Syllabus Library requires a Princeton NetID. No material was inferred."
            else:
                note = "The public course-site root was fetched, but a complete per-course reading list was not established. Princeton's Syllabus Library requires a Princeton NetID; an empty materials array is not a no-textbook finding."
        course["course_site_http_status"] = status_info["http_status"]
        course["course_site_resolved_url"] = status_info["resolved_url"]
        course["materials_research_status"] = status_value
        ledger_rows.append({
            "course_key": course["course_key"],
            "institution": "Princeton University",
            "school": "Computer Science Department",
            "course_code": course["code"],
            "course_title": course["title"],
            "term": TERM_LABEL,
            "status": status_value,
            "materials": materials,
            "source_url": status_info["resolved_url"] if status_info["http_status"] == 200 else status_info["requested_url"],
            "source_title": f"Princeton {course['code']} Fall 2026 course site",
            "evidence_location": "Public Fall 2026 course-site root check; materials list linked in materials when present",
            "evidence_excerpt": (materials[0]["evidence_excerpt"] if materials else
                                 f"Fall 2026 course schedule lists {course['code']}: {course['title']}; public course-site response HTTP {status_info['http_status']} where applicable."),
            "checked_on": checked_on,
            "status_note": note,
            "course_site_http_status": status_info["http_status"],
        })
    payload = {"institution": "Princeton University", "school": "Computer Science Department",
               "term": TERM_LABEL, "courses": courses}
    ledger = {"institution": "Princeton University", "school": "Computer Science Department",
              "term": TERM_LABEL, "courses": ledger_rows}
    manifest.update({
        "course_archive_url_template": COURSE_ARCHIVE_ROOT + "{course-code}/",
        "course_site_http_status_counts": {str(code): sum(1 for value in page_statuses.values() if value["http_status"] == code) for code in sorted({v["http_status"] for v in page_statuses.values()})},
        "courses_with_public_materials_evidence": sum(row["status"] == "found" for row in ledger_rows),
        "courses_with_source_access_limited_materials": sum(row["status"] == "source-access-limited" for row in ledger_rows),
        "restricted_source_url": SYLLABUS_LIBRARY_URL,
        "restricted_source_note": "Princeton states that the Canvas Syllabus Library requires a Princeton NetID; course-site public-page coverage is partial.",
        "university_catalog_gap": "This source is Princeton Computer Science only. The 2026-27 Undergraduate Announcement is the central undergraduate catalog; the Registrar course-offerings frontend is JavaScript-only in the web index, and the 2026-27 Graduate course catalog has not been imported across departments.",
        "materials_scope": "Explicitly named public Fall 2026 course-site materials are preserved per course; empty rows remain source-access-limited rather than no-textbook.",
    })
    return payload, ledger, manifest


def write_snapshot(out_dir: Path, payload: dict[str, Any], ledger: dict[str, Any],
                   manifest: dict[str, Any], *, overwrite: bool = False) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        old_manifest = out_dir / "manifest.json"
        if not overwrite:
            raise ValueError(f"Choose a new or empty output directory: {out_dir}")
        old = json.loads(old_manifest.read_text(encoding="utf-8")) if old_manifest.exists() else {}
        if old.get("institution") != "Princeton University" or old.get("school") != "Computer Science Department":
            raise ValueError(f"Refusing to overwrite a directory without a matching Princeton CS manifest: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for name, value in [("princeton-cs-fall-2026.json.xz", payload), ("materials-ledger.json.xz", ledger)]:
        raw = (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        compressed = lzma.compress(raw, preset=6)
        (out_dir / name).write_bytes(compressed)
        files.append({"file": name, "collection": "materials" if name == "materials-ledger.json.xz" else "courses",
                      "records": len(value.get("courses", [])),
                      "compressed_bytes": len(compressed),
                      "compressed_sha256": hashlib.sha256(compressed).hexdigest()})
    manifest["files"] = files
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(payload['courses'])} Princeton Fall 2026 CS courses and materials ledger to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "expansion" / "princeton-cs-fall-2026")
    parser.add_argument("--delay", type=float, default=0.1)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--overwrite", action="store_true", help="refresh an earlier Princeton CS import")
    args = parser.parse_args()
    try:
        payload, ledger, manifest = import_schedule_and_materials(delay=args.delay, workers=args.workers)
        write_snapshot(args.out, payload, ledger, manifest, overwrite=args.overwrite)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
