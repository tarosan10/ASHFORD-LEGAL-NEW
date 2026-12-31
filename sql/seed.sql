-- =====================================================================
-- Ashford Legal seed (demo) data
-- Run AFTER sql/schema.sql, on the freshly created (empty) database:
--     mysql -u <user> -p < sql/seed.sql
--
-- DEMO LOGINS (every account uses the password:  ChangeMe123!)
--   donna.paulsen@ashfordlegal.test          admin
--   walter.gillis@gillisindustries.test         client (Gillis Industries, 2 cases)
--   charles.forstman@forstmancapital.test           client (Forstman Capital, 3 cases)
--   daniel@mckernenmotors.test       client (McKernen Motors, no cases yet)
--   mike.ross@ashfordlegal.test      lawyer, General Attorney
--   rachel.zane@ashfordlegal.test    lawyer, General Attorney
--   harvey.specter@ashfordlegal.test    lawyer, Managing Partner
--
-- Password hashes are real werkzeug hashes made by gen_hashes.py
-- (check them with: python gen_hashes.py --check).
--
-- Placeholder data: only "Corporate = 5000" comes from the project
-- documents. The other case types, fees, salaries, expertise fields,
-- names, companies and case texts are invented demo values.
--
-- Rule kept here: every user is in exactly one of ADMIN, CLIENT, LAWYER, and
-- every lawyer in exactly one of GENERAL_ATTORNEY, MANAGING_PARTNER. The
-- verification queries at the end must each return ZERO rows.
--
-- Every table has demo rows. Four payments are VERIFIED (admin_id and
-- verified_at set, invoice Paid) and one is UNVERIFIED (payment 5 on case
-- invoice 2: admin_id and verified_at NULL, invoice still Due).
--
-- schema.sql enforces many rules with CHECK constraints (case assignment,
-- leave decisions, doc review state, rating range, ...). Verification
-- checks 3, 4, 9 and 11 below repeat some of them as a second safety net;
-- checks 1, 2 and 12-16 cover rules only the application can keep.
-- In batch mode (mysql < seed.sql) a passing check prints nothing, so run
-- the checks interactively or with `mysql -t` to see the empty sets.
-- =====================================================================

USE ashford_legal;

START TRANSACTION;

-- ---------------------------------------------------------------------
-- 1. Case types and their fixed fees.
-- ---------------------------------------------------------------------
INSERT INTO CASE_TYPE (type_name, fee) VALUES
    ('Corporate',             5000.00),
    ('Criminal Defense',      3500.00),
    ('Family Law',            2000.00),
    ('Intellectual Property', 4500.00);

-- ---------------------------------------------------------------------
-- 2. Users: 1 admin, 3 clients, 3 lawyers (password hashes by gen_hashes.py).
-- ---------------------------------------------------------------------
INSERT INTO `USER` (name, email, password_hash) VALUES
    ('Donna Paulsen', 'donna.paulsen@ashfordlegal.test',  'scrypt:32768:8:1$lOO05YIgI7yBq8Pa$ab772784af3191c17bfe078f17a03bb5205163a79f186aac7e8bb7564b76f91173521013a6a254d8875546997b55865c8364ad3e7f7830a253c2862b2790fab7'),
    ('Walter Gillis',        'walter.gillis@gillisindustries.test', 'scrypt:32768:8:1$vQCxL1BuX24v2WZG$00294c03d216cb20f8e72539107d360cd8505c3836851a10f873b9f51b8b5505a3b58e9547ffef73aa772f758b5a6caae629ed4b7f177b477c628d3810aeb1e5'),
    ('Charles Forstman',        'charles.forstman@forstmancapital.test', 'scrypt:32768:8:1$QNNriddOmNbo95Dq$03de390d5ab5fda94e03db7dcf322f379dee1e9b6851b1037ac95ea89a6b9df4edc7a674ed14dd2821ca6240868c7dfc35fb199ab34003a4575800bb932bd202'),
    ('Daniel',             'daniel@mckernenmotors.test', 'scrypt:32768:8:1$9QPAef4rWBv3zUBM$26064eb9a9ee3d29e0c6e35f708b3cff223e3528d117ea4eb0ea7bd08795a1d2357a275bc743c424505368f8aa0bffd886ba96862d57b30641fae2bcf2aaadc1'),
    ('Mike Ross',          'mike.ross@ashfordlegal.test', 'scrypt:32768:8:1$TMzKOkQBg0V5qIJo$812f416be27d337ebba3d151bcfa77bcf321eb931e658942912956b23963696eb7439492225f25b2bd2b7ca050c761906b00f860d4df374e1278a6e0e0342420'),
    ('Rachel Zane',        'rachel.zane@ashfordlegal.test', 'scrypt:32768:8:1$Qxd0yEU0W4zXnw7O$818de0c20d05fa88f945ca93d677b831024f0c0149506cb31b3ffb9fdd114c6d5f01f7a89c92ac300508c6f5e610ecb69b12c257d56fa7b030b14e1abc71d841'),
    ('Harvey Specter',        'harvey.specter@ashfordlegal.test', 'scrypt:32768:8:1$kIEyIB45z0lB0nQu$f43134c1b0b531809a1a79ace2553b0e19fc35b898d1edd6aea772339fb12eac96bbb894fad12c7a49f7329a690b54dbe5663fa3133be19f7bf0d295a0b7d305');

-- ---------------------------------------------------------------------
-- 3. Admin subtype row.
-- ---------------------------------------------------------------------
-- Make the admin user an ADMIN.
INSERT INTO ADMIN (user_id, office_extension)
SELECT user_id, '101' FROM `USER` WHERE email = 'donna.paulsen@ashfordlegal.test';

-- ---------------------------------------------------------------------
-- 4. Client subtype rows (three demo clients).
-- ---------------------------------------------------------------------
-- Walter Gillis's company details.
INSERT INTO CLIENT (user_id, company_name, company_address, contact_phone)
SELECT user_id, 'Gillis Industries', '12 Harbor Street, Springfield', '+1-555-0101'
FROM `USER` WHERE email = 'walter.gillis@gillisindustries.test';

