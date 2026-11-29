# About the texts: what you are reading, and why

This guide is for readers who care about *which* Hebrew and Greek they are looking at: students, pastors, translators, and anyone who has wondered why two Bibles disagree about a verse number. It explains which editions this app uses, why we chose them, what each one is good and bad at, and where the app relies on machine work you should check against a printed edition before you build an argument on it.

The [README](README.md) has the short definitions. This page gives the reasons behind them. Figures quoted here come from the build's own verification report (`data/build_report.md`), which is regenerated every time the database is built.

## The ground rule: open texts only

Every word of Scripture in the app is parsed from a published, openly licensed file. Nothing is typed in by hand, and nothing comes from an AI model's memory. That rule settles most of the choices below, because many of the editions scholars use today are copyrighted and cannot be redistributed freely:

- **Hebrew:** *Biblia Hebraica Stuttgartensia* (BHS) and *Biblia Hebraica Quinta* (Deutsche Bibelgesellschaft). Their base text, the Leningrad Codex, is old enough to be free; their critical apparatus is not.
- **Septuagint:** Rahlfs–Hanhart (Deutsche Bibelgesellschaft) and the Göttingen *Septuaginta* volumes.
- **Greek New Testament:** Nestle–Aland 28 and UBS 5.
- **Lexicons:** BDAG, HALOT and the other standard modern dictionaries.

So the app uses the best editions that can be shared, and tells you what you give up by using them. The aim is for the text to travel freely; where a license asks for attribution or share-alike, the app keeps to it (see the **Sources** page).

## The Hebrew Old Testament

### The text: the Leningrad Codex (WLC)

The Hebrew column is the **Westminster Leningrad Codex**, version 4.20, from the Open Scriptures Hebrew Bible project. It is a careful digital transcription of the **Leningrad Codex** (about 1008 AD), the oldest complete manuscript of the Hebrew Bible. It is the same manuscript that BHS and BHQ print. It is a **Masoretic** text: the consonants are supplied with the vowel points, accents (cantillation marks) and marginal notes of the medieval Masoretes, the scribes who fixed how the text was to be read.

What this means for you:

- **This is one manuscript, not a reconstruction.** No editor has chosen readings from the Dead Sea Scrolls, the Samaritan Pentateuch or the ancient versions. Where scholars think the Hebrew has suffered in copying, you will see the Leningrad reading and no note about it. A printed BHS or BHQ apparatus is the place to check such passages.
- **Vowels and accents are part of the tradition, not the original autographs.** The consonantal text is far older than the pointing. When a word's parsing depends on its vowels, the app is following the Masoretic interpretation.
- **Ketiv and Qere are both kept.** Where the Masoretes wrote one form in the text (*ketiv*, "what is written") and directed that another be read (*qere*, "what is read"), the app stores both and shows both. Glosses and searches follow the Qere, as the reading tradition does.

### The word data: OSHB morphology

Every Hebrew word carries its lemma, Strong's number and parsing from the **Open Scriptures Hebrew Bible** (OSHB / MorphHB). This is human-curated work, not machine guesses, and it covers 100% of the words. OSHB splits each word into its parts (a prefix such as the conjunction or a preposition, the stem, a pronominal suffix), and the app keeps those parts separate, so clicking a word shows each piece with its own lexicon entry.

OSHB writes parsing as compact codes. The app decodes them into plain English with its own decoder, written against the OSHB specification, and the build checks that every code in the Bible decodes.

### The English glosses: STEPBible TAHOT

The gloss line under the Hebrew (the **Glosses** switch) comes from STEPBible's **Translators Amalgamated Hebrew OT** (TAHOT), produced by Tyndale House, Cambridge. These glosses are written *for the word in context*, not copied from a dictionary, so the same Hebrew word can carry different glosses in different verses. They were matched to the WLC words by comparing consonants; 99.95% of the Hebrew words (Ketiv forms excepted) get one.

A gloss is a translator's aid, not a definition. Use it to find your place in the sentence, then open the lexicon.

## The Septuagint

The Septuagint (LXX) is not one book with one text. It is a collection of translations made by different people, in different places, over two or three centuries before Christ, plus some books composed in Greek. Its manuscripts differ, its books are ordered differently from the Hebrew, and several of its books exist in two Greek forms. Any edition has to make choices, and it is worth knowing which ones yours made.

### Why Swete, and not Rahlfs or Göttingen

The two editions most scholars cite are **Rahlfs–Hanhart** (a one-volume *eclectic* text: the editor chooses the best reading from several manuscripts) and the **Göttingen Septuagint** (a multi-volume critical edition, still unfinished). Both are under copyright.

