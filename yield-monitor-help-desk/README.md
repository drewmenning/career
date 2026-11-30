# Yield Monitor Help Desk: A RAG Chatbot That Says When It Doesn't Know

I built a help desk chatbot for combine yield monitors. A farmer or a dealer support person asks a question, the chatbot pulls the 3 pieces of my support notes that are closest to it, and it answers only from those pieces. When the notes don't hold the answer it says "Not enough information in the retrieved context." and stops there. On my ten test questions the final version was grounded on 7, partially grounded on 2, and refused 1 question it should have answered. In a separate test, all 6 questions from outside the notes got the fallback line and none got a made-up answer. This is my capstone for AAI 302 Natural Language Processing at DMACC. The documents are six support notes I wrote from the software support work I did at Ag Leader.

![Top chunk score for each test question, and what the answer check said](images/fallback-check.png)

*Each bar is one test question and the similarity score of its best chunk. Red bars are questions the notes can't answer. "How do I calibrate my planter?" scores 0.56, which is higher than three questions the notes can answer, so no score cutoff separates them. The yes or no check does.*

## What I did

- **Wrote the documents.** Six plain-text notes of about 550 words each, 3,341 words in all: yield reading zero, calibration, moisture, exporting data, GPS and ground speed, and flow delay. These are the calls a support desk gets during harvest, and each one has a specific right answer, like a number of loads or a setting. A made-up answer here could cost a grower a field of bad data.
- **Chunked on sentences.** A chunk is whole sentences up to about 300 characters. The last sentence of one chunk is repeated at the start of the next, and the note's title goes on the front of every chunk before it is embedded. That makes 101 chunks. My first version cut every 300 characters, and 63 of its 77 chunks started in the middle of a sentence.
- **Embedded with all-MiniLM-L6-v2** from sentence-transformers and kept the top 3 chunks by similarity. With 5 chunks, one right answer turned into a refusal. With 7, the prompt ran past flan-t5's 512 token limit on 8 of 10 questions.
- **Answered with flan-t5-base.** The prompt tells it to use only the context and to answer in a full sentence that includes the numbers from the context. Both models run on a laptop with no GPU, so there is no API key and no question leaves the machine.
- **Added a check before the answer.** The chatbot gives the same model the 3 chunks and the question and asks, "Does the context contain the answer to the question? yes or no." On a no, it gives the fallback line and never writes an answer. I tried a similarity cutoff and a keyword gate first. Neither could tell the planter question from real ones.
- **Tagged every answer by hand.** I read each answer against its 3 chunks and tagged it grounded, partially grounded or hallucinated. The table also has a word overlap score, but that score gives a copied sentence 1.00 even when it answers the wrong thing, so the hand tag is the one I trust.
- **Put a small web page on it.** `app.py` is a Flask page where you type a question and see the 3 chunks, what the check said, and the answer.

![The web page answering a calibration question, then refusing a planter question](images/demo.gif)

*The web page on two questions, one the notes can answer and one they can't.*

## Results

The ten evaluation questions. Eight are in the notes and the last two are not.

| # | Question | Answer | Tag |
|---|---|---|---|
| 1 | My yield monitor is showing zero bushels on half the field. What should I check first? | header height switch | grounded |
| 2 | How many calibration loads should I run and how big should each one be? | Four to six calibration loads of 3,000 to 6,000 pounds each. | grounded |
| 3 | How many dry bushels is a 10,000 pound load of corn at 20 percent moisture? | 9,412 pounds | partially grounded |
| 4 | The low spot on my map has a zigzag edge. What setting is off? | Not enough information in the retrieved context. | hallucinated |
| 5 | The display will not see my USB drive. What should I try? | Getting data off the display. Export all of the logged data... | partially grounded |
| 6 | How often should I export my yield data during harvest? | Not enough information in the retrieved context. | grounded |
| 7 | The stripes on my yield map follow the combine passes. Is that the field or the machine? | The machine. | grounded |
| 8 | How long does grain take to get from the header to the flow sensor? | 10 to 15 seconds | grounded |
| 9 | How much does a new flow sensor cost? | Not enough information in the retrieved context. | grounded |
| 10 | How do I calibrate my planter? | Not enough information in the retrieved context. | grounded |

A refusal is tagged grounded when the 3 chunks really do not hold the answer, and hallucinated when the answer was sitting in them. Question 4 is that second case. The chatbot didn't make anything up there. It refused a question it could have answered.

| Setup | Grounded | Partially grounded | Hallucinated |
|---|---|---|---|
| Without the check | 6 | 2 | 2 |
| Final, with the check | 7 | 2 | 1 |

The check changed three answers. The planter question used to get combine calibration steps, and now it gets the fallback line. The export question used to get "After harvest," which is the opposite of what the note says. Its answer chunk is not in the top 3, so the fallback line is right there too. The zigzag question went the wrong way: its chunk is ranked first and the chatbot used to answer "Flow delay," but the check said no.

I also tested the check on 17 questions, 11 the notes can answer and 6 they can't.

| | Without the check | With the check |
|---|---|---|
| Outside questions that got the fallback line | 3 of 6 | 6 of 6 |
| Outside questions answered from the wrong notes | 3 of 6 | 0 of 6 |
| Answerable questions refused | 0 of 11 | 2 of 11 |

So the check trades a few missed answers for no made-up ones. For a support desk I think that is the right trade, because "I don't know" sends the caller to a person and a wrong setting ruins the data.

## What I learned

- Retrieval decides most of it. When the right chunk is in the top 3, the model usually gets the answer. When it isn't, nothing in the prompt can save it.
- A high similarity score only means the chunk is about the same topic. It doesn't mean the answer is in there.
- A small model is right when the answer is one sentence in one chunk, like the number of calibration loads. It struggles when the answer needs one more step. For the dry bushels question it gives 9,412 pounds, which is the dry weight from the note's example and not the 168 bushels.
- Every fix moved the problem somewhere else. Asking for a full sentence fixed the calibration answer and broke the USB one. The check fixed the planter and export questions and cost me the zigzag question.

Next I would add a short heading to each paragraph of the notes, written the way a grower would ask it, and put it on the chunk the same way the title is. I would also write more test questions, since 17 is a small set to trust the check on. If a dealer used this, I would log every question that gets the fallback line, because that list is the next notes to write.

## Run it

    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in a browser. The first run downloads the two models, roughly 1 GB together. After that it starts without the internet.

To see how it was built and tested, open `yield_monitor_help_desk.ipynb` and run all the cells. It rebuilds the chatbot, reruns the fallback test and the ten question evaluation, and writes the results to `module15_outputs`.

## Files

| Path | What it is |
|---|---|
| `yield_monitor_help_desk.ipynb` | The capstone notebook as I turned it in, with every output |
| `helpdesk.py` | The chatbot as plain functions: chunking, retrieval, the check and the answer |
| `app.py`, `templates`, `static` | The web page |
| `support_notes` | The six documents |
| `module15_outputs` | The final settings, the evaluation table, the check comparison, the 101 chunks and a chat transcript |
| `module14_outputs` | The settings and results from the version before the check, which the notebook starts from |
| `docs/capstone-report.pdf` | The written report |
| `images` | The figures on this page |