-- Charles Forstman's company details.
INSERT INTO CLIENT (user_id, company_name, company_address, contact_phone)
SELECT user_id, 'Forstman Capital', '48 Mill Road, Rivertown', '+1-555-0102'
FROM `USER` WHERE email = 'charles.forstman@forstmancapital.test';

-- Daniel's company details.
INSERT INTO CLIENT (user_id, company_name, company_address, contact_phone)
SELECT user_id, 'McKernen Motors', '7 Foundry Lane, Springfield', '+1-555-0103'
FROM `USER` WHERE email = 'daniel@mckernenmotors.test';

-- ---------------------------------------------------------------------
-- 5. Lawyers, then the one subtype table each lawyer belongs to.
-- ---------------------------------------------------------------------
-- Mike Ross is a General Attorney.
INSERT INTO LAWYER (user_id, monthly_salary, registration_number)
SELECT user_id, 4200.00, 'REG-1001'
FROM `USER` WHERE email = 'mike.ross@ashfordlegal.test';

-- Rachel Zane is a General Attorney.
INSERT INTO LAWYER (user_id, monthly_salary, registration_number)
SELECT user_id, 4800.00, 'REG-1002'
FROM `USER` WHERE email = 'rachel.zane@ashfordlegal.test';

-- Harvey Specter is the Managing Partner.
INSERT INTO LAWYER (user_id, monthly_salary, registration_number)
SELECT user_id, 9500.00, 'REG-1003'
FROM `USER` WHERE email = 'harvey.specter@ashfordlegal.test';

-- Fields of expertise (multivalued attribute): Mike has two.
INSERT INTO LAWYER_EXPERTISE (user_id, field_of_expertise)
SELECT user_id, 'Corporate Law' FROM `USER` WHERE email = 'mike.ross@ashfordlegal.test';

INSERT INTO LAWYER_EXPERTISE (user_id, field_of_expertise)
SELECT user_id, 'Intellectual Property' FROM `USER` WHERE email = 'mike.ross@ashfordlegal.test';

-- Rachel has one.
INSERT INTO LAWYER_EXPERTISE (user_id, field_of_expertise)
SELECT user_id, 'Criminal Defense' FROM `USER` WHERE email = 'rachel.zane@ashfordlegal.test';

-- Harvey has two.
INSERT INTO LAWYER_EXPERTISE (user_id, field_of_expertise)
SELECT user_id, 'Corporate Law' FROM `USER` WHERE email = 'harvey.specter@ashfordlegal.test';

INSERT INTO LAWYER_EXPERTISE (user_id, field_of_expertise)
SELECT user_id, 'Family Law' FROM `USER` WHERE email = 'harvey.specter@ashfordlegal.test';

-- Mike and Rachel are General Attorneys.
INSERT INTO GENERAL_ATTORNEY (user_id, desk_number)
SELECT user_id, 'D-101' FROM `USER` WHERE email = 'mike.ross@ashfordlegal.test';
INSERT INTO GENERAL_ATTORNEY (user_id, desk_number)
SELECT user_id, 'D-102' FROM `USER` WHERE email = 'rachel.zane@ashfordlegal.test';

-- Harvey is the Managing Partner.
INSERT INTO MANAGING_PARTNER (user_id, appointed_date)
SELECT user_id, '2020-01-15' FROM `USER` WHERE email = 'harvey.specter@ashfordlegal.test';

-- ---------------------------------------------------------------------
-- 6. Cases and their invoices (same shape Feature 4 creates:
--    invoice first with the fee snapshot, then the case pointing at it).
--    Invoice ids 1-3 are fixed so the cases can reference them; the
--    database was just created, so the ids are free.
--    Invoices 1-3 stay Due: case payment is not gated.
-- ---------------------------------------------------------------------
-- Invoice 1: Corporate fee, snapshot taken from CASE_TYPE.
INSERT INTO INVOICE (invoice_id, amount, status, issued_date)
SELECT 1, fee, 'Due', '2026-12-02' FROM CASE_TYPE WHERE type_name = 'Corporate';

-- Invoice 2: Intellectual Property fee.
INSERT INTO INVOICE (invoice_id, amount, status, issued_date)
SELECT 2, fee, 'Due', '2026-12-03' FROM CASE_TYPE WHERE type_name = 'Intellectual Property';

-- Invoice 3: Corporate fee.
INSERT INTO INVOICE (invoice_id, amount, status, issued_date)
SELECT 3, fee, 'Due', '2026-12-04' FROM CASE_TYPE WHERE type_name = 'Corporate';

-- Gillis's case 1: Pending, not yet assigned (attorney, partner, assigned_date stay NULL).
INSERT INTO `CASE` (title, description, status, filed_date, assigned_date,
                    client_id, attorney_id, partner_id, type_id, invoice_id)
SELECT 'Share purchase agreement review',
       'Review and negotiate the share purchase agreement for the acquisition of a regional supplier.',
       'Pending', '2026-12-02', NULL,
       cli_user.user_id, NULL, NULL, ctype.type_id, 1
FROM `USER` cli_user, CASE_TYPE ctype
WHERE cli_user.email = 'walter.gillis@gillisindustries.test' AND ctype.type_name = 'Corporate';

-- Gillis's case 2: Ongoing, assigned by Harvey (Managing Partner) to Mike (General Attorney).
INSERT INTO `CASE` (title, description, status, filed_date, assigned_date,
                    client_id, attorney_id, partner_id, type_id, invoice_id)
SELECT 'Trademark infringement claim',
       'A competitor is using a confusingly similar brand name; we need a cease-and-desist and a filing strategy.',
       'Ongoing', '2026-12-03', '2026-12-05',
       cli_user.user_id, att_user.user_id, mp_user.user_id, ctype.type_id, 2
FROM `USER` cli_user, `USER` att_user, `USER` mp_user, CASE_TYPE ctype
WHERE cli_user.email  = 'walter.gillis@gillisindustries.test'
  AND att_user.email = 'mike.ross@ashfordlegal.test'
  AND mp_user.email = 'harvey.specter@ashfordlegal.test'
  AND ctype.type_name = 'Intellectual Property';

-- Forstman Capital's only case: Pending, not yet assigned.
INSERT INTO `CASE` (title, description, status, filed_date, assigned_date,
                    client_id, attorney_id, partner_id, type_id, invoice_id)