The main Greek column is therefore **H. B. Swete's** *The Old Testament in Greek according to the Septuagint* (Cambridge, 1887–1894). Swete's edition is **diplomatic**: rather than reconstruct an original, it prints the text of one great manuscript and records the others' differences in notes. Usually that manuscript is **Codex Vaticanus** (B, 4th century). Where Vaticanus is missing or damaged, Swete prints another uncial instead. In most of Genesis that is **Codex Alexandrinus** (A, 5th century). The digital Judges in this app is also Swete's Alexandrinus text (the file says so in its title).

The trade-off, honestly stated:

- **Gains.** You are reading what one real ancient manuscript says, including its spellings. Swete is also the historic standard of English-speaking scholarship, and its page and verse references appear in older commentaries.
- **Losses.** Vaticanus has its own errors and peculiarities, and Swete did not correct them in the text. Swete's notes (the variants from other manuscripts) are not in the digital text the app uses, so the app shows you the Vaticanus reading without telling you when other manuscripts differ.

The digital Swete comes from the **First1KGreek** project (Harvard/Leipzig), under CC BY-SA. That share-alike license is why a distributed copy of the app's database is also CC BY-SA.

### Brenton as a cross-check

Sir Lancelot **Brenton's** 1844 Septuagint is in the public domain and also largely follows Vaticanus. It has no word-level tagging here, but it earns its place in two ways. It is an optional column, and it serves as an independent witness for checking Swete. Two digitisations of nearly the same manuscript tradition ought to agree. When aligned on the same verse numbers, Swete and Brenton agree on about 89% of their words over 27,600 verses, and the build fails if the versification mapping ever makes them agree *less* than their native numbering did.

### Machine work in the Septuagint (please read)

Two parts of the Greek Old Testament data are made by machine, and you should treat them accordingly:

1. **Lemmas and parsing.** These came from **Morpheus**, the Perseus Project's automatic analyser of Greek forms, run over Swete by the QuantForgeSoftware/lxx project. The analyser looks at each word on its own, without context, so a form that could be two things (a noun or a verb, say) may be given the wrong one. About 98% of Swete's words have an analysis. Most come straight from Morpheus; a smaller share (about 23,500 words) were inferred from the same form elsewhere in Swete.
2. **OCR corrections.** The digital Swete was made by optical character recognition, and OCR makes errors. The build corrects them only when four things are all true:
   - Morpheus could not analyse the word;
   - Brenton's word at the same place differs by exactly one letter;
   - Brenton's form appears elsewhere in Swete at least twice as a real word;
   - the difference is not a known Vaticanus spelling habit.

   That last test matters. Vaticanus spells some words in ways a modern editor would "fix", and those spellings are real evidence, not errors. On this basis 1,636 words were corrected, and 248 candidates were left alone because they looked like Vaticanus spelling. Every corrected word keeps its original transcription, and the word drawer shows it.

   The transcription also has layout debris, which is removed: verse numbers left in the text (where one marks a verse break the transcription missed, the break is restored), characters written as code points, and in three verses (Judges 18:8, 1 Kingdoms 11:11 and 4 Kingdoms 23:31) part of Swete's footnoted apparatus of Codex A readings that had slipped into the verse. Where that apparatus displaced words, as in 4 Kingdoms 23:31, whose opening clause the transcription lacks, nothing is supplied. The verse shows what the source has.

The Septuagint gloss line is different from the Hebrew and New Testament ones. No in-context English glossing of the LXX exists under an open license, so the Greek OT glosses are short **dictionary** glosses from LSJ, shown in *italics* to mark the difference. They tell you what a word can mean, not what it means here.

### Books that exist in two Greek forms

