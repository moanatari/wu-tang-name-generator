"""Hold-out protocol. `predict` freezes predictions BEFORE any request; `compare` scores them afterwards."""
import json
import os
import sys
import time

from analyze import SPECIAL_INPUTS, build_dictionary, load_data, model_indices, weighted_sum



def predict(inputs_path: str, PRED: str) -> None:
    if os.path.exists(PRED):
        sys.exit(f"{PRED} already exists: predictions are frozen, refusing to overwrite")
    inputs = json.load(open(inputs_path, encoding="utf-8"))
    data = load_data("results.jsonl", exclude=SPECIAL_INPUTS)
    seen = {b.decode("utf-8") for b, _, _ in data}
    overlap = [x for x in inputs if x in seen]
    if overlap:
        sys.exit(f"hold-out inputs already queried: {overlap}")
    firsts, lasts = build_dictionary(data)
    preds = []
    for x in inputs:
        i, j = model_indices(x)
        preds.append({"input": x, "seed": weighted_sum(x.encode("utf-8").lower(), 1), "i_first": i, "i_last": j,
                      "first": firsts.get(i), "last": lasts.get(j)})
    json.dump({"frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "trained_on": len(data),
               "model": "glibc srand(sum((i+1)*ord(c)) of strtolower(name)); rand(0,44); rand(0,39)",
               "predictions": preds}, open(PRED, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for p in preds:
        print(f"{p['input'][:40]!r:>44}  seed={p['seed']:<11} -> {p['first'] or '?'} {p['last'] or '?'}  ({p['i_first']},{p['i_last']})")


def compare(PRED: str, phase: str) -> None:
    preds = json.load(open(PRED, encoding="utf-8"))["predictions"]
    obs = {r["input"]: r for r in map(json.loads, open("results.jsonl", encoding="utf-8"))
           if r.get("phase") == phase and r.get("status") == 200 and not r.get("repeat")}
    words_ok = words_pred = full_ok = full_pred = 0
    for p in preds:
        o = obs.get(p["input"])
        if o is None:
            print(f"MISSING observation for {p['input'][:40]!r}")
            continue
        marks = []
        for k in ("first", "last"):
            if p[k] is None:
                marks.append(f"{k}: new word {o[k]!r} at index {p['i_' + k]}")
                continue
            words_pred += 1
            ok = p[k] == o[k]
            words_ok += ok
            marks.append(f"{k}: {'OK' if ok else 'FAIL'} ({p[k]!r} vs {o[k]!r})")
        if p["first"] is not None and p["last"] is not None:
            full_pred += 1
            full_ok += p["first"] == o["first"] and p["last"] == o["last"]
        print(f"{p['input'][:40]!r:>44}  " + " | ".join(marks))
    print(f"\nwords: {words_ok}/{words_pred} predicted words correct; "
          f"names fully predictable: {full_ok}/{full_pred} correct; total hold-out inputs: {len(preds)}")




def predict_clone(inputs_path: str, pred_path: str) -> None:
    """Freeze the finished clone's answers (wu_name.py) before querying."""
    from wu_name import wu_name, wu_name_bytes
    if os.path.exists(pred_path):
        sys.exit(f"{pred_path} already exists: predictions are frozen, refusing to overwrite")
    inputs = json.load(open(inputs_path, encoding="utf-8"))
    preds = [{"input": x, "predicted": wu_name(x), "predicted_hex": wu_name_bytes(x).hex()} for x in inputs]
    json.dump({"frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": "wu_name.py", "predictions": preds},
              open(pred_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for p in preds:
        print(f"{p['input'][:40]!r:>44} -> {p['predicted']}")


def compare_clone(pred_path: str, phase: str) -> None:
    preds = json.load(open(pred_path, encoding="utf-8"))["predictions"]
    obs = {r["input"]: r for r in map(json.loads, open("results.jsonl", encoding="utf-8"))
           if r.get("phase") == phase and r.get("status") == 200 and not r.get("repeat")}
    ok = okb = 0
    for p in preds:
        o = obs[p["input"]]
        hit, hitb = p["predicted"] == o["output"], p["predicted_hex"] == o["output_hex"]
        ok += hit
        okb += hitb
        print(f"{p['input'][:40]!r:>44}  {'OK ' if hit else 'FAIL'} text  {'OK ' if hitb else 'FAIL'} bytes  "
              f"predicted {p['predicted']!r} / served {o['output']!r}")
    print(f"\nclone: {ok}/{len(preds)} names exact (text), {okb}/{len(preds)} byte-exact")


if __name__ == "__main__":
    # python holdout.py predict|predict_clone <inputs.json> <predictions.json>
    # python holdout.py compare|compare_clone <predictions.json> <phase>
    {"predict": predict, "compare": compare, "predict_clone": predict_clone,
     "compare_clone": compare_clone}[sys.argv[1]](sys.argv[2], sys.argv[3])
