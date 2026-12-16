# Fieldnotes changes

## Article-card conversation links

Inspired by the useful engagement details shown in community article feeds,
Fieldnotes article cards now show a comment count next to the like and reading
time metadata. Selecting the count opens the article at its conversation
section.

Counts include approved, visible, non-deleted comments and replies. The count
is added to the shared published-post query, so it is available across article
lists without an extra query per card.

## Localization

Added singular and plural comment-count translations for French and Arabic,
and rebuilt both compiled message catalogs.

## Files changed

- `src/posts/services.py` — annotate published posts with visible comment counts.
- `src/templates/posts/_post_grid.html` — render the count as a link to `#comments`.
- `src/posts/tests.py` — cover counts, hidden/unapproved/deleted comments, replies,
  and the destination link.
- `src/locale/fr/LC_MESSAGES/django.po` and `.mo` — French translations.
- `src/locale/ar/LC_MESSAGES/django.po` and `.mo` — Arabic translations.

## Verification

- All 35 `PublicPostViewTests` passed.
- Ruff passed for the changed Python files.
- French and Arabic singular/plural translations were checked.
- The local homepage responded with HTTP 200.
