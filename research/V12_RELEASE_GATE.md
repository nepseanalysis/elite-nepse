# V12 PRO mandatory release gate

Do not deploy to main until all applicable gates have documented successful execution on the release candidate.

- [ ] Python unit and integration tests execute successfully.
- [ ] Genuine floorsheet CSV ingestion, totals reconciliation, duplicate rejection and cache reuse tested.
- [ ] Automatic publication and scheduled synchronization demonstrated; stale data and failures clearly indicated.
- [ ] Desktop and mobile browser tests cover navigation, charts, indicators, drawing tools, broker windows, scanners, portfolio, risk calculator, news, language and existing tools.
- [ ] Missing historical coverage and unavailable data handled without invented results.
- [ ] Trading signals independently validated or explicitly disabled; no profitability guarantee.
- [ ] Security, regression and deployment smoke tests pass; rollback available.

Static syntax and indicator reference checks previously passed but must be rerun on the final candidate. A configured test is not a passing test. Record evidence, date, commit and limitations for every gate. Production deployment requires successful pre-release gates and post-deployment smoke tests.