- **Daniel.** The original Septuagint translation of Daniel (the *Old Greek*) was replaced in the church's Bibles by a later version associated with **Theodotion**. Nearly every Greek manuscript of Daniel has Theodotion; Swete knew the Old Greek from a single manuscript (Codex Chisianus). The app follows church use and reads Theodotion for Daniel, Susanna and Bel. The Old Greek is available as an optional column on those books, covering 487 of their 531 verses.
- **Esther.** Greek Esther is longer than the Hebrew by six large passages, the **Additions A–F** (Mordecai's dream, two royal letters, the prayers of Mordecai and Esther, and others). They are not translations of anything in the Hebrew. The app keeps them distinct from the Hebrew Esther so that the Hebrew and Greek of the shared verses line up.
- **Ezra–Nehemiah and 1 Esdras.** The Septuagint has two books about the return from exile. *Esdras B* (2 Esdras in Greek numbering) is a translation of Hebrew Ezra and Nehemiah as one book; the app splits it at the Nehemiah boundary so each lines up with its Hebrew. *Esdras A* (1 Esdras) is a different, freer retelling and stands as its own book. (Confusingly, the "2 Esdras" of English Apocrypha, a Latin apocalypse also called 4 Ezra, is a third book again. It survives in Latin, not Greek, so only the WEB has it here.)

### Other places the Greek and Hebrew differ

- **Jeremiah** is about one-eighth shorter in Greek, and the oracles against the nations sit in the middle of the book rather than at the end. So Greek Jeremiah 26 is Hebrew and English Jeremiah 46, for example. The versification mapping (below) lines the two up, so the column beside Hebrew Jeremiah 46 shows the matching Greek.
- **The Psalms** are numbered differently for most of the Psalter, because the Greek joins and divides some psalms differently from the Hebrew (Greek 9 is Hebrew 9–10; Greek Psalm 22 is the Hebrew and English 23). The Greek also has a **Psalm 151**, which the app includes.
- **Samuel and Kings** are *1–4 Kingdoms* in Greek, and **Chronicles** is *Paraleipomena* ("things left out"). The app uses the familiar English names.
- **The Prayer of Manasseh** appears in Swete among the **Odes**, the collection of biblical songs printed after the Psalms. The app takes it from there, after checking it against Brenton's text of the Prayer.
- The **Psalms of Solomon** are in Swete but not in the canon of any tradition this app covers, so they are left out.

## The Greek New Testament

### The text: SBLGNT

The New Testament column is the **SBL Greek New Testament** (2010), edited by Michael W. Holmes and published by the Society of Biblical Literature and Logos Bible Software. It is an **eclectic critical text**: like Nestle–Aland, it chooses readings from the manuscripts and earlier editions instead of printing one manuscript. It differs from NA28 in a few hundred places, most of them small. Unlike NA28 it may be freely shared with attribution (CC BY).

The app takes the text from the **official SBLGNT source files**, with their apparatus. The SBLGNT apparatus compares its text with four other editions:

- Westcott–Hort;
- Tregelles;
- the Greek text behind the NIV;
- Robinson–Pierpont, a Byzantine text close to the Majority Text.

It is not a full manuscript apparatus like NA28's, but it shows you where the major printed editions part ways. That is often exactly where the interesting textual questions are.

(An early version of this app used a third-party copy of the SBLGNT that turned out to be corrupted in places, which is why we went back to the official files. If you ever see a difference between this app and a printed SBLGNT, please treat it as a bug.)

The New Testament is not the **Textus Receptus**, the Greek behind the King James Version. Where the KJV has a verse or phrase that the critical texts omit, the SBLGNT apparatus usually notes it under Robinson–Pierpont. The WEB's English, which follows the Majority Text in the New Testament, will often still have it.

### The word data: STEPBible TAGNT

Lemmas, Strong's numbers, parsing and in-context English glosses come from STEPBible's **Translators Amalgamated Greek NT** (TAGNT), from Tyndale House. TAGNT tags the words of several editions at once and marks which edition has which reading, so it can be matched to the SBLGNT word by word.

The match covers 99.98% of the words. The 34 untagged words are places where the SBLGNT has a reading that none of the editions TAGNT tags shares. They are real, if rare, editorial choices by the SBL editor, not errors (Mark 1:41, where the SBLGNT reads ὀργισθεὶς, is the best known). The build report lists them all.

## The English: the World English Bible

The **WEB** is a public-domain modern English translation, a volunteer revision of the American Standard Version (1901). It was chosen because it is free, complete, and includes the deuterocanonical books, among them Greek Daniel and Greek Esther as whole books.

Keep in mind that the WEB is a *translation with its own base texts*. In the Old Testament it translates the Hebrew, so when you read it beside the Septuagint you are comparing Greek against an English rendering of the Hebrew. That is useful, because differences between them often show you where the Greek translators read or understood the Hebrew differently. It also means the English will not "match" the Greek column, and it shouldn't.

## The lexicons

The lexicons in the app are the great public-domain dictionaries of the nineteenth and early twentieth centuries. They are still valuable, and they are also old. Here is what each is good for, and where it shows its age.

- **Strong's** (1890). James Strong numbered every Hebrew and Greek word in the King James Bible. The numbers are an excellent **index**: almost every Bible tool uses them, and they let you jump from a word to all its occurrences. The definitions are short and were written to explain the KJV's choices. Use them as signposts, not as the last word. Strong's numbers are also coarse: one number can cover words a modern lexicon would separate, and where OSHB gives a finer number (an extended Strong's such as H1254a), the app uses it.
- **BDB** — Brown, Driver and Briggs, *A Hebrew and English Lexicon of the Old Testament* (1906). For a century the standard Hebrew dictionary, and its organisation by root still repays study. It predates the discovery of **Ugaritic** (1929) and of the Dead Sea Scrolls, which changed our understanding of many rare words, so modern lexicons (HALOT, DCH) sometimes disagree with it. The open digital BDB is still being transcribed: many entries are complete, but many are so far only an outline of the senses.
- **Thayer's** — J. H. Thayer, *A Greek-English Lexicon of the New Testament* (1889). Thorough, and still useful for its references. It was written just before the great papyrus finds from Egypt, which showed that much New Testament vocabulary once thought special ("biblical Greek") was ordinary everyday Greek. BDAG, the modern standard, draws heavily on that evidence.
- **LSJ** — Liddell, Scott and Jones, *A Greek-English Lexicon*, the standard dictionary of ancient Greek as a whole. It covers the Septuagint's vocabulary, which New Testament lexicons don't. Its emphasis is classical Greek, so its first sense for a word may be the Athenian one, not the sense a Jewish translator in Alexandria had in mind. Here it supplies the Septuagint glosses and a second opinion on New Testament words.

