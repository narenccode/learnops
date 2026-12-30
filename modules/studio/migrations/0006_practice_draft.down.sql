-- Undo 0006: drop only the table of practice drafts. Nothing else refers to it, so no package,
-- version or build changes. The drafts in it are lost; the `.h5p` files of approved items live in
-- the package versions' storage and stay.
DROP TABLE studio.practice_draft;
