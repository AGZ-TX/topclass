#!/usr/bin/env python3
"""Build Columbia's course-keyed materials evidence ledger."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import lzma
import re
import time
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "data/expansion/columbia-engineering-2026-27/columbia-engineering.json.xz"
BASELINE_PATH = ROOT / "exports/v0.4/courses.csv"
OUTPUT_DIR = ROOT / "data/expansion/columbia-materials-2026-27"
CS_COURSES_URL = "https://www.cs.columbia.edu/education/courses/"
DESIGNING_AGENTS_URL = "https://designing-agents.github.io/"
AI_NATIVE_READING_LIST_URL = "https://wan-research-group.github.io/coms6998-f26/papers.html"
CBS_CORE_URL = "https://academics.business.columbia.edu/mba/academics/core-curriculum"
READING_LIST_DECLARATION = "All 26 required readings and 72 optional readings, by week."


def clean_text(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").replace("\u200b", "").split())


def identity_hash(value: str) -> str:
    return hashlib.sha256(clean_text(value).casefold().encode()).hexdigest()[:16]


class CoursePageParser(HTMLParser):
    """Read schedule rows and their course-site slide links."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict[str, Any]] = []
        self.row: dict[str, Any] | None = None
        self.cell: list[str] | None = None
        self.anchor: dict[str, Any] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        if tag == "tr":
            self.row = {"cells": [], "links": []}
        elif self.row is not None and tag in {"td", "th"}:
            self.cell = []
        if self.row is not None and tag == "a" and attrs_dict.get("href"):
            self.anchor = {"href": attrs_dict["href"] or "", "text": []}

    def handle_data(self, data: str) -> None:
        if self.cell is not None:
            self.cell.append(data)
        if self.anchor is not None:
            self.anchor["text"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.anchor is not None and tag == "a":
            self.row["links"].append({"href": self.anchor["href"],
                                      "text": clean_text(" ".join(self.anchor["text"]))})
            self.anchor = None
        if self.row is not None and tag in {"td", "th"} and self.cell is not None:
            self.row["cells"].append(clean_text(" ".join(self.cell)))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


class ReadingListParser(HTMLParser):
    """Capture week, required/optional label, exact reading titles, and URLs."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[dict[str, str]] = []
        self.in_article = False
        self.capture_heading = False
        self.capture_label = False
        self.current_heading = ""
        self.current_label = ""
        self.heading_parts: list[str] = []
        self.label_parts: list[str] = []
        self.item: dict[str, Any] | None = None
        self.anchor: dict[str, Any] | None = None

    @staticmethod
    def has_class(attrs: list[tuple[str, str | None]], name: str) -> bool:
        return name in ((dict(attrs).get("class") or "").split())

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        if tag == "article" and self.has_class(attrs, "papers-week"):
            self.in_article = True
            self.current_heading = ""
            self.current_label = ""
        elif self.in_article and tag == "h2":
            self.capture_heading = True
            self.heading_parts = []
        elif self.in_article and tag == "p" and self.has_class(attrs, "p-label"):
            self.capture_label = True
            self.label_parts = []
        elif self.in_article and tag == "li" and self.item is None:
            self.item = {"text": [], "links": []}
        elif self.item is not None and tag == "a" and attrs_dict.get("href"):
            self.anchor = {"href": attrs_dict["href"] or "", "text": []}

    def handle_data(self, data: str) -> None:
        if self.capture_heading:
            self.heading_parts.append(data)
        if self.capture_label:
            self.label_parts.append(data)
        if self.item is not None:
            self.item["text"].append(data)
        if self.anchor is not None:
            self.anchor["text"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.anchor is not None and tag == "a":
            self.item["links"].append({"href": self.anchor["href"],
                                       "text": clean_text(" ".join(self.anchor["text"]))})
            self.anchor = None
        if tag == "h2" and self.capture_heading:
            self.current_heading = clean_text(" ".join(self.heading_parts))
            self.capture_heading = False
        elif tag == "p" and self.capture_label:
            self.current_label = clean_text(" ".join(self.label_parts))
            self.capture_label = False
        elif tag == "li" and self.item is not None:
            links = self.item["links"]
            title = links[0]["text"] if links else clean_text(" ".join(self.item["text"]))
            source_url = links[0]["href"] if links else ""
            citation = clean_text(" ".join(self.item["text"]))
            if title:
                self.items.append({"week": self.current_heading,
                                   "assignment_label": self.current_label,
                                   "title": title,
                                   "citation": citation,
                                   "source_url": source_url})
            self.item = None
        elif tag == "article" and self.in_article:
            self.in_article = False
            self.current_label = ""


def parse_designing_agents(html: str) -> list[dict[str, Any]]:
    parser = CoursePageParser()
    parser.feed(html)
    resources = []
    for row in parser.rows:
        if len(row["cells"]) < 3:
            continue
        week, day, topic = row["cells"][:3]
        for link in row["links"]:
            if not link["href"].lower().split("?")[0].endswith(".pdf"):
                continue
            filename = link["href"].rsplit("/", 1)[-1].casefold()
            if filename == "week1.pdf":
                title = "Week 1 — What is an Agent? A brief history of language modeling"
            elif filename == "week2.pdf":
                title = "Week 2 — LLM Architectures & Training"
            else:
                title = clean_text(f"Week {week} lecture slides: {topic}")
            resources.append({
                "material_identity_key": identity_hash(link["href"]),
                "resource_type": "course lecture slides",
                "exact_source_title": title,
                "citation": title,
                "assignment_role": "lecture resource",
                "assigned_or_suggested": "The course schedule links these slides for the lecture; it does not call them assigned reading.",
                "source_url": urljoin(DESIGNING_AGENTS_URL, link["href"]),
                "evidence_excerpt": clean_text(f"{week} | {day} | {topic} [slides]"),
                "evidence_location": "Course schedule row",
            })
    return resources


def parse_ai_native_reading_list(html: str, checked_on: str) -> list[dict[str, Any]]:
    parser = ReadingListParser()
    parser.feed(html)
    materials = []
    for item in parser.items:
        role = "optional" if item["assignment_label"].casefold() == "optional" else "required"
        citation_lower = item["citation"].casefold()
        if "online book" in citation_lower or "one chapter" in citation_lower:
            resource_type = "book chapter"
        elif "slides" in citation_lower or "slides" in item["title"].casefold():
            resource_type = "slides"
        elif "whitepaper" in citation_lower or "white paper" in citation_lower:
            resource_type = "white paper"
        elif "technical brief" in citation_lower:
            resource_type = "technical brief"
        elif "benchmark" in citation_lower:
            resource_type = "research paper / benchmark"
        else:
            resource_type = "research paper or article"
        source_url = item["source_url"]
        identity_basis = source_url or item["title"]
        materials.append({
            "material_identity_key": identity_hash(identity_basis),
            "resource_type": resource_type,
            "exact_source_title": item["title"],
            "citation": item["citation"],
            "assignment_role": role,
            "assigned_or_suggested": f"{role.capitalize()}; the course reading list labels this item under {item['assignment_label']}.",
            "source_url": source_url,
            "evidence_excerpt": f"{item['assignment_label']} — {item['title']}",
            "evidence_location": f"{item['week']} / {item['assignment_label']}",
            "checked_on": checked_on,
        })
    required = sum(x["assignment_role"] == "required" for x in materials)
    optional = sum(x["assignment_role"] == "optional" for x in materials)
    if (required, optional) != (26, 72):
        raise ValueError(f"Expected 26 required and 72 optional readings; parsed {required} and {optional}")
    return materials


def fetch_html(url: str, timeout: int = 30) -> str:
    request = Request(url, headers={"User-Agent": "Topclass course materials research; source URLs recorded"})
    with urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


def simple_material(course_id: str, resource_type: str, source_url: str, evidence_excerpt: str,
                    evidence_location: str, assigned_or_suggested: str,
                    title: str | None = None, citation: str | None = None,
                    assignment_role: str = "not_stated") -> dict[str, Any]:
    identity_basis = source_url + "\0" + (title or resource_type) + "\0" + evidence_location
    return {
        "material_identity_key": identity_hash(identity_basis),
        "resource_type": resource_type,
        "exact_source_title": title,
        "citation": citation,
        "assignment_role": assignment_role,
        "assigned_or_suggested": assigned_or_suggested,
        "source_url": source_url,
        "evidence_excerpt": evidence_excerpt,
        "evidence_location": evidence_location,
    }


def catalog_material_cues(course: dict[str, Any]) -> list[dict[str, Any]]:
    """Keep only materials explicitly named or described in the official course block."""
    description = clean_text(course.get("description", ""))
    source_url = course["source_url"]
    course_key = course["course_key"]
    cues: list[dict[str, Any]] = []

    def snippet(start: int, end: int) -> str:
        left = max(description.rfind(". ", 0, start), description.rfind("; ", 0, start)) + 2
        right_candidates = [p for p in (description.find(". ", end), description.find("; ", end)) if p >= 0]
        right = min(right_candidates) if right_candidates else len(description)
        return clean_text(description[left:right])[:300]

    def add(resource_type: str, match: re.Match[str], *, title: str | None = None,
            citation: str | None = None, role: str = "material type stated; specific title not given") -> None:
        excerpt = snippet(match.start(), match.end())
        identity_basis = f"{course_key}\0{resource_type}\0{title or excerpt}"
        cues.append({
            "material_identity_key": identity_hash(identity_basis),
            "resource_type": resource_type,
            "exact_source_title": title,
            "citation": citation,
            "assignment_role": "recommended" if role.casefold().startswith("recommended") else "not_stated",
            "assigned_or_suggested": role,
            "source_url": source_url,
            "evidence_excerpt": excerpt,
            "evidence_location": "Official Columbia Engineering Bulletin course description",
        })

    recommended = re.search(
        r"One recommended book for the course is by\s+([^.;]+?)\s+titled\s+[\"“]([^\"”\.]+)",
        description, re.I)
    if recommended:
        author = clean_text(recommended.group(1))
        title = clean_text(recommended.group(2))
        add("book", recommended, title=title, citation=f"{author}, {title}",
            role=f"Recommended book. The course description names {author} and the title; no edition or ISBN is stated.")

    rules = [
        ("textbook chapters", r"\btextbook chapters?\b", "Course description says textbook chapters are part of the readings; no textbook title is stated."),
        ("textbook materials", r"\btextbook materials?\b", "Course description says textbook materials are used; no title is stated."),
        ("journal papers", r"\bjournal papers?\b", "Course description identifies journal papers as course readings; titles are not stated."),
        ("research papers", r"\bresearch papers?\b", "Course description identifies research papers as course reading/discussion material; titles are not stated."),
        ("course readings", r"\bcourse readings?\b", "Course description identifies readings but does not give individual titles."),
        ("directed reading", r"\bdirected reading\b", "Course description specifies directed reading, but not its exact sources."),
        ("case studies", r"\bcase studies\b", "Course description identifies case studies as course material/examples; individual case titles are not stated."),
        ("articles", r"\barticles\b", "Course description identifies articles as course material; article titles are not stated."),
    ]
    for resource_type, pattern, role in rules:
        match = re.search(pattern, description, re.I)
        if not match:
            continue
        if resource_type == "course readings" and any(
                item["resource_type"] in {"textbook chapters", "textbook materials", "journal papers", "research papers"}
                for item in cues):
            continue
        if any(item["resource_type"] == resource_type for item in cues):
            continue
        add(resource_type, match, role=role)
    return cues


def reviewed_baseline_evidence(designing_html: str, ai_native_html: str, checked_on: str) -> dict[str, dict[str, Any]]:
    designing_slides = parse_designing_agents(designing_html)
    c028_url = DESIGNING_AGENTS_URL
    c028_materials = list(designing_slides)
    c028_materials.extend([
        simple_material("C028", "instructional video", "https://www.3blue1brown.com/lessons/gradient-descent/",
                        "Activity (45 min): Watch the following videos: https://www.3blue1brown.com/lessons/gradient-descent/",
                        "Week 2 slide deck, p. 35", "The lecture slide deck directs students to watch this video in the activity.",
                        title="Gradient descent, how neural networks learn", citation="3Blue1Brown lesson",
                        assignment_role="course activity resource"),
        simple_material("C028", "instructional video", "https://www.3blue1brown.com/lessons/backpropagation/",
                        "Activity (45 min): Watch the following videos: https://www.3blue1brown.com/lessons/backpropagation/",
                        "Week 2 slide deck, p. 35", "The lecture slide deck directs students to watch this video in the activity.",
                        title="What is backpropagation really doing?", citation="3Blue1Brown lesson",
                        assignment_role="course activity resource"),
        simple_material("C028", "interactive software tool", "https://playground.tensorflow.org/",
                        "Go to playground.tensorflow.org; Activity (10 min).",
                        "Week 2 slide deck, p. 29", "The lecture slide deck directs students to use this interactive in the activity.",
                        title="A Neural Network Playground", citation="TensorFlow Playground",
                        assignment_role="course activity resource"),
    ])

    native_materials = parse_ai_native_reading_list(ai_native_html, checked_on)

    def source(url: str, title: str, excerpt: str, location: str) -> dict[str, Any]:
        return {"source_url": url, "source_title": title, "evidence_excerpt": excerpt,
                "evidence_location": location, "checked_on": checked_on}

    generic_papers = lambda cid, url, excerpt, loc: [simple_material(
        cid, "course-assigned research papers; individual titles not published", url, excerpt, loc,
        "The course source states students must read papers, but does not give their titles.",
        assignment_role="reading required; citations unavailable")]

    def record(status: str, materials: list[dict[str, Any]], sources: list[dict[str, Any]], gaps: list[str]) -> dict[str, Any]:
        return {"status": status, "materials": materials, "searched_sources": sources, "gaps": gaps}

    results: dict[str, dict[str, Any]] = {}
    results["C028"] = record(
        "found", c028_materials,
        [source(c028_url, "Designing LLM Agents — COMS 4995-15", "Fall 2026 course schedule links lecture slides.", "Course schedule"),
         source(urljoin(c028_url, "syllabus.html"), "Syllabus — COMS 4995-15", "The public syllabus states course requirements and policies; it contains no named book or reading list.", "Course requirements and syllabus page"),
         source("https://designing-agents.github.io/assets/lecture_slides/week2.pdf", "Week 2 — LLM Architectures & Training", "Activity (45 min): Watch the following videos.", "Slide 35")],
        ["The public syllabus does not list assigned books. Only the two linked lecture decks and the learning resources linked from Week 2 were captured."])
    results["C029"] = record(
        "source-access-limited", generic_papers("C029", CS_COURSES_URL,
            "Each week, we will discuss a topic and read papers in this area.",
            "COMS 6998 Continual Learning and Memory Models entry"),
        [source(CS_COURSES_URL, "Courses — Department of Computer Science", "Each week, we will discuss a topic and read papers in this area.", "Course entry"),
         source("https://www.cs.columbia.edu/~zemel/Class/MemModels/memoryModels.html", "Continual Learning and Memory Models course site", "The linked course site was tested and returned HTTP 404 on 2026-09-27.", "Course site URL from official course listing")],
        ["The course summary confirms assigned papers but no paper titles. The instructor-linked course page was unavailable (404), so its syllabus/reading list could not be checked."])
    results["C030"] = record(
        "searched-no-public-material", [],
        [source(CS_COURSES_URL, "Courses — Department of Computer Science", "This course is a digital game design and development studio.", "AI in Practice: Designing and Building Games entry")],
        ["The accessible official course description does not name a textbook, reading list, syllabus, or linked learning resource."])
    results["C031"] = record(
        "searched-no-public-material", [],
        [source(CS_COURSES_URL, "Courses — Department of Computer Science", "Most of the class will be devoted to mathematical analysis of algorithms.", "Algorithms in LLMs entry")],
        ["The accessible official course description does not name a textbook or specific assigned reading."])
    results["C032"] = record(
        "found", native_materials,
        [source(AI_NATIVE_READING_LIST_URL, "Reading list — COMS 6998 AI-Native Computing", READING_LIST_DECLARATION, "Reading list page; 11 weekly sections")],
        ["The instructor-maintained course site lists 26 required and 72 optional readings. Required and optional status is retained per weekly occurrence."])
    results["C033"] = record(
        "found", generic_papers("C033", CS_COURSES_URL,
            "Along the way we read the papers that are actively shaping this field at OSDI, SOSP, NSDI, and SIGCOMM.",
            "Systems and Network for Large-Scale LLM Inference entry"),
        [source(CS_COURSES_URL, "Courses — Department of Computer Science", "We read the papers that are actively shaping the field at OSDI, SOSP, NSDI, and SIGCOMM.", "Course description")],
        ["The description establishes research papers as course material but supplies no paper titles or syllabus link."])
    results["C034"] = record(
        "searched-no-public-material", [],
        [source(CS_COURSES_URL, "Courses — Department of Computer Science", "The class covers classic and modern algorithmic ideas that are central to many areas of Computer Science.", "Advanced Algorithms topic entry")],
        ["The accessible official course description gives subject coverage but no named book, syllabus, or assigned reading list."])
    results["C035"] = record(
        "not-researched", [], [],
        ["A course-specific instructor overview is linked from the department listing but was not audited for materials in this pass."])
    results["C036"] = record(
        "found", generic_papers("C036", CS_COURSES_URL,
            "Students will read and discuss several research papers in these areas.",
            "Advanced Topics in Computer Security entry"),
        [source(CS_COURSES_URL, "Courses — Department of Computer Science", "Students will read and discuss several research papers in these areas.", "Course description")],
        ["The department page confirms a paper-reading component but gives no paper titles or syllabus."])
    for cid, excerpt, location in [
        ("C037", "This course explores the intersection of machine learning and cybersecurity.", "AI for Software Security entry"),
        ("C038", "This course will provide visibility into the journey of building a venture-backed high-growth start-up.", "Building Successful Startup entry"),
        ("C039", "Introduction to modern C++ from the C programmer’s perspective.", "C++ Deep Dive for C Programmers entry"),
        ("C041", "This course will look at the advances in computer vision and machine learning.", "Deep Learning for Computer Vision entry"),
    ]:
        results[cid] = record("searched-no-public-material", [],
                              [source(CS_COURSES_URL, "Courses — Department of Computer Science", excerpt, location)],
                              ["The accessible official course description does not list a specific book, bibliography, or named learning resource."])
    results["C040"] = record("not-researched", [], [],
        ["An official course-specific page is linked, but its materials list was not audited in this pass."])
    results["C042"] = record(
        "found", [simple_material("C042", "book", CS_COURSES_URL,
            "The book ‘A Tour of C++ (3rd edition)’ will be read over the first half of the course.",
            "Design using C++ entry", "The department course page explicitly says it will be read in the first half.",
            title="A Tour of C++", citation="Bjarne Stroustrup, A Tour of C++, 3rd edition",
            assignment_role="assigned reading")],
        [source(CS_COURSES_URL, "Courses — Department of Computer Science", "The book ‘A Tour of C++ (3rd edition)’ will be read over the first half of the course.", "Design using C++ entry")],
        ["Edition is explicit. No ISBN or more precise chapter/page assignment is given on the course page."])
    results["C043"] = record("not-researched", [], [],
        ["The department listing links a separate course syllabus, but that syllabus was not audited for bibliography in this pass."])

    # MBA materials are tied to the official MBA core course descriptions and current public section pages.
    cbs = {
        "C044": ("searched-no-public-material", "B6500", "Lead: People, Teams, Organizations",
                 "Methods of instruction include individualized feedback, cases, role-plays and experiential exercises.",
                 "No Fall 2026 section syllabus or titled learning resource was posted on the course page."),
        "C045": ("found", "B6001", "Financial Accounting",
                 "We briefly discuss recent developments and news articles related to ESG issues after each topic.",
                 "Fall 2026 section pages state ‘No Syllabus’; no article titles or textbooks are named."),
        "C046": ("source-access-limited", "B6301", "Foundations of Valuation",
                 "The course will be a mix of lectures and cases; students solve in-class exercises in Excel.",
                 "The Fall 2026 page exposes downloadable section syllabi, but retrieval redirects to a short-lived file URL that the available browser fetch cannot read."),
        "C047": ("searched-no-public-material", "B6100", "Managerial Statistics",
                 "Topics include basic data analysis, random variables and probability distributions, interval estimation, hypothesis testing and regression.",
                 "Fall 2026 section pages state ‘No Syllabus’; no textbook or reading list is named."),
        "C048": ("found", "B6502", "Strategy Formulation",
                 "Learning is primarily through discussion of cases and articles with supporting short lectures and written assignments.",
                 "The current section page states ‘No Syllabus’; exact case/article titles are not listed."),
        "C049": ("searched-no-public-material", "B6200", "Managerial Economics",
                 "The course examines how managers make day-to-day decisions concerning consumer demand, costs, pricing, and competition.",
                 "Fall 2026 section pages state ‘No Syllabus’; no named textbook or reading list is present."),
        "C050": ("ambiguous", "", "Corporate Finance",
                 "The MBA core curriculum describes Corporate Finance as a required course with lectures and in-class case discussions.",
                 "The saved v0.4 record has no course code; the public B5300 page is identified as EMBA, and the current full-time MBA section identity was not established."),
        "C051": ("found", "B6101", "Business Analytics",
                 "We use spreadsheets and the tools Solver and Crystal Ball to implement, solve and analyze the models.",
                 "Fall 2026 sections state ‘No Syllabus’; course description explicitly identifies spreadsheet/Solver/Crystal Ball use."),
        "C052": ("source-access-limited", "B6601", "Marketing",
                 "Fall 2026 B6601 sections expose a ‘Download Syllabus’ link.",
                 "The public download redirected to a short-lived S3 URL and was not readable through the available web fetch; the syllabus contents and reading assignments remain unknown."),
        "C053": ("found", "B6201", "Global Economic Environment",
                 "The issues discussed in the course are continually related to current events and real-world examples.",
                 "Fall 2026 section pages state ‘No Syllabus’; no named article list is present."),
        "C054": ("ambiguous", "B6102", "Operations Management",
                 "The course page covers process flow, supply chains, capacity planning, facility location, and total quality management.",
                 "The core page places this course in the second term; the public course page has historical Spring/Summer 2026 sections but no Spring 2027 section or syllabus snapshot."),
    }
    for cid, (status, code, title, excerpt, gap) in cbs.items():
        page_url = f"https://courses.business.columbia.edu/{code}" if code else CBS_CORE_URL
        source_url = page_url if code else CBS_CORE_URL
        materials: list[dict[str, Any]] = []
        if cid == "C044":
            materials = [simple_material(cid, t, source_url, excerpt, "Course description",
                "Instruction methods are described, but individual cases/exercises are not titled.",
                assignment_role="in-class teaching material, titles not listed")
                for t in ("case studies", "role-play exercises", "experiential exercises")]
        elif cid == "C045":
            materials = [simple_material(cid, "news articles", source_url, excerpt, "Course description",
                "Recent articles are discussed after each topic; individual titles are not supplied.",
                assignment_role="used in course discussions, titles not listed")]
        elif cid == "C046":
            materials = [simple_material(cid, "case studies", source_url, excerpt, "Course description",
                "The course uses cases; individual case titles are not supplied.", assignment_role="used in class, titles not listed"),
                simple_material(cid, "software tool", source_url, excerpt, "Course description",
                "Students solve in-class exercises in Excel.", title="Microsoft Excel", citation="Excel", assignment_role="used in class")]
        elif cid == "C048":
            materials = [simple_material(cid, t, source_url, excerpt, "Core curriculum course description",
                "The course description specifies discussion of these materials but gives no individual titles.",
                assignment_role="course learning material, titles not listed")
                for t in ("business cases", "articles")]
        elif cid == "C051":
            materials = [simple_material(cid, "software tool", source_url, excerpt, "Core curriculum course description",
                "The course description says these tools are used to implement, solve, and analyze models.",
                title=title_name, citation=title_name, assignment_role="used in course")
                for title_name in ("Spreadsheets", "Solver", "Crystal Ball")]
        elif cid == "C052":
            materials = [simple_material(cid, "course syllabus", source_url, excerpt, "Fall 2026 section syllabus field",
                "A current section exposes a syllabus download, but the contents could not be retrieved.",
                assignment_role="syllabus link available; contents unavailable")]
        elif cid == "C053":
            materials = [simple_material(cid, "current-events examples", source_url, excerpt, "Course description",
                "The course description states current events and real-world examples are used; it does not name articles.",
                assignment_role="course examples, exact sources not listed")]

        source_title = title if code else "Core Curriculum — Columbia Business School"
        results[cid] = record(status, materials,
            [source(source_url, source_title, excerpt, "Official current core/course page"),
             source(CBS_CORE_URL, "Core Curriculum — Columbia Business School",
                    f"{title} appears in the official MBA core curriculum.", "MBA core curriculum")], [gap])
    return results


def load_baseline_courses(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return [row for row in csv.DictReader(stream) if row.get("school") == "Columbia"]


def build_ledger(catalog: dict[str, Any], baseline: list[dict[str, str]],
                 reviewed: dict[str, dict[str, Any]], checked_on: str) -> tuple[dict[str, Any], dict[str, Any]]:
    rows = []
    for course in catalog["courses"]:
        materials = catalog_material_cues(course)
        status = "found" if materials else "searched-no-public-material"
        gaps = (["The official catalog description identifies material types but gives no specific title/citation for some items.",
                 "Only the official course description block was searched; an instructor syllabus, department course site, or CourseWorks materials may contain additional sources."]
                if materials else
                ["The official catalog description block contains no named materials or reading-list entry.",
                 "An instructor syllabus, department course site, or CourseWorks material list was not searched, so absence here does not establish that the course uses no materials."])
        rows.append({
            "course_key": course["course_key"],
            "course_record_id": course["course_record_id"],
            "university": "Columbia University",
            "course_code": course["code"],
            "course_title": course["title"],
            "catalog_year": course["catalog_year"],
            "course_source_url": course["source_url"],
            "status": status,
            "materials": materials,
            "searched_sources": [{"source_url": course["source_url"],
                                  "source_title": "Columbia Engineering Bulletin 2026-27 course description",
                                  "evidence_excerpt": "Course description screened for explicit book, reading, paper, article, and case-study references.",
                                  "evidence_location": "Course description block",
                                  "checked_on": checked_on}],
            "gaps": gaps,
            "checked_on": checked_on,
        })

    for course in baseline:
        cid = course["course_id"]
        evidence = reviewed.get(cid)
        if evidence is None:
            evidence = {"status": "not-researched", "materials": [], "searched_sources": [],
                        "gaps": ["No course-specific material source was checked in this pass."]}
        row = {
            "course_key": f"columbia:v0.4:{cid}",
            "course_record_id": cid,
            "university": "Columbia University",
            "course_code": "" if course["course_code"] == "No code listed" else course["course_code"],
            "course_title": course["title"],
            "catalog_year": course["version"],
            "course_source_url": course["source_url"],
            "status": evidence["status"],
            "materials": evidence["materials"],
            "searched_sources": evidence["searched_sources"],
            "gaps": evidence["gaps"],
            "checked_on": checked_on,
        }
        rows.append(row)
    rows.sort(key=lambda row: row["course_key"])
    keys = [row["course_key"] for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate course_key in Columbia materials ledger")
    payload = {"institution": "Columbia University", "courses": rows}
    from collections import Counter
    status_counts = dict(sorted(Counter(row["status"] for row in rows).items()))
    manifest = {
        "institution": "Columbia University",
        "catalog_year": "2026-27",
        "checked_on": checked_on,
        "material_ledger_rows": len(rows),
        "engineering_catalog_rows": len(catalog["courses"]),
        "legacy_v04_columbia_rows": len(baseline),
        "status_counts": status_counts,
        "required_reading_list_items": sum(1 for r in rows if r["course_record_id"] == "C032"
                                           for m in r["materials"] if m["assignment_role"] == "required"),
        "optional_reading_list_items": sum(1 for r in rows if r["course_record_id"] == "C032"
                                           for m in r["materials"] if m["assignment_role"] == "optional"),
        "no_books_downloaded": True,
        "registrar_feeds_redistributed": False,
        "registrar_feed_access_note": "The Columbia Registrar Course Information and Textbooks feeds are public, but their published terms prohibit modification or redistribution without permission. No feed payload was saved.",
        "business_syllabus_access_note": "Current CBS pages expose some section-syllabus links. The B6601 link tested redirects to a short-lived S3 URL that the available fetch tool cannot retrieve; no signed URL or downloaded syllabus is retained.",
        "ledger_scope_note": "Each Engineering course description was screened for explicit material cues; status only describes that official description page. Instructor websites, syllabi, and CourseWorks materials were not searched for all 937 courses. The 27 legacy Columbia course identities have separate course-level evidence. This is not an exhaustive university-wide materials audit.",
    }
    return payload, manifest


def write_snapshot(out_dir: Path, payload: dict[str, Any], manifest: dict[str, Any]) -> None:
    out_dir = out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"Choose a new or empty output directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    compressed = lzma.compress(raw, preset=6)
    entry = {"file": "columbia-materials.json.xz", "records": len(payload["courses"]),
             "compressed_bytes": len(compressed), "compressed_sha256": hashlib.sha256(compressed).hexdigest()}
    manifest["files"] = [entry]
    (out_dir / entry["file"]).write_bytes(compressed)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                            encoding="utf-8")
    print(f"Saved Columbia materials status for {len(payload['courses'])} course keys to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=CATALOG_PATH)
    parser.add_argument("--baseline", type=Path, default=BASELINE_PATH)
    parser.add_argument("--out", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--delay", type=float, default=0.2)
    args = parser.parse_args()
    try:
        with lzma.open(args.catalog, "rt", encoding="utf-8") as stream:
            catalog = json.load(stream)
        designing_html = fetch_html(DESIGNING_AGENTS_URL, args.timeout)
        time.sleep(args.delay)
        ai_native_html = fetch_html(AI_NATIVE_READING_LIST_URL, args.timeout)
        checked_on = date.today().isoformat()
        reviewed = reviewed_baseline_evidence(designing_html, ai_native_html, checked_on)
        payload, manifest = build_ledger(catalog, load_baseline_courses(args.baseline), reviewed, checked_on)
        write_snapshot(args.out, payload, manifest)
    except (OSError, ValueError, KeyError, TypeError, lzma.LZMAError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
