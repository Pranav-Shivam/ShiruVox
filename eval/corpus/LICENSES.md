# Eval corpus licenses

All corpus files are excerpts of public-domain works. PDFs are regenerated
from the Project Gutenberg plain-text files by `eval/build_corpus.py` (header,
footer and Gutenberg license text stripped; text re-paginated one block per
page; nothing else altered). Verified 2026-09-24.

| Slug | Work | Source | Status |
|------|------|--------|--------|
| `relativity_part1` | Albert Einstein, *Relativity: The Special and General Theory* (Part I only), tr. Robert W. Lawson, 1920 | https://www.gutenberg.org/ebooks/30155 | Public domain in the US (published 1920) |
| `modest_proposal` | Jonathan Swift, *A Modest Proposal*, 1729 | https://www.gutenberg.org/ebooks/1080 | Public domain (author d. 1745) |
| `art_of_war_1_3` | Sun Tzu, *The Art of War*, Chapters I-III, tr. Lionel Giles, 1910 (translator's notes included) | https://www.gutenberg.org/ebooks/132 | Public domain in the US (published 1910; translator d. 1958, translation published before 1931) |

Evidence: Project Gutenberg states "Most of Project Gutenberg eBooks are in
the public domain in the US. This means that nobody can grant, or withhold,
permission to do with this item as you please" (https://www.gutenberg.org/policy/permission.html).
The "Project Gutenberg" name is a registered trademark; the trademarked
header/footer and license text are not included in the committed files.

Caveats:
- Public-domain status is asserted for the US only. The Lawson translation
  (1920) and Giles translation (1910) were published before 1931 and are US
  public domain; copyright status elsewhere (life+70 jurisdictions) was not
  checked. Giles d. 1958, Lawson's death year not verified for non-US use.
- The Gutenberg Relativity text has equations as image placeholders
  (`image001` ...); formulas are therefore absent from the PDF text.

## YouTube transcripts

Not included yet. Both candidate videos are NASA-produced, and NASA states
its content "generally are not subject to copyright in the United States"
(https://www.nasa.gov/nasa-brand-center/images-and-media/), with exceptions
for third-party material, NASA insignia/logos and identifiable persons.
YouTube does not mark them Creative Commons (license field `None` = standard
YouTube license), so redistribution of the transcript text rests on the NASA
public-domain policy, not a CC grant. Candidates:

- `aU_Z-6snF0Q` - NASA JPL, "The Challenges of Getting to Mars: Getting a Rover Ready for Launch" (2011, 264 s)
- `-_87MZXVA2o` - Webb channel, "Virtual Talk: Gregory L. Robinson, JWST Program Director on the engineering behind Webb" (2021, 839 s)

Transcript download was blocked (`IpBlocked` from `youtube-transcript-api`,
HTTP 429 from yt-dlp), so no transcript or video Q&A was committed. Verify
that third-party content (e.g. Webb partner footage) is absent before
committing a transcript.
