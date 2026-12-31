"""Stable IDs and translation keys for the bundled desktop guide."""

from ..i18n import t

TIPS = {
    "pending": "help.tip.pending",
    "cleanup": "gui.cleanup_before",
    "pdf": "help.tip.pdf",
    "masking": "help.tip.masking",
    "workers": "help.tip.workers",
}

TOPICS = {
    "home": ("help.home",),
    "downloads": ("help.downloads.start", "help.downloads.folder", "gui.start_scope_draft",
                  "gui.start_blocked_empty", "gui.start_blocked_draft"),
    "queue": ("help.queue.scope", "help.queue.batch", "help.queue.organize", "gui.start_blocked_selection"),
    "recovery": ("help.recovery.steps", "gui.locate_hint", "help.editors.body", "gui.start_blocked_busy"),
    "pdf": ("help.pdf.saved", "help.pdf.batch", "gui.d07.policy_hint"),
    "reference": (),
    "interface": ("help.interface.body", "help.downloads.start", "help.reader.body"),
    "names": ("help.names.body", "help.downloads.folder", "gui.bulk_name_estimate_hint", "help.editors.body"),
    "actions": ("help.actions.body", "help.queue.scope", "help.queue.organize", "gui.cleanup_before"),
    "runs": ("help.runs.body", "help.queue.batch", "gui.pause_help", "help.outcome.body"),
    "review": ("help.review.body", "gui.d07.disclaimer", "gui.d07.range_hint", "gui.d07.policy_hint"),
    "activity": ("help.activity.body", "gui.activity_export_help", "gui.privacy_help", "help.privacy.body"),
    "settings": ("help.settings.body", "gui.performance_note", "gui.troubleshooting_note"),
    "keys": ("help.keys.body", "help.f1", "help.reader.body"),
    "system": ("help.system.body",),
    "transfer": ("help.transfer.body", "gui.transfer_review_hint", "gui.transfer_review_path_warning"),
}

REFERENCE = {
    "interface": ("language", "theme_dark", "advanced", "help.label", "input_toggle", "input_pin", "links_heading",
                  "paste", "load_links", "clear_draft", "add_queue", "clipboard_use_links", "dismiss"),
    "names": ("shared_folder", "change", "set_folder", "use_shared", "set_name", "default_name",
              "bulk_name_title", "bulk_name_pattern", "bulk_name_filename", "bulk_name_path", "bulk_name_apply",
              "dialog_ok", "dialog_cancel"),
    "actions": ("queue_search", "queue_filter_status", "queue_filter_clear", "queue_move_top", "queue_move_up",
                "queue_move_down", "retry_failed", "restart_cancelled", "remove", "remove_finished", "clear",
                "undo_cleanup", "transfer_menu", "transfer_import", "transfer_export"),
    "transfer": ("transfer_import", "transfer_export", "transfer_review_use_imported", "add_queue", "dialog_cancel"),
    "runs": ("download_pending", "add_download", "queued_only", "download_selected", "download_this_document",
             "pause", "resume", "cancel_selected", "cancel_this_document", "cancel", "stage_auto_start",
             "open_pdf", "show_folders", "review_failures"),
    "recovery": ("details", "copy_link", "copy_path", "copy_failure", "edit_link", "repair_folder", "retry_one",
                 "locate_pdf", "download_again", "open_pdf", "open_folder", "open_shared_folder", "reveal",
                 "dialog_ok", "dialog_cancel", "close_details"),
    "review": ("export_pages", "merge_selected", "merge_move_up", "merge_move_down", "merge_write", "pages_save",
               "d07.button", "d07.include", "d07.range", "d07.export_target", "d07.merge", "d07.merge_target",
               "d07.policy_stop", "d07.policy_skip", "d07.confirm", "d07.cancel_button", "open_result",
               "reveal_result", "dialog_cancel", "close_details"),
    "activity": ("activity", "activity_all_runs", "activity_errors_only", "activity_selected", "activity_follow",
                 "copy_log", "save_log", "activity_redacted_copy", "completion_sound", "completion_flash",
                 "open_when_finished", "batch_summary", "summary_never", "summary_errors", "summary_always", "quiet_completion",
                 "clipboard_suggestions", "remember_queue", "clear_history", "queue_privacy_retry"),
    "settings": ("advanced_parallel", "advanced_workers", "advanced_batch", "performance_balanced",
                 "performance_low_memory", "performance_reset", "advanced_browser", "browse",
                 "browser_use_automatic", "browser_test", "advanced_keep_temp", "troubleshooting", "advanced_retries",
                 "advanced_timeout", "advanced_render_timeout", "troubleshooting_reset"),
    "keys": ("help.topics", "help.related", "close_details", "help.label", "help.hide"),
    "system": (),
}

RELATED = {
    "home": ("downloads", "queue", "pdf", "reference"),
    "downloads": ("queue", "recovery", "pdf"),
    "queue": ("downloads", "recovery"),
    "recovery": ("downloads", "queue"),
    "pdf": ("downloads", "review", "recovery"),
    "reference": tuple(REFERENCE),
    "actions": ("queue", "runs", "names", "recovery", "review", "transfer", "keys"),
    "review": ("pdf", "runs"),
    "settings": ("activity", "system"),
}


def title(topic: str, translate=t) -> str:
    return translate(f"help.{topic}.title")


def paragraphs(topic: str, translate=t) -> tuple[str, ...]:
    if topic == "reference":
        return (translate("help.reference.body"),)
    return tuple(translate(key) for key in TOPICS[topic])


def control_key(key: str) -> str:
    return key if key.startswith("help.") else f"gui.{key}"


def control_labels(topic: str, translate=t) -> tuple[str, ...]:
    return tuple(translate(control_key(key), count="…") if key == "undo_cleanup" else translate(control_key(key))
                 for key in REFERENCE.get(topic, ()))
