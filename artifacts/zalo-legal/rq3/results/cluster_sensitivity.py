"""Paired sensitivity check using frozen rankings. Arguments: test dataset, Kaggle output."""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

data, output = map(Path, sys.argv[1:])
gold = defaultdict(set)
with (data / 'qrels.tsv').open() as stream:
    for row in csv.DictReader(stream, delimiter='\t'):
        if int(row['score']) > 0:
            gold[row['query_id']].add(row['corpus_id'])
queries = sorted(gold)
assert len(queries) == 788
decree = '100/2019/nđ-cp'
without_decree = np.array([
    all(doc.split('+', 1)[0] != decree for doc in gold[q]) for q in queries
])
assert np.count_nonzero(~without_decree) == 206

# Keep questions linked by any shared gold article together, including transitive links.
groups = []
for query in queries:
    group = {query}
    articles = gold[query].copy()
    for members, labels in groups.copy():
        if articles & labels:
            group.update(members)
            articles.update(labels)
            groups.remove((members, labels))
    groups.append((group, articles))
assert sum(len(labels) for _, labels in groups) == len(set.union(*gold.values()))
cluster = {q: i for i, (members, _) in enumerate(groups) for q in members}
index = [cluster[q] for q in queries]
sizes = np.bincount(index)
print('clusters, max size, singleton count:', len(groups), sizes.max(), sum(sizes == 1))
draws = np.random.default_rng(42).integers(len(groups), size=(10000, len(groups)))
denominator = sizes[draws].sum(axis=1)
discount = 1 / np.log2(np.arange(2, 12))

def score(tag):
    with (output / f'test-{tag}.jsonl').open() as stream:
        rows = list(map(json.loads, stream))
    ranked = {r['query_id']: r['ranked'] for r in rows}
    assert len(rows) == len(queries) and ranked.keys() == gold.keys()
    return np.array([sum(weight for doc, weight in zip(ranked[q], discount) if doc in gold[q])
                     / discount[:len(gold[q])].sum() for q in queries])

def report(label, a, b):
    delta = a - b
    sums = np.bincount(index, weights=delta)
    bootstrap = sums[draws].sum(axis=1) / denominator
    lo, hi = np.percentile(bootstrap, [2.5, 97.5])
    without_largest = delta[np.asarray(index) != sizes.argmax()].mean()
    print(f"Without largest: {without_largest:+.5f}", end="  ")
    print(f'{label}: {delta.mean():+.5f} [{lo:+.5f}, {hi:+.5f}]', end='  ')
    print(f'Without {decree} (n={without_decree.sum()}): {delta[without_decree].mean():+.5f}')

baseline = score('1_norerank')
report('teacher512 - baseline', score('2_aiteamrr'), baseline)
def mean_seeds(row):
    return np.mean([score(f'{row}_{seed}-maxp') for seed in (42, 43, 44)], axis=0)

student = mean_seeds(7)
report('student MaxP - baseline', student, baseline)
report('student MaxP - BCE MaxP', student, mean_seeds(6))
report('student MaxP - public MiniLM MaxP', student, score('5_mminilm-maxp'))
report('student MaxP - teacher1024', student, score('3_aiteamrr-1024'))
report('student MaxP - teacher MaxP', student, score('4_aiteamrr-maxp'))