SELECT 'Supplier contract dispute',
       'A freight supplier is withholding delivery under a disputed clause of the master services contract.',
       'Pending', '2026-12-04', NULL,
       cli_user.user_id, NULL, NULL, ctype.type_id, 3
FROM `USER` cli_user, CASE_TYPE ctype
WHERE cli_user.email = 'charles.forstman@forstmancapital.test' AND ctype.type_name = 'Corporate';

-- ---------------------------------------------------------------------
-- 7. Extended demo data: every remaining table gets realistic rows so
--    Features 5-13 can be demonstrated without extra setup.
--    Four payments are verified; payment 5 is awaiting verification.
-- ---------------------------------------------------------------------

-- Two more cases for Forstman Capital, both handled by Rachel and assigned by Harvey.
-- Invoice 4: Criminal Defense fee, Paid. Invoice 5: Corporate fee, Due
-- (case payment is not gated, so an Ongoing case can still owe money).
INSERT INTO INVOICE (invoice_id, amount, status, issued_date)
SELECT 4, fee, 'Paid', '2026-11-10' FROM CASE_TYPE WHERE type_name = 'Criminal Defense';

INSERT INTO INVOICE (invoice_id, amount, status, issued_date)
SELECT 5, fee, 'Due', '2026-12-06' FROM CASE_TYPE WHERE type_name = 'Corporate';

-- Forstman Capital's case 2: Done (feedback and a verified payment exist below).
INSERT INTO `CASE` (title, description, status, filed_date, assigned_date,
                    client_id, attorney_id, partner_id, type_id, invoice_id)
SELECT 'Regulatory compliance defence',
       'Respond to a customs inquiry about mislabelled shipments and negotiate a settlement.',
       'Done', '2026-11-10', '2026-11-12',
       cli_user.user_id, att_user.user_id, mp_user.user_id, ctype.type_id, 4
FROM `USER` cli_user, `USER` att_user, `USER` mp_user, CASE_TYPE ctype
WHERE cli_user.email  = 'charles.forstman@forstmancapital.test'
  AND att_user.email = 'rachel.zane@ashfordlegal.test'
  AND mp_user.email = 'harvey.specter@ashfordlegal.test'
  AND ctype.type_name = 'Criminal Defense';

-- Forstman Capital's case 3: Ongoing, invoice still Due.
INSERT INTO `CASE` (title, description, status, filed_date, assigned_date,
                    client_id, attorney_id, partner_id, type_id, invoice_id)
SELECT 'Warehouse lease negotiation',
       'Renegotiate the lease terms and exit clauses for the main distribution warehouse.',
       'Ongoing', '2026-12-06', '2026-12-08',
       cli_user.user_id, att_user.user_id, mp_user.user_id, ctype.type_id, 5
FROM `USER` cli_user, `USER` att_user, `USER` mp_user, CASE_TYPE ctype
WHERE cli_user.email  = 'charles.forstman@forstmancapital.test'
  AND att_user.email = 'rachel.zane@ashfordlegal.test'
  AND mp_user.email = 'harvey.specter@ashfordlegal.test'
  AND ctype.type_name = 'Corporate';

-- Doc review invoices (fixed prepaid fee of 50; DOC_REVIEW_FEE in config.py).
-- 6, 7 and 8 are Paid; 9 is still Due.
INSERT INTO INVOICE (invoice_id, amount, status, issued_date) VALUES
    (6, 50.00, 'Paid', '2026-12-07'),
    (7, 50.00, 'Paid', '2026-12-08'),
    (8, 50.00, 'Paid', '2026-12-01'),
    (9, 50.00, 'Due',  '2026-12-10');

-- The documents are small demo PDFs stored as hex literals (X'...') in DOC_REVIEW.document_data.

-- Doc review 1: Gillis, Pending, paid, no attorney yet (visible to attorneys).
INSERT INTO DOC_REVIEW (title, document_name, document_data, status, submitted_at, feedback, completed_at,
                        client_id, attorney_id, invoice_id)
