-- Production's schema when Alembic was adopted (2026-12-06): every numbered
-- migration through 111. Byte-identical to beta's. tests/test_alembic.py builds
-- a database from this, applies every Alembic revision, and checks the models.
CREATE TABLE users (
	id INTEGER NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	name VARCHAR(255), 
	callsign VARCHAR(50), 
	gmrs_callsign VARCHAR(50), 
	callsigns TEXT, 
	role VARCHAR(5), 
	oauth_provider VARCHAR(50), 
	oauth_id VARCHAR(255), 
	is_active BOOLEAN, 
	email_notifications BOOLEAN, 
	notify_net_start BOOLEAN, 
	notify_net_close BOOLEAN, 
	notify_net_reminder BOOLEAN, 
	show_activity_in_chat BOOLEAN, 
	location_awareness BOOLEAN, 
	sms_gateway VARCHAR(255), 
	skywarn_number VARCHAR(50), 
	location VARCHAR(255), 
	live_location VARCHAR(50), 
	live_location_updated DATETIME, 
	prefer_utc BOOLEAN, 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME, notify_ics309 BOOLEAN DEFAULT 0, last_active DATETIME, unsubscribe_token VARCHAR(64), notify_whats_new BOOLEAN DEFAULT 0, timezone VARCHAR(64), schedule_age_bypass BOOLEAN DEFAULT 0, avatar_url VARCHAR(500) NULL, walkthrough_seen BOOLEAN DEFAULT 0 NOT NULL, previous_callsigns TEXT DEFAULT '[]' NOT NULL, dashboard_sort_order TEXT NOT NULL DEFAULT 'status', schedule_sort_order TEXT NOT NULL DEFAULT 'date', theme TEXT, notify_traffic_reminder INTEGER NOT NULL DEFAULT 1, password_hash VARCHAR(255), failed_password_attempts INTEGER NOT NULL DEFAULT 0, password_locked_until DATETIME, mfa_enabled BOOLEAN NOT NULL DEFAULT 0, mfa_secret_encrypted TEXT, mfa_backup_codes TEXT, mfa_pending_secret_encrypted TEXT, website_url VARCHAR(500), locked_fields TEXT NOT NULL DEFAULT '[]', live_location_town VARCHAR(100), banned_callsign VARCHAR(50), hide_while_watching BOOLEAN NOT NULL DEFAULT 0, 
	PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_users_oauth_id ON users (oauth_id);
CREATE UNIQUE INDEX ix_users_gmrs_callsign ON users (gmrs_callsign);
CREATE INDEX ix_users_id ON users (id);
CREATE UNIQUE INDEX ix_users_callsign ON users (callsign);
CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE TABLE frequencies (
	id INTEGER NOT NULL, 
	frequency VARCHAR(50), 
	mode VARCHAR(50) NOT NULL, 
	network VARCHAR(100), 
	talkgroup VARCHAR(50), 
	description VARCHAR(255), 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP, created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL, "offset" VARCHAR(16), "tx_tone" VARCHAR(16), "rx_tone" VARCHAR(16), "bandwidth" VARCHAR(1), 
	PRIMARY KEY (id)
);
CREATE INDEX ix_frequencies_id ON frequencies (id);
CREATE TABLE field_definitions (
	id INTEGER NOT NULL, 
	name VARCHAR(50) NOT NULL, 
	label VARCHAR(100) NOT NULL, 
	field_type VARCHAR(20), 
	options TEXT, 
	placeholder VARCHAR(200), 
	default_enabled BOOLEAN, 
	default_required BOOLEAN, 
	is_builtin BOOLEAN, 
	is_archived BOOLEAN, 
	sort_order INTEGER, 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME, spam_guard_enabled BOOLEAN NOT NULL DEFAULT 1, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);
CREATE INDEX ix_field_definitions_id ON field_definitions (id);
CREATE TABLE app_settings (
	id INTEGER NOT NULL, 
	default_field_config TEXT, 
	field_labels TEXT, 
	updated_at DATETIME, schedule_min_account_age_days INTEGER DEFAULT 7, schedule_min_net_participations INTEGER DEFAULT 1, schedule_max_per_day INTEGER DEFAULT 5, session_lifetime_days INTEGER DEFAULT 30, session_rolling_renewal BOOLEAN DEFAULT 1, maintenance_banner_enabled INTEGER NOT NULL DEFAULT 0, maintenance_banner_message TEXT, maintenance_banner_dismissible INTEGER NOT NULL DEFAULT 1, maintenance_banner_scheduled_start TEXT, maintenance_banner_scheduled_end TEXT, default_theme TEXT NOT NULL DEFAULT 'ectlogger-blue', default_color_mode TEXT NOT NULL DEFAULT 'light', custom_theme_json TEXT, custom_logo_url TEXT, traffic_reminder_enabled INTEGER NOT NULL DEFAULT 1, gravatar_enabled BOOLEAN DEFAULT 1, signin_alert_enabled BOOLEAN DEFAULT 1, signin_alert_threshold INTEGER DEFAULT 5, signin_alert_window_minutes INTEGER DEFAULT 15, mute_alert_enabled BOOLEAN DEFAULT 1, mute_alert_threshold INTEGER DEFAULT 3, mute_alert_window_days INTEGER DEFAULT 30, 
	PRIMARY KEY (id)
);
CREATE TABLE net_templates (
	id INTEGER NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	description TEXT, 
	info_url VARCHAR(500), 
	script TEXT, 
	owner_id INTEGER, 
	field_config TEXT, 
	is_active BOOLEAN, 
	schedule_type VARCHAR(20), 
	schedule_config TEXT, 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME, ics309_enabled BOOLEAN DEFAULT 0, topic_of_week_enabled BOOLEAN DEFAULT 0, topic_of_week_prompt VARCHAR(500), poll_enabled BOOLEAN DEFAULT 0, poll_question VARCHAR(500), stream_url VARCHAR(500), announcements TEXT, fifth_week_user_id INTEGER NULL, mobile_priority_sort INTEGER NOT NULL DEFAULT 1, chat_grace_period_minutes INTEGER, self_checkin_enabled INTEGER NOT NULL DEFAULT 1, auto_lobby_minutes INTEGER, propagation_logging_enabled INTEGER NOT NULL DEFAULT 0, traffic_enabled INTEGER NOT NULL DEFAULT 1, traffic_escalation_digest INTEGER NOT NULL DEFAULT 0, traffic_form_types TEXT, traffic_strip_form_type VARCHAR(32), traffic_strip_template TEXT, self_can_hear_enabled INTEGER NOT NULL DEFAULT 1, rotation_anchor_date DATETIME, logo_url VARCHAR(500), authenticated BOOLEAN NOT NULL DEFAULT 0, auto_close_after_minutes INTEGER, ics309_hide_muted_stations BOOLEAN NOT NULL DEFAULT 1, fifth_week_callsign VARCHAR(50), coverage_excluded_frequency_ids TEXT, participants_only BOOLEAN NOT NULL DEFAULT 0, report_sections TEXT, "ics205_enabled" BOOLEAN NOT NULL DEFAULT 0, "ics205_special_instructions" TEXT, distribution_list VARCHAR(254), rotation_skip_mode VARCHAR(20) NOT NULL DEFAULT 'sit_out', rotation_skip_mode_since DATETIME NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id)
);
CREATE INDEX ix_net_templates_id ON net_templates (id);
CREATE TABLE custom_fields (
	id INTEGER NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	field_type VARCHAR(50) NOT NULL, 
	options TEXT, 
	created_by_id INTEGER, 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	FOREIGN KEY(created_by_id) REFERENCES users (id)
);
CREATE INDEX ix_custom_fields_id ON custom_fields (id);
CREATE TABLE net_template_frequencies (
	template_id INTEGER, 
	frequency_id INTEGER, 
	FOREIGN KEY(template_id) REFERENCES net_templates (id) ON DELETE CASCADE, 
	FOREIGN KEY(frequency_id) REFERENCES frequencies (id) ON DELETE CASCADE
);
CREATE TABLE nets (
	id INTEGER NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	description TEXT, 
	info_url VARCHAR(500), 
	script TEXT, 
	status VARCHAR(9), 
	owner_id INTEGER, 
	active_frequency_id INTEGER, 
	template_id INTEGER, 
	field_config TEXT, 
	started_at DATETIME, 
	closed_at DATETIME, 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME, ics309_enabled BOOLEAN DEFAULT 0, topic_of_week_enabled BOOLEAN DEFAULT 0, topic_of_week_prompt VARCHAR(500), poll_enabled BOOLEAN DEFAULT 0, poll_question VARCHAR(500), scheduled_start_time DATETIME, stream_url VARCHAR(500), announcements TEXT, mobile_priority_sort INTEGER NOT NULL DEFAULT 1, chat_grace_period_minutes INTEGER, self_checkin_enabled INTEGER NOT NULL DEFAULT 1, paused_at TIMESTAMP, total_paused_seconds INTEGER NOT NULL DEFAULT 0, auto_lobby_minutes INTEGER, lobby_opened_automatically INTEGER NOT NULL DEFAULT 0, start_notification_sent_at DATETIME, propagation_logging_enabled INTEGER NOT NULL DEFAULT 0, traffic_enabled INTEGER NOT NULL DEFAULT 1, traffic_form_types TEXT, traffic_strip_form_type VARCHAR(32), traffic_strip_template TEXT, self_can_hear_enabled INTEGER NOT NULL DEFAULT 1, cancelled_at DATETIME, cancel_reason VARCHAR(500), logo_url VARCHAR(500), authenticated BOOLEAN NOT NULL DEFAULT 0, auto_close_after_minutes INTEGER, ics309_hide_muted_stations BOOLEAN NOT NULL DEFAULT 1, coverage_excluded_frequency_ids TEXT, participants_only BOOLEAN NOT NULL DEFAULT 0, log_held_since DATETIME, log_held_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL, log_hold_reminded_at DATETIME, log_hold_send_at DATETIME, report_sections TEXT, "ics205_enabled" BOOLEAN NOT NULL DEFAULT 0, "ics205_special_instructions" TEXT, distribution_list VARCHAR(254), list_reminder_sent_at DATETIME, is_demo BOOLEAN NOT NULL DEFAULT 0, delete_after DATETIME NULL, log_sent_at DATETIME, log_revision INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id), 
	FOREIGN KEY(active_frequency_id) REFERENCES frequencies (id), 
	FOREIGN KEY(template_id) REFERENCES net_templates (id)
);
CREATE INDEX ix_nets_id ON nets (id);
CREATE TABLE net_template_subscriptions (
	id INTEGER NOT NULL, 
	template_id INTEGER, 
	user_id INTEGER, 
	subscribed_at DATETIME DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	FOREIGN KEY(template_id) REFERENCES net_templates (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_net_template_subscriptions_id ON net_template_subscriptions (id);
CREATE TABLE ncs_schedule_overrides (
	id INTEGER NOT NULL, 
	template_id INTEGER NOT NULL, 
	scheduled_date DATETIME NOT NULL, 
	original_user_id INTEGER, 
	replacement_user_id INTEGER, 
	reason VARCHAR(500), 
	created_by_id INTEGER, 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP, original_callsign VARCHAR(50), replacement_callsign VARCHAR(50), 
	PRIMARY KEY (id), 
	FOREIGN KEY(template_id) REFERENCES net_templates (id) ON DELETE CASCADE, 
	FOREIGN KEY(original_user_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(replacement_user_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_ncs_schedule_overrides_id ON ncs_schedule_overrides (id);
CREATE TABLE ncs_reminder_logs (
	id INTEGER NOT NULL, 
	template_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	scheduled_date DATETIME NOT NULL, 
	reminder_type VARCHAR(20) NOT NULL, 
	sent_at DATETIME DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	FOREIGN KEY(template_id) REFERENCES net_templates (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_ncs_reminder_logs_id ON ncs_reminder_logs (id);
CREATE TABLE net_frequencies (
	net_id INTEGER, 
	frequency_id INTEGER, 
	FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE CASCADE, 
	FOREIGN KEY(frequency_id) REFERENCES frequencies (id) ON DELETE CASCADE
);
CREATE TABLE net_invitations (
	net_id INTEGER, 
	user_id INTEGER, 
	accepted BOOLEAN, 
	invited_at DATETIME DEFAULT CURRENT_TIMESTAMP, 
	FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE net_roles (
	id INTEGER NOT NULL, 
	net_id INTEGER, 
	user_id INTEGER, 
	role VARCHAR(50) NOT NULL, 
	assigned_at DATETIME DEFAULT CURRENT_TIMESTAMP, active_frequency_id INTEGER 
            REFERENCES frequencies(id) ON DELETE SET NULL, is_active INTEGER NOT NULL DEFAULT 1, auto_assigned BOOLEAN NOT NULL DEFAULT 0, 
	PRIMARY KEY (id), 
	FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_net_roles_id ON net_roles (id);
CREATE TABLE check_ins (
	id INTEGER NOT NULL, 
	net_id INTEGER, 
	user_id INTEGER, 
	callsign VARCHAR(50) NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	location VARCHAR(255) NOT NULL, 
	skywarn_number VARCHAR(50), 
	weather_observation TEXT, 
	power_source VARCHAR(255), 
	power VARCHAR(255), 
	feedback TEXT, 
	notes TEXT, 
	relayed_by VARCHAR(50), 
	custom_fields TEXT, 
	status VARCHAR(11), 
	frequency_id INTEGER, 
	available_frequencies TEXT, 
	is_recheck BOOLEAN, 
	checked_in_by_id INTEGER, 
	checked_in_at DATETIME DEFAULT CURRENT_TIMESTAMP, 
	checked_out_at DATETIME, 
	updated_at DATETIME, topic_response TEXT, poll_response VARCHAR(255), parent_check_in_id INTEGER REFERENCES check_ins(id) ON DELETE SET NULL, hand_raised BOOLEAN DEFAULT 0, operating_position VARCHAR(50), identity_verified BOOLEAN NOT NULL DEFAULT 0, identity_verified_at DATETIME, identity_verified_by_id INTEGER, grid_square VARCHAR(10), coverage_site_id INTEGER REFERENCES coverage_sites (id) ON DELETE SET NULL, time_not_recorded BOOLEAN NOT NULL DEFAULT 0, in_person BOOLEAN NOT NULL DEFAULT 0, 
	PRIMARY KEY (id), 
	FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(frequency_id) REFERENCES frequencies (id), 
	FOREIGN KEY(checked_in_by_id) REFERENCES users (id)
);
CREATE INDEX ix_check_ins_id ON check_ins (id);
CREATE TABLE chat_messages (
	id INTEGER NOT NULL, 
	net_id INTEGER, 
	user_id INTEGER, 
	message TEXT NOT NULL, 
	is_system BOOLEAN, 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP, edited_at TIMESTAMP, mentioned_user_ids TEXT, reply_to_message_id INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_chat_messages_id ON chat_messages (id);
CREATE TABLE custom_field_values (
	id INTEGER NOT NULL, 
	net_id INTEGER, 
	check_in_id INTEGER, 
	field_id INTEGER, 
	value TEXT, 
	is_required BOOLEAN, 
	PRIMARY KEY (id), 
	FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE CASCADE, 
	FOREIGN KEY(check_in_id) REFERENCES check_ins (id) ON DELETE CASCADE, 
	FOREIGN KEY(field_id) REFERENCES custom_fields (id)
);
CREATE INDEX ix_custom_field_values_id ON custom_field_values (id);
CREATE UNIQUE INDEX ix_users_unsubscribe_token 
                ON users (unsubscribe_token)
            ;
CREATE TABLE topic_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                template_id INTEGER NOT NULL,
                topic TEXT NOT NULL,
                used_date TIMESTAMP NOT NULL,
                net_id INTEGER,
                FOREIGN KEY (template_id) REFERENCES net_templates(id) ON DELETE CASCADE,
                FOREIGN KEY (net_id) REFERENCES nets(id) ON DELETE SET NULL
            );
CREATE INDEX idx_topic_history_template_id 
            ON topic_history(template_id)
        ;
CREATE TABLE contacts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            callsign VARCHAR(50) NOT NULL UNIQUE,
            name VARCHAR(255),
            location VARCHAR(255),
            email VARCHAR(255),
            skywarn_number VARCHAR(50),
            notes TEXT,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME
        );
CREATE INDEX ix_contacts_callsign ON contacts (callsign);
CREATE TABLE whats_new_send_log (
                    id        INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    sent_date TEXT    NOT NULL,
                    sent_at   DATETIME DEFAULT (datetime('now')),
                    UNIQUE (user_id, sent_date)
                );
CREATE INDEX ix_whats_new_send_log_user_id ON whats_new_send_log (user_id);
CREATE TABLE chat_reactions (
	id INTEGER NOT NULL, 
	message_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	emoji VARCHAR(10) NOT NULL, 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_chat_reaction UNIQUE (message_id, user_id, emoji), 
	FOREIGN KEY(message_id) REFERENCES chat_messages (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_chat_reactions_id ON chat_reactions (id);
CREATE TABLE chat_images (
	id INTEGER NOT NULL, 
	net_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	message_id INTEGER, 
	image_path VARCHAR(500) NOT NULL, 
	thumb_path VARCHAR(500) NOT NULL, 
	mime_type VARCHAR(50) NOT NULL, 
	width INTEGER NOT NULL, 
	height INTEGER NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(message_id) REFERENCES chat_messages (id) ON DELETE SET NULL
);
CREATE INDEX ix_chat_images_id ON chat_images (id);
CREATE INDEX ix_users_last_active ON users(last_active);
CREATE INDEX ix_users_created_at ON users(created_at);
CREATE INDEX ix_users_is_active ON users(is_active);
CREATE INDEX ix_users_role ON users(role);
CREATE TABLE template_announcements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                template_id INTEGER NOT NULL REFERENCES net_templates(id) ON DELETE CASCADE,
                text TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
CREATE INDEX ix_template_announcements_template_id ON template_announcements(template_id);
CREATE INDEX ix_check_ins_net_id_checked_in_at ON check_ins(net_id, checked_in_at);
CREATE INDEX ix_net_roles_net_id_role ON net_roles(net_id, role);
CREATE TABLE can_hear_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                net_id INTEGER NOT NULL REFERENCES nets(id) ON DELETE CASCADE,
                reporter_check_in_id INTEGER NOT NULL REFERENCES check_ins(id) ON DELETE CASCADE,
                heard_check_in_id INTEGER NOT NULL REFERENCES check_ins(id) ON DELETE CASCADE,
                frequency_id INTEGER REFERENCES frequencies(id),
                reported_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                reported_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_can_hear_report UNIQUE (reporter_check_in_id, heard_check_in_id, frequency_id)
            );
CREATE INDEX ix_can_hear_reports_net_id ON can_hear_reports(net_id);
CREATE INDEX ix_can_hear_reports_heard_check_in_id ON can_hear_reports(heard_check_in_id);
CREATE UNIQUE INDEX uq_can_hear_report_null_freq
            ON can_hear_reports(reporter_check_in_id, heard_check_in_id)
            WHERE frequency_id IS NULL
        ;
CREATE TABLE form_definitions (
                    id INTEGER NOT NULL PRIMARY KEY,
                    form_type VARCHAR(32) NOT NULL,
                    title VARCHAR(120) NOT NULL,
                    description TEXT,
                    version VARCHAR(16) NOT NULL,
                    output_format VARCHAR(32) NOT NULL DEFAULT 'generic',
                    is_builtin BOOLEAN DEFAULT 1,
                    is_enabled BOOLEAN DEFAULT 1,
                    sort_order INTEGER DEFAULT 100,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME
                );
CREATE UNIQUE INDEX ix_form_definitions_form_type ON form_definitions (form_type);
CREATE INDEX ix_form_definitions_id ON form_definitions (id);
CREATE TABLE form_definition_fields (
                    id INTEGER NOT NULL PRIMARY KEY,
                    definition_id INTEGER NOT NULL,
                    name VARCHAR(64) NOT NULL,
                    label VARCHAR(120) NOT NULL,
                    field_type VARCHAR(20) NOT NULL DEFAULT 'text',
                    description TEXT,
                    help_text TEXT,
                    is_required BOOLEAN DEFAULT 0,
                    max_length INTEGER,
                    choices TEXT,
                    validator VARCHAR(32),
                    default_now VARCHAR(16),
                    auto_fill VARCHAR(32),
                    nts_normalize BOOLEAN DEFAULT 0,
                    arl_enabled BOOLEAN DEFAULT 0,
                    sort_order INTEGER DEFAULT 100, starts_new_section INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY(definition_id) REFERENCES form_definitions (id) ON DELETE CASCADE,
                    CONSTRAINT uq_form_definition_field_name UNIQUE (definition_id, name)
                );
CREATE INDEX ix_form_definition_fields_id ON form_definition_fields (id);
CREATE INDEX ix_form_definition_fields_definition_id ON form_definition_fields (definition_id);
CREATE TABLE forms (
                    id INTEGER NOT NULL PRIMARY KEY,
                    definition_id INTEGER NOT NULL,
                    form_type VARCHAR(32) NOT NULL,
                    definition_version VARCHAR(16) NOT NULL,
                    net_id INTEGER,
                    created_by_id INTEGER,
                    field_values TEXT NOT NULL DEFAULT '{}',
                    subject VARCHAR(255),
                    addressee_display VARCHAR(255),
                    message_number VARCHAR(16),
                    precedence VARCHAR(16),
                    handling VARCHAR(32),
                    station_of_origin VARCHAR(20),
                    check_count INTEGER,
                    check_stated INTEGER,
                    normalized_text TEXT,
                    held_by_user_id INTEGER,
                    held_since DATETIME,
                    last_action VARCHAR(20),
                    filed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME, test_category VARCHAR(16),
                    FOREIGN KEY(definition_id) REFERENCES form_definitions (id),
                    FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE SET NULL,
                    FOREIGN KEY(created_by_id) REFERENCES users (id) ON DELETE SET NULL,
                    FOREIGN KEY(held_by_user_id) REFERENCES users (id) ON DELETE SET NULL
                );
CREATE INDEX ix_forms_id ON forms (id);
CREATE INDEX ix_forms_form_type ON forms (form_type);
CREATE INDEX ix_forms_net_id ON forms (net_id);
CREATE INDEX ix_forms_created_by_id ON forms (created_by_id);
CREATE INDEX ix_forms_message_number ON forms (message_number);
CREATE INDEX ix_forms_precedence ON forms (precedence);
CREATE INDEX ix_forms_station_of_origin ON forms (station_of_origin);
CREATE INDEX ix_forms_held_by_user_id ON forms (held_by_user_id);
CREATE INDEX ix_forms_filed_at ON forms (filed_at);
CREATE INDEX ix_forms_inbox ON forms (held_by_user_id, held_since);
CREATE INDEX ix_forms_net_filed ON forms (net_id, filed_at);
CREATE TABLE traffic_log_entries (
                    id INTEGER NOT NULL PRIMARY KEY,
                    form_id INTEGER NOT NULL,
                    sequence INTEGER NOT NULL,
                    action VARCHAR(20) NOT NULL,
                    method VARCHAR(20),
                    method_note VARCHAR(255),
                    path_name VARCHAR(200),
                    handed_to VARCHAR(200),
                    handed_to_user_id INTEGER,
                    reported_by_user_id INTEGER,
                    net_id INTEGER,
                    note TEXT,
                    occurred_at DATETIME NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, handled_by VARCHAR(200),
                    FOREIGN KEY(form_id) REFERENCES forms (id) ON DELETE CASCADE,
                    FOREIGN KEY(handed_to_user_id) REFERENCES users (id) ON DELETE SET NULL,
                    FOREIGN KEY(reported_by_user_id) REFERENCES users (id) ON DELETE SET NULL,
                    FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE SET NULL,
                    CONSTRAINT uq_traffic_log_form_sequence UNIQUE (form_id, sequence)
                );
CREATE INDEX ix_traffic_log_entries_id ON traffic_log_entries (id);
CREATE INDEX ix_traffic_log_entries_form_id ON traffic_log_entries (form_id);
CREATE INDEX ix_traffic_log_entries_handed_to_user_id ON traffic_log_entries (handed_to_user_id);
CREATE INDEX ix_traffic_log_entries_reported_by_user_id ON traffic_log_entries (reported_by_user_id);
CREATE INDEX ix_traffic_log_entries_net_id ON traffic_log_entries (net_id);
CREATE TABLE traffic_reminder_logs (
                    id INTEGER NOT NULL PRIMARY KEY,
                    form_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    stage INTEGER NOT NULL,
                    sent_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(form_id) REFERENCES forms (id) ON DELETE CASCADE,
                    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
                    CONSTRAINT uq_traffic_reminder_log_form_user_stage UNIQUE (form_id, user_id, stage)
                );
CREATE INDEX ix_traffic_reminder_logs_id ON traffic_reminder_logs (id);
CREATE INDEX ix_traffic_reminder_logs_form_id ON traffic_reminder_logs (form_id);
CREATE INDEX ix_traffic_reminder_logs_user_id ON traffic_reminder_logs (user_id);
CREATE TABLE chat_mutes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                net_id INTEGER NOT NULL REFERENCES nets(id) ON DELETE CASCADE,
                muter_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                muted_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (net_id, muter_user_id, muted_user_id)
            );
CREATE INDEX ix_chat_mutes_net_id ON chat_mutes(net_id);
CREATE INDEX ix_chat_mutes_muter_user_id ON chat_mutes(muter_user_id);
CREATE TABLE chat_net_mutes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                net_id INTEGER NOT NULL REFERENCES nets(id) ON DELETE CASCADE,
                muted_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                applied_by_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (net_id, muted_user_id)
            );
CREATE INDEX ix_chat_net_mutes_net_id ON chat_net_mutes(net_id);
CREATE TABLE backup_settings (
            id INTEGER PRIMARY KEY,
            enabled BOOLEAN NOT NULL DEFAULT 0,
            enabled_at DATETIME,
            schedule_mode VARCHAR(16) NOT NULL DEFAULT 'daily',
            daily_time VARCHAR(5) NOT NULL DEFAULT '03:00',
            schedule_timezone VARCHAR(64) NOT NULL DEFAULT 'UTC',
            interval_hours INTEGER NOT NULL DEFAULT 24,
            keep_daily INTEGER NOT NULL DEFAULT 7,
            keep_weekly INTEGER NOT NULL DEFAULT 4,
            keep_monthly INTEGER NOT NULL DEFAULT 6,
            notify_on_failure BOOLEAN NOT NULL DEFAULT 1,
            key_recipient VARCHAR(100),
            key_wrapped_identity TEXT,
            key_fingerprint VARCHAR(16),
            key_created_at DATETIME,
            last_scheduler_check_at DATETIME,
            overdue_alert_sent_at DATETIME,
            updated_at DATETIME
        );
CREATE TABLE backup_targets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name VARCHAR(100) NOT NULL,
            kind VARCHAR(16) NOT NULL,
            enabled BOOLEAN NOT NULL DEFAULT 1,
            config_json TEXT NOT NULL DEFAULT '{}',
            secret_encrypted TEXT,
            trusted_host_key TEXT,
            prune_enabled BOOLEAN NOT NULL DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME
        );
CREATE TABLE backup_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            "trigger" VARCHAR(16) NOT NULL,
            triggered_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'running',
            started_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            finished_at DATETIME,
            filename VARCHAR(100),
            size_bytes BIGINT,
            sha256 VARCHAR(64),
            key_fingerprint VARCHAR(16),
            target_results TEXT,
            error TEXT,
            verified_at DATETIME,
            verify_ok BOOLEAN,
            verify_detail TEXT
        );
CREATE INDEX ix_backup_targets_id ON backup_targets(id);
CREATE INDEX ix_backup_runs_id ON backup_runs(id);
CREATE INDEX ix_backup_runs_status ON backup_runs(status);
CREATE INDEX ix_backup_runs_started_at ON backup_runs(started_at);
CREATE TABLE template_staff (
	id INTEGER NOT NULL, 
	template_id INTEGER NOT NULL, 
	user_id INTEGER, 
	is_active BOOLEAN, 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP, is_co_manager BOOLEAN DEFAULT 0, callsign VARCHAR(50), 
	PRIMARY KEY (id), 
	CONSTRAINT uq_template_staff_template_user UNIQUE (template_id, user_id), 
	FOREIGN KEY(template_id) REFERENCES net_templates (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_template_staff_id ON template_staff (id);
CREATE TABLE ncs_rotation_members (
	id INTEGER NOT NULL, 
	template_id INTEGER NOT NULL, 
	user_id INTEGER, 
	position INTEGER NOT NULL, 
	is_active BOOLEAN, 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP, callsign VARCHAR(50), 
	PRIMARY KEY (id), 
	FOREIGN KEY(template_id) REFERENCES net_templates (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_ncs_rotation_members_id ON ncs_rotation_members (id);
CREATE TABLE net_callsign_roles (
    id INTEGER NOT NULL,
    net_id INTEGER NOT NULL,
    callsign VARCHAR(50) NOT NULL,
    role VARCHAR(50) NOT NULL,
    assigned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    auto_assigned BOOLEAN NOT NULL DEFAULT 0,
    assigned_by_id INTEGER,
    PRIMARY KEY (id),
    CONSTRAINT uq_net_callsign_role UNIQUE (net_id, callsign, role),
    FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE CASCADE,
    FOREIGN KEY(assigned_by_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE TABLE callsign_claims (
    id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    callsign VARCHAR(50) NOT NULL,
    template_id INTEGER,
    status VARCHAR(20) NOT NULL DEFAULT 'linked',
    rows TEXT NOT NULL DEFAULT '[]',
    via_invite BOOLEAN NOT NULL DEFAULT 0,
    linked_by_id INTEGER,
    claimed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    reverted_at DATETIME,
    reverted_by_id INTEGER,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY(template_id) REFERENCES net_templates (id) ON DELETE CASCADE,
    FOREIGN KEY(linked_by_id) REFERENCES users (id) ON DELETE SET NULL,
    FOREIGN KEY(reverted_by_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE TABLE team_invites (
    id INTEGER NOT NULL,
    template_id INTEGER NOT NULL,
    callsign VARCHAR(50) NOT NULL,
    email VARCHAR(255) NOT NULL,
    invited_by_id INTEGER,
    sent_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    used_at DATETIME,
    PRIMARY KEY (id),
    FOREIGN KEY(template_id) REFERENCES net_templates (id) ON DELETE CASCADE,
    FOREIGN KEY(invited_by_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_net_callsign_roles_id ON net_callsign_roles (id);
CREATE INDEX ix_net_callsign_roles_net_id ON net_callsign_roles (net_id);
CREATE INDEX ix_callsign_claims_id ON callsign_claims (id);
CREATE INDEX ix_callsign_claims_user_id ON callsign_claims (user_id);
CREATE INDEX ix_callsign_claims_callsign ON callsign_claims (callsign);
CREATE INDEX ix_callsign_claims_template_id ON callsign_claims (template_id);
CREATE INDEX ix_team_invites_id ON team_invites (id);
CREATE INDEX ix_team_invites_template_id ON team_invites (template_id);
CREATE INDEX ix_team_invites_callsign ON team_invites (callsign);
CREATE INDEX ix_team_invites_email ON team_invites (email);
CREATE INDEX ix_team_invites_invited_by_id ON team_invites (invited_by_id);
CREATE INDEX ix_team_invites_sent_at ON team_invites (sent_at);
CREATE TABLE coverage_sites (
    id INTEGER NOT NULL,
    net_id INTEGER NOT NULL,
    name VARCHAR(100) NOT NULL,
    location VARCHAR(255),
    site_type VARCHAR(20) NOT NULL DEFAULT 'shelter',
    frequency_id INTEGER,
    is_primary BOOLEAN NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, address VARCHAR(255), latitude FLOAT, longitude FLOAT, notes TEXT, details TEXT, is_supported BOOLEAN NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE CASCADE,
    FOREIGN KEY(frequency_id) REFERENCES frequencies (id)
);
CREATE TABLE coverage_access (
    id INTEGER NOT NULL,
    net_id INTEGER NOT NULL,
    reporter_check_in_id INTEGER NOT NULL,
    target_site_id INTEGER NOT NULL,
    reached BOOLEAN NOT NULL,
    note VARCHAR(500),
    reported_by_user_id INTEGER,
    reported_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT uq_coverage_access UNIQUE (reporter_check_in_id, target_site_id),
    FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE CASCADE,
    FOREIGN KEY(reporter_check_in_id) REFERENCES check_ins (id) ON DELETE CASCADE,
    FOREIGN KEY(target_site_id) REFERENCES coverage_sites (id) ON DELETE CASCADE,
    FOREIGN KEY(reported_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE TABLE coverage_contacts (
    id INTEGER NOT NULL,
    net_id INTEGER NOT NULL,
    reporter_check_in_id INTEGER NOT NULL,
    frequency_id INTEGER,
    callsign VARCHAR(20),
    station VARCHAR(100),
    county VARCHAR(100),
    state VARCHAR(50),
    two_way BOOLEAN NOT NULL DEFAULT 1,
    reported_by_user_id INTEGER,
    reported_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE CASCADE,
    FOREIGN KEY(reporter_check_in_id) REFERENCES check_ins (id) ON DELETE CASCADE,
    FOREIGN KEY(frequency_id) REFERENCES frequencies (id),
    FOREIGN KEY(reported_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_coverage_sites_id ON coverage_sites (id);
CREATE INDEX ix_coverage_sites_net_id ON coverage_sites (net_id);
CREATE INDEX ix_coverage_contacts_id ON coverage_contacts (id);
CREATE INDEX ix_coverage_contacts_net_id ON coverage_contacts (net_id);
CREATE INDEX ix_coverage_contacts_reporter_check_in_id ON coverage_contacts (reporter_check_in_id);
CREATE INDEX ix_check_ins_coverage_site_id ON check_ins (coverage_site_id);
CREATE INDEX ix_coverage_access_id ON coverage_access (id);
CREATE INDEX ix_coverage_access_net_id ON coverage_access (net_id);
CREATE INDEX ix_coverage_access_reporter_check_in_id ON coverage_access (reporter_check_in_id);
CREATE INDEX ix_coverage_access_target_site_id ON coverage_access (target_site_id);
CREATE TABLE drill_plans (
    id INTEGER NOT NULL,
    net_id INTEGER NOT NULL,
    exercise_name VARCHAR(200),
    exercise_when VARCHAR(200),
    location VARCHAR(200),
    purpose TEXT,
    scenario TEXT,
    announcement TEXT,
    updated_by_id INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE (net_id),
    FOREIGN KEY(net_id) REFERENCES nets (id) ON DELETE CASCADE,
    FOREIGN KEY(updated_by_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE TABLE drill_objectives (
    id INTEGER NOT NULL,
    plan_id INTEGER NOT NULL,
    heading VARCHAR(200),
    text TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    rating VARCHAR(1),
    result_note TEXT,
    PRIMARY KEY (id),
    FOREIGN KEY(plan_id) REFERENCES drill_plans (id) ON DELETE CASCADE
);
CREATE TABLE drill_events (
    id INTEGER NOT NULL,
    plan_id INTEGER NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    time_label VARCHAR(40),
    initiator VARCHAR(120),
    receiver VARCHAR(120),
    event_type VARCHAR(40),
    method VARCHAR(80),
    description TEXT,
    expected_actions TEXT,
    site_id INTEGER,
    message TEXT,
    form_id INTEGER,
    PRIMARY KEY (id),
    FOREIGN KEY(plan_id) REFERENCES drill_plans (id) ON DELETE CASCADE,
    FOREIGN KEY(site_id) REFERENCES coverage_sites (id) ON DELETE SET NULL,
    FOREIGN KEY(form_id) REFERENCES forms (id) ON DELETE SET NULL
);
CREATE INDEX ix_drill_plans_id ON drill_plans (id);
CREATE UNIQUE INDEX ix_drill_plans_net_id ON drill_plans (net_id);
CREATE INDEX ix_drill_objectives_id ON drill_objectives (id);
CREATE INDEX ix_drill_objectives_plan_id ON drill_objectives (plan_id);
CREATE INDEX ix_drill_events_id ON drill_events (id);
CREATE INDEX ix_drill_events_plan_id ON drill_events (plan_id);
CREATE INDEX ix_drill_events_site_id ON drill_events (site_id);
CREATE INDEX ix_drill_events_form_id ON drill_events (form_id);
CREATE TABLE off_net_log_entries (
                id INTEGER PRIMARY KEY,
                net_id INTEGER NOT NULL REFERENCES nets(id) ON DELETE CASCADE,
                occurred_at DATETIME NOT NULL,
                from_station VARCHAR(100) NOT NULL,
                to_station VARCHAR(200) NOT NULL,
                channel VARCHAR(200),
                message VARCHAR(1000) NOT NULL,
                message_id VARCHAR(100),
                status VARCHAR(20) NOT NULL DEFAULT 'accepted',
                entered_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                reviewed_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                reviewed_at DATETIME,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
CREATE INDEX ix_off_net_log_entries_net_id ON off_net_log_entries (net_id);
CREATE INDEX ix_off_net_log_entries_entered_by_user_id ON off_net_log_entries (entered_by_user_id);
CREATE TABLE audit_events (
                id INTEGER PRIMARY KEY,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                action VARCHAR(64) NOT NULL,
                actor_user_id INTEGER,
                actor_label VARCHAR(255),
                ip VARCHAR(64),
                user_agent VARCHAR(255),
                target_type VARCHAR(32),
                target_id INTEGER,
                target_label VARCHAR(255),
                subject_user_id INTEGER,
                net_id INTEGER,
                template_id INTEGER,
                details TEXT
            , location VARCHAR(120));
CREATE INDEX ix_audit_events_id ON audit_events (id);
CREATE INDEX ix_audit_events_created_at ON audit_events (created_at);
CREATE INDEX ix_audit_events_action ON audit_events (action);
CREATE INDEX ix_audit_events_actor_user_id ON audit_events (actor_user_id);
CREATE INDEX ix_audit_events_ip ON audit_events (ip);
CREATE INDEX ix_audit_events_subject_user_id ON audit_events (subject_user_id);
CREATE INDEX ix_audit_events_net_id ON audit_events (net_id);
CREATE INDEX ix_audit_events_template_id ON audit_events (template_id);
CREATE TABLE net_blocks (
    id INTEGER PRIMARY KEY,
    net_id INTEGER NOT NULL REFERENCES nets(id) ON DELETE CASCADE,
    callsign VARCHAR(20) NOT NULL,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    blocked_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_net_block UNIQUE (net_id, callsign)
);
CREATE INDEX ix_net_blocks_net_id ON net_blocks (net_id);
CREATE INDEX ix_net_blocks_id ON net_blocks (id);
CREATE TABLE user_emails (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                email VARCHAR(255) NOT NULL,
                created_at DATETIME DEFAULT (CURRENT_TIMESTAMP)
            );
CREATE UNIQUE INDEX ix_user_emails_email ON user_emails (email);
CREATE INDEX ix_user_emails_user_id ON user_emails (user_id);
CREATE INDEX ix_user_emails_id ON user_emails (id);
CREATE TABLE schedule_favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                template_id INTEGER NOT NULL REFERENCES net_templates(id) ON DELETE CASCADE,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_schedule_favorite UNIQUE (user_id, template_id)
            );
CREATE INDEX ix_schedule_favorites_id ON schedule_favorites(id);
CREATE INDEX ix_schedule_favorites_user_id ON schedule_favorites(user_id);
CREATE TABLE training_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title VARCHAR(200) NOT NULL,
                starts_at DATETIME NOT NULL,
                ends_at DATETIME,
                location VARCHAR(300),
                online_url VARCHAR(500),
                details TEXT,
                created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
CREATE INDEX ix_training_sessions_id ON training_sessions(id);
CREATE TABLE training_banner_dismissals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                session_id INTEGER NOT NULL REFERENCES training_sessions(id) ON DELETE CASCADE,
                dismissed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_training_banner_dismissal UNIQUE (user_id, session_id)
            );
CREATE INDEX ix_training_banner_dismissals_id ON training_banner_dismissals(id);
CREATE INDEX ix_training_banner_dismissals_user_id ON training_banner_dismissals(user_id);
CREATE TABLE station_channel_marks (
                id INTEGER PRIMARY KEY,
                net_id INTEGER NOT NULL REFERENCES nets(id) ON DELETE CASCADE,
                station_key VARCHAR(200) NOT NULL,
                frequency_id INTEGER NOT NULL REFERENCES frequencies(id) ON DELETE CASCADE,
                offline_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                offline_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                restored_at DATETIME,
                restored_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL
            );
CREATE INDEX ix_station_channel_marks_id ON station_channel_marks(id);
CREATE INDEX ix_station_channel_marks_net_id ON station_channel_marks(net_id);
CREATE TABLE ics214_forms (
                    id INTEGER PRIMARY KEY,
                    net_id INTEGER NOT NULL UNIQUE REFERENCES nets(id) ON DELETE CASCADE,
                    incident_name VARCHAR(200),
                    period_from DATETIME,
                    period_to DATETIME,
                    unit_name VARCHAR(200),
                    leader VARCHAR(200),
                    home_agency VARCHAR(200),
                    prepared_name VARCHAR(200),
                    prepared_position VARCHAR(200),
                    line_edits TEXT NOT NULL DEFAULT '{}',
                    resource_edits TEXT NOT NULL DEFAULT '{}',
                    updated_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                );
CREATE INDEX ix_ics214_forms_id ON ics214_forms (id);
CREATE UNIQUE INDEX ix_ics214_forms_net_id ON ics214_forms (net_id);
CREATE TABLE activity_entries (
                    id INTEGER PRIMARY KEY,
                    net_id INTEGER REFERENCES nets(id) ON DELETE CASCADE,
                    occurred_at DATETIME NOT NULL,
                    text TEXT NOT NULL,
                    created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                );
CREATE INDEX ix_activity_entries_id ON activity_entries (id);
CREATE INDEX ix_activity_entries_net_id ON activity_entries (net_id);
CREATE TABLE channel_plan_entries (
                    id INTEGER PRIMARY KEY,
                    net_id INTEGER REFERENCES nets(id) ON DELETE CASCADE,
                    template_id INTEGER REFERENCES net_templates(id) ON DELETE CASCADE,
                    frequency_id INTEGER NOT NULL REFERENCES frequencies(id) ON DELETE CASCADE,
                    position INTEGER NOT NULL DEFAULT 0,
                    plan_role VARCHAR(16),
                    ics_function VARCHAR(16),
                    assignment VARCHAR(100),
                    remarks VARCHAR(255),
                    CONSTRAINT uq_channel_plan_net_frequency UNIQUE (net_id, frequency_id),
                    CONSTRAINT uq_channel_plan_template_frequency UNIQUE (template_id, frequency_id)
                );
CREATE INDEX ix_channel_plan_entries_id ON channel_plan_entries (id);
CREATE INDEX ix_channel_plan_entries_net_id ON channel_plan_entries (net_id);
CREATE INDEX ix_channel_plan_entries_template_id ON channel_plan_entries (template_id);
CREATE TABLE admin_sessions (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    sid VARCHAR(64) NOT NULL,
                    opened_at DATETIME NOT NULL,
                    last_used_at DATETIME NOT NULL,
                    closed_at DATETIME,
                    ip VARCHAR(64),
                    user_agent VARCHAR(255)
                );
CREATE INDEX ix_admin_sessions_id ON admin_sessions (id);
CREATE INDEX ix_admin_sessions_user_id ON admin_sessions (user_id);
CREATE INDEX ix_admin_sessions_sid ON admin_sessions (sid);
CREATE TABLE sign_in_providers (
            id INTEGER PRIMARY KEY,
            slug VARCHAR(40) NOT NULL UNIQUE,
            kind VARCHAR(20) NOT NULL,
            label VARCHAR(60) NOT NULL,
            enabled BOOLEAN NOT NULL DEFAULT 0,
            client_id VARCHAR(255) NOT NULL,
            client_secret_encrypted TEXT,
            issuer_url VARCHAR(255),
            microsoft_tenant VARCHAR(64),
            allowed_domains TEXT,
            allow_signup BOOLEAN NOT NULL DEFAULT 1,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
CREATE TABLE user_identities (
            id INTEGER PRIMARY KEY,
            provider_id INTEGER NOT NULL REFERENCES sign_in_providers(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            subject VARCHAR(255) NOT NULL,
            email_at_link VARCHAR(255),
            linked_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            last_used_at DATETIME,
            CONSTRAINT uq_user_identity_provider_subject UNIQUE (provider_id, subject)
        );
CREATE TABLE provider_sign_in_codes (
            id INTEGER PRIMARY KEY,
            code_hash VARCHAR(64) NOT NULL UNIQUE,
            purpose VARCHAR(10) NOT NULL,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            provider_id INTEGER REFERENCES sign_in_providers(id) ON DELETE CASCADE,
            login_status VARCHAR(30),
            created_at DATETIME NOT NULL,
            expires_at DATETIME NOT NULL,
            used_at DATETIME
        );
CREATE INDEX ix_sign_in_providers_id ON sign_in_providers (id);
CREATE INDEX ix_sign_in_providers_slug ON sign_in_providers (slug);
CREATE INDEX ix_user_identities_id ON user_identities (id);
CREATE INDEX ix_user_identities_provider_id ON user_identities (provider_id);
CREATE INDEX ix_user_identities_user_id ON user_identities (user_id);
CREATE INDEX ix_provider_sign_in_codes_id ON provider_sign_in_codes (id);
CREATE INDEX ix_provider_sign_in_codes_code_hash ON provider_sign_in_codes (code_hash);
CREATE INDEX ix_provider_sign_in_codes_user_id ON provider_sign_in_codes (user_id);
CREATE TABLE schedule_skip_dates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    template_id INTEGER NOT NULL REFERENCES net_templates(id) ON DELETE CASCADE,
                    label VARCHAR(100) NOT NULL,
                    rule VARCHAR(20) NOT NULL,
                    on_date DATE,
                    month INTEGER,
                    day INTEGER,
                    weekday INTEGER,
                    nth INTEGER,
                    created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                );
CREATE INDEX ix_schedule_skip_dates_id ON schedule_skip_dates(id);
CREATE INDEX ix_schedule_skip_dates_template_id ON schedule_skip_dates(template_id);
CREATE TABLE check_in_revisions (
                id INTEGER PRIMARY KEY,
                net_id INTEGER NOT NULL REFERENCES nets(id) ON DELETE CASCADE,
                check_in_id INTEGER NOT NULL,
                revision INTEGER NOT NULL,
                action VARCHAR(10) NOT NULL,
                before TEXT NOT NULL,
                after TEXT,
                changed_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                changed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
CREATE INDEX ix_check_in_revisions_id ON check_in_revisions(id);
CREATE INDEX ix_check_in_revisions_net_id ON check_in_revisions(net_id);
CREATE INDEX ix_check_in_revisions_net_revision ON check_in_revisions(net_id, revision);
CREATE TABLE calendar_feeds (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
                token_hash VARCHAR(64) NOT NULL,
                token_encrypted TEXT NOT NULL,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                last_fetched_at DATETIME
            );
CREATE UNIQUE INDEX ix_calendar_feeds_token_hash
            ON calendar_feeds(token_hash)
        ;
