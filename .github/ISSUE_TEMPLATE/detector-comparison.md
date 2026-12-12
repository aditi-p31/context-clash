---
name: Detector comparison
about: Share a reproducible benchmark run, including unsupported inputs or missed conflicts.
title: "[Benchmark] "
labels: ""
assignees: ""
---

Which detector and revision did you evaluate? Link to the method or a public implementation if possible.

Which split did you use (92 development pairs, 149 test pairs, or another sample)? How many pairs could the detector read? Describe any excluded pairs or abstentions and how they affect the reported numbers.

How did you turn the detector output into a score or alert for each pair? When did you choose the threshold or tune the method? Mention any use of the test labels during development.

What did you find? For binary alerts, include true positives, false positives, false negatives and true negatives. For rankings, include AUROC and average precision. The optional top 37 comparison is exploratory and applies to the full test split.

What would help someone reproduce the run? A public command, report, or a short description of the setup is enough to get started. Mention any decision or change the comparison informed. Please keep private instructions, paths, credentials and logs out of the report.
