# Native GitHub Projects and Wiki setup

The repository's Issues, Projects and Wiki features are enabled. The issue tracker and wiki source pages are already populated.

## Native project
Create one board from the repository Projects tab, named **DISHA 8.2 — Product & Engineering**. Link it to this repository. Use a board grouped by Status, with Backlog, In Progress, Testing, Ready for PROD, Completed and Blocked. Add a Priority single-select field (P0–P3) and an Area field. Add existing issues #1–#9, and configure the built-in auto-add workflow for this repository's new issues and PRs. Use the built-in issue-closed workflow only when closure reflects acceptance.

## Native Wiki
Initialize the Wiki using Create the first page in GitHub. The complete page source is in docs/wiki. Publish Home and the named pages, including _Sidebar and _Footer, from those files. The same relative Markdown links support navigation between source pages and Wiki pages. With authorized Git access, clone the initialized .wiki.git repository and copy the Markdown pages into its root, review and commit/push using the existing authorized Git credentials. No token should be committed or pasted into a public issue.

## Ongoing
The CI incident tracker opens or updates one issue for the latest failed main CI run, and closes that CI-specific issue after a subsequent successful main run. It does not copy logs or certify production. Track business acceptance separately.