SELECT 'Non-disclosure agreement',
       'nda_gillis.pdf', X'255044462D312E330A25938C8B9E205265706F72744C61622047656E6572617465642050444620646F63756D656E7420286F70656E736F75726365290A312030206F626A0A3C3C0A2F4631203220302052202F46322033203020520A3E3E0A656E646F626A0A322030206F626A0A3C3C0A2F42617365466F6E74202F48656C766574696361202F456E636F64696E67202F57696E416E7369456E636F64696E67202F4E616D65202F4631202F53756274797065202F5479706531202F54797065202F466F6E740A3E3E0A656E646F626A0A332030206F626A0A3C3C0A2F42617365466F6E74202F48656C7665746963612D426F6C64202F456E636F64696E67202F57696E416E7369456E636F64696E67202F4E616D65202F4632202F53756274797065202F5479706531202F54797065202F466F6E740A3E3E0A656E646F626A0A342030206F626A0A3C3C0A2F436F6E74656E7473203820302052202F4D65646961426F78205B20302030203539352E32373536203834312E38383938205D202F506172656E74203720302052202F5265736F7572636573203C3C0A2F466F6E74203120302052202F50726F63536574205B202F504446202F54657874202F496D61676542202F496D61676543202F496D61676549205D0A3E3E202F526F746174652030202F5472616E73203C3C0A0A3E3E200A20202F54797065202F506167650A3E3E0A656E646F626A0A352030206F626A0A3C3C0A2F506167654D6F6465202F5573654E6F6E65202F5061676573203720302052202F54797065202F436174616C6F670A3E3E0A656E646F626A0A362030206F626A0A3C3C0A2F417574686F722028616E6F6E796D6F757329202F4372656174696F6E446174652028443A32303030303130313030303030302B30302730302729202F43726561746F722028616E6F6E796D6F757329202F4B6579776F726473202829202F4D6F64446174652028443A32303030303130313030303030302B30302730302729202F50726F647563657220285265706F72744C616220504446204C696272617279202D205C286F70656E736F757263655C2929200A20202F5375626A6563742028756E73706563696669656429202F5469746C6520284E6F6E2D646973636C6F737572652061677265656D656E7429202F54726170706564202F46616C73650A3E3E0A656E646F626A0A372030206F626A0A3C3C0A2F436F756E742031202F4B696473205B203420302052205D202F54797065202F50616765730A3E3E0A656E646F626A0A382030206F626A0A3C3C0A2F46696C746572205B202F415343494938354465636F6465202F466C6174654465636F6465205D202F4C656E677468203333310A3E3E0A73747265616D0A4761742471623E2C722F26413760666A70344D3233255C752D6E65502D42615A6A316D39735F70472C4D4F5B2C6E284365586A68645E736A4C2A25625246744839415A3B754522375674276F3A686C726B524D3F2D5865396C5F65722C2C3D3B21575F6A3C5174684F377543236E632A693F4A453A4722495B48356F4C4F4A595126716160512A635E33224E63725B75382C2C3E53296E6974224746576F3674565C394F232C292534445967333D6C506557233A3F4A2E3E61486832445133414F30655C265E5D553A236B482940594D6B5C34313C535F606775523266623F5B3B5D2B3E3432334925405633215550326659444B4130645B754D304E2D743E264E59235D2B464B423057422B4370684134636C293F4F5F6756696E6F75305B46703748392330714251226B274D373E46723C30472E2D4E6C6522293B4C4A486F4E355A3B2D5B3F22357E3E656E6473747265616D0A656E646F626A0A787265660A3020390A303030303030303030302036353533352066200A30303030303030303631203030303030206E200A30303030303030313032203030303030206E200A30303030303030323039203030303030206E200A30303030303030333231203030303030206E200A30303030303030353234203030303030206E200A30303030303030353932203030303030206E200A30303030303030383639203030303030206E200A30303030303030393238203030303030206E200A747261696C65720A3C3C0A2F4944200A5B3C34653134313839616565626666613537326264663564356362353036356431643E3C34653134313839616565626666613537326264663564356362353036356431643E5D0A25205265706F72744C61622067656E6572617465642050444620646F63756D656E74202D2D2064696765737420286F70656E736F75726365290A0A2F496E666F2036203020520A2F526F6F742035203020520A2F53697A6520390A3E3E0A7374617274787265660A313334390A2525454F460A',
       'Pending', '2026-12-07 09:30:00', NULL, NULL,
       cli_user.user_id, NULL, 6
FROM `USER` cli_user WHERE cli_user.email = 'walter.gillis@gillisindustries.test';

-- Doc review 2: Forstman Capital, In Review by Mike, paid.
INSERT INTO DOC_REVIEW (title, document_name, document_data, status, submitted_at, feedback, completed_at,
                        client_id, attorney_id, invoice_id)
SELECT 'Freight services agreement',
       'freight_services_agreement.pdf', X'255044462D312E330A25938C8B9E205265706F72744C61622047656E6572617465642050444620646F63756D656E7420286F70656E736F75726365290A312030206F626A0A3C3C0A2F4631203220302052202F46322033203020520A3E3E0A656E646F626A0A322030206F626A0A3C3C0A2F42617365466F6E74202F48656C766574696361202F456E636F64696E67202F57696E416E7369456E636F64696E67202F4E616D65202F4631202F53756274797065202F5479706531202F54797065202F466F6E740A3E3E0A656E646F626A0A332030206F626A0A3C3C0A2F42617365466F6E74202F48656C7665746963612D426F6C64202F456E636F64696E67202F57696E416E7369456E636F64696E67202F4E616D65202F4632202F53756274797065202F5479706531202F54797065202F466F6E740A3E3E0A656E646F626A0A342030206F626A0A3C3C0A2F436F6E74656E7473203820302052202F4D65646961426F78205B20302030203539352E32373536203834312E38383938205D202F506172656E74203720302052202F5265736F7572636573203C3C0A2F466F6E74203120302052202F50726F63536574205B202F504446202F54657874202F496D61676542202F496D61676543202F496D61676549205D0A3E3E202F526F746174652030202F5472616E73203C3C0A0A3E3E200A20202F54797065202F506167650A3E3E0A656E646F626A0A352030206F626A0A3C3C0A2F506167654D6F6465202F5573654E6F6E65202F5061676573203720302052202F54797065202F436174616C6F670A3E3E0A656E646F626A0A362030206F626A0A3C3C0A2F417574686F722028616E6F6E796D6F757329202F4372656174696F6E446174652028443A32303030303130313030303030302B30302730302729202F43726561746F722028616E6F6E796D6F757329202F4B6579776F726473202829202F4D6F64446174652028443A32303030303130313030303030302B30302730302729202F50726F647563657220285265706F72744C616220504446204C696272617279202D205C286F70656E736F757263655C2929200A20202F5375626A6563742028756E73706563696669656429202F5469746C652028467265696768742073657276696365732061677265656D656E7429202F54726170706564202F46616C73650A3E3E0A656E646F626A0A372030206F626A0A3C3C0A2F436F756E742031202F4B696473205B203420302052205D202F54797065202F50616765730A3E3E0A656E646F626A0A382030206F626A0A3C3C0A2F46696C746572205B202F415343494938354465636F6465202F466C6174654465636F6465205D202F4C656E677468203332310A3E3E0A73747265616D0A476174255C627438276D27535A3A304D522D37756A28293F4A5C6C3F245A62564369352D3F6A27226E6C285F2B26603B473D2745753C41242625404E5E4030685F5A74352A2A4343604F236760485965233C3E2563524C4E65673D31503E56234931452C412831443D695A232F67596851584B2A5D4A6A42472B39443B64564C64505725656D30244045352C4B22557448283674693E6F6D62263C442B325528544E2B554D644D464B662C3C325A616353372F6F2865722334706D696760624E6B6660292650442963342C2A234E6E2E41345E5E712F616253603D563D60395F506F725A654E44372A3D6B2E525670683C2C416D5D2849422A5657616A2B6E252A523B4A6F6E4957732535366365395B6F43343B6E465E4856605E363E35753437726A645654262772714F57403471236B5B452F3029286F70472B2166433A7E3E656E6473747265616D0A656E646F626A0A787265660A3020390A303030303030303030302036353533352066200A30303030303030303631203030303030206E200A30303030303030313032203030303030206E200A30303030303030323039203030303030206E200A30303030303030333231203030303030206E200A30303030303030353234203030303030206E200A30303030303030353932203030303030206E200A30303030303030383731203030303030206E200A30303030303030393330203030303030206E200A747261696C65720A3C3C0A2F4944200A5B3C63663237386235376265376633313435663736396231373737353536636163383E3C63663237386235376265376633313435663736396231373737353536636163383E5D0A25205265706F72744C61622067656E6572617465642050444620646F63756D656E74202D2D2064696765737420286F70656E736F75726365290A0A2F496E666F2036203020520A2F526F6F742035203020520A2F53697A6520390A3E3E0A7374617274787265660A313334310A2525454F460A',
       'In Review', '2026-12-08 14:10:00', NULL, NULL,
       cli_user.user_id, att_user.user_id, 7
