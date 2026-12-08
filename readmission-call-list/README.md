# Who Should the Nurse Call First: A Readmission Model Where the Work Was the Data

I built a model that scores diabetic patients on the day they leave the hospital, so a care team knows who to call first. The patients in the top 10 percent of scores go on a nurse's call list. On 14,913 test visits the list had 1,472 patients, and 385 of them came back within 30 days. That is about 1 in 4, where calling at random would find about 1 in 9. I kept the model simple, a logistic regression, and spent the semester changing and testing the data behind it. The biggest problems were in the data. All 1,652 visits where the patient died in the hospital were labeled "not readmitted," and a tool built to find bad labels flagged none of them. One of my own columns also counted visits that hadn't happened yet. The model still misses most first-time patients, and this page shows where. This is my semester project for AAI 301 Data-Centric AI at DMACC, on the public UCI Diabetes 130-US Hospitals dataset.

![Readmissions caught by two models at two cutoffs, and the top 10 percent list by patient group](images/before-after.png)

*Left: copying the readmitted patients until they were half the training rows looked like a big win at the usual 0.5 cutoff. With the same size call list, both models caught almost the same patients. Right: the same list by patient group. It catches 35 of 100 readmissions for patients with a visit history and 8 of 100 for first-time patients.*

## What I did

- **Read the file the way it was written.** Missing values are stored as a question mark, and the word None in the lab columns means the test was never ordered. Loaded the normal way, the file looked complete. When I wrote one missing-value check per column, 14 columns failed on a file loaded that way.
- **Took out the patients who could never come back.** I removed the 2,423 visits where the patient died or went to hospice, which left 99,343. My first model had decided the patients who died were the safest ones, because their label said they never came back.
- **Tested a label tool and found what it can't see.** cleanlab uses the model's own predictions to point at rows whose label looks wrong. It flagged 5,533 rows, and zero of them were the patients who died. Those labels looked fine to it because the model agreed with them. So I wrote down the rule for who belongs in the data and removed those rows myself.
- **Caught my own leak.** I had counted each patient's visits across the whole file, which counts visits that had not happened yet on discharge day. With that column ROC-AUC was 0.734. With a history that only looks backward it was 0.667, and that is the number I trust.
- **Split by patient.** A row is a visit, not a person, and about 47,000 rows belong to patients who show up more than once. The split is 70, 15 and 15 percent by patient, so nobody is in two sets.
- **Turned the data rules into checks.** A new file that breaks a rule stops the run with an error. One rule is that every discharge code has to be one I have already looked at. That way a code I have never seen can't count a death as a patient who did not come back.
- **Tried oversampling and kept the result even though it didn't help.** It changed the scores and barely changed who got flagged. That is why I compare models at the same list size now.
- **Measured the model the way it would be used.** Accuracy is out, because a model that says no to everyone is 89 percent accurate. I report how many patients go on the list, how many of those come back, and how many of all the readmissions the list catches. I report that for everyone and by patient group.
- **Stress tested it and planned the monitoring.** I damaged the test data on purpose to see what moved the list. I also cut the test visits into ten batches from oldest to newest to see how the list would change as the patients changed.

## Results

The test set is 14,913 visits, and 1,658 of them ended in a readmission within 30 days.

| Change | Measure | Before | After |
|---|---|---|---|
| Leak fix, history looks backward only | ROC-AUC | 0.734 with the leaky column | 0.667 without it |
| Oversampling, usual 0.5 cutoff | Readmissions caught | 44 of 1,658 (3 percent), 84 flagged | about 910 (55 percent), 5,043 flagged |
| Oversampling, top 10 percent list | Readmissions caught | 385 of 1,658 (23 percent), 1,472 flagged | 380 of 1,658 (23 percent), 1,471 flagged |

The leak fix was measured in Module 5 on that module's 19,802 test visits. The other two rows are on the 14,913.

The top 10 percent list by patient group:

| Patient group | Test visits | Share flagged | Readmissions caught |
|---|---|---|---|
| All test patients | 14,913 | 10 percent | 23 percent |
| First-time patients, no history | 8,642 | 2 percent | 8 percent |
| Patients with a visit history | 6,271 | 20 percent | 35 percent |
| Two or more inpatient stays last year | 2,091 | 48 percent | 61 percent |
| Female | 8,079 | 10 percent | 25 percent |
| Male | 6,834 | 9 percent | 21 percent |

