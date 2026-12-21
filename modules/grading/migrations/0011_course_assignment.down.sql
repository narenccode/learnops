-- Deletes the saved assignment lists; the next fetch saves them again. Confirmed pairs
-- (grading.assignment_key) are not touched.
DROP TABLE grading.course_assignment;
