-- 0019_reminder_target.sql — App-generated reminders carry subject + local date
--
-- The iOS reminder is "place + subject + date"; the legacy engine only knew
-- place + opportunity. Both columns are nullable: a rule built by the old
-- shells keeps working, and NULL subject_key means "any subject".
ALTER TABLE notify_rules ADD COLUMN subject_key TEXT;
ALTER TABLE notify_rules ADD COLUMN local_date TEXT;