FROM `USER` cli_user, `USER` att_user
WHERE cli_user.email  = 'charles.forstman@forstmancapital.test'
  AND att_user.email = 'mike.ross@ashfordlegal.test';

-- Doc review 3: Gillis, Completed by Rachel, with feedback.
INSERT INTO DOC_REVIEW (title, document_name, document_data, status, submitted_at, feedback, completed_at,
                        client_id, attorney_id, invoice_id)
SELECT 'Employment contract template',
       'employment_contract_template.pdf', X'255044462D312E330A25938C8B9E205265706F72744C61622047656E6572617465642050444620646F63756D656E7420286F70656E736F75726365290A312030206F626A0A3C3C0A2F4631203220302052202F46322033203020520A3E3E0A656E646F626A0A322030206F626A0A3C3C0A2F42617365466F6E74202F48656C766574696361202F456E636F64696E67202F57696E416E7369456E636F64696E67202F4E616D65202F4631202F53756274797065202F5479706531202F54797065202F466F6E740A3E3E0A656E646F626A0A332030206F626A0A3C3C0A2F42617365466F6E74202F48656C7665746963612D426F6C64202F456E636F64696E67202F57696E416E7369456E636F64696E67202F4E616D65202F4632202F53756274797065202F5479706531202F54797065202F466F6E740A3E3E0A656E646F626A0A342030206F626A0A3C3C0A2F436F6E74656E7473203820302052202F4D65646961426F78205B20302030203539352E32373536203834312E38383938205D202F506172656E74203720302052202F5265736F7572636573203C3C0A2F466F6E74203120302052202F50726F63536574205B202F504446202F54657874202F496D61676542202F496D61676543202F496D61676549205D0A3E3E202F526F746174652030202F5472616E73203C3C0A0A3E3E200A20202F54797065202F506167650A3E3E0A656E646F626A0A352030206F626A0A3C3C0A2F506167654D6F6465202F5573654E6F6E65202F5061676573203720302052202F54797065202F436174616C6F670A3E3E0A656E646F626A0A362030206F626A0A3C3C0A2F417574686F722028616E6F6E796D6F757329202F4372656174696F6E446174652028443A32303030303130313030303030302B30302730302729202F43726561746F722028616E6F6E796D6F757329202F4B6579776F726473202829202F4D6F64446174652028443A32303030303130313030303030302B30302730302729202F50726F647563657220285265706F72744C616220504446204C696272617279202D205C286F70656E736F757263655C2929200A20202F5375626A6563742028756E73706563696669656429202F5469746C652028456D706C6F796D656E7420636F6E74726163742074656D706C61746529202F54726170706564202F46616C73650A3E3E0A656E646F626A0A372030206F626A0A3C3C0A2F436F756E742031202F4B696473205B203420302052205D202F54797065202F50616765730A3E3E0A656E646F626A0A382030206F626A0A3C3C0A2F46696C746572205B202F415343494938354465636F6465202F466C6174654465636F6465205D202F4C656E677468203331340A3E3E0A73747265616D0A4761743D6435752C3C4F2634513D566045725C29263E753F56623E6E605057437055366030386E275B4E664575512E6E2B22263F6F52445A3D4A733037646C3D2C5470444972682429603845573C2C3529582635573B662F3127425F41436425466869494F266265425826245B3A5F2F3C5549234D635B702A373E6654313A652F5B5275593C31546A624E6449593542334A7233353A6B6B5B37255F6D56683C2C3E5C4353403C2C7273304E234F71252A226644254A70686F3B594A33566F6A462C5F303853495A276A417144312E49495137504D302D50436E71725256314840482A3260354D644D3A6B62532E2F34314B2D5C386C6F563648255E2C4F307227565E455658442C4B59595343514B59756C485A6F4849642F33624C343C5D315C21695E4E5F295C5A4175375434346C63212D24654C41637E3E656E6473747265616D0A656E646F626A0A787265660A3020390A303030303030303030302036353533352066200A30303030303030303631203030303030206E200A30303030303030313032203030303030206E200A30303030303030323039203030303030206E200A30303030303030333231203030303030206E200A30303030303030353234203030303030206E200A30303030303030353932203030303030206E200A30303030303030383733203030303030206E200A30303030303030393332203030303030206E200A747261696C65720A3C3C0A2F4944200A5B3C61363164303333623365313864356235383236363666633935383033306562623E3C61363164303333623365313864356235383236363666633935383033306562623E5D0A25205265706F72744C61622067656E6572617465642050444620646F63756D656E74202D2D2064696765737420286F70656E736F75726365290A0A2F496E666F2036203020520A2F526F6F742035203020520A2F53697A6520390A3E3E0A7374617274787265660A313333360A2525454F460A',
       'Completed', '2026-12-01 11:00:00',
       'Clause 4 on termination is ambiguous; add a definition of cause. Probation wording is acceptable.',
       '2026-12-03 16:45:00',
       cli_user.user_id, att_user.user_id, 8
FROM `USER` cli_user, `USER` att_user
WHERE cli_user.email  = 'walter.gillis@gillisindustries.test'
  AND att_user.email = 'rachel.zane@ashfordlegal.test';

-- Doc review 4: Forstman Capital, Pending but UNPAID (invoice 9 Due): must stay
-- hidden from attorneys until its payment is verified.
INSERT INTO DOC_REVIEW (title, document_name, document_data, status, submitted_at, feedback, completed_at,
                        client_id, attorney_id, invoice_id)
