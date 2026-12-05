import random
import re
import zlib


def get_shingles(text, k=2):
    """Разбивает текст на k-шинглы."""
    slova = re.findall(r"\w+", text.lower())
    if not slova:
        return set()
    if len(slova) < k:
        return {" ".join(slova)}
    return {" ".join(slova[i : i + k]) for i in range(len(slova) - k + 1)}


def jaccard_similarity(a, b):
    """Коэффициент Жаккара для двух множеств."""
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class MinHash:
    """Вычисляет MinHash-сигнатуры."""

    def __init__(self, num_hashes=64, seed=42):
        self.num_hashes = num_hashes
        self.prime = 4294967311
        r = random.Random(seed)
        self.coeffs = [(r.randint(1, self.prime - 1), r.randint(0, self.prime - 1)) for _ in range(num_hashes)]

    def compute_signature(self, shingles):
        """Минимальные хеши шинглов по всем функциям."""
        if not shingles:
            return [0] * self.num_hashes
        heshi = [zlib.crc32(s.encode("utf-8")) for s in shingles]
        return [min((a * h + b) % self.prime for h in heshi) for a, b in self.coeffs]


class MinHashLSH:
    """Поиск похожих текстов через полосы MinHash."""

    def __init__(self, b=16, r=4, seed=42):
        self.b = b
        self.r = r
        self.minhash = MinHash(num_hashes=b * r, seed=seed)
        self.documents = {}
        self.buckets = {}

    def insert(self, doc_id, shingles, metadata=None):
        """Добавляет документ в корзины по полосам."""
        self.documents[doc_id] = {"shingles": shingles, "metadata": metadata or {}}
        podpis = self.minhash.compute_signature(shingles)
        for i in range(self.b):
            k = (i, hash(tuple(podpis[i * self.r : (i + 1) * self.r])))
            if k not in self.buckets:
                self.buckets[k] = []
            self.buckets[k].append(doc_id)

    def query(self, query_shingles, threshold=0.5):
        """Ищет похожие документы."""
        return self.query_with_trace(query_shingles, threshold)[0]

    def query_with_trace(self, query_shingles, threshold=0.5):
        """Ищет похожие документы и собирает коллизии."""
        podpis = self.minhash.compute_signature(query_shingles)
        kandidati = set()
        polosi = []

        for i in range(self.b):
            k = (i, hash(tuple(podpis[i * self.r : (i + 1) * self.r])))
            ids = self.buckets.get(k, [])
            kandidati.update(ids)
            polosi.append({"band_index": i, "collisions_count": len(ids)})

        otvet = []
        for d in kandidati:
            s = jaccard_similarity(query_shingles, self.documents[d]["shingles"])
            if s >= threshold:
                otvet.append({"id": d, "score": round(s, 4), "metadata": self.documents[d]["metadata"]})

        otvet.sort(key=lambda x: x["score"], reverse=True)
        sled = {
            "shingles_count": len(query_shingles),
            "signature_length": len(podpis),
            "candidates_count": len(kandidati),
            "total_docs": len(self.documents),
            "bands": polosi,
        }
        return otvet, sled
