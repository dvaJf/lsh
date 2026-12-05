import numpy as np


def cosine_similarity(a, b):
    """Косинусное сходство двух векторов."""
    a = np.array(a, dtype=float)
    b = np.array(b, dtype=float)
    na = np.linalg.norm(a)
    nb = np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


class RandomProjectionLSH:
    """Поиск похожих векторов методом случайных гиперплоскостей."""

    def __init__(self, dim=16, num_tables=8, num_bits=6, seed=42):
        self.dim = dim
        self.num_tables = num_tables
        self.num_bits = num_bits
        gen = np.random.default_rng(seed)
        self.planes = [gen.standard_normal((num_bits, dim)) for _ in range(num_tables)]
        self.tables = [{} for _ in range(num_tables)]
        self.vectors = {}

    def _hash(self, v, i):
        """Превращает вектор в кортеж из 0 и 1."""
        return tuple(1 if float(np.dot(g, v)) >= 0 else 0 for g in self.planes[i])

    def insert(self, obj_id, vector, metadata=None):
        """Добавляет вектор в таблицы."""
        v = np.array(vector, dtype=float)
        self.vectors[obj_id] = {"vector": v, "metadata": metadata or {}}
        for i in range(self.num_tables):
            k = self._hash(v, i)
            if k not in self.tables[i]:
                self.tables[i][k] = []
            self.tables[i][k].append(obj_id)

    def query(self, query_vector, threshold=0.6):
        """Ищет похожие векторы."""
        return self.query_with_trace(query_vector, threshold)[0]

    def query_with_trace(self, query_vector, threshold=0.6):
        """Ищет похожие векторы и собирает коллизии."""
        q = np.array(query_vector, dtype=float)
        kandidati = set()
        tablici = []

        for i in range(self.num_tables):
            ids = self.tables[i].get(self._hash(q, i), [])
            kandidati.update(ids)
            tablici.append({"table_index": i, "collisions_count": len(ids)})

        otvet = []
        for d in kandidati:
            s = cosine_similarity(q, self.vectors[d]["vector"])
            if s >= threshold:
                otvet.append({"id": d, "score": round(s, 4), "metadata": self.vectors[d]["metadata"]})

        otvet.sort(key=lambda x: x["score"], reverse=True)
        sled = {
            "dim": self.dim,
            "num_tables": self.num_tables,
            "num_bits": self.num_bits,
            "candidates_count": len(kandidati),
            "total_vectors": len(self.vectors),
            "tables": tablici,
        }
        return otvet, sled


def generate_vector_dataset(num_clusters=10, per_cluster=50, dim=16, noise=0.18, seed=42):
    """Создаёт набор векторов по кластерам."""
    gen = np.random.default_rng(seed)
    spisok = []
    for i in range(num_clusters):
        c = gen.standard_normal(dim)
        for j in range(per_cluster):
            v = c + gen.normal(0.0, noise, size=dim)
            v = v / np.linalg.norm(v)
            spisok.append({
                "id": f"vec_{i}_{j}",
                "title": f"Вектор #{i * per_cluster + j + 1} (кластер {i + 1})",
                "vector": [round(float(x), 4) for x in v],
            })
    return spisok
