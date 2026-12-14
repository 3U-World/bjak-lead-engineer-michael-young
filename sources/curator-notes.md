# Curator notes

These notes are not things the candidate wrote. They record conflicts and gaps found while indexing the CV. The assistant cites them only when a question hits a trigger in assistant/notes.py. They do not add employers, titles, dates, or achievements.

<!-- claim: conflict.title | kind=conflict -->
The CV header writes Senior Software Engineer | Staff Software Engineer. No employment entry uses the title Staff Software Engineer. Recorded employment titles are Senior Software Engineer at Netflix, Senior Software Engineer at Walt Disney Animation Studios, Software Engineer at Walt Disney Animation Studios, and Software Engineer at Zoic Studios. The header is not treated as an employment title.

<!-- claim: conflict.fintech | kind=conflict -->
The professional summary says the candidate builds fintech and fraud detection solutions. No employer on the CV is a bank or a financial-services firm. The employers are Netflix, Walt Disney Animation Studios, and Zoic Studios. Fraud detection, suspicious activity investigation, and identity verification are described only under the Netflix role. The word fintech in the summary is not an employer.

<!-- claim: gap.certs | kind=gap -->
The certification lines do not include a date, a level for the AWS credential, or a credential id. The lines are AWS Certified Solutions Architect and Google Cloud Professional Cloud Architect.

<!-- claim: gap.asof | kind=gap -->
The CV has no as-of date. A role dated Present is not converted into a number of years. The summary's phrase 10+ years is quoted as written and is not recalculated from the dates.

<!-- claim: gap.disney.april | kind=gap -->
The Software Engineer entry at Walt Disney Animation Studios ends Apr 2021, and the Senior Software Engineer entry there starts Apr 2021. The CV gives the month, not the day, so the boundary inside April 2021 is unspecified. It is not recorded as an overlap and it is not recorded as a gap.

<!-- claim: gap.location | kind=gap -->
The Netflix heading lists Irvine, CA, the same city as the contact line. The CV does not name an office, does not mention a headquarters site, and does not say whether the role was on-site.

<!-- claim: gap.linkedin | kind=gap -->
The CV prints the LinkedIn URL linkedin.com/in/myoung21. The profile was not collected. Nothing from LinkedIn is in this knowledge base.

<!-- claim: gap.products | kind=gap -->
The CV does not name a product, a service, or an internal system. The bullets describe kinds of work only.

<!-- claim: gap.gcp | kind=gap -->
Google Cloud Professional Cloud Architect is listed as a certification. No role description mentions Google Cloud or GCP work.

<!-- claim: gap.edu.timing | kind=gap -->
Education is dated 2011 - 2016 and no graduation month is given. The earliest role starts Sep 2016 at Zoic Studios. The CV does not say whether the degree was completed before that start date.
