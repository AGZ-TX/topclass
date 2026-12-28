# Open-ended expertise matching

The user clarified that Topclass must use one useful matching process across
fields and specialties. Robotics is one evaluation example. A fixed profession
taxonomy, topic-specific matching exception or hand-selected curriculum cannot
define the product's supported scope.

The broader source audit found several reusable failures. The extractor removed
requested actions such as evaluate and explain. Action-first ranking put generic
verbs ahead of specific subject matter. A cutoff before reranking could hide a
rare specialty among many common-action matches. A manufacturing description
containing visual, design and communication vocabulary became a visual-design
must-have without a semantic review.

The implementation now preserves work actions and handles unlisted verbs after
a role description. Common English action forms and irregular academic plurals
share retrieval tokens; no field registry is needed for a new specialty. The
physical/calibration-specific matching guards are removed. Weak source matches
remain review candidates with explicit missing terms and context checks.

Retrieval checks complete phrases and individual substantive task terms before
the candidate union. Original course text supplies document-frequency weights;
model labels and book titles do not supply task evidence. The shortlist uses
task specificity and source context, then preserves candidates for different
parts of the requested work. This allows a domain foundation and a relevant
method to remain available for the local agent to compare.

The review packet includes original source passages and lineage for each
course/task candidate. Every requested task has an explicit review status,
including tasks with no candidate. The normal command enables semantic review:
unreviewed word overlap cannot produce a must-have recommendation or close an
essential task gap. Exact local source reviews remain the decision step.

The same checks apply to book availability and reading roles across fields.
Bookless courses stay unusable enrichment leads. Optional interests remain
optional. A missing book or source passage is a data gap, and a malformed
bibliographic candidate needs original-citation review. None of these states
can be repaired by claiming that an unread book teaches the requested method.

Validation includes source-backed host-review fixtures in medicine, public
health, law, education, business, history, design, engineering, linguistics and
unfamiliar specialties. Negative cases cover conflicting word senses, aliases
that cannot close task gaps, bookless exact matches and more than 1,000 common
action matches crowding out a rare specialty. The real saved-catalog audit is
under `derived_private/cross-field-outcome-check`; it distinguishes retrieval
failures from missing book/source evidence.
