-- Only for a database loaded before rejection_reason existed. Keeps your data.
-- A fresh schema.sql + seed.sql does not need this file (running it is harmless).
USE ashford_legal;
ALTER TABLE LEAVE_REQUEST ADD COLUMN IF NOT EXISTS rejection_reason VARCHAR(500) NULL;

-- Declining a case (keeps your data).
ALTER TABLE `CASE` ADD COLUMN IF NOT EXISTS decline_reason VARCHAR(500) NULL AFTER status;
ALTER TABLE `CASE` MODIFY status ENUM('Pending', 'Ongoing', 'Done', 'Declined') NOT NULL DEFAULT 'Pending';
ALTER TABLE INVOICE MODIFY status ENUM('Due', 'Paid', 'Cancelled', 'Refunded') NOT NULL DEFAULT 'Due';
ALTER TABLE `CASE` DROP CONSTRAINT IF EXISTS chk_case_assignment;
ALTER TABLE `CASE` ADD CONSTRAINT chk_case_assignment CHECK (
        (status = 'Pending'  AND attorney_id IS NULL AND partner_id IS NULL AND assigned_date IS NULL)
     OR (status = 'Declined' AND attorney_id IS NULL AND partner_id IS NOT NULL AND assigned_date IS NULL
         AND decline_reason IS NOT NULL)
     OR (status IN ('Ongoing', 'Done') AND attorney_id IS NOT NULL AND partner_id IS NOT NULL
         AND assigned_date IS NOT NULL));

-- Extra attribute for ADMIN, GENERAL_ATTORNEY and MANAGING_PARTNER (keeps your data).
-- The DEFAULT only fills the rows that already exist, then it is removed.
ALTER TABLE ADMIN ADD COLUMN IF NOT EXISTS office_extension VARCHAR(10) NOT NULL DEFAULT '101';
ALTER TABLE ADMIN ALTER COLUMN office_extension DROP DEFAULT;
ALTER TABLE GENERAL_ATTORNEY ADD COLUMN IF NOT EXISTS max_case_load
    INT NOT NULL DEFAULT 5 CHECK (max_case_load > 0);
ALTER TABLE GENERAL_ATTORNEY ALTER COLUMN max_case_load DROP DEFAULT;
-- Replaced by max_case_load.
ALTER TABLE GENERAL_ATTORNEY DROP COLUMN IF EXISTS seniority_level;
ALTER TABLE MANAGING_PARTNER ADD COLUMN IF NOT EXISTS appointed_date DATE NOT NULL DEFAULT '2020-01-15';
ALTER TABLE MANAGING_PARTNER ALTER COLUMN appointed_date DROP DEFAULT;
