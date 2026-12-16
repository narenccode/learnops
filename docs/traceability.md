Warning: truncated output (original token count: 106853)
Total output lines: 2712

# Traceability (PRD E4)

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| EXT-09, C-08 â€“ `media_paths` library: slug, relative-path and number validation; `validate_relative_path` is the B6.3 `$defs/relative_path` rule (B6 has no requirement ID of its own, PRD B.0) | `libs/media_paths/tests/test_validation.py`: slugs `test_valid_slugs_are_accepted`, `test_invalid_slugs_are_rejected`, `test_traversal_and_non_ascii_slugs_are_rejected`, `test_validate_slug_returns_false_for_non_strings`; relative paths `test_valid_relative_paths_are_accepted`, `test_invalid_relative_paths_are_rejected`, `test_prd_b6_2_and_other_legitimate_paths_are_accepted`, `test_colon_that_is_not_a_scheme_or_drive_is_accepted`, `test_scheme_or_drive_at_the_start_is_rejected`, `test_unsafe_relative_paths_are_rejected`, `test_validate_relative_path_returns_false_for_non_strings`; Unicode Cc and complete Cf, explicit Unicode 15.0.0 tables (guide decision) `test_control_and_format_characters_are_rejected`, `test_range_tables_are_sorted_non_overlapping_and_not_adjacent`, `test_range_tables_hold_the_unicode_15_0_counts`, `test_every_range_is_rejected_at_its_edges_and_inside`, `test_code_point_next_to_a_range_is_accepted`, `test_private_use_surrogate_and_unassigned_are_not_rejected_by_category`, `test_tables_match_the_unicode_database_of_the_running_python`, `test_mismatch_check_reports_a_new_unicode_version`, `test_mismatch_check_reports_a_character_whose_category_changed`; no `%` anywhere (guide decision) `test_percent_sign_is_rejected_anywhere`, `test_encoded_characters_without_a_percent_sign_are_accepted`; same rule as the contract `test_every_valid_shared_vector_is_accepted`, `test_every_invalid_shared_vector_is_rejected`, `test_library_and_schema_pattern_agree_on_every_code_point`; helpers `test_require_slug_returns_valid_value`, `test_require_slug_error_names_the_field`, `test_require_positive_int_returns_valid_value`, `test_require_positive_int_rejects_non_integers`, `test_require_positive_int_rejects_values_below_one`, `test_require_int_in_range_returns_valid_value`, `test_require_int_in_range_rejects_values_outside_the_range`, `test_require_int_in_range_rejects_non_integers`. Not enforced in v1 (guide decision): Windows reserved names, Unicode normalization, a maximum length | Show that `validate_relative_path` accepts `slides/001.jpg` and rejects `../720p.mp4`, `%2e%2e/720p.mp4`, `lecture%20notes.mp4`, `https://example.org/x.mp4` and paths containing U+061C or U+202E, and accepts one containing U+E000; show that `require_slug("../x", "cohort")` raises a clear error | â€” |
| EXT-09, C-08 â€“ `media_paths` library: B6.1 media path templates (defaults, placeholders, required and segment-separated identifying placeholders, checked once at load; slugs and numbers 1â€“99; output is a safe relative path; known v1 limit, guide decision: custom lesson and live-class templates are not checked against each other, so an administrator's custom templates can give a lesson and a live class the same folder, in either direction, while the defaults cannot collide; no cross-check before the freeze, to be revisited after Release 0 only if adopters need it; documented in the README) (B6 has no requirement ID of its own, PRD B.0) | `libs/media_paths/tests/test_paths.py`: `test_course_lesson_path_uses_prd_template`, `test_live_class_path_uses_prd_template`, `test_path_numbers_are_zero_padded`, `test_default_templates_match_prd_b6_1`, `test_default_templates_use_exactly_the_documented_placeholders`, `test_default_templates_are_loaded_checked_templates`, `test_posixpath_join_adds_a_file_name_to_a_folder_with_or_without_a_slash`, `test_required_placeholders_are_the_guide_decision`, `test_course_lesson_custom_template_with_documented_placeholders`, `test_live_class_custom_template_with_documented_placeholders`, `test_each_course_lesson_placeholder_is_supported`, `test_each_live_class_placeholder_is_supported`, `test_template_without_identifying_placeholder_is_rejected`, `test_identifying_placeholders_sharing_a_segment_are_rejected`, `test_identifying_placeholder_may_share_a_segment_with_numbers`, `test_missing_placeholder_error_names_every_missing_one`, `test_number_placeholders_are_optional`, `test_lessons_differing_only_by_lesson_slug_get_different_folders`, `test_template_is_checked_once_when_loaded_not_at_each_call`, `test_checked_template_cannot_be_created_unchecked`, `test_path_functions_reject_an_unloaded_template`, `test_lesson_template_is_not_accepted_for_live_class`, `test_unknown_placeholder_is_rejected_with_clear_error`, `test_lesson_placeholder_in_live_class_template_is_rejected`, `test_malformed_template_is_rejected`, `test_format_spec_or_conversion_is_rejected`, `test_escaped_literal_braces_are_allowed`, `test_template_producing_unsafe_path_is_rejected_at_load`, `test_unsafe_live_class_template_is_rejected_at_load`, `test_non_string_template_is_rejected`, `test_course_lesson_rejects_invalid_slugs`, `test_live_class_rejects_invalid_slugs_and_cohorts`, `test_cohort_in_slug_form_such_as_a_date_is_accepted`, `test_non_string_slug_is_rejected`, `test_course_lesson_rejects_non_integer_numbers`, `test_course_lesson_rejects_numbers_outside_1_to_99`, `test_course_lesson_accepts_numbers_1_and_99`, `test_live_class_rejects_non_integer_number`, `test_live_class_rejects_number_outside_1_to_99`, `test_live_class_accepts_number_99`. Not decided, so not tested: whether a custom template must end with `/` (the README says to join file names with `posixpath.join`, which handles both) | Load the default and a custom template; show that a template without `{lesson_slug}`, `{course_slug}{module_slug}/`, an unknown placeholder, a `../` slug, `module_number=100` and `module_number=True` are rejected with a clear message | â€” |
| EXT-09, C-08 â€“ `media_paths` library: B6.4 media signing interface (`none` baseline); `sign()` accepts only paths that pass `validate_relative_path`, so no `%` (B6 has no requirement ID of its own, PRD B.0) | `libs/media_paths/tests/test_signing.py`: `test_none_signer_builds_media_url`, `test_none_signer_accepts_custom_ttl`, `test_none_signer_removes_trailing_slash_from_base_url`, `test_none_signer_implements_media_signer_interface`, `test_default_ttl_matches_prd_b6_4`, `test_none_signer_output_has_no_signature_or_expiry`, `test_valid_base_urls_are_joined_with_a_single_slash`, `test_invalid_base_urls_are_rejected`, `test_base_url_error_does_not_echo_credentials`, `test_non_string_base_url_is_rejected`, `test_sign_percent_encodes_path_characters`, `test_sign_rejects_unsafe_relative_paths`, `test_decoding_a_none_signed_url_never_yields_a_traversal`, `test_sign_uses_validate_relative_path`, `test_sign_rejects_non_integer_ttl`, `test_sign_rejects_ttl_below_one`, `test_media_signing_none_returns_none_signer`, `test_create_media_signer_reads_os_environ_by_default`, `test_planned_signing_modes_raise_not_implemented_config_error`, `test_unknown_signing_modes_raise_config_error`, `test_missing_media_signing_raises_config_error`, `test_missing_media_base_url_raises_config_error`, `test_invalid_media_base_url_raises_config_error`, `test_config_error_is_a_value_error` | Select the signer with `MEDIA_SIGNING=none` and build a plain media URL; show that `%2e%2e/720p.mp4` is refused and that `hmac`/`s3` and unknown modes give a configuration error. Only `none` is implemented (enough for the baseline per B6.4) | â€” |

## Contract example checking engine (PRD B.0 rule 1, E1), Release 0 foundation

Files: `libs/contracts/example_check.py`, tests in `libs/contracts/tests/test_example_check.py`.
Reference EXT-09 (the `contracts` library); the E1 "Contract" test level. This is the engine of
the repository-wide validator `validate_examples.py`, added by the next pull request, so nothing
runs it in CI yet. What is not checked yet is listed in `libs/contracts/README.md`.

| Rule | PRD | Test(s) |
|---|---|---|
| Every example (JSON or YAML) is validated against its schema, with every error reported in a fixed order | E1 | `test_check_valid_example_passes`, `test_check_invalid_example_is_one_violation_with_its_place_and_keyword`, `test_check_reports_every_error_in_a_fixed_order`, `test_check_one_failure_among_passing_examples` |
| Unreadable examples, unusable schemas (unreadable, invalid, a `$schema` that is not a string) and content nested too deeply are reported with a hint instead of a traceback. A `$ref` that cannot be resolved is reported the same way, **but only when an example reaches it** | E1, B.0 rule 4 | `test_check_unreadable_example_is_an_error`, `test_check_non_string_schema_keyword_is_an_invalid_schema`, `test_check_deeply_nested_example_is_unreadable_not_a_traceback`, `test_check_recursion_while_validating_is_reported_for_each_affected_example`, `test_check_deeply_nested_schema_is_reported_and_its_examples_not_validated`, `test_check_examples_of_an_unusable_schema_are_not_validated`, `test_check_reference_reached_by_the_last_example_leaves_none_passed`, `test_check_broken_schema_without_examples_reports_only_the_schema` |
| Known limits are stated and pinned by tests, so the documents cannot promise more than the code does: a dangling `$ref` no example reaches is not found; `date` is checked but `date-time` is not; `referencing`, imported directly, is a pinned and licensed dependency | CLAUDE.md Â§2.10 | `test_check_dangling_reference_in_a_branch_no_example_reaches_is_not_found`, `test_check_asserts_date_but_not_date_time`, `test_check_documented_format_lists_match_the_configured_checker`, `test_referencing_is_a_declared_pinned_dependency_with_its_licence` |

## Contract examples validate against their schemas (PRD B.0 rule 1, E1), Release 0 foundation

Files: `libs/contracts/validate_examples.py` (run by CI's "Validate contract examples" step), tests
in `libs/contracts/tests/test_validate_examples.py`. Shared validator reference EXT-09 (the
`contracts` library); this is the E1 "Contract" test level ("every example ... validates against
its schema, CI, every PR"). It does not cover "generated files" from E1, because no module
generates contract files yet. What is still not checked is listed in `libs/contracts/README.md`. Each schema and its examples are checked by the engine
(previous section).

| Rule | PRD | Test(s) |
|---|---|---|
| Every versioned schema has at least one example | B.0 rule 1 | `test_schema_without_an_example_in_either_layout_is_an_error`, `test_no_schemas_at_all_is_an_error`, `test_several_schemas_are_each_paired_with_their_own_examples`, `test_both_example_layouts_work_alone_and_together` |
| Every example (JSON or YAML) validates against its schema; CI fails otherwise | E1 | `test_real_repository_examples_all_pass`, `test_invalid_example_names_example_schema_place_and_keyword`, `test_invalid_example_is_one_schema_violation`, `test_one_failure_among_passing_examples_still_fails`, `test_script_runs_as_ci_runs_it` |
| Unreadable examples and broken schemas are errors, never skipped | E1 | `test_unreadable_example_is_an_error`, `test_examples_of_an_unusable_schema_are_counted_but_not_validated` |
| A `$ref` that an example reaches and that cannot be resolved is reported with a hint instead of a traceback. A dangling `$ref` that no example reaches is not found (engine section) | B.0 rule 4 | `test_examples_of_an_unusable_schema_are_counted_but_not_validated` (cases `dangling-local-ref`, `external-ref`) |
| Examples in the folder layout and in the flat layout `<name>.v<N>.<suffix>.json` are both validated; `v1` never takes `v10` | B.0 rule 1 | `test_both_example_layouts_work_alone_and_together`, `test_several_schemas_are_each_paired_with_their_own_examples`, `test_invalid_example_names_example_schema_place_and_keyword` (flat case) |
| The tests on the real repository list the examples of both layouts by hand, so a contract with flat examples only (#25, #27) does not break them | B.0 rule 1 | `test_both_example_layouts_work_alone_and_together`, `test_real_repository_examples_all_pass`, `test_script_runs_as_ci_runs_it` |
| One extension rule in both layouts (any case; the stem and the suffix word stay lower case), and a missing-example message that names `.json`, `.yaml` and `.yml` | B.0 rule 1, UI-05 | `test_both_example_layouts_work_alone_and_together` (case `any-case-extension`), `test_schema_without_an_example_in_either_layout_is_an_error` |
| A link to a file outside `contracts/` is followed and reported under the link's own path (documented, not refused) | EXT-09 | `test_a_link_to_a_file_outside_contracts_is_followed_and_reported_under_the_link` |
| A schema file not named `<name>.v<N>.schema.json` is reported, never skipped, so a repository with only misnamed schemas cannot pass | B.0 rule 1 | `test_misnamed_schema_is_reported_with_its_path`, `test_misnamed_schema_is_not_treated_as_valid_because_a_folder_matches`, `test_only_misnamed_schemas_never_succeed` |
| An example no schema takes (a flat file or a folder) and a file that is not `.json`, `.yaml` or `.yml` are reported, never skipped; supporting files in a subfolder and hidden files are not | B.0 rule 1, E1 | `test_a_flat_file_that_no_schema_takes_is_an_orphan`, `test_an_example_folder_with_no_schema_is_an_orphan`, `test_a_file_that_is_not_json_or_yaml_is_reported`, `test_supporting_files_in_a_subfolder_and_hidden_files_are_not_reported` |
| A key repeated in one JSON or YAML object is an error (with line and column in YAML); the same key in different objects and a YAML merge key are fine | B.0 rule 1, E1 | `test_a_key_repeated_in_one_object_is_reported`, `test_the_same_key_in_different_objects_is_fine` |
| `NaN`, `Infinity` and `-Infinity` in JSON are errors; ordinary numbers still pass | B.0 rule 1, E1 | `test_json_that_python_accepts_but_json_does_not_is_reported`, `test_ordinary_json_numbers_still_pass` |

## B1 course package contract (v1), Release 0 foundation

Files: `contracts/course-package.v1.schema.json`, `contracts/examples/course-package.v1/`,
`libs/contracts/tests/test_course_package_v1.py`; the package validator in `libs/contracts/*.py`
(shared validator reference EXT-09: the schema stage, idnumbers unique within one package,
configured protected idnumbers, and reading a package folder with its body files) with its tests
`test_validate_course.py`, `test_validate_package.py`, `test_config.py` and `test_report.py`. B1 has no requirement ID of its own in the PRD (it is a contract, PRD B.0), so
no row in the table above maps to it.

FR-S-03 ("Validate against B1 and the checker rule library", Release 2) is deliberately not in the
table above. The tests below cover only the B1-related part of it: structure checks against the
schema. They do not implement FR-S-03, which also needs the checker rule library (Module 2) and
validation on every save in Course Studio. FR-S-03 gets its row in the pull request that
implements it.

### Enforced by the JSON Schema and covered by automated tests

Structure only. Test names are in `test_course_package_v1.py`.

| Rule | PRD | Test(s) |
|---|---|---|
| `schema` equals `learnops.course/v1`; `course` and `sections` required | B1.1 | `test_missing_required_field_is_rejected`, `test_wrong_type_or_value_is_rejected` |
| Required fields and types on course, section and activity (activity `type`, `idnumber`, `title`; section `number`, `title`, `activities`). A section's `idnumber` is **not** required (next row) | B1.1 | same two tests |
| **A section's `idnumber` is optional** (guide's decision, issue #65): absent is valid, alone or on every section, in both modes, and the second example (`course-without-section-idnumber.yaml`) is the first minus the section idnumbers. A present value is still validated: wrong pattern, a type that is not text, `null` and an empty string, and the two protected defaults are all errors | B1.1, B1.2 rule 6, B1.4 | `test_example_without_section_idnumbers_is_valid`, `test_example_without_section_idnumbers_differs_from_the_main_example_only_there`, `test_section_without_idnumber_is_valid` (first section or all, both modes), `test_a_present_section_idnumber_is_still_validated`, `test_invalid_identifier_is_rejected` (empty string), `test_wrong_type_or_value_is_rejected` (`null` and a number), `test_protected_idnumber_is_rejected` |
| `mode` is `full` or `sections-only` | B1.1, B1.4 | `test_wrong_type_or_value_is_rejected`, `test_example_in_sections_only_mode_is_valid` |
| `slug`, `idnumber` and `unlock.after` are lowercase ASCII with hyphens (format only, not uniqueness) | B1.1, B1.2 rule 6 | `test_invalid_identifier_is_rejected` |
| The two default protected idnumbers (`final-project`, `course-feedback`) are rejected on sections and activities, in both modes | B1.4 | `test_protected_idnumber_is_rejected` |
| An assignment has `body`, `points`, `submission` and `completion`; a page has `body` | B1.1 | `test_missing_required_field_is_rejected` |
| `unlock.start_date` is an ISO date string or null (impossible dates are rejected; an unquoted YAML date is rejected) | B1.1 | `test_invalid_start_date_is_rejected`, `test_unquoted_yaml_date_is_rejected_so_it_must_be_quoted` |
| An H5P activity has `graded: false` | B7 | `test_missing_required_field_is_rejected`, `test_wrong_type_or_value_is_rejected` |
| Unknown fields are accepted | B.0 rule 2, EXT-02 | `test_valid_variation_is_accepted` |
| `body` is a path inside the package folder and follows the shared relative-path rule (C-08): the same `$defs/relative_path` pattern as B6.3, including the pinned Unicode 15.0.0 Cc and Cf ranges; the same shared vectors as B6 (every valid vector accepted and every invalid vector rejected, through `$defs/relative_path` alone and through `body` in a whole package); the B1 pattern equals the B6 pattern; with each code point placed after the first character of a one-segment name (`a<c>.mp4`), the pattern rejects exactly Cc, Cf, whitespace, `\`, `?`, `#`, `%` and `:`. The colon is rejected there only because it makes a URL scheme or drive-letter prefix (`a:`), not in every position: `notes/b:c.md` and `12:30.mp4` are valid. The pin and exhaustive tests need Python 3.12 (Unicode 15.0.0) and fail by design on another version | B1.1, C-08, B6.3 | `test_every_valid_path_vector_is_accepted`, `test_every_invalid_path_vector_is_rejected`, `test_body_accepts_every_valid_path_vector`, `test_body_rejects_every_invalid_path_vector`, `test_b1_relative_path_pattern_is_exactly_the_b6_pattern`, `test_python_unicode_database_is_the_pinned_version`, `test_unicode_15_0_has_2_cc_and_21_cf_ranges`, `test_pattern_rejects_exactly_cc_and_cf_among_all_code_points`, `test_body_that_is_not_a_relative_path_is_rejected` |
| The schema is valid, and the example package validates (also as `sections-only`) | B.0 rule 1 | `test_schema_is_a_valid_draft_2020_12_schema`, `test_example_package_is_valid`, `test_example_in_sections_only_mode_is_valid` |

Enforced and tested, but chosen in the schema rather than stated as a rule in the PRD (to be
confirmed by the contract reviewers): the `type` spellings `url` and `label`; `completion` limited
to `submit`; `submission` limited to `onlinetext` and `file`; `section.number` at least 1; points
as non-negative integers; non-empty titles; `activities` and `sections` not empty. (The shape of
`body` is no longer in this list: it is the shared relative-path rule, stated in PRD B1.1 and
listed in the table above.)

### Enforced by validator code (`libs/contracts`) and covered by automated tests

`validate_course_document()` runs the schema on a parsed `course.yaml`, then (when the structure
is valid) the idnumber rules, and returns a report. `validate_package()` does the same for a
package folder: it reads `course.yaml` first and, when that is valid, also checks the body files. Settings come in through `ValidationConfig`;
the library reads no environment variables. Test names are in `test_validate_course.py`
(course.yaml as parsed data), `test_validate_package.py` (a package fol…96853 tokens truncated…it, if any); a check belongs to a run, once per `check_key` | `test_a_check_run_belongs_to_a_version_and_its_checks_to_the_run`, `test_a_check_is_one_per_key_says_why_unless_it_passed_and_keeps_short_evidence`; live: `test_a_check_run_needs_a_version_and_its_checks_a_run`, `test_a_check_is_stored_once_per_key_with_its_result` | â€” | Apply |
| PRD C3.5, module rule 3: a check is one of the six names; an unknown name or result is refused | `test_every_state_list_is_a_check_with_exactly_the_design_values`; live: `test_a_bad_check_is_refused_by_its_rule` | â€” | Apply |
| Module rule 4, design Â§5.3: a fail or error always has a reason code and a pass none; evidence is short (at most 500 characters) and says whether it is the learner's text | `test_a_check_is_one_per_key_says_why_unless_it_passed_and_keeps_short_evidence`; live: `test_a_bad_check_is_refused_by_its_rule` | â€” | Apply |
| OPS-07, decision 0024: the down drops exactly what the up created | `test_each_down_drops_exactly_what_its_up_creates`; live: `test_down_removes_the_schema_and_up_applies_again` | â€” | Apply |

## Grading: drafts, approvals and write attempts (`modules/grading/migrations/0009_review_and_write`), Release 4

Tests in `test_grading_migrations_static.py` and `test_grading_migrations_postgres.py` (PostgreSQL 16; skipped unless
`TEST_DATABASE_URL` names an empty database; CI has none). Foundation for FR-G-03, FR-G-05 to FR-G-07: nothing fills
these tables yet.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-03 (foundation), module rule 4: one draft per criterion; a scored draft has finite nonnegative score and evidence; an unusable draft set says why | `test_a_draft_is_one_per_criterion_and_has_a_score_only_when_available`; live: `test_a_draft_is_one_per_criterion_and_scored_only_when_available`, `test_a_draft_set_says_why_unless_it_is_usable` | â€” | Apply |
| FR-G-07, design Â§5.3: approval events are append-only (triggers refuse update, delete and truncate), tied to their version, draft and criterion, and record who and what changed | `test_approvals_are_append_only_and_one_per_prior_event`; live: `test_approval_events_cannot_be_changed_or_deleted`, `test_approval_must_match_the_draft_set_version_and_criterion` | â€” | Apply |
| FR-G-05, design Â§5.3: two mentors acting on the same prior event cannot both succeed | `test_approvals_are_append_only_and_one_per_prior_event`; live: `test_two_mentors_cannot_both_act_on_the_same_prior_event` | â€” | Analyse |
| FR-G-06 (foundation), design Â§10.1, B4 R11: one write attempt per idempotency key, tied to the matching draft set and version; `intent` until it ends; a refusal, conflict or mismatch says why | `test_a_write_attempt_is_once_per_key_and_ends_with_a_reason_when_not_written`; live: `test_a_write_attempt_is_once_per_key_and_ends_with_a_reason`, `test_write_attempt_must_match_the_draft_set_version` | â€” | Apply |
| OPS-07: the down drops exactly what the up created, the trigger and function included | `test_each_down_drops_exactly_what_its_up_creates`; live: `test_down_removes_the_schema_and_up_applies_again` | â€” | Apply |

## Grading: private `grade_draft` task and validation (FR-G-03, part), Release 4

Files: `modules/grading/grading/draft_schemas.py`, `draft_validation.py`, `draft_task.py`, and the
versioned prompt `grading/prompts/grade_draft/v1.md`; tests in `modules/grading/tests/test_draft_schemas.py`
and `test_draft_task.py`. This is groundwork only: it calls the configured B5 model interface when
invoked with supplied input, but does not read stored excerpts/checks or persist draft rows.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-03 (part), design Â§4.3(d), Q41/Q67: private Pydantic task models produce closed JSON Schemas; input excludes learner identity; output has no model-supplied total | `test_generated_schemas_are_valid_closed_json_schemas`, `test_input_schema_rejects_identity_and_unknown_fields`, `test_output_schema_requires_evidence_and_rejects_a_total` | â€” | Apply |
| FR-G-03 (part), B5.1/B5.3: `grade_draft` registers its schemas and versioned prompt and performs one application-level `model.run` call per supplied submission-version input | `test_task_registration_uses_module_schemas_and_versioned_prompt`, `test_run_grade_draft_makes_one_call_and_validates_in_code` | â€” | Apply |
| FR-G-03 (part), design Â§9.5: criteria match by key, scores stay in range, evidence belongs to the criterion, quotes are exact and nonempty, failed checks cannot receive full marks, and totals are computed in code | `test_validation_matches_criteria_by_key_and_computes_total_in_code`, `test_mismatched_or_duplicate_criteria_are_unavailable`, `test_score_above_marking_table_maximum_is_unavailable`, `test_check_evidence_must_belong_to_the_matching_criterion`, `test_excerpt_evidence_is_scoped_to_its_own_criterion`, `test_duplicate_excerpt_ids_within_a_criterion_are_refused`, `test_empty_or_whitespace_quotes_are_refused`, `test_failed_check_forbids_full_marks_but_flags_a_partial_score` | â€” | Apply |
| UI-05: every unavailable draft reason has a fixed user-facing message with no learner or model text | `test_unavailable_draft_reasons_have_safe_user_facing_text` | â€” | Apply |

## Grading: the http_check worker (`modules/grading/grading/jobs/http_check_job.py`), Release 4

Tests in `modules/grading/tests/test_http_check_job.py` (no database; the http_ok check is a fake) and
`test_http_check_job_postgres.py` (PostgreSQL 16, a fake Moodle and a fake check; skipped unless `TEST_DATABASE_URL`
names an empty database; CI has none). Design Â§13 row 16; test T33. Run on 15 Dec 2026 with a local, throwaway
PostgreSQL 16, never against a real demo link; four deliberate breaks (evidence marked as the learner's, a rerun
overwriting the result, no checks started, a failing demo retried) each failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-02, design Â§5.3: a new version whose table has an `http_ok` check gets one check run and one `http_check` job (`http_check:<version>:<check_run>`); the demo link is only in the job's payload; a table without `http_ok` starts nothing; the same version fetched again starts no second run | live: `test_a_new_version_gets_a_check_run_and_an_http_check_job`, `test_a_table_without_http_ok_starts_no_check`, `test_the_same_version_fetched_again_starts_no_second_run` | â€” | Apply |
| Module rule 4, PRD B1.5: a submission without a demo link fails the check at once, with the reason, and queues nothing | live: `test_a_submission_without_a_demo_link_fails_the_check_at_once` | â€” | Apply |
| PRD C3.5, T33, design Â§9.3: the worker runs `check_http_ok` once per job and stores one row per `http_ok` check: pass, fail or error, the reason code, the tool's own evidence (`learner_originated` false); a demo that does not work is a result, not a retry | `test_a_working_demo_is_a_pass_with_the_tools_own_evidence`, `test_a_demo_that_does_not_work_is_stored_as_a_result_not_retried`, `test_each_http_ok_check_of_the_table_gets_its_row`, `test_the_evidence_never_holds_page_content`; live: `test_the_worker_tests_the_link_and_stores_the_result` | â€” | Apply |
| Design Â§5.3: the check key is `<criterion>.<check>`; a job that runs twice keeps the first result; a lost lease stores nothing; a payload the fetch did not write fails the job without a request; a database that drops is retried | `test_the_check_key_is_criterion_and_check_counted_from_one`, `test_a_lost_lease_stores_nothing`, `test_a_payload_the_fetch_did_not_write_fails_the_job_without_checking`, `test_a_database_that_cannot_be_reached_asks_for_a_retry`; live: `test_a_job_that_runs_twice_keeps_the_first_result` | â€” | Analyse |
| OPS-05, design Â§6.2: `python -m grading.worker http_check` has `--dry-run` (claims nothing, prints no link) and `--check` (settings and database; never Moodle) | live: `test_the_worker_command_lists_checks_and_reports_without_moodle` | â€” | Apply |

## Video approval (`modules/video/video/approval/`), C-09 and FR-V-11 (part), Release 3

No route yet. `test_approval_postgres.py` **skips without `TEST_DATABASE_URL`**.

| Rule | PRD | Test(s) in `modules/video/tests/approval/` |
|---|---|---|
| A mentor approves a ready lesson of their course; who and when are recorded and audited | C-09, OPS-06 | `test_a_first_run_is_approved_and_audited`, `test_approve_records_who_and_takes_the_waiting_version`, `test_another_courses_lesson_is_not_found` |
| A waiting version is served only after approval; the old one is kept; a failure puts all back | FR-V-11, C-09 | `test_approving_swaps_the_waiting_version_in_and_keeps_the_old_one`, `test_if_the_entry_cannot_be_written_every_file_goes_back`, `test_what_cannot_be_approved_is_refused_and_unchanged` |
| Discarding cannot delete a newer run's files; a failed swap keeps the earlier backup | FR-V-11, C-09 | `test_no_new_run_can_be_queued_while_the_waiting_files_are_deleted`, `test_the_waiting_files_are_gone_before_the_discard_commits`, `test_a_version_still_being_made_is_not_discarded`, `test_a_discard_that_stops_half_way_can_never_be_approved`, `test_the_older_backup_is_dropped_only_when_the_swap_is_committed` |
| `lesson.json` is never missing during a swap; a failed undo carries on and names the files | FR-V-11, UI-05 | `test_the_lesson_file_is_never_missing_while_swapping`, `test_the_lesson_file_is_moved_in_after_every_other_new_file`, `test_a_move_that_fails_puts_everything_back`, `test_an_undo_that_also_fails_carries_on_and_names_the_files` |
| A busy or removed lesson is left alone, a discard is audited, an interrupt puts the files back | FR-V-11, OPS-06 | `test_a_job_in_either_busy_state_stops_approve_and_discard`, `test_a_removed_lesson_cannot_be_approved_or_discarded`, `test_a_discard_is_audited`, `test_an_interrupt_in_the_middle_of_a_swap_puts_everything_back` |
| Discarding deletes only the waiting version | FR-V-11 | `test_discarding_deletes_only_the_waiting_version` |

## Video: recordings without sound (`modules/video/video/transcode/`), FR-V-03, Release 3

| Rule | PRD | Test(s) |
|---|---|---|
| A transcript with no speech (a silent audio track) stops chapters and summary with the same "no sound" message | FR-V-05, FR-V-06, UI-05 | `test_a_transcript_without_speech_stops_before_any_model_call` |
| A source with no sound is refused at once with a message that says why | FR-V-03, UI-05 | `test_a_video_without_sound_is_refused_before_anything_is_made` |

## Video BigBlueButton intake (`modules/video/video/bbb/`), FR-V-09 (part), Release 3

**NOT VERIFIED** on a real BigBlueButton: the metadata names are unobserved (App-C 4).
`test_bbb_postgres.py` **skips without `TEST_DATABASE_URL`**.

| Rule | PRD | Test(s) in `modules/video/tests/bbb/` |
|---|---|---|
| Only the published video format is taken, once, into the live-class folder | FR-V-09, B6.1 | `test_only_the_published_video_format_is_taken`, `test_a_recording_is_fetched_and_queued_once_in_the_live_class_folder` |
| The secret signs the call and is never shown; only the BigBlueButton server is fetched from | SEC-05, C-06 | `test_the_call_is_signed_and_the_secret_stays_out_of_the_address`, `test_nothing_is_fetched_from_another_server` |
| What cannot be placed is left; a failed download is tried again | C4.8 | `test_a_recording_that_cannot_be_placed_is_left`, `test_a_failed_download_is_tried_again_in_the_same_lesson` |
| `--dry-run`, `--check`; the lesson is audited | C-05, OPS-06 | `test_dry_run_and_check_change_nothing`, `test_a_recording_becomes_a_lesson_an_upload_and_one_job` |
| Two polls at once never take the same lesson number or recording | FR-V-09 | `test_two_polls_at_once_take_different_lesson_numbers`, `test_the_same_recording_is_created_once`, `test_two_polls_download_one_recording_once` |
| A video the server cuts short, or a download over 4 hours, is a failed try, never a lesson | FR-V-09, C4.8 | `test_a_video_cut_short_is_an_error_not_a_lesson`, `test_a_whole_video_or_one_with_no_usable_length_is_accepted`, `test_a_download_that_takes_too_long_is_stopped`, `test_a_chunked_answer_cut_short_is_a_failed_try_not_a_crash` |
| A download that keeps failing is given up on after 3 tries, with its part-written file deleted; `--check` lists those and lessons left `uploading` over a day | FR-V-09, C4.8 | `test_a_download_that_always_fails_is_given_up_after_three_tries`, `test_check_lists_what_was_given_up_and_what_is_stuck`, `test_three_failed_downloads_give_the_recording_up`, `test_a_reset_recording_is_tried_again_and_a_queued_one_closes_its_row`, `test_a_lesson_left_uploading_for_a_day_is_listed_unless_given_up` |
| Polls on a timer, waits longer while unreachable, and keeps the last successful poll | FR-V-09, C4.8 | `test_watching_backs_off_while_unreachable_and_recovers`, `test_the_last_successful_poll_is_recorded_and_shown`, `test_one_row_holds_the_last_successful_poll`, `test_watching_refuses_a_dry_run_or_a_bad_interval` |

## Video: smoke test (OPS-01), Release 3

| Rule | PRD | Test(s) in `modules/video/tests/smoke/` |
|---|---|---|
| A full run passes and removes the lesson it created | OPS-01 | `test_a_full_run_passes_and_removes_what_it_created` |
| Without the speech service, captions and what needs them are `not run` and do not fail; with it expected, they do | OPS-01 | `test_without_the_speech_service_captions_and_what_needs_them_are_not_run`, `test_when_captions_are_expected_the_speech_failure_is_a_failure` |
| A failed step fails, later steps are `not run`, cleanup still runs; the time limit fails | OPS-01 | `test_a_failed_transcode_fails_and_the_steps_after_it_are_not_run`, `test_an_overall_time_limit_fails_and_still_cleans_up`, `test_a_service_that_does_not_answer_health_is_a_fail_and_creates_nothing` |
| A refused session or missing setting is exit 2 and every step `not run`; nothing is created | OPS-01 | `test_a_refused_session_or_setup_means_the_test_could_not_run`, `test_a_missing_setting_is_exit_2_and_not_run_and_changes_nothing`, `test_a_bad_setting_is_exit_2` |
| A failed cleanup is a fail | OPS-01 | `test_a_failed_cleanup_is_a_fail`, `test_a_lesson_still_listed_after_removal_is_a_failed_cleanup` |
| Requests carry the session, `Origin` and CSRF token; the upload follows only the path of `Location` | SEC-09, OPS-01 | `test_the_requests_carry_the_session_the_origin_and_the_csrf_token`, `test_the_upload_names_the_lesson_and_follows_only_the_path_of_the_location` |
| The result is one JSON object with no address, token or path | OPS-01 | `test_the_last_line_is_one_json_object_with_no_address_token_or_path` |
| `--check`, `--dry-run` run no step | C-05 | `test_check_and_dry_run_run_no_step_and_say_not_run`, `test_help_and_unknown_options_do_not_start_anything` |

**NOT VERIFIED:** against the real service; every test uses a fake one.

## Video: ffmpeg in the image and the input limit (FR-V-03), Release 3

The Video image has the pinned LGPL ffmpeg build of decision 0026 (lab and test data only), and every ffmpeg and ffprobe call on an
upload allows only local MP4, MOV, Matroska and WebM files. The five command lines and the limit were run on the real build in this
image on a laptop with generated clips. **NOT VERIFIED:** on the `tools` host, on a real lecture, picture quality and speed (G-7).

| Rule | PRD | Test(s) |
|---|---|---|
| The image builds ffmpeg only from the pinned file, checked by its SHA-256, https only; it takes out ffmpeg, ffprobe and the licence text and refuses links and paths that leave the archive | FR-V-03, C-11 | `modules/video/tests/test_video_fetch_ffmpeg.py` |
| The Dockerfile names the pinned LGPL build (never `latest`), copies it before the user is dropped with the licence text, sets `FFMPEG_PATH`, `FFPROBE_PATH` and `libopenh264`, and has no `libx264` and no distribution ffmpeg | FR-V-03, C-11 | `test_ffmpeg_is_the_pinned_lgpl_build_with_its_hash`, `test_ffmpeg_comes_from_its_own_stage_through_the_checking_script`, `test_the_image_points_the_pipeline_at_the_build_and_its_h264_encoder`, `test_ffmpeg_is_added_before_the_user_is_dropped` |
| Every ffmpeg and ffprobe command that reads an upload carries `-protocol_whitelist file -format_whitelist mov,matroska,webm` before its input, from one shared constant | FR-V-03, SEC-05 | `modules/video/tests/transcode/test_input_limits.py` |
| In the built image, ffmpeg has no GPL or non-free option, has the two encoders, and refuses an AVI, an HLS playlist and an ffconcat list (runs only with `DOCKER_IMAGE_TESTS=1`) | FR-V-03, C-11 | `test_the_image_has_the_lgpl_ffmpeg_and_refuses_other_inputs` |

## Video: configurable upload part size (FR-V-01), Release 3

| Rule | PRD | Test(s) |
|---|---|---|
| `GET /upload-settings` answers the configured part size and largest file, uncached; the default is 90 MB and 4 GB | FR-V-01 | `modules/video/tests/uploads/test_upload_settings_route.py` (`test_the_default_is_90_mb_parts_and_a_4_gb_file`, `test_the_configured_chunk_size_is_what_is_sent`) |
| A signed-in session is needed; a size above 95 MB or not a number stops the service at start | SEC-02, FR-V-01 | `test_a_signed_in_session_is_needed`, `test_a_chunk_size_above_the_proxy_limit_or_not_a_number_is_refused_at_start` |
| The page sends parts of the size the service gave; a missing or odd answer stops the upload with words | FR-V-01, UI-05 | `frontend/src/pages/uploadSettings.test.ts` |

## Video: camera and screen tracks (FR-V-02), Release 3

| Rule | PRD | Test(s) |
|---|---|---|
| A valid mp4 is copied into the lesson folder as `camera.mp4` or `screen.mp4`; the source stays; one track alone is enough | FR-V-02, B6.2 | `modules/video/tests/tracks/test_tracks_step.py` (`test_a_valid_mp4_is_copied_in_as_camera_and_screen_and_the_raw_file_stays`, `test_one_track_alone_is_enough`) |
| A file that is not an mp4, is empty, too large, missing or a link is refused with words and nothing is written | FR-V-02, SEC-05 | `test_a_file_that_is_not_an_mp4_is_refused_and_nothing_is_written`, `test_one_bad_track_stops_before_the_good_one_is_written`, `test_a_missing_file_a_folder_and_a_link_are_refused`, `test_a_file_over_the_size_limit_is_refused` |
| A re-run overwrites only its own files; a failed save leaves no half file | C4.5 | `test_a_re_run_overwrites_only_its_own_files`, `test_a_failed_save_leaves_no_partial_file` |
| The audit entry is recorded first; without a database nothing is written | OPS-06 | `test_the_audit_entry_is_recorded_before_anything_is_written`, `test_without_a_database_nothing_is_written` |
| `--dry-run`, `--check`, `--config`; odd options are refused without repeating them | OPS-05 | `test_dry_run_and_check_change_nothing_and_record_nothing`, `test_check_says_there_is_a_problem_with_exit_1`, `test_both_modes_together_and_odd_options_are_refused`, `test_config_may_set_the_options` |
| `validate` runs first, is optional, is skipped with no camera or screen file, and reads the files from the real storage root while writing to the waiting folder on a re-process | FR-V-02, FR-V-11 | `modules/video/tests/jobs/test_job_runner.py` (`test_the_tracks_step_comes_first_â€¦`, `test_the_command_names_the_folder_and_each_uploaded_file`, `test_a_re_run_puts_the_tracks_in_the_waiting_folder_with_the_new_files`) |
| The job reads the finished camera and screen uploads of a lesson | FR-V-02 | `modules/video/tests/jobs/test_job_store_postgres.py` (skips without `TEST_DATABASE_URL`) |
| A camera or screen upload must be an mp4, at the start and at the end; the lecture keeps all four types | FR-V-02, FR-V-01 | `modules/video/tests/uploads/test_upload_checks.py`, `test_upload_hooks.py` |
| The page offers mp4 only on the camera and screen boxes and uploads the lecture last | FR-V-02, UI-05 | `modules/video/frontend/src/pages/dropFiles.test.tsx` |

**NOT VERIFIED:** on real recordings or the lab; only fake mp4 files.

