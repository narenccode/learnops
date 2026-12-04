"""Every user-facing text of the rules (PRD UI-05, UI-07; wording from checker design §3.4).

`{name}` is "title (idnumber)", or "title (section N)" for an item without an idnumber.
"""

SECTION = "section {number}"
NAMED_SECTION = "section {number} ({title})"
UNTITLED = "Untitled {type}"
WITH_IDNUMBER = "{name} ({idnumber})"
IN_SECTION = "{name} (section {number})"

CK06_HOLDER_SECTION = "{name} in section {number}"
CK06_DUPLICATE = "The idnumber '{idnumber}' is used by {count} items: {items}."
CK06_INVALID = "'{idnumber}' on {title} is not a valid idnumber."
CK06_FIX = (
    "Give every item its own idnumber of lowercase letters and digits joined by hyphens, "
    "for example wk-02-task."
)

CK10_FINDING = (
    "{name} does not use marking workflow, so a saved grade can reach learners before a mentor "
    "releases it."
)
CK10_FIX = "Turn on 'Use marking workflow' in the assignment's grade settings (PRD B1.2 rule 4, C-09)."
CK10_PACKAGE = (
    "A package model does not say whether {name} uses marking workflow. Check the .mbz backup "
    "of the restored course."
)
CK10_UNKNOWN = "The model does not say whether {name} uses marking workflow. Check the setting in Moodle."

CK11_FINDING = (
    "The practice activity {name} has a grade item; practice must stay ungraded."
)
CK11_FIX = (
    "Remove the grade from the H5P activity (set its grade type to none). Practice is never "
    "graded (PRD B7)."
)
