-- No CASCADE: this fails while any grading table is still there, so it never removes data by surprise.
DROP SCHEMA grading;
