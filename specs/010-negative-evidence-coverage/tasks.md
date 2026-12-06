# 010 tasks

Legend: **HAND-WRITTEN — learner implements** · **AI may implement**

| # | Task | Scenarios | Who |
|---|---|---|---|
| T-010-01 | **RED:** tests for SC-010-01…19. The fixture numbers are in the spec, so write the expected values by hand | all | **HAND-WRITTEN — learner implements** (the tests *are* your understanding of the model) |
| T-010-02 | Event stream builder (sightings with effective review status, sessions with coverage + outcomes, checks) | SC-010-05, 06, 07, 11 | AI may implement |
| T-010-03 | **The Bayes update:** time update, not-seen / accepted / pending / abstain likelihoods, log-space normalisation, explain steps | SC-010-01…10, 12 | **HAND-WRITTEN — learner implements** (the core learning goal; AI may review afterwards) |
| T-010-04 | **Positive-evidence form for pending sightings** (the default vs your alternative), plus the ADR | SC-010-08 | **HAND-WRITTEN — learner implements** |
| T-010-05 | Recall table, r₀ priors, `size_class` fields | SC-010-04 | AI may implement |
| T-010-06 | Belief + compare endpoints, the v1/v2 switch, the "Why?" drawer | SC-010-12, 13 | AI may implement |
| T-010-07 | Hide-and-seek CLI: plan (sealed truth, seed), placed, score (event cut-off, no truth access in the locator) | SC-010-16, 17, 19 | AI may implement |
| T-010-08 | **Metrics:** top-k with ties, Brier, log loss, reliability bins, ECE, search time, paired bootstrap | SC-010-14, 15 | **HAND-WRITTEN — learner implements** (the hide-and-seek evaluation) |
| T-010-09 | Recall MLE (`fit-recall`) | SC-010-18 | **HAND-WRITTEN — learner implements** |
| T-010-10 | Baselines B1–B5 and the report generator (tables, reliability PNG) | Metrics | AI may implement |
| T-010-11 | Simulation trial generator + `make eval-locator` in CI with the regression threshold (top-3 −5 points fails, per 04-workflow) | Metrics | AI may implement |
| T-010-12 | Run ≥ 3 real hide-and-seek runs over 2 weeks. Write up the results table, and what the reliability diagram says, in the README | Metrics | **HAND-WRITTEN — learner implements** |
