# Traceability (PRD E4)

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| EXT-09, C-08 – `media_paths` library: slug, relative-path and number validation; `validate_relative_path` is the B6.3 `$defs/relative_path` rule (B6 has no requirement ID of its own, PRD B.0) | `libs/media_paths/tests/test_validation.py`: slugs `test_valid_slugs_are_accepted`, `test_invalid_slugs_are_rejected`, `test_traversal_and_non_ascii_slugs_are_rejected`, `test_validate_slug_returns_false_for_non_strings`; relative paths `test_valid_relative_paths_are_accepted`, `test_invalid_relative_paths_are_rejected`, `test_prd_b6_2_and_other_legitimate_paths_are_accepted`, `test_colon_that_is_not_a_scheme_or_drive_is_accepted`, `test_scheme_or_drive_at_the_start_is_rejected`, `test_unsafe_relative_paths_are_rejected`, `test_validate_relative_path_returns_false_for_non_strings`; Unicode Cc and complete Cf, explicit Unicode 15.0.0 tables (guide decision) `test_control_and_format_characters_are_rejected`, `test_range_tables_are_sorted_non_overlapping_and_not_adjacent`, `test_range_tables_hold_the_unicode_15_0_counts`, `test_every_range_is_rejected_at_its_edges_and_inside`, `test_code_point_next_to_a_range_is_accepted`, `test_private_use_surrogate_and_unassigned_are_not_rejected_by_category`, `test_tables_match_the_unicode_database_of_the_running_python`, `test_mismatch_check_reports_a_new_unicode_version`, `test_mismatch_check_reports_a_character_whose_category_changed`; no `%` anywhere (guide decision) `test_percent_sign_is_rejected_anywhere`, `test_encoded_characters_without_a_percent_sign_are_accepted`; same rule as the contract `test_every_valid_shared_vector_is_accepted`, `test_every_invalid_shared_vector_is_rejected`, `test_library_and_schema_pattern_agree_on_every_code_point`; helpers `test_require_slug_returns_valid_value`, `test_require_slug_error_names_the_field`, `test_require_positive_int_returns_valid_value`, `test_require_positive_int_rejects_non_integers`, `test_require_positive_int_rejects_values_below_one`, `test_require_int_in_range_returns_valid_value`, `test_require_int_in_range_rejects_values_outside_the_range`, `test_require_int_in_range_rejects_non_integers`. Not enforced in v1 (guide decision): Windows reserved names, Unicode normalization, a maximum length | Show that `validate_relative_path` accepts `slides/001.jpg` and rejects `../720p.mp4`, `%2e%2e/720p.mp4`, `lecture%20notes.mp4`, `https://example.org/x.mp4` and paths containing U+061C or U+202E, and accepts one containing U+E000; show that `require_slug("../x", "cohort")` raises a clear error | — |
| EXT-09, C-08 – `media_paths` library: B6.1 media path templates (defaults, placeholders, required and segment-separated identifying placeholders, checked once at load; slugs and numbers 1–99; output is a safe relative path; known v1 limit, guide decision: custom lesson and live-class templates are not checked against each other, so an administrator's custom templates can give a lesson and a live class the same folder, in either direction, while the defaults cannot collide; no cross-check before the freeze, to be revisited after Release 0 only if adopters need it; documented in the README) (B6 has no requirement ID of its own, PRD B.0) | `libs/media_paths/tests/test_paths.py`: `test_course_lesson_path_uses_prd_template`, `test_live_class_path_uses_prd_template`, `test_path_numbers_are_zero_padded`, `test_default_templates_match_prd_b6_1`, `test_default_templates_use_exactly_the_documented_placeholders`, `test_default_templates_are_loaded_checked_templates`, `test_posixpath_join_adds_a_file_name_to_a_folder_with_or_without_a_slash`, `test_required_placeholders_are_the_guide_decision`, `test_course_lesson_custom_template_with_documented_placeholders`, `test_live_class_custom_template_with_documented_placeholders`, `test_each_course_lesson_placeholder_is_supported`, `test_each_live_class_placeholder_is_supported`, `test_template_without_identifying_placeholder_is_rejected`, `test_identifying_placeholders_sharing_a_segment_are_rejected`, `test_identifying_placeholder_may_share_a_segment_with_numbers`, `test_missing_placeholder_error_names_every_missing_one`, `test_number_placeholders_are_optional`, `test_lessons_differing_only_by_lesson_slug_get_different_folders`, `test_template_is_checked_once_when_loaded_not_at_each_call`, `test_checked_template_cannot_be_created_unchecked`, `test_path_functions_reject_an_unloaded_template`, `test_lesson_template_is_not_accepted_for_live_class`, `test_unknown_placeholder_is_rejected_with_clear_error`, `test_lesson_placeholder_in_live_class_template_is_rejected`, `test_malformed_template_is_rejected`, `test_format_spec_or_conversion_is_rejected`, `test_escaped_literal_braces_are_allowed`, `test_template_producing_unsafe_path_is_rejected_at_load`, `test_unsafe_live_class_template_is_rejected_at_load`, `test_non_string_template_is_rejected`, `test_course_lesson_rejects_invalid_slugs`, `test_live_class_rejects_invalid_slugs_and_cohorts`, `test_cohort_in_slug_form_such_as_a_date_is_accepted`, `test_non_string_slug_is_rejected`, `test_course_lesson_rejects_non_integer_numbers`, `test_course_lesson_rejects_numbers_outside_1_to_99`, `test_course_lesson_accepts_numbers_1_and_99`, `test_live_class_rejects_non_integer_number`, `test_live_class_rejects_number_outside_1_to_99`, `test_live_class_accepts_number_99`. Not decided, so not tested: whether a custom template must end with `/` (the README says to join file names with `posixpath.join`, which handles both) | Load the default and a custom template; show that a template without `{lesson_slug}`, `{course_slug}{module_slug}/`, an unknown placeholder, a `../` slug, `module_number=100` and `module_number=True` are rejected with a clear message | — |
| EXT-09, C-08 – `media_paths` library: B6.4 media signing interface (`none` baseline); `sign()` accepts only paths that pass `validate_relative_path`, so no `%` (B6 has no requirement ID of its own, PRD B.0) | `libs/media_paths/tests/test_signing.py`: `test_none_signer_builds_media_url`, `test_none_signer_accepts_custom_ttl`, `test_none_signer_removes_trailing_slash_from_base_url`, `test_none_signer_implements_media_signer_interface`, `test_default_ttl_matches_prd_b6_4`, `test_none_signer_output_has_no_signature_or_expiry`, `test_valid_base_urls_are_joined_with_a_single_slash`, `test_invalid_base_urls_are_rejected`, `test_base_url_error_does_not_echo_credentials`, `test_non_string_base_url_is_rejected`, `test_sign_percent_encodes_path_characters`, `test_sign_rejects_unsafe_relative_paths`, `test_decoding_a_none_signed_url_never_yields_a_traversal`, `test_sign_uses_validate_relative_path`, `test_sign_rejects_non_integer_ttl`, `test_sign_rejects_ttl_below_one`, `test_media_signing_none_returns_none_signer`, `test_create_media_signer_reads_os_environ_by_default`, `test_planned_signing_modes_raise_not_implemented_config_error`, `test_unknown_signing_modes_raise_config_error`, `test_missing_media_signing_raises_config_error`, `test_missing_media_base_url_raises_config_error`, `test_invalid_media_base_url_raises_config_error`, `test_config_error_is_a_value_error` | Select the signer with `MEDIA_SIGNING=none` and build a plain media URL; show that `%2e%2e/720p.mp4` is refused and that `hmac`/`s3` and unknown modes give a configuration error. Only `none` is implemented (enough for the baseline per B6.4) | — |

## Contract example checking engine (PRD B.0 rule 1, E1), Release 0 foundation

Files: `libs/contracts/example_check.py`, tests in `libs/contracts/tests/test_example_check.py`.
Reference EXT-09 (the `contracts` library); the E1 "Contract" test level. This is the engine of
the repository-wide validator `validate_examples.py`, added by the next pull request, so nothing
runs it in CI yet. What is not checked yet is listed in `libs/contracts/README.md`.

| Rule | PRD | Test(s) |
|---|---|---|
| Every example (JSON or YAML) is validated against its schema, with every error reported in a fixed order | E1 | `test_check_valid_example_passes`, `test_check_invalid_example_is_one_violation_with_its_place_and_keyword`, `test_check_reports_every_error_in_a_fixed_order`, `test_check_one_failure_among_passing_examples` |
| Unreadable examples, unusable schemas (unreadable, invalid, a `$schema` that is not a string) and content nested too deeply are reported with a hint instead of a traceback. A `$ref` that cannot be resolved is reported the same way, **but only when an example reaches it** | E1, B.0 rule 4 | `test_check_unreadable_example_is_an_error`, `test_check_non_string_schema_keyword_is_an_invalid_schema`, `test_check_deeply_nested_example_is_unreadable_not_a_traceback`, `test_check_recursion_while_validating_is_reported_for_each_affected_example`, `test_check_deeply_nested_schema_is_reported_and_its_examples_not_validated`, `test_check_examples_of_an_unusable_schema_are_not_validated`, `test_check_reference_reached_by_the_last_example_leaves_none_passed`, `test_check_broken_schema_without_examples_reports_only_the_schema` |
| Known limits are stated and pinned by tests, so the documents cannot promise more than the code does: a dangling `$ref` no example reaches is not found; `date` is checked but `date-time` is not; `referencing`, imported directly, is a pinned and licensed dependency | CLAUDE.md §2.10 | `test_check_dangling_reference_in_a_branch_no_example_reaches_is_not_found`, `test_check_asserts_date_but_not_date_time`, `test_check_documented_format_lists_match_the_configured_checker`, `test_referencing_is_a_declared_pinned_dependency_with_its_licence` |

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
(course.yaml as parsed data), `test_validate_package.py` (a package folder), `test_config.py` (the settings object) and `test_report.py` (the
report types).

**B1.2 rule 6 has two halves, and only the first is enforced.** The validator checks that
`idnumber`s are unique *within the one package it is given*. It does not check that an idnumber is
*never reused for a different activity* across package versions: that needs information about the
previous version of the package and an owner that is not assigned yet (Studio's design proposes a
comparison with the previous version, `docs/design/studio.md` §5 "Identity", which is a
proposal and not decided). Every
report lists that half as not checked (`idnumber_reuse_not_checked`). Rule 6 is therefore not
claimed as fully implemented.

| Rule | PRD | Test(s) |
|---|---|---|
| The schema is applied to a parsed `course.yaml`; every error is reported (not only the first), in a fixed order by place (list positions in numeric order: `sections[2]` before `sections[10]`), with its place, a message and a fix hint; an impossible calendar date and a document that is not an object are errors | B.0 rule 4, B1.1 | `test_example_document_has_no_errors`, `test_schema_errors_are_reported_with_their_place`, `test_every_schema_error_is_reported_not_only_the_first`, `test_errors_are_ordered_by_number_not_by_text`, `test_an_impossible_calendar_date_is_rejected`, `test_a_document_that_is_not_an_object_is_an_error` |
| The two default protected idnumbers are rejected with a clear message that names the place and says what to do; the validator reports each one once | B1.4 | `test_default_protected_idnumbers_are_left_to_the_schema`, `test_default_protected_idnumber_gets_a_clear_message` |
| **Uniqueness within one package** (first half of rule 6): `idnumber`s are unique in the `course.yaml` being checked. Sections and activities share one namespace. The later use in document order is the error, with its exact place, and the message names the first use. Reported in both modes. Two different duplicated ids are reported in document order | B1.2 rule 6 | `test_duplicate_idnumber_is_an_error_at_the_later_use` (7 cases, each with the exact error place and first-use place, including an activity reusing an earlier or a later section id), `test_an_idnumber_used_three_times_is_reported_for_each_extra_use`, `test_two_different_duplicated_ids_are_both_reported_in_document_order`, `test_similar_idnumbers_are_not_duplicates`, `test_duplicate_idnumbers_are_an_error_in_sections_only_mode_too` |
| **A section without an `idnumber`** (optional, issue #65) is skipped by the idnumber rules: `iter_items` never yields it, so there is no `KeyError`, no empty idnumber, and two sections without one are not duplicates of each other (CK-06 does not report an absent idnumber). An id-less section does not hide a real duplicate elsewhere, and a section without an `idnumber` is never matched by a configured protected idnumber (a protected item is defined by its `idnumber`). A `null` or empty section `idnumber` is still a schema error. Works through `validate_package` too | B1.1, B1.2 rule 6, B1.4 | `test_iter_items_skips_a_section_without_idnumber_and_never_yields_an_empty_one`, `test_sections_without_idnumber_are_valid_and_are_not_duplicates_of_each_other` (both modes), `test_a_section_without_idnumber_does_not_hide_a_real_duplicate`, `test_a_site_protected_idnumber_is_not_matched_by_a_section_without_one`, `test_a_null_or_empty_section_idnumber_is_an_error_not_a_missing_one`, `test_a_package_without_section_idnumbers_is_valid` (both modes), `test_the_second_example_is_a_valid_package` |
| **Not enforced: reuse across package versions** (second half of rule 6) is listed in every report as `idnumber_reuse_not_checked`, with a message that says why (it needs the previous version of the package) | B1.2 rule 6 | `test_cross_version_reuse_of_idnumbers_is_listed_as_not_checked`, `test_held_rules_are_reported_as_not_checked_never_skipped_silently` |
| Protected idnumbers a site adds to the two defaults are rejected on sections and activities, in both modes, with the exact place, the idnumber and a fix hint. They add to the defaults and never replace them, are matched exactly, and several can be configured. The result does not depend on the order in which they were given | B1.4 | `test_configured_protected_idnumber_is_rejected_in_both_modes`, `test_the_library_reads_no_environment_variables` (also: not protected unless configured), `test_only_an_exact_match_is_protected`, `test_several_configured_ids_are_each_rejected_in_document_order`, `test_protected_and_duplicate_problems_are_both_reported`, `test_a_default_protected_id_is_always_rejected_and_reported_once` |
| `ValidationConfig` accepts a collection of valid idnumbers and keeps its own immutable `frozenset` copy (later changes to the caller's collection do not reach it; equal configurations hash alike). It refuses with a `ConfigError` that says what to fix: a bare string or bytes (which would be read one character at a time), `None` or any non-collection, a mapping, a member that is not text, and an invalid idnumber (the first bad one in sorted order is named) | B1.4 | `test_config.py`: `test_default_configuration_adds_no_protected_idnumbers`, `test_several_configured_ids_are_kept_and_the_same_id_twice_counts_once`, `test_any_collection_of_idnumbers_is_stored_as_a_frozenset`, `test_the_configuration_cannot_be_changed_after_creation`, `test_changing_the_callers_collection_later_does_not_change_the_configuration`, `test_equal_configurations_are_equal_and_hash_alike_whatever_they_were_built_from`, `test_a_configured_idnumber_must_be_a_valid_idnumber`, `test_a_bad_idnumber_message_names_the_value_and_what_to_do`, `test_something_that_is_not_a_collection_of_idnumbers_is_refused`, `test_a_member_that_is_not_text_is_refused` |
| `validate_course_document()` refuses a `config` that is not a `ValidationConfig` (a dict, a list, a string, the class itself) with a `ConfigError` that says what to pass, before the document is read; it never ignores it | B1.4 | `test_an_unsupported_config_type_is_refused_not_ignored` |
| The library reads no environment variables; validation does not change the document it is given | CLAUDE.md §2.3 | `test_the_library_reads_no_environment_variables`, `test_the_document_is_not_changed_by_validation` |
| The idnumber rules run only when the schema finds no error anywhere in the document (an unrelated schema error holds them back too, and so does a document that is not an object). The report then adds `cross_rules_not_checked`, whose text names no rule so that it stays true as more rules are implemented | n/a | `test_any_schema_error_holds_back_the_idnumber_rules`, `test_a_document_that_is_not_an_object_is_an_error` (also checks the notice), `test_the_course_level_notice_names_no_rule` (a valid document has no such notice: `test_held_rules_are_reported_as_not_checked_never_skipped_silently`) |
| Rules that are not implemented are listed as "not checked" in every report, so that "no errors" is not read as "fully checked" (a design choice, not a PRD rule). A report for a parsed document lists nine (see the next section). A report for a package lists eight, because it checked the body files | n/a | `test_held_rules_are_reported_as_not_checked_never_skipped_silently`, `test_a_document_with_weekly_structure_problems_is_not_judged_here`, `test_example_package_has_no_errors` |
| A package folder is read through a `PackageSource`; `DirectorySource` never reads outside the folder: a path with `..`, an absolute path or a link that leaves the folder is refused, a link that stays inside is followed. A refused file is never read | B1.1 | `test_source_reads_an_existing_file`, `test_source_tells_a_missing_file_from_a_folder`, `test_source_refuses_paths_that_leave_the_package`, `test_source_refuses_a_link_that_leaves_the_package`, `test_source_follows_a_link_that_stays_inside_the_package` (the two link tests run on the Linux CI) |
| `validate_package()` reads `course.yaml` from the folder. A missing file, text that is not UTF-8, bad YAML (also an unquoted impossible date), and a file that is not an object are errors with a fix hint, never an exception; an unquoted real date fails the schema | B1.1 | `test_missing_course_yaml_is_an_error`, `test_course_yaml_that_cannot_be_read_is_an_error`, `test_an_unquoted_yaml_date_is_an_error`, `test_course_yaml_that_is_not_an_object_fails_the_schema` |
| **Body files exist** (B1.1: the package is a folder with `course.yaml` plus the Markdown files; implied, not a numbered rule). Each `body` must name a file inside the package, in both modes. A missing file, a folder and a link leaving the folder are errors at the activity, in document order, after the idnumber errors. A shared body file and an activity without a body are not errors. Only existence is checked, never the content | B1.1 | `test_missing_body_file_is_an_error_at_the_activity`, `test_every_missing_body_file_is_reported_in_document_order`, `test_body_that_is_a_folder_is_an_error`, `test_body_that_is_a_link_leaving_the_package_is_an_error`, `test_a_body_file_may_be_shared_and_an_activity_may_have_no_body`, `test_duplicate_idnumbers_are_reported_before_missing_body_files`, `test_any_package_source_works_and_only_course_yaml_is_read` |
| **Unlock rule by mode** (B1.2 rule 2, guide-confirmed). "Previous" is document order; the section number, `idnumber` and title are not read. An absent `unlock` equals both fields null. Full: the first section must have `after` null (a start date is allowed), because nothing earlier exists to name; every later section needs `after` naming the single assignment of the section just before it, and that section must hold exactly one assignment, or it is reported; `start_date` is optional and never replaces `after`; the last section may hold any number of assignments. Sections-only: every listed section, a single one included, needs `after`. It may name a template activity the package lacks; that is not a package error, and a name that matches nothing after the merge is the checker's CK-04. It must not name an activity of its own section or of a later section; cycles across sections are the checker's CK-05. Only the idnumber's shape is judged, by the schema. Reported as `unlock_after_missing`, `unlock_after_not_previous_task`, `unlock_after_on_first_section`, `unlock_previous_task_count` and `unlock_after_forward_reference` | B1.2 rule 2 | `test_full_mode_first_section_is_valid_in_every_form`, `test_full_mode_first_section_must_not_have_after`, `test_full_mode_later_section_with_the_previous_task_is_valid`, `test_full_mode_later_section_without_after_is_rejected`, `test_full_mode_after_must_be_the_previous_weeks_task`, `test_full_mode_previous_section_with_two_assignments_is_reported`, `test_full_mode_previous_section_without_an_assignment_is_reported`, `test_the_last_section_may_have_any_number_of_assignments`, `test_previous_week_follows_document_order_not_the_section_number`, `test_sections_only_after_may_name_an_activity_that_only_the_template_has`, `test_sections_only_section_without_after_is_rejected`, `test_sections_only_after_naming_a_later_section_is_a_forward_reference`, `test_sections_only_a_reference_inside_its_own_section_is_rejected`, `test_sections_only_template_references_stay_accepted`, `test_sections_only_a_cycle_through_the_template_is_not_a_package_error`, `test_a_single_section_sections_only_package_still_needs_after`, `test_a_moodle_assign_type_never_reaches_the_unlock_rule`, `test_a_badly_shaped_after_is_a_schema_error_and_the_unlock_rules_wait` |
| **Availability JSON is read by type, and `cm = -1`** (B2, guide-confirmed, still provisional until verified on Moodle 4.5 and 5.3). `libs/contracts/availability.py` finds conditions by `type`, never by position, and resolves -1 to the nearest earlier activity with manual or automatic tracking; none eligible gives None. For a section's availability, "earlier" is strictly before the section: the last tracked activity of the earlier sections, never an activity inside the section itself. An index outside the model is refused with a `ValueError`, never resolved to another activity. Nested groups (`c`) are searched as an implementation detail; B2 does not constrain the nesting It does not report CK-04 | B2 | `test_condition_order_does_not_change_the_interpretation`, `test_minus_one_resolves_to_the_previous_tracked_activity`, `test_minus_one_skips_activities_without_tracking`, `test_minus_one_with_no_eligible_earlier_activity_cannot_be_met`, `test_a_section_rule_never_resolves_to_an_activity_inside_the_same_section`, `test_a_section_rule_resolves_to_the_last_tracked_activity_of_the_section_before`, `test_an_out_of_range_holder_never_returns_the_last_tracked_activity` |
| `body_files_not_checked` is listed for a parsed document (it reads no files) and for a package whose `course.yaml` could not be validated, and is left out only when the body files were checked. The idnumber rules and the settings apply to a package too, and a wrong `config` is refused before anything is read | B1.1 | `test_body_files_are_listed_as_not_checked_and_never_looked_for`, `test_body_files_are_not_checked_while_the_structure_is_invalid`, `test_the_other_course_rules_and_the_settings_also_apply_to_a_package`, `test_a_wrong_config_is_refused_before_anything_is_read` |
| A report is ok when it has no errors; "not checked" entries do not make it fail; issues cannot be changed after creation | n/a | `test_empty_report_is_ok`, `test_report_with_an_error_is_not_ok`, `test_not_checked_items_do_not_make_a_report_fail`, `test_issue_defaults_are_a_document_level_issue`, `test_issue_cannot_be_changed_after_creation` |

This is not FR-S-03 or FR-C-03: the checker's rules (CK-xx) work on the course model (B2), which
this library does not build.

### Documented but not automatically enforced

Nothing in the repository enforces these yet. Each is listed as "not checked" in every report the
validator returns (seven B1 entries, `h5p_files_not_checked` (B7, below), plus the body files when they were not checked; the B1.3 row
has two of them, and rule 4 has none because it is not a package field).
The schema's `$comment` lists them too, and also lists the two parts that the validator now
enforces (rule 6 within one package, configured protected idnumbers). Updating that comment
needs a separate contract-change review and is not part of this change. The example package was
checked against these rules by hand when it was created; that check is not automated and is not
committed.

| Rule | PRD | Where the PRD places it |
|---|---|---|
| One guide Page and one task Assignment per week | B1.2 rule 1 | No checker rule is named for it (CK-01…CK-13) |
| Week N unlocks when the week N-1 task is submitted. The shape of `unlock` is enforced by validator code, by mode (see above). That `after` completes (`completion: submit`) is rule 5 below; whether a sections-only `after` resolves in the merged course is CK-04 | B1.2 rule 2 | Related: CK-04, CK-05 (FR-C-03, R1) |
| Graded points sum to `total_points` | B1.2 rule 3 | CK-03 |
| Graded assignments use marking workflow (graded = grade type Point or Scale; grade None is not graded; guide, issue #256, 30 Nov 2026) | B1.2 rule 4 | CK-10 (not a package field); checker design section 12 item 33 |
| Completion tracking on for every activity used in an unlock rule | B1.2 rule 5 | CK-13 |
| An `idnumber` is never reused for a different activity (listed as `idnumber_reuse_not_checked`; uniqueness within one package is enforced above) | B1.2 rule 6, second half | The PRD states this rule. It cannot be judged from one `course.yaml`: it needs the previous package version, and no owner or checker is assigned yet (CK-06 covers duplicate or invalid idnumbers in the course model only) |
| Marking table present and valid: markers, columns, points sum, allowed `Check` names | B1.3, C3.5 | CK-09 |
| `protected_section` collision (configured protected idnumbers are enforced above) | B1.4 | `protected_section` has no default in the PRD; CK-07 covers the course model |

### B1 submission content (Q6, Q9): vectors, tests and open decisions

Files: the PRD text (B1.3 "Check formats" and the new B1.5), `contracts/test-vectors/submission.v1.json`
and `libs/contracts/tests/test_submission_vectors_v1.py`. The rules were decided by the guide on
PR #61 (2026-11-11 and 2026-11-13). The clarifications of B1.5 rule 7 and of the README rules in B1.3 were decided by the guide on PR #87 (2026-11-15), and so were the check-parsing rules, the `word_count` argument, the heading and fence rules, and the C3.5 wording (the guide's second comment of 2026-11-15). No schema, example package, validator or library code changes.
The tests check the data and the text only: no reader of submissions exists yet.

**Decided by the guide on PR #87 (2026-11-16), written in PRD B1.3.** These rules were open
decisions in the earlier head and are no longer listed as open below:

- A closing `#` sequence on a heading is removed only when a space or tab comes before it and only
  spaces or tabs follow it: `## Setup ##` is `Setup`, `## C#` is `C#`. Trailing spaces and tabs are
  removed, and the heading text is trimmed and matched exactly (still case-insensitive, as B1.3
  already says).
- A heading and a fence line may have up to three leading spaces; four or more is neither.
- A fence line needs at least three backticks or at least three tildes (the guide, 2026-11-16, 09:55
  UTC), so `` `npm install` `` is not a fence and hides no heading.
- A closing fence uses the same character as the opening fence and is at least as long; an unclosed
  fence runs to the end of the file.
- An empty `readme_sections` list, an empty name in it (`a,,b`), an empty field (`http_ok:`) and a
  trailing `;` each fail CK-09.
- Check names are lowercase and case-sensitive: `Word_Count:5` is an unknown name and fails CK-09.
  Section names stay case-insensitive.

The vectors for these rules that concern the `Check` cell (the parser cells, including the empty
pieces, the trailing `;` and the name case) are in
`contracts/test-vectors/check-cells.v1.json`; see "B1 check cells (vectors and tests)" below. This
section has only the README heading and fence vectors.

| What is checked | PRD | Test(s) |
|---|---|---|
| The vectors file is LF JSON with a version, the submission cases and the README cases, with unique ids; each case has the exact shape and closed vocabularies; expected values are consistent (a word count equals the words of the report, a report file named as the source is in the input, a part has a value or an error, never both); every case is `derived` (`unverified-until-lab` is retired since the 5.3 lab result, #186, 2026-11-26); the four HTML cases are the listed ones, and no-break spaces appear only in online text | B1.5 | `test_vectors_file_is_lf_json_with_a_version_and_unique_case_ids`, `test_case_has_the_required_shape_and_consistent_expected_values` (every case), `test_every_case_is_derived_and_the_html_cases_follow_the_lab_result` |
| The shape check and the duplicate-id check catch the mistakes they exist for (a missing key, the retired status `confirmed`, an unknown or repeated reason code, a wrong word count, a value with an error, a file source with no file, the retired status `unverified-until-lab`, an HTML case that does not list rule 5, an unknown rule id or input key, a rule that a result cannot show, a word count that `covers` does not declare) | B1.5 | `test_the_shape_check_catches_what_it_exists_for` (one negative control for each mistake listed), `test_the_duplicate_id_check_catches_a_repeated_id` |
| `covers` says what a case shows: rules 8 and 9 are never listed (a result that lists the three parts cannot show them); the word count is listed exactly when the report has a word count; an expected error lists rule 7, an HTML case rule 5, a report from a file rule 4; rules 1 to 7 and the word count are each covered by at least one submission case | B1.5 | `test_case_has_the_required_shape_and_consistent_expected_values` (every case), `test_every_rule_a_vector_can_show_is_covered_by_a_vector` |
| The five PRD examples are the five required vectors: same text, word counts and reason codes; example 4 quotes the same report file | B1.5 | `test_prd_examples_are_the_five_required_vectors` |
| The PRD has the B1.3 check formats (`;`, spaces around a check and its argument ignored, the name before the first `:`, a cell with only `—` means no machine check, `readme_sections` with no comma or semicolon in a name, the README as `README.md` at the repository root, ATX headings with up to three leading spaces and a space or tab after the `#`, a closing `#` sequence removed only after a space or tab, trailing spaces and tabs removed, the whole heading text matched, fences of at least three backticks or three tildes with up to three leading spaces, a closing fence with the same character and at least the length, an unclosed fence running to the end of the file, Setext headings are not headings, `word_count:<n>` as one or more ASCII digits with a value of at least 1, `http_ok:demo_url` only, lowercase case-sensitive check names, an unknown name, a known check with an argument that breaks a defined format, an empty list, name or field, and a trailing `;` fail CK-09) and says what it does not define (only `command:<name>`, the `repo_file:<path>` argument, the criterion keys and other table-parsing details); the finer Markdown details are no longer listed as undefined; C3.5 says `word_count` reads the report and its list of checks is the list the tests use for `unknown_check` | B1.3, C3.5 | `test_prd_b13_has_the_check_formats_and_names_what_it_does_not_define`, `test_prd_c35_says_word_count_reads_the_report`, `test_the_c35_names_in_the_tests_are_the_names_in_the_prd` |
| The README cases (a file in `files`, a `check`, and a result of `pass`, `fail` with the missing names, or `invalid` with the unknown check) have the exact shape and a result that fits the check; together they cover the README file rule (`README.rst` is the other file name, because `readme.md` is the same file as `README.md` on a case-insensitive file system), the heading rules (a whole-text match, a closing `#` sequence only after a space or tab, a tab, trailing spaces and tabs, up to three leading spaces for a heading and for a fence, a closing fence of the same character and at least the length, tilde and unclosed fences, a single backtick and a pair of tildes that are not a fence) and the name rule, and each result kind. The unknown check must be a whole check name, not part of a longer one, and not a known C3.5 check name. They are data for the future marking-table parser: no test reads a README or finds a heading | B1.3 | `test_readme_case_has_the_required_shape_and_a_consistent_result`, `test_readme_cases_cover_the_file_the_headings_and_the_name_rule`, `test_the_readme_check_catches_what_it_exists_for` (one negative control for each mistake it lists, including a check name that only contains the unknown name, and `readme_sections:Setup;word_count:5` with the unknown check `word_count`, which must be rejected) |
| B1.5 has nine numbered rules, both reason codes, the rule 7 clarifications (labels before `Report:`, a second `Report:` line is part of the report, one error does not stop the other criteria from being graded), the "should" rule for task text with its one-label-per-line guidance, and rule 5 for Moodle 5.3 (`<p>` and `<br>` end a line; a no-break space in online text counts as a space for rules 1 and 2 and `word_count`) with no "unverified" note; every `covers` entry of a vector names a rule that exists; the PRD names the vectors file | B1.5 | `test_prd_b15_has_nine_numbered_rules_and_both_reason_codes`, `test_every_covers_entry_names_a_rule_the_prd_has`, `test_the_prd_mentions_the_vectors_file` |
| **The `word_count` counting rule and the `readme_sections` matching rule** (proposed by Student 1 on issue #186 with its correction; Harshitha checks it against `libs/contracts` and the guide confirms it through `/contract-change`): space, tab and the line ends separate words (in online text the no-break space U+00A0 also separates words, as decided below; in a report file, other Unicode white space, such as the non-breaking space, is not defined in v1); every piece counts, punctuation and a URL included; plain online text is counted as it is; a report file is read as UTF-8 with a leading byte-order mark removed (a file that is not valid UTF-8 stays undefined); names and headings are compared after NFC and case folding with runs of spaces or tabs as one space, and a non-breaking space is not a space; inline markup is kept; a repeated name is reported once; `README.md` is read as UTF-8 with the byte-order mark removed and LF, CRLF and CR each end a line (a missing README fails; one that is not valid UTF-8 stays undefined, as for a report file). Character references in editor HTML stay open below. **No-break spaces in online text** (decided by the guide on [#186](https://github.com/narenccode/learnops/issues/186#issuecomment-7176861189), 2026-11-26, Student 1's proposal (a), through `/contract-change`): in online text, plain or HTML, U+00A0 separates words; in a report file it stays not defined in v1. Three submission cases and six README cases show it, and the no-break-space cases below | B1.3 | `test_prd_b13_has_the_check_formats_and_names_what_it_does_not_define`, `test_case_has_the_required_shape_and_consistent_expected_values` and `test_readme_case_has_the_required_shape_and_a_consistent_result` (for `word-count-punctuation-and-url`, `word-count-plain-markdown-kept`, `report-md-with-byte-order-mark`, `readme-case-folding-and-nfc`, `readme-runs-of-spaces-are-one`, `readme-inline-markup-is-kept`, `readme-byte-order-mark-and-crlf`, `readme-repeated-name-reported-once`, `readme-non-breaking-space-is-not-a-space`) |
| The open points are written down, not decided: B1.5 says "Not defined in v1", this section lists each open decision with who decides it, and no vector covers one (no carriage return, empty label value, HTML entity (including `&nbsp;`), link or element other than `<p>` and `<br>` (element names in any letter case, so `<DIV>` is caught and `<P>` is allowed), no-break space in a report file, or trailing whitespace; URLs only on `example.org`) | B1.5 | `test_prd_b15_says_what_v1_does_not_define`, `test_traceability_lists_the_open_decisions_and_who_decides_them`, `test_case_does_not_decide_an_open_point` (every case), `test_the_open_point_check_catches_what_it_exists_for` (one negative control for each kind of open point listed, including `<DIV>` in capitals), `test_the_open_point_check_allows_p_and_br_in_capitals` |
| **B1.5 rule 5 on Moodle 5.3** (decided by the guide on #186, 2026-11-26, after decision 0019 check 7; Student 1 through `/contract-change`, Harshitha approves as the M3 owner): `<p>` and `<br>` / `<br />` each end a line; a no-break space in online text counts as a space for rules 1 and 2 and `word_count`; pasted text that becomes one paragraph is not repaired (rule 6), and rule 9 says to put each label on its own line. Moodle 4.5 is out of scope (decision 0017) | B1.5 | `test_case_has_the_required_shape_and_consistent_expected_values` and `test_case_does_not_decide_an_open_point` (for `labels-in-html`, `html-br-line-breaks`, `html-no-break-spaces`, `plain-no-break-spaces`, `html-pasted-one-paragraph`), `test_prd_b15_has_nine_numbered_rules_and_both_reason_codes`, `test_the_stand_in_reader_gives_the_expected_parts_of_every_submission_vector` |

**Submission reader.** Module 3's reader (`modules/grading/grading/submission_content.py`, FR-G-01,
Release 4) passes every submission vector; see "Grading: submission content" below. B8.4 (PR #31)
uses the same vectors. The marking-table
parser exists (`libs/contracts/marking_table.py`, see "B1.3 marking-table parser" below) but is not
wired into the validator, so the held rules `marking_table_not_checked` and
`check_vocabulary_not_checked` stay held (CK-09, Release 1). The HTML expected results
follow the Moodle 5.3 lab result (decision 0019, check 7). Every expected result is
`derived`: the rules are the guide's, but each example and its result still need a reviewer's
confirmation. The "should" rule for task text (B1.5 rule 9) is guidance and is not validated.

#### B1 check cells (vectors and tests)

Files: the PRD text (B1.3 "Check formats"), `contracts/test-vectors/check-cells.v1.json` and
`libs/contracts/tests/test_check_cell_vectors_v1.py`. The rules were decided by the guide on PR #87
(2026-11-15). No schema, example package, validator or library code changes. The tests check the
data and the text only. The marking-table parser (`libs/contracts/marking_table.py`) passes these
vectors in its own tests (next section); there is no test-only parser.

| What is checked | PRD | Test(s) |
|---|---|---|
| The vectors file is LF JSON with a version and the twenty-three cases (five valid, two with no machine check, sixteen invalid), with unique ids; each case has the exact shape and closed vocabularies (status, result kind, rule, `covers`); the expected result fits the cell (the names of a `checks` result are the cell's check names in order, an argument is null exactly when the check has no colon, has no space at its ends and follows its B1.3 format; a `none` result is only a blank cell or the em dash; an `invalid` result is rule `CK-09` and names a whole check of the cell, not part of a name, or the empty name of an empty check) | B1.3 | `test_vectors_file_is_lf_json_with_a_version_and_unique_case_ids`, `test_case_has_the_required_shape_and_a_consistent_result` (every case), `test_the_valid_and_invalid_cases_are_the_agreed_twenty_three`, `test_the_empty_piece_cases_name_the_empty_check` |
| The cases cover each B1.3 rule they claim (`;`, spaces ignored, name before the first `:`, a blank cell and the em dash alone, lowercase case-sensitive names, the `word_count` argument, `demo_url` as the only `http_ok` field, an unknown name, a known check with a bad argument, the empty pieces) and each result kind | B1.3 | `test_the_cases_cover_every_rule_they_claim_and_each_result_kind` |
| The two cases for a leading and a doubled `;` are marked `extends-stated-rule`: B1.3 states the trailing `;`, and these apply the same reason (an empty check) to the other positions, so they need the guide's or M2's confirmation. No other case has that status | B1.3 | `test_only_the_two_unstated_positions_extend_a_stated_rule`, `test_the_shape_check_catches_what_it_exists_for` (the two status controls) |
| No case decides an open point: no space before the colon, no cell that mixes the em dash with other checks, no whitespace-only cell, no argument for `repo_clone`, no `repo_file` or `command` check. The empty pieces and the name case are decided by the PRD text, which the tests read | B1.3 | `test_case_does_not_decide_an_open_point` (every case), `test_the_open_point_check_catches_what_it_exists_for` (one negative control for each), `test_the_prd_states_the_rules_the_decided_cases_rely_on` |
| The shape check and the duplicate-id check catch the mistakes they exist for (a missing key, an unknown status, rule or result kind, a name that is not in the cell, checks in the wrong order, an argument with a space at its end or for a check with no colon, a `none` result for a cell that is not blank or the em dash, a blank cell read as an empty check, a cell of only spaces, a wrong rule, a check that is not in the cell or only part of a name, and each decided failure read as a valid check: a trailing `;`, an empty list, name or field, a capital letter in a name, `word_count:0`) | B1.3 | `test_the_shape_check_catches_what_it_exists_for` (one negative control for each), `test_the_duplicate_id_check_catches_a_repeated_id` |
| The PRD names the vectors file next to the check formats; the open decisions are listed with who decides each | B1.3 | `test_the_prd_names_the_vectors_file_next_to_the_check_formats`, `test_traceability_lists_the_check_cell_open_decisions` |

**Enforced by the parser's own tests.** That a parser gives these results is tested in
`libs/contracts/tests/test_check_cell_parser.py` (next section). Every expected result is `derived` (or `extends-stated-rule` for two cases): the rules
are the guide's, but each cell and its result still need M2's confirmation.

#### B1.3 marking-table parser (`libs/contracts/marking_table.py`)

Files: `libs/contracts/marking_table.py` (user-facing text in `messages.py`),
`libs/contracts/tests/test_check_cell_parser.py` and `libs/contracts/tests/test_marking_table.py`
(114 test cases). PRD B1.3 and EXT-09 ("one shared library per cross-cutting concern"); first used by
CK-09 (Release 1), then by grading (FR-G-01, Release 4). Foundation work in a shared library (root
`CLAUDE.md` §6a). It reads text and returns data; it is **not wired into `validate_package`**, so the held
rules `marking_table_not_checked` and `check_vocabulary_not_checked` stay held. Not here: criterion keys
(slugs), a table hash, the HTML form (`data-marking-table="v1"`, Studio, Release 2), and the counting and
matching rules of `word_count` and `readme_sections`.

| What is checked | PRD | Test(s) |
|---|---|---|
| Every one of the 23 shared vectors gives its result: the kind (`checks`, `none`, `invalid`), each check's name and argument in cell order, and for `invalid` the rule `CK-09` and the failing check's name (empty for an empty check) | B1.3 | `test_the_parser_gives_the_result_of_every_shared_vector` (every case), `test_the_vectors_file_has_the_agreed_twenty_three_cases` |
| The six known check names are those of the PRD, read from the PRD text | C3.5 | `test_the_known_names_are_the_six_names_of_the_prd` |
| Every problem says what happened and what to do, with its placeholders filled in; an empty check is reported as an empty check, not as an unknown name; checks and a problem never come together | UI-05 | `test_every_problem_says_what_happened_and_what_to_do`, `test_an_empty_check_is_reported_as_empty_not_as_an_unknown_name`, `test_the_parser_never_returns_checks_and_a_problem_together` |
| The choices B1.3 leaves open (listed below) are each pinned by a test | B1.3 | `test_the_first_failing_check_in_cell_order_is_the_one_reported`, `test_the_em_dash_mixed_with_other_checks_is_an_unknown_name`, `test_a_cell_of_only_spaces_or_tabs_is_blank`, `test_a_no_break_space_is_not_a_space`, `test_a_space_before_the_colon_makes_the_name_unknown`, `test_arguments_b1_3_does_not_define_are_not_validated`, `test_a_check_that_needs_an_argument_fails_without_one` |
| The four B8.2 task tables read, each worth 25 points like its assignment, with only known checks; the planted CK-09 variant reads as 20 points for a 25-point task; the example table printed in PRD B1.3 reads as printed | B1.3, B8.2, B8.3 | `test_every_b8_2_task_reads_and_its_points_add_up_to_the_assignment_points`, `test_every_check_in_the_b8_2_tables_is_a_known_check`, `test_week_2_has_the_four_criteria_the_task_shows`, `test_the_planted_ck_09_variant_reads_as_20_points_for_a_25_point_task`, `test_the_example_table_printed_in_prd_b1_3_reads_as_printed` |
| A table outside the exact form is refused with a reason, a fix hint and the row, never repaired (27 cases: markers, header, separator, row shape, points, empty criterion, text between rows, an invalid `Check` cell keeps the cell's problem); a body with no markers has no table | B1.3 | `test_a_table_outside_the_exact_form_is_refused_with_a_reason` (every case), `test_a_refusal_names_the_row_it_stopped_at`, `test_a_bad_check_cell_makes_the_table_unreadable_and_keeps_the_cell_problem`, `test_a_body_without_the_markers_has_no_table`, `test_a_very_long_points_value_is_refused_not_a_crash`, `test_points_longer_than_the_limit_are_refused`, `test_the_longest_allowed_points_value_is_read`, `test_leading_zeros_count_as_digits_for_the_limit` |
| LF, CRLF and CR end a line and nothing else does; spaces and tabs around cells are ignored; zero points, an empty full-marks text and duplicate names are allowed; results are immutable; the module imports only the standard library | B1.3 | `test_lf_crlf_and_cr_line_ends_give_the_same_table`, `test_the_reader_does_not_split_on_other_unicode_line_separators`, `test_spaces_and_tabs_around_cells_and_markers_are_ignored_but_nothing_else_changes`, `test_zero_points_and_an_empty_full_marks_text_are_allowed`, `test_duplicate_criterion_names_are_not_judged_here`, `test_the_result_objects_are_immutable`, `test_the_reader_is_pure_text_in_and_data_out` |

The tests were checked by a mutation run on 29 November 2026 (not a CI test): 15 one-line changes to the
parser (an empty check not detected, Unicode digits accepted, `word_count:0` accepted, another `http_ok`
field accepted, a check name forgotten, an end marker before the start accepted, a no-break space read as
a space, short rows accepted, every Unicode line separator treated as a line end, the last failing check
reported, alignment colons accepted, the points total off by one, an empty criterion accepted, text between
rows accepted, a `Points` value longer than 9 digits accepted); each was caught by at least one test. A later review (Harshitha, #271) found a crash on a 5,000-digit `Points` value; it is fixed and tested, and `test_random_text_never_raises` runs 4000 seeded random inputs through both functions. The first run let one survive (an empty check read as
an unknown name); `test_an_empty_check_is_reported_as_empty_not_as_an_unknown_name` was added for it.

**Open points: choices this parser makes where B1.3 is silent.** They are not decisions. Each is one place
in `marking_table.py` and one test, so a decision changes one line.

| Choice in the parser for now | Who decides |
|---|---|
| When a cell has several failing pieces, the first in cell order is reported (Shraddha, review comment on #110) | The guide, with Shraddha (M2) |
| A cell that mixes the em dash with other checks: the em dash is an unknown name | The guide, with Shraddha (M2) |
| A `Check` cell of only spaces or tabs is blank; a no-break space is not a space | The guide, with Shraddha (M2) |
| The name is the text before the first `:` and is not trimmed, so `word_count :200` is an unknown name | The guide |
| The arguments of `repo_file`, `command` and `repo_clone` are not validated; `word_count`, `http_ok` and `readme_sections` fail without an argument | The guide; Student 3 for `repo_file` and `command` (design §4.3b) |
| `Points` is a whole number written with the digits 0 to 9, at most 9 digits; a decimal, a sign, another script or a longer value is refused (a very long value would make `int()` raise) | The guide, with Akshita (B1 owner) |
| A row is split on `\|` into exactly four cells; a `\|` inside a cell cannot be escaped in v1 | The guide, with Akshita |
| The header is exactly `Criterion`, `Points`, `Full marks when`, `Check` (case-sensitive); the separator has cells of three or more `-` and no alignment colons; blank lines and text between the markers are refused | The guide, with Akshita |
| Every marker pair counts, also inside a fenced code block, so a second pair is refused; one table per body | The guide, with Akshita |
| LF, CRLF and CR end a line (as for the README rules of B1.3) | The guide |

#### Open decisions (B1 submission content)

Not decided in this change and not turned into rules. B1.5 and B1.3 say "not defined"; no vector
covers them. The two rows marked "decided no" were answered by the guide on PR #87 (2026-11-15).

| Open decision | Who decides | In v1 for now |
|---|---|---|
| An empty label value (`Demo:` with nothing after it) | The guide | Not defined |
| Line endings and trailing blank lines (does online text reach a reader with `\r\n`?) | The guide, with Harshitha (M3) | Not defined |
| HTML details beyond rule 5: character entities (including `&nbsp;`), links, elements other than `<p>` and `<br>`, nested tags. No-break spaces (U+00A0) in online text and the line ends on 5.3 are decided (#186, 2026-11-26) | The guide | Not defined |
| An assignment whose `submission` has only `onlinetext` or only `file` | The guide | Only the condition in rule 4 is stated |
| The argument format of `repo_file:<path>` and criterion keys (`docs/design/grading.md` §4.3b). How a check's name is split from its argument is decided: the text before the first `:` | The guide, with Shraddha's input (M2) | Not defined here |
| Whether the B1.3 bullet is enough for the marking-table parser | Shraddha (M2) | The bullet as written |
| The parser test vectors for the B1.3 check cells (the guide's comments of 2026-11-15 and 2026-11-16: the cells and Shraddha's cases for the empty pieces, the trailing `;` and the name case) | The guide decided: a separate follow-up pull request, as Shraddha proposed | Added in `contracts/test-vectors/check-cells.v1.json` (twenty-three cases; see "B1 check cells" above); they cover what B1.3 states |
| README fence and heading details that B1.3 does not state, raised in review and moved to this follow-up by the guide: a closing fence with text after it; a tab before a `#` or a fence (B1.3 counts spaces only); a backtick fence line that has another backtick later on the same line (such as ```` ```code``` text ````: CommonMark says it is not a fence, B1.3 as written makes it an opening fence that hides every later heading). The case of two tildes (`~~old~~ note`) is stated by B1.3 and has a vector | The guide; a sentence in B1.3 or "not defined" settles each (Shraddha and Harshitha raised the backtick case) | Not defined here; no vector covers them |
| A leading `;` and a doubled `;` (Harshitha's point; the guide moved it to the follow-up): B1.3 states only the trailing `;`, so the two cases apply the same reason (an empty check) to other positions and are marked `extends-stated-rule` | The guide, or Shraddha (M2) if the guide delegates; one sentence in B1.3 would settle it. **Shraddha (M2) confirmed both fail** (review comment on #110, 2026-11-17), so only the guide's agreement is left | Two vector cases, marked; they bind a parser only after confirmation |
| Which check is reported when one cell has more than one failing piece (for example `word_count:0;repo_clon`): B1.3 says each failing check fails CK-09, not which one a parser reports. M2's reference parser reports the first failing check in cell order (Shraddha, review comment on #110, 2026-11-17; raised again by Harshitha's approval) | The guide, with Shraddha (M2) | Not defined; no vector has more than one failing piece |
| Parser vectors not covered because B1.3 does not state the rule: a space before the colon (`word_count :200`); a cell that mixes the em dash with other checks (`—;word_count:5`: B1.3 defines only a cell that contains only `—`; M2's reference parser treats such a `—` as an unknown name); a `Check` cell of only spaces (a blank cell and an empty check are different); an argument for `repo_clone`; the arguments of `repo_file` and `command` | The guide, with Shraddha (M2) | Not defined here; no vector covers them |
| The names of the result kinds in the check-cell vectors (`checks`, `none`, `invalid` with rule `CK-09` and the failing check's name, or the empty name of an empty check): the file's own labels, derived by the contract owner | Shraddha (M2), who owns the parser; the guide approves | As written in the vectors file **Confirmed by Shraddha (M2)** on #110 (2026-11-17): CK-09 will return these labels |
| Whether the vector layout fits the extractor, whether `field_missing` and `field_repeated` match the grading result vocabulary, and which extra cases to add | Harshitha (M3) | The layout as written; the cases in the file |
| A test-only reference extractor so that the vectors run now | The guide: decided no on PR #87 (2026-11-15); the extractor is Harshitha's in Release 4 and must pass the vectors | None: tests check data and text only |
| A decision record (`docs/decisions/`) for Q6 and Q9 | The guide: decided no on PR #87 (2026-11-15) | None: the decisions are on PR #61 and PR #87 and in the PRD text |

### Not mapped

Left out because the PRD does not establish the mapping:

- **A row, demo step and Bloom level for FR-S-03.** See the note at the top of this section. PRD
  C1.12 gives levels to kinds of work (for example "Design (L6): schema, validator, generator"),
  not to individual requirements.
- **FR-S-02, FR-S-04, FR-S-07, FR-S-08, FR-C-01, FR-G-01.** They touch B1 but need code that does
  not exist yet, and the PRD does not say that schema tests count towards them.
- **Matching sections by number on reverse import and round trip** (B1.1, decision record
  `docs/decisions/0007-b1-optional-section-idnumber.md`; the guide's answer on issue #65). The PRD
  states it; nothing enforces it here, because it needs the reverse importer (FR-S-08, Release 2) and
  the course-model comparison (FR-C-05, Release 1). FR-C-05 compares by section number (the row for
  it is in Module 2's pull request #46), and CK-07 does not apply to a section without an `idnumber`.
- **C1.7 "a package containing a protected idnumber is rejected with a clear message".** The
  validator reports the two default idnumbers with a clear message (tested above); the Course
  Studio screen and CLI that show it do not exist yet.
- **Requirement IDs for the contract work itself.** None in the PRD.

## B2 course model contract (v1), Release 0 foundation

**Status: draft. Not approved and not frozen.** Confirmed decisions and open items are in
`docs/decisions/0003-b2-course-model.md`.

Files: `contracts/course-model.v1.schema.json`, `contracts/examples/course-model.v1/`,
`libs/contracts/tests/test_course_model_v1.py`. B2 has no requirement ID of its own in the PRD (it
is a contract, PRD B.0), so no row in the table at the top of this file maps to it.

FR-C-01 ("Build the course model (B2)") is deliberately not in that table. It needs the backup
parser and package reader, which do not exist yet. FR-C-01 gets its row in the pull request that
implements it.

### B2: Enforced by the JSON Schema and covered by automated tests

Structural schema validation only. These tests do not implement CK-01 to CK-13. Test names are in
`test_course_model_v1.py`.

| Rule | PRD | Test(s) |
|---|---|---|
| The schema is valid Draft 2020-12 and both examples validate | B.0 | `test_schema_is_a_valid_draft_2020_12_schema`, `test_example_is_valid` |
| Required fields, types and enums on every object | B2 | `test_missing_required_field_is_rejected`, `test_wrong_type_or_value_is_rejected` |
| Package sources require a mode and a non-empty timezone; an `.mbz` source requires mode `full` and timezone null | B1.4, B2 | `test_package_source_without_mode_is_rejected`, `test_package_source_without_timezone_is_rejected`, `test_package_source_with_null_timezone_is_rejected`, `test_package_source_with_empty_timezone_is_rejected`, `test_example_is_valid`, `test_missing_required_field_is_rejected`, `test_wrong_type_or_value_is_rejected` |
| Assignment activities have marking fields; other activity types need none | B1.4, B2 | `test_missing_required_field_is_rejected`, `test_non_assignment_needs_no_marking_fields` |
| Unknown fields are accepted at every level | B.0, EXT-02 | `test_unknown_field_is_accepted` |
| The schema accepts a broken course, with at least one sample input per CK rule and an unknown activity type. For CK-07 this covers missing protected items only (see below). | C2.3, C2.8 | `test_broken_course_still_validates`, `test_protected_idnumbers_are_allowed_unlike_b1` |
| Permitted null and absent values, and `cm = -1` in availability | B2 | `test_valid_variation_is_accepted`, `test_sections_only_package_is_valid` |
| `source.timezone` is checked at run time with `zoneinfo.ZoneInfo`, by `validate_course_model()` (schema plus time zone, one `ValidationReport`): `Asia/Kolkata`, `Asia/Calcutta`, `UTC`, `Etc/GMT-5` pass; `UTC+5:30`, `Mars/olympus`, empty and malformed values fail; an `.mbz` null stays valid. `SITE_TIMEZONE` is required for a package model, has no default and fails closed (decision 0003 #20) | B2, B.0 rule 4 | `test_a_name_zoneinfo_resolves_is_accepted`, `test_a_name_zoneinfo_cannot_resolve_is_rejected`, `test_an_mbz_model_with_a_null_timezone_stays_valid`, `test_a_missing_site_timezone_fails_closed_and_never_defaults` |
| Activity types use B1 names. The mapping `assign` to `assignment`, `h5pactivity` to `h5p`, `page`, `url`, `label` is applied before any rule, so a source `assign` is checked as `assignment` and needs the marking fields. The raw Moodle aliases are rejected in `type`; any other type (for example `quiz`) keeps its Moodle name, is structurally valid and is reported as not checked by the checker (decision 0003 #6) | B2, C2.8 | `test_raw_moodle_alias_type_is_rejected`, `test_unknown_activity_type_is_structurally_valid`, `test_h5p_type_is_valid`, `test_assignment_type_is_valid_and_still_needs_marking_fields`, `test_non_assignment_needs_no_marking_fields` |
| `source.mode` is required for every source. A package source may use `full` or `sections-only` (values from B1.4); a `.mbz` source must use `full`, because a backup represents a whole course (decision 0003 #22) | B1.4, B2 | `test_package_source_without_mode_is_rejected`, `test_package_source_accepts_both_modes`, `test_mbz_example_states_the_full_mode`, `test_mbz_source_without_mode_is_rejected`, `test_mbz_source_with_null_mode_is_rejected`, `test_mbz_source_must_use_the_full_mode`, `test_wrong_type_or_value_is_rejected` |
| `grade_item.type` is optional and is `point` or `scale`; absent means not stated (decision 0003 #27). No rule or builder reads it yet | B2, FR-C-03, EXT-02 | `test_a_grade_item_may_state_its_type`, `test_a_grade_item_type_other_than_point_or_scale_is_refused`, `test_grade_item_type_is_optional_and_in_the_prd` |
| An assignment whose grade is None has `grade_item: null` (text only: no model builder exists yet; decision 0003 #26) | B1.2 rule 4, B2 | `test_an_assignment_with_grade_none_has_a_null_grade_item` |
| `max_grade` says how CK-03 compares points: exact decimals, no tolerance (text only: CK-03 is not built; guide, 29 November, decision 0003 section 3) | B2 | `test_max_grade_says_how_ck03_compares_points` |
| The package example matches the B1 example, including `completion: submit` and an unlock date at 00:00 in the site timezone | B1, B2 | `test_package_example_matches_b1_example`, `test_package_example_unlock_rule_matches_b1_example` |
| The examples contain every field in the CK-rule-to-field mapping (`CK_FIELDS` in the test file). The mapping is **proposed and unapproved**, because the PRD's rules do not name model fields. Presence only. | C2.3 | `test_examples_carry_the_fields_a_rule_needs` |

### B2: Documented but not automatically enforced

The schema must not enforce the CK rules: a course that breaks them has to validate so that the
checker can report it. No parser, evaluator or rule engine exists yet, so no test here shows that
any rule works.

- Rules CK-01 to CK-13 (FR-C-03, Release 1).
- Reading `SITE_TIMEZONE` and storing it in `source.timezone` when a model is built from a package: the builder (FR-C-01, Release 1) does not exist. The builder must call `site_timezone(os.environ)` and then validate the model with `validate_course_model()`, whose run-time check uses the helper `timezone_issues()` (decision 0003 #20).
- CK-07 beyond representation: the tests show that a course with its protected items missing can be
  represented. They do not establish detection of duplicated or changed protected items. B2 holds
  no body text or attached files, so a reference-model comparison cannot see changes to them.
- CK-07 reference model (design decision, not implemented; decision 0003 #21, `docs/design/checker.md`
  risk 11): the reference is the B2 model of the B8.1 template built from its `.mbz` backup, supplied
  with `--reference-model <path>`. When it is absent, CK-07 reports `not checked` for the run.
- Treating a null `visible` or `completion_enabled` as `not checked` (the checker's job, never a finding), and
  resolving `cm = -1` by decision 0003 #5: the nearest earlier activity in course order with
  manual or automatic completion tracking. Activities without tracking are skipped. If no
  eligible activity exists, the condition cannot be met; an unresolved `-1` is reported as
  CK-04. This resolution is documented but not automatically enforced yet; Moodle 4.5 and
  5.3 lab verification remains pending.
- Unique `cmid` values within a model (the model builder's job, FR-C-01).
- The inner form of `availability`, which belongs to Moodle.
- Comparing a package model with a `.mbz` model: `cmid` values differ, so FR-C-05 compares
  activities by idnumber and sections by section number; section idnumber is ignored.

### B2: CK-12 `media_refs` shared test vectors

Files: `contracts/test-vectors/media-refs.v1.json` (24 cases) and
`libs/contracts/tests/test_media_refs_vectors_v1.py`. Sources: the guide's decision on issue #232
(item 6), Akshita's M1 scope confirmation and review on the same issue, and decision 0003 #16; PRD B2
does not name `media_refs`, so no PRD text changes. The vectors keep two steps apart: extraction
(`media_refs` lists every in-scope reference as written) and flagging (CK-12 flags any URI scheme
except `data:`, and protocol-relative `//host/`; relative paths, `@@PLUGINFILE@@` and `data:` are
listed and not flagged; [guide, issue #112, 5 December 2026](https://github.com/narenccode/learnops/issues/112#issuecomment-7439377092)). The tests check the vectors as data and text only. No extractor and no CK-12
exist, so nothing here shows that a media reference is found or reported.

(`media_refs` lists every in-scope reference as written) and flagging (CK-12 flags only `http://`,
`https://` and protocol-relative `//host/`; relative paths, `@@PLUGINFILE@@` and `data:` are listed
and not flagged). The tests in this section check the vectors as data and text only; the extractor
and CK-12 are tested in "Shared media extractor and CK-12 (FR-C-01, FR-C-03)" below.

| Rule | Source | Test(s) |
|---|---|---|
| The vectors file has the agreed shape; its cases are exactly the expected ones, in order; each case has the exact keys and closed vocabularies, every listed reference is in the body as written, a flagged reference has a documented full-URL form (any URI scheme except `data:`, or protocol-relative `//host/`) and a `data:` URI is never flagged | Guide, issue #232 point 6; decision 0003 #16 | `test_the_vectors_file_has_the_agreed_top_level_shape`, `test_the_cases_are_exactly_the_expected_ones_in_order`, `test_every_case_is_well_formed_and_consistent` |
| Every rule of the v1 scope is covered (Markdown inline and reference-style images; HTML `img`, `video`, `audio`, `source` and `track` with the listed attributes, one case per element and attribute; `.mbz` HTML bodies; raw HTML inside a Markdown body; `@@PLUGINFILE@@`; the excluded links, PDF links and iframes), and each element case contains what it claims | Guide, issue #232 point 6; Akshita, issue #232 | `test_every_rule_of_the_scope_is_covered`, `test_every_element_and_attribute_of_the_scope_has_its_own_case`, `test_both_input_kinds_are_used_and_mbz_bodies_are_html`, `test_raw_html_inside_a_markdown_body_is_covered` |
| `media_refs` lists every in-scope reference as written: a `@@PLUGINFILE@@` reference, a plain relative path and a `data:` URI are listed and not flagged; each URL of an `srcset` is its own entry without its descriptor. This is Akshita's reading; the guide's text states only that `data:` is not flagged and `@@PLUGINFILE@@` passes | Akshita, issue #232 (M1 owner); guide, issue #232 point 6 | `test_a_moodle_pluginfile_reference_is_listed_and_never_flagged`, `test_every_in_scope_reference_is_listed_even_when_it_is_not_flagged`, `test_each_url_of_a_srcset_is_its_own_entry_without_the_descriptor`, `test_the_statuses_say_where_each_case_comes_from` |
| The excluded constructs give no reference and no finding; an embedded image is listed next to excluded constructs; the cases flag http, https and protocol-relative references | Guide, issue #232 point 6; checker design CK-12 | `test_the_excluded_constructs_give_no_reference_and_no_finding`, `test_embedded_media_is_listed_next_to_excluded_constructs`, `test_the_full_url_forms_are_http_https_and_protocol_relative` |
| A reference with another URI scheme (`ftp:`) is listed and flagged, and no case uses a form the vectors do not cover | Guide, issue #112 (5 December 2026); decision 0003 #16 and section 3 | `test_another_uri_scheme_is_listed_and_flagged`, `test_no_case_uses_a_form_the_vectors_do_not_cover` |
| The checks catch the mistakes they exist for (negative controls) | n/a | `test_the_checks_catch_the_mistakes_they_exist_for` |

Not claimed:

- The extractor (one implementation in the FR-C-01 model builder, reused by Course Studio) is not
  implemented; it must pass these vectors. CK-12 itself is FR-C-03, Release 1.

- The tests above do not run the extractor; the next section does.
- The guide has since decided that CK-12 flags every URI scheme except `data:` (issue #112, comment
  7439377092, 5 December 2026). The vector case `other-uri-scheme-flagging-is-open`, the B2
  description and decisions 0003 and 0023 still say "open": that is a `/contract-change` after the
  freeze (a separate pull request), not made here.
- Akshita's formal approval of the B2 contract change is given on the pull request, not here.

### Shared media extractor and CK-12 (FR-C-01, FR-C-03), Release 1

Files: `libs/contracts/media_refs.py` (the one extractor, no new dependency: standard-library
`html.parser`), `libs/course_rules/ck12.py`, tests in
`libs/contracts/tests/test_media_refs_extractor.py` and
`modules/checker/tests/rules/test_rules_ck12.py`. No contract changes.

| Rule | Source | Test(s) |
|---|---|---|
| Code written before an image does not hide it, a marked section does not stop the run, and a finding leaves out query and fragment | Review of #312 (Student 1) | `test_code_before_an_image_does_not_hide_it`, `test_a_backtick_in_an_attribute_does_not_hide_or_repeat_an_image`, `test_a_marked_section_does_not_crash_and_the_next_image_is_read`, `test_a_finding_leaves_out_the_query_and_fragment` |
| The extractor returns exactly the vector's `media_refs` for all 24 cases | Guide, issue #232 point 6; Akshita, issue #232 | `test_extractor_lists_exactly_the_vector_references` (one per case) |
| Reference-style images need a definition and match labels ignoring case; collapsed and shortcut forms work; inline images allow a title and `<...>`; order is the document's; HTML case, quoting, entities and attribute order are read; an srcset keeps a `data:` address whole | Guide, issue #232 point 6 (extraction as written) | `test_a_reference_style_image_without_a_definition_is_not_listed`, `test_reference_labels_ignore_case_and_collapsed_and_shortcut_forms_work`, `test_a_markdown_inline_image_with_a_title_and_angle_brackets`, `test_references_come_in_document_order_across_markdown_and_html`, `test_html_tag_and_attribute_case_quotes_and_entities_are_read`, `test_srcset_urls_are_separate_entries_without_descriptors`, `test_a_data_uri_with_a_comma_stays_one_entry_in_srcset`, `test_commonmark_alt_text_and_title_forms_are_images`, `test_a_reference_style_image_with_brackets_in_the_alt_text` |
| Empty values, other elements and attributes, and unfinished HTML give no reference and no crash; an unknown body format is refused | Guide, issue #232 point 6 | `test_an_empty_attribute_gives_no_reference`, `test_other_attributes_and_elements_are_not_listed`, `test_an_attribute_that_does_not_belong_to_the_element_is_not_listed`, `test_unfinished_html_does_not_crash`, `test_an_unknown_format_is_refused` |
| CK-12 flags every URI scheme except `data:` (guide, issue #112, 5 December 2026) and `//host/`; relative, `@@PLUGINFILE@@` and `data:` pass; several full addresses are one finding per activity; an absent `media_refs` is `not checked` (`media_refs_absent`); sections are not judged | Checker design §3.4, §3.4a; decision 0003 #16 | `test_the_flagged_part_of_every_decided_vector`, `test_every_scheme_except_data_is_a_fixed_location`, `test_data_uris_relative_paths_and_pluginfile_are_not_fixed`, `test_a_full_address_is_a_finding_that_names_it`, `test_several_full_addresses_are_one_finding_for_the_activity`, `test_relative_pluginfile_and_data_references_pass`, `test_an_empty_list_passes`, `test_an_absent_media_refs_is_not_checked_with_a_reason`, `test_sections_are_never_judged` |

Not claimed:

- The B8.3 `ck-12-full-url-media` variant is run by hand only, with the package builder below.
- Not handled, because the guide has not decided it: Markdown inside code spans or fences, and
  nested parentheses in an inline image address, and more than one level of brackets in alt text.
  `media_refs_absent` is added to the checker's proposed reason codes (design §3.6), which are the
  checker's own output, not a contract.

### Package to B2 model builder (FR-C-01), Release 1

Files: `libs/course_rules/package.py`; tests in
`modules/checker/tests/builders/test_package_builder.py`. No contract changes. The mapping is
decision 0003 (#4 synthetic cmids, #7 nulls, #8 dates in the site time zone, #16 marking workflow
null, #17 and #25 total points, #19 `submit`), applied as written.

| Rule | Source | Test(s) |
|---|---|---|
| The B1 example package builds exactly the hand-written B2 example model; every built model is valid B2; the B8.2 sample course builds | PRD FR-C-01; decision 0003 | `test_the_example_package_builds_the_example_model`, `test_the_built_model_is_valid_b2`, `test_the_b8_2_sample_course_builds_a_valid_model` |
| cmids are synthetic, positive and in document order | Decision 0003 #4 | `test_cmids_are_synthetic_positive_and_in_document_order` |
| An unlock date is 00:00 in the site time zone; an unknown zone is refused; after-only, date-only and no unlock give the right availability | Decision 0003 #8, #20, #23 | `test_the_timezone_decides_the_unlock_date`, `test_an_unknown_timezone_is_refused`, `test_unlock_after_only_and_start_date_only`, `test_no_unlock_means_no_availability` |
| `total_points` is copied, default 100; an assignment's `grade_item` is its points, practice and pages have none; `completion: submit` is automatic with `submit`; `marking_workflow` stays null | Decision 0003 #16, #17, #19, #25; B1.2 rule 4 | `test_total_points_default_to_100_and_a_declared_value_is_copied`, `test_the_grade_item_follows_the_points_and_practice_has_none`, `test_the_h5p_practice_example` |
| `marking_table` is read from the body with the shared B1.3 reader; `media_refs` with the shared extractor, also for the planted CK-12 variant | B1.3; decision 0003 #15, #16 | `test_the_marking_table_is_read_from_the_body`, `test_media_refs_come_from_the_body_with_the_shared_extractor`, `test_the_planted_ck12_variant_lists_its_full_address` |
| A body that is not UTF-8 text builds no model and is named; a byte order mark is ignored; whole numbers written as `50.0` become integers | PRD B1.1, UI-05; design §3.2 | `test_a_body_that_is_not_utf8_is_refused_by_name`, `test_a_byte_order_mark_does_not_hide_the_marking_table`, `test_whole_numbers_written_with_a_decimal_point_become_integers` |
| A package that fails B1, or has no course.yaml, builds no model (every rule is then `not checked`) | Guide, issue #112, 23 November 2026; design §12 item 17 | `test_a_package_that_fails_b1_builds_no_model`, `test_a_missing_course_yaml_builds_no_model` |
| A sections-only reference to an activity outside the package invents no condition and is returned in `unresolved` | Decision 0003 #23, #24 | `test_sections_only_keeps_its_mode_and_a_reference_outside_the_package_is_reported` |
| The builder reads the package and never changes it; the same input gives the same model | PRD OPS-05 (read-only) | `test_the_builder_does_not_change_the_package`, `test_the_builder_does_not_change_its_output_between_runs` |

Not claimed:

- No command calls the builder yet (`checker check` is a later pull request). The `.mbz` builder
  is the next one. `course_completion` and `badges` are null for a package (decision 0003 #14 area;
  the guide's 5 December answer: CK-07's criteria comparison and CK-08 report `not checked`).
- A package assignment with `points: 0` becomes a `grade_item` with `max_grade` 0; whether that
  means "ungraded" is not decided (B1.2 rule 4).
- Checked by hand on 8 December 2026, not by a test: with the rules on `main` the B8.2 sample package
  gives no finding, and the B8.3 CK-03, CK-09 and CK-12 packages each give their one finding. The CK-02
  package gives none, because CK-02 is not on `main`.

### Moodle backup to B2 model builder (FR-C-01), Release 1

Files: `modules/checker/checker/builders/mbz.py`; tests in
`modules/checker/tests/builders/test_mbz_builder.py`, on small made-up backups. Standard library
| A backup that cannot be read is always `BackupInvalid`: very deep availability, very long numbers, `NaN`, infinite or impossible grade maxima (review of #351) | FR-C-01, SEC-05 | `test_an_availability_nested_very_deep_is_refused`, `test_an_activity_folder_with_a_very_long_number_is_refused`, `test_a_badge_parameter_with_a_very_long_number_is_refused`, `test_a_grade_maximum_that_is_not_a_real_grade_is_refused` |
| A damaged tar header or compressed stream is `BackupInvalid` too (review of #351) | FR-C-01, SEC-05 | `test_a_damaged_tar_header_is_refused`, `test_damaged_compressed_data_is_refused` |
| Two activities or two sections with one number are refused, never merged (review of #351) | FR-C-01 | `test_two_activities_with_one_number_are_refused`, `test_two_sections_with_one_number_are_refused` |
only; the HTML marking table is read with the shared reader (`libs/contracts`, FR-S-04). No
contract changes.

| Rule | Source | Test(s) |
|---|---|---|
| The model is valid B2 with `source` mbz, `full`, no time zone; sections by number, activities by the section's sequence; a section has no idnumber; `assign` and `h5pactivity` are renamed, `$@NULL@$` is null | Decision 0003 #6, #11, #14, #22 | `test_the_model_is_valid_b2_with_the_mbz_source`, `test_sections_follow_their_number_and_activities_the_sequence`, `test_module_names_become_b1_names_and_null_idnumbers_are_null` |
| Grade items give exact decimal points; grade None or text gives none; a scale is graded and listed apart; marking workflow, marking table (only with `data-marking-table="v1"`), completion and `media_refs` | Decision 0003 #15, #16, #26; design §3.2, §3.4 | `test_an_assignment_carries_grade_workflow_table_and_completion`, `test_a_grade_that_is_none_or_text_gives_no_grade_item`, `test_a_scale_assignment_is_graded_and_reported`, `test_a_table_without_the_marker_attribute_is_not_a_marking_table`, `test_media_refs_come_from_the_html_bodies` |
| Completion criteria keep a target that does not exist; badge criteria never reuse the completion numbering; absent files are null; the target total comes only from the caller | Decision 0003 #17, #18, #25 | `test_completion_criteria_keep_a_missing_target`, `test_badge_criteria_never_reuse_the_completion_numbers`, `test_absent_completion_and_badge_files_are_null`, `test_the_target_total_is_only_what_the_caller_gives` |
| Unsafe names, links, too many entries, too much data, a document type declaration or an unreadable file build no model; nothing is written to disk | PRD SEC-05; design §9.2, §10 | `test_an_unsafe_member_name_is_refused`, `test_a_link_is_refused`, `test_too_many_entries_or_too_much_data_is_refused`, `test_a_document_type_declaration_is_refused`, `test_a_backup_that_cannot_be_read_builds_no_model`, `test_a_file_that_is_not_a_backup_is_refused` |

Checked by hand on 7 December 2026, not by a test (the files are lab evidence, not in Git): the
published B8.1 backup, the two temporary B8.2 backups and the ten B8.3 `.mbz` variants all build.
With the rules of the open pull requests, CK-04, CK-05, CK-06 (both), CK-10, CK-11 and CK-13 report
their planted error. **CK-09 also reports every assignment of every one of these backups**, because
their descriptions hold a pasted HTML table without `data-marking-table="v1"`: the baselines are
not clean for CK-09 and need rebuilding (see below).

Not claimed:

- No command calls the builder; the size limits are arguments, not yet read from
  `CHECKER_MAX_UNPACKED_MB` and `CHECKER_MAX_ARCHIVE_ENTRIES`.
- Not verified on a real backup: a badge criterion that names an activity, a scale grade, a
  subsection, and any Moodle version other than 5.3.
- Grade items that belong to no activity (manual gradebook items) are not counted.
- A scale assignment cannot be marked as such in B2 (question to the guide, issue #112, comment
  7475739614).

### B2: Not mapped

- **FR-C-01, FR-C-02, FR-C-03, FR-C-05.** They use B2 but need code that does not exist yet, and the
  PRD does not say that schema tests count towards them.
- **Requirement IDs for the contract work itself.** None in the PRD.

## B4 Moodle web-services contract (v1), Release 0 foundation

Files: `contracts/moodle-ws.v1.md` (normative rules), `contracts/moodle-ws.v1.schema.json`,
`contracts/examples/moodle-ws.v1.functions.json` (allow-list), `libs/contracts/tests/test_moodle_ws_v1.py`.
**Contract work only, draft. The lab checks were run on Moodle 5.3 and accepted by the guide on 26 Nov 2026 (decision 0019); Moodle 4.5 is out of scope (decision 0017).** Guide's decisions on Q1, Q24 and
Q37: PR #27. Guide's B4 findings (set_user_flags removed, save_grade parameters, read-back,
capabilities, course identification): rules §2 to §4, with Moodle source evidence in rules §7.
Guide's decisions on the eleven B4 questions (PR #64, 2026-11-12): rules §3a (R1 to R11), §3b and
§4, the PRD B4 tables and draft rule, and lab checks 13 to 16.
Guide's acceptance of the 5.3 run and his four answers (#112, 2026-11-26): rules R16 to R18, §2, §4, §5 and
§5a, and the PRD B4 text.

FR-G-01 ("Fetch assignments, the marking table and submissions … through B4") and FR-G-06 ("Write
only approved drafts to Moodle via B4"), both Release 4, are deliberately not in the table above. They
need `libs/moodle_ws` and the grading module, which do not exist yet.

### Enforced by automated tests

Test names are in `test_moodle_ws_v1.py`.

| Rule | PRD | Test(s) |
|---|---|---|
| The allow-list names exactly the PRD B4 functions, no extra, none missing, no duplicates | B4 | `test_function_names_equal_the_prd_b4_list`, `test_prd_b4_lists_the_expected_number_of_functions` |
| The allow-list and the rules text (`moodle-ws.v1.md` §2) name the same functions | B.0 rule 1 | `test_function_names_equal_the_rules_table` |
| Each entry's purpose is the PRD B4 purpose | B4 | `test_purpose_is_the_prd_purpose` |
| Always-sent and optional parameters equal the PRD B4 parameter table for each function; none is in both lists; `mod_assign_save_grade` sends `workflowstate` | B4, App-C 1 | `test_every_parameter_is_named_in_the_prd_for_its_function`, `test_example_parameters_equal_the_prd_parameter_table`, `test_the_prd_names_exactly_these_parameters`, `test_no_parameter_is_both_required_and_optional`, `test_a_parameter_not_named_for_its_function_is_found`, `test_save_grade_sends_the_workflow_state` |
| `mod_assign_save_grade` has the guide's seven required and two optional parameters | B4 (guide's findings) | `test_save_grade_has_the_guides_required_and_optional_parameters` |
| "Always sent" (LearnOps's rule) is kept apart from what Moodle requires; the PRD column says "Always sent" | B4 | `test_always_sent_is_kept_apart_from_moodle_required` |
| `mod_assign_set_user_flags` is in neither the allow-list, the PRD B4 tables nor the rules table | B4 (guide's findings) | `test_set_user_flags_is_allowed_nowhere` |
| The read-back sends `assignid` and `userid`, and the rule (`lastattempt.gradingstatus` exactly `readyforrelease`, otherwise not verified) is stated in the rules and the PRD | B4 draft rule | `test_the_status_read_back_sends_assignment_and_learner`, `test_the_read_back_field_is_stated_in_the_rules_and_the_prd` |
| A write counts as done only when both the state and the grade value are confirmed; the state alone is never enough | B4 draft rule | `test_success_needs_both_the_state_and_the_grade_value` |
| The write rules are exactly R1 to R18 (guide's decisions on PR #64, for R12 to R14 PR #72, for R16 to R18 #112 of 2026-11-26; rules §3a) | B4 draft rule | `test_the_write_rules_are_exactly_r1_to_r18` |
| R1: `mod_assign_get_grades` is the stored-grade read-back, in the allow-list, rules §2 and the PRD tables (always sent: `assignmentids`), with the §3b matching rule | B4 draft rule | `test_r1_get_grades_is_the_stored_grade_read_back` |
| R2: `attemptnumber` is the explicit attempt, never `-1`; the read-back matches it | B4 draft rule | `test_r2_attempt_number_is_explicit_never_minus_one` |
| R3: a write is refused before sending when the state is already `readyforrelease` or `released`, and is still read back; the 4.5 / 5.3 difference is recorded for the lab; R3's pre-write check holds on 5.3 and is best effort on 4.5, named in the release notes (guide, 15 Nov); its post-write clause does not catch a write over `released`, so R16 is the safeguard (guide, #112, 26 Nov); a state that ends `released` after the write is `NOT_VERIFIED` and a normal `readyforrelease` write stays verified (guide, 22 Nov) | B4 draft rule | `test_r3_locked_states_are_refused_before_sending_and_still_verified` |
| R4: `viewhiddencourses`, `viewhiddendetails` and `useremail` are not granted | B4, SEC-03 | `test_r4_declared_capabilities_are_not_granted` |
| R5: suspended learners are skipped and reported as skipped; `viewsuspendedusers` is not granted | B4 | `test_r5_suspended_learners_are_skipped_and_reported` |
| R6: `viewownsubmissionsummary` was confirmed on 5.3 (lab check 12, decision 0019); a course can change it | B4, App-C 1 | `test_r6_view_own_submission_summary_was_confirmed_on_5_3` |
| R7: `mod/assign:reviewgrades` is granted on both versions | B4, SEC-03 | `test_r7_review_grades_is_granted_on_both_versions` |
| R8: a failed read-back is `NOT_VERIFIED` and the write is never repeated | B4 draft rule | `test_r8_failed_read_back_is_not_verified_and_never_rewrites` |
| R9: exact numeric match after parsing, no tolerance; range checked before writing | B4 draft rule | `test_r9_exact_numeric_match_and_range_check_before_writing` |
| R10: no submission, no grade and no access are separate outcomes, never success; other learners continue | B4 | `test_r10_missing_and_inaccessible_are_separate_outcomes` |
| R11: an uncertain write is never retried automatically; read back, the mentor decides | B4 draft rule | `test_r11_uncertain_write_is_never_retried_automatically` |
| R12: a state that cannot be read, or is none of Moodle's six marking-workflow values, is refused before anything is sent (`REFUSED_STATE_UNKNOWN`) | B4 §3a (guide, PR #72) | `test_r12_an_unreadable_or_unknown_state_is_refused_before_sending` |
| R13: marking workflow off (`graded` / `notgraded`) is refused before anything is sent (`REFUSED_WORKFLOW_OFF`); lab check 4 stays open | B4 §3a (guide, PR #72), PRD C-09 | `test_r13_marking_workflow_off_is_refused_before_sending` |
| R14: a matching read-back after a lost answer is not done until the mentor confirms it (`NEEDS_MENTOR_CONFIRMATION`) | B4 §3a (guide, PR #72) | `test_r14_a_matching_read_back_after_a_lost_answer_needs_the_mentor` |
| R15: `applytoall=0` and `addattempt=0` are always sent; any other value is refused before anything is sent | B4 §3a (guide, PR #64, 2026-11-16) | `test_r15_applytoall_and_addattempt_are_pinned_to_zero` |
| R16: before writing, `mod_assign_get_grades` is read and a learner who already has a grade is refused before anything is sent (`REFUSED_ALREADY_GRADED`, name accepted by the guide, [#112 comment 7196769553](https://github.com/narenccode/learnops/issues/112#issuecomment-7196769553), item 4); a grade of 0 or more is a grade, and no row, an empty or null value or a negative value means no grade (guide, #112, 26 Nov); the two read cases were run on 26 Nov (no row; empty string; `-1.00000`; decision 0019 addendum); the second-pre-write-read sentence is gone from the PRD | B4 §3a (guide, #112, 26 Nov), FR-G-06 | `test_r16_reads_before_writing_and_refuses_an_already_graded_learner` |
| R17 and R18: feedback comments off, and a separate-groups course, are refused with their own outcomes (`REFUSED_COMMENTS_OFF`, `REFUSED_GROUP_MODE`, names accepted by the guide, [#112 comment 7196769553](https://github.com/narenccode/learnops/issues/112#issuecomment-7196769553), item 4) | B4 §3a (guide, #112, 26 Nov), FR-G-06 | `test_r17_and_r18_are_refusals_with_their_own_outcome` |
| The run's text changes are stated: `plugindata[assignfeedbackcomments_editor]`, no `idnumber` returned and `cmid` with a stored mapping, the System role, the check 11 answer | B4, App-C 1, SEC-03 | `test_the_results_that_change_the_text_are_stated_in_the_contract_and_the_prd` |
| The untested areas are listed with a reason, and none is a condition for freezing B4 | B4, decision 0018 | `test_the_untested_areas_are_listed_with_a_reason_and_do_not_hold_up_the_freeze` |
| The three former open questions are rules now; each refusal is its own outcome; §6 keeps the lab-access row | B4 §3a, §6 | `test_the_three_proposals_are_rules_now_and_no_longer_open` |
| Course lookup sends `field` and `value`, by course id or shortname, never idnumber | B4 course identification | `test_course_lookup_does_not_rely_on_idnumber` |
| The capability lists (needed, never granted) are the guide's and do not overlap; a custom role is required | B4, SEC-03 | `test_the_capability_lists_are_the_guides_and_do_not_overlap`, `test_the_custom_role_rule_is_stated` |
| Every lab check in rules §5 (1 to 18) says "run" on 5.3 (check 5 half covered, check 18 closed) with record 0019, and 4.5 is out of scope; checks 13 to 16 name the rule they cover; checks 17 and 18 ask whether `core_course_get_contents` and `mod_assign_get_assignments` return the `idnumber` fields (guide, 15 Nov; reviewer on PR #64, 16 Nov) | App-C 1 | `test_every_lab_check_has_a_5_3_result_and_4_5_is_out_of_scope`, `test_the_decision_lab_checks_name_their_rules` |
| The contract stays frozen (Status line `Frozen`, decision 0018, changes only through `/contract-change`), every §2 function says "yes (0019)" on 5.3, and the rule never allows `released`; each test fails if that text is changed | B4 draft rule, C-09, App-C 1 | `test_the_contract_is_frozen_and_changes_only_through_contract_change`, `test_every_function_is_marked_with_its_5_3_run`, `test_a_grade_write_never_sends_released` |
| A replacement name for a Moodle version also appears in the PRD B4 text | B4 ("replacements recorded here") | `test_a_replacement_name_is_also_in_the_prd` |
| No verification state is stored in the schema or example | Guide, Q1 | `test_invalid_document_is_rejected_at_the_expected_place` (three verified-flag cases) |
| Schema is valid; example validates; invalid documents fail at the expected place; unknown fields are accepted | B.0 rule 1, rule 2 | `test_schema_is_a_valid_draft_2020_12_schema`, `test_example_is_valid`, `test_invalid_document_is_rejected_at_the_expected_place`, `test_unknown_fields_are_accepted` |
| One token variable per site with a placeholder; no single `MOODLE_WS_TOKEN` | B4, SEC-03, C-06; guide, Q24 | `test_one_token_variable_per_site_with_a_placeholder` |

### Documented but not automatically enforced

| Rule | PRD |
|---|---|
| Only the functions listed in the contract are called. `libs/moodle_ws` builds its allow-list from the example and refuses any other function before the transport (`test_allowlist.py`: `test_the_list_equals_the_contract_example`, `test_anything_else_is_refused_before_the_transport`). The HTTP transport exists; the read path was exercised against the Moodle 5.3 lab on 7 Dec 2026. | B4 |
| One service account per site, with a token restricted to those functions and the capabilities in rules §4 (the lists are tested; that they are enough is lab check 9) | B4, SEC-03 |
| The token is stored only in the environment | SEC-03, C-06 |
| A grade write uses workflow state `readyforrelease`, never `released`, and counts as done only when both the state and the grade value are confirmed; the grade value is read with `mod_assign_get_grades` (R1); `libs/moodle_ws` enforces the write rules in `write_draft_grade`, the only grade-write path (see the `libs/moodle_ws` section below); only approved drafts are written | B4, C-09 |
| B4 lab checks are recorded in decision 0019: fifteen pass, check 5 is partly covered, and check 18 is closed; Moodle 4.5 is out of scope. A manual transport read run and report-file download are also recorded in the library README. The full grading fetch flow has not been verified end to end against the lab. | B4, App-C 1 |

B4 is frozen following the accepted Moodle 5.3 lab run (decision 0018; PR #251). For FR-G-01, remaining live verification is a complete grading fetch against the lab, including the persisted worker path (done on the lab on 28 Dec 2026, section "FR-G-01 on the Moodle 5.3 lab, full fetch, 28 December 2026"). The checked-in assignment and submission tests use fictional response shapes, not captured lab responses. The direct HTTP reads (7 Dec) and report-file download (8 Dec) are recorded in `libs/moodle_ws/README.md` and decision 0019.

## `libs/moodle_ws` client and transport, FR-G-01 / FR-G-06 support

Files: `libs/moodle_ws/`. The library has no requirement ID of its own (design Q7, Q43, open), so no
row in the table above maps to it. It provides the HTTP transport, typed Moodle course/assignment/submission
reads, safe file download and guarded grade-write support. These support FR-G-01 and FR-G-06; the grading
module composes the read operations in its fetch command and worker. The direct read path and report-file
download were exercised manually against Moodle 5.3; the complete grading fetch flow was not.

| Rule | Source | Test |
|---|---|---|
| The token is sent only in the POST body; no redirect, no environment proxy; per-operation timeout, overall read deadline, size limit; Moodle error answers fail closed (on the 5.3 lab only `invalidtoken` was observed; the other codes are NOT VERIFIED) | SEC-03, R11 | `test_http_transport.py` |
| A whole draft-grade write goes over HTTP only after the state and R16 reads, then is read back (writes were switched off until R16 to R18 were enforced) | B4 R1, R16; C-09 | `test_http_transport.py`: `test_a_draft_grade_write_goes_over_http_after_the_checks` |
| Only allow-listed functions are sent; the list comes from the contract example | B4 §2a, guide on Q1 | `test_allowlist.py` |
| A grade write sends `readyforrelease`, never `released` | B4 §3, C-09 | `test_client.py` |
| One token per site, from the environment only | B4 §1, Q24, SEC-03, C-06 | `test_config.py` |
| Site addresses must be https, so a token never travels unencrypted; plain http only through the lab-only setting `MOODLE_WS_UNSAFE_ALLOW_PLAIN_HTTP_LAB_ONLY=true` (exact value), on `load_site` and on settings built by hand; the setting never makes a bad address valid | B4 §1, SEC-03 (guide, #150, 22 Nov) | `test_config.py`: `test_a_plain_http_address_is_refused_and_not_repeated`, `test_the_lab_only_setting_must_be_exactly_true`, `test_settings_built_by_hand_refuse_plain_http_too`, `test_the_lab_setting_never_makes_a_bad_address_valid` |
| The same token for both sites is refused from either side, trimmed, naming the two variables and never the value; an unset or placeholder other token is no clash | B4 §1, design 4.1 (guide, #150, 22 Nov) | `test_config.py`: `test_the_same_token_for_both_sites_is_refused_from_either_side`, `test_the_same_token_after_trimming_is_still_the_same`, `test_an_unset_other_token_is_not_a_clash` |
| Tokens and full URLs stay out of logs and errors | SEC-03, OPS-04, design §4.1 | `test_redaction.py` |
| One error family with stable codes | Design §4.1, §10.2 (library documentation, Q37) | `test_errors.py` |
| A function that is not in the allow-list is refused with a fixed message that does not repeat it; matching is exact; every listed function resolves on both versions; a replacement name applies only to its own version | B4 §2a, guide on Q1 | `test_an_unlisted_function_is_refused_and_the_message_repeats_nothing`, `test_every_listed_function_resolves_to_itself_on_both_versions`, `test_matching_is_exact`, `test_a_replacement_name_is_returned_only_for_its_own_version` |
| `mod_assign_set_user_flags` is refused: by the contract allow-list, and by name even if an allow-list lists it | Guide's B4 findings, PR #64 | `test_client.py`: `test_set_user_flags_is_refused_by_the_contract_allow_list`, `test_set_user_flags_is_refused_even_if_an_allow_list_lists_it` |
| No direct grade write: `call()` refuses `mod_assign_save_grade` after its guards, and so does the client's internal send; the receipt path is removed (guide on PR #76: close the bypass in code); the transport is called in two places only: that internal send and `write_draft_grade`, whose single-use sender is created inside the call; the internal send cannot stand in for it; the sender works once, also when the send fails, and runs the draft rule again; no module outside the library uses the client's internals | B4 §3, §3a | `test_grade_guards.py` |
| R2: `attemptnumber` is explicit (a whole number from 0, never `-1`) on every grade-write path | B4 §3a | `test_grade_guards.py`: `test_r2_*` |
| R15: `applytoall` and `addattempt` are always `0`; any other value, a bool or a missing value is refused before anything is sent, on every grade-write path | B4 §3a (guide, PR #64, 2026-11-16) | `test_grade_guards.py`: `test_r15_applytoall_other_than_zero_is_refused_before_sending`, `test_r15_addattempt_other_than_zero_is_refused_before_sending` |
| R9: a grade is a plain non-negative number, parsed exactly (no exponent, `NaN`, whitespace or bool); the range check accepts 0 to the maximum | B4 §3a | `test_grade_guards.py`: `test_r9_*` |
| §3b and R2: the stored grade counts only for exactly one entry and one row, the same explicit attempt and an exact numeric match, with no warning | B4 §3a, §3b | `test_outcomes.py`: `test_r2_*`, `test_3b_*` |
| Only an unlocked marking-workflow state may be written over; locked, marking workflow off and unknown states are refused | B4 §3a R3, R12, R13; PRD B4 draft rule | `test_outcomes.py`: `test_only_an_unlocked_marking_workflow_state_may_be_written_over`, `test_the_state_sets_do_not_overlap` |
| R6: a missing or malformed `lastattempt` gives no state | B4 §3a | `test_outcomes.py`: `test_r6_*` |
| R5, R10, R11: separate outcomes, only `VERIFIED` is success; a lost answer tells the mentor to decide or confirm | B4 §3a | `test_outcomes.py`: `test_r5_*`, `test_r10_*`, `test_r11_*` |
| Every grade write goes through `write_draft_grade`: a direct call never writes over a locked learner or with marking workflow off | B4 §3, §3a | `test_grade_write.py`: `test_a_direct_call_*` |
| R1: the merged contract lists `mod_assign_get_grades`; the read-back asks for the one assignment written; the state alone is never enough | B4 §3a, §3b | `test_grade_write.py`: `test_r1_*` |
| R2: `write_draft_grade` refuses `-1` before reading anything | B4 §3a | `test_grade_write.py`: `test_r2_*` |
| R3: `readyforrelease` / `released` refused before sending; a lock after the check is caught on 5.3; a state that ends `released` after the write is `NOT_VERIFIED` on both; on 4.5 a normal write is verified and the race to `readyforrelease` is not detected (accepted limitation, guide on PR #80) (source fake) | B4 §3a | `test_grade_write.py`: `test_r3_*` |
| The final read-back is `NOT_VERIFIED` when the `mod_assign_get_grades` answer has a warning, no `warnings` field, or `warnings: null` (source fake, both versions) | B4 §3b | `test_grade_write.py`: `test_a_final_read_back_with_a_warning_or_no_warnings_list_is_not_verified` |
| Marking workflow off and unknown states send nothing; each unlocked state is written (proposed, fail closed, B4 §6) | PRD B4 draft rule; B4 §6 | `test_grade_write.py`: `test_marking_workflow_off_*`, `test_an_unknown_state_*`, `test_each_unlocked_*` |
| R6: no readable state before the write sends nothing; a state hidden after it is not verified | B4 §3a | `test_grade_write.py`: `test_r6_*` |
| R8: a failed read-back is `NOT_VERIFIED` and the write is sent once | B4 §3a | `test_grade_write.py`: `test_r8_*` |
| R9: out-of-range refused before sending; a silently ignored grade is caught by the read-back | B4 §3a | `test_grade_write.py`: `test_r9_*` |
| R10: an access failure is its own outcome; one learner failing does not stop the next | B4 §3a | `test_grade_write.py`: `test_r10_*` |
| R11: a lost or garbled answer is read back once, never rewritten; a match needs the mentor's confirmation (proposed, fail closed) | B4 §3a | `test_grade_write.py`: `test_r11_*` |
| The parameters are read once, so the checks and the write see the same values | B4 §3a | `test_grade_write.py`: `test_write_draft_grade_reads_the_parameters_once` |

R4 and R7 (capabilities kept out, `reviewgrades` on both versions) have no library code; they are
tested in the contract. The 4.5 / 5.3 behaviour in `tests/source_fake.py` is read from the Moodle source,
not recorded: lab checks 4 and 12 to 16 are open.

Not covered: these automated grade-write tests run against a scripted fake transport. Separately,
`libs/moodle_ws/README.md` records one manual 5.3 draft-grade write and direct reads. The remaining
FR-G-01 lab gap was the full grading fetch workflow (closed on the lab on 28 Dec 2026, see the section "FR-G-01 on the Moodle 5.3 lab, full fetch, 28 December 2026"); automated responses are fictional rather than
captured lab fixtures.

## B7 H5P practice output contract (v1), Release 0 foundation

Files: `contracts/h5p-practice.v1.md` (normative text), `contracts/h5p-practice.v1.schema.json`,
`contracts/examples/h5p-practice.v1/content-types.json` (the B7 example), the B1 example package
`contracts/examples/course-package.v1/h5p-practice.yaml` with its bodies in
`contracts/examples/course-package.v1/h5p-practice/` (no `.h5p` file), the `file` field in
`contracts/course-package.v1.schema.json`, the decision record
`docs/decisions/0008-h5p-content-types.md` (the lab check, PRD App-C item 5), and the tests
`test_h5p_practice_v1.py` and `test_course_package_v1.py` in `libs/contracts/tests/`. B7 has no
requirement ID of its own in the
PRD (it is a contract, PRD B.0). It is used by FR-S-12 and FR-V-14 (Release 5, stretch) and by
FR-C-03 CK-11 (Release 1). No row in the table at the top maps to it.

**Status: complete for Release 0, no open decision left.** The H5P library versions were verified in
the lab on 2026-11-11 (the guide's lab check; PRD App-C item 5) and are pinned in the B7 schema. The
last three open decisions were settled on Issue #186 (2026-11-26; B7 decisions 8 to 10, and 11 for several checkpoints of one video): the two
placement rules by the guide, and the cue `ref` kinds by the B6 cue schema. The approval is an
affected owner's under PRD B.0 rule 3, on the `/contract-change` pull request. The B1 section
above is on main; the B1 `file` field added with B7 is covered in the first table below.

### Enforced by the B1 schema; tests in `test_course_package_v1.py`

| Rule | PRD | Test(s) |
|---|---|---|
| An `h5p` activity must have `graded: false` and `file` | B7, Issue #44 answer 2 | `test_missing_required_field_is_rejected`, `test_wrong_type_or_value_is_rejected`, `test_h5p_missing_field_is_named_and_only_that_field` |
| `file` is a relative path ending in lowercase `.h5p`; URLs, absolute paths, `..`, backslashes, other or upper-case extensions and an empty name are rejected | B7, C-08 | `test_h5p_file_that_is_not_a_relative_h5p_path_is_rejected` |
| `file` is not checked on other activity types (it is an unknown field there) | Issue #44 answer 2 | `test_valid_variation_is_accepted` |
| An `h5p` activity cannot take a protected idnumber | B1.4 | `test_h5p_with_a_protected_idnumber_is_rejected` |

### Enforced by the B7 schema; tests in `test_h5p_practice_v1.py`

Rows that say "example only" check the example package, not packages in general.

| Rule | PRD | Test(s) |
|---|---|---|
| The content-type schema is valid and its example validates; bad lists are rejected: invented names, other capitals, the old PRD phrase or a machine name as a name, a name listed twice, a missing name, `machine_name` or `version`, a wrong or lower-case machine name, a wrong version, a `v` prefix, a version that is a number, the Drag the Words and Drag and Drop versions or libraries swapped, a wrong schema name, an empty list. Each of the five types alone is valid, and unknown fields are accepted | B.0 rule 1, B7 | `test_schema_is_valid_and_example_validates`, `test_invalid_content_type_list_is_rejected` (22 cases), `test_a_list_with_one_pinned_type_is_valid`, `test_missing_root_field_is_rejected`, `test_unknown_fields_are_accepted` |
| The schema allows exactly the five names, requires `name`, `machine_name` and `version`, and pins each name to the library and exact version of the guide's lab check (written out in the test as `PINNED`); the names are words PRD B7 uses; the example lists exactly the five pinned entries; the contract text says interactive video is for lab demonstrations only (a rule of the text, not a schema field) | B7, App-C item 5 | `test_schema_pins_exactly_the_guides_table`, `test_example_lists_exactly_the_pinned_entries` |
| The contract text table and the decision record hold the same five pairs as the test, so a swapped version in any of the four places fails; the text, the schema and this file point to the decision record | App-C item 5 | `test_contract_text_and_decision_record_agree_with_the_pins`, `test_text_schema_and_traceability_point_to_the_decision_record` |
| The schema and example define no key `cue`, `cues` or `ref` (cues belong to B6), and the text says B7 defines no second format | B6.2 | `test_no_cue_key_is_defined_and_cues_are_left_to_b6` |
| The text no longer marks a content type "to verify in the lab" and has no OPEN DECISION, PROVISIONAL block or draft status left; it states the practice run after the guide Page, the video checkpoint placement (Issue #186, 2026-11-26) and the run of several checkpoints for one video (decision 11, confirmed by the guide on Issue #186) as rules for Studio and the pipeline, not validation errors, and points to the B6 cue schema, which exists; it says each practice item uses one type, that ordering is done with Drag and Drop, that a later type is an optional entry and that a version change needs a `/contract-change`, and says practice is optional and never graded | B7 | `test_text_pins_the_types_and_has_no_open_decision_left` |
| `file` is defined in the `h5p` branch of the B1 schema only | Issue #44 answer 2 | `test_file_is_defined_in_the_h5p_branch_only` |
| Example only: the package validates against B1; its week has one Page and one Assignment; its ordinary practice items are ungraded, name a lowercase `.h5p` path that does not exist, and form one run right after the guide Page | B1, B7 | `test_example_package_validates_against_b1`, `test_example_week_is_standard_with_an_optional_practice_item` |
| Example layout for the shared example validator (PR #68): the B7 folder `examples/h5p-practice.v1/` holds only valid B7 documents, and the example B1 package is a top-level file in `examples/course-package.v1/` with its bodies in a subfolder, so the B1 example is untouched | B.0 rule 1, EXT-09 | `test_b7_example_folder_holds_only_b7_documents`, `test_example_package_sits_in_the_b1_example_folder` |
| No `.h5p` file exists anywhere in the repository | Issue #44 answer 7 | `test_no_h5p_file_is_kept_in_the_repository` |

### Documented but not automatically enforced

| Rule | PRD | Where the PRD places it |
|---|---|---|
| Practice items form one run right after the week's guide Page, and a week has one Page and one Assignment, in a package in general | B7 (decisions 3 and 8), B1.2 rule 1 | A rule for Course Studio and the video pipeline, not a validation error (guide, Issue #186); B1.2 rule 1 is itself not enforced yet |
| A video checkpoint goes directly after the Page that embeds the lesson video, after the practice run if that Page is the guide Page | B7 (decision 9) | A rule for Course Studio and the video pipeline, not a validation error: nothing can tell which Page embeds a video (guide, Issue #186) |
| Several checkpoints for one video form one run directly after the Page that embeds the video, in chapter order (the order of `activities`), with nothing between them; on the guide Page, after the practice run | B7 section 4, decision 11 (raised in Nagashree's review of #250; confirmed by the guide on Issue #186, 2026-11-26) | A rule for Course Studio and the video pipeline, not a validation error. The text is checked by `test_text_pins_the_types_and_has_no_open_decision_left` |
| A practice (H5P) activity has no grade item | B7 | CK-11 (FR-C-03, Release 1), on the course model (B2) |
| Media referenced by a full fixed URL instead of a relative path | C-08 | CK-12 (FR-C-03, Release 1); built, see "Shared media extractor and CK-12" |
| The file named by `file` exists, is valid, and uses one of the pinned libraries at its pinned version | B7 | Held rule `h5p_files_not_checked`, listed in every report; no check exists (`test_h5p_files_are_listed_as_not_checked_and_never_looked_for`) |
| Interactive video only in lab demonstrations | B7 | A rule of the contract text, named in the same held rule; no check exists |
| AI-drafted items are approved by a mentor before they reach learners | C-09, FR-S-12 | A process rule of Studio, not a data rule |
| `cues.json` entries are valid | B6.2, FR-V-14 | The B6 cue schema `contracts/cues.v1.schema.json` and its tests (Student 4); a practice-item cue is `type: "h5p"` with `ref` = the item's `idnumber` (B7 section 6). That the `ref` names an activity in the course is not checked by the schema (see the B6 rows) |

### Open decisions and not mapped

Closed by the guide's lab check of 2026-11-11 (App-C item 5; `docs/decisions/0008-h5p-content-types.md`):
the H5P library versions, and whether "drag-the-words or drag-and-drop / ordering" is one type (it is
two entries). Closed on Issue #186 (2026-11-26): the `ref` kinds and the cue fields (the B6 cue
schema), several practice items in one week and video checkpoint placement (the guide, B7 decisions
8 and 9). No data field marks interactive video as lab-only in v1; a later release can add one as
an optional field. Nothing is open. Not mapped: a
row, demo step and Bloom level for FR-S-12 and FR-V-14, because the PRD does not say schema tests
count towards them. This pull request adds M2 to the B7 "Used by" row in PRD B.0 (guide, Issue #44).

## B8.1 template course backup (test data), Release 0 foundation

Files: `testdata/b8-1-template-course/README.md` (the requirements, the proposals and the open
decisions, and a plain list of the expected protected items for the checker); the B8.1 entry in
`testdata/README.md`. B8.1 is a test data set (PRD §B8, B1.4) and has no requirement ID of its own,
so no row in the table at the top maps to it. The `.mbz` was built on 2026-11-23 and rebuilt and tested on 2026-11-24 (results in
the B8.1 README §8 and in decision 0009; no automated test reads the `.mbz`, since it is not committed). The badge image and the download
script exist and are tested (the two rows below that name tests).

| What is documented | PRD | Test(s) |
|---|---|---|
| The template course backup holds the four protected items: the final project assignment (`final-project`), the course feedback activity (`course-feedback`), the course completion criteria and the course badge. The idnumbers are the PRD defaults and are configurable. The protected section number (3) is owner-confirmed (#61 A2, 2026-11-16) and stays configurable | B8.1, B1.4 | None (the `.mbz` is not committed); checked by hand on 2026-11-23, results in decision 0009 |
| A plain list of the expected protected items (idnumber, type, section, count) for the checker, which builds its model from the `.mbz` | B8.1, B1.4 | None yet |
| The course badge image is a plain square PNG made by the project (`make_badge.py`, standard library only, Apache-2.0), kept with its source in the B8.1 folder; `--check` confirms the committed `badge.png` matches the script (Owner, Issue #55, 2026-11-18, P9b) | B8.1, C-11 | `test_committed_badge_matches_its_generator`, `test_badge_is_a_square_rgb_png`, `test_badge_check_catches_another_image` (negative control), `test_badge_dry_run_writes_nothing`, `test_badge_writes_a_file_that_passes_check` |
| The download script `download.py` verifies the SHA-256; `--check` (read-only) and `--dry-run` write nothing; during a download, a failed SHA-256 verification, a failed download or Ctrl+C removes the `.part` file; it refuses to run until a SHA-256 is recorded; tag `testdata-b8-1-v1`, a rebuild gets a new tag (Owner, Issue #55, 2026-11-18, P24, P33) | B8.1, root `CLAUDE.md` rule 9 | `test_no_recorded_sha_refuses_and_writes_nothing`, `test_recorded_sha_is_a_sha256_hex_string`, `test_download_verifies_and_keeps_no_partial_file`, `test_wrong_sha_removes_the_partial_file`, `test_failed_download_removes_the_partial_file`, `test_ctrl_c_removes_the_partial_file`, `test_partial_downloads_are_gitignored`, `test_check_reports_a_changed_or_missing_file`, `test_dry_run_writes_nothing`, `test_release_names_follow_the_guides_rule` (all in `libs/contracts/tests/test_b8_1_files.py`) |
| A sections-only backup is merged into the template and the protected items stay unchanged. The intended comparison writes down the same table for each protected item before and after the merge, with the fields type, name, idnumber, section number, points, completion setting and visibility, and the two tables must be equal (Owner, Issue #55, 2026-11-12); no automated check implements this; it was done by hand on 2026-11-23 (the Release 0 backup procedure is in the B8.1 README §7) | B1.4, C1.7, App-C item 2 | None (done by hand and recorded): run on 2026-11-23, BEFORE and AFTER equal in every cell, PASS; results in decision 0009 and the B8.1 README §8 |
| Moodle 5.3 is the owner-confirmed build and test version for Release 0 (Issue #55, 2026-11-14 reply, which replaces the 2026-11-12 decision to build on 4.5). Every restore and the sections-only merge are tested on 5.3 only, recording the Moodle version, the date and the outcome of each restore; the `.mbz` is labelled "built on Moodle 5.3". The owner reports that Moodle documents that a backup restores into the same or a newer version only, so the 5.3 template is expected not to restore on 4.5 (the owner's report: not verified here, and the PRD does not state it). Moodle 4.5 is **not tested; waived for Release 0 (B8.1 only; see [0009](decisions/0009-b8-1-template-course.md) and the [register](decisions/README.md))**, not recorded as passed; if PRD C-03 later needs the template on 4.5, it is rebuilt once on 4.5 | C-03 | None yet: not verified; needs Moodle lab testing on 5.3. Moodle 4.5: not tested; waived for Release 0 (B8.1 only; see [0009](decisions/0009-b8-1-template-course.md) and the [register](decisions/README.md)) |
| Deviation - C-03: the B8.1 template is built and tested on Moodle 5.3 only; 4.5 not tested, waived for Release 0 (B8.1 only; see [0009](decisions/0009-b8-1-template-course.md) and the [register](decisions/README.md)). The B8.2 restore and merge tests have their own decision, made by the guide on 2026-11-16 (A5 on PR #61, recorded there with B8.2, not here); C-03 still applies to the harness (FR-C-08) | C-03 | None (a recorded deviation, not a test) |

### Not covered here

These are pending and are not claimed by this change:

- **The release asset (tag `testdata-b8-1-v1`) is checked by hand, not in CI.** It was published on 2026-11-24
  after the rebuild (one asset, 12,612 bytes), and `download.py` and `download.py --check` were run once from
  `main` at `5488521` (both OK with the recorded SHA-256; decision 0009, "Release"). No CI job downloads it.
- **The results are recorded, but only partly checked by a machine.** Nothing reads the `.mbz` in an automated
  test (it is not committed). The checks of 2026-11-23 and 2026-11-24 were done by hand: the archive was opened and read, and
  the BEFORE and AFTER tables were written from Moodle's own screens by the operator. The administrator-screen
  checks (completion tracking, badges and course badges on) were read on 2026-11-24 and are recorded in decision 0009.
- **Moodle 4.5 is not tested; waived for Release 0 (B8.1 only; see [0009](decisions/0009-b8-1-template-course.md) and the [register](decisions/README.md))**
  and is not claimed as passed.
- **Clean-up is recorded, not verified by a machine.** Test courses 8 to 13 and the six 2026-11-23 backup files
  were deleted on 2026-11-24 (the template, course 7, stays); the recycle bin showed no retention period
  (decision 0009, "Test courses"). Exact times were not written down.

## B8.2 sample course (test data), Release 0 foundation

Files: `testdata/b8-2-sample-course/` (`package/course.yaml` in `full` mode, eight Markdown bodies
under `package/weeks/`, and a `README.md` with the expected structure and open decisions); its
test `libs/contracts/tests/test_b8_2_dataset.py`; the entry in `testdata/README.md`; the decision record
`docs/decisions/0010-b8-2-sample-course.md`. B8.2 is a test data set (PRD §B8) with no requirement ID of its
own, so no row in the table at the top maps to it.

The dataset test checks this one package only. The rules the shared validator lists as "not checked" are
checked here for B8.2 alone, with test-local helpers: that does not enforce them for any other package, and
it is not CK-03, CK-09 or any other checker rule.

| What is checked | PRD | Test(s) |
|---|---|---|
| The package passes the shared validator (schema, idnumbers unique and not protected, body files exist) | B1.1, B1.2 rule 6 (first half), B1.4 | `test_the_shared_validator_accepts_the_package` |
| `full` mode, `total_points: 100`; four week sections numbered 4 to 7 (after the B8.1 template's sections 1 to 3; Owner, Issue #55, 2026-11-12) with idnumbers `wk-01` … `wk-04` (kept until the B1 section-idnumber change of Issue #65 is implemented) | B8, B1.1 | `test_course_is_full_mode_with_a_total_of_100` (100 for this package; the merged course's 200 is declared in the README, A6, and no test here uses it), `test_there_are_four_week_sections_numbered_4_to_7` |
| Twelve unique idnumbers following the week pattern; no default protected idnumber, no protected item and no `.mbz` in the dataset | B1.2 rule 6, B1.4 | `test_idnumbers_are_the_week_pattern_and_never_protected`, `test_no_protected_item_and_no_backup_file_is_in_the_dataset` |
| The bodies hold no links (a dataset choice so that no third-party material is pulled in; not a PRD rule) | n/a (supports C-07) | `test_bodies_hold_no_links` |
| One guide Page then one task Assignment per week | B1.2 rule 1 | `test_week_has_one_guide_page_then_one_task_assignment` (4 cases) |
| Week N unlocks after the week N-1 task, which has `completion: submit`; week 1 is open | B1.2 rule 2 | `test_week_unlocks_when_the_previous_task_is_submitted` (4 cases) |
| Each task is 25 points and the tasks add up to `total_points` | B1.2 rule 3 | `test_each_task_is_worth_25_and_the_tasks_add_up_to_the_total` |
| Each task has one valid marking table: markers, header, a valid Markdown separator row, non-empty Criterion and Full marks cells, row points add up to the assignment's points, `Check` names from C3.5; no `command:` checks are used | B1.3, C3.5 | `test_task_has_a_valid_marking_table` (4 cases), `test_the_sample_does_not_use_command_checks`, `test_the_table_check_catches_the_mistakes_it_exists_for`, `test_the_table_check_rejects_empty_cells_and_a_bad_separator` (8 negative cases), `test_the_table_check_accepts_valid_markdown_separators` (2 positive controls) |
| A task whose table has a `word_count:N` check tells the learner the report needs at least N words (weeks 1 and 4: 150 and 250) | B1.3, C3.5 (`word_count:<min>`) | `test_task_states_the_minimum_word_count` (4 cases), `test_the_word_minimum_check_catches_a_missing_or_wrong_number` (negative control) |
| Each task body explains the submission format confirmed by the guide on PR #61: `Repository:`, `Demo:` and `Report:` labels, `report.md` or `report.txt` as the report, and which part a check reads, said exactly for the checks that week's own marking table has (weeks 2 to 4 claimed checks their tables lack) | Grading design Q6 (`grading.md` §4.3a); written into B1.3 and B1.5 by PR #87 (open) | `test_task_explains_the_confirmed_submission_format` (4 cases) |
| The week sections are numbered after the template's last section (3), and do not collide with the protected section (3; confirmed by the guide on PR #61, 2026-11-16, A2; not a contract value) | B1.4 | `test_week_sections_are_numbered_after_the_templates_last_section`, `test_week_numbers_do_not_collide_with_the_protected_section`, `test_the_numbering_checks_would_catch_the_old_numbering_1_to_4` (negative control) |
| Deviation - C-03: the B8.2 restore and merge tests run on Moodle 5.3 only in Release 0; 4.5 not tested, waived for Release 0 (B8.2 restore and merge tests only; see [0010](decisions/0010-b8-2-sample-course.md) and the [register](decisions/README.md)). Reason: the only template for Release 0 is the 5.3-built one. C-03 returns in Release 1, when the template is rebuilt on 4.5. Scope: B8.2 restore and merge tests only; the B8.1 row and its record (`docs/decisions/0009-b8-1-template-course.md`) are from PR #95, merged | C-03 | None (a recorded deviation, not a test) |
| Temporary Release 0 baseline, hand-built on Moodle 5.3 from the package for the B8.3 variants only (guide, #256, 2026-11-27). On 2026-11-29: the full backup restores (PASS); the sections-only backup merges into a fresh B8.1 restore with the protected items unchanged, one Announcements forum and a total of 200 (PASS); merged backup taken. Three files with SHA-256 in the README §5a, not committed, handed over for `testdata-b8-3-v1`. **v2 (2026-11-30):** the B8.3 owner's review found marking workflow off on the four tasks (PRD B1.2 rule 4, CK-10). It was switched on, and the full and merged backups were taken again (merge into course 20; PASS). The two v2 files replace v1. The guide approved v2 as the temporary clean baseline (#256, 2026-11-30), and it is published in `testdata-b8-3-v1`. CK-10 does not apply to the template's ungraded `tpl-sample-task` (same answer) | B8.2, App-C item 2, A6 | None: a lab record (`testdata/b8-2-sample-course/README.md` §5a, decision 0010) |

### Not covered here

These need Studio, the checker or a Moodle site and are not claimed by this change:

- **PRD C1.7** "B8.2 sample course: package → `.mbz` (full) → restored on fresh 4.5 and 5.3 → M2
  checker reports 0 errors", the sections-only merge into B8.1, and the ≤ 15 min loading time.
  The `.mbz` comes from FR-S-06 and FR-S-07 (Release 2). The temporary hand-built baseline (row above)
  covers the 5.3 restore and merge for B8.3 only; it is not Studio's `.mbz` and not the C1.7 check.
- **PRD C2.7** "no false errors on B8.2": needs the checker (Release 1).
- **B1.2 rules 4 and 5** (marking workflow, completion tracking): not package fields.
- Decided by the guide on PR #61 (2026-11-16): A2 (section 3 protected; weeks are sections 4 to 7), A6 (totals 100 and 200), A7 (CK-07 and CK-08 not applied on the package
  alone, applied on the merged course), A8 (theme, titles, shortname, 25-point split) and A5 (the deviation row above). Still open: A4 (pending the Moodle lab) and how the
  sections-only variant is made in Release 0. The licence (Apache-2.0) and the submission and check formats (A12, A13) were confirmed by the guide on PR #61; the formats
  are written into PRD B1.3 and B1.5 by PR #87, which is open and waits for the guide.
- The section idnumbers `wk-01` … `wk-04` are kept for now. They need updating when the B1
  section-idnumber contract change (Issue #65) is implemented.

## B8.3 planted-error courses (test data), Release 0 foundation, PARTIAL

B8.3 is a test data set (PRD §B8) with no requirement ID of its own. It prepares the measurement for
PRD G-2 and C2.7 (FR-C-03, rules CK-01 to CK-13), which is made in Release 1.

| Item | PRD | Test |
|---|---|---|
| Package variants, each a B8.2 copy with exactly one changed file, valid under B1. Built: CK-02, CK-03, CK-09, CK-12 | B8.3, FR-C-03 | `test_built_variant_changes_exactly_the_declared_file`, `test_built_variant_is_a_valid_b1_package`, `test_ck_02_change_is_the_one_declared`, `test_ck_03_change_is_the_one_declared`, `test_ck_09_change_is_the_one_declared`, `test_ck_12_url_is_in_the_source_file_only` (source text only; the media_refs path is not tested, see §12 item 19) (in `libs/contracts/tests/test_b8_3_planted_errors.py`) |
| `expected-findings.yaml` (**design-owner confirmed**: all 14 mappings approved by Shraddha on 2026-11-26; [approval in PR #148](https://github.com/narenccode/learnops/pull/148#issuecomment-7194780768); confirmation recorded in the YAML and enforced by `test_mapping_is_confirmed_by_design_owner`; CK-08 and CK-12 are `assertable: true` since their fixture and extractor prerequisites were met): one entry per planted error with a valid CK rule, element, severity and reason; every CK-01 to CK-13 has a variant | B8.3, C2.3 | `test_entry_is_complete_and_valid`, `test_every_ck_rule_has_at_least_one_variant`, `test_ids_are_unique`, `test_every_variant_folder_has_an_entry_and_back`, `test_mapping_is_confirmed_by_design_owner`, `test_ck_01_is_not_a_separate_finding_when_another_rule_explains_the_item`, `test_ck_01_fires_on_its_own_when_nothing_explains_the_item`, `test_ck_08_and_ck_12_are_asserted_now_that_their_prerequisites_are_met` |
| B8.2 is unchanged (SHA-256 of every file) and B8.3 holds no secrets or email addresses | B8.2, C-07 | `test_b82_is_unchanged`, `test_no_secrets_or_learner_data` |
| Scripted CK-08 fixture maker (`testdata/b8-3-planted-errors/make_ck08_fixture.py`): discovers activity ids, changes one criterion to an unused id, keeps the activity, adds no idnumber, records SHA-256 before and after, labels the output synthetic; `--dry-run`, `--check`, undo = delete the outputs; refuses unsafe archives and DTD/entity XML; reads `completion.xml` at the archive root and updates its size line in `.ARCHIVE_INDEX`; never overwrites a file and removes a partial output if writing fails. Tested on synthetic backups and, when it has been downloaded, on the released B8.1 backup alone (layout checked 2026-11-28); that does **not** cover the merged B8.2 + B8.1 backup, whether Moodle checks `.ARCHIVE_INDEX` on restore, or CK-07 non-triggering, which stay PENDING (when this maker was added; CK-08 has since been built as a release file, is `assertable: true` and is asserted in `modules/checker/tests/test_planted_errors.py`) | B8.3, C2.3, rules A7-9 | `libs/contracts/tests/test_b8_3_ck08_fixture_maker.py` (35 test cases; 3 of them run only when the released B8.1 backup is downloaded) |
| Scripted CK-06 duplicate-idnumber fixture maker (`testdata/b8-3-planted-errors/make_ck06_duplicate_fixture.py`): Moodle refuses a second activity with an idnumber already in the course (lab probe, 29 Nov 2026), so, under the guide's answer 6 on issue #256, one activity is given the idnumber of another in its `module.xml` (and grade item); both activities stay; sizes of edited files updated in `.ARCHIVE_INDEX`; records SHA-256 before and after, labels the output synthetic; `--dry-run`, `--check`, undo = delete the outputs; reuses the CK-08 tool's archive reader and writer. Tested on synthetic backups; also run on 30 Nov 2026 on the approved temporary B8.2 v2 baseline (one `module.xml`, 906 to 905 bytes, `--check` passes; rebuilt by a peer with the same SHA-256 as the file in the release `testdata-b8-3-v1`); it does not show that no other rule fires (no checker exists yet) | B8.3, C2.3 | `libs/contracts/tests/test_b8_3_ck06_duplicate_fixture_maker.py` |
| Ten `.mbz` variants (CK-01, 04, 05, 06 twice, 07, 08, 10, 11, 13) built on Moodle 5.3 and published as the release `testdata-b8-3-v3` (not in Git; v3 replaces the v1 release's v2 baselines): eight with Moodle's own screens, two synthetic (CK-06 duplicate, CK-08) rebuilt from the v3 baselines on 18 December 2026; each compared with its baseline by idnumber, and the checker reports each planted error (a lab run on 18 December 2026, except CK-07, which needs the B8.1 template model); Moodle behaviour and open questions recorded in [0022](decisions/0022-b8-3-lab-results-moodle-5-3.md) | C-03, B8.3, C2.3 | `test_built_mbz_variant_names_its_release_file_and_says_if_synthetic`, `test_status_matches_input_kind` in `libs/contracts/tests/test_b8_3_planted_errors.py` (they check the YAML entries, not the `.mbz` files); built on Moodle 5.3 only for Release 0 (the guide, issue #112, item 22; see [0014](decisions/0014-b8-3-mbz-variants-moodle-5-3.md) and the [register](decisions/README.md)) |
| D2 demo: `checker check <package> --json` runs the B1 validator on a package; four B1-level planted packages (`missing-body`, `duplicate-id`, `protected-id`, `invalid-mode`, a subset of B8.3) each give exactly one error, listed in `answer.yaml` with `layer: B1`. No CK rule runs; no requirement ID is implemented (interim demo, issue #107) | B8.3, C2.3; OPS-05, C-05 (CLI options) | `libs/contracts/tests/test_b8_3_planted_errors.py` (folders listed as B1 variants) and `scripts/demos/tests/test_demo_d2_course_package_checker.py` (40 tests) |
| The Checker design text agrees with itself and with the decisions it cites (Moodle 5.3 only; CK-02 as an explaining rule, decided by the guide on 29 November 2026 (§12 item 24); the CK-07/CK-08 boundary as the guide accepted it on 29 November 2026 (decision 0003 #4, #9, #18 and #21), with its unsettled points listed in §12 item 25; CK-08 judging only references that are present, with three criterion examples valid against the B2 schema; one `not checked` state with an item in every JSON entry; the B4 boundary), and the CK-08 expected reason keeps `also_expected: []`. Text consistency only: no checker exists. Approval of the design is the guide's decision and no test enforces it | C2.3, C2.7, C-03; FR-C-03, FR-C-04 (design, Release 1) | `test_moodle_5_3_only_no_second_site`, `test_json_example_summary_matches_its_entries`, `test_report_never_says_clean`, `test_ck_02_is_in_every_explained_by_list`, `test_ck_02_is_everywhere_described_as_decided`, `test_ck_07_and_ck_08_boundary_is_written_down`, `test_ck_08_examples_are_the_three_required_cases_and_agree_with_the_rule`, `test_ck_08_examples_are_valid_b2_criteria`, `test_b4_is_not_claimed_to_supply_idnumbers`, `test_ck_08_expected_reason_keeps_also_expected_empty`, `test_ck_02_variant_does_not_claim_an_explained_item`, `test_guide_answers_are_recorded_as_decided_and_the_open_items_stay_open` (in `libs/contracts/tests/test_checker_design_consistency.py`) |
| The checker finds 100 % of the planted errors and nothing on B8.2 | C2.7, G-2 | **Not tested**: the checker does not exist (Release 1). The tests above check the dataset only |

## B8.4 synthetic submissions (PROVISIONAL), Release 0 foundation

Files: `testdata/b8-4-synthetic-submissions/` (manifest, four schemas, 33 submissions),
`libs/contracts/tests/test_b8_4_dataset.py`. B8.4 is a test-data set (PRD B8) with no requirement
ID of its own, so no row in the table above maps to it. It is the dataset for the PRD C3.7
agreement criterion (G-5), which belongs to Release 4 work that does not exist yet.

### Covered by automated tests

| Rule | Source | Test(s) |
|---|---|---|
| Manifest, submission, expected-outcome and reference-grade documents validate against their schemas | Proposed format (set README, O7) | `test_schema_is_a_valid_draft_2020_12_schema`, `test_manifest_is_valid`, `test_submission_and_expected_outcome_are_valid`, `test_reference_grade_files_are_valid` |
| Each submission has a repository, a demo link and a short report, in the online-text form of PRD B1.5 (a report file only when there is no `Report:` section) | PRD B8, B1.5 | `test_submission_and_expected_outcome_are_valid`, `test_the_set_exercises_the_b15_forms_and_failures` |
| The stand-in reader of the online text (B1.5 rules 1 to 7, plain text and editor HTML as Moodle 5.3 sends it) and the B1.3 README heading rule give the expected result of every submission vector (20, four of them HTML) and every valid README vector in `contracts/test-vectors/submission.v1.json`; it refuses editor HTML that B1.5 v1 does not define (an element other than `<p>` and `<br>`, or a character reference) instead of giving it a result, and accepts `<p>` with attributes and both `<br>` forms; it refuses a report file that contains a no-break space (U+00A0 in a report file is not defined in v1) instead of giving it a word count, while online text keeps the decided U+00A0 rule | PRD B1.3, B1.5 | `test_the_stand_in_reader_gives_the_expected_parts_of_every_submission_vector`, `test_the_stand_in_refuses_html_that_b15_does_not_define`, `test_the_stand_in_accepts_p_with_attributes_and_both_br_forms`, `test_the_stand_in_refuses_a_report_file_with_a_no_break_space`, `test_the_stand_in_keeps_the_no_break_space_rule_for_online_text`, `test_the_stand_in_heading_rule_gives_the_expected_result_of_every_readme_vector` |
| The expected-outcome schema rejects `score`, `points`, `total` and `grade` at the document, every criterion and every check, whatever the value | PRD B8 (reference grades only from a mentor) | `test_a_score_field_is_rejected_at_every_level`, `test_a_score_field_is_rejected_whatever_its_value`, `test_a_valid_expected_outcome_is_still_accepted` |
| Every edge-case tag the files can decide agrees with them (README, demo, report length, clone, and the three label tags) | Set README | `test_every_edge_case_tag_agrees_with_the_files` |
| Submission, rubric, course package and marking table link up; points sum; only the six check names | PRD B1.3, C3.5 | `test_ids_are_unique_and_match_folders`, `test_references_resolve`, `test_rubric_sources_exist_and_match_the_course_package` |
| Expected outcomes follow the marking table, carry no scores and agree with the files | Proposed (set README) | `test_expected_outcome_follows_the_marking_table`, `test_expected_check_results_agree_with_the_files` |
| The author's own grades are labelled `author` with `reference_grade: false`, cannot carry a `mentor_ref` or validate as a reference grade, follow the marking table (criteria, score range, total = sum), never give full marks where the expected outcome says a check fails or the criterion is not met, and the eight ungraded submissions are exactly the listed ones | Guide, issue #186; PRD B8.4 (reference grades only from a mentor) | `test_author_grade_files_are_valid_and_labelled`, `test_an_author_grade_cannot_pass_as_a_mentor_grade`, `test_the_ungraded_submissions_are_exactly_the_listed_ones`, `test_a_full_mark_never_contradicts_the_expected_outcome`, `test_the_drift_rule_catches_a_false_full_mark` |
| Reference-grade cross-field rules (criteria match, score range, total = sum) | PRD B8, C3.3 FR-G-03 (sum) | `test_reference_grade_rules_catch_bad_grades` |
| Reference grades from at least one mentor: `mentor-01` (a student acting as mentor, O3) has exactly one valid, blind grade per submission, each following its marking table | PRD B8.4; guide, issue #186 | `test_reference_grade_files_are_valid`, `test_mentor_01_graded_every_submission_once_and_blind` |
| At least 30 submissions, every intended level on each of the four B8.2 tasks, all in the development split (the author wrote them all), no editor-HTML submission | PRD B8.4, B1.5 rule 5, design Q47 | `test_the_set_covers_every_intended_level`, `test_the_set_has_at_least_30_submissions_on_all_four_tasks`, `test_every_submission_is_development_and_none_is_editor_html` |
| No real learner data (fictional hosts only, no email addresses, small text files) | PRD B8, C-07 | `test_no_real_hosts_or_email_addresses`, `test_files_are_small_text` |
| Provisional labelling | Set README | `test_provisional_set_marks_everything_provisional`, `test_tags_agree_with_expected_outcomes` |

### Not met yet, and not tested

- The reference grades are by a student acting as mentor (O3), a recorded deviation from PRD B8.4 and G-5; whether they are a fair judgement is not tested, and a second grader on at least 10 is for Release 4. The guide decides at the Release 0 gate whether B8.4 counts as complete. The sealed test split (Q47) is not written: every submission is by the same author.
- A submission in this set written as editor HTML (the stand-in reads HTML, but only the shared vectors exercise it; adding an HTML case is the set owner's choice), and a reader that is not the stand-in: Module 3's extractor does not exist yet.
- Word-count and heading-matching rules are provisional (Q39). See the open decisions in
  `testdata/b8-4-synthetic-submissions/README.md`.

## B8.5 lecture video test data set, Release 0 foundation

Files: `testdata/b8-5-lecture-videos/` (README, folder `.gitignore`, the five lectures' outlines and
reference transcripts), the B8.5 inventory in `testdata/README.md`, the guide's decision
`docs/decisions/0004-b8-5-lecture-videos.md`, and the validation test
`libs/contracts/tests/test_b8_5_dataset.py`. B8.5 is a test data set (PRD B8), not a functional
requirement, so it has no FR ID and no row in the table at the top. It is the data for PRD G-6
(caption word error rate, Release 3), App-C 7 (the error-rate target from a first baseline run)
and App-C 8 (licence or consent for every B8.5 video).

**Status: COMPLETE.** Five recordings from four speakers are listed in the inventory (2380 s in total; the owner's
`ffprobe` durations, hashes and file names, not re-verified by the reviewers), each with an outline and a reference
transcript marked `checked`, and each speaker has written a consent line in decision 0004. The tests show that the
committed data is well formed and that the COMPLETE status is true under the written criteria. They do **not** show a word error rate, that the speakers understood the briefing, or that the recordings are the official set: those are the owner's confirmations in the pull request.

### Enforced by the test and covered by automated tests

The checker in `test_b8_5_dataset.py` runs on the real set (two tests, first two rows) and on
synthetic sets built in a temporary folder. Each negative case checks for its exact error
message, so an unrelated error cannot keep it passing.

| Rule | Source | Test(s) |
|---|---|---|
| The committed set has no errors: the ten fixed columns and well-formed rows, at least 5 lectures with unique `lecture-NN` ids, each cell in its documented form, outlines and transcripts that exist, a decision record with the exact consent sentence and a well-formed `## Consent lines` section, and the files Git tracks in the set folder are exactly the permitted paths | B8.5, decision 0004, set README | `test_the_real_set_has_no_errors` |
| The Status is true: both READMEs agree; COMPLETE needs no gap and a real Total line; PENDING needs something still missing and keeps the Total line PENDING; the total is checked against 1800 s once durations are filled in | B8.5 (at least 30 minutes, PRD §B8 as updated in #47), decision 0004 | `test_the_real_status_is_true` |
| A complete set passes and its table parses back unchanged; a PENDING set (also a partly filled one) has no errors | B8.5, decision 0004 | `test_a_complete_set_passes_and_parses_back`, `test_a_pending_set_has_no_errors_but_is_not_complete`, `test_a_partly_filled_pending_set_has_no_errors` |
| At least 5 lectures with unique `lecture-NN` ids; total at least 1800 s; a numeric Total line equals the sum | B8.5 (≥ 5 lectures), decision 0004 (≥ 1800 s) | `test_a_broken_complete_set_fails[four-lectures, below-1800-s, wrong-total-line, duplicate-ids]` |
| The ten fixed columns; every row has exactly as many cells as the header (a `\|` in a value, an extra or a missing cell is an error, never shifted or cut) | set README | `[wrong-columns, pipe-in-a-value, extra-trailing-cell, missing-cell]` |
| Each cell in its documented form: Duration as ASCII whole seconds above 0 (Unicode digits such as `³`, `٣٦٠`, `３６０` are rejected, never a traceback), a bare recording file name (no path or URL), 64 lowercase hex SHA-256, the lecture's own outline path, review `pending` or `checked`; a PENDING value is a gap | set README | `[pending-cell, duration-*, recording-path, recording-url, sha-short, sha-uppercase, wrong-outline-path, review-pending, review-unknown]` |
| Outline and transcript exist; one that is empty or has a line starting with `PENDING` anywhere is a placeholder; a placeholder transcript cannot be `checked`; finished text with no PENDING line passes | set README ("no `PENDING` line") | `[placeholder-*, outline-pending-on-a-later-line, transcript-pending-on-a-later-line, transcript-blank-lines-only, missing-outline]`, `test_completed_text_without_a_pending_line_is_not_a_placeholder` |
| Consent: the decision record exists, states the exact sentence and has a `## Consent lines` section; lines are well formed (name, valid date, exact sentence) and unique; a lecture's Consent cell points to an existing line with the Speaker's name (compared in full, commas included); one line per speaker; every line is used | B8.5 (written consent), App-C 8, decision 0004 | `[no-decision-record, no-consent-section, no-exact-statement, consent-*, one-speaker-two-lines, unused-consent-line]`, `test_a_speaker_name_with_a_comma_is_accepted`, `test_consent_lines_outside_the_section_are_not_counted` |
| The files Git tracks in the set folder are exactly the permitted paths (no recording, audio, draft, nested or unlisted file). Ignored or untracked local files (Thumbs.db, desktop.ini, editor swap and backup files) do not count; a failing or missing `git` is an error, never a clean result | decision 0004 (recordings never in Git), set README | `[audio-wav, audio-mp3, video-mp4, draft-transcript, nested-outline, unlisted-lecture, top-level-note]`, `test_only_the_exact_permitted_paths_are_allowed`, `test_only_files_tracked_by_git_are_inspected`, `test_a_failing_git_command_is_an_error_not_a_clean_set`, `test_missing_git_is_an_error_not_a_clean_set` |
| The Status is true: both READMEs agree; COMPLETE needs no gap and a real Total line; PENDING needs something still missing and keeps the Total line PENDING (a finished set whose Status and Total lines both still say PENDING fails) | set README | `test_a_false_status_fails` (7 cases), `test_a_finished_set_cannot_hide_behind_a_pending_total` |

Names in brackets are cases of `test_a_broken_complete_set_fails`; `*` stands for every case with
that prefix.

### Not verified (by this test or anything else in the repository)

- That a recording exists, that its duration and SHA-256 are right, that the speech is Indian
  English, or that the speaker spoke from the outline (checked by people).
- That a transcript is accurate (Harshitha's check) and which model, if any, drafted it.
- That recordings are stored as agreed, and that speakers were told about the interim storage.
- That a speaker personally wrote their consent line (shown by Git history and review).
- Any use of the set by the video pipeline or the caption error-rate measurement (G-6, App-C 7);
  no Moodle restore, checker, BigBlueButton or Moodle 4.5/5.3 integration is involved or tested.

## B6 lesson manifest contract (v1), Release 0 foundation

Files: `contracts/lesson-manifest.v1.schema.json`, `contracts/examples/lesson-manifest.v1/`
(`single-track.json`, `camera-screen.json`: one top-level file per example),
`libs/contracts/tests/test_lesson_manifest_v1.py`. B6 has no requirement ID of its own in the PRD
(it is a contract, PRD B.0), so no row in the table above maps to it.

FR-V-08 ("Write `lesson.json` (B6.3) last, only when all required files exist", Release 3) is
deliberately not in the table above. The tests below cover only the schema that FR-V-08 and the
C4.7 criterion "`lesson.json` validates against B6.3" will be checked against. FR-V-08 gets its row
in the pull request that implements it.

### Enforced by the JSON Schema and covered by automated tests

Structure only. Test names are in `test_lesson_manifest_v1.py`.

| Rule | PRD | Test(s) |
|---|---|---|
| `schema` equals `learnops.lesson/v1` | B6.3 | `test_missing_required_field_is_rejected`, `test_wrong_type_or_value_is_rejected` |
| Nine root fields required: `schema`, `course_slug`, `lesson_id`, `title`, `duration_s`, `tracks`, `captions`, `transcript`, `chapters`; `slides`, `cues`, `summary`, `source`, `processing` optional | B6.2, B6.3 | `test_schema_requires_exactly_the_nine_root_fields`, `test_missing_required_field_is_rejected`, `test_valid_variation_is_accepted` |
| Exactly one `main` track | B6.2, B6.3 | `test_invalid_track_is_rejected`, `test_example_manifest_is_valid` |
| At least one caption with `lang` exactly `en` (`hi`, `EN` or `en-US` alone is rejected), because B6.2 requires `captions.en.vtt` (guide decision) | B6.2, B6.3 | `test_captions_without_english_are_rejected`, `test_captions_with_english_are_accepted`, `test_valid_variation_is_accepted` |
| Track roles are open lowercase names (slug form); known roles `main`, `main-low`, `camera`, `screen`; others such as `audio` accepted | B6.3 | `test_invalid_track_is_rejected`, `test_added_track_with_known_or_new_lowercase_role_is_accepted`, `test_examples_use_every_known_track_role` |
| A single-track lesson stays valid when `camera` and `screen` tracks are added | C4.7, EXT-03 | `test_single_track_lesson_stays_valid_with_camera_and_screen_added` |
| Every path is relative (`$defs/relative_path`): non-empty; forward slashes only; no whitespace; no `?`, `#` or backslash; no URL scheme or drive letter; not absolute; no empty, `.` or `..` segment; no Unicode control or format character (the complete Unicode 15.0.0 categories Cc and Cf, pinned; private-use, surrogate and unassigned code points accepted; guide decision); no `%` anywhere, so no percent-encoded form however often encoded (`%2e`, `%252e`, `%25%32%65` and so on; guide decision, because the B6.4 `none` signer appends the path to the media base URL and layers may decode it; paths are never decoded). Applied to all eight path fields: the seven file paths (`tracks[].file`, `captions[].file`, `transcript`, `chapters`, `slides`, `cues`, `summary`) are relative to the lesson folder, and `lesson_id` is relative to the course folder (readers build the lesson folder's path from it). Valid and invalid cases come from the shared vectors `contracts/test-vectors/relative-path.v1.json`. The schema defines the rule; `libs/media_paths` (B6.1 folder paths, the B6.4 `relative_path` argument) is to follow the same vectors, tested in its own pull request | B6.1, B6.3, B6.4, C-08, EXT-09 | `test_path_that_is_not_relative_is_rejected`, `test_valid_relative_path_is_accepted`, `test_every_path_field_in_the_schema_is_tested`, `test_path_vectors_cover_every_rule`, `test_path_vectors_have_no_duplicates`, `test_lesson_id_that_is_not_a_relative_path_is_rejected`, `test_lesson_id_that_is_a_lesson_slug_path_is_accepted`; Cc and Cf `test_python_unicode_database_is_the_pinned_version`, `test_unicode_15_0_has_2_cc_and_21_cf_ranges`, `test_schema_rejects_exactly_cc_and_cf_among_all_code_points`, `test_every_cc_and_cf_range_is_rejected_at_its_edges_and_inside`, `test_code_point_next_to_a_cc_or_cf_range_is_accepted`, `test_private_use_surrogate_and_unassigned_are_not_rejected_by_category`, `test_every_path_field_rejects_control_and_format_characters`; percent sign `test_percent_sign_is_rejected_in_every_segment`, `test_every_path_vector_with_a_percent_sign_is_invalid` |
| `course_slug` is lowercase ASCII with hyphens | B6.1 | `test_invalid_course_slug_is_rejected` |
| Unknown fields are accepted | B.0 rule 2, EXT-02 | `test_valid_variation_is_accepted` |
| The manifest is a JSON object (an array, a string, a number or `null` is rejected) | B6.3 | `test_document_that_is_not_an_object_is_rejected` |
| The schema is valid; both examples and the PRD B6.3 example validate | B.0 rule 1 | `test_schema_is_a_valid_draft_2020_12_schema`, `test_example_manifest_is_valid`, `test_prd_example_is_valid` |

Enforced and tested, but chosen in the schema rather than stated as a rule in the PRD (to be
confirmed by the contract reviewers): `source.kind` is required inside `source` but is any non-empty string (the PRD names only
`upload`); `captions` not empty; `height` a positive integer; `duration_s` a non-negative number;
`processing.completed_at` an RFC 3339 timestamp with a time zone; non-empty strings. Tests:
`test_invalid_completed_at_is_rejected` (`completed_at`), `test_missing_required_field_is_rejected`,
`test_invalid_track_is_rejected`, `test_wrong_type_or_value_is_rejected`, `test_valid_variation_is_accepted`.

### Documented but not automatically enforced

| Rule | PRD | Where the PRD places it |
|---|---|---|
| The files the manifest names, and `poster.jpg`, exist in the lesson folder | B6.2 | FR-V-08 (R3) |
| `lesson.json` written last, only when all required files exist | B6.2 | FR-V-08 (R3) |
| `course_slug` and `lesson_id` match the folder's place in the path template | B6.1 | `libs/media_paths` (Release 0, separate pull request) |
| Calendar validity of `processing.completed_at` (for example no 31 February) | — | Only with a `date-time` format checker (`rfc3339-validator`, not installed in CI) |
| Contents of `transcript.en.json` (B5.4 shape) | B5.4, B6.2 | B5 contract (no schema in `contracts/` yet) |
| Shapes of `chapters.json`, `slides.json`, `cues.json` | B6.2 | Their own schemas, see the next section |
| Windows reserved names (such as `CON`, `NUL`, `COM1`) and Unicode normalization in paths: considered, not v1 rules (guide decision) | B6.3 | Not enforced in v1: the store is on Linux or S3 and no consumer compares names; a v2 discussion if a store later needs them |
| A maximum path length | B6.3 | None specified in v1 (guide decision): paths are built from bounded slugs and the store enforces its own limits |

## B3 LTI launch contract (v1), Release 0 foundation

Files: `contracts/lti-launch.v1.md`, `contracts/lti-launch.v1.schema.json`,
`contracts/examples/lti-launch.v1/` (`instructor-mentor.json`, `institution-administrator.json`,
`mentor-minimal-with-unknown-field.json`: valid examples only), the optional-claim vectors
`contracts/test-vectors/lti-launch-optional-claims.v1.json`, and
`libs/contracts/tests/test_lti_launch_v1.py`. Decision record: `docs/decisions/0001-lti-library.md`.
B3 has no requirement ID of its own in the PRD (it is a contract, PRD B.0), so no row in the table
at the top maps to it.

**Tests for this contract (PRD B.0 rule 3).** In Release 0 the shared contract tests listed below
are the tests that cover B3. A consuming module adds its own tests when its code that reads the
contract exists; before that, the shared contract tests cover the change. No placeholder or skipped
module tests exist, and none are planned here.

SEC-01, SEC-02, SEC-06, SEC-09, EXT-07 and FR-X-01 are deliberately not in the table at the top.
Nothing in this contract's tests implements them: the launch validation, session and refusal
behaviour belong to `libs/lti`, which does not exist yet (ADR 0001, Stage 2 not approved). Each gets
its row in the pull request that implements and tests it.

### Enforced by the JSON Schema and covered by automated tests

Structure only. Test names are in `test_lti_launch_v1.py`.

| Rule | Contract section | Test(s) |
|---|---|---|
| The schema is a valid Draft 2020-12 schema with the B3 v1 `$id` | PRD B.0 rule 1 | `test_schema_is_valid_draft_2020_12` |
| Every example validates; the examples folder holds valid examples only (JSON files, none invalid) | PRD B.0 rule 1, §11 | `test_examples_folder_has_the_required_examples`, `test_examples_folder_holds_json_files_only`, `test_every_example_is_valid` |
| Required fields at every depth: `iss`, `sub`, `deployment_id`, `message_type`, `role`, `context`, `context.id`, `resource_link`, `resource_link.id` | §4 | `test_invalid_launch_result_is_rejected_at_the_right_place` (one `missing-…` case each), `test_every_required_field_has_a_missing_case` (fails if a required field has no case), `test_dropping_a_required_field_reports_exactly_that_field` (the one error names the dropped field) |
| `message_type` is `LtiResourceLinkRequest` only | §2, §4 | `test_invalid_launch_result_is_rejected_at_the_right_place` (`wrong-message-type`) |
| `role` is one of the values in the schema's enum (currently `mentor`, `administrator`; the value set is under review, ADR 0001 OI-25) | §4, §5 | `test_both_baseline_roles_are_accepted`, `test_invalid_launch_result_is_rejected_at_the_right_place` (`role-…` cases) |
| `context.id` is a positive integer written as a string in ASCII digits: zero, negative, non-numeric, leading-zero, whitespace-padded, non-ASCII-digit and newline-containing values are rejected; no upper bound | §3.1 | `test_positive_integer_context_ids_are_accepted`, `test_invalid_launch_result_is_rejected_at_the_right_place` (`context-id-…` cases, including the trailing newline), `test_contract_markdown_quotes_the_schema_context_id_pattern` (drift guard: the contract quotes the schema's pattern) |
| Required strings are non-empty strings; `sub` and `context.id` are strings, not numbers | §4 | `test_invalid_launch_result_is_rejected_at_the_right_place` (`empty-…`, `numeric-…`, `…-not-an-object` cases) |
| `name` and `email` may be `null` or absent; an empty string is rejected. `context.title` may be omitted; an empty string and `null` are rejected | §3.2, §4 | `test_optional_fields_may_be_absent_or_null`, `test_name_and_email_are_valid_when_null`, `test_name_and_email_are_valid_when_absent`, `test_context_title_is_valid_when_omitted`, `test_invalid_launch_result_is_rejected_at_the_right_place` (`empty-name`, `empty-email`, `empty-context-title`, `null-context-title`) |
| Unknown fields are accepted | PRD B.0 rule 2, EXT-02 | `test_unknown_fields_are_accepted` |

### Optional-claim rule (§3.2): shared vectors, covered by automated tests

The vectors in `contracts/test-vectors/lti-launch-optional-claims.v1.json` state the rule as data.
The tests check the vectors and the schema side only. **No normaliser exists:** the rule is to run
once, in `libs/lti`, which has not been created and must pass the same vectors when it is added.

| Rule | Contract section | Test(s) |
|---|---|---|
| `name`, `email`: absent, `null`, empty, White_Space-only and non-string values become `null`. `context.title`: the same values are omitted, never `null` | §3.2 | `test_claim_vectors_are_well_formed`, `test_claim_vectors_cover_every_row_of_section_3_2`, `test_claim_vector_agrees_with_section_3_2`, `test_expected_result_for_every_claim_vector_is_schema_valid` (every vector × `name`, `email`, `context.title`) |
| Every other string is preserved unchanged, character for character, including white space before, after and inside | §3.2 | `test_claim_vectors_cover_every_row_of_section_3_2` (padded cases must exist), `test_expected_result_for_every_claim_vector_is_schema_valid` (UTF-8 bytes equal the input) |
| "White_Space-only" is the 25 code points of Unicode 15.0.0 White_Space, not Python's `str.isspace()`: U+001C to U+001F, U+200B, U+FEFF, U+180E and U+2060 are kept | §3.2 | `test_python_unicode_database_is_unicode_15_0`, `test_vectors_file_lists_exactly_unicode_white_space`, `test_white_space_rule_is_not_python_isspace`, `test_each_white_space_character_alone_is_absent`, `test_isspace_only_character_is_preserved`, `test_optional_claim_vectors_file_is_ascii` (the vectors file stays ASCII, so invisible characters are written as `\u` escapes) |
| A non-string value is rejected by the schema, so a result can never carry one | §3.2, §4 | `test_invalid_launch_result_is_rejected_at_the_right_place` (`numeric-name`, `object-name`, `boolean-name`, `boolean-email`, `list-email`, `numeric-email`, `numeric-context-title`, `list-context-title`) |
| The schema alone accepts a White_Space-only string (the gap the normaliser closes) | §3.2 | `test_schema_alone_accepts_a_white_space_only_string` |
| Contract text names the vectors file and the `str.isspace()` distinction (drift guard) | §3.2 | `test_contract_section_3_2_names_the_vectors_file` |

### Role mapping (§5) and identity (§6, §7): rules restated in the shared tests

These tests restate the contract rules and check them, together with the contract and PRD text.
They are not the gateway: `libs/lti` enforces the rules and must pass the same cases when it is
added.

| Rule | Contract section | Test(s) |
|---|---|---|
| §5 lists exactly the four agreed URIs and their outcomes | §5 | `test_contract_section_5_table_matches_the_agreed_role_uris` |
| Unlisted URIs ignored; Administrator over Instructor; Learner counts only when alone; refused when no recognised role remains (OI-22), in any order | §5, PRD A5 | `test_role_resolution_follows_oi_22_in_any_order`, `test_role_cases_cover_every_oi_22_row_and_every_pair_of_recognised_roles`, `test_resolved_roles_are_schema_values_and_refusals_never_are`, `test_contract_and_prd_state_the_oi_22_rule` |
| Exact matching: the short `Instructor`, `TeachingAssistant`, and case, scheme, whitespace and URN look-alikes are unlisted | §5 | `test_instructor_lookalikes_are_unlisted_and_named_nowhere_in_section_5` |
| Session `(iss, sub, context id)` and course-link key `(iss, context id)` (OI-21); issuer compared as received | §6, §7, §7.1 | `test_session_identity_changes_with_each_of_iss_sub_and_context_id`, `test_two_platforms_with_the_same_user_and_course_numbers_do_not_collide`, `test_other_fields_are_not_part_of_the_identity_or_course_link`, `test_course_link_key_has_no_user_part`, `test_issuer_is_compared_as_received_not_normalised`, `test_contract_prd_and_adr_state_the_decided_identity_and_course_link_key` |

### Documented but not automatically enforced

These rules are written in `contracts/lti-launch.v1.md`. No code enforces them today; where a
shared test restates a rule, it is listed above. They belong to `libs/lti` (not yet created). ADR 0001 §12, LTI-01 to LTI-32, lists
*proposed* acceptance tests for the launch boundary: they are not approved (Stage 2 is not
approved), none exists yet, and none is claimed as working.

| Rule | Contract section | Where it belongs |
|---|---|---|
| Signature, the version claim `https://purl.imsglobal.org/spec/lti/claim/version` (exactly `"1.3.0"`), `exp`, `aud`, `azp`, `iss`, `deployment_id`, message type, single-use nonce and state checks | §3, §8, PRD SEC-01 | `libs/lti`. The contract and PRD wording for the version claim (full URI, exactly `"1.3.0"`, validation-only, never in the result) is checked by `test_contract_and_prd_document_lti_version_as_validation_only` |
| `iss` must exactly match a registered platform (no normalisation); an unverified `iss` only locates the candidate configuration for signature verification; B4 is called only through the client bound to the configuration for the registered issuer, with no fallback to another platform's client | §7.1 | `libs/lti` and the B4 client. The B4 owner has confirmed the registered-issuer and client-binding part; the exact-match and untrusted-until-verified wording is B3's. The guide has approved the gateway as a B4 consumer, with the key `(iss, context.id)` (ADR 0001 OI-15); B4's `shared.course_link` columns are not part of that approval and are still to be agreed |
| Role-URI mapping and precedence; ignoring unlisted roles; refusal when no recognised role remains; refusal under EXT-07 | §5, §8, PRD A5, EXT-07 | `libs/lti`; each tool also refuses what it does not accept |
| Running the §3.2 normalisation of `name`, `email` and `context.title`, once, at the boundary. The rule and its vectors are tested above; no code performs it yet | §3.2 | `libs/lti` (not yet created), to be tested against `contracts/test-vectors/lti-launch-optional-claims.v1.json` |
| Session identity `(iss, sub, context id)`, two-hour idle expiry, course-context isolation | §6, §7, PRD SEC-02 | `libs/lti` and each module's authorisation |
| `name` and `email` never written to logs | §10.1, PRD SEC-06 | Every module's logging; no test yet |
| No raw ID token, nonce, state or key material reaches a module | §10 | `libs/lti` |
| LTI library dependency record: PyJWT 2.15.1 and `cryptography` 50.0.2 pinned in `requirements.txt`; CI vulnerability audit covers all three maintained requirements manifests | ADR 0001 Appendix B V1 to V3, OI-26, PRD C-11, SEC-08 | Partly implemented. PR #227 pins both runtime packages and configures `pip-audit` for `requirements.txt`, `requirements-dev.txt` and `requirements-video-demo.txt`; the updated CI checks passed on PR head `5fb2fb8` (26 Nov 2026). Condition 1 remains open: the clean Python 3.12 resolved dependency tree and complete licence verification are outstanding, as is the PyJWT version-floor decision. See ADR 0001 Appendix C, V2–V3 |

### Requirement text changed by this pull request

Wording only. These changes carry no new tests, because no code implements the requirements yet.

| Text | Change | Tests |
|---|---|---|
| PRD A5, rules paragraph | Role URIs not listed in B3 are ignored; a launch is refused only if no recognised role remains | None yet (`libs/lti`) |
| PRD B3 table | Claims split into inspected by the gateway and exposed to modules; `iss` added; session bound to `(iss, sub, context id)`; `shared.course_link` keyed by `iss` plus context id | The structure is covered by the schema tests above; the rest belongs to `libs/lti` |
| PRD EXT-07, FR-X-01, A5 player row | Learner wording is under review (ADR 0001 OI-25); see those PRD rows and the ADR for the current state | None (not implemented) |
| PRD B.0 rule 3 | One sentence added: a consuming module adds its tests when its code that reads the contract exists; before that, the shared contract tests cover the change | Not applicable (process rule) |

## B5 model and speech interface contract (v1), Release 0 foundation

Files: `contracts/model-interface.v1.schema.json`, `contracts/examples/model-interface.v1.*.json`
(flat, one file per case), `libs/contracts/tests/test_model_interface_v1.py`. Guide decisions: `docs/decisions/0001-b5-model-interface-v1.md`.

FR-M-01 ("Shared model interface library (B5.1–B5.3)", R3) and FR-M-02 ("Speech interface library
(B5.4)", R3) are deliberately not in the table above. This work covers the data shapes and two
rules the libraries must follow. It does not implement FR-M-01 or FR-M-02, which still need the
`model.run` call, the providers themselves, one retry, versioned prompts, logging, and
`speech.transcribe`. FR-M-01 and FR-M-02 get their rows in the pull request that completes them.

### Enforced by the JSON Schema and covered by automated tests

Structure only. Test names are in `test_model_interface_v1.py`.

| Rule | PRD | Test(s) |
|---|---|---|
| The schema says B5 v1 is frozen and that changes go through `/contract-change` | PRD B.0 rules 2 and 3, decision 0023 | `test_frozen_label` |
| `result.meta` has provider, model, input and output tokens, `latency_ms`, `cost_estimate`, `prompt_version` | B5.1, B5.3 | `test_missing_required_field_is_rejected`, `test_wrong_type_or_value_is_rejected` |
| `provider` is `local`, `hosted` or `fake` (meta and transcript meta) | B5.2, B5.4 | `test_wrong_type_or_value_is_rejected`, `test_wrong_type_or_value_is_rejected`, `test_examples_cover_every_provider` |
| Token counts and `cost_estimate` are required but may be `null` (not reported) | B5.1, B5.4 | `test_missing_required_field_is_rejected`, `test_valid_variation_is_accepted`, `test_valid_variation_is_accepted`, `test_examples_show_known_and_unknown_usage`, `test_transcript_examples_show_known_and_unknown_cost` |
| Examples follow the cost rule: local reports `0.0`, unknown usage and cost are `null` | B5.1 | `test_examples_follow_the_cost_rule` |
| A transcript has `segments` (start, end, text, words) and `meta`; each word has start, end, word | B5.4 | `test_missing_required_field_is_rejected`, `test_wrong_type_or_value_is_rejected` |
| `transcript.meta` has provider, model, `duration_s`, `latency_ms`, `cost_estimate` | B5.4 | same two tests |
| A document is either a meta record or a transcript, never neither and never both (no discriminator field) | B5 | `test_document_that_is_neither_kind_is_rejected`, `test_document_that_is_both_kinds_is_rejected` |
| `segments: []`, `words: []` and empty segment `text` are valid, and examples show each | B5.4 | `test_valid_variation_is_accepted`, `test_transcript_examples_cover_the_empty_cases` |
| An example shows times after a chunk boundary, counted from the start of the original audio | B5.4 | `test_chunked_example_keeps_times_from_the_start_of_the_audio` |
| Unknown fields are accepted (including the Q38 names and `language`, which are not part of v1) | B.0 rule 2, EXT-02 | `test_valid_variation_is_accepted`, `test_valid_variation_is_accepted` |
| By the guide's decision (15 Nov), not a rule: segments and words may arrive out of time order and a consumer sorts by `start` (PRD B5.4); no rule on times past `duration_s`, and a reader must not fail on one | B5.4, decision 0001 (10, 11) | `test_segments_out_of_time_order_pass_the_schema`, `test_a_segment_past_duration_s_passes_the_schema` |
| A segment's and a word's `end` is not below its `start` (decision 9): **not a schema rule**; the check is `time_errors` in `libs/model_interface/transcript.py`, called by `speech.py` (PR #35 was closed and replaced by the staged pull requests, merged 22 Nov) | B5.4, decision 0001 (5, 9) | `test_segment_ending_before_it_starts_passes_the_schema`, `test_a_word_ending_before_it_starts_passes_the_schema` (the schema does not enforce it); enforced by `test_segment_ending_before_it_starts_is_rejected` and `test_word_ending_before_it_starts_is_rejected` in `libs/model_interface/tests/test_transcript.py` |
| The schema is valid, and every example validates against the whole schema and its definition | B.0 rule 1 | `test_schema_is_a_valid_draft_2020_12_schema`, `test_example_is_valid_against_the_whole_schema`, `test_example_is_valid_against_its_definition`, `test_every_example_file_is_listed` |

Chosen in the schema rather than stated in the PRD: token counts and `latency_ms` are non-negative
integers; seconds and `cost_estimate` are non-negative numbers; `model`, `prompt_version` and `word`
are non-empty strings; `prompt_version` has no set format.

### Enforced by library code and covered by automated tests

JSON Schema cannot express these; `test_segment_ending_before_it_starts_passes_the_schema` shows
the schema alone does not catch the first one.

| Rule | PRD | Code | Test(s) |
|---|---|---|---|
| Every segment's `end` is at least its `start` | B5.4 | `libs/model_interface/transcript.py` | `test_transcript.py`: `test_segment_ending_before_it_starts_is_rejected`, `test_every_bad_segment_is_reported`, `test_end_left_relative_to_its_chunk_is_rejected`, `test_zero_length_segment_is_valid`, `test_every_transcript_example_has_valid_segment_times` |
| Every word's `end` is at least its `start`, the same rule as a segment (guide's decision 9, 15 Nov); `time_errors` returns the segment errors, then the word errors | B5.4, decision 0001 (9) | `libs/model_interface/transcript.py` | `test_transcript.py`: `test_word_ending_before_it_starts_is_rejected`, `test_every_bad_word_is_reported`, `test_zero_length_word_is_valid`, `test_a_segment_without_words_has_no_word_errors`, `test_every_transcript_example_has_valid_word_times`, `test_time_errors_reports_segments_then_words` |
| No rule on time order or on times past `duration_s` (guide's decisions 10 and 11): the check accepts both | B5.4, decision 0001 (10, 11) | `libs/model_interface/transcript.py` | `test_transcript.py`: `test_time_order_and_times_past_duration_have_no_rule` |
| `fake` is refused unless `LEARNOPS_ENV=test` and `MODEL_ALLOW_FAKE=true`; the flag is refused in the lab, in production and with `LEARNOPS_ENV` unset; applies to `MODEL_PROVIDER` and `SPEECH_PROVIDER` | B5.2, B5.4 | `libs/model_interface/config.py` | `test_config.py`: `test_fake_is_accepted_in_a_test_run_with_the_flag_on`, `test_fake_is_refused_without_the_test_setting`, `test_the_fake_flag_is_refused_outside_tests`, `test_the_fake_flag_is_refused_when_the_environment_is_unset`, `test_real_providers_are_accepted_everywhere`, `test_unknown_provider_is_refused`, `test_unknown_environment_is_refused`, `test_unclear_flag_value_is_refused` |

### Documented but not automatically enforced

No code checks these yet. The schema's `$comment` lists them too.

| Rule | PRD |
|---|---|
| `result.data` matches the task's `output_schema` | B5.1 |
| Invalid structured output: one retry, then a clear error, never a partial result | B5.2 |
| Model chosen by `MODEL_NAME`; keys from environment variables only | B5.2 |
| Prompts are versioned files in `libs/model_interface/prompts/` | B5.3 |
| Every call logs `meta` to `shared.model_calls`, with no raw learner content | B5.3 |
| Unknown usage and cost are written as `null`, never 0 (the schema accepts both; only the provider code knows which is true) | B5.1 |
| Times count from the start of the original audio after chunking (the schema sees only numbers) | B5.4 |
| A word ends at or after its start; segments are in time order | Not in the PRD; not decided |

## `shared.model_calls` and the PostgreSQL call logger (`libs/model_interface/postgres_log.py`), Release 4 prerequisite

Migration `libs/db_migrate/migrations/shared/0003_model_calls` (columns from grading design §5.2, the library's `CallRecord`
and the B5 meta definitions). Tests in `libs/model_interface/tests/test_postgres_call_log.py` (no database) and
`libs/model_interface/tests/test_postgres_call_log_db.py` (PostgreSQL 16, the fake provider; skipped without
`TEST_DATABASE_URL`). Four deliberate breaks (a speech row sent with tokens, the table's model-row rule removed, updates
allowed, a failed write swallowed) each failed a test. Every database test file in the repository passes with the new
shared migration. Does not complete FR-M-01: the real local and hosted transports wait for Q19.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| B5.3: every call logs `meta` to `shared.model_calls`, one row per attempt, failed attempts too | `test_every_attempt_of_a_run_is_logged_also_the_failed_one`, `test_a_run_that_fails_twice_is_logged_twice_and_raises`, `test_model_and_speech_records_land_with_their_own_fields`, `test_a_model_record_is_one_row_with_its_meta_and_its_id_is_kept` | — | Apply |
| B5.3, design §5.2: no raw learner content; the table has metadata columns only; unknown usage stays null | `test_the_table_has_metadata_columns_only`, `test_only_metadata_is_sent_never_inputs_or_output`, `test_unknown_usage_stays_null_never_zero` | — | Apply |
| Guide on #186 (item 1): the `kind` column; speech rows have no tokens or prompt version, model rows no audio length; records that break B5 are refused | `test_a_speech_record_carries_no_tokens_or_prompt_whatever_the_meta_holds`, `test_the_table_itself_keeps_model_and_speech_rows_apart`, `test_the_table_refuses_a_record_that_breaks_b5` | — | Analyse |
| B5.3 "logging is never skipped", OPS-04: a record that cannot be written raises without database text; records are never changed | `test_a_row_that_cannot_be_written_raises_model_error_without_the_database_text`, `test_a_record_is_never_changed` | — | Apply |

## FR-M-01 shared model interface library (skeleton, partial), built early for Release 3

Files: `libs/model_interface/` (`runner.py`, `registry.py`, `prompts.py`, `prompts/example_echo/v1.md`
(test-only), `providers/`, `call_log.py`, `errors.py`, `messages.py`), tests in
`libs/model_interface/tests/` (`test_run.py`, `test_call_logging.py`, `test_multi_provider.py`,
`test_provider_compatibility.py`, `test_service_boundaries.py`, `test_registry_and_prompts.py`, `test_providers.py`, `test_public_api.py`), and usage notes in
`libs/model_interface/README.md`.
Builds on the B5 contract section above (PR #25). It does not change `config.py`; it adds the word-time check to `transcript.py`.

FR-M-01 ("Shared model interface library (B5.1–B5.3)", R3) is still deliberately not in the table
at the top: this skeleton does not complete it. Missing: the real local transport (the lab
endpoint's protocol, design Q19), the real hosted transport (Q19). Logging `meta` to `shared.model_calls` is built (the section
"`shared.model_calls` and the PostgreSQL call logger" below). FR-M-01 gets its row in the pull
request that completes it.

Of the B5 section's "Documented but not automatically enforced" rows, these are now enforced by
code and tested here: `result.data` matches `output_schema`; one retry then a clear error;
versioned prompt files; unknown usage written as `null` by the local provider. Logging to
`shared.model_calls`: every attempt is recorded (meta only), `run()` refuses without a logger outside a
test run, and `PostgresCallLogger` writes the records to the table (section below).

### Enforced by library code and covered by automated tests

| Rule | PRD | Code | Test(s) |
|---|---|---|---|
| One call `run(task, inputs, output_schema)` returns validated `data` and `meta`, with no provider or logger passed, through one shared provider | B5.1 | `runner.py`, `providers/__init__.py` | `test_run.py`: `test_valid_output_returns_data_and_b5_meta`, `test_the_prd_call_shape_works_with_the_shared_fake_provider`; `test_call_logging.py`: `test_the_shared_provider_is_kept_between_calls`, `test_a_configured_provider_is_used_by_the_prd_call_shape` |
| Public call shape `import model_interface as model; model.run(task, inputs, output_schema)`; the module is `model_interface.runner` and there is no `model_interface.run` module to import by mistake | B5.1 | `__init__.py`, `runner.py` | `test_public_api.py`: `test_model_run_is_the_runner_function`, `test_model_run_takes_task_inputs_output_schema_first`, `test_from_import_gives_the_function`, `test_runner_module_imports_as_a_module`, `test_there_is_no_model_interface_run_module`, `test_every_exported_name_exists` |
| `task` is a registered task name; names are unique and well formed | B5.1 | `registry.py` | `test_registry_and_prompts.py`: `test_registered_task_can_be_looked_up`, `test_duplicate_task_name_is_refused`, `test_unregistered_task_is_refused`, `test_bad_task_name_is_refused`; `test_run.py`: `test_unregistered_task_is_refused_before_any_call` |
| `output_schema` must be the registered one; task schemas must be valid JSON Schemas and are kept as private copies | B5.1 | `registry.py`, `runner.py` | `test_output_schema_must_be_the_registered_one`, `test_invalid_schema_is_refused`, `test_registered_schema_is_a_private_copy` |
| Inputs are checked against the task's input schema before any provider call | B5.1 | `runner.py` | `test_invalid_inputs_are_refused_before_any_call` |
| Output is validated; on invalid output one retry, then `InvalidOutput`, never a partial result | B5.2 | `runner.py` | `test_invalid_output_is_retried_once`, `test_invalid_output_twice_raises_and_returns_nothing` |
| `meta` is checked against the B5 schema; unknown usage is `null`, local cost is `0.0` | B5.1 | `runner.py`, `providers/local.py` | `test_meta_that_breaks_the_b5_contract_is_refused`, `test_local_meta_reports_unknown_usage_as_null`, `test_local_keeps_unreported_usage_as_none` |
| One provider interface: local, hosted and fake give the same validated `Result`, with valid B5 `meta`, logged through the shared logger; `runner.py` has no provider-specific code | B5.1, B5.2 | `providers/base.py`, `providers/transport.py`, `runner.py` | `test_multi_provider.py`: `test_every_provider_gives_the_same_validated_result_and_logs_it`, `test_a_hosted_failure_is_logged_through_the_shared_logger` |
| Hosted provider behind an injectable transport: no URL assumed; reported cost kept; unreported cost is `None`, never 0; `MODEL_NAME` required and shown in `meta`; transport failures carry no content | B5.1, B5.2 | `providers/hosted.py`, `providers/transport.py` | `test_multi_provider.py`: `test_hosted_passes_the_request_to_its_transport_without_a_url`, `test_hosted_keeps_a_reported_cost`, `test_hosted_cost_not_reported_is_none_never_zero`, `test_local_cost_stays_zero_whatever_the_transport_reports`, `test_hosted_transport_failure_shows_no_content`, `test_hosted_needs_model_name`, `test_model_name_reaches_hosted_meta` |
| No fallback between providers: if the selected provider can't be built or reached, the call fails and no other provider is tried | B5.2 | `providers/__init__.py` | `test_multi_provider.py`: `test_a_failing_local_provider_never_tries_hosted_or_fake`, `test_a_transport_for_the_other_provider_is_never_used`, `test_the_resolver_never_catches_a_selected_provider_failure` |
| A provider never holds a credential, so a key appears in no `repr()`, error or log record; mock transports need none. Real credential handling is pending Q19 | B5.2, C-06 | `providers/__init__.py`, `providers/hosted.py` | `test_multi_provider.py`: `test_the_key_appears_in_no_repr_error_or_log_record`, `test_the_key_is_not_passed_to_the_transport`; `test_provider_compatibility.py`: `test_a_mock_hosted_provider_needs_no_credential`, `test_no_hosted_provider_exists_without_a_transport` |
| Mock compatibility: local and hosted are selected by `MODEL_PROVIDER`, work through one `run()`, validate output the same way, fail the same way, give the same B5 `meta`, log every outcome, and switch by configuration alone. **Mock transports only: this is not real server integration** | B5.1, B5.2, B5.3 | `providers/`, `runner.py` | `test_provider_compatibility.py`: `test_model_provider_selects_the_provider`, `test_fake_is_selected_in_a_test_run`, `test_output_that_breaks_the_schema_is_rejected`, `test_invalid_output_gets_one_retry_then_a_clear_error`, `test_bytes_are_refused_even_when_they_hold_valid_json`, `test_nan_and_infinity_are_not_json`, `test_provider_failure_is_one_clear_error_logged_and_not_retried`, `test_a_malformed_transport_reply_is_a_clear_logged_error`, `test_a_provider_that_returns_the_wrong_type_is_logged`, `test_meta_has_exactly_the_b5_fields_for_every_provider`, `test_failed_attempts_have_the_same_b5_fields`, `test_every_outcome_reaches_the_shared_logger`, `test_no_attempt_logs_inputs_prompt_or_output`, `test_switching_local_to_hosted_needs_no_application_change` |
| Invalid providers are refused: a callable `complete()`, a supported name and a model are all checked; a look-alike calling itself `fake` is refused outside a test run | B5.2 | `providers/__init__.py`, `runner.py` | `test_provider_compatibility.py`: `test_invalid_providers_are_refused`, `test_a_valid_provider_passes`, `test_a_look_alike_calling_itself_fake_is_refused_outside_a_test_run` |
| Service boundaries: outside a test run, `run()` executes only on the configured provider and logs only to the configured logger; anything else is refused before any model call. A service set up for local can't run on hosted, or the reverse. Injection stays open in test runs. `InMemoryCallLogger` can't be configured outside a test run | B5.2, B5.3, SEC-07 | `providers/__init__.py`, `call_log.py`, `runner.py` | `test_service_boundaries.py`: `test_a_service_cannot_silently_run_on_the_other_provider`, `test_a_service_cannot_swap_in_another_provider_of_the_same_kind`, `test_a_service_with_no_configured_provider_cannot_pass_one`, `test_passing_the_configured_provider_is_harmless`, `test_a_service_runs_on_its_configured_provider`, `test_the_fake_stays_refused_for_a_service`, `test_a_test_run_can_still_inject_any_provider_and_logger`, `test_a_test_run_can_still_inject_the_fake`, `test_every_service_call_reaches_the_configured_logger`, `test_a_failed_service_call_reaches_the_configured_logger`, `test_invalid_output_in_a_service_reaches_the_configured_logger`, `test_a_service_cannot_bypass_the_shared_logger`, `test_a_service_can_pass_the_configured_logger`, `test_a_service_with_no_logger_cannot_pass_one`, `test_the_in_memory_logger_cannot_be_configured_outside_a_test_run`, `test_the_in_memory_logger_can_be_configured_in_a_test_run`, `test_a_service_can_configure_its_own_logger` |
| No silent switch or replacement: a provider that disagrees with `MODEL_PROVIDER`, or a second provider, is refused; test state resets safely | B5.2 | `providers/__init__.py` | `test_call_logging.py`: `test_a_changed_setting_never_switches_the_shared_provider`; `test_provider_compatibility.py`: `test_a_configured_provider_never_becomes_the_fake`, `test_a_failing_hosted_provider_never_tries_local_or_fake`, `test_a_provider_that_disagrees_with_the_setting_is_refused`, `test_a_second_provider_is_refused_and_the_first_stays`, `test_setting_the_same_provider_again_is_harmless`, `test_a_shared_fake_cannot_be_replaced_either`, `test_reset_clears_state_so_tests_stay_independent`, `test_state_from_another_test_does_not_leak`, `test_reset_is_not_part_of_the_public_api` |
| Provider chosen by `MODEL_PROVIDER`; `fake` only through the `config.py` guard, against the real process environment; `hosted` refused with a clear error until a transport exists (Q19) | B5.2 | `providers/__init__.py`, `providers/fake.py` | `test_multi_provider.py`: `test_the_resolver_refuses_the_fake_outside_a_test_run_even_with_the_flag`; `test_providers.py`: `test_hosted_is_not_implemented_yet`, `test_fake_is_built_only_in_a_test_run`, `test_fake_cannot_be_built_outside_a_test_run`, `test_fake_needs_model_provider_fake_even_in_a_test_run`, `test_fake_takes_no_environment_argument`; `test_run.py`: `test_default_provider_comes_from_the_guarded_configuration`; `test_call_logging.py`: `test_the_guard_runs_again_on_every_get_provider` |
| Fake provider is deterministic by task and inputs, with failure injection | B5.2 (test use) | `providers/fake.py` | `test_fake_answers_by_task_and_inputs_whatever_the_key_order`, `test_fake_without_a_fixture_says_so`, `test_fake_plays_queued_outputs_in_order_then_repeats_the_last`, `test_fake_failure_injection_raises_once` |
| Local provider: settings from `MODEL_LOCAL_URL` and `MODEL_NAME`; request goes to an injected transport; transport failures become `ProviderUnavailable` without request content | B5.2 | `providers/local.py` | `test_local_needs_its_settings`, `test_local_passes_the_request_to_its_transport`, `test_transport_failure_becomes_provider_unavailable_without_content`, `test_local_without_a_transport_is_not_integrated_yet` |
| Provider failures are raised, not retried and not turned into output | B5.2 | `runner.py` | `test_provider_failure_is_raised_not_retried` |
| Prompts are versioned files `prompts/<task>/v<N>.md` whose `prompt_version` header names their own task and version; the highest version is used unless one is named | B5.3 | `prompts.py` | `test_example_prompt_loads_with_its_version`, `test_highest_version_is_used_unless_one_is_named`, `test_prompt_version_must_agree_with_the_file`, `test_prompt_without_header_or_text_is_refused`, `test_task_without_a_prompt_cannot_be_registered` |
| The test-only example prompt registers nothing in the shared registry | — (repository rule) | `registry.py` | `test_no_task_is_registered_in_the_shared_registry_by_the_library` |
| Call records hold `meta` only, never inputs or output | B5.3 | `call_log.py`, `runner.py` | `test_logger_records_meta_only`, `test_invalid_output_is_retried_once`, `test_failed_attempts_log_no_content` |
| Every attempt is logged, also failed ones; a provider failure and invalid `meta` are recorded with `null` usage and then raised; invalid output keeps the usage the provider reported | B5.1, B5.3 | `runner.py`, `call_log.py` | `test_call_logging.py`: `test_success_is_logged_with_b5_meta`, `test_provider_failure_is_logged_with_null_usage_and_raised`, `test_an_unexpected_provider_exception_is_logged_and_raised`, `test_failure_records_are_valid_b5_meta`, `test_invalid_meta_is_logged_with_null_usage_and_raised`, `test_a_provider_failure_on_the_retry_is_logged_as_attempt_two`, `test_invalid_output_keeps_the_usage_the_provider_reported` |
| Required logging is never skipped: outside `LEARNOPS_ENV=test`, also with it unset, `run()` refuses before any model call when no logger is configured; a test run falls back to an in-memory logger; a logger that fails stops the call from returning | B5.3 | `call_log.py`, `runner.py` | `test_call_logging.py`: `test_run_refuses_without_a_logger_outside_a_test_run`, `test_a_configured_logger_is_used_outside_a_test_run`, `test_a_logger_passed_to_the_call_is_refused_outside_a_test_run`, `test_a_test_run_falls_back_to_the_in_memory_logger`, `test_the_in_memory_fallback_does_not_survive_leaving_the_test_run`, `test_a_logger_that_fails_stops_the_call_from_returning` |
| `repr()` never shows inputs, prompt text, model text or result data | B5.3, OPS-04 | `providers/base.py`, `providers/local.py`, `prompts.py`, `runner.py` | `test_call_logging.py`: `test_repr_of_a_request_shows_no_prompt_or_inputs`, `test_repr_of_a_response_shows_no_text`, `test_repr_of_a_transport_reply_shows_no_text`, `test_repr_of_a_result_shows_no_data`, `test_repr_of_a_prompt_shows_no_text` |
| Error messages never carry learner input, model output or transport detail: problems are named by their place in the schema only, and transport failures keep only the exception's class name with the original chain cut | B5.3, OPS-04 | `runner.py`, `providers/local.py`, `messages.py` | `test_run.py`: `test_invalid_output_error_shows_no_model_output`, `test_invalid_output_error_shows_no_raw_text`, `test_invalid_input_error_shows_no_learner_input`, `test_invalid_meta_error_shows_no_output`, `test_invalid_output_twice_raises_and_returns_nothing`; `test_providers.py`: `test_transport_failure_becomes_provider_unavailable_without_content` |

### Not implemented, and therefore not claimed

| Rule | PRD | Waiting for |
|---|---|---|
| Real local endpoint request | B5.2 | Q19 (lab endpoint protocol) |
| Real hosted API call through the provider's official SDK (`HostedProvider` exists; no real `HostedTransport`) | B5.2 | Q19 decided 21 Dec 2026 (free keys for the demo, three or four providers by setting, no fallback). Gemini, Groq, Mistral and OpenRouter built with fake SDK clients, SDK retries off checked against the real SDKs (`libs/model_interface/tests/test_hosted_transports.py`); no real call yet |
| Timeouts, transport retries and the budget guard | — | Design proposals only (grading.md §4.2) |
| Task schemas as Pydantic models | Root `CLAUDE.md` §6 ("Pydantic models for every contract and API payload"); PRD B5.1 allows "JSON Schema / Pydantic model" | OPEN DECISION for the guide: JSON Schema is used meanwhile. Adding Pydantic (planned 2.14.1, grading.md §8) changes `requirements-dev.txt`, owned by Students 1 and 2 and the guide |

## App-C item 4: BigBlueButton recording metadata (Release 0 verification record)

`docs/decisions/0006-app-c-4-bbb-recording-metadata.md`. Documentation only: no code, contract or
test changed. App-C item 4 has no requirement ID of its own; it is a precondition of FR-V-09.

| What is recorded | PRD | Test(s) |
|---|---|---|
| The verification record for App-C item 4 exists with its steps, the evidence tables and the comparison with B6.1 and the B6.3 `source` field. Its status is **NOT VERIFIED**: every lab observation (metadata keys and values, the video-format output location, versions) is PENDING until T17 supplies it | App-C 4, FR-V-09, B6.1, B6.3 | None: needs the lab BigBlueButton and a Moodle site (task T17) |

## App-C item 4: BigBlueButton recording metadata and video-format output (T17)

Files: `docs/decisions/0005-app-c-4-bbb-recording-metadata.md` and
`docs/decisions/evidence/0005-app-c-4-bbb/`. Supports FR-V-09 (Release 3).

**Status: PENDING.** The lab BigBlueButton was not reachable from this session (only placeholder
configuration exists), so no server, version, recording, metadata or video-format result is
verified. The record holds a read-only check script (self-tested on synthetic data only) and a
checklist for the manual run. It does **not** show that App-C 4 or FR-V-09 is met.

## B6.2 chapters, slides and cues contracts (v1), Release 0 foundation

Files: `contracts/chapters.v1.schema.json`, `contracts/slides.v1.schema.json`,
`contracts/cues.v1.schema.json`, `contracts/examples/{chapters,slides,cues}.v1/`, the validators in
`libs/contracts/lesson_files.py` (shared validator reference EXT-09) and their tests in
`libs/contracts/tests/test_lesson_files_v1.py`. B6.2 has no requirement ID of its own in the PRD (it
is a contract, PRD B.0). It is the schema that FR-V-05, FR-V-07, FR-V-14 (Release 3 and 5, which
write the files) and FR-X-06, FR-X-07, FR-X-12 (Release 6, which read them) will be checked against,
and the data EXT-08 requires "now". None of those requirements is implemented by this change, so none
gets a row in the table at the top.

### Enforced by a JSON Schema or by the validator, and covered by automated tests

Test names are in `test_lesson_files_v1.py`. "Validator" means `lesson_files.py`.

| Rule | PRD | Test(s) |
|---|---|---|
| Each file is a bare JSON array (not an object wrapper); unknown fields accepted | B6.2, B.0, EXT-02 | `test_schema_is_a_valid_draft_2020_12_schema`, `test_a_document_that_is_not_an_array_is_rejected`, `test_unknown_fields_are_accepted` |
| Each schema has a valid top-level example, and every example validates | B.0 rule 1 | `test_each_schema_has_a_top_level_example`, `test_every_example_is_valid`, `test_examples_show_what_the_guide_decided`, `test_valid_chapter_list_is_accepted`, `test_empty_chapter_list_is_accepted_by_the_schema`, `test_valid_slide_list_is_accepted` |
| Times are numbers of seconds, fractional allowed, not strings; at least 0 and 0 itself allowed (guide, 2026-11-15) | B6.2 | `test_fractional_chapter_times_are_accepted`, `test_fractional_slide_time_is_accepted`, `test_fractional_cue_time_is_accepted`, `test_chapter_with_wrong_fields_is_rejected`, `test_slide_with_wrong_fields_is_rejected`, `test_cue_time_must_not_be_negative`, `test_times_of_zero_are_accepted`, `test_times_below_zero_are_rejected_by_the_schema` |
| A time that is NaN or infinite is rejected (Python's JSON reader accepts them; the schema does not stop NaN); an integer too large for a float (such as 10**400) is a finite number and must not crash the validators (peer review of PR #93) | B6.2 | `test_non_finite_chapter_time_is_rejected`, `test_non_finite_slide_time_is_rejected`, `test_non_finite_cue_time_is_rejected`, `test_a_huge_integer_time_does_not_crash_the_validators`, `test_a_huge_integer_time_is_still_checked_by_the_other_rules`, `test_a_float_that_is_not_finite_is_still_rejected` |
| Chapters: `end` greater than `start`; ascending order; no overlap with any earlier chapter (the largest earlier `end`); gaps and touching chapters allowed (validator, because a schema cannot compare two properties) | B6.2 | `test_chapter_end_not_after_start_is_rejected`, `test_unordered_chapters_are_rejected`, `test_overlapping_chapters_are_rejected`, `test_a_chapter_inside_another_is_an_overlap`, `test_chapters_with_the_same_start_are_an_overlap`, `test_chapter_gaps_are_accepted`, `test_chapters_that_touch_are_not_an_overlap`, `test_overlap_with_an_earlier_longer_chapter_is_reported_for_every_chapter`, `test_a_chapter_overlaps_only_if_it_starts_before_the_latest_earlier_end`, `test_one_mistake_is_reported_once`, `test_schema_alone_does_not_enforce_the_order_rules` |
| Slides: `thumb` follows the manifest relative-path rule, starts with `slides/`, ends in `.jpg`; no fixed digit count; `text` optional and unrestricted | B6.2, B6.3, C-08 | `test_slide_text_is_optional`, `test_slide_text_has_no_restriction_in_v1`, `test_slide_thumbnail_names_have_no_fixed_digit_count`, `test_slide_thumbnail_may_be_in_a_subfolder_of_slides`, `test_slide_thumbnail_outside_slides_or_not_jpg_is_rejected`, `test_slide_thumbnail_breaking_the_relative_path_rule_is_rejected`, `test_slide_thumbnail_needs_a_character_before_the_extension` |
| The relative-path and type-token patterns are the same text as in the manifest schema, and the shared path vectors pass (this includes the no-`%` rule) | B6.3, C-08 | `test_relative_path_pattern_is_the_manifest_pattern`, `test_type_token_pattern_is_the_manifest_slug_pattern`, `test_shared_path_vectors_are_accepted_and_rejected_in_slides_and_cues` |
| No `%` anywhere in a slide thumbnail or an image ref, so no percent-encoded dot or separator such as `%2e` or `%252e` (guide decision, B6.3 `relative_path`; the schemas carry the same pattern text); a `url` ref may contain percent-encoding, because C-08 does not apply to it | B6.2, B6.3, C-08 | `test_slide_thumbnail_with_a_percent_sign_is_rejected`, `test_slide_thumbnail_without_a_percent_sign_is_accepted`, `test_image_ref_with_a_percent_sign_is_rejected`, `test_url_ref_with_a_percent_sign_is_accepted`, `test_shared_path_vectors_are_accepted_and_rejected_in_slides_and_cues` |
| Chapter `title` has at least one character that is not whitespace (empty and blank titles are rejected; confirmed by the guide and implemented, [guide, PR #93 comment of 2026-11-15](https://github.com/narenccode/learnops/pull/93#issuecomment-6902711086)) | B6.2, FR-V-05, FR-X-07 | `test_empty_or_blank_chapter_title_is_rejected`, `test_chapter_title_with_a_visible_character_is_accepted` |
| Cues: `t`, `type`, `ref`, `label` required; `label` not empty (guide, 2026-11-15) and not only whitespace (confirmed by the guide and implemented, [guide, PR #93 comment of 2026-11-15](https://github.com/narenccode/learnops/pull/93#issuecomment-6902711086)); `ref` never empty for every cue type, including unknown types (confirmed by the guide and implemented); `required` optional boolean, absent means false; empty array valid | B6.2, FR-X-12 | `test_missing_required_cue_field_is_rejected`, `test_empty_or_non_string_label_is_rejected`, `test_missing_label_is_rejected`, `test_blank_label_is_rejected`, `test_label_with_a_visible_character_is_accepted`, `test_label_has_no_length_limit_in_v1`, `test_missing_required_means_false`, `test_required_true_and_false_are_accepted`, `test_non_boolean_required_is_rejected`, `test_empty_cues_array_is_accepted` |
| Cue types `h5p`, `image`, `url`; `ref` is a Moodle idnumber (EXT-06) in the B1.2 form (lowercase ASCII letters and digits, single hyphens; the pattern equals B1's `$defs/identifier`; confirmed by the guide and implemented, [guide, PR #93 comment of 2026-11-15](https://github.com/narenccode/learnops/pull/93#issuecomment-6902711086)), a relative path, an absolute `https` address (guide, 2026-11-15) with a host (scheme in any letter case; no credentials, no `@` before the path, no backslash; percent-encoding allowed; these syntax restrictions are confirmed by the guide and implemented); the url is not subject to the relative-path rule; for an unknown type `ref` is any non-empty string (confirmed by the guide and implemented) | B6.2, EXT-06, C-08, FR-X-12 | `test_all_three_known_cue_types_are_accepted`, `test_h5p_ref_that_is_an_idnumber_is_accepted`, `test_h5p_ref_that_is_not_an_idnumber_form_is_rejected`, `test_h5p_ref_that_is_empty_or_not_a_string_is_rejected`, `test_h5p_ref_pattern_is_the_b1_identifier_pattern`, `test_ref_of_an_unknown_type_is_only_a_string`, `test_ref_of_an_unknown_type_must_not_be_empty`, `test_image_ref_that_is_a_relative_path_is_accepted`, `test_image_ref_that_is_not_a_relative_path_is_rejected`, `test_absolute_https_url_is_accepted`, `test_url_that_is_not_an_absolute_https_address_is_rejected`, `test_url_with_no_host_credentials_or_backslash_is_rejected`, `test_url_with_a_host_and_percent_encoding_or_at_after_the_path_start_is_accepted`, `test_url_ref_is_not_subject_to_the_relative_path_rule` |
| `type` is lowercase ASCII letters and digits with single hyphens, the track-role slug form (underscores, dots, spaces rejected); the schema accepts any such token; a v1 reader ignores an unknown type; no separate `scenario` type (guide, 2026-11-15) | B6.2, FR-X-12 | `test_unknown_lowercase_type_is_accepted_and_ignored_by_a_v1_reader`, `test_a_cue_with_a_type_the_contract_dropped_is_not_special`, `test_malformed_or_uppercase_type_is_rejected`, `test_cue_type_in_the_track_role_slug_form_is_accepted`, `test_cue_type_with_underscore_dot_space_or_other_characters_is_rejected`, `test_cue_type_form_agrees_with_the_manifest_track_role_form`, `test_type_that_is_not_a_string_is_rejected`, `test_ref_of_an_unknown_type_is_only_a_string` |
| Every `start`, `end` and `t` in `chapters.json`, `slides.json` or `cues.json` is at most the manifest's `duration_s`, used unrounded and with no tolerance (guide, 2026-11-15, confirmed for all three files): a consumer-level cross-file rule (`check_within_duration`), not a schema rule | B6.2 | `test_schemas_do_not_check_times_against_the_duration`, `test_time_beyond_duration_is_rejected_by_the_consumer_check`, `test_time_exactly_at_the_duration_is_accepted`, `test_absent_files_are_not_checked`, `test_lesson_with_no_cues_file_has_no_readable_cues`, `test_invalid_duration_is_a_programming_error`, `test_examples_are_within_the_example_lesson_duration`, `test_duration_is_used_as_given_without_rounding`, `test_duration_check_has_no_tolerance`, `test_every_chapter_start_and_end_and_cue_t_is_checked_against_duration`, `test_a_huge_integer_duration_does_not_crash_the_duration_check`, `test_a_huge_integer_time_is_beyond_a_normal_duration`, `test_a_boolean_or_non_finite_duration_is_still_a_programming_error` |
| Every report lists what it did not check; a message names the file and place and says what to do; a path, thumbnail, url, idnumber or blank-text error does not show a regular expression | EXT-09, UI-05 | `test_reports_list_what_was_not_checked`, `test_error_messages_name_the_file_place_and_next_step`, `test_invalid_path_message_is_short_and_says_what_to_do`, `test_thumbnail_outside_slides_has_its_own_message`, `test_other_pattern_messages_say_what_to_write`, `test_a_pattern_error_keeps_its_code_and_place` |

### Documented but not automatically enforced

| Rule | PRD | Where the PRD places it |
|---|---|---|
| The thumbnail and image files exist; thumbnails are 320 px wide | B6.2 | FR-V-07 (R3), FR-V-08 |
| An `h5p` ref is the `idnumber` of an activity in the course | B6.2, B7, EXT-06 | The checker (M2) and FR-V-14 (R5) |
| A `url` is on the player's allow-list | B6.2, FR-X-12 | The player (R6) |
| Slides or cues in ascending order of `t`; chapters, slides or cues have a minimum count | B6.2 | Not decided by the guide, so nothing is required (`test_slides_and_cues_need_no_particular_order`, `test_empty_chapter_list_is_accepted_by_the_schema`) |
| Release 3 writes the three files (`cues.json` may be empty); Release 5 adds `h5p` cues; a lesson with no cues may omit the file | B6.2, EXT-08, FR-V-14 | Documented in PRD B6.2; the pipeline (R3, R5) implements it |

## G-6 caption WER evaluation preparation, Release 0 foundation

Files: `libs/speech_eval/` (WER arithmetic, input validation, report, CLI),
`libs/speech_eval/tests/test_speech_eval.py`, `docs/evaluation/g6-wer-procedure.md`,
`docs/evaluation/g6-wer-report-template.md`. Requirements: PRD G-6, §C4.7 (third box), App-C 7.

**Status: measured, not judged.** The first official run was made on 28 December 2026: pooled WER 16.66 %
(decision 0035). The WER target is not set (the guide fixes it from this run), so acceptance stays PENDING. The method
`official-v1` (ADR 0002 section 7.7) was accepted on Issue #112 and its conventions were confirmed by the peer there.

| Rule | Source | Test(s) |
|---|---|---|
| WER by word edit distance (S, D, I counts); pooled WER is total errors over total reference words | ADR 0002 section 7.3 (proposed) | `test_substitutions_deletions_insertions`, `test_pooled_wer_is_not_the_mean_of_lecture_wers` |
| Inputs refused: URLs, absolute, `..` or backslash paths, media files, placeholders, empty or non-UTF-8 files, bad ids | B8.5 README, C-08, decision 0004 | `test_bad_paths_are_refused`, `test_placeholder_and_empty_files_are_refused` |
| An `official` run is refused unless the B8.5 status is COMPLETE, a normaliser is approved and every run detail and approval is filled; approvals must be references and the date a real date | B8.5 README, App-C 7 | `test_official_mode_is_refused_today`, `test_official_mode_needs_run_details_and_approvals`, `test_official_approvals_must_look_like_references`, `test_official_run_date_must_be_a_real_iso_date` |
| An `official` run needs at least five lectures, from the B8.5 inventory, with the inventory's reference transcript, a consent entry and review `checked` (peer review of #103) | PRD B8.5, decision 0004 | `test_official_mode_passes_gates_only_with_everything`, `test_official_mode_refuses_fewer_than_five_lectures`, `test_official_mode_refuses_ids_outside_the_inventory`, `test_official_mode_refuses_a_reference_that_is_not_the_inventory_transcript`, `test_official_mode_needs_consent_and_checked_transcripts` |
| B5.4 JSON transcripts are read in order of `start`; an empty hypothesis is all deletions with a warning; an empty reference is refused | PRD B5.4 | `test_out_of_order_segments_are_sorted_by_start`, `test_segments_need_numeric_start_and_string_text`, `test_an_empty_hypothesis_is_all_deletions_with_a_warning`, `test_an_empty_reference_is_still_refused`, `test_cli_shows_the_empty_hypothesis_warning` |
| The report escapes pipe characters and newlines in table cells; the CLI prints a message, not a traceback, when no reference words remain | UI-05 | `test_report_escapes_table_cells`, `test_cli_prints_a_message_not_a_traceback_when_a_normaliser_empties_the_reference` |
| Reports say synthetic or official, and keep target and acceptance PENDING | G-6, App-C 7 | `test_a_valid_synthetic_run_loads_and_reports` |
| `official-v1` normalises both sides alike; a digit form the conventions do not name is left as written | ADR 0002 section 7.7 | `test_official_v1_conventions`, `test_other_digit_forms_are_left_as_written`, `test_both_sides_are_normalised_alike` |
| The report lists left-over digit forms with the errors they cause, gives a repeatable 95% interval over lectures, and names what it did not compute | ADR 0002 sections 7.3 and 7.7 | `test_errors_caused_by_leftover_forms_are_counted_apart`, `test_interval_is_repeatable_and_holds_the_pooled_wer`, `test_interval_needs_two_lectures`, `test_report_states_what_was_and_was_not_computed` |

### Not verified

- Any speech model's accuracy; the synthetic tests use made-up text only.
- That an approval cited in an official run exists (a reviewer checks it).
- The Whisper-normaliser figure, WER with and without domain terms, timing accuracy and speed: not built.

## Video lesson processor demo (`modules/video/demo/lesson_processor`), partial and local only

A limited local **demonstration; not Release 3 work**, and no design approval is implied (the guide allowed it as a one-PR exception on PR #129; `docs/design/video.md` stays Draft). It implements **only the parts listed below**.
It has no resumable or chunked (tus) upload, no job queue or worker, no LTI or authentication, no
Moodle integration, no transcription, chapters, summary or slide index, and no storage adapter.
`captions.en.vtt`, `transcript.en.json` and `chapters.json` are empty placeholders so the B6.3
manifest is valid. It uses `libs/media_paths` and `contracts/lesson-manifest.v1.schema.json`
unchanged. Tests are in `modules/video/demo/tests/`. Tests that need ffmpeg are skipped, and
reported by `pytest -rs`, when ffmpeg or ffprobe is not installed.

| Requirement | Status | What the demo does | Test(s) |
|---|---|---|---|
| FR-V-01 (R3) | **In part** | Accepts only `.mp4`, `.mov`, `.mkv`, `.webm`; refuses an empty file, a file over the limit (default 4 GB, `LESSON_MAX_UPLOAD_BYTES`) and a file that is not really a video. **Not implemented:** resumable chunked upload (tus), the 90 MB chunk size and resuming after interruption. The upload is one request that sends the whole file. | `test_unsupported_extension_rejected`, `test_empty_file_rejected`, `test_oversize_rejected`, `test_fake_video_content_rejected`, `test_supported_input_accepted`, `test_rejects_bad_extension`, `test_fake_upload_fails_cleanly` |
| FR-V-03 (R3) | **In part** | Always converts the upload to `720p.mp4` (H.264/AAC, 720 lines high; it does not check whether the source already qualifies) and extracts `poster.jpg` from 10 % into the video. It checks the result is H.264, 720 lines, AAC when the source has audio, and within 2 s of the source length. **Not implemented:** the optional `360p.mp4` copy and its feature flag, and "when needed" (no skip when the source is already 720p H.264/AAC). | `test_end_to_end_conversion_poster_manifest`, `test_truncated_video_leaves_no_lesson`, `test_real_ffmpeg_failure_cleans_up`, `test_ffmpeg_failure_is_reported_and_cleaned` |
| FR-V-08 (R3) | **In part** | Writes `lesson.json` last, in a temporary folder, only when `720p.mp4`, `poster.jpg`, `captions.en.vtt`, `transcript.en.json` and `chapters.json` exist and the manifest validates against the B6.3 schema; then moves the folder into place with one rename. A failed run leaves no lesson folder. **Not met in full:** three of the required files are empty placeholders, `slides`, `cues` and `summary` are not produced, and the step is not a retryable job. | `test_end_to_end_conversion_poster_manifest`, `test_truncated_video_leaves_no_lesson`, `test_real_ffmpeg_failure_cleans_up`, `test_ffmpeg_failure_is_reported_and_cleaned`, `test_manifest_without_required_field_is_rejected`, `test_list_lessons_ignores_unfinished_folder`, `test_second_lesson_does_not_overwrite_first` |

## Video data model migrations (`modules/video/migrations`), Release 3, work row 6 part A

`video.lesson`, `video.upload`, `video.job` and `video.step` as in `docs/design/video.md` section 5 (Q4, Q7,
Q17), in plain SQL `up`/`down` files laid out as decision 0024 says (`libs/db_migrate`; these tests run the SQL files
directly, not through the runner). Only the tables: the job queue and worker loop (part B) are not built here.
Tests are in `modules/video/tests/`. The PostgreSQL tests skip without `TEST_DATABASE_URL`, and CI has no
PostgreSQL. Student 4 ran them on 2026-12-06 on PostgreSQL 16.16 (a throwaway `postgres:16` container, psycopg
3.3.6): 90 passed, none skipped; output in the pull request. Run again on 2026-12-07 with `main` merged in:
all `modules/video` tests 336 passed, 2 skipped (storage symlink tests), and `db_migrate` applied and reverted
the five Video migrations on the same kind of container. **Any later change to the SQL or to those tests has
not run on a server until it is run again.**

Demonstration step: none on its own; the tables carry PRD E5 step 3 (upload, processing status). Bloom level:
Design (L6) and Develop (L3), PRD C4.12.

| Rule | PRD | Test(s) in `modules/video/tests/` |
|---|---|---|
| Versioned and reversible: files `NNNN_words.up/down.sql`, numbered from 0001 without gaps, every up has a down, each down drops exactly what its up creates, no CASCADE; the first creates the `video` schema | OPS-07, decision 0024 | `test_every_file_name_follows_decision_0024`, `test_every_up_has_a_down_and_every_down_an_up`, `test_numbers_start_at_0001_without_gaps_or_repeats`, `test_each_down_drops_exactly_what_its_up_creates`, `test_down_scripts_never_cascade`, `test_the_first_migration_creates_the_video_schema` |
| The four tables of C4.5 with exactly the columns of design section 5; uuid keys; every time `timestamptz` | C4.5 | `test_the_four_tables_of_c4_5_exist`, `test_every_column_of_the_design_is_present_and_no_other`, `test_primary_key_is_a_generated_uuid`, `test_every_time_is_timestamptz` |
| Every state list of design section 5 is a CHECK with exactly its values | C4.5, FR-V-10 | `test_every_state_list_is_a_check_with_exactly_the_design_values` |
| Unique (course_slug, lesson_id), source_ref where set, tus_id, (job_id, name); indexes for resuming an upload and claiming a job | C4.5, FR-V-01, FR-V-09 | `test_required_unique_constraints`, `test_required_indexes` |
| Only a `bbb_poll` job has no lesson and no pipeline version | C4.5, C4.8 | `test_job_lesson_and_pipeline_version_rules` |
| Media paths follow the B6 relative-path rule, checked in the database against the shared B6 vectors; no URL column; no GRANT; nothing outside the `video` schema | C-08, B6.3, decision 0024 | `test_paths_that_are_not_relative_are_refused` and `test_the_database_rule_agrees_with_the_shared_b6_path_vectors` (both need PostgreSQL), `test_relative_path_checks_on_lesson_id_and_storage_key`, `test_no_url_columns_and_no_full_urls`, `test_no_grants_and_no_reference_to_shared`, `test_migrations_touch_only_the_video_schema` |
| On PostgreSQL 16: up, down, up; columns and types; defaults; every bad state, duplicate, bad job shape, bad offset or count and non-relative path refused, and `notes..txt` accepted; a lesson with uploads cannot be deleted; the claim query runs (**skipped without a database**) | C4.5, OPS-07, C-08 | `test_video_migrations_postgres.py` (all tests) |
| The database tests refuse a database that is not empty | C-07 | `conn` fixture in `test_video_migrations_postgres.py` |

## FR-M-02 speech interface library (skeleton, partial), built early for Release 3

FR-M-02 ("Speech interface library (B5.4)", R3) is partial: the call, the provider rules and the
checks exist and are mock-tested; no real speech service is called. It is not in the top table
until it is complete.

| Rule | PRD | Code | Test(s) |
|---|---|---|---|
| `transcribe(audio_path, language="en")` returns a B5 transcript (segments and meta) | B5.4 | `libs/model_interface/speech.py` | `test_speech.py`: `test_the_fake_returns_a_valid_b5_transcript`, `test_language_defaults_to_english`, `test_the_package_exports_transcribe` |
| The provider is chosen by `SPEECH_PROVIDER` with the fake-provider rule; `local` and `hosted` refuse until integrated; a passed provider is for test runs only | B5.2, B5.4, decision 0001 (3) | `speech_providers.py`, `speech.py` | `test_fake_is_refused_outside_a_test_run`, `test_local_and_hosted_refuse_until_a_transport_exists`, `test_an_unset_speech_provider_is_a_clear_error`, `test_passing_a_provider_is_for_test_runs_only` |
| A bad language or an unreadable audio file is refused before any provider call; the path is never echoed | B5.4, OPS-04 | `speech.py` | `test_a_missing_file_is_refused_before_the_provider_is_called`, `test_a_folder_is_not_an_audio_file`, `test_language_must_be_a_non_empty_string` |
| The answer is checked against the B5 schema and the time rule; one retry, then `InvalidOutput` with no transcript text; provider failures are not retried | B5.2, B5.4, decision 0001 (5, 9) | `speech.py`, `transcript.py` | `test_one_invalid_answer_is_retried_once`, `test_two_invalid_answers_raise_and_return_nothing`, `test_a_provider_failure_is_not_retried` |
| Every speech attempt is logged through the same call logger as `run()`: `kind="speech"`, transcript meta only, no audio path or text; failed attempts too, with unknown values null; a logger that fails stops the call; no logger outside a test run refuses before the provider is called; a record is a model record unless it says otherwise | B5.3 "every call", guide (issue #186, 23 Nov 2026) | `call_log.py`, `speech.py` | `test_speech_logging.py`: `test_one_successful_call_logs_one_speech_record`, `test_an_invalid_answer_then_a_good_one_logs_both_attempts`, `test_two_invalid_answers_log_two_failed_attempts_and_raise`, `test_a_provider_failure_is_logged_with_unknown_values`, `test_a_reply_with_a_broken_meta_is_logged_with_unknown_values`, `test_a_record_holds_no_audio_path_and_no_transcript_text`, `test_a_logger_that_fails_stops_the_call`, `test_no_call_logger_outside_a_test_run_refuses_before_the_provider_is_called`, `test_a_call_record_is_a_model_record_unless_it_says_otherwise`, `test_the_in_memory_logger_keeps_the_kind` |
| `latency_ms` is measured by LearnOps, as a whole number | B5.4, decision 0001 (2) | `speech.py`, `validation.py` | `test_latency_ms_is_measured_here_as_a_whole_number` |
| Not a rule: time order, and times past `duration_s`; silent audio gives `segments: []` | B5.4, decision 0001 (4, 10, 11) | `speech.py` | `test_segments_out_of_time_order_are_accepted`, `test_times_past_duration_are_accepted`, `test_silent_audio_gives_an_empty_transcript` |

### Not implemented, and therefore not claimed

| What | PRD | Waits for |
|---|---|---|
| A real local (lab Whisper-family) or hosted speech service | B5.4 | ADR 0002 (PR #98) and the lab (design Q19 is the model provider, not this) |
| `SPEECH_TIMEOUT_S`, the budget, and splitting long audio (90-minute dry run) | — | Design proposals (grading.md §4.2); lab check |

## B8.6 model comparison set (PROVISIONAL), Release 0 foundation

Files: `testdata/b8-6-model-comparison/` (manifest, rubric, six schemas, two transcript inputs
(one fictional, one checked B8.5 lecture with measured chapter starts), five expected outputs, two PROPOSED mentor review forms), `libs/contracts/tests/test_b8_6_dataset.py`. B8.6 is a test-data set
(PRD B8) with no requirement ID of its own. It is the input of FR-M-03 (Release 4), which is not
implemented, so no row in the table above maps to it.

### Covered by automated tests

| Rule | Source | Test(s) |
|---|---|---|
| Manifest and rubric validate against their schemas; expected chapters pass the merged B6.2 validator | Proposed format (set README, O10); PRD B6.2 | `test_schema_is_a_valid_draft_2020_12_schema`, `test_manifest_and_rubric_are_valid`, `test_expected_chapters_are_valid_and_fit_the_transcript` |
| Fixed inputs linked to expected outputs; pending and placeholder items hold no content | PRD B8 | `test_ids_are_unique_and_references_resolve`, `test_pending_and_placeholder_items_have_no_content` |
| The grading-draft item gd-001 is ready (the B8.4 reference grades exist, 33 of 33, #221) but not reviewed, never copies B8.4 and cannot point outside it; a grading-draft item can be `ready` only when the reference grades exist, one per submission, which `test_a_grading_draft_item_is_ready_only_when_the_reference_grades_exist` checks; the b8-4 input path is checked when B8.4 is in the tree (skipped, with the reason, when B8.4 is not in the tree) | PRD B8; B8.4 | `test_the_grading_draft_item_points_at_b8_4_and_never_copies_it`, `test_a_grading_draft_item_is_ready_only_when_the_reference_grades_exist`, `test_the_b8_4_input_exists_when_the_set_is_present`, `test_a_b8_4_path_cannot_leave_the_b8_4_set` |
| The practice item pr-001 is a valid review-card draft (question, correct answer, at least two distractors, explanation, source), uses one H5P content type, never interactive video, short answer or the branching scenario, and every source range sits on transcript segment boundaries | PRD FR-S-12, B7 (PR #54 defines no draft format); proposed by Student 1 on PR #33, approved by Akshita under PRD B.0 rule 3 (issue #186: the guide's rule is item 3 of his comment 7088877318; Akshita's approval is comment 7096886192); design Q12 | `test_expected_practice_is_valid_and_fits_the_input`, `test_practice_rules_catch_a_bad_draft` |
| Two PROPOSED mentor review forms (grade-draft review and output review): valid schemas, invented examples validate, output-review levels equal the rubric's, a draft id never names a provider, the grade-draft example is consistent (differences, totals, band), no real review is claimed | Proposed format (set README, O2 to O5); design 11.2, Q48 | `test_review_schema_is_a_valid_draft_2020_12_schema`, `test_the_invented_review_examples_validate`, `test_output_review_levels_equal_the_rubric_levels`, `test_a_draft_id_never_names_a_provider`, `test_the_grade_draft_example_is_consistent`, `test_review_forms_reject_missing_blind_and_extra_fields`, `test_no_real_reviews_are_claimed` |
| Transcript input has the B5.4 shape and consistent times | PRD B5.4 | `test_transcript_has_the_prd_b5_4_shape_and_consistent_times`, `test_time_checks_catch_bad_transcripts`, `test_transcript_validates_against_the_b5_contract` (skipped until B5 is on `main`) |
| Expected chapters use the B6.2 shape and fit the transcript | PRD B6.2 | `test_expected_chapters_are_valid_and_fit_the_transcript`, `test_chapter_checks_catch_overlap_through_the_b62_validator`, `test_chapter_checks_catch_what_only_the_transcript_knows` |
| The four FR-M-03 measures are in the rubric | PRD FR-M-03 | `test_rubric_covers_the_measures_and_tasks` |
| Provisional and not-reviewed labelling; no results claimed | Set README | `test_status_rules`, `test_reviewed_needs_a_reviewer`, `test_expected_summary_is_labelled_until_reviewed`, `test_no_results_are_claimed` |
| No real data (fictional hosts only, no email addresses, small text files) | PRD B8, C-07 | `test_files_are_small_text_with_no_real_hosts_or_email_addresses` |

### Not met yet, and not tested

- Grading-draft items: the `GradeDraftInputV1` / `GradeDraftV1` shapes are module-private grading schemas (Q41, grading design §4.3(d)); the schemas, registered `grade_draft/v1` task and code-side validator are implemented in the grading module. No model has been run on B8.6 item `gd-001`. Practice items (Q12).
- Reviewed expected outputs, a fixed rubric (Q48), measure definitions marked `open`, set size.
- Any comparison run or result (FR-M-03, Release 4).

## PRD amendments from the grading design (§12.2), text only

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| A5, C-05, EXT-09, OPS-03, C3.5 (data list, similarity), C3.7 to C3.9, App-C 1: wording proposed in grading design §12.2, for the guide's approval. Kept open after his review of 7 Dec: SEC-06 and C3.5 "Moodle semantics (v1)" (Q50). C3.5 "What is kept" decided by the guide on 17 Dec 2026 (Q34, [comment 7805723843](https://github.com/narenccode/learnops/issues/112#issuecomment-7805723843)) and added to the PRD; its job-payload rule decided by the guide on 19 Dec 2026 (Q72, [comment 7865715899](https://github.com/narenccode/learnops/issues/112#issuecomment-7865715899)) and added to the PRD | None: text change only; nothing new is built or tested | — | — |

## Course Checker command line skeleton (`modules/checker`), Release 1

Files: `modules/checker/checker/`, tests in `modules/checker/tests/test_checker_cli.py`. Skeleton only:
**no checker command is built**, so no FR-C requirement is claimed here.

| Rule | PRD | Test(s) |
|---|---|---|
| Every command of design §6.2 supports `--dry-run`, which reads no input and changes nothing | OPS-05, C-05 | `test_dry_run_says_what_would_happen_and_changes_nothing`, `test_dry_run_names_the_inputs` |
| `--check` and a normal run of an unbuilt command exit `2` and never report success; nothing is written, so there is nothing to undo | OPS-05 | `test_an_unbuilt_command_never_reports_success` |
| `--config` follows decision 0020: keys are option names, the command line wins, unknown keys and wrong types are refused, file content is not echoed | OPS-05, OPS-02, C-06 | `test_config_supplies_values`, `test_the_command_line_wins_over_the_config_file`, `test_a_bad_config_file_is_refused`, `test_a_config_key_of_another_command_is_unknown`, `test_an_unreadable_config_file_does_not_echo_its_content`, `test_any_parser_error_is_exit_2_without_the_content`, `test_a_repeated_config_key_is_refused` |
| Missing values, a bad `--as-of` date, `--dry-run` with `--check` and abbreviated options are refused | OPS-05, UI-05 | `test_a_missing_value_is_named`, `test_a_bad_as_of_date_is_refused`, `test_dry_run_and_check_together_are_refused`, `test_options_cannot_be_abbreviated`, `test_an_empty_value_is_refused` |
| A crash exits `2`, never `1` ("problems found"), and shows only the error class; text the console cannot show is escaped | OPS-05, C-06 | `test_an_unexpected_error_is_exit_2_and_named_by_class_only`, `test_a_path_the_console_cannot_show_does_not_crash` |
| An unknown argument is refused and its value is not repeated | OPS-05, C-06 | `test_an_unknown_argument_is_refused_without_its_value` (`test_checker_unknown_arguments.py`) |

## Course Checker rules CK-06, CK-10 and CK-11 (`libs/course_rules`), Release 1

Part of FR-C-03: **FR-C-03 is not complete.** The rules run on a B2 model supplied by the caller; no model builder
(FR-C-01), report (FR-C-04) or command uses them yet, and no B8.3 planted error has been run. Tests:
`modules/checker/tests/rules/test_rules_ck06_ck10_ck11.py`.

| Rule | PRD | Test(s) |
|---|---|---|
| A model is validated against B2 before any rule reads it; the rules do not change it | FR-C-03, B.0 rule 4 | `test_an_invalid_model_is_refused`, `test_the_rules_do_not_change_the_model` |
| Every finding is an error with a message and a fix hint; the contract examples give no finding | FR-C-03, UI-05 | `test_every_finding_is_an_error_with_a_message_and_a_fix`, `test_the_contract_examples_have_no_finding` |
| CK-06: a shared or wrongly formed idnumber is a finding; a missing one is not judged | FR-C-03, B1.2 rule 6 | `test_ck06_a_shared_idnumber_is_one_finding_naming_every_item`, `test_ck06_a_section_and_an_activity_may_not_share_an_idnumber`, `test_ck06_an_idnumber_in_the_wrong_form_is_a_finding`, `test_ck06_a_shared_invalid_idnumber_is_reported_for_both_reasons`, `test_ck06_missing_idnumbers_are_not_judged`, `test_ck06_two_identical_items_give_one_finding`, `test_ck06_holders_with_the_same_title_are_told_apart_by_section` |
| CK-10: a graded assignment without marking workflow is a finding; unknown is `not checked`; an ungraded assignment is not judged | FR-C-03, B1.2 rule 4, C-09 | `test_ck10_a_graded_assignment_without_marking_workflow`, `test_ck10_an_assignment_without_idnumber_is_named_by_title_and_section`, `test_ck10_an_item_without_title_is_still_named`, `test_ck10_an_ungraded_assignment_is_not_judged`, `test_ck10_an_unknown_marking_workflow_is_not_checked`, `test_ck10_a_package_model_is_not_checked` |
| CK-11: an H5P activity with a grade item is a finding | FR-C-03, B7 | `test_ck11_a_practice_activity_with_a_grade_item`, `test_ck11_judges_only_h5p`, `test_ck11_also_applies_to_a_package_model` |

## Course Checker rules CK-03, CK-04, CK-05, CK-09 and CK-13 (`libs/course_rules`), Release 1

Part of FR-C-03: **FR-C-03 is not complete** (CK-01, CK-02, CK-07, CK-08, CK-12 are not built; no model builder,
report or command; no B8.3 planted error has been run). Tests:
`modules/checker/tests/rules/test_rules_ck03_04_05_09_13.py`.

| Rule | PRD | Test(s) |
|---|---|---|
| CK-03: the graded sum equals an independent target, as exact decimals; a package without one uses 100, a backup without one is `not checked` | FR-C-03, B1.2 rule 3 | `test_ck03_a_backup_without_a_target_is_not_checked`, `test_ck03_compares_the_graded_sum_with_the_target`, `test_ck03_a_package_without_a_target_uses_100`, `test_ck03_and_ck09_compare_exact_decimals`, `test_ck03_and_ck09_never_compare_a_float` |
| CK-04: a completion condition on a missing activity, or on a previous activity that does not exist | FR-C-03 | `test_ck04_a_condition_on_a_missing_activity`, `test_ck04_previous_activity_that_resolves_to_nothing` |
| CK-05: items that wait for each other; a circle with a way out, or one that waits for passed or failed, is `not checked`, and every item left over from a proven circle is listed | FR-C-03 | `test_ck05_the_unproven_message_also_names_passed_and_failed`, `test_ck05_an_item_beside_a_circle_still_gets_a_result`, `test_ck05_two_sections_that_wait_for_each_other`, `test_ck05_an_item_that_waits_for_itself`, `test_ck05_a_circle_with_a_way_out_is_not_proven`, `test_ck05_waiting_for_not_complete_is_no_circle`, `test_ck05_a_circle_that_waits_for_passed_or_failed_is_not_proven`, `test_ck05_an_item_of_a_larger_circle_is_not_dropped` |
| CK-09: a graded assignment without a marking table that adds up to its points; ungraded is `not checked` until the B1.3 contract change (guide, issue #112, 5 December 2026). A protected item is `not checked` (guide, issue #112, 7 December 2026). A Scale assignment cannot yet be told from a points one: B2 has no grade type | FR-C-03, B1.3, B1.4 | `test_ck09_a_protected_item_is_not_checked`, `test_ck09_points_that_differ_a_missing_table_and_no_total`, `test_ck09_an_ungraded_assignment_is_not_checked` |
| CK-13: an activity named in an unlock rule has no completion tracking | FR-C-03, B1.2 rule 5 | `test_ck13_a_waited_for_activity_without_tracking` |

## Shared database migrations (`libs/db_migrate`), Release 1

Decision record `docs/decisions/0024-shared-migrations-layout-and-driver.md`. The tests in `test_postgres.py` skip without
`TEST_DATABASE_URL`, and CI has no PostgreSQL. Student 1 ran them at `b26fc8f` on PostgreSQL 16.16 (23 passed);
**the changes to the SQL and to those tests since then have not run on a server.**

| Rule | PRD | Test(s) in `libs/db_migrate/tests/` |
|---|---|---|
| Migrations are versioned and reversible: names, numbering and a down file are enforced; shared runs first; `down` reverts one step of one area; a changed or missing applied migration is refused | OPS-07 | `test_shared_runs_first_then_modules_by_name_each_in_number_order`, `test_a_wrong_migration_folder_is_refused`, `test_up_applies_only_what_is_pending`, `test_down_reverts_the_newest_of_one_area_only`, `test_shared_cannot_be_reverted_while_a_module_is_applied`, `test_a_changed_applied_migration_is_refused`, `test_an_applied_migration_that_is_gone_is_refused` |
| The command line has `--dry-run`, `--check`, `--config` and an undo; the database address is never printed or read from the file | OPS-05, C-06 | `test_dry_run_changes_nothing`, `test_check_is_1_while_pending_and_0_when_done`, `test_down_needs_an_area_and_dry_run_reverts_nothing`, `test_a_missing_database_url_is_exit_2`, `test_a_database_error_is_exit_2_without_the_address`, `test_the_config_file_follows_decision_0020`, `test_up_names_what_was_applied_and_what_failed`, `test_down_check_speaks_about_the_revert`, `test_a_repeated_config_key_is_refused_and_nothing_runs`, `test_an_unknown_argument_is_refused_without_repeating_its_value` |
| The database tests refuse a database that is not empty | C-07 | `test_empty_guard.py` |
| On PostgreSQL: up, down, up; `shared.course_link` constraints; audit entries cannot be updated and always name the issuer (**skipped without a database**) | OPS-06, OPS-07, B3 | `test_up_down_up`, `test_course_link_refuses_what_decision_0015_forbids`, `test_audit_log_rows_cannot_be_changed`, `test_audit_log_needs_the_issuer`, `test_audit_log_allows_an_action_with_no_course` |

## Course-model comparison (`checker diff`), Release 1

Files: `modules/checker/checker/compare.py`, `compare_report.py`; tests in `modules/checker/tests/test_compare.py`,
on the B2 contract examples with small changes.

| Rule | Source | Test(s) |
|---|---|---|
| Sections match by number and activities by idnumber; internal ids never count; an item that cannot be matched is listed, not guessed | FR-C-05; design §3.7; decision 0003 #4, #14 | `test_internal_ids_are_never_compared`, `test_previous_activity_equals_the_activity_it_means`, `test_an_activity_that_cannot_be_matched_is_listed_not_guessed`, `test_added_removed_and_moved_activities`, `test_a_changed_order_names_only_the_item_that_moved`, `test_a_renumbered_section_is_removed_and_added` |
| Structure, rules and points are compared, sections included; dates in unlock rules count; points are exact | FR-C-05; Student 1, 8 December 2026 | `test_each_activity_field_is_compared`, `test_section_fields_are_compared`, `test_a_changed_date_in_an_unlock_rule_is_a_difference`, `test_an_unlock_rule_on_another_activity_is_a_difference`, `test_points_are_compared_exactly`, `test_course_name_completion_setting_and_target`, `test_criteria_and_badges` |
| What cannot be compared is listed with a reason and is never called equal by guess | Design §3.7 | `test_what_one_model_does_not_say_is_not_compared`, `test_media_is_compared_only_between_the_same_kind_of_input`, `test_a_reference_to_nothing_is_not_compared_and_not_equal_by_guess`, `test_a_database_id_in_a_rule_is_ignored_and_said` |
| Exit 0, 1 or 2; JSON on request; an error never quotes the file; a token in a media address is not printed | OPS-05, SEC-06 | `test_exit_0_when_equal_and_1_when_not`, `test_json_output_has_a_summary_and_hides_a_token`, `test_a_file_that_cannot_be_compared_is_exit_2_without_its_content`, `test_the_models_are_not_changed` |

Not claimed: no model built from a real course has been compared (the model builders are not merged), and B2
holds no body text, marking-table rows or submission types.

## Course Checker rules CK-07 and CK-08 (`libs/course_rules`), Release 1

Files: `ck07.py`, `ck08.py`, `references.py`; tests in
`modules/checker/tests/rules/test_rules_ck07_ck08.py`, on small made-up B2 models.

| Rule | Source | Test(s) |
|---|---|---|
| CK-07: a protected item that is missing, duplicated or changed (type, title, visibility, unlock rules, completion, points) is a finding; `cmid`s are never compared between the two models; a database id in an unlock condition is not compared | FR-C-03; design §3.4; decision 0003 #4, #9, #21 | `test_an_unchanged_course_passes_although_every_cmid_differs`, `test_changed_points_are_reported_with_old_and_new_value`, `test_each_compared_field_gives_a_finding`, `test_an_unlock_rule_pointing_at_another_activity_is_a_change`, `test_a_grade_condition_id_cannot_be_compared_between_models`, `test_a_visibility_the_model_does_not_carry_is_not_checked`, `test_a_missing_protected_item_is_reported`, `test_a_duplicated_protected_item_is_reported`, `test_a_configured_protected_idnumber_is_judged_too` |
| CK-07: the template's completion criteria and badges are matched by type and idnumber (badges by name); added or removed is a finding; a course's own extra badges are not judged | FR-C-03; PRD B1.4; design §12 item 25 (c) | `test_an_added_or_removed_criterion_is_a_change`, `test_a_missing_or_changed_template_badge_is_reported`, `test_an_extra_badge_of_the_course_is_not_judged` |
| CK-07 without a template, with a template that lacks the item, or on a package says what was not compared | Decision 0003 #21; PRD B1.4 | `test_without_a_reference_model_the_comparison_is_not_checked`, `test_a_template_without_the_item_cannot_judge_a_change`, `test_a_package_is_not_checked_because_it_may_not_hold_protected_items`, `test_an_invalid_reference_model_stops_the_run`, `test_the_models_are_not_changed` |
| CK-08: only a reference that is present and names nothing is a finding, one per criterion; CK-07 does not report it again | FR-C-03; design §3.4, §12 item 25 | `test_only_a_present_reference_to_nothing_is_reported`, `test_a_broken_criterion_belongs_to_ck08_alone`, `test_a_deleted_protected_activity_gives_one_finding_from_each_rule` |
| A course not made from the template, a package, or a backup without the data is "not checked", never a pass | Guide, PR #61, answer A7 (B8.2 README) | `test_a_course_that_never_held_the_template_is_not_applied`, `test_a_template_given_for_such_a_course_reports_what_is_missing`, `test_a_package_has_no_criteria_to_check`, `test_a_backup_without_completion_says_what_was_not_checked` |

Checked by hand on 7 December 2026, not by a test (the backups are not in Git, and the `.mbz`
builder that read them is not merged): the B8.3 CK-07 and CK-08 variants each give their one
planted finding with the B8.1 template as reference; the merged baseline gives none; the B8.2
sample and its variants, run without a reference, are "not checked" for both rules.

Not claimed:

- No command calls the rules; there is no `--reference-model` option yet.
- A change to a protected item's description or files is not seen: B2 does not hold them.
- A criterion whose `cmid` and `idnumber` name two different existing activities is not a finding.
- A badge criterion that names an activity is not verified on a real backup.
- Without a template, a course that lost every protected item is "not checked", not "missing".
- The reason codes `no_reference_model`, `reference_lacks_item`, `no_protected_items` and
  `no_criteria` are proposals, like the others of design §3.6.

## Video service skeleton (`modules/video`), Release 3

Files: `modules/video/video/`, `modules/video/Dockerfile`, `compose.yaml`, tests in `modules/video/tests/`.
Skeleton only: **no Video feature requirement (FR-V) is claimed here.** On 7 December the image build, `docker compose up`,
both container health checks and `GET /health` were run **on the author's Windows laptop** (Docker Engine 29.9.2). The first run
failed to build (`useradd video`: the base image already has that group), which the user name `learnops` fixes
(`test_the_image_user_does_not_reuse_a_group_of_the_base_image`). **NOT VERIFIED on the lab tools host.**

| Rule | PRD | Test(s) |
|---|---|---|
| `compose.yaml` has `video-web` and `video-worker`, each with a health check; only the web port is published, on `127.0.0.1` only; no secret in the file | OPS-01 | `test_compose_has_a_video_web_and_a_video_worker_service`, `test_both_services_have_a_health_check`, `test_only_the_web_service_publishes_a_port_and_only_on_localhost`, `test_no_secret_value_is_written_into_the_compose_file`, `test_the_host_port_default_does_not_collide_with_studio` |
| `video-web` can sit behind a proxy that serves it under a path prefix: `VIDEO_ROOT_PATH` and `VIDEO_FORWARDED_ALLOW_IPS` go to `uvicorn`, off by default, never `*` | OPS-01 | `test_the_path_prefix_and_the_trusted_proxy_are_optional_settings`, `test_forwarded_headers_are_never_trusted_from_every_address`; by hand on the tools machine, 17 December 2026: `/video/app` redirected to `https://<host>/video/app/`, `/video/app/` and `/video/health` answered 200 through nginx and a mentor launch from Moodle through the gateway opened the Video app at `/video/app/` ; the learner refusal was checked by Shraddha on the gateway on 18 December 2026 (403 `launch_role`) |
| Uploads work behind a path prefix: `/uploads-auth` strips `VIDEO_ROOT_PATH` plus `/uploads/`, `tusd` uses `VIDEO_TUSD_BASE_PATH` (default `/uploads/`), and the smoke test accepts a base address with a prefix | OPS-01, FR-V-01 | `test_behind_a_prefix_the_owner_may_resume_look_at_or_stop_their_upload`, `test_behind_a_prefix_someone_elses_upload_still_looks_like_no_upload`, `test_the_prefix_is_part_of_the_address_that_is_checked`, `test_the_upload_path_of_tusd_follows_the_prefix_setting`, `test_a_path_prefix_in_the_base_address_is_kept_and_the_origin_has_no_path`, `test_behind_a_prefix_the_upload_follows_the_location_without_the_prefix`, `test_a_location_outside_the_prefix_fails_the_upload` ; by hand on the tools machine, 18 December 2026, through nginx with the `/video/lti/session` rule: a 123 MB, a 700 MB (with `video-tusd` restarted at about half: resumed, not restarted) and a 3.7 GB upload each gave an identical SHA-256, and the smoke test passed its first five steps (speech steps not run; its cleanup is too early without a speech service, noted as a follow-up) (**NOT VERIFIED:** a cut other than a `video-tusd` restart, files above 4 GB) |
| Configuration comes from `VIDEO_*` environment variables with safe defaults; a bad value is refused with a message that names the variable and says what to set; other modules' variables are ignored | OPS-02, UI-05 | `test_defaults_when_nothing_is_set`, `test_values_are_read_from_the_environment`, `test_a_bad_value_is_refused_and_the_message_names_the_variable`, `test_an_empty_value_counts_as_not_set`, `test_other_modules_variables_are_ignored` |
| Every `VIDEO_*` variable the code or Compose reads is in `.env.example`, and none is a secret | OPS-02, C-06 | `test_every_variable_the_module_reads_is_in_env_example`, `test_env_example_holds_no_secret_for_this_module` |
| The web service and the worker answer `GET /health` with status, service and version | OPS-03 | `test_health_returns_status_service_and_version`, `test_the_worker_health_route_reports_status_service_and_version`, `test_the_worker_health_server_answers_only_health` |
| Logs are JSON with request id, action, status, duration, and empty `user` and `course` until LTI exists; fields off the allow-list and exception text never appear | OPS-04 | `test_each_line_is_one_json_object_with_the_required_fields`, `test_fields_that_are_not_on_the_allow_list_are_dropped`, `test_an_exception_logs_its_class_only_never_its_text`, `test_the_level_filters_lines`, `test_configuring_twice_does_not_duplicate_lines` |
| The access log holds the route template, never the path, query string or headers; a valid request id is kept and an invalid one replaced; an unhandled error is a 500 logged by class only | OPS-04, SEC-03 | `test_every_request_is_logged_with_id_action_and_status`, `test_query_strings_and_headers_never_reach_the_log`, `test_an_unknown_path_is_logged_as_unmatched_without_the_path`, `test_an_unhandled_error_is_a_500_and_the_log_has_the_class_not_the_text`, `test_a_valid_request_id_is_kept_and_an_invalid_one_is_replaced` |
| The image runs uvicorn without its own access log and not as root; no interactive docs; no media route exists, so nothing under `.pending/` or `.trash/` can be served | OPS-04, design §9 | `test_the_image_starts_uvicorn_without_its_own_access_log`, `test_the_image_does_not_run_as_root`, `test_the_interactive_docs_are_not_exposed`, `test_the_skeleton_serves_no_media_and_no_pending_or_trash_paths` |
| The worker is a separate process and Compose service (the job queue is in its own section below) | OPS-10 | `test_the_worker_stops_cleanly_when_asked` shows only a clean stop |
| Process behaviour found in the peer review of the Studio skeleton (#296), which this skeleton follows: uvicorn's lines are JSON and its access log is off; the worker refuses any argument (exit 2) without repeating it; a busy health port or a bad setting ends with one JSON line and exit 2, no traceback; Compose passes the worker health port through | OPS-02, OPS-04 | `test_video_process.py`: `test_uvicorn_lines_are_written_as_json_and_its_access_log_is_off`, `test_the_worker_refuses_an_argument_instead_of_starting`, `test_a_busy_health_port_ends_with_the_message_and_exit_code_2`, `test_a_bad_setting_ends_with_the_message_and_exit_code_2`, `test_compose_passes_the_worker_health_port_through` |
| The README gives install, configure, run, check and undo steps | OPS-09 | Read by a reviewer; no test |

## Shared storage adapter (`libs/media_storage`), Release 3

Files: `libs/media_storage/`, tests in `libs/media_storage/tests/`. Moved from `modules/video/video/storage` so that Video and
Studio share it (guide, issue 112, 10 December 2026); the interface is unchanged. The Video chapters, captions and summary steps use it. **NOT VERIFIED:** the S3 backend ran only against a fake client (`fake_s3.py`), not a real bucket.
The two symlink tests skip on a Windows machine without symlink rights; they run in CI.

| Rule | PRD | Test(s) |
|---|---|---|
| The backend is chosen by `<PREFIX>_STORAGE` (Video: `MEDIA_STORAGE`); `local` is the default; the S3 settings are ignored by the local backend; a wrong or missing value is refused with a message that names the variable | FR-V-12, EXT-04, OPS-02, UI-05 | `test_local_is_the_default_with_the_documented_root`, `test_the_local_backend_is_chosen_by_configuration`, `test_the_s3_backend_is_chosen_by_configuration`, `test_a_bad_setting_is_refused_and_the_message_names_the_variable`, `test_the_s3_settings_are_ignored_by_the_local_backend` |
| Both backends behave the same: round trip, replace, exists, delete (repeatable), move, list by whole folders, missing key, size cap for `read_bytes` | FR-V-12, EXT-04 | `test_storage_contract.py` (every test runs on both backends) |
| A key is a relative path only: full URLs, absolute paths, `..`, backslashes, drive or scheme prefixes, empty parts and non-text are refused before any storage access, and the key is not echoed | C-08, OPS-04 | `test_anything_else_is_refused_before_any_storage_is_touched`, `test_a_key_that_is_not_text_is_refused`, `test_the_error_does_not_repeat_the_key`, `test_every_method_refuses_a_bad_key` |
| Nothing under `.pending/` or `.trash/` is servable as media | design section 9, C-09 | `test_nothing_under_pending_or_trash_is_servable_as_media`, `test_normal_keys_are_servable`, `test_an_invalid_key_is_not_servable` |
| Local writes are atomic: a failed write leaves the old content and no temporary file; a symlink out of the root is refused for reads, writes and listing | C4.5, SEC-05 | `test_a_failed_write_leaves_no_partial_file_and_no_temporary_file`, `test_a_symlink_that_leaves_the_root_is_refused`, `test_listing_does_not_follow_a_symlink_out_of_the_root`, `test_temporary_files_are_never_listed` |
| Large files are streamed (S3 multipart upload, chunked local copy), never held in memory | FR-V-01 (4 GB) | `test_a_file_round_trips_and_is_streamed_not_held_in_memory`, `test_a_large_file_goes_through_the_streaming_upload` |
| S3 errors are reported by their short code only; a failed copy does not delete the source; long listings are read page by page; the real client is built for an S3-compatible endpoint (path-style) without network | FR-V-12, OPS-04 | `test_a_service_error_is_a_storage_error_named_by_its_code_not_its_text`, `test_a_failed_copy_does_not_delete_the_source`, `test_a_long_listing_is_read_page_by_page`, `test_the_real_client_is_built_for_an_s3_compatible_endpoint_without_network`, `test_a_failed_managed_upload_is_a_safe_storage_error`, `test_a_failed_managed_download_is_a_safe_storage_error_and_leaves_no_file`, `test_a_failed_managed_copy_is_a_safe_storage_error_and_keeps_the_source` |
| Secrets stay out of `repr`, `str` and error messages; error messages show no root folder | C-06, OPS-04 | `test_secrets_stay_out_of_repr_and_str`, `test_a_secret_never_appears_in_an_error_message`, `test_error_messages_do_not_show_the_root_folder` |
| Another module can use the adapter with its own prefix and root, without reading Video's variables; only `MEDIA` has a default root, so any other prefix must set its own; a bad prefix is refused; store error texts name no module's variable | FR-V-12, OPS-02, UI-05 | `libs/media_storage/tests/test_storage_prefix.py` |
| Every `MEDIA_*` variable the adapter reads for Video is in `.env.example`; the secret ones hold a placeholder | OPS-02, C-06 | `modules/video/tests/storage/test_storage_env_example.py` |
| The Video image copies `libs/media_storage` and `libs/media_paths` | OPS-01 | `modules/video/tests/test_video_dockerfile.py` (**NOT VERIFIED:** no image built; Docker engine was not running) |
| README with install, configure, use, check and undo | OPS-09 | Read by a reviewer; no test |

## Video transcode step (FR-V-03), Release 3

`modules/video/video/transcode/` makes `720p.mp4`, the optional `360p.mp4` and `poster.jpg` from one
uploaded file. It calls ffmpeg and ffprobe as separate programs through one replaceable runner. Every
test below uses a **fake runner**: nothing was run against a real ffmpeg, so output quality, codec
flags and timing are **NOT VERIFIED** until the tools host exists and design question Q10 (the LGPL
build) is answered. It is not connected to a job queue or a web page yet.

| Rule | PRD | Test(s) |
|---|---|---|
| `720p.mp4` is 1280x720 H.264 with AAC; `360p.mp4` is 640x360 and is made only when `FEATURE_LOWRES_360P=true`; `poster.jpg` is one frame 10 % in | FR-V-03, B6.2 | `test_720p_command_is_exact_size_with_chosen_encoder_and_aac`, `test_360p_command_is_640_by_360`, `test_writes_360p_only_when_flag_on`, `test_poster_is_one_frame_ten_percent_in`, `test_audioless_source_maps_no_audio` |
| "When needed": a source already 1280x720 H.264 (yuv420p, square pixels, not rotated) with AAC is not re-encoded; its streams are rewritten as a faststart MP4 | FR-V-03 | `test_a_source_already_720p_h264_aac_is_remuxed_not_re_encoded`, `test_a_compliant_source_is_remuxed_not_re_encoded`, `test_720p_with_another_audio_codec_is_transcoded`, `test_720p_with_another_video_codec_is_transcoded`, `test_a_compliant_matroska_source_is_rewritten_as_mp4`, `test_a_720p_h264_picture_a_browser_cannot_show_as_is_is_transcoded` |
| Outputs are made in a temporary folder, checked, then moved in; a failure exposes nothing, keeps earlier files and leaves no temporary folder; a re-run overwrites only its own three files; if one move fails, the earlier files are put back (and kept in the temporary folder if they cannot be) | C4.5, C4.8 | `test_leaves_no_temporary_folder_behind`, `test_ffmpeg_failure_exposes_nothing_and_hides_paths`, `test_failure_keeps_earlier_good_outputs`, `test_an_empty_output_is_a_failure`, `test_output_that_is_not_720p_is_rejected`, `test_rerun_overwrites_only_its_own_outputs`, `test_a_failed_save_restores_every_earlier_output`, `test_a_failed_first_save_leaves_no_partial_result`, `test_earlier_files_are_kept_when_they_cannot_be_put_back` |
| An output must be H.264 at its size, with AAC audio (720p and 360p) | FR-V-03 | `test_an_output_with_the_wrong_audio_is_rejected` |
| Commands are argument lists with a time limit, never shell strings; error messages show no path or ffmpeg text | OPS-04, UI-05, SEC-05 | `test_the_command_is_a_list_never_a_shell_string`, `test_subprocess_runner_runs_a_program_and_reports_a_missing_one`, `test_subprocess_runner_stops_a_program_that_runs_too_long`, `test_failure_exits_2_with_a_message_and_no_traceback` |
| The command line has `--dry-run`, `--check` (0 present, 1 missing) and `--config`; errors exit 2 | OPS-05, C-05 | `test_dry_run_says_what_it_would_do_and_writes_nothing`, `test_check_exits_1_when_outputs_are_missing_and_0_when_present`, `test_check_changes_nothing`, `test_dry_run_and_check_together_exit_2`, `test_config_file_names_the_options`, `test_the_command_line_wins_over_the_config_file`, `test_a_hostile_config_file_changes_nothing_and_shows_nothing_from_it`, `test_a_wrong_option_is_not_repeated` |
| A set video bitrate (PROPOSED: 1500k and 600k) | FR-V-03 | `test_each_size_has_a_set_video_bitrate` |
| A published lesson's video is not replaced | C-09 | `test_a_published_lesson_is_not_replaced` |
| The encoder is a setting with no default, so the GPL `libx264` cannot ship by accident (design Q10); every variable is in `.env.example` | CLAUDE.md §2.10, OPS-02 | `test_missing_encoder_setting_exits_2_and_names_the_variable`, `test_bad_settings_are_rejected`, `test_transcode_env_example.py` |
| README with install, configure, use, check and undo | OPS-09 | Read by a reviewer; no test |

## `libs/moodle_ws` course lookup (support for FR-C-09 and FR-G-01)

Neither requirement is implemented by this helper. The test answers follow the Moodle 5.3 source.
On 7 December 2026 a lookup by id, by shortname and of a missing id was run once by hand on the
Moodle 5.3 lab over the lab-only plain-http setting; shortnames with `&`, `<` or `>` were not tried.

| Rule | Source | Test |
|---|---|---|
| One course by id or shortname, never by idnumber; only `field` and `value` are sent | B4 §2b; FR-C-09, FR-G-01 (support) | `libs/moodle_ws/tests/test_courses.py`: `test_lookup_by_id_sends_field_and_value`, `test_lookup_by_shortname_sends_field_and_value`, `test_unknown_fields_are_ignored` |
| Bad arguments are refused before anything is sent | B4 §2b | `test_courses.py`: `test_bad_arguments_are_refused_before_anything_is_sent` |
| `None` only for a well-formed empty answer; a malformed or different answer is refused | Agreed with the checker's owner | `test_courses.py`: `test_a_well_formed_empty_answer_is_none`, `test_a_malformed_answer_is_never_a_course_or_none`, `test_a_course_with_another_id_is_refused`, `test_a_course_with_another_shortname_is_refused` |

## Grading: submission content (`modules/grading`), Release 4

Files: `modules/grading/grading/submission_content.py`, tests in
`modules/grading/tests/test_submission_content.py`. This helper is one part of FR-G-01. The fetch
command and worker now compose it with the Moodle client, marking-table reader, report-file download
and submission-version storage. The complete grading fetch flow still needs end-to-end verification
against the Moodle 5.3 lab. The helper tests below cover its parsing behavior, not that full flow.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-01 (part), B1.5 rules 1 to 7: every shared submission vector gives its expected repository, demo and report, with the report's source and word count | `test_every_shared_vector_gives_its_expected_parts`, `test_all_twenty_vectors_are_run` | E5 step 4 (later) | Apply |
| FR-G-01 (part), B1.5 rule 5: editor HTML shaped like the Moodle 5.3 lab answers of 7 December 2026 (paragraph attributes, line breaks, one pasted paragraph not repaired, capital `<P>` and `<BR>`) | `test_a_paragraph_with_attributes_and_line_breaks`, `test_one_pasted_paragraph_is_not_repaired`, `test_capital_p_and_br_are_allowed` | — | Apply |
| FR-G-01 (part), B1.5 rule 4: a `Report:` section wins over a file; only `report.md` then `report.txt`, names exact; empty text misses every part | `test_a_report_section_wins_over_a_report_file`, `test_other_files_are_ignored_and_names_are_exact`, `test_empty_online_text_misses_every_part` | — | Apply |
| B1.5 "Not defined in v1": any other HTML element, any character reference (such as `&amp;`) and a no-break space in a report file are refused with a reason, and the message repeats no learner text. Following the B8.4 stand-in reader; a carriage return, an empty label value and trailing white space follow that reader and stay open | `test_undefined_html_is_refused_with_a_reason`, `test_a_no_break_space_in_a_report_file_is_refused`, `test_an_ampersand_in_plain_text_is_just_text`, `test_an_unknown_format_is_refused` | — | Analyse |
| A large submission (200,000 words) is read; 50,000 unclosed `<` are read in under half a second (review on #317) | `test_a_large_submission_is_read`, `test_many_unclosed_angle_brackets_are_read_quickly` | — | Apply |
| B1.5 rules 1 and 6: a label is matched in ASCII only, so a look-alike letter (long s, dotted capital I, combining dot, Kelvin sign) is not a label and does not crash the reader (review on #317) | `test_a_look_alike_label_is_not_a_label_and_does_not_crash` | — | Analyse |
## Video ffmpeg helper (FR-V-03, part only), Release 3

`modules/video/video/transcode/` `runner.py` and `probe.py`: one replaceable runner that starts ffmpeg
or ffprobe, and the ffprobe reader. **This part alone is not FR-V-03:** the transcode step is listed in
its own section above. Every test below uses a **fake runner** (or Python as the program): nothing was run against a
real ffmpeg, so the helper is **NOT VERIFIED** until the tools host exists and design question Q10
(the LGPL build) is answered.

| Rule | PRD | Test(s) |
|---|---|---|
| ffprobe's output is read into width, height, video and audio codec and length; a file without video, without length or with unreadable output is refused | FR-V-03 (part) | `modules/video/tests/transcode/test_transcode_helper.py`: `test_parse_probe_reads_codecs_size_and_duration`, `test_parse_probe_allows_no_audio`, `test_parse_probe_rejects_a_file_without_video`, `test_parse_probe_rejects_garbage`, `test_parse_probe_rejects_a_video_without_a_length`, `test_probe_runs_ffprobe_as_an_argument_list_and_reads_its_output` |
| Programs are started as argument lists with a time limit, never shell strings; a failure is an error that shows no path or ffprobe text | FR-V-03 (part); UI-05 | `test_transcode_helper.py`: `test_probe_runs_ffprobe_as_an_argument_list_and_reads_its_output`, `test_a_failed_ffprobe_is_a_safe_error_without_path_or_ffprobe_text`, `test_subprocess_runner_runs_a_program_and_reports_a_missing_one`, `test_subprocess_runner_stops_a_program_that_runs_too_long`, `test_subprocess_runner_refuses_an_empty_command`, `test_subprocess_runner_refuses_a_time_limit_that_is_not_positive` |

## Video captions step (FR-V-04), Release 3

`python -m video.captions <lesson>` (`modules/video/video/captions/`) takes the sound out of the
lesson's `720p.mp4` with ffmpeg, transcribes it through `model_interface.transcribe(audio_path,
language="en")` and writes `transcript.en.json` and `captions.en.vtt`. Every test uses a **fake
ffmpeg runner and the fake speech provider**. The step was **run for real on the lab on 19 Dec 2026** (a
generated tone video, the real ffmpeg and speech service; success and failure both left the scratch folder empty;
decision 0031, "Gate 2 results"). **NOT VERIFIED:** word accuracy, a long lesson, a SIGKILLed process. A real run needs `VIDEO_DATABASE_URL` to log the speech calls. The caption limits (42 characters
a line, 2 lines, 7 seconds) are **PROPOSED**, not set by the PRD.

**Call shape of `transcribe` for captions: decided by owner and peer, 7 December 2026** (point 1 of the
peer's proposal; the peer owns `libs/model_interface`:
[reply](https://github.com/narenccode/learnops/pull/324#issuecomment-7490513068),
[review](https://github.com/narenccode/learnops/pull/324#issuecomment-7490719107)). `audio_path` is a
local file, times count from the start of the original audio, and Video writes `transcript.en.json` and
builds `captions.en.vtt` itself.

| Rule | PRD | Test(s) |
|---|---|---|
| Both files are written; the transcript is valid against the B5 schema; `"en"` is asked for; the ffmpeg command is an argument list (16 kHz mono, output last) | FR-V-04, B5.4 | `modules/video/tests/captions/test_captions_step.py`: `test_writes_a_valid_transcript_and_captions`, `test_the_audio_command_is_an_argument_list_with_the_output_last` |
| The temporary audio and video copy are deleted after success and after every failure | FR-V-04; design §9 | `test_writes_a_valid_transcript_and_captions`, `test_a_video_without_sound_is_refused_before_speech`, `test_an_ffmpeg_failure_writes_nothing_and_shows_no_path`, `test_a_speech_failure_keeps_the_old_files` |
| Never a partial result: an ffmpeg or speech failure writes nothing; a failed second write puts the old files back; a re-run copies the old files to `.trash/` before overwriting | C4.5, B5.2, C-05 | `test_an_ffmpeg_failure_writes_nothing_and_shows_no_path`, `test_a_speech_failure_keeps_the_old_files`, `test_a_failed_second_write_puts_everything_back`, `test_a_rerun_copies_the_old_files_to_trash_then_overwrites`, `test_two_reruns_in_the_same_second_keep_both_backups` |
| No sound track: refused before speech is called. Silent audio: empty transcript and a header-only caption file, with a warning | B5.4 | `test_a_video_without_sound_is_refused_before_speech`, `test_silent_audio_writes_an_empty_transcript_and_header_only` |
| A published lesson (`lesson.json`) is never changed; a missing `720p.mp4` is refused | FR-V-08, C-09 | `test_a_published_lesson_is_refused`, `test_a_missing_video_is_refused`; `modules/video/tests/captions/test_captions_cli.py`: `test_a_published_lesson_stops_run_and_dry_run_but_not_check` |
| Caption limits (PROPOSED): 42 characters, 2 lines, 7 seconds, also for a word longer than a line or longer than 7 s; captions in start order and never overlapping (speech that starts together is combined or shown one after another, no word dropped); `&`, `<`, `>` escaped. `--check` does not enforce these limits | FR-V-04 | `modules/video/tests/captions/test_captions_vtt.py`: all tests |
| `--dry-run` changes and calls nothing; `--check` is read only (exit 0 or 1); `--config` YAML, the command line wins, bad files and options exit 2 | C-05, OPS-05, decision 0020 | `modules/video/tests/captions/test_captions_cli.py`: all tests |
| ffmpeg settings from the environment; `FFMPEG_TIMEOUT_SECONDS` default 7200, a bad value is refused | OPS-02 | `test_ffmpeg_settings_come_from_the_environment` |
| A real run (no provider passed) sets up the PostgreSQL call logger from `VIDEO_DATABASE_URL` before any sound is taken out; without the address, or with the database down, it stops with exit 2 and a message that holds no address or password | B5.3, FR-V-04 | `test_captions_cli.py`: `test_a_real_run_without_a_database_address_stops_before_any_work`, `test_a_database_that_is_down_stops_the_run_and_shows_only_the_error_type`, `test_a_real_run_logs_its_speech_calls_to_the_database` |
| The pipeline gives the transcribe step `VIDEO_DATABASE_URL` and the `SPEECH_*` settings and nothing else of the secrets; the Compose worker passes the `SPEECH_*` settings, empty unless set | FR-V-04, SEC | `tests/jobs/test_job_runner.py`: `test_a_step_gets_only_the_settings_it_needs_and_a_time_limit`; `tests/test_video_compose_speech.py`: `test_the_worker_passes_the_speech_settings_and_they_are_empty_unless_set` |

## Video chapters step (FR-V-05, part only), Release 3

`python -m video.chapters` (`modules/video/video/chapters/`). **FR-V-05 is in part:** chapters are
drafted and written; mentor title editing and approval (C-09) are not built. Every test uses the
**fake model provider**: no real model was called, so the step is **NOT VERIFIED** with a real model.

**Call shape of `video_chapters`: decided by owner and peer, 7 December 2026.** The peer, who owns
`libs/model_interface`, proposed it; the Video owner agreed with the clarifications below
([reply](https://github.com/narenccode/learnops/pull/324#issuecomment-7490513068)), and the peer confirmed the
agreement ([review](https://github.com/narenccode/learnops/pull/324#issuecomment-7490719107)). Call:
`run("video_chapters", {duration_s, segments: [{start, end, text}]}, {chapters: [B6 chapter item]})`, prompt
`libs/model_interface/prompts/video_chapters/v1.md`.

- Video also checks that chapters are in order and do not overlap (B6.2).
- When the chapter rules fail or the list is empty, Video calls `run()` once more before failing: at most 4 model
  calls. Nothing is repaired silently.
- Only `start`, `end` and `title` are written.
- The task is registered on first use, not at import.
- Segments are sorted by `start` and blank ones left out. No name fields or paths are sent; spoken text can contain
  names (`docs/data-map.md`).
- For the summary task (FR-V-06, not built yet): at most 4000 characters.

| Rule | PRD | Test(s) |
|---|---|---|
| Chapters come from the transcript through the model interface and are written as `[{start, end, title}]` only; the output says it is an AI draft | FR-V-05, B5.1, B6.2, C-09 | `modules/video/tests/chapters/test_chapters_step.py`: `test_writes_valid_chapters_as_a_draft` |
| Contract test of the `video_chapters` call shape: the task is registered once under that name; a fake-provider run through the step writes a `chapters.json` that matches `contracts/chapters.v1.schema.json` itself. The call shape is **decided by owner and peer** (below) | FR-V-05, B5.1, B6.2 | `modules/video/tests/chapters/test_chapters_contract.py`: `test_video_chapters_is_registered_once_under_its_name`, `test_the_written_file_matches_the_chapters_contract` |
| A transcript whose estimated size is over `VIDEO_CHAPTERS_INPUT_BUDGET` (default 4000; empty means default; under 500 or not a whole number is refused in words) is sent as equal time blocks with their first 30 words, in order, without overlap, deterministic; one that fits is sent unchanged; `--dry-run` says "condensed"; the worker passes the variable | FR-V-05, G-7, UI-05 | `modules/video/tests/chapters/test_chapters_condense.py` (all tests), `test_video_compose_model.py` |
| The same for the summary call: over `VIDEO_SUMMARY_INPUT_BUDGET` (default 20000) the transcript is condensed to time blocks; its own setting is not read by the chapters step; the worker passes each setting to its own step only; the dry-run says "condensed" | FR-V-06, G-7, UI-05 | `modules/video/tests/summary/test_summary_condense.py` (all tests), `test_video_compose_model.py` |
| Without `--duration-s`, no chapter ends after the shorter of the transcript's length and the length of `720p.mp4`, so a lecture whose sound runs a little past the picture still gets `lesson.json`; an unreadable video leaves the transcript's length | FR-V-05, B6.2 | `test_the_video_length_limits_the_chapters` |
| Segments are sorted by `start`, blank ones left out, no word timings sent | B5.4 | `test_segments_are_sorted_and_blank_ones_left_out_before_sending` |
| An empty, missing or invalid transcript stops the step before any model call | FR-V-05, B5.4, UI-05 | `test_a_transcript_without_speech_stops_before_any_model_call`, `test_a_bad_transcript_stops_before_any_model_call`, `test_a_missing_transcript_is_an_error` |
| Chapters that break the B6.2 rules, end past the video length or are an empty list: one more run, then a clear error; nothing written, old file kept | B5.2, B6.2 | `test_broken_chapter_rules_get_one_more_run`, `test_broken_rules_twice_is_a_clear_error_and_the_old_file_stays`, `test_duration_option_is_the_limit_instead_of_the_transcript` |
| Output that breaks the schema is retried by `model.run()` only (no second retry here); a provider failure writes nothing | B5.2 | `test_output_that_breaks_the_schema_is_not_retried_a_second_time`, `test_a_provider_failure_writes_nothing`, `test_outside_a_test_run_the_missing_model_connection_is_a_clear_error` |
| A published lesson (`lesson.json` exists) stops the step and `--dry-run` before any model call and changes nothing; `--check` still works | C-09 | `test_a_published_lesson_stops_before_any_model_call_and_changes_nothing`, `test_check_still_works_for_a_published_lesson` |
| A re-run overwrites its own output after keeping the old copy under `.trash/` (undo) | C4.5, C-05 | `test_a_rerun_overwrites_after_keeping_the_old_copy_in_trash`, `test_two_reruns_in_the_same_second_keep_both_backups` |
| `--dry-run`, `--check`, `--config` (command line wins), bad options and lesson keys refused | OPS-05, C-05, C-08 | `test_dry_run_reads_the_transcript_but_calls_no_model_and_writes_nothing`, `test_check_is_read_only_and_reports_problems`, `test_config_file_supplies_options_and_the_command_line_wins`, `test_a_bad_config_file_is_refused`, `test_bad_options_are_refused`, `test_a_lesson_outside_the_served_folders_is_refused`, `test_a_hostile_config_file_changes_nothing_and_shows_nothing_from_it`, `test_an_unexpected_error_is_exit_2_without_its_text` |

## Course Studio skeleton (OPS-01 to OPS-04, OPS-09), Release 2

Files: `modules/studio/studio/`, `modules/studio/Dockerfile`, `compose.yaml`, `modules/studio/README.md`;
tests in `modules/studio/tests/`. Design: `docs/design/studio.md` section 13, row 1. Skeleton only: no
feature behaviour, no database, no LTI sign-in and no builds. Demo step: none yet; the harness smoke test
is added with the Release 2 harness extension. Bloom level: Develop (L3), PRD C1.12.

| Requirement | Test(s) | Notes |
|---|---|---|
| OPS-02 All configuration through environment variables; defaults and clear errors | `test_studio_config.py`: `test_defaults_when_nothing_is_set`, `test_values_are_read_from_the_environment`, `test_a_bad_value_is_refused_and_the_message_names_the_variable`, `test_an_empty_value_counts_as_not_set` | Messages name the variable and say what to set (UI-05) |
| OPS-02 `.env.example` lists every variable | `test_studio_env_example.py`: `test_every_variable_the_module_reads_is_in_env_example` | Scans the module code and `compose.yaml` |
| OPS-03 Each service exposes `GET /health` with status and version | `test_studio_web.py`: `test_health_returns_status_service_and_version`; `test_studio_worker.py`: `test_the_worker_health_route_reports_status_service_and_version`, `test_the_worker_health_server_answers_only_health` | The worker's route is for its container health check; Compose does not publish its port (design says the worker takes no inbound requests: update proposed) |
| OPS-04 JSON logs to stdout with request id, user, course, action | `test_studio_logs.py`: `test_each_line_is_one_json_object_with_the_required_fields`; `test_studio_web.py`: `test_every_request_is_logged_with_id_action_and_status`, `test_a_valid_request_id_is_kept_and_an_invalid_one_is_replaced` | `user` (LTI `sub`) and `course` (LTI context id) are empty until LTI is wired |
| OPS-04 No secrets or file contents in logs | `test_studio_logs.py`: `test_fields_that_are_not_on_the_allow_list_are_dropped`, `test_an_exception_logs_its_class_only_never_its_text`; `test_studio_web.py`: `test_query_strings_and_headers_never_reach_the_log`, `test_an_unknown_path_is_logged_as_unmatched_without_the_path`, `test_an_unhandled_error_is_a_500_and_the_log_has_the_class_not_the_text`, `test_the_image_starts_uvicorn_without_its_own_access_log` | Allow-list of fields; route template instead of the raw path; uvicorn's own access line (raw path and query) is switched off |
| OPS-02, OPS-04 Process behaviour found in peer review of the skeleton | `test_studio_process.py`: `test_uvicorn_lines_are_written_as_json_and_its_access_log_is_off`, `test_the_worker_refuses_an_argument_instead_of_starting`, `test_a_bad_setting_ends_with_the_message_and_exit_code_2`, `test_compose_passes_the_worker_health_port_through`, `test_a_busy_health_port_ends_with_the_message_and_exit_code_2` | uvicorn lines are JSON; the worker refuses arguments without repeating them (it is not an OPS-05 CLI yet); a bad setting or a busy health port ends with exit code 2 and no traceback |
| OPS-01 One `docker compose up` starts the services | By hand, 2 December 2026: `docker compose up --build -d` built both images and started both services; `docker compose ps` showed both `healthy`; `GET /health` answered on `127.0.0.1:8000`; the worker's `/health` answered inside its container and its port is not published; the services run as a non-root user | **Partly met.** Only the Studio services exist in `compose.yaml`; other modules add theirs. Not an automated test |
| OPS-09 README with install, configure, run, check and undo | `modules/studio/README.md` has the five sections | Not tested by a program; the guide's adoption test reads it |

### Not met yet, and not verified

- The worker takes no jobs (queue mechanism, design section 12 item 12), and there is no database, so `compose.yaml` has no `db` service yet.
- The default `STUDIO_*` variables of the design that are not read yet (storage, limits, protected items) are added with the code that reads them.

## FR-S-04: the marking table as HTML (`libs/contracts/marking_table_html.py`), Release 2

Demo step: render the B1 example task body, show the HTML with `data-marking-table="v1"`, read it back,
then change one point and show the refusal. Bloom level: Apply. Not wired into a Studio service, the
preview or the `.mbz` build yet (FR-S-05, FR-S-06). **NOT VERIFIED:** the rendered table has not been
restored into Moodle; decision 0019 shows only that Moodle keeps the attribute and the comments.

| What is checked | PRD | Test(s) |
|---|---|---|
| Every task table of the B1 examples and the B8.2 course renders and reads back unchanged; the attribute and both marker comments are written; the `Check` column has one form | FR-S-04, B1.3, B8.2 | `test_every_example_and_sample_table_reads_back_unchanged`, `test_the_html_keeps_the_attribute_and_the_marker_comments`, `test_the_check_column_is_written_in_one_form` |
| Cell text cannot become markup | SEC-05 | `test_cell_text_is_never_read_as_markup` |
| No table, an unreadable table or a wrong points total is refused with what to do | B1.3, UI-05 | `test_points_that_do_not_add_up_are_refused`, `test_a_body_without_a_table_is_refused`, `test_an_unreadable_table_keeps_its_own_problem` |
| HTML with the markup an editor adds still reads; a changed shape is refused, not repaired; broken HTML gives an answer, not a crash; a footer row is refused and script or style text is not cell text (peer review of #314) | B1.3 | `test_html_as_an_editor_may_store_it_still_reads`, `test_html_without_a_marked_table_has_none`, `test_a_changed_table_is_refused_not_repaired`, `test_broken_html_is_an_answer_not_a_crash`, `test_a_row_in_the_table_footer_is_refused_not_counted`, `test_an_empty_table_footer_changes_nothing`, `test_script_and_style_text_is_not_cell_text` |

## FR-S-06: the `.mbz` writer (`modules/studio/studio/backup`), Release 2, part 1

Demo step: build the B8.2 sample course to a `.mbz`, list its files, open `moodle_backup.xml` and one `module.xml`, then
build it again and show the same bytes. Bloom level: Apply. The library is part 1; the queue and worker are part 2 (below).
The build route and `studio build` are later slices of FR-S-06, and `sections-only` is FR-S-07. **NOT VERIFIED:** the file has not been restored
into Moodle; the harness does that (design row 16).

| What is checked | PRD | Test(s) |
|---|---|---|
| A gzip tar, `.ARCHIVE_INDEX` first with the right count, sizes and folders, members in one fixed order, every file well-formed XML | FR-S-06, C1.5, decision 0028 | `test_the_archive_index_comes_first_and_counts_every_other_entry`, `test_the_index_gives_each_file_its_size_and_each_folder_a_question_mark`, `test_the_members_follow_one_fixed_order_with_a_folder_before_what_it_holds`, `test_every_file_is_well_formed_xml` |
| The same package and time give the same bytes; another time does not; the gzip header carries no time or name | FR-S-06 | `test_the_same_package_and_time_give_the_same_bytes`, `test_another_time_gives_other_bytes`, `test_the_gzip_header_holds_no_time_or_name` |
| The course-level files, section 0 and each section's and activity's files are present; sections keep their numbers and list their activities in order | C1.5, decision 0028 | `test_the_course_level_files_are_all_present`, `test_each_section_and_each_activity_has_its_files`, `test_section_zero_is_written_and_the_package_sections_keep_their_numbers`, `test_a_section_lists_its_activities_in_order_in_sequence` |
| Course names, section titles and activities in `moodle_backup.xml`; no site address; completion tracking on | C1.5, C-08 | `test_the_backup_xml_names_each_section_by_its_title_and_lists_each_activity`, `test_the_backup_xml_carries_the_course_names_and_no_site_address`, `test_the_course_file_names_the_course_and_turns_completion_on` |
| `module.xml` keeps Moodle's element order and the `idnumber`; completion is automatic on submit | C1.5, B1.2 rule 5 | `test_module_xml_keeps_moodles_element_order_and_the_idnumber`, `test_a_submit_completion_is_automatic_and_other_activities_have_none` |
| An assignment has its points, marking workflow, the chosen submission types, a grade item with the `idnumber` and maximum, and its marking table | C1.5, B1.2 rule 4, B1.3 | `test_the_assignment_has_points_marking_workflow_and_its_submission_types`, `test_only_the_chosen_submission_types_are_enabled`, `test_the_grade_item_has_the_idnumber_and_the_maximum`, `test_the_assignment_text_holds_the_marking_table` |
| A page and a label hold clean HTML | C1.5, SEC-05 | `test_a_page_holds_clean_html_and_the_standard_display_options`, `test_a_label_holds_its_text_as_its_intro`, `test_a_script_in_a_body_is_not_written` |
| A section opens after the previous task is complete, or on a start date in the given time zone; the first section is open; an unknown zone is refused | B1.2 rule 2 | `test_a_section_with_an_unlock_rule_requires_that_activity_to_be_complete`, `test_the_first_section_is_open`, `test_a_start_date_becomes_a_date_condition_in_the_given_time_zone`, `test_an_unknown_time_zone_is_refused` |
| A protected `idnumber`, a package with errors, an `h5p` or `url` activity, `sections-only` mode and a wrong marking table are refused by name; nothing is written | B1.4, C1.8, UI-05 | `test_a_protected_idnumber_is_refused_in_full_mode`, `test_a_package_with_validation_errors_is_not_built`, `test_an_h5p_activity_is_refused_by_name`, `test_a_url_activity_is_refused_until_b1_says_where_its_address_comes_from`, `test_sections_only_mode_is_not_built_yet`, `test_a_marking_table_that_does_not_add_up_is_refused` |
| Special characters in a title stay text; a character XML cannot hold is refused | SEC-05 | `test_special_characters_in_a_title_stay_text`, `test_a_character_xml_cannot_hold_is_refused_by_name` |
| A package whose assignments' points do not add up to `total_points` (100 when absent) is refused, with both numbers, together with any other problem; only assignments count and the sum is exact. The rule is `check_points_total` in `libs/contracts/course_rules.py`; `validate_package` does not call it (B8.3's CK-03 variant stays a valid B1 package and `points_total_not_checked` stays in the report). Agreed with the peer on #393 | B1.2 rule 3, FR-S-06 | `test_a_package_whose_points_do_not_add_up_is_refused`, `test_the_points_problem_is_named_with_the_other_problems` (Studio); `test_the_example_course_adds_up`, `test_a_total_that_differs_from_the_sum_is_reported`, `test_an_absent_total_means_100`, `test_only_assignments_count`, `test_an_assignment_without_points_counts_as_zero`, `test_the_sum_is_exact`, `test_every_other_total_is_reported`, `test_the_validator_does_not_call_it` (`libs/contracts/tests/test_points_total.py`) |

### Not met yet, and not verified

- A restore on Moodle 5.3: whether `.ARCHIVE_INDEX` is needed, whether a `nodeUID` is needed in the availability JSON, and whether
  the placeholder `original_wwwroot` is accepted. Section numbers are written as the package gives them; a full build of B8.2 has
  no sections 1 to 3, and the harness will show whether Moodle accepts that.
- The `url` activity: B1 has no field for its web address, so a `url` activity is refused until the guide says where it comes from.
- `studio build` and `sections-only` (FR-S-07): later slices. The build routes, the history and the download (FR-S-09) are Part 3 below.

### Part 1b: `sections-only` mode (FR-S-07, PRD B1.4; `backup/protected.py`, `course_model.py`, `files.py`)

Demo step: set `STUDIO_PROTECTED_SECTION=3`, change the sample package to `mode: sections-only` with the first week waiting for a
template task, and build it: the file holds only the listed weeks, and a week numbered 3 is refused by name. Bloom level: Apply.
**NOT VERIFIED:** that Moodle merges the file into the B8.1 template with its protected items, badge and completion criteria
unchanged (design test row 500; only the harness shows it, so the worker and the build route still refuse `sections-only`
until it has). B1.2 requires `unlock.after` on every listed section and allows it to name a template task; a backup cannot
carry that rule, so such a section is written without it and `unlocks_outside_package` lists it (set after the merge, checked
by CK-04). Item 13's collision rule is for the guide to confirm.

| What is checked | PRD | Test(s) |
|---|---|---|
| The file holds exactly the listed sections, with no section 0 (folder, index or settings); the index and the course still name themselves | FR-S-07, B1.4 | `test_a_sections_only_build_holds_exactly_the_listed_sections`, `test_there_is_no_section_zero_anywhere_in_the_file`, `test_the_index_lists_only_those_sections_and_the_course_still_names_itself` |
| No course completion criteria, no badge and no protected idnumber is written; the same package and time give the same bytes | FR-S-07, B1.4, C-04 | `test_no_course_completion_criteria_and_no_badge`, `test_no_protected_idnumber_is_written_anywhere`, `test_the_same_package_and_time_give_the_same_bytes` |
| A full build is unchanged by the new setting and still has section 0 and needs no protected section | FR-S-06 | `test_a_full_build_is_unchanged_and_still_has_section_zero`, `test_a_full_build_does_not_need_a_protected_section` |
| A section on the template's protected number is refused by name; without the setting a `sections-only` build says to set it | B1.4, module rule 2 | `test_a_section_on_the_protected_number_is_refused_by_name`, `test_without_a_protected_section_a_sections_only_build_says_to_set_it`, `test_a_sections_only_package_needs_the_template_s_protected_section` |
| A protected idnumber (a default or one the site adds) is refused in either mode | B1.4, module rule 2 | `test_a_protected_idnumber_is_refused_in_either_mode`, `test_an_idnumber_the_site_protects_is_refused_in_sections_only` |
| A build asked for in another mode than the package names is refused; a matching one builds | FR-S-06, FR-S-07 | `test_a_build_asked_for_in_another_mode_than_the_package_says_is_refused`, `test_a_mode_that_matches_the_package_builds` |
| A week that waits for a template task is written without that rule and listed by name; a full package lists none | B1.2 rule 2 | `test_a_week_that_waits_for_a_template_task_is_written_without_that_rule`, `test_the_sections_that_wait_for_the_template_are_listed_by_name`, `test_a_full_package_has_no_template_waits` |
| The second check on the finished files finds a protected idnumber, section 0 or the protected section, a completion criterion and a badge, finds nothing in a clean file, and runs before the file is written | FR-S-07, design section 4 | `test_a_clean_tree_has_no_findings`, `test_a_protected_idnumber_in_an_activity_is_found`, `test_section_zero_and_the_protected_section_are_found`, `test_a_course_completion_criterion_is_found`, `test_a_badge_is_found`, `test_the_check_runs_on_the_finished_tree_before_the_file_is_written` |
| `STUDIO_PROTECTED_SECTION` has no default, is read as a whole number from 1, and a bad value is refused naming the variable | OPS-02 | `test_the_protected_section_has_no_default_and_is_read_from_the_environment`, `test_a_bad_protected_section_is_refused_and_the_message_names_the_variable` |

### Part 2: the build queue and the worker (FR-S-06, FR-S-09 in part, OPS-10)

Demo step: add a `studio.build` row for a stored version, start the worker, watch the row become `generated` with a `.mbz`
under `builds/`, then add one for a package with an error and read its sentences. Bloom level: Apply. **NOT VERIFIED:** that a
generated file restores on Moodle 5.3 (only the harness shows it; `restore_state` stays `pending`), a worker on a second
host, and the `compose.yaml` wiring of the database and the storage folder. The SQL tests need `TEST_DATABASE_URL`, so **CI
skips them**; they were run by hand on PostgreSQL 16.

| What is checked | PRD | Test(s) |
|---|---|---|
| The oldest queued build is claimed first and becomes running with its worker and lease; the claim carries the mode and the stored version's path and hash | FR-S-06, OPS-10, design item 12 | `test_the_oldest_queued_build_is_claimed_first_and_becomes_running`, `test_a_claim_carries_the_mode_and_the_stored_version_to_build` |
| A live lease is respected; an expired one is taken again; the worker that lost it can no longer heartbeat or finish; a heartbeat extends the lease of its owner only | OPS-10, design item 12 | `test_a_running_build_with_a_live_lease_is_not_taken`, `test_a_build_whose_lease_ran_out_is_taken_again_by_another_worker`, `test_the_worker_that_lost_its_lease_can_no_longer_change_the_build`, `test_a_heartbeat_extends_the_lease_of_its_owner_only` |
| A build that keeps losing its worker is failed after 3 takes, with a sentence | OPS-10, UI-05 | `test_a_build_that_keeps_losing_its_worker_is_failed_and_not_tried_again` |
| A build another worker is claiming right now is passed over, not waited for; three workers at once never take the same build | OPS-10 | `test_a_build_another_worker_is_claiming_right_now_is_passed_over_not_waited_for`, `test_two_workers_at_once_never_take_the_same_build` |
| A generated build keeps its path, hash and size and waits for the restore test; a failed one keeps its sentences and no file | FR-S-06, FR-S-09, module rule 1 | `test_a_generated_build_keeps_its_file_and_waits_for_the_restore_test`, `test_a_failed_build_keeps_its_messages_and_no_file` |
| A queued build becomes a stored `.mbz` with the recorded hash; it is built from the stored version asked for, and the same time gives the same bytes; an empty queue is no work | FR-S-06, FR-S-09, C-08 | `test_a_queued_build_becomes_a_stored_mbz_that_waits_for_the_restore_test`, `test_the_file_is_built_from_the_stored_version_and_the_same_time_gives_the_same_bytes`, `test_the_build_is_of_the_version_that_was_asked_for_not_the_newest`, `test_an_empty_queue_is_not_work`, `test_the_time_zone_setting_decides_where_a_start_date_is_midnight` |
| A package the writer refuses, a stored zip that is not a zip, changed or missing, and a `sections-only` build fail with sentences and store nothing | FR-S-06, C1.8, UI-05 | `test_a_package_the_writer_refuses_fails_the_build_with_every_reason_and_stores_nothing`, `test_a_stored_zip_that_is_not_a_zip_fails_the_build_without_a_trace_of_its_content`, `test_a_stored_zip_that_no_longer_matches_its_hash_is_never_built`, `test_a_stored_zip_that_is_missing_fails_the_build`, `test_a_sections_only_build_is_failed_with_a_sentence_until_that_mode_exists` |
| A worker that lost its lease while building leaves no file and changes nothing | OPS-10 | `test_a_worker_that_lost_its_lease_while_building_leaves_no_file_and_no_change` |
| The log names the build and the outcome, never a path, the package text or an error's text | OPS-04 | `test_the_log_names_the_build_and_never_a_path_or_the_package_text`, `test_a_failing_poll_is_logged_without_its_text_and_the_worker_goes_on`, `test_an_unreachable_database_never_puts_its_address_or_password_in_the_log` |
| The worker takes the next job at once, waits only when the queue is empty, stops when asked, and without a database and storage takes no jobs and says so | OPS-10, OPS-03 | `test_the_next_job_is_taken_at_once_and_the_worker_waits_only_when_the_queue_is_empty`, `test_without_a_database_and_storage_there_is_no_work`, `test_a_worker_without_work_says_once_that_it_takes_no_jobs`, `test_with_a_database_and_storage_the_worker_has_work` |
| The lease migration: a running build has a worker and a lease, a generated one the hash of its file, a new build is unclaimed; down and up keeps the builds | OPS-07 | `test_a_running_build_has_a_worker_and_a_lease`, `test_a_generated_build_has_the_hash_of_its_file`, `test_a_build_starts_unclaimed_with_no_attempts`, `test_the_lease_migration_goes_down_and_up_and_keeps_the_builds` |
| The new settings default to 60 seconds, UTC and no extra protected idnumbers; a bad value is refused naming the variable | OPS-02 | `test_the_build_settings_default_to_a_minute_utc_and_the_two_protected_defaults_only`, `test_the_build_settings_are_read_from_the_environment`, `test_a_bad_build_setting_is_refused_and_the_message_names_the_variable`, `test_the_validation_config_adds_the_sites_protected_idnumbers_to_the_defaults` |
| The worker's account has only the grants the README lists, and each is needed; no `shared` and no `INSERT` | SEC-02, OPS-10 | `test_the_readme_has_a_block_of_worker_grants`, `test_a_build_runs_with_only_the_documented_grants`, `test_every_documented_worker_grant_is_needed` |

### Part 3: the build routes (`modules/studio/studio/builds_web.py`, `build_store.py`; FR-S-06 request side, FR-S-09, FR-S-10)

`POST /api/packages/{id}/builds`, `GET /api/packages/{id}/builds`, `GET /api/builds/{id}` and `GET /api/builds/{id}/download`.
Demo step: as a mentor, request a build of a stored package, watch it go from `queued` to `generated` in the build
list, and download it; a build the harness failed is refused. Bloom level: Apply. **NOT VERIFIED:** a download of a
file made by a real worker in a browser, the real account of a deployment, and that a downloaded file restores on
Moodle 5.3 (until `studio record-restore` exists every build stays "not restore-tested"). The history route is added to
design section 6 by this change. A build whose restore the harness failed is refused for download, where design section 5
proposes it stays downloadable for diagnosis (to be settled in review). The SQL tests need `TEST_DATABASE_URL`, so **CI
skips them**; they were run by hand on PostgreSQL 16.

| What is checked | PRD | Test(s) |
|---|---|---|
| No session is 401, a learner 403, another course's mentor 403, an administrator reaches any course; an unknown or malformed id is 404; a package without a version cannot be built | FR-S-10, SEC-02, EXT-07 | `test_no_session_is_a_401`, `test_a_learner_is_refused_and_nothing_is_read_or_written`, `test_a_mentor_of_another_course_is_refused`, `test_an_administrator_reaches_any_course`, `test_an_unknown_or_malformed_id_is_a_404`, `test_a_package_without_a_version_cannot_be_built` |
| A request needs the CSRF token and Origin before the package is looked up | SEC-09 | `test_a_request_needs_the_csrf_token_and_origin_before_the_package_is_looked_up` |
| A full build of the current version is queued with the person in the session as author; a repeat request returns the build already waiting | FR-S-06 | `test_a_mentor_asks_for_a_full_build_of_the_current_version`, `test_the_author_is_the_person_in_the_session`, `test_a_repeat_request_returns_the_build_that_is_already_waiting` |
| `sections-only` is refused until FR-S-07; an unknown mode, a body that is not JSON, too large or chunked is a 400, 413 or 411 | FR-S-07, SEC-05 | `test_sections_only_is_not_available_yet_and_nothing_is_asked_of_the_store`, `test_a_body_without_a_known_mode_is_a_400`, `test_a_body_over_the_cap_is_a_413_and_a_chunked_one_a_411` |
| Without the audit entry nothing is queued; a database that is down is a 503; without a store that builds the answer says to set the two settings | OPS-06, OPS-02 | `test_an_audit_entry_that_cannot_be_written_is_a_503_that_says_nothing_was_queued`, `test_a_database_that_is_down_is_a_503`, `test_without_a_store_that_builds_the_answer_is_a_503_that_names_the_fix` |
| A build is shown with its version, package hash, file hash and size, never its path; the view says whether it can be downloaded; a failure shows why; the history lists one package only | FR-S-09 | `test_a_generated_build_is_shown_with_its_hashes_and_without_its_path`, `test_the_view_says_whether_the_file_can_be_downloaded`, `test_a_failed_build_shows_why_and_a_failed_restore_shows_the_harness_message`, `test_the_build_history_lists_only_that_package_and_no_path`, `test_a_package_without_builds_has_an_empty_history` |
| The history is read a page at a time and every build is reached; a page size outside 1 to 200 is 400 `bad_limit`; a cursor that is not a build of this package is 400 `bad_cursor`; the course is checked before either (review of #471) | FR-S-09, SEC-02 | `test_the_history_is_read_a_page_at_a_time_and_every_build_is_reached`, `test_a_page_size_that_is_not_a_whole_number_in_range_is_a_400`, `test_a_cursor_that_is_not_a_build_of_this_package_is_a_400`, `test_the_course_is_checked_before_the_query`, `test_the_default_page_is_the_size_the_store_is_given` |
| A file the harness has not tested goes out named `-not-restore-tested`; one that restored has a plain name; one that failed its restore, or is queued, running or failed, is a 409 that says what to do | FR-S-09, module rule 1 | `test_a_build_the_harness_has_not_tested_goes_out_named_not_restore_tested`, `test_a_build_that_restored_goes_out_with_a_plain_name`, `test_a_build_that_failed_its_restore_is_refused_with_the_harness_message`, `test_a_build_without_a_file_is_a_409_that_says_what_to_do`, `test_a_failed_build_repeats_why_it_failed` |
| A file that no longer matches its hash is never sent; the temporary copy is removed after the answer and when the copy fails; the log holds neither the id, the key nor the content | FR-S-09, OPS-04 | `test_a_file_that_no_longer_matches_its_hash_is_a_500_and_nothing_is_sent`, `test_a_file_that_cannot_be_read_is_a_503_that_says_to_try_again`, `test_the_temporary_copy_is_removed_after_the_answer`, `test_the_temporary_copy_is_removed_when_the_copy_fails`, `test_the_log_names_the_request_and_never_the_file` |
| A request adds one queued row for the current version; a repeat while queued or running returns it, a finished build does not stop a new one; another mode or version is another build | FR-S-06, FR-S-09 | `test_a_request_adds_one_queued_build_for_the_current_version`, `test_a_second_request_for_a_queued_or_running_build_returns_it`, `test_a_finished_build_does_not_stop_a_new_request`, `test_another_mode_or_another_version_is_another_build` |
| Six requests at once make one build and one audit entry | OPS-10, OPS-06 | `test_requests_that_arrive_together_make_one_build` |
| The audit entry `build.request` is written with the build and holds ids only; a repeat writes none; one that cannot be written adds no build | OPS-06 | `test_the_audit_entry_is_written_with_the_build`, `test_a_repeat_request_writes_no_second_entry`, `test_an_audit_entry_that_cannot_be_written_adds_no_build` |
| A build is read with its version, course and reasons, or its file and restore result; the history is newest first and one package's | FR-S-09, FR-S-10 | `test_a_build_is_read_with_its_version_course_and_reasons`, `test_a_generated_build_is_read_with_its_file_and_restore_result`, `test_an_unknown_build_is_none`, `test_the_builds_of_a_package_are_listed_newest_first_and_only_its_own` |
| A history is read in pages by build time and id together: no build is skipped or repeated, builds made in the same instant included; a full last page has no empty page after it; a cursor of another package is refused | FR-S-09 | `test_the_history_is_read_a_page_at_a_time_and_every_build_is_reached`, `test_a_history_that_fills_its_last_page_exactly_has_no_empty_page_after_it`, `test_builds_made_in_the_same_instant_are_each_reached_once`, `test_a_cursor_that_is_not_a_build_of_this_package_is_refused`, `test_a_page_size_the_store_cannot_serve_is_a_programming_error` |
| The stored file is copied out when its hash matches; a changed file is removed and never handed out; a missing file is a storage failure | FR-S-09 | `test_the_stored_file_is_copied_out_when_its_hash_matches`, `test_a_stored_file_that_changed_is_removed_and_never_handed_out`, `test_a_stored_file_that_is_missing_is_a_storage_failure` |
| The web account's grants include only reading a build and queueing one, each needed (create, list, export, request, read, history) | SEC-02, OPS-07 | `test_the_create_flow_works_with_only_the_documented_grants`, `test_every_documented_grant_is_needed` |

## Course Studio database tables (`modules/studio/migrations`), Release 2

PRD OPS-07, §C1.5; supports FR-S-02 and FR-S-09, which are **not implemented**: no service reads or writes the
tables yet. Demo step: `up --dry-run`, `up`, `down studio`, `up`. Bloom level: Apply. The SQL tests need
`TEST_DATABASE_URL`, so **CI skips them**; they were run by hand on PostgreSQL 16. Not here: job queue columns
(lease, heartbeat) are migration `0002_build_lease` (FR-S-06 part 2, above); not here: a validation job table, database roles for the web service and retention.

| Rule | Source | Test(s) |
|---|---|---|
| The runner finds the migration after the shared ones; up, down and up work, and down removes only the `studio` schema | OPS-07 | `test_the_runner_finds_the_studio_migration_after_the_shared_ones`, `test_up_down_up_and_down_removes_only_the_studio_schema` |
| A slug has the B1 form and is used once per course; a course that has a package cannot be deleted | B1.1, design §5 | `test_a_slug_is_used_once_per_course`, `test_a_slug_that_b1_forbids_is_refused`, `test_a_course_link_that_has_a_package_cannot_be_deleted` |
| A version number is used once per package; the hash is SHA-256 hex; the author has an issuer and a `sub`; the current version belongs to its package | FR-S-09, SEC-06 | `test_a_version_number_is_used_once_per_package`, `test_a_version_with_a_wrong_value_is_refused`, `test_the_current_version_belongs_to_its_package` |
| Only the listed modes and states are stored; a generated build has its file; a new build is queued and not yet restore-tested | FR-S-09, design §5 | `test_a_build_with_a_wrong_value_is_refused`, `test_a_generated_build_with_its_file_is_stored`, `test_a_package_a_version_and_a_build_can_be_stored` |
| Stored paths are relative, never a full address | C-08 | `test_a_storage_path_is_relative`, `test_an_mbz_path_is_relative` |

## `libs/moodle_ws` assignment and submission reads (support for FR-G-01)

Files: `libs/moodle_ws/assignments.py`, tests in `libs/moodle_ws/tests/test_assignments.py`. FR-G-01 is
not implemented by these reads; the fetch command uses them. Fictional answers in the shape seen on the
Moodle 5.3 lab on 7 December 2026.

| Rule | Source | Test |
|---|---|---|
| `get_assignments` sends `courseids` for one course and returns typed `Assignment` rows: `cmid`, description, maximum grade, grading type from the sign of `grade`, marking workflow, team submission, enabled submission types | Design §4.1, decision 0019 checks 2 and 18; FR-G-01 (support) | `test_an_assignment_is_read_into_its_model`, `test_the_grading_type_comes_from_the_sign_of_grade`, `test_workflow_off_and_team_submission_are_reported`, `test_a_course_with_no_assignments_is_an_empty_list` |
| `get_submissions` sends `assignmentids` and returns typed `Submission` rows with online text and files; an assignment with no rows is an empty list | Design §4.1, decision 0019 checks 3, 7, 8; FR-G-01 (support) | `test_a_submission_is_read_with_its_text_and_file`, `test_a_new_row_has_no_text_and_no_files`, `test_an_assignment_with_no_rows_is_an_empty_list` |
| A file keeps only its path relative to the site; another host, scheme, port, a malformed address, a query, a fragment, or an empty, `.` or `..` part, also percent-encoded, is refused; an external file has no path | C-08, SEC-03 | `test_a_site_under_a_folder_keeps_the_path_after_it`, `test_a_submissions_answer_that_does_not_fit_is_refused`, `test_an_external_file_is_kept_without_a_path`, `test_encoded_dot_and_slash_parts_are_refused`, `test_a_malformed_file_address_is_unexpected_not_a_crash` |
| Moodle 5.3 source (review on #318): warning code 3 "No submissions found" for an assignment asked for with an empty entry is an empty list and blocks no other assignment; any other warning (code 1 included) refuses the read; a description Moodle does not show yet is `None`, half of one is refused; a course id must be a whole number | Design §4.1; MOODLE_503_STABLE `mod/assign/externallib.php` | `test_no_submissions_comes_with_warning_3_and_is_an_empty_list`, `test_warning_3_for_one_assignment_does_not_block_the_others`, `test_any_other_warning_still_refuses_the_read`, `test_warning_3_with_rows_is_refused`, `test_a_hidden_description_is_none_and_does_not_block_the_course`, `test_half_a_description_is_refused`, `test_a_course_id_that_is_not_a_whole_number_is_refused` |
| Bad ids are refused before sending; an answer that does not fit (warning, wrong type, missing field, other course or assignment) is `UnexpectedResponse`, never partial data | Design §4.1 | `test_a_bad_course_id_is_refused_before_sending`, `test_bad_assignment_ids_are_refused_before_sending`, `test_an_assignments_answer_that_does_not_fit_is_refused`, `test_a_submissions_answer_that_does_not_fit_is_refused` |

## Course Checker learner-path simulation, CK-01 and CK-02 (`libs/course_rules`), Release 1

**FR-C-02 and FR-C-03 are not complete:** no model builder, report or command; CK-07 and CK-08 are not built here; no
B8.3 planted error has been run. Tests: `modules/checker/tests/rules/test_rules_ck01_ck02.py`.

| Rule | PRD | Test(s) |
|---|---|---|
| The simulation opens items in the order a learner can reach them and judges conditions in three values | FR-C-02 | `test_every_item_of_the_example_is_reachable_and_the_path_is_in_order`, `test_ck01_judges_conditions_in_three_values`, `test_a_hidden_item_is_not_judged` |
| CK-01: only a proven "never" is a finding; unknown is `not checked` with a reason code; a cause is reported once | FR-C-02, FR-C-03 | `test_ck01_a_closed_target_makes_its_dependant_a_finding_too`, `test_ck01_the_root_cause_is_reported_once`, `test_ck01_what_cannot_be_known_is_not_checked`, `test_ck01_a_closing_window_next_to_a_completion_is_not_proven`, `test_ck01_a_section_window_and_an_activity_window_must_overlap`, `test_ck01_two_sections_that_wait_for_each_other_are_explained` |
| CK-02: a completion rule the activity can never meet | FR-C-03 | `test_ck02_a_rule_the_activity_cannot_meet`, `test_ck02_ignores_conditions_that_tracking_does_not_apply` |

## `libs/moodle_ws` file download (support for FR-G-01)

Files: `libs/moodle_ws/client.py`, `libs/moodle_ws/http_transport.py`, tests in
`libs/moodle_ws/tests/test_file_download.py`. FR-G-01 reads the report file through it; FR-G-01 is not
implemented by it. B4 as written: the token in the site's own file address (lab check 10). A 66-byte
file was downloaded on the 5.3 lab on 8 Dec 2026, once the service had "Can download files".

| Rule | Source | Test |
|---|---|---|
| One GET to the site, with the token in the query and nothing else; a site under a folder keeps it | B4 §2, lab check 10 | `test_a_file_is_fetched_from_the_site_with_the_token_in_the_query`, `test_a_site_under_a_folder_keeps_its_folder`, `test_requests_are_built_from_the_settings_only` |
| A path outside `webservice/pluginfile.php/`, or with a query, fragment, backslash, scheme, white space or an empty, `.` or `..` part, and a bad size limit, are refused before anything is sent | C-08, SEC-03 | `test_a_bad_path_is_refused_before_anything_is_sent`, `test_a_bad_size_limit_is_refused` |
| The address, which holds the token, is never in an error, and no original error is attached | SEC-03, C-06 | `test_a_failed_download_never_shows_the_address_or_the_token`, `test_the_transport_alone_never_raises_the_address` |
| No redirect; size limit of the caller's own; overall deadline; a JSON error answer is typed, a JSON file is a file; a transport without download is `NotSupported` | SEC-03, B4 | `test_a_redirect_is_never_followed`, `test_a_file_larger_than_the_limit_is_refused`, `test_the_call_size_limit_does_not_apply_to_a_file`, `test_a_slow_trickle_is_abandoned_at_the_deadline`, `test_an_error_answer_instead_of_the_file_is_a_typed_error`, `test_a_json_file_without_an_exception_is_just_a_file`, `test_a_transport_without_download_is_not_supported` |
| Found on the 5.3 lab (8 Dec 2026): Moodle's refusal `{"error": …, "errorcode": "accessexception"}` (HTTP 200, 125 bytes) is `PermissionDenied`, never the file; any `errorcode` answer is an error; an expected size that differs is refused; 404 is `FileNotFound` (not retried), 401 and 403 `PermissionDenied`, another 4xx `UnexpectedResponse`, all without the address | SEC-03, B4 §2, lab 8 Dec | `test_the_labs_access_exception_is_an_error_never_the_file`, `test_an_errorcode_answer_is_moodles_error`, `test_an_http_status_gives_its_own_error_without_the_address`, `test_a_missing_file_is_not_retryable`, `test_an_expected_size_that_differs_is_refused`, `test_a_bad_expected_size_is_refused_before_sending` |
| Review on #403: with `expected_size`, an answer of exactly the listed size is the file, even JSON holding `errorcode` or `exception` (a learner's report); an error answer of another length is still Moodle's error | SEC-03, B4 §2 | `test_a_file_of_the_listed_size_is_the_file_even_when_it_looks_like_an_error`, `test_an_error_answer_of_another_length_than_listed_is_still_moodles_error`; `modules/grading/tests/test_fetch_cli.py`: `test_a_learners_report_that_looks_like_moodles_error_is_their_report` |
| Review on #322: an answer that ends before its `Content-Length` (calls and files) is `MoodleUnreachable`, never returned; `http.client`'s IncompleteRead and BadStatusLine never leave the transport; one path rule (`is_site_relative_path`) for the download and the submission read refuses encoded `..`, `.`, `%2f` and `%5c` | SEC-03, C-08 | `test_a_cut_off_file_is_unreachable_not_returned`, `test_a_cut_off_call_answer_is_unreachable_too`, `test_a_whole_answer_with_its_length_is_returned`, `test_a_real_server_that_stops_early_is_caught`, `test_broken_http_never_leaves_the_transport_as_itself`, `test_encoded_dot_and_slash_parts_are_refused_before_sending`, `test_the_download_and_the_submission_read_share_one_path_rule` |

## FR-S-10 (part): session and course access (`modules/studio/studio/auth.py`, `course_access.py`), Release 2

Demo step: call `GET /api/session` with no cookie (401), with a mentor's session (role and course), then ask for a package of another course (403). Bloom level: Apply. **FR-S-10 is not complete:** the read package routes use `check_package_access` (next section); the routes that write do not exist yet, the PostgreSQL lookup of `shared.course_link` is built and was run once against a local PostgreSQL 16 (not in CI), the gateway does not list Studio as a tool yet, and nothing was run against a launch from a live Moodle (not verified). Tests: `modules/studio/tests/test_studio_session.py` (an imitation gateway over HTTP) and `test_course_access.py`.

| What is checked | PRD / B3 | Test(s) |
|---|---|---|
| A valid gateway session gives the role and course; the cookie is sent exactly and only to the gateway; a title may be absent | FR-S-10, SEC-02, B3 §4, §6 | `test_a_valid_session_gives_the_principal`, `test_a_title_may_be_absent`, `test_an_administrator_is_accepted` |
| An ended session, a session for another tool, any other refusal, a gateway that does not know Studio, fails, redirects, is slow or is not there: refused or 503, never allowed | SEC-02, UI-05 | `test_an_ended_session_is_a_401`, `test_a_session_for_another_tool_is_a_403`, `test_any_other_403_is_not_allowed`, `test_a_gateway_that_does_not_know_studio_is_a_503`, `test_a_gateway_that_fails_is_a_503`, `test_a_redirect_is_not_followed`, `test_a_gateway_that_does_not_answer_in_time_is_a_503`, `test_nothing_listening_is_a_503` |
| An answer that is not a B3 result for Studio (other tool, learner or unknown role, empty fields, a context id that is not a course id, odd digits) is refused; a learner is refused again (EXT-07) | B3 §3.1, §4, §8, EXT-07 | `test_an_answer_that_is_not_the_expected_shape_is_a_503`, `test_a_session_that_is_not_a_b3_result_for_studio_is_refused` |
| A cookie value that cannot be ours is never sent on | SEC-02 | `test_a_cookie_value_that_cannot_be_ours_is_not_sent` |
| The cookie never goes to a proxy named in the environment; a reply that is not HTTP, a cut-short body and JSON nested thousands deep are a 503, not an unhandled error (found by the peer review of 11 December) | SEC-02, UI-05 | `test_the_cookie_never_goes_to_a_proxy_named_in_the_environment`, `test_a_reply_that_is_not_http_is_a_503`, `test_a_deeply_nested_answer_is_a_503_not_a_crash` |
| `/api/session` shows no name, email, `sub` or cookie; no cookie gives 401; no gateway set gives 503; `/health` needs no session | SEC-02, SEC-06, B3 §10.1 | `test_the_session_route_shows_the_role_and_the_course`, `test_the_session_route_never_returns_the_name_email_or_cookie`, `test_without_a_cookie_the_answer_is_401`, `test_a_refusal_of_the_gateway_is_passed_on_with_a_message`, `test_without_a_gateway_the_answer_is_503`, `test_health_needs_no_session` |
| The access log has the user (`sub`) and course of a checked request, and never the cookie, name or email | OPS-04, B3 §10.1 | `test_the_access_log_has_user_and_course_but_no_cookie_name_or_email`, `test_a_refused_request_is_logged_without_a_user_or_course` |
| A mentor reaches only packages of the course they launched from, keyed by issuer plus context id; an administrator reaches all; any other role is refused | FR-S-10, A5, B3 §7, §8 | `test_a_mentor_reaches_a_package_of_the_launch_course`, `test_a_mentor_does_not_reach_a_package_of_another_course`, `test_the_same_context_id_on_another_site_is_another_course`, `test_a_mentor_in_a_course_without_a_link_is_refused`, `test_an_administrator_reaches_every_course`, `test_any_other_role_is_refused`, `test_the_lookup_uses_the_issuer_and_the_context_id_of_the_session`, `test_the_package_link_must_match_exactly` |
| The course link is read from `shared.course_link` by issuer plus context id, with parameters only and a read-only, time-limited connection; a database that is not set, down or answering oddly is a 503, never an allow, and a slow one is cut off by the server's own time limits (a server that goes silent after connecting is not cut off by the client yet: follow-up, review of #369); the address (it holds a password) is never shown in `repr`, an error or a log line. **The real SQL ran once on 11 December 2026 against PostgreSQL 16 in a throwaway Docker container on the developer's Windows machine (35 tests, none skipped; the studio migration and `libs/db_migrate` tests also passed there, 78 tests). It needs TEST_DATABASE_URL, so it does not run in CI, which has no database yet** | FR-S-10, SEC-02, B3 §7, OPS-04 | `test_a_course_with_a_link_is_found`, `test_the_id_is_handed_on_as_text`, `test_a_course_without_a_link_is_not_found`, `test_the_values_are_parameters_and_never_part_of_the_sql`, `test_the_query_only_reads_and_uses_the_issuer_and_the_context`, `test_a_database_that_fails_is_a_503_and_never_an_answer`, `test_an_answer_that_is_not_an_id_is_a_503`, `test_the_database_address_never_shows_in_repr_or_str`, `test_a_database_address_that_is_not_postgresql_is_refused_without_repeating_it`, `test_a_database_address_wires_the_postgres_lookup`, `test_the_service_logs_no_database_address`, `test_without_a_database_address_a_route_that_needs_the_database_is_a_503` (in `modules/studio/tests/test_course_links_db.py`); with a database: `test_the_real_sql_finds_the_row_by_issuer_and_context`, `test_the_real_connection_cannot_write` |

## Course Checker role expectations (`modules/checker/checker/expectations.py`), Release 1

FR-C-07 (the data file and its loader). `checker roles` reads it (below). Moodle's wording in the sample
file is not confirmed on a lab. Tests: `modules/checker/tests/test_role_expectations.py`.

| Statement | Requirement | Test |
|---|---|---|
| Five roles and three screen profiles; one file per course | FR-C-06, FR-C-07, UI-02 | `test_the_five_roles_and_three_screen_profiles`, `test_a_valid_file_gives_every_role_on_every_screen`, `test_an_entry_for_one_screen_adds_to_that_screen_only` |
| Every role has a negative check, and a positive one so an empty page cannot pass, on every screen | FR-C-07, C2.7 | `test_every_role_needs_both_kinds_of_check`, `test_a_role_that_is_not_listed_is_refused`, `test_a_screen_left_uncovered_is_refused`, `test_the_same_text_cannot_be_both_expected_and_forbidden` |
| The file is untrusted: unknown key, wrong type, unsafe or oversized YAML is refused, naming the field and never the value | Design 6.5, 9.2 | `test_a_wrong_key_or_type_is_refused_by_name`, `test_unsafe_or_broken_yaml_is_refused`, `test_a_very_large_file_is_refused_unread`, `test_a_missing_file_is_refused`, `test_an_error_does_not_quote_the_file` |
| The sample file names the B8.2 course and its activities | FR-C-07, B8.2 | `test_the_shipped_sample_file_matches_the_sample_package` |

## FR-S-02 (part): course package zips (`modules/studio/studio/package_zip.py`), Release 2

Demo step: export the B8.2 package twice and show the two zips are identical, import one, then try a zip with
a `../` entry and show the refusal. Bloom level: Apply. Library only: no web route, command or storage yet,
so FR-S-02 is not met. Tests are in `modules/studio/tests/test_package_zip.py`.

| What is checked | PRD | Test(s) |
|---|---|---|
| The B8.2 package survives export and import; the same files give the same bytes | FR-S-02, B1.1, B8.2 | `test_the_sample_course_survives_export_and_import`, `test_the_same_folder_gives_the_same_bytes` |
| One folder around the package is accepted; Git and system files are left out; a package with B1 errors is imported and reported | FR-S-02 | `test_one_folder_around_the_package_is_accepted`, `test_git_and_system_files_are_left_out_both_ways`, `test_a_package_with_errors_is_imported_and_reported` |
| Unsafe names, links, passwords, colliding names, unreadable or damaged zips and limits are refused with nothing left behind | SEC-05, UI-05 | `test_an_unsafe_entry_name_is_refused`, `test_a_symbolic_link_entry_is_refused`, `test_an_encrypted_entry_is_refused`, `test_names_that_cannot_both_be_files_are_refused`, `test_a_zip_that_understates_a_size_is_refused`, `test_a_zip_that_unpacks_too_large_is_refused`, `test_too_many_files_are_refused`, `test_a_large_upload_is_refused` |
| A target with files is not overwritten; an export that could not be imported, or that would follow a link, is refused | SEC-05 | `test_a_target_with_files_is_not_overwritten`, `test_an_export_that_could_not_be_imported_is_refused`, `test_a_link_in_the_folder_is_not_exported` |
| A name that is too long, too deep or not UTF-8 is refused before any folder walk (no `RecursionError`, no slow check; review of #333) | SEC-05 | `test_a_deeply_nested_name_is_refused_quickly`, `test_a_long_name_is_refused`, `test_the_limits_on_depth_and_length_can_be_set`, `test_a_folder_nested_too_deeply_is_not_exported`, `test_a_file_name_that_is_not_utf8_is_refused_on_export` |

## Course Checker report library (`modules/checker/checker/report.py`), Release 1

**FR-C-04 is not complete:** no command calls the report, there is no web report, and unreachable items
explained by another finding are not listed yet. Tests: `modules/checker/tests/test_report.py`.

| Rule | PRD | Test(s) |
|---|---|---|
| Text and JSON come from the same results, with the fields of design §3.6 | FR-C-04 | `test_json_has_the_fields_of_the_design`, `test_text_shows_what_where_and_how_to_fix`, `test_warnings_have_their_own_group`, `test_the_counts_match_the_lists_on_the_contract_examples` |
| Exit `1` only when there is an error finding | FR-C-04, OPS-05 | `test_only_an_error_finding_gives_exit_1` |
| Errors and `not checked` are always counted; nothing is called clean or dropped | FR-C-04 | `test_the_summary_line_counts_each_reason`, `test_a_result_is_never_called_clean`, `test_a_result_the_report_cannot_place_is_refused` |
| Course text cannot control the terminal | FR-C-04, design §9.2 | `test_course_text_cannot_control_the_terminal`, `test_text_of_other_scripts_is_kept` |

## Course Checker test accounts (`modules/checker/checker/accounts.py`), Release 1

Part of FR-C-06: **FR-C-06 is not complete** (no role test exists yet). The script was run on the Moodle 5.3+
lab on 8 December 2026 by the module owner (reported, no machine evidence in the repository): create, a second
create, check, undo and create again behaved as described. Tests: `modules/checker/tests/test_test_accounts.py`
(fake site) and `test_moodle_browser.py` (imitation pages; skipped where Chromium is not installed, including
CI).

| Statement | Requirement | Test |
|---|---|---|
| Fixed accounts for learner, mentor and non-member, with fictional names and undeliverable addresses | FR-C-06, C-07 | `test_the_three_roles_that_need_an_account` |
| `--dry-run` and `--check` change nothing; a second run creates nothing | OPS-05 | `test_dry_run_touches_nothing`, `test_check_is_read_only`, `test_a_second_run_creates_nothing` |
| `--remove` deletes only what the script made; an existing account is never taken over | OPS-05, C-05 | `test_remove_deletes_only_what_it_made`, `test_remove_leaves_an_account_whose_password_no_longer_works`, `test_an_account_the_script_did_not_make_is_never_taken_over` |
| Passwords and the lab address are never printed; the record is private and outside the repository | C-06, OPS-04 | `test_create_records_the_accounts_in_a_private_file`, `test_a_crash_keeps_the_record_and_hides_the_address`, `test_the_record_may_not_be_inside_the_repository` |

## FR-S-05 (part): a body as safe HTML (`modules/studio/studio/page_html.py`), Release 2

**FR-S-05 is not complete:** there is no preview tab. The routes that use this renderer are in the next section. Demo step: render the B8.2 week 1
task, then add a script to it and show what was removed. Bloom level: Apply. **NOT VERIFIED:** the result has not
been compared with how Moodle shows the same page. Tests: `modules/studio/tests/test_page_html.py`.

| What is checked | PRD | Test(s) |
|---|---|---|
| Markdown becomes HTML; every B8.2 body renders with nothing removed | FR-S-05, B8.2 | `test_markdown_becomes_html`, `test_every_sample_body_renders` |
| Unsafe content is removed and listed | SEC-05 | `test_unsafe_content_is_removed_and_listed`, `test_a_removed_thing_is_listed_once` |
| Media addresses stay as written | C-08 | `test_media_references_stay_as_written` |
| The marking table keeps its attribute and comments; a wrong, missing or hidden table is reported | FR-S-04, B1.3 | `test_the_marking_table_keeps_its_attribute_and_comments`, `test_a_link_defined_after_the_table_still_works`, `test_a_wrong_or_missing_table_is_reported_not_repaired`, `test_a_table_swallowed_by_unclosed_html_is_reported`, `test_a_page_without_points_needs_no_table` |

## FR-S-05, FR-S-01 (part): outline and preview routes (`modules/studio/studio/preview_web.py`), Release 2

**FR-S-05 and FR-S-01 are not complete:** there is no preview tab and no editor; the front end is not built. Demo
step: with a package stored, open `GET /api/packages/{id}/preview/4` as a mentor of the course and show week 1 of
the B8.2 course as HTML, then the same address as a mentor of another course (403). Bloom level: Apply.
**NOT VERIFIED:** the preview has not been compared with how Moodle shows the same page, no browser or live Moodle
launch was used, and no real stored package on a database was read (the tests use a fake store holding real zips).
Tests: `modules/studio/tests/test_studio_preview_web.py`, `modules/studio/tests/test_package_members.py`.

| What is checked | PRD | Test(s) |
|---|---|---|
| A mentor of the course or an administrator reads; a learner and another course's mentor are refused before the zip is read; an unknown or badly written id is 404; a package without a version is 404; answers are not cached | FR-S-10, SEC-02, EXT-07 | `test_a_learner_is_refused_before_anything_is_read`, `test_a_mentor_of_another_course_is_refused_before_the_zip_is_read`, `test_an_unknown_or_badly_written_id_answers_404`, `test_a_package_without_a_version_answers_404`, `test_the_answers_are_never_cached` |
| The outline lists weeks and activities in order with no body text, and reads only `course.yaml` | FR-S-01 | `test_the_outline_lists_sections_and_activities_in_order`, `test_the_outline_holds_no_body_text_or_file_names`, `test_the_outline_reads_only_course_yaml` |
| A week is rendered as a learner sees it, with its marking table; only that week's files are read | FR-S-05 | `test_a_week_is_rendered_as_a_learner_sees_it`, `test_the_preview_reads_only_the_course_file_and_that_weeks_bodies` |
| A week not in the package, or written in a way other than plain digits, is 404 | FR-S-05 | `test_a_section_that_is_not_in_the_package_answers_404` |
| Script is removed and listed; a wrong table, a missing, too large or non-text body is a problem of that activity and the rest is shown | FR-S-05, SEC-05, UI-05 | `test_script_in_a_body_is_removed_and_listed`, `test_a_wrong_marking_table_is_a_problem_of_that_activity_only`, `test_a_body_file_that_is_missing_is_a_problem_of_that_activity`, `test_a_body_over_the_size_cap_is_a_problem_of_that_activity`, `test_a_body_that_is_not_utf8_text_is_a_problem_of_that_activity`, `test_points_matter_only_for_an_assignment` |
| A `course.yaml` or a stored file that cannot be read answers 422 with what to do; a failing store keeps its status; the temporary copy is removed | UI-05, OPS-08 | `test_a_course_file_that_cannot_be_read_answers_422_with_what_to_do`, `test_a_stored_file_that_is_not_a_zip_answers_422`, `test_a_failing_store_answers_with_the_stores_status`, `test_the_temporary_copy_is_removed_after_each_answer` |
| A single file is read from a stored zip without unpacking it, with the same checks as an import and a size cap | SEC-05, FR-S-02 | `test_package_members.py` (all) |
## Video chapters and summary: the model call log (`video/model_calls.py`), FR-V-05 (part), FR-V-06 (part), Release 3

Outside a test run `model.run()` refuses to call a model without a call logger (PRD B5.3), so a worker could not finish these
two steps. Tests use a fake connection and the fake provider. **NOT VERIFIED:** a call log row written on the lab through the worker.

| What is checked | PRD | Test(s) |
|---|---|---|
| A real run sets up the PostgreSQL call logger for its length only, on a connection of its own, and closes it also when the step fails | B5.3 | `test_the_logger_is_the_postgres_one_inside_and_gone_after_and_the_connection_is_closed`, `test_the_connection_is_closed_and_the_logger_dropped_when_the_run_fails` |
| Logging is on outside a test run and off in one unless asked for; a run that is off connects to nothing | B5.3 | `test_outside_a_test_run_logging_is_on_by_default`, `test_in_a_test_run_logging_is_off_unless_asked_for`, `test_a_run_that_is_off_connects_to_nothing_and_sets_nothing_up` |
| No database address, or a database that is down, stops before the model is called; only the error type is shown | B5.3, UI-05, C-06 | `test_without_a_database_address_nothing_is_connected`, `test_a_database_that_is_down_shows_only_the_error_type`, `test_without_a_database_address_no_model_is_called_and_nothing_is_written` |
| Chapters: one row per call, no transcript text in it; a call that cannot be logged writes no chapters; `--dry-run` and `--check` connect to nothing | B5.3, FR-V-05 | `test_a_real_run_writes_one_row_for_its_call_and_no_text`, `test_a_call_that_cannot_be_logged_writes_no_chapters_and_shows_no_text`, `test_dry_run_and_check_connect_to_nothing` |
| Summary: the call is logged on a second connection, so it survives an audit rollback; a call that cannot be logged writes no summary; a second connection that fails stops before the model | B5.3, FR-V-06 | `test_a_real_run_logs_its_call_on_a_second_connection_and_no_text`, `test_a_call_that_cannot_be_logged_writes_no_summary_and_shows_no_text`, `test_a_database_that_is_down_stops_before_the_model` |
| The pipeline gives the chapters step `VIDEO_DATABASE_URL` as it does the summary and transcribe steps, and nothing else secret | OPS-02, C-06 | `test_a_step_gets_only_the_settings_it_needs_and_a_time_limit` |

## Video summary step (FR-V-06), Release 3

`python -m video.summary` (`modules/video/video/summary/`). Fake model provider only: **NOT VERIFIED**
with a real model. **FR-V-06 in part:** a run writes the file with an
audit entry in the same transaction (OPS-06, this command only). Mentor approval (C-09) is not built. The 4000-character limit was
agreed on 7 December 2026 ([reply](https://github.com/narenccode/learnops/pull/324#issuecomment-7490513068));
the call shape is **PROPOSED**, not yet confirmed: task `video_summary`, input `{"segments": [...]}`,
output `{"summary_md": string}`.

| Rule | PRD | Test(s) in `modules/video/tests/summary/test_summary_step.py` |
|---|---|---|
| Summary written as a draft from sorted spoken segments | FR-V-06, B5.1 | `test_writes_the_summary_as_a_draft`, `test_only_sorted_spoken_segments_are_sent` |
| Call shape; task names unique | B5.1 | `test_the_call_shape_proposed_for_video_summary`, `test_task_names_are_unique_with_the_chapters_task` |
| A bad answer or transcript writes nothing | B5.2, UI-05 | `test_an_answer_that_breaks_the_shape_writes_nothing`, `test_no_usable_transcript_stops_before_the_model` |
| The command writes nothing without an audit entry | OPS-06 | `test_without_a_database_setting_nothing_is_written` |
| HTML, links, images and web addresses refused | C-09, B5.2 | `test_html_links_and_images_are_refused`, `test_ordinary_markdown_is_kept` |
| Published lesson unchanged; backups kept | C-09, C-05 | `test_a_published_lesson_is_not_changed`, `test_reruns_in_the_same_second_keep_every_backup` |
| Feature flag, off by default | EXT-05, B6.2 | `test_switched_off_by_default`, `test_a_flag_that_is_not_true_or_false_is_refused` |
| `--dry-run`, `--check`, `--config` | OPS-05, C-05 | `test_dry_run_calls_and_changes_nothing`, `test_check_is_read_only`, `test_config_file_and_bad_options`, `test_a_hostile_config_file_changes_nothing_and_shows_nothing_from_it`, `test_an_unexpected_error_is_exit_2_without_its_text` |
| A run writes the file and one audit entry; no entry means no file; a failed write leaves no entry; an unreachable database stops before the model; a failed commit puts the earlier file back, or says how to do it by hand | FR-V-06, OPS-06 | `test_a_run_writes_the_summary_and_records_one_audit_entry`, `test_nothing_is_written_when_the_entry_cannot_be_recorded`, `test_a_failed_write_commits_no_entry`, `test_an_unreachable_database_stops_before_the_model`, `test_a_failed_commit_puts_the_file_back`, `test_a_failed_restore_keeps_the_backup_and_says_how_to_recover` |

## LTI gateway: configuration, sessions and tool routing (B3 consumer)

Files: `libs/lti/gateway/`, tests in `libs/lti/gateway/tests/test_gateway.py`. Launch validation
(SEC-01) is not part of this change; a fake verifier stands in for it in the tests. SEC-01 and
SEC-02 are only partly met until the verifier and each tool's own authorisation exist.

| Rule | PRD | Test(s) |
|---|---|---|
| Health endpoint; settings read from the environment, a missing one named; destinations are HTTPS (HTTP only on localhost) | C-06, UI-05 | `test_health_responds`, `test_missing_settings_are_named`, `test_destination_must_be_https`, `test_http_is_allowed_on_localhost_only` |
| Public keyset with the public key only; unreadable key fails at start-up | B3, ADR 0001 | `test_jwks_is_empty_without_a_key`, `test_jwks_publishes_only_the_public_key`, `test_unreadable_key_fails_at_start_up` |
| Video and Grading launches go to their configured destination; secure session cookie, raw token never sent | B3 §6, §10 | `test_valid_launch_routes_to_its_tool` |
| Unknown tool refused before verification; the browser cannot choose the destination; login only for a configured launch URL | B3 §2 | `test_unknown_tool_is_refused_before_verification`, `test_browser_cannot_choose_the_destination`, `test_login_uses_the_launch_url_of_the_target_tool`, `test_login_for_an_unknown_target_is_refused` |
| OIDC state cookie (`SameSite=None; Secure; HttpOnly`, ten minutes) set at login, must match the posted state before the verifier runs, deleted after every launch | ADR 0001 §8.1, SEC-01 | `test_login_sets_a_short_lived_cross_site_state_cookie`, `test_launch_from_another_browser_is_refused`, `test_state_cookie_is_deleted_after_any_launch` |
| Refused or contract-breaking launches create no session; no verifier means no session | B3 §8, §11, SEC-01, EXT-07 | `test_refused_launch_creates_no_session`, `test_result_that_breaks_the_contract_is_refused`, `test_launch_without_verifier_is_not_accepted`, `test_missing_form_fields_are_refused` |
| Session bound to `(iss, sub, context id)`, two hours idle, missing or invalid session refused; other tool and, for a mentor, other course refused; administrator any course; a new launch ends the old session | B3 §6, §7, SEC-02, A5 | `test_session_returns_the_launch_without_any_token`, `test_missing_or_invalid_session_is_refused`, `test_session_ends_after_two_hours_idle`, `test_session_is_refused_for_the_other_tool`, `test_mentor_is_refused_another_course`, `test_administrator_may_use_any_course`, `test_new_launch_replaces_the_earlier_session` |
| A non-ASCII posted state is a normal 401 refusal (review finding A) | SEC-01, UI-05 | `test_non_ascii_state_is_a_normal_refusal` |
| The in-memory session store is refused unless `LTI_GATEWAY_ALLOW_MEMORY_STORE_LAB_ONLY=true` (review finding C) | ADR 0001 OI-06, OI-07 | `test_the_memory_store_is_refused_without_the_lab_setting`, `test_another_session_store_needs_no_lab_setting` |

## Video manifest step (FR-V-08), Release 3

`python -m video.manifest` (`modules/video/video/manifest/`). Fake ffprobe: **NOT VERIFIED** with a real
one. Mentor approval (C-09) is not built.

| Rule | PRD | Test(s) in `modules/video/tests/manifest/test_manifest_step.py` |
|---|---|---|
| `lesson.json` valid against B6.3 and written last; `cues.json` empty when absent | FR-V-08, B6.2, B6.3 | `test_writes_cues_then_a_valid_manifest_last`, `test_optional_files_are_listed_when_present` |
| A missing or invalid file, a time past the end, or a wrong main track writes nothing | FR-V-08, B6.2, C4.8 | `test_a_missing_required_file_writes_nothing`, `test_an_invalid_file_writes_nothing`, `test_a_main_track_that_is_not_720p_h264_aac_is_refused` |
| A published lesson is not rewritten; course and lesson come from the path | C-08, B6.1 | `test_a_published_lesson_is_not_rewritten`, `test_a_folder_that_is_not_a_lesson_path_is_refused` |
| `--dry-run`, `--check`, `--config` | OPS-05, C-05, decision 0020 | `test_dry_run_writes_nothing_but_checks_everything`, `test_check_reads_only`, `test_title_is_required_and_config_can_give_it` |

## Video slide index step (FR-V-07), Release 3

`python -m video.slides` (`modules/video/video/slides/`). Tests use a fake ffmpeg: the step is **NOT
VERIFIED** with a real ffmpeg or real lecture slides. Threshold 0.3 and 2 s gap are **PROPOSED**.

| Rule | PRD | Test(s) in `modules/video/tests/slides/test_slides_step.py` |
|---|---|---|
| Valid `slides.json` and thumbnails, 320 px wide | FR-V-07, B6.2 | `test_writes_a_valid_index_and_its_thumbnails`, `test_the_command_is_an_argument_list_with_320_px_thumbnails` |
| A failure leaves nothing partial; old slides kept | C4.5, C4.8 | `test_a_bad_result_writes_nothing`, `test_a_failed_write_puts_the_old_slides_back`, `test_a_rerun_keeps_the_old_index_and_removes_extra_thumbnails` |
| Published lesson or missing video refused | FR-V-08, C-05 | `test_published_or_missing_video_is_refused` |
| Feature flag, on by default | EXT-05, B6.2 | `test_switched_off_changes_nothing_and_default_is_on` |
| `--dry-run`, `--check`, `--config`, bad options | OPS-05, C-05, decision 0020 | `test_dry_run_runs_nothing`, `test_check_finds_a_missing_thumbnail`, `test_bad_options_are_refused`, `test_config_file` |

**Known limit:** changes less than 2 s apart give one slide, the first. A slide corrected a second after it
appears is missed (found in review with a real ffmpeg). The gap and threshold are PROPOSED; check them on real
lecture slides and record what is chosen.

## `checker check` for a package folder (`modules/checker/checker/check.py`), Release 1

Part of FR-C-04 (the report library is merged; `.mbz` input, `--reference-model` and the simulation rules
follow). **FR-C-04 is not complete.** Tests: `modules/checker/tests/test_check_command.py`, on the B8.2 sample and the
B8.3 package variants. Demo step: `checker check testdata/b8-3-planted-errors/ck-03-points-total-mismatch/package`,
then the same with `--json`.

| Statement | Requirement | Test |
|---|---|---|
| The sample package gives no finding and exit `0`; a result is never called clean; rules not built yet are listed as `not checked` | FR-C-04, C2.8 | `test_the_sample_package_has_no_finding_and_is_never_called_clean`, `test_rules_that_are_not_built_are_listed_as_not_checked` |
| A package that fails B1 reports only the B1 errors, every rule is `not checked`, exit `1` (design item 17) | FR-C-04, B1 | `test_a_package_that_fails_b1_reports_only_the_b1_errors` |
| CK-03, CK-09 and CK-12 planted errors are reported, exit `1`; `not checked` alone never changes the exit code | FR-C-03, OPS-05 | `test_a_planted_error_is_reported_with_exit_1`, `test_not_checked_alone_does_not_change_the_exit_code` |
| A name the builder could not resolve is listed as `not checked` | FR-C-03, FR-C-04 | `test_a_name_the_builder_could_not_resolve_is_not_checked` |
| `--as-of` or today in the site time zone is the run date; a missing or wrong `SITE_TIMEZONE` is exit `2`, never a result | FR-C-04, design 6.2 | `test_as_of_is_the_run_date`, `test_the_default_run_date_is_today_in_the_site_time_zone`, `test_a_missing_or_wrong_time_zone_is_an_error_not_a_result` |
| Text by default, JSON with `--json` or `json: true`; UTF-8 on any console; nothing is written | FR-C-04, OPS-05 | `test_the_text_report_is_the_default_and_json_is_a_flag`, `test_json_can_come_from_the_config_file`, `test_a_console_that_is_not_utf8_does_not_crash`, `test_nothing_is_written` |
| A folder called `package` is named by its parent folder in the report | FR-C-04 | `test_a_folder_called_package_is_named_by_its_parent` |
| An input that is not a package folder is exit `2` | OPS-05 | `test_input_that_is_not_a_package_folder_is_an_error` |

Not claimed: the B1 validator's own `not checked` rules are not listed in the report yet; the new reason codes
`package_failed_b1`, `rule_not_built` and `unresolved_name` are additions to the design's proposed list.

## LTI login initiation and launch validation (`libs/lti/launch.py`)

Tests in `libs/lti/tests/test_launch.py`, with real RS256 tokens signed by a test key (no
network). Every accepted result is validated against `contracts/lti-launch.v1.schema.json`.
The gateway endpoints (`/lti/login`, `/lti/launch/{tool}`) and the OIDC state cookie are in the
gateway pull request; this module is what they call. Not yet run against the lab Moodle sites.

| Rule | PRD / B3 | Test(s) |
|---|---|---|
| Login: exact registered issuer, client id, deployment, `login_hint`, target link; fresh random state and nonce stored on the server; Moodle auth URL with `form_post` and the redirect URI; several registered sites | SEC-01, B3 §7.1 | `test_login_redirects_to_moodle_with_a_fresh_state_and_nonce`, `test_bad_login_is_refused`, `test_several_registered_platforms_each_use_their_own_settings` |
| Valid launch returns the B3 result, with no token, nonce or state in it | B3 §4, §10 | `test_valid_launch_returns_the_b3_result`, `test_result_carries_no_token_nonce_or_state` |
| Signature (RS256 only), `exp`, `iss`, `aud`, `azp` for several audiences, version exactly `1.3.0`, deployment, required claims, context id form, target link | SEC-01, B3 §3, §3.1, §8 | `test_invalid_jwt_is_refused`, `test_signature_from_another_key_is_refused`, `test_algorithm_other_than_rs256_is_refused`, `test_expired_launch_is_refused`, `test_wrong_issuer_is_refused`, `test_wrong_audience_is_refused`, `test_several_audiences_need_our_azp`, `test_several_audiences_with_our_azp_are_accepted`, `test_version_must_be_exactly_1_3_0`, `test_invalid_deployment_is_refused`, `test_missing_required_claim_is_refused`, `test_missing_or_invalid_context_is_refused`, `test_target_link_uri_must_match_the_login` |
| State and nonce are single-use; unknown or expired state, wrong or reused nonce and replayed launches refused; another message type, or a bad signature, uses up nothing | SEC-01, B3 §2, ADR 0001 §6.7 | `test_unknown_state_is_refused`, `test_state_expires_after_ten_minutes`, `test_wrong_nonce_is_refused`, `test_replayed_launch_is_refused`, `test_nonce_from_another_login_is_refused`, `test_other_message_type_is_refused_without_using_up_the_state`, `test_failed_signature_does_not_use_up_the_state` |
| Role mapping and precedence; unlisted URIs ignored; Learner-only and no recognised role refused | B3 §5, A5, EXT-07 | `test_roles_map_to_the_b3_role`, `test_learner_and_unrecognised_roles_are_refused` |
| `name`, `email`, `context.title` normalised once by the shared vectors; the white-space list is the contract's | B3 §3.2 | `test_white_space_list_is_the_contract_list`, `test_optional_claims_follow_the_shared_vectors` |
| A non-ASCII nonce is a normal refusal (review finding A) | SEC-01 | `test_non_ascii_nonce_is_a_normal_refusal` |
| Pending logins are limited (10,000 by default); the oldest is dropped, so memory and the cost of a login stay bounded; expired ones are removed (review finding D) | SEC-01 | `test_the_oldest_pending_login_is_dropped_when_the_limit_is_reached`, `test_pending_logins_never_exceed_the_limit`, `test_expired_logins_are_removed_and_live_ones_kept`, `test_a_limit_below_one_is_refused` |
| `iat` and `aud` are required; an already used nonce is refused even when a login expects it (review finding E, LTI-04) | SEC-01, ADR 0001 §12 | `test_missing_required_claim_is_refused`, `test_a_nonce_that_was_already_used_is_refused_even_if_a_login_expects_it` |
| Concurrent replay: one launch succeeds (LTI-20); our own refusals use up state and nonce (LTI-14, LTI-28) | ADR 0001 §12 | `test_concurrent_replay_lets_one_launch_succeed`, `test_our_own_refusal_uses_up_the_state_and_nonce` |

## B1.2 rule 1: one guide Page and one task Assignment per week (`libs/contracts`), Release 2

Supports FR-S-03, which is **not implemented** (no editor or route yet). Demo step: remove the guide page from a
copy of the B8.2 package and validate it. Bloom level: Apply. In `full` mode the assignment count of every week
but the last stays with the rule 2 message. Tests: `libs/contracts/tests/test_validate_week_structure.py`.

| Rule | Source | Test(s) |
|---|---|---|
| A week without exactly one page, or without exactly one assignment, is an error, in both modes; url and label extras are allowed | B1.2 rule 1 | `test_a_week_without_a_guide_page_is_reported`, `test_a_week_with_two_pages_is_reported`, `test_the_last_week_without_a_task_is_reported`, `test_sections_only_counts_every_listed_week`, `test_url_and_label_extras_are_allowed` |
| One mistake gives one error | UI-05 | `test_an_earlier_week_with_two_tasks_gives_one_error` |
| The B8.2 course and the B8.3 packages gain no error | B8.2, B8.3 | `test_the_sample_and_planted_packages_keep_their_weeks` |

## LTI gateway: one client id per tool, Release 1

**Not run against a Moodle site.**

| Behaviour | Requirement | Tests |
|---|---|---|
| One Moodle site can have several registrations; the login picks the one named by `client_id`; a client id registered for one tool is refused for another | SEC-01, B3 §7.1 | `libs/lti/tests/test_launch.py::test_each_client_id_opens_only_its_own_tool` and the tests next to it |
| `LTI_CLIENT_ID_<TOOL>` and `LTI_DEPLOYMENT_ID_<TOOL>` go together and must differ between tools | SEC-01 | `libs/lti/gateway/tests/test_tool_clients.py` |

## JavaScript dependency licences (PRD C-11), Release 1

| Behaviour | Requirement | Tests (`.github/scripts/tests/test_check_js_licences.py`) |
|---|---|---|
| CI fails on GPL, AGPL and a missing or unclear licence in any `package-lock.json`; weak copyleft is listed; SPDX `OR` and `AND` are read the way they apply | PRD C-11 | `test_the_verdict_of_a_licence_expression`, `test_a_missing_licence_fails`, `test_a_forbidden_or_unclear_licence_fails` |
| CC-BY-4.0 and CC0-1.0 pass only for a package named in the script's data-only list (`caniuse-lite`); any other package under them fails | PRD C-11 | `test_a_data_licence_passes_only_for_a_data_only_package`, `test_the_verdict_of_a_licence_expression` |
| No silent pass: the step fails for a `package.json` with no `package-lock.json` beside it or in a parent folder, and for a yarn or pnpm lock file | PRD C-11 | `test_a_package_json_without_a_lock_file_fails`, `test_a_lock_file_in_a_parent_folder_covers_a_package_json`, `test_a_yarn_or_pnpm_lock_file_fails` |

The JavaScript vulnerability scan (SEC-08, for example `npm audit --audit-level=critical`) is added by the first pull request that adds a `package-lock.json`, not here (guide, comment on #366, 15 December 2026).

## Course Checker role tests (`modules/checker/checker/roles.py`, `role_browser.py`), Release 1

FR-C-06 (the runner and its undo). Lab run on Moodle 5.3+ (11 December 2026, run and reported by the module
owner, on the branch before merge, against a course restored from the temporary B8.2 backup): 25 checks, 25
passed, after the first run (23 of 25) showed that narrow screens keep "Site administration" in a menu. The
learner's locked-week text added to the sample file passed in that first run. **15 December 2026**, over https with
the lab's own certificate authority (`CHECKER_LAB_CA_FILE`): three runs. The first two had one timeout each
(24 of 25; opening the course page, a different one each time) and changed the runner: a step now waits up to 60
seconds, and a page is read once its content is loaded, with up to 10 more seconds for the rest. The third run
passed 25 of 25 with nothing "not proven". Result record: a folder in `CHECKER_ARTEFACT_DIR`, not the `checker.role_run`
database row of design 5.2 (the checker has no database yet). Tests: `modules/checker/tests/test_role_runner.py`
(fake browser) and `test_role_browser.py` (imitation pages; skipped where Chromium is not installed, including CI).

| Statement | Requirement | Test |
|---|---|---|
| Five roles on five window sizes (the three profiles; the laptop at 100, 125 and 150 % zoom); the visitor needs no account | FR-C-06, UI-02, G-3 | `test_the_screen_sizes_are_the_three_profiles_of_ui_02`, `test_a_passing_run_tests_every_role_on_every_size`, `test_the_window_has_the_size_and_scale_of_the_profile` |
| A text to see must be visible; a text not to see is absent from the whole page, a closed menu included, and scripts are not text | FR-C-07, C2.7 | `test_a_missing_visible_text_fails_that_cell_with_a_screenshot`, `test_a_forbidden_text_in_a_hidden_menu_still_fails`, `test_hidden_text_is_in_the_full_text_only_and_scripts_are_not_text` |
| One retry, then fail with a screenshot. The waits (60 seconds for a step, up to 10 more for a page to finish loading) are waits for an event that carry on when it does not come, not sleeps that hide a timing problem: the lab answers slowly, which the first two lab runs of 15 December showed | Module rule 5 | `test_a_flaky_step_is_retried_once_and_can_then_pass`, `test_a_wrong_first_answer_is_retried_too`, `test_a_step_that_fails_twice_is_an_error_with_a_screenshot` |
| A text only in a closed menu does not satisfy `must_see` (the narrow-screen "Site administration" case) | FR-C-07, UI-02 | `test_a_text_only_in_a_closed_menu_does_not_satisfy_must_see` |
| The lab's own certificate authority: Python checks the lab against `CHECKER_LAB_CA_FILE` only; Chromium is given the key hashes of the CA and of the checked server; a missing or empty file is refused without its path, and `--check` says so | C-06, SEC-04 | `test_without_a_ca_file_nothing_changes`, `test_python_trusts_the_lab_ca_and_only_when_it_is_given`, `test_a_missing_or_empty_file_is_refused_without_its_path`, `test_chromium_is_told_the_key_hash_of_the_ca_and_of_the_checked_server`, `test_a_server_the_ca_does_not_vouch_for_gets_no_pin`, `test_a_browser_error_shows_chromiums_code_and_not_the_address`, `test_chromium_opens_the_lab_with_the_ca_and_refuses_it_without` (`test_lab_tls.py`); `test_a_wrong_lab_ca_file_is_named_in_check_and_not_called_a_silent_site` |
| A forbidden text no page ever showed is "not proven", so a typo cannot pass | FR-C-07 | `test_a_forbidden_text_that_no_page_ever_showed_is_not_proven` |
| Each account signs in once and the state stays in memory; the administrator signs in by hand | C-06 | `test_each_role_signs_in_once_and_the_visitor_never`, `test_an_account_that_cannot_sign_in_is_named_without_its_password` |
| Read-only on Moodle; neither the output nor the files hold the lab address or a password; artefacts stay outside the repository | A7 rule 3, C-06 | `test_neither_the_output_nor_the_files_hold_the_address_or_a_password`, `test_the_artefact_folder_must_be_set_and_outside_the_repository`, `test_a_failing_step_is_named_without_the_address` |
| `--dry-run` and `--check` open no browser; `runs delete` removes one run by its id only | OPS-05 | `test_dry_run_says_what_it_would_do_and_opens_nothing`, `test_check_reads_the_file_and_the_record_and_opens_no_browser`, `test_a_stored_run_can_be_deleted_by_its_id`, `test_only_a_run_id_is_accepted_so_nothing_else_can_be_deleted` |

## Course Checker integration harness (`modules/checker/checker/integration.py`, `harness_browser.py`), Release 1

FR-C-08, part: **not complete** (the grading and video smoke stages are wired to the modules' commands but take a mentor session set by hand; lab run on the branch 28 December 2026, `integration-20261228T094840Z-e7b972`: Video smoke pass, Grading smoke not run; the Studio build stage is built with `--build-id` and not yet run on a real Studio build). Lab runs on Moodle 5.3+,
run and reported by the module owner, on the branch before merge. 11 December 2026 (before the check stage
was added): restore, enrol and 25 of 25 role checks passed, and `--undo` deleted a restored course.
**15 December 2026**, over https with the temporary merged-baseline backup (v3): the check, restore, enrol and
role-test stages passed, and the run was undone. **Not verified:** a run on the merged code and a launch through
the gateway. Tests: `modules/checker/tests/test_integration.py` and `test_harness_browser.py` (skipped where
Chromium is not installed, including CI). Two points go beyond design §6.2: the `--backup` option, and the
harness enrolling the test accounts (decision 0030).

| Statement | Requirement | Test |
|---|---|---|
| One command restores, enrols, tests roles and writes one report; stages that cannot run are listed | FR-C-08 | `test_a_clean_run_restores_enrols_tests_and_writes_one_report`, `test_stage_order_puts_enrolment_before_sign_in` |
| The sample package is checked, its report saved; an error finding fails the run and the other stages still run | FR-C-08 | `test_the_check_stage_reads_the_sample_course_and_saves_its_report`, `test_an_error_in_the_course_fails_the_run_but_the_other_stages_still_run`, `test_a_missing_time_zone_stops_the_run_before_any_sign_in` |
| A failed stage fails the run and the later ones are "not run" | FR-C-08 | `test_a_failed_restore_stops_the_later_stages_and_exits_1`, `test_a_failing_role_check_makes_the_run_fail` |
| A Studio build (`--build-id`) is checked from its backup and reported as one JSON per build and Moodle version: `build_id`, `moodle_version`, `outcome`, `message`; `passed` only when it restored | FR-C-08, FR-S-06 | `test_a_studio_build_that_restores_writes_one_json_with_four_fields`, `test_a_build_that_moodle_rejects_is_reported_failed`, `test_a_harness_fault_writes_no_result_so_the_build_stays_pending`, `test_a_course_id_not_found_after_the_restore_writes_no_result`, `test_moodles_own_error_page_is_a_rejection_but_a_silent_page_is_not`, `test_a_build_the_checker_cannot_read_fails_the_check_but_is_still_restored`, `test_a_run_without_a_build_id_writes_no_build_result`, `test_a_studio_build_run_names_the_backup_not_the_sample_package`, `test_a_run_without_a_build_id_still_names_the_sample_package`, `test_a_build_id_that_is_not_a_plain_id_stops_the_run_before_any_sign_in` |
| Undo deletes exactly the recorded courses, even one made before a failure, and keeps what it cannot delete | Design 6.3, OPS-05 | `test_undo_deletes_exactly_the_courses_of_that_run_and_its_files`, `test_a_course_made_before_a_failure_is_still_found_and_deleted`, `test_a_course_that_cannot_be_deleted_stays_recorded`, `test_delete_presses_only_when_the_page_names_the_harness_course` |
| Neither the report nor an error holds the lab address or a password | A7 rule 3 | `test_the_report_holds_no_address_or_password`, `test_a_missing_control_stops_with_the_step_and_a_screenshot_but_no_address` |
| Restore, enrol and look-up through Moodle's own pages | FR-C-08, A7 rule 1 | `test_restore_goes_through_the_pages_and_returns_the_new_course_id`, `test_enrol_picks_the_account_and_the_named_role`, `test_find_course_knows_a_missing_course` |
| Video and Grading smoke commands run as stages; unset is "not run"; an untrustworthy result, a timeout or a command that cannot start is `fail`; no session in the report | FR-C-08 | `test_harness_smoke.py` |
| `--dry-run` and `--check` open no browser | OPS-05 | `test_dry_run_opens_nothing`, `test_check_reports_the_site_and_leftover_courses_without_a_browser` |
| `--undo` refuses an edited record that names another course or has a bad id, and deletes nothing | Design 6.3, OPS-05 | `test_undo_refuses_a_record_that_was_changed` |

## LTI gateway: checker and Studio routes, CSRF (`libs/lti/gateway`), Release 1

**Not run against a Moodle site.** No tool web API uses the CSRF check yet.

| Behaviour | Requirement | Tests (`libs/lti/gateway/tests/test_csrf_and_tools.py`) |
|---|---|---|
| A checker or Studio launch reaches that tool; a tool without an address is not offered | SEC-01, SEC-02 | `test_a_launch_reaches_its_tool_and_has_a_session`, `test_a_tool_without_an_address_is_not_offered` |
| A learner is allowed on neither | EXT-07 | `test_a_learner_is_not_allowed` |
| A changing request needs the session's token in a header and our own origin | SEC-09 | `test_the_session_answer_carries_the_csrf_token_of_that_session`, `test_the_right_token_from_our_site_passes`, `test_anything_else_is_refused` |

## LTI gateway: session cookie lifetime (`libs/lti/gateway`), Release 1

| Behaviour | Requirement | Tests (`libs/lti/gateway/tests/test_gateway.py`) |
|---|---|---|
| The session cookie has no lifetime of its own, so a mentor active in a tool that checks the session server to server is not signed out after two hours; the server still ends an idle session | SEC-01, B3 §6 | `test_valid_launch_routes_to_its_tool`, `test_session_ends_after_two_hours_idle` |

## `checker check` for a Moodle backup (FR-C-01, FR-C-04), Release 1

| Behaviour | Requirement | Tests (`modules/checker/tests/test_check_backup.py`) |
|---|---|---|
| A `.mbz` file is checked like a package folder; the report says `mbz` and is named by the backup file; rules not built are `not checked` | FR-C-01, FR-C-04 | `test_a_backup_is_checked_and_reported_as_mbz` |
| A planted error in a backup is found with exit 1 | FR-C-03, FR-C-04 | `test_a_planted_error_in_a_backup_is_found` |
| A backup that cannot be read, or is over a limit, is exit 2 with the reason, never a finding or a clean result | FR-C-04, SEC-05, design 10 | `test_an_unreadable_backup_is_exit_2_not_a_result`, `test_a_backup_over_the_limit_is_exit_2` |
| A bad limit setting is exit 2; a file that is not `.mbz`, and a missing path, are usage errors | FR-C-04, OPS-05 | `test_a_bad_limit_setting_is_exit_2`, `test_input_that_is_not_a_package_folder_or_backup_is_an_error` |

## LTI gateway with the launch validator (`libs/lti/gateway`), Release 1

**Not run against a Moodle site.** Pending logins and sessions are held in memory.

| Behaviour | Requirement | Tests (`libs/lti/gateway/tests/test_connected.py`) |
|---|---|---|
| A mentor logs in, launches and has a session through the real validator | SEC-01, B3 §4, §6 | `test_mentor_logs_in_launches_and_has_a_session` |
| A learner is refused and gets no session | EXT-07 | `test_learner_launch_is_refused_and_leaves_no_session` |
| The service checks logins against the registered Moodle site only | SEC-01, B3 §7.1 | `test_app_from_env_checks_logins_instead_of_answering_503` |

## Course Checker stored runs (`modules/checker/checker/runs.py`), Release 1

**FR-C-09 is not complete:** this is storage only. **The SQL tests are skipped without PostgreSQL**,
and CI has none yet, so the table is NOT VERIFIED on PostgreSQL.

| Behaviour | Requirement | Tests (`modules/checker/tests/test_runs.py`) |
|---|---|---|
| A run is read only with its own course and Moodle | FR-C-09, SEC-02 | `test_another_course_cannot_read_a_run`, `test_a_command_line_run_is_shown_to_no_course` |
| Each queued run is claimed once and ended once | OPS-10, UI-04 | `test_each_queued_run_is_claimed_once_oldest_first`, `test_a_claimed_run_is_ended_once` |
| Names only, never paths | C-08, SEC-05 | `test_a_source_name_is_a_file_name_never_a_path`, `test_an_upload_reference_stays_in_the_upload_folder` |
| The migration is reversible | OPS-07 | `test_down_removes_the_checker_schema_and_up_makes_it_again` |

## Audit-log writer (`libs/audit_log`), OPS-06 (part)

One function, `record(connection, entry)`, inserts a row into `shared.audit_log` on the caller's connection. It
supports OPS-06 and does not complete it: **no command calls it yet**. Each command that changes something
calls it in a follow-up pull request, and until then those commands keep the audit step **NOT VERIFIED**
(decision 0027). Tests: `libs/audit_log/tests/`. The PostgreSQL tests run only with `TEST_DATABASE_URL`
pointing at an empty database; they ran on PostgreSQL 16.16 on the author's machine and **skip in CI** until the
CI PostgreSQL service is added (a separate pull request for the guide).

| Rule | PRD | Test(s) |
|---|---|---|
| One parameterised insert of module, actor, action, issuer, course and object ids; no value is written into the SQL text; the time is the database's | OPS-06, SEC-05 | `test_a_person_entry_is_one_parameterised_insert`, `test_no_value_is_written_into_the_sql_text`, `test_the_time_is_the_databases_not_the_callers` |
| A person needs the issuer; a course needs the issuer; only `system:<worker>` may omit it; sizes and characters are limited | OPS-06, decision 0024 item 6 | `test_a_bad_entry_is_refused_before_the_database`, `test_a_system_entry_may_have_no_issuer_and_no_course`, `test_a_system_entry_may_name_a_course` |
| `object_ids` hold at most 20 identifiers (integers or short identifier strings); names, titles and text are refused | OPS-06, OPS-04 | `test_object_ids_hold_only_short_identifiers`, `test_object_ids_accept_integers_and_identifier_strings` |
| A refusal repeats no value; a database failure shows only the error type and hides the original error | OPS-04, UI-05 | `test_a_refusal_never_repeats_the_value`, `test_a_database_failure_is_an_audit_error_with_only_the_error_type`, `test_every_message_says_what_to_do_next` |
| The writer reads no environment and opens no connection | decision 0024 item 4 | `test_the_writer_reads_no_environment_and_makes_no_connection` |
| On PostgreSQL 16: the row has every column and the database's time; entries stay in order; an entry cannot be changed; an entry written inside the caller's transaction disappears when that transaction is rolled back; a closed connection is an `AuditError` | OPS-06 | `libs/audit_log/tests/test_audit_postgres.py` (**skipped without a database**) |
| README with install, use, check and undo | OPS-09 | Read by a reviewer; no test |

| Behaviour | Requirement | Tests (`modules/checker/tests/test_report_explained.py`) |
|---|---|---|
| An item unreachable because of another finding is listed in `unreachable_explained` and the text report, and not counted | FR-C-04, design 3.6 | `test_an_explained_item_is_listed_and_not_counted` |

| Behaviour | Requirement | Tests (`modules/checker/tests/test_check_command.py`) |
|---|---|---|
| `checker check` runs CK-07 and CK-08; `--reference-model` gives CK-07 the template, and an unreadable one is exit 2 | FR-C-03, FR-C-04 | `test_a_template_model_is_read_and_given_to_the_rules`, `test_a_template_model_that_cannot_be_read_is_exit_2` |

## Shared gateway session client (`libs/gateway_session`), SEC-02, FR-C-09 and FR-S-10

Moved from `modules/studio/studio/auth.py` so the checker's web view and Studio read the gateway's session
with one client; Studio's behaviour and imports are unchanged.

| Behaviour | Requirement | Tests |
|---|---|---|
| Studio's session checks, now through the shared client | SEC-02, FR-S-10 | `modules/studio/tests/test_studio_session.py` |
| Each tool supplies its own sentences, and a missing one fails at start-up | UI-05, SEC-02 | `libs/gateway_session/tests/test_client.py` |
| `Principal.csrf_token`: the gateway's CSRF token reaches a tool, and `None` stands for an answer without one (an older gateway) | SEC-09, SEC-02 | `test_the_csrf_token_of_the_answer_reaches_the_principal`, `test_an_answer_without_a_csrf_token_gives_none` |
| A token that is present but not 64 lowercase hexadecimal digits is refused as a bad answer, so a garbled value is never kept | SEC-09, SEC-02 | `test_a_csrf_token_that_is_not_a_token_is_refused` |
| The shape the gateway writes (`lti.gateway.csrf.csrf_token`) is the shape the client accepts | SEC-09 | `test_the_gateway_s_own_token_has_the_shape_the_client_accepts` |
| Against the real gateway over HTTP, the client returns the token the gateway derives from the cookie (`csrf_token(cookie)`), so a client that drops it fails | SEC-09, SEC-02 | `test_a_real_session_answer_becomes_the_principal` |
| The token is left out of the printed form of a `Principal`, so a log line or a failing test's output does not carry it; equality still compares it | SEC-09, SEC-02 | `test_the_csrf_token_is_not_in_the_printed_form_of_the_principal` |

| Behaviour | Requirement | Tests (`modules/checker/tests/test_check_backup.py`) |
|---|---|---|
| CK-03 on a backup needs `--target-points`; without it the rule is `not checked` | FR-C-03, FR-C-04 | `test_ck03_on_a_backup_is_judged_only_against_a_given_target`, `test_a_target_that_is_not_a_positive_number_is_a_usage_error`, `test_a_package_takes_no_target` |

## Video job queue and worker (`modules/video/video/jobs/`), OPS-10 (part), Release 3

Heavy work runs in the worker, not in a web request. **NOT VERIFIED:** in a container, on the `tools` host, or on
a second host; nothing creates jobs yet. `test_job_store_postgres.py` **skips without `TEST_DATABASE_URL`**.

| Rule | PRD | Test(s) in `modules/video/tests/jobs/` |
|---|---|---|
| Steps run in order, each recorded; succeeded steps are not repeated | OPS-10, C4.5 | `test_the_steps_run_in_order_and_the_job_succeeds`, `test_a_retry_does_not_repeat_the_steps_that_succeeded` |
| A failed required step is retried with a wait, then fails the job; summary and slides do not stop it | C4.8 | `test_a_required_step_that_fails_stops_the_job_and_asks_for_a_retry`, `test_the_last_attempt_is_not_retried`, `test_an_optional_step_that_fails_does_not_stop_the_job`, `test_a_failed_job_is_queued_for_later_and_then_fails_for_good` |
| One worker per job; a job left running is recovered; only its holder may finish it | C4.5 | `test_two_workers_never_claim_the_same_job`, `test_a_job_left_running_is_recovered_and_only_its_new_holder_may_finish_it` |
| Errors shown are the step's own message, never a traceback or an error's text | UI-05, OPS-04 | `test_the_reason_is_the_steps_message_and_never_a_traceback`, `test_an_unexpected_error_is_recorded_without_its_text`, `test_the_worker_keeps_running_after_a_failed_poll_and_logs_only_the_type` |
| Programs are argument lists; a title cannot become an option | SEC-05 | `test_each_command_is_a_list_and_a_title_cannot_become_an_option` |
| A worker that lost its job stops and cannot change its steps | OPS-10 | `test_a_worker_that_lost_its_job_stops`, `test_a_worker_that_lost_its_job_cannot_touch_the_steps` |
| Each step sees only the settings it needs; paths are checked before use | SEC-05, C-08 | `test_a_step_gets_only_the_settings_it_needs_and_a_time_limit`, `test_a_path_that_leaves_the_store_starts_nothing` |
| A shown reason holds no warning, log line, control character or media path | UI-05, OPS-04 | `test_a_warning_printed_last_does_not_become_the_reason`, `test_the_reason_has_no_control_characters_no_media_root_and_a_limit` |
| Job changes are audited with the course | OPS-06 | `test_a_job_that_succeeds_makes_the_lesson_ready_and_is_audited` |

## Video lesson names and record (`modules/video/video/lessons/`), FR-V-02 (part), Release 3

`POST /lessons` exists; no page calls it. `test_lesson_create_postgres.py` and `test_lesson_form_postgres.py` **skip without `TEST_DATABASE_URL`**.

| Rule | PRD | Test(s) in `modules/video/tests/lessons/` |
|---|---|---|
| The folder follows the B6.1 template; slugs are lowercase ASCII with hyphens; numbers 1 to 99 | FR-V-02, B6.1 | `test_the_folder_follows_the_b6_template`, `test_slugs_are_lowercase_ascii_with_single_hyphens`, `test_numbers_are_from_1_to_99` |
| A title that cannot name a folder, or holds invisible characters, is refused | SEC-05, UI-05 | `test_a_title_that_cannot_name_a_folder_is_refused` |
| A new lesson is recorded and audited together; a duplicate is refused | FR-V-02, OPS-06 | `test_a_new_lesson_is_uploading_and_audited`, `test_an_existing_lesson_is_refused_and_nothing_is_recorded`, `test_one_lesson_and_one_entry_and_a_duplicate_is_refused` |
| The recorded course is the course of the folder | B6.1, SEC-02 | `test_the_recorded_course_is_always_the_course_of_the_folder`, `test_another_course_cannot_be_given_so_nothing_is_recorded` |
| `POST /lessons` takes the course from the session and names the folder from the course's short name; a bad form, an existing lesson, an unnamed course, no session and a foreign page are each refused | FR-V-02, SEC-02, SEC-09, UI-05 | `test_a_lesson_is_created_in_the_sessions_course_with_folder_names`, `test_a_course_in_the_form_is_ignored`, `test_a_bad_form_creates_nothing_and_says_what_to_fix`, `test_a_second_lesson_with_the_same_place_is_a_409`, `test_a_course_with_no_name_on_file_says_what_to_do`, `test_no_session_is_401_and_a_foreign_page_is_403`, `test_the_course_name_comes_from_the_link_of_this_platform_and_course` |

## Course Checker check worker (`modules/checker/checker/worker.py`), Release 1

**FR-C-09 is not complete:** there is no web page or upload route yet. The queue is faked in these
tests except `test_a_queued_run_goes_through_the_real_table`, which needs `TEST_DATABASE_URL`.

| Behaviour | Requirement | Tests (`modules/checker/tests/test_worker.py`) |
|---|---|---|
| A queued backup is checked outside a web request, its report stored and its upload deleted | FR-C-09, OPS-10 | `test_a_queued_backup_is_checked_stored_and_deleted` |
| A run that cannot be checked ends `failed` with what to do next, and the worker goes on | UI-05 | `test_an_unreadable_upload_fails_with_the_reason_and_is_deleted`, `test_a_missing_upload_fails`, `test_a_package_run_says_it_is_not_built`, `test_an_unexpected_error_fails_the_run_and_the_worker_goes_on` |
| A link is never followed; logs and errors hold no address, name or content | SEC-05 | `test_a_link_in_the_upload_folder_is_never_followed`, `test_a_database_failure_never_prints_the_address` |
| A wrong argument is refused and not repeated | OPS-05, C-06 | `test_a_wrong_argument_is_refused_without_its_value` |
| The end of a run is audited as the worker, in the same transaction as its result | OPS-06 | `test_the_end_of_a_run_is_audited_as_the_worker`, `test_a_queued_run_goes_through_the_real_table` |

## FR-S-02 (part): stored packages and versions (`modules/studio/studio/package_store.py`), Release 2

Demo step: the read routes in the next section call the store; nothing writes through a route yet. Run `pytest modules/studio/tests/test_package_store.py` with `TEST_DATABASE_URL` set to an empty PostgreSQL 16 database. Bloom level: Apply. **FR-S-02 is not complete:** no route that writes (the read routes are in the next section), no editor, and no cleanup of files that no version names. **NOT VERIFIED:** the SQL tests ran only on one machine against PostgreSQL 16 in a throwaway container (not in CI); the Studio image was not built; two services sharing one folder was not tried. Files: `modules/studio/studio/package_store.py`, `config.py`, `messages.py`, `modules/studio/Dockerfile`, `.env.example`.

| Behaviour | Requirement | Tests |
|---|---|---|
| A package is stored as one zip per version under a relative key with the version number and the start of the hash; `content_hash` is the SHA-256 of the zip; the version row records the author's `iss` and `sub` | FR-S-02, C-08, SEC-06 | `test_a_new_package_stores_its_first_version_as_one_zip`, `test_the_key_of_a_version_is_a_relative_storage_key` |
| Saving the same content makes no new version; a changed package is version 2 and version 1 stays readable | FR-S-02, FR-S-09 | `test_saving_the_same_content_makes_no_new_version`, `test_a_changed_package_is_version_two_and_version_one_stays` |
| A save that started from an old version is refused and stores nothing; saves at the same moment give one winner | FR-S-02 | `test_a_save_that_started_from_an_old_version_is_refused`, `test_saves_at_the_same_time_give_one_winner_and_clear_conflicts` |
| Another course cannot see, list, save, export or unpack a package, current or numbered; an unknown package gives the same answer | SEC-02 | `test_another_course_cannot_see_save_or_read_a_package`, `test_an_unknown_version_number_is_not_found` |
| A slug is unique within a course and not across courses; a bad slug touches neither the database nor the storage; a refused name leaves no file | FR-S-02, B1 | `test_a_slug_is_unique_in_a_course_but_not_across_courses`, `test_a_name_that_is_not_a_slug_touches_neither_database_nor_store` |
| A failing store leaves no row and the old version current; a closed database is a clear error; a folder that cannot be zipped touches neither | NFR failure rows (design section 10), UI-05 | `test_a_store_that_fails_leaves_no_row_and_the_old_version_intact`, `test_a_closed_database_is_a_clear_error_and_leaves_no_row`, `test_a_folder_that_cannot_be_zipped_touches_neither_database_nor_store` |
| A stored version unpacks and validates | FR-S-02, B1 | `test_a_stored_version_unpacks_and_validates` |
| Studio has no default storage folder, reads only `STUDIO_STORAGE_` variables, and refuses `s3` in Release 2 | OPS-02, EXT-04, design section 12 item 29 | `tests/test_storage_config.py` |
| The Studio image copies the shared storage adapter and key rules | OPS-01 | `tests/test_studio_dockerfile.py` |
| The image holds every shared library the module imports and the schemas `contracts` reads; the store imports and validates from only the files the `COPY` lines give | OPS-01 | `test_every_shared_library_the_module_imports_is_in_the_image`, `test_the_store_imports_and_finds_its_schemas_from_only_the_files_the_image_copies` |
| A stored zip is checked against its saved SHA-256 when it is read: a changed or damaged file is removed and refused as `storage_failed`, never exported or unpacked | FR-S-02, SEC-02 | `test_a_stored_zip_that_no_longer_matches_its_hash_is_not_handed_out` |
| A failure reading back a package that was saved is `read_failed` and does not say nothing was saved | FR-S-02, UI-05 | `test_a_failure_reading_back_a_saved_package_does_not_say_nothing_was_saved` |
| The README backup dumps the whole database (or `shared` and `studio` with the other modules' migration rows removed on restore), and says the dump is kept like the database (checked on PostgreSQL 16: a `shared`-only restore leaves Checker and Video without tables while `up --check` says nothing to apply) | OPS-08 | `tests/test_studio_readme_backup.py` |
| An empty `STUDIO_STORAGE_ROOT=` stops Studio at start-up; only no `STUDIO_STORAGE_` variable at all turns package storage off, and `.env.example` says so | OPS-02 | `test_an_empty_storage_root_stops_studio_and_only_no_storage_variable_turns_storage_off`, `test_env_example_does_not_say_an_empty_storage_root_is_allowed` |

## FR-S-02, FR-S-10 (part): package routes that read (`modules/studio/studio/packages_web.py`), Release 2

Demo step: with a mentor's gateway session, call `GET /api/packages` (the packages of the launch course), `GET /api/packages/{id}` (one, 403 for another course's), then `GET /api/packages/{id}/export` and compare the zip's SHA-256 with the `content_hash` shown. Bloom level: Apply. **FR-S-02 and FR-S-10 are not complete:** the routes that create, import and save do not exist, nor do the upload limits, validation on save, the preview or the editor. **NOT VERIFIED:** nothing was run against a launch from a live Moodle; the SQL tests ran on one machine against PostgreSQL 16 in a throwaway container (not in CI). Files: `packages_web.py`, `db.py` (`PostgresPackages`), `package_store.py` (`find_package`), `web.py`, `messages.py`. Tests: `modules/studio/tests/test_studio_packages_web.py` (no database) and `test_studio_packages_sql.py` (PostgreSQL), and two in `test_package_store.py`.

| Behaviour | Requirement | Tests |
|---|---|---|
| Without a session every route is 401; a learner is refused before anything is read | FR-S-10, SEC-02, EXT-07 | `test_without_a_session_every_route_answers_401`, `test_a_learner_is_refused_before_anything_is_read` |
| A mentor lists only the packages of the launch course; a mentor of another course sees theirs; an unlinked course is 403 `course_not_linked`; an administrator lists the launch course | FR-S-10, SEC-02 | `test_a_mentor_lists_only_the_packages_of_the_launch_course`, `test_a_mentor_of_another_course_sees_that_courses_packages_not_these`, `test_a_mentor_whose_course_is_not_linked_is_told_so`, `test_an_administrator_lists_the_launch_course_like_a_mentor`, `test_the_list_holds_only_the_launch_course_and_is_sorted_by_name` |
| Another course's package is 403 `other_course` (opened or downloaded); an administrator reaches any; an unknown or non-canonical id is 404 and never reaches the store | FR-S-10, design section 6 | `test_a_package_of_another_course_is_a_403_with_nothing_of_it_shown`, `test_an_administrator_opens_a_package_of_any_course`, `test_an_unknown_package_is_a_404_with_a_plain_message`, `test_an_id_that_is_not_in_canonical_form_is_a_404_and_never_reaches_the_store`, `test_a_mentor_of_another_course_cannot_open_or_download_the_package` |
| The answers hold the version number, hash and dates, never the author, storage key or course link | SEC-02, SEC-06 | `test_the_answers_hold_no_author_no_storage_key_and_no_course_link`, `test_the_list_shows_the_version_number_and_a_package_without_a_version` |
| The download is the stored zip (same SHA-256 as `content_hash`), named by package and version, and the temporary copy is removed afterwards or when the copy fails | FR-S-02 | `test_a_mentor_downloads_the_stored_zip_of_their_package`, `test_the_temporary_copy_is_removed_once_the_zip_is_sent`, `test_the_temporary_copy_is_removed_when_the_export_fails`, `test_the_temporary_copy_of_a_download_is_gone_afterwards`, `test_a_mentor_lists_opens_and_downloads_the_package_of_their_course` |
| A changed stored zip is never sent (500, names the administrator); a missing one is 503 "try again"; after a second save the current version is the one shown and sent | FR-S-02, SEC-02 | `test_a_stored_zip_that_was_changed_on_disk_is_never_sent`, `test_a_missing_stored_zip_is_a_503_that_says_to_try_again`, `test_after_a_second_save_the_current_version_is_the_one_shown_and_sent` |
| A store failure is answered with a message that fits reading, not saving; an unknown error is a 500 that repeats nothing; a database that cannot be reached keeps no address | UI-05, OPS-04 | `test_a_database_failure_is_a_503_with_a_message_that_fits_reading`, `test_an_unreachable_storage_is_a_503_that_says_to_try_again`, `test_a_store_error_the_routes_do_not_know_is_an_unnamed_500`, `test_an_unreachable_database_is_database_unavailable_and_its_text_is_not_kept` |
| Reading changes no row; without a database or a storage folder the routes say what to set | OPS-02 | `test_reading_changes_no_row`, `test_without_a_package_store_the_routes_say_what_to_set`, `test_the_service_reads_packages_only_with_a_database_and_a_storage_folder` |
| The access log names the route, never a package id or name | OPS-04 | `test_the_access_log_names_the_route_template_not_the_package_id` |
| `find_package` finds a package of any course (for a caller that checks the course) and `get_package` still refuses another course's | SEC-02 | `test_find_package_finds_a_package_of_any_course_for_a_caller_that_checks_the_course`, `test_find_package_on_a_closed_database_is_database_unavailable` |

## FR-S-02, FR-S-10 (part): the route that creates a package (`modules/studio/studio/packages_web.py`), Release 2

Demo step: with a mentor's gateway session, the CSRF token from `GET /lti/session` and the page's `Origin`, send `POST /api/packages?slug=new-course` with a course package zip as the body; then `GET /api/packages` shows it and its export unpacks to the same files. Bloom level: Apply. **FR-S-02 is not complete:** saving a new version, validation on save, the preview and the editor do not exist. Not verified: a save from a real Moodle launch in a browser, and the limits against a real large upload.

| Behaviour | Requirement | Tests |
|---|---|---|
| Without a session 401; a learner is refused and nothing is created; a mentor and an administrator create a package of the launch course, with the author from the session | FR-S-10, SEC-02, EXT-07 | `test_without_a_session_nothing_is_created`, `test_a_learner_is_refused_and_nothing_is_created`, `test_a_mentor_and_an_administrator_create_a_package_of_the_launch_course` |
| A save needs the session's CSRF token and the page's Origin, before the slug and the size; a session without a token never passes; without `GATEWAY_BASE_URL` it is a 503 that names it | SEC-09 | `test_a_save_without_the_right_token_and_origin_is_refused`, `test_the_csrf_check_comes_before_the_size_and_the_slug`, `test_a_session_that_has_no_token_never_passes`, `test_without_the_gateway_address_the_save_is_a_503_that_names_the_variable` |
| The slug is the B1 form and nothing more (B1 sets no length); a slug the unique index cannot hold is a 400, not a 503; an unlinked course is 403; the package goes to the launch course whatever the body says | FR-S-10, FR-S-02 | `test_a_slug_that_is_not_the_b1_form_is_a_400_and_nothing_is_created`, `test_a_long_slug_of_the_b1_form_is_not_refused_by_the_route`, `test_the_slug_rule_is_the_b1_form_and_nothing_more`, `test_a_slug_too_long_for_the_index_is_a_400_and_stores_nothing`, `test_a_long_slug_the_index_can_hold_is_stored`, `test_a_course_that_is_not_linked_gets_a_403`, `test_another_course_is_reached_only_through_its_own_launch` |
| The database account of `STUDIO_DATABASE_URL` needs only the grants the README lists, and each of them is needed (no superuser in the test) | SEC-02, FR-S-10 | `test_the_readme_has_a_block_of_grants`, `test_the_create_flow_works_with_only_the_documented_grants`, `test_every_documented_grant_is_needed` |
| The README says what Studio does today: none of the sentences that the routes made false, the page renderer claim matches the code, and every setting is in its table | OPS-04 | `test_the_readme_has_none_of_the_sentences_that_the_routes_made_false`, `test_the_readme_says_no_route_calls_page_html_only_while_that_is_true`, `test_every_variable_the_settings_read_is_in_the_readme_table` |
| The body is read only after the announced size passes: no length is 411, too long is 413 with the limit named, a header that lies is cut off, and the unzipped size and entry limits are refused | SEC-05 | `test_a_body_without_a_length_is_a_411_and_is_not_read`, `test_a_body_longer_than_the_limit_is_a_413_that_names_the_limit`, `test_a_body_that_is_longer_than_it_announced_is_cut_off`, `test_a_zip_that_unpacks_to_too_much_is_refused_with_the_limit`, `test_a_zip_with_too_many_entries_is_refused` |
| A zip that cannot be used is a 400 with its own code; a package with B1 errors is stored, because the save does not validate | FR-S-02, design §12 item 36 | `test_a_zip_that_cannot_be_used_is_a_400_with_its_own_code`, `test_a_package_with_b1_errors_is_stored_because_the_save_does_not_validate`, `test_unpack_zip_gives_the_same_files_as_import_zip`, `test_unpack_zip_does_not_validate_so_a_package_in_progress_is_unpacked`, `test_unpack_zip_refuses_what_import_zip_refuses_and_leaves_nothing` |
| A store error is answered with its status and text; an unknown code is a 500 that repeats nothing; the unpacked folder is removed on success and on failure | UI-05, OPS-04 | `test_a_store_error_is_answered_with_its_status_and_the_store_text`, `test_an_unknown_store_code_does_not_leak_its_text`, `test_the_unpacked_folder_is_gone_afterwards`, `test_the_unpacked_folder_is_gone_when_the_save_fails` |
| The package, its version 1 and the audit entry are one transaction; a failed entry or a taken name stores nothing and removes the zip file | OPS-06, SEC-02 | `test_the_audit_entry_is_written_with_the_package`, `test_an_audit_entry_that_cannot_be_written_stores_nothing`, `test_a_slug_that_is_taken_is_a_409_and_adds_nothing`, `test_a_hook_that_refuses_rolls_back_and_removes_the_file`, `test_the_hook_runs_inside_the_transaction_with_the_new_package` |
| The upload limits are settings, with the numbers decided by owner and peer (design §12 item 30, #432) as default; a bad value is refused and names the variable | SEC-05, OPS-02 | `test_the_upload_limits_default_to_the_designs_proposal`, `test_the_upload_limits_are_read_from_the_environment`, `test_a_bad_upload_limit_is_refused_and_the_message_names_the_variable` |
| The log holds the route but no token, slug, origin or zip; the collection takes no other write | OPS-04 | `test_the_log_holds_the_route_but_no_token_slug_origin_or_zip`, `test_the_collection_takes_no_other_writes` |
| The image holds `libs/lti` and `libs/audit_log`, and the web service imports from only the files the image copies | OPS-07 | `test_every_shared_library_the_module_imports_is_in_the_image`, `test_the_web_service_imports_from_only_the_files_the_image_copies` |

## Course Checker upload intake (`modules/checker/checker/uploads.py`), Release 1

**FR-C-09 is not complete:** no web route calls this yet. The database step is faked in these tests.

| Behaviour | Requirement | Tests (`modules/checker/tests/test_uploads.py`) |
|---|---|---|
| An upload is stored under a random name, private to the service, and queued for the mentor's course | FR-C-09, SEC-02, C-08 | `test_the_file_is_stored_under_a_random_name_and_queued_for_the_course` |
| A wrong kind, name or size is refused with what to do, and no file or run stays | SEC-05, UI-05 | `test_a_refused_upload_queues_nothing_and_leaves_no_file`, `test_an_upload_exactly_at_the_limit_is_accepted`, `test_a_database_failure_leaves_no_file` |

## Course Checker stored-run input (`checker/runs.py`, migration `checker/0002_run_name`), Release 1

| Behaviour | Requirement | Tests (`modules/checker/tests/test_runs.py`) |
|---|---|---|
| A run name holds no format character or line or paragraph separator, in the code and in the table | FR-C-09, SEC-05 | `test_a_separator_or_invisible_character_in_a_name_is_refused`, `test_the_table_refuses_every_hidden_character_the_code_refuses`, `test_the_table_refuses_a_wrong_value` (PostgreSQL) |
| Results nested too deeply to write are refused before the database | FR-C-09 | `test_results_nested_too_deeply_are_refused_before_the_database` |

## FR-S-11 (part): `studio validate` (`modules/studio/studio/cli.py`), Release 2

Demo step: `cd modules/studio && PYTHONPATH=.:../../libs python -m studio validate ../../testdata/b8-3-planted-errors/missing-body/package` (exit 1). Bloom level: Apply. **FR-S-11 is not complete:** only `validate` exists (no `build`, no `import-mbz`), it runs only the B1 checks (the course rules, FR-S-03, are listed as not checked), and **`--config` is not offered**, so **OPS-05 is not met** for this command until the config reader is shared. Not verified: the Docker image has no command yet; the output was read on Windows only. Files: `studio/cli.py`, `studio/__main__.py`, `studio/messages.py`, `.env.example`.

| Behaviour | Requirement | Tests |
|---|---|---|
| A clean package exits 0; a package with B1 errors exits 1 and names each error with what to do; a zip gives the same errors as its folder | FR-S-11, B1, UI-05 | `test_a_clean_folder_exits_0_and_says_what_was_not_checked`, `test_each_planted_b1_error_exits_1_and_says_what_to_do`, `test_a_zip_gives_the_same_errors_as_the_folder`, `test_a_clean_zip_exits_0` |
| A result always says the course rules were not checked | FR-S-03 (not yet), UI-05 | `test_a_clean_folder_exits_0_and_says_what_was_not_checked` |
| Read-only: a folder or a zip changes nothing and leaves no temporary folder | OPS-05 | `test_the_command_writes_nothing_for_a_folder_or_a_zip`, `test_a_refused_zip_exits_2_and_leaves_nothing_behind` |
| `--dry-run` and `--check` give the plain result; both together are refused | OPS-05, decision 0020 | `test_dry_run_and_check_give_the_same_result_as_a_plain_run`, `test_dry_run_and_check_together_are_refused` |
| A missing path, a non-zip, a hostile zip, an unknown option and a bad `--config` file exit 2 with a message; an argument is never repeated; a crash inside the checker exits 2, never 1 | OPS-05, SEC-05, OPS-04 | `test_a_package_that_crashes_the_checker_exits_2_not_1`, `test_a_missing_path_exits_2_with_what_to_do`, `test_a_file_that_is_not_a_zip_exits_2`, `test_a_refused_zip_exits_2_and_leaves_nothing_behind`, `test_an_unknown_option_exits_2_and_is_never_repeated`, `test_config_is_not_offered_yet_and_the_file_is_not_read` |
| No refusal of a zip tells a terminal user to upload: the zip texts shared with the web say "create the zip again" or "try again" | FR-S-11, UI-05 | `test_no_refusal_of_a_zip_tells_a_terminal_user_to_upload` |
| Site protected idnumbers from `STUDIO_PROTECTED_IDNUMBERS` are applied; a bad value exits 2 naming the variable | B1.4, OPS-02 | `test_protected_idnumbers_from_the_environment_are_applied`, `test_a_bad_protected_idnumber_setting_exits_2_naming_the_variable` |
| Course text is escaped; the output is UTF-8 on any console; `python -m studio validate` runs as a process | OPS-04, UI-05 | `test_course_text_is_escaped_so_it_cannot_rewrite_the_screen`, `test_a_hostile_folder_name_is_escaped_in_the_output`, `test_the_output_is_utf8_even_when_the_console_is_not`, `test_python_m_studio_validate_runs_as_a_process` |

## FR-S-11 (part 2): `studio build` (`modules/studio/studio/cli.py`), Release 2

Demo step: `cd modules/studio && PYTHONPATH=.:../../libs python -m studio build ../../testdata/b8-2-sample-course/package --output sample.mbz` (exit 0, one new file), then the same line again (exit 2: the file is not replaced). Bloom level: Apply. **FR-S-11 is not complete:** `import-mbz` does not exist, `--mode sections-only` is refused until FR-S-07 merges and the harness has proved it, `--config` reads `dry-run`, `check` and `output` (decision 0020). **Open limitation:** the command keeps no build record. The guide decided on 20 December 2026 ([#473](https://github.com/narenccode/learnops/pull/473#issuecomment-7889361673)) that every generated `.mbz` must be tied to a stored package version with a version number, package hash and build record, so **FR-S-09 and FR-S-11 are not met for this command**. **NOT VERIFIED:** that Moodle restores a file made this way (only the harness shows that); the Docker image has no command yet; the output was read on Windows only.

| Behaviour | Requirement | Tests |
|---|---|---|
| A clean folder or zip builds exactly the file the library builds; the mode defaults to full | FR-S-11, FR-S-06 | `test_a_clean_folder_builds_the_same_file_as_the_library`, `test_a_zip_builds_the_same_file_as_the_folder`, `test_the_mode_defaults_to_full` |
| A package with B1 errors, or one that names another mode, exits 1, says what to do and writes no file | FR-S-11, UI-05 | `test_each_planted_error_exits_1_says_what_to_do_and_writes_no_file`, `test_a_package_that_names_another_mode_than_the_one_asked_for_is_not_built` |
| `--dry-run` lists the sections, activities and output path and writes nothing; `--check` says whether it would build; both together are refused | OPS-05, decision 0020 | `test_dry_run_says_what_would_be_written_and_writes_nothing`, `test_dry_run_needs_no_output_name`, `test_check_exits_0_for_a_package_that_would_build_and_writes_nothing`, `test_check_exits_1_for_a_package_that_would_not_build`, `test_dry_run_and_check_together_are_refused` |
| A real run needs `--output`; an existing file is never replaced, not even one made after the check; a missing folder is refused and not created; a failed write leaves no partial file; the package is not changed | OPS-05, UI-05 | `test_a_real_run_needs_an_output_name`, `test_an_existing_file_is_never_replaced`, `test_a_dry_run_and_a_check_refuse_an_output_a_real_run_would_refuse`, `test_a_file_made_after_the_check_is_still_not_replaced`, `test_an_output_in_a_folder_that_does_not_exist_is_refused_and_creates_nothing`, `test_a_failed_write_leaves_no_partial_file`, `test_the_package_is_not_changed` |
| `sections-only`, an unknown mode, a missing path and a non-zip exit 2 with a message | OPS-05, FR-S-07 (not yet) | `test_sections_only_is_refused_until_the_harness_has_proved_it`, `test_an_unknown_mode_exits_2_with_the_usage`, `test_a_missing_path_exits_2_with_what_to_do`, `test_a_file_that_is_not_a_zip_exits_2`; the file: `test_the_config_file_gives_check_and_output`, `test_a_key_build_does_not_read_exits_2` |
| `STUDIO_BUILD_TIMEZONE` and `STUDIO_PROTECTED_IDNUMBERS` are applied; a bad time zone exits 2 naming the variable | OPS-02, B1.4 | `test_the_build_time_zone_is_read_from_the_environment`, `test_a_bad_time_zone_exits_2_naming_the_variable`, `test_protected_idnumbers_from_the_environment_are_applied` |
| `python -m studio build` runs as a process | FR-S-11 | `test_python_m_studio_build_runs_as_a_process` |

## `libs/moodle_ws` write rules B4 R16 to R18 (support for FR-G-06)

Files: `libs/moodle_ws/grade_write.py`, `libs/moodle_ws/client.py`, tests in
`libs/moodle_ws/tests/test_grade_rules_r16_r18.py`. FR-G-06 is not implemented by these rules; the
write worker uses them. Tests use fakes that follow the Moodle source and the 5.3 lab shapes. One write
was run on the 5.3 lab on 8 Dec 2026: VERIFIED, hidden from the learner, then undone by hand (README).

| Rule | Source | Test |
|---|---|---|
| R16: `mod_assign_get_grades` is read before the write; a learner with a grade of 0 or more is `REFUSED_ALREADY_GRADED` and nothing is sent; no row, warning code 3, an empty or null value or a negative value is no grade; another learner's grade does not count | B4 R16 (guide, #112, 26 Nov); lab 26 Nov and 7 Dec | `test_r16_the_grades_are_read_before_the_write`, `test_r16_a_learner_with_a_grade_is_refused_and_nothing_is_sent`, `test_r16_every_form_of_no_grade_lets_the_write_go_ahead`, `test_r16_a_null_grade_is_no_grade`, `test_r16_another_learners_grade_does_not_count`; `test_grade_write.py`: `test_r16_a_lock_between_the_state_check_and_the_grades_read_is_refused` |
| R16: grades that cannot be read refuse the write (`REFUSED_STATE_UNKNOWN`, or `ACCESS_DENIED` for a permission error) | B4 R16, R12 (fail closed) | `test_r16_grades_that_cannot_be_read_refuse_the_write`, `test_r16_a_failed_grades_read_sends_nothing` |
| R16 (review on #344): `mod_assign_get_grades` returns only the latest attempt's row, so only the latest attempt (`lastattempt.submission`, or `teamsubmission` for a team assignment, both seen on the 5.3 lab on 7 Dec) is written to; another or an unreadable attempt is `REFUSED_STATE_UNKNOWN` before the grades read | B4 R16, §6a, R12 | `test_r16_a_hidden_grade_on_an_earlier_attempt_is_never_replaced`, `test_r16_a_write_to_an_attempt_after_the_latest_is_refused`, `test_r16_the_latest_attempt_is_written`, `test_r16_a_team_assignment_reads_the_team_submission`, `test_r16_a_latest_attempt_that_cannot_be_read_refuses_the_write` |
| R17: a feedback comment while the assignment's comments are off is `REFUSED_COMMENTS_OFF` before any call; comments off with no comment is written | B4 R17 | `test_r17_a_comment_with_comments_off_is_refused_before_any_call`, `test_r17_comments_off_without_a_comment_is_written`, `test_r17_a_comment_with_comments_on_is_written` |
| R17 (review on #344): a parameter name with `[` or `]` (a flat `plugindata[...]` name), or a `plugindata` that is not a mapping, is `InvalidParameters` before any call, with comments on or off | B4 R17 | `test_r17_flat_names_or_a_plugindata_that_is_not_a_mapping_are_refused` |
| R18: separate groups on the course or the assignment, or an unreadable group mode, is `REFUSED_GROUP_MODE` before any call | B4 R18 | `test_r18_separate_groups_is_refused_before_any_call`, `test_the_context_marks_separate_groups_on_the_course_or_the_assignment` |
| The write context: three reads once per assignment; bad ids refused before reading; an assignment not in the course is `UnexpectedResponse`; a missing context or one for another assignment refuses the write before anything is sent | B4 R17, R18 | `test_the_context_reads_course_contents_and_assignment`, `test_the_context_reads_whether_comments_are_on`, `test_an_assignment_not_in_the_course_is_unexpected`, `test_bad_ids_are_refused_before_reading`, `test_a_missing_or_other_context_refuses_the_write` |

## Grading: `grading fetch`, read-only (`modules/grading`), Release 4

Files: `modules/grading/grading/fetch.py`, `cli.py`, `config.py`, `__main__.py`; tests in
`modules/grading/tests/test_fetch.py` and `test_fetch_cli.py`. Part of FR-G-01: **FR-G-01 was not
complete at this step; it is complete since the lab run of 28 December 2026** (the owner's statement; the guide decides at the gate; section "FR-G-01 on the Moodle 5.3 lab, full fetch"). The command reads Moodle and lists what a fetch would take, with each assignment's marking
table; `--dry-run` downloads report files, in memory only; it stores nothing. Run only against a fake
Moodle.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-01 (part): the fetch rules: team submission, not points (Scale, guide 7 Dec), no grade, description not shown, marking workflow off are skipped with the reason; only submitted work is graded, and only in a state the guarded write accepts: ready for release, released or another state is listed with it, not graded and not counted (B4 R3, review on #397); the parts found or their reason code; without a file reader (`--check`) a report file is said not downloaded | `test_fetch.py` (the 13 rule tests, including `test_submitted_work_is_graded_only_in_a_state_the_write_accepts`, `test_every_locked_state_of_the_write_is_not_graded`); `test_fetch_cli.py`: `test_released_and_ready_for_release_work_is_listed_but_not_to_grade` | E5 step 4 (later) | Apply |
| FR-G-01 (part), B1.3, EXT-09: the marking table is read from the description with the shared reader (`read_marking_table_html`), Course Studio's own HTML and the editor's added tags included; a description that is not HTML, no table, a table outside the exact form (the reader's code and row) and a total that is not the maximum grade (`grade_scale_mismatch`, design "grade composition") are skipped with the reason, their submissions not read; the table's text is never printed | `test_fetch.py`: `test_the_marking_table_is_read_with_its_criteria_and_points`, `test_a_table_the_moodle_editor_wrapped_is_still_read`, `test_a_description_without_a_marking_table_is_skipped`, `test_a_broken_marking_table_is_skipped_with_the_readers_reason`, `test_a_table_total_that_is_not_the_maximum_grade_is_skipped`, `test_a_description_that_is_not_html_is_skipped`, `test_the_table_is_read_only_after_the_cheaper_reasons`; `test_fetch_cli.py`: `test_an_assignment_without_a_good_table_is_listed_with_why_and_not_read`, `test_the_output_never_holds_submission_text_or_links` | E5 step 4 (later) | Apply |
| FR-G-01 (part), B1.5 rule 4, design SEC-05: the report file is downloaded only when the online text has no `Report:` section, `report.md` before `report.txt`, one file; external and over 1 MB (proposed) refused before downloading; not UTF-8 or a NUL byte is `report_file_not_text`; a no-break space is not defined (B1.3); not found is a reason, another Moodle failure or a length other than listed stops the run; not for work that is not to grade; `--check` downloads nothing; the report is never printed | `test_fetch.py`: `test_a_report_file_is_downloaded_and_read_when_the_text_has_no_report`, `test_report_md_is_taken_before_report_txt_and_only_one_file_is_downloaded`, `test_no_file_is_downloaded_when_the_text_has_a_report_or_there_is_no_report_file`, `test_a_report_file_that_cannot_be_used_says_why`, `test_a_report_file_moodle_cannot_find_says_so`, `test_another_moodle_failure_while_downloading_stops_the_fetch`, `test_a_utf8_byte_order_mark_is_not_part_of_the_report`, `test_files_are_not_downloaded_for_work_that_is_not_to_grade`, `test_without_a_file_reader_a_report_file_is_said_not_downloaded`; `test_fetch_cli.py`: `test_dry_run_downloads_the_report_file_and_never_prints_it`, `test_check_downloads_nothing`, `test_a_report_file_moodle_cannot_find_is_a_reason_not_a_stop`, `test_a_file_of_another_length_than_moodle_listed_stops_the_fetch`, `test_a_report_file_too_large_is_not_downloaded` | E5 step 4 (later) | Apply |
| OPS-05, C-05: `--dry-run` reads and lists, changes nothing; `--check` exit 0 OK, 1 course not found, 2 error; without a database a normal run is refused before Moodle is contacted (since the fetch worker, a normal run queues a job); bad usage is exit 2 | `test_dry_run_lists_what_a_fetch_would_take`, `test_check_is_ok_when_the_reads_answer`, `test_check_reports_a_missing_course_as_a_problem`, `test_dry_run_with_a_missing_course_is_an_error`, `test_without_a_database_a_normal_run_is_refused_before_contacting_moodle`, `test_bad_usage_is_exit_2` | — | Apply |
| Decision 0020: `--config` keys are the options, the command line wins; unknown keys, wrong types, repeated keys and bad YAML are refused without echoing the file | `test_the_config_file_supplies_values_and_the_command_line_wins`, `test_a_bad_config_file_is_refused_without_echoing_it`, `test_a_missing_config_file_is_exit_2` | — | Apply |
| OPS-04, SEC-03, UI-05: the output holds no submission text, link or token; Moodle failures and missing settings are exit 2 with the library's fixed message; control characters in Moodle's names are not printed; a character the output cannot encode is replaced, so the run does not stop (review on #397) | `test_the_output_never_holds_submission_text_or_links`, `test_a_moodle_failure_is_exit_2_with_the_librarys_message`, `test_missing_settings_are_exit_2_and_name_the_variable`, `test_control_characters_in_moodle_names_are_not_printed`, `test_a_name_the_output_cannot_encode_does_not_stop_the_run` | — | Analyse |

## Video upload file checks (`modules/video/video/uploads/`), FR-V-01 (part), Release 3

The checks only: no upload server, route or page yet. File heads in the tests are written by hand.

| Rule | PRD | Test(s) in `modules/video/tests/uploads/` |
|---|---|---|
| mp4, mov, mkv and webm up to 4 GB | FR-V-01, SEC-05 | `test_the_four_types_are_accepted`, `test_a_wrong_name_or_size_is_refused`, `test_four_gigabytes_is_the_last_accepted_size`, `test_a_mov_is_accepted_with_a_quicktime_or_an_mp4_brand` |
| The content must match the type, not only the extension | SEC-05 | `test_matching_content_is_accepted`, `test_content_that_is_not_the_named_container_is_refused` |
| Chunk size configurable, default 90 MB, below the 100 MB proxy limit | FR-V-01 | `test_the_defaults_fit_the_proxy`, `test_the_settings_can_be_lowered`, `test_a_setting_outside_its_range_is_refused` |

## Grading: the `http_ok` check (`modules/grading`), Release 4

Files: `modules/grading/grading/http_ok.py`, tests in `modules/grading/tests/test_http_ok.py`. Part of
FR-G-02: **FR-G-02 is not complete.** The check exists; the http_check worker, the queue and stored
results do not (they need #303). Run only against a fake network and local test servers on 127.0.0.1.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-02 (part), C3.5: a 2xx answer within 10 s passes; another status, a timeout, a refused connection or an unresolved name fails; one deadline covers the whole check | `test_a_2xx_answer_passes`, `test_an_empty_path_is_asked_as_slash`, `test_another_status_fails`, `test_a_demo_that_does_not_answer_fails`, `test_a_name_that_does_not_resolve_fails`, `test_the_whole_check_has_one_deadline` | E5 step 4 (later) | Apply |
| Design §9.3: only http(s) without credentials; every address must be public (loopback, private, link-local, metadata, shared, multicast, reserved, IPv4-mapped, NAT64, numeric forms); one non-public answer refuses the name; extra ranges can be blocked; refused before connecting (`error`) | `test_a_url_that_is_not_plain_http_is_an_error`, `test_an_address_that_is_not_public_is_refused`, `test_a_public_address_is_allowed`, `test_one_private_answer_among_public_ones_refuses_the_name`, `test_the_labs_own_ranges_can_be_blocked_too`, `test_numeric_and_local_names_are_refused_with_the_real_resolver` | — | Analyse |
| Design §9.3: at most 3 redirects, each checked again for scheme and address | `test_a_redirect_is_followed_and_checked_again`, `test_a_relative_redirect_stays_on_the_same_host`, `test_a_redirect_to_a_private_address_is_refused`, `test_a_redirect_to_another_scheme_is_refused`, `test_more_than_three_redirects_is_an_error`, `test_a_redirect_without_a_location_fails` | — | Analyse |
| Design §9.3: the connection goes to the checked address with the real host name (no second lookup) | `test_the_pinned_connection_goes_to_the_checked_address_with_the_real_host_name` | — | Apply |
| Review on #398, C3.5: the 10 s deadline covers the whole exchange, over HTTP and HTTPS (a watchdog shuts the connection down, the TLS socket itself for HTTPS; an answer after the deadline is a timeout) | `test_a_slow_trickle_is_a_timeout_at_the_deadline`, `test_a_slow_trickle_over_https_is_a_timeout_at_the_deadline`, `test_an_answer_after_the_deadline_is_a_timeout_not_a_pass` | — | Analyse |
| Review on #398: every input gives a result: a host that is not a DNS name, a redirect that cannot be joined, an address that cannot be sent are `error`; a resolver `ValueError` is a failed name; a non-ASCII path or redirect is percent-encoded | `test_a_host_that_is_not_a_dns_name_is_an_error_with_the_real_resolver`, `test_a_resolver_value_error_is_a_failed_name`, `test_a_redirect_that_cannot_be_joined_is_an_error`, `test_an_address_that_cannot_be_sent_is_an_error`, `test_a_non_ascii_path_and_redirect_are_percent_encoded`, `test_a_non_ascii_path_reaches_a_real_server_encoded` | — | Analyse |
| Review on #398, design §9.3: IPv6 outside `2000::/3` (IPv4-compatible, site-local) is refused; HTTPS checks the certificate and the real name while connecting to the checked address | `test_an_address_that_is_not_public_is_refused`, `test_https_goes_to_the_checked_address_with_the_real_name`, `test_https_refuses_a_certificate_the_system_does_not_trust`, `test_https_refuses_a_certificate_for_another_name` | — | Analyse |

## Course Checker planted errors (`modules/checker/tests/test_planted_errors.py`), Release 1

PRD C2.7, first acceptance line. The four package variants and the B8.2 package run in CI; the ten
`.mbz` variants and two sample backups run only with `CHECKER_B83_DIR` (the files are not in Git).
**Not met yet:** the v2 sample backups get CK-09 on all four tasks, which have no marking table in Moodle.

| What holds | Requirement | Tests |
|---|---|---|
| Each of the 14 planted errors is reported on its element, with nothing unexpected | FR-C-02, FR-C-03 | `test_a_planted_error_in_a_package_is_found`, `test_a_planted_error_in_a_backup_is_found` |
| The sample package has no error, and neither have the v3 sample backups (they carry their marking tables) | FR-C-02 | `test_the_sample_course_package_has_no_error`, `test_a_sample_course_backup_has_no_error` |

## Video lesson status (`modules/video/video/status/`, `libs/gateway_session`), FR-V-10 (part), Release 3

Data routes only; no page yet. Fake gateway and store in the route tests; `test_status_postgres.py` **skips without
`TEST_DATABASE_URL`**. `test_gateway_contract.py` runs the client against the real gateway app with a hand-made session; **NOT VERIFIED** with a Moodle launch.

| Rule | PRD | Test(s) |
|---|---|---|
| Only a checked mentor or administrator session reads anything; a learner is refused | SEC-02, EXT-07 | `libs/gateway_session/tests/test_client_http.py`; `test_a_real_session_answer_becomes_the_principal`, `test_the_real_refusals_are_understood`; `test_without_a_cookie_nothing_is_read`, `test_a_refused_session_reads_nothing` |
| A course sees and retries only its own lessons | SEC-02 | `test_the_list_and_detail_show_the_failed_step_to_its_own_course_only`, `test_retry_queues_the_job_again_and_records_who_asked` |
| The failed step and its reason are shown; only a failed lesson can be retried | FR-V-10 | `test_one_lesson_has_its_steps_and_an_unknown_one_is_404`, `test_a_lesson_that_has_not_failed_is_not_retried` |
| A retry comes from the page and is audited with the user and course | SEC-05, OPS-06 | `test_a_retry_that_did_not_come_from_our_page_is_refused`, `test_a_failed_lesson_can_be_retried_from_the_page`, `test_retry_queues_the_job_again_and_records_who_asked` |
| Logs name the user and course, never the cookie | OPS-04 | `test_the_request_log_names_the_user_and_course_and_never_the_cookie` |

## Video pages: wording and phone width (`modules/video/frontend/`), UI-02, FR-V-13, Release 3

| Rule | PRD | Test(s) in `modules/video/frontend/src/` |
|---|---|---|
| The approved message does not say learners see chapters: the pasted snippet is a video with captions | FR-V-13 | `pageFixes.test.ts` |
| "Open" and "Retry" in the lesson list are not broken inside a word on a narrow screen (the test reads the style rule; the layout was looked at in a headless browser at 375 and 683 px) | UI-02 | `pageFixes.test.ts` |

## Video embed snippet (`modules/video/video/snippet/`), FR-V-13 (part), Release 3

No route yet. **NOT VERIFIED:** pasted into a Moodle 5.3 Page.

| Rule | PRD | Test(s) in `modules/video/tests/snippet/` |
|---|---|---|
| An approved lesson gets its relative path and a video with captions | FR-V-13, C-08 | `test_an_approved_lesson_gets_its_path_and_a_video_with_captions` |
| Nothing for a draft, an unfinished lesson or another course | C-09, SEC-02 | `test_no_snippet_before_approval_or_for_another_course`, `test_the_lesson_is_looked_up_within_the_course` |
| Only an https base is used and the HTML cannot be broken out of | SEC-05 | `test_only_a_plain_https_base_is_used`, `test_a_base_address_cannot_break_out_of_the_attribute` |

## Course Checker mentor web API (`modules/checker/checker/web.py`), Release 1

Part of FR-C-09: **not complete** (no page, no package zip, no role-test results). Tests:
`modules/checker/tests/test_checker_web.py`. The database is faked except in
`test_on_postgresql_the_run_and_its_audit_entry_are_saved_together` (needs `TEST_DATABASE_URL`).

| What holds | Requirement | Tests |
|---|---|---|
| Every route but `/health` needs a gateway session; a mentor reads only their own course's runs, and another course's run looks unknown | FR-C-09, SEC-02 | `test_every_other_route_needs_a_session`, `test_a_mentor_reads_only_their_own_course` |
| An upload needs the session's CSRF token and our own origin, and is read only after both | SEC-09 | `test_an_upload_without_the_right_token_and_origin_is_refused`, `test_another_session_s_token_does_not_pass` |
| A wrong or too large upload says why and leaves no file and no run | FR-C-09, SEC-05, UI-05 | `test_a_wrong_upload_says_why_and_leaves_nothing` |
| A file a failed commit left behind is removed later; a file a waiting run names is kept | SEC-05 | `test_a_failed_commit_leaves_a_file_that_a_later_upload_removes`, `test_only_old_files_of_our_own_that_no_run_names_are_removed` |
| A chunked or unreadable upload is refused with a message of the tool | SEC-05, UI-05 | `test_a_chunked_upload_is_refused_before_its_body_is_stored`, `test_a_form_that_cannot_be_read_gets_our_answer` |
| A queued check is audited; when the audit entry cannot be written nothing stays | OPS-06 | `test_an_upload_is_queued_for_the_course_and_audited`, `test_an_audit_failure_keeps_no_upload` |

## Video re-processing (`modules/video/video/reprocess/`, `jobs/`), FR-V-11 (part), Release 3

Command line only; the administrator route is not built. `test_reprocess_postgres.py` **skips without
`TEST_DATABASE_URL`**. **NOT VERIFIED** with real media.

| Rule | PRD | Test(s) in `modules/video/tests/reprocess/` |
|---|---|---|
| An approved lesson's new files wait aside; the served ones stay | FR-V-11, C-09 | `test_a_rerun_of_an_approved_lesson_writes_to_the_waiting_folder`, `test_a_rerun_keeps_the_lesson_ready_and_waits_if_approved` |
| The path does not change and a failed re-run changes nothing | FR-V-11 | `test_only_a_first_run_is_written_in_place`, `test_a_draft_rerun_that_fails_midway_changes_no_served_file`, `test_a_finished_draft_rerun_replaces_the_files_and_keeps_the_old_ones`, `test_a_failed_rerun_leaves_the_lesson_as_it_was` |
| One job at a time, only with the raw file, audited | OPS-06, OPS-10 | `test_what_cannot_be_rerun_is_refused`, `test_one_job_at_a_time_and_a_dry_run_changes_nothing` |
| `--dry-run`, `--check` | C-05, OPS-05 | `test_the_lesson_folder_is_asked_for`, `test_only_a_lesson_folder_is_accepted`, `test_a_refusal_is_1_and_a_missing_database_is_2` |

## Grading: the `grading` schema and its job queue tables (`modules/grading/migrations`), Release 4

Files: `modules/grading/migrations/0001_grading_schema`, `0002_job`, `0003_worker_heartbeat` (`up` and `down`);
tests in `modules/grading/tests/test_grading_migrations_static.py` (no database) and
`test_grading_migrations_postgres.py` (PostgreSQL 16; skipped unless `TEST_DATABASE_URL` names an empty
database). Foundation for FR-G-01 to FR-G-08 (design §13 row 13, first part): no queue code, no worker and
nothing writes to the tables yet. The PostgreSQL tests were run on 14 Dec 2026 on a local, throwaway
PostgreSQL 16.16 (21 passed after the review on #404; each refusal is checked by the name of the rule that
refused it);
`python -m db_migrate up`, `up --check`, `down grading` three times and `up` again ran on an empty
database with every area's migrations. CI has no PostgreSQL, so CI skips them.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| OPS-07, decision 0024: numbered `up` and `down` scripts from `0001`, the first creates the schema, each `down` drops exactly what its `up` created, never with `CASCADE`, and only the `grading` schema is touched; no grants | `test_every_file_name_follows_decision_0024`, `test_every_up_has_a_down_and_the_numbers_have_no_gaps`, `test_the_first_migration_creates_the_grading_schema`, `test_each_down_drops_exactly_what_its_up_creates`, `test_down_scripts_never_cascade`, `test_no_url_columns_no_grants_and_only_the_grading_schema`; live: `test_down_removes_the_schema_and_up_applies_again` | — | Apply |
| FR-G-01 to FR-G-08 (foundation), design §5.2: `grading.job` and `grading.worker_heartbeat` have the design's columns and no other; times are `timestamptz`; the six job types and five statuses | `test_the_queue_tables_and_no_other_exist`, `test_every_column_of_the_design_is_present_and_no_other`, `test_the_job_key_is_a_generated_uuid_and_run_id_is_required`, `test_every_time_is_timestamptz`, `test_every_state_list_is_a_check_with_exactly_the_design_values`, `test_the_heartbeat_key_is_worker_and_host`; live: `test_a_fetch_job_is_queued_with_the_defaults`, `test_a_heartbeat_is_one_row_per_worker_and_host` | — | Apply |
| Design §5.3, B4 R8, R11: one job per idempotency key, which names its type; a `write` job runs once (`max_attempts` 1 and at most one attempt, so a second claim is refused; review on #404); a lease has an owner and an expiry together and a running job holds one; only `fetch` and `similarity` have no version; claiming uses `FOR UPDATE SKIP LOCKED` with indexes for due jobs and expired leases | `test_the_job_rules_of_design_5_3`, `test_the_claim_index_of_design_5_3`; live: `test_queuing_the_same_key_twice_is_refused`, `test_the_design_rules_refuse_a_bad_job`, `test_a_write_job_runs_once_and_a_running_job_holds_a_lease`, `test_a_second_claim_of_a_write_job_is_refused`, `test_the_claim_query_of_design_5_3_skips_a_locked_job` | — | Analyse |
## Video chapter title edits (`modules/video/video/chapters/titles.py`), FR-V-05 (part), Release 3

No route or page yet.

| Rule | PRD | Test(s) in `modules/video/tests/title_edits/` |
|---|---|---|
| A mentor changes titles only; the old file is kept | FR-V-05 | `test_only_titles_change_and_the_old_file_is_kept`, `test_the_same_titles_write_nothing` |
| A wrong count, a bad title or a broken file changes nothing | FR-V-05, SEC-05 | `test_a_bad_edit_changes_nothing`, `test_a_missing_or_broken_file_is_refused` |
| Every edit is audited with the course; no entry, no change | OPS-06 | `test_no_entry_means_no_change`, `test_a_failed_commit_puts_the_old_titles_back`, `test_a_storage_failure_changes_nothing_and_hides_its_text`, `test_indic_titles_keep_their_joiners`, `test_joiners_alone_and_other_invisible_characters_are_refused`, `test_a_failed_edit_cannot_undo_a_later_one`, `test_the_database_lock_is_held_during_the_edit_and_then_released` (needs `TEST_DATABASE_URL`), `test_an_interrupted_commit_puts_the_old_titles_back`, `test_a_failed_restore_says_how_to_do_it_by_hand` |

## Grading: the job queue (`modules/grading/grading/jobs/queue.py`), Release 4

Tests in `modules/grading/tests/test_job_queue_postgres.py` (PostgreSQL 16; skipped unless
`TEST_DATABASE_URL` names an empty database; CI has none, so CI skips them) and `test_job_queue_settings.py`.
Foundation for FR-G-01 to FR-G-08 (design §13 row 13, second part): no worker uses it yet. Run on
14 Dec 2026 on a local, throwaway PostgreSQL 16; three deliberate breaks (an expired write reclaimed, no
`SKIP LOCKED`, finishing without the lease) each failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| Design §5.3: queuing the same idempotency key returns the existing job; a job can be queued to run later | `test_a_job_is_queued_with_the_settings_attempts`, `test_queuing_the_same_key_returns_the_existing_job`, `test_a_job_can_be_queued_to_run_later` | — | Apply |
| Design §5.3: a claim takes the oldest due job of the types asked for and leases it; a job another worker has locked is skipped, not waited for; an expired lease returns the job to the pool and counts an attempt; no attempts left is `attempts_exhausted` and is audited as `job.failed` atomically; only the lease holder extends, finishes or fails it | `test_a_claim_takes_the_due_job_and_holds_a_lease`, `test_a_claim_takes_only_the_types_asked_for`, `test_the_oldest_due_job_is_claimed_first`, `test_a_job_locked_by_another_worker_is_skipped_not_waited_for`, `test_an_expired_lease_returns_the_job_to_the_pool`, `test_an_expired_job_with_no_attempts_left_fails`, `test_the_lease_holder_extends_its_lease`, `test_finish_marks_the_job_done_and_drops_the_lease`, `test_only_the_lease_holder_can_fail_a_job` | — | Analyse |
| Review on #406: fencing: `extend_lease`, `finish` and `fail` act only for the claim that holds the lease (same worker, same attempt, lease not expired); a stale claim, even with the same worker name, cannot finish, fail or extend the newer attempt; an expired lease changes nothing before the job is claimed again | `test_a_stale_claim_cannot_finish_the_newer_attempt`, `test_a_stale_claim_cannot_fail_or_extend_the_newer_attempt`, `test_an_expired_lease_changes_nothing_before_the_job_is_claimed_again` | — | Analyse |
| Design §5.3, §10.1, B4 R8, R11: a write job runs once: never claimed again after its lease expires, never queued again after a failure | `test_a_write_job_is_queued_to_run_once`, `test_an_expired_write_is_never_claimed_again`, `test_a_write_is_never_queued_again_after_a_failure` | — | Analyse |
| Design §5.3: a failure queues the job again after a delay while it has attempts left, otherwise it is final | `test_a_failure_with_a_retry_queues_the_job_again_later`, `test_a_failure_without_a_retry_or_attempts_left_is_final` | — | Apply |
| OPS-03, design §5.2: one heartbeat row per worker and host, refreshed | `test_a_heartbeat_is_one_row_per_worker_and_host` | — | Apply |
| Design §6.3, UI-05: `GRADING_JOB_LEASE_S` (120, 10 to 3600) and `GRADING_JOB_MAX_ATTEMPTS` (5, 1 to 20); ASCII whole numbers only; a bad value names the setting, never echoes it | `test_the_defaults_are_the_designs`, `test_the_environment_sets_both`, `test_a_value_outside_its_range_is_refused_with_the_name_only` | — | Apply |
## Grading: the worker loop (`modules/grading/grading/jobs/runner.py`), Release 4

Tests in `modules/grading/tests/test_grading_job_runner.py` (no database: a fake queue and connection, short waits) and
`test_grading_job_runner_postgres.py` (PostgreSQL 16, two workers on one database; skipped unless `TEST_DATABASE_URL` names an
empty database; CI has none). Design §13 row 13 (the runner and heartbeat), tests T13 and T14. Foundation for FR-G-01 to
FR-G-08: no handler exists yet. Run on 15 Dec 2026 with a local, throwaway PostgreSQL 16; three deliberate breaks (the
lease keeper not started, the stop ignored, the lost-lease guard removed) each failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| Design §5.3, T13: a returned handler finishes the job; `Retry` queues it again after a doubling backoff while attempts are left; `Failed` or an unexpected error fails it; two workers never run the same job | `test_a_job_that_returns_is_finished`, `test_a_retry_is_queued_again_after_a_doubling_backoff`, `test_backoff_doubles_and_stops_at_fifteen_minutes`, `test_a_failed_job_is_failed_and_audited_without_its_payload`, `test_an_unexpected_error_fails_the_job_and_logs_its_class_only`; live: `test_two_workers_never_run_the_same_job` | — | Apply |
| Design §5.3, T14: a long job keeps its lease; a worker that lost its lease neither finishes nor fails the job; a killed worker's job is taken again after its lease | `test_a_long_job_keeps_its_lease_and_heartbeat`, `test_a_lost_lease_stops_the_job_from_being_finished`, `test_a_finish_refused_by_the_fence_is_a_lost_lease`, `test_each_run_of_a_worker_has_its_own_owner_name`; live: `test_a_long_job_keeps_its_lease_past_the_lease_time`, `test_a_worker_that_lost_its_lease_does_not_finish_the_job`, `test_a_job_of_a_killed_worker_is_taken_again_after_its_lease` | — | Analyse |
| Design §5.3, B4 R8, R11: a `write` job that asks for a retry is not queued again and is recorded as failed | `test_a_write_job_that_asks_for_a_retry_is_audited_as_failed`, `test_a_retry_on_the_last_attempt_is_audited_as_failed` | — | Apply |
| OPS-03, design §6.4: the heartbeat is written at start, between jobs and during long jobs, and is what `/health` counts | `test_the_heartbeat_is_written_at_start_and_not_on_every_empty_claim`, `test_a_long_job_keeps_its_lease_and_heartbeat`; live: `test_the_heartbeat_is_what_health_counts` | — | Apply |
| Design §6.4: on SIGTERM or SIGINT a worker stops claiming and finishes the job in hand | `test_sigterm_and_sigint_set_the_stop`, `test_a_stop_during_a_job_finishes_it_and_claims_nothing_more` | — | Apply |
| OPS-03: a database that does not answer is waited for and connected to again; a finish that cannot reach it leaves the job to its lease; no database text is logged | `test_a_database_that_does_not_answer_is_waited_for_and_reconnected`, `test_a_finish_that_cannot_reach_the_database_leaves_the_job_to_its_lease` | — | Apply |
| OPS-06, design §6.4: a failed job and a lost lease are audited as `system:grading-<kind>` with ids only, never the payload | `test_a_failed_job_is_failed_and_audited_without_its_payload`; live: `test_a_failed_job_is_audited_with_ids_only`, `test_a_worker_that_lost_its_lease_does_not_finish_the_job` | — | Apply |
| OPS-06, design §6.4: a job whose expired lease exhausts its attempts is audited as `job.failed` with ids and `attempts_exhausted`, in the same transaction as its failed state | live: `test_an_expired_job_with_no_attempts_left_fails` | — | Apply |

## Grading: FR-G-01 on the Moodle 5.3 lab (lab run L5, 17 Dec 2026)

By hand, test data only, over HTTPS with the lab CA; recorded in `modules/grading/README.md` and
`libs/moodle_ws/README.md`. The grading database was a local throwaway PostgreSQL 16 with one assignment confirmed
by hand (the confirmation page does not exist yet).

| Requirement | Lab result | Test(s) | Bloom level |
|---|---|---|---|
| FR-G-01, B1.3, EXT-09: the marking table pasted into Moodle's editor is read; a maximum grade that is not its total is refused | 1 criterion, 10 points; at 20, `grade_scale_mismatch` | `test_fetch.py`, `test_fetch_cli.py` | Apply |
| FR-G-01, B1.5: repository, demo and `report.md` are found and the report file is downloaded; without it, `field_missing` | found; `field_missing` | `test_fetch_cli.py` | Apply |
| FR-G-01, design §5.2, §5.4: the fetch worker stores one version, one snapshot and one check run and queues `http_check`; a second fetch stores nothing new | `done`; 1, 1, 1; no duplicates | `test_fetch_job_postgres.py`, `test_http_check_job_postgres.py` | Apply |
| Design Q50 (lab check 11): a suspended learner is not fetched | left out | — (Moodle's behaviour) | Apply |
| B4, `libs/moodle_ws` course lookup: a shortname Moodle returns HTML-escaped is the course asked for | `T&1` refused before the fix (returned `T&amp;1`) | `test_a_shortname_moodle_returns_html_escaped_is_the_course_asked_for` | Analyse |

## Grading: the report excerpt (`modules/grading/grading/excerpts.py`, kept by the fetch job), Release 4

Tests in `modules/grading/tests/test_excerpts.py` (pure functions) and `modules/grading/tests/test_fetch_job_postgres.py`
(PostgreSQL 16, the scripted fake Moodle; skipped without `TEST_DATABASE_URL`). PRD C3.5 "What is kept" (Q34, decided
by the guide on 17 Dec 2026); design §9.4, §9.5. Four deliberate breaks (no scrubbing, a cut not marked, the retention
setting ignored, the report text put in the snapshot) each failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-01 (part), PRD C3.5: a new version keeps a capped excerpt of its report, from the online text or the report file, for `GRADING_RETENTION_DAYS` (30 by default); the text is never in the version's snapshot | `test_a_new_version_keeps_its_report_excerpt_for_30_days`, `test_a_report_file_is_kept_as_its_excerpt`, `test_no_report_no_excerpt_and_a_known_version_adds_none`, `test_the_worker_reads_the_retention_setting` | — | Apply |
| E6, SEC-07, design §9.5: best-effort scrubbing of email addresses, phone numbers and credential URLs before storing; ordinary text left as it is | `test_emails_phone_numbers_and_credential_urls_are_removed`, `test_ordinary_report_text_is_left_as_it_is` | — | Apply |
| Design §9.5: a cut excerpt is marked `truncated`, never silently; the cap counts the scrubbed text | `test_a_text_under_the_cap_is_kept_whole_and_not_marked`, `test_a_longer_text_is_cut_at_the_cap_and_marked_truncated`, `test_the_cap_counts_the_scrubbed_text`, `test_the_excerpt_is_scrubbed_then_cut_and_marked_truncated` | — | Apply |
| Design §6.3: `GRADING_RETENTION_DAYS` and `GRADING_EXCERPT_MAX_CHARS_REPORT` default to 30 and 8000; a wrong value is refused with its name and stops the worker at the start | `test_the_settings_default_to_30_days_and_8000_characters`, `test_a_setting_out_of_range_is_refused_with_its_name`, `test_a_wrong_retention_setting_stops_the_worker_at_the_start` | — | Apply |

## Grading: the retention command (`modules/grading/grading/retention.py`), Release 4

Tests in `modules/grading/tests/test_grading_retention.py` (usage and settings, no database) and
`modules/grading/tests/test_grading_retention_postgres.py` (PostgreSQL 16; skipped without `TEST_DATABASE_URL`). PRD C3.5 "What is
kept" (Q34, decided by the guide on 17 Dec 2026); design §9.4. Four deliberate breaks (excerpts deleted by age instead of
their own expiry, a dry run that deletes, check results deleted whatever their age, the audit entry left out) each failed
a test. For job payloads (Q72), three more breaks (active jobs included, already emptied payloads counted again, the
wrong audit action) each failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| E6, PRD C3.5: expired excerpts and check results older than `GRADING_RETENTION_DAYS` are deleted; versions, check runs, drafts and approvals are kept | `test_expired_excerpts_and_old_check_results_are_deleted_and_the_rest_kept`, `test_an_excerpt_goes_by_its_own_expiry_not_by_the_current_setting`, `test_the_setting_moves_the_cutoff_for_check_results`, `test_nothing_due_deletes_nothing_and_audits_nothing` | — | Apply |
| OPS-06, design §6.4: each deleted batch is audited as `system:grading-retention` with the table, count and cutoff only; a backlog is deleted in batches | `test_each_deletion_is_audited_with_the_table_count_and_cutoff_only`, `test_a_large_backlog_is_deleted_in_batches_each_audited` | — | Apply |
| E6, PRD C3.5 (Q72, decided by the guide on 19 Dec 2026): the payload of a job that ended before the cutoff is emptied and its `requested_by` cleared (also when the payload was already empty); the row stays, so a check run that refers to it stays valid; queued and running jobs keep theirs; a row another transaction holds is left for the next run; an emptied payload is not counted again; each batch is audited as `retention.payload_cleared` with the table, count and cutoff only | `test_the_payload_of_jobs_that_ended_before_the_cutoff_is_emptied_and_the_rows_stay`, `test_a_job_whose_payload_is_already_empty_still_loses_its_requester`, `test_a_queued_or_running_job_keeps_its_payload_however_old`, `test_a_check_run_that_refers_to_a_cleared_job_stays_valid`, `test_the_setting_moves_the_cutoff_for_job_payloads`, `test_a_job_row_another_transaction_holds_is_left_for_the_next_run`, `test_a_second_run_clears_nothing_and_audits_nothing`, `test_clearing_is_audited_with_the_table_count_and_cutoff_only`, `test_dry_run_counts_ended_jobs_with_a_payload_and_changes_nothing` | — | Apply |
| CLAUDE.md rule 9, OPS-05: `--dry-run` counts and deletes nothing, `--check` tests the settings and database, a wrong call or setting stops before the database; output never holds text or the address | `test_dry_run_counts_what_is_due_and_deletes_nothing`, `test_check_tests_the_settings_and_database_and_deletes_nothing`, `test_output_never_holds_the_text_or_the_address`, `test_a_wrong_call_or_setting_stops_before_the_database` | — | Apply |

## Grading: the fetch job (`modules/grading/grading/jobs/fetch_job.py`), Release 4

Tests in `modules/grading/tests/test_fetch_job.py` (no database: the scripted fake Moodle of `test_fetch_cli.py`) and
`test_fetch_job_postgres.py` (PostgreSQL 16; skipped unless `TEST_DATABASE_URL` names an empty database; CI has none),
with the time limit in `test_grading_job_runner.py`. Design §13 row 15, first part (the commands come next); tests T02,
T20. Run on 15 Dec 2026 with a local, throwaway PostgreSQL 16 and a fake Moodle only, not the lab; four deliberate
breaks (an unconfirmed assignment read, a Moodle outage failing the job, a stored version written again, no time
limit) each failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-01, design §5.1, guide (#186): only an assignment a mentor confirmed is stored, under its B1 idnumber; an unconfirmed one is counted and its submissions are not read | `test_with_no_confirmed_assignment_no_submission_is_read`; live: `test_a_confirmed_assignment_stores_its_table_and_submitted_versions`, `test_an_unconfirmed_assignment_is_counted_and_nothing_of_it_is_read` | — | Apply |
| FR-G-01, design §5.2, §4.3b: the marking table is stored once per SHA-256 of its parsed form (criteria, points, full-marks text, checks) | `test_the_stored_table_holds_criteria_points_text_and_checks`, `test_the_hash_is_the_same_for_the_same_table_and_differs_for_another`; live: `test_the_same_version_is_stored_once_and_a_resubmission_is_a_new_row` | — | Apply |
| FR-G-08, design §5.4: one version per `<attempt>:<time modified>`; the same version is stored once; a resubmission marks older versions stale without deleting history; an out-of-order older snapshot is retained as stale and starts no checks; no submission text is stored | `test_a_version_key_is_the_attempt_and_the_time_modified`; live: `test_the_same_version_is_stored_once_and_a_resubmission_is_a_new_row`, `test_a_late_older_snapshot_is_kept_stale_and_does_not_start_checks`, `test_two_fetches_at_once_store_each_version_once`, `test_a_confirmed_assignment_stores_its_table_and_submitted_versions` | — | Analyse |
| T20, design §5.3: Moodle unreachable or the database dropping queues the fetch again; a refusal by Moodle, an unknown course or a site not set up fails it with a stable code | `test_moodle_unreachable_asks_for_a_retry_and_closes_the_connection`, `test_a_refusal_by_moodle_fails_the_job_with_a_stable_code`, `test_a_course_moodle_does_not_show_fails_the_job`, `test_a_site_not_set_up_in_the_environment_fails_before_anything_is_read`, `test_a_database_that_cannot_be_reached_asks_for_a_retry`; live: `test_moodle_unreachable_queues_the_fetch_again_with_its_code` | — | Apply |
| T02: a worker with the fetch handler claims a queued fetch, stores it and finishes the job | live: `test_the_worker_runs_a_queued_fetch_and_stores_it` | — | Apply |
| Design §5.3 (review on #412): a handler past its time limit loses the job, which returns to the queue, and `job.timed_out` is audited | `test_a_handler_past_its_time_limit_loses_the_job_and_is_audited` | — | Apply |

## Grading: the fetch worker command and queuing a fetch (`modules/grading/grading/worker.py`, `cli.py`), Release 4

Tests in `modules/grading/tests/test_fetch_job.py` (no database) and `test_fetch_job_postgres.py` (PostgreSQL 16; skipped
unless `TEST_DATABASE_URL` names an empty database; CI has none). Design §6.2, §13 row 15, second part. Run on 15 Dec
2026 with a local, throwaway PostgreSQL 16 and a fake Moodle only; removing the statement timeout failed both of its
tests.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| Design §6.2, §5.3: `grading fetch` queues a fetch job (`fetch:<site>:<course>:all:<run>`), reusing one that is still queued or running and queuing a new run once it has finished; an unknown course queues nothing | live: `test_grading_fetch_reuses_an_active_job_and_queues_a_new_run_once_done`, `test_grading_fetch_of_an_unknown_course_queues_nothing` | — | Apply |
| OPS-05, C-05, design §6.2: `python -m grading.worker fetch` has `--dry-run` (lists, claims nothing), `--check` (0 OK, 1 problems, 2 error) and `--config`; bad usage and missing settings are exit 2; no database address is printed | `test_bad_usage_is_exit_2_without_repeating_it`, `test_a_worker_without_a_database_address_is_exit_2`, `test_a_database_that_does_not_answer_is_named_by_its_error_class_only`, `test_a_bad_queue_setting_is_exit_2_with_its_name`, `test_the_options_can_come_from_a_config_file`; live: `test_dry_run_lists_the_jobs_it_would_claim_and_claims_nothing`, `test_check_is_ok_when_moodle_shows_the_queued_course_and_1_when_not`, `test_a_normal_run_starts_and_stops_cleanly` | — | Apply |
| Design §5.3 (review on #413): the worker's connections cancel a query that runs too long, so a fetch whose query hangs is tried again instead of holding the worker | live: `test_the_workers_connections_cancel_a_query_that_runs_too_long`, `test_a_fetch_whose_query_hangs_is_tried_again_instead_of_holding_the_worker` | — | Apply |

## Video command audit entries (`modules/video/video/step_audit.py`), OPS-06, Release 3

| Rule | PRD | Test(s) |
|---|---|---|
| Transcode, slides and the lesson file record an entry before writing | OPS-06 | `test_a_run_into_a_lesson_folder_is_audited_with_its_slugs`, `test_slides_are_audited_and_need_a_database`, `test_writing_is_audited_first_and_nothing_is_written_without_a_database` |
| No entry, no change; the driver's text is not shown | OPS-06, C-06 | `test_without_a_database_nothing_is_transcoded`, `test_an_entry_that_cannot_be_saved_stops_the_write_without_the_drivers_text` |

## Audit log follow-up (`libs/audit_log`), OPS-06

| Rule | PRD | Test(s) |
|---|---|---|
| Control, format (including direction-changing), unassigned and private-use characters are refused in the actor, issuer and course; ordinary text in any script is accepted | OPS-06, SEC-05 | `test_an_invisible_character_is_refused`, `test_ordinary_text_in_any_script_is_accepted` |

## Video pages: the front-end setup (`modules/video/frontend/`, `video/web.py`), UI-01 to UI-07 (part), Release 3

Setup, the upload form and the status list; the lesson page has steps and retry only. **NOT VERIFIED:** the pages against a running service and a real tusd, the Docker build, a browser
at the UI-02 sizes, a screen reader and the load time.

| Rule | PRD | Test(s) |
|---|---|---|
| The page has a title, a main area and a link to skip to it; its text comes from one strings file | UI-03, UI-07 | `frontend/src/App.test.tsx` (`npm test`) |
| The page title and the message for a browser without JavaScript come from the same strings file, and the message is in the HTML itself | UI-03, UI-07 | `frontend/src/htmlStrings.test.ts` (`npm test`) |
| The upload form checks the file, numbers and titles in that order, makes the lesson, and finds it again after a reload | FR-V-02 | `frontend/src/pages/pages.test.tsx` |
| Files go up in parts with the CSRF header and carry on from the saved offset; a lost answer to creation is not repeated, a lost answer to a part is settled by reading the server's offset with HEAD; the service's message is shown | FR-V-01, SEC-09 | `frontend/src/tus.test.ts` |
| The session address is relative, so a path prefix in front of the service is kept | SEC-09 | `frontend/src/api.test.ts` |
| The server's upload offset must be present, a whole number and not beyond the file; otherwise the upload stops with a clear error and the saved address is kept | FR-V-01 | `frontend/src/tus.test.ts` |
| A saved upload address is dropped only when the server says it is gone (404, 410); a server error or a refusal keeps it and shows the error | FR-V-01 | `frontend/src/tus.test.ts` |
| When the answer to creating a lesson was lost, the one matching lesson still waiting for its file is found in the list; anything unclear is left to the person | FR-V-02 | `frontend/src/pages/pages.test.tsx` |
| The list shows state in words, refreshes while work is running, and offers retry only for a failed lesson | FR-V-10, UI-03 | `frontend/src/pages/pages.test.tsx` |
| Addresses name only a real lesson id; anything else is "missing" | SEC-05 | `frontend/src/router.test.ts` |
| A draft offers Approve and no snippet; an approved lesson gives the snippet; a waiting version offers approve-new and discard; Process again only for an administrator | FR-V-11, FR-V-13, C-09 | `frontend/src/pages/lesson.test.tsx` |
| Saving sends only the titles in order, never the times; a refusal shows the service's words as an alert | FR-V-05, UI-05 | `frontend/src/pages/lesson.test.tsx` |
| Media addresses are built only from a relative path inside the lesson folder | C-08, SEC-05 | `frontend/src/pages/lesson.test.tsx` (`mediaUrl`) |
| A video dropped on a file box is taken and named, the browser does not open it, and each box keeps its own file | FR-V-01, FR-V-02, C4.4 | `frontend/src/pages/dropFiles.test.tsx` |
| Nothing, several files or a file that is not mp4, mov, mkv or webm is refused in words, and the last good file is kept | FR-V-01, UI-05 | `frontend/src/pages/dropFiles.test.tsx` |
| Dragging over a box marks it, and leaving or dropping clears the mark; the file chooser still works | UI-03, C4.4 | `frontend/src/pages/dropFiles.test.tsx` |
| Strict types, lint and format pass in CI; packages come only from the lock file with no install scripts, and a critical vulnerability in a package fails the job | CLAUDE.md section 6, C-11 | the `Video pages` step of `ci.yml`, `test_the_pages_are_built_in_a_node_stage_from_the_lock_file_without_install_scripts` |
| The service serves the built pages at `/app/` only when a folder with an index is set, and never a file outside it | SEC-05 | `test_the_built_pages_are_served_at_app_when_a_folder_is_set`, `test_no_pages_are_served_without_a_folder_or_an_index` |
| `/app` without the slash is redirected to `app/` (relative), so a path prefix and https set by the proxy are kept | OPS-01 | `test_studio_web.py` (`test_app_without_the_slash_redirects_to_a_relative_address`, `test_app_without_the_slash_is_not_redirected_when_no_pages_are_served`) |
| Node is not in the final image | OPS-01 | `test_node_is_not_in_the_final_image` |
| Page responses carry nosniff, a Content-Security-Policy (own scripts and styles; media only from an https `MEDIA_BASE_URL`), no-cache for the page and long caching for hashed files; by default no site may frame them | SEC-05 | `tests/test_video_pages.py` (`frame-ancestors` for an LTI launch inside Moodle is a question for the guide) |

## Video uploads (`modules/video/video/uploads/`, `libs/media_storage`), FR-V-01 and FR-V-02 (part), Release 3

No page uses them yet. `test_upload_postgres.py` **skips without `TEST_DATABASE_URL`**. **NOT VERIFIED** with a real
`tusd`, a proxy or a 4 GB file.

| Rule | PRD | Test(s) in `modules/video/tests/uploads/` and `libs/media_storage/tests/` |
|---|---|---|
| Only a mentor of the course (or an administrator of the platform) starts, resumes, looks at or stops an upload; another person's upload is a 404 | SEC-02, FR-V-01 | `test_a_mentor_of_the_course_starts_an_upload`, `test_another_course_or_another_platform_sees_no_such_lesson`, `test_someone_elses_upload_looks_like_no_upload`, `test_an_administrator_may_resume_any_upload_of_the_platform` |
| Name, size, role and lesson are checked before an upload starts; the page header is required | SEC-05, SEC-09, FR-V-02 | `test_a_bad_request_starts_nothing`, `test_no_session_is_401_and_a_foreign_page_is_403` |
| A lesson gets one file per role, only while it waits for files | FR-V-02 | `test_a_lesson_gets_one_file_per_role`, `test_one_file_per_role_and_only_while_the_lesson_waits_for_one` |
| A finished file is checked by content, moved into place and recorded; a main file queues processing once; a repeated hook changes nothing | SEC-05, FR-V-01, OPS-10 | `test_a_finished_video_is_checked_moved_and_recorded`, `test_a_file_that_is_not_a_video_is_removed_and_the_upload_stopped`, `test_finishing_twice_or_an_unknown_upload_changes_nothing`, `test_a_finished_main_file_queues_the_lesson_once_and_is_audited` |
| The resume point is kept; a stopped upload can be started again | FR-V-01 | `test_the_resume_point_is_kept_as_chunks_arrive`, `test_a_stopped_upload_can_be_started_again` |
| The first bytes of a file are read without reading the file, on both backends | FR-V-12, SEC-05 | `test_the_head_of_a_big_file_is_read_without_reading_the_file`, `test_the_head_of_a_short_or_empty_file_is_what_there_is`, `test_the_head_of_a_missing_key_says_so_without_the_key` |
| The upload server is pinned, the hook service has no ports | OPS-01, SEC-02 | `test_the_upload_server_is_pinned_and_only_the_proxy_can_reach_it`, `test_the_hook_service_has_no_ports_and_tusd_waits_for_it` |

## Video restore check (`modules/video/video/restore_check/`), OPS-08, Release 3

Read only. The queries are tested with a fake repository and on PostgreSQL 16 (`test_restore_check_postgres.py`, skipped in CI, which has no database).
**NOT VERIFIED:** on the lab host, with S3, or with the module's restricted account.

| Rule | PRD | Test(s) in `modules/video/tests/restore_check/test_restore_check.py` |
|---|---|---|
| A complete restore passes; each missing raw file, `lesson.json`, listed file, poster or slide thumbnail is reported | OPS-08 | `test_a_complete_restore_passes`, `test_each_missing_file_is_found` |
| A database error does not show the database address; the connection is read only | OPS-08, C-06 | `test_a_driver_error_does_not_show_the_address`, `test_the_connection_is_opened_read_only` |
| The two queries skip a lesson whose raw file was deleted (raw only) and a removed lesson (both) | OPS-08, FR-V-15 | `test_only_what_a_restore_must_bring_back_is_asked_for` (`test_restore_check_postgres.py`, skips without `TEST_DATABASE_URL`) |

## Video lesson detail: chapters, slides and captions preview (`modules/video/video/status/extras.py`), FR-V-10, Release 3

**NOT VERIFIED:** with S3, with real lesson folders from the pipeline, and in a page.

| Rule | PRD | Test(s) |
|---|---|---|
| The detail has the review state, a waiting-version flag and chapters, slides and the first cues, read from the served folder only (never `.pending/`) | FR-V-10, C-09 | `tests/status/test_status_postgres.py::test_the_detail_has_the_review_state_a_waiting_flag_and_the_folders_chapters` (needs a database), `tests/status/test_status_extras.py` |
| The detail gives the lesson's relative folder and the media server's address (`MEDIA_BASE_URL`, plain https only, else an empty text), so the page builds media addresses without a stored URL; the list does not carry them | FR-V-10, C-08 | `tests/status/test_status_media_base.py`, `test_the_detail_gives_the_lesson_folder_and_the_media_address` in `test_status_postgres.py`. **NOT VERIFIED** in a page or against a real media server |
| An invalid or missing file is left out, not an error; a thumbnail outside `slides/` is never offered | FR-V-10, SEC-05 | `test_an_invalid_chapters_file_is_left_out_not_an_error`, `test_a_thumbnail_outside_slides_is_not_offered` |
| The detail gives the summary draft (`summary.en.md`) as plain text, empty when missing, unreadable or larger than the step could write; the page shows it as text, with a neutral empty-state message when there is none (it does not say why) | FR-V-06, FR-V-10, C-09 | `test_the_summary_is_read_as_plain_text`, `test_a_summary_that_is_not_text_or_too_large_is_left_out` (in `tests/status/test_status_extras.py`); front end `lesson.test.tsx` (the two summary tests) |

## Video review routes (`modules/video/video/review/`), FR-V-05, FR-V-11, FR-V-13, C-09, Release 3

Routes tested with a fake gateway and fake review, and the service on PostgreSQL 16 with a local store
(`test_review_postgres.py`, skipped in CI, which has no database). **NOT VERIFIED:** with a gateway, S3, or Moodle 5.3.

| Rule | PRD | Test(s) in `modules/video/tests/review/` |
|---|---|---|
| A change without the page's CSRF header runs nothing; no session is a 401; a bad id is a 404 | SEC-09, SEC-01 | `test_review_routes.py` (the three parametrised tests) |
| Titles in the wrong shape are a 422; times never change; each edit is audited | FR-V-05 | `test_titles_in_the_wrong_shape_are_a_422`, `test_titles_change_only_titles_and_are_audited` |
| No snippet for a draft; the snippet and path after approval | FR-V-13, C-09 | `test_the_snippet_is_refused_for_a_draft_and_given_after_approval` |
| Only an administrator may re-process; a second request while one waits is refused | FR-V-11 | `test_reprocess_is_for_an_administrator_only`, `test_reprocess_queues_one_job_and_a_second_is_refused` |
| Another course's lesson is "not found" for every action | SEC-01 | `test_another_courses_lesson_is_not_found_for_every_action` |

## Video retention (`modules/video/video/retention/`), FR-V-15, Release 3

`test_retention_postgres.py` **skips without `TEST_DATABASE_URL`**. **NOT VERIFIED** on the lab host.

| Rule | PRD | Test(s) in `modules/video/tests/retention/` |
|---|---|---|
| Raw files are deleted a set number of days after the lesson is ready, not while a job needs them | FR-V-15 | `test_apply_deletes_due_raw_files_and_records_it`, `test_apply_deletes_only_what_is_due_and_restore_brings_a_lesson_back`, `test_a_lesson_no_longer_due_is_left_alone` |
| Unfinished uploads are removed after 30 days | FR-V-15 (design 9) | `test_apply_removes_an_abandoned_upload` |
| Published lesson folders are never deleted; removal is opt-in, confirmed and restorable | FR-V-15, C-05 | `test_a_file_in_a_published_folder_is_never_deleted`, `test_lessons_are_not_removed_without_the_option_or_the_age`, `test_removing_lessons_needs_a_typed_yes`, `test_remove_then_restore_brings_the_lesson_back`, `test_restore_refuses_what_was_not_removed` |
| `--dry-run`, `--check`, `--config` | C-05, OPS-05 | `test_without_apply_nothing_changes`, `test_check_is_1_when_something_is_due_and_0_otherwise`, `test_the_config_file_can_make_a_run_dry_and_the_command_line_wins` |
| Every change is audited; no entry, no change | OPS-06 | `test_a_failed_commit_puts_the_lesson_folder_back` |
| One lesson can be removed, after a typed yes, with its waiting version, and restored | C-05, FR-V-15 | `test_a_removed_lesson_takes_its_waiting_version_and_both_come_back`, `test_removing_needs_a_typed_yes`, `test_a_busy_or_unknown_lesson_is_not_removed`, `test_looking_changes_nothing` |
| A removed lesson is deleted for good after 30 days | FR-V-15 (design 6) | `test_the_trash_of_a_lesson_removed_long_ago_is_emptied`, `test_remove_then_purge_after_thirty_days`, `test_a_lesson_with_no_files_is_restorable_only_while_recent` |
| A lesson with a job queued while retention waits for it is left alone | FR-V-15 | `test_a_job_queued_while_retention_waits_is_seen` |
| A file is deleted only after the database commit; a failed commit puts it back | FR-V-15 | `test_a_failed_commit_deletes_nothing`, `test_a_file_held_by_a_stopped_run_is_deleted_by_the_next`, `test_a_delete_that_fails_after_the_commit_is_reported` |
| Nothing is restored after 30 days, even with files still in the trash | FR-V-15 (design 6) | `test_an_expired_lesson_is_not_restored_although_its_files_are_in_the_trash`, `test_a_lesson_that_expires_after_the_lookup_is_not_restored` |

## Video: requirement, tests, demonstration step and Bloom level (E4), Release 3

One row per Video requirement, as on `main` `c1aa83e5`; the sections above give the rule-by-rule tests. "Demo" is
the step of PRD §E5. The PRD gives Bloom levels by topic (C4.12), not by requirement, so the levels here are
**PROPOSED**. FR-V-10 follows the C4.12 topic "upload" (L3), FR-V-12 "processing pipeline" (L6) and FR-V-15
"processing pipeline" at Develop (L3): C4.12 names none of the three. A requirement with no test on `main` blocks the
release tag (E4). The tests use fakes for ffmpeg, the models, BigBlueButton and Moodle unless stated; what was run on the
lab is in `docs/releases/r3.md`. Paths are under `modules/video/tests/`.

| Requirement | Tests on `main` | Demo step | Bloom level (PROPOSED) |
|---|---|---|---|
| FR-V-01 resumable upload | `uploads/`; upload page `frontend/src/pages/UploadPage.tsx` with `pages.test.tsx` | E5 step 3 | Design (L6), Evaluate (L5) |
| FR-V-02 course, module, lesson | `lessons/`, `tracks/` | E5 step 3 | Develop (L3) |
| FR-V-03 transcode, poster | `transcode/`, `test_video_image.py` | E5 step 3 | Develop (L3) |
| FR-V-04 transcript, captions | `captions/` | E5 step 3 | Develop (L3), Evaluate (L5) |
| FR-V-05 chapters | `chapters/`, `title_edits/`, `review/` | E5 step 3 | Develop (L3) |
| FR-V-06 summary | `summary/`, `status/test_status_extras.py`, `test_video_compose_flags.py` | none | Survey (L2) |
| FR-V-07 slide index | `slides/` | E5 step 3 | Develop (L3) |
| FR-V-08 `lesson.json` last | `manifest/` | E5 step 3 | Design (L6) |
| FR-V-09 BigBlueButton intake | `bbb/`, `test_video_compose_bbb.py` | E5 step 3 | Integrate (L3) |
| FR-V-10 status page, retry | `jobs/`, `status/`; `frontend/src/pages/pages.test.tsx`, `lesson.test.tsx` | E5 step 3 | Develop (L3) |
| FR-V-11 re-process | `reprocess/`, `approval/`, `review/` | none | Develop (L3) |
| FR-V-12 storage adapter | `libs/media_storage/tests/`, `storage/` | none (configuration) | Design (L6) |
| FR-V-13 embed snippet | `snippet/`, `review/` | E5 step 3 | Integrate (L3) |
| FR-V-14 checkpoints (stretch) | None; Release 5 | E5 step 5 | not in Release 3 |
| FR-V-15 retention | `retention/`, `test_video_compose_retention.py` | none | Develop (L3) |

## Grading: the web service, part 1 (`modules/grading/grading/web/`), Release 4

Tests in `modules/grading/tests/test_grading_web.py` (no database; a fake session source and a local fake gateway)
and `test_web_postgres.py` (PostgreSQL 16; skipped unless `TEST_DATABASE_URL` names an empty database; CI
has none). Design §13 row 14, first part: no course routes, no POST routes, no pages yet. Run on 15 Dec 2026
with a local, throwaway PostgreSQL 16.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| OPS-02, C-06: settings from the environment only; defaults need none; a bad value names its variable and never repeats a database address | `test_the_defaults_need_no_environment`, `test_the_environment_sets_every_value`, `test_a_bad_setting_is_refused_with_its_name` | — | Apply |
| OPS-03, design §6.1: `/health` gives status, version, database state and the workers seen in the last 120 s; degraded, not an error, without a database or when it does not answer; no session needed | `test_health_counts_the_workers_seen_recently`, `test_health_without_a_database_is_degraded_not_an_error`, `test_health_with_a_database_that_does_not_answer_is_degraded`, `test_a_database_address_that_does_not_answer_is_unreachable`, `test_health_needs_no_session`; live: `test_only_workers_seen_within_the_window_are_counted` | — | Apply |
| SEC-01, SEC-02, EXT-07: the session comes from the LTI gateway for the tool `grading`; a mentor sees only role and course; no cookie, an ended session, another tool, a learner or a gateway failure is refused; without a gateway every session route is 503 | `test_a_mentor_sees_their_role_and_course_and_nothing_else`, `test_no_cookie_is_a_401_in_the_error_shape`, `test_a_refusal_of_the_gateway_is_answered_in_the_error_shape`, `test_without_a_gateway_every_session_route_is_a_503`, `test_grading_asks_the_gateway_for_its_own_tool` | — | Apply |
| UI-05, design §6.1: one error shape `{code, message, hint}`; every code of the session client has a message and a hint | `test_no_cookie_is_a_401_in_the_error_shape`, `test_a_refusal_of_the_gateway_is_answered_in_the_error_shape`, `test_every_code_of_the_session_client_has_a_message_and_a_hint` | — | Apply |
| OPS-04: one JSON log line per request with request id, route template, status, and the checked session's `sub` and course; never the path, query or cookie; a foreign request id is replaced; no interactive documents | `test_a_request_is_logged_with_its_route_user_and_course_only`, `test_an_unmatched_path_is_logged_without_the_path`, `test_a_request_id_that_is_not_ours_is_replaced`, `test_no_interactive_documents_are_served` | — | Apply |

## Grading: the web service, part 2: course access and CSRF (`modules/grading/grading/web/`), Release 4

Tests in `modules/grading/tests/test_web_course_access.py` (no database: a fake session source, a fake
`shared.course_link`, and test-only course routes, because no real course route exists yet) and
`test_web_course_access_postgres.py` (PostgreSQL 16; skipped unless `TEST_DATABASE_URL` names an empty database; CI
has none). Design §13 row 14, second part. Run on 15 Dec 2026 with a local, throwaway PostgreSQL 16; three deliberate
breaks (the issuer left out of the lookup, an administrator let through to another course, the `Origin` not
checked) each failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| SEC-02, design §6.1, Q35: a mentor and an administrator reach only the launched course; another course id is 404 before the table is read | `test_the_launched_course_is_reached_with_its_site`, `test_any_other_course_is_not_found_before_the_table_is_read` | — | Apply |
| SEC-02, B3 §7, §8: the course's site comes from `shared.course_link` by issuer plus context id; the same course number on another site is not this course; an unlinked course is 403 with what to do | `test_an_unlinked_course_is_refused_with_what_to_do`, `test_the_same_course_number_on_another_site_is_not_this_course`, `test_a_link_for_another_course_number_is_never_used`; live: `test_a_linked_course_is_found_by_issuer_and_context_id`, `test_an_unlinked_course_or_issuer_is_not_found` | — | Apply |
| EXT-07: a learner never reaches a course (second check) | `test_a_learner_never_reaches_a_course` | — | Apply |
| OPS-03, UI-05: no database is 503, a database that does not answer is 503; the lookup is read-only | `test_without_a_database_a_course_route_is_a_503`, `test_a_database_that_does_not_answer_is_a_503`; live: `test_the_lookup_cannot_write`, `test_a_database_that_does_not_answer_is_links_down` | — | Apply |
| SEC-09: a change needs the session's CSRF token and an `Origin` of `GATEWAY_BASE_URL`; another token, the cookie itself, no or another origin, scheme or port is 403; without the address 503; reading needs no token | `test_a_change_from_our_own_page_is_accepted`, `test_a_change_without_the_token_or_from_another_site_is_refused`, `test_without_the_public_address_no_change_is_accepted`, `test_reading_needs_no_csrf_token`, `test_the_public_address_comes_from_the_shared_variable` | — | Apply |
| Design §6.1: every route other than `/health` and `/api/session` is a course route with course access, and every change has the CSRF check; routes in included routers are checked with their prefix and router-level checks, and a mounted app is reported (review on #411) | `test_the_service_has_no_route_without_its_checks`, `test_a_route_without_its_checks_is_found`, `test_a_router_without_the_csrf_check_is_found`, `test_checks_on_an_included_router_count_and_prefixes_add_up`, `test_a_mounted_app_is_reported` | — | Analyse |
| UI-05: every new refusal is `{code, message, hint}`, not cached | `test_every_new_code_has_a_message_and_a_hint`, `test_a_refusal_is_never_cached` | — | Apply |

## Grading: the fetch route (`modules/grading/grading/web/fetch_route.py`), Release 4

Tests in `modules/grading/tests/test_web_fetch_route.py` (no database: fake session, course link and queue; the course
checks are the real ones) and `test_web_fetch_route_postgres.py` (PostgreSQL 16; skipped unless `TEST_DATABASE_URL`
names an empty database; CI has none). Design §6.1 (the `/courses/{c}/fetch` row), §6.4. Run on 15 Dec 2026 with a
local, throwaway PostgreSQL 16; three deliberate breaks (the CSRF check removed, the site not taken from the course
link, the audit entry outside the transaction) each failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-01, design §6.1, §5.3: a mentor or administrator of the launched course queues a fetch for the site and course of `shared.course_link`; an active (`queued` or `running`) job is reused and shared with `grading fetch`, and once finished a new run is queued | `test_a_fetch_is_queued_for_the_course_of_the_link`, `test_a_second_click_while_queued_gets_the_same_job`; live: `test_a_mentor_queues_a_fetch_through_the_service`, `test_a_mentor_and_the_command_share_an_active_job_and_queue_a_new_run_once_done` | — | Apply |
| SEC-02, SEC-09: another course is 404 and a request not from the tool's page is 403, and nothing is queued; the route has both checks | `test_another_course_is_not_found_and_nothing_is_queued`, `test_a_fetch_not_from_the_tools_page_is_refused`, `test_reading_is_not_a_fetch`, `test_the_route_has_both_checks` | — | Apply |
| OPS-06, design §6.4: each request is audited as `fetch` with who, where and ids only, in the same transaction as the job: neither is saved without the other | `test_the_audit_entry_holds_who_where_and_ids_only`; live: `test_the_job_and_its_audit_entry_are_written_together`, `test_an_audit_entry_that_cannot_be_written_leaves_no_job_and_logs_why` | — | Apply |
| UI-05, OPS-02: no database or one that does not answer is 503 in the error shape; a bad queue setting stops the service with its name | `test_without_a_database_a_fetch_is_a_503`, `test_a_database_that_does_not_answer_is_a_503`, `test_a_bad_queue_setting_stops_the_service_with_its_name` | — | Apply |
| Design §5.3 (review on #420): a fetch still queued or running is reused, also by 20 requests at once (one job); a finished fetch does not stop the next one, which is a new run (`fetch:<site>:<course>:all:<run>`); a failure is logged by its class only | live: `test_a_finished_fetch_does_not_stop_the_next_one`, `test_many_requests_at_once_queue_one_job`, `test_an_audit_entry_that_cannot_be_written_leaves_no_job_and_logs_why` | — | Analyse |

## Grading: the review view, read routes (`modules/grading/grading/web/review_route.py`), Release 4

Tests in `modules/grading/tests/test_web_review_route_postgres.py` (PostgreSQL 16, the session and course-link fakes;
skipped without `TEST_DATABASE_URL`). Design §6.1, §6.4, §9.5. Four deliberate breaks (the detail not scoped to the
course, stale versions listed, the access audit left out, the first event shown instead of the latest) each failed a
test. For the preview, two more (decisions ignored, no range check) each failed a test. Does not complete FR-G-05: the decision routes, bulk approve and the pages follow.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-05 (list): the course's current versions with their draft summary, paged; no names; a bad page refused without repeating it | `test_the_list_shows_current_versions_with_their_draft_summary`, `test_a_draft_with_an_unavailable_criterion_has_no_total`, `test_the_list_is_paged_and_a_bad_page_is_refused_without_repeating_it` | — | Apply |
| FR-G-05 (detail), FR-G-07: criteria, drafts, evidence, checks and the current decision (the latest event) for one version; learner text returned as data | `test_a_submission_shows_criteria_drafts_checks_and_the_current_decision`, `test_the_latest_event_is_the_decision_shown` | — | Apply |
| SEC-02, design §6.1: only the launched course and its site; stale versions are not listed | `test_stale_versions_and_other_courses_and_sites_are_not_listed`, `test_another_courses_or_sites_submission_is_not_found`, `test_a_course_the_session_did_not_launch_is_refused_before_any_read` | — | Apply |
| Design §6.2 (review of #503): a discarded draft set leaves the list and the detail; the latest other set is shown, or none. A page past the last one is empty but still reports the course total (`test_the_list_is_paged_and_a_bad_page_is_refused_without_repeating_it`) | `test_a_discarded_latest_set_falls_back_to_the_latest_active_set`, `test_a_version_with_only_discarded_sets_has_no_current_draft_set` | — | Apply |
| FR-G-05 (detail), FR-G-06, design §6.1, §9.5, §10.1 step 6: the preview shows the total and the exact text the write would send, from each decision or the draft before one; none while a criterion is rejected, unscored or out of range, or for a draft set the write would not use; a discarded draft set is never shown | `test_before_any_decision_the_preview_is_built_from_the_drafts`, `test_a_decision_replaces_the_draft_in_the_preview`, `test_a_rejected_criterion_or_one_without_a_score_has_no_preview`, `test_a_decided_score_out_of_range_has_no_preview`, `test_an_unavailable_draft_set_has_no_preview`, `test_a_discarded_latest_set_falls_back_to_the_latest_active_set`, `test_once_every_criterion_is_approved_the_preview_is_exactly_what_the_write_sends` | Open a drafted submission; the preview shows the text and total; approve every criterion; the write sends that text | Apply |
| OPS-06, design §6.4: opening a submission is audited as an access event with ids only; a database that does not answer is 503 and logs the error type only | `test_opening_a_submission_is_audited_as_an_access_event_with_ids_only`, `test_a_database_that_does_not_answer_is_503_and_logs_the_error_type_only` | — | Apply |

## Grading: the review view, bulk approve (`modules/grading/grading/web/approve_route.py`), Release 4

Tests in `modules/grading/tests/test_web_approve_route_postgres.py` (PostgreSQL 16, the session and course-link fakes;
skipped without `TEST_DATABASE_URL`). Design §6.1; the guide's pilot rule for bulk approve (26 Nov 2026). Four deliberate
breaks (a flagged draft let through, the shown draft set ignored, the row lock and the duplicate guard removed, the audit
left out) each failed a test. A fifth (the explicit "already decided" check removed) did not: the approval table's
unique index still refuses a second first decision and the route still answers `already_decided`, so that check and
the index are two layers for the same outcome.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-05 (bulk approve for unchanged drafts), FR-G-07: a clean version gets one unchanged `approve` event per criterion, by the mentor, and becomes `approved`; audited with ids only | `test_a_clean_version_is_approved_with_one_unchanged_event_per_criterion`, `test_approve_unchanged_approves_only_clean_undecided_versions` | — | Apply |
| Guide's pilot rule (26 Nov 2026): a flagged or unavailable criterion, or one already decided, blocks bulk approve | `test_a_flagged_or_unavailable_criterion_blocks_approve_all`, `test_one_criterion_decided_by_hand_blocks_approve_all`, `test_approve_unchanged_approves_only_clean_undecided_versions` | — | Apply |
| FR-G-04, FR-G-05: a similarity flag no mentor has acknowledged, on either side of the pair, keeps the version out of bulk approve (`similarity_not_acknowledged`; skipped as `similar`); once acknowledged it no longer blocks (decided by owner and peer, 21 Dec 2026) | `test_an_unacknowledged_similarity_flag_blocks_approve_all_on_either_side`, `test_an_acknowledged_flag_no_longer_blocks_approve_all`, `test_approve_unchanged_skips_versions_with_an_unacknowledged_flag` (`modules/grading/tests/test_web_approve_route_postgres.py`) | — | Apply |
| PRD C3.7 (retries and concurrent actions create no duplicate approval), design §6.1: a redraft after the page was opened, a second approve, and two mentors at once approve a version once | `test_a_discarded_newer_draft_set_does_not_hide_the_one_the_page_showed`, `test_a_newer_draft_than_the_page_showed_is_refused`, `test_a_version_already_decided_is_not_approved_twice`, `test_two_mentors_at_once_approve_a_version_once` | — | Analyse |
| FR-G-08, design §5.4: a stale, queued or written version is never approved | `test_a_stale_or_written_version_is_refused` | — | Apply |
| SEC-09, SEC-02: the CSRF check, course access, and a draft set refused without repeating it | `test_approve_all_needs_the_csrf_check_course_access_and_a_draft_set`, `test_approve_unchanged_needs_the_csrf_check` | — | Apply |

## Grading: the review view, decisions per criterion (`modules/grading/grading/web/decision_route.py`), Release 4

Tests in `modules/grading/tests/test_web_decision_route_postgres.py` (PostgreSQL 16, the session and course-link
fakes; skipped without `TEST_DATABASE_URL`). Design §5.3, §6.1. Five deliberate breaks (the stale-event check removed,
the version state never updated, no score range check, the audit left out, an unusable draft set accepted) each failed
a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-05 (approve / edit / reject), FR-G-07: each decision is one append-only event by the mentor with the score and feedback before and after; revoke withdraws an approval; the version is `approved` once every criterion is approved and `drafted` again when one is not; the write accepts exactly these decisions | `test_approve_keeps_the_drafted_score_and_feedback_and_is_audited`, `test_edit_records_what_changed_from_the_draft`, `test_every_criterion_approved_makes_the_version_approved_and_writable`, `test_revoke_withdraws_an_approval_and_the_version_goes_back_to_drafted`, `test_reject_sets_a_criterion_aside_and_approve_can_follow_it`, `test_the_review_view_shows_each_new_decision_with_the_id_to_send_back` | Open a submission, approve one criterion, edit the other; the preview and state change; revoke one | Apply |
| Design §5.3, PRD C3.7: a decision based on an older event is refused (`edit_conflict`) and nothing is saved; two mentors on the same event save one decision; a redraft after the page was opened is refused | `test_a_decision_based_on_an_older_event_is_refused_and_nothing_is_saved`, `test_two_mentors_on_the_same_event_save_one_decision`, `test_a_newer_draft_than_the_page_showed_is_refused` | — | Analyze |
| FR-G-08, design §5.4, §6.1: no score, an unchanged decision, nothing to revoke, an unknown criterion, an unusable draft set, a stale, queued or written version are refused with their reason | `test_what_cannot_be_decided_is_refused_with_its_reason`, `test_a_stale_or_written_version_is_refused`, `test_a_version_without_a_usable_draft_set_is_refused`, `test_a_draft_set_the_write_would_not_use_cannot_be_decided` | — | Apply |
| SEC-09, SEC-02, UI-05: the CSRF check and course access; a bad score, bad feedback or an unreadable body is refused without repeating it | `test_an_edit_with_a_bad_score_is_refused`, `test_an_edit_with_bad_feedback_is_refused`, `test_a_body_that_cannot_be_read_is_refused_without_repeating_it`, `test_decisions_need_the_csrf_check_and_course_access` | — | Apply |

## Grading: job progress and cancellation (`modules/grading/grading/web/jobs_route.py`), Release 4

Tests in `modules/grading/tests/test_web_jobs_route.py` (fake job store) and
`test_web_jobs_route_postgres.py` (PostgreSQL 16; skipped unless `TEST_DATABASE_URL` names an empty database).
Design §6.1, §6.4; UI-04, OPS-06.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| UI-04: course-scoped progress returns lifecycle and retry fields plus worker heartbeat; never payload or lease owner; response is not cached | `test_progress_returns_only_course_job_status_and_worker_heartbeat`; live: `test_progress_reads_status_and_matching_worker_heartbeat`, `test_job_not_found_for_another_course_or_site` | — | Apply |
| SEC-02, SEC-09: another course is refused and cancellation requires CSRF | `test_job_from_another_course_is_not_found`, `test_a_job_cannot_be_cancelled_from_another_course`; live: `test_cancel_does_not_find_a_job_from_another_course_or_site`; `test_cancel_requires_csrf`, `test_every_job_route_has_the_required_course_and_csrf_checks` | — | Apply |
| Design §6.1: a queued job can be cancelled; a running job is left alone; a missing or non-queued job gets a stable refusal | `test_a_queued_job_can_be_cancelled_and_is_audited_by_the_store`, `test_only_queued_jobs_can_be_cancelled`; live: `test_cancel_marks_queued_job_and_audits_the_human_action`, `test_running_job_is_not_cancelled` | — | Apply |
| OPS-06: cancellation and its audit record commit or roll back together | live: `test_cancel_marks_queued_job_and_audits_the_human_action`, `test_audit_failure_rolls_back_job_cancellation` | — | Analyse |

## Grading: the status page's job list and the page's CSRF token (`web/jobs_route.py`, `web/app.py`), Release 4

Tests in `modules/grading/tests/test_web_jobs_route.py` (fake job store), `test_web_jobs_route_postgres.py`
(PostgreSQL 16; skipped without `TEST_DATABASE_URL`) and `test_grading_web.py`. Design §6.1, UI details (the status
page lists jobs with attempts and worker heartbeat). Five deliberate breaks (no course filter, oldest first, `more`
never set, no status check, a session token that is not the session's) each failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| UI-04: the status page lists the course's jobs newest first, with attempts, the worker's heartbeat and the version, never the payload, requester or lease owner; it says when older jobs were left out and can show one status | `test_the_job_list_shows_the_courses_jobs_like_progress_and_whether_there_are_more`, `test_the_job_list_can_be_filtered_by_status_and_sized`, live: `test_the_job_list_holds_only_this_courses_jobs_newest_first`, `test_the_job_list_filters_by_status_and_says_when_there_are_more`, `test_the_job_list_shows_the_version_and_the_workers_heartbeat` | Queue a fetch; the status page lists it | Apply |
| SEC-02, UI-05: another course is refused; a bad filter is refused without repeating it | `test_the_job_list_is_course_scoped_and_needs_a_database`, `test_a_bad_job_filter_is_refused_without_repeating_it` | — | Apply |
| SEC-09: `/api/session` returns the session's CSRF token, which a change accepts and which differs per session; it is not the cookie and is never logged | `test_a_mentor_sees_their_role_and_course_and_nothing_else`, `test_the_csrf_token_differs_per_session`, `test_a_request_is_logged_with_its_route_user_and_course_only`, `test_the_session_answers_the_token_a_change_needs` | — | Apply |

## Grading: the fetch storage tables (`modules/grading/migrations/0004` to `0007`), Release 4

Files: `0004_assignment_key`, `0005_marking_table_snapshot`, `0006_submission_version`, `0007_submission_excerpt`
(`up` and `down`); tests in `test_grading_migrations_static.py` and `test_grading_migrations_postgres.py`
(PostgreSQL 16; skipped unless `TEST_DATABASE_URL` names an empty database; CI has none). Foundation for FR-G-01
and FR-G-08: nothing fills these tables yet. Run on 15 Dec 2026 on a local, throwaway PostgreSQL 16; three
deliberate breaks (a snapshot of another assignment, no job version key, two excerpts per source) each failed a
test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| Design §5.1, guide (#186, 25 Nov 2026): an assignment is graded only once a mentor confirms its `cmid` as a B1 `idnumber`; one pair per `cmid` and per `idnumber` in a course | `test_the_assignment_key_is_one_pair_per_cmid_and_per_idnumber`; live: `test_an_assignment_is_confirmed_once_per_cmid_and_per_idnumber` | — | Apply |
| FR-G-01 (foundation), design §5.2, §4.3b: a parsed marking table is kept once per SHA-256 hash | `test_a_snapshot_is_one_row_per_table_hash`; live: `test_a_snapshot_needs_a_sha256_hash_and_is_kept_once_per_hash` | — | Apply |
| FR-G-08 (foundation), design §5.4: a submission version is stored once per version key; a resubmission is a new row; its snapshot must be of the same assignment; states are the design's eleven; the learner is a Moodle user id | `test_a_version_is_unique_and_its_snapshot_is_of_the_same_assignment`, `test_every_state_list_is_a_check_with_exactly_the_design_values`; live: `test_a_version_needs_a_snapshot_of_the_same_assignment`, `test_a_bad_version_is_refused_by_its_rule`, `test_the_same_version_is_stored_once_and_a_resubmission_is_a_new_row` | — | Analyse |
| Design §5.2: a job about a version names one that exists (the key #404 left out) | `test_a_job_about_a_version_names_one_that_exists`; live: `test_a_job_must_name_a_version_that_exists` | — | Apply |
| Design §9.5, §5.3: one capped excerpt per source (README or report) per version, which expires after it was stored; indexed for the retention job | `test_an_excerpt_is_one_per_source_and_expires`; live: `test_an_excerpt_is_one_per_source_expires_later_and_is_readme_or_report` | — | Apply |
| OPS-07, decision 0024: each `down` drops exactly what its `up` created, the foreign key on `grading.job` included | `test_each_down_drops_exactly_what_its_up_creates`; live: `test_down_removes_the_schema_and_up_applies_again` | — | Apply |

## Grading: the check result tables (`modules/grading/migrations/0008_check_run`), Release 4

Tests in `test_grading_migrations_static.py` and `test_grading_migrations_postgres.py` (PostgreSQL 16; skipped unless
`TEST_DATABASE_URL` names an empty database; CI has none). Foundation for FR-G-02: nothing fills these tables yet. Run
on 15 Dec 2026 on a local, throwaway PostgreSQL 16, with the shared runner's `up`, `up --check`, `down grading` and
`up`; three deliberate breaks (no reason rule, no check-name rule, no one-per-key rule) each failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-02 (foundation), design §5.2: a check run belongs to a version (and the job that started it, if any); a check belongs to a run, once per `check_key` | `test_a_check_run_belongs_to_a_version_and_its_checks_to_the_run`, `test_a_check_is_one_per_key_says_why_unless_it_passed_and_keeps_short_evidence`; live: `test_a_check_run_needs_a_version_and_its_checks_a_run`, `test_a_check_is_stored_once_per_key_with_its_result` | — | Apply |
| PRD C3.5, module rule 3: a check is one of the six names; an unknown name or result is refused | `test_every_state_list_is_a_check_with_exactly_the_design_values`; live: `test_a_bad_check_is_refused_by_its_rule` | — | Apply |
| Module rule 4, design §5.3: a fail or error always has a reason code and a pass none; evidence is short (at most 500 characters) and says whether it is the learner's text | `test_a_check_is_one_per_key_says_why_unless_it_passed_and_keeps_short_evidence`; live: `test_a_bad_check_is_refused_by_its_rule` | — | Apply |
| OPS-07, decision 0024: the down drops exactly what the up created | `test_each_down_drops_exactly_what_its_up_creates`; live: `test_down_removes_the_schema_and_up_applies_again` | — | Apply |

## Grading: drafts, approvals and write attempts (`modules/grading/migrations/0009_review_and_write`), Release 4

Tests in `test_grading_migrations_static.py` and `test_grading_migrations_postgres.py` (PostgreSQL 16; skipped unless
`TEST_DATABASE_URL` names an empty database; CI has none). Foundation for FR-G-03, FR-G-05 to FR-G-07: nothing fills
these tables yet.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-03 (foundation), module rule 4: one draft per criterion; a scored draft has finite nonnegative score and evidence; an unusable draft set says why | `test_a_draft_is_one_per_criterion_and_has_a_score_only_when_available`; live: `test_a_draft_is_one_per_criterion_and_scored_only_when_available`, `test_a_draft_set_says_why_unless_it_is_usable` | — | Apply |
| FR-G-07, design §5.3: approval events are append-only (triggers refuse update, delete and truncate), tied to their version, draft and criterion, and record who and what changed | `test_approvals_are_append_only_and_one_per_prior_event`; live: `test_approval_events_cannot_be_changed_or_deleted`, `test_approval_must_match_the_draft_set_version_and_criterion` | — | Apply |
| FR-G-05, design §5.3: two mentors acting on the same prior event cannot both succeed | `test_approvals_are_append_only_and_one_per_prior_event`; live: `test_two_mentors_cannot_both_act_on_the_same_prior_event` | — | Analyse |
| FR-G-06 (foundation), design §10.1, B4 R11: one write attempt per idempotency key, tied to the matching draft set and version; `intent` until it ends; a refusal, conflict or mismatch says why | `test_a_write_attempt_is_once_per_key_and_ends_with_a_reason_when_not_written`; live: `test_a_write_attempt_is_once_per_key_and_ends_with_a_reason`, `test_write_attempt_must_match_the_draft_set_version` | — | Apply |
| OPS-07: the down drops exactly what the up created, the trigger and function included | `test_each_down_drops_exactly_what_its_up_creates`; live: `test_down_removes_the_schema_and_up_applies_again` | — | Apply |

## Grading: private `grade_draft` task and validation (FR-G-03, part), Release 4

Files: `modules/grading/grading/draft_schemas.py`, `draft_validation.py`, `draft_task.py`, and the
versioned prompt `grading/prompts/grade_draft/v1.md`; tests in `modules/grading/tests/test_draft_schemas.py`
and `test_draft_task.py`. This is groundwork only: it calls the configured B5 model interface when
invoked with supplied input, but does not read stored excerpts/checks or persist draft rows.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-03 (part), design §4.3(d), Q41/Q67: private Pydantic task models produce closed JSON Schemas; input excludes learner identity; output has no model-supplied total | `test_generated_schemas_are_valid_closed_json_schemas`, `test_input_schema_rejects_identity_and_unknown_fields`, `test_output_schema_requires_evidence_and_rejects_a_total` | — | Apply |
| FR-G-03 (part), B5.1/B5.3: `grade_draft` registers its schemas and versioned prompt and performs one application-level `model.run` call per supplied submission-version input | `test_task_registration_uses_module_schemas_and_versioned_prompt`, `test_run_grade_draft_makes_one_call_and_validates_in_code` | — | Apply |
| FR-G-03 (part), design §9.5: criteria match by key, scores stay in range, evidence belongs to the criterion, quotes are exact and nonempty, failed checks cannot receive full marks, and totals are computed in code | `test_validation_matches_criteria_by_key_and_computes_total_in_code`, `test_mismatched_or_duplicate_criteria_are_unavailable`, `test_score_above_marking_table_maximum_is_unavailable`, `test_check_evidence_must_belong_to_the_matching_criterion`, `test_excerpt_evidence_is_scoped_to_its_own_criterion`, `test_duplicate_excerpt_ids_within_a_criterion_are_refused`, `test_empty_or_whitespace_quotes_are_refused`, `test_failed_check_forbids_full_marks_but_flags_a_partial_score` | — | Apply |
| UI-05: every unavailable draft reason has a fixed user-facing message with no learner or model text | `test_unavailable_draft_reasons_have_safe_user_facing_text` | — | Apply |

## Grading: the write worker (`modules/grading/grading/jobs/write_job.py`), Release 4

Tests in `modules/grading/tests/test_write_job_postgres.py` (PostgreSQL 16, real approval events, a fake Moodle client
that returns each of the library's outcomes; skipped without `TEST_DATABASE_URL`). Design §10.1, §13 row 23. The
Moodle-side checks and the read-back are `libs/moodle_ws`'s, lab-verified in L4. Three deliberate breaks (a new key
for each write, a stale version not checked, an unverified write counted as written) each failed a test; after the
review on #468, four more (an open intent counted as done, a refusal recorded as unknown, write jobs listed as
reclaimable, a lost job left running) each failed a test; for the late-send race (vnaags), four more (the gate
checks nothing, the transport never asks it, the recovery wait back to twice the run limit, no lease check before
the intent) each failed a test; after the re-review, the worker start not ending lost writes and `_end` not checking
its own update each failed a test. For the Moodle-side preconditions, six more (the submission not re-read, a
changed one not made stale, an absent `markingallocation` allowed, marking workflow or the grading type not checked,
`previous_state` not stored) each failed a test, and in `libs/moodle_ws` two (`markingallocation` always 0,
unreadable grades reported as no grade). The worker start and the handler ignoring the site's Moodle limits each
failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-06, design §10.1, §9.5: a fully approved version is written once, with the sum of the approved scores, the previewed text and state `readyforrelease`, never released | `test_an_approved_version_is_written_with_the_sum_and_the_previewed_text`, `test_the_latest_event_wins` | — | Apply |
| B4 R8, R11: the same approval is never written twice | `test_the_same_approval_is_never_written_twice` | — | Apply |
| B4 R11, R14, design §10.1: each outcome ends the attempt (`written`, `unknown`, `mismatch`, `refused`) and the version's state, and nothing is retried | `test_each_outcome_ends_the_attempt_and_never_retries` | — | Analyse |
| FR-G-05, FR-G-08, design §9.5: nothing is sent when a criterion is not approved, rejected or revoked, the version is stale, the table total is not the maximum grade, or a score is above its points | `test_a_criterion_not_yet_approved_blocks_the_write`, `test_a_rejected_or_revoked_criterion_blocks_the_write`, `test_a_stale_version_is_never_written`, `test_a_table_total_that_is_not_the_maximum_grade_is_refused`, `test_an_approved_score_above_the_criterions_points_is_refused`, `test_the_handler_fails_the_job_with_the_precondition` | — | Apply |
| B4 R11, design §5.3 (review on #468): an attempt a stopped worker left at `intent` becomes `unknown` (`worker_lost`) and is never written again; a recent one is left to the worker that may be sending it; the worker's start ends lost attempts and fails their write jobs | `test_an_old_open_attempt_becomes_unknown_and_nothing_is_sent_again`, `test_a_recent_open_attempt_is_left_to_the_worker_that_may_be_sending_it`, `test_the_worker_start_ends_lost_attempts_and_fails_their_jobs` | — | Analyse |
| Design §10.1 (review on #468): a library error before the send is `refused` with the error's class, not `unknown`; a null feedback is no feedback; a score that is not a number is an approval without score | `test_each_outcome_ends_the_attempt_and_never_retries` (library refused / library error before the send), `test_a_null_feedback_is_written_as_no_feedback`, `test_a_score_that_is_not_a_number_is_an_approval_without_score` | — | Apply |
| B4 R8, R11 (review on #468, vnaags): a handler the runner gave up on never sends: the send is gated on the lease, an open attempt and a send window; recovery waits past the window plus the longest Moodle call, so it never marks unknown an attempt whose send may still run | `test_an_open_gate_lets_the_one_send_through`, `test_a_lease_lost_after_the_intent_stops_the_send`, `test_an_intent_older_than_the_send_window_is_never_sent`, `test_an_attempt_recovery_ended_is_never_sent_and_keeps_its_outcome`, `test_a_lease_lost_before_the_intent_records_nothing`, `test_recovery_waits_past_the_send_window_and_the_longest_moodle_call` | — | Analyse |
| B4 R8, R11 (second review on #468, vnaags): the send gate reads the job's lease in the database (`queue.still_held`, the same fence as every lease update), not only the keeper's `lease_lost` event, which is set late; a lease expired, taken by another worker, of another attempt, or a job no longer running stops the send with the event still unset | `test_a_lease_the_database_no_longer_holds_stops_the_send` (4 cases) | — | Apply |
| B4 R11 (re-review on #468): `python -m grading.worker write` ends lost writes at its start (through `main`); its `--dry-run` and `--check` change nothing; an attempt another worker ended keeps that worker's outcome, with no second audit entry | `test_the_write_worker_ends_lost_writes_when_it_starts`, `test_the_write_worker_dry_run_and_check_end_nothing`, `test_an_attempt_another_worker_ended_keeps_that_workers_outcome` | — | Apply |
| Design §10.1 precondition 2, §5.4: a submission changed since the fetch (attempt, time modified, status, or the learner's row gone) makes the version `stale` and sends nothing; a snapshot without those fields blocks the write | `test_a_submission_changed_since_the_fetch_makes_the_version_stale`, `test_a_learner_missing_from_moodle_is_a_changed_submission`, `test_a_snapshot_without_the_identifying_fields_blocks_the_write`, `test_the_handler_fails_a_changed_submission_with_its_code` | — | Apply |
| Design §10.1 preconditions 3, 5, 12 (B4 R13; the guide on multiple marking, 26 Nov): marking workflow off, a grading type other than points, and `markingallocation` absent or not 0 each send nothing | `test_an_assignment_setting_that_forbids_the_write_sends_nothing` | — | Apply |
| Design §10.1 step 1: the grade and marking state before the write are kept in `previous_state` for the mentor's undo; the feedback is recorded as not readable | `test_the_grade_and_state_before_are_kept_for_the_mentors_undo`; `libs/moodle_ws/tests/test_grade_before.py` | — | Apply |
| B4 R11 (Akshita's approval note on #468): the recovery wait follows the site's own `MOODLE_WS_TIMEOUT_S` and `MOODLE_WS_DEADLINE_S`, at the worker's start and in the handler, so a slower site never has a still-running send marked unknown | `test_the_recovery_wait_follows_the_sites_moodle_limits`, `test_the_worker_start_uses_the_sites_limits`, `test_the_handler_uses_the_sites_limits` | — | Apply |
| `libs/moodle_ws`: `Assignment.marking_allocation` is read only as a whole number, else None | `test_marking_allocation_is_read_only_as_a_whole_number`, `test_marking_allocation_left_out_is_none` | — | Remember |
| CLAUDE.md rule 9 (review on #468): `python -m grading.worker write --dry-run` and `--check` list only queued write jobs, never a crashed one | `test_write_dry_run_and_check_list_only_queued_write_jobs` | — | Apply |

## Grading: `grading write` (`modules/grading/grading/write_cli.py`), Release 4

Tests in `modules/grading/tests/test_write_cli_postgres.py` (PostgreSQL 16; the write job tests' approval events and
Moodle reads; skipped without `TEST_DATABASE_URL`) and `test_write_cli.py` (no database). Design §6.2, §10.1. Six
deliberate breaks (no `--approved-only` check, the read-only session not set, a new job key on every run, the dry run
queuing, `--check` exit 0 with refusals, the version not moved to `write_queued`) each failed a test; so did the `send_stopped` sentence left out.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| Design §6.2: `grading write` refuses to run without `--approved-only`, before reading Moodle or the database; it reads it from `--config` too | `test_write_without_approved_only_is_refused_before_anything_is_read`, `test_write_reads_approved_only_from_its_config_file`, `test_the_fetch_config_does_not_take_approved_only` | — | Apply |
| FR-G-06, design §10.1: a normal run queues one write job per fully approved version that passes every precondition, moves it to `write_queued` and audits the run; a version waiting for review or refused is not queued | `test_a_normal_run_queues_only_fully_approved_versions`, `test_a_normal_run_does_not_queue_a_refused_version` | Queue a course's approved grades | Apply |
| B4 R8, R11: the same approval is never queued twice | `test_the_same_approval_is_never_queued_twice` | — | Apply |
| CLAUDE.md rule 9, PRD OPS-05: `--dry-run` lists each version and changes nothing; `--check` is exit 0 with nothing refused and 1 with a refused version; both sessions are read-only; a changed submission is reported, not marked stale | `test_the_dry_run_lists_each_version_and_changes_nothing`, `test_check_is_exit_0_when_nothing_is_refused`, `test_check_is_exit_1_and_lists_a_refused_version`, `test_the_dry_run_and_check_session_is_read_only`, `test_a_changed_submission_is_reported_not_marked_stale_by_a_dry_run` | — | Apply |
| UI-05 (Akshita's approval note on #468): a version already queued shows its attempt's outcome, and a send the gate stopped (`send_stopped`) says what happened and what to do | `test_a_send_the_gate_stopped_is_explained_by_the_dry_run`, `test_a_queued_version_without_an_attempt_shows_no_attempt` | — | Apply |
| OPS-05: no database or an unknown course is exit 2; two modes at once is a usage error; the output never holds feedback text | `test_write_without_a_database_is_exit_2_and_reads_nothing`, `test_a_course_that_is_not_found_is_exit_2`, `test_write_takes_both_modes_at_once_as_a_usage_error`, `test_the_dry_run_lists_each_version_and_changes_nothing` | — | Remember |

## Grading: `POST /api/courses/{course}/write` (`modules/grading/grading/web/write_route.py`), Release 4

Tests in `modules/grading/tests/test_web_write_route.py` (no database) and
`test_web_write_route_postgres.py` (PostgreSQL 16; skipped without `TEST_DATABASE_URL`). Design §6.1, §10.1.
The route and `grading write` share `jobs/write_queue.py`. Two deliberate breaks (the jobs and the audit entry
not in one transaction; the command's `requested_by` instead of the mentor) each failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-06, design §6.1: the route queues one write job per fully approved, non-stale version of the launched course, for the mentor, and moves it to `write_queued`; a version waiting for review is counted as waiting, a refused one by its reason; another course is not touched | `test_only_fully_approved_versions_are_queued_for_the_mentor`, `test_a_stale_version_is_never_queued`, `test_another_course_is_not_touched`, `test_the_answer_says_what_was_queued_and_why_the_rest_was_not` | — | Apply |
| B4 R8, R11: the same approval is never queued twice; each request is its own run | `test_the_same_approval_is_never_queued_twice`, `test_each_request_is_its_own_run` | — | Apply |
| OPS-06: the jobs and one `write.queue` audit entry (who, where, counts) are saved together or not at all | `test_when_the_audit_fails_no_job_is_left`, `test_the_audit_entry_holds_who_where_and_counts_only` | — | Apply |
| SEC-02, SEC-09: course access and the CSRF check; reading is not a write | `test_another_course_is_not_found_and_nothing_is_queued`, `test_a_write_not_from_the_tools_page_is_refused`, `test_reading_is_not_a_write`, `test_the_route_has_both_checks` | — | Apply |
| UI-05, OPS-05: no database or one that does not answer is a 503 that says what to do | `test_without_a_database_a_write_is_a_503`, `test_a_database_that_does_not_answer_is_a_503`, `test_a_database_that_does_not_answer_is_writes_down` | — | Apply |

## Grading: the write retry (`modules/grading/grading/web/retry_route.py`), Release 4

Tests in `modules/grading/tests/test_web_retry_route.py` (no database) and
`test_web_retry_route_postgres.py` (PostgreSQL 16; skipped without `TEST_DATABASE_URL`). Design §6.1, §10.1;
PRD C3.8. Two deliberate breaks (a `mismatch` attempt allowed to retry; the worker reusing the first
attempt's key) each failed a test. Not run in the lab. The button is in "the review pages, part 6".

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| PRD C3.8, design §10.1: a refused or unknown write is retried only when a mentor asks, as a new attempt with its own key that the worker checks again; the first attempt stays as it ended | `test_a_refused_write_is_retried_as_a_new_fully_checked_attempt`, `test_an_unknown_write_is_retried_but_one_moodle_already_holds_is_confirmed_instead`, `test_a_retry_key_is_the_approval_key_plus_its_number` | — | Apply |
| B4 R8, R11, R14: a written, mismatched or already-held write is never resent; only the latest attempt; two clicks queue one job; changed approvals or a stale version are refused | `test_a_written_or_mismatched_write_is_never_retried`, `test_only_the_latest_attempt_is_retried_and_the_next_retry_counts_on`, `test_two_clicks_queue_one_job`, `test_changed_approvals_are_not_a_retry`, `test_a_stale_version_is_not_retried` | — | Apply |
| OPS-06: the job, the state and one `write.retry` audit entry (ids only) are saved together or not at all | `test_when_the_audit_fails_nothing_is_queued`, `test_the_audit_entry_holds_ids_only` | — | Apply |
| SEC-02, SEC-09, UI-05: course access, the CSRF check, each refusal with its message, 503 without a database; a bad retry number fails the job before anything | `test_another_course_is_not_found`, `test_another_course_or_an_unknown_attempt_is_not_found`, `test_a_retry_not_from_the_tools_page_is_refused`, `test_the_route_has_both_checks`, `test_each_refusal_has_its_status_and_message`, `test_a_malformed_attempt_id_is_not_found_and_nothing_is_asked`, `test_without_a_database_or_with_one_down_it_is_a_503`, `test_a_retry_answers_with_the_new_job`, `test_the_handler_refuses_a_bad_retry_number_before_anything` | — | Apply |

## Grading: the draft job, part 2: queuing and the worker command (`modules/grading/grading/jobs/draft_job.py`, `modules/grading/grading/worker.py`), Release 4

Tests in `modules/grading/tests/test_draft_job_postgres.py` (PostgreSQL 16; skipped without
`TEST_DATABASE_URL`) and `modules/grading/tests/test_http_check_job.py`. Design §5.3, §13 row 20. Part 1
(drafting a version) is the section "the draft job, part 1" below. A deliberate break (a draft queued
twice) failed a test. Does not complete FR-G-03: the real model transport (Q19, decision 0032 proposed)
and the sandboxed checks are not built.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| Design §5.3: a draft is queued once when a version's checks have results, from the fetch or from the http_check result | `test_a_fetched_version_without_an_http_check_queues_its_draft_at_once`, `test_storing_the_http_check_result_queues_the_draft_for_that_check_run`, `test_storing_the_result_queues_the_versions_draft`, `test_a_job_whose_lease_was_lost_stores_and_queues_nothing` | — | Apply |
| Design §5.3, review of #489: an `http_check` job stores its result and queues the draft only while it holds its lease in the database (locked in the same transaction), even when the keeper's event is not set yet | `test_an_expired_database_lease_stores_and_queues_nothing`, `test_an_http_check_whose_database_lease_is_gone_stores_and_queues_nothing`, `test_storing_the_http_check_result_queues_the_draft_for_that_check_run` | — | Apply |
| CLAUDE.md rule 9, OPS-05: `--check` tests the model settings, database and call log and calls no model | `test_check_tests_the_model_settings_and_call_log_and_calls_no_model` | — | Apply |

## Grading: the http_check worker (`modules/grading/grading/jobs/http_check_job.py`), Release 4

Tests in `modules/grading/tests/test_http_check_job.py` (no database; the http_ok check is a fake) and
`test_http_check_job_postgres.py` (PostgreSQL 16, a fake Moodle and a fake check; skipped unless `TEST_DATABASE_URL`
names an empty database; CI has none). Design §13 row 16; test T33. Run on 15 Dec 2026 with a local, throwaway
PostgreSQL 16, never against a real demo link; four deliberate breaks (evidence marked as the learner's, a rerun
overwriting the result, no checks started, a failing demo retried) each failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-02, design §5.3: a new version whose table has an `http_ok` check gets one check run and one `http_check` job (`http_check:<version>:<check_run>`); the demo link is only in the job's payload; a table without `http_ok` starts nothing; the same version fetched again starts no second run | live: `test_a_new_version_gets_a_check_run_and_an_http_check_job`, `test_a_table_without_http_ok_starts_no_check`, `test_the_same_version_fetched_again_starts_no_second_run` | — | Apply |
| Module rule 4, PRD B1.5: a submission without a demo link fails the check at once, with the reason, and queues nothing | live: `test_a_submission_without_a_demo_link_fails_the_check_at_once` | — | Apply |
| PRD C3.5, T33, design §9.3: the worker runs `check_http_ok` once per job and stores one row per `http_ok` check: pass, fail or error, the reason code, the tool's own evidence (`learner_originated` false); a demo that does not work is a result, not a retry | `test_a_working_demo_is_a_pass_with_the_tools_own_evidence`, `test_a_demo_that_does_not_work_is_stored_as_a_result_not_retried`, `test_each_http_ok_check_of_the_table_gets_its_row`, `test_the_evidence_never_holds_page_content`; live: `test_the_worker_tests_the_link_and_stores_the_result` | — | Apply |
| Design §5.3: the check key is `<criterion>.<check>`; a job that runs twice keeps the first result; a lost lease stores nothing; a payload the fetch did not write fails the job without a request; a database that drops is retried | `test_the_check_key_is_criterion_and_check_counted_from_one`, `test_a_lost_lease_stores_nothing`, `test_a_payload_the_fetch_did_not_write_fails_the_job_without_checking`, `test_a_database_that_cannot_be_reached_asks_for_a_retry`; live: `test_a_job_that_runs_twice_keeps_the_first_result` | — | Analyse |
| OPS-05, design §6.2: `python -m grading.worker http_check` has `--dry-run` (claims nothing, prints no link) and `--check` (settings and database; never Moodle) | live: `test_the_worker_command_lists_checks_and_reports_without_moodle` | — | Apply |

## Grading: the check-config schema (`modules/grading/grading/check_config.py`), Release 4

**FR-G-02 is not complete:** this is only the format of the course's check config (design §4.3(c), Q33, test T03).
There is no loader, no `GRADING_CHECKS_DIR` reading, no image list check and no sandbox. The schema is private to
Grading, so no contract changed (the guide's ruling on #112, 17 December 2026). Demo step: take `valid/full.yaml`,
change `timeout_s` to `"120"`, and show the message that names `commands.setup.timeout_s`. Bloom level: Apply.
**NOT VERIFIED:** nothing was run against a real course file, a lab or a sandbox. Settled with Student 3 on 17 December: the `requires`
pre-check tests both kinds (another only if B8.4 needs one) and `starter_hashes` hash raw bytes. Tests: `modules/grading/tests/test_check_config.py`; examples:
`modules/grading/tests/check_config_examples/`.

| What is checked | PRD | Test(s) |
|---|---|---|
| Every valid example is read into the fields of the proposal; optional parts default to empty; unknown fields are ignored; the largest allowed values pass; a loaded config cannot be changed | C3.5, design §4.3(c) | `test_a_valid_example_is_accepted`, `test_the_full_example_is_read_into_its_fields`, `test_what_is_optional_is_empty_when_left_out`, `test_unknown_fields_are_ignored_and_not_kept`, `test_the_largest_allowed_values_are_accepted`, `test_a_loaded_config_cannot_be_changed` |
| Every invalid example is refused at the field it names: schema, image address, command name, shell-string or empty `argv`, timeout range and type, `requires`, hashes, limits above the platform, a name written twice, anchors, a second document, a file that is not YAML or not a mapping | C3.5, design §4.3(c), SEC-05 | `test_an_invalid_example_is_refused_at_the_field_it_names` (one case per file) |
| The message names the field and what to do, lists several problems, stops at 10, and never repeats a value from the file | UI-05 | `test_the_message_names_the_field_and_what_to_do`, `test_several_problems_are_all_listed`, `test_every_problem_is_reported_up_to_a_limit`, `test_a_value_from_the_file_is_never_repeated`, `test_a_command_word_is_not_repeated_either`, `test_a_bad_command_name_is_made_safe_before_it_is_shown` |
| A file over 64 KiB (counted in bytes) or with too many brackets is refused quickly; nothing but `CheckConfigError` leaves the parser; nothing is converted | SEC-05 | `test_a_file_that_is_too_large_is_refused_without_parsing_it`, `test_the_size_limit_counts_bytes_not_characters`, `test_nesting_far_deeper_than_the_parser_can_follow_is_refused_quickly`, `test_no_other_kind_of_error_leaves_the_parser`, `test_text_with_a_lone_surrogate_is_refused_with_a_message`, `test_the_file_is_never_repaired` |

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
| The status page shows the last successful poll (`GET /bbb-poll`, a time or null, mentors and administrators only, not cached) | FR-V-09, C4.8 | `tests/status/test_status_bbb_poll.py`, `test_the_last_bbb_poll_is_the_one_row_the_poller_keeps` (skips without `TEST_DATABASE_URL`), front end `pages/bbbPoll.test.tsx` (**not run locally**; CI runs it) |
| Polls on a timer, waits longer while unreachable, and keeps the last successful poll | FR-V-09, C4.8 | `test_watching_backs_off_while_unreachable_and_recovers`, `test_the_last_successful_poll_is_recorded_and_shown`, `test_one_row_holds_the_last_successful_poll`, `test_watching_refuses_a_dry_run_or_a_bad_interval` |
| The video format's address may be a player page: the file named inside it is downloaded from the same server, and a web page is never saved as the video (lab finding, 21 December 2026; not verified with another BigBlueButton version) | FR-V-09 | `test_the_video_file_is_found_on_the_playback_page`, `test_an_address_that_is_already_a_video_file_is_used_as_it_is`, `test_a_page_without_a_video_on_this_server_is_an_error`, `test_a_web_page_is_never_saved_as_the_video`, `test_the_file_on_the_playback_page_is_downloaded_not_the_page`, `test_a_page_with_no_video_file_is_a_failed_try_and_nothing_is_saved` |

## Video: smoke test (OPS-01), Release 3

| Rule | PRD | Test(s) in `modules/video/tests/smoke/` |
|---|---|---|
| A full run passes and removes the lesson it created | OPS-01 | `test_a_full_run_passes_and_removes_what_it_created` |
| Without the speech service, captions and what needs them are `not run` and do not fail; with it expected, they do | OPS-01 | `test_without_the_speech_service_captions_and_what_needs_them_are_not_run`, `test_when_captions_are_expected_the_speech_failure_is_a_failure` |
| A failed step fails, later steps are `not run`, cleanup still runs; the time limit fails | OPS-01 | `test_a_failed_transcode_fails_and_the_steps_after_it_are_not_run`, `test_an_overall_time_limit_fails_and_still_cleans_up`, `test_a_service_that_does_not_answer_health_is_a_fail_and_creates_nothing` |
| A refused session or missing setting is exit 2 and every step `not run`; nothing is created | OPS-01 | `test_a_refused_session_or_setup_means_the_test_could_not_run`, `test_a_missing_setting_is_exit_2_and_not_run_and_changes_nothing`, `test_a_bad_setting_is_exit_2` |
| A failed cleanup is a fail | OPS-01 | `test_a_failed_cleanup_is_a_fail`, `test_a_lesson_still_listed_after_removal_is_a_failed_cleanup` |
| The cleanup waits while the lesson is still busy (a retrying job) and gives up only after the timeout | OPS-01 | `test_cleanup_waits_while_the_lesson_is_still_busy`, `test_cleanup_gives_up_when_the_lesson_stays_busy_past_the_timeout` (**NOT VERIFIED:** on the lab; the first lab run needed a manual `video remove`) |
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
| `validate` runs first, is optional, is skipped with no camera or screen file, and reads the files from the real storage root while writing to the waiting folder on a re-process | FR-V-02, FR-V-11 | `modules/video/tests/jobs/test_job_runner.py` (`test_the_tracks_step_comes_first_…`, `test_the_command_names_the_folder_and_each_uploaded_file`, `test_a_re_run_puts_the_tracks_in_the_waiting_folder_with_the_new_files`) |
| The job reads the finished camera and screen uploads of a lesson | FR-V-02 | `modules/video/tests/jobs/test_job_store_postgres.py` (skips without `TEST_DATABASE_URL`) |
| A camera or screen upload must be an mp4, at the start and at the end; the lecture keeps all four types | FR-V-02, FR-V-01 | `modules/video/tests/uploads/test_upload_checks.py`, `test_upload_hooks.py` |
| The page offers mp4 only on the camera and screen boxes and uploads the lecture last | FR-V-02, UI-05 | `modules/video/frontend/src/pages/dropFiles.test.tsx` |

**NOT VERIFIED:** on real recordings or the lab; only fake mp4 files.

## Studio pages: front-end setup, session, package list (`modules/studio/frontend/`, `studio/web.py`), UI-01 to UI-07 (part), Release 2

**NOT VERIFIED:** the Docker build, the pages against a running service, a browser at the UI-02 sizes, keyboard
and screen-reader use (UI-03), the load time and a real Moodle launch. The outline, item forms, save, validation
panel, build and keyboard move are later pull requests.

| Rule | PRD | Test(s) |
|---|---|---|
| The page has a title, a main area and a link to skip to it; its text comes from one strings file, including the title and the no-JavaScript message | UI-03, UI-07 | `frontend/src/App.test.tsx`, `frontend/src/htmlStrings.test.ts` |
| The skip link moves keyboard focus to the content without changing the address, which names the page | UI-03 | `the skip link moves focus to the content and keeps the page's address` (`frontend/src/App.test.tsx`) |
| A new address makes a new page, so another package's address shows that package | UI-05 | `going straight to another package's address shows that package, not the first` (`frontend/src/App.test.tsx`) |
| One plain style for every page: header, cards, buttons and messages; text colours at least 4.5:1 | UI-01, UI-02, UI-03 | checked by hand, 21 December 2026: seven pages at 375, 683, 911, 1093 and 1366 px wide, contrast calculated (`frontend/src/styles.css`) |
| Focus moves to the content after following a link, comes back to Save and Build, and goes to the message after the order is put back | UI-03 | `the first order can be put back, and nothing is sent to the server` (`outline.test.tsx`), `following a link to another page moves focus to the content, not on the first load` (`frontend/src/App.test.tsx`), `focus comes back to Build after the request, which disables it` (`builds.test.tsx`), `focus comes back to Save after saving, which disables it` (`item.test.tsx`) |
| The package list shows each package with its version and saved time (UTC), a labelled Open link, an empty-course message and the service's refusal as an alert | FR-S-02, UI-03, UI-05 | `frontend/src/App.test.tsx` |
| A package page offers the zip only when it has a version; addresses name only a real id, anything else is "missing" | FR-S-02, SEC-05 | `frontend/src/App.test.tsx`, `frontend/src/router.test.ts` |
| A change sends the session's CSRF token; the session address is relative so a path prefix is kept | SEC-09 | `frontend/src/api.test.ts` |
| Strict types, lint and format pass; packages come only from the lock file with no install scripts | CLAUDE.md section 6, C-11 | `npm ci --ignore-scripts`, `npm run lint`, `npm run typecheck`, `npm run format:check`, the licence check |
| The service serves the built pages at `/app/` only when a folder with an index is set, and never a file outside it | SEC-05 | `test_studio_web.py` (`test_the_built_pages_are_served_at_app...`, `test_no_pages_are_served...`) |
| `/app` without the slash is redirected to `app/` (relative), so a path prefix and https set by the proxy are kept | OPS-01 | `test_studio_web.py` (`test_app_without_the_slash_redirects_to_a_relative_address`, `test_app_without_the_slash_is_not_redirected_when_no_pages_are_served`) |
| The pages are built in a Node stage from the lock file; Node is not in the final image | OPS-01 | `test_studio_dockerfile.py` |
| The outline lists each week with its activities (kind, idnumber, points), says when a week or the package is empty, and shows the service's refusal as an alert; it has its own address, only for a real id | FR-S-05, UI-05 | `frontend/src/pages/outline.test.tsx`, `frontend/src/router.test.ts` |
| The week preview shows each activity in a frame with no script and a title naming the item, lists the problems with what to fix (and the row), names what was removed, says when a week or an activity is empty, and shows the service's refusal as an alert; it opens only for a real id and a plain week number | FR-S-05, UI-03, UI-05, SEC-05 | `frontend/src/pages/preview.test.tsx` |
| Each activity has Up and Down buttons named by the item; the first cannot go up and the last cannot go down; the pressed button keeps keyboard focus, the new place is announced, and the first order can be put back; nothing is sent to the server | UI-03, UI-04 | `frontend/src/pages/outline.test.tsx`, `frontend/src/reorder.test.ts` |
| The item form shows the Markdown of an activity found by idnumber (encoded in the address and the request), says when it has no text file, and shows the service's refusal as an alert | FR-S-01, UI-05 | `frontend/src/pages/item.test.tsx` |
| Save sends the text as plain text with the CSRF token and the version it was opened at; a real change moves the version on, "no change" keeps it; a version conflict keeps the author's text, stops saving and says to reload; other refusals show the service's message | FR-S-01, UI-05, SEC-09 | `frontend/src/pages/item.test.tsx` |
| Unsaved changes are named and a move inside Studio asks first (staying keeps the text and the address; leaving goes on; a saved form never asks); a text over 1 MiB (in bytes) is not sent | FR-S-01, UI-05 | `frontend/src/pages/item.test.tsx` |
| Preview sends the text in the box (with the points of an assignment) and shows the answer in a frame with no script, with the problems and what was removed; it saves nothing; a refused preview says why; an assignment without points is previewed as ungraded; an older answer arriving late is ignored | FR-S-05, UI-05 | `frontend/src/pages/item.test.tsx` |

## Video: lab fixes found on the tools machine (OPS-01, OPS-10), Release 3

| Rule | PRD | Test(s) |
|---|---|---|
| The worker has the database address, the media settings, the media folder and its owner, so it can take a job | OPS-01, OPS-10 | `modules/video/tests/test_video_compose.py` (`test_the_worker_has_what_it_needs_to_take_a_job`) |
| The web service shares the media folder and its owner with the worker | OPS-01, FR-V-11 | `test_the_web_service_shares_the_media_folder_and_its_owner` |
| tusd reads `-progress-hooks-interval` as a time with a unit | FR-V-01, OPS-01 | `test_tusd_progress_interval_is_a_time_with_a_unit` |
| The Python image stages use the Bookworm base, whose OpenSSL the lab network accepts | OPS-01 | `modules/video/tests/test_video_dockerfile.py` (`test_the_python_stages_use_the_bookworm_base_…`) |

**NOT VERIFIED:** a rebuild of the image from this change on the lab (the lab ran the same base through a local tag).

## Studio: one activity's text and a preview of unsaved text (`modules/studio/studio/activity_web.py`), FR-S-01, FR-S-05, Release 2

**NOT VERIFIED:** both routes against a real PostgreSQL store and a running service with a real gateway session, and the cost of rendering a text of the largest allowed size under load.

| Rule | PRD | Test(s) |
|---|---|---|
| The Markdown of one activity is returned with its place, points and the version it belongs to; found by idnumber only, never by position or a near name; only `course.yaml` and that activity's file are read | FR-S-01 | `tests/test_studio_activity_web.py` |
| An idnumber used twice, a missing, too large or non-text body, and an activity with no body file each get a clear answer, never a guess | FR-S-01, UI-05 | `tests/test_studio_activity_web.py` |
| The read has the checks of the outline: no session 401, a learner 403, another course's mentor 403, an unknown or badly written id 404, always `no-store` | FR-S-10, SEC-02, EXT-07 | `tests/test_studio_activity_web.py` |
| Unsaved text is rendered with the preview's cleaning (no script, event handler or `javascript:` link), with marking-table problems and what was removed; nothing is stored and no package is read | FR-S-05 | `tests/test_studio_activity_web.py` |
| A render needs the staff role first, then the CSRF token and Origin, then a length within the cap, then a well-formed body; the text and the token are never logged | SEC-09, SEC-05, OPS-04 | `tests/test_studio_activity_web.py` |
| The render text is capped at 64 KB counted in bytes; a lone surrogate is a 400, not a 500; at most two renders run at once and the next gets a 429 that says to wait | SEC-05 | `tests/test_studio_activity_web.py` |

## FR-S-01 (part), FR-S-02 (part): save the text of one activity (`modules/studio/studio/activity_save_web.py`), Release 2

`PUT /api/packages/{id}/activities/{idnumber}?base=<n>` stores a new version with one body file changed. Not met:
FR-S-01 (the editor), FR-S-03 (validation on save, design item 36). The idnumbers a site adds with
STUDIO_PROTECTED_IDNUMBERS are refused like the two fixed ones. Tests are in `modules/studio/tests/test_studio_activity_save_web.py` (fakes) and
`test_studio_activity_sql.py` (PostgreSQL 16).

| What is shown | Requirement | Test |
|---|---|---|
| Learner, other course, unknown id, no version refused; checks run before anything is read | FR-S-10, SEC-02, EXT-07 | `test_a_learner_is_refused_and_nothing_is_read_or_saved`, `test_a_mentor_of_another_course_is_refused`, `test_an_unknown_package_and_a_malformed_id_are_a_404` |
| CSRF token and Origin, before the package is looked up | SEC-09 | `test_a_save_without_the_right_token_and_origin_is_refused`, `test_the_csrf_check_comes_before_the_package_is_looked_up` |
| `base`: malformed is 400, stale is 409 and nothing is saved | FR-S-02 | `test_a_missing_or_malformed_base_is_a_400`, `test_a_base_that_is_not_the_stored_version_is_a_409_and_nothing_is_saved`, `test_a_stale_base_is_a_409_and_adds_nothing` |
| Body: length required, 1 MiB cap, clean UTF-8 only | SEC-05 | `test_a_body_that_does_not_say_how_large_it_is_is_a_411`, `test_a_body_over_the_limit_is_a_413_and_is_not_read_or_saved`, `test_a_body_that_is_not_clean_utf8_text_is_a_400` |
| Only the named body file changes; text stored as sent | FR-S-01 | `test_a_mentor_and_an_administrator_save_one_activity_and_nothing_else_changes`, `test_text_is_stored_as_it_was_sent_line_endings_and_a_missing_last_newline_too`, `test_a_saved_activity_is_a_new_version_with_only_that_text_changed` |
| Activity by idnumber; protected, unknown, duplicate, no body, shared body refused | FR-S-01, PRD B1.4 | `test_an_idnumber_that_is_not_in_the_package_is_a_404`, `test_a_protected_item_is_refused_before_the_package_is_even_read`, `test_an_item_the_site_protects_is_refused_like_the_two_defaults`, `test_the_two_defaults_stay_protected_when_the_site_adds_more`, `test_an_item_the_site_does_not_protect_is_still_saved`, `test_two_activities_with_one_idnumber_are_refused_not_guessed`, `test_an_activity_without_a_body_file_is_a_409_and_is_not_given_one`, `test_a_body_file_shared_by_two_activities_is_refused_so_one_edit_cannot_change_two` |
| A body path cannot leave the package or be `course.yaml` | SEC-05 | `test_a_body_path_that_leaves_the_package_or_is_the_course_file_is_refused`, `test_a_body_file_that_is_not_in_the_package_is_refused_and_not_created` |
| New version and audit entry are one transaction; identical text stores nothing | OPS-06 | `test_the_audit_entry_of_a_save_is_written_with_the_version`, `test_the_same_text_again_stores_nothing_and_writes_no_audit_entry`, `test_an_audit_entry_that_cannot_be_written_stores_nothing`, `test_a_hook_that_refuses_rolls_the_save_back_and_removes_the_file` |
| A database error inside the transaction removes the file written first (a save and a create); an error while COMMIT itself runs keeps it, because the version may exist and needs its file (review of #462) | FR-S-02, OPS-06 | `test_a_database_error_after_the_file_is_stored_removes_the_file`, `test_an_error_while_committing_keeps_the_file_the_new_version_may_need`, `test_a_hook_that_fails_with_a_database_error_is_a_database_unavailable`, `test_an_error_while_committing_keeps_the_file_the_new_package_may_need` |
| Of two saves from one version exactly one wins | FR-S-02 | `test_of_two_saves_from_the_same_version_exactly_one_wins` |
| The documented grants are enough | SEC-02 | `test_the_save_works_with_only_the_documented_grants` |

Demo step: open a package's activity in the editor (a later PR), change the text, save, and see version 2 in the package list; save again with the
same text and see the number stay. Bloom level: Apply.

## Lab speech service in Compose (FR-V-04, part; decision 0031)

`video-speech` in `compose.yaml` and `modules/video/docker/speech/Dockerfile`. **NOT VERIFIED:** the image has not been built and the
service has not been started; the compose test reads the files only. Gates 2 (audio handling) and 3 (network) of the decision are
checked on the lab, not by this test.

| Rule | Source | Test(s) |
|---|---|---|
| Off by default; no published port; one internal network shared only with the Video worker | decision 0031 (gate 3); PRD OPS-10 | `modules/video/tests/test_video_compose_speech.py`: `test_it_is_off_unless_the_speech_profile_is_asked_for`, `test_it_publishes_no_port_and_does_not_use_the_host_network`, `test_it_is_on_exactly_one_internal_network_and_only_the_worker_shares_it` |
| CPU, memory, swap and process caps; not root; read-only root; weights read-only | decision 0031 (gate 1) | `test_the_caps_of_gate_one_are_set_and_swap_equals_memory`, `test_it_is_hardened`, `test_the_weights_are_mounted_read_only`, `test_the_thread_count_follows_the_cpu_cap` |
| Built from the pinned commit, which is checked; no ffmpeg, no model download, not root | decision 0031; decision 0026 | `test_the_image_is_built_from_the_pinned_commit_and_checks_it`, `test_the_image_has_no_ffmpeg_no_model_and_does_not_run_as_root` |

## Lab model service in Compose (FR-V-05, FR-V-06, part; decision 0032)

`video-model` in `compose.yaml`, `modules/video/docker/model/Dockerfile` and `fetch_weights.py`. The image was built once on the lab (2026-12-19, decision 0032 "Build check"); that build downloaded an unpinned web UI, the Dockerfile is corrected and the rebuild on the lab passed (no download, 0 assets embedded, commit `7b923e6`). **NOT VERIFIED:** the
service has not been started and no weights were downloaded; the tests read the files and check the fetcher on temporary files only. Nothing calls
the service yet (the model transport is a later pull request). Gates 1 to 3 of the decision are checked on the lab, not by these tests.

| Rule | Source | Test(s) |
|---|---|---|
| Off by default; no published port; one internal network shared only with the Video worker | decision 0032 (gate 3) | `test_it_is_off_unless_the_model_profile_is_asked_for`, `test_it_publishes_no_port_and_does_not_use_the_host_network`, `test_it_is_on_exactly_one_internal_network_and_only_the_worker_shares_it` |
| CPU, memory, swap and process caps; not root; read-only root; weights read-only | decision 0032 (gate 1) | `test_the_caps_of_gate_one_are_set_and_swap_equals_memory`, `test_it_is_hardened`, `test_the_weights_are_mounted_read_only` |
| No web page, no slots, no metrics, no login flag; context 32,768, one request, threads follow the cap; the server's own memory prompt cache is off (`--cache-ram 0`, because its default is as big as the cap and the kernel killed the server for memory on 21 December) | decision 0032 | `test_the_server_has_no_web_page_slots_or_metrics_and_no_login_flag`, `test_the_context_parallelism_and_threads_follow_decision_0032`, `test_the_servers_memory_prompt_cache_is_off` |
| Built from the pinned commit, which is checked; server only, no web app, no model, not root | decision 0032; C-11 | `test_the_image_is_built_from_the_pinned_commit_and_checks_it`, `test_the_image_builds_only_the_server_has_no_model_and_is_not_root`, `test_the_health_check_uses_bash_and_the_image_installs_it` |
| The worker is on the model network and passes `MODEL_PROVIDER`, `MODEL_NAME`, `MODEL_LOCAL_URL`, `MODEL_TIMEOUT_S` (empty unless set) | decision 0032 | `test_the_worker_is_on_the_model_network_and_passes_the_model_settings` |
| Both weight files kept only with the right size and SHA-256; a bad download is deleted; a good file is not fetched again; pinned revision and publisher address | decision 0032 | `test_the_two_weight_files_and_their_checks_are_those_of_the_decision`, `test_a_wrong_size_is_refused_before_hashing`, `test_a_wrong_hash_is_refused`, `test_a_bad_download_is_deleted_not_kept`, `test_a_good_download_is_kept_and_an_existing_good_file_is_not_fetched_again`, `test_the_download_address_is_the_publishers_repository_at_the_pinned_revision` |
| `fetch_weights.py` takes `--config FILE` (YAML keys `folder`, `dry-run`, `check`); the command line wins; an unknown key, a wrong type, a repeated key, a missing or unreadable file, no folder, or `--dry-run` with `--check` is exit 2 and changes nothing; a folder that is a file is exit 2 | OPS-05, decision 0020 | `test_the_folder_and_the_mode_can_come_from_a_config_file`, `test_the_command_line_wins_over_the_config_file`, `test_a_bad_config_is_exit_2_and_changes_nothing`, `test_a_missing_config_file_is_exit_2`, `test_no_folder_from_either_source_is_exit_2`, `test_dry_run_and_check_together_are_refused_from_any_source`, `test_a_folder_that_is_a_file_is_exit_2_not_a_traceback` |

## Local speech transport (FR-M-02, FR-V-04; decision 0031)

`libs/model_interface/speech_transport.py` sends the audio to the lab whisper.cpp server (`POST /inference`, `verbose_json`) and returns
the B5.4 transcript. Every test uses a fake HTTP server on 127.0.0.1. **Checked against the real lab server on 19 December 2026**
(decision 0031, gate 2 results): a 17.6 s speech clip, the answer shape and the time unit (seconds) are as the
parser expects. **NOT VERIFIED:** a long real recording and the accuracy of the words.

| Rule | Source | Test(s) |
|---|---|---|
| A good answer becomes a valid B5 transcript; words lose the engine's leading space; empty transcript allowed; duration falls back to the last segment end | PRD B5.4 | `libs/model_interface/tests/test_speech_local_transport.py`: `test_a_good_answer_becomes_a_valid_transcript`, `test_an_empty_transcript_is_allowed`, `test_the_duration_falls_back_to_the_last_segment_end` |
| One `POST /inference` upload with `verbose_json`, language and word times; neutral file name; every byte arrives | decision 0031 | `test_the_request_is_the_inference_upload_with_a_neutral_file_name` |
| `SPEECH_TIMEOUT_S` is a total deadline, apart from socket timeouts | decision 0031 (peer review of 464) | `test_the_total_deadline_is_enforced_even_though_the_socket_is_alive` |
| Typed errors, no fallback, no retry, nothing from the server or the path in a message or log | PRD B5.2, B5.3 | `test_a_service_that_is_not_running_is_unavailable`, `test_an_http_error_is_unavailable_and_shows_nothing_the_server_said`, `test_an_answer_that_is_not_the_expected_shape_is_invalid_output`, `test_a_failure_is_logged_without_text_and_raised_with_no_retry` |
| Bad or missing settings are refused before anything is sent | PRD B5.2 | `test_a_bad_address_is_a_config_error`, `test_a_bad_time_limit_is_a_config_error`, `test_the_settings_come_from_the_environment_with_defaults`, `test_a_missing_or_bad_setting_is_a_config_error_and_names_the_variable`, `test_speech_provider_local_builds_the_real_transport_from_the_environment`, `test_speech_provider_local_without_its_settings_refuses_before_sending` |

## Shared course rule library (`libs/course_rules`), Release 2

Supports FR-S-03, which is **not implemented**: Course Studio does not call the library yet. The CK rules and the
package model builder moved here from `modules/checker` with no change in behaviour (design item 10); their tests
stay in `modules/checker/tests`.

| Check | Source | Tests (in `libs/course_rules/tests/test_public_api.py`) |
|---|---|---|
| `run_rules(model, reference=None, protected_idnumbers=())` is offered on a B2 model | Studio design item 10; FR-C-03 | `test_run_rules_has_the_interface_of_design_item_10`, `test_a_contract_example_has_no_finding` |
| A planted error is found from the package folder | FR-C-01, FR-C-03, B8.3 | `test_a_planted_error_is_found_from_the_package` |
| The library loads nothing from the checker | CLAUDE.md §4; Studio module rule 5 | `test_importing_the_library_loads_nothing_from_the_checker` |

Demo step: `pytest libs/course_rules`. Bloom level: Apply.

## Grading: the draft job, part 1: drafting a version (`modules/grading/grading/jobs/draft_job.py`), Release 4

Tests in `modules/grading/tests/test_draft_job_postgres.py` (PostgreSQL 16, `libs/model_interface`'s fake provider with
scripted answers, the real `PostgresCallLogger`; skipped without `TEST_DATABASE_URL`) and
`modules/grading/tests/test_draft_task.py`. Design §4.3d, §5.3, §9.5, §13 row 20. Deliberate breaks (criteria with
missing check results sent, a stale version drafted, a cut excerpt not flagged, invalid output retried, the draft set
not given its call's id, the lease not checked before storing, another version's check run accepted, a version in review drafted) each failed a test. Does not complete FR-G-03: queuing the draft and the `draft` worker command
come in part 2; the real model transport (Q19) and the sandboxed checks are not built, so criteria with those checks
stay `checks_not_run`.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-03, design §4.3d: one model call per version with identity-free input; every criterion decided in code; the call logged to `shared.model_calls` and its id kept | `test_a_version_is_drafted_with_one_call_and_each_criterion_decided`, `test_a_failed_check_is_flagged_for_the_mentor` | — | Apply |
| Design §9.5, module rule 4: no score without evidence; a criterion whose checks have not run, or a judgement criterion with nothing to judge, is left out and stored `unavailable`; a cut excerpt and a judgement-only criterion are flagged | `test_a_version_is_drafted_with_one_call_and_each_criterion_decided`, `test_a_judgement_criterion_with_nothing_to_judge_is_not_sent`, `test_a_cut_excerpt_flags_the_criterion_that_used_it`, `test_nothing_draftable_makes_no_call_and_says_why` | — | Analyse |
| FR-M-01 (one retry, then a clear error), design §5.3: invalid output is an unavailable draft, a provider that is down retries the job, a stale version is never drafted, a draft is made once | `test_invalid_output_after_the_retry_is_an_unavailable_draft_not_a_retry`, `test_a_provider_that_is_down_tries_the_job_again_and_stores_nothing`, `test_a_stale_version_is_never_drafted`, `test_a_second_run_of_the_same_draft_makes_no_second_call` | — | Apply |
| PRD B5.3, review of #482: the draft set names the `shared.model_calls` row of its own call (`Result.call_id`), never the shared logger's; a value the module cannot read keeps the call's id; after the library's retry fails there is none | `test_a_version_is_drafted_with_one_call_and_each_criterion_decided`, `test_invalid_output_after_the_retry_is_an_unavailable_draft_not_a_retry`, `test_run_grade_draft_makes_one_call_and_validates_in_code`, `test_unreadable_model_output_does_not_expose_model_data` | — | Apply |
| Design §5.3: the runner's handler fails a job with a bad payload before connecting, and drafts the version on a connection of its own that it closes | `test_the_handler_fails_a_job_with_a_bad_payload_before_connecting`, `test_the_handler_drafts_the_version_on_its_own_connection` | — | Apply |
| Design §5.3, review of #485: a job that lost its lease (the keeper's event or the database's lease) makes no call and stores nothing; only a `fetched` or `checked` version is drafted, and one made stale during the call is not stored; a check run of another version fails the job and its results are never sent; the time limit covers the library's two attempts | `test_a_job_that_lost_its_lease_before_the_call_makes_none`, `test_a_lease_lost_during_the_call_stores_nothing`, `test_the_handler_of_a_job_without_its_lease_makes_no_call`, `test_only_a_fetched_or_checked_version_is_drafted`, `test_a_checked_version_is_drafted`, `test_a_version_made_stale_during_the_call_is_not_stored`, `test_a_check_run_of_another_version_is_refused_and_never_sent`, `test_the_draft_time_limit_covers_the_librarys_two_attempts` | — | Apply |

## Video: retention on a timer (FR-V-15 (part), OPS-01), Release 3

`python -m video.retention --watch --apply` and the Compose service `video-retention` (profile `retention`, off by default).
**Verified on the lab host in part (21 Dec 2026):** with `RETENTION_INTERVAL_HOURS=1` the service ran 88 minutes without a restart and made two passes (at start and after the hour), both "Nothing is due.". **Not verified:** a pass that deletes something (the lab store held only made-up lessons, none due) and the default 24-hour interval. **Not built:** emptying the `.trash/replaced/`, `.trash/superseded/` and per-lesson trash
folders: nothing records when a file was put there and `MediaStore` has no listing with ages, so "older than N days" needs a
decision on how to record the date (for example a dated folder name) before code.

| Rule | PRD | Test(s) in `modules/video/tests/` |
|---|---|---|
| `--watch` applies at once and then every `RETENTION_INTERVAL_HOURS` (default 24), a new connection each pass | FR-V-15, OPS-01 | `retention/test_retention_watch.py::test_it_applies_at_once_and_then_every_interval`, `::test_the_interval_is_set_in_hours` |
| A bad interval is refused before anything opens | UI-05 | `::test_a_bad_interval_is_refused_before_anything_is_opened` |
| It only ever watches a plain `--apply`: no lessons, check, dry run or restore | FR-V-15 | `::test_it_only_ever_watches_a_plain_apply` |
| A wrong setting ends it once with 2; a later failed pass is reported (type only) and the watch goes on | OPS-05, C-06 | `::test_a_first_pass_that_cannot_run_ends_the_watch_with_2`, `::test_a_later_pass_that_fails_is_reported_and_the_watch_goes_on` |
| The service is off by default, runs the watch command, never `--lessons`, no port, same media folder, not root | OPS-01 | `test_video_compose_retention.py` (7 tests) |

## Model interface: the real local transport and `MODEL_TIMEOUT_S` (FR-V-05 (part), FR-M-01 (part), decision 0032)

`libs/model_interface/model_transport.py` (`LlamaServerTransport`) and `model_timeout_from_env` in `config.py`.
Tested against a fake HTTP server in `libs/model_interface/tests/test_model_local_transport.py`. **Verified on the lab (21 Dec 2026, made-up text):** chapters and summary calls through the transport to the real lab model, with `MODEL_TIMEOUT_S=3600`. **Not verified:** real recordings and transcripts; a lecture-sized prompt through the transport (a 30,000-token prompt was timed on the server itself, 39 minutes).

| Rule | PRD / decision | Test(s) |
|---|---|---|
| One POST to `/v1/chat/completions`: prompt as system message, inputs as user message, `temperature` 0, fixed `seed`, `max_tokens`, `stream` false, the schema as `response_format`, no key, no retry | B5.2, 0032 | `test_one_post_to_the_chat_endpoint_with_the_decided_fields` |
| A missing `usage` is `None`, never 0 | B5.1, record 0001 #1 | `test_a_reply_without_usage_has_none_for_the_counts_never_zero` |
| `MODEL_TIMEOUT_S` is the total time of the call, including a slow answer body | 0032 | `test_the_timeout_is_the_total_time_of_the_call`, `test_a_slow_body_after_quick_headers_still_runs_into_the_total_time`, `test_create_provider_builds_the_real_local_provider_with_the_setting` |
| A bad setting stops the start, naming the variable | UI-05 | `test_a_bad_setting_is_refused_with_its_name`, `test_a_bad_timeout_setting_stops_the_start_not_the_first_call` |
| Failures are `ProviderUnavailable` with no address, prompt or answer text; an over-large answer is not read | B5.3, C-06 | `test_an_http_error_is_unavailable_and_the_error_holds_no_text_or_address`, `test_an_answer_of_the_wrong_shape_is_unavailable`, `test_an_answer_over_the_size_limit_is_not_read` |

## Similarity tables (migration `0010_similarity`), FR-G-04 (foundation)

| Requirement | Test | Notes | Level |
|---|---|---|---|
| FR-G-04 (foundation), design §5.2, §3.1: a fingerprint is one per version, kind (`code`, `report`) and method version; one that could not be computed is `not_checked` and stores nothing | `test_a_fingerprint_is_one_per_method_and_empty_unless_ok`; live: `test_a_fingerprint_is_kept_once_per_version_kind_and_method`, `test_a_bad_fingerprint_is_refused_by_its_rule`, `test_a_version_that_could_not_be_fingerprinted_keeps_nothing` | Design §5.2 gains `created_at` (retention) | Apply |
| FR-G-04 (foundation), design §3.1: a flag is one ordered pair per kind and method, only at or above its threshold, with who acknowledged it and when | `test_a_flag_is_one_ordered_pair_that_reaches_its_threshold`; live: `test_a_flag_is_stored_once_per_pair_kind_and_method`, `test_a_pair_is_stored_smaller_id_first_and_never_with_itself`, `test_a_bad_flag_is_refused_by_its_rule`, `test_a_flag_records_who_acknowledged_it_and_when`, `test_a_flag_needs_versions_that_exist` | Design §5.2 gains `acknowledged_at`, `created_at` | Apply |

## Course Studio: validation of stored versions, queued for the worker (FR-S-03, part)

| Behaviour | Requirement | Test (`modules/studio/tests/test_studio_validation_sql.py`) |
|---|---|---|
| Every new version waits for validation; a save queues it again | FR-S-03, OPS-10 | `test_a_new_version_waits_for_validation`, `test_every_save_is_validated_again` |
| The worker runs the B1 rules and records errors per item, and the rules not run | FR-S-03, UI-05 | `test_the_worker_records_that_a_good_package_has_no_errors`, `test_errors_are_recorded_per_item` |
| A version that cannot be read fails with a sentence; a stopped worker is retried, then given up | OPS-10 | `test_a_stored_file_that_changed_fails_with_a_sentence`, `test_a_lease_that_ran_out_is_taken_again_then_given_up`, `test_a_worker_that_lost_the_version_records_nothing`, `test_a_validation_that_outlives_its_first_lease_is_not_taken_by_another_worker`, `test_a_finished_version_names_no_worker` |
| The log holds no package text | OPS-04 | `test_the_log_holds_no_text_of_the_package` |
| The checker's rules run on a package that passes B1; findings per item, and the rules not run | FR-S-03, FR-C-03 | `test_a_good_package_has_no_checker_finding_and_lists_what_was_not_checked`, `test_a_checker_finding_is_recorded_for_its_item`, `test_the_checker_rules_do_not_run_on_a_package_that_fails_b1` |

Demo step: save a package without its guide page's file, let the worker run, read `validation_result` of the version. Bloom level: Apply. **FR-S-03 is not complete:** no page shows the result.

| Behaviour | Requirement | Test (`modules/studio/tests/test_studio_validation_web.py`) |
|---|---|---|
| A mentor reads the state and result of the current version; another course, a learner or no session reads nothing | FR-S-03, FR-S-10, EXT-07 | `test_a_mentor_reads_the_result_of_the_current_version`, `test_a_version_still_waiting_has_no_result`, `test_nothing_is_read_for_someone_or_something_without_a_result`, `test_without_a_session_it_is_a_401`, `test_a_database_that_is_down_is_a_503` |
| A query that fails after the connection opened is `database_unavailable` (503); the error's text is not kept | FR-S-03, UI-05, OPS-04 | `test_a_failed_validation_query_is_database_unavailable` |

## Shared page server (`libs/page_server`), SEC-05

Video's page headers (`modules/video/video/pages.py`) moved into a shared library so Grading can serve its review
pages the same way without copying code; Video's file now only reads its settings (`MEDIA_BASE_URL`,
`VIDEO_FRAME_ANCESTORS`). Video's own page tests are unchanged and still pass. Tests in
`libs/page_server/tests/test_pages.py`. Three deliberate breaks (no nosniff, http allowed as a source, the page
cached) each failed a test. A fourth (the user-name check removed) did not: the origin pattern still refuses an
address with a user name or password, so that check and the pattern are two layers for the same rule.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| SEC-05: every page response carries nosniff, no-referrer and the module's Content-Security-Policy; the page is never cached, hashed files a year; no way out of the folder | `test_every_page_response_has_nosniff_the_policy_and_no_referrer`, `test_the_page_is_never_cached_and_hashed_files_are_cached_for_a_year`, `test_headers_do_not_open_a_way_out_of_the_folder` | — | Apply |
| SEC-05: the policy allows no inline script, plugins, other base or framing by default; only an https origin (path, query and fragment dropped; port 1 to 65535) becomes a media or framing source | `test_the_policy_allows_no_inline_script_no_plugins_no_other_base_and_no_framing`, `test_images_and_media_come_from_the_media_server_only_when_it_is_an_https_address`, `test_anything_but_a_plain_https_address_is_not_a_source`, `test_only_the_origin_of_an_address_reaches_the_header`, `test_a_port_from_1_to_65535_is_kept`, `test_framing_sites_are_https_origins_only` | — | Analyze |
| SEC-05 (Video, unchanged): Video's pages keep the same headers and settings | `modules/video/tests/test_video_pages.py`, `test_every_shared_library_the_module_imports_is_in_the_image` | — | Apply |

## FR-S-08: reverse import of a `.mbz` (`modules/studio/studio/reverse`), Release 2, library only

Demo step: build the B8.2 sample to a `.mbz`, run `import_mbz` on it and show the package files and an empty report; then add a quiz and a
protected item to the backup and show each named in the report. Bloom level: Analyse. `POST /api/imports` is in the section on the upload route below; the command
`studio import-mbz` is a later slice. **NOT VERIFIED** at the time: that a real Moodle 5.3 export reads the same way, and the round trip of module rule 8
(restore, back up, import, compare); the harness in the lab shows that. *Since:* the real-export read was checked by hand
on the lab on 19 and 21 December (`docs/releases/r2.md`, not accepted by the guide); the round trip is still not an automated check. Design item 14 (report and skip versus refuse an unsupported item) is still
open with the guide: this slice reports and skips, which is the design's proposal.

| What is checked | PRD | Test(s) |
|---|---|---|
| A built package comes back with the same sections, activities, points and unlock; only the section `idnumber` and the slug differ; it rebuilds and reads back the same | FR-S-08, module rule 8 (library part) | `test_a_built_package_comes_back_with_the_same_structure`, `test_the_imported_package_rebuilds_and_reads_back_the_same`, `test_the_slug_is_made_from_the_short_name_and_said_so`, `test_the_same_backup_gives_the_same_files_every_time` |
| Marking tables come back as Markdown tables that read the same; page HTML is kept and renders the same | FR-S-08, B1.3 | `test_marking_tables_come_back_as_markdown_tables_that_read_the_same`, `test_a_page_keeps_its_html_and_renders_the_same`, `test_a_table_the_markdown_reader_would_change_stays_html_and_is_reported`, `test_a_table_cell_with_a_bar_cannot_be_written_and_is_reported` |
| An unlock rule becomes `after` or `start_date`; one a package cannot say is quoted and the section is imported open, never guessed | FR-S-08, B1.2 | `test_a_start_date_comes_back_as_a_date_in_the_chosen_time_zone`, `test_a_start_time_that_is_not_midnight_says_the_time_of_day_is_dropped`, `test_an_unlock_rule_that_b1_cannot_say_is_reported_and_the_section_is_left_open`, `test_a_section_that_waits_for_a_left_out_item_is_reported` |
| Items of other kinds, web links, items without a usable or with a repeated idnumber, general-section items and empty sections are reported and left out | FR-S-08, design item 14 | `test_an_item_of_a_kind_studio_does_not_make_is_reported_and_left_out`, `test_a_web_link_is_reported_because_b1_has_no_place_for_its_address`, `test_an_item_without_an_idnumber_b1_accepts_is_reported`, `test_an_idnumber_used_twice_is_imported_once`, `test_items_in_the_general_section_are_reported`, `test_a_section_with_nothing_to_bring_in_is_reported_and_left_out` |
| Protected items (the two defaults and a site's own) are left out and named; the defaults match the schema's | PRD B1.4, rule 8 | `test_the_two_protected_items_are_left_out_and_named`, `test_an_idnumber_a_site_protects_is_left_out_too`, `test_the_protected_defaults_are_the_ones_the_schema_rejects` |
| Hidden items, files kept in Moodle, what the build cleaning removes, text that reads back differently, completion and grade differences are reported | FR-S-08, SEC-05 | `test_hidden_items_and_sections_are_reported`, `test_media_files_are_not_brought_in_and_the_page_says_so`, `test_what_the_build_cleaning_would_take_out_is_listed`, `test_text_that_does_not_read_back_the_same_is_reported`, `test_an_assignment_without_completion_on_submit_is_reported_because_b1_has_one_value`, `test_a_grade_that_is_not_a_whole_number_of_points_is_reported` |
| The result goes through the shared validator and the points-total rule; findings are `problem`s named by idnumber and `ok` is false | FR-S-08, B1.2 | `test_an_assignment_that_takes_no_submission_makes_the_package_invalid_and_says_so`, `test_an_assignment_without_a_marking_table_is_a_problem_of_the_package`, `test_a_table_whose_points_do_not_add_up_is_a_problem_of_the_package`, `test_the_course_total_is_read_from_the_gradebook` |
| Found on a real course (lab, 19 December): an empty restriction is no restriction, a non-breaking space is not a difference, the protected assignment's points are not in the total, an empty section says it is empty | FR-S-08, B1.2, B1.4 | `test_an_empty_restriction_is_no_restriction`, `test_non_breaking_spaces_do_not_count_as_a_difference`, `test_the_points_of_a_left_out_protected_assignment_are_not_part_of_the_total`, `test_a_section_that_was_empty_says_so` |
| An unknown time zone refuses before anything is read | FR-S-08 | `test_an_unknown_time_zone_refuses_before_anything_is_read` |
| Learner data in a backup is never read or copied | PRD A7 rule 4, SEC-01 | `test_learner_data_in_a_backup_is_never_read_or_copied` |
| An unsafe entry (dot-dot, absolute, backslash, link, device), a repeated entry, too many entries, too much unpacked (counted while reading), an oversized `.xml` refuse the whole backup | SEC-05 | `test_an_unsafe_member_name_refuses_the_whole_backup`, `test_a_link_or_special_member_refuses_the_whole_backup`, `test_the_same_member_twice_refuses_the_backup`, `test_more_entries_than_the_limit_refuses_the_backup`, `test_a_backup_that_unpacks_to_more_than_the_limit_is_refused_while_reading`, `test_one_xml_file_over_the_limit_refuses_the_backup` |
| A file that is not gzip or tar, a damaged or missing file, a missing or broken XML file, a course without a name or with nothing to bring in is refused naming the file | UI-05 | `test_a_file_that_is_not_gzip_is_refused_with_what_to_do`, `test_a_tar_that_is_not_compressed_is_refused`, `test_a_damaged_archive_is_refused`, `test_a_file_that_does_not_exist_or_is_a_folder_is_refused`, `test_a_backup_missing_a_file_it_needs_names_that_file`, `test_a_file_that_is_not_xml_is_named`, `test_a_course_without_a_name_is_refused`, `test_a_backup_with_no_sections_to_bring_in_is_refused` |
| The limits have stated defaults (200 MB, 5,000 entries) | OPS-05 | `test_the_limits_have_stated_defaults` |

Removing each safeguard makes a test fail: the entry checks (link and device, dot-dot, repeated entry), the entry, byte and `.xml` limits, protected and repeated
idnumbers, the empty-backup refusal, the one-condition-per-kind unlock rule, the validator run and the table read-back.

## Course Studio: studio record-restore (FR-S-09, design item 40)

| Behaviour | Requirement | Test (modules/studio/tests/test_studio_record_restore.py) |
|---|---|---|
| The harness's result is recorded once, with an audit entry | FR-S-09, OPS-06 | test_the_result_is_recorded_with_its_audit_entry, test_recording_the_same_result_again_changes_nothing |
| Only the build's own file; unknown or unbuilt builds refused | FR-S-09, module rule 1 | test_a_different_file_an_unknown_build_or_an_unbuilt_one_is_refused, test_a_report_that_is_not_the_harness_s_is_refused |
| Dry run, check, undo | OPS-05 | test_a_dry_run_and_a_check_write_nothing, test_another_outcome_is_refused_until_the_first_is_undone, test_without_the_file_or_the_database_it_cannot_run |

Demo step: record-restore the lab report of a downloaded build and show the build as passed. Bloom level: Apply.

## Similarity fingerprints (`grading/similarity/`), FR-G-04 (groundwork)

| Requirement | Test | Notes | Level |
|---|---|---|---|
| FR-G-04 (groundwork), design §3.1: report fingerprints by winnowing; case, spacing and punctuation do not count; the pair score is the larger containment ratio; hashes, paths and lines only, never text | `test_similarity_fingerprint.py` (`test_the_same_report_is_fully_contained_and_spacing_case_and_punctuation_do_not_count`, `test_a_shared_run_of_k_plus_window_minus_one_tokens_always_shares_a_mark`, `test_containment_is_the_larger_ratio_and_zero_for_an_empty_side`, `test_the_stored_form_round_trips_and_holds_no_text`) | Not called by a worker yet; the code-fingerprint library, the helper, the path to a flag and the calibration set (T34) have since merged | Apply |
| FR-G-04 (groundwork), design §3.1, §6.3: `GRADING_SIMILARITY_K`, `_WINDOW`, `_THRESHOLD_CODE`, `_THRESHOLD_REPORT` | `test_similarity_settings.py` | Defaults 7, 4, 0.30, 0.4: the code threshold is frozen at 0.30 (#660); the report threshold is not calibrated | Apply |
| FR-G-04, design §3.1: code fingerprints of a repository folder. Comments dropped; identifiers, strings and numbers become placeholders; keywords and operators kept; Python, JavaScript and TypeScript, HTML (with its script and style blocks), CSS and a plain-text fallback. Left out: `.git` and vendored or generated folders, lock files, binary and non-UTF-8 files, files over the size cap, links, and starter files by the SHA-256 of their bytes. A repository that cannot be fingerprinted is refused with a reason (shown as "not checked", never "no similarity"). Reads text only: nothing from the folder is run, imported or followed | `test_similarity_code_fingerprint.py` (`test_renamed_names_give_the_same_tokens`, `test_comments_and_blank_lines_do_not_count`, `test_strings_and_numbers_are_placeholders`, `test_a_copy_with_renamed_names_and_new_comments_matches`, `test_unrelated_programs_do_not_match_at_the_default_settings`, `test_reordered_functions_still_match_in_part`, `test_git_vendored_generated_and_lock_files_are_skipped`, `test_a_starter_file_is_left_out_by_the_hash_of_its_bytes`, `test_a_link_is_never_followed`, `test_no_usable_file_is_refused_not_an_empty_fingerprint`, `test_too_many_files_or_too_many_bytes_is_refused`, `test_marks_hold_hashes_relative_paths_and_lines_never_text`, `test_the_module_imports_only_the_standard_library_and_the_fingerprint_file`) | **Not run on any real repository.** Synthetic text only. The sandbox is not built, so nothing calls this on a submission yet; the helper program, the path to the database and the calibration set are later steps. The size caps (256 KiB a file, 2,000 files, 8 MiB in all) are proposed and untuned. `method_version` for code is `winnow1-k<k>-w<window>-code1`. Verified on a laptop, 28 Dec 2026: 47 tests passed; seven planted breaks (identifiers kept, comments kept, links followed, starter hash ignored, numbers kept, size cap ignored, absolute paths) each failed tests | Unit |

## Course Studio: importing a backup over the web (FR-S-08)

| Behaviour | Requirement | Test (`modules/studio/tests/test_studio_imports_web.py`) |
|---|---|---|
| A backup is queued for the launch course, under the name asked for; the request makes no package | FR-S-08, OPS-10 | `test_a_backup_is_queued_for_the_launch_course`, `test_a_slug_in_the_address_is_queued_with_the_backup` |
| The job is read while it waits, with its package and report once done, or why it failed | FR-S-08, UI-04, UI-05 | `test_a_waiting_import_is_read`, `test_a_finished_import_shows_its_package_and_report`, `test_a_failed_import_says_why` |
| Learners, a missing session, CSRF token or Origin, and another course's import are refused | FR-S-10, SEC-02, SEC-09, EXT-07 | `test_who_may_not_import`, `test_without_a_session_nothing_is_queued_or_read`, `test_an_import_of_another_course_is_refused` |
| An upload over the limit is refused; a bad name is refused before the body is read | SEC-05 | `test_an_upload_over_the_limit_is_refused`, `test_a_bad_slug_is_refused_before_the_body_is_read` |
| The log holds no text of the backup | OPS-04 | `test_the_log_holds_no_text_of_the_backup` |

Demo step: upload the `.mbz` of the B8.2 sample, watch it wait and finish, and read the report. Bloom level: Apply.
OPS-10: the backup is read by the worker; not verified with a real large course or a second host.

## Grading serves its review pages (`/app/`), SEC-05, UI-04

`grading.web` mounts the built pages (`GRADING_STATIC_DIR`) at `/app/` through `libs/page_server`, so they get
the same security headers as Video's. The route check (`unguarded_routes`) lets through only the page server
mounted at exactly `/app`; any other mount, or another app at `/app`, is still reported. A folder without
`index.html` stops the service at start, naming the setting. `.env.example`: `GRADING_STATIC_DIR` added and
`GRADING_APP_URL` now ends in `/grading/app/`. Design §6.1 route table: an `/app/` row. Tests in
`modules/grading/tests/test_web_pages.py`.

## Grading application role (design §5.3 Roles; the guide's decision of 20 Dec 2026), OPS-09

The guide's decision of 20 Dec 2026 ([comment 7877257782](https://github.com/narenccode/learnops/issues/112#issuecomment-7877257782)):
Grading prepares least-privilege grants for its database role, reviewed by a peer. `modules/grading/db/grading_app_role.sql`
(no password) and its undo `grading_app_role_undo.sql`. Two code changes so that no grant exists only for a lock or a
read: the fetch takes an advisory lock instead of `FOR UPDATE` on `assignment_key`, retention deletes without
`FOR UPDATE SKIP LOCKED`, and `worker draft --check` asks `has_table_privilege` instead of reading `shared.model_calls`.
No PRD requirement names database privileges; the rows below trace to design §5.3 and that decision.
README "Application role" (provision, check, undo: OPS-09), `.env.example` (`GRADING_DATABASE_URL` comment), design §5.3 Roles line.

| What | Requirement | Tests (`modules/grading/tests/`) |
|---|---|---|
| Every Grading migration table has its grant line or is named as not granted yet (the similarity tables, which no code uses yet); only three shared tables; USAGE only on the two schemas | design §5.3 | `test_grading_app_role_static.py`: `test_every_grading_table_has_a_grant_line_or_is_named_as_not_granted_yet`, `test_only_three_shared_tables_and_the_two_schemas_are_reached` |
| No TRUNCATE, REFERENCES, TRIGGER, CREATE, ALL; approval insert-only; DELETE only for retention; no password in either file; one transaction each | design §5.2, §5.3; A7 rule 3 | `test_nothing_forbidden_is_granted`, `test_the_role_can_log_in_and_nothing_more`, `test_no_password_or_connection_address_is_in_either_file`, `test_both_files_run_in_one_transaction_and_undo_takes_everything_away` |
| Applied on PostgreSQL 16, the catalogue holds exactly the reviewed table, column and schema privileges; running it again changes nothing | design §5.3 | `test_grading_app_role_postgres.py`: `test_the_catalogue_holds_exactly_the_reviewed_privileges`, `test_running_the_file_again_changes_nothing` |
| As the role: the queue (claim, heartbeat upsert, lease, retry, finish), a fetch with a resubmission, retention and the call logger work | design §5.3 | `test_the_queue_works_as_the_role`, `test_a_fetch_stores_and_marks_a_resubmission_stale_as_the_role`, `test_retention_deletes_and_empties_as_the_role`, `test_the_model_call_log_is_written_and_only_its_id_comes_back`, `test_the_updates_it_needs_are_allowed_column_by_column` |
| As the role, refused: TRUNCATE, deletes outside retention, updates of other columns, changing or deleting approvals, reading the call and audit logs, writing course links, locking `assignment_key`, DDL, creating roles | design §5.2, §5.3 | `test_the_role_is_refused` (25 statements) |
| A role that already exists is set back to login-only attributes; one that has a role membership in either direction or owns an object, a database or a tablespace stops the file, which changes nothing (vnaags' and Shraddha's reviews of #517) | design §5.3 | `test_an_existing_role_that_owns_a_database_stops_the_file`, `test_an_existing_role_with_more_attributes_is_set_back`, `test_an_existing_role_that_is_a_member_of_another_stops_the_file`, `test_an_existing_role_with_a_member_stops_the_file`, `test_an_existing_role_that_owns_a_table_stops_the_file`; static: `test_the_role_can_log_in_and_nothing_more` |
| `worker draft --check` says the INSERT on `shared.model_calls` is missing and exits 1, without reading the log | OPS-05, UI-05 | `test_the_draft_check_asks_for_the_insert_grant_without_reading_the_log` |

Removing a grant, granting DELETE on `approval` or SELECT on all of `shared.model_calls`, and putting the
row locks back in the fetch or retention, and removing the attribute reset, the membership check or the
ownership check each make a test fail.

## Grading smoke test (`modules/grading/grading/smoke`), FR-C-08 (Grading's side), design row 27, T42: part 2

The guide decided on 20 Dec 2026 (#112) that the harness calls one grading smoke-test command. Same result shape
as Video's smoke test. Tests in `modules/grading/tests/test_grading_smoke.py`, against a fake service; **not verified**
on the lab yet. Wiring it
into `checker integration` is the harness owner's change.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-C-08: one JSON line, `pass`/`fail`/`not run` with exit 0/1/2 | `test_the_result_is_one_compact_json_line_whose_status_follows_the_steps` | — | Apply |
| FR-C-08, T42: health, session, course, one fetch, the review list and (when switched on) a draft, in order; never a write to Moodle | `test_a_run_passes_each_step_in_order_and_never_writes`, `test_drafts_are_not_run_unless_switched_on`, `test_nothing_stored_is_not_run_not_a_failure` | — | Apply |
| FR-C-08: a failed step fails the test and the steps after it are `not run`; only the service's stable codes reach the result | `test_a_service_whose_database_is_down_fails_at_health`, `test_an_unreachable_service_fails_at_health`, `test_a_fetch_that_ends_badly_fails_with_only_its_stable_code`, `test_a_fetch_that_never_ends_fails_at_the_time_limit`, `test_a_fetch_that_cannot_be_queued_fails`, `test_a_refused_job_poll_fails_fetch_without_resetting_the_run`, `test_a_refused_submission_list_preserves_the_completed_fetch`, `test_a_refused_draft_check_preserves_fetch_and_submissions`, `test_drafts_that_are_all_unavailable_fail_and_none_in_time_fails`, `test_a_service_that_stops_answering_fails_the_step_it_was_in`, `test_a_server_error_on_the_course_fails_rather_than_being_refused` | — | Apply |
| FR-C-08, SEC-09: refusal during the initial session or course-access check is `not run` and queues nothing; after that, a refusal fails only the current step and retains earlier results; the change carries CSRF and Origin | `test_a_refused_session_or_course_is_not_run`, `test_a_refused_job_poll_fails_fetch_without_resetting_the_run`, `test_a_refused_submission_list_preserves_the_completed_fetch`, `test_a_refused_draft_check_preserves_fetch_and_submissions`, `test_the_session_goes_as_the_cookie_and_the_change_carries_csrf_and_origin` | — | Apply |
| CLI rule: `--check` and `--dry-run` run no step and exit 0; other arguments are refused and not repeated | `test_check_and_dry_run_run_no_step_and_exit_0`, `test_dry_run_names_the_draft_step_only_when_it_is_switched_on`, `test_other_arguments_are_refused_and_not_repeated` | — | Apply |
| SEC-02, UI-05: settings from the environment only, named and never repeated; https except loopback; the session and address never reach the output | `test_the_settings_and_their_defaults`, `test_a_missing_or_wrong_setting_is_not_run_named_and_never_repeated`, `test_plain_http_is_accepted_only_for_this_computer`, `test_the_session_and_address_never_reach_the_output` | — | Apply |

## Course Studio: the upload form (`modules/studio/frontend/src/pages/UploadForm.tsx`)

| Requirement | Test(s) (`pages/upload.test.tsx`) | Demo step | Bloom level |
|---|---|---|---|
| FR-S-02 (part): a mentor makes a package from a zip on the page | `the zip is sent under its name with the CSRF token and the new package opens` | Upload the B8.2 sample zip | Apply |
| UI-05: a refusal or a missing field says what to do | `a refusal shows what the server said and keeps the name`, `nothing is sent without a name and a file` | Upload the same name twice | Apply |

**Not verified:** against a running service, a real launch from Moodle, keyboard and screen reader use.

## Course Studio in Docker Compose (OPS-01)

| Requirement | Test(s) (`modules/studio/tests/test_studio_compose.py`) | Demo step | Bloom level |
|---|---|---|---|
| OPS-01 (part): web service and worker get the database and share one package folder | `test_web_and_worker_share_the_database_the_storage_folder_and_the_settings`, `test_each_service_gets_its_own_settings`, `test_the_image_makes_the_storage_folder_for_the_user_that_runs_it` | `docker compose up`, then build a package | Apply |
| SEC-02, C-06: no address is written into the file | `test_no_value_is_written_into_the_file_for_an_address` | Read `compose.yaml` | Apply |

Checked by hand, 20 December 2026: both images built and ran healthy against a temporary PostgreSQL 16; a package
stored by the web container was validated and built by the worker container (B8.2 sample, 9,809 bytes). **Not
verified:** an upload through HTTP with a gateway session, a second host, any server deployment.

## Similarity: report fingerprints at fetch (`modules/grading/grading/jobs/fetch_job.py`), FR-G-04 (part), Release 4

Tests in `modules/grading/tests/test_fetch_job_postgres.py` and `test_grading_retention_postgres.py` (PostgreSQL 16; skipped
without `TEST_DATABASE_URL`). Design §3.1 ("Report text" fingerprints by the fetch worker, in memory). Three deliberate breaks
(the excerpt fingerprinted instead of the full text, a too-short report stored as `ok`, fingerprints left out of retention) each
failed a test.

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-04, design §3.1: a new version's report is fingerprinted from its full text in memory; only hashes and line numbers are stored, never the text | `test_a_report_is_fingerprinted_from_its_full_text_and_only_hashes_are_stored`, `test_the_fingerprint_uses_the_whole_report_not_the_capped_excerpt` | — | Apply |
| Design §3.1 ("not checked", never "no similarity"): a report too short for one shingle is `not_checked`; no report stores nothing; a known version adds none | `test_a_report_too_short_for_one_shingle_is_not_checked`, `test_no_report_no_fingerprint_and_a_known_version_adds_none` | — | Apply |
| Design §3.1, §6.3: the method settings name the stored `method_version`; the worker reads them and a wrong one stops it at the start | `test_the_method_settings_name_the_stored_method_version`, `test_the_worker_reads_the_similarity_settings`, `test_a_wrong_similarity_setting_stops_the_worker_at_the_start` | — | Apply |
| PRD C3.5, data map: fingerprints older than `GRADING_RETENTION_DAYS` are deleted, audited, and counted by `--dry-run` | `test_old_similarity_fingerprints_are_deleted_and_fresh_ones_kept` | — | Apply |

## Course Studio: the builds screen (`modules/studio/frontend/src/pages/BuildsPage.tsx`)

| Requirement | Test(s) (`pages/builds.test.tsx`) | Demo step | Bloom level |
|---|---|---|---|
| FR-S-06 (part): a mentor asks for a `full` build from the page | `Build asks for a full build with the CSRF token and shows it waiting`, `a refused build request shows what the server said and keeps the history` | Package page, Open the builds, Build | Apply |
| FR-S-09 (part): every earlier version is listed and can be downloaded when the service allows it | `the history shows each version, what happened to it, and a link only when allowed`, `older builds are read a page at a time` | Download an earlier version | Apply |
| UI-04, UI-05: progress without reloading; a failure says what happened | `a waiting build is checked again until it finishes, and then no more`, `a history that cannot be read says so` | Watch a build finish | Apply |

**Not verified:** the screen against a running service and worker, a real launch from Moodle, keyboard and screen reader use.

## Resubmission after a review, end to end (`test_resubmission_postgres.py`), FR-G-08

Design §5.4, §13 row 24. The pieces of FR-G-08 were already tested one by one: the fetch marking older versions
stale, a stale version never drafted, approved or written, and approvals append-only. This test runs them as
one story on PostgreSQL 16 with the real fetch and the real decision function. The `fetch` job's module docstring
no longer lists stale marking and the follow-on jobs as "not yet". T26 (a resubmission while a job runs, on the
lab) is not run yet.

| Requirement | Test | Notes | Level |
|---|---|---|---|
| FR-G-08, design §5.4: a version is drafted and approved; after the learner resubmits, the next fetch keeps the earlier draft set, drafts and approval exactly as they were, marks that version stale, queues the new version's own draft, and a decision on the stale version is refused | `test_a_resubmission_keeps_the_earlier_review_and_drafts_the_new_version` | Making the fetch leave older versions as they are, or letting a decision through on a stale version, each makes it fail | Apply |

## Model comparison study (`grading/bench`, `python -m grading.bench`), FR-M-03

Design §11.2, §11.4, §12.5, row FR-M-03. Tests in `modules/grading/tests/test_model_bench.py`, against fakes
only. **FR-M-03 is not complete:** no real model has been run, the local transport and the hosted provider (Q19)
are not available, review time is not measured, and the rubric is not frozen. The report covers grading drafts
only (§12.5, option A, proposed and waiting for the guide).

| Requirement | Test | Notes | Level |
|---|---|---|---|
| FR-M-03, module rule 7: every B8.4 submission becomes a valid `GradeDraftInputV1` with its mentor reference; the check results are the expected outcomes, marked not run; chapters, summaries and practice are listed as not run | `test_every_b8_4_submission_becomes_a_valid_input_with_its_reference`, `test_check_results_are_the_expected_outcomes_and_say_the_check_was_not_run`, `test_expected_outcomes_that_do_not_match_the_table_are_refused` | Built by the draft job's `plan_draft` | Apply |
| FR-M-03, design §11.2 (Q44, Q45, Q48): bands, Wilson interval, wrong by score; partial drafts have no total; transport failures are reliability; cost not double counted, null cost apart | `test_bands_are_tenths_of_the_total_and_full_marks_are_in_the_top_band`, `test_wrong_by_score_is_one_point_on_small_criteria_and_a_quarter_on_larger`, `test_the_wilson_interval_matches_the_design_figures`, `test_failures_are_reliability_and_partial_drafts_have_no_total` | Provisional definitions | Apply |
| FR-M-03: invalid output is unavailable, a transport failure is counted, any other error stops the run | `test_an_item_is_drafted_with_its_cost_and_latency`, `test_invalid_output_and_transport_failures_are_counted_not_raised`, `test_any_other_error_stops_the_run` | — | Apply |
| FR-M-03, root rule 9: `--provider` must match `MODEL_PROVIDER`; `--dry-run` and `--check` call nothing and write nothing; an existing folder and, while the rubric is not frozen, the set's results folder are refused | `test_the_provider_flag_must_match_model_provider`, `test_dry_run_lists_the_calls_and_calls_and_writes_nothing`, `test_check_reports_a_missing_provider_and_database_and_calls_nothing`, `test_an_existing_folder_and_the_results_folder_are_refused` | Undo: delete the report folder | Apply |
| FR-M-03, PRD B5.3: a run goes through `run_grade_draft` and `model.run`, every call logged; the report is provisional, numbers only; `compare` needs the same prompt version | `test_a_run_through_model_run_logs_every_call`, `test_a_run_writes_a_provisional_report_of_numbers_only`, `test_compare_puts_runs_side_by_side_and_needs_the_same_prompts` | Fake provider, in-memory call log | Apply |

## A mentor's redraft (`web/redraft_route.py`), FR-G-03 (part), FR-G-05 (part)

Design §6.1 (route table), §6.4 (audit); PRD C3.5 (check retention), OPS-06. The allowed states, copying the
check results and not re-testing the demo link are owner's proposals, written in the module README. Tests in
`modules/grading/tests/test_web_redraft_route.py` (fakes), `test_web_redraft_route_postgres.py` and
`test_grading_app_role_postgres.py` (PostgreSQL 16; skipped unless `TEST_DATABASE_URL` names an empty
database). **Not here yet:** the button on the review page.

| Requirement | Test | Notes | Level |
|---|---|---|---|
| FR-G-03, FR-G-05, design §6.1: a redraft discards the shown draft set (history kept), copies its check results with their times, moves the version to `checked` and queues one draft for a new run | `test_a_redraft_discards_the_shown_set_copies_the_checks_and_queues_a_draft`, `test_a_version_without_a_draft_set_gets_a_new_run_and_a_draft` | Demo re-test only through a new fetch | Apply |
| FR-G-06, FR-G-08: no redraft once a write is queued or done, for a stale version, or twice before the new draft | `test_a_version_in_another_state_is_refused_and_nothing_changes`, `test_a_second_redraft_after_the_first_is_refused`, `test_a_refused_redraft_says_why` | | Apply |
| OPS-06, design §6.4: the redraft and its audit entry are saved together or not at all; ids only | `test_without_its_audit_entry_nothing_is_redrafted`, `test_the_audit_entry_holds_ids_only`, `test_a_redraft_is_accepted_and_names_its_job` | Undo (cancel the job) in the module README | Apply |
| SEC-02, SEC-09, UI-05: a bad id, a missing CSRF token, another site or another course is refused with a message; no database is a 503 | `test_a_version_id_that_cannot_exist_is_not_found`, `test_a_redraft_not_from_the_tools_page_is_refused`, `test_another_course_is_not_found_and_nothing_is_queued`, `test_another_courses_version_is_not_found`, `test_without_a_database_it_is_a_503`, `test_a_database_that_does_not_answer_is_a_503`, `test_the_route_has_both_checks` | | Apply |
| Design §5.3: the application role may set only a draft set's status and reason, never its version, prompt or rows | `test_the_catalogue_holds_exactly_the_reviewed_privileges`, `test_the_role_is_refused`, `test_the_updates_it_needs_are_allowed_column_by_column` | | Apply |
## Assignment confirmation, server side (`web/assignment_route.py`, migration `0011`), FR-G-01

Design §4.1, §5.2, §6.1, Q71 (the owner's proposal: the mentor confirms each match once). Tests in
`modules/grading/tests/test_web_assignment_route.py` (fakes) and `test_web_assignment_route_postgres.py`,
`test_grading_app_role_postgres.py` (PostgreSQL 16; skipped unless `TEST_DATABASE_URL` names an empty database).
**Data-model change at implementation:** `grading.course_assignment` is new, because the web service has no Moodle
settings and the page needs the course's assignments. **Not here yet:** the page that calls these routes, the
suggested match and the list of the course's B1 assignments from Studio's route.

| Requirement | Test | Notes | Level |
|---|---|---|---|
| FR-G-01, design §4.1: each fetch saves every assignment it saw, confirmed or not, and replaces the course's list; another course is untouched; a confirmation outlives its assignment leaving the list | `test_a_fetch_saves_every_assignment_it_saw_confirmed_or_not`, `test_the_next_fetch_replaces_the_list_and_keeps_the_confirmations`, `test_another_course_is_never_touched_or_listed`, `test_a_name_longer_than_moodles_field_is_cut_not_refused` | Course structure only | Apply |
| Design §5.3, review of #533: a fetch whose job lease ran out in the database (expired or taken by another worker) leaves the saved assignment list as it was; one that holds it replaces the list | `test_a_fetch_whose_lease_ran_out_in_the_database_keeps_the_saved_list`, `test_a_fetch_that_holds_its_lease_replaces_the_saved_list`, `test_a_fetch_that_lost_its_lease_keeps_the_saved_assignment_list` | Real fetch handler and PostgreSQL job row | Apply |
| FR-G-01, design §6.1, SEC-02: a mentor or administrator of the launched course lists its assignments with the confirmed match, never who confirmed it | `test_the_list_shows_each_assignment_and_its_confirmed_match`, `test_another_courses_list_is_not_found` | | Apply |
| FR-G-01, design §4.1, Q71, EXT-06: a confirmation is stored once with its audit entry; refused for an assignment the fetch has not seen, an assignment already confirmed, or a B1 idnumber already used in the course; nothing is stored without the audit entry | `test_a_confirmation_stores_the_pair_and_its_audit_entry`, `test_a_confirmation_is_made_once`, `test_one_b1_assignment_is_never_two_moodle_assignments`, `test_an_assignment_the_fetch_has_not_seen_is_not_found`, `test_without_its_audit_entry_nothing_is_confirmed`, `test_a_refused_confirmation_says_why` | Undo in the module README (an administrator) | Apply |
| FR-G-01, PRD B1 identifier, SEC-09, UI-05: the idnumber has the contracts' identifier form; a bad body, cmid, missing CSRF token or another site is refused with a message and nothing is stored; no database is a 503 | `test_the_idnumber_form_is_the_contracts_identifier`, `test_a_bad_idnumber_is_refused_and_not_repeated`, `test_a_body_that_is_not_json_is_refused`, `test_a_cmid_that_cannot_exist_is_not_found`, `test_a_confirmation_not_from_the_tools_page_is_refused`, `test_without_a_database_both_routes_are_a_503`, `test_a_database_that_does_not_answer_is_a_503`, `test_both_routes_have_their_checks` | | Apply |
| FR-G-01, design §5.3: the application role saves the list and adds a confirmation, and cannot change or delete a confirmation | `test_a_fetch_saves_the_list_and_a_mentor_confirms_as_the_role`, `test_the_role_is_refused`, `test_nothing_forbidden_is_granted` | | Apply |

## Similarity worker (`modules/grading/grading/jobs/similarity_job.py`), FR-G-04 (part), Release 4

Tests in `modules/grading/tests/test_similarity_job_postgres.py`, `test_similarity_settings.py`, `test_fetch_job_postgres.py` and
`test_grading_retention_postgres.py` (PostgreSQL 16; skipped without `TEST_DATABASE_URL`). Design §3.1, §5.3; the cohort scope
(Q68) and the 200 limit (Q49) were decided by the guide on 20 Dec 2026. Code similarity waits for the sandbox (FR-G-02).

| Requirement | Test(s) | Demo step | Bloom level |
|---|---|---|---|
| FR-G-04, design §3.1: a pair at or above its kind's threshold is flagged once, the smaller id first; the score is the larger containment ratio; an unrelated pair is not flagged | `test_a_similar_pair_is_flagged_once_smaller_id_first_and_an_unrelated_one_is_not`, `test_the_score_is_the_larger_containment_ratio`, `test_each_kind_uses_its_own_threshold` | — | Apply |
| Q68: only each learner's current version of the same site, course and assignment is compared | `test_only_each_learners_current_version_of_this_assignment_is_compared` | — | Apply |
| Design §3.1 ("not checked", never "no similarity"): a `not_checked` fingerprint, or one of another method, is left out | `test_a_not_checked_or_other_method_fingerprint_is_left_out` | — | Apply |
| Design §3.1: a later run keeps a flag and the mentor's acknowledgement | `test_a_second_run_keeps_the_flag_and_the_mentors_acknowledgement` | — | Apply |
| Q49: a cohort above `GRADING_SIMILARITY_MAX_COHORT` is refused (`cohort_too_large`); the limit is read and checked | `test_a_cohort_above_the_limit_is_refused_and_nothing_is_stored`, `test_the_defaults`, `test_each_setting_is_read`, `test_a_bad_whole_number_is_refused_with_its_name`, `test_a_bad_cohort_limit_stops_the_worker_at_the_start` | — | Apply |
| Design §5.3: a job that lost its lease stores nothing | `test_a_job_that_lost_its_lease_stores_nothing`, `test_the_handler_of_a_job_without_its_lease_stores_nothing` | — | Apply |
| Design §5.3 key: one job per assignment, method and run; the fetch worker queues it for a new version and not for a refetch | `test_one_job_is_queued_per_assignment_method_and_run`, `test_a_new_version_queues_its_cohorts_similarity_once_and_a_refetch_none` | — | Apply |
| OPS-10, CLI rule: the worker runs from the queue on its own connection; `--check` and `--dry-run` | `test_the_handler_compares_on_its_own_connection_and_closes_it`, `test_the_handler_fails_a_bad_payload_before_connecting`, `test_check_reports_the_method_and_the_limit_and_reaches_no_moodle`, `test_dry_run_counts_the_similarity_jobs_and_claims_none` | — | Apply |
| PRD C3.5, data map: flags older than `GRADING_RETENTION_DAYS` are deleted and audited | `test_old_similarity_flags_are_deleted_and_fresh_ones_kept` | — | Apply |
## Course Studio: `--config` for the commands (OPS-05)

| Requirement | Test | Demo step | Bloom |
|---|---|---|---|
| OPS-05: `studio validate`, `studio build` and `studio record-restore` read `--config <file>`, keys are the option names, a flag beats the file, a bad file exits 2 (decision 0020) | `test_studio_cli.py`: the `config` cases | Run `studio validate <package> --config studio.yaml` with `check: true` in the file | Apply |

## Course Studio: screen fixes from the browser check of 20 December (UI-02, UI-03, UI-05)

| Requirement | Test | Demo step | Bloom |
|---|---|---|---|
| UI-03: every page has its own tab title | `titles.test.tsx` | Open the builds page and read the browser tab | Apply |
| UI-05: the outline and preview say "Section N", the Moodle section number, so it is not read as the week number | `outline.test.tsx` | Open the outline of the B8.2 sample | Understand |
| UI-02: stand-alone links are at least 44 px high | not automated; measured in the built-in browser on the builds page (header and back links, 44 px) | Narrow the window and tap "Back to the package" | Apply |

## Course Studio: security headers of the pages (SEC-05)

| Requirement | Test | Demo step | Bloom |
|---|---|---|---|
| SEC-05: the pages at `/app/` carry a content security policy, `nosniff` and `no-referrer`, and the policy allows the preview frame's style | `test_the_pages_carry_security_headers_that_allow_the_preview_style`, `preview.test.tsx`; the frame's look was checked in the built-in browser | Open `/app/` and read the response headers | Understand |

## Grading: the review pages, part 1, the submissions list (`modules/grading/frontend`), Release 4

FR-G-05 in part (the list), PRD C3.4, UI-01 to UI-07, EXT-07. Tests run with vitest against the same fake service
`npm run dev` uses (`dev/fakeApi.ts`, made-up data). **Not served yet** by `grading.web`, and not run against the lab.

| What is checked | Requirement | Test(s) |
|---|---|---|
| The list shows the launch's course and 50 submissions a page, with learner id, assignment, draft total, attention and state | FR-G-05, C3.4 | `App.test.tsx`: `shows the course and the first 50 submissions, with their states` |
| An assignment idnumber with markup is printed as text, never as HTML | design §9.5, SEC-05 | `App.test.tsx`: `prints an assignment idnumber with markup as text` |
| Flagged and unavailable criteria, an unavailable draft and a missing total are marked | C3.4 | `App.test.tsx`: `marks what needs attention and a draft that is unavailable` |
| Pages link forward and back; the last page has no next link | C3.4 | `App.test.tsx`: `links the next page, and page 3 links back but not on`; `router.test.ts` |
| No submissions yet says what to do; an unknown state is shown by its name | UI-05 | `App.test.tsx`: `says what to do when there are no submissions yet`, `shows a state it does not know by its name` |
| A learner sees only the service's refusal and hint, no menu and no table | EXT-07, UI-05 | `App.test.tsx`: `shows a learner only the service's refusal` |
| A refusal keeps the service's code, message and hint; a 401, a proxy page or a network failure get the page's own sentence | UI-05 | `api.test.ts` |
| The page title and the no-JavaScript message come from the strings file | UI-07 | `htmlStrings.test.ts` |

Demo step: `npm run dev`, open the list, go to page 3, narrow the window to a phone and see each submission as a card;
`GRADING_FAKE_ROLE=learner npm run dev` shows the refusal. Checked by hand in a browser at 1366, 683 and 375 px: no
horizontal scrolling (UI-02). Bloom level: Apply.

## Grading: the review pages, part 2, the submission detail (`modules/grading/frontend`), Release 4

FR-G-05 in part (per-submission detail), PRD C3.4, design §6.1 and §9.5, UI-02, UI-05, UI-07. Tests run with vitest
against the fake service (`dev/fakeApi.ts`, made-up data). **Not served yet**, and the service does not return
`preview` yet (it comes with the review read routes).

| What is checked | Requirement | Test(s) |
|---|---|---|
| A list row links to its submission | FR-G-05 | `detail.test.tsx`: `is opened from the list` |
| Each criterion shows its draft score, status, flags, feedback and the mentor's decision; an undrafted one says so | FR-G-05, C3.4 | `detail.test.tsx`: `shows each criterion with its draft score, status, feedback and decision` |
| Learner text (quotes, check evidence) is printed as text, never as HTML, and marked as from the learner's work | design §9.5, SEC-05 | `detail.test.tsx`: `prints learner text as text, marked as from the learner's work` |
| Each check shows its result; only learner evidence is marked | design §9.5 | `detail.test.tsx`: `shows each check with its result, and marks only learner evidence` |
| The exact total and text the write would send are shown; before every criterion is scored the page says so; LearnOps never releases a grade | design §6.1, §9.5, C-09 | `detail.test.tsx`: `shows the exact total and text the write would send`, `explains that nothing is written until every criterion is scored` |
| Another course's submission shows the service's refusal and what to do | SEC-02, UI-05 | `detail.test.tsx`: `shows the service's refusal for a submission of another course` |
| The detail address takes only a uuid | design §6.1 | `router.test.ts`: `the detail address` |

Demo step: `npm run dev`, open the list, open Moodle user 9002 (every criterion scored: the preview shows the total and
text) and Moodle user 9001 (one criterion not drafted: no preview yet). Checked by hand in a browser at 1366, 683 and
375 px: no horizontal scrolling, one card per criterion on the phone (UI-02). Bloom level: Apply.

## Grading: the review pages, part 3, decisions (`modules/grading/frontend`), Release 4

FR-G-05 in part (approve, edit, reject per criterion), FR-G-07 in part (approve all, approve unchanged), design §6.1,
SEC-09, UI-03, UI-05, UI-07. Tests run with vitest against the fake service (`dev/fakeApi.ts`, made-up data, decisions
kept in memory). **Not served yet**; the service does not yet return `csrf_token` from `/api/session`, and the
per-criterion routes of design §6.1 are not built (approve-all and approve-unchanged are, on the review branch).

| What is checked | Requirement | Test(s) |
|---|---|---|
| Approve sends the CSRF token and `based_on_event_id` (none at first), and the page shows the recorded decision | FR-G-05, SEC-09 | `decide.test.tsx`: `approves with the CSRF token and the decision it replaces, then shows it` |
| Deciding again names the earlier decision | design §6.1 | `decide.test.tsx`: `names the earlier decision when deciding again` |
| A criterion with no draft score cannot be approved as drafted | FR-G-05 | `decide.test.tsx`: `cannot approve a criterion with no draft score` |
| Edit sends score and feedback; the preview follows the decision | FR-G-05, design §9.5 | `decide.test.tsx`: `edits the score and feedback, and the preview follows` |
| The edit is checked before sending; each field names its problem (aria-invalid, aria-describedby) | UI-03, UI-05 | `decide.test.tsx`: `checks the edit before sending, naming each field's problem` |
| On a 409 the typed text stays and the message says how to continue | design §6.1, UI-05 | `decide.test.tsx`: `keeps the typed text when the service refuses, and says why` |
| Focus moves into the edit form and back to Edit when it closes | UI-07 | `decide.test.tsx`: `moves focus into the form, and back to Edit when it closes` |
| No decisions past review | design §5.4 | `decide.test.tsx`: `offers no decisions once the submission is past review` |
| Without a CSRF token the page says it cannot save and sends nothing | SEC-09, UI-05 | `decide.test.tsx`: `says so when the session has no CSRF token, and sends nothing` |
| Approve all is offered only for a clean submission and names the draft set shown | FR-G-07 | `decide.test.tsx`: `is offered only when every draft is ready and nothing is decided`, `names the draft set shown and approves every criterion` |
| Approve unchanged asks first; cancel sends nothing and returns focus; the answer says how many are left; the list shows the new states | FR-G-07, UI-07 | `decide.test.tsx`: `asks first, and cancelling sends nothing`, `approves the clean submissions and says how many are left` |

Demo step: `npm run dev`; open Moodle user 9001, edit "Design choices explained" by keyboard (the preview shows the new
total); open Moodle user 9004 and approve all; on the list, approve unchanged drafts. Checked by hand in a browser at
1366, 683 and 375 px with the edit form and the confirmation open: no horizontal scrolling, 44 px buttons (UI-02).
Bloom level: Apply.

## Course Studio: the page that shows the validation of a version (FR-S-03)

| Requirement | Test (`modules/studio/frontend/src/pages/validation.test.tsx`) | Demo step | Bloom |
|---|---|---|---|
| FR-S-03 (part): the package page shows errors and findings by activity, and what was not checked; it asks again while the check waits | `a clean result says so`, `errors and findings are listed under their item with what to do`, `what was not checked is listed, so a clean result is not read as a full check`, `a waiting validation is asked for again until it is done` | Upload the B8.3 `missing-body` package and open it | Apply |
| FR-S-03 (part): a problem that names a page, assignment or label links to its edit form; others get no link; the problems stay listed if the outline cannot be read | `a problem in an activity with text links to its edit form`, `a week, or an activity without text to edit, gets no link`, `the problems are still listed when the outline cannot be read`, `the outline is not asked for when no problem names an item` | Upload the B8.3 `missing-body` package, open it and follow the Edit link | Apply |
| UI-05: a failed check and a refusal say what happened | `a validation that could not run says why`, `a refusal shows the service's words` | Stop the database and open a package | Understand |

## Course Studio: the page that imports a Moodle backup (FR-S-08)

| Requirement | Test (`modules/studio/frontend/src/pages/import.test.tsx`) | Demo step | Bloom |
|---|---|---|---|
| FR-S-08 (part): a `.mbz` is uploaded with the CSRF token, the report is shown with a link to the package, a name is optional, the list is read again | `the backup is sent with the CSRF token and the report is shown with a link`, `a name, when given, is sent as the slug`, `the list above is read again, and the report stays` | On the package list, import a `.mbz` of the B8.2 sample | Apply |
| UI-05: a refused upload or a failed import shows the server's message and keeps the name; nothing is sent without a file | `a failed import says why and keeps the name`, `a refused upload shows what the server said`, `nothing is sent without a file` | Import a second time under the same name |
| UI-04: the page shows that it waits, reads the job again until it ends, and stops after five failed readings | `a waiting import is read again until it is done, and then no more`, `a reading that fails is tried again, and after five the page says so` | Import with the worker stopped, then start it |

## Course Studio: studio import-mbz (FR-S-11, FR-S-08)

| Behaviour | Requirement | Test (modules/studio/tests/test_studio_cli_import.py) |
|---|---|---|
| Writes the package into a new folder, and it validates | FR-S-11, FR-S-08 | test_it_writes_the_package_into_a_new_folder |
| --dry-run and --check write nothing | OPS-05 | test_a_dry_run_and_a_check_write_nothing |
| Every item left out is printed; problems exit 1 | FR-S-08, OPS-05 | test_every_item_left_out_is_printed, test_problems_exit_1_and_the_package_is_still_written |
| An existing folder is never written into; a broken file writes nothing | UI-05 | test_an_existing_folder_is_never_written_into, test_a_missing_or_broken_file_exits_2_and_writes_nothing |

Demo step: python -m studio import-mbz (the B8.2 .mbz) --dry-run. Bloom level: Apply. --config is not offered, so OPS-05 is not met.

## Where a flagged pair matches (`web/matches_route.py`), FR-G-04 (part)

Tests in `modules/grading/tests/test_web_matches_route.py` (fakes), `test_web_matches_route_postgres.py`, one
test in `test_grading_app_role_postgres.py` (as the application role, which already has `SELECT` on both tables),
and `frontend/src/pages/similarity.test.tsx`. Design §3.1 says the review view shows "matched files and line
ranges"; this is that part. **Synthetic only:** no real submission has a code fingerprint yet (the sandbox is not
built), so it has been seen on made-up fingerprints and the front end's fake service, never on the lab. The route
is in the design's route table (§6.1) since this pull request: the guide agreed on 29 December 2026
([#112, item 1 of 8169335074](https://github.com/narenccode/learnops/issues/112#issuecomment-8169335074)), to be reviewed as a normal design change.

| Requirement | Tests |
|---|---|
| The route is a row of design §6.1 with the same course check as the other routes (guide, 29 Dec 2026) | `docs/design/grading.md` §6.1, `test_a_flag_of_another_course_is_not_found`, `test_another_courses_flag_is_not_found` |
| The answer is paths and line ranges for each side, the course comes from the link, and it is never cached | `test_the_answer_has_paths_and_line_ranges_for_each_side_and_nothing_else`, `test_the_files_and_lines_of_each_side_come_from_the_stored_fingerprints` |
| Each side gets its own lines of the shared hashes, not the other side's | `test_each_side_gets_its_own_lines_of_the_shared_hashes` |
| A gone, damaged or not-checked fingerprint is "not available", never "no match"; nothing shared is an empty list | `test_a_flag_whose_fingerprints_are_gone_is_not_available_never_no_match`, `test_a_missing_or_damaged_fingerprint_is_not_available`, `test_a_side_with_no_fingerprint_row_is_not_available_never_no_match`, `test_a_not_checked_row_on_either_side_is_not_available_too`, `test_nothing_shared_is_an_empty_list_on_each_side_not_unavailable` |
| Only the flag's own kind and method version are read, on both sides | `test_a_fingerprint_of_another_method_on_either_side_is_not_read`, `test_a_report_flag_reads_the_report_fingerprints_not_the_code_ones` |
| The answer is cut (20 files, 20 ranges, 200 characters of a path) and says so; exactly the limit is not cut | `test_files_are_capped_and_the_answer_says_so`, `test_ranges_per_file_are_capped_and_the_answer_says_so`, `test_exactly_the_caps_is_not_truncated`, `test_a_long_path_is_cut_and_the_answer_says_so` |
| No hash and no text in the answer | `test_the_answer_never_carries_a_hash`, `test_the_files_and_lines_of_each_side_come_from_the_stored_fingerprints` |
| SEC-02: course access; another course's flag is 404; a bad id is 404 without asking the store; no database or a down one is 503 | `test_a_flag_of_another_course_is_not_found`, `test_another_courses_flag_is_not_found`, `test_a_flag_id_that_cannot_exist_is_not_found_and_the_store_is_not_asked`, `test_another_course_in_the_url_is_refused_before_the_store`, `test_without_a_database_it_is_a_503`, `test_a_database_that_does_not_answer_is_a_503`, `test_the_route_has_both_checks_and_changes_nothing` |
| It reads only: the route's own connection cannot write | `test_the_routes_own_connection_cannot_write` |
| The web application's database role can run it | `test_a_mentor_reads_the_matched_lines_as_the_role` |
| The page loads nothing until asked, lists files and ranges for each side, names the report as "Report text", says "cannot be shown" (not "nothing matches") for a gone fingerprint, hides again, and shows the service's message when refused | the "where a flagged pair matches" tests in `similarity.test.tsx` |

**Verified on a laptop, 28 Dec 2026, PostgreSQL 16 in a throwaway container (Node 20, the project asks for 22 or newer):**
35 new Python tests and 5 new front-end tests passed; the neighbouring files (app role 51, flag route 5, review
route 27) and the whole front-end suite (89) passed; typecheck, ESLint and Prettier are clean; thirteen planted
breaks (the course check, each of the three caps, sides swapped, unavailable shown as empty, the method not
checked on either side, a writable connection, no `no-store`, a gone fingerprint shown as none, loading at once,
the report shown by path) each failed tests. One more (reading `not_checked` rows) is equivalent: such a row
holds `{}`, which the parser already refuses.

## Similarity flags in the review view, and their acknowledgement (`web/flag_route.py`), FR-G-04 (part)

Design §3.1, §6.1, §6.4; PRD C3.11 (flags only, never a decision). Tests in
`modules/grading/tests/test_web_flag_route.py` (fakes), `test_web_flag_route_postgres.py`,
`test_web_review_route_postgres.py` and `test_grading_app_role_postgres.py` (PostgreSQL 16; skipped unless
`TEST_DATABASE_URL` names an empty database). **Not here yet:** the matched files and line ranges of a flag.
Its page: see "the review pages, part 4" below.

| Requirement | Test | Notes | Level |
|---|---|---|---|
| FR-G-04, design §3.1, PRD C3.4: both versions of a pair show the flag, with the other learner and score, and count it in the list until a mentor acknowledges it; who acknowledged is never returned | `test_both_learners_see_the_flag_until_a_mentor_acknowledges_it`, `test_the_list_shows_current_versions_with_their_draft_summary` | | Apply |
| FR-G-04, design §6.1, §6.4, OPS-06: an acknowledgement is recorded once with its audit entry, or not at all; another course's flag is 404 | `test_a_flag_is_acknowledged_once`, `test_another_courses_flag_is_not_found`, `test_without_its_audit_entry_nothing_is_acknowledged`, `test_a_refused_acknowledgement_says_why`, `test_an_acknowledgement_says_which_flag_and_when`, `test_the_audit_entry_holds_who_where_and_the_flag_only` | Undo in the module README (an administrator) | Apply |
| SEC-02, SEC-09, UI-05: a bad flag id, a missing CSRF token, another site or another course is refused with a message; no database is a 503 | `test_a_flag_id_that_cannot_exist_is_not_found`, `test_an_acknowledgement_not_from_the_tools_page_is_refused`, `test_another_course_is_not_found_and_nothing_is_acknowledged`, `test_without_a_database_it_is_a_503`, `test_a_database_that_does_not_answer_is_a_503`, `test_the_route_has_both_checks` | | Apply |
| Design §5.3: the application role may set only who and when on a flag, never its score or pair | `test_the_catalogue_holds_exactly_the_reviewed_privileges`, `test_the_role_is_refused`, `test_a_mentor_acknowledges_a_flag_as_the_role` | | Apply |

## Grading: the review pages, part 4, similarity flags (`modules/grading/frontend`), Release 4

FR-G-04 in part, FR-G-05 in part, FR-G-07 in part, design §6.1, PRD C3.11 (a flag is never a decision), SEC-09,
UI-05. Tests run with vitest against the fake service (`dev/fakeApi.ts`, made-up data). The `similar` bulk-approve
skip is shown once the service sends it.

| What is checked | Requirement | Test(s) |
|---|---|---|
| The list counts open flags under "Needs attention", not acknowledged ones | FR-G-04, C3.4 | `similarity.test.tsx`: `counts open flags under Needs attention, and not acknowledged ones` |
| A submission lists each flag with kind, score, threshold and a link to the other one, and says it is no plagiarism decision | FR-G-04, C3.11 | `similarity.test.tsx`: `lists each flag with its kind, score and the other submission, and says it is no decision` |
| Only an open flag has the button; acknowledging sends the CSRF token and changes nothing else | FR-G-04, SEC-09 | `similarity.test.tsx`: `offers the button only for a flag nobody has looked at`, `acknowledges with the CSRF token, then shows the flag as looked at` |
| A flag already acknowledged elsewhere shows the service's message | UI-05 | `similarity.test.tsx`: `shows the service's message when the flag was already acknowledged` |
| Bulk approval says how many were left for an open similarity flag | FR-G-07 | `decide.test.tsx`: `approves the clean submissions and says how many are left` |

## Grading: the review pages, part 5, assignment confirmation (`modules/grading/frontend`), Release 4

FR-G-01 in part (a mentor confirms once which B1 assignment each Moodle assignment is; guide, #186), design §4.1,
§6.1, SEC-09, UI-05. Tests run with vitest against the fake service (`dev/fakeApi.ts`, made-up data). The B1 id is
typed: the list of the course's B1 assignments comes from Studio, which has no route for it yet.

| What is checked | Requirement | Test(s) |
|---|---|---|
| The page is in the menu and lists each assignment with its status, maximum grade, criteria and confirmation | FR-G-01 | `assignments.test.tsx`: `is in the menu and lists each assignment with its status, grade and confirmation` |
| A badly formed id is refused on the page and nothing is sent | FR-G-01, B1.2 rule 6, UI-05 | `assignments.test.tsx`: `checks the id's form before asking, and sends nothing for a bad one` |
| Confirming asks first; cancelling sends nothing | FR-G-01 | `assignments.test.tsx`: `asks first, and cancelling sends nothing` |
| Confirming sends the id with the CSRF token and shows it confirmed | FR-G-01, SEC-09 | `assignments.test.tsx`: `confirms with the CSRF token, then shows the assignment as confirmed` |
| An id already given to another assignment shows the service's message | UI-05 | `assignments.test.tsx`: `shows the service's message when the id is already used by another assignment` |

## Grading: the review pages, part 6, the Retry button (`modules/grading/frontend`, `web/review_route.py`), Release 4

FR-G-06, PRD C3.8, design §6.1, §10.1, SEC-09, UI-05. The submission detail gains `write` (the latest write
attempt and whether it can be retried); the page shows it and the button, which posts the retry route of "the
write retry". Vitest runs against the fake service (made-up data); PostgreSQL 16 tests (skipped without
`TEST_DATABASE_URL`) cover the field. A deliberate break (the fake offering the button for a grade Moodle
already holds) failed a test. Not run in the lab. The page button for writing the grades (`POST /write`) was
not part of this change; it came later (see "The Submissions page: write the approved grades to Moodle").

| What is checked | Requirement | Test(s) |
|---|---|---|
| The detail shows the latest attempt, newest only, and null when none; `retryable` only for refused or unknown, not for a grade Moodle already holds, not when a retry is queued, written, mismatched or stale | FR-G-06, PRD C3.8 | `test_web_review_route_postgres.py`: `test_a_version_never_written_has_no_write`, `test_the_latest_attempt_is_shown_with_whether_it_can_be_retried`, `test_only_the_newest_attempt_is_shown` |
| The page says what happened to the last write and offers the button for a refused or unknown one | FR-G-06, UI-05 | `retry.test.tsx`: `says what happened and offers the button for a refused write`, `offers it for a write that is not confirmed` |
| No button when Moodle already holds the grade (the mentor confirms it there), or for a written grade; no panel when none was written | B4 R14, FR-G-06 | `retry.test.tsx`: `does not offer it when Moodle already holds the grade...`, `does not offer it for a written grade...` |
| It asks first and sends nothing until confirmed; confirming posts with the CSRF token and shows the retry waiting | SEC-09, B4 R8, R11 | `retry.test.tsx`: `asks first and sends nothing until the mentor confirms`, `posts with the CSRF token, then shows the retry waiting and no button` |
| The service's refusal is shown in its own words | UI-05 | `retry.test.tsx`: `shows the service's refusal in its own words when another tab already sent it` |

### The Submissions page: write the approved grades to Moodle (FR-G-06)

FR-G-06, SEC-09, UI-05, PRD A7 rule 5, design §6.1, §10.1. The Submissions page gains the button "Write approved
grades to Moodle…", which asks first and then posts `POST /api/courses/{course}/write`. The route is unchanged and
already queues one write job per fully approved, not stale version; it never calls Moodle and never releases a
grade. Found on the lab on 23 December 2026: the page showed what would be written but no control queued it, so
the first write was queued with `grading write --approved-only`. Vitest runs against the fake service (made-up
data), whose new `/write` handler queues the approved rows as the service does. A deliberate break (the page
posting to a wrong path) failed 7 of the first 9 tests. Not run on the lab yet: the lab must pull `main` and rebuild the
Grading image for the button to show.

| What is checked | Requirement | Test(s) (`write.test.tsx`) |
|---|---|---|
| The page says, before it asks, that the grades arrive as ready for release and that learners see nothing until the mentor releases them in Moodle | PRD A7 rule 5, UI-05 | `says what it sends and that nothing is released, before it asks` |
| It asks first, and cancelling sends nothing and returns focus to the button | FR-G-06, UI-05 | `asks first, and cancelling sends nothing` |
| Confirming posts to the course's write route with the CSRF token and no body, and says how many were queued and where to follow them | FR-G-06, SEC-09 | `queues the approved submissions with the CSRF token and says how many` |
| The list loads again and shows the queued state on a row that was approved | FR-G-06 | `loads the list again and shows the queued state on a row that was approved` |
| When nothing is ready it says so, and how many still wait for review; a version already queued or written is counted and not called queued | FR-G-06, UI-05 | `says plainly when nothing was ready...`, `counts a submission that was already written...` |
| Each refusal is shown by its reason and how many | FR-G-06, UI-05 | `names each refusal by its reason and how many` |
| The service's refusal is shown with its hint, nothing is said to be queued, and the mentor can ask again | UI-05 | `shows the service's refusal with its hint...`, `can be asked again after a refusal` |
| Keyboard focus is not lost: after a successful write it returns to the button that opened the question, and after a refusal it returns to the confirm button so the mentor can ask again (review of #619) | UI-05, WCAG 2.4.3 | `puts focus back on the button that opened it after a successful write`, `keeps focus on the form, not lost, after a refusal` |

## Course Studio: the build record of `studio build` (FR-S-11, FR-S-09)

| Requirement | Test (`modules/studio/tests/test_studio_build_record_sql.py`) | Demo step | Bloom |
|---|---|---|---|
| FR-S-09, FR-S-11: each file the command writes has a record with the version, hashes and an audit entry | `test_a_build_keeps_a_record_with_the_version_and_hashes`, `test_a_package_that_is_not_stored_is_not_built` | Upload the B8.2 sample, then `studio build` it and open the build history | Apply |
| OPS-05, SEC-09: check, dry run, documented undo and least database grants | `test_a_check_and_a_dry_run_say_the_version_and_write_nothing`, `test_undo_removes_the_record_and_its_file`, `test_undo_never_removes_a_mentor_s_build_or_an_unknown_one`, `test_it_builds_and_undoes_with_only_the_documented_grants`, `test_the_command_s_account_cannot_touch_a_mentor_s_build` | `studio build --undo <build id>` | Understand |

## Course Studio: the backup import queue (FR-S-08, OPS-10), Release 2

The queue and the worker step; the route and page are in the section on importing over the web. Demo step: queue an import of the B8.2 backup, run the worker, show the package and that the upload is gone.
Bloom level: Analyse.

| What is checked | Requirement | Test (`modules/studio/tests/`) |
|---|---|---|
| A queued upload becomes a package of the course, with its audit entry and report, and the upload is removed | FR-S-08, OPS-06, OPS-10 | `test_studio_import_queue_sql.py`: `test_the_worker_makes_the_package_and_removes_the_upload`, `test_an_import_waits_with_its_upload_stored` |
| A file that cannot be read, or a name that is taken, fails with a sentence and leaves no file | FR-S-08, UI-05 | `test_a_file_that_is_not_a_backup_fails_with_a_sentence`, `test_a_name_that_is_taken_fails_and_leaves_no_file` |
| A stopped worker's import is taken again, failed after 3 takes; a worker that lost it makes nothing | OPS-10 | `test_an_import_whose_worker_stopped_is_taken_again`, `test_an_import_that_stops_its_worker_three_times_is_failed`, `test_a_worker_that_lost_the_import_makes_no_package` |
| An upload left by a stopped worker or a storage fault is removed by a later poll | FR-S-08, OPS-10, SEC-05 | `test_a_later_worker_removes_the_upload_of_a_finished_import`, `test_a_later_worker_removes_the_upload_of_an_import_that_was_given_up`, `test_an_upload_the_storage_cannot_delete_is_tried_again` |
| A lost reply while queuing keeps the upload of a committed job; a rolled-back one leaves none | FR-S-08, SEC-05 | `test_a_queued_import_keeps_its_upload_when_the_commit_reply_is_lost`, `test_an_import_that_was_not_queued_leaves_no_upload` |
| The worker's account needs each documented grant and cannot create a package by itself | SEC-09 | `test_studio_build_grants_sql.py` |

## Grading: the review pages are built into the image (`modules/grading/Dockerfile`), FR-G-05, OPS-01, Release 4

Until now the image held no front end, so `grading-web` answered nothing at `/app/` (`GRADING_STATIC_DIR` was empty). The
Dockerfile now has a Node stage (`node:22-slim`) that builds `modules/grading/frontend` from its lock file with
`npm ci --ignore-scripts`; only the built files are copied into the final image (`/srv/grading-pages`, set as
`GRADING_STATIC_DIR`), which has no Node. Same pattern as Video's image. No contract and no dependency changed.
Tests in `modules/grading/tests/test_grading_dockerfile.py`.

| What is checked | Requirement | Test |
|---|---|---|
| The pages are built in a Node stage from the lock file without install scripts, copied to `/srv/grading-pages`, and `GRADING_STATIC_DIR` points there | FR-G-05, OPS-01 | `test_the_review_pages_are_built_in_a_node_stage_from_the_lock_file_without_install_scripts` |
| The image that runs is the Python one: the Node stage is only a build stage | OPS-01 | `test_the_node_stage_is_not_the_one_the_image_runs` |
| The Python base is still the Bookworm image the lab network accepts | OPS-01 | `test_the_python_base_is_the_bookworm_one_the_lab_network_accepts` |

**Verified on a laptop, 21 Dec 2026** (not the lab): the frontend builds and its 66 tests pass in `node:22-slim`; the image
builds, runs as `learnops`, holds `index.html` and `assets/`, and has no Node; a container from it answers `GET /app/` 200
with the content security policy and `nosniff`, serves a built asset (200), and still answers `/api/session` without a login
with 401. **NOT VERIFIED:** on the tools host, behind the gateway at `/grading/app/`, from a Moodle launch, and the
`npm ci` download from the tools host's network. Phone and keyboard use of the pages is not checked here.

## Grading: what the lab run on the tools VM verified (21 and 22 December 2026; FR-G-01, FR-G-05, FR-G-06, OPS-01, OPS-02, SEC-01, Release 4)

No requirement is added or changed and no contract changes. This section records what was run on the Moodle 5.3 lab's tools
VM with test data, so a reader can tell what is verified from what is not. Method and install steps: `modules/grading/README.md`,
sections "Docker" and "Installing on a shared tools VM".

| Requirement | What was seen on the tools VM | Status |
|---|---|---|
| OPS-01, OPS-10 | The five Grading services started from their own Compose project; the web service and the four workers reported healthy | Verified on the lab |
| Design §5 (database) | Migrations 0001 to 0011 applied (0010 and 0011 were pending), after a dump that was read back with `pg_restore --list`; `grading_app_role.sql` ran as the owner: the role logs in, is not a superuser, cannot create databases or roles, with 38 table grants | Verified on the lab |
| OPS-02 | `/health` answered `status: ok`, `database: ok`, 4 recent workers | Verified on the lab |
| FR-G-05 (session), SEC-01 | One launch from a Moodle 5.3 course, as a site administrator, reached `/api/session` through the gateway and nginx and returned the role and the course | Seen once as an administrator on 21 Dec. On 22 Dec, the gateway log shows a `303` for the mentor launch from DEMO-GRADING (the gateway issued a redirect; that alone does not show the destination loaded, see the review-pages row) and a `403` for the learner launch, whose page showed `launch_role`. **Verified on the lab:** the session was read as `mentor` for the course, and the learner was refused |
| FR-G-05 (review pages) | After the VM was rebuilt with #581 (22 Dec), `/grading/app/` loaded from a Moodle launch: the Grading assistant page for "B4 test" with its three links and the bulk-approve panel; it also showed a "not linked" message whose cause is being confirmed with the LTI owner | On 22 Dec a mentor launch from DEMO-GRADING showed the Submissions, Status and Assignments pages **with no data** ("No submissions yet"; nobody pressed Fetch). The gateway's course-link writer made the row for the course (the hand-made rows were removed first). Pages **with data** are **NOT VERIFIED** |
| FR-G-01 (fetch worker) | The service token is set; no job has run | **NOT VERIFIED** |
| FR-G-06 (write worker), FR-G-04 (similarity), `http_ok` job | The workers are running and idle | **NOT VERIFIED** |

Two things the run showed, now in the README and in `modules/grading/CLAUDE.md`: `GATEWAY_BASE_URL` must start with
`https://` (without it `grading-web` restarts in a loop while the workers stay healthy), and `db_migrate up` applies every
module's pending migrations, so on a shared database `--dry-run` comes first.

**22 December 2026, tools VM:** the rebuild of `grading-web` with #581 ran `npm ci` on the VM's network (the one point the laptop
run left open) and the pages were served at `/grading/app/` behind the gateway, from a Moodle launch. Details and the open
items are in the "Review pages seen on the tools VM" bullet of `modules/grading/README.md`, section "Docker". A page with data
needs a fetch.

## Model interface: the hosted spending-cap guard, part 1 of 2 (FR-M-01, FR-M-03; PRD A15.5; design §4.2), Release 4

A hosted call is refused before it is sent when the recorded hosted spend, the calls already running in the process and the most
this call can cost (its ceiling: the bytes of the text the transports send, a framing allowance and the output limit, priced) would pass `MODEL_BUDGET_USD`; a local or fake call is
never checked. A hosted call's cost is what the transport reports, else the token counts times `MODEL_PRICE_INPUT_USD_PER_M` and
`MODEL_PRICE_OUTPUT_USD_PER_M`; a hosted call with no cost is an error, never 0. No contract changes (`cost_estimate` was already an
optional number in US dollars, decision 0001 #2). **Part 2** is the next section (the database side). Until part 2 is merged, no service has a spend source and a hosted call is refused.
Tests in `libs/model_interface/tests/test_budget.py`.

| What is checked | Requirement | Test |
|---|---|---|
| The cap must be a number above 0 and is required with hosted; prices are 0 or more and both are required together | FR-M-03 | `test_a_budget_that_is_not_a_positive_number_is_refused`, `test_a_missing_budget_is_refused_and_names_the_setting`, `test_both_prices_are_required_together`, `test_a_price_that_is_not_a_non_negative_number_is_refused` |
| The cost is tokens times the price per million; a cost the transport reports wins | FR-M-03 | `test_the_cost_of_a_call_is_tokens_times_the_price_per_million`, `test_a_cost_the_transport_reports_wins_over_the_price_table` |
| A hosted call with no usage is an error and is logged with unknown usage, never 0 | FR-M-01 | `test_a_hosted_call_with_no_reported_usage_is_an_error_and_is_logged_unknown` |
| At or over the cap: refused, nothing sent, message says what to do and holds no input | A15.5 | `test_a_hosted_call_at_the_cap_is_refused_and_nothing_is_sent`, `test_a_hosted_call_over_the_cap_is_refused`, `test_the_refusal_says_what_happened_and_what_to_do_and_holds_no_input` |
| The next call's cost counts: $9.99 spent against $10 refuses a call that could cost $5; one whose worst case just fits is sent; the ceiling is the sent text plus the framing allowance plus the output limit; the estimate covers every text a Groq-style and a Gemini request sends | A15.5, design §4.2 | `test_nine_ninety_nine_spent_does_not_allow_a_call_that_could_cost_five_dollars`, `test_a_call_whose_worst_case_just_fits_is_sent`, `test_the_ceiling_is_the_sent_text_plus_the_framing_allowance_and_the_output_limit`, `test_the_estimate_covers_every_text_a_groq_style_request_sends`, `test_the_estimate_covers_every_text_a_gemini_request_sends`, `test_the_estimate_counts_non_ascii_text_by_its_utf8_bytes` |
| With no prices a hosted call is refused before it is sent, never treated as a zero ceiling | A15.5, design §4.2 | `test_a_hosted_call_with_no_prices_is_refused_before_it_is_sent` |
| Calls at the same time in one process hold their ceiling until logged; a hold is dropped when a call ends or fails | A15.5 | `test_a_running_call_holds_its_worst_case_against_the_cap`, `test_two_calls_at_once_cannot_both_pass_a_check_their_sum_would_fail`, `test_the_reservation_is_dropped_when_the_call_ends_either_way` |
| An attempt sent with no usage, or ended by an error that may have come after the provider got it, stays charged at its ceiling; the next call is refused before it is sent; an operator clears it; attempts whose cost is logged are never held | A15.5, design §4.2 | `test_a_call_with_no_usage_blocks_the_next_one_before_it_is_sent`, `test_a_transport_error_after_the_request_may_have_been_sent_blocks_the_next_call`, `test_an_attempt_that_ends_without_its_cost_stays_charged_as_unreconciled`, `test_after_the_operator_clears_it_the_next_call_is_sent`, `test_attempts_whose_cost_is_logged_are_never_unreconciled`, `test_a_settled_attempt_drops_its_hold` |
| Under the cap: sent; checked again before the retry | A15.5 | `test_a_hosted_call_under_the_cap_is_sent`, `test_the_cap_is_checked_before_a_retry_too` |
| A local call is never checked | FR-M-01 | `test_a_local_call_is_never_checked` |
| Outside a test run there is no default spend source and the in-memory one cannot be configured | FR-M-01 | `test_outside_a_test_run_there_is_no_default_spend_source`, `test_an_in_memory_spend_source_cannot_be_configured_outside_a_test_run` |

**Verified on a laptop, 21 Dec 2026:** `libs/model_interface` 458 passed, 17 skipped (the skips are the tests that need the provider
SDKs or a database); Grading and Video tests 2380 passed, 584 skipped; `ruff` clean. **NOT VERIFIED:** with a real provider and
a real key; the real prices; the spend cap over `shared.model_calls` (part 2). **Known limit:** calls running in other
processes are not seen until recorded, so with several workers the spend can pass the cap by at most one ceiling per other process
running a call; a reservation in the database is a later change. The 1024-token framing allowance is an allowance, not a measurement
(a provider that adds more hidden input than that is not covered; the real usage is recorded after each call). Both are in the README.
**Unknown-cost attempts** stay charged in the process (README, "An attempt whose cost was not recorded"); across restarts and processes that is part 2.
**Accepted by the guide for the study** with the cap at $10 ([#112, 22 Dec 2026](https://github.com/narenccode/learnops/issues/112#issuecomment-7942301480)),
on one condition: the framing is measured on the free-key run, the figure is recorded in the README, and the allowance is raised before the
paid run if the measure is larger. **Measured on 23 Dec 2026** (free key, `gemini-3.5-flash-lite`, two requests): 69 input tokens reported for 370 bytes counted and 847 for 4,214;
the allowance held and was not raised (README). **NOT VERIFIED:** other models (`gemini-3.8-flash` answered 503, `gemini-2.5-flash` 404);
no paid call has been made.

## Model interface: the hosted spending-cap guard, part 2 of 2, the database side (FR-M-03, FR-M-01; PRD A15.5; design §4.2), Release 4

Shared migration `0004_hosted_spend` adds `shared.hosted_spend_usd()`: the sum of `cost_estimate` over every recorded hosted attempt
(failed ones too; an unknown cost adds nothing), `STABLE`, `SECURITY DEFINER` with a fixed `search_path`, `EXECUTE` revoked from
`PUBLIC`. A second function, `shared.hosted_unreconciled_attempts()`, counts hosted attempts logged with an unknown cost since the last row in
`shared.hosted_reconciliation` (a table services cannot touch; an operator adds a row after comparing those attempts with the provider's bill).
`PostgresSpendSource` asks that first and refuses every hosted call (`UnreconciledSpend`, nothing sent) while the count is above 0 (review by shraddha0103
on #586); it reads the sum and **fails closed** (`SpendUnavailable`, nothing sent). `grading_app` gets `EXECUTE` on that
two functions (role file and its undo); it still cannot read `cost_estimate`. The Grading draft worker and the bench set the source;
`grading.worker draft --check` with the hosted provider asks for the grant. No contract changes. Owner: Module 3, which also owns
`shared.model_calls`. Video's role has no grant yet (a hosted call there is refused). Tests: `libs/model_interface/tests/test_postgres_spend.py`,
`test_spend_db.py` (PostgreSQL 16, skipped without `TEST_DATABASE_URL`), `modules/grading/tests/test_spend_wiring.py`, and the role tests.

| What is checked | Requirement | Test |
|---|---|---|
| The source calls the one function and returns dollars as a float; zero is zero | FR-M-03 | `test_it_calls_the_one_function_and_returns_dollars_as_a_float`, `test_zero_spend_is_zero` |
| A failing read, or an answer that is not a spend, refuses the call; the error holds no database text | A15.5 | `test_a_failing_read_raises_spend_unavailable_with_no_database_text`, `test_an_answer_that_is_not_a_spend_is_refused_not_trusted`, `test_a_call_is_not_sent_when_the_spend_cannot_be_read` |
| The migration goes up, down and up; the function is `SECURITY DEFINER` with a fixed search path | OPS-07 | `test_the_migration_goes_up_down_and_up_again`, `test_the_function_runs_with_the_owners_rights_and_a_fixed_search_path` |
| Only hosted rows are summed; failed billed attempts count; unknown cost adds nothing; empty is 0 | A15.5 | `test_only_hosted_rows_are_summed`, `test_a_failed_attempt_that_was_billed_counts`, `test_a_hosted_row_with_unknown_cost_adds_nothing`, `test_an_empty_log_is_zero_spend` |
| A granted role gets the sum and still cannot read costs or update rows; an ungranted role cannot call it | Design §5.3 | `test_a_granted_role_gets_the_sum_but_still_cannot_read_the_costs`, `test_a_role_without_the_grant_cannot_call_it` |
| End to end on PostgreSQL: refused at the cap with nothing sent; under the cap sent and its cost counts next time | A15.5 | `test_a_hosted_call_is_refused_once_the_recorded_spend_reaches_the_cap`, `test_a_hosted_call_under_the_cap_is_sent_and_its_cost_counts_next_time` |
| The role holds exactly two function grants (the sum and the unknown-cost count), PUBLIC none; the real role reads the sum, not the costs; `--check` fails when either function is not granted and names both | Design §5.3 | `test_the_two_functions_the_role_may_call_are_the_hosted_spend_sum_and_its_unknown_cost_count`, `test_the_catalogue_holds_exactly_the_reviewed_privileges`, `test_the_hosted_draft_check_asks_for_the_spend_function_and_the_role_can_read_the_sum`, `test_the_hosted_draft_check_fails_when_either_spend_function_is_not_granted` |
| Unknown-cost hosted attempts are counted since the last reconciliation; while any is unreconciled every hosted call is refused before it is sent; a reconciliation clears older ones only; services cannot write or read the table | A15.5, design §4.2 | `test_no_unknown_cost_attempts_is_zero`, `test_only_hosted_rows_with_no_cost_are_counted`, `test_the_guard_refuses_every_call_while_an_unknown_cost_attempt_is_unreconciled`, `test_a_reconciliation_lets_calls_through_again_and_only_older_attempts_are_cleared`, `test_a_service_role_cannot_write_or_read_the_reconciliation_table`, `test_the_count_function_is_security_definer_and_not_callable_without_the_grant`, `test_unreconciled_unknown_cost_attempts_refuse_the_call_and_nothing_is_sent`, `test_a_count_that_is_not_a_count_is_refused_not_trusted` |
| The draft worker and the bench set the source; a database that is down sets nothing | FR-M-03 | `test_spend_wiring.py` |

**Verified on a laptop, 22 Dec 2026**, on top of #586 as merged (PostgreSQL 16 in a throwaway container, Python 3.14): `libs` and `modules/grading`
plus the repository-rule tests, 8,624 passed, 6 skipped; the one failure is the Windows file-name check in `libs/contracts` that also fails on `main`.
`ruff` clean; `mypy --strict` clean in the files of the guard. **NOT VERIFIED:** on the lab database (apply `0004`, then the role file);
with a real provider and key; Video's account. **Known limits:** the total is a lower bound when a hosted attempt has an unknown cost, which is why such attempts block calls until reconciled; a reconciliation is a manual row, with no command yet;
no time window; the check adds the call's own worst case and the in-process holds (part 1), so only calls running in other
processes can pass the cap, by up to one worst case each.

## LTI gateway: the `shared.course_link` writer (decision 0015 item 5, B3 ADR §13 and §14.2), Release 1

| Requirement | Test (`libs/lti/gateway/tests/test_course_link.py`, `test_course_link_db.py`) | Demo step | Bloom |
|---|---|---|---|
| Decision 0015 item 5, B3 §13: a verified mentor or administrator launch writes one row; a learner never does; a context that is not a course id writes nothing | `test_a_mentor_launch_writes_the_link`, `test_an_administrator_launch_writes_the_link`, `test_a_learner_never_writes`, `test_a_context_that_is_not_a_course_id_is_skipped` | Launch from a course with no row as a mentor, then read `shared.course_link` | Apply |
| B3 §14.2, B4: the course comes from Moodle; no answer or an unknown course writes nothing, and the launch still works | `test_a_course_moodle_does_not_show_writes_nothing`, `test_a_failed_lookup_writes_nothing_and_does_not_raise`, `test_a_database_failure_does_not_raise`, `test_a_writer_that_raises_does_not_stop_the_launch` | Launch with the Moodle address wrong: the tool still opens, the log says `lookup_failed` | Apply |
| Decision 0015: a row is never updated or overwritten; another issuer for the same site and course is refused (SEC-02) | `test_an_existing_link_is_kept_and_moodle_is_not_asked`, `test_the_same_link_again_changes_nothing`, `test_another_issuer_for_the_same_site_and_course_is_a_conflict` (**skipped without a database**) | Launch twice: one row, same `created_at` | Analyze |
| PRD A7 rule 3, A9 (optional features behind flags): off unless `LTI_COURSE_LINK_WRITER=true`; a half-set writer stops the gateway and no message repeats the token or the database address | `test_the_writer_is_off_unless_the_flag_is_true`, `test_a_missing_setting_stops_the_gateway_and_names_it`, `test_no_error_repeats_the_token_or_the_database_address` | Start the gateway with the flag on and the token missing | Apply |

## Grading: the redirect from `/app` to `/app/` keeps the proxy's prefix (`GRADING_PUBLIC_PREFIX`), FR-G-05, FR-G-01, OPS-02, Release 4

No requirement is added or changed and no contract changes. On the lab, nginx serves Grading at `/grading/` and removes that
prefix before the request reaches `grading-web`. The framework's own redirect from `/app` to `/app/` used the shortened path,
so a Moodle launch ended on `/app/` (404) instead of `/grading/app/`. New optional setting `GRADING_PUBLIC_PREFIX` (empty = none;
`/grading` on the lab): `grading-web` answers `GET /app` with a 308 to `{prefix}/app/` itself. A prefix that does not start
with `/`, ends with `/`, holds anything but path characters, or has a `.` or `..` part (a browser removes those, so the
redirect would leave the prefix) stops the service at start, naming the setting. The route
check lets through only this one redirect (marked in `create_app`); any other route at `/app` is still reported. `.env.example`
and `modules/grading/README.md` ("Docker") document the setting. The lab's temporary nginx line for `/grading/app` can come out
after this is merged and deployed.

| What is checked | Requirement | Test |
|---|---|---|
| `GET /app` behind the prefix `/grading` answers 308 to `/grading/app/` | FR-G-05, FR-G-01 | `test_app_without_a_slash_keeps_the_public_prefix` |
| With no prefix it answers 308 to `/app/` | FR-G-05 | `test_app_without_a_slash_and_no_prefix_redirects_to_app` |
| A prefix without a leading `/`, with a trailing `/`, `/` alone, other characters, or a `.` or `..` part (`/.`, `/..`, `/grading/..`, `/a/../b`) stops the service at start, naming the setting | OPS-02, UI-05 | `test_a_bad_public_prefix_stops_the_service_at_start` |
| A dot inside a name is allowed (`/a.b`, `/.well-known`, `/..a`) | OPS-02 | `test_a_prefix_with_dots_inside_a_name_is_allowed` |
| An empty setting means no prefix | OPS-02 | `test_an_empty_public_prefix_means_none` |
| The redirect does not open the route check, and another route at `/app` is still reported | SEC-01 | `test_the_redirect_route_does_not_open_the_route_check`, `test_another_route_at_app_is_still_reported` |

**Verified:** these tests pass on a laptop (`modules/grading/tests/test_web_pages.py`). **Verified on the lab, 22 Dec 2026**, after
the Compose fix below was deployed: `grading-web` answers `/app` with a 308 to `/grading/app/`, and `/grading/app` typed without
the slash ended on `/grading/app/` with the temporary nginx line removed.

## Grading: Compose passes `GRADING_PUBLIC_PREFIX` to `grading-web` (`compose.yaml`), FR-G-05, FR-G-01, OPS-01, Release 4

No requirement is added or changed and no contract changes. PR #594 added the setting to the code, `.env.example` and the README, but
not to `compose.yaml`. Compose gives a container only the variables listed under `environment`, so on the lab (22 Dec 2026) the
value in `.env` never reached `grading-web` and `/grading/app` still redirected to `/app/` (404). `compose.yaml` now passes
`GRADING_PUBLIC_PREFIX: ${GRADING_PUBLIC_PREFIX:-}` to `grading-web` only (an empty value means no prefix).

| What is checked | Requirement | Test |
|---|---|---|
| `grading-web` passes `GRADING_PUBLIC_PREFIX` through and no worker does | FR-G-05, OPS-01 | `test_the_web_service_gets_the_public_prefix_and_no_worker_does` |
| Every value only passes a variable through; every variable is in `.env.example`; an empty value starts with the default | OPS-01 | the existing three tests in `test_grading_compose.py` |

**Verified:** the compose tests pass on a laptop; the test failed before the change. **Verified on the lab, 22 Dec 2026:** after the
change was pulled and `grading-web` recreated (with all three Compose files), the container showed `GRADING_PUBLIC_PREFIX=/grading`,
and the redirect worked with the nginx line removed. The lab's Grading project starts from `compose.yaml`,
`modules/grading/compose.lab-ca.yaml` and `compose.tools.yaml`; a plain `docker compose up` lost the DNS and CA settings.

## FR-G-02 (part): sandbox clone helper (design 9.2.2 step 3, row 17)

Tests in `modules/grading/tests/test_sandbox_clone_helper.py` (fictional repositories served on 127.0.0.1).
**FR-G-02 is not complete.** The image, the worker and the checks came in later parts. Redirect and filter
behaviour against the pinned Dulwich inside the image (design 9.2.2) was tried on the sandbox VM on 30 December
2026 ([#112](https://github.com/narenccode/learnops/issues/112#issuecomment-8221135212): T44 passed, T48 partly).

| Requirement | Tests |
|---|---|
| Only the latest commit is cloned | `test_clones_only_the_latest_commit` |
| Only plain `https` URLs from a listed host (design 9.2.2 step 1) | `test_refuses_urls_that_are_not_plain_https`, `test_refuses_hosts_that_are_not_listed`, `test_accepts_a_listed_host`, `test_a_refused_url_creates_nothing` |
| No redirect is followed; the certificate is verified; no user Git settings or proxy | `test_does_not_follow_redirects`, `test_an_unknown_certificate_is_refused`, `test_user_git_config_cannot_redirect_the_clone` |
| Time and size caps; a failed clone leaves nothing | `test_a_slow_server_is_stopped`, `test_an_oversized_repository_is_refused_and_removed`, `test_a_missing_repository_fails`, `test_an_existing_target_is_left_alone` |
| CLAUDE.md 2.9: `--dry-run` and `--check` change nothing | `test_dry_run_and_check_create_nothing`, `test_dry_run_does_not_contact_the_server`, `test_dry_run_refuses_what_a_clone_would_refuse`, `test_check_fails_when_the_repository_cannot_be_reached_safely` |
| A time or size limit that would switch a cap off is refused before any process starts | `test_limits_that_would_switch_the_time_cap_off_are_refused`, `test_a_size_limit_that_is_not_positive_is_refused`, `test_the_command_refuses_invalid_limits_before_starting_a_process` |
| PRD OPS-05: `--config <file>`; the command line wins; a wrong file exits 2 | `test_the_config_file_supplies_the_options`, `test_the_command_line_wins_over_the_config_file`, `test_a_wrong_config_file_is_an_error` |
| Decision 0020: a mode on the command line replaces the file's; `--no-dry-run`, `--no-check` | `test_the_command_line_decides_the_mode_over_the_config_file` |
| Command output (one JSON result, exit code) | `test_the_command_prints_one_json_result`, `test_the_command_exits_1_on_a_refused_url` |
| The clone works where the user has no name, as in the helper's container | `test_clones_where_the_user_has_no_name` |

## FR-G-04 (part): sandbox code fingerprint helper (design 3.1, 9.2.2)

Tests in `modules/grading/tests/test_sandbox_fingerprint_helper.py`. **Not run on any real repository,
and nothing calls the helper:** no sandbox image or worker. The size limit (262,144 bytes as jsonb text,
the submit function's) is computed with `json.dumps` spacing, and
`test_sandbox_fingerprint_size_postgres.py` checks that figure against `octet_length(... ->> 'value')` on a real
PostgreSQL 16 (byte for byte on plain, accented, CJK and emoji paths; skipped in CI, which has no PostgreSQL).
The path through the submit function itself, and the exact 262,144-byte boundary against it, are checked in the next section. A repository whose fingerprint would
be over that limit is `not_checked`, which a large repository may reach. Measured on the two small sample programs
in the tests: about 36 bytes a mark with a short path (more with a long one) and 1.6 to 2.5 marks a line, so roughly
3,000 to 4,500 lines with short paths and fewer with long ones; two samples only. The limit may need to rise (a
migration), a decision for the guide.

| Requirement | Tests |
|---|---|
| Prints the `p_fingerprint` shape (`method_version`, `status`, `value`) and the files used and skipped; the value reads back as the same fingerprint | `test_it_prints_the_fingerprint_in_the_shape_the_submit_function_takes` |
| The defaults equal the similarity settings; `--k` and `--window` change the method version | `test_the_defaults_are_the_similarity_settings_defaults`, `test_k_and_window_change_the_method_version` |
| Only hashes, relative paths and lines are printed, never text or the folder's path | `test_nothing_of_the_files_is_printed_only_hashes_paths_and_lines` |
| The size limit is measured as jsonb text with its spaces; at the limit it passes, one byte over is `not_checked`, never cut | `test_the_value_fits_the_size_the_database_accepts`, `test_the_size_limit_is_measured_as_jsonb_text_with_its_spaces`, `test_a_fingerprint_too_big_for_the_database_is_not_checked_not_cut` |
| A repository with nothing to read is `not_checked` (exit 1), never an empty fingerprint | `test_a_folder_with_nothing_to_read_is_not_checked_never_empty` |
| Starter files are left out by the SHA-256 of their bytes; a bad hash is refused (exit 2) | `test_a_starter_file_is_left_out_by_its_hash`, `test_a_starter_hash_must_be_64_lower_case_hex_digits` |
| CLAUDE.md 2.9: `--dry-run` and `--check` read no file; both together are refused; nothing in the folder changes | `test_dry_run_says_what_it_would_do_and_reads_no_file`, `test_check_says_whether_the_folder_can_be_read_and_reads_no_file`, `test_dry_run_and_check_together_are_refused`, `test_it_changes_nothing_in_the_folder` |
| PRD OPS-05, decision 0020: `--config`; the command line wins; a wrong file or an out-of-range `k` or `window` exits 2 | `test_the_config_file_supplies_the_options`, `test_the_command_line_wins_over_the_config_file`, `test_a_wrong_config_file_is_a_usage_error`, `test_a_k_or_window_outside_the_method_range_is_a_usage_error` |
| Runs as a module and imports only the standard library and the fingerprint files (and `grading.config` only when a config file is used) | `test_it_runs_as_a_module_and_prints_json`, `test_it_imports_only_the_standard_library_the_fingerprint_files_and_the_lazy_config` |

**Verified on a laptop, 28 Dec 2026:** 29 tests passed; eight planted breaks (refusal exits 0, no size check,
a compact size measure, starter hashes dropped, dry-run reading files, the config file beating the flag,
`not_checked` saying `ok`, a wrong default `k`) each failed tests.

## FR-G-04 (part): code similarity from the helper's output to a flag (design 3.1, 9.2.6)

Tests in `modules/grading/tests/test_code_similarity_postgres.py` (PostgreSQL 16; skipped without `TEST_DATABASE_URL`,
and CI has no PostgreSQL). **Synthetic repositories only: no learner code, sandbox image or worker exists, and
nothing has run on a real submission or on the lab.** The helper's output goes through the real
`grading.sandbox_submit` as the sandbox role, then the similarity job, the review query and the bulk-approve rule.
The step found a gap: the job read code fingerprints under the report method version (`winnow1-k7-w4`), but code
ones are stored under `winnow1-k7-w4-code1`, so a code flag could never have been made. The job now reads and flags
each kind under its own method version (`kind_method`). The flag's `method_version` for code is therefore the code one.

| Requirement | Tests |
|---|---|
| A renamed copy is flagged (score 0.9 or more), an unrelated program is not, and the flag is stored smaller id first | `test_a_renamed_copy_is_flagged_and_an_unrelated_program_is_not` |
| The code method version (`winnow1-k7-w4-code1`) is stored with the fingerprint | `test_the_code_method_version_is_stored_with_the_fingerprint` |
| A starter file is no match when listed by hash, and is one when not listed | `test_a_file_shared_by_everyone_is_not_a_match_when_it_is_a_starter_file`, `test_the_same_shared_file_is_a_match_when_it_is_not_listed_as_a_starter` |
| A repository that could not be fingerprinted is stored `not_checked` and is left out, never "no similarity" | `test_a_repository_that_could_not_be_fingerprinted_is_not_checked_never_clean` |
| The review query lists the code flag from either side, not yet acknowledged | `test_the_review_query_lists_the_code_flag_from_either_side` |
| An unacknowledged code flag keeps both versions out of bulk approve; acknowledging releases them (the rule is the route's SQL, run here directly) | `test_an_unacknowledged_code_flag_keeps_both_versions_out_of_bulk_approve` |
| A value of exactly 262,144 bytes is accepted by the real function and one byte more is `bad_fingerprint`; PostgreSQL measures it as the helper does, also with non-ASCII paths | `test_a_value_of_exactly_the_limit_is_accepted_and_one_byte_more_is_refused`, `test_the_helper_value_is_measured_like_the_database_for_non_ascii_paths` |
| Each kind is read under its own method version, and each kind keeps its own threshold | `test_each_kind_uses_its_own_threshold` (now stores code under the code version and checks both kinds were read) |

**Verified on a laptop, 28 Dec 2026, PostgreSQL 16 in a throwaway container:** 9 new tests and the three
neighbouring files (similarity job 19, sandbox submit 26, fetch job 29) passed; four planted breaks in the job
(code read under the report version, flag stored under it, one version for all kinds, the code version for report)
each failed tests. **Not covered here:** the matched files and line ranges
in the review view (merged later, in #653), and the threshold values. Those were calibrated in the next steps:
the **code threshold is frozen at 0.30**, chosen on the development pairs only (#660); the **report threshold
(0.4) is not calibrated**, because the calibration set has no report pairs; and the held-out code test pairs
were evaluated once on 29 December 2026, after #660 merged (see the next section).
## FR-G-04 (part): the code threshold is frozen at 0.30 (design 3.1, Q68; guide, #112 8169335074)

`GRADING_SIMILARITY_THRESHOLD_CODE` goes from 0.5 to 0.30 (k=7 and window=4 unchanged; the report threshold 0.4 is unchanged and not
calibrated). Chosen on the development pairs only: lowest clean threshold 0.24 plus a 0.06 margin; no unrelated or listed-starter pair is
flagged, every renamed, reordered and partial pair is found (made-up pairs, easier than real work). **The test pairs were used once, on 29 December 2026, after this merged:** at 0.30 no unrelated or listed-starter pair was flagged (highest
0.190), 10 of 10 renamed and 10 of 10 reordered pairs were found, and **9 of 10 partial** copies (one scored 0.276). Nothing was changed in response.
Reported on [#112](https://github.com/narenccode/learnops/issues/112#issuecomment-8181639187). Tests: `test_similarity_settings.py` (`test_the_defaults`, which now expects 0.3), `test_code_similarity_postgres.py` (flags at the new default). Record: `testdata/b8-7-code-similarity/README.md`.

## FR-G-04 (part): the code-similarity calibration set and script (design 3.1, Q68; PRD B8.7)

Tests in `modules/grading/tests/test_similarity_calibration.py`; the set is `testdata/b8-7-code-similarity/`.
**Synthetic and small:** twelve invented programs (eight Python, two JavaScript, two CSS) and one starter file,
125 pairs made by rule, so copies are easier to find than real ones. It **does not change any default**: the
thresholds and k=7, window=4 as they were (then 0.5 code, 0.4 report, provisional; the guide's decision of 29 December 2026
and the frozen code value of 0.30 are in the section above, #660). **The test split was used once, on 29 December 2026 (see the
frozen-threshold section above).** Only the generator, the programs and a digest are stored; the pairs are made on demand.

| Requirement | Tests |
|---|---|
| At least 10 pairs per class (25 here: 15 development, 10 test) in the five classes of design 3.1; the split is fixed by the seed | `test_each_class_has_25_pairs_15_development_and_10_test`, `test_the_split_follows_the_seed_only` |
| The set is reproducible: the same seed gives the digest in `manifest.yaml`, another seed does not | `test_the_set_is_the_one_in_the_manifest_digest`, `test_the_same_seed_gives_the_same_files_and_another_seed_does_not` |
| Each class is what it says: unrelated share nothing; boilerplate share only the starter file; partial share one file; renamed keep no original identifier; reordered keep every block in another order | `test_the_classes_are_built_as_they_are_defined`, `test_a_renamed_copy_keeps_none_of_the_original_identifiers`, `test_a_reordered_copy_has_the_same_blocks_in_another_order`, `test_every_reference_is_valid_and_lists_only_identifiers_it_uses` |
| A starter file that is not listed scores as a copy (so starter hashes must be configured) | `test_a_starter_file_that_is_not_listed_scores_as_a_copy` |
| Thresholds are found on the development pairs only: the lowest value at which no unrelated and no boilerplate pair is flagged, with the share of copies found | `test_the_development_report_flags_no_negative_pair_at_its_threshold`, `test_the_lowest_clean_threshold_is_one_step_above_the_highest_negative`, `test_the_development_default_reports_three_values_of_k` |
| The test split is used once: it needs the frozen threshold and one k, writes a marker, and a second run is refused | `test_the_test_split_needs_a_threshold_and_one_k_and_writes_a_marker_once`, `test_the_development_split_refuses_a_threshold` |
| A pair that cannot be fingerprinted is "not checked" and never counts as found | `test_a_pair_that_could_not_be_fingerprinted_is_not_checked_and_never_counts_as_found` |
| CLAUDE.md 2.9: `--dry-run` and `--check` score and write nothing; the script writes only the marker; `--config` (decision 0020); a wrong index or k is a usage error | `test_dry_run_and_check_write_and_score_nothing`, `test_the_script_only_reads_and_writes_the_marker`, `test_the_config_file_supplies_the_options_and_the_command_line_wins`, `test_a_wrong_index_is_a_usage_error_not_a_traceback`, `test_check_sees_a_missing_pair_folder`, `test_a_pair_folder_outside_the_folder_is_refused`, `test_a_bad_k_is_a_usage_error` |

**Verified on a laptop, 28 Dec 2026:** 37 tests passed; twelve planted breaks (marker not written, a second test
run allowed, a float rounding error in the threshold, boilerplate left out of the negatives, the starter list
ignored, the test split reading development pairs, the folder-escape check removed, a split that ignores the
seed, a reordered copy in the same order, a partial copy sharing nothing, a rename that skips a name, a not
checked pair counted as found) each failed tests.

## FR-G-02, FR-G-04 (part): the check job's payload and the fixed-helpers step (design 5.3, 9.2.2 step 5)

Tests in `modules/grading/tests/test_check_job.py`, `test_sandbox_fixed_helpers.py` and
`test_check_job_postgres.py` (skipped without `TEST_DATABASE_URL`). **Not wired:** nothing queues a `check` job
yet, because three things are open: the repository link is not in `SubmissionPlan`, no loader reads
`GRADING_CHECKS_DIR`, and no rule says which of the `http_check` and `check` jobs queues the draft. No
Docker call, image or worker exists, and no learner code was run.

| Requirement | Tests |
|---|---|
| The payload has the check list with resolved commands, image, limits, starter hashes, the word count and the repository link; the key is `check:<version>:<check_run>`; the sandbox role claims exactly that payload | `test_the_payload_carries_everything_the_sandbox_host_needs`, `test_the_job_request_has_the_designs_key_and_the_version`, `test_the_sandbox_role_claims_the_payload_the_planner_made` |
| A check that cannot run is stored as `fail` or `error`, never a pass: no link, two links, a link that is not plain https (credentials, spaces, a port that is not a number, over 2,048 characters), no course config, a command the config does not name | `test_no_usable_repository_link_stores_the_results_now_like_a_missing_demo`, `test_a_link_that_is_not_a_plain_https_link_is_not_cloned`, `test_a_course_without_a_check_config_runs_nothing_and_says_why`, `test_a_check_that_the_config_does_not_know_is_not_run_and_never_a_pass`, `test_unrun_checks_are_stored_in_the_table_the_draft_reads` |
| What the fixed step returns is accepted by `sandbox_submit` and stored (results, README, fingerprint); a failure and a `not_checked` fingerprint are stored as they are; a `command` key left without a result is refused | `test_what_the_fixed_step_returns_is_what_submit_accepts`, `test_failures_and_not_checked_are_stored_as_they_are`, `test_a_command_check_needs_a_result_so_the_fixed_step_alone_is_refused` |
| Damaged, oversized, timed-out or hostile helper output is never a pass and never "no similarity"; evidence is fixed wording | `test_damaged_file_check_output_makes_every_fixed_check_an_error`, `test_damaged_fingerprint_output_is_not_checked_never_an_empty_ok`, `test_a_helper_that_failed_or_timed_out_is_an_error_and_not_checked`, `test_learner_text_in_the_output_is_never_in_the_evidence` |
| The README is scrubbed and cut again by the worker; the fingerprint is checked against the method version and the 262,144-byte limit | `test_the_scrub_and_the_cap_are_applied_by_the_worker_to_what_the_helper_sent`, `test_a_fingerprint_with_another_method_version_is_not_used`, `test_a_value_that_is_not_a_fingerprint_is_not_used_and_one_over_the_limit_is_not_used` |

**Verified on a laptop, 28 Dec 2026:** 31 + 46 + 6 new tests passed with PostgreSQL 16 (116 with the related
suites); planted breaks in `fixed_helpers.py` (22) and `check_job.py` (19) each failed a test, apart from one
equivalent change (selecting "every name but http_ok" gives the same list, since the table has no other name).

## FR-G-02 (part): sandbox file-check helper (design 9.2.2 step 5, row 17)

Tests in `modules/grading/tests/test_sandbox_file_check_helper.py`. **FR-G-02 is not complete:** no
image, worker or stored results. The reasons `path_not_allowed` and `readme_unreadable` are not in the
design's list yet; PRD B1.3 leaves a README that is not UTF-8 undefined.

| Requirement | Tests |
|---|---|
| PRD B1.3 `readme_sections`: every shared README vector | `test_shared_readme_vectors` |
| C3.5 `repo_file:<path>`: a file passes; a missing file or a folder fails | `test_repo_file_passes_only_for_a_file` |
| No path leaves the cloned folder, also through symlinks (design 9.2.2 step 5) | `test_repo_file_refuses_paths_that_could_leave_the_folder`, `test_a_symlink_out_of_the_folder_is_refused`, `test_a_readme_that_links_outside_is_not_read` |
| An unreadable or oversized README is an error, not a pass or fail | `test_a_readme_that_cannot_be_read_is_an_error` |
| README excerpt, marked when cut (design 9.5) | `test_the_excerpt_says_when_it_is_cut`, `test_no_readme_means_no_excerpt` |
| CLAUDE.md 2.9: `--dry-run` and `--check`; an excerpt limit must be above 0 | `test_dry_run_lists_the_checks_and_reads_nothing`, `test_check_says_whether_the_folder_can_be_read`, `test_an_excerpt_limit_that_is_not_positive_is_refused` |
| PRD OPS-05: `--config <file>`; the command line wins; a wrong file exits 2 | `test_the_config_file_supplies_the_options`, `test_the_command_line_wins_over_the_config_file`, `test_a_wrong_config_file_is_an_error` |
| Decision 0020: a mode on the command line replaces the file's; `--no-dry-run`, `--no-check` | `test_the_command_line_decides_the_mode_over_the_config_file` |
| PRD OPS-05 exit status: 0 all pass, 1 any fail or error, 2 wrong command; a folder that cannot be listed is an error | `test_the_exit_status_says_whether_every_check_passed`, `test_a_folder_that_cannot_be_listed_is_an_error`, `test_a_readme_that_cannot_be_examined_is_an_error`, `test_a_folder_that_cannot_be_examined_is_a_usage_error` |
| Command output and exit codes | `test_the_command_prints_one_json_result`, `test_the_command_exits_2_when_the_folder_is_missing` |

## FR-G-02 (part): sandbox database functions, claim and extend (design 9.2.6, row 18)

Tests in `modules/grading/tests/test_grading_sandbox_claim_postgres.py` (PostgreSQL 16, CI's `database`
job). **FR-G-02 is not complete.** The submit function, the worker and the network route came in later parts.
T54 passed on the lab on 30 December 2026 ([#112](https://github.com/narenccode/learnops/issues/112#issuecomment-8246730736));
part two of the independent review (Q30, Q64) is not finished.

| Requirement | Tests |
|---|---|
| The sandbox role reaches no table | `test_the_sandbox_role_has_no_table_access` |
| Claim: the oldest due `check` job under a random token | `test_a_claim_leases_the_oldest_check_job_under_a_token`, `test_only_check_jobs_are_given_out` |
| Claim cap, also with two sessions, rollback or another isolation level | `test_the_cap_holds_and_an_expired_lease_frees_its_place`, `test_two_sessions_cannot_both_take_the_last_place`, `test_a_rolled_back_claim_gives_the_same_job_again`, `test_a_claim_outside_read_committed_is_refused` |
| Only the holder extends a live lease | `test_only_the_holder_extends_a_live_lease` |
| No attempt left: failed and audited (design 5.3) | `test_a_job_with_no_attempt_left_fails_and_is_audited`, `test_a_queued_job_with_no_attempt_left_is_not_given_out` |
| Function hardening: non-login owner, pinned `search_path`, no `PUBLIC` | `test_public_cannot_run_the_functions`, `test_the_functions_are_owned_by_the_role_without_login_and_pin_the_path`, `test_the_role_file_runs_again`, `test_the_role_file_refuses_an_owner_role_that_owns_something_else` |

## Grading: the timed grading study tool (PRD G-4, acceptance A2; design §11.2, Q46), Release 4

`python -m grading.timing` reads a recording sheet v2 (one row per attempt) and an optional plan of the assigned order, and reports the median manual and
assisted times, the reduction against the 50 % target, a fixed-seed 95 % interval, the counterbalance and the reduction by assigned and by actual order
(never mixed, with the gap in percentage points), the idle time left out, prior exposure and reruns (each with the result without them) and the invalid
attempts. A dropped row stops the figures. Standard library only; it contacts nothing. Owner: Module 3. **PROVISIONAL:**
the definitions are the pilot ones, and the exclusion and rerun rules are proposed by the owner and peer, not decided by the guide (decision 0034).
Protocol for mentors: `docs/grading-timing-protocol.md`.

| What is checked | Requirement | Test (`modules/grading/tests/test_timing.py`) |
|---|---|---|
| Medians, reduction and the order split are right; exactly 50 % meets the target, 40 % does not | G-4, A2 | `test_the_medians_the_reduction_and_the_balance`, `test_a_reduction_below_half_does_not_meet_the_target`, `test_exactly_half_meets_the_target` |
| The median decides, not the mean | Q46 | `test_the_median_not_the_mean_decides` |
| Idle gaps over 3 minutes come off and are counted; machine time is separate and not counted | Q46 | `test_idle_time_is_taken_off_and_counted`, `test_machine_time_is_reported_separately_and_not_counted` |
| An unbalanced order is flagged; unpaired and duplicate-attempt rows are left out and named | Q46 | `test_an_unbalanced_order_is_flagged`, `test_unpaired_and_duplicate_rows_are_left_out_and_said` |
| The interval is the same every time; one submission has none | A2 | `test_the_interval_is_the_same_every_time`, `test_one_submission_has_no_interval` |
| Each bad row is named by line and left out (attempt, status, reason and authoriser included) | PRD UI-05 | `test_each_bad_row_is_named_by_line_and_left_out` |
| A dropped row or plan line stops the figures (an unknown column does not); mentor, authoriser and submission must be labels and ids, never names or text | UI-05, A9 | `test_a_dropped_row_stops_the_figures_but_an_unknown_column_does_not`, `test_a_bad_line_in_the_plan_also_stops_the_figures`, `test_names_and_text_cannot_be_written_as_identifiers` |
| An invalid attempt never pairs and its rerun does; every invalid attempt is listed with reason and authoriser; two valid attempts in a mode, or none, leave the submission out | Protocol sections 3 to 5 | `test_an_invalid_attempt_never_pairs_and_its_rerun_does`, `test_the_report_lists_every_invalid_attempt_with_reason_and_authoriser`, `test_two_valid_attempts_in_one_mode_are_an_error_and_the_submission_is_left_out`, `test_a_submission_with_only_invalid_attempts_in_a_mode_is_named` |
| The actual order comes from the start times, not the session; the assigned order (plan) is the main result and the differences are named; no plan is said; a submission missing from the plan is left out; a bad plan is named by line | Protocol sections 4 to 6 | `test_the_actual_order_comes_from_the_start_times_not_the_session`, `test_both_modes_in_one_sitting_are_ordered_by_their_start_times`, `test_with_a_plan_the_assigned_order_is_the_main_result_and_differences_are_named`, `test_the_counterbalance_is_reported_for_the_assigned_and_the_actual_order_apart`, `test_without_a_plan_only_the_actual_counterbalance_is_reported`, `test_the_gap_between_the_assigned_orders_is_given_in_percentage_points`, `test_without_a_plan_only_the_actual_order_is_shown_and_it_says_so`, `test_a_plan_that_matches_says_so_and_a_submission_missing_from_it_is_left_out`, `test_a_bad_plan_is_named_by_line_and_a_missing_one_is_refused` |
| Prior exposure and reruns are counted and the result is shown without each; same and different mentor pairs are counted; mixed time zones and equal starts leave a submission out | Protocol section 6 | `test_an_earlier_invalid_attempt_is_an_exposure_shown_with_and_without`, `test_a_clean_sheet_has_no_exposure`, `test_the_result_is_also_shown_without_the_pairs_that_include_a_rerun`, `test_when_every_pair_includes_a_rerun_there_is_no_result_without_them`, `test_same_and_different_mentor_pairs_are_counted`, `test_times_with_and_without_a_zone_for_one_submission_are_left_out`, `test_the_same_start_in_both_modes_cannot_be_ordered` |
| `--check` lists every problem and prints no figures; `--dry-run` writes nothing; `--out` never overwrites | A7 rule 9 | `test_check_lists_every_problem_and_exits_one`, `test_check_passes_on_a_clean_sheet_and_prints_no_figures`, `test_dry_run_prints_the_report_and_writes_nothing`, `test_out_writes_the_report_and_never_overwrites` |
| A missing column or file, the older nine-column sheet, an empty sheet and an oversized file are refused with a next step; the report names the layout | UI-05 | `test_a_missing_column_or_file_is_exit_two_with_a_next_step`, `test_the_older_nine_column_sheet_is_refused_with_a_next_step`, `test_a_header_with_no_rows_and_an_oversized_file_are_refused`, `test_nothing_to_compare_is_a_problem`, `test_the_report_names_the_sheet_layout` |
| The report holds numbers and ids only; unknown columns are ignored and reported | A9 | `test_the_report_holds_numbers_and_ids_only`, `test_unknown_columns_are_ignored_and_reported` |

**Verified on a laptop, 28 Dec 2026:** 68 tests passed; seven planted breaks (an invalid attempt counted as valid; the order read from the session
instead of the start times; the assigned counterbalance taken from the actual counts; no result without reruns; a dropped row no longer stopping the
figures; labels accepting anything; no gap) each failed tests; `ruff` clean. `mypy --strict` was not run (not installed on that machine). **NOT VERIFIED:** a real timed
session with mentors; the review view's own timing (it records no "opened" event).

## FR-G-02 (part): sandbox submit function (design 9.2.6, row 18)

Tests in `modules/grading/tests/test_grading_sandbox_submit_postgres.py` (PostgreSQL 16). **FR-G-02 is not
complete.** The worker, the network route and draft queuing came in later parts, and T54 passed on the lab on
30 December 2026 ([#112](https://github.com/narenccode/learnops/issues/112#issuecomment-8246730736)).

| Requirement | Tests |
|---|---|
| Results, README excerpt, fingerprint and one clone audit row (host name only) in one call | `test_results_are_stored_once_and_the_job_is_done` |
| Only the listed check keys; row, evidence and excerpt limits; refusals audited | `test_a_wrong_call_stores_nothing_and_is_audited` |
| Only the holder of a live lease; the job's own check run | `test_only_the_holder_of_a_live_lease_can_submit`, `test_a_check_run_of_another_job_is_refused` |

## Video worker settings in Compose (`compose.yaml`), Release 3

| What | Requirement | Tests |
|---|---|---|
| `video-worker` gets `FEATURE_SUMMARIES`, `FEATURE_SLIDE_INDEX`, `FEATURE_LOWRES_360P` and `VIDEO_STEP_TIMEOUT_SECONDS` from `.env`, with the code's defaults when unset or empty | FR-V-06, FR-V-07, B6.2, OPS-01 | `modules/video/tests/test_video_compose_flags.py`: `test_the_worker_passes_the_setting_with_the_codes_default` |

## Course checker mentor page (FR-C-09, part)

Part of FR-C-09: **not complete** (no package zip, no role-test results).

| Behaviour | Requirement | Tests |
|---|---|---|
| Findings grouped by severity with rule ID, place and fix; not-checked rules apart | FR-C-09, UI-05 | `App.test.tsx` (checker front end): findings |
| A `.mbz` is uploaded with the CSRF token and followed until it ends | FR-C-09, SEC-09, UI-04 | `App.test.tsx`: upload |
| The built page is served at `/app/` with security headers | FR-C-09, SEC-05 | `test_the_built_page_is_served_with_security_headers`, `test_without_a_page_folder_there_is_no_page` |

## Grading: Compose passes the hosted-model settings to the draft worker (`compose.yaml`), FR-G-03, OPS-01, Release 4

No requirement is added or changed and no contract changes. The draft worker (`grading-worker-draft`, profile `model`) listed only
`MODEL_PROVIDER`, `MODEL_NAME`, `MODEL_LOCAL_URL` and `MODEL_HOSTED_API_KEY`. Compose gives a container only the variables listed under
`environment`, so a hosted run on the lab (`MODEL_PROVIDER=hosted`) could not get `MODEL_HOSTED_VENDOR`, `MODEL_BUDGET_USD` or the two prices
from `.env`: `draft --check` would fail, or every call would be refused before it is sent. `compose.yaml` now passes those four variables
to the draft worker only. All four were already in `.env.example`.

| What is checked | Requirement | Test |
|---|---|---|
| The draft worker gets the vendor, the key, the budget and both prices | FR-G-03, OPS-01 | `test_the_draft_worker_gets_every_setting_a_hosted_run_needs` |
| Model settings stay out of every other service; every value only passes a variable through; every variable is in `.env.example` | OPS-01 | the existing tests in `test_grading_compose.py` |

**Verified:** the compose tests pass on a laptop (21 passed). **NOT VERIFIED:** a hosted draft run on the lab; it needs the free key and
the lab steps in the Week 3 plan.

## FR-G-02 (part): clone-helper image (design 9.2.1, 9.2.3, row 17)

Static checks only. **T45 is not run**: it needs a built image and is gated by the sandbox review.

| Requirement | Tests in `modules/grading/tests/test_sandbox_clone_image.py` |
|---|---|
| Base pinned by the listed digest; only the clone helper and its two pinned packages | `test_the_base_is_pinned_by_the_listed_digest`, `test_only_the_clone_helper_is_copied_in`, `test_the_packages_come_from_the_pinned_requirements` |
| No package manager or setuid file; non-root user | `test_no_package_manager_or_setuid_file_stays_and_the_user_is_not_root` |

## Grading: course check image (FR-G-02 in part, SEC-04; design 9.2.3, 9.2.12)

Static checks only. **T45 is not run**: it is run on the sandbox VM and is gated by the sandbox review.

| Requirement | Tests in `modules/grading/tests/test_sandbox_check_image.py` |
|---|---|
| Base pinned by the listed digest; only the two helpers and what they import, nothing installed | `test_the_base_is_pinned_by_the_listed_digest`, `test_only_the_two_helpers_and_what_they_import_are_copied_in`, `test_every_helper_the_worker_runs_is_in_the_image`, `test_nothing_is_installed` |
| Helpers cannot be replaced by a learner's files; no package manager or setuid file; non-root user | `test_the_helper_is_installed_where_isolated_mode_finds_it`, `test_no_package_manager_or_setuid_file_stays_and_the_user_is_not_root` |

## Grading: sandbox Docker runner (FR-G-02 in part, SEC-04; design 9.2.2 to 9.2.4)

Unit tests with a faked Engine. **T27 to T31 and T43 to T57 are not run.**

**Acceptance boundary:** this is not accepted as a complete backend and nothing starts it. The size-capped
work volume (Q59, below) must be in place before the `grading sandbox` command. The
kill-and-restart behaviour was checked on the sandbox VM by script on 29 December 2026
([#112 comment](https://github.com/narenccode/learnops/issues/112#issuecomment-8176899656)), not by this worker; it
counts after Shraddha's re-review of the design text (Q64).

| Requirement | Tests in `modules/grading/tests/test_sandbox_docker_backend.py` |
|---|---|
| Kill-and-restart (design 9.2.2 step 6, guide 29 December 2026): inspection repeated after a restart, run stopped if it fails | `test_changed_settings_are_not_isolated`, `test_isolation_lost_after_a_restart_stops_the_later_commands` (`test_sandbox_runner.py`) |
| Partial creation and cleanup errors fail closed | `test_a_container_that_was_created_but_did_not_start_is_still_removed`, `test_a_container_that_cannot_be_removed_keeps_the_volume_and_blocks_reuse`, `test_a_volume_that_cannot_be_deleted_is_not_reported_as_gone` |
| Limit evidence is never lost or assumed: helper flags, unreadable counters, restart, unexpected kill | `test_limits_are_read_from_the_host_and_unknown_is_not_zero`, `test_limit_evidence_is_read_before_a_timeout_restarts_the_container`, `test_a_kill_we_did_not_send_counts_as_out_of_memory`, `test_a_helper_that_reached_a_limit_is_not_believed` (`test_sandbox_runner.py`) |
| User, mounts, IPC, devices, ulimits and memory are part of the inspection | `test_an_unexpected_user_mount_or_limit_is_not_isolated` |
| A fixed helper's answer is not cut like a command's log and holds no error text | `test_a_helpers_answer_is_not_cut_and_holds_no_error_text` |
| Container settings; network only for the preparation container; images pinned by digest | `test_both_containers_are_locked_down_and_only_the_first_has_a_network`, `test_an_image_without_a_digest_is_refused` |
| Isolation checked from the host; limits and failures never become a pass; full cleanup | `test_a_network_or_a_probe_that_connects_is_not_isolated`, `test_output_keeps_only_the_end_and_a_size_signal_is_a_full_disk`, `test_a_timeout_stops_the_container_and_reports_it`, `test_a_missing_exit_code_is_a_runtime_failure`, `test_a_process_that_outlives_the_restart_is_reported`, `test_destroy_is_true_only_when_everything_is_gone` |

## Grading: sandbox work volume helper (FR-G-02 in part, SEC-04; design 9.2.2, 9.2.5, Q59)

Unit tests with faked commands. The caps were checked by hand on Linux; **T29 is not run**.

| Requirement | Tests |
|---|---|
| Only a job id and a bounded size; nothing left behind; a volume in use is kept | `modules/grading/tests/test_sandbox_work_volume.py`: all tests |

## Grading: sandbox reaper and `--check` (FR-G-02 in part, SEC-04; design 9.2.4, 9.2.7)

Unit tests with a faked Engine. **T31 is not run.**

| Requirement | Tests in `modules/grading/tests/test_sandbox_reaper.py` |
|---|---|
| `--check`: a probe that never ends fails and is removed; probes carry the sandbox label; images are named as `digests.txt` names them | `test_a_probe_that_connects_or_never_ends_fails_the_check`, `test_the_images_it_looks_for_are_named_as_the_approved_list_names_them` |
| Only old, labelled, unused things are removed; dry run; failures reported | `test_only_old_unused_labelled_things_are_removed`, `test_dry_run_removes_nothing`, `test_something_that_stays_is_reported`, `test_wrong_use_stops_before_docker`, `test_no_docker_is_said_plainly` |
| `--check` fails closed on images and network probes | `test_check_passes_only_when_every_probe_is_blocked`, `test_a_probe_that_connects_fails_the_check`, `test_an_image_that_is_not_listed_fails_the_check` |
| The reaper deletes a job volume through the helper, then prunes old folders Docker no longer knows | `test_a_job_volume_is_deleted_through_the_helper`, `test_old_folders_docker_no_longer_knows_are_pruned`, `test_a_folder_the_helper_could_not_delete_is_reported_and_retried` |
| Without the helper the reaper says the folders were not checked and exits 1 | `test_without_the_helper_the_host_is_not_reported_clean` |
| A container removed while being listed is not an error | `test_a_container_that_vanishes_while_listed_is_not_an_error` |
## Grading: sandbox check jobs (FR-G-02 in part; design 4.3c, 9.2)

| Requirement | Tests |
|---|---|
| Off unless enabled; the course's own check config only | `modules/grading/tests/test_check_jobs.py`: all tests |
| One check job per new version; the draft waits for every check of the run; no repository never passes a repository check | `modules/grading/tests/test_check_jobs_postgres.py`: all tests |

## Grading: sandbox run loop (FR-G-02 in part, SEC-04; design 9.2)

| Requirement | Tests in `modules/grading/tests/test_sandbox_service.py` |
|---|---|
| Off unless enabled; unsafe or missing settings stop the start; a dry run connects to nothing | `test_good_settings_load`, `test_a_missing_or_unsafe_setting_stops_the_start`, `test_a_dry_run_connects_to_nothing` |
| A failed job does not stop the loop or submit anything | `test_a_failed_job_drops_the_connection_and_the_loop_goes_on`, `test_once_says_whether_the_job_failed` |

## Grading: sandbox clone with a private CA (FR-G-02 in part, SEC-04; design 9.2.4)

| Requirement | Tests |
|---|---|
| Only the preparation container gets the CA, read-only; a file with anything but certificates is refused | `test_sandbox_docker_backend.py`: `test_only_the_preparation_container_gets_the_git_ca_read_only`; `test_sandbox_service.py`: `test_the_git_ca_file_holds_certificates_only`, `test_a_private_key_in_the_git_ca_file_is_refused` |
| The clone works where the container's user has no name | `test_sandbox_clone_helper.py`: `test_clones_where_the_user_has_no_name` |

## LTI gateway: database session store (`libs/lti/gateway/pg_sessions.py`), Release 1

**The SQL tests are skipped without `TEST_DATABASE_URL` and have not been run.**

| Behaviour | Requirement | Tests (`libs/lti/gateway/tests/test_pg_sessions.py`) |
|---|---|---|
| Only a hash of the token and no name or email are stored; a database failure allows nothing and shows no address | B3 §6, §10.1, SEC-01 | `test_what_is_stored_has_no_token_name_or_email`, `test_a_database_failure_is_a_503_that_shows_no_address` |
| A session survives a new store object, ends when idle over two hours and when ended | B3 §6, ADR 0001 OI-06 | `test_on_postgresql_a_session_survives_a_restart_and_ends` |

## Grading: FR-G-01 on the Moodle 5.3 lab, full fetch, 28 December 2026 (Release 4)

By hand on the tools VM, test data only (course DEMO-GRADING, the Week 3 task), through the queued fetch worker and the review pages.
No code changed; this records a lab result. It closes the lab gap named under "Not covered" for the fetch command and in the B4 note
above (the full grading fetch workflow, including the persisted worker path).

| Requirement | Lab result | Test(s) | Bloom level |
|---|---|---|---|
| FR-G-01, B1.3, EXT-09: the marking table is read from the assignment description | Week 3 task: 5 criteria, 100 points; Weeks 1 and 2: 2 criteria, 100 points | `test_fetch.py`, `test_fetch_cli.py` | Apply |
| FR-G-01, design §4.1: assignments that cannot be graded are skipped with the reason | a team submission, a marking workflow that is off, and a description with no marking table were each listed with why | `test_fetch.py` | Apply |
| FR-G-01, B4 R3: work already ready for release in Moodle is listed and not graded | two Week 1 learners listed "already ready for release (not written)" | `test_fetch_cli.py` | Apply |
| FR-G-01, B1.5 rule 7: a submission whose text has no labels is fetched, and the three parts are reported `field_missing` | two Week 3 learners: fetched, each part `field_missing` | `test_submission_content.py` | Apply |
| FR-G-01, design §5.4: the mentor confirms an assignment by slug before its submissions are stored | `week-3-task` confirmed on the Assignments page; the fetch then stored both Week 3 submissions | `test_fetch_job_postgres.py` | Apply |
| FR-G-01, design §5.2: a real fetch queues the fetch worker, which stores | fetch jobs Done on attempt 1 of 5; the Submissions page lists the rows as "Fetched" | `test_fetch_job_postgres.py` | Apply |

**Verified on the lab, 28 Dec 2026:** the rows above, read from the dry-run output and the Assignments, Submissions and Status pages
(screenshots kept by the owner; no addresses or credentials in this file).

**Seen the same day, belongs to other requirements:** the similarity job ran and finished (FR-G-04; with no report text the fingerprint is
`not_checked`). The drafts, the review and the write-back are in the next section.

**FR-G-01 is complete** (owner's statement, 30 December 2026; the guide decides at the gate). Not seen on Week 3 data: the repository and demo
parts (the Week 3 task has no check that reads them, so the texts carried only a `Report:` section); they were found on Week 1 and Week 2
submissions in the dry run.

## Grading: Week 3 drafts, review and write-back on the Moodle 5.3 lab, 28 December 2026 (FR-G-03, FR-G-05, FR-G-06, Release 4)

By hand on the tools VM and in the review pages, test data only, the free Gemini key (`gemini-3.5-flash-lite`), no billing set up on that
key's project. No code changed in this entry. The Week 3 submissions were resubmitted with a `Report:` line, fetched again, and drafted.

| Requirement | Lab result | Test(s) | Bloom level |
|---|---|---|---|
| FR-G-03, design §4.3d: the draft worker makes one hosted model call per version, through the spending guard and the call log | three Week 3 versions drafted (Moodle users 14, 15, 16), each "4 flagged, 1 unavailable"; `shared.model_calls` has an `ok` row with token counts for each | `test_draft_job_postgres.py` | Apply |
| FR-G-03, design §4.3d: a criterion whose check has no result is left out of the call and stored `unavailable` (`checks_not_run`), never guessed | Reflection (its `word_count` check has no result in this build): "No draft: decide yourself, its checks have not run" | `test_draft_job_postgres.py` | Apply |
| FR-G-05, PRD A7 rule 5: every draft shows quoted evidence from the learner's own text and is flagged for the mentor | evidence lines quoted exactly from the submission; judgement-only criteria show "Needs attention" | `test_web_review_route_postgres.py` | Apply |
| FR-G-05, FR-G-06: nothing is written until the mentor approves; the page shows exactly what would be written | "What would be written to Moodle": total 100/100 and the feedback per criterion, the mentor's own mark and text for Reflection | `test_web_review_route_postgres.py`, `test_web_write_route_postgres.py` | Apply |
| FR-G-06, PRD A7 rule 1: an approved grade is written as a draft, ready for release, never released | Moodle grading table, Learner A: grade 100/100, marking workflow state "Ready for release", final grade empty | `test_write_job_postgres.py` | Apply |
| FR-G-06: the mentor undoes the write in Moodle | grade, feedback and workflow state cleared; "Not marked"; the learner's online text unchanged | (manual) | Apply |

**Verified on the lab, 28 Dec 2026:** the rows above, from the review pages, the Status page, `shared.model_calls` and the Moodle grading table
(screenshots kept by the owner; no addresses, keys or credentials in this file).

**Seen on the way (not requirement results):**

- **Provider capacity.** Gemini answered some requests with HTTP 503 "high demand" (one of six direct calls with the same input). A failed hosted
  call has no recorded cost, so `shared.hosted_unreconciled_attempts()` became 1 and the guard refused every later hosted call
  (`UnreconciledSpend`, shown as `model_log_unavailable`) until the owner of the shared schema recorded a reconciliation
  (`shared.hosted_reconciliation`) after checking that the key's project has no billing. This happened three times that day. This is the
  documented strict rule (model interface README); a 503 is known not to be billed, so a question for the guide is whether such a status
  may be left out of the rule.
- **A failed draft job cannot be retried from the pages** (no Retry for a failed draft job; redraft needs a drafted version). The three
  jobs were put back in the queue by hand with the owner's account, which is not a documented operation.
- **Compose.** The draft worker did not receive the hosted settings until #634, and the lab's own `compose.tools.yaml` (not in the
  repository) needs an entry for `grading-worker-draft` to put it on the database network, as for the other Grading services.
- **Resubmission.** A Week 3 text that has no `Report:` line has no excerpt, so every judgement-only criterion is `no_evidence`
  ("Nothing to judge it on") and the model is not called; the first drafts on 28 Dec were exactly that.

**NOT VERIFIED:** a write for Moodle users 15 and 16; an undo by LearnOps itself (none exists); a hosted run on a billed key; a result for the
`word_count` check, so Reflection stays "decide yourself" for every learner until a worker runs it.

## SEC-04: sandbox test repositories (design 9.2; T43 to T55)

The repositories are inputs for the security tests. **None of those tests has been run.**

| Behaviour | Tests (`modules/grading/tests/test_sandbox_repos.py`) |
|---|---|
| Every sample is written with stable commit ids; `--check`, `--dry-run` and no overwrite | `test_every_sample_is_written_and_passes_check`, `test_check_notices_a_missing_or_different_repository`, `test_dry_run_writes_nothing_and_an_existing_folder_is_not_overwritten` |
| `--check` reads every object; a payload counts only the refusal or cap it tests | `test_check_reads_the_objects_and_not_only_the_head`, `test_the_disk_payload_counts_only_a_full_capped_volume`, `test_the_process_payload_counts_only_the_process_limit`, `test_the_inode_payload_counts_only_a_full_capped_volume`, `test_the_privilege_payload_counts_only_a_refusal` |
| Symlinks and the submodule entry are kept; payloads refuse to run outside `/work` | `test_links_and_the_submodule_keep_their_git_kinds`, `test_a_payload_refuses_to_run_outside_the_sandbox` |

## LTI gateway container (`libs/lti/Dockerfile`, `compose.gateway.yaml`), Release 1

| Behaviour | Requirement | Tests (`libs/lti/tests/test_gateway_container.py`) |
|---|---|---|
| Listens on loopback only and believes forwarded headers from the local proxy only | SEC-01, OPS-01 | `test_it_listens_on_loopback_and_believes_only_the_local_proxy` |
| No raw access log, not root | OPS-04 (access log), SEC-01 | `test_no_raw_access_log_and_not_root` |
| The image installs the requirements and holds every shared library the gateway imports | OPS-01 | `test_the_image_holds_what_the_gateway_imports` |
| Settings and the CA certificate come from outside the repository | A7 rule 3, OPS-02 | `test_compose_takes_the_settings_and_the_ca_from_outside_the_repository` |

## The lecture player page (FR-X-02 and FR-X-03, part), Release 6

Tests in `modules/video/frontend/src/pages/player.test.tsx`, against made-up answers of the player route. Not run in
a real browser or on the lab, so FR-X-02 and FR-X-03 are not met. Demo step: none yet. Bloom level: Apply.

| What is checked | PRD | Test |
|---|---|---|
| Two tracks offer six layouts and only the screen has sound; one track plays `main` alone | FR-X-02, FR-X-03 | `two tracks offer six layouts, start in dual, and only the screen has sound`, `one track plays main alone with no layout buttons` |
| The layout is remembered per course | FR-X-03 | `the chosen layout is kept for this course only` |
| Play, pause and seek reach both videos; a failed track leaves the other playing | FR-X-02, C6.8 | `play, pause and seek reach both videos`, `a failed camera leaves the slides playing and says so`, `a failed screen track falls back to the main video` |
| A draft is labelled, errors are shown, and the link appears only when the route answers | C-09, UI-05 | `an unapproved lesson is labelled a draft`, `the server's message is shown when the lesson cannot be played`, `the lesson page links to the player only when the route answers` |

## `libs/h5p` question-set writer (FR-V-14, part), Release 5

Tests in `libs/h5p/tests/test_question_set.py`. No module calls the library yet, so FR-V-14 itself is
not met. Demo step: upload a written file to an H5P activity on the lab Moodle 5.3 and answer it.
Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| The file holds `h5p.json` and `content/content.json` and no library folder | B7, decision 0008 | `test_the_file_holds_only_the_two_documents_and_no_library_folder` |
| The question set version matches the B7 pin; `H5P.MultiChoice` 1.16 as checked in the lab | B7 | `test_versions_match_the_b7_pin_and_the_lab_check` |
| Order is kept and each question has exactly one correct answer | B7, FR-S-12 | `test_each_question_keeps_its_order_and_has_one_correct_answer`, `test_a_question_without_exactly_one_clear_answer_is_refused`, `test_a_set_needs_a_title_and_a_question` |
| Model text is written as text, never HTML | FR-V-14 design 15.7 | `test_model_text_is_written_as_text_never_html` |
| The explanation is shown with the correct answer only | FR-S-12 review card | `test_the_explanation_is_shown_with_the_correct_answer_only` |
| Same input, same bytes; question ids differ | — | `test_the_same_input_gives_the_same_bytes_and_distinct_ids` |

## `libs/h5p` drag-and-drop writer (FR-S-12, slice 5), Release 5

Tests in `libs/h5p/tests/test_drag_and_drop.py` and `test_drag_and_drop_models.py`. No module calls the writer yet (the
approve route is slice 3b-iii), and a file it wrote has not been tried on a Moodle site, so FR-S-12 is not met. Demo step:
upload a written file to an H5P activity on the lab Moodle 5.3 and drag the items. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| The input models: two to eight pairs, three to eight steps, no repeated item, target or step, the model task's text limits | B7, design 15.3 | `test_drag_and_drop_models.py` |
| The file holds `h5p.json` and `content/content.json` and no library folder; it is a question set that lists the DragQuestion libraries | B7, decision 0008 | `test_the_file_holds_only_the_two_documents_and_no_library_folder`, `test_the_set_is_a_question_set_and_lists_the_drag_question_libraries` |
| Each question, element and drop zone has the fields of the lab Moodle's hand-made file | B7, design 15.6 | `test_each_question_has_the_fields_the_lab_file_has` |
| Every item is marked correct on its own target; steps go on zones Step 1 to n in order | B7, FR-S-12 | `test_every_item_is_marked_correct_on_its_own_target`, `test_steps_go_on_zones_named_step_1_to_n_in_their_right_order` |
| Items are never laid out in answer order; the bytes and ids are the same for the same input | FR-S-12 | `test_the_items_are_not_laid_out_in_their_answer_order`, `test_two_items_are_swapped_not_left_in_place`, `test_the_same_input_gives_the_same_bytes_and_ids`, `test_ids_differ_between_exercises_and_inside_one` |
| Text is written as text, never as markup; titles lose `<` and `>` | A13, design 15.7 | `test_text_is_written_as_text_never_as_markup` |
| Boxes stay inside the canvas and do not overlap; the canvas grows with the rows | design 15.6 | `test_the_boxes_stay_inside_the_canvas_and_do_not_overlap`, `test_a_taller_set_gets_a_taller_canvas` |
| Nothing is written to disk | B7 R5 | `test_nothing_is_graded_or_written_to_disk` |

## FR-V-14 checkpoint cues (part): the activity idnumber and the `cues.json` builder, Release 5

Pure code in `modules/video/video/checkpoints/cues.py` (design 15.3). No command, job or page calls it yet, so
FR-V-14 is not met. Demo step: none yet. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| The idnumber is `cp-<module>-<lesson>-r<revision>-<chapter>`, or `cp-live-<cohort>-<nn>-r<revision>-<chapter>` for a live class, built from the folder numbers | B1.2 rule 6, design 15.3 | `test_the_idnumber_is_built_from_the_folder_numbers_the_revision_and_the_chapter`, `test_every_idnumber_follows_b1_2_rule_6` |
| A new revision, lesson or chapter never reuses an idnumber | B1.2 rule 6 | `test_a_new_revision_never_reuses_an_idnumber`, `test_two_lessons_of_one_course_get_different_idnumbers` |
| A name that is not a B6 lesson folder, a bad revision or a chapter outside 1 to 99 is refused with a message | UI-05, B6.1 | `test_a_lesson_id_that_is_not_a_b6_folder_is_refused_with_a_message`, `test_a_revision_must_be_a_whole_number_from_1`, `test_a_chapter_number_must_be_a_whole_number_from_1_to_99` |
| A supplied chapter number outside 1 to 99, or an idnumber that does not end in its own chapter's two digits, builds nothing | B6.1, design 15.3 | `test_a_supplied_chapter_number_must_be_a_whole_number_from_1_to_99`, `test_chapter_2_with_an_idnumber_that_ends_in_another_chapter_is_refused`, `test_a_mismatch_builds_nothing_even_when_other_chapters_are_fine` |
| One cue per approved chapter at its end: `h5p`, the idnumber, the label `Check: <title>`, never required | FR-V-14, B6.2 | `test_a_cue_sits_at_the_end_of_its_chapter_and_names_the_activity`, `test_a_checkpoint_cue_can_always_be_skipped`, `test_the_label_is_the_chapter_title_on_one_line` |
| Nothing approved gives an empty list; cues come in time order | B6.2 | `test_no_approved_chapter_gives_an_empty_list_that_is_a_valid_cues_file`, `test_cues_come_in_time_order_whatever_the_order_given` |
| The result passes the B6 cue schema and the video length; a chapter past the end builds nothing | B6.2 | `test_the_result_is_valid_against_the_b6_cues_schema_and_the_duration`, `test_a_chapter_ending_after_the_video_is_refused_and_nothing_is_built`, `test_a_cue_at_exactly_the_end_of_the_video_is_allowed` |
| Bad times, a missing title, a repeated chapter or idnumber are refused; messages hold no title | UI-05, C-02 | `test_a_time_that_is_not_a_time_is_refused`, `test_a_chapter_without_a_title_is_refused`, `test_the_same_chapter_twice_is_refused`, `test_the_messages_say_what_to_do_and_never_hold_a_title` |

## FR-G-02 (part): sandbox worker core (design 9.2.2, 9.2.5)

Tested with a fake container runtime; **no container was run** and T27 to T57 are not run.

| Behaviour | Tests (`modules/grading/tests/test_sandbox_runner.py`) |
|---|---|
| Step order, results per check, README scrubbed | `test_a_job_runs_in_order_and_only_what_passed_counts_as_a_pass` |
| A failed step runs no learner code and still cleans up; runtime failure and lost lease submit nothing | `test_a_failed_step_runs_no_learner_code_and_still_cleans_up`, `test_a_runtime_failure_submits_nothing_and_cleans_up`, `test_a_lost_lease_submits_nothing` |
| An unconfirmed cleanup submits nothing | `test_an_unconfirmed_cleanup_submits_nothing` |
| Limits, surviving processes, unknown image, command or check are never a pass | `test_a_limit_beats_exit_code_zero`, `test_a_process_that_survives_stops_the_later_commands`, `test_an_unknown_image_or_command_or_check_is_an_error_not_a_pass`, `test_the_total_time_stops_the_remaining_commands` |
| Against the real database functions as the sandbox role | `test_a_queued_job_ends_done_with_one_row_per_check` (`test_sandbox_runner_postgres.py`) |

## FR-V-14 checkpoint review cards (part): the front-end component, Release 5

Component `CheckpointCards` in `modules/video/frontend/src/pages/CheckpointCards.tsx` (design 15.5). It takes its data and its actions as properties and is not yet on the lesson page or tied to a route, so FR-V-14 is not met. Demo step: none yet. Bloom level: Evaluate.

| What is checked | PRD | Test (`checkpoints.test.tsx`) |
|---|---|---|
| With no cards it says how to draft them | UI-05 | `with no cards it says how to draft them and offers the draft button` |
| A card shows the chapter, its state and every question as editable text | FR-V-14 | `a draft card shows the chapter, its state and every question as editable text` |
| Model text is shown as text, never as markup | SEC-05, design 15.7 | `model text is shown as text, never as markup` |
| Saving sends only that chapter's edited questions; a question can be dropped | FR-V-14 | `saving sends the edited questions of that chapter only`, `a question can be dropped, and the rest is saved` |
| No approval with unsaved edits; approve one chapter or all drafts | FR-V-14, A7 rule 5 | `a card cannot be approved while it has unsaved edits, and says so`, `approving one chapter and approving all drafts send what they say` |
| Approved, stale and dropped cards are read-only and can be drafted again | design 15.4 | `an approved card is read-only and can be drafted again`, `a stale card says it was made for an earlier version and offers no approval`, `a dropped card says so and can be drafted again` |
| The download needs an approved chapter and tells the mentor to set the grade type to None | design 15.10 A2 | `the download is refused until a chapter is approved, and then tells the grade type` |
| A failed action shows an alert and keeps the edits; every field has a label | UI-05, UI-03 | `an action that fails shows its message as an alert and keeps the edits`, `each card is a labelled region and every field has a label` |

## FR-V-14 checkpoint download (part): the zip of `.h5p` files and the `course.yaml` fragment, Release 5

Pure code in `modules/video/video/checkpoints/download.py` (design 15.5, 15.6). No route calls it yet, so
FR-V-14 is not met. Demo step: none yet. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| The zip holds one `.h5p` file per approved chapter under `checkpoints/` and the fragment, nothing else, with relative names only | B7, C-08 | `test_the_zip_holds_one_h5p_file_per_chapter_and_the_fragment`, `test_nothing_in_the_zip_is_outside_the_checkpoints_folder_except_the_fragment`, `test_no_url_and_no_full_path_is_written` |
| Each file is a question set with the chapter's questions, titled `Check: <chapter title>` | B7, FR-V-14 | `test_each_h5p_file_is_a_question_set_with_its_questions`, `test_the_activity_title_is_check_and_the_chapter_title` |
| Every entry is an ungraded `h5p` activity that names its file and is valid against the B1 activity schema | B1.2, B7 R1 | `test_every_entry_is_an_ungraded_h5p_activity_that_names_its_file`, `test_every_entry_is_valid_against_the_b1_activity_schema` |
| Entries are in chapter order and the fragment says where they go (directly after the Page that embeds the video) | B7 decision 11 | `test_the_entries_are_in_chapter_order_whatever_the_order_given`, `test_the_fragment_says_where_the_activities_go` |
| A title with YAML characters comes back the same; model text with markup is never written as markup | SEC-05, design 15.7 | `test_a_title_with_yaml_characters_comes_back_the_same`, `test_model_text_with_markup_is_not_written_as_markup` |
| Nothing approved, a repeated chapter or idnumber, a bad idnumber, no usable title or no questions builds nothing; messages hold no title | UI-05, C-09 | `test_nothing_approved_gives_no_download`, `test_the_same_chapter_or_idnumber_twice_is_refused`, `test_an_idnumber_that_breaks_the_rule_is_refused`, `test_a_chapter_without_a_usable_title_is_refused`, `test_a_refusal_builds_nothing_and_never_holds_a_title` |
| The same chapters always give the same bytes | B7 R5 | `test_the_same_chapters_give_the_same_bytes` |
| The image holds `libs/h5p` | OPS-02 | `test_every_shared_library_the_module_imports_is_in_the_image` |
| A chapter number outside 1 to 99, or an idnumber that does not end in its own chapter's two digits, builds nothing | B6.1, design 15.3 | `test_a_supplied_chapter_number_must_be_a_whole_number_from_1_to_99`, `test_chapter_2_with_an_idnumber_that_ends_in_another_chapter_is_refused`, `test_a_mismatch_builds_nothing_even_when_other_chapters_are_fine` |

## FR-V-14 checkpoint storage (part): migration `0006_checkpoint`, Release 5

The table that holds drafted checkpoint questions (design section 15.4). Nothing reads or writes it yet,
so FR-V-14 is not met. Demo step: none yet. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| The table has the columns of the design, `uuid` id and `timestamptz` times | FR-V-14, design 15.4 | `test_every_column_of_the_design_is_present_and_no_other`, `test_primary_key_is_a_generated_uuid`, `test_every_time_is_timestamptz` |
| One row per lesson, revision and chapter; a lesson with checkpoints cannot be deleted | design 15.4 | `test_a_checkpoint_is_unique_per_lesson_revision_and_chapter`, `test_a_lesson_with_checkpoints_cannot_be_deleted` |
| The state is `draft`, `approved`, `dropped` or `stale`; a new row is a draft; an approved row names who approved it and when | C-09, design 15.4 | `test_every_state_list_is_a_check_with_exactly_the_design_values`, `test_a_checkpoint_defaults_to_a_draft_with_an_empty_list`, `test_a_checkpoint_that_breaks_a_rule_is_refused` |
| The `idnumber` follows B1.2 rule 6; questions are a JSON list; revision starts at 1 and the chapter number is 1 to 99 (two digits in the idnumber); times are in order | B1.2, B7 | `test_questions_are_a_json_array_and_the_idnumber_follows_b1_2_rule_6`, `test_numbers_and_times_of_a_checkpoint_are_sane` |
| The job kind and step name checks accept `checkpoints` | design 15.4 | `test_0006_widens_the_job_kind_and_step_name_checks_with_checkpoints`, `test_every_state_of_the_design_list_is_accepted` |
| The down migration deletes the `checkpoints` steps and jobs first, then narrows the checks and drops the table, also with data in them | OPS-07, design 15.4 | `test_0006_down_deletes_the_checkpoint_rows_before_it_narrows_the_checks`, `test_down_with_checkpoint_rows_removes_them_and_narrows_the_checks` |

## FR-V-14 checkpoint question drafting (part), Release 5

Tests in `modules/video/tests/checkpoints/test_checkpoint_step.py`, with the fake model only. No
command, job or page calls it yet, so FR-V-14 is not met. Demo step: none yet. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| Only the chapter's speech is sent, in time order, condensed when too long | FR-V-14, C-02 | `test_the_model_gets_only_this_chapters_speech_in_time_order`, `test_a_chapter_with_no_speech_stops_before_the_model`, `test_a_long_chapter_is_condensed_to_the_budget` |
| Output is checked against a schema and retried once | PRD B5.2 | `test_good_output_becomes_questions`, `test_output_that_breaks_the_schema_is_retried_once`, `test_output_that_stays_wrong_fails` |
| Unusable questions are left out; error messages hold no model text | C-09, UI-05 | `test_an_unusable_question_is_left_out`, `test_no_usable_question_stops_without_showing_model_text`, `test_sql_and_html_in_a_question_stay_as_text` |
| Question count and input budget are settings | OPS-02, design 15.5 | `test_no_more_than_the_asked_number_is_kept`, `test_the_question_count_setting`, `test_a_bad_question_count_is_refused`, `test_the_input_budget_setting_has_its_own_name_and_default` |

## FR-V-14 checkpoint question checks (part), Release 5

`modules/video/video/checkpoints/questions.py` (design 15.5): the checks on questions a mentor edited, before they are saved. No route calls it yet, so FR-V-14 is not met. Demo step: none yet. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| Edited questions are trimmed, limited as the model's answer is, refused when they hold a link, repeat an answer or are not in the form; messages name the question and never quote it | C-09, UI-05 | `test_good_questions_come_back_trimmed_and_in_order`, `test_a_question_that_cannot_be_used_is_refused_with_a_message`, `test_a_link_in_any_field_is_refused`, `test_the_message_never_holds_the_text_that_was_refused` |
| An empty list is allowed (every question dropped); markup stays text; the input is not changed | design 15.5, 15.7 | `test_an_empty_list_is_allowed_and_means_every_question_was_dropped`, `test_markup_is_kept_as_text_because_every_place_that_shows_it_escapes_it`, `test_the_input_is_not_changed` |

## FR-V-14 checkpoint repository (part), Release 5

The SQL the drafting command will use (`modules/video/video/checkpoints/repository.py`, design 15.4), tested on PostgreSQL 16 (skipped without `TEST_DATABASE_URL`). No command, job, route or page calls it yet, so FR-V-14 is not met. Demo step: none yet. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| The SQL finds an approved lesson, saves and replaces a draft, never replaces an approved row, audits without lesson text, removes the rows; the lesson is checked again under a lock when saving, and only drafts can be written | OPS-06, design 15.4 | `test_an_approved_ready_lesson_is_found_and_others_are_not`, `test_a_draft_is_saved_and_read_back`, `test_an_approved_row_is_never_replaced`, `test_a_save_writes_one_audit_entry_without_lesson_text`, `test_remove_deletes_every_row_of_the_lesson_and_counts_them`, `test_a_lesson_that_stopped_being_eligible_after_the_lookup_is_not_written`, `test_save_draft_takes_no_state_so_only_drafts_can_be_written` |

## FR-V-14 checkpoint review service (part): approve, edit, `cues.json` and the stale rule, Release 5

`modules/video/video/checkpoints/service.py` (design 15.4 and 15.5), tested on PostgreSQL 16, and the stale rule in `video/approval/core.py`. Nothing creates the service in the running app yet (the wiring and the `FEATURE_CHECKPOINTS` flag are a later pull request), so FR-V-14 is not met. Demo step: none yet. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| A draft is never in `cues.json`; approving one chapter or all writes only approved chapters' cues, with the title in `chapters.json` now, valid against B6 and within the video length | C-09, B6.2, design 15.4 | `test_a_draft_is_never_in_cues_json`, `test_approving_one_chapter_writes_only_its_cue_with_the_current_title`, `test_approving_all_drafts_writes_every_cue_in_time_order`, `test_a_cue_that_cannot_be_valid_rolls_the_approval_back` |
| Approving twice changes nothing the second time | design 15.5 | `test_approving_twice_changes_nothing_the_second_time` |
| Editing an approved chapter makes it a draft and takes its cue away; dropping every question makes it `dropped`; a dropped or stale chapter cannot be approved or edited | design 15.2, 15.4 | `test_editing_an_approved_chapter_makes_it_a_draft_and_takes_its_cue_away`, `test_dropping_every_question_makes_the_chapter_dropped_and_it_cannot_be_approved`, `test_a_stale_chapter_cannot_be_edited_or_approved` |
| A mentor of another course gets not found and changes nothing; a lesson that is not approved cannot have its questions approved | design 15.5 | `test_a_mentor_of_another_course_gets_not_found_and_changes_nothing`, `test_a_lesson_that_is_not_approved_cannot_have_its_questions_approved` |
| Approving a re-processed version makes the questions stale and leaves an empty `cues.json` | design 15.4 | `test_approving_a_re_processed_version_makes_the_questions_stale`, `test_approving_a_first_run_leaves_the_questions_as_they_are` |
| Every approve and edit is audited without lesson text | OPS-06 | `test_every_approve_and_edit_is_audited_without_lesson_text` |
| `cues.json` never shows approvals that did not commit: a commit that fails after the file was written puts the old file back; if that fails too, the next change rewrites it from the database | design 15.4, OPS-06 | `test_a_commit_that_fails_after_the_file_was_written_puts_the_old_cues_back`, `test_a_commit_that_fails_after_an_edit_keeps_the_approved_cue_in_the_file`, `test_after_a_failed_commit_the_next_approval_works_and_the_file_matches_the_database`, `test_if_the_old_file_cannot_be_put_back_the_next_change_rewrites_it_from_the_database`, `test_a_failed_put_back_is_reconciled_by_the_next_edit_of_a_draft_row`, `test_an_edit_that_drops_a_draft_row_also_reconciles_the_file` |

## FR-V-14 checkpoint drafting command (part), Release 5

`python -m video.checkpoints` in `modules/video/video/checkpoints/` (design 15.2 and 15.5), tested with the fake model, a fake store and a fake repository, and the SQL on PostgreSQL 16. No worker job, route or page calls it yet, and the approval routes are not built, so FR-V-14 is not met. Demo step: none yet. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| Off unless `FEATURE_CHECKPOINTS=true`; the message says what to set | EXT-05, UI-05 | `test_it_is_off_unless_the_flag_is_true`, `test_the_flag_message_says_what_to_set`, `test_the_flag_check_reads_only_the_exact_word_true` |
| Every chapter is drafted as a draft, with its times, title and idnumber; the model gets only that chapter's speech | FR-V-14, C-09, B1.2 | `test_every_chapter_is_drafted_and_stored_as_a_draft`, `test_the_model_gets_only_the_speech_of_the_chapter_it_drafts`, `test_one_chapter_can_be_drafted_alone` |
| Drafting again replaces the draft; approved chapters are kept; stale rows start the next revision | design 15.4 | `test_drafting_again_replaces_the_draft_of_the_same_revision`, `test_an_approved_chapter_is_not_drafted_again_here`, `test_a_whole_lesson_run_keeps_the_approved_chapters_and_drafts_the_rest`, `test_stale_rows_start_the_next_revision` |
| One chapter's failure leaves the others; only an approved lesson is drafted | design 15.2 | `test_a_chapter_that_fails_leaves_the_others_and_the_exit_code_says_so`, `test_a_provider_failure_on_one_chapter_does_not_stop_the_others`, `test_a_model_error_at_the_top_level_shows_only_its_type`, `test_a_broken_chapters_file_is_refused_without_quoting_it_or_its_path`, `test_the_command_line_can_turn_off_what_the_config_turned_on`, `test_the_command_line_can_turn_on_what_the_config_turned_off`, `test_the_dry_run_names_the_revision_it_would_use`, `test_a_model_setting_error_on_a_chapter_is_recorded_and_the_rest_are_tried`, `test_only_an_approved_lesson_is_drafted`, `test_an_unknown_lesson_is_refused` |
| `--dry-run`, `--check`, `--remove` and `--config` follow the CLI rules; messages hold no lesson text | PRD A7 rule 9, UI-05 | `test_a_dry_run_calls_no_model_and_writes_nothing`, `test_check_reports_a_chapter_without_questions`, `test_remove_deletes_the_lessons_rows`, `test_remove_with_dry_run_deletes_nothing`, `test_remove_works_even_when_the_lesson_is_no_longer_approved_or_ready`, `test_remove_does_not_open_the_media_store`, `test_a_config_file_gives_the_options`, `test_no_message_holds_lesson_text` |
| Bad lesson names, chapter numbers, chapter files and settings are refused before any model call | B6.1, OPS-02 | `test_a_name_that_is_not_a_lesson_folder_is_refused`, `test_a_chapter_that_does_not_exist_is_refused`, `test_more_than_99_chapters_are_refused`, `test_a_bad_question_count_stops_before_any_call` |

## FR-V-14 checkpoint review routes (part), Release 5

`GET /lessons/{id}/checkpoints`, `PATCH /lessons/{id}/checkpoints/{chapter}` and `POST /lessons/{id}/checkpoints/approve` (design 15.5), tested with a fake service. Nothing builds the real service yet, so the routes are in the app only when a service is given and FR-V-14 is not met. Demo step: none yet. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| Every change needs the CSRF check; no session is 401; a learner is refused; a lesson id that is not a UUID is 404; a bad chapter or body is 422 | SEC-09, EXT-07 | `test_a_change_without_the_csrf_header_is_refused_and_nothing_runs`, `test_no_session_is_a_401`, `test_a_learner_is_refused_and_nothing_runs`, `test_a_chapter_outside_1_to_99_is_refused_before_the_service`, `test_a_bad_approve_body_is_422` |
| A mentor and an administrator can read the cards; an edit and an approve pass the chapter and the questions on; a refusal keeps its status and message, with no caching | design 15.5, UI-05 | `test_a_mentor_and_an_administrator_can_read_the_cards`, `test_an_edit_passes_the_chapter_and_the_questions`, `test_approving_one_chapter_and_approving_all`, `test_a_refusal_from_the_service_is_shown_with_its_status_and_message` |
| The routes are not there when no service is given | EXT-05 | `test_the_routes_are_not_there_when_the_feature_is_off` |

## FR-G-02 (part): the check config reader refuses links and big files, and says why (design 4.3(c), Q33)

`SandboxChecks.config()` (#678) read any file at the course's path, followed links, read a whole oversize file before the parser
cut it, and logged only a generic warning, so a broken file looked the same as no file. Now a link or a folder is refused, an
oversize file is not opened, a file that is not UTF-8 is refused, and the log names the field to fix without a value from the file.
No file is no longer a warning. The evidence text a mentor sees says the course has no *usable* check configuration. Course names
are handled as before (`T&amp;1` still finds `T&1.yaml`). Tests in `modules/grading/tests/test_check_jobs.py`. Demo step: none yet.
Bloom level: Apply.

| What is checked | PRD | Test |
|---|---|---|
| A link, a folder and an oversize file are refused; an oversize file is never opened | SEC-04, FR-G-02 | `test_a_link_is_not_followed`, `test_a_folder_in_place_of_the_file_is_refused`, `test_a_file_over_the_limit_is_refused_and_the_log_says_so`, `test_a_file_over_the_limit_is_not_even_opened` |
| A file that is not UTF-8 is refused; a broken file is logged with its field and never a value | SEC-04, C-09 | `test_a_file_that_is_not_utf8_is_refused_and_the_log_says_so`, `test_a_broken_file_is_logged_with_the_field_to_fix_and_never_a_value` |
| No file is not a warning; the mentor's text says "usable" and names the operator | UI-05 | `test_a_course_without_a_file_is_not_a_warning`, `test_the_mentor_is_told_the_check_file_may_be_unusable_not_only_missing` |
## FR-V-14 checkpoint drafting job (part): the queue function and the worker, Release 5

`modules/video/video/checkpoints/jobs.py` (design 15.2, OPS-10), called from the worker's poll, with `FEATURE_CHECKPOINTS` and the two settings passed to `video-worker` in `compose.yaml`. Nothing queues it from a route yet, so FR-V-14 is not met. Demo step: none yet. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| Queueing adds one `checkpoints` job for a ready, approved lesson, audited; one chapter is kept in the job; a second press of the same scope gives the same job, and a different scope (all chapters against one, or another chapter) gets its own; a lesson that is not ready, not approved, removed or unknown is refused | OPS-10, OPS-06, design 15.2 | `test_queueing_adds_one_checkpoints_job_and_audits_it`, `test_a_chapter_is_kept_in_the_job_and_a_bad_chapter_is_refused`, `test_a_lesson_that_is_not_ready_and_approved_cannot_be_queued`, `test_a_removed_or_unknown_lesson_cannot_be_queued`, `test_pressing_the_button_twice_for_the_same_scope_gives_the_same_job`, `test_a_chapter_request_is_not_taken_for_a_queued_all_chapters_job`, `test_an_all_chapters_request_is_not_taken_for_a_queued_chapter_job`, `test_a_running_job_of_the_same_scope_is_returned_and_of_another_is_not`, `test_a_finished_job_does_not_stop_a_new_one` |
| The worker drafts every chapter, or the one the job names, and records the job, its step and the audit entries; the pipeline never takes a checkpoints job and the worker never takes a process job | OPS-10, OPS-06 | `test_the_worker_drafts_every_chapter_and_records_the_job`, `test_one_chapter_only_when_the_job_names_it`, `test_nothing_due_means_false`, `test_a_process_job_is_never_taken_and_a_checkpoints_job_is_not_taken_by_the_pipeline` |
| A chapter that fails, a lesson that stopped being approved, an unexpected error and a lost worker fail the job with chapter numbers or an error type only, never lesson text | C-09, UI-05, OPS-06 | `test_a_chapter_that_cannot_be_drafted_fails_the_job_with_numbers_only`, `test_a_lesson_that_stopped_being_approved_fails_the_job_and_drafts_nothing`, `test_an_unexpected_error_keeps_only_its_type`, `test_a_job_the_worker_lost_is_failed_and_the_lesson_is_untouched` |
| Off unless `FEATURE_CHECKPOINTS=true`: the poll touches no checkpoint job otherwise, and with it on recovers stale jobs and runs the due ones; Compose passes the flag and the two settings | EXT-05, OPS-01 | `test_a_poll_runs_checkpoint_jobs_only_when_the_flag_is_on`, `test_a_poll_touches_no_checkpoint_job_unless_the_flag_is_on`, `test_a_poll_with_the_flag_on_recovers_stale_checkpoint_jobs_and_runs_due_ones`, `test_the_worker_passes_the_setting_with_the_codes_default`, `test_the_worker_passes_the_checkpoint_settings_empty_so_the_code_default_applies` |

| A job of one lesson never runs while another job of that lesson runs (an all-chapters job and a one-chapter job take turns); other lessons run together; two workers asking at once take only one job | OPS-10, design 15.4 | `test_two_jobs_of_one_lesson_never_run_at_the_same_time`, `test_jobs_of_different_lessons_run_together`, `test_two_workers_asking_at_once_cannot_both_take_a_job_of_one_lesson` |
| The worker renews its lease before each chapter, so a long job is not recovered; a worker that lost its job stops, saves no draft and does not overwrite the recovery's failure (the save checks ownership under a lock the recovery has to wait for) | OPS-10, design 15.4 | `test_a_heartbeat_keeps_the_job_and_says_no_after_the_job_was_lost`, `test_a_long_running_job_stays_owned_because_every_chapter_renews_it`, `test_a_worker_that_lost_its_job_cannot_save_a_draft_or_finish_the_job`, `test_a_job_that_was_lost_is_not_saved_over_even_when_the_save_races_the_recovery` |


## FR-V-14 checkpoint review wiring (part): the service in the web app behind the flag, Release 5

`modules/video/video/web.py` builds `PostgresCheckpoints` from the environment when `FEATURE_CHECKPOINTS=true`, and `compose.yaml` passes the flag to `video-web` (off by default). The draft and download routes and the page are later pull requests, so FR-V-14 is not met. Demo step: none yet. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| Without the flag (unset, empty, `false`, `yes`, `1`, `on`) the checkpoint routes do not exist; with `true` (any case, spaces) they use the service built from the environment | EXT-05 | `test_without_the_flag_there_are_no_checkpoint_routes`, `test_with_the_flag_the_routes_use_the_service_built_from_the_environment` |
| The web app and the command agree on what turns the flag on | EXT-05 | `test_the_web_app_and_the_command_agree_on_what_turns_the_flag_on` |
| Building the service connects to nothing and opens no media folder; Compose passes the flag to `video-web`, default `false` | OPS-01, OPS-02 | `test_the_service_is_built_without_connecting_or_opening_the_media_folder`, `test_compose_passes_the_flag_to_the_web_service_off_by_default` |

## FR-V-14 checkpoint download route (part), Release 5

`GET /lessons/{id}/checkpoints/download` and `PostgresCheckpoints.download` (design 15.5 and 15.6), using the zip builder `download.py` (#669). The page does not call it yet and the draft route is another pull request, so FR-V-14 is not met. Demo step: none yet. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| The zip holds only approved chapters and the fragment; an edited, dropped or stale chapter leaves it; the same chapters give the same bytes; titles are the ones now in `chapters.json` | design 15.5, C-09, B7 | the download tests in `test_checkpoint_service_postgres.py` (live) |
| Nothing approved is refused in words (409); another course's mentor gets not found | UI-05, EXT-07 | the same file |
| The route is a read (no CSRF header), sent as a `no-store` attachment; a learner, no session and a bad lesson id are refused before the service; a refusal keeps its status and message | SEC-09, EXT-07 | the download tests in `test_checkpoint_routes.py` |

## FR-V-14 checkpoint draft route (part), Release 5

`POST /lessons/{id}/checkpoints/draft` in `modules/video/video/checkpoints/routes.py` and `PostgresCheckpoints.draft` in `service.py`: queues the drafting job with `queue_drafting`; no model call in the request (design 15.2, 15.5).

| What is checked | PRD | Test |
|---|---|---|
| The route passes the chapter or none, needs the CSRF header, refuses a learner and a bad body (422), keeps a refusal's status and words, and is not cached | SEC-09, EXT-07, UI-05 | `test_a_draft_request_passes_the_chapter_or_none_and_the_answer_is_not_cached`, `test_a_bad_draft_body_is_422_and_nothing_runs`, `test_a_refused_draft_keeps_its_status_and_words` |
| Pressing twice gives one job; one chapter is its own job; a lesson not approved queues nothing; another course's lesson is not found | OPS-10, C-09 | `test_draft_queues_one_job_and_pressing_twice_returns_the_same`, `test_draft_of_one_chapter_is_its_own_job`, `test_draft_for_a_lesson_that_is_not_approved_is_refused_and_queues_nothing`, `test_draft_for_a_lesson_of_another_course_is_not_found` |

## FR-V-14 checkpoint questions on the lesson page (part), Release 5

`modules/video/frontend/src/pages/CheckpointsSection.tsx`, shown by `LessonDetailPage` for a ready, approved lesson (design 15.5, 15.7). It calls the draft and download routes, which are merged. Demo step: none yet. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| The section loads the lesson's cards; it is not shown when the feature is off (404) or when the answer is not a list of cards | EXT-05 | `it loads the cards of the lesson and shows them`, `when the feature is off the section is not shown at all`, `an answer that is not a list of cards is ignored, not shown` (`checkpointsSection.test.tsx`) |
| Saving, approving one chapter or all, and drafting all or one chapter call the right route with the CSRF header and then load again; a refusal is shown in words | C-09, UI-05, SEC-09 | `saving sends the edited questions...`, `approving one chapter names it...`, `drafting all chapters, or one again, queues the job...`, `a refusal is shown in words and the cards stay` |
| The download link points at the lesson's download; the page shows the section only for a ready, approved lesson | design 15.5 | `the download link points at the lesson's download...`, `the lesson page shows the section...`, `the lesson page does not ask for checkpoints before...` |

## FR-G-02 (part): the sandbox worker's service file (design 6.4, 9.2.1)

A systemd unit for the sandbox host. Not installed or run there.

| What is checked | PRD | Test |
|---|---|---|
| The unit runs `--run` as its own user, waits for a running job on stop, and sets no option that would hide the volume helper's mounts or block `sudo` | FR-G-02, SEC-04 | `modules/grading/tests/test_sandbox_unit_file.py` |
## Grading: sandbox clean start and firewall check (FR-G-02 in part, SEC-04; design 9.2.4, 9.2.7)

Faked runtime and fictional rules; not run on the sandbox host.

| Requirement | Tests |
|---|---|
| Starting the worker removes what is left; no job is taken beside another worker or over leftovers | `modules/grading/tests/test_sandbox_service.py`: `test_the_start_removes_what_is_left_whatever_its_age`, `test_no_job_is_taken_beside_another_worker_or_over_leftovers`, `test_only_one_worker_can_hold_the_host_lock` |
| `--check` finds an outbound DNS rule, an allowed address that is not the configured one, and a missing drop | `modules/grading/tests/test_sandbox_firewall.py` |
## Grading: check-job settings in Compose (FR-G-02 in part; design 5.3)

| Requirement | Tests in `modules/grading/tests/test_grading_compose.py` |
|---|---|
| Check jobs are off unless set; the check configs are mounted read-only by an add-on file | `test_check_jobs_are_off_unless_set_and_the_wait_has_the_code_default`, `test_the_check_configs_are_mounted_read_only` |

## FR-G-04 (part): a fingerprint from the sandbox worker to a code flag (design 3.1, 9.2.2, 9.2.6)

Test only; no code changed. `modules/grading/tests/test_sandbox_worker_to_flag_postgres.py` joins two tests that each stopped
short: the worker's PostgreSQL test ended at "one row per check" with a fingerprint helper that printed nothing usable, and the
similarity PostgreSQL test started from a fingerprint it submitted itself. Here the real fingerprint helper's document goes through
`run_once` (claim, fixed helpers, submit) into `grading.similarity_fingerprint`, and the cohort comparison flags a renamed copy.
The containers are a fake backend and the repositories are made-up text: nothing is cloned or run. A real repository has still not
been fingerprinted. Needs `TEST_DATABASE_URL` (skipped otherwise). Demo step: none. Bloom level: Analyze.

| What is checked | PRD | Test |
|---|---|---|
| The worker's submit stores one code fingerprint under the code method version, and the job ends `done` | FR-G-04, FR-G-02 | `test_the_workers_result_stores_a_code_fingerprint_under_the_code_method` |
| Two jobs for a renamed copy give a flag; an unrelated repository gives none | FR-G-04 | `test_a_renamed_copy_is_flagged_after_two_jobs_and_an_unrelated_repository_is_not` |
| A job whose helper gave no usable fingerprint is stored `not_checked`, left out of the cohort and never flagged or called clean | FR-G-04, design 3.1 | `test_a_job_whose_helper_gave_no_fingerprint_is_not_checked_and_never_clean` |
## Grading: check config `requires` and `limits` (FR-G-02 in part; design 4.3c, 9.2.12)

Faked runtime; not run on the sandbox host.

| Requirement | Tests |
|---|---|
| The fetch step's check job carries what the worker reads; commands that cannot run are stored as `error` | `modules/grading/tests/test_check_jobs_postgres.py` |
| A `requires` entry the image lacks is `dependency_missing`, not `fail`; an unanswered pre-check is `error` | `modules/grading/tests/test_sandbox_runner.py`: `test_a_missing_package_is_an_error_and_its_command_is_not_run`, `test_an_unanswered_requires_check_is_never_a_fail`, `test_the_requires_probe_finds_what_is_there` |
| Course limits only lower memory and CPUs, and isolation expects the lowered values | `test_sandbox_runner.py`: `test_a_course_memory_and_cpu_limit_reach_the_container`; `test_sandbox_docker_backend.py`: `test_a_course_can_only_lower_memory_and_cpus`, `test_the_lowered_limits_are_what_isolation_expects` |

## Grading: the draft job names each spend guard refusal (FR-G-03, design 10; Release 4)

The draft job used to report every spend guard refusal as `model_log_unavailable`, which points at the call record and not at the
budget (lab runs of 23 and 28 December). It now fails with `budget_exceeded`, retries with `spend_unreconciled` and fails with
`cost_ceiling_unknown`; an unreadable spend figure and a call record that cannot be written keep `model_log_unavailable`. No model is
called in any of them and nothing is stored. The two new reason names are in design section 10 and the Grading README. A provider
rejection such as an invalid key already ends as `model_unavailable`, because the transport turns every provider failure into
`ProviderUnavailable`; no separate reason exists for it. Not run on the lab.

| Requirement | Tests |
|---|---|
| Each guard refusal has its own reason and stores nothing; the unreadable spend keeps the log reason | `modules/grading/tests/test_draft_job_postgres.py`: `test_a_spend_guard_refusal_has_its_own_reason_and_stores_nothing` (five cases) |
| The page says what each reason means and what to do, and shows an unknown code alone (UI-05) | `modules/grading/frontend/src/pages/jobs.test.tsx`: "says what each spend reason means and what to do" |

## FR-S-12 practice tasks (part): the three model tasks, their prompts and the checks on their answers, Release 5

Tests in `modules/studio/tests/practice/`. Slice 2 of design 15.9: no model is called, nothing is stored
and there is no route, so FR-S-12 itself is not met. Demo step: a later slice (the review page); here the
fake model answers and the tests read the result. Bloom level: Create.

| What is checked | PRD | Test |
|---|---|---|
| The three task names are the ones the design names and cannot clash with `video_*` | B5, FR-S-12 | `test_practice_tasks.py`: `test_the_task_names_are_the_three_the_design_names`, `test_no_task_name_can_clash_with_the_video_tasks` |
| A task is registered once however often it is asked for; an unknown kind is refused with the kinds that exist | B5.1 | `test_a_task_is_registered_once_however_often_it_is_asked_for`, `test_an_unknown_kind_is_refused_with_the_kinds_that_exist` |
| Each prompt is version 1 of its own task, says the week text is data, asks for plain text and tells the model a mentor reviews it | B5.3, C-09, root rule 5 | `test_the_prompt_is_version_one_of_its_own_task`, `test_the_prompt_says_the_week_text_is_data_and_asks_for_plain_text`, `test_the_branching_prompt_says_every_node_id_must_differ` |
| Good output of each kind is accepted; input with an extra field or a bad item count is refused before the model | B5.1 | `test_good_output_is_accepted`, `test_input_with_an_extra_field_is_refused_before_the_model`, `test_the_item_count_must_be_a_whole_number_from_1_to_10` |
| Output that breaks the schema is retried once, then fails; links, blank text, one distractor, extra fields, too few pairs or steps and a bad kind are refused | B5.2, design 15.3 | `test_output_that_breaks_the_schema_is_retried_once`, `test_output_that_stays_wrong_after_the_one_retry_fails` |
| HTML and code in a question stay as text; a node id is lower case words joined by hyphens | design 15.7 | `test_html_and_code_in_a_question_stay_as_text`, `test_a_node_id_is_lower_case_words_joined_by_hyphens` |
| Importing the tasks loads no provider SDK | root rule 6 | `test_importing_the_practice_tasks_loads_no_provider_sdk` |
| Repeated answers, items, targets and steps are refused by item number, without quoting the model's text | design 15.7 | `test_practice_checks.py`: `test_a_question_whose_answers_repeat_is_refused_by_number`, `test_matching_with_a_repeated_item_or_target_is_refused`, `test_ordering_with_a_repeated_step_is_refused`, `test_a_message_never_quotes_the_models_text` |
| A branching scenario must be playable: a start, no missing or repeated ids, endings without choices, two or more choices elsewhere, every node reachable, an ending reachable (loops are allowed) | design 15.3 | `test_a_choice_to_a_node_that_does_not_exist_is_refused`, `test_a_start_that_is_not_a_node_is_refused`, `test_two_nodes_with_the_same_id_are_refused`, `test_an_ending_with_choices_is_refused`, `test_a_node_that_is_not_an_ending_needs_two_or_more_choices`, `test_a_scenario_with_no_reachable_ending_is_refused`, `test_a_node_nobody_can_reach_is_refused_by_number`, `test_a_loop_back_is_allowed_while_an_ending_can_still_be_reached` |
| More questions, exercises or scenes than the request asked for are refused with both numbers, and the count is checked before the items are read; as many as asked, or fewer, are accepted | B5, FR-S-12, design 15.3 | `test_practice_checks.py`: `test_more_items_than_were_asked_for_are_refused_with_both_numbers`, `test_as_many_items_as_were_asked_for_or_fewer_are_accepted`, `test_the_count_is_checked_before_the_items_are_read` |
| A scenario needs three scenes, so a request for one or two is refused before the model is called; the other kinds still accept 1 or 2 | B5.1 | `test_practice_tasks.py`: `test_a_scenario_needs_three_scenes_so_a_request_for_fewer_is_refused_before_the_model`, `test_one_or_two_items_can_still_be_asked_of_the_other_kinds`, `test_a_scenario_of_three_scenes_can_be_asked_for` |
| The Studio image holds the model interface and its prompts | OPS-01 | `test_studio_dockerfile.py`: `test_the_image_copies_the_model_interface_and_its_prompts` |

## FR-V-14: checkpoint questions per chapter, Release 5 (closing entry)

This closes the "FR-V-14 is not met" notes in the part sections above: every part is now on `main`, and the lab run of
30 December 2026 used them together (details in `docs/releases/r5.md`). Off unless `FEATURE_CHECKPOINTS=true`. Demo step: E5
step 5 (the Video part: AI-drafted checkpoint questions reviewed and restored ungraded). Bloom level: Create.

| What is checked | PRD | Test or evidence |
|---|---|---|
| Questions are drafted per chapter from the transcript text, through the model interface, one chapter's failure leaves the others | FR-V-14, A7 rules 5 and 6 | `modules/video/tests/checkpoints/test_checkpoint_drafting.py`, `test_checkpoint_step.py`; lab: 25 chapters, 3 questions each |
| The mentor edits, drops and approves; nothing is approved with unsaved edits; approve is idempotent | FR-V-14, A7 rule 5 | `modules/video/tests/checkpoint_review/`, `modules/video/frontend/src/pages/checkpointsSection.test.tsx`; lab: approving twice left `cues.json` unchanged |
| `cues.json` holds one `h5p` cue per approved chapter, never required, and no cue for a draft | B6.2, FR-V-14 | `modules/video/tests/checkpoint_cues/`; lab: 5 cues, 4 after one chapter returned to draft |
| The zip holds approved chapters only, with relative paths and no URL; it plays in Moodle and adds no grade item | B7, C-08, FR-V-14 | `modules/video/tests/checkpoint_download/`; lab: one `.h5p` played as teacher and learner, no gradebook item with grade type None |
| Another course's lesson is "not found"; a learner is refused; the routes are absent when the feature is off | EXT-07, SEC-02 | `test_checkpoint_routes.py`, `test_checkpoint_service_postgres.py`; lab: a mentor of another course got 404 |
| A link in a question is refused or dropped; model text is written as text | A13, design 15.7 | `test_checkpoint_questions.py`, `test_checkpoint_step.py`, `libs/h5p/tests/test_question_set.py`; lab: 0 questions with a web address |
| Review time for one week's practice is 5 minutes or less (G-9) | G-9 | **Partly shown:** 4 min 55 s for Video's part alone (25 made-up chapters, developer reviewer); the combined week with FR-S-12 and a second reviewer are open |
| Re-processing a lesson makes approved questions stale until approved again | FR-V-14, design 15.4 | Postgres tests only (`modules/video/tests/approval/`); **not run on the lab** |

## The lecture player's lesson route (FR-X-02, part), Release 6

`GET /lessons/{id}/player` (design `docs/design/player.md`, 3.1). The page is in the next section; until it is checked in a browser, FR-X-02 is not
met. Not run on the lab. Demo step: none yet. Bloom level: Apply.

| What is checked | PRD | Test or evidence |
|---|---|---|
| `camera` with `screen` gives `dual`; anything less gives `single`; a track without its file is left out | FR-X-02 | `modules/video/tests/player/test_player_core.py` |
| Unknown roles, fields and cue types are ignored; an invalid optional file is left out; no usable manifest or main video is refused | B6.2, B6.3, FR-X-02 | `test_player_core.py` |
| Addresses are made from relative paths | C-08 | `test_player_core.py` |
| Only a mentor or administrator of the lesson's course; a learner is refused; the route is absent when the feature is off | SEC-02, EXT-05, EXT-07 | `test_player_routes.py`; the SQL in `tests/status/test_status_postgres.py` |

## Grading: temporary objects and the SECURITY DEFINER functions (FR-G-02 in part, SEC-04; design 9.2.6, T54)

| What is checked | Test |
|---|---|
| Every `SECURITY DEFINER` function of every module searches the temporary schema last, so a later one cannot repeat the gap | `libs/db_migrate/tests/test_definer_functions_postgres.py`: `test_every_definer_function_searches_the_temporary_schema_last` |
| A temporary type runs no code inside any of them; a function without `pg_temp` is shown to be caught | same file: `test_temporary_types_never_run_inside_a_function`, `test_the_probe_catches_a_function_without_pg_temp`, `test_every_definer_function_is_tried` |
| The three sandbox functions on their successful path | `modules/grading/tests/test_grading_sandbox_claim_postgres.py`: `test_temporary_objects_never_run_inside_a_function` |
| `PUBLIC` cannot execute the three; a same-named object in another schema is not used | same file: `test_public_cannot_execute_the_functions`, `test_objects_of_the_same_name_in_another_schema_are_not_used` |

## Player placement choice (FR-X-01, part), Release 6

Fake gateway and made-up lessons; the table and its queries need a database and are tested in CI. Learner launch waits
for gate 1, and nothing was launched from a real Moodle, so FR-X-01 is not met. Demo step: none yet. Bloom level: Apply.

| What is checked | PRD | Test |
|---|---|---|
| Only a ready lesson can be saved, also when the API is called directly | FR-X-01 | `test_a_placement_keeps_one_lesson_of_its_own_course` (needs a database) |
| Only a mentor chooses, only from the course of the launch, only from our own page | FR-X-01, SEC-02, SEC-09 | `modules/video/tests/player/test_placement_routes.py` |
| The resource link id is passed on, and its absence changes nothing for other tools | design 3.7 | `libs/gateway_session/tests/test_resource_link.py` |
| The mentor chooses a ready lesson; a launch opens it | FR-X-01 | `modules/video/frontend/src/pages/placement.test.tsx` |

## Player captions and transcript (FR-X-08 and FR-X-15, part), Release 6

Tests with made-up lessons. Not seen in a real browser, so FR-X-08 and FR-X-15 are not met. Demo step: none yet.

## Player slide strip and chapters (FR-X-06 and FR-X-07, part), Release 6

Tests in `modules/video/frontend/src/pages/player-navigation.test.tsx`, with a made-up lesson. Not seen in a real
browser, so FR-X-06 and FR-X-07 are not met. Demo step: none yet. Bloom level: Apply.

| What is checked | PRD | Test |
|---|---|---|
| A thumbnail per slide; choosing one moves both videos; the present one is marked; arrow keys move between them | FR-X-06 | `each slide has a thumbnail, and choosing one moves both videos`, `the slide and chapter at the present time are marked`, `arrow keys move between slides` |
| Chapters are listed as plain text, seek when chosen and are marked on the position bar; nothing is shown without them | FR-X-07 | `choosing a chapter seeks, and titles stay plain text`, `the seek bar has a mark at each chapter start`, `a lesson without slides or chapters shows neither list` |

## Player sync and speed (FR-X-04 and FR-X-05, part), Release 6

Tests in `modules/video/frontend/src/player/sync.test.ts` and `src/pages/player-sync.test.tsx`, with made-up videos.
The drift over a 60-minute lecture has not been measured, so FR-X-04 and FR-X-05 are not met. Demo step: none yet.

## `libs/media_paths` expiring signers (FR-X-11, part), Release 6

The `hmac` and `s3` signers of PRD B6.4. No proxy checks an `hmac` address yet, the page does not renew
addresses and nothing was run against a real store or the lab, so FR-X-11 is not met. Demo step: none yet.
Bloom level: Apply.

| What is checked | PRD | Test |
|---|---|---|
| Captions are off until a language is chosen; CORS is asked only for captions from another address | FR-X-08 | `modules/video/frontend/src/pages/player-captions.test.tsx` |
| The transcript marks the present line, seeks, searches, shows plain text and is absent without a file | FR-X-15 | same file |
| The route serves segments without word times, refuses as the player route does, and answers 404 for a missing or invalid file | FR-X-15, B5.4, SEC-02 | `modules/video/tests/player/test_player_routes.py` |

| The second video is nudged above 60 ms and moved above 100 ms, only while playing, and again when the tab is shown | FR-X-04 | `sync.test.ts`; `while playing, a drifting camera is nudged, then moved`, `nothing is corrected while paused`, `a tab shown again is re-aligned at once` |
| Both pause while either loads and go on together; Pause or a failed camera ends the wait | FR-X-04, C6.8 | `when one video waits for data both pause, and both go on together`, `Pause during a wait stays paused`, `a camera that fails during a wait lets the slides go on` |
| Speeds 0.5 to 2 in steps of 0.25, on both videos and on one loaded later | FR-X-05 | `the speeds are 0.5 to 2 in steps of 0.25`, `a chosen speed is set on both videos and on one loaded later` |

| An `hmac` address carries an expiry and a signature; expired, altered, wrong-path, other-key and junk ones are refused | B6.4, FR-X-11 | `libs/media_paths/tests/test_signing_expiring.py` |
| Parameter names are configuration; a missing, placeholder or short secret is refused and never shown | B6.4, A7 | same file |
| `s3` gives a SigV4 pre-signed address of 7 days at most, only with the S3 store | B6.4, FR-X-11 | same file |

## Player cues and checkpoint quiz (FR-X-12, part), Release 6

Made-up cues and questions. Not seen in a real browser and no answer is recorded yet, so FR-X-12 is not met. Demo
step: none yet. Bloom level: Apply.

| What is checked | PRD | Test |
|---|---|---|
| Pauses at a cue; a required quiz must be answered and cannot be passed by seeking; optional ones can be skipped; cues at one moment, at zero or passed by a late update all open | FR-X-12 | `modules/video/frontend/src/pages/player-cues.test.tsx` |
| Only approved questions of this course; other activities link to Moodle | FR-X-12, C-09, SEC-02 | `modules/video/tests/player/test_activities.py` |
| Only listed https hosts are framed, in the response and in the pages' policy | FR-X-12, SEC-05 | same file |

## Player watch progress (FR-X-13, part), Release 6

Routes, tables and the removal command. The player page does not save progress yet, completion is not reported
(gate 2) so FR-X-13 is not met. Retention: as long as the lesson exists (issue #112). A save with more
than 2000 separate ranges is refused whole, and a person is removed by issuer and `sub` together. Demo step: none yet. Bloom level: Apply.

| What is checked | PRD | Test |
|---|---|---|
| Each person saves and reads only their own ranges, from this course, from our own page; bad bodies are refused | FR-X-13, SEC-02, SEC-09 | `modules/video/tests/player/test_progress.py`; the queries in `tests/status/test_status_postgres.py` |
| Removal of one lesson or person counts first, asks for yes and deletes | C-05 | `test_progress_cli.py`; the same database test |

## Player low-data mode (FR-X-09, part), Release 6

Tests in `modules/video/frontend/src/pages/player-lowdata.test.tsx`. The data saved (G-12: at least 60 %) was not
measured and nothing was seen in a browser, so FR-X-09 is not met. Demo step: none yet. Bloom level: Apply.

| What is checked | PRD | Test |
|---|---|---|
| The `360p` copy plays alone at the same place, and the mode can be left | FR-X-09 | `low data plays the 360p copy alone, at the same place, and goes back` |
| Without a copy only the camera is off, or a one-video lesson says reduced quality is not available | FR-X-09 | `without a 360p copy only the camera is turned off, and the page says so`, `a single-track lesson without a 360p copy says reduced quality is not available` |
| Offered after two stalls within 60 s, never for seeking; the viewer chooses | FR-X-09 | `two stalls within a minute offer it, and the viewer chooses`, `stalls more than a minute apart, or from seeking, offer nothing` |

## Player expiring addresses (FR-X-11, part), Release 6

No proxy checks the addresses yet and playback across a renewal was not seen in a browser, so FR-X-11 is not met.
Demo step: none yet. Bloom level: Apply.

| What is checked | PRD | Test |
|---|---|---|
| The proxy's check accepts a signed address and refuses others; the route is absent unless `hmac` is on | FR-X-11, B6.4 | `modules/video/tests/player/test_media_auth.py` |
| The player route says when addresses expire; the lifetime is a setting | FR-X-11 | same file |
| New addresses are loaded aside and swapped in at the same time; a failed one changes nothing | FR-X-11 | `modules/video/frontend/src/pages/player-renew.test.tsx` |
| Renewal failing past expiry shows what to do, keeps the place and recovers (design 10) | FR-X-11, UI-05 | same file |

## FR-S-12 practice items in the build (part): `h5pactivity` in the `.mbz`, Release 5

Tests in `modules/studio/tests/test_backup_h5pactivity.py`. Slice 6a of design 15.9: the build writes an `h5pactivity` for an
`h5p` entry when `STUDIO_PRACTICE_ENABLED` is on. FR-S-12 itself is not met. **NOT VERIFIED:** a Moodle 5.3 restore of the file
(lab step, design 15.6); reverse import is slice 6b (next section). Demo step: a later slice; here the tests read the built file. Bloom level: Apply.

| What is checked | PRD | Test |
|---|---|---|
| While the switch is off an `h5p` entry is refused by name and the message names the variable; a package without `h5p` builds the same either way | B1, B7, FR-S-12 | `test_without_the_switch_an_h5p_entry_is_still_refused_by_name`, `test_with_the_switch_the_same_package_builds`, `test_a_package_without_h5p_builds_the_same_with_or_without_the_switch` |
| The activity holds its six files and no grading file; `module.xml` keeps Moodle's order, names `h5pactivity`, the idnumber and completion 0 | C1.5, decision 0028 | `test_the_activity_holds_its_six_files_and_no_grading_file`, `test_module_xml_names_the_module_and_keeps_the_order_moodle_reads` |
| `h5pactivity.xml` has grade 0 and attempts tracked; no grade item anywhere | B7 (never graded) | `test_h5pactivity_xml_has_no_grade_and_tracks_attempts`, `test_the_activity_has_no_grade_item_anywhere` |
| The file is stored under its sha1 and is the same bytes; `files.xml` describes it and the folder entry; `inforef.xml` lists both; ids are unique and two equal files share one stored copy | C1.5 | `test_the_h5p_file_is_stored_under_its_hash_and_is_the_same_bytes`, `test_files_xml_describes_the_package_the_way_moodle_does`, `test_files_xml_also_holds_the_folder_entry_a_real_backup_has`, `test_inforef_lists_exactly_the_two_files_of_the_activity`, `test_file_ids_are_unique_and_the_two_activities_share_one_stored_copy` |
| The index lists the activity and its two settings; the section lists it in package order; the same package and time give the same bytes | C1.5, FR-S-06 | `test_the_backup_index_lists_the_activity_and_its_two_settings`, `test_the_section_lists_the_activity_in_the_order_of_the_package`, `test_the_same_package_and_time_give_the_same_bytes` |
| A file that is not a zip, a zip without `h5p.json` and a file over the limit are each refused by name, and do not hide other problems | C1.8, C-06 | `test_a_file_that_is_not_a_zip_is_refused_by_name`, `test_a_zip_without_h5p_json_is_refused_by_name`, `test_a_file_over_the_limit_is_refused_with_the_limit_in_the_message`, `test_a_refused_h5p_does_not_hide_other_problems` |
| The switch is off unless set; reads `true` and `false` only; any other value stops the service naming the variable | OPS-02, EXT-05 | `test_the_switch_is_off_unless_a_site_turns_it_on`, `test_the_switch_reads_true_and_false_only`, `test_any_other_value_stops_the_service_with_a_message_naming_the_variable`; `test_studio_compose.py`: `test_the_practice_switch_reaches_both_services_and_is_off_unless_set` |

## FR-S-12 practice drafts (part): the table and the store, Release 5

Tests in `modules/studio/tests/practice/`. Slice 3 of design 15.9: the table `studio.practice_draft`, the review card and the
store. Nothing calls them yet, so FR-S-12 itself is not met. Demo step: a later slice (the review page). Bloom level: Apply.
The SQL tests run only with `TEST_DATABASE_URL` (CI's database job runs them with no skips allowed).

| What is checked | PRD | Test |
|---|---|---|
| `down` drops only the practice table and `up` brings it back; the list of Studio migrations has the sixth | OPS-07 | `test_practice_draft_sql.py`: `test_down_removes_only_the_practice_table_and_up_brings_it_back`; `test_studio_migration.py`: `test_the_runner_finds_the_studio_migration_after_the_shared_ones` and the three rollback tests |
| The table refuses a wrong state, kind, slug, count, empty requester, a card that is not a list, a version of another package, a drafted set with no card or source, and a half-named review; a package with drafts cannot be deleted | design 15.4, EXT-06 | `test_a_draft_with_a_wrong_value_is_refused`, `test_the_version_must_belong_to_the_package`, `test_a_package_that_has_drafts_cannot_be_deleted`, `test_a_drafted_set_needs_its_card_and_where_it_came_from`, `test_the_table_refuses_an_empty_or_blank_prompt_provider_or_model`, `test_a_review_names_the_reviewer_and_the_time_together_or_not_at_all`, `test_a_scenario_of_three_scenes_is_accepted` |
| A model answer becomes a card of pending items, one per question or exercise and one for a scenario; an answer that does not fit, is too long or repeats an answer is refused without its text | B5, design 15.4 | `test_practice_card.py`: `test_a_question_set_gives_one_pending_item_per_question`, `test_drag_and_drop_gives_one_item_per_exercise`, `test_a_scenario_is_one_item_because_it_is_kept_or_dropped_whole`, `test_the_card_is_a_copy_so_a_later_change_to_the_answer_does_not_reach_it`, `test_an_answer_that_does_not_fit_the_schema_is_refused_without_its_text`, `test_an_answer_with_more_items_than_asked_for_is_refused`, `test_an_answer_with_a_repeated_answer_is_refused_by_number`, `test_an_unknown_kind_is_refused` |
| A mentor keeps, drops or changes their mind on one item; the set is kept when one item is kept and dropped when all are; the kept items are the ones a build would pack | G-9, design 15.4 | `test_marking_an_item_changes_only_that_item_and_leaves_the_old_card_alone`, `test_a_mentor_may_change_their_mind`, `test_an_item_that_is_not_in_the_card_is_refused`, `test_a_state_that_an_item_cannot_have_is_refused`, `test_a_set_is_kept_when_one_item_is_kept_and_dropped_only_when_all_are`, `test_the_kept_items_are_the_ones_a_build_would_pack` |
| A draft goes queued, drafting, ready with its card and where it came from; each step works only from the state before it; an unknown draft is reported; the request is checked before anything is written | design 15.4 | `test_a_draft_goes_from_queued_to_ready_with_its_card_and_metadata`, `test_an_answer_that_does_not_fit_is_refused_and_the_draft_stays_as_it_was`, `test_each_step_works_only_from_the_state_before_it`, `test_saving_an_answer_with_an_empty_source_is_refused_and_changes_nothing`, `test_a_draft_that_cannot_be_made_is_marked_failed`, `test_an_unknown_draft_is_reported_not_guessed`, `test_the_request_is_checked_before_anything_is_written` |
| A review records who and when; two choices in a row both stay; a draft that is approved cannot be reviewed; a scenario is kept whole | SEC-02, design 15.4 | `test_keeping_an_item_marks_the_set_kept_and_names_the_reviewer`, `test_two_choices_in_a_row_both_stay`, `test_dropping_every_item_drops_the_set_and_a_change_of_mind_brings_it_back`, `test_a_choice_on_an_item_that_is_not_there_changes_nothing`, `test_an_approved_or_failed_draft_cannot_be_reviewed`, `test_a_scenario_is_kept_whole` |
| Drafts are listed oldest first and only for their package; only old dropped and failed drafts are deleted, counted from the review when there is one; the number of days is 1 to 365 | design 15.4 | `test_the_drafts_of_a_package_come_oldest_first_and_only_that_package`, `test_only_old_dropped_and_failed_drafts_are_deleted`, `test_a_dropped_draft_counts_from_the_day_it_was_reviewed`, `test_the_number_of_days_must_be_from_1_to_365` |

## FR-S-12 practice items in reverse import (part): an `h5pactivity` comes back as an `h5p` entry, Release 5

Tests in `modules/studio/tests/test_reverse_h5pactivity.py`. Slice 6b of design 15.9: the library `import_mbz` reads the activity
the build writes (slice 6a) back as an `h5p` entry with its file, whatever `STUDIO_PRACTICE_ENABLED` says. FR-S-12 itself is not
met. **NOT VERIFIED:** that a real Moodle 5.3 export of an H5P activity reads the same way (the layout is that of a test-data
backup from the lab, design 15.6), and the lab restore of a built `.mbz` (slice 6a). Demo step: a later slice. Bloom level: Apply.

| What is checked | PRD | Test |
|---|---|---|
| The activity comes back as `type: h5p`, `graded: false`, with its file at `practice/<idnumber>.h5p`, byte for byte, and `files` stays text only; a backup with no practice item has no binary files | B1, B7, FR-S-08, FR-S-12 | `test_an_h5pactivity_comes_back_as_an_h5p_entry_that_is_never_graded`, `test_its_file_comes_back_byte_for_byte_and_is_not_text`, `test_a_backup_with_no_practice_item_has_no_binary_files` |
| Two activities that share one stored copy both come back; the imported package builds again with the same `.h5p` bytes and reads back the same (module rule 8, in the library) | module rule 8, FR-S-08 | `test_two_activities_that_share_one_stored_copy_both_come_back`, `test_the_imported_package_builds_again_with_the_same_h5p_bytes` |
| An activity with no idnumber is left out and its file is not kept; a protected idnumber is left out and named | B1.4, FR-S-08 | `test_an_activity_without_an_idnumber_is_not_imported_and_its_file_is_not_kept`, `test_a_protected_h5p_activity_is_left_out_and_named` |
| A file missing from the archive, not matching its hash, not a zip, a zip without `h5p.json`, over 20 MB, with no entry in the listing or no listing at all: the activity is left out and named in the report, and nothing wrong is kept | SEC-05, FR-S-08 | `test_a_file_that_is_not_in_the_archive_is_reported_by_item`, `test_a_stored_file_that_does_not_match_its_hash_is_not_kept`, `test_a_file_that_is_not_an_h5p_package_is_not_kept`, `test_a_zip_without_h5p_json_is_not_kept`, `test_a_file_over_the_limit_is_refused_by_the_size_the_listing_gives`, `test_an_activity_with_no_file_in_the_listing_is_not_imported`, `test_a_backup_with_no_files_xml_leaves_the_activity_out` |
| The zip is only listed, never unpacked | SEC-05 | `test_nothing_from_the_zip_is_ever_unpacked` |
| The second archive pass reads only the files asked for, keeps the first pass's limits and unsafe-entry refusals, leaves out a member over the size of an `.h5p`, and runs only when the backup has a practice item | SEC-05, FR-S-08 | `test_only_the_wanted_stored_files_are_read`, `test_the_stored_file_pass_keeps_the_limits_of_the_first_pass`, `test_a_member_over_the_limit_is_left_out_not_read`, `test_the_stored_file_pass_runs_only_when_there_is_an_h5p_activity` |
| The practice files of the whole package are added up and the backup is refused when they are more than a backup may unpack to, so one stored file named by many activities cannot be written out many times; the limit is on the total, the refusal names the backup, the size and the limit and holds no item's name, and the command line and the queue write nothing | SEC-05, OPS-10, FR-S-08 | `test_activities_that_share_a_stored_file_cannot_make_a_package_over_the_limit`, `test_the_limit_is_on_the_total_not_on_one_file`, `test_the_refusal_says_the_size_the_limit_and_what_to_do`, `test_the_command_line_refuses_it_and_writes_no_folder`, `test_studio_import_queue_sql.py::test_activities_sharing_one_h5p_cannot_fill_the_package_folder` |
| A file whose real size is not the size the backup lists is left out and named | SEC-05, FR-S-08 | `test_a_listed_size_that_is_not_the_files_size_leaves_the_activity_out` |
| `studio import-mbz` lists and writes the file as bytes and the written package validates; the import queue writes it into the package folder | FR-S-11, FR-S-08 | `test_the_command_line_writes_the_file_as_bytes_and_lists_it`, `test_the_queue_writes_the_file_into_the_package_folder` |

## Player page saves watch progress (FR-X-13, part), Release 6

Tests in `modules/video/frontend/src/pages/player-progress.test.tsx`. Not seen in a browser, and completion is not
reported (gate 2), so FR-X-13 is not met. Demo step: none yet. Bloom level: Apply.

| What is checked | PRD | Test |
|---|---|---|
| Ranges are saved every 15 s and on pause; a failed save is sent again | FR-X-13 | `watched ranges are saved every 15 seconds and on pause`, `a save that fails is sent again with the next one` |
| What was jumped over is not counted | FR-X-13 | `what was jumped over is not counted as watched` |
| The lecture starts where this person stopped | FR-X-13 | `the lecture starts where this person stopped` |
| Nothing is sent when progress is switched off | FR-X-13, C-09 | `when progress is switched off, nothing is sent` |
| What is not yet saved is sent as the tab is left | FR-X-13 | `leaving the tab saves what is not yet saved, in a request that outlives the page` |
| An ended session shows what to do and keeps the place in the browser (design 10) | FR-X-13, UI-05 | `when the session ends the page says what to do and keeps the place` |
| A seek then pause saves the new position with no new ranges | FR-X-13 | `a seek followed by a pause saves the new position, with no new ranges` |
| One save on its way at a time, so an older one cannot overwrite a newer position | FR-X-13 | `one save is on its way at a time, so an older one cannot arrive after a newer one` |
| Every save carries a higher order, also the one sent as the tab is left; the server keeps the newest position | FR-X-13 | `every save carries a higher order than the one before…`, `test_an_older_save_arriving_late_cannot_move_the_position_back` (database), `test_a_save_may_carry_an_order…` |
| What is done before the first read is answered is kept and sent, or dropped when progress is off; leaving sends at once | FR-X-13 | `what is done before the first read is answered…`, `leaving before the first read…`, `when progress turns out to be off…` |
| Two saves with the same order leave the stored position alone | FR-X-13 | `test_two_saves_with_the_same_order_leave_the_stored_position_alone` (database) |
| Leaving the tab after a seek made while paused saves the position | FR-X-13 | `leaving the tab after a seek made while paused still saves the position` |
| The place kept in the browser belongs to one person (issuer and subject) | FR-X-13, SEC-06 | `the kept place belongs to the person, not to the browser` |
| A later save in another tab has a higher order, and saves go on from the stored one | FR-X-13 | `a later save in another tab has a higher order…`, `saves go on from the stored order…`, `test_the_stored_order_is_read_back…` |
| Equal orders from two tabs end the same whichever arrives first; a stored higher order is counted on from | FR-X-13 | `test_equal_orders_from_two_tabs…` (database), `two tabs that read the same count…`, `a save answered with a higher stored order…` |
| A save that lost is sent again once; a layout changed while paused is saved on leaving | FR-X-13 | `a paused page whose save lost…`, `a paused page whose layout change lost…`, `a layout changed while paused is saved as the tab is left` |
| Closing the tab while a save is unanswered sends what it carried again | FR-X-13 | `closing the tab while a save is unanswered sends what that save carried again` |

## FR-S-12 practice drafts (part): the queue step and the retention setting, Release 5

Tests in `modules/studio/tests/practice/` (and `test_studio_compose.py`, `test_studio_migration.py`). Slice 3b-i of design 15.9,
worker side: a step that drafts one set from one week's text and one setting. The routes that queue and read drafts are the next
pull request, and keeping, dropping, editing and approving follow (slices 3b-ii and 3b-iii), so FR-S-12 itself is not met. Demo step: a later slice (the review
page). Bloom level: Apply. The SQL tests run only with `TEST_DATABASE_URL` (CI's database job runs them with no skips allowed).
**NOT VERIFIED:** migrations `0006` and `0007` are not applied to any lab database and no real model has drafted a set; every test
uses the fake model.

| What is checked | PRD | Test |
|---|---|---|
| The retention setting defaults to 30 days, reads an empty value as the default, and stops the service outside 1 to 365, naming the variable | OPS-02, design 15.7 | `test_practice_settings.py` |
| The week is found by its `idnumber`; only page and label text is read; an assignment, a missing file and a path that leaves the package read nothing; control characters go; a long week is cut at a line end; an unknown week and an unreadable version are refused with a sentence | design 15.7, SEC-05, EXT-06 | `test_practice_week.py`: `test_the_week_is_found_by_its_idnumber_and_gives_its_title_and_page_and_label_text`, `test_an_assignment_is_not_sent`, `test_a_body_path_that_leaves_the_package_reads_nothing`, `test_a_long_week_is_cut_at_a_line_end_inside_the_limit` and the rest of the file |
| The worker takes the oldest queued draft, asks the model with that week's title and text and the number asked for, and saves the card with its prompt, provider and model | B5, OPS-10, design 15.3 | `test_practice_queue_sql.py`: `test_the_worker_drafts_the_oldest_queued_set_and_keeps_where_it_came_from`, `test_the_model_is_asked_with_the_weeks_title_and_text_and_the_number_asked_for` |
| A draft another worker holds is left alone; one whose worker stopped is taken again; one that stops its worker three times is failed with a sentence | OPS-10 | `test_a_draft_that_another_worker_holds_is_not_taken`, `test_a_draft_whose_worker_stopped_is_taken_again`, `test_a_draft_that_stops_its_worker_three_times_is_failed_with_a_sentence` |
| A worker whose lease ran out and whose draft was taken again can neither save a card nor fail the draft: saving and failing check the worker's name and take (`attempts`) in the same statement, a stale worker records `lost` and the new holder's draft is untouched | OPS-10, design 15.2 | `test_a_worker_that_lost_its_claim_cannot_save_an_answer`, `test_a_worker_that_lost_its_claim_cannot_fail_the_draft`, `test_the_same_worker_taking_a_draft_again_is_a_new_claim`, `test_a_worker_whose_claim_was_taken_while_it_asked_the_model_saves_nothing`, `test_a_worker_whose_claim_was_taken_cannot_fail_the_new_holders_draft` |
| An unknown week, an unreachable model and an answer that breaks the checks each fail the draft with a sentence and store no card; a hosted provider is refused before any call; a fault in the step is not caught and the lease stays | C-06, design 15.7 | `test_a_week_that_is_not_in_the_package_fails_the_draft_and_asks_no_model`, `test_a_model_that_cannot_be_reached_fails_the_draft_with_a_sentence`, `test_an_answer_that_breaks_the_checks_fails_the_draft_and_stores_nothing`, `test_a_hosted_model_is_refused_before_any_call`, `test_a_fault_in_the_step_is_not_caught_and_the_lease_stays` |
| With practice off nothing is taken; old dropped and failed drafts are deleted at most once an hour | EXT-05, design 15.4 | `test_with_practice_off_nothing_is_taken`, `test_drafts_that_were_dropped_or_failed_long_ago_are_deleted_now_and_then`, `test_the_purge_runs_at_most_once_in_the_wait` |
| Migration `0007` adds the queue columns and the failure sentence and refuses a failure on a draft that has not failed; `down` removes them and keeps the drafts; a saved or failed draft gives up its claim | OPS-07 | `test_practice_draft_sql.py` (the `0007` tests) and `test_studio_migration.py` (seven migrations) |
| The worker polls the practice queue after the other three | OPS-10 | `test_practice_worker.py` |
| The worker's account has only the grants the README lists, and every listed grant is needed (each is taken away in turn and the flow then fails) | SEC-09 | `test_practice_grants_sql.py` |
| Compose passes the retention setting to both services and the model settings to the worker only, all empty or defaulted | OPS-01 | `test_studio_compose.py`: `test_the_practice_retention_reaches_both_services_with_its_default`, `test_only_the_worker_gets_the_model_settings_and_none_has_a_value_written_in` |

## FR-S-12 practice drafts (part): the routes that ask for and read drafts, Release 5

Tests in `modules/studio/tests/practice/`. Slice 3b-i of design 15.9, routes side, on top of the worker step of the previous
section. A mentor queues a draft and reads drafts; keeping, dropping and editing are the next section and approving is slice
3b-iii, so FR-S-12 itself is not met. Demo step: a later slice (the review page). Bloom level: Apply. The SQL tests run only with
`TEST_DATABASE_URL`. **NOT VERIFIED:** nothing here has run on a lab; every test uses fakes or a throwaway database.

| What is checked | PRD | Test |
|---|---|---|
| A mentor queues a draft and gets its id at once (202); the count defaults to the setting, a scenario asks for at least 3, and a request that makes no sense, is not JSON or is too large is refused with a sentence and queues nothing | OPS-10, design 15.5 | `test_practice_web.py`: `test_a_mentor_queues_a_draft_and_gets_its_id_at_once`, `test_the_number_asked_for_defaults_to_the_setting`, `test_a_scenario_asks_for_at_least_three_scenes_whatever_the_setting`, `test_a_request_that_makes_no_sense_is_refused_and_nothing_is_queued`, `test_a_body_that_is_too_large_is_refused` |
| A learner, a missing CSRF token, a wrong Origin, a mentor of another course and no session are refused; another course's package is 403 and an unknown one 404; a package with no saved version is 409 | SEC-02, EXT-07 | `test_who_may_not_ask`, `test_without_a_session_nothing_is_queued_or_read`, `test_another_courses_package_is_403_and_an_unknown_one_is_404`, `test_a_package_with_no_saved_version_cannot_be_drafted_from` |
| With practice off every route is 404 | EXT-05 | `test_with_practice_off_every_route_is_404` |
| The list gives each draft without its card; one draft gives its card and where it came from, with no identity; a failed draft says why; another package's draft is 404; no card text is logged | design 15.5, SEC-09 | `test_the_list_gives_each_draft_without_its_card`, `test_one_draft_gives_its_card_and_where_it_came_from`, `test_a_failed_draft_says_why`, `test_a_draft_of_another_package_or_an_unknown_one_is_404`, `test_a_draft_read_logs_no_card_text` |
| A request is queued with its audit entry in one transaction, and if the entry cannot be written nothing is queued | OPS-06 | `test_practice_requests_sql.py`: `test_the_audit_entry_is_written_with_the_draft`, `test_an_audit_entry_that_cannot_be_written_queues_nothing` |
| The question-count setting defaults to 3 and stops the service outside 1 to 10, naming the variable; compose passes it to both services | OPS-02, OPS-01 | `test_practice_settings.py`; `test_studio_compose.py`: `test_the_practice_settings_reach_both_services_with_their_defaults` |
| The web account asks and reads with the two grants the README lists, and each is needed | SEC-09 | `test_practice_grants_sql.py` (the web cases) |

## FR-S-12 practice drafts (part): a mentor keeps, drops and edits an item, Release 5

Tests in `modules/studio/tests/practice/`. Slice 3b-ii of design 15.9, on top of the routes of the previous section. A mentor
goes through a draft one item at a time; approving (which makes a new package version) is slice 3b-iii and regenerating needs
a prompt change, so FR-S-12 itself is not met. Demo step: a later slice (the review page). Bloom level: Apply. The SQL tests run
only with `TEST_DATABASE_URL`. **NOT VERIFIED:** nothing here has run on a lab, no page calls these routes yet, and every test
uses fakes or a throwaway database.

| What is checked | PRD | Test |
|---|---|---|
| An edit replaces one item and puts only that item back to pending; the card given and the new content are left alone; a drag-and-drop exercise may change kind | design 15.4, 15.5 | `test_practice_card.py`: `test_an_edit_replaces_one_item_and_puts_only_that_item_back_to_pending`, `test_an_edit_leaves_the_card_it_was_given_and_the_new_content_alone`, `test_an_exercise_may_change_from_matching_to_ordering` |
| An edit is checked as a model answer is (schema, repeated answers, a scenario as a whole, no more scenes than were asked for); a refusal names the field and never the text | design 15.5, 15.7 | `test_an_edit_that_does_not_fit_is_refused_and_names_the_field_not_the_text`, `test_content_that_is_not_an_object_is_refused`, `test_an_edit_that_repeats_an_answer_is_refused_like_a_draft_would_be`, `test_an_edited_scenario_is_checked_as_a_whole`, `test_an_edited_scenario_may_not_have_more_scenes_than_were_asked_for` |
| The store saves an edit with the reviewer and the time, and the set's state follows from its items; an edit that does not fit changes nothing; an unknown draft or item is not found and a draft in the wrong state is a conflict | design 15.4 | `test_practice_draft_sql.py`: `test_an_edit_replaces_the_item_and_puts_only_it_back_to_pending`, `test_editing_the_only_kept_item_sends_the_set_back_to_ready`, `test_an_edit_in_a_dropped_set_brings_the_set_back`, `test_an_edit_that_does_not_fit_changes_nothing`, `test_an_edit_of_an_unknown_draft_or_item_is_not_found`, `test_an_edit_works_only_on_a_draft_that_can_be_reviewed`, `test_a_review_of_an_unknown_draft_is_not_found_and_of_a_queued_one_a_conflict` |
| A choice is saved with its audit entry in one transaction (the item's id, never its text), and if the entry cannot be written nothing is saved; a refused choice writes no entry | OPS-06 | `test_practice_review_sql.py`: `test_a_choice_is_saved_and_recorded_in_the_audit_log`, `test_an_edit_is_saved_and_recorded_without_its_text`, `test_a_choice_whose_audit_entry_cannot_be_written_is_not_saved`, `test_an_edit_whose_audit_entry_cannot_be_written_is_not_saved`, `test_a_refused_choice_writes_no_audit_entry`, `test_without_a_connection_that_can_write_nothing_is_saved` |
| `keep`, `drop` and `edit` answer with the draft; the reviewer is the session's user, never the body; a body that names no item, is not JSON or is too large is refused with a sentence | design 15.5, SEC-09 | `test_practice_web.py`: `test_a_mentor_reviews_an_item_and_gets_the_draft_back`, `test_the_reviewer_is_the_session_never_the_body`, `test_a_review_that_names_no_item_is_refused_in_words`, `test_an_edit_without_a_new_item_is_refused`, `test_a_review_body_that_is_not_json_is_refused`, `test_the_body_of_a_choice_is_small_and_an_edited_item_may_be_larger` |
| A learner, a missing CSRF token, a wrong Origin, a mentor of another course and no session are refused; another package's draft is 404; with practice off every review is 404; the store's refusals are 404, 409 and 400 with their sentences | SEC-02, EXT-07, EXT-05 | `test_who_may_not_review`, `test_without_a_session_nothing_is_reviewed`, `test_a_draft_of_another_package_or_an_unknown_one_cannot_be_reviewed`, `test_with_practice_off_a_review_is_404`, `test_a_refusal_of_the_store_is_an_answer_with_its_sentence`, `test_a_store_that_cannot_write_is_an_answer_with_a_sentence`, `test_a_source_that_cannot_review_is_a_503`, `test_a_review_logs_no_item_text` |
| The web account may update only the five review columns, and every listed grant is still needed (each is taken away in turn and the flow then fails) | SEC-09 | `test_practice_grants_sql.py`: `test_the_web_account_updates_only_the_review_columns` and the web cases |

## Player phone layout and accessibility (FR-X-10, FR-X-14, part), Release 6

Tests in `modules/video/frontend/src/pages/player-access.test.tsx`. Nothing was seen on a phone, in a browser or with a
screen reader, so neither requirement is met. Demo step:
none yet. Bloom level: Apply.

| What is checked | PRD | Test |
|---|---|---|
| Each shown pane can be put on full screen; a cue leaves it | FR-X-10 | same file; `a cue leaves full screen, so that its pane can be seen` |
| The divider moves by drag and arrow keys; side panel; the strip closes | PRD C6.4, FR-X-14 | `player-layout.test.tsx` |
| Every control has an accessible name | FR-X-14 | `every control has a name a screen reader can say` |
| The styles hold no animation or transition | FR-X-14 | `nothing moves on its own, so reduced motion has nothing to stop` |

## Grading: the sandbox role file takes TEMPORARY away (FR-G-02 in part, SEC-04; design 9.2.6, T54)

The right is taken from `PUBLIC` on the database the file is run on (guide, 30 December 2026,
[#112](https://github.com/narenccode/learnops/issues/112#issuecomment-8228859867)); the undo file grants it back.

| Requirement | Tests in `modules/grading/tests/test_grading_sandbox_claim_postgres.py` |
|---|---|
| After the role file, the sandbox role cannot create a temporary table | `test_the_role_file_takes_the_right_to_create_temporary_objects_away` |
| The undo file gives the right back to `PUBLIC` only if the role file took it away, also after a second run | `test_the_undo_restores_what_public_had_before_the_role_file` |
| The `search_path` attack still runs, with the right given to the test role only | `test_temporary_objects_never_run_inside_a_function` |

## Grading: cut output is marked, and a full work volume is `disk_limit` (FR-G-02 in part, SEC-04; design 9.2.3, T47, T50)

Built and tested with fakes only; **not run on the sandbox VM**. The worker changes, so the independent reviewer looks again.

| Requirement | Tests in `modules/grading/tests` |
|---|---|
| Output past `GRADING_SANDBOX_OUTPUT_KB` is marked `output_truncated`; the result is unchanged | `test_output_keeps_only_the_end_and_a_size_signal_is_a_full_disk`, `test_cut_output_is_marked_and_the_result_is_unchanged` |
| A volume with no space or inode left at the end of a command makes it `error` / `disk_limit`; unknown is `limits_unknown` | `test_a_full_volume_is_read_in_the_container_and_unknown_is_not_no`, `test_a_volume_left_full_voids_a_pass_and_a_fail` |
