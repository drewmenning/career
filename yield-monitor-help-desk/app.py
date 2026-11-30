import csv
import sys
from pathlib import Path

from flask import Flask, render_template, request

import helpdesk

HERE = Path(__file__).parent
PROJECT_NAME = 'Yield Monitor Help Desk'
DOMAIN = 'Support for combine yield monitors: zero yield, calibration, moisture, exporting data, GPS and speed, flow delay'
INTENDED_USER = 'A farmer or a dealer support person in the middle of harvest'
EXAMPLES = [
    'How many calibration loads should I run and how big should each one be?',
    'How long does grain take to get from the header to the flow sensor?',
    'How do I calibrate my planter?',
]

app = Flask(__name__)


def documents():
    return [{'name': doc_id, 'words': len(text.split()), 'first': helpdesk.split_sentences(text)[0]} for doc_id, text in helpdesk.docs]


def evaluation():
    with open(HERE / 'module15_outputs' / 'final_eval_results.csv', newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    counts = {}
    for row in rows:
        counts[row['tag']] = counts.get(row['tag'], 0) + 1
    return rows, counts


@app.route('/', methods=['GET', 'POST'])
def home():
    question = request.form.get('question', '').strip()
    result = None
    error = ''
    if request.method == 'POST':
        if question:
            result = helpdesk.ask(question)
        else:
            error = 'Type a question first.'
    return render_template('index.html', name=PROJECT_NAME, domain=DOMAIN, user=INTENDED_USER, examples=EXAMPLES,
                           question=question, result=result, error=error, fallback=helpdesk.FALLBACK)


@app.route('/documents')
def documents_page():
    return render_template('documents.html', name=PROJECT_NAME, docs=documents())


@app.route('/evaluation')
def evaluation_page():
    rows, counts = evaluation()
    return render_template('evaluation.html', name=PROJECT_NAME, rows=rows, counts=counts)


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
    app.run(port=port)
