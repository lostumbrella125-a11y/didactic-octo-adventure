import json, sys
sys.path.insert(0, "src")
from gita_search.core import GitaSearch
s = GitaSearch()
qs = json.load(open("eval/questions.json"))
out = []
for q in qs:
    res = s.hybrid_search(q["question"], limit=10)
    out.append({"id": q["id"], "type": q["type"], "question": q["question"],
                "top10": [r["verse"]["id"] for r in res],
                "scores": [r["score"] for r in res]})
json.dump(out, open(sys.argv[1], "w"), indent=1, ensure_ascii=False)
print(len(out)); print(out[0])
