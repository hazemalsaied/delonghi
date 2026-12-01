# Matrice de traçabilité

> Fichier **généré** par `scripts/trace.py`. Ne pas modifier à la main.

Colonnes : exigence de `SPEC.md`, tickets qui la couvrent, tests qui la citent dans leur docstring, statut.

| Exigence | Tickets | Tests | Statut |
|----------|---------|-------|--------|
| GEN-01 | T-035 | — | à faire |
| GEN-02 | T-034 | — | à faire |
| GEN-03 | T-051 | — | à faire |
| GEN-04 | T-051 | — | à faire |
| GEN-05 | T-051 | — | à faire |
| GEN-06 | T-001 | unit/test_scaffold.py::test_cli_entry_point_is_declared, unit/test_scaffold.py::test_project_cannot_be_uploaded_to_pypi | testée |
| GEN-10 | T-006 | contracts/test_state_store_contract.py::test_book_create_get_update, contracts/test_state_store_contract.py::test_books_filtered_by_state_and_owner, contracts/test_state_store_contract.py::test_job_with_steps_round_trip_and_update, contracts/test_state_store_contract.py::test_jobs_filtered_by_slug_and_status, contracts/test_storage_contract.py::test_binary_round_trip, contracts/test_storage_contract.py::test_json_round_trip_is_deterministic, unit/adapters/test_local_adapters.py::test_local_storage_list_on_missing_root, unit/adapters/test_local_adapters.py::test_local_storage_maps_runs_prefix_to_runs_dir, unit/adapters/test_local_adapters.py::test_local_storage_rejects_paths_outside_runs, unit/adapters/test_local_adapters.py::test_sqlite_state_persists_across_connections, unit/cli/test_cli.py::test_missing_runs_dir_is_a_usage_error_without_side_effect | testée |
| GEN-11 | T-011 | unit/adapters/test_deepseek.py::test_same_adapter_locally_and_in_the_cloud | testée |
| GEN-12 | T-007 | unit/steps/test_p0_ingest.py::test_ingest_step_rediagnoses_stored_source, unit/test_orchestrator.py::test_single_step_runs_from_existing_artifacts | testée |
| GEN-13 | T-006 | contracts/test_storage_contract.py::test_binary_round_trip, contracts/test_storage_contract.py::test_previous_version_stays_readable, unit/adapters/test_local_adapters.py::test_local_storage_cleans_up_on_failed_write | testée |
| GEN-14 | T-002 | unit/models/test_provenance.py::test_field_accepts_confidence_within_unit_interval, unit/models/test_provenance.py::test_field_defaults_to_empty_confirmations_and_alternatives, unit/models/test_provenance.py::test_field_rejects_confidence_outside_unit_interval, unit/models/test_provenance.py::test_field_rejects_unknown_source, unit/models/test_provenance.py::test_field_source_maps_to_provenance, unit/models/test_provenance.py::test_generated_field_has_generated_provenance, unit/models/test_provenance.py::test_provenance_has_exactly_the_four_spec_values, unit/steps/test_p3_metadata.py::test_field_structure_and_provenance, unit/test_sequences.py::test_revised_entries_become_manual | testée |
| GEN-15 | T-002 | unit/models/test_provenance.py::test_merge_keeps_manual_value_against_automatic_value, unit/models/test_provenance.py::test_merge_keeps_manual_value_against_generated_value, unit/models/test_provenance.py::test_merge_replaces_automatic_value_with_newer_automatic_value, unit/models/test_provenance.py::test_merge_replaces_manual_value_with_newer_manual_value, unit/models/test_provenance.py::test_merge_without_existing_value_returns_incoming, unit/steps/test_p2_cover.py::test_manual_cover_is_copied_into_a_new_version, unit/steps/test_p2_cover.py::test_manual_cover_is_not_overwritten_by_a_rerun, unit/steps/test_p3_metadata.py::test_manual_values_are_kept | testée |
| GEN-16 | T-009 | unit/test_usage_pricing.py::test_pricing_failure_still_records_the_call, unit/test_usage_pricing.py::test_pricing_function_feeds_recorder | testée |
| GEN-17 | T-002 | unit/models/test_entities.py::test_generated_by_rejects_empty_values, unit/models/test_entities.py::test_generated_by_requires_provider_model_and_prompt_version, unit/models/test_entities.py::test_generated_field_requires_generated_by, unit/models/test_entities.py::test_generated_implicit_entity_requires_generated_by, unit/models/test_entities.py::test_generated_summary_plan_requires_generated_by, unit/models/test_entities.py::test_generated_toc_entry_requires_generated_by, unit/models/test_entities.py::test_manual_implicit_entity_does_not_need_generated_by, unit/models/test_entities.py::test_summary_requires_generated_by, unit/models/test_entities.py::test_summary_with_generated_by_is_serialised_with_label, unit/models/test_entities.py::test_translation_requires_generated_by | testée |
| GEN-18 | T-032 | — | à faire |
| GEN-19 | T-011 | unit/adapters/test_deepseek.py::test_roles_resolve_to_configured_models | testée |
| ROLE-01 | T-042 | — | à faire |
| ROLE-02 | T-042 | — | à faire |
| ROLE-03 | T-042 | — | à faire |
| ROLE-04 | T-042 | — | à faire |
| ROLE-05 | T-042 | — | à faire |
| ROLE-10 | T-042 | — | à faire |
| ROLE-11 | T-042 | — | à faire |
| ROLE-12 | T-042 | — | à faire |
| ROLE-13 | T-042 | — | à faire |
| ROLE-14 | T-009 | unit/test_usage_pricing.py::test_cost_quota_exceeded_raises_explicit_error, unit/test_usage_pricing.py::test_no_quota_means_no_limit, unit/test_usage_pricing.py::test_role_defaults_used_by_guard, unit/test_usage_pricing.py::test_role_quotas_apply_unless_user_overrides | testée |
| ROLE-15 | T-009 | unit/test_usage_pricing.py::test_cost_quota_exceeded_raises_explicit_error, unit/test_usage_pricing.py::test_step_over_quota_fails_with_quota_exceeded, unit/test_usage_pricing.py::test_unknown_user_is_refused | testée |
| ARCH-01 | T-001 | unit/test_scaffold.py::test_core_does_not_import_forbidden_libraries, unit/test_scaffold.py::test_forbidden_import_detector_catches_violations, unit/test_scaffold.py::test_forbidden_import_detector_ignores_relative_imports, unit/test_scaffold.py::test_package_layout_exists | testée |
| ARCH-02 | T-001, T-006 | unit/adapters/test_local_adapters.py::test_local_adapters_satisfy_ports, unit/test_scaffold.py::test_package_layout_exists | testée |
| ARCH-03 | T-001, T-041 | unit/test_scaffold.py::test_package_layout_exists | testée |
| ARCH-04 | T-001 | unit/test_scaffold.py::test_package_layout_exists | testée |
| ARCH-05 | T-001 | unit/test_scaffold.py::test_cli_entry_point_is_declared, unit/test_scaffold.py::test_cli_help_exits_zero_and_names_the_application, unit/test_scaffold.py::test_package_layout_exists | testée |
| ARCH-06 | T-001, T-042 | unit/test_scaffold.py::test_package_layout_exists | testée |
| ARCH-07 | T-001, T-044 | unit/test_scaffold.py::test_package_layout_exists | testée |
| ARCH-08 | T-001 | unit/test_scaffold.py::test_web_and_infra_directories_exist | testée |
| ARCH-09 | T-001 | unit/test_scaffold.py::test_web_and_infra_directories_exist | testée |
| ARCH-20 | T-004 | contracts/test_storage_contract.py::test_info_gives_size_and_aware_date, contracts/test_storage_contract.py::test_list_by_prefix_is_sorted_and_recursive, contracts/test_storage_contract.py::test_missing_artifact_raises_typed_error, contracts/test_storage_contract.py::test_non_logical_paths_are_rejected, contracts/test_storage_contract.py::test_overwrite_replaces_content, unit/adapters/test_local_adapters.py::test_local_storage_directory_is_not_an_artifact, unit/adapters/test_local_adapters.py::test_local_storage_list_handles_any_prefix, unit/adapters/test_local_adapters.py::test_local_storage_write_leaves_no_temporary_file, unit/test_ports.py::test_core_exposes_the_ten_ports, unit/test_ports.py::test_fake_storage_rejects_non_logical_paths, unit/test_ports.py::test_fake_storage_round_trip_and_listing | testée |
| ARCH-21 | T-004 | contracts/test_state_store_contract.py::test_book_create_get_update, contracts/test_state_store_contract.py::test_missing_entities_are_none, contracts/test_state_store_contract.py::test_requests_filtered_by_status_and_user, contracts/test_state_store_contract.py::test_returned_entities_are_detached, contracts/test_state_store_contract.py::test_user_round_trip, unit/test_ports.py::test_core_exposes_the_ten_ports, unit/test_ports.py::test_fake_state_store_saves_and_filters_books | testée |
| ARCH-22 | T-004 | unit/test_ports.py::test_core_exposes_the_ten_ports, unit/test_ports.py::test_fake_llm_parses_structured_output, unit/test_ports.py::test_fake_llm_replays_scripted_replies_and_records_calls | testée |
| ARCH-23 | T-004 | unit/test_ports.py::test_core_exposes_the_ten_ports | testée |
| ARCH-24 | T-004, T-017 | unit/adapters/test_tesseract.py::test_adapter_satisfies_port, unit/adapters/test_tesseract.py::test_live_tesseract_on_corpus_page, unit/adapters/test_tesseract.py::test_missing_binary_is_reported, unit/adapters/test_tesseract.py::test_tesseract_failure_is_typed, unit/adapters/test_tesseract.py::test_tsv_is_parsed_into_text_words_and_confidence, unit/test_ports.py::test_core_exposes_the_ten_ports, unit/test_ports.py::test_fake_ocr_and_metadata_source_replay_scripts | testée |
| ARCH-25 | T-004, T-020 | unit/adapters/test_openlibrary.py::test_adapter_satisfies_port, unit/adapters/test_openlibrary.py::test_client_error_is_typed, unit/adapters/test_openlibrary.py::test_generic_user_agent, unit/adapters/test_openlibrary.py::test_server_errors_are_transient, unit/test_ports.py::test_core_exposes_the_ten_ports, unit/test_ports.py::test_fake_ocr_and_metadata_source_replay_scripts | testée |
| ARCH-26 | T-004 | unit/test_ports.py::test_core_exposes_the_ten_ports | testée |
| ARCH-27 | T-004 | unit/test_ports.py::test_core_exposes_the_ten_ports, unit/test_ports.py::test_fake_clock_is_controllable | testée |
| ARCH-28 | T-004 | unit/test_ports.py::test_core_exposes_the_ten_ports, unit/test_ports.py::test_fake_event_publisher_keeps_events | testée |
| ARCH-29 | T-004, T-010 | unit/adapters/test_tracers.py::test_noop_tracer_satisfies_port_and_does_nothing, unit/test_ports.py::test_core_exposes_the_ten_ports | testée |
| ARCH-33 | T-016 | unit/adapters/test_pdf_reader.py::test_full_page_image_coverage, unit/adapters/test_pdf_reader.py::test_invalid_pdf_is_refused, unit/adapters/test_pdf_reader.py::test_pages_text_outline_info_and_xmp, unit/adapters/test_pdf_reader.py::test_reader_satisfies_port, unit/adapters/test_pdf_reader.py::test_render_needs_dpi_or_width, unit/adapters/test_pdf_reader.py::test_render_produces_a_valid_png, unit/adapters/test_pdf_reader.py::test_render_webp_at_width_and_image_coverage, unit/test_ports.py::test_core_exposes_the_ten_ports | testée |
| ARCH-34 | T-019 | unit/adapters/test_image_ops.py::test_adapter_satisfies_port, unit/adapters/test_image_ops.py::test_crop_by_fractions, unit/adapters/test_image_ops.py::test_invalid_inputs_are_typed_errors, unit/adapters/test_image_ops.py::test_to_webp_keeps_aspect_ratio, unit/adapters/test_image_ops.py::test_transparent_and_palette_images_are_accepted, unit/test_ports.py::test_core_exposes_the_ten_ports | testée |
| ARCH-35 | T-024 | unit/adapters/test_docling_extractor.py::test_docling_extractor_implements_the_extractor_protocol, unit/test_ports.py::test_core_exposes_the_ten_ports | testée |
| ARCH-30 | T-004 | unit/test_ports.py::test_each_fake_satisfies_its_protocol, unit/test_ports.py::test_fake_llm_fails_when_script_is_exhausted, unit/test_ports.py::test_fake_llm_replays_scripted_replies_and_records_calls, unit/test_ports.py::test_fake_ocr_and_metadata_source_replay_scripts, unit/test_ports.py::test_fake_state_store_returns_copies, unit/test_ports.py::test_fake_state_store_saves_and_filters_books, unit/test_ports.py::test_fake_storage_round_trip_and_listing | testée |
| ARCH-31 | T-004 | unit/test_ports.py::test_container_wires_providers_to_shared_ledger_and_tracer, unit/test_ports.py::test_custom_pricing_is_applied_to_ledger_and_trace, unit/test_ports.py::test_failed_llm_call_is_recorded_then_reraised, unit/test_ports.py::test_llm_call_feeds_usage_ledger_and_tracer, unit/test_ports.py::test_vision_call_feeds_ledger_and_tracer_without_image | testée |
| ARCH-32 | T-004 | unit/adapters/test_vertex.py::test_container_wires_vertex_vision_from_configuration, unit/test_ports.py::test_adapter_selection_follows_configuration_and_runtime, unit/test_ports.py::test_container_builds_ports_from_configuration, unit/test_ports.py::test_container_wires_providers_to_shared_ledger_and_tracer, unit/test_ports.py::test_registry_entries_are_listed, unit/test_ports.py::test_registry_rejects_factory_returning_wrong_type, unit/test_ports.py::test_unknown_adapter_is_a_config_error | testée |
| ARCH-40 | T-043 | — | à faire |
| ARCH-41 | T-044 | — | à faire |
| ARCH-42 | T-044 | — | à faire |
| ARCH-43 | T-044 | — | à faire |
| ARCH-44 | T-044 | — | à faire |
| STEP-01 | T-007 | unit/test_orchestrator.py::test_fake_step_satisfies_step_protocol, unit/test_orchestrator.py::test_registry_rejects_inconsistent_steps | testée |
| STEP-02 | T-007 | unit/steps/test_p0_ingest.py::test_ingest_step_rediagnoses_stored_source, unit/test_orchestrator.py::test_step_context_builds_paths_under_step_folder | testée |
| STEP-03 | T-007 | unit/adapters/test_deepseek.py::test_temperature_comes_from_configuration_unless_overridden, unit/test_orchestrator.py::test_prompt_renders_with_jinja2, unit/test_orchestrator.py::test_step_is_idempotent | testée |
| STEP-04 | T-007 | unit/adapters/test_deepseek.py::test_prompts_come_from_the_repository_not_langfuse, unit/test_orchestrator.py::test_every_repository_prompt_is_valid, unit/test_orchestrator.py::test_latest_prompt_version_and_unknown_name, unit/test_orchestrator.py::test_malformed_prompt_is_rejected, unit/test_orchestrator.py::test_prompt_registry_loads_by_name_and_version, unit/test_orchestrator.py::test_prompt_registry_rejects_unknown_prompt, unit/test_orchestrator.py::test_prompt_render_rejects_missing_or_undeclared_variables, unit/test_orchestrator.py::test_prompt_renders_with_jinja2, unit/test_orchestrator.py::test_prompt_structure_errors | testée |
| STEP-05 | T-007 | unit/test_orchestrator.py::test_step_is_running_while_it_executes, unit/test_orchestrator.py::test_step_missing_from_job_is_reported, unit/test_orchestrator.py::test_step_result_may_request_review, unit/test_orchestrator.py::test_successful_step_is_done_with_artifacts_and_times, unit/test_orchestrator.py::test_unknown_job_or_step_is_reported | testée |
| STEP-06 | T-007 | unit/test_orchestrator.py::test_batch_keeps_completed_steps_when_a_dependency_blocks, unit/test_orchestrator.py::test_skipped_dependency_is_accepted, unit/test_orchestrator.py::test_step_refuses_to_run_with_unsatisfied_dependency | testée |
| STEP-07 | T-007 | unit/test_orchestrator.py::test_batch_keeps_completed_steps_when_a_dependency_blocks, unit/test_orchestrator.py::test_batch_reports_missing_job_and_continues, unit/test_orchestrator.py::test_batch_survives_unexpected_store_failure, unit/test_orchestrator.py::test_business_error_code_is_kept, unit/test_orchestrator.py::test_exception_marks_step_failed_with_code_message_and_trace, unit/test_orchestrator.py::test_failure_does_not_interrupt_other_documents_of_a_batch, unit/test_orchestrator.py::test_run_steps_stops_at_first_failure, unit/test_sequences.py::test_step_that_cannot_start_fails_the_document | testée |
| STEP-08 | T-007 | unit/adapters/test_deepseek.py::test_client_errors_are_not_retried, unit/adapters/test_deepseek.py::test_transient_errors_are_retried_and_traced, unit/adapters/test_vertex.py::test_vision_rate_limit_is_retried_with_a_fresh_token, unit/test_orchestrator.py::test_backoff_reuses_last_delay_when_attempts_exceed_list, unit/test_orchestrator.py::test_no_backoff_configured_means_no_wait, unit/test_orchestrator.py::test_non_transient_error_is_not_retried, unit/test_orchestrator.py::test_retries_are_exhausted_then_error_is_raised, unit/test_orchestrator.py::test_transient_error_is_retried_with_exponential_backoff | testée |
| STEP-09 | T-007 | unit/test_orchestrator.py::test_first_run_does_not_touch_other_steps, unit/test_orchestrator.py::test_rerun_ignores_dependents_absent_from_job, unit/test_orchestrator.py::test_rerun_keeps_skipped_dependents, unit/test_orchestrator.py::test_rerunning_a_step_invalidates_its_dependents | testée |
| SEQ-01 | T-008 | unit/cli/test_pipeline_commands.py::test_analyze_runs_sequence_a_and_ends_at_awaiting_validation, unit/test_sequences.py::test_article_skips_p4_and_p6, unit/test_sequences.py::test_failed_step_marks_document_failed, unit/test_sequences.py::test_failure_in_sequence_b_marks_document_failed, unit/test_sequences.py::test_job_without_document_is_reported, unit/test_sequences.py::test_sequence_a_stops_after_p8_awaiting_validation, unit/test_sequences.py::test_sequences_split_the_pipeline, unit/test_sequences.py::test_step_that_cannot_start_fails_the_document, unit/test_sequences.py::test_valid_path_through_both_sequences | testée |
| SEQ-02 | T-008 | unit/cli/test_pipeline_commands.py::test_analyze_runs_sequence_a_and_ends_at_awaiting_validation, unit/test_sequences.py::test_failed_generation_can_be_relaunched, unit/test_sequences.py::test_generation_refused_after_failed_analysis, unit/test_sequences.py::test_required_gate_stores_alerts_for_review, unit/test_sequences.py::test_sequence_a_stops_after_p8_awaiting_validation, unit/test_sequences.py::test_sequence_b_refuses_to_start_without_validation, unit/test_sequences.py::test_valid_path_through_both_sequences | testée |
| SEQ-03 | T-021 | unit/test_document_kind.py::test_article_review_covers_plan_and_metadata_only, unit/test_sequences.py::test_article_toc_cannot_be_revised | testée |
| SEQ-04 | T-030 | unit/cli/test_pipeline_commands.py::test_validate_accepts_an_admin_who_is_not_the_owner, unit/cli/test_pipeline_commands.py::test_validate_accepts_the_owner_and_multiple_documents, unit/cli/test_pipeline_commands.py::test_validate_refuses_a_non_owner_non_admin_user | testée |
| SEQ-05 | T-008 | unit/test_sequences.py::test_validate_records_author_time_and_changes_then_runs_b, unit/test_sequences.py::test_validate_requires_awaiting_validation_state | testée |
| SEQ-06 | T-008 | unit/cli/test_pipeline_commands.py::test_toc_edit_cancelled_or_unchanged_does_not_revalidate, unit/cli/test_pipeline_commands.py::test_toc_edit_revalidates_and_reruns_p7_p8, unit/test_sequences.py::test_failure_during_toc_revision_marks_document_failed, unit/test_sequences.py::test_revised_entries_become_manual, unit/test_sequences.py::test_toc_edit_during_review_reruns_p7_p8_and_waits_again, unit/test_sequences.py::test_toc_edit_outside_review_is_refused | testée |
| SEQ-07 | T-030 | unit/cli/test_pipeline_commands.py::test_validate_generate_runs_sequence_b_despite_an_off_peak_job, unit/test_sequences.py::test_validate_records_author_time_and_changes_then_runs_b, unit/test_sequences.py::test_validation_with_off_peak_schedule_plans_b | testée |
| SEQ-08 | T-008 | unit/test_sequences.py::test_auto_gate_with_alert_requires_review, unit/test_sequences.py::test_auto_gate_without_alert_starts_b, unit/test_sequences.py::test_review_gate_value_is_read_from_job | testée |
| SEQ-09 | T-008 | unit/test_sequences.py::test_alert_empty_toc_for_book_only, unit/test_sequences.py::test_alert_low_verified_ratio, unit/test_sequences.py::test_alert_plan_corrected, unit/test_sequences.py::test_article_ignores_a_leftover_toc_ratio, unit/test_sequences.py::test_auto_gate_with_alert_requires_review, unit/test_sequences.py::test_default_findings_come_from_the_book, unit/test_sequences.py::test_findings_from_book, unit/test_sequences.py::test_required_gate_stores_alerts_for_review | testée |
| SEQ-10 | T-030 | unit/cli/test_pipeline_commands.py::test_batch_runs_every_pdf_and_one_failure_does_not_stop_the_rest, unit/cli/test_pipeline_commands.py::test_validate_accepts_the_owner_and_multiple_documents | testée |
| SEQ-11 | T-008 | unit/test_sequences.py::test_stale_documents_are_reported | testée |
| SEQ-12 | T-008 | unit/test_sequences.py::test_invalid_transitions_are_refused, unit/test_sequences.py::test_transition_table_covers_every_state, unit/test_sequences.py::test_valid_path_through_both_sequences | testée |
| NAM-01 | T-005 | unit/test_naming_paths.py::test_hash_suffix_is_lowercase_first_eight_hex, unit/test_naming_paths.py::test_invalid_sha256_is_rejected, unit/test_naming_paths.py::test_normative_example_arabic, unit/test_naming_paths.py::test_normative_example_empty_base, unit/test_naming_paths.py::test_normative_example_latin, unit/test_naming_paths.py::test_slug_property | testée |
| NAM-02 | T-005 | unit/adapters/test_pdf_reader.py::test_image_xmp_is_never_taken_for_the_document_xmp, unit/adapters/test_pdf_reader.py::test_xmp_helpers, unit/steps/test_p0_ingest.py::test_ingest_falls_back_to_filename_without_xmp, unit/steps/test_p0_ingest.py::test_ingest_hashes_slugs_and_copies_source, unit/steps/test_p3_metadata.py::test_info_title_is_filtered_and_xmp_language_normalized, unit/test_naming_paths.py::test_only_pdf_extension_is_removed_from_filename, unit/test_naming_paths.py::test_unusable_xmp_title_falls_back_to_filename, unit/test_naming_paths.py::test_usable_xmp_title_is_stripped, unit/test_naming_paths.py::test_xmp_title_is_preferred_when_usable | testée |
| NAM-03 | T-005 | unit/test_naming_paths.py::test_base_normalisation_steps, unit/test_naming_paths.py::test_exact_boundary_is_kept, unit/test_naming_paths.py::test_normative_example_arabic, unit/test_naming_paths.py::test_normative_example_latin, unit/test_naming_paths.py::test_slug_property, unit/test_naming_paths.py::test_truncation_of_a_single_long_word, unit/test_naming_paths.py::test_truncation_on_hyphen_boundary | testée |
| NAM-04 | T-005 | unit/test_naming_paths.py::test_normative_example_empty_base | testée |
| NAM-05 | T-005 | unit/adapters/test_pdf_reader.py::test_image_xmp_is_never_taken_for_the_document_xmp, unit/test_naming_paths.py::test_slug_cannot_be_reassigned | testée |
| NAM-06 | T-005 | unit/test_naming_paths.py::test_original_filename_is_required_and_kept_verbatim | testée |
| NAM-07 | T-005 | unit/steps/test_p0_ingest.py::test_duplicate_is_reported, unit/test_naming_paths.py::test_duplicate_is_detected_for_same_user_only | testée |
| NAM-10 | T-005 | unit/adapters/test_local_adapters.py::test_local_storage_maps_runs_prefix_to_runs_dir, unit/steps/test_p1_descriptors.py::test_thumbnails_are_webp_300px_wide, unit/steps/test_p2_cover.py::test_two_webp_renderings_1200_and_300, unit/steps/test_p4_visual.py::test_toc_pages_captured_as_200_dpi_png, unit/test_naming_paths.py::test_document_level_files, unit/test_naming_paths.py::test_every_step_dir_matches_tree, unit/test_naming_paths.py::test_invalid_path_inputs_are_rejected, unit/test_naming_paths.py::test_step_dir_example, unit/test_naming_paths.py::test_step_file_and_page_names | testée |
| NAM-11 | T-005 | unit/test_naming_paths.py::test_every_step_dir_matches_tree, unit/test_naming_paths.py::test_step_dir_example | testée |
| NAM-12 | T-005 | contracts/test_storage_contract.py::test_previous_version_stays_readable, unit/steps/test_p2_cover.py::test_manual_cover_is_copied_into_a_new_version, unit/test_naming_paths.py::test_next_version_preserves_existing_versions, unit/test_naming_paths.py::test_next_version_starts_at_one | testée |
| P0-01 | T-016 | unit/steps/test_p0_ingest.py::test_ingest_falls_back_to_filename_without_xmp, unit/steps/test_p0_ingest.py::test_ingest_hashes_slugs_and_copies_source | testée |
| P0-02 | T-016 | unit/steps/test_p0_ingest.py::test_ingest_hashes_slugs_and_copies_source | testée |
| P0-03 | T-016, T-053 | golden/test_p0_corpus.py::test_p0_diagnosis_matches_golden, unit/adapters/test_pdf_reader.py::test_pages_text_outline_info_and_xmp, unit/steps/test_p0_ingest.py::test_diagnosis_written_and_valid, unit/steps/test_p0_ingest.py::test_text_layer_needs_twenty_alphanumeric_characters | testée |
| P0-04 | T-016 | golden/test_p0_corpus.py::test_p0_diagnosis_matches_golden, unit/adapters/test_pdf_reader.py::test_image_xmp_is_never_taken_for_the_document_xmp, unit/adapters/test_pdf_reader.py::test_pages_text_outline_info_and_xmp, unit/adapters/test_pdf_reader.py::test_xmp_helpers, unit/steps/test_p0_ingest.py::test_diagnosis_written_and_valid | testée |
| P0-05 | T-016 | golden/test_p0_corpus.py::test_p0_type_and_language_on_corpus, unit/steps/test_p0_ingest.py::test_language_detection, unit/steps/test_p0_ingest.py::test_language_sampled_on_text_pages | testée |
| P0-06 | T-016 | unit/adapters/test_pdf_reader.py::test_encrypted_pdf_is_refused, unit/steps/test_p0_ingest.py::test_encrypted_pdf_is_refused | testée |
| P0-07 | T-016, T-053 | golden/test_p0_corpus.py::test_p0_type_and_language_on_corpus, unit/steps/test_p0_ingest.py::test_native_scanned_mixed_thresholds | testée |
| P1-01 | T-018 | unit/steps/test_p1_step.py::test_head_pages_can_be_overridden, unit/steps/test_p1_step.py::test_head_pages_depend_on_document_length, unit/test_config.py::test_head_pages_auto, unit/test_config.py::test_head_pages_explicit_value_wins | testée |
| P1-02 | T-018 | unit/steps/test_p1_step.py::test_tail_analyzed_without_toc_nor_usable_bookmarks, unit/steps/test_p1_step.py::test_tail_not_analyzed_when_head_has_a_toc, unit/steps/test_p1_step.py::test_tail_not_analyzed_with_usable_bookmarks, unit/steps/test_p1_step.py::test_toc_found_by_vision_in_head_skips_the_tail, unit/steps/test_p1_step.py::test_toc_keyword_in_running_text_does_not_block_the_tail | testée |
| P1-03 | T-018 | golden/test_p1_corpus.py::test_p1_precision_on_corpus, unit/steps/test_p1_step.py::test_each_class_has_confidence_and_justification, unit/steps/test_p1_step.py::test_missing_page_in_model_output_is_invalid | testée |
| P1-04 | T-017 | unit/adapters/test_pdf_reader.py::test_full_page_image_coverage, unit/adapters/test_pdf_reader.py::test_render_webp_at_width_and_image_coverage, unit/steps/test_p1_descriptors.py::test_descriptor_from_text_layer, unit/steps/test_p1_descriptors.py::test_full_page_image_is_detected, unit/steps/test_p1_descriptors.py::test_numbered_line_ratio_counts_every_numeral_system, unit/steps/test_p1_descriptors.py::test_roman_numerals_need_leaders | testée |
| P1-05 | T-017, T-018 | unit/adapters/test_tesseract.py::test_empty_page_has_zero_confidence, unit/adapters/test_tesseract.py::test_live_tesseract_on_corpus_page, unit/adapters/test_tesseract.py::test_tsv_is_parsed_into_text_words_and_confidence, unit/steps/test_p1_descriptors.py::test_low_confidence_ocr_requests_vision, unit/steps/test_p1_descriptors.py::test_page_without_text_layer_uses_low_resolution_ocr, unit/steps/test_p1_step.py::test_single_light_call_and_vision_for_unreadable_pages, unit/steps/test_p1_step.py::test_toc_found_by_vision_in_head_skips_the_tail | testée |
| P1-06 | T-018 | golden/test_p1_corpus.py::test_p1_precision_on_corpus, unit/steps/test_p1_step.py::test_single_light_call_and_vision_for_unreadable_pages, unit/steps/test_p1_step.py::test_tail_analyzed_without_toc_nor_usable_bookmarks | testée |
| P1-07 | T-017, T-018 | unit/adapters/test_pdf_reader.py::test_render_webp_at_width_and_image_coverage, unit/steps/test_p1_descriptors.py::test_thumbnails_are_webp_300px_wide, unit/steps/test_p1_step.py::test_thumbnails_written_for_every_analyzed_page | testée |
| P1-08 | T-017 | unit/steps/test_p1_descriptors.py::test_each_keyword_is_detected, unit/steps/test_p1_descriptors.py::test_keywords_list_covers_p1_08, unit/steps/test_p1_descriptors.py::test_keywords_need_word_boundaries | testée |
| P2-01 | T-019 | unit/steps/test_p2_cover.py::test_first_cover_page_is_selected, unit/steps/test_p2_cover.py::test_page_one_when_no_cover_is_found | testée |
| P2-02 | T-019 | unit/adapters/test_image_ops.py::test_to_webp_keeps_aspect_ratio, unit/steps/test_p2_cover.py::test_render_resolution_reaches_the_large_height, unit/steps/test_p2_cover.py::test_two_webp_renderings_1200_and_300 | testée |
| P2-03 | T-019 | unit/steps/test_p2_cover.py::test_double_page_is_not_detected | testée |
| P2-04 | T-019 | unit/adapters/test_image_ops.py::test_crop_by_fractions, unit/adapters/test_openlibrary.py::test_cover_image_and_missing_cover, unit/steps/test_p2_cover.py::test_crop, unit/steps/test_p2_cover.py::test_crop_of_an_explicit_page_is_rendered_finer, unit/steps/test_p2_cover.py::test_incomplete_rectification_is_refused, unit/steps/test_p2_cover.py::test_isbn_via_cover_service, unit/steps/test_p2_cover.py::test_select_another_page, unit/steps/test_p2_cover.py::test_unknown_document_is_reported, unit/steps/test_p2_cover.py::test_unknown_isbn_is_reported, unit/steps/test_p2_cover.py::test_upload | testée |
| P2-05 | T-019 | unit/steps/test_p2_cover.py::test_crop, unit/steps/test_p2_cover.py::test_isbn_via_cover_service, unit/steps/test_p2_cover.py::test_manual_cover_is_not_overwritten_by_a_rerun, unit/steps/test_p2_cover.py::test_select_another_page, unit/steps/test_p2_cover.py::test_upload | testée |
| P2-06 | — | — | supprimée |
| P2-07 | T-019 | unit/steps/test_p2_cover.py::test_batch_document_can_be_rectified_individually | testée |
| P3-01 | T-020 | golden/test_p3_corpus.py::test_p3_title_authors_isbn_on_corpus, unit/steps/test_p3_metadata.py::test_all_fields_extracted_from_title_and_metadata_pages | testée |
| P3-02 | T-020 | unit/steps/test_p3_metadata.py::test_all_fields_extracted_from_title_and_metadata_pages, unit/steps/test_p3_metadata.py::test_no_title_or_metadata_page_skips_the_model | testée |
| P3-03 | T-020 | golden/test_p3_corpus.py::test_p3_title_authors_isbn_on_corpus, unit/steps/test_p3_metadata.py::test_external_isbns_of_other_editions_only_confirm, unit/steps/test_p3_metadata.py::test_external_never_fills_isbn, unit/steps/test_p3_metadata.py::test_isbn_by_regex_with_check_digit, unit/steps/test_p3_metadata.py::test_model_isbn_must_appear_in_the_pages, unit/test_isbn.py::test_arabic_indic_digits_are_read, unit/test_isbn.py::test_every_isbn13_built_with_its_check_digit_is_valid, unit/test_isbn.py::test_invalid_isbns_are_rejected, unit/test_isbn.py::test_isbn10_to_isbn13, unit/test_isbn.py::test_isbns_found_in_text_and_normalized, unit/test_isbn.py::test_valid_isbns_are_accepted | testée |
| P3-04 | T-020 | unit/steps/test_p3_metadata.py::test_info_title_is_filtered_and_xmp_language_normalized, unit/steps/test_p3_metadata.py::test_xmp_and_info_are_low_confidence_hints | testée |
| P3-05 | T-020 | unit/adapters/test_openlibrary.py::test_lookup_by_isbn, unit/adapters/test_openlibrary.py::test_lookup_by_title_and_author, unit/steps/test_p3_metadata.py::test_disabled_source_is_not_queried, unit/steps/test_p3_metadata.py::test_external_fills_missing_fields, unit/steps/test_p3_metadata.py::test_external_never_fills_isbn, unit/steps/test_p3_metadata.py::test_failing_source_does_not_block_the_step, unit/steps/test_p3_metadata.py::test_openlibrary_queried_by_isbn, unit/steps/test_p3_metadata.py::test_openlibrary_queried_by_title_and_author_without_isbn, unit/steps/test_p3_metadata.py::test_title_search_after_empty_isbn_search | testée |
| P3-06 | T-020 | unit/steps/test_p3_metadata.py::test_external_isbns_of_other_editions_only_confirm, unit/steps/test_p3_metadata.py::test_page_value_wins_over_external | testée |
| P3-07 | T-020 | unit/steps/test_p3_metadata.py::test_external_fills_missing_fields, unit/steps/test_p3_metadata.py::test_field_structure_and_provenance | testée |
| P3-08 | T-021 | unit/steps/test_p3_metadata.py::test_document_kind_is_set_after_extraction | testée |
| P3-09 | T-021 | unit/steps/test_p3_metadata.py::test_document_kind_is_set_after_extraction, unit/test_document_kind.py::test_no_bookmarks_nor_toc_is_an_article_whatever_the_length, unit/test_document_kind.py::test_page_threshold, unit/test_document_kind.py::test_threshold_is_configurable, unit/test_document_kind.py::test_usable_bookmarks_make_a_book | testée |
| P3-10 | T-021 | unit/test_sequences.py::test_article_ignores_a_leftover_toc_ratio, unit/test_sequences.py::test_article_to_book_reruns_p4_to_p8, unit/test_sequences.py::test_book_to_article_skips_p4_p6_and_reruns_p7_p8, unit/test_sequences.py::test_kind_change_outside_review_is_refused, unit/test_sequences.py::test_same_kind_changes_nothing | testée |
| P4-01 | T-022 | unit/steps/test_p4_toc_draft.py::test_bookmarks_strategy | testée |
| P4-02 | T-022 | unit/steps/test_p1_step.py::test_bookmarks_usable, unit/steps/test_p1_step.py::test_tail_not_analyzed_with_usable_bookmarks, unit/steps/test_p4_toc_draft.py::test_bookmarks_strategy, unit/steps/test_p4_toc_draft.py::test_two_bookmarks_are_not_enough, unit/test_document_kind.py::test_usable_bookmarks_make_a_book | testée |
| P4-03 | T-023 | unit/steps/test_p4_toc_draft.py::test_arabic_uses_visual_strategy, unit/steps/test_p4_toc_draft.py::test_visual_strategy_must_be_configured, unit/steps/test_p4_visual.py::test_arabic_book_without_bookmarks_uses_visual | testée |
| P4-04 | T-022 | unit/steps/test_p4_toc_draft.py::test_good_textual_score_does_not_use_visual, unit/steps/test_p4_toc_draft.py::test_low_textual_score_requests_visual_and_keeps_the_best, unit/steps/test_p4_visual.py::test_textual_fallback_uses_the_default_visual_strategy | testée |
| P4-05 | T-023 | unit/adapters/test_vertex.py::test_structured_vision_output_is_validated, unit/steps/test_p4_visual.py::test_no_toc_page_means_no_vision_call, unit/steps/test_p4_visual.py::test_textual_fallback_uses_the_default_visual_strategy, unit/steps/test_p4_visual.py::test_toc_pages_captured_as_200_dpi_png | testée |
| P4-06 | T-022 | unit/steps/test_p4_toc_draft.py::test_textual_entries_follow_p4_06, unit/steps/test_p4_visual.py::test_vision_answer_becomes_p4_06_entries_with_indic_numerals | testée |
| P4-07 | T-022 | unit/steps/test_p4_toc_draft.py::test_count_saturates_at_five_entries, unit/steps/test_p4_toc_draft.py::test_coverage_of_indic_numerals_and_bookmarks, unit/steps/test_p4_toc_draft.py::test_score_components_and_bounds, unit/steps/test_p4_toc_draft.py::test_score_exact_value, unit/steps/test_p4_toc_draft.py::test_score_penalizes_level_jumps, unit/steps/test_p4_toc_draft.py::test_score_penalizes_non_monotonic_pages, unit/steps/test_p4_toc_draft.py::test_score_rewards_a_monotonic_consistent_toc | testée |
| P4-08 | T-022 | unit/steps/test_p4_toc_draft.py::test_empty_toc_for_a_book_is_toc_not_found, unit/steps/test_p4_toc_draft.py::test_model_returning_no_entry_is_toc_not_found | testée |
| P4-09 | T-022 | unit/steps/test_p4_toc_draft.py::test_article_is_skipped | testée |
| P5-01 | T-024 | unit/adapters/test_docling_extractor.py::test_extract_on_corpus_pdf_gives_one_page_per_pdf_page, unit/steps/test_p5_extract.py::test_source_pdf_bytes_and_languages_are_passed_to_the_extractor, unit/steps/test_p5_extract.py::test_step_writes_docling_json_and_pages_jsonl | testée |
| P5-02 | T-024 | unit/adapters/test_docling_extractor.py::test_off_mode_never_calls_ocr_on_a_scanned_page, unit/steps/test_p5_extract.py::test_default_ocr_mode_is_auto, unit/steps/test_p5_extract.py::test_ocr_mode_is_forwarded_to_the_extractor | testée |
| P5-03 | T-024 | unit/adapters/test_docling_extractor.py::test_extract_on_corpus_pdf_gives_one_page_per_pdf_page, unit/steps/test_p5_extract.py::test_docling_json_keeps_pages_in_order, unit/steps/test_p5_extract.py::test_every_block_keeps_its_type_level_text_page_and_bbox | testée |
| P5-04 | T-024 | unit/steps/test_p5_extract.py::test_header_footer_removal_can_be_disabled_by_configuration, unit/steps/test_p5_extract.py::test_repeated_header_is_removed_from_the_pages_jsonl_flow, unit/test_cleanup.py::test_body_text_is_never_removed_even_if_repeated, unit/test_cleanup.py::test_identical_repeated_footer_is_removed_from_every_page, unit/test_cleanup.py::test_identical_repeated_header_is_removed_from_every_page, unit/test_cleanup.py::test_one_off_block_in_the_header_zone_is_kept | testée |
| P5-05 | T-024 | unit/steps/test_p5_extract.py::test_page_without_a_printed_number_has_none_values, unit/steps/test_p5_extract.py::test_printed_page_numbers_are_kept_with_their_system, unit/test_cleanup.py::test_a_digit_only_block_in_the_body_is_not_a_page_number, unit/test_cleanup.py::test_finds_a_roman_page_number_in_the_header, unit/test_cleanup.py::test_finds_an_arabic_page_number_in_the_footer, unit/test_cleanup.py::test_footer_number_wins_over_an_unrelated_header_number, unit/test_cleanup.py::test_no_header_or_footer_block_gives_no_page_number, unit/test_cleanup.py::test_non_numeric_running_footer_is_not_a_page_number | testée |
| P5-06 | T-024 | unit/steps/test_p5_extract.py::test_pages_jsonl_text_is_dehyphenated_and_nfc_normalized, unit/test_cleanup.py::test_clean_text_dehyphenates_then_normalizes, unit/test_cleanup.py::test_clean_text_normalizes_to_nfc, unit/test_cleanup.py::test_dehyphenate_rejoins_words_split_at_line_end | testée |
| P5-07 | T-024 | unit/steps/test_p5_extract.py::test_each_page_keeps_its_engine_and_confidence | testée |
| P5-08 | T-026 | unit/steps/test_p5_vision_fallback.py::test_fallback_none_leaves_sufficiently_confident_pages_unmarked, unit/steps/test_p5_vision_fallback.py::test_fallback_none_marks_low_confidence_pages, unit/steps/test_p5_vision_fallback.py::test_fallback_none_never_calls_the_vision_provider, unit/steps/test_p5_vision_fallback.py::test_fallback_vision_exact_threshold_is_not_reprocessed, unit/steps/test_p5_vision_fallback.py::test_fallback_vision_only_reprocesses_pages_below_min_confidence, unit/steps/test_p5_vision_fallback.py::test_vision_prompt_uses_the_document_main_language | testée |
| P5-09 | T-026 | unit/steps/test_p5_vision_fallback.py::test_force_vision_all_reprocesses_every_page, unit/steps/test_p5_vision_fallback.py::test_force_vision_pages_ignores_sufficient_confidence, unit/steps/test_p5_vision_fallback.py::test_force_vision_pages_is_respected_even_with_fallback_none | testée |
| P5-10 | T-024 | unit/steps/test_p5_extract.py::test_each_page_keeps_its_engine_and_confidence | testée |
| P5-11 | T-026 | unit/steps/test_p5_vision_fallback.py::test_reprocessed_page_is_marked_ocr_fallback_with_the_vision_engine, unit/steps/test_p5_vision_fallback.py::test_untouched_page_is_not_marked_ocr_fallback | testée |
| P5-12 | T-024 | unit/test_preload_docling_models.py::test_preload_only_fetches_the_layout_model | testée |
| P5-13 | T-025 | unit/steps/test_p5_elements.py::test_elements_list_contains_every_kind_present_on_the_page, unit/steps/test_p5_elements.py::test_elements_list_is_empty_without_notes_images_tables_or_figures, unit/steps/test_p5_elements.py::test_keep_configuration_excludes_the_matching_kind | testée |
| P5-14 | T-025 | unit/adapters/test_docling_extractor.py::test_every_block_gets_a_stable_unique_id, unit/adapters/test_docling_extractor.py::test_extract_on_corpus_pdf_gives_one_page_per_pdf_page, unit/steps/test_p5_elements.py::test_footnote_block_id_is_none_when_the_call_cannot_be_located, unit/steps/test_p5_elements.py::test_footnote_block_id_is_set_when_its_call_is_found_in_an_identified_block, unit/steps/test_p5_elements.py::test_footnote_element_keeps_its_call_text_and_page | testée |
| P5-15 | T-025 | unit/steps/test_p5_elements.py::test_figure_without_a_caption_block_has_no_caption, unit/steps/test_p5_elements.py::test_image_and_figure_ranks_increment_together_from_one_on_the_same_page, unit/steps/test_p5_elements.py::test_image_is_written_as_png_with_caption_bbox_and_dimensions, unit/steps/test_p5_elements.py::test_image_rank_restarts_at_one_on_the_next_page | testée |
| P5-16 | T-025 | unit/adapters/test_docling_extractor.py::test_extract_on_corpus_pdf_gives_one_page_per_pdf_page, unit/steps/test_p5_elements.py::test_table_element_keeps_its_caption_and_cells, unit/steps/test_p5_elements.py::test_table_is_written_as_structured_json_markdown_html_and_png, unit/steps/test_p5_elements.py::test_table_without_a_caption_block_has_no_caption | testée |
| P5-17 | T-025 | unit/steps/test_p5_elements.py::test_every_element_has_a_unique_id_across_the_document | testée |
| P6-01 | T-027 | unit/steps/test_p6_toc_verify.py::test_falls_back_from_titles_to_page_text | testée |
| P6-02 | T-027 | unit/steps/test_p6_toc_verify.py::test_window_search_extends_to_the_whole_document_below_threshold | testée |
| P6-03 | T-015 | unit/steps/test_p1_descriptors.py::test_numbered_line_ratio_counts_every_numeral_system, unit/steps/test_p4_toc_draft.py::test_coverage_of_indic_numerals_and_bookmarks, unit/steps/test_p4_visual.py::test_vision_answer_becomes_p4_06_entries_with_indic_numerals, unit/test_text.py::test_format_roman_bounds, unit/test_text.py::test_parse_page_number, unit/test_text.py::test_roman_round_trip | testée |
| P6-04 | T-027 | unit/steps/test_p6_toc_verify.py::test_isolated_offset_deviation_does_not_break_the_surrounding_segment, unit/steps/test_p6_toc_verify.py::test_persistent_offset_change_creates_a_new_segment, unit/test_toc_offsets.py::test_a_deviation_at_the_very_end_has_nothing_to_be_surrounded_by, unit/test_toc_offsets.py::test_a_deviation_at_the_very_start_has_nothing_to_be_surrounded_by, unit/test_toc_offsets.py::test_build_segments_merges_the_smoothed_isolated_deviation_into_one_segment, unit/test_toc_offsets.py::test_build_segments_splits_on_a_genuine_persistent_change, unit/test_toc_offsets.py::test_isolated_single_point_deviation_is_smoothed_to_the_surrounding_segment, unit/test_toc_offsets.py::test_persistent_change_over_two_entries_starts_a_new_segment | testée |
| P6-05 | T-027 | unit/steps/test_p6_toc_verify.py::test_printed_page_number_corrects_a_slightly_wrong_fuzzy_match | testée |
| P6-06 | T-027 | unit/steps/test_p6_toc_verify.py::test_status_fuzzy_for_a_weak_match_below_the_threshold, unit/steps/test_p6_toc_verify.py::test_status_missing_when_nothing_matches_anywhere, unit/steps/test_p6_toc_verify.py::test_status_verified_and_shifted | testée |
| P6-07 | T-027 | unit/steps/test_p6_toc_verify.py::test_roman_and_arabic_segments_are_independent, unit/test_toc_offsets.py::test_build_segments_merges_the_smoothed_isolated_deviation_into_one_segment | testée |
| P6-08 | T-027 | unit/steps/test_p6_toc_verify.py::test_book_toc_and_page_offsets_are_seeded_from_the_verified_result, unit/test_sequences.py::test_alert_low_verified_ratio | testée |
| P6-09 | T-027 | unit/steps/test_p6_toc_verify.py::test_book_toc_and_page_offsets_are_seeded_from_the_verified_result, unit/test_sequences.py::test_toc_edit_during_review_reruns_p7_p8_and_waits_again | testée |
| P6-10 | T-027 | unit/steps/test_p6_toc_verify.py::test_article_is_skipped_without_reading_any_input_artifact | testée |
| P7-01 | T-028 | unit/steps/test_p7_structure.py::test_tree_depth_follows_toc_levels_and_node_content_spans_to_next_title | testée |
| P7-02 | T-028 | unit/steps/test_p7_structure.py::test_node_boundaries_are_contiguous | testée |
| P7-03 | T-028 | unit/steps/test_p7_structure.py::test_node_kind_follows_toc_entry_kind_or_defaults_to_other | testée |
| P7-04 | T-028 | unit/steps/test_p7_structure.py::test_node_ids_are_positional_and_stable_across_runs | testée |
| P7-05 | T-028 | unit/steps/test_p7_structure.py::test_a_title_that_is_a_substring_of_a_larger_word_elsewhere_is_not_mismatched, unit/steps/test_p7_structure.py::test_tokens_own_plus_children_totals_equal_tokens_total_recursively | testée |
| P7-06 | T-028 | unit/steps/test_p7_structure.py::test_content_before_first_toc_entry_becomes_a_front_matter_node, unit/steps/test_p7_structure.py::test_no_front_matter_node_when_first_entry_starts_at_the_beginning | testée |
| P7-07 | T-028 | unit/steps/test_p7_structure.py::test_bibliography_and_index_nodes_are_not_summarizable_anywhere_in_the_tree | testée |
| P7-08 | T-028 | unit/steps/test_p7_structure.py::test_article_tree_may_keep_docling_titles_as_non_summarizable_children, unit/steps/test_p7_structure.py::test_article_tree_reduces_to_a_single_other_root_covering_the_whole_document | testée |
| P8-01 | T-029 | unit/steps/test_p8_summary_plan.py::test_prompt_carries_node_titles_tokens_and_thresholds | testée |
| P8-02 | T-029 | unit/steps/test_p8_summary_plan.py::test_valid_model_plan_is_kept_with_its_strategy_and_units | testée |
| P8-03 | T-029 | unit/steps/test_p8_summary_plan.py::test_valid_model_plan_is_kept_with_its_strategy_and_units | testée |
| P8-04 | T-029 | unit/steps/test_p8_summary_plan.py::test_only_the_light_llm_provider_is_called_no_embeddings | testée |
| P8-05 | T-029 | unit/steps/test_p8_summary_plan.py::test_invalid_model_plan_is_replaced_and_marked_corrected, unit/test_plan_invariants.py::test_a_lone_oversized_node_from_the_model_is_split_without_being_a_correction, unit/test_plan_invariants.py::test_a_valid_plan_is_accepted_with_tokens_recomputed, unit/test_plan_invariants.py::test_rebuild_still_splits_a_lone_oversized_leaf_when_other_invariants_fail, unit/test_sequences.py::test_plan_edit_with_missing_coverage_is_corrected | testée |
| P8-06 | T-029 | unit/test_plan_invariants.py::test_a_hand_edited_split_with_a_gap_is_rejected_and_rebuilt, unit/test_plan_invariants.py::test_a_lone_oversized_node_from_the_model_is_split_without_being_a_correction, unit/test_plan_invariants.py::test_rebuild_still_splits_a_lone_oversized_leaf_when_other_invariants_fail, unit/test_plan_invariants.py::test_split_leaf_breaks_an_oversized_node_at_paragraph_boundaries | testée |
| P8-07 | T-029 | unit/steps/test_p8_summary_plan.py::test_levels_include_part_only_when_a_part_node_exists, unit/steps/test_p8_summary_plan.py::test_levels_include_part_when_a_part_node_is_present | testée |
| P8-08 | T-029 | unit/test_plan_invariants.py::test_a_hand_edited_split_with_a_gap_is_rejected_and_rebuilt, unit/test_sequences.py::test_plan_can_only_be_revised_during_review, unit/test_sequences.py::test_plan_edit_during_review_is_revalidated_and_marked_manual, unit/test_sequences.py::test_plan_edit_with_missing_coverage_is_corrected | testée |
| P8-09 | T-029 | unit/steps/test_p8_summary_plan.py::test_article_produces_a_single_unit_plan_without_calling_a_model | testée |
| P9-01 | T-032 | — | à faire |
| P9-02 | T-032 | — | à faire |
| P9-03 | T-032 | — | à faire |
| P9-04 | T-032 | — | à faire |
| P9-05 | T-032 | — | à faire |
| P9-06 | T-032 | — | à faire |
| P9-07 | T-032 | — | à faire |
| P9-08 | T-032 | — | à faire |
| P9-09 | T-032 | — | à faire |
| P10-01 | T-033 | — | à faire |
| P10-02 | T-033 | — | à faire |
| P10-03 | T-033 | — | à faire |
| P10-04 | T-033 | unit/models/test_entities.py::test_generated_implicit_entity_requires_generated_by | testée |
| P10-05 | T-033 | — | à faire |
| P11-01 | T-034 | — | à faire |
| P11-02 | T-034 | — | à faire |
| P11-03 | T-034 | unit/test_config.py::test_translation_targets_auto, unit/test_config.py::test_translation_targets_auto_with_unknown_language_is_reported, unit/test_config.py::test_translation_targets_explicit_excludes_main_language, unit/test_config.py::test_translation_targets_explicit_with_unknown_language_are_kept | testée |
| P11-04 | T-034 | — | à faire |
| P11-05 | T-034 | — | à faire |
| P11-06 | T-034 | — | à faire |
| P11-07 | T-034 | — | à faire |
| P11-08 | T-034 | — | à faire |
| P12-01 | T-035 | — | à faire |
| P12-02 | T-035 | — | à faire |
| P12-03 | T-035 | — | à faire |
| P12-04 | T-035 | — | à faire |
| P12-05 | T-035 | — | à faire |
| P12-06 | T-035 | — | à faire |
| P12-07 | T-035 | — | à faire |
| P12-08 | T-035 | — | à faire |
| P13-01 | T-036 | — | à faire |
| P13-02 | T-036 | unit/models/test_schema_export.py::test_book_schema_excludes_chunks | testée |
| P13-03 | T-036 | — | à faire |
| P13-04 | T-036 | — | à faire |
| P13-05 | T-037 | — | à faire |
| P13-06 | T-037 | — | à faire |
| P13-07 | T-037 | — | à faire |
| P13-08 | T-036 | — | à faire |
| USE-01 | T-009 | contracts/test_usage_ledger_contract.py::test_record_returns_distinct_ids_and_round_trips, unit/adapters/test_vertex.py::test_ledger_records_tokens_and_one_page, unit/test_ports.py::test_llm_call_feeds_usage_ledger_and_tracer, unit/test_usage_pricing.py::test_provider_without_peak_is_flat | testée |
| USE-02 | T-009 | unit/test_usage_pricing.py::test_container_prices_calls_and_mirrors_usage, unit/test_usage_pricing.py::test_container_refuses_unpriced_configured_models, unit/test_usage_pricing.py::test_cost_peak_then_off_peak, unit/test_usage_pricing.py::test_model_prices_are_checked_before_any_call, unit/test_usage_pricing.py::test_pricing_function_feeds_recorder, unit/test_usage_pricing.py::test_unknown_cached_price_falls_back_to_input_price, unit/test_usage_pricing.py::test_unknown_price_with_consumption_is_an_error | testée |
| USE-03 | T-009 | unit/test_usage_pricing.py::test_cost_per_page, unit/test_usage_pricing.py::test_invalid_grid_entries_are_rejected, unit/test_usage_pricing.py::test_repository_grid_prices_the_default_models, unit/test_usage_pricing.py::test_repository_pricing_file_is_valid, unit/test_usage_pricing.py::test_unreadable_pricing_file_is_a_config_error, unit/test_usage_pricing.py::test_windowed_prices_need_provider_windows | testée |
| USE-04 | T-009 | contracts/test_usage_ledger_contract.py::test_record_returns_distinct_ids_and_round_trips, unit/test_usage_pricing.py::test_container_prices_calls_and_mirrors_usage, unit/test_usage_pricing.py::test_record_written_to_ledger_and_usage_jsonl | testée |
| USE-05 | T-009 | contracts/test_usage_ledger_contract.py::test_filters_by_slug_version_and_since, unit/cli/test_cli.py::test_usage_by_model, unit/test_usage_pricing.py::test_aggregation_by_user_needs_owners, unit/test_usage_pricing.py::test_aggregations_by_every_dimension, unit/test_usage_pricing.py::test_ledger_filter_since, unit/test_usage_pricing.py::test_summary_per_step_and_model | testée |
| USE-06 | T-009 | unit/test_usage_pricing.py::test_cost_quota_exceeded_raises_explicit_error, unit/test_usage_pricing.py::test_quota_reached_refuses_even_without_estimate, unit/test_usage_pricing.py::test_role_defaults_used_by_guard, unit/test_usage_pricing.py::test_step_over_quota_fails_with_quota_exceeded | testée |
| USE-07 | T-009 | unit/adapters/test_deepseek.py::test_second_invalid_response_raises_invalid_model_output, unit/adapters/test_deepseek.py::test_transient_errors_are_retried_and_traced, unit/adapters/test_vertex.py::test_vision_rate_limit_is_retried_with_a_fresh_token, unit/test_ports.py::test_failed_call_keeps_billed_tokens, unit/test_ports.py::test_failed_llm_call_is_recorded_then_reraised, unit/test_usage_pricing.py::test_failed_call_is_recorded, unit/test_usage_pricing.py::test_pricing_failure_still_records_the_call | testée |
| SCH-01 | T-009 | unit/test_usage_pricing.py::test_always_peak_provider_is_reported, unit/test_usage_pricing.py::test_naive_datetime_is_refused, unit/test_usage_pricing.py::test_next_off_peak_start, unit/test_usage_pricing.py::test_next_off_peak_start_across_midnight_and_chained_windows, unit/test_usage_pricing.py::test_repository_pricing_file_is_valid, unit/test_usage_pricing.py::test_unknown_provider_is_never_peak, unit/test_usage_pricing.py::test_window_bounds, unit/test_usage_pricing.py::test_window_crossing_midnight, unit/test_usage_pricing.py::test_window_uses_utc_whatever_the_timezone, unit/test_usage_pricing.py::test_windowed_prices_need_provider_windows | testée |
| SCH-02 | T-009 | unit/test_usage_pricing.py::test_repository_deepseek_windows_match_sch02 | testée |
| SCH-03 | T-038 | — | à faire |
| SCH-04 | T-038 | — | à faire |
| SCH-05 | T-038, T-044 | — | à faire |
| SCH-06 | T-038 | — | à faire |
| SCH-07 | T-038 | unit/test_config.py::test_llm_schedule_auto | testée |
| SCH-08 | T-038 | — | à faire |
| SCH-09 | T-038 | — | à faire |
| CFG-01 | T-003 | unit/test_config.py::test_default_yaml_declares_every_model_key, unit/test_config.py::test_default_yaml_matches_model_defaults, unit/test_config.py::test_load_config_without_layers_returns_defaults, unit/test_config.py::test_model_defaults_follow_reference_configuration | testée |
| CFG-02 | T-003 | unit/test_config.py::test_api_payload_validates_with_same_model, unit/test_config.py::test_deep_merge_replaces_lists_and_keeps_siblings, unit/test_config.py::test_duplicate_languages_are_rejected, unit/test_config.py::test_empty_yaml_file_is_an_empty_layer, unit/test_config.py::test_inconsistent_bounds_are_rejected, unit/test_config.py::test_invalid_enum_value_is_rejected, unit/test_config.py::test_invalid_file_layer_raises_config_error, unit/test_config.py::test_invalid_yaml_raises_config_error, unit/test_config.py::test_load_config_files_merges_layers_in_order, unit/test_config.py::test_load_config_files_rejects_non_mapping, unit/test_config.py::test_unknown_nested_key_is_rejected, unit/test_config.py::test_unknown_top_level_key_is_rejected | testée |
| CFG-03 | T-003 | unit/cli/test_cli.py::test_schema_writes_the_three_json_schemas, unit/models/test_schema_export.py::test_rendered_schemas_are_book_chunk_and_config, unit/test_config.py::test_config_schema_is_rendered | testée |
| CFG-04 | T-003 | unit/test_config.py::test_effective_config_dump_does_not_depend_on_layer_key_order, unit/test_config.py::test_effective_config_dump_is_deterministic_and_round_trips | testée |
| CFG-05 | T-003 | unit/test_config.py::test_expected_presets_exist, unit/test_config.py::test_preset_loads_and_only_overrides_existing_keys, unit/test_config.py::test_presets_differ_from_defaults | testée |
| CFG-06 | T-003 | unit/adapters/test_deepseek.py::test_missing_api_key_is_a_config_error, unit/adapters/test_tracers.py::test_factory_with_keys_builds_langfuse_tracer_with_config, unit/adapters/test_vertex.py::test_missing_project_is_a_config_error, unit/adapters/test_vertex.py::test_project_falls_back_to_adc_project, unit/test_config.py::test_secret_like_keys_are_refused, unit/test_config.py::test_secret_like_value_in_list_is_refused, unit/test_config.py::test_secret_like_values_are_refused, unit/test_config.py::test_shipped_yaml_files_contain_no_secret | testée |
| CLI-01 | T-013 | unit/cli/test_cli.py::test_commands_are_registered | testée |
| CLI-02 | T-013 | unit/cli/test_cli.py::test_custom_config_file_is_loaded, unit/cli/test_cli.py::test_default_runs_dir_is_dot_runs, unit/cli/test_cli.py::test_every_command_accepts_config_and_runs_dir | testée |
| CLI-03 | T-013 | unit/cli/test_cli.py::test_pdf_path_and_slug_designate_the_same_document, unit/cli/test_cli.py::test_unknown_document_is_a_usage_error | testée |
| CLI-04 | T-013 | unit/cli/test_cli.py::test_exit_code_runtime_error_is_one, unit/cli/test_cli.py::test_exit_code_success_is_zero, unit/cli/test_cli.py::test_exit_code_three_when_steps_wait, unit/cli/test_cli.py::test_exit_code_usage_error_is_two, unit/cli/test_cli.py::test_missing_runs_dir_is_a_usage_error_without_side_effect, unit/cli/test_cli.py::test_unknown_document_is_a_usage_error, unit/cli/test_cli.py::test_usage_rejects_unknown_dimension | testée |
| CLI-05 | T-013 | contracts/test_storage_contract.py::test_info_gives_size_and_aware_date, unit/cli/test_cli.py::test_artifacts_filter_by_step_and_open, unit/cli/test_cli.py::test_artifacts_json_lists_step_status_file_size_date, unit/cli/test_cli.py::test_open_with_json_is_refused, unit/cli/test_cli.py::test_status_json, unit/cli/test_cli.py::test_status_text_output, unit/cli/test_cli.py::test_usage_by_model, unit/cli/test_cli.py::test_usage_by_step_is_default_and_has_text_output | testée |
| API-01 | T-042 | — | à faire |
| API-02 | T-042 | — | à faire |
| API-03 | T-042 | — | à faire |
| API-04 | T-045 | — | à faire |
| API-05 | T-042 | — | à faire |
| NFR-ML-01 | T-015 | unit/steps/test_p3_metadata.py::test_info_title_is_filtered_and_xmp_language_normalized, unit/test_text.py::test_language_code_mapping, unit/test_text.py::test_undetermined_and_unknown_languages | testée |
| NFR-ML-02 | T-015 | unit/test_isbn.py::test_arabic_indic_digits_are_read, unit/test_text.py::test_arabic_diacritics_and_tatweel_are_removed, unit/test_text.py::test_arabic_letters_are_unified, unit/test_text.py::test_arabic_punctuation_is_removed, unit/test_text.py::test_nfc_lowercase_spaces_and_punctuation, unit/test_text.py::test_normalize_is_idempotent, unit/test_text.py::test_same_title_written_differently_normalizes_identically | testée |
| NFR-ML-03 | T-015 | unit/test_text.py::test_original_text_is_never_modified | testée |
| NFR-ML-04 | T-046 | — | à faire |
| DATA-01 | T-002 | unit/models/test_entities.py::test_book_fields_match_spec_14_2, unit/models/test_entities.py::test_entities_are_pydantic_models_in_core_models | testée |
| DATA-02 | T-002 | unit/cli/test_cli.py::test_schema_writes_the_three_json_schemas, unit/models/test_entities.py::test_schema_version_is_semver_with_major_1, unit/models/test_schema_export.py::test_book_schema_excludes_chunks, unit/models/test_schema_export.py::test_committed_schemas_match_generated_schemas, unit/models/test_schema_export.py::test_rendered_schemas_are_book_chunk_and_config, unit/models/test_schema_export.py::test_rendered_schemas_are_valid_json_with_version, unit/models/test_schema_export.py::test_schema_rendering_is_deterministic | testée |
| DATA-03 | T-002 | unit/models/test_entities.py::test_persisted_entity_declares_schema_version, unit/models/test_entities.py::test_persisted_entity_schema_lists_schema_version, unit/models/test_entities.py::test_schema_version_is_semver_with_major_1, unit/models/test_schema_export.py::test_rendered_schemas_are_valid_json_with_version, unit/steps/test_p0_ingest.py::test_diagnosis_written_and_valid | testée |
| DATA-10 | T-041 | — | à faire |
| DATA-11 | T-041 | — | à faire |
| DATA-12 | T-041 | — | à faire |
| EVT-01 | T-036 | unit/test_ports.py::test_fake_event_publisher_keeps_events | testée |
| UI-01 | T-045 | — | à faire |
| UI-02 | T-045 | — | à faire |
| UI-03 | T-051 | — | à faire |
| UI-04 | T-045 | — | à faire |
| UI-05 | T-045 | — | à faire |
| UI-10 | T-051 | — | à faire |
| UI-11 | T-046 | — | à faire |
| UI-12 | T-046 | — | à faire |
| UI-13 | T-047 | — | à faire |
| UI-14 | T-048 | — | à faire |
| UI-15 | T-047 | — | à faire |
| UI-16 | T-048 | — | à faire |
| UI-17 | T-047 | — | à faire |
| UI-18 | T-047 | — | à faire |
| UI-19 | T-049 | — | à faire |
| UI-20 | T-049 | — | à faire |
| UI-22 | T-048 | — | à faire |
| UI-23 | T-046 | — | à faire |
| UI-21 | T-050 | — | à faire |
| AI-01 | T-011 | integration/test_deepseek_live.py::test_live_structured_call, unit/adapters/test_deepseek.py::test_text_request_is_not_in_json_mode, unit/adapters/test_deepseek.py::test_valid_response_is_parsed_into_schema | testée |
| AI-02 | T-012, T-052 | integration/test_vertex_live.py::test_live_vision_call, unit/adapters/test_vertex.py::test_base_url_global_and_regional, unit/adapters/test_vertex.py::test_container_wires_vertex_vision_from_configuration, unit/adapters/test_vertex.py::test_factory_without_model_is_a_config_error, unit/adapters/test_vertex.py::test_ledger_records_tokens_and_one_page, unit/adapters/test_vertex.py::test_page_png_is_sent_and_text_returned, unit/adapters/test_vertex.py::test_vision_role_can_be_reassigned_to_gemini | testée |
| AI-03 | T-011, T-052 | unit/adapters/test_deepseek.py::test_factory_without_model_is_a_config_error, unit/adapters/test_deepseek.py::test_roles_resolve_to_configured_models, unit/adapters/test_deepseek.py::test_temperature_comes_from_configuration_unless_overridden, unit/adapters/test_vertex.py::test_vertex_text_provider_for_optional_roles, unit/adapters/test_vertex.py::test_vision_role_can_be_reassigned_to_gemini, unit/test_ports.py::test_container_builds_ports_from_configuration | testée |
| AI-04 | T-011 | integration/test_deepseek_live.py::test_live_structured_call, unit/adapters/test_deepseek.py::test_invalid_response_is_retried_once_with_validation_error, unit/adapters/test_deepseek.py::test_second_invalid_response_raises_invalid_model_output, unit/adapters/test_deepseek.py::test_valid_response_is_parsed_into_schema, unit/adapters/test_vertex.py::test_structured_vision_output_is_validated, unit/adapters/test_vertex.py::test_vision_invalid_output_retry_resends_image_but_never_traces_it, unit/steps/test_p1_step.py::test_missing_page_in_model_output_is_invalid | testée |
| AI-05 | T-011 | integration/test_deepseek_live.py::test_live_structured_call, unit/adapters/test_deepseek.py::test_cached_tokens_from_openai_style_details, unit/adapters/test_deepseek.py::test_estimate_tokens_is_conservative, unit/adapters/test_deepseek.py::test_tokens_estimated_when_usage_is_missing, unit/adapters/test_deepseek.py::test_tokens_read_from_response_including_cache | testée |
| AI-06 | T-010 | unit/adapters/test_deepseek.py::test_tracer_receives_ledger_cost_and_explicit_generation, unit/adapters/test_tracers.py::test_hierarchy_of_a_step_with_two_suboperations_and_three_calls | testée |
| OBS-01 | T-010 | unit/test_scaffold.py::test_core_does_not_import_forbidden_libraries | testée |
| OBS-02 | T-010 | integration/test_langfuse_live.py::test_live_trace_is_sent_to_langfuse, unit/adapters/test_tracers.py::test_factory_with_keys_builds_langfuse_tracer_with_config | testée |
| OBS-03 | T-010 | unit/adapters/test_tracers.py::test_factory_under_pytest_stays_noop_even_with_keys, unit/adapters/test_tracers.py::test_factory_without_keys_gives_noop_tracer, unit/adapters/test_tracers.py::test_noop_factory_for_tracer_noop, unit/adapters/test_tracers.py::test_noop_tracer_satisfies_port_and_does_nothing | testée |
| OBS-04 | T-010 | integration/test_langfuse_live.py::test_live_trace_is_sent_to_langfuse, unit/adapters/test_tracers.py::test_concurrent_traces_do_not_mix_sessions, unit/adapters/test_tracers.py::test_hierarchy_of_a_step_with_two_suboperations_and_three_calls | testée |
| OBS-05 | T-010 | unit/adapters/test_tracers.py::test_factory_resolves_environment, unit/adapters/test_tracers.py::test_trace_tags_and_metadata, unit/test_config.py::test_environment_auto, unit/test_config.py::test_environment_explicit_value_wins | testée |
| OBS-06 | T-010 | unit/adapters/test_tracers.py::test_generation_attributes | testée |
| OBS-07 | T-011 | unit/adapters/test_deepseek.py::test_tracer_receives_ledger_cost_and_explicit_generation, unit/adapters/test_tracers.py::test_generation_attributes, unit/test_ports.py::test_custom_pricing_is_applied_to_ledger_and_trace | testée |
| OBS-08 | T-011 | unit/adapters/test_deepseek.py::test_prompts_come_from_the_repository_not_langfuse | testée |
| OBS-09 | T-011 | unit/adapters/test_deepseek.py::test_tracer_receives_ledger_cost_and_explicit_generation | testée |
| OBS-10 | T-012, T-052 | unit/adapters/test_vertex.py::test_generation_is_explicit_with_page_reference_and_no_image | testée |
| OBS-11 | T-010 | unit/adapters/test_tracers.py::test_binary_input_is_dropped_defensively, unit/adapters/test_tracers.py::test_metadata_only_sends_no_input_or_output, unit/adapters/test_tracers.py::test_vision_image_is_never_sent, unit/adapters/test_vertex.py::test_generation_is_explicit_with_page_reference_and_no_image, unit/adapters/test_vertex.py::test_vision_invalid_output_retry_resends_image_but_never_traces_it, unit/test_ports.py::test_vision_call_feeds_ledger_and_tracer_without_image | testée |
| OBS-12 | T-010 | unit/adapters/test_tracers.py::test_flush_is_called_at_exit_even_after_an_exception | testée |
| OBS-13 | T-010 | unit/adapters/test_tracers.py::test_langfuse_errors_never_fail_the_call | testée |
| OBS-14 | T-010 | unit/adapters/test_deepseek.py::test_invalid_response_is_retried_once_with_validation_error, unit/adapters/test_deepseek.py::test_second_invalid_response_raises_invalid_model_output, unit/adapters/test_deepseek.py::test_transient_errors_are_retried_and_traced, unit/adapters/test_tracers.py::test_failed_call_is_an_error_generation, unit/adapters/test_vertex.py::test_vision_rate_limit_is_retried_with_a_fresh_token, unit/test_ports.py::test_failed_llm_call_is_recorded_then_reraised | testée |
| OBS-15 | T-039 | — | à faire |
| OBS-16 | T-039 | — | à faire |
| OBS-17 | T-010 | unit/adapters/test_tracers.py::test_factory_with_keys_builds_langfuse_tracer_with_config, unit/adapters/test_tracers.py::test_sample_rate_one_sends_everything, unit/adapters/test_tracers.py::test_sample_rate_zero_sends_nothing, unit/adapters/test_tracers.py::test_sampling_is_decided_per_trace | testée |
| OBS-18 | T-039 | — | à faire |
| INF-01 | T-040 | — | à faire |
| INF-02 | T-040 | — | à faire |
| INF-03 | T-040 | — | à faire |
| INF-04 | T-044 | — | à faire |
| INF-05 | T-040 | — | à faire |
| INF-06 | T-040 | — | à faire |
| INF-07 | T-044 | — | à faire |
| INF-08 | T-001, T-044 | unit/test_scaffold.py::test_ci_has_lint_type_and_test_jobs, unit/test_scaffold.py::test_ci_runs_on_every_push | testée |
| INF-09 | T-040 | — | à faire |
| NFR-01 | T-040 | — | à faire |
| NFR-02 | T-040 | — | à faire |
| NFR-03 | T-051 | — | à faire |
| NFR-10 | T-051 | — | à faire |
| NFR-11 | T-042 | — | à faire |
| NFR-12 | T-038 | — | à faire |
| NFR-20 | T-041 | — | à faire |
| NFR-21 | T-041 | — | à faire |
| NFR-22 | T-016 | unit/steps/test_p0_ingest.py::test_file_above_max_upload_is_refused | testée |
| NFR-30 | T-042 | — | à faire |
| NFR-31 | T-042 | — | à faire |
| NFR-32 | T-042 | — | à faire |
| NFR-33 | T-042 | — | à faire |
| NFR-40 | T-050 | — | à faire |
| NFR-41 | T-050 | — | à faire |
| QA-01 | T-014 | — | exemptée |
| QA-02 | T-014 | unit/test_trace.py::test_check_reports_a_stale_matrix, unit/test_trace.py::test_clean_project_has_no_anomaly, unit/test_trace.py::test_done_ticket_requirement_without_test_is_reported, unit/test_trace.py::test_ids_are_read_before_the_colon, unit/test_trace.py::test_main_writes_matrix, unit/test_trace.py::test_matrix_format_is_stable, unit/test_trace.py::test_repository_is_traceable, unit/test_trace.py::test_requirement_without_ticket_is_reported, unit/test_trace.py::test_requirements_are_extracted_from_spec_tables, unit/test_trace.py::test_ticket_headers_and_test_docstrings_are_parsed, unit/test_trace.py::test_todo_ticket_without_test_is_not_an_anomaly, unit/test_trace.py::test_unknown_and_deleted_ids_are_reported | testée |
| QA-03 | T-001 | unit/test_scaffold.py::test_ci_has_lint_type_and_test_jobs, unit/test_scaffold.py::test_core_coverage_threshold_is_85_percent | testée |
| QA-04 | T-014, T-053 | unit/test_test_harness.py::test_missing_corpus_file_skips_with_explicit_message | testée |
| QA-05 | T-014 | golden/test_p0_corpus.py::test_p0_diagnosis_matches_golden, unit/test_test_harness.py::test_golden_mismatch_fails_and_update_rewrites, unit/test_test_harness.py::test_missing_golden_file_fails_with_hint | testée |
| QA-06 | T-001, T-014 | integration/test_deepseek_live.py::test_live_structured_call, integration/test_vertex_live.py::test_live_vision_call, unit/adapters/test_tesseract.py::test_live_tesseract_on_corpus_page, unit/adapters/test_tracers.py::test_factory_under_pytest_stays_noop_even_with_keys, unit/test_scaffold.py::test_live_marked_test_is_deselected_by_default, unit/test_scaffold.py::test_live_marker_is_declared_and_excluded_by_default, unit/test_test_harness.py::test_cassette_is_recorded_then_replayed, unit/test_test_harness.py::test_live_test_may_use_network_guard_free, unit/test_test_harness.py::test_local_unix_sockets_stay_allowed, unit/test_test_harness.py::test_network_call_outside_live_fails, unit/test_test_harness.py::test_recorder_keeps_non_json_bodies | testée |
| QA-07 | T-001 | unit/test_scaffold.py::test_ci_has_lint_type_and_test_jobs, unit/test_scaffold.py::test_mypy_is_strict_on_core, unit/test_scaffold.py::test_ruff_lint_and_format_are_configured | testée |
| QA-08 | T-031 | — | à faire |
| QA-09 | T-039 | — | à faire |

**329 exigences actives** : 212 testées, 1 exemptées, 116 à faire.