SELECT 'Warehouse insurance policy',
       'warehouse_insurance_policy.pdf', X'255044462D312E330A25938C8B9E205265706F72744C61622047656E6572617465642050444620646F63756D656E7420286F70656E736F75726365290A312030206F626A0A3C3C0A2F4631203220302052202F46322033203020520A3E3E0A656E646F626A0A322030206F626A0A3C3C0A2F42617365466F6E74202F48656C766574696361202F456E636F64696E67202F57696E416E7369456E636F64696E67202F4E616D65202F4631202F53756274797065202F5479706531202F54797065202F466F6E740A3E3E0A656E646F626A0A332030206F626A0A3C3C0A2F42617365466F6E74202F48656C7665746963612D426F6C64202F456E636F64696E67202F57696E416E7369456E636F64696E67202F4E616D65202F4632202F53756274797065202F5479706531202F54797065202F466F6E740A3E3E0A656E646F626A0A342030206F626A0A3C3C0A2F436F6E74656E7473203820302052202F4D65646961426F78205B20302030203539352E32373536203834312E38383938205D202F506172656E74203720302052202F5265736F7572636573203C3C0A2F466F6E74203120302052202F50726F63536574205B202F504446202F54657874202F496D61676542202F496D61676543202F496D61676549205D0A3E3E202F526F746174652030202F5472616E73203C3C0A0A3E3E200A20202F54797065202F506167650A3E3E0A656E646F626A0A352030206F626A0A3C3C0A2F506167654D6F6465202F5573654E6F6E65202F5061676573203720302052202F54797065202F436174616C6F670A3E3E0A656E646F626A0A362030206F626A0A3C3C0A2F417574686F722028616E6F6E796D6F757329202F4372656174696F6E446174652028443A32303030303130313030303030302B30302730302729202F43726561746F722028616E6F6E796D6F757329202F4B6579776F726473202829202F4D6F64446174652028443A32303030303130313030303030302B30302730302729202F50726F647563657220285265706F72744C616220504446204C696272617279202D205C286F70656E736F757263655C2929200A20202F5375626A6563742028756E73706563696669656429202F5469746C65202857617265686F75736520696E737572616E636520706F6C69637929202F54726170706564202F46616C73650A3E3E0A656E646F626A0A372030206F626A0A3C3C0A2F436F756E742031202F4B696473205B203420302052205D202F54797065202F50616765730A3E3E0A656E646F626A0A382030206F626A0A3C3C0A2F46696C746572205B202F415343494938354465636F6465202F466C6174654465636F6465205D202F4C656E677468203330320A3E3E0A73747265616D0A4761742646623D566A6B27462A4B4454416A34584D60402D555B4F7463602640723A5B2560713A54413C4941334C6A615647366046732E50582469636160674B2A335A62544F60574C524161233D3D5836544E35513D4021747357595232542B6B4A3B712842262F28303E73612E42256F5573676A5342533660635C304C30546F504C2B70595E316F475D213A543025216165604D6D51694531446C55496F354A6C2E2C563F5E2A3E24516A3E60545C31276C5458315E5C306C41513F5159314737476F6047274A276F58252644354D262E59246E26704466393D425B745C2D5D4C28742541535E2D596E5C3E70606970555935353F483E586842573E5C58584C43465C6F225C496622212E266639515E3848642F7263665774646765614064713224592F5D2F605F683B6E7E3E656E6473747265616D0A656E646F626A0A787265660A3020390A303030303030303030302036353533352066200A30303030303030303631203030303030206E200A30303030303030313032203030303030206E200A30303030303030323039203030303030206E200A30303030303030333231203030303030206E200A30303030303030353234203030303030206E200A30303030303030353932203030303030206E200A30303030303030383731203030303030206E200A30303030303030393330203030303030206E200A747261696C65720A3C3C0A2F4944200A5B3C36303937393037393861616337633238613461383463613438303061373935353E3C36303937393037393861616337633238613461383463613438303061373935353E5D0A25205265706F72744C61622067656E6572617465642050444620646F63756D656E74202D2D2064696765737420286F70656E736F75726365290A0A2F496E666F2036203020520A2F526F6F742035203020520A2F53697A6520390A3E3E0A7374617274787265660A313332320A2525454F460A',
       'Pending', '2026-12-10 10:20:00', NULL, NULL,
       cli_user.user_id, NULL, 9
FROM `USER` cli_user WHERE cli_user.email = 'charles.forstman@forstmancapital.test';

-- Verified payments for the four Paid invoices (admin_id = the admin, verified_at set).
-- Invoice 4 -> payment 1, invoice 6 -> 2, invoice 7 -> 3, invoice 8 -> 4.
INSERT INTO PAYMENT (payment_id, amount, paid_at, method, invoice_id, admin_id, verified_at, client_id)
SELECT 1, inv.amount, '2026-11-11 10:00:00', 'Bank transfer', inv.invoice_id, adm.user_id, '2026-11-11 10:30:00',
       COALESCE((SELECT client_id FROM `CASE` WHERE invoice_id = inv.invoice_id),
                (SELECT client_id FROM DOC_REVIEW WHERE invoice_id = inv.invoice_id))
FROM INVOICE inv, ADMIN adm WHERE inv.invoice_id = 4;

INSERT INTO PAYMENT (payment_id, amount, paid_at, method, invoice_id, admin_id, verified_at, client_id)
SELECT 2, inv.amount, '2026-12-07 09:45:00', 'Card', inv.invoice_id, adm.user_id, '2026-12-07 10:00:00',
       COALESCE((SELECT client_id FROM `CASE` WHERE invoice_id = inv.invoice_id),
                (SELECT client_id FROM DOC_REVIEW WHERE invoice_id = inv.invoice_id))
FROM INVOICE inv, ADMIN adm WHERE inv.invoice_id = 6;

INSERT INTO PAYMENT (payment_id, amount, paid_at, method, invoice_id, admin_id, verified_at, client_id)
SELECT 3, inv.amount, '2026-12-08 14:30:00', 'Card', inv.invoice_id, adm.user_id, '2026-12-08 15:00:00',
       COALESCE((SELECT client_id FROM `CASE` WHERE invoice_id = inv.invoice_id),
                (SELECT client_id FROM DOC_REVIEW WHERE invoice_id = inv.invoice_id))
