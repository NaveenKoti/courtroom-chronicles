# Gemini case-notes task: tags and keywords addition

Paste the block below at the END of the prompt of the Gemini scheduled task that writes each
episode's `epNNN.json` (the "case notes" task). Leave everything above it as it is.
It adds two fields, `tags` and `keywords`, so every new episode is ready for the site's tag
pages and search with no extra work. Episodes up to EP073 get theirs from `data/tags.json`
and `data/search-keywords.json` in the repo; the site merges both sources.

When the tag list on the site grows, refresh the "Preferred tags" lines from the
`groups` in `data/tags.json` (everything except "Cases and events").

---- copy from here ----

PRIORITY ADDITION (tags and keywords, Dec 2026). Applies to every new episode JSON. Do not change any other field or rule.

Add two top-level fields to the JSON, after "theme":

"tags": a flat list of 4 to 8 short strings.
- Exactly one tag for the case or event, written the way people search for it, for example "Nithari killings", "Uphaar cinema fire", "Kesavananda Bharati case". A case's popular name may contain a party's name if that is how the case is known.
- Then the court if it is not the Supreme Court (for example "Delhi High Court", "Sessions court"), the city and the state where the events happened, the main act or legal idea, and one or two case themes.
- Take every tag except the case or event name from the preferred list below, copied letter for letter. Add a new label only when nothing on the list fits, at most one per episode, in the same style (1 to 4 words, capital first letter).
- Do not repeat anything already in "topics" (for example "Criminal law", "Evidence").
- Never a person's own name: no judge, lawyer, accused, victim, witness or police officer. The only exception is a case name that contains a party's name.

Preferred tags:
- Courts: Constitution Bench; Allahabad High Court; Bombay High Court; Calcutta High Court; Delhi High Court; Karnataka High Court; Kerala High Court; Privy Council; Sessions court
- Places: Delhi; Mumbai; Bengaluru; Pune; Bhopal; Bihar; Gujarat; Karnataka; Kerala; Maharashtra; Punjab; Rajasthan; Tamil Nadu; Uttar Pradesh
- Laws and acts: Companies Act; Consumer Protection Act; Environment Protection Act; Information Technology Act; Official Secrets Act; Passports Act; Patents Act; Representation of the People Act
- Legal ideas: Absolute liability; Accomplice evidence; Basic structure doctrine; Burden of proof; Circumstantial evidence; Confessions; Constitutional amendments; Constitutional morality; Corpus delicti; Criminal conspiracy; Criminal negligence; Due process; Dying declaration; Electronic evidence; Eyewitness testimony; Fair trial; Grave and sudden provocation; Habeas corpus; Last seen together; Letter petitions; Polluter pays; Sovereign immunity; Transfer of trial; Whole-life sentence
- Case themes: 1975 Emergency; Access to medicines; Acquittal overturned; Arrest and detention; Assassinations; Autopsy evidence; Ballistics; Censorship and free expression; Chain of custody; Colonial-era laws; Compensation from the State; Concealed bodies; Conviction overturned; Corporate accountability; Custodial violence; Death penalty; Divorce; DNA evidence; Doctors and hospitals; Election disputes; Euthanasia; Evidence tampering; Fingerprints; Fire deaths; Flawed investigations; Fraud and forgery; Gas leak disasters; Governor's powers; Hazardous industries; Hostile witnesses; Housing and land; Identity disputes; International law; Kidnapping; LGBTQ rights; Mental illness and the law; Mob violence; Narco-analysis; Pardons and clemency; Poisoning; Police accountability; Pre-independence cases; Prisoners' rights; Religion and the law; Serial killings; Skull superimposition; Terror attacks; Violence against women; Women's rights; Wrongful prosecution; Jury trial; Dowry deaths; Drunk driving; Sexual harassment at work; Ordinances; Right to livelihood; Guardianship; Defamation; Organised crime

"keywords": a flat list of 5 to 12 strings that people would type into a search box. They are used for search only and are never shown on the page.
- The case's common names and formal title (for example "Best Bakery case", "State of Maharashtra v. Ajmal Kasab"), event names, and the places involved (city, locality, building, using both old and new city names if both are common, such as "Bombay" and "Mumbai").
- Well-known legal keywords from this case, written as people write them: "Section 377", "Section 66A", "Article 21", "IPC 302", "BNS 103".
- Dates and numbers the way people write them, for example "26/11". Write each one once; the site already matches 26/11, 26-11, 26 11 and 2611.
- Never a list of judges, lawyers, accused, victims or witnesses. Names of people are allowed only inside a case name.
- Every keyword must come from this episode's own research and sources. Do not invent nicknames.

Both fields must be JSON arrays of plain strings, with no duplicates and no empty strings.

Example (shape only):
"theme": "criminal",
"tags": ["Jessica Lal murder case", "Delhi High Court", "Delhi", "Hostile witnesses", "Acquittal overturned"],
"keywords": ["Jessica Lal case", "Jessica Lal murder case", "Tamarind Court", "Qutub Colonnade", "Mehrauli", "Delhi", "hostile witnesses", "IPC 302"],

In your chat summary, add one line: "Tags: <n>, keywords: <n>, new tag labels: <list or none>".

---- copy to here ----
