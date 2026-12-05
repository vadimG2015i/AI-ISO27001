# R8-R1 Historical T7 Verification - Evidence Extract

Read-only extract from existing artifacts. No test, verifier or generation step was executed.

## A. Implementation under test

- Path: `docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py`
- Size: 38216 bytes
- SHA-256: `CE044EA9835593F9EBEC320E071990F414D14294ED8198246FB9C7E333F753FA`
- Version: `r8-provenance-1` (declared in the verifier result schema)
- Historical commands:
- R5: `python docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py docs/reports/milestone_7_8/task_7_8_4_r5 --manifest TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt --bundle TASK_7_8_4_R5_REMEDIATION_COMPLETE_BUNDLE.md`
- R6: `python docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py docs/reports/milestone_7_8/task_7_8_4_r6 --manifest TASK_7_8_4_R6_MANIFEST.txt --bundle TASK_7_8_4_R6_COMPLETE_BUNDLE.md`
- R6-A: `python docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py docs/reports/milestone_7_8/task_7_8_4_r6_a --manifest TASK_7_8_4_R6_A_MANIFEST.txt --bundle TASK_7_8_4_R6_A_COMPLETE_BUNDLE.md`
- R7: `python docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py docs/reports/milestone_7_8/task_7_8_4_r7 --manifest TASK_7_8_4_R7_MANIFEST.txt --bundle TASK_7_8_4_R7_COMPLETE_BUNDLE.md`

## B. Historical runs

### R5

- Log path: `docs/reports/milestone_7_8/task_7_8_4_r8_r1/T7_r5.log`
- Size: 64 bytes
- SHA-256: `A05FF43B091D4A751343A3623A8179E920F39B2DDB06666AC7A2971C4F92F81E`
- Command: `python docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py docs/reports/milestone_7_8/task_7_8_4_r5 --manifest TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt --bundle TASK_7_8_4_R5_REMEDIATION_COMPLETE_BUNDLE.md`
- Exit code: 0
- Counts: `embedded=11 external=2 problems=0`
- result_format: `r5`
- Status: PASS

````
embedded=11 external=2 problems=0
result_format=r5
exit=0
````

### R6

- Log path: `docs/reports/milestone_7_8/task_7_8_4_r8_r1/T7_r6.log`
- Size: 64 bytes
- SHA-256: `DD1AC3BA878E382D0FA1EDFE1EDC347912537973D6BE74B5CA219417F1AA58FE`
- Command: `python docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py docs/reports/milestone_7_8/task_7_8_4_r6 --manifest TASK_7_8_4_R6_MANIFEST.txt --bundle TASK_7_8_4_R6_COMPLETE_BUNDLE.md`
- Exit code: 0
- Counts: `embedded=14 external=2 problems=0`
- result_format: `r6`
- Status: PASS

````
embedded=14 external=2 problems=0
result_format=r6
exit=0
````

### R6-A

- Log path: `docs/reports/milestone_7_8/task_7_8_4_r8_r1/T7_r6a.log`
- Size: 65 bytes
- SHA-256: `5FE1706B9A97E06C7904025C59F70A74CF8D71CE8F9C56E1E92955B63BE0D0F8`
- Command: `python docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py docs/reports/milestone_7_8/task_7_8_4_r6_a --manifest TASK_7_8_4_R6_A_MANIFEST.txt --bundle TASK_7_8_4_R6_A_COMPLETE_BUNDLE.md`
- Exit code: 0
- Counts: `embedded=29 external=2 problems=0`
- result_format: `r6a`
- Status: PASS

````
embedded=29 external=2 problems=0
result_format=r6a
exit=0
````

### R7

- Log path: `docs/reports/milestone_7_8/task_7_8_4_r8_r1/T7_r7.log`
- Size: 125 bytes
- SHA-256: `4BF14A841A289A37D6126BF1A3683668CAE596F131EA17F586858C0B75B496C7`
- Command: `python docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py docs/reports/milestone_7_8/task_7_8_4_r7 --manifest TASK_7_8_4_R7_MANIFEST.txt --bundle TASK_7_8_4_R7_COMPLETE_BUNDLE.md`
- Exit code: 1
- Counts: `embedded=24 external=2 problems=1`
- result_format: `r7`
- Status: NOT VERIFIED

````
MISMATCH legacy R7 result cannot establish final provenance
embedded=24 external=2 problems=1
result_format=r7
exit=1
````

## C. Binding to historical packages

### R5

- Manifest: `docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt`
- Manifest SHA-256: `9D779B067CD9F9AD239EB41E40B37342133815686C5F9F56F45E9162A821E094`
- Bundle: `docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_COMPLETE_BUNDLE.md`
- Bundle SHA-256: `E9BED4F5A5CA97DE18B338D4F70B49A459746E666AB9FFF27BCF3FB052F7346C`
- Sidecar: `docs/reports/milestone_7_8/task_7_8_4_r5/BUNDLE_SHA256.txt`
- T7 result: `docs/reports/milestone_7_8/task_7_8_4_r5/T7_result.txt`
- T7 result SHA-256: `7B718CF34A5B7B06D6841B14A845A11B23F41CD03F24F7E4535277E0A9407EA7`

