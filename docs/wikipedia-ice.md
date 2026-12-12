# Standalone reading from revised Wikipedia pages

The [December selection](../sources/wikipedia-everyday-ice-20261201.json)
adds 76 examples from 60 pages in the [revision batch](wikipedia-revisions.md).
They already count toward the research union. The combined Wikipedia reading
collection has 3,476 distinct texts from 3,111 pages.

## Review

Order the 1,751 unread candidates by SHA-256 of UTF-8 ice followed by the text.
Read the first 100 and the first 100 remaining alerts. Alerts include
など, もの, ため, とされ, による, 場合, five consecutive kanji or twelve
consecutive hiragana. Split the rest round-robin into three groups, routing
shorter entries (up to 43 characters) outside specialist and sensitive
topics to individual review. The other 994 entries were deferred automatically
and do not supply negative training labels.

| Group | Read | Shortlisted | Final |
| --- | ---: | ---: | ---: |
| Random | 100 | 14 | 8 |
| Alerts | 100 | 10 | 5 |
| Shorter entries | 557 | 81 | 41 |
| Rechecked earlier picks | 29 | 29 | 22 |

Of 91 provisional picks, a second review removed 15 for missing local
context or qualifications. A claim about when specific rice terraces were
created could otherwise read as a general claim about all surviving terraces.
The practice filter now also screens references to missing sequences,
equations and questions, and a duplicated verb ending. Source records stay
intact. Preserve unreviewed status in the normalized archive.

## Rebuild

Use the previous revision snapshot and the new selection at 5390d6c.
The verified build is build_be5f244083c93c0cc8bf0336518f3099. Three forward
links join adjacent retained ordinals. ZIP and SQLite agree on all records,
revision links and CC BY-SA 4.0 attribution. SHA-256 digests follow.

| File | SHA-256 |
| --- | --- |
| standalone.zip | d35c5b18299c9d27a236f05ea376802a2c26994d4f271060927e1a564fb37979 |
| standalone.sqlite | c42d7afdf58cb20025d6d18e58bd7482ea0b95fbd0dfe9248479f27cf6198e36 |
