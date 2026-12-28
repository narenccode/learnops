"""Every string of the shared rule library (PRD UI-07): rule findings, fix hints and the
package builder's errors."""

# The rules (wording from checker design section 3.4). `{name}` is "title (idnumber)", or
# "title (section N)" for an item without an idnumber.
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
LIST_LAST = "{first} and {last}"
CK03_FINDING = (
    "The graded activities add up to {sum} points, but the course target is {target} "
    "(difference {difference})."
)
CK03_FIX = (
    "Change the points of the graded activities, or the course target, so they are equal. "
    "Graded items counted: {items}."
)
CK03_ITEM = "{name}: {points}"
CK03_NO_ITEMS = "none"
CK03_NO_TARGET = (
    "No course points target was given for this backup, so the points were not compared. Give "
    "the declared total when the model is built."
)
CK03_INEXACT = (
    "The points could not be read as exact decimal numbers, so they were not compared. Read the "
    "model with its numbers kept as written."
)
CK04_FINDING = (
    "The access condition of {name} waits for an activity that is not in the course."
)
CK04_FIX = "Point the condition at an activity that exists in this course, or remove the condition."
CK05_FINDING = "{names} wait for each other in a circle, so none of them can open."
CK05_SELF = (
    "{name} waits for something that can only be completed after it opens (itself, or an "
    "activity inside it), so it can never open."
)
CK05_FIX = (
    "Remove one condition from the circle so at least one of these items opens first."
)
CK05_UNSURE = (
    "{name} is in a circle of unlock rules with an 'or', a negated condition or a wait for "
    "'passed' or 'failed', so it was not proven that it can never open. Check the access "
    "conditions in Moodle."
)
CK09_NO_TABLE = "{name} has no marking table."
CK09_NO_TOTAL = "{name} has a marking table whose points cannot be added up."
CK09_MISMATCH = (
    "{name} has a marking table worth {table} points but is graded out of {points}."
)
CK09_FIX = (
    "Add a marking table to the task description (PRD B1.3), with rows that add up to the "
    "assignment's points."
)
CK09_UNGRADED = (
    "{name} is not graded. The marking-table rule is for graded assignments, and the course "
    "package contract does not say so yet, so it was not checked."
)
CK09_PROTECTED = (
    "{name} is a protected item, which LearnOps never changes, so its marking table was not "
    "checked."
)
CK09_UNKNOWN = "The model does not say whether {name} has a marking table. Check the task in Moodle."
CK09_INEXACT = "The points of {name} could not be read as exact decimal numbers, so they were not compared."
CK13_FINDING = "{name} unlocks {dependants} but has no completion tracking, so it can never count as complete."
CK13_FIX = "Turn on completion tracking for {name} (PRD B1.2 rule 5)."
CK12_FINDING = "{name} refers to media by a full address: {urls}."
CK12_FIX = (
    "Store the media file with the course and refer to it by a relative path, for example "
    "media/week-01/diagram.png (PRD C-08)."
)
CK12_ABSENT = (
    "The model does not list the media {name} refers to, so its media references were not "
    "checked. Build the model from the package or backup with the model builder."
)
CK01_FINDING = (
    "{name} can never be reached by a learner: its access condition can never be met."
)
CK01_FIX = (
    "Change the access condition of {name}, or of the item it waits for, so a learner who works "
    "through the course in order can reach it."
)
CK01_EXPLAINED = "{name} cannot be reached: explained by {rules}."
CK01_UNKNOWN = (
    "It was not possible to tell whether a learner can reach {name}. Check its access conditions "
    "in Moodle."
)
CK01_TOO_MANY = (
    "CK-01 was not run: the course has {count} sections and activities, more than the {limit} "
    "it can follow. Check the access conditions in Moodle."
)
CK01_TOO_DEEP = (
    "CK-01 was not run: a chain of access conditions is too long to follow. Check the access "
    "conditions in Moodle."
)
CK02_FINDING = (
    "{name} can never be marked complete: its completion rule asks for {condition}, which this "
    "activity does not have."
)
CK02_FIX = (
    "Change the completion rule of {name} to one the activity supports, for example 'view' for "
    "a page, or add the missing grade item."
)
CK02_SUBMIT = "a submission"
CK02_USE_GRADE = "a grade"
CK02_PASS_GRADE = "a passing grade"
CK02_AND = " and "
CK02_UNSURE = (
    "{name} completes on submission, and it is not known whether the type '{type}' takes one. "
    "Check the completion rule in Moodle."
)
COURSE_COMPLETION = "course completion"
BADGE = "badge '{name}'"
BADGES = "badges"
CK07_MISSING = "The protected item {idnumber} is missing."
CK07_DUPLICATE = "The protected item {idnumber} is present {count} times."
CK07_CHANGED = "The protected item {idnumber} is changed: {changes}."
CK07_CHANGE = "{field} was {old}, now {new}"
CK07_CRITERIA = "The criteria of the {where} differ from the template: {changes}."
CK07_REMOVED = "{criterion} was removed"
CK07_ADDED = "{criterion} was added"
CK07_GONE = "The template's {where} is missing from the course."
CK07_FIX = (
    "Restore the protected item from the template course. LearnOps never generates or changes "
    "protected items (PRD B1.4)."
)
CK07_NO_REFERENCE = (
    "The protected item {idnumber} was not compared: no template course model was given. Give "
    "one to compare it."
)
CK07_NO_REFERENCE_CRITERIA = (
    "The completion and badge criteria were not compared: no template course model was given. "
    "Give one to compare them."
)
CK07_NOT_IN_TEMPLATE = (
    "The protected item {idnumber} was not compared: the template model does not hold it exactly "
    "once. Check that it is the right template."
)
CK07_TEMPLATE_BROKEN = (
    "The criteria of the {where} were not compared: the template's own criteria name a missing "
    "activity. Fix the template."
)
CK07_CRITERIA_ABSENT = (
    "The criteria of the {where} were not compared: this backup does not carry them. Make a full "
    "course backup and try again."
)
CK07_TEMPLATE_ABSENT = (
    "The template model does not carry the {what}, so they were not compared."
)
CK07_UNREAD = (
    "Part of the protected item {idnumber} could not be compared ({field}). Compare it with the "
    "template in Moodle."
)
CK07_PACKAGE = (
    "A package never holds protected items, so there is nothing to compare. Check the .mbz "
    "backup of the restored course."
)
CK08_FINDING = "The {where} criteria name {reference}, which is not in the course."
CK08_FIX = "Point the criteria at activities that exist, or remove the stale criterion."
CK08_PACKAGE = (
    "A package carries no completion or badge criteria. Check the .mbz backup of the restored "
    "course."
)
CK08_ABSENT = (
    "This backup does not carry the {what}, so its criteria were not checked. Make a full course "
    "backup and try again."
)
CK07_NOT_APPLIED = (
    "Not applied: the course holds no protected item and no template course model was given. "
    "Give the template model if this course was made from it."
)
CK08_NO_CRITERIA = (
    "Not applied: the course has no completion or badge criteria. Nothing to do unless it "
    "should have them."
)
BUILD_TIMEZONE = (
    "SITE_TIMEZONE is '{value}', which is not a time-zone name. Set it to a name such as "
    "Asia/Kolkata (see .env.example)."
)
BUILD_BODY_NOT_UTF8 = "{path} is not UTF-8 text, so the package was not read."
BUILD_BODY_NOT_UTF8_FIX = (
    "Save the file with UTF-8 encoding and check the package again."
)
BUILD_BAD_MODEL = (
    "The model builder made a course model that does not match B2. This is a defect in the "
    "checker, not in your course. Report it with the package you were checking."
)