## Septuagint equivalents

When you open a Hebrew word, the app shows which Greek words the Septuagint most often uses for it; when you open a Greek word, which Hebrew words it usually renders. This is one of the oldest and most fruitful ways of studying biblical vocabulary. The New Testament writers' Bible was largely the Greek one, so knowing that a Greek word habitually stands for a particular Hebrew one can show the Old Testament freight a New Testament word carries.

These equivalents are **statistical**. They are not a word-by-word alignment made by a scholar. For each Hebrew–Greek pair, the build counts how often the two appear in the same verse of the aligned Hebrew and Greek texts, relative to how often each appears at all (a *Dice score*). Over about 22,000 aligned verses this works well for common words. The build checks, for example, that the strongest equivalents for the Hebrew words for God, the LORD and earth are the expected Greek words, and that *davar* ("word, matter") is rendered chiefly by *logos* and *rhēma*. It is weaker for rare words, and it can be thrown off by words that merely keep each other company, such as the article. Treat the list as a lead to follow up, not as evidence in itself. A tool such as Hatch–Redpath's *Concordance to the Septuagint* is the proper check.

## Verse numbers

### Why they differ

Chapter divisions were added in the 13th century and verse numbers in the 16th, long after the texts were written, and different traditions drew the lines in different places. The Hebrew Bible, the Septuagint, the Latin Vulgate and English Bibles each have their own numbering, and they disagree in hundreds of places. A few common examples:

- **Psalm titles.** In Hebrew numbering a psalm's title ("A psalm of David…") is usually verse 1. In English Bibles it is unnumbered, so the English verse numbers run one behind the Hebrew in many psalms.
- **Malachi.** The English Malachi 4 is part of chapter 3 in Hebrew (English 4:1 is Hebrew 3:19).
- **Joel.** The English Joel 2:28–32 is chapter 3 in Hebrew, and English chapter 3 is Hebrew chapter 4.
- **Chapter starts.** Some chapters begin a verse earlier or later; Hebrew Genesis 32:1 is English Genesis 31:55, for example.

### How the app handles it

Each edition is stored with **its own native numbering**, exactly as printed, so a reference you look up in a printed WLC, Swete or Brenton matches what the app has for that edition. All editions are then mapped onto one shared grid, called **Standard numbering**: English numbering as in the NRSV, with psalm titles as "verse 0". The columns you read side by side line up on that grid, and the reader shows the native reference whenever it differs.

The mapping rules come from STEPBible's **TVTMS** (*Translators Versification Traditions with Methodology for Standardisation*), a public dataset compiled by Tyndale House that describes each tradition's numbering and how it converts to the standard grid. Where TVTMS does not cover a particular printed edition's quirks (Swete's numbering of the Esther additions, or the WEB's printing of Susanna and Bel as Daniel 13 and 14), the app adds a documented fix in `pipeline/versification_overrides.tsv`. The build tests each fix against the text of a second edition before trusting it. Where no fixed rule was right, the two Greek editions are aligned by comparing their text. Examples are Brenton's Esther additions and Swete's Letter of Jeremiah, Brenton's own chapter divisions in Jeremiah's oracles against the nations, and the Greek "miscellanies" in 1 Kings (3 Kingdoms) 2.