FROM INVOICE inv, ADMIN adm WHERE inv.invoice_id = 7;

INSERT INTO PAYMENT (payment_id, amount, paid_at, method, invoice_id, admin_id, verified_at, client_id)
SELECT 4, inv.amount, '2026-12-01 11:15:00', 'Bank transfer', inv.invoice_id, adm.user_id, '2026-12-01 12:00:00',
       COALESCE((SELECT client_id FROM `CASE` WHERE invoice_id = inv.invoice_id),
                (SELECT client_id FROM DOC_REVIEW WHERE invoice_id = inv.invoice_id))
FROM INVOICE inv, ADMIN adm WHERE inv.invoice_id = 8;

-- One UNVERIFIED payment: Walter paid case invoice 2 (Trademark infringement claim)
-- in the app. admin_id and verified_at are NULL and the invoice stays Due until an
-- Admin verifies it. Invoice 9 is deliberately NOT used: it stays unpaid for the live demo.
INSERT INTO PAYMENT (payment_id, amount, paid_at, method, invoice_id, admin_id, verified_at, client_id)
SELECT 5, inv.amount, '2026-12-09 15:20:00', 'Card', inv.invoice_id, NULL, NULL,
       COALESCE((SELECT client_id FROM `CASE` WHERE invoice_id = inv.invoice_id),
                (SELECT client_id FROM DOC_REVIEW WHERE invoice_id = inv.invoice_id))
FROM INVOICE inv WHERE inv.invoice_id = 2;

-- Feedback on the Done case only.
INSERT INTO FEEDBACK (rating, `comment`, given_at, case_id)
SELECT 5, 'Clear communication and a fast settlement.', '2026-12-09 12:00:00', case_id
FROM `CASE` WHERE title = 'Regulatory compliance defence';

-- Consultations (free). Dates are counted from the day you load this file: four on
-- the next three working days (Sunday to Thursday) and one about a week ago.
-- No overlaps for the same lawyer; Mike's two slots touch (11:00) but do not overlap.
INSERT INTO CONSULTATION (consult_date, start_time, end_time, client_id, lawyer_id)
SELECT CURDATE() + INTERVAL (CASE DAYOFWEEK(CURDATE()) WHEN 5 THEN 3 WHEN 6 THEN 2 ELSE 1 END) DAY, '10:00:00', '11:00:00', cli_user.user_id, law_user.user_id
FROM `USER` cli_user, `USER` law_user
WHERE cli_user.email = 'walter.gillis@gillisindustries.test' AND law_user.email = 'mike.ross@ashfordlegal.test';

INSERT INTO CONSULTATION (consult_date, start_time, end_time, client_id, lawyer_id)
SELECT CURDATE() + INTERVAL (CASE DAYOFWEEK(CURDATE()) WHEN 5 THEN 3 WHEN 6 THEN 2 ELSE 1 END) DAY, '11:00:00', '12:00:00', cli_user.user_id, law_user.user_id
FROM `USER` cli_user, `USER` law_user
WHERE cli_user.email = 'charles.forstman@forstmancapital.test' AND law_user.email = 'mike.ross@ashfordlegal.test';

INSERT INTO CONSULTATION (consult_date, start_time, end_time, client_id, lawyer_id)
SELECT CURDATE() + INTERVAL (CASE DAYOFWEEK(CURDATE()) WHEN 4 THEN 4 WHEN 5 THEN 4 WHEN 6 THEN 3 ELSE 2 END) DAY, '14:00:00', '15:00:00', cli_user.user_id, law_user.user_id
FROM `USER` cli_user, `USER` law_user
WHERE cli_user.email = 'charles.forstman@forstmancapital.test' AND law_user.email = 'rachel.zane@ashfordlegal.test';

INSERT INTO CONSULTATION (consult_date, start_time, end_time, client_id, lawyer_id)
SELECT CURDATE() + INTERVAL (CASE DAYOFWEEK(CURDATE()) WHEN 3 THEN 5 WHEN 4 THEN 5 WHEN 5 THEN 5 WHEN 6 THEN 4 ELSE 3 END) DAY, '09:00:00', '09:30:00', cli_user.user_id, law_user.user_id
FROM `USER` cli_user, `USER` law_user
WHERE cli_user.email = 'walter.gillis@gillisindustries.test' AND law_user.email = 'harvey.specter@ashfordlegal.test';

INSERT INTO CONSULTATION (consult_date, start_time, end_time, client_id, lawyer_id)
SELECT CURDATE() - INTERVAL (CASE DAYOFWEEK(CURDATE()) WHEN 6 THEN 8 WHEN 7 THEN 9 ELSE 7 END) DAY, '15:00:00', '16:00:00', cli_user.user_id, law_user.user_id
FROM `USER` cli_user, `USER` law_user
WHERE cli_user.email = 'walter.gillis@gillisindustries.test' AND law_user.email = 'rachel.zane@ashfordlegal.test';

-- Leave requests: one of each status, so Feature 9 has a Pending one to decide.
-- The Pending one starts two weeks from today; the other two are in the past.
INSERT INTO LEAVE_REQUEST (leave_id, start_date, end_date, status, attorney_id, partner_id)
SELECT 1, CURDATE() + INTERVAL 14 DAY, CURDATE() + INTERVAL 20 DAY, 'Pending', att_user.user_id, NULL
FROM `USER` att_user WHERE att_user.email = 'mike.ross@ashfordlegal.test';

INSERT INTO LEAVE_REQUEST (leave_id, start_date, end_date, status, attorney_id, partner_id)
SELECT 2, CURDATE() - INTERVAL 13 DAY, CURDATE() - INTERVAL 12 DAY, 'Approved', att_user.user_id, mp_user.user_id
FROM `USER` att_user, `USER` mp_user
WHERE att_user.email = 'rachel.zane@ashfordlegal.test' AND mp_user.email = 'harvey.specter@ashfordlegal.test';

