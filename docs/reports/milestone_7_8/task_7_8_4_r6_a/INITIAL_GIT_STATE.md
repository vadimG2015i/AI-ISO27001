# TASK 7.8.4-R6-A — Initial Git State

Captured before code or test edits. Branch: `feature/document-ingestion`; HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`.

## Counts
- Staged entries: 0
- Modified/deleted tracked entries: 40
- Untracked files: 1447
- Porcelain status entries (git status --short --untracked-files=all): 1487
- git diff --check: exit 0

## Staged files
```text
```

## Modified tracked files
```text
M	.env.example
M	README.md
D	docs/AI_PIPELINE.md
D	docs/ARCHITECTURE.md
D	docs/AUTOMATION_ENGINE_SPECIFICATION.md
D	docs/DATABASE.md
D	docs/PHASE1_SPECIFICATION.md
D	docs/PHASE2_SPECIFICATION.md
D	docs/PHASE3_SPECIFICATION.md
D	docs/SECURITY.md
D	docs/TESTING.md
M	pyproject.toml
M	src/iso_assistant/cli.py
M	src/iso_assistant/config.py
M	src/iso_assistant/constants.py
M	src/iso_assistant/db/__init__.py
M	src/iso_assistant/db/connection.py
M	src/iso_assistant/db/models.py
M	src/iso_assistant/db/repository.py
M	src/iso_assistant/domain_config.py
M	src/iso_assistant/extractors/base.py
M	src/iso_assistant/extractors/docx_extractor.py
M	src/iso_assistant/extractors/pdf_extractor.py
M	src/iso_assistant/extractors/xlsx_extractor.py
M	src/iso_assistant/security/authentication.py
M	src/iso_assistant/services/__init__.py
M	src/iso_assistant/services/document_service.py
M	src/iso_assistant/services/gap_analysis.py
M	src/iso_assistant/soa/models.py
M	src/iso_assistant/soa/service.py
M	src/iso_assistant/utils/logger.py
M	tests/conftest.py
M	tests/unit/test_document_pipeline.py
M	tests/unit/test_migration_and_safety.py
M	tests/unit/test_risk_service.py
M	tests/unit/test_security.py
M	ui/app.py
M	ui/auth.py
M	ui/evidence.py
M	"ui/pages/4_\360\237\223\213_Statement_of_Applicability.py"
```

## Untracked files
```text
.kilo/kilo.jsonc
TASK_6.1.7.3_EXECUTION_STATE_OBSERVER_DESIGN.md
TASK_6.6.1_SOURCE_DELIVERY.md
TASK_6.6.3_SOURCE_PRODUCTION.md
_evidence_05_6a_final/A1_bootstrap_initial.png
_evidence_05_6a_final/A1_direct_Document_Upload_unauth.png
_evidence_05_6a_final/A1_initial.png
_evidence_05_6a_final/A1b_direct_protected.png
_evidence_05_6a_final/A2_after_bootstrap.png
_evidence_05_6a_final/A3_restart.png
_evidence_05_6a_final/A3_restart_no_bootstrap.png
_evidence_05_6a_final/A_bootstrap_restart_streamlit.log
_evidence_05_6a_final/A_bootstrap_streamlit.log
_evidence_05_6a_final/A_full.streamlit.log
_evidence_05_6a_final/A_restart.streamlit.log
_evidence_05_6a_final/B1.png
_evidence_05_6a_final/B2.png
_evidence_05_6a_final/B3.png
_evidence_05_6a_final/B4.png
_evidence_05_6a_final/B5_streamlit.log
_evidence_05_6a_final/B5_success.png
_evidence_05_6a_final/B5_success_login.png
_evidence_05_6a_final/BC_full.streamlit.log
_evidence_05_6a_final/BC_streamlit.log
_evidence_05_6a_final/B_inactive.png
_evidence_05_6a_final/B_invalid_password.png
_evidence_05_6a_final/B_locked.png
_evidence_05_6a_final/B_nonexistent.png
_evidence_05_6a_final/C3_final.png
_evidence_05_6a_final/C3_tail.txt
_evidence_05_6a_final/C3_wrong_current_fix.png
_evidence_05_6a_final/C4_check.json
_evidence_05_6a_final/C4_check.png
_evidence_05_6a_final/C4_debug_after_mismatch.png
_evidence_05_6a_final/C4_mismatch_fix.png
_evidence_05_6a_final/C4_tail.txt
_evidence_05_6a_final/C4chk.log
_evidence_05_6a_final/C5_final.png
_evidence_05_6a_final/C5_tail.txt
_evidence_05_6a_final/C6_tail.txt
_evidence_05_6a_final/C_after_login_must_change.png
_evidence_05_6a_final/C_debug_streamlit.log
_evidence_05_6a_final/C_direct_Document_Upload.png
_evidence_05_6a_final/C_direct_Gap_Analysis.png
_evidence_05_6a_final/C_direct_Settings.png
_evidence_05_6a_final/C_finish2_streamlit.log
_evidence_05_6a_final/C_fix_streamlit.log
_evidence_05_6a_final/C_remain.streamlit.log
_evidence_05_6a_final/D0_baseline.png
_evidence_05_6a_final/D0_baseline_fix.png
_evidence_05_6a_final/D1_logout.png
_evidence_05_6a_final/D1_logout_direct.png
_evidence_05_6a_final/D1_logout_direct_fix.png
_evidence_05_6a_final/D1_logout_fix.png
_evidence_05_6a_final/D1_logout_refresh.png
_evidence_05_6a_final/D1_logout_refresh_fix.png
_evidence_05_6a_final/D2_revoked.png
_evidence_05_6a_final/D2_revoked_fix.png
_evidence_05_6a_final/D3_expired.png
_evidence_05_6a_final/D_fix_streamlit.log
_evidence_05_6a_final/D_session2_streamlit.log
_evidence_05_6a_final/closure/C3_attempt.png
_evidence_05_6a_final/closure/C4b_attempt.png
_evidence_05_6a_final/closure/C5b_attempt.png
_evidence_05_6a_final/closure/C_3.log
_evidence_05_6a_final/closure/C_4b.log
_evidence_05_6a_final/closure/C_5b.log
_evidence_05_6a_final/closure/D.log
_evidence_05_6a_final/closure/D0.png
_evidence_05_6a_final/closure/D1_direct.png
_evidence_05_6a_final/closure/D1_logout.png
_evidence_05_6a_final/closure/D1_refresh.png
_evidence_05_6a_final/closure/D2.png
_evidence_05_6a_final/closure/closure_results.json
_evidence_05_6a_final/e2e_final_results.json
_evidence_05_6a_final/e2e_full_results.json
_evidence_05_6a_final/e2e_results.json
_evidence_05_6a_final/full_run/A.log
_evidence_05_6a_final/full_run/A1.png
_evidence_05_6a_final/full_run/A1_direct.png
_evidence_05_6a_final/full_run/A2_post.png
_evidence_05_6a_final/full_run/A2r.log
_evidence_05_6a_final/full_run/A3_restart.png
_evidence_05_6a_final/full_run/B1.png
_evidence_05_6a_final/full_run/B2.png
_evidence_05_6a_final/full_run/B3.png
_evidence_05_6a_final/full_run/B4.png
_evidence_05_6a_final/full_run/B5.png
_evidence_05_6a_final/full_run/BC.log
_evidence_05_6a_final/full_run/C1.png
_evidence_05_6a_final/full_run/C2a.png
_evidence_05_6a_final/full_run/C2b.png
_evidence_05_6a_final/full_run/C2c.png
_evidence_05_6a_final/full_run/C2d.png
_evidence_05_6a_final/full_run/C2e.png
_evidence_05_6a_final/full_run/C2f.png
_evidence_05_6a_final/full_run/C3.png
_evidence_05_6a_final/full_run/C4.png
_evidence_05_6a_final/full_run/C5.png
_evidence_05_6a_final/full_run/C6.png
_evidence_05_6a_final/full_run/C7_direct.png
_evidence_05_6a_final/full_run/C7_gate.png
_evidence_05_6a_final/full_run/results.json
_evidence_05_6a_final/full_run/results_efg.json
_evidence_05_6a_final/partial_A.json
_evidence_05_6a_final/run_abc.err.log
_evidence_05_6a_final/run_abc.out.log
_evidence_05_6a_final/run_d.err.log
_evidence_05_6a_final/run_d.out.log
_evidence_05_6a_final/run_efg.err.log
_evidence_05_6a_final/run_efg.out.log
_evidence_06_2_7/sample_report.docx
_evidence_06_2_7/sample_report.pdf
_evidence_06_2_7/sample_report.xlsx
_evidence_06_2_7/sha256.json
data/exports/002fde9b-31d5-41c6-9ee2-ced5b4d1a652.pdf
data/exports/026dc439-a1ee-4d2b-ad3b-6e58f9a87ae3.pdf
data/exports/03d885fe-fee4-4708-9dd5-b62ec10ce22e.pdf
data/exports/03ec24bd-eba5-47ed-b062-c7fdc18ec3c6.pdf
data/exports/05c84f0b-27fe-4058-afc4-c00269b8f9f3.pdf
data/exports/093c87d1-0a4f-4412-bf50-ca390fb87f3b.pdf
data/exports/0b0c33e5-559d-4020-b54c-8b2b0bcb591f.pdf
data/exports/0b20c9be-9927-4610-a28c-f9796bcaa07d.pdf
data/exports/0c860336-ab19-43fb-8c3d-afa739847d1a.pdf
data/exports/0c9fb33a-69f6-440d-9bb0-497c759ebd59.pdf
data/exports/0f70d1a5-93ea-40a4-ad76-c198347a1116.pdf
data/exports/10e4aed3-c3a6-4e61-b052-63db6ccc57ba.pdf
data/exports/119a9707-0131-4dea-9e34-5912b29f8584.pdf
data/exports/129d8156-6d7b-4ab6-9c5d-e0e30ce3d2f7.pdf
data/exports/12c4fcc7-4522-4a6b-b466-865718fb740d.pdf
data/exports/134788d0-43b8-4f06-8f9b-f9bcab00a9f5.pdf
data/exports/13da3867-efd5-4f7c-a6e9-a5296f523133.pdf
data/exports/183569ee-0f35-483a-b4af-e2653609678d.pdf
data/exports/195c19b0-ed24-49ef-b77c-e26188ae9f51.pdf
data/exports/1a97298f-6eef-4e59-8243-cfeaf9e6db16.pdf
data/exports/21dd8de8-0863-447b-8ff5-821feec4ad84.pdf
data/exports/26300489-ef35-4cae-8b4a-c8130e8f12b3.pdf
data/exports/2704dc3a-9863-4bda-8d53-bf68e83d7090.pdf
data/exports/2a1d991b-9bb3-4fb3-89ce-5119c7712e79.pdf
data/exports/2b97d3cc-6bc4-46e2-8ec3-def80720d273.pdf
data/exports/2f05171b-2219-422a-9cb1-06d7bda919af.pdf
data/exports/32fd91d3-db0f-4db1-b3f4-677391a16ca9.pdf
data/exports/340c2c8d-6465-4665-ad98-29c1bb4df141.pdf
data/exports/374cb74e-0d5c-48e0-a5d1-46e4a5420609.pdf
data/exports/37e81dd2-b4b9-4c2f-bdfc-7dff08a9eb53.pdf
data/exports/3c476ddc-1ecb-42ba-aabc-ad01477ac723.pdf
data/exports/41878581-e67b-4789-b24b-5a2fc504e3e1.pdf
data/exports/4192fce9-73fe-4cb2-9150-d8b3539c172b.pdf
data/exports/43e72d0e-2ea8-4689-bc51-ddf046021727.pdf
data/exports/445a3f2e-91d7-4b18-838b-629b7652aef4.pdf
data/exports/47a30a7c-b86a-4c79-bdab-4ef8aa36c565.pdf
data/exports/4ae25c84-b0b9-4f6b-80ef-32982b3e307e.pdf
data/exports/4f428cb6-8933-44f2-9f2d-0a7de231ad2b.pdf
data/exports/521ab758-4c02-41aa-8ebb-a035d0c95d9f.pdf
data/exports/53980e81-f86b-4633-88ad-5f4c24384af8.pdf
data/exports/566681eb-2c77-4319-b7c0-a9b256a96ad9.pdf
data/exports/575ec5cc-7993-4798-a0f3-cb07c4b063a0.pdf
data/exports/593c9b1a-1728-473e-8e89-08c8a878122b.pdf
data/exports/59c64ec4-ccd3-435a-8969-8e1d48172d67.pdf
data/exports/5a47d44b-9523-4b7f-9de6-3322b062268f.pdf
data/exports/5b6b7aca-32b6-4fb6-ae49-6a5e9cd907d4.pdf
data/exports/5e106503-a365-4306-b2b3-de4add96597e.pdf
data/exports/623d2f81-1d5a-4fae-a4f5-66aaed22ca87.pdf
data/exports/63b47aa2-9dea-403f-88ca-b7c85624caa1.pdf
data/exports/67f58043-be7d-4c72-b69d-4230ad624c7d.pdf
data/exports/69ce10c4-ce34-4378-8e64-821320b254cd.pdf
data/exports/6adbe997-6ee6-4e1f-b7b2-caf6d431a763.pdf
data/exports/6adca8ba-5dc8-4191-b88d-a42e1686fe46.pdf
data/exports/6bcec538-0f1b-41ad-9e66-7d232dfbcefc.pdf
data/exports/6d66046d-a7fd-4cf1-8e75-4a6d37ac15c3.pdf
data/exports/6def902a-fa27-4d9c-9817-82a9d51c6940.pdf
data/exports/6f891bd7-b1e3-4d96-9ffd-6ebe0856d2d5.pdf
data/exports/70758fa7-2965-469a-a6b6-2018f67ab795.pdf
data/exports/70e790c4-7190-4863-a09d-22d5e542f97d.pdf
data/exports/712257a0-e928-4bf4-9a82-fdb7e7ed29d7.pdf
data/exports/71bb5a97-ff47-44c9-b3d2-ec3aec14ff20.pdf
data/exports/75ebaf40-7459-41d8-beae-901d0b362aeb.pdf
data/exports/775cfbe3-641c-435d-9216-7ed891802498.pdf
data/exports/7850e61a-bf5a-43ff-bec9-56e858074be6.pdf
data/exports/7bd94d60-d103-48b6-9db7-fe6ddf0e9214.pdf
data/exports/7daa47b6-efda-4a38-8274-f74892187a27.pdf
data/exports/7e329f21-b86e-4ad6-948a-e545443daeb4.pdf
data/exports/7f1db348-9777-4c09-80c1-307fa867ac47.pdf
data/exports/8218e08b-3611-41c3-b084-7126a95de518.pdf
data/exports/8347929a-257f-4ecf-9588-5047a2209569.pdf
data/exports/8431f73b-b5f3-482f-8046-709683aabdb4.pdf
data/exports/8489990e-d10a-4300-97a4-7c09f90d4912.pdf
data/exports/85add5d0-50a2-45f2-9a77-3d41e59ff898.pdf
data/exports/87bf811e-34be-4ce6-bac0-a86693c574c8.pdf
data/exports/88a35518-bd15-435a-82e8-9487844c2e52.pdf
data/exports/8996e181-984a-451b-a4ab-1a6c96ab54d4.pdf
data/exports/8b7d95ac-7e44-4765-9b7b-f1abd0dcd5e6.pdf
data/exports/8d2ecff5-736c-4710-a308-cc7dd16c4209.pdf
data/exports/8e05396f-afe5-478c-9dc4-9c835e3bf9e2.pdf
data/exports/8f634c6f-3735-4d85-b9b0-dc2bccf46ac0.pdf
data/exports/908b5e0d-4443-43d9-8d35-c1d5b1f688d5.pdf
data/exports/95f30f10-de78-4c7b-bb12-b56e158ddaf3.pdf
data/exports/99000162-93c1-4abe-b20f-53371e2fabfd.pdf
data/exports/9982ed3a-9bcc-41ad-a00b-c5082d4b0f7f.pdf
data/exports/99f1a52f-fbd0-47e6-8333-c0088ca99eaa.pdf
data/exports/9a46ab8d-0878-418f-8c71-01306870ac84.pdf
data/exports/9a5ac948-b0f0-4ed8-b32b-90c0340267d3.pdf
data/exports/a05b82db-0e4f-4f3d-b285-146c6c8bcc79.pdf
data/exports/a2b69c65-000d-462d-9a94-bbfda5602c47.pdf
data/exports/a2e90c2b-7f2b-498c-be7a-eafb5597fe86.pdf
data/exports/a41ca988-08c2-4d24-a2cb-92e5291f7385.pdf
data/exports/a46bf3c9-5730-4265-8967-f672990b19e7.pdf
data/exports/a4fc55fb-8664-42a1-8f8d-53f4f29487ac.pdf
data/exports/a50cb104-09f3-459f-bab9-6a42c0ed8e07.pdf
data/exports/a6c65f7e-f5af-41b4-9002-c363236c05af.pdf
data/exports/a9cff384-d840-4dbe-8d25-006f63d6a6ef.pdf
data/exports/acd21bc6-3a6e-4876-a7ae-792017a493da.pdf
data/exports/ad77aae8-db6c-4cea-94df-af6efe2ce6bc.pdf
data/exports/aeae8945-4f16-4c11-b513-23790ea957ca.pdf
data/exports/af3b98f3-9e3a-43bb-9520-978d71636692.pdf
data/exports/b1856cd6-e188-4cc0-a864-449e4b3fe58a.pdf
data/exports/b1c7cb06-691f-4870-a958-a75150933e3b.pdf
data/exports/b2738423-8b1b-46b9-9569-9d7de228b5cf.pdf
data/exports/b5d41cda-56ba-46b8-970f-c33f3d846ea1.pdf
data/exports/b647a08d-21ac-4cc7-b5d0-980c82324b0d.pdf
data/exports/b67afe9b-5622-4b7e-a980-198b12c6030a.pdf
data/exports/b82b2e35-23a0-472d-8c08-f50f45df95a1.pdf
data/exports/b85f8628-ab6f-4294-8880-7bfb136271bd.pdf
data/exports/b8c4717d-cc11-4c6f-a07e-ad0ff6cbf398.pdf
data/exports/bab67a00-979a-483f-90b3-7f3d65d8f862.pdf
data/exports/bc7038f1-0ffe-4b11-ac75-4a61c42fce23.pdf
data/exports/beecd88f-d0a2-486d-997d-bd77e289e821.pdf
data/exports/c0d678a3-5623-410f-8e86-bccf576852f8.pdf
data/exports/c2b0e796-d027-4b06-b0b5-da1966ec3812.pdf
data/exports/c4eb651d-070e-4f3c-9da2-079616b7be03.pdf
data/exports/c545f43e-1226-4636-906c-3b074ea8e69d.pdf
data/exports/c574277d-9834-4dbd-9f7e-69daaa3e9f15.pdf
data/exports/c5ec321a-e83d-4312-998f-cf42dfef8e2c.pdf
data/exports/c6557482-c291-4e92-8391-304c88908040.pdf
data/exports/c8e54ac5-f8a3-4cae-98e0-cfc1718d2494.pdf
data/exports/c957f3f2-854c-42f0-9eca-3fef5542e94a.pdf
data/exports/ca0fbedf-82c6-4b34-99ce-54e84eea1787.pdf
data/exports/cabc90ab-b85f-474e-a022-6d905895c868.pdf
data/exports/cc4943b6-a288-4ccc-8718-963b98121013.pdf
data/exports/cd7ca4cb-8223-4750-b094-10f9d20cd1c4.pdf
data/exports/cef6a5d5-4f39-48b6-b4f9-482efdf5a676.pdf
data/exports/d02056d9-e88c-4ced-8a02-4cbfdac928ce.pdf
data/exports/d0fcb660-cca8-4117-be55-697f058de1ea.pdf
data/exports/d7b724aa-a3bd-450d-b77d-3f51c298e662.pdf
data/exports/d837e4ed-5f94-4a03-843d-a78d916b24e8.pdf
data/exports/d95034d7-8214-4dc6-942a-be753ed3fd52.pdf
data/exports/db841000-4b3d-44b3-a989-add4086205a8.pdf
data/exports/dfdaf202-bbb2-41b1-b71d-7f29913b68a9.pdf
data/exports/e082eea1-78b6-449a-a3c5-94496deb72b4.pdf
data/exports/e2039995-e794-44e2-8940-b29748375b96.pdf
data/exports/e2f15b51-23c8-42cb-b44c-79151af0fba9.pdf
data/exports/e3e4ef49-53a3-4bd8-ad09-109dc2961ca5.pdf
data/exports/e55b0581-fc1d-47bc-ae88-8a8daa9735c6.pdf
data/exports/e5775a0c-a0de-45b4-ae4c-f086b6c59e57.pdf
data/exports/e5d036f3-55c6-433e-99d6-ebea0d7c23e5.pdf
data/exports/e5f5d7e8-f7ab-4200-a1fa-076107cf5bc1.pdf
data/exports/e8246459-0e59-48c7-ac30-34a6a2db0226.pdf
data/exports/e943365e-91df-4c51-95fc-834dd706a83d.pdf
data/exports/eaef7710-1a3c-4d79-b270-2ad0db76cfcb.pdf
data/exports/eb8caccd-00ba-4f8f-a98f-ade087e113e4.pdf
data/exports/ebc3bd59-5f21-4be6-bbd3-cd2d7f56f82a.pdf
data/exports/eccc7ccd-0e39-4088-996a-ee076c32df66.pdf
data/exports/ed96abce-2bfe-4242-aabc-c0d1e30386e8.pdf
data/exports/eda6b310-e9b3-46e7-9923-f692de1f48c2.pdf
data/exports/edb2f5ac-4926-45e5-975e-03f39d39c94f.pdf
data/exports/ede78d6e-c80e-4fa4-8575-6baf9ae15e2d.pdf
data/exports/f0ddb925-bd2f-4ebe-8f92-5b094165e7e5.pdf
data/exports/f105bb24-fb93-47e4-a794-337a3485071e.pdf
data/exports/f2316ca5-b8be-425a-83b2-8cdebf7f9296.pdf
data/exports/f7521f42-d16c-4a42-84f4-4916120f5e66.pdf
data/exports/f813998b-ca71-4528-8800-c0ef7dcfa225.pdf
data/exports/f940c9bd-2a49-40df-8308-7acba2308a36.pdf
data/exports/fa52183a-ccbd-4eb4-af48-b377527a545e.pdf
data/exports/fb570e67-d33a-4c3f-9d91-7b3e44293eab.pdf
data/exports/fbeeb46d-e2e3-4426-bc8d-a0155aaf17c6.pdf
data/exports/ffb3c0dc-ff5d-4380-8df2-fd62b42537aa.pdf
docs/ACCEPTANCE_MATRIX.md
docs/CLI_BACKUP_RESTORE.md
docs/DATABASE_MIGRATIONS.md
docs/DEPLOYMENT.md
docs/DOCUMENTATION_INDEX.md
docs/IMPLEMENTATION_STATUS.md
docs/INSTALLATION.md
docs/MASTER_ROADMAP.md
docs/MILESTONE_7_PRODUCT_ROADMAP.md
docs/OPERATIONS_RUNBOOK.md
docs/RECOVERY.md
docs/REQUIREMENTS_TRACEABILITY.md
docs/SUPPORTED_ENVIRONMENTS.md
docs/UPGRADE.md
docs/USER_GUIDE_BACKUP_RESTORE.md
docs/architecture/AI-ISO27001_System_Architecture_Milestone_6.md
docs/architecture/AI_PIPELINE.md
docs/architecture/ARCHITECTURE.md
docs/architecture/ASSESSMENT_SNAPSHOT_EXPORT_ARCHITECTURE.md
docs/architecture/AUTOMATION_ENGINE_SPECIFICATION.md
docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md
docs/architecture/DATABASE.md
docs/architecture/DOCUMENT_CLASSIFICATION.md
docs/architecture/MILESTONE_7_AI_PIPELINE.md
docs/architecture/MILESTONE_7_DATA_AND_TRACEABILITY_MODEL.md
docs/architecture/MILESTONE_7_TARGET_ARCHITECTURE.md
docs/architecture/PASSAGE_EVIDENCE_SNAPSHOT_PROVENANCE_DESIGN.md
docs/architecture/PASSAGE_EVIDENCE_TRACEABILITY.md
docs/architecture/PASSAGE_RETRIEVAL.md
docs/architecture/PHASE1_SPECIFICATION.md
docs/architecture/PHASE2_SPECIFICATION.md
docs/architecture/PHASE3_SPECIFICATION.md
docs/architecture/PHASE6_OVERVIEW.md
docs/architecture/PHASE6_OVERVIEW_R2_VALIDATION_REPORT.md
docs/architecture/SECURITY.md
docs/architecture/TASK_6.6.2_EXTERNAL_INPUT_DESIGN.md
docs/architecture/TASK_6.6.2_R1_CORRECTION_REPORT.md
docs/architecture/TASK_7_2_IMPLEMENTATION_PLAN.md
docs/architecture/TESTING.md
docs/architecture/WORKSPACE_JOURNEY_ARCHITECTURE.md
docs/architecture/WORKSPACE_JOURNEY_CONTRACTS.md
docs/architecture/decisions/0001-python-native-automation-core.md
docs/architecture/decisions/0002-core-service-layer-separation.md
docs/architecture/decisions/0003-rbac-outside-generic-core.md
docs/architecture/decisions/0004-sequential-execution.md
docs/architecture/decisions/0005-persistence-observer.md
docs/architecture/decisions/0006-executor-per-run.md
docs/architecture/decisions/0007-transactional-persistence-observer.md
docs/architecture/decisions/0008-observer-error-isolation.md
docs/architecture/decisions/0009-recovery-without-reexecution.md
docs/architecture/decisions/README.md
docs/deployment/BACKUP_RESTORE_POLICY.md
docs/deployment/CONFIGURATION.md
docs/deployment/OPERATIONAL_DIAGNOSTICS.md
docs/guides/AUTOMATION_CENTER_GUIDE.md
docs/guides/WORKFLOW_EXECUTION.md
docs/guides/WORKFLOW_HISTORY_AND_RECOVERY.md
docs/operations/BACKUP_RESTORE_RUNBOOK.md
docs/reports/MILESTONE_7_7_ACCEPTANCE_SIGN_OFF.md
docs/reports/TASK_6.2.1_SEMANTIC_ANALYSIS_ENGINE_REPORT.md
docs/reports/TASK_6.2.2_FINDINGS_EVIDENCE_ENGINE_REPORT.md
docs/reports/TASK_6.2.3_HUMAN_REVIEW_REPORT.md
docs/reports/TASK_6.2.4_DOCUMENT_PROVENANCE_REPORT.md
docs/reports/TASK_6.2.5_ASSESSMENT_REPORT_ENGINE_REPORT.md
docs/reports/TASK_6.2.6_ASSESSMENT_REPORT_EXPORT_ENGINE_REPORT.md
docs/reports/TASK_6.2.7_END_TO_END_ASSESSMENT_PIPELINE_VALIDATION_REPORT.md
docs/reports/TASK_6.3.1_RISK_ASSESSMENT_TREATMENT_ENGINE_REPORT.md
docs/reports/TASK_6.3.2_RISK_TREATMENT_MONITORING_REPORT.md
docs/reports/TASK_6.3.3_TEST_INFRASTRUCTURE_STABILIZATION_REPORT.md
docs/reports/TASK_6.3.4_PRODUCT_UI_BROWSER_E2E_EXPORT_REPORT.md
docs/reports/TASK_6_3_8_STAGE_3_FINAL_E2E_VERIFICATION_AND_CLOSURE.md
docs/reports/TASK_6_4_1_STAGE_1_CONFIGURATION_RECONCILIATION.md
docs/reports/TASK_6_4_1_STAGE_2_CONFIGURATION_SAFETY_VALIDATION.md
docs/reports/TASK_6_4_1_STAGE_3_RUNTIME_CONFIGURATION_STARTUP_VERIFICATION.md
docs/reports/TASK_6_4_1_STAGE_4_FINAL_CONFIGURATION_CLOSURE.md
docs/reports/TASK_6_4_2_STAGE_0_OPERATIONAL_DIAGNOSTICS_OBSERVABILITY_DISCOVERY.md
docs/reports/TASK_6_4_2_STAGE_1_OPERATIONAL_LOGGING_BASELINE.md
docs/reports/TASK_6_4_2_STAGE_2_END_TO_END_CORRELATION.md
docs/reports/TASK_6_4_2_STAGE_3_OPERATIONAL_DIAGNOSTICS.md
docs/reports/TASK_6_4_2_STAGE_4_FINAL_VERIFICATION_AND_CLOSURE.md
docs/reports/TASK_6_4_3_STAGE_0_BACKUP_RESTORE_RECOVERY_DISCOVERY.md
docs/reports/TASK_6_4_3_STAGE_1_BACKUP_RESTORE_DESIGN.md
docs/reports/TASK_6_4_3_STAGE_2_1_ATOMIC_PUBLICATION_HARDENING.md
docs/reports/TASK_6_4_3_STAGE_2_2_ATOMIC_PUBLICATION_HARDENING.md
docs/reports/TASK_6_4_3_STAGE_2_SQLITE_DATABASE_BACKUP.md
docs/reports/TASK_6_4_3_STAGE_3_1_BACKUP_SET_HARDENING.md
docs/reports/TASK_6_4_3_STAGE_3_COMPLETE_BACKUP_SET.md
docs/reports/TASK_6_4_3_STAGE_4_1_RESTORE_STAGING.md
docs/reports/TASK_6_4_3_STAGE_4_2_1_JOURNAL_ROLLBACK_RELIABILITY.md
docs/reports/TASK_6_4_3_STAGE_4_2_2_FAIL_CLOSED_RENAME_INTENT.md
docs/reports/TASK_6_4_3_STAGE_4_2_CONTROLLED_ACTIVATION.md
docs/reports/TASK_6_4_3_STAGE_4_2_HARDENING.md
docs/reports/TASK_6_4_3_STAGE_5_1_ADMIN_BACKUP_RESTORE_CLI.md
docs/reports/TASK_6_4_3_STAGE_5_2_BACKUP_RESTORE_WEB_WORKSPACE.md
docs/reports/TASK_6_4_3_STAGE_5_3_BACKUP_RESTORE_OPERATIONAL_READINESS.md
docs/reports/TASK_6_4_4_DATA_INTEGRITY_LIFECYCLE.md
docs/reports/TASK_6_4_5_SECURITY_HARDENING_ACCESS_REVIEW.md
docs/reports/TASK_6_4_6_DEPLOYMENT_UPGRADE_READINESS.md
docs/reports/TASK_6_4_7_OPERATIONAL_RUNBOOKS_ACCEPTANCE.md
docs/reports/TASK_7_0_0_ARCHITECTURE_ROADMAP.md
docs/reports/TASK_7_1_2_DOCUMENT_CLASSIFICATION_RETRIEVAL.md
docs/reports/TASK_7_2_1_7_2_2_PASSAGE_EVIDENCE_SNAPSHOT_PROVENANCE.md
docs/reports/TASK_7_2_1_EVIDENCE_TO_CONTROL_TRACEABILITY.md
docs/reports/TASK_7_2_2_D_DISCOVERY_REPORT.md
docs/reports/TASK_7_3_1_COMPLIANCE_ASSESSMENT_ENGINE.md
docs/reports/TASK_7_3_2_ASSESSMENT_DECISION_LOGIC.md
docs/reports/TASK_7_3_3_CRITERION_PROVENANCE_AND_COVERAGE.md
docs/reports/TASK_7_4_1_SOA_LIFECYCLE.md
docs/reports/TASK_7_6_1_1_PRE_IMPLEMENTATION_ANALYSIS.md
docs/reports/TASK_7_6_1_2_APPENDICES/A1_src_iso_assistant_services_asset_inventory_service.py
docs/reports/TASK_7_6_1_2_APPENDICES/A2_src_iso_assistant_db_models.py
docs/reports/TASK_7_6_1_2_APPENDICES/A3_ui_asset_inventory.py
docs/reports/TASK_7_6_1_2_APPENDICES/T1_tests_integration_services_test_asset_transaction_integrity.py
docs/reports/TASK_7_6_1_2_APPENDICES/T2_tests_unit_reports_test_report_snapshot_7_6_1.py
docs/reports/TASK_7_6_1_2_COMPLETION_REPORT.md
docs/reports/TASK_7_6_1_2_PRE_IMPLEMENTATION_ANALYSIS.md
docs/reports/TASK_7_6_2_1_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_1_IMPLEMENTATION_PLAN.md
docs/reports/TASK_7_6_2_1_WORKSPACE_DISCOVERY_REPORT.md
docs/reports/TASK_7_6_2_2_A_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_2_A_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_6_2_2_B_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_2_B_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_6_2_2_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_2_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_6_2_3_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_3_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_6_2_4_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_4_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_6_2_5_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_5_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES.zip
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A10_ui_auth.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A1_src_iso_assistant_asset___init__.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A2_src_iso_assistant_asset_contracts.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A3_src_iso_assistant_services_asset_inventory_service.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A4_ui_asset_inventory.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A5_src_iso_assistant_constants.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A6_src_iso_assistant_db_models.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A7_src_iso_assistant_reports_contracts.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A8_src_iso_assistant_reports_export_renderers.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A9_src_iso_assistant_services_assessment_report_service.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/M1_src_iso_assistant_db_migrations.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T1_tests_integration_services_test_asset_inventory_service.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T2_tests_integration_services_test_asset_remediation_service.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T3_tests_unit_reports_test_report_snapshot_7_6_1.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T4_tests_unit_test_migrations.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T5_tests_unit_test_migration_and_safety.py
docs/reports/TASK_7_6_CONSOLIDATED_AUDIT_REPORT.md
docs/reports/TASK_7_7_1_COMPLETION_REPORT.md
docs/reports/TASK_7_7_1_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_7_2_COMPLETION_REPORT.md
docs/reports/TASK_7_7_3_AUDIT_REPORT.md
docs/reports/TASK_7_7_4/APPENDICES/git_verification.md
docs/reports/TASK_7_7_4/APPENDICES/session_state_inventory.md
docs/reports/TASK_7_7_4/AUDIT/TASK_7_7_2_COMPLETION_REPORT.md
docs/reports/TASK_7_7_4/AUDIT/TASK_7_7_3_AUDIT_REPORT.md
docs/reports/TASK_7_7_4/SOURCE_CODE/project_service.py
docs/reports/TASK_7_7_4/SOURCE_CODE/ui_auth.py
docs/reports/TASK_7_7_4/SOURCE_CODE/ui_navigation.py
docs/reports/TASK_7_7_4/TASK_7_7_4_COMPLETION_REPORT.md
docs/reports/TASK_7_7_4/TESTS/test_navigation_targets.py
docs/reports/TASK_7_7_4/TESTS/test_project_service.py
docs/reports/TASK_7_7_4/TEST_RESULTS/test_run.md
docs/reports/TASK_7_7_4_COMPLETION_REPORT.md
docs/reports/TASK_7_7_4_SOURCE_CODE_AND_AUDIT_PACKAGE.md
docs/reports/TASK_7_7_5_FINAL_ACCEPTANCE_AUDIT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/APPENDICES/DOCUMENT_SOURCE_INDEX.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/APPENDICES/GIT_WORKING_TREE_VERIFICATION.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/APPENDICES/SOURCE_AND_TEST_INVENTORY.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/AUDIT_PACKAGE_COMPLETENESS.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/D1_D4_FINAL_RECONCILIATION.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/D2_B_RESIDUAL_RISK.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/D3_B_RESIDUAL_RISK.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/ENVIRONMENT_LIMITATIONS.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/H_FINAL_EVIDENCE_CLASSIFICATION.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/MASTER_ACCEPTANCE_MATRIX.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/TEST_EVIDENCE_RECONCILIATION.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_B_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_C_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_D_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_E_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_F_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_G_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_H_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_I_COMPLETION_REPORT.md
docs/reports/milestone_7_8/MILESTONE_7_8_ARCHITECTURE_PLAN.md
docs/reports/milestone_7_8/MILESTONE_7_8_RISK_REGISTER.md
docs/reports/milestone_7_8/MILESTONE_7_8_TASK_ROADMAP.md
docs/reports/milestone_7_8/MILESTONE_7_8_VERIFICATION_STRATEGY.md
docs/reports/milestone_7_8/MILESTONE_7_8_WORKSTREAMS.md
docs/reports/milestone_7_8/TASK_7_8_0_COMPLETION_REPORT.md
docs/reports/milestone_7_8/TASK_7_8_1_ARCHITECTURE_DECISIONS.md
docs/reports/milestone_7_8/TASK_7_8_1_AUDIT_EVIDENCE.md
docs/reports/milestone_7_8/TASK_7_8_1_COMPLETION_REPORT.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_ARCHITECTURE_DECISIONS.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_COMPLETION_REPORT.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_MIGRATION_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_MIGRATION_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_REPORT.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_SOURCE_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_TEST_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_VERIFICATION_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_SOURCE_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_TEST_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_VERIFICATION_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_2_AUDIT_BUNDLE_REPORT.md
docs/reports/milestone_7_8/TASK_7_8_2_COMPLETE_AUDIT_BUNDLE.md
docs/reports/milestone_7_8/TASK_7_8_2_COMPLETION_REPORT.md
docs/reports/milestone_7_8/TASK_7_8_2_SOURCE_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_2_TEST_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_2_VERIFICATION_APPENDIX.md
docs/reports/milestone_7_8/audit_appendices/A10_test_workflow_persistence.py
docs/reports/milestone_7_8/audit_appendices/A11_test_workflow_recovery_service.py
docs/reports/milestone_7_8/audit_appendices/A12_test_diagnostics_service.py
docs/reports/milestone_7_8/audit_appendices/A13_test_automation_service.py
docs/reports/milestone_7_8/audit_appendices/A14_test_iso_document_processing_workflow.py
docs/reports/milestone_7_8/audit_appendices/A15_test_database_backup_service.py
docs/reports/milestone_7_8/audit_appendices/A1_db_models.py
docs/reports/milestone_7_8/audit_appendices/A2_db_migrations.py
docs/reports/milestone_7_8/audit_appendices/A3_project_service.py
docs/reports/milestone_7_8/audit_appendices/A4_test_project_integrity.py
docs/reports/milestone_7_8/audit_appendices/A5_test_project_service.py
docs/reports/milestone_7_8/audit_appendices/A6_test_automation_center_service.py
docs/reports/milestone_7_8/audit_appendices/A7_test_document_intelligence_service.py
docs/reports/milestone_7_8/audit_appendices/A8_test_passage_evidence_service.py
docs/reports/milestone_7_8/audit_appendices/A9_test_workflow_history_and_concurrency.py
docs/reports/milestone_7_8/audit_appendices/B1_git_status.txt
docs/reports/milestone_7_8/audit_appendices/B2_git_diffstat.txt
docs/reports/milestone_7_8/audit_appendices/C1_targeted_tests.txt
docs/reports/milestone_7_8/audit_appendices/C2_full_regression.txt
docs/reports/milestone_7_8/audit_appendices/C3_env_failures.txt
docs/reports/milestone_7_8/audit_appendices/D1_inspection.txt
docs/reports/milestone_7_8/audit_appendices/D2_classification.txt
docs/reports/milestone_7_8/r1_appendices/B1_git_status.txt
docs/reports/milestone_7_8/r1_appendices/B2_git_diffstat.txt
docs/reports/milestone_7_8/r1_appendices/C1_targeted.txt
docs/reports/milestone_7_8/r1_appendices/C2_full.txt
docs/reports/milestone_7_8/r1_appendices/D1_migration_index.txt
docs/reports/milestone_7_8/r1_appendices/D2_classification.txt
docs/reports/milestone_7_8/r1_appendices/D3_baseline.txt
docs/reports/milestone_7_8/r1_appendices/R1_A1_project_service.py
docs/reports/milestone_7_8/r1_appendices/R1_A2_db_migrations.py
docs/reports/milestone_7_8/r1_appendices/R1_A3_test_project_service.py
docs/reports/milestone_7_8/r1_appendices/R1_A4_test_project_integrity.py
docs/reports/milestone_7_8/r1_appendices/R1_A5_verification_strategy.md
docs/reports/milestone_7_8/r1_appendices/R1_A6_r1_architecture_decisions.md
docs/reports/milestone_7_8/r1_appendices/R1_A7_r1_completion_report.md
docs/reports/milestone_7_8/reconciliation_appendices/REC_A1_db_models.py
docs/reports/milestone_7_8/reconciliation_appendices/REC_A2_db_migrations.py
docs/reports/milestone_7_8/reconciliation_appendices/REC_A3_project_service.py
docs/reports/milestone_7_8/reconciliation_appendices/REC_A4_test_project_service.py
docs/reports/milestone_7_8/reconciliation_appendices/REC_A5_test_project_integrity.py
docs/reports/milestone_7_8/reconciliation_appendices/REC_B1_git_status_before.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_B2_git_status_after.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_B3_git_status_final.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_C1_targeted_rerun.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_D1_archive_inventory.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_D2_archive_hashes.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_D3_migration_index.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_D4_classification.txt
docs/reports/milestone_7_8/task_7_8_2_appendices/A1_ui_runtime.py
docs/reports/milestone_7_8/task_7_8_2_appendices/A2_ui_context.py
docs/reports/milestone_7_8/task_7_8_2_appendices/A3_ui_auth.py
docs/reports/milestone_7_8/task_7_8_2_appendices/A4_test_runtime.py
docs/reports/milestone_7_8/task_7_8_2_appendices/A5_test_context.py
docs/reports/milestone_7_8/task_7_8_2_appendices/B1_git_status_final.txt
docs/reports/milestone_7_8/task_7_8_2_appendices/B2_git_diffstat.txt
docs/reports/milestone_7_8/task_7_8_2_appendices/C1_full_regression.txt
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_COMPLETE_AUDIT_BUNDLE.md
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_COMPLETION_REPORT.md
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_GIT_PRESERVATION.md
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_SOURCE_APPENDIX.md
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_TEST_APPENDIX.md
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_VERIFICATION_APPENDIX.md
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A1_ui_runtime.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A2_ui_context.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A3_ui_auth.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A4_ui_navigation.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A5_test_runtime.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A6_test_context.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A7_test_navigation_targets.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/C1_targeted.txt
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/C2_full_regression.txt
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/C3_failure_details.txt
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/C4_collect_only.txt
docs/reports/milestone_7_8/task_7_8_2_r1/baseline_git_diffstat.txt
docs/reports/milestone_7_8/task_7_8_2_r1/baseline_git_name_status.txt
docs/reports/milestone_7_8/task_7_8_2_r1/baseline_git_status_short.txt
docs/reports/milestone_7_8/task_7_8_2_r1/baseline_untracked.txt
docs/reports/milestone_7_8/task_7_8_2_r1/final_git_diffstat.txt
docs/reports/milestone_7_8/task_7_8_2_r1/final_git_name_status.txt
docs/reports/milestone_7_8/task_7_8_2_r1/final_git_status_short.txt
docs/reports/milestone_7_8/task_7_8_2_r1/final_untracked.txt
docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_COMPLETION_REPORT.md
docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_SOURCE_APPENDIX.md
docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_TEST_APPENDIX.md
docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_VERIFICATION_APPENDIX.md
docs/reports/milestone_7_8/task_7_8_3/appendices/A1_test_context_isolation.py
docs/reports/milestone_7_8/task_7_8_3/appendices/A2_test_project_switch_isolation_apptest.py
docs/reports/milestone_7_8/task_7_8_3/appendices/C1_full_regression.txt
docs/reports/milestone_7_8/task_7_8_3/appendices/C2_targeted.txt
docs/reports/milestone_7_8/task_7_8_3/appendices/C3_apptest.txt
docs/reports/milestone_7_8/task_7_8_3/final_git_diffstat.txt
docs/reports/milestone_7_8/task_7_8_3/final_git_status_short.txt
docs/reports/milestone_7_8/task_7_8_3_r1/C1_git_status_short.txt
docs/reports/milestone_7_8/task_7_8_3_r1/C2_git_diffstat.txt
docs/reports/milestone_7_8/task_7_8_3_r1/C3_git_name_status.txt
docs/reports/milestone_7_8/task_7_8_3_r1/C4_untracked.txt
docs/reports/milestone_7_8/task_7_8_3_r1/TASK_7_8_3_R1_RECONCILIATION_REPORT.md
docs/reports/milestone_7_8/task_7_8_3_r1/TASK_7_8_3_R1_SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/A1_collect_only.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/A2_new_tests_collect.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B1_TASK_7_8_2_R1_full_regression.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B2_TASK_7_8_2_R1_failure_details.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B3_TASK_7_8_2_R1_collect_only.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B4_TASK_7_8_3_full_regression.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B5_TASK_7_8_3_targeted.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B6_TASK_7_8_3_apptest.txt
docs/reports/milestone_7_8/task_7_8_3_r2/SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_3_r2/TASK_7_8_3_R2_COMPLETION_REPORT.md
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A1_COLLECTED_NODE_IDS.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A2_FULL_REGRESSION_NODE_IDS.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A3_NODE_ID_COMPARISON.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A4_DISCREPANCY_ANALYSIS.md
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A5_RAW_EVIDENCE_REFERENCES.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B1_git_status_before.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B2_git_diffstat_before.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B3_untracked_before.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B5_git_status_after.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B6_git_diffstat_after.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B7_untracked_after.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/C1_collect_verbose.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/C2_module_level_skips.txt
docs/reports/milestone_7_8/task_7_8_4/SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_4/TASK_7_8_4_ARCHITECTURE.md
docs/reports/milestone_7_8/task_7_8_4/TASK_7_8_4_COMPLETE_AUDIT_BUNDLE.md
docs/reports/milestone_7_8/task_7_8_4/TASK_7_8_4_COMPLETION_REPORT.md
docs/reports/milestone_7_8/task_7_8_4/appendices/B1_git_status_before.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/B2_git_status_after.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/B3_git_diffstat_after.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/B4_git_name_status_after.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/B5_untracked_after.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/C1_targeted_tests.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/C2_git_diff_check.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/C3_ruff_attempt.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/C4_actual_evaluation.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/S1_verification___init__.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S2_verification_status.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S3_verification_commands.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S4_verification_catalog.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S5_verification_capabilities.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S6_verification_result.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S7_verification_classifier.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S8_verification_evaluator.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S9_verification_regression.py
docs/reports/milestone_7_8/task_7_8_4/appendices/T1_test_catalog.py
docs/reports/milestone_7_8/task_7_8_4/appendices/T2_test_capabilities.py
docs/reports/milestone_7_8/task_7_8_4/appendices/T3_test_result.py
docs/reports/milestone_7_8/task_7_8_4/appendices/T4_test_classifier.py
docs/reports/milestone_7_8/task_7_8_4/appendices/T5_test_evaluator.py
docs/reports/milestone_7_8/task_7_8_4/appendices/T6_test_regression.py
docs/reports/milestone_7_8/task_7_8_4_r1/SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_4_r1/TASK_7_8_4_R1_ARCHITECTURE.md
docs/reports/milestone_7_8/task_7_8_4_r1/TASK_7_8_4_R1_AUDIT_SUPPLEMENT.md
docs/reports/milestone_7_8/task_7_8_4_r1/TASK_7_8_4_R1_COMPLETE_AUDIT_BUNDLE.md
docs/reports/milestone_7_8/task_7_8_4_r1/TASK_7_8_4_R1_COMPLETION_REPORT.md
docs/reports/milestone_7_8/task_7_8_4_r1/TASK_7_8_4_R1_COMPONENT_REVIEW.md
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B1_git_status_before.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B2_git_status_after.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B3_git_diffstat_after.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B4_git_name_status_after.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B5_untracked_after.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/C1_targeted_tests.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/C2_git_diff_check.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/C3_ruff_attempt.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/C4_actual_evaluation.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S1_verification___init__.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S2_verification_status.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S3_verification_commands.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S4_verification_catalog.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S5_verification_capabilities.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S6_verification_result.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S7_verification_classifier.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S8_verification_evaluator.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S9_verification_regression.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T1_test_catalog.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T2_test_capabilities.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T3_test_result.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T4_test_classifier.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T5_test_evaluator.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T6_test_regression.py
docs/reports/milestone_7_8/task_7_8_4_r2/SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_4_r2/SOURCE_APPENDIX_01.md
docs/reports/milestone_7_8/task_7_8_4_r2/SOURCE_CODE_FOR_INDEPENDENT_AUDIT.md
docs/reports/milestone_7_8/task_7_8_4_r2/SOURCE_COLLECTION_COMPLETION_REPORT.md
docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_ARCHITECTURE_DELTA.md
docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_COMPLETE_AUDIT_BUNDLE.md
docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_COMPLETION_REPORT.md
docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_FINDINGS_REGISTER.md
docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_GIT_STATE.md
docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_SOURCE_INVENTORY.md
docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_TEST_EVIDENCE.md
docs/reports/milestone_7_8/task_7_8_4_r2/TEST_APPENDIX_01.md
docs/reports/milestone_7_8/task_7_8_4_r3/SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_4_r3/SOURCE_APPENDIX_01.md
docs/reports/milestone_7_8/task_7_8_4_r3/T2_unit.log
docs/reports/milestone_7_8/task_7_8_4_r3/T3_integration.log
docs/reports/milestone_7_8/task_7_8_4_r3/T4_full.log
docs/reports/milestone_7_8/task_7_8_4_r3/T5_diffcheck.log
docs/reports/milestone_7_8/task_7_8_4_r3/T6_ruff.log
docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_ARCHITECTURE_DELTA.md
docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_COMPLETE_AUDIT_BUNDLE.md
docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_COMPLETION_REPORT.md
docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_FINDINGS_REGISTER.md
docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_GIT_STATE.md
docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_SOURCE_INVENTORY.md
docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_TEST_EVIDENCE.md
docs/reports/milestone_7_8/task_7_8_4_r3/TEST_APPENDIX_01.md
docs/reports/milestone_7_8/task_7_8_4_r4/E2_evaluator.json
docs/reports/milestone_7_8/task_7_8_4_r4/F1_targeted.log
docs/reports/milestone_7_8/task_7_8_4_r4/F2_full.log
docs/reports/milestone_7_8/task_7_8_4_r4/F2_integration.log
docs/reports/milestone_7_8/task_7_8_4_r4/F2_unit.log
docs/reports/milestone_7_8/task_7_8_4_r4/F3_diffcheck.log
docs/reports/milestone_7_8/task_7_8_4_r4/F3_ruff.log
docs/reports/milestone_7_8/task_7_8_4_r4/SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_COMMAND_LOG.md
docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_COMPLETE_AUDIT_BUNDLE.md
docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_COMPLETION_REPORT.md
docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_ENVIRONMENT_LIMITATIONS.md
docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_FINDINGS_REGISTER.md
docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_GATE_ASSESSMENT.md
docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_GIT_STATE.md
docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_REGRESSION_RECONCILIATION.md
docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_SOURCE_CODE_APPENDIX.md
docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_SOURCE_MANIFEST.md
docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_TEST_EVIDENCE.md
docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T1_targeted.log
docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_full.log
docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_integration.log
docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_unit.log
docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T3_diffcheck.log
docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T3_ruff.log
docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_COMPLETE_BUNDLE.md
docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_DIFFS.md
docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_GIT_STATE.md
docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_REPORT.md
docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_TESTS.md
docs/reports/milestone_7_8/task_7_8_4_r5/BUNDLE_SHA256.txt
docs/reports/milestone_7_8/task_7_8_4_r5/T1_targeted.log
docs/reports/milestone_7_8/task_7_8_4_r5/T2_unit.log
docs/reports/milestone_7_8/task_7_8_4_r5/T3_integration.log
docs/reports/milestone_7_8/task_7_8_4_r5/T4_full.log
docs/reports/milestone_7_8/task_7_8_4_r5/T5_diffcheck.log
docs/reports/milestone_7_8/task_7_8_4_r5/T6_ruff.log
docs/reports/milestone_7_8/task_7_8_4_r5/T7_manifest_check.txt
docs/reports/milestone_7_8/task_7_8_4_r5/T7_result.txt
docs/reports/milestone_7_8/task_7_8_4_r5/T7_verify_package.py
docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_COMPLETE_BUNDLE.md
docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_DIFFS.md
docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_GIT_STATE.md
docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_REPORT.md
docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_TESTS.md
docs/reports/milestone_7_8/task_7_8_4_r6/BUNDLE_SHA256.txt
docs/reports/milestone_7_8/task_7_8_4_r6/T1_targeted.log
docs/reports/milestone_7_8/task_7_8_4_r6/T2_capabilities.log
docs/reports/milestone_7_8/task_7_8_4_r6/T3_unit.log
docs/reports/milestone_7_8/task_7_8_4_r6/T4_integration.log
docs/reports/milestone_7_8/task_7_8_4_r6/T5_full.log
docs/reports/milestone_7_8/task_7_8_4_r6/T6_diffcheck.log
docs/reports/milestone_7_8/task_7_8_4_r6/T7_r5.log
docs/reports/milestone_7_8/task_7_8_4_r6/T7_result.txt
docs/reports/milestone_7_8/task_7_8_4_r6/T7_verify_package_r6.py
docs/reports/milestone_7_8/task_7_8_4_r6/T8_negative.log
docs/reports/milestone_7_8/task_7_8_4_r6/T9_ruff.log
docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_COMPLETE_BUNDLE.md
docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_GIT_STATE.md
docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_REMEDIATION_DIFFS.md
docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_REMEDIATION_REPORT.md
docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_REMEDIATION_TESTS.md
docs/reports/task_05_6b_evidence_ui_root_cause_report.md
docs/reports/task_05_6b_stabilization_report.md
docs/reports/task_6_3_3/01_python_version.txt
docs/reports/task_6_3_3/02_pytest_version.txt
docs/reports/task_6_3_3/03_pip_list.txt
docs/reports/task_6_3_3/04_collect_exit.txt
docs/reports/task_6_3_3/04_collect_only.txt
docs/reports/task_6_3_3/05_full_exit.txt
docs/reports/task_6_3_3/05_full_run.txt
docs/reports/task_6_3_3/06_failed_tests.txt
docs/reports/task_6_3_3/07_test_files.txt
docs/reports/task_6_3_3/08_test_counts_by_file.txt
docs/reports/task_6_3_3/09_targeted_after_fixes.txt
docs/reports/task_6_3_3/09_targeted_exit.txt
docs/reports/task_6_3_3/10_targeted_after_fixes_2.txt
docs/reports/task_6_3_3/10_targeted_exit.txt
docs/reports/task_6_3_3/11_iso_exit.txt
docs/reports/task_6_3_3/11_iso_workflow.txt
docs/reports/task_6_3_3/12_iso_exit.txt
docs/reports/task_6_3_3/12_iso_workflow_2.txt
docs/reports/task_6_3_3/13_ruff_after_fixes.txt
docs/reports/task_6_3_3/13_ruff_exit.txt
docs/reports/task_6_3_3/14_full_after_fixes.txt
docs/reports/task_6_3_3/14_full_exit.txt
docs/reports/task_6_3_3/15_isolation_forward.txt
docs/reports/task_6_3_3/15_isolation_forward_exit.txt
docs/reports/task_6_3_3/16_isolation_reverse.txt
docs/reports/task_6_3_3/16_isolation_reverse_exit.txt
docs/reports/task_6_3_3/17_isolation_individual.txt
docs/reports/task_6_3_3/17_isolation_individual_exit.txt
docs/reports/task_6_3_3/18_isolation_repeat.txt
docs/reports/task_6_3_3/18_isolation_repeat_exit.txt
docs/reports/task_6_3_3/19_git_status.txt
docs/reports/task_6_3_3/20_gate1_exit.txt
docs/reports/task_6_3_3/20_gate1_unit.txt
docs/reports/task_6_3_3/21_gate2_exit.txt
docs/reports/task_6_3_3/21_gate2_services.txt
docs/reports/task_6_3_3/22_gate3_analysis_automation.txt
docs/reports/task_6_3_3/22_gate3_exit.txt
docs/reports/task_6_3_3/23_gate4_exit.txt
docs/reports/task_6_3_3/23_gate4_reports_risk.txt
docs/reports/task_6_3_3/24_gate5_e2e.txt
docs/reports/task_6_3_3/24_gate5_exit.txt
docs/reports/task_6_3_3/25_full_skip_exit.txt
docs/reports/task_6_3_3/25_full_with_skip_reasons.txt
docs/reports/task_6_3_3/26_failures_by_file.txt
docs/reports/task_6_3_3/27_coverage_exit.txt
docs/reports/task_6_3_3/27_full_coverage.txt
docs/reports/task_6_3_3/28_failure_classification.csv
docs/reports/task_6_3_3/29_ui_rbac.txt
docs/reports/task_6_3_3/29_ui_rbac_exit.txt
docs/reports/task_6_3_3/30_browser_exit.txt
docs/reports/task_6_3_3/30_browser_smoke.txt
docs/reports/task_6_3_3/31_e2e_ui_browser.txt
docs/reports/task_6_3_3/31_e2e_ui_browser_exit.txt
docs/reports/task_6_3_3/32_risk_journey.txt
docs/reports/task_6_3_3/32_risk_journey_exit.txt
docs/reports/task_6_3_3/33_full_after_6_3_4.txt
docs/reports/task_6_3_3/33_full_exit.txt
docs/reports/task_6_3_3/34_gate5_e2e_ui.txt
docs/reports/task_6_3_3/34_gate5_exit.txt
docs/reports/task_6_3_3/35_git_status_6_3_5_baseline.txt
docs/reports/task_6_3_3/36_browser_smoke_baseline_6_3_5.txt
docs/reports/task_6_3_3/36_browser_smoke_exit.txt
docs/reports/task_6_3_5/TASK_6_3_5_BROWSER_USER_JOURNEYS_RBAC_VISUAL_QA_REPORT.md
docs/reports/task_6_3_5/screenshots/01_dashboard.png
docs/reports/task_6_3_5/screenshots/02_evidence_upload.png
docs/reports/task_6_3_5/screenshots/03_workflow_success.png
docs/reports/task_6_3_5/screenshots/04_run_detail.png
docs/reports/task_6_3_5/screenshots/05_finding_review.png
docs/reports/task_6_3_5/screenshots/06_report_detail.png
docs/reports/task_6_3_5/screenshots/07_report_exports.png
docs/reports/task_6_3_5/screenshots/08_risk_created.png
docs/reports/task_6_3_5/screenshots/09_risk_accepted.png
docs/reports/task_6_3_5/screenshots/10_invalid_login.png
docs/reports/task_6_3_5/screenshots/11_auditor_no_upload.png
docs/reports/task_6_3_5/screenshots/12_auditor_risk_denied.png
docs/reports/task_6_3_5/screenshots/13_invalid_workflow_input.png
docs/reports/task_6_3_5/screenshots/20_persisted_document_selected.png
docs/reports/task_6_3_5/screenshots/21_persisted_document_success.png
docs/reports/task_6_3_5/screenshots/22_persisted_document_run_detail.png
docs/reports/task_6_3_5/screenshots/23_persisted_document_finding.png
docs/reports/task_6_3_5/screenshots/24_persisted_document_report.png
docs/reports/task_6_3_5/screenshots/30_document_workspace.png
docs/reports/task_6_3_5/screenshots/31_workspace_to_finding.png
docs/reports/task_6_3_5/screenshots/32_workspace_to_report.png
docs/reports/task_6_3_5/screenshots/33_workspace_to_run.png
docs/reports/task_6_3_5/screenshots/40_read_only_workspace.png
docs/reports/task_6_3_5/streamlit_debug.log
docs/reports/task_6_3_6/TASK_6_3_6_STAGE_0_TRACEABILITY_ARCHITECTURE_DISCOVERY.md
docs/reports/task_6_3_6/TASK_6_3_6_STAGE_1_TRUSTED_DOCUMENT_CONTEXT_IMPLEMENTATION.md
docs/reports/task_6_3_6/TASK_6_3_6_STAGE_2_END_TO_END_VERIFICATION_AND_DATA_INTEGRITY_AUDIT.md
docs/reports/task_6_3_7/TASK_6_3_7_DOCUMENT_CENTRIC_WORKSPACE_AND_NAVIGATION_REPORT.md
docs/reports/task_6_3_7/TASK_6_3_7_STAGE_1_ARCHITECTURE_DISCOVERY_AND_RELATIONSHIP_MAP.md
docs/reports/task_6_3_8/TASK_6_3_8_STAGE_0_OPERATOR_WORKFLOW_DISCOVERY.md
docs/reports/task_6_3_8/TASK_6_3_8_STAGE_1_WORKFLOW_STATE_AND_PROGRESS_READ_MODEL.md
docs/reports/task_6_3_8/TASK_6_3_8_STAGE_2_WORKSPACE_PROGRESS_UI_INTEGRATION.md
docs/reports/task_6_4_1/TASK_6_4_1_STAGE_0_CONFIGURATION_ENVIRONMENT_DEPLOYMENT_DISCOVERY.md
docs/reports/task_6_4_2/TASK_6_4_2_STAGE_1_LOGGING_FULL_SOURCES.md
docs/reports/task_6_4_2/TASK_6_4_2_STAGE_2_CORRELATION_FULL_SOURCES.md
docs/reports/task_6_4_2/TASK_6_4_2_STAGE_3_DIAGNOSTICS_FULL_SOURCES.md
docs/reports/task_6_4_2/TASK_6_4_2_STAGE_4_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_0_BACKUP_RESTORE_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_1_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_2_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_3_1_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_3_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_1_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_2_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_2_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_2_UI.md
docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_3_TESTS.md
docs/reports/task_6_4_5/TASK_6_4_5_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_5/TASK_6_4_5_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_7_1_2/01_CHANGED_FILES.md
docs/reports/task_7_1_2/02_TEST_EVIDENCE.md
docs/reports/task_7_1_2/03_MIGRATION_CHECK.md
docs/reports/task_7_2_1/DOC_01_ARCHITECTURE.md
docs/reports/task_7_2_1/SOURCE_01_MODELS.py
docs/reports/task_7_2_1/SOURCE_02_MIGRATIONS.py
docs/reports/task_7_2_1/SOURCE_03_REPOSITORY.py
docs/reports/task_7_2_1/SOURCE_04_CONSTANTS.py
docs/reports/task_7_2_1/SOURCE_05_DB_INIT.py
docs/reports/task_7_2_1/SOURCE_06_PASSAGE_EVIDENCE_SERVICE.py
docs/reports/task_7_2_1/SOURCE_07_DOCUMENT_WORKSPACE_UI.py
docs/reports/task_7_2_1/TEST_01_PASSAGE_EVIDENCE_UNIT.py
docs/reports/task_7_2_1/TEST_02_PASSAGE_EVIDENCE_INTEGRATION.py
docs/reports/task_7_2_1_7_2_2/01_contracts.py
docs/reports/task_7_2_1_7_2_2/02_assessment_report_service.py
docs/reports/task_7_2_1_7_2_2/03_passage_evidence_service.py
docs/reports/task_7_2_1_7_2_2/04_repository.py
docs/reports/task_7_2_1_7_2_2/05_export_renderers.py
docs/reports/task_7_2_1_7_2_2/06_assessment_reports.py
docs/reports/task_7_2_1_7_2_2/07_document_workspace.py
docs/reports/task_7_2_1_7_2_2/08_test_snapshot_provenance.py
docs/reports/task_7_2_1_7_2_2/09_test_snapshot_provenance_integration.py
docs/reports/task_7_2_1_7_2_2/10_test_passage_evidence_service.py
docs/reports/task_7_2_1_7_2_2/11_test_export_renderers.py
docs/reports/task_7_2_1_7_2_2/12_test_e2e_assessment_pipeline.py
docs/reports/task_7_3_1/ASSESSMENT_REPORT_SERVICE_SOURCE.md
docs/reports/task_7_3_1/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md
docs/reports/task_7_3_1/DB_MIGRATIONS_SOURCE.md
docs/reports/task_7_3_1/DB_MODELS_SOURCE.md
docs/reports/task_7_3_1/EXPORT_RENDERERS_SOURCE.md
docs/reports/task_7_3_1/GAP_ANALYSIS_SERVICE_SOURCE.md
docs/reports/task_7_3_1/PASSAGE_EVIDENCE_SERVICE_SOURCE.md
docs/reports/task_7_3_1/REPORT_CONTRACTS_SOURCE.md
docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_E2E.md
docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_REPORT_INTEGRATION.md
docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_UNIT.md
docs/reports/task_7_3_1/TEST_GAP_ANALYSIS_UNIT.md
docs/reports/task_7_3_1/TEST_PASSAGE_EVIDENCE_UNIT.md
docs/reports/task_7_3_1/UI_ASSESSMENT_REPORTS_SOURCE.md
docs/reports/task_7_3_1/UI_DOCUMENT_WORKSPACE_SOURCE.md
docs/reports/task_7_3_2/DECISION_MATRIX.md
docs/reports/task_7_3_2/MIGRATION_5.md
docs/reports/task_7_3_2/TEST_OUTPUT.md
docs/reports/task_7_3_3/ASSESSMENT_REPORT_SERVICE_SOURCE.md
docs/reports/task_7_3_3/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md
docs/reports/task_7_3_3/DB_MIGRATIONS_SOURCE.md
docs/reports/task_7_3_3/DB_MODELS_SOURCE.md
docs/reports/task_7_3_3/EXPORT_RENDERERS_SOURCE.md
docs/reports/task_7_3_3/REPORT_CONTRACTS_SOURCE.md
docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_E2E.md
docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_REPORT_INTEGRATION.md
docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_UNIT.md
docs/reports/task_7_3_3/TEST_CRITERION_PROVENANCE_E2E.md
docs/reports/task_7_3_3/TEST_CRITERION_PROVENANCE_UNIT.md
docs/reports/task_7_3_3/UI_ASSESSMENT_REPORTS_SOURCE.md
docs/reports/task_7_3_3/UI_DOCUMENT_WORKSPACE_SOURCE.md
docs/reports/task_7_4_1/ASSESSMENT_REPORT_SERVICE_SOURCE.md
docs/reports/task_7_4_1/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md
docs/reports/task_7_4_1/DB_MIGRATIONS_SOURCE.md
docs/reports/task_7_4_1/DB_MODELS_SOURCE.md
docs/reports/task_7_4_1/REPORT_CONTRACTS_SOURCE.md
docs/reports/task_7_4_1/SOA_SERVICE_SOURCE.md
docs/reports/task_7_4_1/TEST_COMPLIANCE_ASSESSMENT_UNIT.md
docs/reports/task_7_4_1/TEST_SOA_ASSESSMENT_INTEGRATION.md
docs/reports/task_7_4_1/TEST_SOA_LIFECYCLE_UNIT.md
docs/reports/task_7_4_1/UI_SOA_PAGE_SOURCE.md
docs/reports/task_7_4_2/TASK_7_4_2_COMPLETION_REPORT.md
docs/reports/task_7_4_2/source_appendices/A10_db_migrations.py
docs/reports/task_7_4_2/source_appendices/A1_soa_implementation_service.py
docs/reports/task_7_4_2/source_appendices/A2_soa_service.py
docs/reports/task_7_4_2/source_appendices/A3_soa_models.py
docs/reports/task_7_4_2/source_appendices/A4_compliance_assessment_service.py
docs/reports/task_7_4_2/source_appendices/A5_assessment_report_service.py
docs/reports/task_7_4_2/source_appendices/A6_document_workspace_service.py
docs/reports/task_7_4_2/source_appendices/A7_report_contracts.py
docs/reports/task_7_4_2/source_appendices/A8_export_renderers.py
docs/reports/task_7_4_2/source_appendices/A9_db_models.py
docs/reports/task_7_4_2/source_appendices/T1_unit_control_implementation_service.py
docs/reports/task_7_4_2/source_appendices/T2_integration_control_implementation_chain.py
docs/reports/task_7_4_2/source_appendices/T3_unit_report_snapshot_7_4_2.py
docs/reports/task_7_4_2/source_appendices/T4_unit_control_implementation_migration.py
docs/reports/task_7_4_3/TASK_7_4_3_COMPLETION_REPORT.md
docs/reports/task_7_4_3/source_appendices/A1_soa_implementation_service.py
docs/reports/task_7_4_3/source_appendices/A2_ui_control_monitoring.py
docs/reports/task_7_4_3/source_appendices/A3_ui_control_monitoring_contracts.py
docs/reports/task_7_4_3/source_appendices/A4_ui_auth.py
docs/reports/task_7_4_3/source_appendices/T1_unit_control_monitoring_service.py
docs/reports/task_7_5_1/TASK_7_5_1_COMPLETION_REPORT.md
docs/reports/task_7_5_1/source_appendices/A1_risk_contracts.py
docs/reports/task_7_5_1/source_appendices/A2_db_models.py
docs/reports/task_7_5_1/source_appendices/A3_db_migrations.py
docs/reports/task_7_5_1/source_appendices/A4_risk_assessment_service.py
docs/reports/task_7_5_1/source_appendices/A5_soa_implementation_service.py
docs/reports/task_7_5_1/source_appendices/A6_assessment_report_service.py
docs/reports/task_7_5_1/source_appendices/A7_report_contracts.py
docs/reports/task_7_5_1/source_appendices/A8_export_renderers.py
docs/reports/task_7_5_1/source_appendices/A9_ui_risk_register.py
docs/reports/task_7_5_1/source_appendices/T1_integration_risk_treatment_effectiveness.py
docs/reports/task_7_5_1/source_appendices/T2_unit_risk_treatment_migration.py
docs/reports/task_7_5_1/source_appendices/T3_unit_report_snapshot_7_5_1.py
docs/reports/task_7_5_1/source_appendices/T4_unit_export_renderers.py
docs/reports/task_7_5_1/source_appendices/T5_integration_e2e_assessment_pipeline.py
docs/reports/task_7_5_2/TASK_7_5_2_COMPLETION_REPORT.md
docs/reports/task_7_5_2/source_appendices/A10_ui_risk_register.py
docs/reports/task_7_5_2/source_appendices/A1_risk_contracts.py
docs/reports/task_7_5_2/source_appendices/A2_db_models.py
docs/reports/task_7_5_2/source_appendices/A3_db_migrations.py
docs/reports/task_7_5_2/source_appendices/A4_risk_assessment_service.py
docs/reports/task_7_5_2/source_appendices/A5_soa_implementation_service.py
docs/reports/task_7_5_2/source_appendices/A6_soa_service.py
docs/reports/task_7_5_2/source_appendices/A7_report_contracts.py
docs/reports/task_7_5_2/source_appendices/A8_assessment_report_service.py
docs/reports/task_7_5_2/source_appendices/A9_export_renderers.py
docs/reports/task_7_5_2/source_appendices/T1_integration_risk_review_workflow_service.py
docs/reports/task_7_5_2/source_appendices/T2_unit_risk_treatment_migration.py
docs/reports/task_7_5_3/TASK_7_5_3_COMPLETION_REPORT.md
docs/reports/task_7_5_3/source_appendices/A1_risk_contracts.py
docs/reports/task_7_5_3/source_appendices/A2_db_models.py
docs/reports/task_7_5_3/source_appendices/A3_db_migrations.py
docs/reports/task_7_5_3/source_appendices/A4_risk_assessment_service.py
docs/reports/task_7_5_3/source_appendices/A5_risk_governance_service.py
docs/reports/task_7_5_3/source_appendices/A6_report_contracts.py
docs/reports/task_7_5_3/source_appendices/A7_assessment_report_service.py
docs/reports/task_7_5_3/source_appendices/A8_export_renderers.py
docs/reports/task_7_5_3/source_appendices/A9_ui_risk_register.py
docs/reports/task_7_5_3/source_appendices/T1_integration_risk_governance_service.py
docs/reports/task_7_5_3/source_appendices/T2_unit_risk_treatment_migration.py
docs/reports/task_7_5_3/source_appendices/T3_unit_report_snapshot_7_5_3.py
docs/reports/task_7_6_1/TASK_7_6_1_COMPLETION_REPORT.md
docs/reports/task_7_6_1/source_appendices.zip
docs/reports/task_7_6_1/source_appendices/A1_src_iso_assistant_asset_contracts.py
docs/reports/task_7_6_1/source_appendices/A2_src_iso_assistant_asset___init__.py
docs/reports/task_7_6_1/source_appendices/A3_src_iso_assistant_services_asset_inventory_service.py
docs/reports/task_7_6_1/source_appendices/A4_ui_asset_inventory.py
docs/reports/task_7_6_1/source_appendices/A5_constants_asset_enums.py
docs/reports/task_7_6_1/source_appendices/A6_models_asset_tables.py
docs/reports/task_7_6_1/source_appendices/A7_migrations_asset_inventory.py
docs/reports/task_7_6_1/source_appendices/T1_tests_integration_services_test_asset_inventory_service.py
docs/reports/task_7_6_1/source_appendices/T2_tests_unit_reports_test_report_snapshot_7_6_1.py
docs/reports/task_7_6_1_1/TASK_7_6_1_1_COMPLETION_REPORT.md
docs/reports/task_7_6_1_1/source_appendices/A1_src_iso_assistant_services_asset_inventory_service.py
docs/reports/task_7_6_1_1/source_appendices/A2_src_iso_assistant_asset_contracts.py
docs/reports/task_7_6_1_1/source_appendices/A3_ui_asset_inventory.py
docs/reports/task_7_6_1_1/source_appendices/T1_tests_integration_services_test_asset_remediation_service.py
docs/reports/task_7_6_2_2_a_appendices/A1_journey_contracts.py
docs/reports/task_7_6_2_2_a_appendices/A2_journey_errors.py
docs/reports/task_7_6_2_2_a_appendices/A3_journey_orchestrator_service.py
docs/reports/task_7_6_2_2_a_appendices/A4_db_models.py
docs/reports/task_7_6_2_2_a_appendices/A5_db_migrations.py
docs/reports/task_7_6_2_2_a_appendices/A6_constants.py
docs/reports/task_7_6_2_2_a_appendices/T1_test_journey_contracts.py
docs/reports/task_7_6_2_2_a_appendices/T2_test_journey_transitions.py
docs/reports/task_7_6_2_2_a_appendices/T3_test_journey_orchestrator_service.py
docs/reports/task_7_6_2_2_a_appendices/T4_test_journey_orchestrator_hardening.py
docs/reports/task_7_6_2_2_appendices/A1_journey__init__.py
docs/reports/task_7_6_2_2_appendices/A2_journey_contracts.py
docs/reports/task_7_6_2_2_appendices/A3_journey_errors.py
docs/reports/task_7_6_2_2_appendices/A4_journey_orchestrator_service.py
docs/reports/task_7_6_2_2_appendices/T1_test_journey_contracts.py
docs/reports/task_7_6_2_2_appendices/T2_test_journey_transitions.py
docs/reports/task_7_6_2_2_appendices/T3_test_journey_orchestrator_service.py
docs/reports/task_7_6_2_2_b_appendices/D1_stage_sequence.diff.md
docs/reports/task_7_6_2_2_b_appendices/D2_j9_risk_gate.diff.md
docs/reports/task_7_6_2_2_b_appendices/D3_j6_evidence_gate.diff.md
docs/reports/task_7_6_2_2_b_appendices/D4_j8_human_review.diff.md
docs/reports/task_7_6_2_2_b_appendices/T1_regression_tests.diff.md
docs/reports/task_7_6_2_3_appendices/D1_sidebar.diff.md
docs/reports/task_7_6_2_3_appendices/D2_dispatch.diff.md
docs/reports/task_7_6_2_3_appendices/D3_helpers.diff.md
docs/reports/task_7_6_2_3_appendices/D4_workspace.diff.md
docs/reports/task_7_6_2_3_appendices/T1_tests.diff.md
docs/reports/task_7_6_2_4_appendices/D1_project_context.diff.md
docs/reports/task_7_6_2_4_appendices/D2_start_preselect.diff.md
docs/reports/task_7_6_2_4_appendices/D3_open_page_context.diff.md
docs/reports/task_7_6_2_4_appendices/D4_helpers.diff.md
docs/reports/task_7_6_2_4_appendices/T1_tests.diff.md
docs/reports/task_7_6_2_5_appendices/D1_orchestrator_fix.md
docs/reports/task_7_6_2_5_appendices/T1_acceptance_run.txt
isolation_test.py
src/iso_assistant/analysis/__init__.py
src/iso_assistant/analysis/analyzer_adapter.py
src/iso_assistant/analysis/collector.py
src/iso_assistant/analysis/context.py
src/iso_assistant/analysis/contracts.py
src/iso_assistant/analysis/engine.py
src/iso_assistant/analysis/errors.py
src/iso_assistant/analysis/findings.py
src/iso_assistant/analysis/persistence.py
src/iso_assistant/analysis/profile.py
src/iso_assistant/asset/__init__.py
src/iso_assistant/asset/contracts.py
src/iso_assistant/automation/bootstrap.py
src/iso_assistant/automation/contracts.py
src/iso_assistant/automation/errors.py
src/iso_assistant/automation/execution/__init__.py
src/iso_assistant/automation/execution/errors.py
src/iso_assistant/automation/execution/input_resolver.py
src/iso_assistant/automation/execution/observer.py
src/iso_assistant/automation/execution/sequential_executor.py
src/iso_assistant/automation/execution/state.py
src/iso_assistant/automation/registry/__init__.py
src/iso_assistant/automation/registry/task_registry.py
src/iso_assistant/automation/src.zip
src/iso_assistant/automation/tasks/__init__.py
src/iso_assistant/automation/tasks/iso27001/__init__.py
src/iso_assistant/automation/tasks/iso27001/backup.py
src/iso_assistant/automation/tasks/iso27001/document_analysis.py
src/iso_assistant/automation/tasks/iso27001/document_chunk.py
src/iso_assistant/automation/tasks/iso27001/document_extraction.py
src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py
src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py
src/iso_assistant/automation/tasks/iso27001/llm_document_analyzer.py
src/iso_assistant/automation/workflow/__init__.py
src/iso_assistant/automation/workflow/compiler.py
src/iso_assistant/automation/workflow/errors.py
src/iso_assistant/automation/workflow/models.py
src/iso_assistant/automation/workflow/validation.py
src/iso_assistant/automation/workflows/__init__.py
src/iso_assistant/automation/workflows/iso27001.py
src/iso_assistant/backup_cli.py
src/iso_assistant/db/migrations.py
src/iso_assistant/db/workflow_repository.py
src/iso_assistant/journey/__init__.py
src/iso_assistant/journey/contracts.py
src/iso_assistant/journey/errors.py
src/iso_assistant/llm/__init__.py
src/iso_assistant/llm/contracts.py
src/iso_assistant/llm/exceptions.py
src/iso_assistant/llm/fake.py
src/iso_assistant/llm/ollama_adapter.py
src/iso_assistant/llm/openai_adapter.py
src/iso_assistant/reports/__init__.py
src/iso_assistant/reports/contracts.py
src/iso_assistant/reports/export_contracts.py
src/iso_assistant/reports/export_renderers.py
src/iso_assistant/risk/__init__.py
src/iso_assistant/risk/contracts.py
src/iso_assistant/risk/profiles.py
src/iso_assistant/runtime/__init__.py
src/iso_assistant/runtime/composition.py
src/iso_assistant/services/assessment_report_export_service.py
src/iso_assistant/services/assessment_report_service.py
src/iso_assistant/services/asset_inventory_service.py
src/iso_assistant/services/automation_center_service.py
src/iso_assistant/services/automation_service.py
src/iso_assistant/services/backup_operations_service.py
src/iso_assistant/services/backup_restore_app_service.py
src/iso_assistant/services/backup_set_service.py
src/iso_assistant/services/compliance_assessment_service.py
src/iso_assistant/services/data_integrity_app_service.py
src/iso_assistant/services/data_integrity_service.py
src/iso_assistant/services/data_lifecycle_service.py
src/iso_assistant/services/database_backup_service.py
src/iso_assistant/services/diagnostics_service.py
src/iso_assistant/services/document_intelligence_service.py
src/iso_assistant/services/document_taxonomy.py
src/iso_assistant/services/document_workspace_service.py
src/iso_assistant/services/findings_service.py
src/iso_assistant/services/journey_orchestrator_service.py
src/iso_assistant/services/passage_evidence_service.py
src/iso_assistant/services/project_service.py
src/iso_assistant/services/readiness_service.py
src/iso_assistant/services/restore_activation_service.py
src/iso_assistant/services/restore_staging_service.py
src/iso_assistant/services/risk_assessment_service.py
src/iso_assistant/services/risk_governance_service.py
src/iso_assistant/services/upgrade_service.py
src/iso_assistant/services/workflow_history_service.py
src/iso_assistant/services/workflow_persistence_observer.py
src/iso_assistant/services/workflow_recovery_service.py
src/iso_assistant/soa/implementation_service.py
src/iso_assistant/utils/correlation.py
src/iso_assistant/verification/__init__.py
src/iso_assistant/verification/capabilities.py
src/iso_assistant/verification/catalog.py
src/iso_assistant/verification/classifier.py
src/iso_assistant/verification/commands.py
src/iso_assistant/verification/evaluator.py
src/iso_assistant/verification/regression.py
src/iso_assistant/verification/result.py
src/iso_assistant/verification/status.py
tasks/TASK_6.1.1_REPORT.md
tasks/TASK_6.2.1_REPORT.md
tasks/TASK_6.2.5_R1_AUDIT_FIX_REPORT.md
tasks/TASK_6.2.5_R1_REPORT.md
tasks/TASK_6.2.5_R1_SERIALIZER_FIX_REPORT.md
tasks/TASK_6.2.5_REPORT.md
tasks/TASK_6.3.1-R1-FINAL_REPORT.md
tasks/TASK_6.3.1-R1_REPORT.md
tasks/TASK_6.3.1_REPORT.md
tasks/TASK_6.3.2_REPORT.md
tasks/TASK_6.3.3-R1-AUDIT-FIX_REPORT.md
tasks/TASK_6.3.3-R1_REPORT.md
tasks/TASK_6.3.3_REPORT.md
tasks/TASK_6.3.4_REPORT.md
tasks/TASK_6.3.5_REPORT.md
tasks/TASK_6.4.1_R2_AUDIT.md
tasks/TASK_6.4.1_R3_REPORT.md
tasks/TASK_6.4.1_R4_REPORT.md
tasks/TASK_6.4.1_REPORT.md
tasks/TASK_6.4.2_REPORT.md
tasks/TASK_6.4.3_AUDIT_PACKAGE.md
tasks/TASK_6.4.3_R1_REPORT.md
tasks/TASK_6.4.3_R2_REPORT.md
tasks/TASK_6.4.3_REPORT.md
tasks/TASK_6.4.4_R1_REPORT.md
tasks/TASK_6.4.4_R2_REPORT.md
tasks/TASK_6.4.4_R3_REPORT.md
tasks/TASK_6.4.4_R3_SOURCE_AUDIT.md
tasks/TASK_6.4.4_R4_REPORT.md
tasks/TASK_6.4.4_REPORT.md
tasks/TASK_6.5.1_REPORT.md
tasks/TASK_6.5.2_R1_REPORT.md
tasks/TASK_6.5.2_REPORT.md
tasks/TASK_6.5.3_R1_REPORT.md
tasks/TASK_6.5.3_R2_REPORT.md
tasks/TASK_6.5.3_REPORT.md
tasks/TASK_6.5.4_R1_REPORT.md
tasks/TASK_6.5.4_R1_VERIFY_REPORT.md
tasks/TASK_6.5.4_REPORT.md
tasks/TASK_6.5.5_R1_REPORT.md
tasks/TASK_6.5.5_R2_REPORT.md
tasks/TASK_6.5.5_REPORT.md
tasks/TASK_6.5.6_R1_REPORT.md
tasks/TASK_6.5.6_R1_SOURCE_AUDIT_REPORT.md
tasks/TASK_6.5.6_R1_TEST_SOURCES.md
tasks/TASK_6.5.6_R1_VERIFY_REPORT.md
tasks/TASK_6.5.6_R2_FIX_REPORT.md
tasks/TASK_6.5.6_R2_REPORT.md
tasks/TASK_6.5.6_REPORT.md
tests/fixtures/llm_evaluation/README.md
tests/fixtures/llm_evaluation/__init__.py
tests/fixtures/llm_evaluation/iso_access_control_sample.json
tests/fixtures/llm_evaluation/iso_incident_management_sample.json
tests/fixtures/llm_evaluation/iso_policy_sample.json
tests/fixtures/llm_evaluation/metrics.py
tests/integration/analysis/test_semantic_workflow.py
tests/integration/automation/__init__.py
tests/integration/automation/sample_iso_doc.txt
tests/integration/automation/tasks/__init__.py
tests/integration/automation/tasks/test_document_analysis_workflow.py
tests/integration/automation/tasks/test_document_extraction_workflow.py
tests/integration/automation/tasks/test_document_text_chunking_workflow.py
tests/integration/automation/tasks/test_document_text_preparation_workflow.py
tests/integration/automation/test_iso_document_processing_workflow.py
tests/integration/automation/test_iso_workflow.py
tests/integration/browser/__init__.py
tests/integration/browser/test_backup_restore_browser_journeys.py
tests/integration/browser/test_streamlit_browser_smoke.py
tests/integration/browser/test_task_6_3_5_browser_journeys.py
tests/integration/compliance_workspace/_journey_fixtures.py
tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py
tests/integration/compliance_workspace/test_full_journey.py
tests/integration/compliance_workspace/test_journey_human_gates.py
tests/integration/compliance_workspace/test_journey_project_isolation.py
tests/integration/compliance_workspace/test_journey_recovery.py
tests/integration/compliance_workspace/test_journey_transaction_integrity.py
tests/integration/llm/__init__.py
tests/integration/llm/test_llm_evaluation_regression.py
tests/integration/llm/test_openai_adapter_integration.py
tests/integration/llm_live/__init__.py
tests/integration/llm_live/conftest.py
tests/integration/llm_live/test_openai_live_integration.py
tests/integration/services/test_assessment_report_export_service.py
tests/integration/services/test_assessment_report_service.py
tests/integration/services/test_asset_inventory_service.py
tests/integration/services/test_asset_remediation_service.py
tests/integration/services/test_asset_transaction_integrity.py
tests/integration/services/test_compliance_assessment_report_integration.py
tests/integration/services/test_document_intelligence_service.py
tests/integration/services/test_document_workspace_service.py
tests/integration/services/test_findings_persistence.py
tests/integration/services/test_journey_orchestrator_hardening.py
tests/integration/services/test_journey_orchestrator_service.py
tests/integration/services/test_journey_stage_integrity.py
tests/integration/services/test_passage_evidence_service.py
tests/integration/services/test_project_integrity.py
tests/integration/services/test_risk_assessment_service.py
tests/integration/services/test_risk_governance_service.py
tests/integration/services/test_risk_monitoring_service.py
tests/integration/services/test_risk_review_workflow_service.py
tests/integration/services/test_risk_treatment_effectiveness_service.py
tests/integration/services/test_snapshot_provenance_integration.py
tests/integration/services/test_source_locations.py
tests/integration/services/test_stage2_document_traceability.py
tests/integration/test_assessment_reports_ui.py
tests/integration/test_backup_cli.py
tests/integration/test_backup_operations_service.py
tests/integration/test_backup_restore_ui.py
tests/integration/test_backup_restore_workspace.py
tests/integration/test_backup_set_service.py
tests/integration/test_compliance_assessment_e2e.py
tests/integration/test_control_implementation_chain.py
tests/integration/test_criterion_provenance_e2e.py
tests/integration/test_data_integrity_ui.py
tests/integration/test_data_integrity_workspace.py
tests/integration/test_deployment_upgrade.py
tests/integration/test_e2e_assessment_pipeline.py
tests/integration/test_findings_review_ui.py
tests/integration/test_operational_acceptance.py
tests/integration/test_restore_activation_service.py
tests/integration/test_restore_staging_service.py
tests/integration/test_risk_e2e_journey.py
tests/integration/test_risk_register_ui.py
tests/integration/test_soa_assessment_integration.py
tests/integration/test_task_05_6a_streamlit_shell.py
tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py
tests/integration/test_task_05_6b_evidence_ui.py
tests/integration/test_task_6_3_8_operator_journey.py
tests/integration/test_ui_rbac.py
tests/integration/ui/test_compliance_workspace.py
tests/integration/ui/test_create_project_ui.py
tests/integration/ui/test_navigation_ui.py
tests/integration/ui/test_project_switch_isolation_apptest.py
tests/unit/analysis/test_analyzer_adapter.py
tests/unit/analysis/test_contracts.py
tests/unit/analysis/test_engine.py
tests/unit/analysis/test_persistence.py
tests/unit/analysis/test_profile.py
tests/unit/automation/__init__.py
tests/unit/automation/bootstrap/test_bootstrap.py
tests/unit/automation/execution/test_input_resolver.py
tests/unit/automation/execution/test_observer_contracts.py
tests/unit/automation/execution/test_observer_integration.py
tests/unit/automation/execution/test_sequential_executor.py
tests/unit/automation/execution/test_state.py
tests/unit/automation/tasks/__init__.py
tests/unit/automation/tasks/test_document_analysis_handler.py
tests/unit/automation/tasks/test_document_extraction_handler.py
tests/unit/automation/tasks/test_document_text_chunking_handler.py
tests/unit/automation/tasks/test_document_text_preparation_handler.py
tests/unit/automation/tasks/test_llm_document_analyzer.py
tests/unit/automation/test_task_registry.py
tests/unit/automation/workflow/test_compiler.py
tests/unit/automation/workflow/test_dag_validation.py
tests/unit/automation/workflow/test_input_mapping.py
tests/unit/automation/workflow/test_workflow_errors.py
tests/unit/automation/workflow/test_workflow_models.py
tests/unit/journey/test_journey_contracts.py
tests/unit/journey/test_journey_transitions.py
tests/unit/llm/__init__.py
tests/unit/llm/test_contracts.py
tests/unit/llm/test_evaluation_dataset.py
tests/unit/llm/test_exceptions.py
tests/unit/llm/test_fake.py
tests/unit/llm/test_ollama_adapter.py
tests/unit/llm/test_openai_adapter.py
tests/unit/reports/test_export_renderers.py
tests/unit/reports/test_report_snapshot_7_4_2.py
tests/unit/reports/test_report_snapshot_7_5_1.py
tests/unit/reports/test_report_snapshot_7_5_3.py
tests/unit/reports/test_report_snapshot_7_6_1.py
tests/unit/reports/test_report_snapshot_builder.py
tests/unit/reports/test_snapshot_provenance.py
tests/unit/risk/test_risk_profiles.py
tests/unit/runtime/__init__.py
tests/unit/runtime/test_composition.py
tests/unit/runtime/test_default_analyzer.py
tests/unit/services/test_compliance_assessment_service.py
tests/unit/services/test_criterion_provenance.py
tests/unit/services/test_findings_service.py
tests/unit/services/test_project_service.py
tests/unit/test_ai_provider_selection.py
tests/unit/test_ai_schema_migration.py
tests/unit/test_authentication.py
tests/unit/test_automation_center_service.py
tests/unit/test_automation_service.py
tests/unit/test_backup_cli.py
tests/unit/test_backup_operations_service.py
tests/unit/test_backup_restore_app_service.py
tests/unit/test_backup_set_service.py
tests/unit/test_bootstrap.py
tests/unit/test_cli_startup.py
tests/unit/test_config.py
tests/unit/test_config_safety.py
tests/unit/test_control_implementation_migration.py
tests/unit/test_control_implementation_service.py
tests/unit/test_control_mapping.py
tests/unit/test_control_monitoring_service.py
tests/unit/test_correlation.py
tests/unit/test_data_integrity_app_service.py
tests/unit/test_data_integrity_service.py
tests/unit/test_data_lifecycle_service.py
tests/unit/test_database_backup_service.py
tests/unit/test_diagnostics_cli.py
tests/unit/test_diagnostics_runtime_smoke.py
tests/unit/test_diagnostics_service.py
tests/unit/test_document_intelligence_service.py
tests/unit/test_domain_config.py
tests/unit/test_e2e08_cleanup_helpers.py
tests/unit/test_e2e08_runtime_context.py
tests/unit/test_e2e08_smoke.py
tests/unit/test_e2e_harness_integrity.py
tests/unit/test_export_download_path.py
tests/unit/test_gap_analysis_service.py
tests/unit/test_helpers.py
tests/unit/test_identity_models.py
tests/unit/test_logging.py
tests/unit/test_migrations.py
tests/unit/test_ollama_provider.py
tests/unit/test_passage_evidence_service.py
tests/unit/test_provenance_extraction.py
tests/unit/test_readiness_service.py
tests/unit/test_restore_activation_service.py
tests/unit/test_restore_staging_service.py
tests/unit/test_risk_treatment_migration.py
tests/unit/test_security_regression.py
tests/unit/test_soa_lifecycle.py
tests/unit/test_task_05_4_ai_integrity.py
tests/unit/test_task_05_5_db_integrity.py
tests/unit/test_task_05_6b_e2e_34_session_revocation.py
tests/unit/test_upgrade_service.py
tests/unit/test_user_context_factory.py
tests/unit/test_user_management.py
tests/unit/test_user_management_cli.py
tests/unit/test_workflow_correlation.py
tests/unit/test_workflow_history_and_concurrency.py
tests/unit/test_workflow_persistence.py
tests/unit/test_workflow_recovery_service.py
tests/unit/ui/test_compliance_workspace_helpers.py
tests/unit/ui/test_context.py
tests/unit/ui/test_context_isolation.py
tests/unit/ui/test_navigation_targets.py
tests/unit/ui/test_runtime.py
tests/unit/verification/test_capabilities.py
tests/unit/verification/test_catalog.py
tests/unit/verification/test_classifier.py
tests/unit/verification/test_evaluator.py
tests/unit/verification/test_regression.py
tests/unit/verification/test_result.py
tests/unit/verification/test_t7_verifier_r6.py
ui/assessment_reports.py
ui/asset_inventory.py
ui/automation_center.py
ui/backup_restore.py
ui/compliance_workspace.py
ui/compliance_workspace_helpers.py
ui/context.py
ui/control_monitoring.py
ui/control_monitoring_contracts.py
ui/data_integrity.py
ui/document_workspace.py
ui/findings_review.py
ui/navigation.py
ui/risk_register.py
ui/runtime.py
```

## Full porcelain status
```text
 M .env.example
 M README.md
 D docs/AI_PIPELINE.md
 D docs/ARCHITECTURE.md
 D docs/AUTOMATION_ENGINE_SPECIFICATION.md
 D docs/DATABASE.md
 D docs/PHASE1_SPECIFICATION.md
 D docs/PHASE2_SPECIFICATION.md
 D docs/PHASE3_SPECIFICATION.md
 D docs/SECURITY.md
 D docs/TESTING.md
 M pyproject.toml
 M src/iso_assistant/cli.py
 M src/iso_assistant/config.py
 M src/iso_assistant/constants.py
 M src/iso_assistant/db/__init__.py
 M src/iso_assistant/db/connection.py
 M src/iso_assistant/db/models.py
 M src/iso_assistant/db/repository.py
 M src/iso_assistant/domain_config.py
 M src/iso_assistant/extractors/base.py
 M src/iso_assistant/extractors/docx_extractor.py
 M src/iso_assistant/extractors/pdf_extractor.py
 M src/iso_assistant/extractors/xlsx_extractor.py
 M src/iso_assistant/security/authentication.py
 M src/iso_assistant/services/__init__.py
 M src/iso_assistant/services/document_service.py
 M src/iso_assistant/services/gap_analysis.py
 M src/iso_assistant/soa/models.py
 M src/iso_assistant/soa/service.py
 M src/iso_assistant/utils/logger.py
 M tests/conftest.py
 M tests/unit/test_document_pipeline.py
 M tests/unit/test_migration_and_safety.py
 M tests/unit/test_risk_service.py
 M tests/unit/test_security.py
 M ui/app.py
 M ui/auth.py
 M ui/evidence.py
 M "ui/pages/4_\360\237\223\213_Statement_of_Applicability.py"
