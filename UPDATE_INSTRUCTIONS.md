# MostCited1000: full-text retrieval update

This is an update-only bundle for your working GitHub repository, not a new starter project. Do not replace your repository or upload your local state folder.

1. In the GitHub repository Settings > Secrets and variables > Actions > Variables, temporarily set DAILY_ENABLED to false if it is enabled. Wait for any already-running action to complete.
2. Extract this ZIP. Open the extracted 'update' folder. From the Code tab of the repository, choose Add file > Upload files at the repository root. Drag the contents of the update folder (mostcited.py, requirements.txt, README.md, and the tests folder) into the upload page. Check that GitHub shows tests/test_mostcited.py, not test_mostcited.py at the root or an extra update/ directory. Commit to your default branch.
3. Leave all secrets, variables (other than the temporary daily toggle), workflow files, images, and state/history.json as they are. No additional API key is required.
4. Actions > MostCited1000 Daily Edition > Run workflow > preview > Run workflow. In the 'Generate carousel' step, look for 'Full text obtained: ...'. A missing-full-text notice means all verified public source routes were exhausted and the usual manual-review process applies. A preview may use OpenAI credits, but does not publish.
5. If the preview is good, set DAILY_ENABLED back to true if you want scheduled posts. Do not manually publish again on a day when an edition has already been posted.
6. If you also use the project on your Windows computer for manual PDF review, copy the same four files into that local project's root (preserve the tests folder), replacing the corresponding files only. In your activated Anaconda environment run 'python -m pip install -r requirements.txt' from the local project folder before your next manual review.

What has changed: OpenAlex cached PDF and structured XML, Europe PMC open-access JATS XML, indexed OA PDFs, publisher/repository full-text HTML, identity checks, 400,000-character extraction limit and transient public-GET retries. No design, caption, ranking, publication history or credential changes. All 37 local regression tests passed using offline or mocked sources; live source availability is tested by your preview. Source completeness checks are heuristic, not a guarantee.

The update folder intentionally contains no private paper text, state files, workflow definitions, or credentials. Do not upload this instruction file.
