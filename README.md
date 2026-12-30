# Drop Board

A notice board for Magic: The Gathering drops, for Ireland and the EU: https://jryano0.github.io/drop-board/

- The page is static. `app.js` draws it from `data.json`.
- `checker.py` runs once an hour in a scheduled Claude task. It reads Wizards' official Bluesky accounts, records drops and sends alerts.
- Dates come only from Wizards' own posts, emails and announcements.
- This repository is public, so no alert names, email addresses or email links belong in it.

Run the tests with `python -m pytest`.

Drop Board is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.