TVTMS itself sometimes misses a printed edition. Its rules recognise a numbering tradition by small tests, such as which verse ends a chapter or which of two verses is longer. When Swete's psalm has two verses of exactly equal length, or Swete prints a psalm title on its own line where the rule expects it inside verse 1, no rule fires. The build then uses the rule set that fails only on such inconclusive tests, and the build report lists every chapter where it did so. In a few places TVTMS's data has a slip (its rows for Swete's Jeremiah 30:1–5 are numbered 30:17–21), and in a few the transcription does: Swete's Psalm 88:48 is labelled 84, and Judith 9:14 is labelled 19. These are corrected and documented in the pipeline.

Two checks guard the result. **No Standard verse may receive two whole verses of the same book**, which is what happens when a verse keeps its own number on the wrong row. And **where Swete and Brenton print the same text under the same verse number, they must land on the same Standard row**, because otherwise one of them is misplaced. Each disagreement this check turned up was settled with the Hebrew as referee: the Hebrew–Greek equivalents (above) show which Standard row's Hebrew matches the Greek words. For the deuterocanon, which has no Hebrew, the referee was the steadiness of the English-to-Greek length ratio along the chapter. Three disagreements are known and accepted, each for a stated reason: Ezekiel 21:1, where the two editions number the chapter differently and both verses are the same formula, and Exodus 39:10 and 39:12, in the Greek tabernacle account, where the traditions genuinely differ. A third check looks for the same text under a *nearby* number on different rows. That is the sign that one edition numbers a chapter its own way, skipping, splitting or joining verses, while TVTMS kept its numbers, as in Swete's 1 Kings 6 or Proverbs 19. About 70 single verses remain where the editions simply divide a verse differently. Two passages are open questions, because the sources here don't settle the Standard (NRSV) numbering: 4 Maccabees 8 and the Song of the Three Young Men (Greek Daniel 3:53–72), where even the WEB numbers its verses differently from the Greek.

Some mappings are not one-to-one. One edition's verse may be **merged** into, or be only **part** of, another's, and the app records which. So when a Greek verse covers more or less than its English neighbour, that is the versification, not a mistake.

### Catholic and Orthodox order

Catholic and Orthodox Bibles read Daniel and Esther with their Greek material in place: the Prayer of Azariah and the Song of the Three inside Daniel 3, Susanna and Bel as chapters 13–14, and Esther's additions where they fall in the story, lettered A–F. Choosing the Catholic or Orthodox canon in the book picker shows those books in that order, while the Protestant setting shows the Hebrew order with the additions as separate books.

## The commentaries

The ¶ button beside a verse opens eight commentaries, spanning about 1,800 years. They were chosen to cover a spectrum: they come from different centuries, traditions and purposes, and they often disagree. That is deliberate. A student learns more from hearing several careful voices and asking why they differ than from one voice that sounds final. Each commentary's tab says where it comes from, and the Sources page has the full attribution.

### The eight voices

**Tyndale Open Study Notes** (Tyndale House Publishers, 2022; CC BY-SA). *A modern evangelical Protestant study Bible.*

- **What it is:** notes for general readers on nearly every verse and passage, plus book introductions, about 300 theme articles and about 120 profiles of people.
- **Its strengths:** it is the most readable of them, and it is good on historical background and on how a passage fits the whole Bible.
- **What to watch:** it reads the Bible from within one theological tradition, so where Christians disagree (on creation, the sacraments or the end times, for example) it gives one view, not a survey. The phrases it quotes come from the New Living Translation, which is why they won't always match the WEB's wording.

**Translation Notes** (unfoldingWord, release v92; CC BY-SA). *Evangelical, and written for Bible translators.*

- **What it is:** about 92,000 short notes on the Hebrew and Greek words themselves: idioms, figures of speech, implied meaning, grammar. Each note quotes the original words it explains, and the reader links them to those words in the Hebrew or Greek column. Hover over a note to see its words highlighted, or click a Hebrew or Greek word to see the notes about it.
- **Its strengths:** it is the closest of them all to the original languages. For a student it is a guided tour of how Hebrew and Greek actually work: why a phrase is a metaphor, what a passive verb implies, what an idiom meant.
- **What to watch:**
  - A third of the notes are about translation technique (how to handle passive verbs, pronouns or word order in another language). The reader hides those unless you ask for them.
  - The notes' "alternate translations" are suggestions for translators, not claims about what the text must mean.
  - Their Greek is based on a slightly different edition from the SBLGNT, so about 1,200 of the 35,000 Greek notes point to only some of their words, or just to the verse.

**The Church Fathers** (2nd–8th centuries; English translations edited by Philip Schaff, 1885–1900; public domain). *The early church, East and West.*

- **What it is:** about 21,700 excerpts from the Fathers' sermons, commentaries and letters, each filed under the verse it discusses. The voices are 73 Fathers, led by John Chrysostom and Augustine, with Tertullian, Cyprian, Irenaeus, Basil, Gregory Nazianzen, Athanasius, John of Damascus, Aphrahat and many more. It is strongest on the Psalms and the New Testament. The panel lists the Fathers in date order and names each Father and the work quoted.
- **Its strengths:** it reaches far beyond the Gospels, and it includes the great Eastern voices that Orthodox readers know best, Chrysostom above all. Like the Catena, it shows how the early church read Scripture: theologically, pastorally and often allegorically.
- **What to watch:**
  - **These are extracts.** Some stop mid-thought, and a few are only loosely about the verse they are filed under (a Father quoting a verse in passing). Follow the work named to read the whole passage.
  - **The translations are Victorian.** Their English is that of the 1880s.
  - **The deuterocanon gets little:** about a hundred excerpts, mostly on Sirach and Wisdom.
  - **Some Fathers are thinly represented.** Jerome and Ambrose appear much less than their importance deserves, because their big commentaries exist here only in translations we left out (see below).
- **How it was checked:** the collection these excerpts come from mixes genuine public-domain translations with modern paraphrases, machine (AI) translations and copyrighted modern authors, and its source links aren't reliable. So the reader keeps an excerpt only if its own words are found in Schaff's published translation, ignoring any Bible text it quotes. That rule kept about 21,700 of 104,000 excerpts (`pipeline/curate_fathers.py`). A sample of the kept excerpts was found word for word in Schaff, and a sample of the dropped ones was rightly dropped.

**Catena Aurea** (compiled by Thomas Aquinas, c. 1263; English translation under J. H. Newman, 1841–45; public domain). *The Church Fathers.*

- **What it is:** a "golden chain" of comments from the Fathers (Chrysostom, Augustine, Jerome, Gregory the Great, Hilary and many others), linked passage by passage through the four Gospels. Each comment names its Father and work, so you can see who said what.
- **Its strengths:** with the Church Fathers below, it is the oldest voice here, and the one Catholic and Orthodox readers share with the early church (and Protestants inherit too). It reads Scripture devotionally, theologically and often allegorically, not historically. That is its strength, not a defect: it shows how the church read the Gospels for its first thousand years.
- **What to watch:**
  - It covers the Gospels only.
  - Each section opens with the verse in Newman's translation of the Latin Vulgate, so the wording differs from the WEB.
  - Its comments are extracts chosen by Aquinas, not complete works. To read a Father in full, follow the reference he gives.

**Matthew Henry, *Commentary on the Whole Bible*** (1706–21; public domain). *English Nonconformist, of Puritan heritage.*

- **What it is:** the classic devotional commentary in English. It goes section by section through every book, drawing out lessons for faith and life and quoting the King James Version as it goes. Henry died after finishing Acts, and other ministers completed the rest of the New Testament from his notes.
- **Its strengths:** warm, practical and quotable. For three centuries it has shaped how English-speaking Protestants preach. It shows how a pastor reads Scripture for a congregation.
- **What to watch:**
  - **It isn't a technical commentary.** It rarely discusses the Hebrew or Greek.
  - **It reads the whole Old Testament in the light of Christ,** which is a theological reading, not a historical one.
  - **Its entries are long,** because it comments on whole sections, so the panel collapses them.

**Adam Clarke, *Commentary and Critical Notes*** (1810–26; public domain). *Wesleyan Methodist (Arminian).*

- **What it is:** a learned verse-by-verse commentary by a Methodist scholar and linguist. It covers Hebrew and Greek words, variant readings, ancient versions, history and customs, and the natural science of his day, alongside doctrine.
- **Its strengths:** it gives an Arminian voice. On questions such as predestination and free will it often disagrees with the Reformed and Lutheran voices here. It is the most granular of the classic commentaries, with notes on about 21,000 verses, and the one most interested in the original languages.
- **What to watch:**
  - **Some of its history and science is long out of date.**
  - **Its Hebrew and Greek are rough in this edition:** the Hebrew is unpointed and the Greek mostly lacks accents. Check any word in the reader's own columns.
  - **Each book's preface sits with its comment on the opening verse.**

**Wace (ed.), *The Apocrypha*, the "Speaker's Commentary"** (1888; public domain). *Church of England scholarship of the 19th century.*

- **What it is:** the one full commentary on the deuterocanonical books in the reader. It has a long introduction to each book, then verse-by-verse notes on the text, the ancient versions (Greek, Latin, Syriac, Hebrew and Aramaic), history and interpretation. It covers the whole King James Apocrypha, in two volumes. The contributors are J. H. Lupton (1 and 2 Esdras), J. M. Fuller (Tobit and the Rest of Esther), C. J. Ball (Judith, the Song of the Three Holy Children, Susanna, Bel and the Dragon, the Prayer of Manasses), F. W. Farrar (Wisdom), Alfred Edersheim (Sirach), E. H. Gifford (Baruch and the Epistle of Jeremy) and George Rawlinson (1 and 2 Maccabees). The Epistle of Jeremy is Baruch 6, and its introduction is on 6:1.
- **Its strengths:** serious scholarship on books that most commentaries skip. Its notes on 2 Esdras include the "missing fragment" of chapter 7 (found in 1875 and absent from the King James Version). Edersheim's Sirach, written just before the Hebrew manuscripts of Sirach were found in the Cairo Genizah (1896), works back to the lost Hebrew from the Greek, Syriac and Latin; his notes on the translator's Prologue are on 1:1, titled "On the Prologue".
- **What to watch:**
  - **It was made from scanned pages by OCR.** The English is mostly accurate, but expect occasional misread words and garbled reference lists. `[Greek]` and `[Hebrew]` mark words the scan didn't capture. The Hebrew Wace's contributors quote was read again from the page images with Tesseract's Hebrew model, and is shown where it could be read; it comes out without vowel points even where the page has them, and words it couldn't read are still `[Hebrew]`. Ball quotes the Greek versions closely, so his notes on the additions to Daniel and the Prayer of Manasses have more `[Greek]` gaps than the rest.
  - **Sirach predates the Hebrew finds.** Edersheim often reconstructs what the Hebrew "must have" said; since 1896 much of the Hebrew is known, and modern commentaries check his guesses against it.
  - **It comments on the King James Apocrypha,** so its quoted phrases are the KJV's, and its verse numbers are the KJV's. The reader converts them: for example, the KJV's 2 Esdras 7:36–70 is the NRSV's 7:106–140, and the KJV's Tobit 7:11–18 is Standard 7:11–16.
  - **Its Anglican scholarship is of its time.** Its judgements on dates and authorship are 19th-century ones.
- **How it was made:** `pipeline/curate_wace.py` reads the scans' OCR, separates the notes from the KJV text printed above them, and keys each note to its verse. It then checks the phrase each note quotes against the KJV text of that verse; the phrase is found there for 88–99% of notes, depending on the book (Edersheim, in Sirach, often quotes his own rendering instead). The KJV prints the Prayer of Manasses without verse numbers, so Ball's notes on it are keyed by finding their phrase in the KJV. Volume 2's scan came with OCR that lost every Greek letter, so `pipeline/ocr_wace.py` reads its pages again with Tesseract, once in English and once in English and Ancient Greek, and takes each Greek word from the second reading. The pages of both volumes are also read in English and Hebrew, and where the parser finds Hebrew (the places it would otherwise mark `[Hebrew]`), it uses that reading if Tesseract was confident of it. The OCR reads a printed Hebrew phrase left to right, so the parser puts its words back in reading order. The OCR engine is [Tesseract](https://github.com/tesseract-ocr/tesseract), with its English, Ancient Greek and Hebrew models from [tessdata_best](https://github.com/tesseract-ocr/tessdata_best) (both Apache 2.0); we're grateful to its developers. Three runs of its pages were photographed twice, and only the clean capture is used. Everything a person should check against the page images is listed in `pipeline/wace/review_vol1.tsv` and `review_vol2.tsv`. Corrections made after checking a page go in `pipeline/wace/corrections_vol1.tsv` and `corrections_vol2.tsv`, each with its reason. Letters lost from the scan itself (not just misread) are supplied in [square brackets], as editors do, so you can see what is reconstruction.

**Keil & Delitzsch, *Biblical Commentary on the Old Testament*** (German 1860s–70s, English translation published by T&T Clark; public domain). *Conservative German Lutheran scholarship of the 19th century.*

- **What it is:** a detailed commentary on the Hebrew text of the whole Old Testament: grammar, word meanings, history and theology, written by two of the most learned Hebraists of their day. It was written in conscious argument with the historical criticism of its time. It defends the traditional authorship and unity of the books, so you'll often see it answering critics.
- **Its strengths:** for depth on the Hebrew it is still valuable, and it is the most technical of them.
- **What to watch:**
  - **It is dated.** It predates modern archaeology, the Ugaritic texts (1929) and the Dead Sea Scrolls (1947). Its comparative philology is that of its century, and modern commentaries often disagree with it.
  - **Its Hebrew is unreliable in this edition.** The digital transcription has no vowel points and has systematic letter errors (ת typed as ח, for example). Read its Hebrew as a pointer and check the word in the Hebrew column.
  - **Introductions live with the opening comment.** The module keeps each book's introduction together with its comment on the opening verses, so the first entry in each book is long.

### How they differ, at a glance

| Commentary | Written | Tradition | Asks mainly | Covers |
|---|---|---|---|---|
| Church Fathers | 2nd–8th c. | early church, East and West | how did the Fathers preach and teach this? | whole Bible, mostly Psalms and NT |
| Catena Aurea | c. 1263 (Fathers 2nd–8th c.) | patristic, compiled by a Catholic | how did the Fathers read the Gospels? | the Gospels |
| Matthew Henry | 1706–21 | Nonconformist (Puritan heritage) | what does this teach us to believe and do? | all 66 books |
| Adam Clarke | 1810–26 | Wesleyan Methodist | what do the words, history and customs show? | all 66 books |
| Keil & Delitzsch | 1860s–70s | Lutheran | what does the Hebrew say, and is the tradition right? | the Old Testament |
| Wace (Apocrypha) | 1888 | Church of England | what do the versions and history show about these books? | the King James Apocrypha (1 Esdras to 2 Maccabees) |
| Tyndale | 2022 | evangelical Protestant | what does it mean, in its world and the whole Bible? | all 66 books |
| Translation Notes | current release 2026 | evangelical | what do these Hebrew/Greek words do? | 61 books (not yet 1–2 Chronicles, Isaiah, Jeremiah, Ezekiel) |

The deuterocanonical books are covered by Wace, every book of the King James Apocrypha, and by about a hundred excerpts from the Fathers (mostly on Sirach and Wisdom). Wace doesn't cover the books found only in Orthodox Bibles (3 and 4 Maccabees and Psalm 151), since they aren't in the King James Apocrypha.

The spectrum has limits too. Six of the eight are Protestant or Anglican, and there is no open modern Catholic or Orthodox commentary we could include. The Fathers and the Catena are the voices Catholic and Orthodox readers will recognise as their own.

### Reading them well

- **Notice what each one is answering.** A disagreement is often a difference in question, not in answer. The Fathers asking what a parable teaches about Christ and Keil asking what a Hebrew verb tense implies are not contradicting each other.
- **Check claims against the text.** When a note makes a point about a Hebrew or Greek word, click the word: the parsing and lexicons are one click away.
- **Notice the date.** A 19th-century claim about history or language may have been overtaken. A 4th-century reading may be more about theology than history, and is meant to be.
- **The commentaries are not Scripture,** and the app keeps them visibly separate from the text, in the panel.

### How they are attached to verses

All eight number verses the English way (Wace by the King James Apocrypha's numbering, which the reader converts), which matches the reader's Standard numbering almost everywhere. Notes are attached to the Standard verses they cover. A note on a passage (Tyndale often comments on a whole section, and Keil & Delitzsch on several verses at once) appears on every verse in it. Translation Notes are also tied to the Hebrew or Greek words they quote. Those links were made by matching the quoted words against the WLC and SBLGNT: 100% of the Hebrew notes and 99.6% of the Greek notes found their words. Where a Greek note's words aren't in the SBLGNT, the note stays on its verse. Where Hebrew numbering differs (English Jonah 1:17 is Hebrew Jonah 2:1), the link still points to the right Hebrew words.

## A checklist before you rely on something

The app is meant for serious reading, and it tries hard to say where its data is weaker. In short:

| Data | Made by | Confidence |
|---|---|---|
| Hebrew text (WLC) | careful human transcription | high — but one manuscript, no apparatus |
| Hebrew parsing (OSHB) | human-curated | high |
| Greek NT text (SBLGNT) | critical edition, official files | high |
| Greek NT parsing (TAGNT) | human-curated, matched by the build | high |
| Septuagint text (Swete) | OCR of a diplomatic edition, 1,636 corrections by rule | good — check a printed edition for anything that matters |
| Septuagint parsing (Morpheus) | machine analysis without context | fair — verify forms that could be parsed two ways |
| Septuagint glosses (LSJ) | dictionary, not in context | a hint only |
| Hebrew–Greek equivalents | statistics over aligned verses | a lead to follow up |
| Cross-references (OpenBible.info) | crowd-sourced, ranked by votes | a starting point |
| Lexicons | public-domain classics, 1889–1940 | valuable, dated — compare with a modern lexicon |
| Commentaries | eight voices, 2nd–21st century | voices to weigh, not authorities; Keil & Delitzsch's Hebrew is unreliable in this edition |
| Language notes linked to words | quotes matched to the WLC/SBLGNT by the build | high for Hebrew; a few Greek notes only partly match |

## Further reading

If this page has whetted your appetite, these standard introductions explain the background in far more depth:

- Emanuel Tov, *Textual Criticism of the Hebrew Bible*: the manuscripts, the Masoretes and how the Hebrew text was transmitted.
- Karen H. Jobes and Moisés Silva, *Invitation to the Septuagint*: a readable introduction to the LXX, its editions and its use in New Testament study.
- Bruce M. Metzger and Bart D. Ehrman, *The Text of the New Testament*, and Metzger's *A Textual Commentary on the Greek New Testament*: how the New Testament text was copied and how editors choose between readings.
- H. B. Swete, *An Introduction to the Old Testament in Greek* (1900; public domain): Swete's own account of the Septuagint and its manuscripts, written as a companion to the edition used here.
