# Project rules

## Save locally first, then push
All code is written and saved in the local work tree (the user's own checkout) first, and only then pushed to GitHub. Never push code that has not first been saved in the local work tree. If no local checkout is reachable in a session, say so and ask before pushing.

## Conventions
- Python is preferred. TypeScript is fine when the task calls for it.
- Tests use pytest and live next to the code they cover. Run them before pushing.
- Every project folder has a README with steps to verify it on the user's local install: the commands to run and the output to expect.
- Say plainly what was tested in a sandbox and what was only tested locally. Never claim a local check that was not run.