INSERT INTO LEAVE_REQUEST (leave_id, start_date, end_date, status, attorney_id, partner_id)
SELECT 3, CURDATE() - INTERVAL 37 DAY, CURDATE() - INTERVAL 36 DAY, 'Rejected', att_user.user_id, mp_user.user_id
FROM `USER` att_user, `USER` mp_user
WHERE att_user.email = 'mike.ross@ashfordlegal.test' AND mp_user.email = 'harvey.specter@ashfordlegal.test';

-- Why request 3 was rejected.
UPDATE LEAVE_REQUEST SET rejection_reason = 'A court hearing is scheduled on those dates.' WHERE leave_id = 3;

-- Reasons (multivalued): request 1 has two.
INSERT INTO LEAVE_REASONS (leave_id, reason) VALUES
    (1, 'Family visit'),
    (1, 'Travel'),
    (2, 'Medical appointment'),
    (3, 'Personal');

COMMIT;


-- =====================================================================
-- VERIFICATION: the subclass tables must be consistent, and the demo
-- data must follow the business rules.
-- Each query below must return ZERO rows ("Empty set").
-- =====================================================================

-- Check 1: a lawyer who is in BOTH subtype tables.
SELECT gatt.user_id
FROM GENERAL_ATTORNEY gatt
JOIN MANAGING_PARTNER mpart ON mpart.user_id = gatt.user_id;

-- Check 2: a lawyer who is in NEITHER subtype table.
SELECT law.user_id
FROM LAWYER law
WHERE law.user_id NOT IN (SELECT user_id FROM GENERAL_ATTORNEY)
  AND law.user_id NOT IN (SELECT user_id FROM MANAGING_PARTNER);

-- Check 3: an Ongoing or Done case missing its attorney, partner or assigned date.
SELECT case_id, status FROM `CASE`
WHERE status IN ('Ongoing', 'Done')
  AND (attorney_id IS NULL OR partner_id IS NULL OR assigned_date IS NULL);

-- Check 4: a Pending case that already has an attorney, partner or assigned date.
SELECT case_id FROM `CASE`
WHERE status = 'Pending'
  AND (attorney_id IS NOT NULL OR partner_id IS NOT NULL OR assigned_date IS NOT NULL);

-- Check 5: a verified payment belongs to a Paid invoice (Refunded once a paid case is
-- declined), and its amount must equal the invoice amount. Returns a payment that is
-- verified (admin_id set) otherwise, or unverified (admin_id NULL) while its invoice is not Due,
-- or whose admin_id and verified_at are not both NULL / both set.
SELECT pay.payment_id FROM PAYMENT pay
JOIN INVOICE inv ON inv.invoice_id = pay.invoice_id
WHERE pay.amount <> inv.amount
   OR (pay.admin_id IS NOT NULL AND inv.status NOT IN ('Paid', 'Refunded'))
   OR (pay.admin_id IS NULL     AND inv.status <> 'Due')
   OR (pay.admin_id IS NULL) <> (pay.verified_at IS NULL);

-- Check 6: a Paid invoice with no payment.
SELECT inv.invoice_id FROM INVOICE inv
LEFT JOIN PAYMENT pay ON pay.invoice_id = inv.invoice_id
WHERE inv.status = 'Paid' AND pay.payment_id IS NULL;

-- Check 7: a payment whose client is not the client being billed.
SELECT pay.payment_id FROM PAYMENT pay
WHERE pay.client_id <> COALESCE((SELECT client_id FROM `CASE` WHERE invoice_id = pay.invoice_id),
                              (SELECT client_id FROM DOC_REVIEW WHERE invoice_id = pay.invoice_id));

-- Check 8: feedback on a case that is not Done.
SELECT fb.feedback_id FROM FEEDBACK fb
JOIN `CASE` cas ON cas.case_id = fb.case_id
WHERE cas.status <> 'Done';

-- Check 9: a doc review whose status does not match its attorney, feedback and completion.
SELECT review_id, status FROM DOC_REVIEW
WHERE (status = 'Pending'   AND (attorney_id IS NOT NULL OR feedback IS NOT NULL OR completed_at IS NOT NULL))
   OR (status = 'In Review' AND (attorney_id IS NULL OR completed_at IS NOT NULL))
   OR (status = 'Completed' AND (attorney_id IS NULL OR feedback IS NULL OR completed_at IS NULL));

-- Check 10: overlapping consultations for the same lawyer.
SELECT cons1.consultation_id, cons2.consultation_id AS overlaps_with
FROM CONSULTATION cons1
JOIN CONSULTATION cons2
  ON cons1.lawyer_id = cons2.lawyer_id AND cons1.consult_date = cons2.consult_date
 AND cons1.consultation_id < cons2.consultation_id
 AND cons1.start_time < cons2.end_time AND cons2.start_time < cons1.end_time;

-- Check 11: a decided leave request with no partner, or a Pending one with a partner.
SELECT leave_id, status FROM LEAVE_REQUEST
WHERE (status = 'Pending' AND partner_id IS NOT NULL)
   OR (status <> 'Pending' AND partner_id IS NULL);

-- Check 12: a user who is in no subclass table (USER_ROLE has no row for them).
SELECT usr.user_id
FROM `USER` usr
LEFT JOIN USER_ROLE urole ON urole.user_id = usr.user_id
WHERE urole.user_id IS NULL;

-- Check 13: a user who is in more than one of ADMIN, CLIENT, LAWYER.
SELECT usr.user_id
FROM `USER` usr
WHERE (usr.user_id IN (SELECT user_id FROM ADMIN))
    + (usr.user_id IN (SELECT user_id FROM CLIENT))
    + (usr.user_id IN (SELECT user_id FROM LAWYER)) > 1;

-- Check 14: an invoice used by both a case and a doc review.
SELECT cas.invoice_id
FROM `CASE` cas
JOIN DOC_REVIEW rev ON rev.invoice_id = cas.invoice_id;

-- Check 15: a doc review that left Pending while its invoice is not Paid.
SELECT rev.review_id, rev.status
FROM DOC_REVIEW rev
JOIN INVOICE inv ON inv.invoice_id = rev.invoice_id
WHERE rev.status <> 'Pending' AND inv.status <> 'Paid';

-- Check 16: a doc review whose stored file is not a PDF (a PDF starts with %PDF-).
SELECT review_id, document_name FROM DOC_REVIEW
WHERE LEFT(document_data, 5) <> '%PDF-';
