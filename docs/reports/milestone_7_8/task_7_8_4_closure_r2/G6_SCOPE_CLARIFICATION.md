# G6 Scope Clarification

Original G6 command: `ruff check .`.

Ruff configuration is canonical in `.ruff.toml`: line length 100, target `py311`, existing `F821` ignore preserved. `pyproject.toml` no longer contains a second Ruff configuration.

Historical audit appendices and snapshots are immutable evidence. They are excluded only as exact files, never by excluding `docs/reports/**`, `tests/**`, `src/**`, or `ui/**`. Active verifier tools and all active tests remain in scope.

Excluded files: 92. Excluded diagnostics: 224. Active diagnostics before remediation: 234. Active diagnostics after remediation: 0.

| File | Bytes | SHA-256 | Diagnostics |
|---|---:|---|---:|
| `docs/reports/evidence_05_6b_e2e_stabilization/run_e2e08_invalid_files.py` | 9433 | `1e6858481db22ec1346c1548470fd02e64e78b8a0bfea0b5f8803e99256292b6` | 10 |
| `docs/reports/milestone_7_8/audit_appendices/A1_db_models.py` | 109859 | `d949959f0adb8846e96a5f8d5df6ece153d97106cf88cef96ec6ae40bb1b6012` | 2 |
| `docs/reports/milestone_7_8/audit_appendices/A10_test_workflow_persistence.py` | 17808 | `f781b395c2df41a0d9a99c578505392fe260a0199a3de4e7130e779165487d43` | 3 |
| `docs/reports/milestone_7_8/audit_appendices/A11_test_workflow_recovery_service.py` | 19347 | `a25cf11e151b107e5b94a13e4e834ced3e617bd574f0f09bb78b6e7fa8b81b83` | 3 |
| `docs/reports/milestone_7_8/audit_appendices/A13_test_automation_service.py` | 16433 | `95dfbcd4aba1474baaf495d84d8d61701916155b0778a9027b57cf577f780f82` | 1 |
| `docs/reports/milestone_7_8/audit_appendices/A4_test_project_integrity.py` | 5284 | `d9a082beccdab8a1f1330176aea6bf1b7aed65f23a1339f58b393620b6ed4d5e` | 1 |
| `docs/reports/milestone_7_8/audit_appendices/A9_test_workflow_history_and_concurrency.py` | 20024 | `a5e02fe9daf368424486319865ba6bb7948394ff1ee133e884e2c98f73921c89` | 2 |
| `docs/reports/milestone_7_8/r1_appendices/R1_A4_test_project_integrity.py` | 8922 | `bee41d8fe03fa1ae4251d17490286c6e45f0840f1bdf20fb2baabfeb47b83f71` | 7 |
| `docs/reports/milestone_7_8/reconciliation_appendices/REC_A1_db_models.py` | 109859 | `d949959f0adb8846e96a5f8d5df6ece153d97106cf88cef96ec6ae40bb1b6012` | 2 |
| `docs/reports/milestone_7_8/reconciliation_appendices/REC_A5_test_project_integrity.py` | 8922 | `bee41d8fe03fa1ae4251d17490286c6e45f0840f1bdf20fb2baabfeb47b83f71` | 7 |
| `docs/reports/milestone_7_8/task_7_8_2_appendices/A1_ui_runtime.py` | 4752 | `b13804851c3174f306b2883824fe801cbb661c3115a99958cb330de5ba694caf` | 2 |
| `docs/reports/milestone_7_8/task_7_8_2_appendices/A3_ui_auth.py` | 33347 | `3707c7a6e4faead74ef4517b1b460b5c91c01d866b680b171420f0ba92eb3d47` | 1 |
| `docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A1_ui_runtime.py` | 4752 | `b13804851c3174f306b2883824fe801cbb661c3115a99958cb330de5ba694caf` | 2 |
| `docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A3_ui_auth.py` | 32271 | `38b96f6e71343fc2620093dd53f5538ea62dce2a937f000092c0d5e59ccedf16` | 1 |
| `docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A4_ui_navigation.py` | 4206 | `b15892f8011687e1ff44c44c74acfd44f5d3eb9684b54a0378463cef73da2038` | 1 |
| `docs/reports/milestone_7_8/task_7_8_3/appendices/A2_test_project_switch_isolation_apptest.py` | 5642 | `ced9e0f59971c8d017d6c7d8f94f82dee51b5df16205a5639a36957781843e6a` | 10 |
| `docs/reports/milestone_7_8/task_7_8_4/appendices/S1_verification___init__.py` | 2437 | `2d481af400e20790a253c9d2cb9522867f97036ab96b2cf4ee9460da5f4c1420` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4/appendices/S5_verification_capabilities.py` | 5427 | `53ff3b4b141ac9b1593fae897636e50b4d597dba69763ffb764f6830601586d4` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4/appendices/S6_verification_result.py` | 6022 | `165707d6a8c735859b4f881492e4a9d1ebb73721a24a2fef83028f1253502ea9` | 3 |
| `docs/reports/milestone_7_8/task_7_8_4/appendices/S8_verification_evaluator.py` | 5545 | `23498703e9ced28981b3ce3c99a9bf31d1134b3b277334a63d9771a434e3b6dc` | 3 |
| `docs/reports/milestone_7_8/task_7_8_4/appendices/S9_verification_regression.py` | 4702 | `af75edaeab442e918609729092e5a9c8fbd37a4c9352a0ec77f5664aaa73a404` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4/appendices/T1_test_catalog.py` | 2439 | `ff4a98f491803bf5c5fcef9472f02f576c5b22004577178552a7ea4a138f208f` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4/appendices/T2_test_capabilities.py` | 2223 | `133b19dc70feee375f606a3d642197ecebd95142d8426de004de3a8b4a3150ae` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4/appendices/T3_test_result.py` | 2600 | `c50cccce6c7eb6d38f96bd3651438e6d5c20cd00eccdcec9cca4f199c2ca30d7` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4/appendices/T4_test_classifier.py` | 3175 | `daefa700047fe9187dea0fbcc6f7a04efb46d71305734b42a1089a9b7d491248` | 2 |
| `docs/reports/milestone_7_8/task_7_8_4/appendices/T5_test_evaluator.py` | 4374 | `5cc2f677135bea0c1f094f92db9fa8e0af80c520654b2062133b2ca123eb4a98` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S1_verification___init__.py` | 2437 | `2d481af400e20790a253c9d2cb9522867f97036ab96b2cf4ee9460da5f4c1420` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S5_verification_capabilities.py` | 7886 | `8bf2c738e220a2b74a1bb85c8375aeae9d5b58a466d9569faccdb6dc977f458c` | 4 |
| `docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S6_verification_result.py` | 7267 | `8cb3631bcba4d43d2d2319d40b45258c680d0163c9a7e2f9e3203694eaeafb5a` | 3 |
| `docs/reports/milestone_7_8/task_7_8_4_r1/appendices/S8_verification_evaluator.py` | 5545 | `23498703e9ced28981b3ce3c99a9bf31d1134b3b277334a63d9771a434e3b6dc` | 3 |
| `docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T1_test_catalog.py` | 3267 | `b14fbe60cb484f8997cfe680a392299cc257e04b078a9436837ff06296182fe4` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T2_test_capabilities.py` | 3789 | `7b28a79ce8f31f362f3cda85ff3ccab7f595b662db1373128e85f8694d8c5c79` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T3_test_result.py` | 4763 | `e2d4c44f6c72922d875c82c7a72d15e2a350aa0764f6b46c0cf8a89f0f89f1bd` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T4_test_classifier.py` | 3175 | `daefa700047fe9187dea0fbcc6f7a04efb46d71305734b42a1089a9b7d491248` | 2 |
| `docs/reports/milestone_7_8/task_7_8_4_r1/appendices/T5_test_evaluator.py` | 4882 | `271dd7c88a12eadea9c96f7536f51c53dedab835d6164ee425dcecf00fe87809` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4_r5/T7_verify_package.py` | 3334 | `9611b368f345f0c8a2252d0d6fd15875594673872a9db6b7967e78054b47d8bf` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4_r6_a/capabilities.py` | 19475 | `0e640a3037a31dfc34f4dc359c10e4b968449e29982986238ed4e01275e4333c` | 5 |
| `docs/reports/milestone_7_8/task_7_8_4_r6_a/test_capabilities.py` | 36733 | `7c15e05753edc9c1e2b050a431574fe0bfdc79028b369b18a2160f477c1a8125` | 1 |
| `docs/reports/milestone_7_8/task_7_8_4_r6_a/test_t7_verifier_r6.py` | 14418 | `7071f486a0fa24b3e196bbbc1d7becdc9aafa6d5043e064256656e2e2f7f61b0` | 2 |
| `docs/reports/milestone_7_8/task_7_8_4_r8_r1/T7_verify_package_r8.py` | 38216 | `ce044ea9835593f9ebec320e071990f414d14294ed8198246fb9c7e333f753fa` | 2 |
| `docs/reports/task_7_4_2/source_appendices/A4_compliance_assessment_service.py` | 79145 | `5557414212243bf0261e1431c4dd1bd70c98518ec1c9a8fc2c35d017092becbe` | 5 |
| `docs/reports/task_7_4_2/source_appendices/A9_db_models.py` | 81407 | `f491beaaa58cbd710042c4bfe098d95418d0834b8e78b5259d826d3baf9c9e5f` | 2 |
| `docs/reports/task_7_4_2/source_appendices/T1_unit_control_implementation_service.py` | 11528 | `88f54d02a43a31306b39a3ef3c984b8d9c7ae1f414967c89f61e5a7228775cd8` | 2 |
| `docs/reports/task_7_4_3/source_appendices/A2_ui_control_monitoring.py` | 15407 | `0d7781a1e0257479e4e210fa1e57c416ffdd56212a11827b75823e66ba216d97` | 1 |
| `docs/reports/task_7_4_3/source_appendices/T1_unit_control_monitoring_service.py` | 9378 | `355bbfd76c97a2a92f5414cf1bf9ddec2714d1c7ce1847aa383200001ed40d51` | 1 |
| `docs/reports/task_7_5_1/source_appendices/A2_db_models.py` | 87477 | `6ee3a12c65a2f11e879d558718ae6d5b936cc5cb18860cfcb5e5fc6519cf4cc7` | 2 |
| `docs/reports/task_7_5_1/source_appendices/A6_assessment_report_service.py` | 61079 | `3ad194d7f67ca07c2c62e1fc165aa4dd7997ffefbb6e429d315fd7364850dc3f` | 3 |
| `docs/reports/task_7_5_1/source_appendices/A9_ui_risk_register.py` | 42677 | `9e9864e6664999786c5b58d4027ef7b476c3091da5e59bdbf7c5bc1ff8a9e977` | 1 |
| `docs/reports/task_7_5_1/source_appendices/T1_integration_risk_treatment_effectiveness.py` | 13559 | `7c7e406b6028cec6e40e56568697bde435f40f377d6e36ebe0f6ef121d128eab` | 1 |
| `docs/reports/task_7_5_1/source_appendices/T4_unit_export_renderers.py` | 10044 | `83cce1603f8617a3b15d21290a33e71d1b61dc651a3c16292142dbce949ab3fb` | 2 |
| `docs/reports/task_7_5_2/source_appendices/A10_ui_risk_register.py` | 52840 | `be7b94869653dd5df099c7e705111370736e594ece536b5ca63d3e8c24218e6c` | 1 |
| `docs/reports/task_7_5_2/source_appendices/A2_db_models.py` | 89769 | `c396760155e08e097faf9893c34f7e5b65c45c7d7e94fbccb25ef311908ffd73` | 2 |
| `docs/reports/task_7_5_2/source_appendices/A4_risk_assessment_service.py` | 134741 | `868935bcd23f0da6b365ae96dd5e389c8b7ab3548f529586d0390a9c9653a63e` | 1 |
| `docs/reports/task_7_5_2/source_appendices/A7_report_contracts.py` | 14908 | `f168a47e826f25298a37b7c6d748af8422e468e19012fc0f2c263f08f18ecd68` | 2 |
| `docs/reports/task_7_5_2/source_appendices/A8_assessment_report_service.py` | 61372 | `1ad24abd4911f65810fabe5c3d186a16696a022f38539279109d56c627f67bce` | 3 |
| `docs/reports/task_7_5_2/source_appendices/T1_integration_risk_review_workflow_service.py` | 7353 | `405971d765e47bb814f6af4c9a535ca2b3b7131468cc49b85ec20a547c4cd4a9` | 2 |
| `docs/reports/task_7_5_3/source_appendices/A1_risk_contracts.py` | 16609 | `e84639cd9dc58918fd86b6a143ca6b769adff92e9be1fabef0351e6cbc376565` | 1 |
| `docs/reports/task_7_5_3/source_appendices/A2_db_models.py` | 95842 | `d9b2af43b79d32cd3376af7e09aed048ac9433742898fe1a262a80f166ed1d89` | 2 |
| `docs/reports/task_7_5_3/source_appendices/A4_risk_assessment_service.py` | 139988 | `bb8b9b7b3b4f90e582164a652778d60e6aa73df41b4910e24fd81e5072653935` | 1 |
| `docs/reports/task_7_5_3/source_appendices/A6_report_contracts.py` | 15267 | `e78f2be62f447bd6c8ac84cd6875dde2287ade53d2142e9a85e11fc619e38d86` | 2 |
| `docs/reports/task_7_5_3/source_appendices/A7_assessment_report_service.py` | 64305 | `82fb6d19e4e2e4c74bdb597463a46cebe616e9b9724389230c27d1a8b6bbe758` | 3 |
| `docs/reports/task_7_5_3/source_appendices/A9_ui_risk_register.py` | 71399 | `9c873c250603035d94cb65ec7335105aa7c8d3d926e9bc76b11f496676a85db1` | 2 |
| `docs/reports/task_7_5_3/source_appendices/T1_integration_risk_governance_service.py` | 11555 | `e71d4f559b962ddee44f060a51f6241c3ea294b86e370dc953066df58cea4a36` | 4 |
| `docs/reports/task_7_6_1/source_appendices/A1_src_iso_assistant_asset_contracts.py` | 4677 | `17bfc7910279115bddf1d111522f856c77420cd6875f2119a41b034db2f5abd3` | 1 |
| `docs/reports/task_7_6_1/source_appendices/A3_src_iso_assistant_services_asset_inventory_service.py` | 46070 | `f7857ffa47f84a2b70ee48006dbc6749634a8853691d241dc9c8d28bce507df6` | 2 |
| `docs/reports/task_7_6_1/source_appendices/A4_ui_asset_inventory.py` | 14593 | `e1418b66f46ada14c24902dc774a19bd08af436f403f3afc4f5b6c427d33e787` | 7 |
| `docs/reports/task_7_6_1/source_appendices/A5_constants_asset_enums.py` | 6506 | `93c237ffbf102797d7120e84c149ac9e3f807dc34468271ca19db9cd3adcd230` | 1 |
| `docs/reports/task_7_6_1/source_appendices/A7_migrations_asset_inventory.py` | 9013 | `8f5b822c66ace0ba02a5c2ba70fc9c6b27dcf89b22fa01a4f8eb4ff316b51e3f` | 1 |
| `docs/reports/task_7_6_1/source_appendices/T1_tests_integration_services_test_asset_inventory_service.py` | 19894 | `c4ccb16f8afd234fbb66d7ae0acd97f9c508fc0ef99fd146b01e8882f8587900` | 5 |
| `docs/reports/task_7_6_1_1/source_appendices/A1_src_iso_assistant_services_asset_inventory_service.py` | 49934 | `d09ca201ea8d29c3e6eec04ce2b9b910f69a1bfca314663c9ce1b6d590333fe5` | 1 |
| `docs/reports/task_7_6_1_1/source_appendices/A2_src_iso_assistant_asset_contracts.py` | 5302 | `39087748dc1353104af5b15261c06d4d7ecaddbe256e6d77a8f9916e14068e9a` | 1 |
| `docs/reports/task_7_6_1_1/source_appendices/A3_ui_asset_inventory.py` | 16396 | `0247a52dfc76fa9e94d0407b9218baf8b1132073aca68b0848e2dcfc17ee8316` | 8 |
| `docs/reports/task_7_6_1_1/source_appendices/T1_tests_integration_services_test_asset_remediation_service.py` | 15708 | `8abf0cf77acf4223ce57c8b6d2aba5bf8e2fafb1dd7365e0398b21ad28956070` | 1 |
| `docs/reports/TASK_7_6_1_2_APPENDICES/A1_src_iso_assistant_services_asset_inventory_service.py` | 50303 | `b12bab589b467c3fffd2e317201bcb1868173511d6d75a871a2d8185699112c8` | 1 |
| `docs/reports/TASK_7_6_1_2_APPENDICES/A2_src_iso_assistant_db_models.py` | 105018 | `9938575bad8e85758dee76b622117df75b1f780017e8772e4db472a96a275331` | 2 |
| `docs/reports/TASK_7_6_1_2_APPENDICES/A3_ui_asset_inventory.py` | 16450 | `26e973c26cbd9559d9d008a6a4a9aeb3b2299097fa8bafd9201f1b2f37fa6b76` | 8 |
| `docs/reports/TASK_7_6_1_2_APPENDICES/T1_tests_integration_services_test_asset_transaction_integrity.py` | 8468 | `fed2aa9bcfaec304713d59350dce85f6f3a37f99b04de94bdb21bf3a4ba712a4` | 3 |
| `docs/reports/task_7_6_2_2_a_appendices/A4_db_models.py` | 109741 | `62241e9e7867439f45b0fbc44f88f390d9c397d22b58b891199abc1697c64c7a` | 2 |
| `docs/reports/task_7_6_2_2_a_appendices/T4_test_journey_orchestrator_hardening.py` | 19101 | `8f921ec1db643d242a43d438798a00179da1133fbf1556421c9b4d5a7c95d91b` | 5 |
| `docs/reports/task_7_6_2_2_appendices/A1_journey__init__.py` | 1024 | `100b53436dfa716aa8ac954080edd7429475fafc8af060fc02a3052c32b5c234` | 1 |
| `docs/reports/task_7_6_2_2_appendices/T3_test_journey_orchestrator_service.py` | 12706 | `40c8e1adfb26ead4937a3cd562bf0da4e968643437d41308a35272791e86e89b` | 2 |
| `docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A2_src_iso_assistant_asset_contracts.py` | 5302 | `39087748dc1353104af5b15261c06d4d7ecaddbe256e6d77a8f9916e14068e9a` | 1 |
| `docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A3_src_iso_assistant_services_asset_inventory_service.py` | 50303 | `b12bab589b467c3fffd2e317201bcb1868173511d6d75a871a2d8185699112c8` | 1 |
| `docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A4_ui_asset_inventory.py` | 16450 | `26e973c26cbd9559d9d008a6a4a9aeb3b2299097fa8bafd9201f1b2f37fa6b76` | 8 |
| `docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A6_src_iso_assistant_db_models.py` | 105018 | `9938575bad8e85758dee76b622117df75b1f780017e8772e4db472a96a275331` | 2 |
| `docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A7_src_iso_assistant_reports_contracts.py` | 15934 | `896025b7a28514f75ec94347b62dd952c3571dd0dccabbbe3b2a5bf27b6f96c8` | 3 |
| `docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A9_src_iso_assistant_services_assessment_report_service.py` | 68309 | `bb60495d49aac50e3944f27b42a827e43d8523577be6d6c8e87b7d5d65bb934b` | 4 |
| `docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T1_tests_integration_services_test_asset_inventory_service.py` | 19894 | `c4ccb16f8afd234fbb66d7ae0acd97f9c508fc0ef99fd146b01e8882f8587900` | 5 |
| `docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T2_tests_integration_services_test_asset_remediation_service.py` | 15708 | `8abf0cf77acf4223ce57c8b6d2aba5bf8e2fafb1dd7365e0398b21ad28956070` | 1 |
| `docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T5_tests_unit_test_migration_and_safety.py` | 26878 | `25af9b57b42f3d28b7dfdd7c36059c849bae3a7a439a4b4cd94dc4b518a7ee2c` | 1 |
| `docs/reports/TASK_7_7_4/SOURCE_CODE/ui_auth.py` | 32916 | `d0c0bffeb1c91c3a4fc00ae43e8feb5073ca225464627bce3feb5fc0e847a94a` | 1 |
| `docs/reports/TASK_7_7_4/SOURCE_CODE/ui_navigation.py` | 3030 | `bef052317de13a44b8cedc57bf1bcf7a95af58968f74daf3a0446c7966c953c0` | 1 |

`docs/reports/evidence_05_6b_e2e_stabilization/run_e2e08_invalid_files.py` is retained as a historical E2E harness and not rewritten. Tests that use the harness remain in Ruff scope.