?? .kilo/kilo.jsonc
?? TASK_6.1.7.3_EXECUTION_STATE_OBSERVER_DESIGN.md
?? TASK_6.6.1_SOURCE_DELIVERY.md
?? TASK_6.6.3_SOURCE_PRODUCTION.md
?? _evidence_05_6a_final/A1_bootstrap_initial.png
?? _evidence_05_6a_final/A1_direct_Document_Upload_unauth.png
?? _evidence_05_6a_final/A1_initial.png
?? _evidence_05_6a_final/A1b_direct_protected.png
?? _evidence_05_6a_final/A2_after_bootstrap.png
?? _evidence_05_6a_final/A3_restart.png
?? _evidence_05_6a_final/A3_restart_no_bootstrap.png
?? _evidence_05_6a_final/A_bootstrap_restart_streamlit.log
?? _evidence_05_6a_final/A_bootstrap_streamlit.log
?? _evidence_05_6a_final/A_full.streamlit.log
?? _evidence_05_6a_final/A_restart.streamlit.log
?? _evidence_05_6a_final/B1.png
?? _evidence_05_6a_final/B2.png
?? _evidence_05_6a_final/B3.png
?? _evidence_05_6a_final/B4.png
?? _evidence_05_6a_final/B5_streamlit.log
?? _evidence_05_6a_final/B5_success.png
?? _evidence_05_6a_final/B5_success_login.png
?? _evidence_05_6a_final/BC_full.streamlit.log
?? _evidence_05_6a_final/BC_streamlit.log
?? _evidence_05_6a_final/B_inactive.png
?? _evidence_05_6a_final/B_invalid_password.png
?? _evidence_05_6a_final/B_locked.png
?? _evidence_05_6a_final/B_nonexistent.png
?? _evidence_05_6a_final/C3_final.png
?? _evidence_05_6a_final/C3_tail.txt
?? _evidence_05_6a_final/C3_wrong_current_fix.png
?? _evidence_05_6a_final/C4_check.json
?? _evidence_05_6a_final/C4_check.png
?? _evidence_05_6a_final/C4_debug_after_mismatch.png
?? _evidence_05_6a_final/C4_mismatch_fix.png
?? _evidence_05_6a_final/C4_tail.txt
?? _evidence_05_6a_final/C4chk.log
?? _evidence_05_6a_final/C5_final.png
?? _evidence_05_6a_final/C5_tail.txt
?? _evidence_05_6a_final/C6_tail.txt
?? _evidence_05_6a_final/C_after_login_must_change.png
?? _evidence_05_6a_final/C_debug_streamlit.log
?? _evidence_05_6a_final/C_direct_Document_Upload.png
?? _evidence_05_6a_final/C_direct_Gap_Analysis.png
?? _evidence_05_6a_final/C_direct_Settings.png
?? _evidence_05_6a_final/C_finish2_streamlit.log
?? _evidence_05_6a_final/C_fix_streamlit.log
?? _evidence_05_6a_final/C_remain.streamlit.log
?? _evidence_05_6a_final/D0_baseline.png
?? _evidence_05_6a_final/D0_baseline_fix.png
?? _evidence_05_6a_final/D1_logout.png
?? _evidence_05_6a_final/D1_logout_direct.png
?? _evidence_05_6a_final/D1_logout_direct_fix.png
?? _evidence_05_6a_final/D1_logout_fix.png
?? _evidence_05_6a_final/D1_logout_refresh.png
?? _evidence_05_6a_final/D1_logout_refresh_fix.png
?? _evidence_05_6a_final/D2_revoked.png
?? _evidence_05_6a_final/D2_revoked_fix.png
?? _evidence_05_6a_final/D3_expired.png
?? _evidence_05_6a_final/D_fix_streamlit.log
?? _evidence_05_6a_final/D_session2_streamlit.log
?? _evidence_05_6a_final/closure/C3_attempt.png
?? _evidence_05_6a_final/closure/C4b_attempt.png
?? _evidence_05_6a_final/closure/C5b_attempt.png
?? _evidence_05_6a_final/closure/C_3.log
?? _evidence_05_6a_final/closure/C_4b.log
?? _evidence_05_6a_final/closure/C_5b.log
?? _evidence_05_6a_final/closure/D.log
?? _evidence_05_6a_final/closure/D0.png
?? _evidence_05_6a_final/closure/D1_direct.png
?? _evidence_05_6a_final/closure/D1_logout.png
?? _evidence_05_6a_final/closure/D1_refresh.png
?? _evidence_05_6a_final/closure/D2.png
?? _evidence_05_6a_final/closure/closure_results.json
?? _evidence_05_6a_final/e2e_final_results.json
?? _evidence_05_6a_final/e2e_full_results.json
?? _evidence_05_6a_final/e2e_results.json
?? _evidence_05_6a_final/full_run/A.log
?? _evidence_05_6a_final/full_run/A1.png
?? _evidence_05_6a_final/full_run/A1_direct.png
?? _evidence_05_6a_final/full_run/A2_post.png
?? _evidence_05_6a_final/full_run/A2r.log
?? _evidence_05_6a_final/full_run/A3_restart.png
?? _evidence_05_6a_final/full_run/B1.png
?? _evidence_05_6a_final/full_run/B2.png
?? _evidence_05_6a_final/full_run/B3.png
?? _evidence_05_6a_final/full_run/B4.png
?? _evidence_05_6a_final/full_run/B5.png
?? _evidence_05_6a_final/full_run/BC.log
?? _evidence_05_6a_final/full_run/C1.png
?? _evidence_05_6a_final/full_run/C2a.png
?? _evidence_05_6a_final/full_run/C2b.png
?? _evidence_05_6a_final/full_run/C2c.png
?? _evidence_05_6a_final/full_run/C2d.png
?? _evidence_05_6a_final/full_run/C2e.png
?? _evidence_05_6a_final/full_run/C2f.png
?? _evidence_05_6a_final/full_run/C3.png
?? _evidence_05_6a_final/full_run/C4.png
?? _evidence_05_6a_final/full_run/C5.png
?? _evidence_05_6a_final/full_run/C6.png
?? _evidence_05_6a_final/full_run/C7_direct.png
?? _evidence_05_6a_final/full_run/C7_gate.png
?? _evidence_05_6a_final/full_run/results.json
?? _evidence_05_6a_final/full_run/results_efg.json
?? _evidence_05_6a_final/partial_A.json
?? _evidence_05_6a_final/run_abc.err.log
?? _evidence_05_6a_final/run_abc.out.log
?? _evidence_05_6a_final/run_d.err.log
?? _evidence_05_6a_final/run_d.out.log
?? _evidence_05_6a_final/run_efg.err.log
?? _evidence_05_6a_final/run_efg.out.log
?? _evidence_06_2_7/sample_report.docx
?? _evidence_06_2_7/sample_report.pdf
?? _evidence_06_2_7/sample_report.xlsx
?? _evidence_06_2_7/sha256.json
?? data/exports/002fde9b-31d5-41c6-9ee2-ced5b4d1a652.pdf
?? data/exports/026dc439-a1ee-4d2b-ad3b-6e58f9a87ae3.pdf
?? data/exports/03d885fe-fee4-4708-9dd5-b62ec10ce22e.pdf
?? data/exports/03ec24bd-eba5-47ed-b062-c7fdc18ec3c6.pdf
?? data/exports/05c84f0b-27fe-4058-afc4-c00269b8f9f3.pdf
?? data/exports/093c87d1-0a4f-4412-bf50-ca390fb87f3b.pdf
?? data/exports/0b0c33e5-559d-4020-b54c-8b2b0bcb591f.pdf
?? data/exports/0b20c9be-9927-4610-a28c-f9796bcaa07d.pdf
?? data/exports/0c860336-ab19-43fb-8c3d-afa739847d1a.pdf
?? data/exports/0c9fb33a-69f6-440d-9bb0-497c759ebd59.pdf
?? data/exports/0f70d1a5-93ea-40a4-ad76-c198347a1116.pdf
?? data/exports/10e4aed3-c3a6-4e61-b052-63db6ccc57ba.pdf
?? data/exports/119a9707-0131-4dea-9e34-5912b29f8584.pdf
?? data/exports/129d8156-6d7b-4ab6-9c5d-e0e30ce3d2f7.pdf
?? data/exports/12c4fcc7-4522-4a6b-b466-865718fb740d.pdf
?? data/exports/134788d0-43b8-4f06-8f9b-f9bcab00a9f5.pdf
?? data/exports/13da3867-efd5-4f7c-a6e9-a5296f523133.pdf
?? data/exports/183569ee-0f35-483a-b4af-e2653609678d.pdf
?? data/exports/195c19b0-ed24-49ef-b77c-e26188ae9f51.pdf
?? data/exports/1a97298f-6eef-4e59-8243-cfeaf9e6db16.pdf
?? data/exports/21dd8de8-0863-447b-8ff5-821feec4ad84.pdf
?? data/exports/26300489-ef35-4cae-8b4a-c8130e8f12b3.pdf
?? data/exports/2704dc3a-9863-4bda-8d53-bf68e83d7090.pdf
?? data/exports/2a1d991b-9bb3-4fb3-89ce-5119c7712e79.pdf
?? data/exports/2b97d3cc-6bc4-46e2-8ec3-def80720d273.pdf
?? data/exports/2f05171b-2219-422a-9cb1-06d7bda919af.pdf
?? data/exports/32fd91d3-db0f-4db1-b3f4-677391a16ca9.pdf
?? data/exports/340c2c8d-6465-4665-ad98-29c1bb4df141.pdf
?? data/exports/374cb74e-0d5c-48e0-a5d1-46e4a5420609.pdf
?? data/exports/37e81dd2-b4b9-4c2f-bdfc-7dff08a9eb53.pdf
?? data/exports/3c476ddc-1ecb-42ba-aabc-ad01477ac723.pdf
?? data/exports/41878581-e67b-4789-b24b-5a2fc504e3e1.pdf
?? data/exports/4192fce9-73fe-4cb2-9150-d8b3539c172b.pdf
?? data/exports/43e72d0e-2ea8-4689-bc51-ddf046021727.pdf
?? data/exports/445a3f2e-91d7-4b18-838b-629b7652aef4.pdf
?? data/exports/47a30a7c-b86a-4c79-bdab-4ef8aa36c565.pdf
?? data/exports/4ae25c84-b0b9-4f6b-80ef-32982b3e307e.pdf
?? data/exports/4f428cb6-8933-44f2-9f2d-0a7de231ad2b.pdf
?? data/exports/521ab758-4c02-41aa-8ebb-a035d0c95d9f.pdf
?? data/exports/53980e81-f86b-4633-88ad-5f4c24384af8.pdf
?? data/exports/566681eb-2c77-4319-b7c0-a9b256a96ad9.pdf
?? data/exports/575ec5cc-7993-4798-a0f3-cb07c4b063a0.pdf
?? data/exports/593c9b1a-1728-473e-8e89-08c8a878122b.pdf
?? data/exports/59c64ec4-ccd3-435a-8969-8e1d48172d67.pdf
?? data/exports/5a47d44b-9523-4b7f-9de6-3322b062268f.pdf
?? data/exports/5b6b7aca-32b6-4fb6-ae49-6a5e9cd907d4.pdf
?? data/exports/5e106503-a365-4306-b2b3-de4add96597e.pdf
?? data/exports/623d2f81-1d5a-4fae-a4f5-66aaed22ca87.pdf
?? data/exports/63b47aa2-9dea-403f-88ca-b7c85624caa1.pdf
?? data/exports/67f58043-be7d-4c72-b69d-4230ad624c7d.pdf
?? data/exports/69ce10c4-ce34-4378-8e64-821320b254cd.pdf
?? data/exports/6adbe997-6ee6-4e1f-b7b2-caf6d431a763.pdf
?? data/exports/6adca8ba-5dc8-4191-b88d-a42e1686fe46.pdf
?? data/exports/6bcec538-0f1b-41ad-9e66-7d232dfbcefc.pdf
?? data/exports/6d66046d-a7fd-4cf1-8e75-4a6d37ac15c3.pdf
?? data/exports/6def902a-fa27-4d9c-9817-82a9d51c6940.pdf
?? data/exports/6f891bd7-b1e3-4d96-9ffd-6ebe0856d2d5.pdf
?? data/exports/70758fa7-2965-469a-a6b6-2018f67ab795.pdf
?? data/exports/70e790c4-7190-4863-a09d-22d5e542f97d.pdf
?? data/exports/712257a0-e928-4bf4-9a82-fdb7e7ed29d7.pdf
?? data/exports/71bb5a97-ff47-44c9-b3d2-ec3aec14ff20.pdf
?? data/exports/75ebaf40-7459-41d8-beae-901d0b362aeb.pdf
?? data/exports/775cfbe3-641c-435d-9216-7ed891802498.pdf
?? data/exports/7850e61a-bf5a-43ff-bec9-56e858074be6.pdf
?? data/exports/7bd94d60-d103-48b6-9db7-fe6ddf0e9214.pdf
?? data/exports/7daa47b6-efda-4a38-8274-f74892187a27.pdf
?? data/exports/7e329f21-b86e-4ad6-948a-e545443daeb4.pdf
?? data/exports/7f1db348-9777-4c09-80c1-307fa867ac47.pdf
?? data/exports/8218e08b-3611-41c3-b084-7126a95de518.pdf
?? data/exports/8347929a-257f-4ecf-9588-5047a2209569.pdf
?? data/exports/8431f73b-b5f3-482f-8046-709683aabdb4.pdf
?? data/exports/8489990e-d10a-4300-97a4-7c09f90d4912.pdf
?? data/exports/85add5d0-50a2-45f2-9a77-3d41e59ff898.pdf
?? data/exports/87bf811e-34be-4ce6-bac0-a86693c574c8.pdf
?? data/exports/88a35518-bd15-435a-82e8-9487844c2e52.pdf
?? data/exports/8996e181-984a-451b-a4ab-1a6c96ab54d4.pdf
?? data/exports/8b7d95ac-7e44-4765-9b7b-f1abd0dcd5e6.pdf
?? data/exports/8d2ecff5-736c-4710-a308-cc7dd16c4209.pdf
?? data/exports/8e05396f-afe5-478c-9dc4-9c835e3bf9e2.pdf
?? data/exports/8f634c6f-3735-4d85-b9b0-dc2bccf46ac0.pdf
?? data/exports/908b5e0d-4443-43d9-8d35-c1d5b1f688d5.pdf
?? data/exports/95f30f10-de78-4c7b-bb12-b56e158ddaf3.pdf
?? data/exports/99000162-93c1-4abe-b20f-53371e2fabfd.pdf
?? data/exports/9982ed3a-9bcc-41ad-a00b-c5082d4b0f7f.pdf
?? data/exports/99f1a52f-fbd0-47e6-8333-c0088ca99eaa.pdf
?? data/exports/9a46ab8d-0878-418f-8c71-01306870ac84.pdf
?? data/exports/9a5ac948-b0f0-4ed8-b32b-90c0340267d3.pdf
?? data/exports/a05b82db-0e4f-4f3d-b285-146c6c8bcc79.pdf
?? data/exports/a2b69c65-000d-462d-9a94-bbfda5602c47.pdf
?? data/exports/a2e90c2b-7f2b-498c-be7a-eafb5597fe86.pdf
?? data/exports/a41ca988-08c2-4d24-a2cb-92e5291f7385.pdf
?? data/exports/a46bf3c9-5730-4265-8967-f672990b19e7.pdf
?? data/exports/a4fc55fb-8664-42a1-8f8d-53f4f29487ac.pdf
?? data/exports/a50cb104-09f3-459f-bab9-6a42c0ed8e07.pdf
?? data/exports/a6c65f7e-f5af-41b4-9002-c363236c05af.pdf
?? data/exports/a9cff384-d840-4dbe-8d25-006f63d6a6ef.pdf
?? data/exports/acd21bc6-3a6e-4876-a7ae-792017a493da.pdf
?? data/exports/ad77aae8-db6c-4cea-94df-af6efe2ce6bc.pdf
?? data/exports/aeae8945-4f16-4c11-b513-23790ea957ca.pdf
?? data/exports/af3b98f3-9e3a-43bb-9520-978d71636692.pdf
?? data/exports/b1856cd6-e188-4cc0-a864-449e4b3fe58a.pdf
?? data/exports/b1c7cb06-691f-4870-a958-a75150933e3b.pdf
?? data/exports/b2738423-8b1b-46b9-9569-9d7de228b5cf.pdf
?? data/exports/b5d41cda-56ba-46b8-970f-c33f3d846ea1.pdf
?? data/exports/b647a08d-21ac-4cc7-b5d0-980c82324b0d.pdf
?? data/exports/b67afe9b-5622-4b7e-a980-198b12c6030a.pdf
?? data/exports/b82b2e35-23a0-472d-8c08-f50f45df95a1.pdf
?? data/exports/b85f8628-ab6f-4294-8880-7bfb136271bd.pdf
?? data/exports/b8c4717d-cc11-4c6f-a07e-ad0ff6cbf398.pdf
?? data/exports/bab67a00-979a-483f-90b3-7f3d65d8f862.pdf
?? data/exports/bc7038f1-0ffe-4b11-ac75-4a61c42fce23.pdf
?? data/exports/beecd88f-d0a2-486d-997d-bd77e289e821.pdf
?? data/exports/c0d678a3-5623-410f-8e86-bccf576852f8.pdf
?? data/exports/c2b0e796-d027-4b06-b0b5-da1966ec3812.pdf
?? data/exports/c4eb651d-070e-4f3c-9da2-079616b7be03.pdf
?? data/exports/c545f43e-1226-4636-906c-3b074ea8e69d.pdf
?? data/exports/c574277d-9834-4dbd-9f7e-69daaa3e9f15.pdf
?? data/exports/c5ec321a-e83d-4312-998f-cf42dfef8e2c.pdf
?? data/exports/c6557482-c291-4e92-8391-304c88908040.pdf
?? data/exports/c8e54ac5-f8a3-4cae-98e0-cfc1718d2494.pdf
?? data/exports/c957f3f2-854c-42f0-9eca-3fef5542e94a.pdf
?? data/exports/ca0fbedf-82c6-4b34-99ce-54e84eea1787.pdf
?? data/exports/cabc90ab-b85f-474e-a022-6d905895c868.pdf
?? data/exports/cc4943b6-a288-4ccc-8718-963b98121013.pdf
?? data/exports/cd7ca4cb-8223-4750-b094-10f9d20cd1c4.pdf
?? data/exports/cef6a5d5-4f39-48b6-b4f9-482efdf5a676.pdf
?? data/exports/d02056d9-e88c-4ced-8a02-4cbfdac928ce.pdf
?? data/exports/d0fcb660-cca8-4117-be55-697f058de1ea.pdf
?? data/exports/d7b724aa-a3bd-450d-b77d-3f51c298e662.pdf
?? data/exports/d837e4ed-5f94-4a03-843d-a78d916b24e8.pdf
?? data/exports/d95034d7-8214-4dc6-942a-be753ed3fd52.pdf
?? data/exports/db841000-4b3d-44b3-a989-add4086205a8.pdf
?? data/exports/dfdaf202-bbb2-41b1-b71d-7f29913b68a9.pdf
?? data/exports/e082eea1-78b6-449a-a3c5-94496deb72b4.pdf
?? data/exports/e2039995-e794-44e2-8940-b29748375b96.pdf
?? data/exports/e2f15b51-23c8-42cb-b44c-79151af0fba9.pdf
?? data/exports/e3e4ef49-53a3-4bd8-ad09-109dc2961ca5.pdf
?? data/exports/e55b0581-fc1d-47bc-ae88-8a8daa9735c6.pdf
?? data/exports/e5775a0c-a0de-45b4-ae4c-f086b6c59e57.pdf
?? data/exports/e5d036f3-55c6-433e-99d6-ebea0d7c23e5.pdf
?? data/exports/e5f5d7e8-f7ab-4200-a1fa-076107cf5bc1.pdf
?? data/exports/e8246459-0e59-48c7-ac30-34a6a2db0226.pdf
?? data/exports/e943365e-91df-4c51-95fc-834dd706a83d.pdf
?? data/exports/eaef7710-1a3c-4d79-b270-2ad0db76cfcb.pdf
?? data/exports/eb8caccd-00ba-4f8f-a98f-ade087e113e4.pdf
?? data/exports/ebc3bd59-5f21-4be6-bbd3-cd2d7f56f82a.pdf
?? data/exports/eccc7ccd-0e39-4088-996a-ee076c32df66.pdf
?? data/exports/ed96abce-2bfe-4242-aabc-c0d1e30386e8.pdf
?? data/exports/eda6b310-e9b3-46e7-9923-f692de1f48c2.pdf
?? data/exports/edb2f5ac-4926-45e5-975e-03f39d39c94f.pdf
?? data/exports/ede78d6e-c80e-4fa4-8575-6baf9ae15e2d.pdf
?? data/exports/f0ddb925-bd2f-4ebe-8f92-5b094165e7e5.pdf
?? data/exports/f105bb24-fb93-47e4-a794-337a3485071e.pdf
?? data/exports/f2316ca5-b8be-425a-83b2-8cdebf7f9296.pdf
?? data/exports/f7521f42-d16c-4a42-84f4-4916120f5e66.pdf
?? data/exports/f813998b-ca71-4528-8800-c0ef7dcfa225.pdf
?? data/exports/f940c9bd-2a49-40df-8308-7acba2308a36.pdf
?? data/exports/fa52183a-ccbd-4eb4-af48-b377527a545e.pdf
?? data/exports/fb570e67-d33a-4c3f-9d91-7b3e44293eab.pdf
?? data/exports/fbeeb46d-e2e3-4426-bc8d-a0155aaf17c6.pdf
?? data/exports/ffb3c0dc-ff5d-4380-8df2-fd62b42537aa.pdf
?? docs/ACCEPTANCE_MATRIX.md
?? docs/CLI_BACKUP_RESTORE.md
?? docs/DATABASE_MIGRATIONS.md
?? docs/DEPLOYMENT.md
?? docs/DOCUMENTATION_INDEX.md
?? docs/IMPLEMENTATION_STATUS.md
?? docs/INSTALLATION.md
?? docs/MASTER_ROADMAP.md
?? docs/MILESTONE_7_PRODUCT_ROADMAP.md
?? docs/OPERATIONS_RUNBOOK.md
?? docs/RECOVERY.md
?? docs/REQUIREMENTS_TRACEABILITY.md
?? docs/SUPPORTED_ENVIRONMENTS.md
?? docs/UPGRADE.md
?? docs/USER_GUIDE_BACKUP_RESTORE.md
?? docs/architecture/AI-ISO27001_System_Architecture_Milestone_6.md
?? docs/architecture/AI_PIPELINE.md
?? docs/architecture/ARCHITECTURE.md
?? docs/architecture/ASSESSMENT_SNAPSHOT_EXPORT_ARCHITECTURE.md
?? docs/architecture/AUTOMATION_ENGINE_SPECIFICATION.md
?? docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md
?? docs/architecture/DATABASE.md
?? docs/architecture/DOCUMENT_CLASSIFICATION.md
?? docs/architecture/MILESTONE_7_AI_PIPELINE.md
?? docs/architecture/MILESTONE_7_DATA_AND_TRACEABILITY_MODEL.md
?? docs/architecture/MILESTONE_7_TARGET_ARCHITECTURE.md
?? docs/architecture/PASSAGE_EVIDENCE_SNAPSHOT_PROVENANCE_DESIGN.md
?? docs/architecture/PASSAGE_EVIDENCE_TRACEABILITY.md
?? docs/architecture/PASSAGE_RETRIEVAL.md
?? docs/architecture/PHASE1_SPECIFICATION.md
?? docs/architecture/PHASE2_SPECIFICATION.md
?? docs/architecture/PHASE3_SPECIFICATION.md
?? docs/architecture/PHASE6_OVERVIEW.md
?? docs/architecture/PHASE6_OVERVIEW_R2_VALIDATION_REPORT.md
?? docs/architecture/SECURITY.md
?? docs/architecture/TASK_6.6.2_EXTERNAL_INPUT_DESIGN.md
?? docs/architecture/TASK_6.6.2_R1_CORRECTION_REPORT.md
?? docs/architecture/TASK_7_2_IMPLEMENTATION_PLAN.md
?? docs/architecture/TESTING.md
?? docs/architecture/WORKSPACE_JOURNEY_ARCHITECTURE.md
?? docs/architecture/WORKSPACE_JOURNEY_CONTRACTS.md
?? docs/architecture/decisions/0001-python-native-automation-core.md
?? docs/architecture/decisions/0002-core-service-layer-separation.md
?? docs/architecture/decisions/0003-rbac-outside-generic-core.md
?? docs/architecture/decisions/0004-sequential-execution.md
?? docs/architecture/decisions/0005-persistence-observer.md
?? docs/architecture/decisions/0006-executor-per-run.md
?? docs/architecture/decisions/0007-transactional-persistence-observer.md
?? docs/architecture/decisions/0008-observer-error-isolation.md
?? docs/architecture/decisions/0009-recovery-without-reexecution.md
?? docs/architecture/decisions/README.md
?? docs/deployment/BACKUP_RESTORE_POLICY.md
?? docs/deployment/CONFIGURATION.md
?? docs/deployment/OPERATIONAL_DIAGNOSTICS.md
?? docs/guides/AUTOMATION_CENTER_GUIDE.md
?? docs/guides/WORKFLOW_EXECUTION.md
?? docs/guides/WORKFLOW_HISTORY_AND_RECOVERY.md
?? docs/operations/BACKUP_RESTORE_RUNBOOK.md
?? docs/reports/MILESTONE_7_7_ACCEPTANCE_SIGN_OFF.md
?? docs/reports/TASK_6.2.1_SEMANTIC_ANALYSIS_ENGINE_REPORT.md
?? docs/reports/TASK_6.2.2_FINDINGS_EVIDENCE_ENGINE_REPORT.md
?? docs/reports/TASK_6.2.3_HUMAN_REVIEW_REPORT.md
?? docs/reports/TASK_6.2.4_DOCUMENT_PROVENANCE_REPORT.md
?? docs/reports/TASK_6.2.5_ASSESSMENT_REPORT_ENGINE_REPORT.md
?? docs/reports/TASK_6.2.6_ASSESSMENT_REPORT_EXPORT_ENGINE_REPORT.md
?? docs/reports/TASK_6.2.7_END_TO_END_ASSESSMENT_PIPELINE_VALIDATION_REPORT.md
?? docs/reports/TASK_6.3.1_RISK_ASSESSMENT_TREATMENT_ENGINE_REPORT.md
?? docs/reports/TASK_6.3.2_RISK_TREATMENT_MONITORING_REPORT.md
?? docs/reports/TASK_6.3.3_TEST_INFRASTRUCTURE_STABILIZATION_REPORT.md
?? docs/reports/TASK_6.3.4_PRODUCT_UI_BROWSER_E2E_EXPORT_REPORT.md
?? docs/reports/TASK_6_3_8_STAGE_3_FINAL_E2E_VERIFICATION_AND_CLOSURE.md
?? docs/reports/TASK_6_4_1_STAGE_1_CONFIGURATION_RECONCILIATION.md
?? docs/reports/TASK_6_4_1_STAGE_2_CONFIGURATION_SAFETY_VALIDATION.md
?? docs/reports/TASK_6_4_1_STAGE_3_RUNTIME_CONFIGURATION_STARTUP_VERIFICATION.md
?? docs/reports/TASK_6_4_1_STAGE_4_FINAL_CONFIGURATION_CLOSURE.md
?? docs/reports/TASK_6_4_2_STAGE_0_OPERATIONAL_DIAGNOSTICS_OBSERVABILITY_DISCOVERY.md
?? docs/reports/TASK_6_4_2_STAGE_1_OPERATIONAL_LOGGING_BASELINE.md
?? docs/reports/TASK_6_4_2_STAGE_2_END_TO_END_CORRELATION.md
?? docs/reports/TASK_6_4_2_STAGE_3_OPERATIONAL_DIAGNOSTICS.md
?? docs/reports/TASK_6_4_2_STAGE_4_FINAL_VERIFICATION_AND_CLOSURE.md
?? docs/reports/TASK_6_4_3_STAGE_0_BACKUP_RESTORE_RECOVERY_DISCOVERY.md
?? docs/reports/TASK_6_4_3_STAGE_1_BACKUP_RESTORE_DESIGN.md
?? docs/reports/TASK_6_4_3_STAGE_2_1_ATOMIC_PUBLICATION_HARDENING.md
?? docs/reports/TASK_6_4_3_STAGE_2_2_ATOMIC_PUBLICATION_HARDENING.md
?? docs/reports/TASK_6_4_3_STAGE_2_SQLITE_DATABASE_BACKUP.md
?? docs/reports/TASK_6_4_3_STAGE_3_1_BACKUP_SET_HARDENING.md
?? docs/reports/TASK_6_4_3_STAGE_3_COMPLETE_BACKUP_SET.md
?? docs/reports/TASK_6_4_3_STAGE_4_1_RESTORE_STAGING.md
?? docs/reports/TASK_6_4_3_STAGE_4_2_1_JOURNAL_ROLLBACK_RELIABILITY.md
?? docs/reports/TASK_6_4_3_STAGE_4_2_2_FAIL_CLOSED_RENAME_INTENT.md
?? docs/reports/TASK_6_4_3_STAGE_4_2_CONTROLLED_ACTIVATION.md
?? docs/reports/TASK_6_4_3_STAGE_4_2_HARDENING.md
?? docs/reports/TASK_6_4_3_STAGE_5_1_ADMIN_BACKUP_RESTORE_CLI.md
?? docs/reports/TASK_6_4_3_STAGE_5_2_BACKUP_RESTORE_WEB_WORKSPACE.md
?? docs/reports/TASK_6_4_3_STAGE_5_3_BACKUP_RESTORE_OPERATIONAL_READINESS.md
?? docs/reports/TASK_6_4_4_DATA_INTEGRITY_LIFECYCLE.md
?? docs/reports/TASK_6_4_5_SECURITY_HARDENING_ACCESS_REVIEW.md
?? docs/reports/TASK_6_4_6_DEPLOYMENT_UPGRADE_READINESS.md
?? docs/reports/TASK_6_4_7_OPERATIONAL_RUNBOOKS_ACCEPTANCE.md
?? docs/reports/TASK_7_0_0_ARCHITECTURE_ROADMAP.md
?? docs/reports/TASK_7_1_2_DOCUMENT_CLASSIFICATION_RETRIEVAL.md
?? docs/reports/TASK_7_2_1_7_2_2_PASSAGE_EVIDENCE_SNAPSHOT_PROVENANCE.md
?? docs/reports/TASK_7_2_1_EVIDENCE_TO_CONTROL_TRACEABILITY.md
?? docs/reports/TASK_7_2_2_D_DISCOVERY_REPORT.md
?? docs/reports/TASK_7_3_1_COMPLIANCE_ASSESSMENT_ENGINE.md
?? docs/reports/TASK_7_3_2_ASSESSMENT_DECISION_LOGIC.md
?? docs/reports/TASK_7_3_3_CRITERION_PROVENANCE_AND_COVERAGE.md
?? docs/reports/TASK_7_4_1_SOA_LIFECYCLE.md
?? docs/reports/TASK_7_6_1_1_PRE_IMPLEMENTATION_ANALYSIS.md
?? docs/reports/TASK_7_6_1_2_APPENDICES/A1_src_iso_assistant_services_asset_inventory_service.py
?? docs/reports/TASK_7_6_1_2_APPENDICES/A2_src_iso_assistant_db_models.py
?? docs/reports/TASK_7_6_1_2_APPENDICES/A3_ui_asset_inventory.py
?? docs/reports/TASK_7_6_1_2_APPENDICES/T1_tests_integration_services_test_asset_transaction_integrity.py
?? docs/reports/TASK_7_6_1_2_APPENDICES/T2_tests_unit_reports_test_report_snapshot_7_6_1.py
?? docs/reports/TASK_7_6_1_2_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_1_2_PRE_IMPLEMENTATION_ANALYSIS.md
?? docs/reports/TASK_7_6_2_1_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_1_IMPLEMENTATION_PLAN.md
?? docs/reports/TASK_7_6_2_1_WORKSPACE_DISCOVERY_REPORT.md
?? docs/reports/TASK_7_6_2_2_A_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_2_A_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_6_2_2_B_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_2_B_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_6_2_2_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_2_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_6_2_3_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_3_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_6_2_4_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_4_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_6_2_5_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_5_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES.zip
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A10_ui_auth.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A1_src_iso_assistant_asset___init__.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A2_src_iso_assistant_asset_contracts.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A3_src_iso_assistant_services_asset_inventory_service.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A4_ui_asset_inventory.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A5_src_iso_assistant_constants.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A6_src_iso_assistant_db_models.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A7_src_iso_assistant_reports_contracts.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A8_src_iso_assistant_reports_export_renderers.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A9_src_iso_assistant_services_assessment_report_service.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/M1_src_iso_assistant_db_migrations.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T1_tests_integration_services_test_asset_inventory_service.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T2_tests_integration_services_test_asset_remediation_service.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T3_tests_unit_reports_test_report_snapshot_7_6_1.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T4_tests_unit_test_migrations.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T5_tests_unit_test_migration_and_safety.py
?? docs/reports/TASK_7_6_CONSOLIDATED_AUDIT_REPORT.md
?? docs/reports/TASK_7_7_1_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_1_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_7_2_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_3_AUDIT_REPORT.md
?? docs/reports/TASK_7_7_4/APPENDICES/git_verification.md
?? docs/reports/TASK_7_7_4/APPENDICES/session_state_inventory.md
?? docs/reports/TASK_7_7_4/AUDIT/TASK_7_7_2_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_4/AUDIT/TASK_7_7_3_AUDIT_REPORT.md
?? docs/reports/TASK_7_7_4/SOURCE_CODE/project_service.py
?? docs/reports/TASK_7_7_4/SOURCE_CODE/ui_auth.py
?? docs/reports/TASK_7_7_4/SOURCE_CODE/ui_navigation.py
?? docs/reports/TASK_7_7_4/TASK_7_7_4_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_4/TESTS/test_navigation_targets.py
?? docs/reports/TASK_7_7_4/TESTS/test_project_service.py
?? docs/reports/TASK_7_7_4/TEST_RESULTS/test_run.md
?? docs/reports/TASK_7_7_4_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_4_SOURCE_CODE_AND_AUDIT_PACKAGE.md
?? docs/reports/TASK_7_7_5_FINAL_ACCEPTANCE_AUDIT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/APPENDICES/DOCUMENT_SOURCE_INDEX.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/APPENDICES/GIT_WORKING_TREE_VERIFICATION.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/APPENDICES/SOURCE_AND_TEST_INVENTORY.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/AUDIT_PACKAGE_COMPLETENESS.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/D1_D4_FINAL_RECONCILIATION.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/D2_B_RESIDUAL_RISK.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/D3_B_RESIDUAL_RISK.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/ENVIRONMENT_LIMITATIONS.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/H_FINAL_EVIDENCE_CLASSIFICATION.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/MASTER_ACCEPTANCE_MATRIX.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/TEST_EVIDENCE_RECONCILIATION.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_B_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_C_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_D_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_E_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_F_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_G_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_H_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_I_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/MILESTONE_7_8_ARCHITECTURE_PLAN.md
?? docs/reports/milestone_7_8/MILESTONE_7_8_RISK_REGISTER.md
?? docs/reports/milestone_7_8/MILESTONE_7_8_TASK_ROADMAP.md
?? docs/reports/milestone_7_8/MILESTONE_7_8_VERIFICATION_STRATEGY.md
?? docs/reports/milestone_7_8/MILESTONE_7_8_WORKSTREAMS.md
?? docs/reports/milestone_7_8/TASK_7_8_0_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/TASK_7_8_1_ARCHITECTURE_DECISIONS.md
?? docs/reports/milestone_7_8/TASK_7_8_1_AUDIT_EVIDENCE.md
?? docs/reports/milestone_7_8/TASK_7_8_1_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_ARCHITECTURE_DECISIONS.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_MIGRATION_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_MIGRATION_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_REPORT.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_SOURCE_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_TEST_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_VERIFICATION_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_SOURCE_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_TEST_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_VERIFICATION_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_2_AUDIT_BUNDLE_REPORT.md
?? docs/reports/milestone_7_8/TASK_7_8_2_COMPLETE_AUDIT_BUNDLE.md
?? docs/reports/milestone_7_8/TASK_7_8_2_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/TASK_7_8_2_SOURCE_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_2_TEST_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_2_VERIFICATION_APPENDIX.md
?? docs/reports/milestone_7_8/audit_appendices/A10_test_workflow_persistence.py
?? docs/reports/milestone_7_8/audit_appendices/A11_test_workflow_recovery_service.py
?? docs/reports/milestone_7_8/audit_appendices/A12_test_diagnostics_service.py
?? docs/reports/milestone_7_8/audit_appendices/A13_test_automation_service.py
?? docs/reports/milestone_7_8/audit_appendices/A14_test_iso_document_processing_workflow.py
?? docs/reports/milestone_7_8/audit_appendices/A15_test_database_backup_service.py
?? docs/reports/milestone_7_8/audit_appendices/A1_db_models.py
?? docs/reports/milestone_7_8/audit_appendices/A2_db_migrations.py
?? docs/reports/milestone_7_8/audit_appendices/A3_project_service.py
?? docs/reports/milestone_7_8/audit_appendices/A4_test_project_integrity.py
?? docs/reports/milestone_7_8/audit_appendices/A5_test_project_service.py
?? docs/reports/milestone_7_8/audit_appendices/A6_test_automation_center_service.py
?? docs/reports/milestone_7_8/audit_appendices/A7_test_document_intelligence_service.py
?? docs/reports/milestone_7_8/audit_appendices/A8_test_passage_evidence_service.py
?? docs/reports/milestone_7_8/audit_appendices/A9_test_workflow_history_and_concurrency.py
?? docs/reports/milestone_7_8/audit_appendices/B1_git_status.txt
?? docs/reports/milestone_7_8/audit_appendices/B2_git_diffstat.txt
?? docs/reports/milestone_7_8/audit_appendices/C1_targeted_tests.txt
?? docs/reports/milestone_7_8/audit_appendices/C2_full_regression.txt
?? docs/reports/milestone_7_8/audit_appendices/C3_env_failures.txt
?? docs/reports/milestone_7_8/audit_appendices/D1_inspection.txt
?? docs/reports/milestone_7_8/audit_appendices/D2_classification.txt
?? docs/reports/milestone_7_8/r1_appendices/B1_git_status.txt
?? docs/reports/milestone_7_8/r1_appendices/B2_git_diffstat.txt
?? docs/reports/milestone_7_8/r1_appendices/C1_targeted.txt
?? docs/reports/milestone_7_8/r1_appendices/C2_full.txt
?? docs/reports/milestone_7_8/r1_appendices/D1_migration_index.txt
?? docs/reports/milestone_7_8/r1_appendices/D2_classification.txt
?? docs/reports/milestone_7_8/r1_appendices/D3_baseline.txt
?? docs/reports/milestone_7_8/r1_appendices/R1_A1_project_service.py
?? docs/reports/milestone_7_8/r1_appendices/R1_A2_db_migrations.py
?? docs/reports/milestone_7_8/r1_appendices/R1_A3_test_project_service.py
?? docs/reports/milestone_7_8/r1_appendices/R1_A4_test_project_integrity.py
?? docs/reports/milestone_7_8/r1_appendices/R1_A5_verification_strategy.md
?? docs/reports/milestone_7_8/r1_appendices/R1_A6_r1_architecture_decisions.md
?? docs/reports/milestone_7_8/r1_appendices/R1_A7_r1_completion_report.md
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_A1_db_models.py
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_A2_db_migrations.py
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_A3_project_service.py
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_A4_test_project_service.py
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_A5_test_project_integrity.py
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_B1_git_status_before.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_B2_git_status_after.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_B3_git_status_final.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_C1_targeted_rerun.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_D1_archive_inventory.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_D2_archive_hashes.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_D3_migration_index.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_D4_classification.txt
?? docs/reports/milestone_7_8/task_7_8_2_appendices/A1_ui_runtime.py
?? docs/reports/milestone_7_8/task_7_8_2_appendices/A2_ui_context.py
?? docs/reports/milestone_7_8/task_7_8_2_appendices/A3_ui_auth.py
?? docs/reports/milestone_7_8/task_7_8_2_appendices/A4_test_runtime.py
?? docs/reports/milestone_7_8/task_7_8_2_appendices/A5_test_context.py
?? docs/reports/milestone_7_8/task_7_8_2_appendices/B1_git_status_final.txt
?? docs/reports/milestone_7_8/task_7_8_2_appendices/B2_git_diffstat.txt
?? docs/reports/milestone_7_8/task_7_8_2_appendices/C1_full_regression.txt
?? docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_COMPLETE_AUDIT_BUNDLE.md
?? docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_GIT_PRESERVATION.md
?? docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_SHA256_MANIFEST.txt
?? docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_SOURCE_APPENDIX.md
?? docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_TEST_APPENDIX.md
?? docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_VERIFICATION_APPENDIX.md
?? docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A1_ui_runtime.py
?? docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A2_ui_context.py
?? docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A3_ui_auth.py
?? docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A4_ui_navigation.py
?? docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A5_test_runtime.py
?? docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A6_test_context.py
?? docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A7_test_navigation_targets.py
?? docs/reports/milestone_7_8/task_7_8_2_r1/appendices/C1_targeted.txt
?? docs/reports/milestone_7_8/task_7_8_2_r1/appendices/C2_full_regression.txt
?? docs/reports/milestone_7_8/task_7_8_2_r1/appendices/C3_failure_details.txt
?? docs/reports/milestone_7_8/task_7_8_2_r1/appendices/C4_collect_only.txt
?? docs/reports/milestone_7_8/task_7_8_2_r1/baseline_git_diffstat.txt
?? docs/reports/milestone_7_8/task_7_8_2_r1/baseline_git_name_status.txt
?? docs/reports/milestone_7_8/task_7_8_2_r1/baseline_git_status_short.txt
?? docs/reports/milestone_7_8/task_7_8_2_r1/baseline_untracked.txt
?? docs/reports/milestone_7_8/task_7_8_2_r1/final_git_diffstat.txt
?? docs/reports/milestone_7_8/task_7_8_2_r1/final_git_name_status.txt
?? docs/reports/milestone_7_8/task_7_8_2_r1/final_git_status_short.txt
?? docs/reports/milestone_7_8/task_7_8_2_r1/final_untracked.txt
?? docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_SHA256_MANIFEST.txt
?? docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_SOURCE_APPENDIX.md
?? docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_TEST_APPENDIX.md
?? docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_VERIFICATION_APPENDIX.md
?? docs/reports/milestone_7_8/task_7_8_3/appendices/A1_test_context_isolation.py
?? docs/reports/milestone_7_8/task_7_8_3/appendices/A2_test_project_switch_isolation_apptest.py
?? docs/reports/milestone_7_8/task_7_8_3/appendices/C1_full_regression.txt
?? docs/reports/milestone_7_8/task_7_8_3/appendices/C2_targeted.txt
?? docs/reports/milestone_7_8/task_7_8_3/appendices/C3_apptest.txt
?? docs/reports/milestone_7_8/task_7_8_3/final_git_diffstat.txt
?? docs/reports/milestone_7_8/task_7_8_3/final_git_status_short.txt
?? docs/reports/milestone_7_8/task_7_8_3_r1/C1_git_status_short.txt
?? docs/reports/milestone_7_8/task_7_8_3_r1/C2_git_diffstat.txt
?? docs/reports/milestone_7_8/task_7_8_3_r1/C3_git_name_status.txt
?? docs/reports/milestone_7_8/task_7_8_3_r1/C4_untracked.txt
?? docs/reports/milestone_7_8/task_7_8_3_r1/TASK_7_8_3_R1_RECONCILIATION_REPORT.md
?? docs/reports/milestone_7_8/task_7_8_3_r1/TASK_7_8_3_R1_SHA256_MANIFEST.txt
?? docs/reports/milestone_7_8/task_7_8_3_r1/appendices/A1_collect_only.txt
?? docs/reports/milestone_7_8/task_7_8_3_r1/appendices/A2_new_tests_collect.txt
?? docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B1_TASK_7_8_2_R1_full_regression.txt
?? docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B2_TASK_7_8_2_R1_failure_details.txt
?? docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B3_TASK_7_8_2_R1_collect_only.txt
?? docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B4_TASK_7_8_3_full_regression.txt
?? docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B5_TASK_7_8_3_targeted.txt
?? docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B6_TASK_7_8_3_apptest.txt
?? docs/reports/milestone_7_8/task_7_8_3_r2/SHA256_MANIFEST.txt
?? docs/reports/milestone_7_8/task_7_8_3_r2/TASK_7_8_3_R2_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A1_COLLECTED_NODE_IDS.txt
?? docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A2_FULL_REGRESSION_NODE_IDS.txt
?? docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A3_NODE_ID_COMPARISON.txt
?? docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A4_DISCREPANCY_ANALYSIS.md
?? docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A5_RAW_EVIDENCE_REFERENCES.txt
?? docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B1_git_status_before.txt
?? docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B2_git_diffstat_before.txt
?? docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B3_untracked_before.txt
?? docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B5_git_status_after.txt
?? docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B6_git_diffstat_after.txt
?? docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B7_untracked_after.txt
?? docs/reports/milestone_7_8/task_7_8_3_r2/appendices/C1_collect_verbose.txt
?? docs/reports/milestone_7_8/task_7_8_3_r2/appendices/C2_module_level_skips.txt
?? docs/reports/milestone_7_8/task_7_8_4/SHA256_MANIFEST.txt
?? docs/reports/milestone_7_8/task_7_8_4/TASK_7_8_4_ARCHITECTURE.md
?? docs/reports/milestone_7_8/task_7_8_4/TASK_7_8_4_COMPLETE_AUDIT_BUNDLE.md
?? docs/reports/milestone_7_8/task_7_8_4/TASK_7_8_4_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/task_7_8_4/appendices/B1_git_status_before.txt
?? docs/reports/milestone_7_8/task_7_8_4/appendices/B2_git_status_after.txt
?? docs/reports/milestone_7_8/task_7_8_4/appendices/B3_git_diffstat_after.txt
?? docs/reports/milestone_7_8/task_7_8_4/appendices/B4_git_name_status_after.txt
?? docs/reports/milestone_7_8/task_7_8_4/appendices/B5_untracked_after.txt
?? docs/reports/milestone_7_8/task_7_8_4/appendices/C1_targeted_tests.txt
?? docs/reports/milestone_7_8/task_7_8_4/appendices/C2_git_diff_check.txt
?? docs/reports/milestone_7_8/task_7_8_4/appendices/C3_ruff_attempt.txt
?? docs/reports/milestone_7_8/task_7_8_4/appendices/C4_actual_evaluation.txt
?? docs/reports/milestone_7_8/task_7_8_4/appendices/S1_verification___init__.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/S2_verification_status.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/S3_verification_commands.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/S4_verification_catalog.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/S5_verification_capabilities.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/S6_verification_result.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/S7_verification_classifier.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/S8_verification_evaluator.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/S9_verification_regression.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/T1_test_catalog.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/T2_test_capabilities.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/T3_test_result.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/T4_test_classifier.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/T5_test_evaluator.py
?? docs/reports/milestone_7_8/task_7_8_4/appendices/T6_test_regression.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/SHA256_MANIFEST.txt
?? docs/reports/milestone_7_8/task_7_8_4_r1/TASK_7_8_4_R1_ARCHITECTURE.md
?? docs/reports/milestone_7_8/task_7_8_4_r1/TASK_7_8_4_R1_AUDIT_SUPPLEMENT.md
?? docs/reports/milestone_7_8/task_7_8_4_r1/TASK_7_8_4_R1_COMPLETE_AUDIT_BUNDLE.md
?? docs/reports/milestone_7_8/task_7_8_4_r1/TASK_7_8_4_R1_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/task_7_8_4_r1/TASK_7_8_4_R1_COMPONENT_REVIEW.md
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B1_git_status_before.txt
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B2_git_status_after.txt
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B3_git_diffstat_after.txt
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B4_git_name_status_after.txt
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B5_untracked_after.txt
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/C1_targeted_tests.txt
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/C2_git_diff_check.txt
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/C3_ruff_attempt.txt
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/C4_actual_evaluation.txt
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S1_verification___init__.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S2_verification_status.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S3_verification_commands.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S4_verification_catalog.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S5_verification_capabilities.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S6_verification_result.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S7_verification_classifier.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S8_verification_evaluator.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S9_verification_regression.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T1_test_catalog.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T2_test_capabilities.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T3_test_result.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T4_test_classifier.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T5_test_evaluator.py
?? docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T6_test_regression.py
?? docs/reports/milestone_7_8/task_7_8_4_r2/SHA256_MANIFEST.txt
?? docs/reports/milestone_7_8/task_7_8_4_r2/SOURCE_APPENDIX_01.md
?? docs/reports/milestone_7_8/task_7_8_4_r2/SOURCE_CODE_FOR_INDEPENDENT_AUDIT.md
?? docs/reports/milestone_7_8/task_7_8_4_r2/SOURCE_COLLECTION_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_ARCHITECTURE_DELTA.md
?? docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_COMPLETE_AUDIT_BUNDLE.md
?? docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_FINDINGS_REGISTER.md
?? docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_GIT_STATE.md
?? docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_SOURCE_INVENTORY.md
?? docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_TEST_EVIDENCE.md
?? docs/reports/milestone_7_8/task_7_8_4_r2/TEST_APPENDIX_01.md
?? docs/reports/milestone_7_8/task_7_8_4_r3/SHA256_MANIFEST.txt
?? docs/reports/milestone_7_8/task_7_8_4_r3/SOURCE_APPENDIX_01.md
?? docs/reports/milestone_7_8/task_7_8_4_r3/T2_unit.log
?? docs/reports/milestone_7_8/task_7_8_4_r3/T3_integration.log
?? docs/reports/milestone_7_8/task_7_8_4_r3/T4_full.log
?? docs/reports/milestone_7_8/task_7_8_4_r3/T5_diffcheck.log
?? docs/reports/milestone_7_8/task_7_8_4_r3/T6_ruff.log
?? docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_ARCHITECTURE_DELTA.md
?? docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_COMPLETE_AUDIT_BUNDLE.md
?? docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_FINDINGS_REGISTER.md
?? docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_GIT_STATE.md
?? docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_SOURCE_INVENTORY.md
?? docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_TEST_EVIDENCE.md
?? docs/reports/milestone_7_8/task_7_8_4_r3/TEST_APPENDIX_01.md
?? docs/reports/milestone_7_8/task_7_8_4_r4/E2_evaluator.json
?? docs/reports/milestone_7_8/task_7_8_4_r4/F1_targeted.log
?? docs/reports/milestone_7_8/task_7_8_4_r4/F2_full.log
?? docs/reports/milestone_7_8/task_7_8_4_r4/F2_integration.log
?? docs/reports/milestone_7_8/task_7_8_4_r4/F2_unit.log
?? docs/reports/milestone_7_8/task_7_8_4_r4/F3_diffcheck.log
?? docs/reports/milestone_7_8/task_7_8_4_r4/F3_ruff.log
?? docs/reports/milestone_7_8/task_7_8_4_r4/SHA256_MANIFEST.txt
?? docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_COMMAND_LOG.md
?? docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_COMPLETE_AUDIT_BUNDLE.md
?? docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_ENVIRONMENT_LIMITATIONS.md
?? docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_FINDINGS_REGISTER.md
?? docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_GATE_ASSESSMENT.md
?? docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_GIT_STATE.md
?? docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_REGRESSION_RECONCILIATION.md
?? docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_SOURCE_CODE_APPENDIX.md
?? docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_SOURCE_MANIFEST.md
?? docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_TEST_EVIDENCE.md
?? docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T1_targeted.log
?? docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_full.log
?? docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_integration.log
?? docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_unit.log
?? docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T3_diffcheck.log
?? docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T3_ruff.log
?? docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_COMPLETE_BUNDLE.md
?? docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_DIFFS.md
?? docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_GIT_STATE.md
?? docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_MANIFEST.txt
?? docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_REPORT.md
?? docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_TESTS.md
?? docs/reports/milestone_7_8/task_7_8_4_r5/BUNDLE_SHA256.txt
?? docs/reports/milestone_7_8/task_7_8_4_r5/T1_targeted.log
?? docs/reports/milestone_7_8/task_7_8_4_r5/T2_unit.log
?? docs/reports/milestone_7_8/task_7_8_4_r5/T3_integration.log
?? docs/reports/milestone_7_8/task_7_8_4_r5/T4_full.log
?? docs/reports/milestone_7_8/task_7_8_4_r5/T5_diffcheck.log
?? docs/reports/milestone_7_8/task_7_8_4_r5/T6_ruff.log
?? docs/reports/milestone_7_8/task_7_8_4_r5/T7_manifest_check.txt
?? docs/reports/milestone_7_8/task_7_8_4_r5/T7_result.txt
?? docs/reports/milestone_7_8/task_7_8_4_r5/T7_verify_package.py
?? docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_COMPLETE_BUNDLE.md
?? docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_DIFFS.md
?? docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_GIT_STATE.md
?? docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt
?? docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_REPORT.md
?? docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_TESTS.md
?? docs/reports/milestone_7_8/task_7_8_4_r6/BUNDLE_SHA256.txt
?? docs/reports/milestone_7_8/task_7_8_4_r6/T1_targeted.log
?? docs/reports/milestone_7_8/task_7_8_4_r6/T2_capabilities.log
?? docs/reports/milestone_7_8/task_7_8_4_r6/T3_unit.log
?? docs/reports/milestone_7_8/task_7_8_4_r6/T4_integration.log
?? docs/reports/milestone_7_8/task_7_8_4_r6/T5_full.log
?? docs/reports/milestone_7_8/task_7_8_4_r6/T6_diffcheck.log
?? docs/reports/milestone_7_8/task_7_8_4_r6/T7_r5.log
?? docs/reports/milestone_7_8/task_7_8_4_r6/T7_result.txt
?? docs/reports/milestone_7_8/task_7_8_4_r6/T7_verify_package_r6.py
?? docs/reports/milestone_7_8/task_7_8_4_r6/T8_negative.log
?? docs/reports/milestone_7_8/task_7_8_4_r6/T9_ruff.log
?? docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_COMPLETE_BUNDLE.md
?? docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_GIT_STATE.md
?? docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_MANIFEST.txt
?? docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_REMEDIATION_DIFFS.md
?? docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_REMEDIATION_REPORT.md
?? docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_REMEDIATION_TESTS.md
?? docs/reports/task_05_6b_evidence_ui_root_cause_report.md
?? docs/reports/task_05_6b_stabilization_report.md
?? docs/reports/task_6_3_3/01_python_version.txt
?? docs/reports/task_6_3_3/02_pytest_version.txt
?? docs/reports/task_6_3_3/03_pip_list.txt
?? docs/reports/task_6_3_3/04_collect_exit.txt
?? docs/reports/task_6_3_3/04_collect_only.txt
?? docs/reports/task_6_3_3/05_full_exit.txt
?? docs/reports/task_6_3_3/05_full_run.txt
?? docs/reports/task_6_3_3/06_failed_tests.txt
?? docs/reports/task_6_3_3/07_test_files.txt
?? docs/reports/task_6_3_3/08_test_counts_by_file.txt
?? docs/reports/task_6_3_3/09_targeted_after_fixes.txt
?? docs/reports/task_6_3_3/09_targeted_exit.txt
?? docs/reports/task_6_3_3/10_targeted_after_fixes_2.txt
?? docs/reports/task_6_3_3/10_targeted_exit.txt
?? docs/reports/task_6_3_3/11_iso_exit.txt
?? docs/reports/task_6_3_3/11_iso_workflow.txt
?? docs/reports/task_6_3_3/12_iso_exit.txt
?? docs/reports/task_6_3_3/12_iso_workflow_2.txt
?? docs/reports/task_6_3_3/13_ruff_after_fixes.txt
?? docs/reports/task_6_3_3/13_ruff_exit.txt
?? docs/reports/task_6_3_3/14_full_after_fixes.txt
?? docs/reports/task_6_3_3/14_full_exit.txt
?? docs/reports/task_6_3_3/15_isolation_forward.txt
?? docs/reports/task_6_3_3/15_isolation_forward_exit.txt
?? docs/reports/task_6_3_3/16_isolation_reverse.txt
?? docs/reports/task_6_3_3/16_isolation_reverse_exit.txt
?? docs/reports/task_6_3_3/17_isolation_individual.txt
?? docs/reports/task_6_3_3/17_isolation_individual_exit.txt
?? docs/reports/task_6_3_3/18_isolation_repeat.txt
?? docs/reports/task_6_3_3/18_isolation_repeat_exit.txt
?? docs/reports/task_6_3_3/19_git_status.txt
?? docs/reports/task_6_3_3/20_gate1_exit.txt
?? docs/reports/task_6_3_3/20_gate1_unit.txt
?? docs/reports/task_6_3_3/21_gate2_exit.txt
?? docs/reports/task_6_3_3/21_gate2_services.txt
?? docs/reports/task_6_3_3/22_gate3_analysis_automation.txt
?? docs/reports/task_6_3_3/22_gate3_exit.txt
?? docs/reports/task_6_3_3/23_gate4_exit.txt
?? docs/reports/task_6_3_3/23_gate4_reports_risk.txt
?? docs/reports/task_6_3_3/24_gate5_e2e.txt
?? docs/reports/task_6_3_3/24_gate5_exit.txt
?? docs/reports/task_6_3_3/25_full_skip_exit.txt
?? docs/reports/task_6_3_3/25_full_with_skip_reasons.txt
?? docs/reports/task_6_3_3/26_failures_by_file.txt
?? docs/reports/task_6_3_3/27_coverage_exit.txt
?? docs/reports/task_6_3_3/27_full_coverage.txt
?? docs/reports/task_6_3_3/28_failure_classification.csv
?? docs/reports/task_6_3_3/29_ui_rbac.txt
?? docs/reports/task_6_3_3/29_ui_rbac_exit.txt
?? docs/reports/task_6_3_3/30_browser_exit.txt
?? docs/reports/task_6_3_3/30_browser_smoke.txt
?? docs/reports/task_6_3_3/31_e2e_ui_browser.txt
?? docs/reports/task_6_3_3/31_e2e_ui_browser_exit.txt
?? docs/reports/task_6_3_3/32_risk_journey.txt
?? docs/reports/task_6_3_3/32_risk_journey_exit.txt
?? docs/reports/task_6_3_3/33_full_after_6_3_4.txt
?? docs/reports/task_6_3_3/33_full_exit.txt
?? docs/reports/task_6_3_3/34_gate5_e2e_ui.txt
?? docs/reports/task_6_3_3/34_gate5_exit.txt
?? docs/reports/task_6_3_3/35_git_status_6_3_5_baseline.txt
?? docs/reports/task_6_3_3/36_browser_smoke_baseline_6_3_5.txt
?? docs/reports/task_6_3_3/36_browser_smoke_exit.txt
?? docs/reports/task_6_3_5/TASK_6_3_5_BROWSER_USER_JOURNEYS_RBAC_VISUAL_QA_REPORT.md
?? docs/reports/task_6_3_5/screenshots/01_dashboard.png
?? docs/reports/task_6_3_5/screenshots/02_evidence_upload.png
?? docs/reports/task_6_3_5/screenshots/03_workflow_success.png
?? docs/reports/task_6_3_5/screenshots/04_run_detail.png
?? docs/reports/task_6_3_5/screenshots/05_finding_review.png
?? docs/reports/task_6_3_5/screenshots/06_report_detail.png
?? docs/reports/task_6_3_5/screenshots/07_report_exports.png
?? docs/reports/task_6_3_5/screenshots/08_risk_created.png
?? docs/reports/task_6_3_5/screenshots/09_risk_accepted.png
?? docs/reports/task_6_3_5/screenshots/10_invalid_login.png
?? docs/reports/task_6_3_5/screenshots/11_auditor_no_upload.png
?? docs/reports/task_6_3_5/screenshots/12_auditor_risk_denied.png
?? docs/reports/task_6_3_5/screenshots/13_invalid_workflow_input.png
?? docs/reports/task_6_3_5/screenshots/20_persisted_document_selected.png
?? docs/reports/task_6_3_5/screenshots/21_persisted_document_success.png
?? docs/reports/task_6_3_5/screenshots/22_persisted_document_run_detail.png
?? docs/reports/task_6_3_5/screenshots/23_persisted_document_finding.png
?? docs/reports/task_6_3_5/screenshots/24_persisted_document_report.png
?? docs/reports/task_6_3_5/screenshots/30_document_workspace.png
?? docs/reports/task_6_3_5/screenshots/31_workspace_to_finding.png
?? docs/reports/task_6_3_5/screenshots/32_workspace_to_report.png
?? docs/reports/task_6_3_5/screenshots/33_workspace_to_run.png
?? docs/reports/task_6_3_5/screenshots/40_read_only_workspace.png
?? docs/reports/task_6_3_5/streamlit_debug.log
?? docs/reports/task_6_3_6/TASK_6_3_6_STAGE_0_TRACEABILITY_ARCHITECTURE_DISCOVERY.md
?? docs/reports/task_6_3_6/TASK_6_3_6_STAGE_1_TRUSTED_DOCUMENT_CONTEXT_IMPLEMENTATION.md
?? docs/reports/task_6_3_6/TASK_6_3_6_STAGE_2_END_TO_END_VERIFICATION_AND_DATA_INTEGRITY_AUDIT.md
?? docs/reports/task_6_3_7/TASK_6_3_7_DOCUMENT_CENTRIC_WORKSPACE_AND_NAVIGATION_REPORT.md
?? docs/reports/task_6_3_7/TASK_6_3_7_STAGE_1_ARCHITECTURE_DISCOVERY_AND_RELATIONSHIP_MAP.md
?? docs/reports/task_6_3_8/TASK_6_3_8_STAGE_0_OPERATOR_WORKFLOW_DISCOVERY.md
?? docs/reports/task_6_3_8/TASK_6_3_8_STAGE_1_WORKFLOW_STATE_AND_PROGRESS_READ_MODEL.md
?? docs/reports/task_6_3_8/TASK_6_3_8_STAGE_2_WORKSPACE_PROGRESS_UI_INTEGRATION.md
?? docs/reports/task_6_4_1/TASK_6_4_1_STAGE_0_CONFIGURATION_ENVIRONMENT_DEPLOYMENT_DISCOVERY.md
?? docs/reports/task_6_4_2/TASK_6_4_2_STAGE_1_LOGGING_FULL_SOURCES.md
?? docs/reports/task_6_4_2/TASK_6_4_2_STAGE_2_CORRELATION_FULL_SOURCES.md
?? docs/reports/task_6_4_2/TASK_6_4_2_STAGE_3_DIAGNOSTICS_FULL_SOURCES.md
?? docs/reports/task_6_4_2/TASK_6_4_2_STAGE_4_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_0_BACKUP_RESTORE_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_1_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_2_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_3_1_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_3_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_1_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_2_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_2_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_2_UI.md
?? docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_3_TESTS.md
?? docs/reports/task_6_4_5/TASK_6_4_5_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_5/TASK_6_4_5_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_7_1_2/01_CHANGED_FILES.md
?? docs/reports/task_7_1_2/02_TEST_EVIDENCE.md
?? docs/reports/task_7_1_2/03_MIGRATION_CHECK.md
?? docs/reports/task_7_2_1/DOC_01_ARCHITECTURE.md
?? docs/reports/task_7_2_1/SOURCE_01_MODELS.py
?? docs/reports/task_7_2_1/SOURCE_02_MIGRATIONS.py
?? docs/reports/task_7_2_1/SOURCE_03_REPOSITORY.py
?? docs/reports/task_7_2_1/SOURCE_04_CONSTANTS.py
?? docs/reports/task_7_2_1/SOURCE_05_DB_INIT.py
?? docs/reports/task_7_2_1/SOURCE_06_PASSAGE_EVIDENCE_SERVICE.py
?? docs/reports/task_7_2_1/SOURCE_07_DOCUMENT_WORKSPACE_UI.py
?? docs/reports/task_7_2_1/TEST_01_PASSAGE_EVIDENCE_UNIT.py
?? docs/reports/task_7_2_1/TEST_02_PASSAGE_EVIDENCE_INTEGRATION.py
?? docs/reports/task_7_2_1_7_2_2/01_contracts.py
?? docs/reports/task_7_2_1_7_2_2/02_assessment_report_service.py
?? docs/reports/task_7_2_1_7_2_2/03_passage_evidence_service.py
?? docs/reports/task_7_2_1_7_2_2/04_repository.py
?? docs/reports/task_7_2_1_7_2_2/05_export_renderers.py
?? docs/reports/task_7_2_1_7_2_2/06_assessment_reports.py
?? docs/reports/task_7_2_1_7_2_2/07_document_workspace.py
?? docs/reports/task_7_2_1_7_2_2/08_test_snapshot_provenance.py
?? docs/reports/task_7_2_1_7_2_2/09_test_snapshot_provenance_integration.py
?? docs/reports/task_7_2_1_7_2_2/10_test_passage_evidence_service.py
?? docs/reports/task_7_2_1_7_2_2/11_test_export_renderers.py
?? docs/reports/task_7_2_1_7_2_2/12_test_e2e_assessment_pipeline.py
?? docs/reports/task_7_3_1/ASSESSMENT_REPORT_SERVICE_SOURCE.md
?? docs/reports/task_7_3_1/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md
?? docs/reports/task_7_3_1/DB_MIGRATIONS_SOURCE.md
?? docs/reports/task_7_3_1/DB_MODELS_SOURCE.md
?? docs/reports/task_7_3_1/EXPORT_RENDERERS_SOURCE.md
?? docs/reports/task_7_3_1/GAP_ANALYSIS_SERVICE_SOURCE.md
?? docs/reports/task_7_3_1/PASSAGE_EVIDENCE_SERVICE_SOURCE.md
?? docs/reports/task_7_3_1/REPORT_CONTRACTS_SOURCE.md
?? docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_E2E.md
?? docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_REPORT_INTEGRATION.md
?? docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_UNIT.md
?? docs/reports/task_7_3_1/TEST_GAP_ANALYSIS_UNIT.md
?? docs/reports/task_7_3_1/TEST_PASSAGE_EVIDENCE_UNIT.md
?? docs/reports/task_7_3_1/UI_ASSESSMENT_REPORTS_SOURCE.md
?? docs/reports/task_7_3_1/UI_DOCUMENT_WORKSPACE_SOURCE.md
?? docs/reports/task_7_3_2/DECISION_MATRIX.md
?? docs/reports/task_7_3_2/MIGRATION_5.md
?? docs/reports/task_7_3_2/TEST_OUTPUT.md
?? docs/reports/task_7_3_3/ASSESSMENT_REPORT_SERVICE_SOURCE.md
?? docs/reports/task_7_3_3/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md
?? docs/reports/task_7_3_3/DB_MIGRATIONS_SOURCE.md
?? docs/reports/task_7_3_3/DB_MODELS_SOURCE.md
?? docs/reports/task_7_3_3/EXPORT_RENDERERS_SOURCE.md
?? docs/reports/task_7_3_3/REPORT_CONTRACTS_SOURCE.md
?? docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_E2E.md
?? docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_REPORT_INTEGRATION.md
?? docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_UNIT.md
?? docs/reports/task_7_3_3/TEST_CRITERION_PROVENANCE_E2E.md
?? docs/reports/task_7_3_3/TEST_CRITERION_PROVENANCE_UNIT.md
?? docs/reports/task_7_3_3/UI_ASSESSMENT_REPORTS_SOURCE.md
?? docs/reports/task_7_3_3/UI_DOCUMENT_WORKSPACE_SOURCE.md
?? docs/reports/task_7_4_1/ASSESSMENT_REPORT_SERVICE_SOURCE.md
?? docs/reports/task_7_4_1/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md
?? docs/reports/task_7_4_1/DB_MIGRATIONS_SOURCE.md
?? docs/reports/task_7_4_1/DB_MODELS_SOURCE.md
?? docs/reports/task_7_4_1/REPORT_CONTRACTS_SOURCE.md
?? docs/reports/task_7_4_1/SOA_SERVICE_SOURCE.md
?? docs/reports/task_7_4_1/TEST_COMPLIANCE_ASSESSMENT_UNIT.md
?? docs/reports/task_7_4_1/TEST_SOA_ASSESSMENT_INTEGRATION.md
?? docs/reports/task_7_4_1/TEST_SOA_LIFECYCLE_UNIT.md
?? docs/reports/task_7_4_1/UI_SOA_PAGE_SOURCE.md
?? docs/reports/task_7_4_2/TASK_7_4_2_COMPLETION_REPORT.md
?? docs/reports/task_7_4_2/source_appendices/A10_db_migrations.py
?? docs/reports/task_7_4_2/source_appendices/A1_soa_implementation_service.py
?? docs/reports/task_7_4_2/source_appendices/A2_soa_service.py
?? docs/reports/task_7_4_2/source_appendices/A3_soa_models.py
?? docs/reports/task_7_4_2/source_appendices/A4_compliance_assessment_service.py
?? docs/reports/task_7_4_2/source_appendices/A5_assessment_report_service.py
?? docs/reports/task_7_4_2/source_appendices/A6_document_workspace_service.py
?? docs/reports/task_7_4_2/source_appendices/A7_report_contracts.py
?? docs/reports/task_7_4_2/source_appendices/A8_export_renderers.py
?? docs/reports/task_7_4_2/source_appendices/A9_db_models.py
?? docs/reports/task_7_4_2/source_appendices/T1_unit_control_implementation_service.py
?? docs/reports/task_7_4_2/source_appendices/T2_integration_control_implementation_chain.py
?? docs/reports/task_7_4_2/source_appendices/T3_unit_report_snapshot_7_4_2.py
?? docs/reports/task_7_4_2/source_appendices/T4_unit_control_implementation_migration.py
?? docs/reports/task_7_4_3/TASK_7_4_3_COMPLETION_REPORT.md
?? docs/reports/task_7_4_3/source_appendices/A1_soa_implementation_service.py
?? docs/reports/task_7_4_3/source_appendices/A2_ui_control_monitoring.py
?? docs/reports/task_7_4_3/source_appendices/A3_ui_control_monitoring_contracts.py
?? docs/reports/task_7_4_3/source_appendices/A4_ui_auth.py
?? docs/reports/task_7_4_3/source_appendices/T1_unit_control_monitoring_service.py
?? docs/reports/task_7_5_1/TASK_7_5_1_COMPLETION_REPORT.md
?? docs/reports/task_7_5_1/source_appendices/A1_risk_contracts.py
?? docs/reports/task_7_5_1/source_appendices/A2_db_models.py
?? docs/reports/task_7_5_1/source_appendices/A3_db_migrations.py
?? docs/reports/task_7_5_1/source_appendices/A4_risk_assessment_service.py
?? docs/reports/task_7_5_1/source_appendices/A5_soa_implementation_service.py
?? docs/reports/task_7_5_1/source_appendices/A6_assessment_report_service.py
?? docs/reports/task_7_5_1/source_appendices/A7_report_contracts.py
?? docs/reports/task_7_5_1/source_appendices/A8_export_renderers.py
?? docs/reports/task_7_5_1/source_appendices/A9_ui_risk_register.py
?? docs/reports/task_7_5_1/source_appendices/T1_integration_risk_treatment_effectiveness.py
?? docs/reports/task_7_5_1/source_appendices/T2_unit_risk_treatment_migration.py
?? docs/reports/task_7_5_1/source_appendices/T3_unit_report_snapshot_7_5_1.py
?? docs/reports/task_7_5_1/source_appendices/T4_unit_export_renderers.py
?? docs/reports/task_7_5_1/source_appendices/T5_integration_e2e_assessment_pipeline.py
?? docs/reports/task_7_5_2/TASK_7_5_2_COMPLETION_REPORT.md
?? docs/reports/task_7_5_2/source_appendices/A10_ui_risk_register.py
?? docs/reports/task_7_5_2/source_appendices/A1_risk_contracts.py
?? docs/reports/task_7_5_2/source_appendices/A2_db_models.py
?? docs/reports/task_7_5_2/source_appendices/A3_db_migrations.py
?? docs/reports/task_7_5_2/source_appendices/A4_risk_assessment_service.py
?? docs/reports/task_7_5_2/source_appendices/A5_soa_implementation_service.py
?? docs/reports/task_7_5_2/source_appendices/A6_soa_service.py
?? docs/reports/task_7_5_2/source_appendices/A7_report_contracts.py
?? docs/reports/task_7_5_2/source_appendices/A8_assessment_report_service.py
?? docs/reports/task_7_5_2/source_appendices/A9_export_renderers.py
?? docs/reports/task_7_5_2/source_appendices/T1_integration_risk_review_workflow_service.py
?? docs/reports/task_7_5_2/source_appendices/T2_unit_risk_treatment_migration.py
?? docs/reports/task_7_5_3/TASK_7_5_3_COMPLETION_REPORT.md
?? docs/reports/task_7_5_3/source_appendices/A1_risk_contracts.py
?? docs/reports/task_7_5_3/source_appendices/A2_db_models.py
?? docs/reports/task_7_5_3/source_appendices/A3_db_migrations.py
?? docs/reports/task_7_5_3/source_appendices/A4_risk_assessment_service.py
?? docs/reports/task_7_5_3/source_appendices/A5_risk_governance_service.py
?? docs/reports/task_7_5_3/source_appendices/A6_report_contracts.py
?? docs/reports/task_7_5_3/source_appendices/A7_assessment_report_service.py
?? docs/reports/task_7_5_3/source_appendices/A8_export_renderers.py
?? docs/reports/task_7_5_3/source_appendices/A9_ui_risk_register.py
?? docs/reports/task_7_5_3/source_appendices/T1_integration_risk_governance_service.py
?? docs/reports/task_7_5_3/source_appendices/T2_unit_risk_treatment_migration.py
?? docs/reports/task_7_5_3/source_appendices/T3_unit_report_snapshot_7_5_3.py
?? docs/reports/task_7_6_1/TASK_7_6_1_COMPLETION_REPORT.md
?? docs/reports/task_7_6_1/source_appendices.zip
?? docs/reports/task_7_6_1/source_appendices/A1_src_iso_assistant_asset_contracts.py
?? docs/reports/task_7_6_1/source_appendices/A2_src_iso_assistant_asset___init__.py
?? docs/reports/task_7_6_1/source_appendices/A3_src_iso_assistant_services_asset_inventory_service.py
?? docs/reports/task_7_6_1/source_appendices/A4_ui_asset_inventory.py
?? docs/reports/task_7_6_1/source_appendices/A5_constants_asset_enums.py
?? docs/reports/task_7_6_1/source_appendices/A6_models_asset_tables.py
?? docs/reports/task_7_6_1/source_appendices/A7_migrations_asset_inventory.py
?? docs/reports/task_7_6_1/source_appendices/T1_tests_integration_services_test_asset_inventory_service.py
?? docs/reports/task_7_6_1/source_appendices/T2_tests_unit_reports_test_report_snapshot_7_6_1.py
?? docs/reports/task_7_6_1_1/TASK_7_6_1_1_COMPLETION_REPORT.md
?? docs/reports/task_7_6_1_1/source_appendices/A1_src_iso_assistant_services_asset_inventory_service.py
?? docs/reports/task_7_6_1_1/source_appendices/A2_src_iso_assistant_asset_contracts.py
?? docs/reports/task_7_6_1_1/source_appendices/A3_ui_asset_inventory.py
?? docs/reports/task_7_6_1_1/source_appendices/T1_tests_integration_services_test_asset_remediation_service.py
?? docs/reports/task_7_6_2_2_a_appendices/A1_journey_contracts.py
?? docs/reports/task_7_6_2_2_a_appendices/A2_journey_errors.py
?? docs/reports/task_7_6_2_2_a_appendices/A3_journey_orchestrator_service.py
?? docs/reports/task_7_6_2_2_a_appendices/A4_db_models.py
?? docs/reports/task_7_6_2_2_a_appendices/A5_db_migrations.py
?? docs/reports/task_7_6_2_2_a_appendices/A6_constants.py
?? docs/reports/task_7_6_2_2_a_appendices/T1_test_journey_contracts.py
?? docs/reports/task_7_6_2_2_a_appendices/T2_test_journey_transitions.py
?? docs/reports/task_7_6_2_2_a_appendices/T3_test_journey_orchestrator_service.py
?? docs/reports/task_7_6_2_2_a_appendices/T4_test_journey_orchestrator_hardening.py
?? docs/reports/task_7_6_2_2_appendices/A1_journey__init__.py
?? docs/reports/task_7_6_2_2_appendices/A2_journey_contracts.py
?? docs/reports/task_7_6_2_2_appendices/A3_journey_errors.py
?? docs/reports/task_7_6_2_2_appendices/A4_journey_orchestrator_service.py
?? docs/reports/task_7_6_2_2_appendices/T1_test_journey_contracts.py
?? docs/reports/task_7_6_2_2_appendices/T2_test_journey_transitions.py
?? docs/reports/task_7_6_2_2_appendices/T3_test_journey_orchestrator_service.py
?? docs/reports/task_7_6_2_2_b_appendices/D1_stage_sequence.diff.md
?? docs/reports/task_7_6_2_2_b_appendices/D2_j9_risk_gate.diff.md
?? docs/reports/task_7_6_2_2_b_appendices/D3_j6_evidence_gate.diff.md
?? docs/reports/task_7_6_2_2_b_appendices/D4_j8_human_review.diff.md
?? docs/reports/task_7_6_2_2_b_appendices/T1_regression_tests.diff.md
?? docs/reports/task_7_6_2_3_appendices/D1_sidebar.diff.md
?? docs/reports/task_7_6_2_3_appendices/D2_dispatch.diff.md
?? docs/reports/task_7_6_2_3_appendices/D3_helpers.diff.md
?? docs/reports/task_7_6_2_3_appendices/D4_workspace.diff.md
?? docs/reports/task_7_6_2_3_appendices/T1_tests.diff.md
?? docs/reports/task_7_6_2_4_appendices/D1_project_context.diff.md
?? docs/reports/task_7_6_2_4_appendices/D2_start_preselect.diff.md
?? docs/reports/task_7_6_2_4_appendices/D3_open_page_context.diff.md
?? docs/reports/task_7_6_2_4_appendices/D4_helpers.diff.md
?? docs/reports/task_7_6_2_4_appendices/T1_tests.diff.md
?? docs/reports/task_7_6_2_5_appendices/D1_orchestrator_fix.md
?? docs/reports/task_7_6_2_5_appendices/T1_acceptance_run.txt
?? isolation_test.py
?? src/iso_assistant/analysis/__init__.py
?? src/iso_assistant/analysis/analyzer_adapter.py
?? src/iso_assistant/analysis/collector.py
?? src/iso_assistant/analysis/context.py
?? src/iso_assistant/analysis/contracts.py
?? src/iso_assistant/analysis/engine.py
?? src/iso_assistant/analysis/errors.py
?? src/iso_assistant/analysis/findings.py
?? src/iso_assistant/analysis/persistence.py
?? src/iso_assistant/analysis/profile.py
?? src/iso_assistant/asset/__init__.py
?? src/iso_assistant/asset/contracts.py
?? src/iso_assistant/automation/bootstrap.py
?? src/iso_assistant/automation/contracts.py
?? src/iso_assistant/automation/errors.py
?? src/iso_assistant/automation/execution/__init__.py
?? src/iso_assistant/automation/execution/errors.py
?? src/iso_assistant/automation/execution/input_resolver.py
?? src/iso_assistant/automation/execution/observer.py
?? src/iso_assistant/automation/execution/sequential_executor.py
?? src/iso_assistant/automation/execution/state.py
?? src/iso_assistant/automation/registry/__init__.py
?? src/iso_assistant/automation/registry/task_registry.py
?? src/iso_assistant/automation/src.zip
?? src/iso_assistant/automation/tasks/__init__.py
?? src/iso_assistant/automation/tasks/iso27001/__init__.py
?? src/iso_assistant/automation/tasks/iso27001/backup.py
?? src/iso_assistant/automation/tasks/iso27001/document_analysis.py
?? src/iso_assistant/automation/tasks/iso27001/document_chunk.py
?? src/iso_assistant/automation/tasks/iso27001/document_extraction.py
?? src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py
?? src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py
?? src/iso_assistant/automation/tasks/iso27001/llm_document_analyzer.py
?? src/iso_assistant/automation/workflow/__init__.py
?? src/iso_assistant/automation/workflow/compiler.py
?? src/iso_assistant/automation/workflow/errors.py
?? src/iso_assistant/automation/workflow/models.py
?? src/iso_assistant/automation/workflow/validation.py
?? src/iso_assistant/automation/workflows/__init__.py
?? src/iso_assistant/automation/workflows/iso27001.py
?? src/iso_assistant/backup_cli.py
?? src/iso_assistant/db/migrations.py
?? src/iso_assistant/db/workflow_repository.py
?? src/iso_assistant/journey/__init__.py
?? src/iso_assistant/journey/contracts.py
?? src/iso_assistant/journey/errors.py
?? src/iso_assistant/llm/__init__.py
?? src/iso_assistant/llm/contracts.py
?? src/iso_assistant/llm/exceptions.py
?? src/iso_assistant/llm/fake.py
?? src/iso_assistant/llm/ollama_adapter.py
?? src/iso_assistant/llm/openai_adapter.py
?? src/iso_assistant/reports/__init__.py
?? src/iso_assistant/reports/contracts.py
?? src/iso_assistant/reports/export_contracts.py
?? src/iso_assistant/reports/export_renderers.py
?? src/iso_assistant/risk/__init__.py
?? src/iso_assistant/risk/contracts.py
?? src/iso_assistant/risk/profiles.py
?? src/iso_assistant/runtime/__init__.py
?? src/iso_assistant/runtime/composition.py
?? src/iso_assistant/services/assessment_report_export_service.py
?? src/iso_assistant/services/assessment_report_service.py
?? src/iso_assistant/services/asset_inventory_service.py
?? src/iso_assistant/services/automation_center_service.py
?? src/iso_assistant/services/automation_service.py
?? src/iso_assistant/services/backup_operations_service.py
?? src/iso_assistant/services/backup_restore_app_service.py
?? src/iso_assistant/services/backup_set_service.py
?? src/iso_assistant/services/compliance_assessment_service.py
?? src/iso_assistant/services/data_integrity_app_service.py
?? src/iso_assistant/services/data_integrity_service.py
?? src/iso_assistant/services/data_lifecycle_service.py
?? src/iso_assistant/services/database_backup_service.py
?? src/iso_assistant/services/diagnostics_service.py
?? src/iso_assistant/services/document_intelligence_service.py
?? src/iso_assistant/services/document_taxonomy.py
?? src/iso_assistant/services/document_workspace_service.py
?? src/iso_assistant/services/findings_service.py
?? src/iso_assistant/services/journey_orchestrator_service.py
?? src/iso_assistant/services/passage_evidence_service.py
?? src/iso_assistant/services/project_service.py
?? src/iso_assistant/services/readiness_service.py
?? src/iso_assistant/services/restore_activation_service.py
?? src/iso_assistant/services/restore_staging_service.py
?? src/iso_assistant/services/risk_assessment_service.py
?? src/iso_assistant/services/risk_governance_service.py
?? src/iso_assistant/services/upgrade_service.py
?? src/iso_assistant/services/workflow_history_service.py
?? src/iso_assistant/services/workflow_persistence_observer.py
?? src/iso_assistant/services/workflow_recovery_service.py
?? src/iso_assistant/soa/implementation_service.py
?? src/iso_assistant/utils/correlation.py
?? src/iso_assistant/verification/__init__.py
?? src/iso_assistant/verification/capabilities.py
?? src/iso_assistant/verification/catalog.py
?? src/iso_assistant/verification/classifier.py
?? src/iso_assistant/verification/commands.py
?? src/iso_assistant/verification/evaluator.py
?? src/iso_assistant/verification/regression.py
?? src/iso_assistant/verification/result.py
?? src/iso_assistant/verification/status.py
?? tasks/TASK_6.1.1_REPORT.md
?? tasks/TASK_6.2.1_REPORT.md
?? tasks/TASK_6.2.5_R1_AUDIT_FIX_REPORT.md
?? tasks/TASK_6.2.5_R1_REPORT.md
?? tasks/TASK_6.2.5_R1_SERIALIZER_FIX_REPORT.md
?? tasks/TASK_6.2.5_REPORT.md
?? tasks/TASK_6.3.1-R1-FINAL_REPORT.md
?? tasks/TASK_6.3.1-R1_REPORT.md
?? tasks/TASK_6.3.1_REPORT.md
?? tasks/TASK_6.3.2_REPORT.md
?? tasks/TASK_6.3.3-R1-AUDIT-FIX_REPORT.md
?? tasks/TASK_6.3.3-R1_REPORT.md
?? tasks/TASK_6.3.3_REPORT.md
?? tasks/TASK_6.3.4_REPORT.md
?? tasks/TASK_6.3.5_REPORT.md
?? tasks/TASK_6.4.1_R2_AUDIT.md
?? tasks/TASK_6.4.1_R3_REPORT.md
?? tasks/TASK_6.4.1_R4_REPORT.md
?? tasks/TASK_6.4.1_REPORT.md
?? tasks/TASK_6.4.2_REPORT.md
?? tasks/TASK_6.4.3_AUDIT_PACKAGE.md
?? tasks/TASK_6.4.3_R1_REPORT.md
?? tasks/TASK_6.4.3_R2_REPORT.md
?? tasks/TASK_6.4.3_REPORT.md
?? tasks/TASK_6.4.4_R1_REPORT.md
?? tasks/TASK_6.4.4_R2_REPORT.md
?? tasks/TASK_6.4.4_R3_REPORT.md
?? tasks/TASK_6.4.4_R3_SOURCE_AUDIT.md
?? tasks/TASK_6.4.4_R4_REPORT.md
?? tasks/TASK_6.4.4_REPORT.md
?? tasks/TASK_6.5.1_REPORT.md
?? tasks/TASK_6.5.2_R1_REPORT.md
?? tasks/TASK_6.5.2_REPORT.md
?? tasks/TASK_6.5.3_R1_REPORT.md
?? tasks/TASK_6.5.3_R2_REPORT.md
?? tasks/TASK_6.5.3_REPORT.md
?? tasks/TASK_6.5.4_R1_REPORT.md
?? tasks/TASK_6.5.4_R1_VERIFY_REPORT.md
?? tasks/TASK_6.5.4_REPORT.md
?? tasks/TASK_6.5.5_R1_REPORT.md
?? tasks/TASK_6.5.5_R2_REPORT.md
?? tasks/TASK_6.5.5_REPORT.md
?? tasks/TASK_6.5.6_R1_REPORT.md
?? tasks/TASK_6.5.6_R1_SOURCE_AUDIT_REPORT.md
?? tasks/TASK_6.5.6_R1_TEST_SOURCES.md
?? tasks/TASK_6.5.6_R1_VERIFY_REPORT.md
?? tasks/TASK_6.5.6_R2_FIX_REPORT.md
?? tasks/TASK_6.5.6_R2_REPORT.md
?? tasks/TASK_6.5.6_REPORT.md
?? tests/fixtures/llm_evaluation/README.md
?? tests/fixtures/llm_evaluation/__init__.py
?? tests/fixtures/llm_evaluation/iso_access_control_sample.json
?? tests/fixtures/llm_evaluation/iso_incident_management_sample.json
?? tests/fixtures/llm_evaluation/iso_policy_sample.json
?? tests/fixtures/llm_evaluation/metrics.py
?? tests/integration/analysis/test_semantic_workflow.py
?? tests/integration/automation/__init__.py
?? tests/integration/automation/sample_iso_doc.txt
?? tests/integration/automation/tasks/__init__.py
?? tests/integration/automation/tasks/test_document_analysis_workflow.py
?? tests/integration/automation/tasks/test_document_extraction_workflow.py
?? tests/integration/automation/tasks/test_document_text_chunking_workflow.py
?? tests/integration/automation/tasks/test_document_text_preparation_workflow.py
?? tests/integration/automation/test_iso_document_processing_workflow.py
?? tests/integration/automation/test_iso_workflow.py
?? tests/integration/browser/__init__.py
?? tests/integration/browser/test_backup_restore_browser_journeys.py
?? tests/integration/browser/test_streamlit_browser_smoke.py
?? tests/integration/browser/test_task_6_3_5_browser_journeys.py
?? tests/integration/compliance_workspace/_journey_fixtures.py
?? tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py
?? tests/integration/compliance_workspace/test_full_journey.py
?? tests/integration/compliance_workspace/test_journey_human_gates.py
?? tests/integration/compliance_workspace/test_journey_project_isolation.py
?? tests/integration/compliance_workspace/test_journey_recovery.py
?? tests/integration/compliance_workspace/test_journey_transaction_integrity.py
?? tests/integration/llm/__init__.py
?? tests/integration/llm/test_llm_evaluation_regression.py
?? tests/integration/llm/test_openai_adapter_integration.py
?? tests/integration/llm_live/__init__.py
?? tests/integration/llm_live/conftest.py
?? tests/integration/llm_live/test_openai_live_integration.py
?? tests/integration/services/test_assessment_report_export_service.py
?? tests/integration/services/test_assessment_report_service.py
?? tests/integration/services/test_asset_inventory_service.py
?? tests/integration/services/test_asset_remediation_service.py
?? tests/integration/services/test_asset_transaction_integrity.py
?? tests/integration/services/test_compliance_assessment_report_integration.py
?? tests/integration/services/test_document_intelligence_service.py
?? tests/integration/services/test_document_workspace_service.py
?? tests/integration/services/test_findings_persistence.py
?? tests/integration/services/test_journey_orchestrator_hardening.py
?? tests/integration/services/test_journey_orchestrator_service.py
?? tests/integration/services/test_journey_stage_integrity.py
?? tests/integration/services/test_passage_evidence_service.py
?? tests/integration/services/test_project_integrity.py
?? tests/integration/services/test_risk_assessment_service.py
?? tests/integration/services/test_risk_governance_service.py
?? tests/integration/services/test_risk_monitoring_service.py
?? tests/integration/services/test_risk_review_workflow_service.py
?? tests/integration/services/test_risk_treatment_effectiveness_service.py
?? tests/integration/services/test_snapshot_provenance_integration.py
?? tests/integration/services/test_source_locations.py
?? tests/integration/services/test_stage2_document_traceability.py
?? tests/integration/test_assessment_reports_ui.py
?? tests/integration/test_backup_cli.py
?? tests/integration/test_backup_operations_service.py
?? tests/integration/test_backup_restore_ui.py
?? tests/integration/test_backup_restore_workspace.py
?? tests/integration/test_backup_set_service.py
?? tests/integration/test_compliance_assessment_e2e.py
?? tests/integration/test_control_implementation_chain.py
?? tests/integration/test_criterion_provenance_e2e.py
?? tests/integration/test_data_integrity_ui.py
?? tests/integration/test_data_integrity_workspace.py
?? tests/integration/test_deployment_upgrade.py
?? tests/integration/test_e2e_assessment_pipeline.py
?? tests/integration/test_findings_review_ui.py
?? tests/integration/test_operational_acceptance.py
?? tests/integration/test_restore_activation_service.py
?? tests/integration/test_restore_staging_service.py
?? tests/integration/test_risk_e2e_journey.py
?? tests/integration/test_risk_register_ui.py
?? tests/integration/test_soa_assessment_integration.py
?? tests/integration/test_task_05_6a_streamlit_shell.py
?? tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py
?? tests/integration/test_task_05_6b_evidence_ui.py
?? tests/integration/test_task_6_3_8_operator_journey.py
?? tests/integration/test_ui_rbac.py
?? tests/integration/ui/test_compliance_workspace.py
?? tests/integration/ui/test_create_project_ui.py
?? tests/integration/ui/test_navigation_ui.py
?? tests/integration/ui/test_project_switch_isolation_apptest.py
?? tests/unit/analysis/test_analyzer_adapter.py
?? tests/unit/analysis/test_contracts.py
?? tests/unit/analysis/test_engine.py
?? tests/unit/analysis/test_persistence.py
?? tests/unit/analysis/test_profile.py
?? tests/unit/automation/__init__.py
?? tests/unit/automation/bootstrap/test_bootstrap.py
?? tests/unit/automation/execution/test_input_resolver.py
?? tests/unit/automation/execution/test_observer_contracts.py
?? tests/unit/automation/execution/test_observer_integration.py
?? tests/unit/automation/execution/test_sequential_executor.py
?? tests/unit/automation/execution/test_state.py
?? tests/unit/automation/tasks/__init__.py
?? tests/unit/automation/tasks/test_document_analysis_handler.py
?? tests/unit/automation/tasks/test_document_extraction_handler.py
?? tests/unit/automation/tasks/test_document_text_chunking_handler.py
?? tests/unit/automation/tasks/test_document_text_preparation_handler.py
?? tests/unit/automation/tasks/test_llm_document_analyzer.py
?? tests/unit/automation/test_task_registry.py
?? tests/unit/automation/workflow/test_compiler.py
?? tests/unit/automation/workflow/test_dag_validation.py
?? tests/unit/automation/workflow/test_input_mapping.py
?? tests/unit/automation/workflow/test_workflow_errors.py
?? tests/unit/automation/workflow/test_workflow_models.py
?? tests/unit/journey/test_journey_contracts.py
?? tests/unit/journey/test_journey_transitions.py
?? tests/unit/llm/__init__.py
?? tests/unit/llm/test_contracts.py
?? tests/unit/llm/test_evaluation_dataset.py
?? tests/unit/llm/test_exceptions.py
?? tests/unit/llm/test_fake.py
?? tests/unit/llm/test_ollama_adapter.py
?? tests/unit/llm/test_openai_adapter.py
?? tests/unit/reports/test_export_renderers.py
?? tests/unit/reports/test_report_snapshot_7_4_2.py
?? tests/unit/reports/test_report_snapshot_7_5_1.py
?? tests/unit/reports/test_report_snapshot_7_5_3.py
?? tests/unit/reports/test_report_snapshot_7_6_1.py
?? tests/unit/reports/test_report_snapshot_builder.py
?? tests/unit/reports/test_snapshot_provenance.py
?? tests/unit/risk/test_risk_profiles.py
?? tests/unit/runtime/__init__.py
?? tests/unit/runtime/test_composition.py
?? tests/unit/runtime/test_default_analyzer.py
?? tests/unit/services/test_compliance_assessment_service.py
?? tests/unit/services/test_criterion_provenance.py
?? tests/unit/services/test_findings_service.py
?? tests/unit/services/test_project_service.py
?? tests/unit/test_ai_provider_selection.py
?? tests/unit/test_ai_schema_migration.py
?? tests/unit/test_authentication.py
?? tests/unit/test_automation_center_service.py
?? tests/unit/test_automation_service.py
?? tests/unit/test_backup_cli.py
?? tests/unit/test_backup_operations_service.py
?? tests/unit/test_backup_restore_app_service.py
?? tests/unit/test_backup_set_service.py
?? tests/unit/test_bootstrap.py
?? tests/unit/test_cli_startup.py
?? tests/unit/test_config.py
?? tests/unit/test_config_safety.py
?? tests/unit/test_control_implementation_migration.py
?? tests/unit/test_control_implementation_service.py
?? tests/unit/test_control_mapping.py
?? tests/unit/test_control_monitoring_service.py
?? tests/unit/test_correlation.py
?? tests/unit/test_data_integrity_app_service.py
?? tests/unit/test_data_integrity_service.py
?? tests/unit/test_data_lifecycle_service.py
?? tests/unit/test_database_backup_service.py
?? tests/unit/test_diagnostics_cli.py
?? tests/unit/test_diagnostics_runtime_smoke.py
?? tests/unit/test_diagnostics_service.py
?? tests/unit/test_document_intelligence_service.py
?? tests/unit/test_domain_config.py
?? tests/unit/test_e2e08_cleanup_helpers.py
?? tests/unit/test_e2e08_runtime_context.py
?? tests/unit/test_e2e08_smoke.py
?? tests/unit/test_e2e_harness_integrity.py
?? tests/unit/test_export_download_path.py
?? tests/unit/test_gap_analysis_service.py
?? tests/unit/test_helpers.py
?? tests/unit/test_identity_models.py
?? tests/unit/test_logging.py
?? tests/unit/test_migrations.py
?? tests/unit/test_ollama_provider.py
?? tests/unit/test_passage_evidence_service.py
?? tests/unit/test_provenance_extraction.py
?? tests/unit/test_readiness_service.py
?? tests/unit/test_restore_activation_service.py
?? tests/unit/test_restore_staging_service.py
?? tests/unit/test_risk_treatment_migration.py
?? tests/unit/test_security_regression.py
?? tests/unit/test_soa_lifecycle.py
?? tests/unit/test_task_05_4_ai_integrity.py
?? tests/unit/test_task_05_5_db_integrity.py
?? tests/unit/test_task_05_6b_e2e_34_session_revocation.py
?? tests/unit/test_upgrade_service.py
?? tests/unit/test_user_context_factory.py
?? tests/unit/test_user_management.py
?? tests/unit/test_user_management_cli.py
?? tests/unit/test_workflow_correlation.py
?? tests/unit/test_workflow_history_and_concurrency.py
?? tests/unit/test_workflow_persistence.py
?? tests/unit/test_workflow_recovery_service.py
?? tests/unit/ui/test_compliance_workspace_helpers.py
?? tests/unit/ui/test_context.py
?? tests/unit/ui/test_context_isolation.py
?? tests/unit/ui/test_navigation_targets.py
?? tests/unit/ui/test_runtime.py
?? tests/unit/verification/test_capabilities.py
?? tests/unit/verification/test_catalog.py
?? tests/unit/verification/test_classifier.py
?? tests/unit/verification/test_evaluator.py
?? tests/unit/verification/test_regression.py
?? tests/unit/verification/test_result.py
?? tests/unit/verification/test_t7_verifier_r6.py
?? ui/assessment_reports.py
?? ui/asset_inventory.py
?? ui/automation_center.py
?? ui/backup_restore.py
?? ui/compliance_workspace.py
?? ui/compliance_workspace_helpers.py
?? ui/context.py
?? ui/control_monitoring.py
?? ui/control_monitoring_contracts.py
?? ui/data_integrity.py
?? ui/document_workspace.py
?? ui/findings_review.py
?? ui/navigation.py
?? ui/risk_register.py
?? ui/runtime.py
```

## Existing tracked diff summary
```text
 .env.example                                       |   74 +-
 README.md                                          |   78 +-
 docs/AI_PIPELINE.md                                |  402 ----
 docs/ARCHITECTURE.md                               |  192 --
 docs/AUTOMATION_ENGINE_SPECIFICATION.md            | 1055 ---------
 docs/DATABASE.md                                   |  267 ---
 docs/PHASE1_SPECIFICATION.md                       |  392 ----
 docs/PHASE2_SPECIFICATION.md                       |  378 ----
 docs/PHASE3_SPECIFICATION.md                       |  332 ---
 docs/SECURITY.md                                   |  126 --
 docs/TESTING.md                                    |  192 --
 pyproject.toml                                     |    5 +-
 src/iso_assistant/cli.py                           |  334 ++-
 src/iso_assistant/config.py                        |  238 +-
 src/iso_assistant/constants.py                     |  177 +-
 src/iso_assistant/db/__init__.py                   |   10 +
 src/iso_assistant/db/connection.py                 |  119 +-
 src/iso_assistant/db/models.py                     | 2352 ++++++++++++++++++--
 src/iso_assistant/db/repository.py                 |  322 +++
 src/iso_assistant/domain_config.py                 |   91 +-
 src/iso_assistant/extractors/base.py               |   26 +
 src/iso_assistant/extractors/docx_extractor.py     |   69 +-
 src/iso_assistant/extractors/pdf_extractor.py      |   38 +-
 src/iso_assistant/extractors/xlsx_extractor.py     |   73 +-
 src/iso_assistant/security/authentication.py       |   28 +-
 src/iso_assistant/services/__init__.py             |   80 +-
 src/iso_assistant/services/document_service.py     |   42 +
 src/iso_assistant/services/gap_analysis.py         |  115 +-
 src/iso_assistant/soa/models.py                    |   18 +-
 src/iso_assistant/soa/service.py                   | 1008 ++++++++-
 src/iso_assistant/utils/logger.py                  |  176 +-
 tests/conftest.py                                  |  141 +-
 tests/unit/test_document_pipeline.py               |  439 +++-
 tests/unit/test_migration_and_safety.py            |   64 +-
 tests/unit/test_risk_service.py                    | 1012 ++++++++-
 tests/unit/test_security.py                        |    7 +-
 ui/app.py                                          |   13 +-
 ui/auth.py                                         |  319 ++-
 ui/evidence.py                                     |  146 +-
 ...\360\237\223\213_Statement_of_Applicability.py" |  176 +-
 40 files changed, 7314 insertions(+), 3812 deletions(-)
```

The R6-A directory was empty during status capture. This snapshot file was
written afterward and is therefore intentionally absent from the S1 listings.
