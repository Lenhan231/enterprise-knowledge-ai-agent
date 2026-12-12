"""Zalo articles with identical text but different IDs: 715 groups, 1,452 articles (379 are nd-cp / nđ-cp copies of
one decree, the rest identical boilerplate shared by different laws). Only one copy carries the label, and no model
can tell the copies apart, so RQ2-RQ3 treat each group as one article (audit: kernel letrongnhan/zalo-dup-audit).

  canon = canonical(data["docs"])   # id -> smallest id of its group (itself if unique)
  collapse(ranked, canon)           # ranking with copies merged, first occurrence kept
"""


def canonical(docs):
    groups = {}
    for d in docs:
        groups.setdefault(" ".join(d["text"].casefold().split()), []).append(d["_id"])
    return {i: min(ids) for ids in groups.values() for i in ids}


def collapse(ranked, canon):
    seen, out = set(), []
    for c in ranked:
        if canon[c] not in seen:
            seen.add(canon[c])
            out.append(canon[c])
    return out