First-time patients are 58 percent of the test set, and the model catches 8 percent of their readmissions. Half of all the model's misses are in that group. Their history is blank because their records live somewhere else, or because they just moved, not because they are healthy. In my preprocessing a blank history and zero visits became the same number, so the model learned that no history means low risk. It is mostly a list of people who have been in the hospital a lot.

![Average predicted chance of readmission for the patients who died and for everyone else](images/died-risk.png)

*My Module 3 model gave the patients who died in the hospital an average chance of readmission of 0.3 percent, because every one of them was labeled "not readmitted." The other bar is the 99,343 visits that were neither a death nor a hospice discharge.*

When I nudged the counts of lab tests, procedures, medications and diagnoses by up to 10 percent, the list barely moved. Blanking all three diagnosis codes grew it from 1,472 patients to 2,866. Hiding everyone's visit history shrank it to 396, and it caught 7 percent of readmissions where it had caught 23. So small errors in the numbers don't bother the model much, but a whole field going missing changes its answers a lot.

![Share of first-time patients and share of patients flagged across ten batches of test visits](images/drift.png)

*Same model, same cutoff. As the share of first-time patients fell from 70 percent to about 51 percent, the share flagged climbed from 6.5 percent to as high as 13.7 percent. The file has no dates, so the batches are in encounter ID order, and I can't confirm that it follows time.*

## What I learned

- **A label tool can't find a label the model agrees with.** cleanlab was built for this job and missed all 1,652. Reading how the label was defined is what found them.
- **A higher score isn't always a better model.** Fixing my leak made ROC-AUC go down, and the lower number is the one I trust. Oversampling took the readmissions caught from 3 percent to 55 percent, and all it really did was flag 5,043 patients where the first model flagged 84.
- **One overall number hides who the model fails.** 23 of 100 sounds like one model. It is 35 of 100 for patients with a history and 8 of 100 for patients without one.
- **Blank and zero are not the same thing.** Two of my problems started with a missing value that looked like a real one. The question marks were one, and a blank visit history stored as zero was the other.

Three things are still unresolved. I have not fixed the first-time patient gap, and my next step would be a column that says whether a patient's history was actually checked. I have not hand-checked the labels, and I would start with 100 to 200 visits. The data is also from 1999 to 2008, so a model like this should be rebuilt on a hospital's own recent discharges before anyone acts on its list.

## Files

| Path | What it is |
|---|---|
| `docs/final-report.pdf` | The written report, 6 pages |
| `docs/final-presentation.pdf` | Seven slides for a non-technical audience |
| `notebooks/03-label-issues.ipynb` | The label problems, and what cleanlab flagged and missed |
| `notebooks/05-preprocessing-pipeline.ipynb` | The split by patient, the preprocessing pipeline, the leak test and a check on whether the other columns give race away. Its second part tries semantic search over the code descriptions. |
| `notebooks/07-annotation-guideline.ipynb` | The written rule for what counts as a 30-day readmission |
| `notebooks/08-augmentation.ipynb` | Oversampling, compared at the 0.5 cutoff and at the same list size |
| `notebooks/09-evaluation.ipynb` | The top 10 percent list, the results by patient group and the kinds of errors |
| `notebooks/10-stress-tests.ipynb` | The stress tests, and what to do with patients who score close to the cutoff |
| `notebooks/11-ethics-memo.ipynb` | A memo to the care team on the ethical risks |
| `notebooks/12-versioning-monitoring-plan.ipynb` | The dataset versions and what to watch once the model is in use |
| `images` | The figures on this page |

## Run the notebooks

The notebooks are saved with their outputs, so they can be read here without running anything. To run one, download the dataset from the UCI page below and put `diabetic_data.csv` and `IDS_mapping.csv` next to it. They need pandas, NumPy, scikit-learn and matplotlib. Notebook 03 also needs cleanlab, and the second part of notebook 05 needs sentence-transformers.

## Data

Diabetes 130-US Hospitals for Years 1999-2008, from the UCI Machine Learning Repository, by John Clore, Krzysztof Cios, Jon DeShazo and Beata Strack: https://archive.ics.uci.edu/dataset/296/diabetes+130-us+hospitals+for+years+1999-2008 (DOI 10.24432/C5230J, license CC BY 4.0). The data file is not in this repo.