### R6

- Manifest: `docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_MANIFEST.txt`
- Manifest SHA-256: `206FF06A1018EC713376A7A361443D893D40C6940062824CC0B7829A0D65A5FF`
- Bundle: `docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_COMPLETE_BUNDLE.md`
- Bundle SHA-256: `47E9054B1F6A32EAA3DE2B711CD90669DD98509AAFE816F4EE5B389C3948A6E1`
- Sidecar: `docs/reports/milestone_7_8/task_7_8_4_r6/BUNDLE_SHA256.txt`
- T7 result: `docs/reports/milestone_7_8/task_7_8_4_r6/T7_result.txt`
- T7 result SHA-256: `E6FCF14914C28265E3F41F5043E17A93D166F144C0A5A1415B98D354485320D5`

### R6-A

- Manifest: `docs/reports/milestone_7_8/task_7_8_4_r6_a/TASK_7_8_4_R6_A_MANIFEST.txt`
- Manifest SHA-256: `E741A91D5323C4C9035555AF353993092D37AC37265976C2836CEF9D17268E2E`
- Bundle: `docs/reports/milestone_7_8/task_7_8_4_r6_a/TASK_7_8_4_R6_A_COMPLETE_BUNDLE.md`
- Bundle SHA-256: `78952271584859B59313B0D5B7475178F0346C91CB62D41C7444632CDD31653B`
- Sidecar: `docs/reports/milestone_7_8/task_7_8_4_r6_a/BUNDLE_SHA256.txt`
- T7 result: `docs/reports/milestone_7_8/task_7_8_4_r6_a/T7_result.txt`
- T7 result SHA-256: `75EF3F195BAB55AC9BC55BEBE74DDE73EB978F544EE4477061A44FDA6FB55EA1`

### R7

- Manifest: `docs/reports/milestone_7_8/task_7_8_4_r7/TASK_7_8_4_R7_MANIFEST.txt`
- Manifest SHA-256: `AFC8008BB9AA0CC03A60808816D42177D6A82C7B82D09FE4C74C7457E7288CEC`
- Bundle: `docs/reports/milestone_7_8/task_7_8_4_r7/TASK_7_8_4_R7_COMPLETE_BUNDLE.md`
- Bundle SHA-256: `66E50ECDCC8AFDBDA877859AC86038D7C905A4CFFDB84BD46419C2DB092D0BFE`
- Sidecar: `docs/reports/milestone_7_8/task_7_8_4_r7/BUNDLE_SHA256.txt`
- T7 result: `docs/reports/milestone_7_8/task_7_8_4_r7/T7_result.txt`
- T7 result SHA-256: `5CA913FCAB24F35EAEBB146D812A8C3CB252CF5CACEE1BDB3B28B60D6E392CE5`

## D. R8-R1 generation cycle

- Log path: `docs/reports/milestone_7_8/task_7_8_4_r8_r1/T7_r8r1.log`
- Size: 237 bytes
- SHA-256: `DC1086C3AABD7290BF31FCE80D90BF9F5B7C2BEFE64A09F76C636D8CFD8C1CCC`
- Command: `python docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py docs/reports/milestone_7_8/task_7_8_4_r8_r1 --manifest TASK_7_8_4_R8_R1_MANIFEST.txt --bundle TASK_7_8_4_R8_R1_COMPLETE_BUNDLE.md --generate-result`
- Final command: same without `--generate-result`
- Exit code: 0 (generation and final)
- result_format: `r8`
- Status: PASS (final), BOOTSTRAP_ONLY for the first phase

````
embedded=17 external=3 problems=0
mode=BOOTSTRAP_ONLY final_provenance=NOT_VERIFIED
result_written=T7_result.txt
embedded=17 external=3 problems=0
mode=FINAL
exit=0
embedded=17 external=3 problems=0
result_format=r8
exit=0

````

## E. Technical conclusion

| Stage | Real package found | R8-R1 run | Exit code | Conclusion |
|---|---|---|---:|---|
| R5 | yes | yes | 0 | Historical package readable; result not hash-bound. |
| R6 | yes | yes | 0 | Historical package readable; result not hash-bound. |
| R6-A | yes | yes | 0 | Historical package readable; result not hash-bound. |
| R7 | yes | yes | 1 | NOT RUN record cannot establish provenance. |

1. Real historical packages were checked, not test fixtures.
2. Bundle structure compatibility is confirmed for R5, R6 and R6-A via the legacy and modern decoders; R7 is structurally readable but not successful.
3. Historical R5/R6/R6-A result grammars are accepted; R7 is accepted as a non-execution record and rejected as a PASS.
4. R5, R6 and R6-A results have no SHA-256 binding to manifest or bundle.
5. NOT VERIFIED: cryptographic binding of historical results, a successful R7 run, and independent acceptance. TASK 7.8.4 is not declared accepted.
