import json
import re
from pathlib import Path

import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM

HERE = Path(__file__).parent
FINAL_CONFIG = json.loads((HERE / 'module15_outputs' / 'settings.json').read_text(encoding='utf-8'))

docs = [(f.stem, re.sub(r'\s+', ' ', f.read_text(encoding='utf-8')).strip()) for f in sorted((HERE / FINAL_CONFIG['doc_folder']).glob('*.txt'))]


def split_sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+', text.strip()) if s.strip()]


def chunk_sentences(text, chunk_size=300, overlap=1):
    sents = split_sentences(text)
    title = sents[0]
    body = sents[1:]
    out = []
    i = 0
    while i < len(body):
        j = i
        cur = ''
        while j < len(body) and (not cur or len(cur) + 1 + len(body[j]) <= chunk_size):
            cur = (cur + ' ' + body[j]).strip()
            j += 1
        out.append((title, cur))
        if j >= len(body):
            break
        i = max(j - overlap, i + 1)
    return out


chunks, chunk_meta = [], []
for doc_id, text in docs:
    for j, (title, body) in enumerate(chunk_sentences(text, FINAL_CONFIG['chunk_size'], FINAL_CONFIG['overlap_sentences'])):
        chunks.append(title + ' ' + body)
        chunk_meta.append({'doc_id': doc_id, 'chunk_id': f'{doc_id}::chunk{j}', 'body': body})

embedder = SentenceTransformer(FINAL_CONFIG['embedding_model'])
chunk_emb = embedder.encode(chunks, normalize_embeddings=True, show_progress_bar=False)
t5_tok = AutoTokenizer.from_pretrained(FINAL_CONFIG['answer_model'])
t5_mdl = AutoModelForSeq2SeqLM.from_pretrained(FINAL_CONFIG['answer_model'])

PROMPT_V3 = ('You answer questions about combine yield monitors for farmers and dealers. Answer the question using only the '
             'context, in a full sentence that includes the numbers from the context. If the context does not have the answer, say: '
             'Not enough information in the retrieved context.\n\nContext: {context}\n\n{earlier}Question: {question}\nAnswer:')
CHECK_PROMPT = ('Read the context and the question. Does the context contain the answer to the question? yes or no.'
                '\n\nContext: {context}\n\nQuestion: {question}')
FALLBACK = 'Not enough information in the retrieved context.'


def retrieve(query, k):
    sims = np.dot(chunk_emb, embedder.encode([query], normalize_embeddings=True, show_progress_bar=False)[0])
    idx = sims.argsort()[-k:][::-1]
    return [{'chunk': chunks[i], 'score': float(sims[i]), **chunk_meta[i]} for i in idx]


def generate(prompt, max_new_tokens=80):
    inputs = t5_tok(prompt, return_tensors='pt', truncation=True, max_length=512)
    with torch.no_grad():
        out = t5_mdl.generate(**inputs, do_sample=False, max_new_tokens=max_new_tokens)
    return t5_tok.decode(out[0], skip_special_tokens=True).strip()


def ask(query, use_check=True, search_query=None, earlier=None):
    retrieved = retrieve(search_query or query, FINAL_CONFIG['retrieval_k'])
    context = '\n\n'.join(r['chunk'] for r in retrieved)
    asked = f'Earlier the user asked: {" ".join(earlier)}\n' if earlier else ''
    check = generate(CHECK_PROMPT.format(context=context, question=' '.join((earlier or []) + [query])), 5).lower().startswith('yes')
    if use_check and not check:
        answer = FALLBACK
    else:
        answer = generate(PROMPT_V3.format(context=context, question=query, earlier=asked))
    return {'query': query, 'retrieved': retrieved, 'check': check, 'answer': answer}
