from .minhash import jaccard_similarity
from .random_projection import cosine_similarity


def exact_search(documents, query_shingles, threshold=0.5):
    """Полный перебор документов с точным Жаккаром."""
    otvet = []
    for k, d in documents.items():
        s = jaccard_similarity(query_shingles, d["shingles"])
        if s >= threshold:
            otvet.append({"id": k, "score": round(s, 4), "metadata": d.get("metadata", {})})
    otvet.sort(key=lambda x: x["score"], reverse=True)
    return otvet


def exact_search_vectors(vectors, query_vector, threshold=0.6):
    """Полный перебор векторов с точным косинусом."""
    otvet = []
    for k, v in vectors.items():
        s = cosine_similarity(query_vector, v["vector"])
        if s >= threshold:
            otvet.append({"id": k, "score": round(s, 4), "metadata": v.get("metadata", {})})
    otvet.sort(key=lambda x: x["score"], reverse=True)
    return otvet


def evaluate(lsh_results, exact_results, time_lsh_ms, time_exact_ms):
    """Считает полноту, точность и ускорение LSH."""
    a = {r["id"] for r in lsh_results}
    b = {r["id"] for r in exact_results}
    sovpalo = len(a & b)

    polnota = round(sovpalo / len(b), 3) if b else 1.0
    tochnost = round(sovpalo / len(a), 3) if a else 1.0
    uskorenie = round(time_exact_ms / time_lsh_ms, 2) if time_lsh_ms > 0 else 1.0

    return {
        "recall": polnota,
        "precision": tochnost,
        "speedup": max(1.0, uskorenie),
        "time_lsh_ms": round(time_lsh_ms, 3),
        "time_exact_ms": round(time_exact_ms, 3),
    }
